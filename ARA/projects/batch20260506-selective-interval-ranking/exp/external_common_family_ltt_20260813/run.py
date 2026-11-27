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
import pandas as pd
import scipy
from scipy.stats import beta, binom


SCHEMA_VERSION = "ara.external_common_family_ltt.v1"
RISK_TARGET = 0.10
DELTA = 0.05
EXPECTED_SOURCE_TENSOR_SHA256 = (
    "83aac2a9a119967fcd82bf2b7bdb3c8458e66d794cc945a52c8a23e191325067"
)
EXPECTED_SOURCE_TRIAL_SHA256 = (
    "159c7983f0f94046612490f21954ae22c0acb409b4a26f77e9e45cfc7e2bd6e6"
)

RUN_DIR = Path(__file__).resolve().parent
SOURCE_DIR = RUN_DIR.parent / "external_selective_benchmark_algorithm1_20260813"
SOURCE_TENSOR = SOURCE_DIR / "external_score_tensors.npz"
SOURCE_TRIALS = SOURCE_DIR / "external_trial_metrics.parquet"

METHODS = (
    "bonferroni_clopper_pearson",
    "holm_exact_binomial",
    "fixed_sequence_high_to_low",
    "pilot_ordered_fixed_sequence",
    "sgr_fixed_grid_empirical",
)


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


def atomic_parquet(path: Path, frame: pd.DataFrame) -> None:
    descriptor, temporary = atomic_target(path)
    os.close(descriptor)
    try:
        frame.to_parquet(temporary, index=False, compression="zstd")
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def cp_upper_lookup(maximum_n: int, error_level: float) -> np.ndarray:
    output = np.ones((maximum_n + 1, maximum_n + 1), dtype=np.float64)
    for n in range(1, maximum_n + 1):
        k = np.arange(n)
        output[n, :n] = beta.ppf(1.0 - error_level, k + 1, n - k)
    return output


