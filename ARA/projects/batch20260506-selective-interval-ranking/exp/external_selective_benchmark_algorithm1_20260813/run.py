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
from typing import Any, Callable, Iterable

import numpy as np
import pandas as pd
import sklearn
from scipy.stats import beta, binom, kendalltau
from sklearn.datasets import fetch_openml, load_digits
from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import LabelEncoder, StandardScaler


SCHEMA_VERSION = "ara.external_selective_benchmark_algorithm1.v2"
MASTER_SEED = 20260813
RISK_TARGET = 0.10
DELTA = 0.05
CALIBRATION_SIZES = (100, 250)
REPLICATES = 200
FIXED_FAMILY_SIZE = 21

SCRIPT_PATH = Path(__file__).resolve()
RUN_DIR = SCRIPT_PATH.parent


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_array(*arrays: np.ndarray) -> str:
    digest = hashlib.sha256()
    for array in arrays:
        contiguous = np.ascontiguousarray(array)
        digest.update(str(contiguous.dtype).encode())
        digest.update(np.asarray(contiguous.shape, dtype=np.int64).tobytes())
        digest.update(contiguous.tobytes())
    return digest.hexdigest()


def stable_seed(namespace: str, *parts: Any) -> int:
    payload = "\x1f".join((namespace, *(str(part) for part in parts))).encode()
    return int.from_bytes(hashlib.sha256(payload).digest()[:4], "big")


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


def load_datasets() -> list[dict[str, Any]]:
    digits = load_digits()
    definitions = [
        {
            "name": "sklearn_digits",
            "data": np.asarray(digits.data, dtype=np.float64),
            "target": np.asarray(digits.target),
            "source": "scikit-learn load_digits bundled copy",
            "data_id": None,
            "version": sklearn.__version__,
            "provider_checksum": None,
        }
    ]
    for name, data_id, expected_checksum in (
        ("openml_letter", 6, "9d8a79dccd72f429b67b88387e994db8"),
        ("openml_pendigits", 32, "6e472ab352f3f62cc4087dc78eda8d3d"),
    ):
        dataset = fetch_openml(data_id=data_id, as_frame=False, parser="auto")
        observed_checksum = str(dataset.details.get("md5_checksum"))
        if observed_checksum != expected_checksum:
            raise RuntimeError(
                f"OpenML checksum mismatch for {name}: {observed_checksum}"
            )
        definitions.append(
            {
                "name": name,
                "data": np.asarray(dataset.data, dtype=np.float64),
                "target": np.asarray(dataset.target),
                "source": f"OpenML data_id={data_id}",
                "data_id": data_id,
                "version": int(dataset.details["version"]),
                "provider_checksum": observed_checksum,
            }
        )
    return definitions


def model_factories(seed: int) -> dict[str, Callable[[], Any]]:
    return {
        "multinomial_logistic": lambda: make_pipeline(
            StandardScaler(),
            LogisticRegression(
                C=1.0,
                solver="lbfgs",
                max_iter=1200,
                random_state=seed,
            ),
        ),
        "random_forest": lambda: RandomForestClassifier(
            n_estimators=240,
            min_samples_leaf=1,
            max_features="sqrt",
            random_state=seed,
            n_jobs=-1,
        ),
        "extra_trees": lambda: ExtraTreesClassifier(
            n_estimators=240,
            min_samples_leaf=1,
            max_features="sqrt",
            random_state=seed,
            n_jobs=-1,
        ),
    }


def confidence_scores(probabilities: np.ndarray) -> dict[str, np.ndarray]:
    ordered = np.sort(probabilities, axis=1)
    maximum = ordered[:, -1]
    margin = ordered[:, -1] - ordered[:, -2]
    clipped = np.clip(probabilities, 1.0e-15, 1.0)
    entropy = -np.sum(clipped * np.log(clipped), axis=1)
    entropy_confidence = 1.0 - entropy / math.log(probabilities.shape[1])
    return {
        "max_probability": maximum.astype(np.float32),
        "top_two_margin": margin.astype(np.float32),
        "normalized_negative_entropy": entropy_confidence.astype(np.float32),
    }


