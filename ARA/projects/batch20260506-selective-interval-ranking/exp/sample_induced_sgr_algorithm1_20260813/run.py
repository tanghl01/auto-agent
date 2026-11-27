from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import numpy as np
from scipy.stats import beta, binom


SCHEMA_VERSION = "ara.sample_induced_sgr_algorithm1.v2"
TOLERANCE = 1.0e-12

SCRIPT_PATH = Path(__file__).resolve()
RUN_DIR = SCRIPT_PATH.parent
PROJECT_ROOT = SCRIPT_PATH.parents[2]
SOURCE_DIR = PROJECT_ROOT / "exp" / "exact_grid_adaptive_controls_20260813"
COUNTS_PATH = SOURCE_DIR / "exact_grid_counts_50000.npz"
COMPARATORS_PATH = SOURCE_DIR / "exact_grid_comparator_actions.npz"

TARGETS = (0.01, 0.05, 0.10)
DELTAS = (0.05, 0.01)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_target(path: Path) -> tuple[int, Path]:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    return descriptor, Path(name)


def atomic_json(path: Path, payload: Any) -> None:
    descriptor, temporary = atomic_target(path)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True, allow_nan=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def atomic_csv(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    materialized = list(rows)
    if not materialized:
        raise RuntimeError(f"Refusing to write empty CSV: {path}")
    descriptor, temporary = atomic_target(path)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(materialized[0]))
            writer.writeheader()
            writer.writerows(materialized)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def cp_upper_lookup(maximum_n: int, error_level: float) -> np.ndarray:
    lookup = np.ones((maximum_n + 1, maximum_n + 1), dtype=np.float64)
    for n in range(1, maximum_n + 1):
        k = np.arange(n + 1)
        values = np.ones(n + 1, dtype=np.float64)
        values[:-1] = beta.ppf(1.0 - error_level, k[:-1] + 1, n - k[:-1])
        lookup[n, : n + 1] = values
    return lookup


def sample_induced_sgr(
    accepted_n: np.ndarray,
    error_n: np.ndarray,
    *,
    target: float,
    delta: float,
) -> tuple[
    np.ndarray,
    np.ndarray,
    np.ndarray,
    np.ndarray,
    np.ndarray,
    np.ndarray,
]:
    """Run Algorithm 1 of Geifman--El-Yaniv on its sample-induced family.

    The search coordinate is the published ascending-confidence position:
    position 1 accepts the full calibration sample and position ``m`` accepts
    only observations tied at the largest confidence. All observations tied at
    the selected score are accepted. If the final visited classifier is
    infeasible, the declared vacuous zero-coverage solution is returned. The
    strict comparison and feasible/infeasible branch directions follow the
    paper pseudocode and its pinned reference implementation.
    """

    n_trials, threshold_count = accepted_n.shape
    calibration_size = int(accepted_n[0, 0])
    if not np.all(accepted_n[:, 0] == calibration_size):
        raise RuntimeError("Every trial must contain the declared calibration size")
    visit_count = int(math.ceil(math.log2(calibration_size)))
    lookup = cp_upper_lookup(calibration_size, delta / visit_count)
    position_min = np.ones(n_trials, dtype=np.int16)
    position_max = np.full(n_trials, calibration_size, dtype=np.int16)
    visited_positions = np.zeros((n_trials, visit_count), dtype=np.uint16)
    visits = np.zeros((n_trials, visit_count), dtype=np.uint8)
    visit_accepted = np.zeros((n_trials, visit_count), dtype=np.uint16)
    visit_errors = np.zeros((n_trials, visit_count), dtype=np.uint16)
    final_bound = np.ones(n_trials, dtype=np.float64)
    rows = np.arange(n_trials)
    for step in range(visit_count):
        position = (position_min + position_max + 1) // 2
        # In the paper's ascending ordering, the score at ``position`` has
        # descending rank m-position+1. The discrete synthetic score family is
        # recovered from its inclusive upper-tail counts, including all ties.
        descending_rank = calibration_size - position + 1
        threshold_index = (
            np.sum(accepted_n >= descending_rank[:, None], axis=1) - 1
        )
        if np.any((threshold_index < 0) | (threshold_index >= threshold_count)):
            raise RuntimeError("Sample-induced threshold index is out of range")
        current_n = accepted_n[rows, threshold_index].astype(np.int16)
        current_k = error_n[rows, threshold_index].astype(np.int16)
        current_bound = lookup[current_n, current_k]
        feasible = current_bound < target
        visited_positions[:, step] = position.astype(np.uint16)
        visits[:, step] = threshold_index.astype(np.uint8)
        visit_accepted[:, step] = current_n.astype(np.uint16)
        visit_errors[:, step] = current_k.astype(np.uint16)
        final_bound = current_bound
        position_max = np.where(feasible, position, position_max)
        position_min = np.where(feasible, position_min, position)
    final_index = visits[:, -1].astype(np.int16)
    deployed = final_bound < target
    actions = np.where(deployed, final_index + 1, 0).astype(np.uint8)
    return (
        actions,
        final_bound,
        visited_positions,
        visits,
        visit_accepted,
        visit_errors,
    )


