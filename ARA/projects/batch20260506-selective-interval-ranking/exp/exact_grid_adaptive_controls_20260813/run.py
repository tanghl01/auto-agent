from __future__ import annotations

import copy
import csv
import hashlib
import importlib.util
import json
import math
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from scipy.stats import binom


SCHEMA_VERSION = "ara.exact_grid_adaptive_controls.v1"
TRIALS_PER_BASE_CELL = 50_000
GRID_DENOMINATOR = 20
TOLERANCE = 1.0e-12

RUN_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = RUN_DIR.parents[1]
EXP_ROOT = PROJECT_ROOT / "exp"
ADAPTIVE_SOURCE = (
    EXP_ROOT / "revrun_20260724_161621_r02_task_02" / "run.py"
)
PROTOCOL_PATH = (
    EXP_ROOT / "revrun_20260724_161621_r01_task_02" / "protocol.json"
)
SCENARIO_TABLE = (
    EXP_ROOT
    / "revrun_20260724_161621_r01_task_02"
    / "synthetic_probability_tables.csv"
)
SGR_SOURCE = EXP_ROOT / "sgr_grid_comparison_20260813" / "run.py"
ORDERED_SOURCE = EXP_ROOT / "adaptive_selection_audit_20260725" / "run.py"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_module(name: str, path: Path) -> Any:
    specification = importlib.util.spec_from_file_location(name, path)
    if specification is None or specification.loader is None:
        raise ImportError(f"Cannot import {path}")
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


def exact_draws(
    *,
    scenario_position: int,
    size_position: int,
    calibration_size: int,
    masses: np.ndarray,
    error_probabilities: np.ndarray,
    master_seed: int,
) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    """Generate fresh score-bin draws and aggregate by exact integer index."""

    search_size = calibration_size // 2
    validation_size = calibration_size - search_size
    rng = np.random.default_rng(
        np.random.SeedSequence(
            [
                master_seed,
                4_201,
                scenario_position,
                size_position,
                calibration_size,
                TRIALS_PER_BASE_CELL,
            ]
        )
    )
    search_bin_n = rng.multinomial(
        search_size, masses, size=TRIALS_PER_BASE_CELL
    ).astype(np.uint16)
    search_bin_k = rng.binomial(
        search_bin_n, error_probabilities[None, :]
    ).astype(np.uint16)
    validation_bin_n = rng.multinomial(
        validation_size, masses, size=TRIALS_PER_BASE_CELL
    ).astype(np.uint16)
    validation_bin_k = rng.binomial(
        validation_bin_n, error_probabilities[None, :]
    ).astype(np.uint16)

    def inclusive_upper_tail(values: np.ndarray) -> np.ndarray:
        return np.cumsum(
            values[:, ::-1].astype(np.uint32), axis=1
        )[:, ::-1].astype(np.uint16)

    search_n = inclusive_upper_tail(search_bin_n)
    search_k = inclusive_upper_tail(search_bin_k)
    validation_n = inclusive_upper_tail(validation_bin_n)
    validation_k = inclusive_upper_tail(validation_bin_k)
    draws = {
        "full_n": (search_n + validation_n).astype(np.uint16),
        "full_k": (search_k + validation_k).astype(np.uint16),
        "search_n": search_n,
        "search_k": search_k,
        "validation_n": validation_n,
        "validation_k": validation_k,
    }
    bins = {
        "full_bin_n": (search_bin_n + validation_bin_n).astype(np.uint16),
        "full_bin_k": (search_bin_k + validation_bin_k).astype(np.uint16),
        "search_bin_n": search_bin_n,
        "search_bin_k": search_bin_k,
        "validation_bin_n": validation_bin_n,
        "validation_bin_k": validation_bin_k,
    }
    return draws, bins


def p_values(n: np.ndarray, k: np.ndarray, target: float) -> np.ndarray:
    values = np.asarray(binom.cdf(k, n, target), dtype=np.float64)
    values[n == 0] = 1.0
    return values