def cp_upper_lookup(maximum_n: int, error_level: float) -> np.ndarray:
    output = np.ones((maximum_n + 1, maximum_n + 1), dtype=np.float64)
    for n in range(1, maximum_n + 1):
        values = np.ones(n + 1, dtype=np.float64)
        k = np.arange(n)
        values[:-1] = beta.ppf(1.0 - error_level, k + 1, n - k)
        output[n, : n + 1] = values
    return output


def fixed_actions(
    confidence: np.ndarray,
    errors: np.ndarray,
    thresholds: np.ndarray,
) -> dict[str, dict[str, np.ndarray]]:
    accepted = confidence[:, :, None] >= thresholds[None, None, :]
    accepted_n = accepted.sum(axis=1).astype(np.int16)
    error_n = (accepted & errors[:, :, None].astype(bool)).sum(axis=1).astype(
        np.int16
    )
    family_size = len(thresholds)
    bonferroni_lookup = cp_upper_lookup(confidence.shape[1], DELTA / family_size)
    bounds = bonferroni_lookup[accepted_n, error_n]
    feasible = (accepted_n > 0) & (bounds <= RISK_TARGET)
    has = feasible.any(axis=1)
    bonf_index = np.argmax(feasible, axis=1).astype(np.int16)

    p_values = np.asarray(
        binom.cdf(error_n, accepted_n, RISK_TARGET), dtype=np.float64
    )
    p_values[accepted_n == 0] = 1.0
    order = np.argsort(p_values, axis=1, kind="stable")
    ordered_p = np.take_along_axis(p_values, order, axis=1)
    cutoffs = DELTA / np.arange(family_size, 0, -1)
    passes = ordered_p <= cutoffs[None, :]
    prefix = np.cumprod(passes.astype(np.uint8), axis=1).astype(bool)
    rejected = np.zeros_like(prefix)
    np.put_along_axis(rejected, order, prefix, axis=1)
    holm_has = rejected.any(axis=1)
    holm_index = np.argmax(rejected, axis=1).astype(np.int16)
    rows = np.arange(len(confidence))
    return {
        "bonferroni_clopper_pearson": {
            "deployed": has,
            "index": bonf_index,
            "bound": bounds[rows, bonf_index],
            "p_value": p_values[rows, bonf_index],
            "accepted_n": accepted_n[rows, bonf_index],
            "error_n": error_n[rows, bonf_index],
            "testing_cost": np.full(len(confidence), family_size),
        },
        "holm_exact_binomial": {
            "deployed": holm_has,
            "index": holm_index,
            "bound": np.ones(len(confidence), dtype=float),
            "p_value": p_values[rows, holm_index],
            "accepted_n": accepted_n[rows, holm_index],
            "error_n": error_n[rows, holm_index],
            "testing_cost": np.full(len(confidence), family_size),
        },
    }