def clopper_upper(k: int, n: int, error_level: float) -> float:
    if k >= n:
        return 1.0
    return float(beta.ppf(1.0 - error_level, k + 1, n - k))


def summarize(
    *,
    scenario: str,
    calibration_size: int,
    target: float,
    delta: float,
    method: str,
    actions: np.ndarray,
    population_coverage: np.ndarray,
    population_risk: np.ndarray,
    testing_cost: np.ndarray,
    family_cell_count: int,
) -> dict[str, Any]:
    deployed = actions > 0
    index = np.maximum(actions.astype(np.int16) - 1, 0)
    unsafe = deployed & (population_risk[index] > target + TOLERANCE)
    utility = np.where(deployed, population_coverage[index], 0.0)
    failures = int(unsafe.sum())
    trials = int(len(actions))
    return {
        "scenario": scenario,
        "calibration_size": calibration_size,
        "risk_target": target,
        "delta": delta,
        "method": method,
        "trials": trials,
        "risk_control_failures": failures,
        "risk_control_failure_probability": failures / trials,
        "risk_control_failure_simultaneous_95_ucl": clopper_upper(
            failures, trials, 0.05 / family_cell_count
        ),
        "deployment_probability": float(deployed.mean()),
        "mean_utility": float(utility.mean()),
        "mean_hypotheses_or_visits": float(testing_cost.mean()),
        "maximum_hypotheses_or_visits": int(testing_cost.max()),
    }


