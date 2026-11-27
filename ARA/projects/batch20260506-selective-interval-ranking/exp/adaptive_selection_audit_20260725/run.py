from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import math
import os
import platform
import tempfile
import time
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import scipy
from scipy.stats import beta, binom


SCRIPT_PATH = Path(__file__).resolve()
RUN_DIR = SCRIPT_PATH.parent
PROJECT_ROOT = SCRIPT_PATH.parents[2]
ADAPTIVE_SOURCE_PATH = (
    PROJECT_ROOT
    / "exp"
    / "revrun_20260724_161621_r02_task_02"
    / "run.py"
)
DENSE_AUDIT_PATH = (
    PROJECT_ROOT / "exp" / "dense_fixed_risk_audit_20260725" / "run.py"
)
HOLM_ARCHIVE_DIR = PROJECT_ROOT / "exp" / "holm_stepdown_20260725"

FAMILYWISE_ERROR = 0.05
NUMERICAL_TOLERANCE = 1.0e-12

COUNTEREXAMPLE_SEED = 20260725
COUNTEREXAMPLE_TRIALS = 2_000_000
COUNTEREXAMPLE_BATCH_SIZE = 100_000
COUNTEREXAMPLE_CALIBRATION_SIZE = 250
COUNTEREXAMPLE_THRESHOLD_COUNT = 21
COUNTEREXAMPLE_TARGET_RISK = 0.10
COUNTEREXAMPLE_TRUE_RISK = 0.1005
COUNTEREXAMPLE_ALPHA = 0.05


def load_module(name: str, path: Path) -> Any:
    specification = importlib.util.spec_from_file_location(name, path)
    if specification is None or specification.loader is None:
        raise RuntimeError(f"Cannot import {path}")
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_target(path: Path) -> tuple[int, Path]:
    path.parent.mkdir(parents=True, exist_ok=True)
    return tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)


def atomic_json(path: Path, payload: Any) -> None:
    descriptor, temporary_name = atomic_target(path)
    temporary = Path(temporary_name)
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
        raise ValueError(f"Refusing to write an empty CSV: {path}")
    descriptor, temporary_name = atomic_target(path)
    temporary = Path(temporary_name)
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


def atomic_text(path: Path, value: str) -> None:
    descriptor, temporary_name = atomic_target(path)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(value)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def holm_rejections(p_values: np.ndarray, alpha: float) -> np.ndarray:
    p_values = np.asarray(p_values, dtype=np.float64)
    family_size = p_values.shape[1]
    order = np.argsort(p_values, axis=1, kind="stable")
    ordered = np.take_along_axis(p_values, order, axis=1)
    critical = alpha / (
        family_size - np.arange(family_size, dtype=np.float64)
    )
    ordered_pass = np.logical_and.accumulate(
        ordered <= critical[None, :] + NUMERICAL_TOLERANCE,
        axis=1,
    )
    rejected = np.zeros_like(ordered_pass)
    np.put_along_axis(rejected, order, ordered_pass, axis=1)
    return rejected


def fixed_sequence_rejections(
    p_values: np.ndarray,
    alpha: float,
    *,
    high_to_low: bool = True,
) -> np.ndarray:
    """Predeclared sequence, stopping at the first non-rejection."""

    p_values = np.asarray(p_values, dtype=np.float64)
    order = (
        np.arange(p_values.shape[1] - 1, -1, -1)
        if high_to_low
        else np.arange(p_values.shape[1])
    )
    return ordered_fixed_sequence_rejections(p_values, order, alpha)


def ordered_fixed_sequence_rejections(
    p_values: np.ndarray,
    order: np.ndarray,
    alpha: float,
) -> np.ndarray:
    """Fixed-sequence rejections for a common or row-specific order."""

    p_values = np.asarray(p_values, dtype=np.float64)
    order = np.asarray(order, dtype=np.int64)
    if order.ndim == 1:
        if order.shape != (p_values.shape[1],):
            raise ValueError("Common fixed-sequence order has the wrong size")
        order = np.broadcast_to(order, p_values.shape)
    if order.shape != p_values.shape:
        raise ValueError("Row-specific fixed-sequence orders do not align")
    ordered_p_values = np.take_along_axis(p_values, order, axis=1)
    ordered_pass = np.logical_and.accumulate(
        ordered_p_values <= alpha + NUMERICAL_TOLERANCE,
        axis=1,
    )
    rejected = np.zeros_like(ordered_pass)
    np.put_along_axis(rejected, order, ordered_pass, axis=1)
    return rejected