def sample_induced_sgr(
    confidence: np.ndarray, errors: np.ndarray
) -> dict[str, np.ndarray]:
    trials, calibration_size = confidence.shape
    visit_count = int(math.ceil(math.log2(calibration_size)))
    lookup = cp_upper_lookup(calibration_size, DELTA / visit_count)
    # Algorithm 1 indexes observations in ascending confidence. Position 1
    # accepts the full sample; increasing positions shrink the accepted suffix.
    order = np.argsort(confidence, axis=1, kind="stable")
    sorted_confidence = np.take_along_axis(confidence, order, axis=1)
    position_min = np.ones(trials, dtype=np.int16)
    position_max = np.full(trials, calibration_size, dtype=np.int16)
    rows = np.arange(trials)
    final_threshold = np.zeros(trials, dtype=np.float32)
    final_position = np.zeros(trials, dtype=np.int16)
    final_bound = np.ones(trials, dtype=np.float64)
    final_n = np.zeros(trials, dtype=np.int16)
    final_k = np.zeros(trials, dtype=np.int16)
    visited_thresholds = np.zeros((trials, visit_count), dtype=np.float32)
    for step in range(visit_count):
        position = (position_min + position_max + 1) // 2
        threshold = sorted_confidence[rows, position - 1]
        accepted = confidence >= threshold[:, None]
        accepted_n = accepted.sum(axis=1).astype(np.int16)
        error_n = (accepted & errors.astype(bool)).sum(axis=1).astype(np.int16)
        bound = lookup[accepted_n, error_n]
        feasible = bound < RISK_TARGET
        visited_thresholds[:, step] = threshold
        final_threshold = threshold
        final_position = position
        final_bound = bound
        final_n = accepted_n
        final_k = error_n
        position_max = np.where(feasible, position, position_max)
        position_min = np.where(feasible, position_min, position)
    deployed = final_bound < RISK_TARGET
    testing_cost = np.asarray(
        [len(np.unique(row)) for row in visited_thresholds], dtype=np.int16
    )
    return {
        "deployed": deployed,
        "threshold": final_threshold,
        "ascending_position": final_position,
        "bound": final_bound,
        "p_value": np.asarray(
            binom.cdf(final_k, final_n, RISK_TARGET), dtype=np.float64
        ),
        "accepted_n": final_n,
        "error_n": final_k,
        "testing_cost": testing_cost,
    }


def evaluate_test(
    confidence: np.ndarray, errors: np.ndarray, threshold: float, deployed: bool
) -> tuple[int, int, float, float, bool]:
    if not deployed:
        return 0, 0, 0.0, 0.0, False
    accepted = confidence >= threshold
    accepted_n = int(accepted.sum())
    error_n = int(errors[accepted].sum())
    risk = error_n / accepted_n if accepted_n else 0.0
    coverage = accepted_n / len(confidence)
    return accepted_n, error_n, risk, coverage, risk > RISK_TARGET