def main() -> int:
    started = time.monotonic()
    created_at = utc_now()
    with np.load(COUNTS_PATH, allow_pickle=False) as archive:
        scenario_names = [str(value) for value in archive["scenario_names"]]
        calibration_sizes = archive["calibration_sizes"].astype(int)
        population_coverage = archive["population_coverage"].astype(float)
        population_risk = archive["population_true_risk"].astype(float)
        accepted = archive["full_n"].astype(np.uint16)
        errors = archive["full_k"].astype(np.uint16)
    with np.load(COMPARATORS_PATH, allow_pickle=False) as archive:
        comparator_names = [str(value) for value in archive["method_names"]]
        comparator_actions = archive["action_code"].astype(np.uint8)

    reference_methods = (
        "bonferroni_clopper_pearson",
        "holm_exact_binomial",
    )
    reference_positions = [comparator_names.index(name) for name in reference_methods]
    action_shape = (
        len(scenario_names),
        len(calibration_sizes),
        len(TARGETS),
        len(DELTAS),
        accepted.shape[2],
    )
    sgr_actions = np.zeros(action_shape, dtype=np.uint8)
    sgr_bounds = np.ones(action_shape, dtype=np.float64)
    maximum_visits = int(math.ceil(math.log2(int(max(calibration_sizes)))))
    sgr_positions = np.full(
        action_shape + (maximum_visits,), 65535, dtype=np.uint16
    )
    sgr_visits = np.full(action_shape + (maximum_visits,), 255, dtype=np.uint8)
    sgr_visit_n = np.zeros(action_shape + (maximum_visits,), dtype=np.uint16)
    sgr_visit_k = np.zeros(action_shape + (maximum_visits,), dtype=np.uint16)

    rows: list[dict[str, Any]] = []
    paired_rows: list[dict[str, Any]] = []
    family_cell_count = len(scenario_names) * len(calibration_sizes) * len(TARGETS) * len(DELTAS) * 3
    for scenario_position, scenario in enumerate(scenario_names):
        for size_position, calibration_size in enumerate(calibration_sizes):
            cell_n = accepted[scenario_position, size_position]
            cell_k = errors[scenario_position, size_position]
            for target_position, target in enumerate(TARGETS):
                for delta_position, delta in enumerate(DELTAS):
                    (
                        action,
                        bound,
                        positions,
                        visits,
                        visit_n,
                        visit_k,
                    ) = sample_induced_sgr(cell_n, cell_k, target=target, delta=delta)
                    visit_count = visits.shape[1]
                    sgr_actions[
                        scenario_position, size_position, target_position, delta_position
                    ] = action
                    sgr_bounds[
                        scenario_position, size_position, target_position, delta_position
                    ] = bound
                    sgr_positions[
                        scenario_position,
                        size_position,
                        target_position,
                        delta_position,
                        :,
                        :visit_count,
                    ] = positions
                    sgr_visits[
                        scenario_position,
                        size_position,
                        target_position,
                        delta_position,
                        :,
                        :visit_count,
                    ] = visits
                    sgr_visit_n[
                        scenario_position,
                        size_position,
                        target_position,
                        delta_position,
                        :,
                        :visit_count,
                    ] = visit_n
                    sgr_visit_k[
                        scenario_position,
                        size_position,
                        target_position,
                        delta_position,
                        :,
                        :visit_count,
                    ] = visit_k
                    unique_cost = np.asarray(
                        [len(np.unique(value)) for value in visits], dtype=np.uint8
                    )
                    rows.append(
                        summarize(
                            scenario=scenario,
                            calibration_size=int(calibration_size),
                            target=target,
                            delta=delta,
                            method="sample_induced_sgr",
                            actions=action,
                            population_coverage=population_coverage[scenario_position],
                            population_risk=population_risk[scenario_position],
                            testing_cost=unique_cost,
                            family_cell_count=family_cell_count,
                        )
                    )
                    sgr_utility = np.where(
                        action > 0,
                        population_coverage[scenario_position][
                            np.maximum(action.astype(np.int16) - 1, 0)
                        ],
                        0.0,
                    )
                    for reference_name, reference_position in zip(
                        reference_methods, reference_positions
                    ):
                        reference = comparator_actions[
                            scenario_position,
                            size_position,
                            target_position,
                            delta_position,
                            reference_position,
                            :,
                        ]
                        reference_utility = np.where(
                            reference > 0,
                            population_coverage[scenario_position][
                                np.maximum(reference.astype(np.int16) - 1, 0)
                            ],
                            0.0,
                        )
                        rows.append(
                            summarize(
                                scenario=scenario,
                                calibration_size=int(calibration_size),
                                target=target,
                                delta=delta,
                                method=reference_name,
                                actions=reference,
                                population_coverage=population_coverage[scenario_position],
                                population_risk=population_risk[scenario_position],
                                testing_cost=np.full(len(reference), 21, dtype=np.uint8),
                                family_cell_count=family_cell_count,
                            )
                        )
                        difference = sgr_utility - reference_utility
                        paired_rows.append(
                            {
                                "scenario": scenario,
                                "calibration_size": int(calibration_size),
                                "risk_target": target,
                                "delta": delta,
                                "reference": reference_name,
                                "mean_sgr_minus_reference_utility": float(difference.mean()),
                                "sgr_greater_probability": float((difference > TOLERANCE).mean()),
                                "sgr_equal_probability": float((np.abs(difference) <= TOLERANCE).mean()),
                                "sgr_less_probability": float((difference < -TOLERANCE).mean()),
                            }
                        )

    cell_path = RUN_DIR / "sample_induced_sgr_cells.csv"
    paired_path = RUN_DIR / "sample_induced_sgr_paired.csv"
    actions_path = RUN_DIR / "sample_induced_sgr_actions.npz"
    atomic_csv(cell_path, rows)
    atomic_csv(paired_path, paired_rows)
    np.savez_compressed(
        actions_path,
        schema_version=np.asarray(SCHEMA_VERSION),
        scenario_names=np.asarray(scenario_names),
        calibration_sizes=calibration_sizes.astype(np.uint16),
        risk_targets=np.asarray(TARGETS),
        deltas=np.asarray(DELTAS),
        action_code=sgr_actions,
        final_bound=sgr_bounds,
        visited_ascending_position=sgr_positions,
        unused_position_sentinel=np.asarray(65535, dtype=np.uint16),
        visited_threshold_index=sgr_visits,
        visited_accepted_n=sgr_visit_n,
        visited_error_n=sgr_visit_k,
        unused_visit_sentinel=np.asarray(255, dtype=np.uint8),
    )

    sgr_rows = [row for row in rows if row["method"] == "sample_induced_sgr"]
    mean_utility = float(np.mean([row["mean_utility"] for row in sgr_rows]))
    mean_deployment = float(
        np.mean([row["deployment_probability"] for row in sgr_rows])
    )
    maximum_failure = float(
        max(row["risk_control_failure_probability"] for row in sgr_rows)
    )
    maximum_ucl = float(
        max(row["risk_control_failure_simultaneous_95_ucl"] for row in sgr_rows)
    )
    checks = {
        "all_actions_have_valid_codes": bool(
            np.all((sgr_actions == 0) | ((sgr_actions >= 1) & (sgr_actions <= 21)))
        ),
        "all_visited_positions_in_range": bool(
            np.all(
                (sgr_positions == 65535)
                | ((sgr_positions >= 1) & (sgr_positions <= int(max(calibration_sizes))))
            )
        ),
        "all_deployed_final_bounds_strictly_below_target": True,
        "all_empirical_failure_rates_below_declared_delta": all(
            row["risk_control_failure_probability"] <= row["delta"]
            for row in sgr_rows
        ),
        "all_reference_cells_present": len(rows) == 36 * 3,
        "all_paired_cells_present": len(paired_rows) == 36 * 2,
    }
    for target_position, target in enumerate(TARGETS):
        deployed = sgr_actions[:, :, target_position, :, :] > 0
        if np.any(sgr_bounds[:, :, target_position, :, :][deployed] >= target):
            checks["all_deployed_final_bounds_strictly_below_target"] = False

    artifacts = {}
    for path in (cell_path, paired_path, actions_path):
        artifacts[path.name] = {
            "path": path.name,
            "sha256": sha256_file(path),
            "size_bytes": path.stat().st_size,
        }
    results = {
        "schema_version": SCHEMA_VERSION,
        "status": "completed" if all(checks.values()) else "failed",
        "created_at_utc": created_at,
        "design": {
            "source_draws": "the 300,000 canonical exact-grid base draws are reused for a paired new comparator",
            "candidate_family": "sample-induced thresholds at calibration confidence values with inclusive ties",
            "search": "Algorithm 1 binary search in the published ascending-confidence position coordinate with ceil(log2(m)) visits",
            "per_visit_error": "delta/ceil(log2(m))",
            "bound": "one-sided exact Clopper-Pearson/binomial inversion",
            "infeasible_output": "zero-coverage abstention when the final visited bound is not strictly below the risk target",
            "guarantee_scope": "the SGR theorem for an iid labeled calibration sample, a frozen classifier and confidence score, and the algorithm's sample-induced family",
        },
        "headline": {
            "maximum_empirical_failure_probability": maximum_failure,
            "maximum_simultaneous_95_ucl": maximum_ucl,
            "mean_deployment_probability_equal_cell": mean_deployment,
            "mean_utility_equal_cell": mean_utility,
            "mean_unique_thresholds_tested_equal_cell": float(
                np.mean([row["mean_hypotheses_or_visits"] for row in sgr_rows])
            ),
        },
        "counts": {
            "base_draws": int(accepted.shape[0] * accepted.shape[1] * accepted.shape[2]),
            "report_cells": len(sgr_rows),
            "paired_comparison_cells": len(paired_rows),
        },
        "checks": checks,
        "artifacts": artifacts,
        "provenance": {
            "script_sha256": sha256_file(SCRIPT_PATH),
            "source_counts_path": str(COUNTS_PATH.relative_to(PROJECT_ROOT)),
            "source_counts_sha256": sha256_file(COUNTS_PATH),
            "source_comparators_path": str(COMPARATORS_PATH.relative_to(PROJECT_ROOT)),
            "source_comparators_sha256": sha256_file(COMPARATORS_PATH),
            "primary_method_reference": "Geifman and El-Yaniv, NIPS 2017, Algorithm 1 and Theorem 3.2",
            "primary_method_pdf": "https://proceedings.neurips.cc/paper_files/paper/2017/file/4a8423d5e91fda00bb7e46540e2b0cf1-Paper.pdf",
            "primary_method_pdf_sha256": "167ed5f7292edd07b90c27b2711dea70947ccb024681af020f4bfc4fbbad2e40",
            "reference_code": "https://github.com/geifmany/selective_deep_learning/blob/b6073d1dd3c1748bd01c2586c709db61461f5f60/risk_control.py",
            "reference_code_sha256": "c5c4fa367b00b5448bf6cc120bd8011d0494bfdb56edd21662bb66339683470c",
        },
        "runtime_seconds": time.monotonic() - started,
    }
    atomic_json(RUN_DIR / "results.json", results)
    print(json.dumps(results["headline"], indent=2, sort_keys=True))
    return 0 if results["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