def pilot_ordered_fixed_sequence_rejections(
    pilot_p_values: np.ndarray,
    validation_p_values: np.ndarray,
    alpha: float,
) -> np.ndarray:
    """Order with an independent pilot and test sequentially on validation."""

    pilot_p_values = np.asarray(pilot_p_values, dtype=np.float64)
    validation_p_values = np.asarray(validation_p_values, dtype=np.float64)
    if pilot_p_values.shape != validation_p_values.shape:
        raise ValueError("Pilot and validation p-value matrices do not align")
    pilot_order = np.argsort(pilot_p_values, axis=1, kind="stable")
    return ordered_fixed_sequence_rejections(
        validation_p_values,
        pilot_order,
        alpha,
    )


def action_from_rejections(rejected: np.ndarray) -> np.ndarray:
    has_candidate = np.any(rejected, axis=1)
    candidate = np.argmax(rejected, axis=1).astype(np.int16)
    return np.where(has_candidate, candidate + 1, 0).astype(np.uint8)


def action_utility(action: np.ndarray, population_coverage: np.ndarray) -> np.ndarray:
    lookup = np.concatenate(([0.0], np.asarray(population_coverage, dtype=float)))
    return lookup[np.asarray(action, dtype=np.int64)]


def action_risk(action: np.ndarray, population_risk: np.ndarray) -> np.ndarray:
    lookup = np.concatenate(([0.0], np.asarray(population_risk, dtype=float)))
    return lookup[np.asarray(action, dtype=np.int64)]


def simultaneous_cp_interval(
    successes: int,
    trials: int,
    family_size: int,
    family_error: float = FAMILYWISE_ERROR,
) -> tuple[float, float]:
    tail = family_error / (2.0 * family_size)
    lower = (
        0.0
        if successes == 0
        else float(beta.ppf(tail, successes, trials - successes + 1))
    )
    upper = (
        1.0
        if successes == trials
        else float(beta.ppf(1.0 - tail, successes + 1, trials - successes))
    )
    return lower, upper