def main() -> int:
    started = time.monotonic()
    datasets = load_datasets()
    cell_records: list[dict[str, Any]] = []
    model_records: list[dict[str, Any]] = []
    rank_records: list[dict[str, Any]] = []
    score_payloads: list[dict[str, Any]] = []

    for dataset_position, dataset in enumerate(datasets):
        name = str(dataset["name"])
        x = np.asarray(dataset["data"], dtype=np.float64)
        y = LabelEncoder().fit_transform(dataset["target"]).astype(np.int16)
        indices = np.arange(len(y))
        train_index, evaluation_index = train_test_split(
            indices,
            train_size=0.50,
            stratify=y,
            random_state=stable_seed("external.train", name),
        )
        calibration_index, test_index = train_test_split(
            evaluation_index,
            test_size=0.50,
            stratify=y[evaluation_index],
            random_state=stable_seed("external.cal_test", name),
        )
        for model_position, (model_name, factory) in enumerate(
            model_factories(stable_seed("external.model", name)).items()
        ):
            fit_started = time.monotonic()
            model = factory()
            model.fit(x[train_index], y[train_index])
            train_probability = np.asarray(
                model.predict_proba(x[train_index]), dtype=np.float64
            )
            calibration_probability = np.asarray(
                model.predict_proba(x[calibration_index]), dtype=np.float64
            )
            test_probability = np.asarray(
                model.predict_proba(x[test_index]), dtype=np.float64
            )
            train_prediction = np.argmax(train_probability, axis=1)
            calibration_prediction = np.argmax(calibration_probability, axis=1)
            test_prediction = np.argmax(test_probability, axis=1)
            calibration_error = (calibration_prediction != y[calibration_index]).astype(
                np.uint8
            )
            test_error = (test_prediction != y[test_index]).astype(np.uint8)
            train_scores = confidence_scores(train_probability)
            calibration_scores = confidence_scores(calibration_probability)
            test_scores = confidence_scores(test_probability)
            model_records.append(
                {
                    "dataset": name,
                    "model": model_name,
                    "n_total": len(y),
                    "n_classes": int(len(np.unique(y))),
                    "n_train": len(train_index),
                    "n_calibration_pool": len(calibration_index),
                    "n_test": len(test_index),
                    "test_accuracy": float(1.0 - test_error.mean()),
                    "fit_runtime_seconds": time.monotonic() - fit_started,
                    "probability_sha256": sha256_array(
                        train_probability.astype(np.float32),
                        calibration_probability.astype(np.float32),
                        test_probability.astype(np.float32),
                    ),
                }
            )
            score_names = list(train_scores)
            for left in range(len(score_names)):
                for right in range(left + 1, len(score_names)):
                    tau = float(
                        kendalltau(
                            calibration_scores[score_names[left]],
                            calibration_scores[score_names[right]],
                        ).statistic
                    )
                    rank_records.append(
                        {
                            "dataset": name,
                            "model": model_name,
                            "score_left": score_names[left],
                            "score_right": score_names[right],
                            "kendall_tau": tau,
                            "rank_equivalent": bool(abs(abs(tau) - 1.0) < 1.0e-12),
                        }
                    )
            for score_name in score_names:
                thresholds = np.concatenate(
                    (
                        np.asarray([0.0]),
                        np.quantile(
                            train_scores[score_name],
                            np.linspace(0.05, 1.0, FIXED_FAMILY_SIZE - 1),
                            method="nearest",
                        ),
                    )
                ).astype(np.float32)
                thresholds = np.unique(thresholds)
                score_payloads.append(
                    {
                        "dataset": name,
                        "model": model_name,
                        "score": score_name,
                        "thresholds": thresholds,
                        "calibration_confidence": calibration_scores[score_name].astype(
                            np.float32
                        ),
                        "calibration_error": calibration_error,
                        "test_confidence": test_scores[score_name].astype(np.float32),
                        "test_error": test_error,
                    }
                )
                cell_records.append(
                    {
                        "dataset": name,
                        "model": model_name,
                        "score": score_name,
                        "fixed_threshold_count": len(thresholds),
                        "minimum_threshold": float(thresholds.min()),
                        "maximum_threshold": float(thresholds.max()),
                    }
                )
        print(f"[{dataset_position + 1}/3] {name} complete", flush=True)

    cell_count = len(score_payloads)
    max_calibration_size = max(CALIBRATION_SIZES)
    maximum_test_n = max(len(payload["test_error"]) for payload in score_payloads)
    maximum_thresholds = max(len(payload["thresholds"]) for payload in score_payloads)
    draw_confidence = np.full(
        (cell_count, len(CALIBRATION_SIZES), REPLICATES, max_calibration_size),
        np.nan,
        dtype=np.float32,
    )
    draw_error = np.full(draw_confidence.shape, 255, dtype=np.uint8)
    test_confidence = np.full((cell_count, maximum_test_n), np.nan, dtype=np.float32)
    test_error = np.full((cell_count, maximum_test_n), 255, dtype=np.uint8)
    test_length = np.zeros(cell_count, dtype=np.uint32)
    fixed_thresholds = np.full(
        (cell_count, maximum_thresholds), np.nan, dtype=np.float32
    )
    fixed_threshold_count = np.zeros(cell_count, dtype=np.uint8)
    trial_rows: list[dict[str, Any]] = []

    for cell_position, payload in enumerate(score_payloads):
        calibration_n = len(payload["calibration_error"])
        test_n = len(payload["test_error"])
        test_length[cell_position] = test_n
        test_confidence[cell_position, :test_n] = payload["test_confidence"]
        test_error[cell_position, :test_n] = payload["test_error"]
        thresholds = payload["thresholds"]
        fixed_threshold_count[cell_position] = len(thresholds)
        fixed_thresholds[cell_position, : len(thresholds)] = thresholds
        for size_position, calibration_size in enumerate(CALIBRATION_SIZES):
            if calibration_size > calibration_n:
                raise RuntimeError(
                    f"Calibration pool too small for {payload['dataset']}: {calibration_n}"
                )
            rng = np.random.default_rng(
                stable_seed(
                    "external.draws",
                    payload["dataset"],
                    payload["model"],
                    payload["score"],
                    calibration_size,
                )
            )
            selections = np.stack(
                [
                    rng.choice(calibration_n, size=calibration_size, replace=False)
                    for _ in range(REPLICATES)
                ]
            )
            current_confidence = payload["calibration_confidence"][selections]
            current_error = payload["calibration_error"][selections]
            draw_confidence[
                cell_position, size_position, :, :calibration_size
            ] = current_confidence
            draw_error[cell_position, size_position, :, :calibration_size] = current_error

            methods = fixed_actions(current_confidence, current_error, thresholds)
            methods["sample_induced_sgr"] = sample_induced_sgr(
                current_confidence, current_error
            )
            for method, values in methods.items():
                for replicate in range(REPLICATES):
                    deployed = bool(values["deployed"][replicate])
                    if method == "sample_induced_sgr":
                        threshold = float(values["threshold"][replicate])
                    else:
                        threshold = float(thresholds[values["index"][replicate]])
                    accepted_n, errors_n, risk, coverage, violation = evaluate_test(
                        payload["test_confidence"],
                        payload["test_error"],
                        threshold,
                        deployed,
                    )
                    trial_rows.append(
                        {
                            "dataset": payload["dataset"],
                            "model": payload["model"],
                            "score": payload["score"],
                            "cell_position": cell_position,
                            "calibration_size": calibration_size,
                            "replicate": replicate,
                            "method": method,
                            "deployed": deployed,
                            "selected_threshold": threshold,
                            "search_final_ascending_position": (
                                int(values["ascending_position"][replicate])
                                if method == "sample_induced_sgr"
                                else -1
                            ),
                            "calibration_bound": float(values["bound"][replicate]),
                            "calibration_p_value": float(values["p_value"][replicate]),
                            "calibration_accepted_n": int(
                                values["accepted_n"][replicate]
                            ),
                            "calibration_error_n": int(values["error_n"][replicate]),
                            "hypotheses_or_unique_visits": int(
                                values["testing_cost"][replicate]
                            ),
                            "test_accepted_n": accepted_n,
                            "test_error_n": errors_n,
                            "test_risk": risk,
                            "test_coverage": coverage,
                            "test_risk_exceeds_target": violation,
                        }
                    )

    trials = pd.DataFrame(trial_rows)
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
                    "reference": reference,
                    "sgr_minus_reference_mean_test_coverage": float(
                        row["sample_induced_sgr"] - row[reference]
                    ),
                }
            )

    tensor_path = RUN_DIR / "external_score_tensors.npz"
    trial_path = RUN_DIR / "external_trial_metrics.parquet"
    cell_path = RUN_DIR / "external_cell_summary.csv"
    equal_path = RUN_DIR / "external_equal_cell_summary.csv"
    paired_path = RUN_DIR / "external_paired_utility.csv"
    rank_path = RUN_DIR / "score_rank_non_equivalence.csv"
    model_path = RUN_DIR / "model_dataset_manifest.csv"
    np.savez_compressed(
        tensor_path,
        schema_version=np.asarray(SCHEMA_VERSION),
        cell_dataset=np.asarray([payload["dataset"] for payload in score_payloads]),
        cell_model=np.asarray([payload["model"] for payload in score_payloads]),
        cell_score=np.asarray([payload["score"] for payload in score_payloads]),
        calibration_sizes=np.asarray(CALIBRATION_SIZES, dtype=np.uint16),
        draw_confidence=draw_confidence,
        draw_error=draw_error,
        draw_error_padding=np.asarray(255, dtype=np.uint8),
        test_confidence=test_confidence,
        test_error=test_error,
        test_length=test_length,
        fixed_thresholds=fixed_thresholds,
        fixed_threshold_count=fixed_threshold_count,
    )
    atomic_parquet(trial_path, trials)
    atomic_csv(cell_path, summary.to_dict("records"))
    atomic_csv(equal_path, equal_cell.to_dict("records"))
    atomic_csv(paired_path, paired_rows)
    atomic_csv(rank_path, rank_records)
    atomic_csv(model_path, model_records)

    artifacts = {}
    for path in (
        tensor_path,
        trial_path,
        cell_path,
        equal_path,
        paired_path,
        rank_path,
        model_path,
    ):
        artifacts[path.name] = {
            "path": path.name,
            "sha256": sha256_file(path),
            "size_bytes": path.stat().st_size,
        }
    rank_frame = pd.DataFrame(rank_records)
    sgr_trials = trials.loc[trials["method"] == "sample_induced_sgr"]
    checks = {
        "three_datasets": len(datasets) == 3,
        "three_models_per_dataset": len(model_records) == 9,
        "three_scores_per_model": cell_count == 27,
        "all_score_pairs_non_equivalent": bool((~rank_frame["rank_equivalent"]).all()),
        "all_trial_rows_present": len(trials)
        == 27 * len(CALIBRATION_SIZES) * REPLICATES * 3,
        "all_test_metrics_finite": bool(
            np.isfinite(trials[["test_risk", "test_coverage"]].to_numpy()).all()
        ),
        "all_sgr_deployments_have_strict_bound": bool(
            (
                trials.loc[
                    (trials["method"] == "sample_induced_sgr")
                    & trials["deployed"],
                    "calibration_bound",
                ]
                < RISK_TARGET
            ).all()
        ),
        "all_sgr_final_positions_in_range": bool(
            (
                (sgr_trials["search_final_ascending_position"] >= 1)
                & (
                    sgr_trials["search_final_ascending_position"]
                    <= sgr_trials["calibration_size"]
                )
            ).all()
        ),
    }
    equal_lookup = equal_cell.set_index(["method", "calibration_size"])
    results = {
        "schema_version": SCHEMA_VERSION,
        "status": "completed" if all(checks.values()) else "failed",
        "created_at_utc": utc_now(),
        "design": {
            "datasets": [
                {
                    "name": dataset["name"],
                    "source": dataset["source"],
                    "data_id": dataset["data_id"],
                    "version": dataset["version"],
                    "provider_checksum": dataset["provider_checksum"],
                    "local_array_sha256": sha256_array(
                        dataset["data"], np.asarray(dataset["target"]).astype("U")
                    ),
                }
                for dataset in datasets
            ],
            "models": list(model_factories(MASTER_SEED)),
            "scores": list(confidence_scores(np.asarray([[0.6, 0.3, 0.1]]))),
            "split": "50% frozen model fitting, 25% calibration pool, 25% untouched test, all stratified and prespecified",
            "calibration_sizes": list(CALIBRATION_SIZES),
            "calibration_draws_per_cell": REPLICATES,
            "fixed_family": "0 plus training-confidence quantiles 0.05,...,1.00, deduplicated before testing",
            "sample_induced_search": "Geifman--El-Yaniv Algorithm 1 in the published ascending-confidence position coordinate, strict bound comparison, and ceil(log2(m)) visits",
            "interpretation": "external test comparisons are descriptive because calibration draws reuse a fixed finite pool and test set",
        },
        "headline": {
            str(size): {
                method: {
                    key: float(equal_lookup.loc[(method, size), key])
                    for key in (
                        "deployment_probability",
                        "empirical_test_violation_probability",
                        "mean_test_coverage",
                        "mean_test_risk_with_abstention_zero",
                        "mean_test_risk_among_deployments",
                        "mean_hypotheses_or_unique_visits",
                    )
                }
                for method in (
                    "bonferroni_clopper_pearson",
                    "holm_exact_binomial",
                    "sample_induced_sgr",
                )
            }
            for size in CALIBRATION_SIZES
        },
        "counts": {
            "dataset_model_score_cells": cell_count,
            "trial_method_rows": len(trials),
            "model_fits": len(model_records),
            "rank_comparisons": len(rank_records),
        },
        "checks": checks,
        "artifacts": artifacts,
        "provenance": {
            "script_sha256": sha256_file(SCRIPT_PATH),
            "python": os.sys.version,
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "scikit_learn": sklearn.__version__,
            "master_seed": MASTER_SEED,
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
