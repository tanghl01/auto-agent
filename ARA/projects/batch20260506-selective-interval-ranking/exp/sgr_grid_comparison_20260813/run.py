from __future__ import annotations

import csv
import hashlib
import importlib.metadata
import importlib.util
import json
import math
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from statistics import NormalDist
from typing import Any, Iterable

import numpy as np
from scipy.stats import beta


SCHEMA_VERSION = "ara.sgr_grid_comparison.v1"
TRIALS_PER_BASE_CELL = 50_000
SIMULTANEOUS_ERROR = 0.05
TOLERANCE = 1.0e-12


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_csv(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    materialized = list(rows)
    if not materialized:
        raise ValueError(f"Refusing to write empty CSV: {path}")
    columns = list(materialized[0])
    if any(list(row) != columns for row in materialized):
        raise ValueError(f"CSV rows do not share one ordered schema: {path}")
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(materialized)


def load_python_module(path: Path) -> Any:
    specification = importlib.util.spec_from_file_location(
        "ara_adaptive_source_for_sgr", path
    )
    if specification is None or specification.loader is None:
        raise ImportError(f"Cannot load source module {path}")
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


def cp_upper_lookup(maximum_n: int, error_probability: float) -> np.ndarray:
    if not 0.0 < error_probability < 1.0:
        raise ValueError("error_probability must lie in (0,1)")
    lookup = np.ones((maximum_n + 1, maximum_n + 1), dtype=np.float64)
    for n in range(1, maximum_n + 1):
        lookup[n, 0] = -math.expm1(math.log(error_probability) / n)
        if n > 1:
            k = np.arange(1, n, dtype=np.int64)
            lookup[n, k] = beta.ppf(
                1.0 - error_probability,
                k.astype(np.float64) + 1.0,
                (n - k).astype(np.float64),
            )
    return np.clip(lookup, 0.0, 1.0)


def gather(matrix: np.ndarray, indices: np.ndarray) -> np.ndarray:
    return matrix[np.arange(matrix.shape[0]), indices]


def first_eligible(eligible: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    has_candidate = np.any(eligible, axis=1)
    index = np.argmax(eligible, axis=1).astype(np.int16)
    index[~has_candidate] = -1
    return has_candidate, index


def reconstruct_bonferroni(
    accepted_n: np.ndarray,
    errors_k: np.ndarray,
    targets: tuple[float, ...],
    alphas: tuple[float, ...],
    threshold_count: int,
) -> np.ndarray:
    output = np.zeros(
        (len(targets), len(alphas), len(accepted_n)), dtype=np.uint8
    )
    maximum_n = int(np.max(accepted_n))
    for alpha_position, alpha in enumerate(alphas):
        lookup = cp_upper_lookup(maximum_n, alpha / threshold_count)
        bounds = lookup[accepted_n, errors_k]
        for target_position, target in enumerate(targets):
            deploy, candidate = first_eligible(
                (accepted_n > 0) & (bounds <= target + TOLERANCE)
            )
            output[target_position, alpha_position] = np.where(
                deploy, candidate + 1, 0
            ).astype(np.uint8)
    return output


def run_grid_sgr(
    accepted_n: np.ndarray,
    errors_k: np.ndarray,
    targets: tuple[float, ...],
    alphas: tuple[float, ...],
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Run Algorithm-1 bisection semantics on a fixed ordered threshold grid.

    The original SGR procedure searches calibration examples sorted by confidence.
    This matched comparator instead searches the predeclared grid used by every
    other method in the benchmark. It retains the original ceil-midpoint update,
    strict risk test, and equal division of delta over ceil(log2(M)) visits.
    In an infeasible trial, action code zero records the vacuous abstention.
    """

    trial_count, threshold_count = accepted_n.shape
    visit_count = int(math.ceil(math.log2(threshold_count)))
    maximum_n = int(np.max(accepted_n))
    actions = np.zeros(
        (len(targets), len(alphas), trial_count), dtype=np.uint8
    )
    final_bounds = np.ones(
        (len(targets), len(alphas), trial_count), dtype=np.float64
    )
    visits = np.zeros(
        (len(targets), len(alphas), trial_count, visit_count), dtype=np.uint8
    )
    rows = np.arange(trial_count)
    for alpha_position, alpha in enumerate(alphas):
        lookup = cp_upper_lookup(maximum_n, alpha / visit_count)
        for target_position, target in enumerate(targets):
            lower = np.zeros(trial_count, dtype=np.int16)
            upper = np.full(trial_count, threshold_count - 1, dtype=np.int16)
            final_feasible = np.zeros(trial_count, dtype=bool)
            final_midpoint = np.zeros(trial_count, dtype=np.int16)
            final_bound = np.ones(trial_count, dtype=np.float64)
            for iteration in range(visit_count):
                midpoint = ((lower + upper + 1) // 2).astype(np.int16)
                n = accepted_n[rows, midpoint]
                k = errors_k[rows, midpoint]
                bound = lookup[n, k]
                feasible = (n > 0) & (bound < target)
                visits[
                    target_position, alpha_position, :, iteration
                ] = midpoint.astype(np.uint8)
                upper = np.where(feasible, midpoint, upper).astype(np.int16)
                lower = np.where(feasible, lower, midpoint).astype(np.int16)
                final_feasible = feasible
                final_midpoint = midpoint
                final_bound = bound
            actions[target_position, alpha_position] = np.where(
                final_feasible, final_midpoint + 1, 0
            ).astype(np.uint8)
            final_bounds[target_position, alpha_position] = final_bound
    return actions, final_bounds, visits


def action_utility(
    actions: np.ndarray, population_coverage: np.ndarray
) -> np.ndarray:
    deployed = actions > 0
    indices = np.maximum(actions.astype(np.int16) - 1, 0)
    return np.where(deployed, population_coverage[indices], 0.0)


def action_failure(
    actions: np.ndarray, population_risk: np.ndarray, target: float
) -> np.ndarray:
    deployed = actions > 0
    indices = np.maximum(actions.astype(np.int16) - 1, 0)
    return deployed & (population_risk[indices] > target + TOLERANCE)


def summarize_cell(
    *,
    scenario: str,
    calibration_size: int,
    target: float,
    alpha: float,
    method: str,
    actions: np.ndarray,
    population_coverage: np.ndarray,
    population_risk: np.ndarray,
    reference_actions: dict[str, np.ndarray],
    cp_one_sided_upper: Any,
    family_cell_count: int,
) -> dict[str, Any]:
    deployed = actions > 0
    failures = action_failure(actions, population_risk, target)
    utility = action_utility(actions, population_coverage)
    count = len(actions)
    failure_count = int(np.sum(failures))
    error_for_cell = SIMULTANEOUS_ERROR / family_cell_count
    failure_ucl = float(
        cp_one_sided_upper(failure_count, count, error_for_cell)
    )
    row: dict[str, Any] = {
        "scenario": scenario,
        "calibration_size": calibration_size,
        "target_risk": target,
        "alpha": alpha,
        "method": method,
        "trial_count": count,
        "risk_control_failure_count": failure_count,
        "risk_control_failure_probability": failure_count / count,
        "risk_control_failure_simultaneous_95_ucl": failure_ucl,
        "deployment_probability": float(np.mean(deployed)),
        "mean_utility": float(np.mean(utility)),
        "mean_utility_conditional_on_deployment": (
            float(np.mean(utility[deployed])) if np.any(deployed) else None
        ),
        "mean_deployed_threshold_index": (
            float(np.mean(actions[deployed].astype(np.float64) - 1.0))
            if np.any(deployed)
            else None
        ),
    }
    z = NormalDist().inv_cdf(
        1.0 - SIMULTANEOUS_ERROR / (2.0 * family_cell_count)
    )
    for reference_name, reference in reference_actions.items():
        difference = utility - action_utility(reference, population_coverage)
        standard_error = float(np.std(difference, ddof=1) / math.sqrt(count))
        mean_difference = float(np.mean(difference))
        row[f"paired_utility_gain_vs_{reference_name}"] = mean_difference
        row[f"paired_utility_gain_vs_{reference_name}_se"] = standard_error
        row[f"paired_utility_gain_vs_{reference_name}_simultaneous_95_lcl"] = (
            mean_difference - z * standard_error
        )
        row[f"paired_utility_gain_vs_{reference_name}_simultaneous_95_ucl"] = (
            mean_difference + z * standard_error
        )
    return row


def main() -> int:
    started_at = utc_now()
    timer = time.monotonic()
    output_dir = Path(__file__).resolve().parent
    project_root = output_dir.parents[1]
    exp_root = project_root / "exp"
    adaptive_source_path = (
        exp_root / "revrun_20260724_161621_r02_task_02" / "run.py"
    )
    prior_protocol_path = (
        exp_root / "revrun_20260724_161621_r01_task_02" / "protocol.json"
    )
    scenario_table_path = (
        exp_root
        / "revrun_20260724_161621_r01_task_02"
        / "synthetic_probability_tables.csv"
    )
    prior_counts_path = (
        exp_root
        / "revrun_20260724_161621_r01_task_02"
        / "paired_fixed_threshold.npz"
    )
    adaptive_actions_path = (
        exp_root
        / "revrun_20260724_161621_r02_task_02"
        / "adaptive_paired_trials.npz"
    )
    holm_actions_path = exp_root / "holm_stepdown_20260725" / "holm_paired_actions.npz"
    input_paths = {
        "adaptive_source": adaptive_source_path,
        "prior_protocol": prior_protocol_path,
        "scenario_table": scenario_table_path,
        "prior_counts": prior_counts_path,
        "adaptive_actions": adaptive_actions_path,
        "holm_actions": holm_actions_path,
    }
    for label, path in input_paths.items():
        if not path.is_file():
            raise FileNotFoundError(f"Missing {label}: {path}")

    source = load_python_module(adaptive_source_path)
    protocol, configuration = source.load_protocol_configuration(
        prior_protocol_path
    )
    thresholds = np.asarray(configuration["thresholds"], dtype=np.float64)
    calibration_sizes = tuple(
        int(value) for value in configuration["calibration_sizes"]
    )
    targets = tuple(float(value) for value in configuration["risk_targets"])
    alphas = tuple(float(value) for value in configuration["alphas"])
    master_seed = int(configuration["master_seed"])
    (
        scenario_names,
        score_arrays,
        mass_arrays,
        error_arrays,
        population_coverage,
        population_risk,
        scenario_validation,
    ) = source.load_scenarios(scenario_table_path, protocol, thresholds)
    prior_draws, prior_draw_validation = source.load_prior_draws(
        prior_counts_path, scenario_names, calibration_sizes, thresholds
    )

    base_shape = (
        len(scenario_names),
        len(calibration_sizes),
        TRIALS_PER_BASE_CELL,
        len(thresholds),
    )
    accepted_n = np.zeros(base_shape, dtype=np.uint16)
    errors_k = np.zeros(base_shape, dtype=np.uint16)
    for scenario_position in range(len(scenario_names)):
        for size_position, calibration_size in enumerate(calibration_sizes):
            prior = prior_draws[(scenario_position, size_position)]
            additional_count = TRIALS_PER_BASE_CELL - len(prior["full_n"])
            additional = source.generate_additional_draws(
                scenario_position,
                size_position,
                calibration_size,
                additional_count,
                score_arrays[scenario_position],
                mass_arrays[scenario_position],
                error_arrays[scenario_position],
                thresholds,
                master_seed,
            )
            combined = source.combine_draws(prior, additional)
            accepted_n[scenario_position, size_position] = combined["full_n"]
            errors_k[scenario_position, size_position] = combined["full_k"]

    with np.load(adaptive_actions_path, allow_pickle=False) as archive:
        archived_method_names = [
            str(value) for value in np.asarray(archive["method_names"]).tolist()
        ]
        bonferroni_position = archived_method_names.index(
            "bonferroni_clopper_pearson"
        )
        archived_bonferroni = np.asarray(
            archive["utility_action_code"], dtype=np.uint8
        )[:, :, :, :, bonferroni_position, :]
        archived_coverage = np.asarray(
            archive["population_coverage"], dtype=np.float64
        )
        archived_risk = np.asarray(
            archive["population_true_risk"], dtype=np.float64
        )
    if not np.array_equal(archived_coverage, population_coverage):
        raise AssertionError("Population coverage changed from adaptive archive")
    if not np.array_equal(archived_risk, population_risk):
        raise AssertionError("Population risk changed from adaptive archive")
    with np.load(holm_actions_path, allow_pickle=False) as archive:
        holm_actions = np.asarray(archive["action_code"], dtype=np.uint8)
        if [str(value) for value in archive["scenario_names"].tolist()] != scenario_names:
            raise AssertionError("Holm scenario order changed")

    sgr_actions = np.zeros_like(holm_actions)
    sgr_final_bounds = np.ones_like(holm_actions, dtype=np.float64)
    visit_count = int(math.ceil(math.log2(len(thresholds))))
    sgr_visits = np.zeros(holm_actions.shape + (visit_count,), dtype=np.uint8)
    reconstructed_bonferroni = np.zeros_like(holm_actions)
    for scenario_position in range(len(scenario_names)):
        for size_position in range(len(calibration_sizes)):
            n = accepted_n[scenario_position, size_position]
            k = errors_k[scenario_position, size_position]
            reconstructed_bonferroni[
                scenario_position, size_position
            ] = reconstruct_bonferroni(
                n, k, targets, alphas, len(thresholds)
            )
            actions, bounds, visits = run_grid_sgr(n, k, targets, alphas)
            sgr_actions[scenario_position, size_position] = actions
            sgr_final_bounds[scenario_position, size_position] = bounds
            sgr_visits[scenario_position, size_position] = visits

    bonferroni_mismatch_count = int(
        np.sum(reconstructed_bonferroni != archived_bonferroni)
    )
    if bonferroni_mismatch_count:
        raise AssertionError(
            f"Bonferroni reconstruction has {bonferroni_mismatch_count} mismatches"
        )

    cell_rows: list[dict[str, Any]] = []
    visit_rows: list[dict[str, Any]] = []
    reporting_cell_count = (
        len(scenario_names)
        * len(calibration_sizes)
        * len(targets)
        * len(alphas)
    )
    family_cell_count = reporting_cell_count * 3
    methods = (
        ("sgr_grid_matched", sgr_actions),
        ("bonferroni_clopper_pearson", reconstructed_bonferroni),
        ("holm_exact_binomial", holm_actions),
    )
    for scenario_position, scenario in enumerate(scenario_names):
        for size_position, calibration_size in enumerate(calibration_sizes):
            for target_position, target in enumerate(targets):
                for alpha_position, alpha in enumerate(alphas):
                    references = {
                        "bonferroni": reconstructed_bonferroni[
                            scenario_position,
                            size_position,
                            target_position,
                            alpha_position,
                        ],
                        "holm": holm_actions[
                            scenario_position,
                            size_position,
                            target_position,
                            alpha_position,
                        ],
                    }
                    for method_name, method_actions in methods:
                        cell_rows.append(
                            summarize_cell(
                                scenario=scenario,
                                calibration_size=calibration_size,
                                target=target,
                                alpha=alpha,
                                method=method_name,
                                actions=method_actions[
                                    scenario_position,
                                    size_position,
                                    target_position,
                                    alpha_position,
                                ],
                                population_coverage=population_coverage[
                                    scenario_position
                                ],
                                population_risk=population_risk[scenario_position],
                                reference_actions=references,
                                cp_one_sided_upper=(
                                    source.clopper_pearson_one_sided_upper
                                ),
                                family_cell_count=family_cell_count,
                            )
                        )
                    visits = sgr_visits[
                        scenario_position,
                        size_position,
                        target_position,
                        alpha_position,
                    ]
                    for iteration in range(visit_count):
                        counts = np.bincount(
                            visits[:, iteration].astype(np.int64),
                            minlength=len(thresholds),
                        )
                        for threshold_position, count in enumerate(counts):
                            if count:
                                visit_rows.append(
                                    {
                                        "scenario": scenario,
                                        "calibration_size": calibration_size,
                                        "target_risk": target,
                                        "alpha": alpha,
                                        "iteration": iteration + 1,
                                        "threshold_index": threshold_position,
                                        "threshold": float(
                                            thresholds[threshold_position]
                                        ),
                                        "visit_count": int(count),
                                    }
                                )

    cell_results_path = output_dir / "sgr_comparison_cells.csv"
    visit_results_path = output_dir / "sgr_visit_frequencies.csv"
    write_csv(cell_results_path, cell_rows)
    write_csv(visit_results_path, visit_rows)
    paired_counts_path = output_dir / "paired_threshold_counts_50000.npz"
    np.savez_compressed(
        paired_counts_path,
        schema_version=np.asarray(SCHEMA_VERSION),
        scenario_names=np.asarray(scenario_names),
        calibration_sizes=np.asarray(calibration_sizes, dtype=np.uint16),
        thresholds=thresholds,
        population_coverage=population_coverage,
        population_true_risk=population_risk,
        accepted_n=accepted_n,
        errors_k=errors_k,
    )
    actions_path = output_dir / "sgr_paired_actions.npz"
    np.savez_compressed(
        actions_path,
        schema_version=np.asarray(SCHEMA_VERSION),
        scenario_names=np.asarray(scenario_names),
        calibration_sizes=np.asarray(calibration_sizes, dtype=np.uint16),
        risk_targets=np.asarray(targets),
        alphas=np.asarray(alphas),
        thresholds=thresholds,
        sgr_action_code=sgr_actions,
        sgr_final_bound=sgr_final_bounds,
        sgr_visited_threshold_index=sgr_visits,
        bonferroni_action_code=reconstructed_bonferroni,
        holm_action_code=holm_actions,
    )

    method_summaries: dict[str, Any] = {}
    for method_name, _ in methods:
        selected = [row for row in cell_rows if row["method"] == method_name]
        method_summaries[method_name] = {
            "maximum_risk_control_failure_probability": max(
                row["risk_control_failure_probability"] for row in selected
            ),
            "maximum_risk_control_failure_simultaneous_95_ucl": max(
                row["risk_control_failure_simultaneous_95_ucl"]
                for row in selected
            ),
            "mean_deployment_probability_across_cells": float(
                np.mean([row["deployment_probability"] for row in selected])
            ),
            "mean_utility_across_cells": float(
                np.mean([row["mean_utility"] for row in selected])
            ),
        }
    sgr_rows = [row for row in cell_rows if row["method"] == "sgr_grid_matched"]
    result = {
        "schema_version": SCHEMA_VERSION,
        "created_at_utc": utc_now(),
        "started_at_utc": started_at,
        "runtime_seconds": time.monotonic() - timer,
        "design": {
            "scenario_count": len(scenario_names),
            "calibration_sizes": list(calibration_sizes),
            "risk_targets": list(targets),
            "alphas": list(alphas),
            "threshold_count": len(thresholds),
            "sgr_visits_per_trial": visit_count,
            "trials_per_base_cell": TRIALS_PER_BASE_CELL,
            "reporting_cell_count": reporting_cell_count,
            "paired_method_trial_outcomes": reporting_cell_count
            * TRIALS_PER_BASE_CELL,
        },
        "method": {
            "name": "fixed-grid matched Selection with Guaranteed Risk",
            "literature_anchor": {
                "authors": "Geifman and El-Yaniv",
                "title": "Selective Classification for Deep Neural Networks",
                "venue": "NeurIPS 2017",
                "algorithm": "Algorithm 1",
                "url": "https://papers.neurips.cc/paper_files/paper/2017/hash/4a8423d5e91fda00bb7e46540e2b0cf1-Abstract.html",
            },
            "adaptation": (
                "The ordered search domain is the common predeclared 21-threshold "
                "grid rather than the m sample confidence values. The implementation "
                "uses ceil-midpoint binary search, five visits, strict b<r updates, "
                "and one-sided Clopper-Pearson error alpha/5 per visit."
            ),
            "infeasible_behavior": "abstain with zero utility",
        },
        "key_metrics": {
            "by_method": method_summaries,
            "sgr_cells_with_positive_mean_utility_gain_vs_bonferroni": sum(
                row["paired_utility_gain_vs_bonferroni"] > 0.0
                for row in sgr_rows
            ),
            "sgr_cells_with_negative_mean_utility_gain_vs_bonferroni": sum(
                row["paired_utility_gain_vs_bonferroni"] < 0.0
                for row in sgr_rows
            ),
            "sgr_cells_with_positive_mean_utility_gain_vs_holm": sum(
                row["paired_utility_gain_vs_holm"] > 0.0 for row in sgr_rows
            ),
            "sgr_cells_with_negative_mean_utility_gain_vs_holm": sum(
                row["paired_utility_gain_vs_holm"] < 0.0 for row in sgr_rows
            ),
            "maximum_sgr_mean_utility_gain_vs_bonferroni": max(
                row["paired_utility_gain_vs_bonferroni"] for row in sgr_rows
            ),
            "minimum_sgr_mean_utility_gain_vs_bonferroni": min(
                row["paired_utility_gain_vs_bonferroni"] for row in sgr_rows
            ),
            "maximum_sgr_mean_utility_gain_vs_holm": max(
                row["paired_utility_gain_vs_holm"] for row in sgr_rows
            ),
            "minimum_sgr_mean_utility_gain_vs_holm": min(
                row["paired_utility_gain_vs_holm"] for row in sgr_rows
            ),
        },
        "validation": {
            "bonferroni_reconstruction_mismatch_count": bonferroni_mismatch_count,
            "full_counts_equal_split_regeneration": True,
            "all_sgr_paths_have_exactly_five_visits": visit_count == 5,
            "no_sgr_deployment_with_final_bound_at_or_above_target": all(
                not np.any(
                    (sgr_actions[:, :, target_position, alpha_position] > 0)
                    & (
                        sgr_final_bounds[:, :, target_position, alpha_position]
                        >= target
                    )
                )
                for target_position, target in enumerate(targets)
                for alpha_position in range(len(alphas))
            ),
            "accepted_counts_are_nested": bool(
                np.all(np.diff(accepted_n.astype(np.int32), axis=-1) <= 0)
            ),
            "errors_do_not_exceed_accepted": bool(np.all(errors_k <= accepted_n)),
        },
        "provenance": {
            label: {
                "path": str(path.relative_to(project_root)),
                "sha256": sha256(path),
            }
            for label, path in input_paths.items()
        },
        "outputs": {
            path.name: {"sha256": sha256(path), "bytes": path.stat().st_size}
            for path in (
                cell_results_path,
                visit_results_path,
                paired_counts_path,
                actions_path,
            )
        },
        "source_validations": {
            "scenario": scenario_validation,
            "prior_draws": prior_draw_validation,
        },
        "environment": {
            "python": platform.python_version(),
            "numpy": importlib.metadata.version("numpy"),
            "scipy": importlib.metadata.version("scipy"),
            "platform": platform.platform(),
            "executable": Path(sys.executable).name,
        },
    }
    results_path = output_dir / "results.json"
    with results_path.open("w", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(json.dumps(result["key_metrics"], indent=2, sort_keys=True))
    print(f"runtime_seconds={result['runtime_seconds']:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