def run_counterexample() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """High-precision strict-null example separating search from pointwise size.

    Scores are independent of errors and uniform over 21 ordered bins.  Every
    nested accepted set therefore has the same risk 0.1005, strictly above the
    target 0.10.  Each fixed exact-binomial test is valid, while searching over
    all 21 pointwise tests is repeated lower-boundary monitoring.
    """

    rng = np.random.default_rng(COUNTEREXAMPLE_SEED)
    method_counts = {
        "uncorrected_search": 0,
        "bonferroni": 0,
        "holm": 0,
        "fixed_sequence_high_to_low": 0,
        "pilot_ordered_fixed_sequence": 0,
    }
    fixed_counts = np.zeros(COUNTEREXAMPLE_THRESHOLD_COUNT, dtype=np.int64)
    probabilities = np.concatenate(
        [
            np.full(
                COUNTEREXAMPLE_THRESHOLD_COUNT,
                (1.0 - COUNTEREXAMPLE_TRUE_RISK)
                / COUNTEREXAMPLE_THRESHOLD_COUNT,
            ),
            np.full(
                COUNTEREXAMPLE_THRESHOLD_COUNT,
                COUNTEREXAMPLE_TRUE_RISK
                / COUNTEREXAMPLE_THRESHOLD_COUNT,
            ),
        ]
    )
    completed = 0
    while completed < COUNTEREXAMPLE_TRIALS:
        current = min(
            COUNTEREXAMPLE_BATCH_SIZE,
            COUNTEREXAMPLE_TRIALS - completed,
        )
        counts = rng.multinomial(
            COUNTEREXAMPLE_CALIBRATION_SIZE,
            probabilities,
            size=current,
        )
        pilot_size = COUNTEREXAMPLE_CALIBRATION_SIZE // 2
        validation_size = COUNTEREXAMPLE_CALIBRATION_SIZE - pilot_size
        pilot_counts = rng.multinomial(
            pilot_size,
            probabilities,
            size=current,
        )
        validation_counts = rng.multinomial(
            validation_size,
            probabilities,
            size=current,
        )
        correct = counts[:, :COUNTEREXAMPLE_THRESHOLD_COUNT]
        errors = counts[:, COUNTEREXAMPLE_THRESHOLD_COUNT:]
        total_by_bin = correct + errors
        accepted_n = np.cumsum(total_by_bin[:, ::-1], axis=1)[:, ::-1]
        errors_k = np.cumsum(errors[:, ::-1], axis=1)[:, ::-1]
        p_values = np.asarray(
            binom.cdf(
                errors_k,
                accepted_n,
                COUNTEREXAMPLE_TARGET_RISK,
            ),
            dtype=np.float64,
        )
        p_values[accepted_n == 0] = 1.0
        fixed_rejections = p_values <= (
            COUNTEREXAMPLE_ALPHA + NUMERICAL_TOLERANCE
        )
        fixed_counts += fixed_rejections.sum(axis=0)
        uncorrected = np.any(fixed_rejections, axis=1)
        bonferroni = np.any(
            p_values
            <= COUNTEREXAMPLE_ALPHA
            / COUNTEREXAMPLE_THRESHOLD_COUNT
            + NUMERICAL_TOLERANCE,
            axis=1,
        )
        holm = np.any(
            holm_rejections(p_values, COUNTEREXAMPLE_ALPHA), axis=1
        )
        fixed_sequence = np.any(
            fixed_sequence_rejections(
                p_values, COUNTEREXAMPLE_ALPHA
            ),
            axis=1,
        )
        pilot_total_by_bin = (
            pilot_counts[:, :COUNTEREXAMPLE_THRESHOLD_COUNT]
            + pilot_counts[:, COUNTEREXAMPLE_THRESHOLD_COUNT:]
        )
        pilot_errors_by_bin = pilot_counts[
            :, COUNTEREXAMPLE_THRESHOLD_COUNT:
        ]
        pilot_n = np.cumsum(
            pilot_total_by_bin[:, ::-1], axis=1
        )[:, ::-1]
        pilot_k = np.cumsum(
            pilot_errors_by_bin[:, ::-1], axis=1
        )[:, ::-1]
        validation_total_by_bin = (
            validation_counts[:, :COUNTEREXAMPLE_THRESHOLD_COUNT]
            + validation_counts[:, COUNTEREXAMPLE_THRESHOLD_COUNT:]
        )
        validation_errors_by_bin = validation_counts[
            :, COUNTEREXAMPLE_THRESHOLD_COUNT:
        ]
        validation_n = np.cumsum(
            validation_total_by_bin[:, ::-1], axis=1
        )[:, ::-1]
        validation_k = np.cumsum(
            validation_errors_by_bin[:, ::-1], axis=1
        )[:, ::-1]
        pilot_p_values = np.asarray(
            binom.cdf(
                pilot_k,
                pilot_n,
                COUNTEREXAMPLE_TARGET_RISK,
            ),
            dtype=np.float64,
        )
        validation_p_values = np.asarray(
            binom.cdf(
                validation_k,
                validation_n,
                COUNTEREXAMPLE_TARGET_RISK,
            ),
            dtype=np.float64,
        )
        pilot_p_values[pilot_n == 0] = 1.0
        validation_p_values[validation_n == 0] = 1.0
        pilot_ordered = np.any(
            pilot_ordered_fixed_sequence_rejections(
                pilot_p_values,
                validation_p_values,
                COUNTEREXAMPLE_ALPHA,
            ),
            axis=1,
        )
        method_counts["uncorrected_search"] += int(uncorrected.sum())
        method_counts["bonferroni"] += int(bonferroni.sum())
        method_counts["holm"] += int(holm.sum())
        method_counts["fixed_sequence_high_to_low"] += int(
            fixed_sequence.sum()
        )
        method_counts["pilot_ordered_fixed_sequence"] += int(
            pilot_ordered.sum()
        )
        completed += current
        if completed % 500_000 == 0:
            print(
                f"[counterexample] {completed:,}/{COUNTEREXAMPLE_TRIALS:,}",
                flush=True,
            )

    family_size = len(method_counts) + COUNTEREXAMPLE_THRESHOLD_COUNT
    rows: list[dict[str, Any]] = []
    for method, count in method_counts.items():
        lower, upper = simultaneous_cp_interval(
            count,
            COUNTEREXAMPLE_TRIALS,
            family_size,
        )
        rows.append(
            {
                "record_type": "adaptive_method",
                "method": method,
                "threshold_index": "",
                "failure_count": count,
                "trial_count": COUNTEREXAMPLE_TRIALS,
                "failure_probability": count / COUNTEREXAMPLE_TRIALS,
                "simultaneous_cp95_lower": lower,
                "simultaneous_cp95_upper": upper,
            }
        )
    for threshold_index, count_value in enumerate(fixed_counts):
        count = int(count_value)
        lower, upper = simultaneous_cp_interval(
            count,
            COUNTEREXAMPLE_TRIALS,
            family_size,
        )
        rows.append(
            {
                "record_type": "fixed_threshold",
                "method": "pointwise_clopper_pearson",
                "threshold_index": threshold_index,
                "failure_count": count,
                "trial_count": COUNTEREXAMPLE_TRIALS,
                "failure_probability": count / COUNTEREXAMPLE_TRIALS,
                "simultaneous_cp95_lower": lower,
                "simultaneous_cp95_upper": upper,
            }
        )

    uncorrected_probability = (
        method_counts["uncorrected_search"] / COUNTEREXAMPLE_TRIALS
    )
    maximum_fixed_probability = float(
        fixed_counts.max() / COUNTEREXAMPLE_TRIALS
    )
    uncorrected_row = next(
        row
        for row in rows
        if row["record_type"] == "adaptive_method"
        and row["method"] == "uncorrected_search"
    )
    fixed_rows = [
        row for row in rows if row["record_type"] == "fixed_threshold"
    ]
    summary = {
        "design": {
            "score_distribution": (
                "uniform over 21 ordered bins, independent of error"
            ),
            "calibration_size": COUNTEREXAMPLE_CALIBRATION_SIZE,
            "threshold_count": COUNTEREXAMPLE_THRESHOLD_COUNT,
            "target_risk": COUNTEREXAMPLE_TARGET_RISK,
            "true_risk_for_every_threshold": COUNTEREXAMPLE_TRUE_RISK,
            "strict_null_margin": (
                COUNTEREXAMPLE_TRUE_RISK - COUNTEREXAMPLE_TARGET_RISK
            ),
            "alpha": COUNTEREXAMPLE_ALPHA,
            "trials": COUNTEREXAMPLE_TRIALS,
            "seed": COUNTEREXAMPLE_SEED,
            "pilot_validation_sizes": [pilot_size, validation_size],
            "pilot_ordering_rule": (
                "ascending exact-binomial pilot p-value, stable threshold tie"
            ),
        },
        "uncorrected_search_failure_probability": uncorrected_probability,
        "uncorrected_search_simultaneous_cp95": [
            uncorrected_row["simultaneous_cp95_lower"],
            uncorrected_row["simultaneous_cp95_upper"],
        ],
        "maximum_fixed_threshold_failure_probability": maximum_fixed_probability,
        "maximum_fixed_threshold_simultaneous_cp95_upper": max(
            float(row["simultaneous_cp95_upper"]) for row in fixed_rows
        ),
        "selection_inflation_over_maximum_fixed": (
            uncorrected_probability - maximum_fixed_probability
        ),
        "all_fixed_threshold_simultaneous_upper_below_alpha": all(
            float(row["simultaneous_cp95_upper"])
            < COUNTEREXAMPLE_ALPHA
            for row in fixed_rows
        ),
        "uncorrected_simultaneous_lower_above_alpha": (
            float(uncorrected_row["simultaneous_cp95_lower"])
            > COUNTEREXAMPLE_ALPHA
        ),
    }
    return rows, summary


