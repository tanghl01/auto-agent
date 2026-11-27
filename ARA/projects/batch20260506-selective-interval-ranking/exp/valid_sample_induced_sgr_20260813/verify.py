from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import beta


RUN_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = RUN_DIR.parents[1]
SOURCE_COUNTS = (
    PROJECT_ROOT
    / "exp"
    / "exact_grid_adaptive_controls_20260813"
    / "exact_grid_counts_50000.npz"
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def lookup(maximum_n: int, error_level: float) -> np.ndarray:
    output = np.ones((maximum_n + 1, maximum_n + 1), dtype=float)
    for n in range(1, maximum_n + 1):
        for k in range(n):
            output[n, k] = beta.ppf(1.0 - error_level, k + 1, n - k)
    return output


def reconstruct(n: np.ndarray, k: np.ndarray, target: float, delta: float):
    trials = len(n)
    m = int(n[0, 0])
    steps = int(math.ceil(math.log2(m)))
    bounds = lookup(m, delta / steps)
    lo = np.ones(trials, dtype=np.int16)
    hi = np.full(trials, m, dtype=np.int16)
    visits = np.zeros((trials, steps), dtype=np.uint8)
    final = np.ones(trials, dtype=float)
    rows = np.arange(trials)
    for step in range(steps):
        z = (lo + hi + 1) // 2
        index = np.sum(n >= z[:, None], axis=1) - 1
        current = bounds[n[rows, index], k[rows, index]]
        feasible = current < target
        visits[:, step] = index
        final = current
        hi = np.where(feasible, z, hi)
        lo = np.where(feasible, lo, z)
    action = np.where(final < target, visits[:, -1] + 1, 0).astype(np.uint8)
    return action, final, visits


def main() -> int:
    results = json.loads((RUN_DIR / "results.json").read_text())
    with np.load(SOURCE_COUNTS, allow_pickle=False) as source:
        n = source["full_n"]
        k = source["full_k"]
    with np.load(RUN_DIR / "sample_induced_sgr_actions.npz", allow_pickle=False) as saved:
        actions = saved["action_code"]
        final_bounds = saved["final_bound"]
        visits = saved["visited_threshold_index"]
        targets = saved["risk_targets"]
        deltas = saved["deltas"]
    action_mismatches = 0
    bound_mismatches = 0
    visit_mismatches = 0
    for scenario in range(n.shape[0]):
        for size in range(n.shape[1]):
            for target_position, target in enumerate(targets):
                for delta_position, delta in enumerate(deltas):
                    expected_action, expected_bound, expected_visits = reconstruct(
                        n[scenario, size], k[scenario, size], float(target), float(delta)
                    )
                    observed_action = actions[scenario, size, target_position, delta_position]
                    observed_bound = final_bounds[scenario, size, target_position, delta_position]
                    observed_visits = visits[
                        scenario,
                        size,
                        target_position,
                        delta_position,
                        :,
                        : expected_visits.shape[1],
                    ]
                    action_mismatches += int(np.sum(expected_action != observed_action))
                    bound_mismatches += int(
                        np.sum(~np.isclose(expected_bound, observed_bound, rtol=0, atol=1e-13))
                    )
                    visit_mismatches += int(np.sum(expected_visits != observed_visits))
    cells = pd.read_csv(RUN_DIR / "sample_induced_sgr_cells.csv")
    paired = pd.read_csv(RUN_DIR / "sample_induced_sgr_paired.csv")
    artifact_hashes_match = all(
        sha256_file(RUN_DIR / record["path"]) == record["sha256"]
        for record in results["artifacts"].values()
    )
    checks = {
        "artifact_hashes_match": artifact_hashes_match,
        "action_mismatches": action_mismatches,
        "bound_mismatches": bound_mismatches,
        "visit_mismatches": visit_mismatches,
        "cell_rows": int(len(cells)),
        "paired_rows": int(len(paired)),
        "all_finite": bool(
            np.isfinite(
                cells[
                    [
                        "risk_control_failure_probability",
                        "risk_control_failure_simultaneous_95_ucl",
                        "deployment_probability",
                        "mean_utility",
                    ]
                ].to_numpy()
            ).all()
        ),
    }
    passed = (
        artifact_hashes_match
        and action_mismatches == 0
        and bound_mismatches == 0
        and visit_mismatches == 0
        and len(cells) == 108
        and len(paired) == 72
        and checks["all_finite"]
    )
    receipt = {
        "schema_version": "ara.valid_sample_induced_sgr.validation.v1",
        "status": "pass" if passed else "fail",
        "checks": checks,
        "independence": "standalone reconstruction from the immutable canonical count tensor",
    }
    (RUN_DIR / "validation_receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    )
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