def action_from_rejections(rejected: np.ndarray) -> np.ndarray:
    has_candidate = np.any(rejected, axis=1)
    candidate = np.argmax(rejected, axis=1).astype(np.int16)
    return np.where(has_candidate, candidate + 1, 0).astype(np.uint8)


def utility(actions: np.ndarray, population_coverage: np.ndarray) -> np.ndarray:
    deployed = actions > 0
    index = np.maximum(actions.astype(np.int16) - 1, 0)
    return np.where(deployed, population_coverage[index], 0.0)


def main() -> int:
    started_at = utc_now()
    timer = time.monotonic()
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    os.chdir(RUN_DIR)

    source = load_module("exact_grid_adaptive_source", ADAPTIVE_SOURCE)
    sgr = load_module("exact_grid_sgr_source", SGR_SOURCE)
    ordered = load_module("exact_grid_ordered_source", ORDERED_SOURCE)
    original_load_configuration = source.load_protocol_configuration
    original_load_scenarios = source.load_scenarios
    state: dict[str, Any] = {}

    def load_exact_configuration(path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
        protocol, configuration = original_load_configuration(path)
        protocol = copy.deepcopy(protocol)
        configuration = copy.deepcopy(configuration)
        configuration["thresholds"] = [
            index / GRID_DENOMINATOR for index in range(GRID_DENOMINATOR + 1)
        ]
        configuration["threshold_count_M"] = GRID_DENOMINATOR + 1
        protocol["configuration"] = configuration
        return protocol, configuration

    def load_exact_scenarios(
        path: Path,
        protocol: dict[str, Any],
        thresholds: np.ndarray,
    ) -> tuple[Any, ...]:
        sanitized = copy.deepcopy(protocol)
        declared = sanitized.get("population_risk")
        if isinstance(declared, dict):
            sanitized["population_risk"] = {
                "scenario_names": declared.get("scenario_names", [])
            }
        result = original_load_scenarios(path, sanitized, thresholds)
        scenario_names, scores, masses, errors = result[:4]
        canonical = np.asarray(
            [index / GRID_DENOMINATOR for index in range(GRID_DENOMINATOR + 1)],
            dtype=np.float64,
        )
        if any(not np.array_equal(values, canonical) for values in scores):
            raise AssertionError("Scenario support does not equal the canonical grid")
        state.update(
            scenario_names=scenario_names,
            masses=masses,
            errors=errors,
            population_coverage=result[4],
            population_risk=result[5],
            thresholds=canonical,
        )
        return result

    def load_fresh_exact_draws(
        unused_path: Path,
        scenario_names: list[str],
        calibration_sizes: tuple[int, ...],
        thresholds: np.ndarray,
    ) -> tuple[dict[tuple[int, int], dict[str, np.ndarray]], dict[str, Any]]:
        del unused_path
        if scenario_names != state["scenario_names"]:
            raise AssertionError("Scenario order changed before generation")
        protocol, configuration = load_exact_configuration(PROTOCOL_PATH)
        del protocol
        master_seed = int(configuration["master_seed"])
        draws_by_cell: dict[tuple[int, int], dict[str, np.ndarray]] = {}
        bins_by_cell: dict[tuple[int, int], dict[str, np.ndarray]] = {}
        for scenario_position in range(len(scenario_names)):
            for size_position, calibration_size in enumerate(calibration_sizes):
                draws, bins = exact_draws(
                    scenario_position=scenario_position,
                    size_position=size_position,
                    calibration_size=int(calibration_size),
                    masses=state["masses"][scenario_position],
                    error_probabilities=state["errors"][scenario_position],
                    master_seed=master_seed,
                )
                draws_by_cell[(scenario_position, size_position)] = draws
                bins_by_cell[(scenario_position, size_position)] = bins
        state["draws"] = draws_by_cell
        state["bins"] = bins_by_cell
        return draws_by_cell, {
            "base_cell_count": len(draws_by_cell),
            "minimum_reused_trials_per_base_cell": 0,
            "maximum_reused_trials_per_base_cell": 0,
            "fresh_exact_trials_per_base_cell": TRIALS_PER_BASE_CELL,
            "archived_paired_counts_used": False,
            "aggregation": "reverse cumulative sum over integer score-bin indices",
        }

    source.load_protocol_configuration = load_exact_configuration
    source.load_scenarios = load_exact_scenarios
    source.load_prior_draws = load_fresh_exact_draws

    return_code = int(source.main())
    if return_code != 0:
        raise RuntimeError(f"Canonical adaptive engine failed with {return_code}")

    scenario_names = state["scenario_names"]
    thresholds = state["thresholds"]
    population_coverage = state["population_coverage"]
    population_risk = state["population_risk"]
    protocol, configuration = load_exact_configuration(PROTOCOL_PATH)
    del protocol
    calibration_sizes = tuple(int(value) for value in configuration["calibration_sizes"])
    targets = tuple(float(value) for value in configuration["risk_targets"])
    alphas = tuple(float(value) for value in configuration["alphas"])

    base_shape = (
        len(scenario_names),
        len(calibration_sizes),
        TRIALS_PER_BASE_CELL,
        len(thresholds),
    )
    aggregate: dict[str, np.ndarray] = {
        name: np.zeros(base_shape, dtype=np.uint16)
        for name in (
            "full_n",
            "full_k",
            "search_n",
            "search_k",
            "validation_n",
            "validation_k",
            "full_bin_n",
            "full_bin_k",
            "search_bin_n",
            "search_bin_k",
            "validation_bin_n",
            "validation_bin_k",
        )
    }
    for scenario_position in range(len(scenario_names)):
        for size_position in range(len(calibration_sizes)):
            key = (scenario_position, size_position)
            for name, values in state["draws"][key].items():
                aggregate[name][scenario_position, size_position] = values
            for name, values in state["bins"][key].items():
                aggregate[name][scenario_position, size_position] = values

    counts_path = RUN_DIR / "exact_grid_counts_50000.npz"
    np.savez_compressed(
        counts_path,
        schema_version=np.asarray(SCHEMA_VERSION),
        scenario_names=np.asarray(scenario_names),
        calibration_sizes=np.asarray(calibration_sizes, dtype=np.uint16),
        threshold_units=np.arange(len(thresholds), dtype=np.uint8),
        grid_denominator=np.asarray(GRID_DENOMINATOR, dtype=np.uint8),
        thresholds=thresholds,
        population_coverage=population_coverage,
        population_true_risk=population_risk,
        **aggregate,
    )

    with np.load(RUN_DIR / "adaptive_paired_trials.npz", allow_pickle=False) as archive:
        core_method_names = [str(value) for value in archive["method_names"].tolist()]
        core_actions = np.asarray(archive["utility_action_code"], dtype=np.uint8)
    bonferroni_position = core_method_names.index("bonferroni_clopper_pearson")
    core_bonferroni = core_actions[:, :, :, :, bonferroni_position]

    comparator_shape = (
        len(scenario_names),
        len(calibration_sizes),
        len(targets),
        len(alphas),
        TRIALS_PER_BASE_CELL,
    )
    bonferroni = np.zeros(comparator_shape, dtype=np.uint8)
    holm = np.zeros(comparator_shape, dtype=np.uint8)
    narrow_sequence = np.zeros(comparator_shape, dtype=np.uint8)
    pilot_sequence = np.zeros(comparator_shape, dtype=np.uint8)
    sgr_actions = np.zeros(comparator_shape, dtype=np.uint8)
    visit_count = int(math.ceil(math.log2(len(thresholds))))
    sgr_bounds = np.ones(comparator_shape, dtype=np.float64)
    sgr_visits = np.zeros(comparator_shape + (visit_count,), dtype=np.uint8)

    for scenario_position in range(len(scenario_names)):
        for size_position in range(len(calibration_sizes)):
            n = aggregate["full_n"][scenario_position, size_position]
            k = aggregate["full_k"][scenario_position, size_position]
            search_n = aggregate["search_n"][scenario_position, size_position]
            search_k = aggregate["search_k"][scenario_position, size_position]
            validation_n = aggregate["validation_n"][scenario_position, size_position]
            validation_k = aggregate["validation_k"][scenario_position, size_position]
            bonferroni[scenario_position, size_position] = sgr.reconstruct_bonferroni(
                n, k, targets, alphas, len(thresholds)
            )
            actions, bounds, visits = sgr.run_grid_sgr(n, k, targets, alphas)
            sgr_actions[scenario_position, size_position] = actions
            sgr_bounds[scenario_position, size_position] = bounds
            sgr_visits[scenario_position, size_position] = visits
            for target_position, target in enumerate(targets):
                full_p = p_values(n, k, target)
                pilot_p = p_values(search_n, search_k, target)
                validation_p = p_values(validation_n, validation_k, target)
                pilot_order = np.argsort(pilot_p, axis=1, kind="stable")
                for alpha_position, alpha in enumerate(alphas):
                    holm_rejected = ordered.holm_rejections(full_p, alpha)
                    holm[scenario_position, size_position, target_position, alpha_position] = action_from_rejections(holm_rejected)
                    high_to_low = np.arange(len(thresholds) - 1, -1, -1)
                    narrow_rejected = ordered.ordered_fixed_sequence_rejections(
                        full_p, high_to_low, alpha
                    )
                    narrow_sequence[
                        scenario_position, size_position, target_position, alpha_position
                    ] = action_from_rejections(narrow_rejected)
                    pilot_rejected = ordered.ordered_fixed_sequence_rejections(
                        validation_p, pilot_order, alpha
                    )
                    pilot_sequence[
                        scenario_position, size_position, target_position, alpha_position
                    ] = action_from_rejections(pilot_rejected)

    if not np.array_equal(bonferroni, core_bonferroni):
        mismatch = int(np.sum(bonferroni != core_bonferroni))
        raise AssertionError(f"Exact Bonferroni reconstruction mismatch: {mismatch}")

    comparator_actions = {
        "bonferroni_clopper_pearson": bonferroni,
        "holm_exact_binomial": holm,
        "fixed_sequence_high_to_low": narrow_sequence,
        "pilot_ordered_fixed_sequence": pilot_sequence,
        "sgr_grid_matched_heuristic": sgr_actions,
    }
    guarantee = {
        "bonferroni_clopper_pearson": "strong_fwer",
        "holm_exact_binomial": "strong_fwer",
        "fixed_sequence_high_to_low": "strong_fwer",
        "pilot_ordered_fixed_sequence": "strong_fwer_conditional_on_pilot",
        "sgr_grid_matched_heuristic": "none_for_this_adapted_grid_path",
    }
    cell_rows: list[dict[str, Any]] = []
    family_cell_count = 36 * len(comparator_actions)
    for scenario_position, scenario in enumerate(scenario_names):
        for size_position, calibration_size in enumerate(calibration_sizes):
            for target_position, target in enumerate(targets):
                for alpha_position, alpha in enumerate(alphas):
                    references = {
                        "bonferroni": bonferroni[
                            scenario_position, size_position, target_position, alpha_position
                        ],
                        "holm": holm[
                            scenario_position, size_position, target_position, alpha_position
                        ],
                    }
                    for method, method_actions in comparator_actions.items():
                        row = sgr.summarize_cell(
                            scenario=scenario,
                            calibration_size=calibration_size,
                            target=target,
                            alpha=alpha,
                            method=method,
                            actions=method_actions[
                                scenario_position,
                                size_position,
                                target_position,
                                alpha_position,
                            ],
                            population_coverage=population_coverage[scenario_position],
                            population_risk=population_risk[scenario_position],
                            reference_actions=references,
                            cp_one_sided_upper=source.clopper_pearson_one_sided_upper,
                            family_cell_count=family_cell_count,
                        )
                        row["finite_sample_control"] = guarantee[method]
                        row["failure_rate_interpretation"] = (
                            "empirical_only_no_guarantee"
                            if method == "sgr_grid_matched_heuristic"
                            else "monte_carlo_check_of_proved_control"
                        )
                        cell_rows.append(row)

    comparison_path = RUN_DIR / "exact_grid_comparison_cells.csv"
    source.write_csv(comparison_path, cell_rows)
    actions_path = RUN_DIR / "exact_grid_comparator_actions.npz"
    np.savez_compressed(
        actions_path,
        schema_version=np.asarray(SCHEMA_VERSION),
        scenario_names=np.asarray(scenario_names),
        calibration_sizes=np.asarray(calibration_sizes, dtype=np.uint16),
        risk_targets=np.asarray(targets),
        alphas=np.asarray(alphas),
        threshold_units=np.arange(len(thresholds), dtype=np.uint8),
        method_names=np.asarray(list(comparator_actions)),
        action_code=np.stack(list(comparator_actions.values()), axis=4),
        sgr_final_bound=sgr_bounds,
        sgr_visited_threshold_index=sgr_visits,
    )

    tied_position = scenario_names.index("heavily_tied_scores")
    distinct_indices = np.flatnonzero(state["masses"][tied_position] > 0.0)
    tied_rows: list[dict[str, Any]] = []
    for family_name, indices in (
        ("full_21_grid", np.arange(len(thresholds))),
        ("population_distinct_sets", distinct_indices),
    ):
        utility_by_method = {"bonferroni": [], "holm": []}
        for size_position in range(len(calibration_sizes)):
            n = aggregate["full_n"][tied_position, size_position][:, indices]
            k = aggregate["full_k"][tied_position, size_position][:, indices]
            for target in targets:
                values = p_values(n, k, target)
                for alpha in alphas:
                    local_lookup = sgr.cp_upper_lookup(int(np.max(n)), alpha / len(indices))
                    local_bounds = local_lookup[n, k]
                    has = np.any((n > 0) & (local_bounds <= target + TOLERANCE), axis=1)
                    candidate = np.argmax((n > 0) & (local_bounds <= target + TOLERANCE), axis=1)
                    bonf_action = np.where(has, indices[candidate] + 1, 0).astype(np.uint8)
                    rejected = ordered.holm_rejections(values, alpha)
                    has_holm = np.any(rejected, axis=1)
                    candidate_holm = np.argmax(rejected, axis=1)
                    holm_action = np.where(
                        has_holm, indices[candidate_holm] + 1, 0
                    ).astype(np.uint8)
                    utility_by_method["bonferroni"].append(
                        utility(bonf_action, population_coverage[tied_position])
                    )
                    utility_by_method["holm"].append(
                        utility(holm_action, population_coverage[tied_position])
                    )
        for method, values in utility_by_method.items():
            tied_rows.append(
                {
                    "family": family_name,
                    "hypothesis_count": len(indices),
                    "threshold_units": ";".join(str(int(value)) for value in indices),
                    "method": method,
                    "mean_utility_equal_cell": float(
                        np.mean([np.mean(value) for value in values])
                    ),
                }
            )
    tied_path = RUN_DIR / "tied_grid_deduplication.csv"
    source.write_csv(tied_path, tied_rows)

    method_summaries: dict[str, Any] = {}
    for method in comparator_actions:
        rows = [row for row in cell_rows if row["method"] == method]
        method_summaries[method] = {
            "finite_sample_control": guarantee[method],
            "maximum_empirical_failure_probability": max(
                row["risk_control_failure_probability"] for row in rows
            ),
            "maximum_simultaneous_failure_ucl": max(
                row["risk_control_failure_simultaneous_95_ucl"] for row in rows
            ),
            "mean_deployment_probability_equal_cell": float(
                np.mean([row["deployment_probability"] for row in rows])
            ),
            "mean_utility_equal_cell": float(
                np.mean([row["mean_utility"] for row in rows])
            ),
        }

    protocols_path = RUN_DIR / "adaptive_method_protocols.json"
    protocols = json.loads(protocols_path.read_text(encoding="utf-8"))
    protocols["paired_randomness"]["reused_saved_trials_per_base_cell"] = 0
    protocols["paired_randomness"]["new_trials_per_base_cell"] = TRIALS_PER_BASE_CELL
    protocols["paired_randomness"]["fresh_exact_integer_grid_generation"] = True
    protocols["common_conventions"]["threshold_representation"] = (
        "integer units 0,...,20 with displayed threshold equal to units/20"
    )
    protocols["common_conventions"]["equality_bin_inclusion"] = (
        "accepted count at unit j is reverse cumulative bin count including bin j"
    )
    protocols["simulation_checks"][
        "minimum_reused_trials_per_base_cell"
    ] = 0
    protocols["simulation_checks"][
        "maximum_reused_trials_per_base_cell"
    ] = 0
    protocols["simulation_checks"][
        "minimum_new_trials_per_base_cell"
    ] = TRIALS_PER_BASE_CELL
    protocols["simulation_checks"][
        "maximum_new_trials_per_base_cell"
    ] = TRIALS_PER_BASE_CELL
    protocols["source_conformance"]["prior_draw_audit"] = {
        "base_cell_count": len(scenario_names) * len(calibration_sizes),
        "minimum_reused_trials_per_base_cell": 0,
        "maximum_reused_trials_per_base_cell": 0,
        "fresh_exact_trials_per_base_cell": TRIALS_PER_BASE_CELL,
        "archived_paired_counts_used": False,
        "aggregation": "reverse cumulative sum over integer score-bin indices",
    }
    protocols.get("runtime", {}).pop("python_executable", None)
    source.write_json(protocols_path, protocols)

    results_path = RUN_DIR / "results.json"
    results = json.loads(results_path.read_text(encoding="utf-8"))
    results["schema_version"] = SCHEMA_VERSION
    results["exact_grid_semantics"] = {
        "threshold_units": list(range(len(thresholds))),
        "grid_denominator": GRID_DENOMINATOR,
        "inclusive_tie_rule": "accept score-bin unit >= threshold unit",
        "fresh_trials_per_base_cell": TRIALS_PER_BASE_CELL,
        "archived_floating_point_counts_used": False,
        "scenario_support_matches_threshold_units": True,
        "sgr_status": (
            "empirical label-adaptive heuristic; alpha/5 endpoints do not establish "
            "familywise control for this altered fixed-grid path"
        ),
    }
    results["exact_comparator_summaries"] = method_summaries
    results["tied_grid_deduplication"] = tied_rows
    results["checks"]["minimum_reused_trials_per_base_cell"] = 0
    results["checks"]["maximum_reused_trials_per_base_cell"] = 0
    results["checks"][
        "minimum_new_trials_per_base_cell"
    ] = TRIALS_PER_BASE_CELL
    results["checks"][
        "maximum_new_trials_per_base_cell"
    ] = TRIALS_PER_BASE_CELL
    results["key_metrics"]["reused_saved_calibration_draws"] = 0
    results["key_metrics"]["new_calibration_draws"] = (
        len(scenario_names)
        * len(calibration_sizes)
        * TRIALS_PER_BASE_CELL
    )
    for stale_name in (
        "prior_paired_trials",
        "prior_adaptive_summary",
        "prior_real_proxy",
    ):
        results["source_artifacts"].pop(stale_name, None)
    results.get("runtime", {}).pop("python_executable", None)
    results["started_at"] = started_at
    results["finished_at"] = utc_now()
    results["elapsed_seconds"] = time.monotonic() - timer
    extra_paths = (counts_path, comparison_path, actions_path, tied_path, protocols_path)
    for path in extra_paths:
        results.setdefault("artifacts", {})[path.name] = {
            "path": path.name,
            "sha256": sha256(path),
            "size_bytes": path.stat().st_size,
        }
    source.write_json(results_path, results)
    print(
        json.dumps(
            {
                "status": "success",
                "results": str(results_path),
                "method_summaries": method_summaries,
                "tied_grid": tied_rows,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
