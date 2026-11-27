from __future__ import annotations

import csv
import hashlib
import json
import math
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np
from scipy.stats import beta, binom


GRID_DENOMINATOR = 20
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
        output[n, 0] = -math.expm1(math.log(error_probability) / n)
        if n > 1:
            k = np.arange(1, n, dtype=np.int64)
            output[n, k] = beta.ppf(1.0 - error_probability, k + 1, n - k)
    return output


def action_from_rejections(rejected: np.ndarray) -> np.ndarray:
    has = np.any(rejected, axis=1)
    candidate = np.argmax(rejected, axis=1)
    return np.where(has, candidate + 1, 0).astype(np.uint8)


def holm_rejections(values: np.ndarray, alpha: float) -> np.ndarray:
    order = np.argsort(values, axis=1, kind="stable")
    ordered = np.take_along_axis(values, order, axis=1)
    critical = alpha / (values.shape[1] - np.arange(values.shape[1]))
    passed = np.logical_and.accumulate(ordered <= critical[None, :] + TOLERANCE, axis=1)
    output = np.zeros_like(passed)
    np.put_along_axis(output, order, passed, axis=1)
    return output


def fixed_sequence(values: np.ndarray, order: np.ndarray, alpha: float) -> np.ndarray:
    if order.ndim == 1:
        order = np.broadcast_to(order, values.shape)
    ordered = np.take_along_axis(values, order, axis=1)
    passed = np.logical_and.accumulate(ordered <= alpha + TOLERANCE, axis=1)
    output = np.zeros_like(passed)
    np.put_along_axis(output, order, passed, axis=1)
    return output


def p_values(n: np.ndarray, k: np.ndarray, target: float) -> np.ndarray:
    output = np.asarray(binom.cdf(k, n, target), dtype=np.float64)
    output[n == 0] = 1.0
    return output


