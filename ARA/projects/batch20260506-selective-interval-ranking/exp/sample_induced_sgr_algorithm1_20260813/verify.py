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


def reconstruct_in_descending_rank(
    accepted_n: np.ndarray,
    error_n: np.ndarray,
    target: float,
    delta: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Reconstruct Algorithm 1 in a coordinate not used by the producer.

    The producer follows the paper's ascending-confidence position. Here rank
    1 is the most-confident observation and increasing rank expands the
    accepted set. Complementing the paper coordinate changes its ceiling
    midpoint to a floor midpoint: feasible candidates move the lower rank up,
    whereas infeasible candidates move the upper rank down.
    """

    trials = len(accepted_n)
    calibration_size = int(accepted_n[0, 0])
    steps = int(math.ceil(math.log2(calibration_size)))
    bounds = lookup(calibration_size, delta / steps)
    rank_low = np.ones(trials, dtype=np.int16)
    rank_high = np.full(trials, calibration_size, dtype=np.int16)
    positions = np.zeros((trials, steps), dtype=np.uint16)
    visits = np.zeros((trials, steps), dtype=np.uint8)
    final = np.ones(trials, dtype=float)
    rows = np.arange(trials)
    for step in range(steps):
        descending_rank = (rank_low + rank_high) // 2
        index = np.sum(accepted_n >= descending_rank[:, None], axis=1) - 1
        current = bounds[
            accepted_n[rows, index].astype(np.int16),
            error_n[rows, index].astype(np.int16),
        ]
        feasible = current < target
        positions[:, step] = (
            calibration_size - descending_rank + 1
        ).astype(np.uint16)
        visits[:, step] = index.astype(np.uint8)
        final = current
        rank_low = np.where(feasible, descending_rank, rank_low)
        rank_high = np.where(feasible, rank_high, descending_rank)
    action = np.where(final < target, visits[:, -1] + 1, 0).astype(np.uint8)
    return action, final, positions, visits


def abstract_rank_path(
    calibration_size: int, maximum_feasible_rank: int
) -> list[int]:
    low = 1
    high = calibration_size
    output: list[int] = []
    for _ in range(math.ceil(math.log2(calibration_size))):
        rank = (low + high) // 2
        output.append(rank)
        if rank <= maximum_feasible_rank:
            low = rank
        else:
            high = rank
    return output


def geometry_regressions() -> dict[str, bool]:
    # These hand-worked m=8 paths distinguish the correct branch direction
    # and the complementary floor midpoint from the earlier reversed search.
    all_feasible = abstract_rank_path(8, 8) == [4, 6, 7]
    all_infeasible = abstract_rank_path(8, 0) == [4, 2, 1]
    boundary_at_five = abstract_rank_path(8, 5) == [4, 6, 5]

    # Inclusive ties: upper-tail counts [8, 8, 5, 5, 2] map ranks
    # [4, 6, 5] to fixed-family indices [3, 1, 3].
    tied_counts = np.asarray([[8, 8, 5, 5, 2]], dtype=np.int16)
    tie_mapping = [
        int(np.sum(tied_counts[0] >= rank) - 1) for rank in (4, 6, 5)
    ] == [3, 1, 3]
    return {
        "all_feasible_path": all_feasible,
        "all_infeasible_path": all_infeasible,
        "mixed_boundary_path": boundary_at_five,
        "inclusive_tie_mapping": tie_mapping,
    }


def main() -> int:
    results = json.loads((RUN_DIR / "results.json").read_text())
    with np.load(SOURCE_COUNTS, allow_pickle=False) as source:
        accepted_n = source["full_n"]
        error_n = source["full_k"]
    with np.load(
        RUN_DIR / "sample_induced_sgr_actions.npz", allow_pickle=False
    ) as saved:
        actions = saved["action_code"]
        final_bounds = saved["final_bound"]
        positions = saved["visited_ascending_position"]
        visits = saved["visited_threshold_index"]
        targets = saved["risk_targets"]
        deltas = saved["deltas"]

    action_mismatches = 0
    bound_mismatches = 0
    position_mismatches = 0
    visit_mismatches = 0
    for scenario in range(accepted_n.shape[0]):
        for size in range(accepted_n.shape[1]):
            for target_position, target in enumerate(targets):
                for delta_position, delta in enumerate(deltas):
                    (
                        expected_action,
                        expected_bound,
                        expected_positions,
                        expected_visits,
                    ) = reconstruct_in_descending_rank(
                        accepted_n[scenario, size],
                        error_n[scenario, size],
                        float(target),
                        float(delta),
                    )
                    observed_action = actions[
                        scenario, size, target_position, delta_position
                    ]
                    observed_bound = final_bounds[
                        scenario, size, target_position, delta_position
                    ]
                    observed_positions = positions[
                        scenario,
                        size,
                        target_position,
                        delta_position,
                        :,
                        : expected_positions.shape[1],
                    ]
                    observed_visits = visits[
                        scenario,
                        size,
                        target_position,
                        delta_position,
                        :,
                        : expected_visits.shape[1],
                    ]
                    action_mismatches += int(
                        np.sum(expected_action != observed_action)
                    )
                    bound_mismatches += int(
                        np.sum(
                            ~np.isclose(
                                expected_bound,
                                observed_bound,
                                rtol=0,
                                atol=1e-13,
                            )
                        )
                    )
                    position_mismatches += int(
                        np.sum(expected_positions != observed_positions)
                    )
                    visit_mismatches += int(
                        np.sum(expected_visits != observed_visits)
                    )

    cells = pd.read_csv(RUN_DIR / "sample_induced_sgr_cells.csv")
    paired = pd.read_csv(RUN_DIR / "sample_induced_sgr_paired.csv")
    artifact_hashes_match = all(
        sha256_file(RUN_DIR / record["path"]) == record["sha256"]
        for record in results["artifacts"].values()
    )
    regressions = geometry_regressions()
    checks = {
        "artifact_hashes_match": artifact_hashes_match,
        "source_counts_sha256_matches": (
            sha256_file(SOURCE_COUNTS)
            == results["provenance"]["source_counts_sha256"]
        ),
        "geometry_regressions": regressions,
        "action_mismatches": action_mismatches,
        "bound_mismatches": bound_mismatches,
        "position_mismatches": position_mismatches,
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
        and checks["source_counts_sha256_matches"]
        and all(regressions.values())
        and action_mismatches == 0
        and bound_mismatches == 0
        and position_mismatches == 0
        and visit_mismatches == 0
        and len(cells) == 108
        and len(paired) == 72
        and checks["all_finite"]
    )
    receipt = {
        "schema_version": "ara.sample_induced_sgr_algorithm1.validation.v2",
        "status": "pass" if passed else "fail",
        "verifier_sha256": sha256_file(Path(__file__).resolve()),
        "checks": checks,
        "independence": (
            "standalone reconstruction from the immutable canonical count "
            "tensor in the complementary descending-rank coordinate; no "
            "producer function or branch implementation is imported"
        ),
    }
    (RUN_DIR / "validation_receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    )
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