def population_distinct_representatives(
    score_support: np.ndarray,
    score_mass: np.ndarray,
    thresholds: np.ndarray,
) -> list[int]:
    positive_mass_support = np.asarray(score_support)[
        np.asarray(score_mass, dtype=np.float64) > NUMERICAL_TOLERANCE
    ]
    representatives: list[int] = []
    seen: set[bytes] = set()
    for index, threshold in enumerate(thresholds):
        signature = np.asarray(
            positive_mass_support >= threshold - NUMERICAL_TOLERANCE,
            dtype=np.uint8,
        ).tobytes()
        if signature not in seen:
            representatives.append(index)
            seen.add(signature)
    return representatives


def run_existing_mechanisms(
    adaptive_source: Any,
    dense_audit: Any,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    source_paths = adaptive_source.find_source_paths(
        ADAPTIVE_SOURCE_PATH, PROJECT_ROOT
    )
    prior_protocol, configuration = (
        adaptive_source.load_protocol_configuration(
            source_paths["prior_protocol"]
        )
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
        scenario_audit,
    ) = adaptive_source.load_scenarios(
        source_paths["scenario_table"],
        prior_protocol,
        thresholds,
    )
    prior_draws, prior_draw_audit = adaptive_source.load_prior_draws(
        source_paths["prior_paired_trials"],
        scenario_names,
        calibration_sizes,
        thresholds,
    )

    paired_path = (
        PROJECT_ROOT
        / "exp"
        / "revrun_20260724_161621_r02_task_02"
        / "adaptive_paired_trials.npz"
    )
    with np.load(paired_path, allow_pickle=False) as archive:
        method_names = [
            str(value)
            for value in np.asarray(archive["method_names"]).tolist()
        ]
        finite_bca_position = method_names.index("bootstrap_bca")
        finite_bca_actions = np.asarray(
            archive["utility_action_code"][
                :, :, :, :, finite_bca_position, :
            ],
            dtype=np.uint8,
        )
        trial_count = int(archive["trial_count"])

    tied_position = scenario_names.index("heavily_tied_scores")
    tied_representatives = population_distinct_representatives(
        np.asarray(score_arrays[tied_position], dtype=np.float64),
        np.asarray(mass_arrays[tied_position], dtype=np.float64),
        thresholds,
    )
    bca_cache: dict[tuple[int, int, float], float] = {}

    def exact_bca(n: int, k: int, alpha: float) -> float:
        key = (int(n), int(k), float(alpha))
        value = bca_cache.get(key)
        if value is None:
            value = dense_audit.exact_law_bca_endpoint(
                adaptive_source,
                int(n),
                int(k),
                float(alpha),
            )
            bca_cache[key] = float(value)
        return float(value)

    raw_records: list[dict[str, Any]] = []
    action_disagreements = 0
    action_comparisons = 0
    record_family_size = (
        len(scenario_names)
        * len(calibration_sizes)
        * len(targets)
        * len(alphas)
        * 5
        + len(calibration_sizes) * len(targets) * len(alphas) * 2
    )
    for scenario_position, scenario in enumerate(scenario_names):
        for size_position, calibration_size in enumerate(calibration_sizes):
            prior = prior_draws[(scenario_position, size_position)]
            additional = adaptive_source.generate_additional_draws(
                scenario_position,
                size_position,
                calibration_size,
                trial_count - len(prior["full_n"]),
                score_arrays[scenario_position],
                mass_arrays[scenario_position],
                error_arrays[scenario_position],
                thresholds,
                master_seed,
            )
            draws = adaptive_source.combine_draws(prior, additional)
            accepted_n = np.asarray(draws["full_n"], dtype=np.int64)
            errors_k = np.asarray(draws["full_k"], dtype=np.int64)
            search_n = np.asarray(draws["search_n"], dtype=np.int64)
            search_k = np.asarray(draws["search_k"], dtype=np.int64)
            validation_n = np.asarray(
                draws["validation_n"], dtype=np.int64
            )
            validation_k = np.asarray(
                draws["validation_k"], dtype=np.int64
            )
            for alpha_position, alpha in enumerate(alphas):
                exact_bca_endpoints = adaptive_source.map_pair_function(
                    accepted_n,
                    errors_k,
                    calibration_size,
                    lambda n, k: exact_bca(n, k, alpha),
                )
                for target_position, target in enumerate(targets):
                    p_values = np.asarray(
                        binom.cdf(errors_k, accepted_n, target),
                        dtype=np.float64,
                    )
                    p_values[accepted_n == 0] = 1.0
                    pilot_p_values = np.asarray(
                        binom.cdf(search_k, search_n, target),
                        dtype=np.float64,
                    )
                    validation_p_values = np.asarray(
                        binom.cdf(validation_k, validation_n, target),
                        dtype=np.float64,
                    )
                    pilot_p_values[search_n == 0] = 1.0
                    validation_p_values[validation_n == 0] = 1.0
                    method_rejections = {
                        "bonferroni_cp": (
                            p_values
                            <= alpha / len(thresholds)
                            + NUMERICAL_TOLERANCE
                        ),
                        "holm_cp": holm_rejections(p_values, alpha),
                        "fixed_sequence_cp": fixed_sequence_rejections(
                            p_values, alpha
                        ),
                        "pilot_ordered_fixed_sequence_cp": (
                            pilot_ordered_fixed_sequence_rejections(
                                pilot_p_values,
                                validation_p_values,
                                alpha,
                            )
                        ),
                        "bca_exact_bootstrap_law": (
                            (accepted_n > 0)
                            & (
                                exact_bca_endpoints
                                <= target + NUMERICAL_TOLERANCE
                            )
                        ),
                    }
                    for method, rejected in method_rejections.items():
                        action = action_from_rejections(rejected)
                        utility = action_utility(
                            action,
                            population_coverage[scenario_position],
                        )
                        selected_risk = action_risk(
                            action,
                            population_risk[scenario_position],
                        )
                        failures = (action > 0) & (
                            selected_risk > target + NUMERICAL_TOLERANCE
                        )
                        probability = adaptive_source.probability_summary(
                            "failure",
                            int(failures.sum()),
                            trial_count,
                            record_family_size,
                        )
                        bounded = adaptive_source.bounded_mean_summary(
                            "utility",
                            utility,
                            record_family_size,
                        )
                        raw_records.append(
                            {
                                "scenario": scenario,
                                "calibration_size": calibration_size,
                                "target_risk": target,
                                "alpha": alpha,
                                "family": "full_21",
                                "method": method,
                                "hypothesis_count": len(thresholds),
                                "population_distinct_count": len(
                                    population_distinct_representatives(
                                        np.asarray(
                                            score_arrays[scenario_position],
                                            dtype=np.float64,
                                        ),
                                        np.asarray(
                                            mass_arrays[scenario_position],
                                            dtype=np.float64,
                                        ),
                                        thresholds,
                                    )
                                ),
                                "deployment_probability": float(
                                    np.mean(action > 0)
                                ),
                                **probability,
                                **bounded,
                            }
                        )

                    finite_action = finite_bca_actions[
                        scenario_position,
                        size_position,
                        target_position,
                        alpha_position,
                    ]
                    exact_action = action_from_rejections(
                        method_rejections["bca_exact_bootstrap_law"]
                    )
                    action_disagreements += int(
                        np.count_nonzero(finite_action != exact_action)
                    )
                    action_comparisons += trial_count

                    if scenario_position == tied_position:
                        tied_p_values = p_values[:, tied_representatives]
                        tied_methods = {
                            "bonferroni_cp_deduplicated": (
                                tied_p_values
                                <= alpha / len(tied_representatives)
                                + NUMERICAL_TOLERANCE
                            ),
                            "holm_cp_deduplicated": holm_rejections(
                                tied_p_values, alpha
                            ),
                        }
                        tied_coverage = np.asarray(
                            population_coverage[scenario_position]
                        )[tied_representatives]
                        tied_risk = np.asarray(
                            population_risk[scenario_position]
                        )[tied_representatives]
                        for method, rejected in tied_methods.items():
                            action = action_from_rejections(rejected)
                            utility = action_utility(action, tied_coverage)
                            selected_risk = action_risk(action, tied_risk)
                            failures = (action > 0) & (
                                selected_risk
                                > target + NUMERICAL_TOLERANCE
                            )
                            probability = adaptive_source.probability_summary(
                                "failure",
                                int(failures.sum()),
                                trial_count,
                                record_family_size,
                            )
                            bounded = adaptive_source.bounded_mean_summary(
                                "utility",
                                utility,
                                record_family_size,
                            )
                            raw_records.append(
                                {
                                    "scenario": scenario,
                                    "calibration_size": calibration_size,
                                    "target_risk": target,
                                    "alpha": alpha,
                                    "family": "population_distinct_5",
                                    "method": method,
                                    "hypothesis_count": len(
                                        tied_representatives
                                    ),
                                    "population_distinct_count": len(
                                        tied_representatives
                                    ),
                                    "deployment_probability": float(
                                        np.mean(action > 0)
                                    ),
                                    **probability,
                                    **bounded,
                                }
                            )
            print(
                f"[existing] {scenario}, n={calibration_size}",
                flush=True,
            )

    method_summary: list[dict[str, Any]] = []
    method_names_observed = sorted(
        {
            str(row["method"])
            for row in raw_records
            if row["family"] == "full_21"
        }
    )
    for method in method_names_observed:
        subset = [
            row
            for row in raw_records
            if row["family"] == "full_21" and row["method"] == method
        ]
        method_summary.append(
            {
                "family": "full_21",
                "method": method,
                "cell_count": len(subset),
                "equal_cell_mean_utility": float(
                    np.mean([row["utility_mean"] for row in subset])
                ),
                "equal_cell_mean_deployment_probability": float(
                    np.mean(
                        [row["deployment_probability"] for row in subset]
                    )
                ),
                "maximum_failure_probability": float(
                    max(row["failure_probability"] for row in subset)
                ),
                "maximum_simultaneous_failure_ucl": float(
                    max(row["failure_simultaneous_cp95_ucl"] for row in subset)
                ),
            }
        )

    tied_summary: list[dict[str, Any]] = []
    for family, method in (
        ("full_21", "bonferroni_cp"),
        ("full_21", "holm_cp"),
        ("population_distinct_5", "bonferroni_cp_deduplicated"),
        ("population_distinct_5", "holm_cp_deduplicated"),
    ):
        subset = [
            row
            for row in raw_records
            if row["scenario"] == "heavily_tied_scores"
            and row["family"] == family
            and row["method"] == method
        ]
        tied_summary.append(
            {
                "family": family,
                "method": method,
                "hypothesis_count": int(subset[0]["hypothesis_count"]),
                "cell_count": len(subset),
                "equal_cell_mean_utility": float(
                    np.mean([row["utility_mean"] for row in subset])
                ),
                "maximum_failure_probability": float(
                    max(row["failure_probability"] for row in subset)
                ),
            }
        )

    summary = {
        "design": {
            "scenario_count": len(scenario_names),
            "calibration_sizes": list(calibration_sizes),
            "risk_targets": list(targets),
            "alphas": list(alphas),
            "threshold_count": len(thresholds),
            "trials_per_cell": trial_count,
            "fixed_sequence_order": (
                "predeclared score threshold 1.00 down to 0.00; "
                "stop at first non-rejection"
            ),
            "pilot_ordered_fixed_sequence": (
                "use the independent search half to order thresholds by "
                "ascending exact-binomial p-value; test that frozen order "
                "on the validation half and stop at first non-rejection"
            ),
            "tied_population_distinct_representatives": [
                float(thresholds[index]) for index in tied_representatives
            ],
        },
        "method_summary": method_summary,
        "tied_family_summary": tied_summary,
        "exact_vs_finite_bca": {
            "action_comparisons": action_comparisons,
            "action_disagreements": action_disagreements,
            "action_disagreement_fraction": (
                action_disagreements / action_comparisons
            ),
            "finite_bca_definition": (
                "B=10000, one canonical (n,k)-indexed seeded cache"
            ),
            "exact_law_definition": (
                "conditional Binomial(n,k/n) bootstrap law enumerated exactly"
            ),
        },
        "validation": {
            "tied_population_distinct_count": len(tied_representatives),
            "fixed_sequence_max_failure_ucl_below_cell_alpha": all(
                row["maximum_simultaneous_failure_ucl"]
                <= max(alphas) + NUMERICAL_TOLERANCE
                for row in method_summary
                if "fixed_sequence" in str(row["method"])
            ),
            "bca_cache_entry_count": len(bca_cache),
        },
        "provenance": {
            "adaptive_source_path": str(
                ADAPTIVE_SOURCE_PATH.relative_to(PROJECT_ROOT)
            ),
            "adaptive_source_sha256": sha256_file(ADAPTIVE_SOURCE_PATH),
            "dense_audit_path": str(
                DENSE_AUDIT_PATH.relative_to(PROJECT_ROOT)
            ),
            "dense_audit_sha256": sha256_file(DENSE_AUDIT_PATH),
            "paired_archive_path": str(
                paired_path.relative_to(PROJECT_ROOT)
            ),
            "paired_archive_sha256": sha256_file(paired_path),
            "scenario_audit": scenario_audit,
            "prior_draw_audit": prior_draw_audit,
        },
    }
    return raw_records, summary


def write_tables(
    counterexample_rows: list[dict[str, Any]],
    counterexample_summary: dict[str, Any],
    existing_summary: dict[str, Any],
) -> None:
    counter_methods = [
        row
        for row in counterexample_rows
        if row["record_type"] == "adaptive_method"
    ]
    display = {
        "uncorrected_search": "Uncorrected search",
        "bonferroni": "Bonferroni CP",
        "holm": "Holm CP",
        "fixed_sequence_high_to_low": "Narrow-to-broad fixed sequence",
        "pilot_ordered_fixed_sequence": "Pilot-ordered fixed sequence",
    }
    lines = [
        r"\begin{table}[t]",
        r"\centering",
        r"\small",
        r"\caption{Strict-null selection counterexample with 21 nested "
        r"thresholds. Every fixed threshold has risk \(0.1005>0.10\). "
        r"Intervals are two-sided Clopper--Pearson intervals simultaneous "
        r"over the five procedures and 21 fixed-threshold checks.}",
        r"\label{tab:selection-counterexample}",
        r"\begin{tabular}{lrr}",
        r"\toprule",
        r"Procedure & Failure & Simultaneous 95\% interval \\",
        r"\midrule",
    ]
    for row in counter_methods:
        lines.append(
            f"{display[str(row['method'])]} & "
            f"{float(row['failure_probability']):.4f} & "
            f"[{float(row['simultaneous_cp95_lower']):.4f}, "
            f"{float(row['simultaneous_cp95_upper']):.4f}] \\\\"
        )
    lines.extend(
        [
            r"\midrule",
            r"Maximum single fixed threshold & "
            f"{counterexample_summary['maximum_fixed_threshold_failure_probability']:.4f}"
            r" & all simultaneous UCLs \(<0.05\) \\",
            r"\bottomrule",
            r"\end{tabular}",
            r"\end{table}",
            "",
        ]
    )
    atomic_text(
        RUN_DIR / "table_selection_counterexample.tex",
        "\n".join(lines),
    )

    method_display = {
        "bonferroni_cp": "Bonferroni CP",
        "holm_cp": "Holm CP",
        "fixed_sequence_cp": "Narrow-to-broad sequence",
        "pilot_ordered_fixed_sequence_cp": "Pilot-ordered sequence",
        "bca_exact_bootstrap_law": "BCa exact-law, uncorrected",
    }
    lines = [
        r"\begin{table}[t]",
        r"\centering",
        r"\small",
        r"\caption{Adaptive procedures on the original 36 mechanism cells. "
        r"The narrow-first order is fixed in advance; the pilot-ordered "
        r"sequence freezes its order on an independent search half before "
        r"testing on validation. "
        r"BCa is diagnostic and has no adaptive guarantee.}",
        r"\label{tab:ordered-comparators}",
        r"\begin{tabular}{lrrr}",
        r"\toprule",
        r"Procedure & Mean utility & Deploy & Max failure \\",
        r"\midrule",
    ]
    for row in existing_summary["method_summary"]:
        lines.append(
            f"{method_display[str(row['method'])]} & "
            f"{float(row['equal_cell_mean_utility']):.4f} & "
            f"{float(row['equal_cell_mean_deployment_probability']):.4f} & "
            f"{float(row['maximum_failure_probability']):.4f} \\\\"
        )
    lines.extend(
        [
            r"\bottomrule",
            r"\end{tabular}",
            r"\end{table}",
            "",
        ]
    )
    atomic_text(RUN_DIR / "table_ordered_comparators.tex", "\n".join(lines))

    tied_display = {
        "bonferroni_cp": "Bonferroni, 21-grid",
        "holm_cp": "Holm, 21-grid",
        "bonferroni_cp_deduplicated": "Bonferroni, 5 distinct",
        "holm_cp_deduplicated": "Holm, 5 distinct",
    }
    lines = [
        r"\begin{table}[t]",
        r"\centering",
        r"\small",
        r"\caption{Heavily tied mechanism before and after collapsing the "
        r"21 score thresholds to five population-distinct accepted sets.}",
        r"\label{tab:tied-deduplication}",
        r"\begin{tabular}{lrr}",
        r"\toprule",
        r"Procedure & Hypotheses & Mean utility \\",
        r"\midrule",
    ]
    for row in existing_summary["tied_family_summary"]:
        lines.append(
            f"{tied_display[str(row['method'])]} & "
            f"{int(row['hypothesis_count'])} & "
            f"{float(row['equal_cell_mean_utility']):.4f} \\\\"
        )
    lines.extend(
        [
            r"\bottomrule",
            r"\end{tabular}",
            r"\end{table}",
            "",
        ]
    )
    atomic_text(RUN_DIR / "table_tied_deduplication.tex", "\n".join(lines))


def main() -> int:
    started = time.time()
    adaptive_source = load_module(
        "ara_adaptive_selection_source", ADAPTIVE_SOURCE_PATH
    )
    dense_audit = load_module("ara_dense_audit_source", DENSE_AUDIT_PATH)

    counterexample_rows, counterexample_summary = run_counterexample()
    existing_rows, existing_summary = run_existing_mechanisms(
        adaptive_source, dense_audit
    )
    atomic_csv(RUN_DIR / "selection_counterexample.csv", counterexample_rows)
    atomic_csv(RUN_DIR / "adaptive_comparator_cells.csv", existing_rows)
    write_tables(
        counterexample_rows,
        counterexample_summary,
        existing_summary,
    )
    results = {
        "schema_version": "ara.adaptive_selection_audit.v1",
        "status": "completed",
        "counterexample": counterexample_summary,
        "existing_mechanisms": existing_summary,
        "uncertainty": {
            "counterexample": (
                "Two-sided Clopper-Pearson intervals with total tail error "
                "0.05 Bonferroni-divided over five procedures plus 21 fixed "
                "threshold checks; zero and all-success counts use exact "
                "boundary conventions."
            ),
            "existing_failure_cells": (
                "Two-sided and one-sided Clopper-Pearson intervals with "
                "family error 0.05 divided over all procedure-by-cell records."
            ),
            "existing_utility_cells": (
                "Bounded [0,1] means with Hoeffding intervals, family error "
                "0.05 divided over all procedure-by-cell records."
            ),
        },
        "provenance": {
            "script_sha256": sha256_file(SCRIPT_PATH),
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "runtime_seconds": time.time() - started,
            "command": (
                "python exp/adaptive_selection_audit_20260725/run.py"
            ),
        },
        "outputs": [
            "selection_counterexample.csv",
            "adaptive_comparator_cells.csv",
            "table_selection_counterexample.tex",
            "table_ordered_comparators.tex",
            "table_tied_deduplication.tex",
        ],
    }
    atomic_json(RUN_DIR / "results.json", results)
    print(
        json.dumps(
            {
                "counterexample": counterexample_summary,
                "method_summary": existing_summary["method_summary"],
                "tied_family_summary": existing_summary[
                    "tied_family_summary"
                ],
                "exact_vs_finite_bca": existing_summary[
                    "exact_vs_finite_bca"
                ],
                "runtime_seconds": time.time() - started,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