def sgr_actions(
    n: np.ndarray, k: np.ndarray, targets: np.ndarray, alphas: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    trial_count, threshold_count = n.shape
    visits = int(math.ceil(math.log2(threshold_count)))
    actions = np.zeros((len(targets), len(alphas), trial_count), dtype=np.uint8)
    paths = np.zeros(actions.shape + (visits,), dtype=np.uint8)
    rows = np.arange(trial_count)
    for alpha_position, alpha in enumerate(alphas):
        lookup = cp_lookup(int(np.max(n)), float(alpha) / visits)
        for target_position, target in enumerate(targets):
            lower = np.zeros(trial_count, dtype=np.int16)
            upper = np.full(trial_count, threshold_count - 1, dtype=np.int16)
            feasible = np.zeros(trial_count, dtype=bool)
            midpoint = np.zeros(trial_count, dtype=np.int16)
            for iteration in range(visits):
                midpoint = ((lower + upper + 1) // 2).astype(np.int16)
                bound = lookup[n[rows, midpoint], k[rows, midpoint]]
                feasible = (n[rows, midpoint] > 0) & (bound < target)
                paths[target_position, alpha_position, :, iteration] = midpoint
                upper = np.where(feasible, midpoint, upper)
                lower = np.where(feasible, lower, midpoint)
            actions[target_position, alpha_position] = np.where(
                feasible, midpoint + 1, 0
            )
    return actions, paths


def exact_population_truth(table_path: Path, scenario_names: list[str]) -> tuple[np.ndarray, np.ndarray]:
    with table_path.open("r", encoding="utf-8", newline="") as handle:
        records = list(csv.DictReader(handle))
    coverage: list[list[float]] = []
    risk: list[list[float]] = []
    for scenario in scenario_names:
        rows = sorted(
            (row for row in records if row["scenario"] == scenario),
            key=lambda row: Fraction(row["score"]),
        )
        if [Fraction(row["score"]) for row in rows] != [
            Fraction(index, GRID_DENOMINATOR) for index in range(GRID_DENOMINATOR + 1)
        ]:
            raise AssertionError(f"Noncanonical score support for {scenario}")
        masses = [
            Fraction(int(row["mass_numerator"]), int(row["mass_denominator"]))
            for row in rows
        ]
        errors = [
            Fraction(
                int(row["error_probability_numerator"]),
                int(row["error_probability_denominator"]),
            )
            for row in rows
        ]
        scenario_coverage: list[float] = []
        scenario_risk: list[float] = []
        for index in range(len(rows)):
            accepted_mass = sum(masses[index:], Fraction(0, 1))
            error_mass = sum(
                (masses[position] * errors[position] for position in range(index, len(rows))),
                Fraction(0, 1),
            )
            scenario_coverage.append(float(accepted_mass))
            scenario_risk.append(float(error_mass / accepted_mass))
        coverage.append(scenario_coverage)
        risk.append(scenario_risk)
    return np.asarray(coverage), np.asarray(risk)


def main() -> int:
    root = Path(__file__).resolve().parent
    project_root = root.parents[1]
    table_path = (
        project_root
        / "exp"
        / "revrun_20260724_161621_r01_task_02"
        / "synthetic_probability_tables.csv"
    )
    counts_path = root / "exact_grid_counts_50000.npz"
    actions_path = root / "exact_grid_comparator_actions.npz"
    results_path = root / "results.json"
    with np.load(counts_path, allow_pickle=False) as archive:
        data = {name: np.asarray(archive[name]) for name in archive.files}
    with np.load(actions_path, allow_pickle=False) as archive:
        action_data = {name: np.asarray(archive[name]) for name in archive.files}
    scenario_names = [str(value) for value in data["scenario_names"].tolist()]
    expected_coverage, expected_risk = exact_population_truth(table_path, scenario_names)
    expected_thresholds = np.asarray(
        [index / GRID_DENOMINATOR for index in range(GRID_DENOMINATOR + 1)]
    )

    checks: dict[str, Any] = {
        "canonical_threshold_units": bool(
            np.array_equal(data["threshold_units"], np.arange(21))
        ),
        "canonical_threshold_values": bool(
            np.array_equal(data["thresholds"], expected_thresholds)
        ),
        "population_coverage_max_abs_difference": float(
            np.max(np.abs(data["population_coverage"] - expected_coverage))
        ),
        "population_risk_max_abs_difference": float(
            np.max(np.abs(data["population_true_risk"] - expected_risk))
        ),
        "full_counts_equal_split_counts": bool(
            np.array_equal(data["full_n"], data["search_n"] + data["validation_n"])
            and np.array_equal(data["full_k"], data["search_k"] + data["validation_k"])
        ),
        "full_bins_equal_split_bins": bool(
            np.array_equal(
                data["full_bin_n"], data["search_bin_n"] + data["validation_bin_n"]
            )
            and np.array_equal(
                data["full_bin_k"], data["search_bin_k"] + data["validation_bin_k"]
            )
        ),
        "inclusive_equality_bin_counts": bool(
            np.array_equal(
                data["full_n"],
                np.cumsum(data["full_bin_n"][..., ::-1].astype(np.uint32), axis=-1)[..., ::-1],
            )
            and np.array_equal(
                data["full_k"],
                np.cumsum(data["full_bin_k"][..., ::-1].astype(np.uint32), axis=-1)[..., ::-1],
            )
        ),
        "threshold_zero_accepts_entire_sample": bool(
            np.all(data["full_n"][..., 0] == data["calibration_sizes"][None, :, None])
        ),
        "errors_do_not_exceed_counts": bool(np.all(data["full_k"] <= data["full_n"])),
    }

    method_names = [str(value) for value in action_data["method_names"].tolist()]
    stored = action_data["action_code"]
    targets = action_data["risk_targets"]
    alphas = action_data["alphas"]
    reconstructed = np.zeros_like(stored)
    reconstructed_paths = np.zeros_like(action_data["sgr_visited_threshold_index"])
    positions = {name: method_names.index(name) for name in method_names}
    for scenario_position in range(len(scenario_names)):
        for size_position in range(len(data["calibration_sizes"])):
            n = data["full_n"][scenario_position, size_position]
            k = data["full_k"][scenario_position, size_position]
            search_n = data["search_n"][scenario_position, size_position]
            search_k = data["search_k"][scenario_position, size_position]
            validation_n = data["validation_n"][scenario_position, size_position]
            validation_k = data["validation_k"][scenario_position, size_position]
            local_sgr, local_paths = sgr_actions(n, k, targets, alphas)
            reconstructed[
                scenario_position, size_position, :, :, positions["sgr_grid_matched_heuristic"]
            ] = local_sgr
            reconstructed_paths[scenario_position, size_position] = local_paths
            for target_position, target in enumerate(targets):
                full_p = p_values(n, k, float(target))
                pilot_p = p_values(search_n, search_k, float(target))
                validation_p = p_values(validation_n, validation_k, float(target))
                pilot_order = np.argsort(pilot_p, axis=1, kind="stable")
                for alpha_position, alpha in enumerate(alphas):
                    lookup = cp_lookup(int(np.max(n)), float(alpha) / n.shape[1])
                    eligible = (n > 0) & (lookup[n, k] <= target + TOLERANCE)
                    reconstructed[
                        scenario_position,
                        size_position,
                        target_position,
                        alpha_position,
                        positions["bonferroni_clopper_pearson"],
                    ] = action_from_rejections(eligible)
                    reconstructed[
                        scenario_position,
                        size_position,
                        target_position,
                        alpha_position,
                        positions["holm_exact_binomial"],
                    ] = action_from_rejections(holm_rejections(full_p, float(alpha)))
                    reconstructed[
                        scenario_position,
                        size_position,
                        target_position,
                        alpha_position,
                        positions["fixed_sequence_high_to_low"],
                    ] = action_from_rejections(
                        fixed_sequence(full_p, np.arange(20, -1, -1), float(alpha))
                    )
                    reconstructed[
                        scenario_position,
                        size_position,
                        target_position,
                        alpha_position,
                        positions["pilot_ordered_fixed_sequence"],
                    ] = action_from_rejections(
                        fixed_sequence(validation_p, pilot_order, float(alpha))
                    )
    checks["comparator_action_mismatches"] = int(np.sum(stored != reconstructed))
    checks["sgr_visit_mismatches"] = int(
        np.sum(action_data["sgr_visited_threshold_index"] != reconstructed_paths)
    )
    results = json.loads(results_path.read_text(encoding="utf-8"))
    hash_mismatches = []
    for filename, metadata in results["artifacts"].items():
        path = root / filename
        if not path.is_file() or sha256(path) != metadata["sha256"]:
            hash_mismatches.append(filename)
    checks["artifact_hash_mismatches"] = hash_mismatches
    passed = (
        all(
            checks[name]
            for name in (
                "canonical_threshold_units",
                "canonical_threshold_values",
                "full_counts_equal_split_counts",
                "full_bins_equal_split_bins",
                "inclusive_equality_bin_counts",
                "threshold_zero_accepts_entire_sample",
                "errors_do_not_exceed_counts",
            )
        )
        and checks["population_coverage_max_abs_difference"] < 2.0e-15
        and checks["population_risk_max_abs_difference"] < 2.0e-15
        and checks["comparator_action_mismatches"] == 0
        and checks["sgr_visit_mismatches"] == 0
        and not hash_mismatches
    )
    receipt = {
        "schema_version": "ara.exact_grid_adaptive_controls.validation.v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "PASS" if passed else "FAIL",
        "checks": checks,
        "inputs": {
            path.name: sha256(path)
            for path in (counts_path, actions_path, results_path, table_path)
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