def accepted_counts(
    confidence: np.ndarray,
    errors: np.ndarray,
    thresholds: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    accepted = confidence[:, :, None] >= thresholds[None, None, :]
    n = accepted.sum(axis=1).astype(np.int16)
    k = (accepted & errors[:, :, None].astype(bool)).sum(axis=1).astype(np.int16)
    return n, k


def p_values(n: np.ndarray, k: np.ndarray) -> np.ndarray:
    values = np.asarray(binom.cdf(k, n, RISK_TARGET), dtype=np.float64)
    values[n == 0] = 1.0
    return values


def selected_index(rejected: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    deployed = rejected.any(axis=1)
    # Thresholds are ascending; the first rejected column maximizes coverage.
    index = np.argmax(rejected, axis=1).astype(np.int16)
    return deployed, index


def testing_cost_from_ordered_passes(passes: np.ndarray) -> np.ndarray:
    failed = ~passes
    has_failure = failed.any(axis=1)
    first_failure = np.argmax(failed, axis=1) + 1
    return np.where(has_failure, first_failure, passes.shape[1]).astype(np.int16)


def fixed_family_methods(
    confidence: np.ndarray,
    errors: np.ndarray,
    thresholds: np.ndarray,
) -> dict[str, dict[str, np.ndarray]]:
    trials, calibration_size = confidence.shape
    family_size = len(thresholds)
    rows = np.arange(trials)
    n, k = accepted_counts(confidence, errors, thresholds)
    p = p_values(n, k)

    bonferroni_lookup = cp_upper_lookup(calibration_size, DELTA / family_size)
    bonferroni_bounds = bonferroni_lookup[n, k]
    bonferroni_rejected = (n > 0) & (bonferroni_bounds <= RISK_TARGET)
    bonf_deployed, bonf_index = selected_index(bonferroni_rejected)

    holm_order = np.argsort(p, axis=1, kind="stable")
    ordered_p = np.take_along_axis(p, holm_order, axis=1)
    holm_pass = ordered_p <= (DELTA / np.arange(family_size, 0, -1))[None, :]
    holm_prefix = np.logical_and.accumulate(holm_pass, axis=1)
    holm_rejected = np.zeros_like(holm_prefix)
    np.put_along_axis(holm_rejected, holm_order, holm_prefix, axis=1)
    holm_deployed, holm_index = selected_index(holm_rejected)

    fixed_order = np.arange(family_size - 1, -1, -1, dtype=np.int16)
    fixed_order_rows = np.broadcast_to(fixed_order, p.shape)
    fixed_ordered_p = np.take_along_axis(p, fixed_order_rows, axis=1)
    fixed_pass = fixed_ordered_p <= DELTA
    fixed_prefix = np.logical_and.accumulate(fixed_pass, axis=1)
    fixed_rejected = np.zeros_like(fixed_prefix)
    np.put_along_axis(fixed_rejected, fixed_order_rows, fixed_prefix, axis=1)
    fixed_deployed, fixed_index = selected_index(fixed_rejected)

    pilot_size = calibration_size // 2
    pilot_n, pilot_k = accepted_counts(
        confidence[:, :pilot_size], errors[:, :pilot_size], thresholds
    )
    validation_n, validation_k = accepted_counts(
        confidence[:, pilot_size:], errors[:, pilot_size:], thresholds
    )
    pilot_p = p_values(pilot_n, pilot_k)
    validation_p = p_values(validation_n, validation_k)
    pilot_order = np.argsort(pilot_p, axis=1, kind="stable")
    pilot_ordered_p = np.take_along_axis(validation_p, pilot_order, axis=1)
    pilot_pass = pilot_ordered_p <= DELTA
    pilot_prefix = np.logical_and.accumulate(pilot_pass, axis=1)
    pilot_rejected = np.zeros_like(pilot_prefix)
    np.put_along_axis(pilot_rejected, pilot_order, pilot_prefix, axis=1)
    pilot_deployed, pilot_index = selected_index(pilot_rejected)

    alpha_lookup = cp_upper_lookup(calibration_size, DELTA)
    validation_lookup = cp_upper_lookup(calibration_size - pilot_size, DELTA)
    return {
        "bonferroni_clopper_pearson": {
            "deployed": bonf_deployed,
            "index": bonf_index,
            "bound": bonferroni_bounds[rows, bonf_index],
            "p_value": p[rows, bonf_index],
            "accepted_n": n[rows, bonf_index],
            "error_n": k[rows, bonf_index],
            "testing_cost": np.full(trials, family_size, dtype=np.int16),
            "pilot_order_first_index": np.full(trials, -1, dtype=np.int16),
        },
        "holm_exact_binomial": {
            "deployed": holm_deployed,
            "index": holm_index,
            "bound": np.ones(trials, dtype=np.float64),
            "p_value": p[rows, holm_index],
            "accepted_n": n[rows, holm_index],
            "error_n": k[rows, holm_index],
            "testing_cost": np.full(trials, family_size, dtype=np.int16),
            "pilot_order_first_index": np.full(trials, -1, dtype=np.int16),
        },
        "fixed_sequence_high_to_low": {
            "deployed": fixed_deployed,
            "index": fixed_index,
            "bound": alpha_lookup[n[rows, fixed_index], k[rows, fixed_index]],
            "p_value": p[rows, fixed_index],
            "accepted_n": n[rows, fixed_index],
            "error_n": k[rows, fixed_index],
            "testing_cost": testing_cost_from_ordered_passes(fixed_pass),
            "pilot_order_first_index": np.full(trials, -1, dtype=np.int16),
        },
        "pilot_ordered_fixed_sequence": {
            "deployed": pilot_deployed,
            "index": pilot_index,
            "bound": validation_lookup[
                validation_n[rows, pilot_index], validation_k[rows, pilot_index]
            ],
            "p_value": validation_p[rows, pilot_index],
            "accepted_n": validation_n[rows, pilot_index],
            "error_n": validation_k[rows, pilot_index],
            "testing_cost": testing_cost_from_ordered_passes(pilot_pass),
            "pilot_order_first_index": pilot_order[:, 0].astype(np.int16),
        },
    }


def fixed_grid_sgr(
    confidence: np.ndarray,
    errors: np.ndarray,
    thresholds: np.ndarray,
) -> dict[str, np.ndarray]:
    trials, calibration_size = confidence.shape
    family_size = len(thresholds)
    visits = max(1, int(math.ceil(math.log2(family_size))))
    lookup = cp_upper_lookup(calibration_size, DELTA / visits)
    n, k = accepted_counts(confidence, errors, thresholds)
    lower = np.zeros(trials, dtype=np.int16)
    upper = np.full(trials, family_size - 1, dtype=np.int16)
    rows = np.arange(trials)
    visited = np.zeros((trials, visits), dtype=np.int16)
    final_index = np.zeros(trials, dtype=np.int16)
    final_bound = np.ones(trials, dtype=np.float64)
    for step in range(visits):
        index = (lower + upper + 1) // 2
        bound = lookup[n[rows, index], k[rows, index]]
        feasible = bound < RISK_TARGET
        visited[:, step] = index
        final_index = index
        final_bound = bound
        upper = np.where(feasible, index, upper)
        lower = np.where(feasible, lower, index)
    deployed = final_bound < RISK_TARGET
    testing_cost = np.asarray(
        [len(np.unique(path)) for path in visited], dtype=np.int16
    )
    return {
        "deployed": deployed,
        "index": final_index,
        "bound": final_bound,
        "p_value": p_values(n, k)[rows, final_index],
        "accepted_n": n[rows, final_index],
        "error_n": k[rows, final_index],
        "testing_cost": testing_cost,
        "pilot_order_first_index": np.full(trials, -1, dtype=np.int16),
        "visited_indices": visited,
    }


def evaluate_test(
    confidence: np.ndarray,
    errors: np.ndarray,
    threshold: float,
    deployed: bool,
) -> tuple[int, int, float, float, bool]:
    if not deployed:
        return 0, 0, 0.0, 0.0, False
    accepted = confidence >= threshold
    n = int(accepted.sum())
    k = int(errors[accepted].sum())
    risk = k / n if n else 0.0
    coverage = n / len(confidence)
    return n, k, risk, coverage, risk > RISK_TARGET


def main() -> int:
    started = time.monotonic()
    if sha256_file(SOURCE_TENSOR) != EXPECTED_SOURCE_TENSOR_SHA256:
        raise RuntimeError("Frozen source tensor hash mismatch")
    if sha256_file(SOURCE_TRIALS) != EXPECTED_SOURCE_TRIAL_SHA256:
        raise RuntimeError("Frozen source trial hash mismatch")

    with np.load(SOURCE_TENSOR, allow_pickle=False) as tensor:
        datasets = tensor["cell_dataset"].astype(str)
        models = tensor["cell_model"].astype(str)
        scores = tensor["cell_score"].astype(str)
        calibration_sizes = tensor["calibration_sizes"].astype(int)
        draws = tensor["draw_confidence"]
        draw_errors = tensor["draw_error"]
        test_values = tensor["test_confidence"]
        test_errors = tensor["test_error"]
        test_lengths = tensor["test_length"].astype(int)
        thresholds_all = tensor["fixed_thresholds"]
        threshold_counts = tensor["fixed_threshold_count"].astype(int)

    rows: list[dict[str, Any]] = []
    for cell in range(len(datasets)):
        test_n = test_lengths[cell]
        current_test_confidence = test_values[cell, :test_n]
        current_test_error = test_errors[cell, :test_n]
        thresholds = thresholds_all[cell, : threshold_counts[cell]]
        for size_position, size in enumerate(calibration_sizes):
            confidence = draws[cell, size_position, :, :size]
            errors = draw_errors[cell, size_position, :, :size]
            methods = fixed_family_methods(confidence, errors, thresholds)
            methods["sgr_fixed_grid_empirical"] = fixed_grid_sgr(
                confidence, errors, thresholds
            )
            for method in METHODS:
                values = methods[method]
                for replicate in range(len(confidence)):
                    deployed = bool(values["deployed"][replicate])
                    index = int(values["index"][replicate])
                    threshold = float(thresholds[index])
                    n, k, risk, coverage, violation = evaluate_test(
                        current_test_confidence,
                        current_test_error,
                        threshold,
                        deployed,
                    )
                    rows.append(
                        {
                            "dataset": datasets[cell],
                            "model": models[cell],
                            "score": scores[cell],
                            "cell_position": cell,
                            "calibration_size": int(size),
                            "replicate": replicate,
                            "method": method,
                            "fixed_threshold_count": len(thresholds),
                            "deployed": deployed,
                            "selected_threshold_index": index,
                            "selected_threshold": threshold,
                            "calibration_bound": float(values["bound"][replicate]),
                            "calibration_p_value": float(
                                values["p_value"][replicate]
                            ),
                            "calibration_accepted_n": int(
                                values["accepted_n"][replicate]
                            ),
                            "calibration_error_n": int(values["error_n"][replicate]),
                            "hypotheses_or_unique_visits": int(
                                values["testing_cost"][replicate]
                            ),
                            "pilot_order_first_index": int(
                                values["pilot_order_first_index"][replicate]
                            ),
                            "test_accepted_n": n,
                            "test_error_n": k,
                            "test_risk": risk,
                            "test_coverage": coverage,
                            "test_risk_exceeds_target": violation,
                        }
                    )

    trials = pd.DataFrame(rows)
    trials["deployed_test_risk"] = trials["test_risk"].where(
        trials["deployed"], np.nan
    )
    summary = (
        trials.groupby(
            ["dataset", "model", "score", "calibration_size", "method"],
            observed=True,
            sort=False,
        )
        .agg(
            trials=("replicate", "size"),
            deployment_probability=("deployed", "mean"),
            empirical_test_violation_probability=(
                "test_risk_exceeds_target",
                "mean",
            ),
            mean_test_coverage=("test_coverage", "mean"),
            mean_test_risk_with_abstention_zero=("test_risk", "mean"),
            mean_test_risk_among_deployments=("deployed_test_risk", "mean"),
            mean_hypotheses_or_unique_visits=(
                "hypotheses_or_unique_visits",
                "mean",
            ),
        )
        .reset_index()
    )
    equal_cell = (
        summary.groupby(["method", "calibration_size"], observed=True)[
            [
                "deployment_probability",
                "empirical_test_violation_probability",
                "mean_test_coverage",
                "mean_test_risk_with_abstention_zero",
                "mean_test_risk_among_deployments",
                "mean_hypotheses_or_unique_visits",
            ]
        ]
        .mean()
        .reset_index()
    )

    paired_rows: list[dict[str, Any]] = []
    pivot = summary.pivot(
        index=["dataset", "model", "score", "calibration_size"],
        columns="method",
        values="mean_test_coverage",
    )
    for index, row in pivot.iterrows():
        for method in (
            "fixed_sequence_high_to_low",
            "pilot_ordered_fixed_sequence",
            "sgr_fixed_grid_empirical",
        ):
            for reference in (
                "bonferroni_clopper_pearson",
                "holm_exact_binomial",
            ):
                paired_rows.append(
                    {
                        "dataset": index[0],
                        "model": index[1],
                        "score": index[2],
                        "calibration_size": index[3],
                        "method": method,
                        "reference": reference,
                        "method_minus_reference_mean_test_coverage": float(
                            row[method] - row[reference]
                        ),
                    }
                )

    information_rows = [
        {
            "method": "bonferroni_clopper_pearson",
            "candidate_family": "fixed training-score quantiles",
            "label_information": "all m calibration labels",
            "selection": "simultaneous alpha/M tests",
            "finite_sample_status": "strong FWER",
        },
        {
            "method": "holm_exact_binomial",
            "candidate_family": "fixed training-score quantiles",
            "label_information": "all m calibration labels",
            "selection": "Holm step-down on exact p-values",
            "finite_sample_status": "strong FWER",
        },
        {
            "method": "fixed_sequence_high_to_low",
            "candidate_family": "fixed training-score quantiles",
            "label_information": "all m calibration labels",
            "selection": "predeclared narrow-to-broad sequence",
            "finite_sample_status": "strong FWER",
        },
        {
            "method": "pilot_ordered_fixed_sequence",
            "candidate_family": "fixed training-score quantiles",
            "label_information": "floor(m/2) pilot plus remaining validation",
            "selection": "pilot p-value order; validation fixed sequence",
            "finite_sample_status": "strong FWER conditional on pilot",
        },
        {
            "method": "sgr_fixed_grid_empirical",
            "candidate_family": "fixed training-score quantiles",
            "label_information": "all m calibration labels",
            "selection": "label-adaptive binary-search path",
            "finite_sample_status": "empirical only",
        },
    ]

    trial_path = RUN_DIR / "common_family_trial_metrics.parquet"
    cell_path = RUN_DIR / "common_family_cell_summary.csv"
    equal_path = RUN_DIR / "common_family_equal_cell_summary.csv"
    paired_path = RUN_DIR / "common_family_paired_coverage.csv"
    information_path = RUN_DIR / "method_information_pattern.csv"
    atomic_parquet(trial_path, trials)
    atomic_csv(cell_path, summary.to_dict("records"))
    atomic_csv(equal_path, equal_cell.to_dict("records"))
    atomic_csv(paired_path, paired_rows)
    atomic_csv(information_path, information_rows)

    artifacts: dict[str, dict[str, Any]] = {}
    for path in (trial_path, cell_path, equal_path, paired_path, information_path):
        artifacts[path.name] = {
            "path": path.name,
            "sha256": sha256_file(path),
            "size_bytes": path.stat().st_size,
        }

    prior = pd.read_parquet(SOURCE_TRIALS)
    prior_fixed = prior.loc[
        prior["method"].isin(
            ["bonferroni_clopper_pearson", "holm_exact_binomial"]
        )
    ].sort_values(
        ["cell_position", "calibration_size", "method", "replicate"]
    )
    current_fixed = trials.loc[
        trials["method"].isin(
            ["bonferroni_clopper_pearson", "holm_exact_binomial"]
        )
    ].sort_values(
        ["cell_position", "calibration_size", "method", "replicate"]
    )
    lineage_columns = [
        "deployed",
        "selected_threshold",
        "calibration_p_value",
        "calibration_accepted_n",
        "calibration_error_n",
        "test_accepted_n",
        "test_error_n",
        "test_risk",
        "test_coverage",
        "test_risk_exceeds_target",
    ]
    lineage_match = len(prior_fixed) == len(current_fixed) and all(
        np.array_equal(
            prior_fixed[column].to_numpy(),
            current_fixed[column].to_numpy(),
            equal_nan=True,
        )
        for column in lineage_columns
    )
    checks = {
        "source_tensor_hash_matches": True,
        "source_trial_hash_matches": True,
        "all_methods_present": set(trials["method"]) == set(METHODS),
        "all_trial_rows_present": len(trials)
        == len(datasets) * len(calibration_sizes) * draws.shape[2] * len(METHODS),
        "fixed_method_lineage_exact": bool(lineage_match),
        "all_test_metrics_finite": bool(
            np.isfinite(trials[["test_risk", "test_coverage"]].to_numpy()).all()
        ),
        "all_deployed_calibration_counts_positive": bool(
            (
                trials.loc[trials["deployed"], "calibration_accepted_n"] > 0
            ).all()
        ),
    }
    lookup = equal_cell.set_index(["method", "calibration_size"])
    results = {
        "schema_version": SCHEMA_VERSION,
        "status": "completed" if all(checks.values()) else "failed",
        "created_at_utc": utc_now(),
        "design": {
            "source_tensor": str(SOURCE_TENSOR.relative_to(RUN_DIR.parents[1])),
            "dataset_model_score_cells": len(datasets),
            "calibration_sizes": calibration_sizes.tolist(),
            "replicates_per_cell": int(draws.shape[2]),
            "risk_target": RISK_TARGET,
            "error_level": DELTA,
            "fixed_family": "0 plus training-score quantiles 0.05,...,1.00, deduplicated",
            "total_label_budget": "m for every method; pilot LTT-style sequence splits the same m labels into floor(m/2) ordering and remaining validation observations",
            "adaptive_ltt_scope": "candidate-specific sequential acquisition is not instantiated because each one-shot labeled case jointly reveals error and score membership for every nested threshold",
            "interpretation": "fixed-test metrics are descriptive because draws reuse one finite calibration pool and test set",
        },
        "headline": {
            str(size): {
                method: {
                    key: float(lookup.loc[(method, size), key])
                    for key in (
                        "deployment_probability",
                        "empirical_test_violation_probability",
                        "mean_test_coverage",
                        "mean_test_risk_with_abstention_zero",
                        "mean_test_risk_among_deployments",
                        "mean_hypotheses_or_unique_visits",
                    )
                }
                for method in METHODS
            }
            for size in calibration_sizes
        },
        "counts": {
            "trial_method_rows": len(trials),
            "cell_summary_rows": len(summary),
            "equal_cell_rows": len(equal_cell),
            "paired_rows": len(paired_rows),
        },
        "checks": checks,
        "artifacts": artifacts,
        "provenance": {
            "script_sha256": sha256_file(Path(__file__).resolve()),
            "source_tensor_sha256": EXPECTED_SOURCE_TENSOR_SHA256,
            "source_trial_sha256": EXPECTED_SOURCE_TRIAL_SHA256,
            "python": os.sys.version,
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "scipy": scipy.__version__,
            "ltt_reference": "Angelopoulos et al., Learn Then Test, Annals of Applied Statistics 2025",
            "adaptive_ltt_reference": "Zecchin et al., Adaptive Learn-then-Test, ICML 2025",
        },
        "runtime_seconds": time.monotonic() - started,
    }
    atomic_json(RUN_DIR / "results.json", results)
    print(json.dumps(results, indent=2, sort_keys=True))
    return 0 if results["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
