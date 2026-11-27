from __future__ import annotations

import csv
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from scipy.stats import beta


TOLERANCE = 1.0e-12


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def cp_lookup(maximum_n: int, error_probability: float) -> np.ndarray:
    output = np.ones((maximum_n + 1, maximum_n + 1), dtype=np.float64)
    for n in range(1, maximum_n + 1):
        output[n, 0] = 1.0 - error_probability ** (1.0 / n)
        k = np.arange(1, n, dtype=np.int64)
        if len(k):
            output[n, k] = beta.ppf(1.0 - error_probability, k + 1, n - k)
    return output


def reproduce_sgr(
    accepted_n: np.ndarray,
    errors_k: np.ndarray,
    targets: np.ndarray,
    alphas: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    scenario_count, size_count, trial_count, threshold_count = accepted_n.shape
    visit_count = math.ceil(math.log2(threshold_count))
    actions = np.zeros(
        (scenario_count, size_count, len(targets), len(alphas), trial_count),
        dtype=np.uint8,
    )
    bounds = np.ones(actions.shape, dtype=np.float64)
    visits = np.zeros(actions.shape + (visit_count,), dtype=np.uint8)
    row = np.arange(trial_count)
    for scenario in range(scenario_count):
        for size in range(size_count):
            n_matrix = accepted_n[scenario, size]
            k_matrix = errors_k[scenario, size]
            maximum_n = int(np.max(n_matrix))
            for alpha_position, alpha in enumerate(alphas):
                lookup = cp_lookup(maximum_n, float(alpha) / visit_count)
                for target_position, target in enumerate(targets):
                    lower = np.zeros(trial_count, dtype=np.int16)
                    upper = np.full(
                        trial_count, threshold_count - 1, dtype=np.int16
                    )
                    for iteration in range(visit_count):
                        midpoint = ((lower + upper + 1) // 2).astype(np.int16)
                        n = n_matrix[row, midpoint]
                        k = k_matrix[row, midpoint]
                        bound = lookup[n, k]
                        feasible = (n > 0) & (bound < float(target))
                        visits[
                            scenario,
                            size,
                            target_position,
                            alpha_position,
                            :,
                            iteration,
                        ] = midpoint.astype(np.uint8)
                        upper = np.where(feasible, midpoint, upper).astype(np.int16)
                        lower = np.where(feasible, lower, midpoint).astype(np.int16)
                    actions[
                        scenario, size, target_position, alpha_position
                    ] = np.where(feasible, midpoint + 1, 0).astype(np.uint8)
                    bounds[
                        scenario, size, target_position, alpha_position
                    ] = bound
    return actions, bounds, visits


def utility(actions: np.ndarray, coverage: np.ndarray) -> np.ndarray:
    if actions.shape[0] != coverage.shape[0]:
        raise ValueError("The first action axis must index scenarios")
    output = np.zeros(actions.shape, dtype=np.float64)
    for scenario_position in range(actions.shape[0]):
        scenario_actions = actions[scenario_position]
        index = np.maximum(scenario_actions.astype(np.int16) - 1, 0)
        output[scenario_position] = np.where(
            scenario_actions > 0,
            coverage[scenario_position, index],
            0.0,
        )
    return output


def main() -> int:
    root = Path(__file__).resolve().parent
    counts_path = root / "paired_threshold_counts_50000.npz"
    actions_path = root / "sgr_paired_actions.npz"
    cells_path = root / "sgr_comparison_cells.csv"
    results_path = root / "results.json"
    with np.load(counts_path, allow_pickle=False) as archive:
        accepted_n = np.asarray(archive["accepted_n"], dtype=np.uint16)
        errors_k = np.asarray(archive["errors_k"], dtype=np.uint16)
        coverage = np.asarray(archive["population_coverage"], dtype=np.float64)
        risk = np.asarray(archive["population_true_risk"], dtype=np.float64)
        scenario_names = [str(value) for value in archive["scenario_names"].tolist()]
        calibration_sizes = np.asarray(archive["calibration_sizes"], dtype=np.int64)
    with np.load(actions_path, allow_pickle=False) as archive:
        targets = np.asarray(archive["risk_targets"], dtype=np.float64)
        alphas = np.asarray(archive["alphas"], dtype=np.float64)
        stored_actions = np.asarray(archive["sgr_action_code"], dtype=np.uint8)
        stored_bounds = np.asarray(archive["sgr_final_bound"], dtype=np.float64)
        stored_visits = np.asarray(
            archive["sgr_visited_threshold_index"], dtype=np.uint8
        )
        bonferroni = np.asarray(archive["bonferroni_action_code"], dtype=np.uint8)
        holm = np.asarray(archive["holm_action_code"], dtype=np.uint8)
    reproduced_actions, reproduced_bounds, reproduced_visits = reproduce_sgr(
        accepted_n, errors_k, targets, alphas
    )
    checks: dict[str, Any] = {
        "accepted_count_shape": list(accepted_n.shape),
        "action_shape": list(stored_actions.shape),
        "nested_accepted_counts": bool(
            np.all(np.diff(accepted_n.astype(np.int32), axis=-1) <= 0)
        ),
        "errors_do_not_exceed_accepted": bool(np.all(errors_k <= accepted_n)),
        "reproduced_sgr_action_mismatches": int(
            np.sum(stored_actions != reproduced_actions)
        ),
        "reproduced_sgr_visit_mismatches": int(
            np.sum(stored_visits != reproduced_visits)
        ),
        "maximum_reproduced_sgr_bound_difference": float(
            np.max(np.abs(stored_bounds - reproduced_bounds))
        ),
        "holm_is_empirical_superset_of_bonferroni": bool(
            np.all(
                utility(holm, coverage)
                + TOLERANCE
                >= utility(bonferroni, coverage)
            )
        ),
    }
    with cells_path.open("r", encoding="utf-8", newline="") as handle:
        cell_rows = list(csv.DictReader(handle))
    expected_rows = (
        len(scenario_names)
        * len(calibration_sizes)
        * len(targets)
        * len(alphas)
        * 3
    )
    checks["cell_row_count"] = len(cell_rows)
    checks["expected_cell_row_count"] = expected_rows
    checks["cell_row_count_matches"] = len(cell_rows) == expected_rows
    result = json.loads(results_path.read_text(encoding="utf-8"))
    output_hash_mismatches: list[str] = []
    for filename, metadata in result["outputs"].items():
        if sha256(root / filename) != metadata["sha256"]:
            output_hash_mismatches.append(filename)
    checks["result_output_hash_mismatches"] = output_hash_mismatches
    passed = (
        checks["nested_accepted_counts"]
        and checks["errors_do_not_exceed_accepted"]
        and checks["reproduced_sgr_action_mismatches"] == 0
        and checks["reproduced_sgr_visit_mismatches"] == 0
        and checks["maximum_reproduced_sgr_bound_difference"] < 2.0e-13
        and checks["holm_is_empirical_superset_of_bonferroni"]
        and checks["cell_row_count_matches"]
        and not checks["result_output_hash_mismatches"]
    )
    receipt = {
        "schema_version": "ara.sgr_grid_comparison.validation.v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "PASS" if passed else "FAIL",
        "checks": checks,
        "inputs": {
            path.name: sha256(path)
            for path in (counts_path, actions_path, cells_path, results_path)
        },
    }
    receipt_path = root / "validation_receipt.json"
    receipt_path.write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
