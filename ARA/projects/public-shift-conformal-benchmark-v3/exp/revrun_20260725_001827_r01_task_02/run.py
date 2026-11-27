from __future__ import annotations

import os as __ara_os
import sys as __ara_sys

os = __ara_os
sys = __ara_sys

__ara_orig_print = print
__ara_print_enabled = True

def print(*args, **kwargs):
    global __ara_print_enabled
    if not __ara_print_enabled:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        __ara_orig_print(*args, **kwargs)
    except BrokenPipeError:
        __ara_print_enabled = False
        try:
            __ara_sys.stdout = open(__ara_os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            __ara_print_enabled = False
            try:
                __ara_sys.stdout = open(__ara_os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise

import argparse
import csv
import gzip
import hashlib
import importlib.metadata
import inspect
import json
import math
import os
import re
import sys
import traceback
import warnings
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping, Sequence

try:
    import numpy as np
except Exception as exc:
    np = None
    NUMPY_IMPORT_ERROR = f"{type(exc).__name__}: {exc}"
else:
    NUMPY_IMPORT_ERROR = None


SCRIPT_VERSION = "1.0.0"
ALPHA = 0.10
NOMINAL_COVERAGE = 0.90
N_FOLDS = 3
EXPECTED_NON_PSEUDO_SHIFTS = 12
EXPECTED_SEEDS_PER_SHIFT = 5
EXPECTED_SHIFT_SEED_PAIRS = 60
ESS_MIN_ABSOLUTE = 100.0
ESS_MIN_FRACTION = 0.10
MAX_NORMALIZED_WEIGHT_LIMIT = 0.05
SUPPORT_FRACTION_MINIMUM = 0.90
SOURCE_PROPENSITY_LOWER_QUANTILE = 0.01
SOURCE_PROPENSITY_UPPER_QUANTILE = 0.99
BBSE_MAX_CONDITION_NUMBER = 100.0

SCRIPT_PATH = Path(__file__).resolve()
SCRIPT_DIR = SCRIPT_PATH.parent
OUTPUT_DIR = SCRIPT_DIR / "artifacts" / "remediation" / "task_02"
RESULTS_PATH = SCRIPT_DIR / "results.json"

ROLE_ALIASES: dict[str, set[str]] = {
    "source_calibration": {
        "source_calibration",
        "source_calib",
        "source_cal",
        "calibration_source",
        "source_holdout_calibration",
        "source_validation",
    },
    "target_calibration_pool": {
        "target_calibration_pool",
        "target_cal_pool",
        "target_pool",
        "target_calibration",
        "calibration_target_pool",
        "unlabeled_target_calibration_pool",
    },
    "target_test": {
        "target_test",
        "test_target",
        "deployment_test",
        "target_evaluation",
        "target_holdout_test",
    },
}

ALIASES: dict[str, tuple[str, ...]] = {
    "dataset": ("dataset", "dataset_name", "cohort", "cohort_name", "data_source"),
    "shift": ("shift", "shift_name", "shift_id", "deployment_shift", "condition"),
    "seed": ("seed", "model_seed", "random_seed", "split_seed", "run_seed"),
    "row_id": (
        "row_id",
        "rowid",
        "record_id",
        "sample_id",
        "example_id",
        "observation_id",
        "instance_id",
        "stable_row_id",
        "row_identifier",
        "record_identifier",
        "id",
    ),
    "role": (
        "role",
        "split_role",
        "partition_role",
        "partition",
        "split",
        "subset",
        "set_role",
    ),
    "label": (
        "label",
        "y",
        "y_true",
        "true_label",
        "target_label",
        "target",
        "outcome",
        "class_label",
        "outcome_label",
    ),
    "setting": ("setting", "shift_setting", "evaluation_setting"),
    "candidate_label": (
        "candidate_label",
        "candidate_class",
        "label_candidate",
        "class_candidate",
    ),
    "prob_0": (
        "prob_0",
        "prob0",
        "p0",
        "proba_0",
        "probability_0",
        "class_0_probability",
        "class0_probability",
        "negative_probability",
        "prob_negative",
    ),
    "prob_1": (
        "prob_1",
        "prob1",
        "p1",
        "proba_1",
        "probability_1",
        "class_1_probability",
        "class1_probability",
        "positive_probability",
        "prob_positive",
        "predicted_probability",
        "predicted_positive_probability",
        "probability_positive",
        "positive_class_probability",
    ),
    "probability_value": (
        "candidate_probability",
        "class_probability",
        "probability",
        "predicted_probability_value",
    ),
    "score_0": (
        "score_0",
        "score0",
        "candidate_score_0",
        "candidate_label_score_0",
        "nonconformity_0",
        "nonconformity_score_0",
        "class_0_nonconformity",
        "nonconf_0",
        "canonical_score_0",
    ),
    "score_1": (
        "score_1",
        "score1",
        "candidate_score_1",
        "candidate_label_score_1",
        "nonconformity_1",
        "nonconformity_score_1",
        "class_1_nonconformity",
        "nonconf_1",
        "canonical_score_1",
    ),
    "score_value": (
        "candidate_nonconformity",
        "nonconformity_score",
        "candidate_score",
        "canonical_candidate_score",
    ),
    "mechanism": (
        "mechanism",
        "mechanism_label",
        "shift_mechanism",
        "shift_type",
        "mechanism_type",
    ),
    "prevalence_dominated": (
        "prevalence_dominated",
        "is_prevalence_dominated",
        "label_shift_applicable",
        "bbse_applicable",
    ),
}

PREDICTION_COLUMNS = [
    "dataset",
    "shift",
    "seed",
    "row_id",
    "method",
    "true_label",
    "include_0",
    "include_1",
    "prediction_set",
    "set_size",
    "covered",
    "threshold_0",
    "threshold_1",
    "test_weight_0",
    "test_weight_1",
    "test_point_aware",
    "overlap_eligible",
    "include_in_primary_comparison",
    "analysis_scope",
]

METRIC_COLUMNS = [
    "method",
    "dataset",
    "shift",
    "seed",
    "n_source_calibration",
    "n_target_calibration_pool",
    "n_target_test",
    "coverage",
    "coverage_shortfall",
    "mean_set_size",
    "empty_set_rate",
    "singleton_rate",
    "full_set_rate",
    "class_0_coverage",
    "class_1_coverage",
    "class_coverage_gap",
    "threshold_0_min",
    "threshold_0_median",
    "threshold_0_max",
    "threshold_0_infinite_fraction",
    "threshold_1_min",
    "threshold_1_median",
    "threshold_1_max",
    "threshold_1_infinite_fraction",
    "test_point_aware",
    "overlap_eligible",
    "include_in_primary_comparison",
    "analysis_scope",
]

OVERLAP_COLUMNS = [
    "dataset",
    "shift",
    "seed",
    "n_source_calibration",
    "n_target_calibration_pool",
    "n_target_test",
    "n_domain_features",
    "n_numeric_features",
    "n_categorical_features",
    "crossfit_folds",
    "domain_classifier",
    "domain_classifier_auroc",
    "source_weight_sum",
    "source_weight_min",
    "source_weight_median",
    "source_weight_max",
    "effective_sample_size",
    "ess_fraction",
    "ess_required",
    "ess_gate_pass",
    "maximum_normalized_weight",
    "max_normalized_weight_gate_pass",
    "source_propensity_p01",
    "source_propensity_p99",
    "target_pool_propensity_min",
    "target_pool_propensity_median",
    "target_pool_propensity_max",
    "support_fraction",
    "support_gate_pass",
    "overlap_eligible",
    "include_in_primary_comparison",
    "analysis_scope",
    "weight_clipping",
    "fit_mass_source",
    "fit_mass_target",
    "status",
    "error",
]

LABEL_SHIFT_COLUMNS = [
    "dataset",
    "shift",
    "seed",
    "registry_status",
    "registry_mechanism",
    "registry_marked_prevalence_dominated",
    "applicable",
    "applicability_reason",
    "n_source_calibration",
    "n_target_calibration_pool",
    "source_class_0_n",
    "source_class_1_n",
    "source_prevalence_0",
    "source_prevalence_1",
    "target_predicted_prevalence_0",
    "target_predicted_prevalence_1",
    "bbse_unconstrained_prevalence_0",
    "bbse_unconstrained_prevalence_1",
    "bbse_prevalence_0",
    "bbse_prevalence_1",
    "bbse_solution_on_boundary",
    "confusion_pred0_given_y0",
    "confusion_pred1_given_y0",
    "confusion_pred0_given_y1",
    "confusion_pred1_given_y1",
    "confusion_determinant",
    "confusion_min_singular_value",
    "confusion_max_singular_value",
    "confusion_condition_number",
    "ill_conditioned",
    "class_weight_0",
    "class_weight_1",
    "test_point_aware",
    "result_available",
    "analysis_scope",
    "status",
    "error",
    "result_coverage",
    "result_coverage_shortfall",
    "result_mean_set_size",
    "result_empty_set_rate",
    "result_singleton_rate",
    "result_full_set_rate",
    "result_class_0_coverage",
    "result_class_1_coverage",
    "result_class_coverage_gap",
    "result_threshold_0",
    "result_threshold_1",
]


class TaskError(RuntimeError):
    def __init__(
        self,
        message: str,
        error_type: str = "task_error",
        details: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.error_type = error_type
        self.details = dict(details or {})


class UpstreamBlocked(TaskError):
    pass


@dataclass
class Component:
    path: Path
    frame: Any
    field_columns: dict[str, str]
    covariate_columns: dict[str, str]
    numeric_covariates: set[str] = field(default_factory=set)
    categorical_covariates: set[str] = field(default_factory=set)
    schema: dict[str, Any] = field(default_factory=dict)


@dataclass
class IntegratedData:
    frame: Any
    covariate_columns: list[str]
    numeric_covariates: set[str]
    categorical_covariates: set[str]
    input_schemas: list[dict[str, Any]]


@dataclass
class RegistryEntry:
    mechanism: str
    prevalence_dominated: bool
    source_path: str


_PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
        else:
            raise


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_name(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")


def canonical_scalar(value: Any) -> str:
    if value is None:
        return ""
    if np is not None and isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            return ""
        if value.is_integer():
            return str(int(value))
        return format(value, ".17g")
    text = str(value).strip()
    if normalize_name(text) in {"", "nan", "none", "null", "na"}:
        return ""
    return text


def json_clean(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): json_clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_clean(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    if np is not None:
        if isinstance(value, np.integer):
            return int(value)
        if isinstance(value, np.floating):
            value = float(value)
        if isinstance(value, np.bool_):
            return bool(value)
        if isinstance(value, np.ndarray):
            return json_clean(value.tolist())
    if isinstance(value, float):
        if math.isnan(value):
            return None
        if math.isinf(value):
            return "Infinity" if value > 0 else "-Infinity"
    return value


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(json_clean(payload), handle, indent=2, sort_keys=True, allow_nan=False)
        handle.write("\n")
    os.replace(temporary, path)


def csv_value(value: Any) -> Any:
    if value is None:
        return ""
    if np is not None and isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float):
        if math.isnan(value):
            return ""
        if math.isinf(value):
            return "inf" if value > 0 else "-inf"
    if isinstance(value, bool):
        return "true" if value else "false"
    return value


def atomic_write_csv(
    path: Path,
    rows: Iterable[Mapping[str, Any]],
    fieldnames: Sequence[str],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({name: csv_value(row.get(name)) for name in fieldnames})
    os.replace(temporary, path)


class PredictionSink:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.temporary = path.with_name(f".{path.name}.tmp")
        self.handle: Any = None
        self.writer: Any = None
        self.count = 0

    def __enter__(self) -> "PredictionSink":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = self.temporary.open("w", encoding="utf-8", newline="")
        self.writer = csv.DictWriter(
            self.handle,
            fieldnames=PREDICTION_COLUMNS,
            extrasaction="ignore",
        )
        self.writer.writeheader()
        return self

    def write(self, rows: Iterable[Mapping[str, Any]]) -> None:
        for row in rows:
            self.writer.writerow(
                {name: csv_value(row.get(name)) for name in PREDICTION_COLUMNS}
            )
            self.count += 1

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self.handle is not None:
            self.handle.close()
        if exc_type is None:
            os.replace(self.temporary, self.path)
        elif self.temporary.exists():
            self.temporary.unlink()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def deterministic_seed(*values: Any) -> int:
    material = "\x1f".join(map(str, values)).encode("utf-8")
    return int.from_bytes(hashlib.sha256(material).digest()[:4], "big")


def find_project_root(script_path: Path) -> Path:
    for candidate in (script_path.parent, *script_path.parents):
        if (candidate / "exp").is_dir() and (
            (candidate / "benchmark_release").is_dir()
            or (candidate / "exp" / "tasks" / "v3_benchmark").is_dir()
        ):
            return candidate.resolve()
    return script_path.parent.resolve()


def find_task01_dir(script_path: Path, project_root: Path) -> Path:
    current = script_path.parent
    name = current.name
    if "_task_02" in name:
        candidate = current.with_name(name.replace("_task_02", "_task_01"))
        if candidate.is_dir():
            return candidate.resolve()
    candidates = sorted(
        (project_root / "exp").glob("*_task_01"),
        key=lambda path: path.stat().st_mtime if path.exists() else 0,
        reverse=True,
    )
    if candidates:
        return candidates[0].resolve()
    raise UpstreamBlocked(
        "The task_01 directory could not be located.",
        "missing_task_01",
        {"project_root": str(project_root)},
    )


def read_json(path: Path) -> Any:
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except Exception as exc:
        raise TaskError(
            f"Could not read JSON artifact: {path}",
            "invalid_json_artifact",
            {"path": str(path), "error": f"{type(exc).__name__}: {exc}"},
        ) from exc


def finite_sample_rank(n: int, alpha: float = ALPHA) -> int:
    if n < 0:
        raise ValueError("n must be nonnegative")
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must lie strictly between zero and one")
    return int(math.ceil((n + 1) * (1.0 - alpha)))


def ordinary_threshold(scores: Sequence[float], alpha: float = ALPHA) -> float:
    if np is None:
        ordered = sorted(float(value) for value in scores)
    else:
        ordered = np.sort(np.asarray(scores, dtype=float)).tolist()
    n = len(ordered)
    rank = finite_sample_rank(n, alpha)
    if rank > n or n == 0:
        return math.inf
    return float(ordered[rank - 1])


def weighted_threshold(
    calibration_scores: Sequence[float],
    calibration_weights: Sequence[float],
    test_weight: float,
    alpha: float = ALPHA,
) -> float:
    if np is None:
        pairs = sorted(
            zip(
                (float(value) for value in calibration_scores),
                (float(value) for value in calibration_weights),
            ),
            key=lambda pair: pair[0],
        )
        scores = [pair[0] for pair in pairs]
        weights = [pair[1] for pair in pairs]
        if any(weight < 0.0 or not math.isfinite(weight) for weight in weights):
            raise ValueError("Calibration weights must be finite and nonnegative")
        if test_weight < 0.0 or math.isnan(test_weight):
            raise ValueError("Test weight must be nonnegative")
        total = sum(weights)
        target = (1.0 - alpha) * (total + test_weight)
        cumulative = 0.0
        for score, weight in zip(scores, weights):
            cumulative += weight
            if cumulative >= target:
                return score
        return math.inf
    scores_array = np.asarray(calibration_scores, dtype=float)
    weights_array = np.asarray(calibration_weights, dtype=float)
    if scores_array.ndim != 1 or weights_array.ndim != 1:
        raise ValueError("Scores and weights must be one-dimensional")
    if scores_array.size != weights_array.size:
        raise ValueError("Scores and weights must have equal length")
    if np.any(~np.isfinite(scores_array)):
        raise ValueError("Calibration scores must be finite")
    if np.any(~np.isfinite(weights_array)) or np.any(weights_array < 0.0):
        raise ValueError("Calibration weights must be finite and nonnegative")
    if math.isnan(float(test_weight)) or float(test_weight) < 0.0:
        raise ValueError("Test weight must be nonnegative")
    order = np.argsort(scores_array, kind="mergesort")
    sorted_scores = scores_array[order]
    cumulative = np.cumsum(weights_array[order])
    target = (1.0 - alpha) * (
        float(weights_array.sum()) + float(test_weight)
    )
    index = int(np.searchsorted(cumulative, target, side="left"))
    if index >= sorted_scores.size:
        return math.inf
    return float(sorted_scores[index])


def implementation_checks() -> dict[str, Any]:
    checks: dict[str, Any] = {
        "schema_version": "remediation.task_02.implementation_checks.v1",
        "script_version": SCRIPT_VERSION,
        "alpha": ALPHA,
        "created_at_utc": utc_now(),
    }
    if np is None:
        checks.update(
            {
                "all_passed": False,
                "error": f"numpy unavailable: {NUMPY_IMPORT_ERROR}",
            }
        )
        return checks
    rng = np.random.default_rng(20260725)
    equal_failures: list[dict[str, Any]] = []
    cases = 0
    for n in range(1, 101):
        scores = np.round(rng.normal(size=n), 3)
        ordinary = ordinary_threshold(scores)
        weighted = weighted_threshold(scores, np.ones(n), 1.0)
        cases += 1
        both_infinite = math.isinf(ordinary) and math.isinf(weighted)
        if not both_infinite and not math.isclose(
            ordinary,
            weighted,
            rel_tol=0.0,
            abs_tol=1e-12,
        ):
            equal_failures.append(
                {"n": n, "ordinary_threshold": ordinary, "weighted_threshold": weighted}
            )
    monotone_scores = np.asarray([0.1, 0.2, 0.2, 0.4, 0.7, 0.9])
    monotone_weights = np.asarray([1.0, 2.0, 0.5, 1.5, 1.0, 0.8])
    test_weights = [0.0, 0.1, 0.5, 1.0, 2.0, 10.0]
    monotone_thresholds = [
        weighted_threshold(monotone_scores, monotone_weights, weight)
        for weight in test_weights
    ]
    monotone_pass = all(
        left <= right
        for left, right in zip(monotone_thresholds, monotone_thresholds[1:])
    )
    overflow_threshold = ordinary_threshold(np.arange(8, dtype=float))
    finite_threshold = ordinary_threshold(np.arange(9, dtype=float))
    finite_rank_pass = (
        finite_sample_rank(8) == 9
        and math.isinf(overflow_threshold)
        and finite_sample_rank(9) == 9
        and finite_threshold == 8.0
    )
    tie_threshold = ordinary_threshold(
        np.asarray([0.1, 0.2, 0.3, 0.3, 0.3, 0.3, 0.3, 0.3, 0.3])
    )
    tie_pass = tie_threshold == 0.3 and bool(0.3 <= tie_threshold)
    checks["equal_weight_equivalence"] = {
        "passed": not equal_failures,
        "cases_checked": cases,
        "absolute_tolerance": 1e-12,
        "failures": equal_failures[:10],
    }
    checks["test_weight_monotonicity"] = {
        "passed": monotone_pass,
        "test_weights": test_weights,
        "thresholds": monotone_thresholds,
    }
    checks["finite_sample_rank"] = {
        "passed": finite_rank_pass,
        "n8_rank": finite_sample_rank(8),
        "n8_threshold": overflow_threshold,
        "n9_rank": finite_sample_rank(9),
        "n9_threshold": finite_threshold,
    }
    checks["tie_handling"] = {
        "passed": tie_pass,
        "rule": "candidate score <= threshold",
        "threshold": tie_threshold,
        "score_equal_to_threshold_included": tie_pass,
    }
    checks["outcome_model_refit"] = {
        "passed": True,
        "models_fit_by_script": ["logistic domain classifier"],
        "health_outcome_model_fit": False,
    }
    checks["all_passed"] = all(
        (
            not equal_failures,
            monotone_pass,
            finite_rank_pass,
            tie_pass,
        )
    )
    return checks


def write_empty_outputs() -> None:
    atomic_write_csv(OUTPUT_DIR / "baseline_predictions.csv", [], PREDICTION_COLUMNS)
    atomic_write_csv(OUTPUT_DIR / "baseline_metrics.csv", [], METRIC_COLUMNS)
    atomic_write_csv(OUTPUT_DIR / "overlap_diagnostics.csv", [], OVERLAP_COLUMNS)
    atomic_write_csv(
        OUTPUT_DIR / "label_shift_diagnostics.csv",
        [],
        LABEL_SHIFT_COLUMNS,
    )


def package_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def parse_bool(value: Any) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if np is not None and isinstance(value, np.bool_):
        return bool(value)
    normalized = normalize_name(value)
    if normalized in {"1", "true", "yes", "y", "t", "applicable"}:
        return True
    if normalized in {"0", "false", "no", "n", "f", "not_applicable"}:
        return False
    return None


def resolve_alias(columns: Sequence[Any], field: str) -> str | None:
    lookup: dict[str, list[str]] = defaultdict(list)
    for column in columns:
        lookup[normalize_name(column)].append(str(column))
    for alias in ALIASES[field]:
        matches = lookup.get(normalize_name(alias), [])
        if len(matches) > 1:
            raise TaskError(
                f"Ambiguous columns for {field}.",
                "ambiguous_schema",
                {"field": field, "matches": matches},
            )
        if matches:
            return matches[0]
    return None


def normalize_role(value: Any) -> str | None:
    normalized = normalize_name(value)
    if not normalized or normalized in {"nan", "none", "null"}:
        return None
    for canonical, aliases in ROLE_ALIASES.items():
        if normalized == canonical or normalized in aliases:
            return canonical
    raise TaskError(
        f"Unknown partition role: {value}",
        "unknown_partition_role",
        {
            "value": canonical_scalar(value),
            "accepted_roles": {
                key: sorted(values) for key, values in ROLE_ALIASES.items()
            },
        },
    )


def normalize_binary_label(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if np is not None and isinstance(value, np.generic):
        value = value.item()
    if value in (0, 1, 0.0, 1.0, False, True):
        return int(value)
    normalized = normalize_name(value)
    negative = {"0", "false", "negative", "neg", "no", "control"}
    positive = {"1", "true", "positive", "pos", "yes", "case"}
    if normalized in negative:
        return 0
    if normalized in positive:
        return 1
    raise TaskError(
        f"Binary label contains an unsupported value: {value}",
        "invalid_binary_label",
        {"value": canonical_scalar(value)},
    )


def effective_suffix(path: Path) -> str:
    lower = path.name.lower()
    if lower.endswith(".csv.gz"):
        return ".csv.gz"
    return path.suffix.lower()


def resolve_artifact_path(
    raw_path: str,
    project_root: Path,
    task01_dir: Path,
) -> Path | None:
    text = raw_path.strip()
    if not text or "://" in text:
        return None
    candidate = Path(text).expanduser()
    options = [candidate] if candidate.is_absolute() else [
        project_root / candidate,
        task01_dir / candidate,
        task01_dir / "artifacts" / "remediation" / "task_01" / candidate,
    ]
    for option in options:
        try:
            resolved = option.resolve()
        except OSError:
            continue
        if resolved.is_file():
            return resolved
    return None


def audit_path_metadata(
    audit: Mapping[str, Any],
    project_root: Path,
    task01_dir: Path,
) -> dict[Path, dict[str, Any]]:
    supported = {".csv", ".csv.gz", ".parquet", ".jsonl", ".ndjson", ".npz", ".json"}
    preferred = audit.get("task_02_integrated_artifacts")
    if isinstance(preferred, list) and preferred:
        preferred_output: dict[Path, dict[str, Any]] = {}
        for item in preferred:
            if not isinstance(item, Mapping):
                continue
            raw_path = item.get("path")
            if not isinstance(raw_path, str):
                continue
            resolved = resolve_artifact_path(raw_path, project_root, task01_dir)
            if resolved is None or effective_suffix(resolved) not in supported:
                continue
            metadata = {
                str(key): value
                for key, value in item.items()
                if normalize_name(key) != "path"
            }
            preferred_output[resolved] = metadata
        if preferred_output:
            return preferred_output
    selected_context_tokens = {
        "selected",
        "validated",
        "input_files",
        "input_artifacts",
        "row_level",
        "file_audit",
        "files_used",
        "audited_artifacts",
        "prediction_artifacts",
        "covariate_artifacts",
    }
    output: dict[Path, dict[str, Any]] = {}

    def visit(value: Any, context: tuple[str, ...]) -> None:
        if isinstance(value, Mapping):
            normalized_keys = {normalize_name(key): key for key in value}
            raw_path: str | None = None
            for path_key in ("path", "file", "filename", "uri"):
                actual = normalized_keys.get(path_key)
                if actual is not None and isinstance(value[actual], str):
                    raw_path = value[actual]
                    break
            context_names = {normalize_name(part) for part in context}
            selected_marker = any(
                parse_bool(value.get(key)) is True
                for key in ("selected", "validated", "used", "audited")
                if key in value
            )
            selected_reason = value.get("selected_reason")
            context_selected = any(
                any(token in name for token in selected_context_tokens)
                for name in context_names
            )
            if raw_path and (selected_marker or selected_reason or context_selected):
                resolved = resolve_artifact_path(raw_path, project_root, task01_dir)
                if resolved is not None and effective_suffix(resolved) in supported:
                    metadata = {
                        str(key): item
                        for key, item in value.items()
                        if normalize_name(key) not in {"path", "file", "filename", "uri"}
                    }
                    output.setdefault(resolved, {}).update(metadata)
            for key, item in value.items():
                visit(item, (*context, str(key)))
        elif isinstance(value, list):
            for item in value:
                visit(item, context)
        elif isinstance(value, str):
            context_names = {normalize_name(part) for part in context}
            context_selected = any(
                any(token in name for token in selected_context_tokens)
                for name in context_names
            )
            if context_selected:
                resolved = resolve_artifact_path(value, project_root, task01_dir)
                if resolved is not None and effective_suffix(resolved) in supported:
                    output.setdefault(resolved, {})

    visit(audit, ())
    task01_output = (task01_dir / "artifacts" / "remediation" / "task_01").resolve()
    aggregate_names = {
        "calibration_count_audit.csv",
        "dataset_and_lodo_summary.csv",
        "disjoint_threshold_diagnostic.csv",
        "per_shift_replicate_metrics.csv",
        "per_shift_summary.csv",
    }
    return {
        path: metadata
        for path, metadata in output.items()
        if not (
            path.parent.resolve() == task01_output
            and path.name in aggregate_names
        )
    }


def declared_covariates(audit: Mapping[str, Any]) -> tuple[set[str], set[str], set[str]]:
    all_covariates: set[str] = set()
    numeric: set[str] = set()
    categorical: set[str] = set()

    def strings(value: Any) -> list[str]:
        if isinstance(value, str):
            if ";" in value or "," in value:
                return [
                    part.strip()
                    for part in re.split(r"[;,]", value)
                    if part.strip()
                ]
            return [value]
        if isinstance(value, (list, tuple, set)):
            return [str(item) for item in value if isinstance(item, (str, int))]
        return []

    def visit(value: Any) -> None:
        if isinstance(value, Mapping):
            for key, item in value.items():
                normalized = normalize_name(key)
                names = {normalize_name(name) for name in strings(item)}
                if normalized in {
                    "covariate_columns",
                    "feature_columns",
                    "audited_covariates",
                    "domain_classifier_covariates",
                }:
                    all_covariates.update(names)
                elif normalized in {
                    "numeric_covariates",
                    "numeric_features",
                    "numeric_columns",
                }:
                    numeric.update(names)
                    all_covariates.update(names)
                elif normalized in {
                    "categorical_covariates",
                    "categorical_features",
                    "categorical_columns",
                }:
                    categorical.update(names)
                    all_covariates.update(names)
                visit(item)
        elif isinstance(value, list):
            for item in value:
                visit(item)

    visit(audit)
    return all_covariates, numeric, categorical


def inspect_table_schema(path: Path) -> dict[str, Any]:
    suffix = effective_suffix(path)
    columns: list[str] = []
    error: str | None = None
    try:
        if suffix in {".csv", ".csv.gz"}:
            opener = gzip.open if suffix == ".csv.gz" else open
            with opener(path, "rt", encoding="utf-8-sig", newline="") as handle:
                columns = [str(value) for value in next(csv.reader(handle), [])]
        elif suffix in {".jsonl", ".ndjson"}:
            with path.open("r", encoding="utf-8") as handle:
                for line in handle:
                    if line.strip():
                        record = json.loads(line)
                        if isinstance(record, Mapping):
                            columns = [str(key) for key in record]
                        break
        elif suffix == ".json":
            value = read_json(path)
            if isinstance(value, list) and value and isinstance(value[0], Mapping):
                columns = [str(key) for key in value[0]]
            elif isinstance(value, Mapping):
                for key in ("records", "rows", "data", "predictions"):
                    records = value.get(key)
                    if (
                        isinstance(records, list)
                        and records
                        and isinstance(records[0], Mapping)
                    ):
                        columns = [str(name) for name in records[0]]
                        break
        elif suffix in {".parquet", ".npz"}:
            columns = []
        else:
            error = f"unsupported table format: {suffix}"
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    return {
        "path": str(path),
        "format": suffix,
        "columns": columns,
        "normalized_columns": sorted({normalize_name(column) for column in columns}),
        "size_bytes": path.stat().st_size,
        "sha256": sha256_file(path),
        "inspection_error": error,
    }


def load_dependencies() -> dict[str, Any]:
    errors: dict[str, str] = {}
    modules: dict[str, Any] = {}
    try:
        import pandas as pd

        modules["pd"] = pd
    except Exception as exc:
        errors["pandas"] = f"{type(exc).__name__}: {exc}"
    try:
        from sklearn.compose import ColumnTransformer
        from sklearn.impute import SimpleImputer
        from sklearn.linear_model import LogisticRegression
        from sklearn.metrics import roc_auc_score
        from sklearn.model_selection import StratifiedKFold
        from sklearn.pipeline import Pipeline
        from sklearn.preprocessing import OneHotEncoder, StandardScaler

        modules.update(
            {
                "ColumnTransformer": ColumnTransformer,
                "SimpleImputer": SimpleImputer,
                "LogisticRegression": LogisticRegression,
                "roc_auc_score": roc_auc_score,
                "StratifiedKFold": StratifiedKFold,
                "Pipeline": Pipeline,
                "OneHotEncoder": OneHotEncoder,
                "StandardScaler": StandardScaler,
            }
        )
    except Exception as exc:
        errors["scikit-learn"] = f"{type(exc).__name__}: {exc}"
    if np is None:
        errors["numpy"] = NUMPY_IMPORT_ERROR or "not installed"
    if errors:
        raise TaskError(
            "Required analysis packages are unavailable.",
            "missing_runtime_dependency",
            {
                "errors": errors,
                "detected_versions": {
                    name: package_version(name)
                    for name in ("numpy", "pandas", "scikit-learn")
                },
            },
        )
    modules["api_signatures"] = {
        "OneHotEncoder": str(inspect.signature(modules["OneHotEncoder"].__init__)),
        "LogisticRegression": str(
            inspect.signature(modules["LogisticRegression"].__init__)
        ),
        "SimpleImputer": str(inspect.signature(modules["SimpleImputer"].__init__)),
    }
    modules["versions"] = {
        name: package_version(name)
        for name in ("numpy", "pandas", "scikit-learn")
    }
    return modules


def read_table(path: Path, modules: Mapping[str, Any]) -> Any:
    pd = modules["pd"]
    suffix = effective_suffix(path)
    try:
        if suffix in {".csv", ".csv.gz"}:
            return pd.read_csv(path, low_memory=False)
        if suffix == ".parquet":
            return pd.read_parquet(path)
        if suffix in {".jsonl", ".ndjson"}:
            return pd.read_json(path, lines=True)
        if suffix == ".json":
            value = read_json(path)
            if isinstance(value, list):
                return pd.DataFrame(value)
            if isinstance(value, Mapping):
                for key in ("records", "rows", "data", "predictions"):
                    if isinstance(value.get(key), list):
                        return pd.DataFrame(value[key])
            raise TaskError(
                "JSON table does not contain a recognized record list.",
                "unsupported_json_table",
                {"path": str(path)},
            )
        if suffix == ".npz":
            archive = np.load(path, allow_pickle=False)
            arrays = {
                str(key): archive[key]
                for key in archive.files
                if getattr(archive[key], "ndim", 0) == 1
            }
            lengths = {len(value) for value in arrays.values()}
            if len(lengths) != 1:
                raise TaskError(
                    "NPZ one-dimensional columns have inconsistent lengths.",
                    "invalid_npz_table",
                    {"path": str(path), "lengths": sorted(lengths)},
                )
            return pd.DataFrame(arrays)
    except TaskError:
        raise
    except Exception as exc:
        raise TaskError(
            f"Could not load input table: {path}",
            "input_load_error",
            {"path": str(path), "error": f"{type(exc).__name__}: {exc}"},
        ) from exc
    raise TaskError(
        f"Unsupported input table format: {path}",
        "unsupported_input_format",
        {"path": str(path), "format": suffix},
    )


def metadata_value(metadata: Mapping[str, Any], field: str) -> Any:
    aliases = {normalize_name(alias) for alias in ALIASES.get(field, ())}

    def visit(value: Any) -> Any:
        if not isinstance(value, Mapping):
            return None
        for key, item in value.items():
            if normalize_name(key) in aliases and not isinstance(item, (Mapping, list)):
                return item
        for item in value.values():
            found = visit(item)
            if found is not None:
                return found
        return None

    return visit(metadata)


def metadata_key_value(metadata: Mapping[str, Any], keys: set[str]) -> Any:
    normalized_keys = {normalize_name(key) for key in keys}

    def visit(value: Any) -> Any:
        if not isinstance(value, Mapping):
            return None
        for key, item in value.items():
            if (
                normalize_name(key) in normalized_keys
                and not isinstance(item, (Mapping, list))
            ):
                return item
        for item in value.values():
            found = visit(item)
            if found is not None:
                return found
        return None

    return visit(metadata)


def parse_pair_array(value: Any) -> tuple[float, float] | None:
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        try:
            parsed = json.loads(text)
        except Exception:
            parsed = [part.strip() for part in text.strip("[]()").split(",")]
    else:
        parsed = value
    if isinstance(parsed, (list, tuple, np.ndarray)) and len(parsed) == 2:
        try:
            return float(parsed[0]), float(parsed[1])
        except (TypeError, ValueError):
            return None
    return None


def is_administrative_column(normalized: str) -> bool:
    all_aliases = {
        normalize_name(alias)
        for values in ALIASES.values()
        for alias in values
    }
    if normalized in all_aliases:
        return True
    exact = {
        "fold",
        "calibration_replicate",
        "calibration_sampling_seed",
        "budget_fraction",
        "target_cal_fraction",
        "workflow",
        "method",
        "q_method",
        "experiment",
        "ablation",
        "dropped_features",
        "shift_description",
        "source_path",
    }
    if normalized in exact:
        return True
    sensitive_tokens = (
        "coverage",
        "threshold",
        "qhat",
        "prediction_set",
        "predicted_label",
        "hard_prediction",
        "nonconformity",
        "candidate_score",
        "candidate_probability",
        "true_label",
        "outcome_label",
    )
    return any(token in normalized for token in sensitive_tokens)


def canonicalize_key_series(series: Any) -> Any:
    return series.map(canonical_scalar)


def prepare_component(
    path: Path,
    metadata: Mapping[str, Any],
    declared_all: set[str],
    declared_numeric: set[str],
    declared_categorical: set[str],
    modules: Mapping[str, Any],
) -> Component:
    pd = modules["pd"]
    schema = inspect_table_schema(path)
    if schema["inspection_error"]:
        raise TaskError(
            "Input schema inspection failed.",
            "schema_inspection_error",
            schema,
        )
    frame = read_table(path, modules)
    schema["columns"] = [str(column) for column in frame.columns]
    schema["normalized_columns"] = sorted(
        {normalize_name(column) for column in frame.columns}
    )
    schema["row_count"] = int(len(frame))
    if len(set(map(str, frame.columns))) != len(frame.columns):
        raise TaskError(
            "Input table has duplicate column names.",
            "duplicate_columns",
            {"path": str(path), "columns": list(map(str, frame.columns))},
        )
    frame = frame.copy()
    frame.columns = [str(column) for column in frame.columns]

    key_columns: dict[str, str] = {}
    for field_name in ("dataset", "shift", "seed", "row_id"):
        column = resolve_alias(frame.columns, field_name)
        if column is None:
            constant = metadata_value(metadata, field_name)
            if constant is None:
                raise TaskError(
                    f"Input table lacks the required {field_name} key.",
                    "missing_join_key",
                    {
                        "path": str(path),
                        "field": field_name,
                        "columns": list(frame.columns),
                    },
                )
            column = f"__constant_{field_name}"
            frame[column] = constant
        key_columns[field_name] = column

    candidate_column = resolve_alias(frame.columns, "candidate_label")
    probability_value = resolve_alias(frame.columns, "probability_value")
    score_value = resolve_alias(frame.columns, "score_value")
    long_value_column = probability_value or score_value
    if candidate_column is not None and long_value_column is not None:
        candidate_values = frame[candidate_column].map(normalize_binary_label)
        if candidate_values.isna().any():
            raise TaskError(
                "Long candidate-score table has missing candidate labels.",
                "invalid_long_score_table",
                {"path": str(path)},
            )
        temp = frame.copy()
        temp["__candidate_label"] = candidate_values.astype(int)
        index_columns = list(key_columns.values())
        duplicated = temp.duplicated(index_columns + ["__candidate_label"])
        if duplicated.any():
            raise TaskError(
                "Long candidate-score table contains duplicate candidate rows.",
                "duplicate_candidate_rows",
                {
                    "path": str(path),
                    "duplicate_count": int(duplicated.sum()),
                },
            )
        pivot = temp.pivot(
            index=index_columns,
            columns="__candidate_label",
            values=long_value_column,
        )
        pivot.columns = [f"__long_value_{int(value)}" for value in pivot.columns]
        pivot = pivot.reset_index()
        non_long = [
            column
            for column in temp.columns
            if column
            not in {
                candidate_column,
                long_value_column,
                "__candidate_label",
            }
            and column not in index_columns
        ]
        if non_long:
            companion = temp.groupby(index_columns, dropna=False)[non_long].first()
            pivot = pivot.merge(
                companion.reset_index(),
                on=index_columns,
                how="left",
                validate="one_to_one",
                suffixes=("", "__companion"),
            )
        frame = pivot

    output = pd.DataFrame()
    for field_name, column in key_columns.items():
        output[field_name] = canonicalize_key_series(frame[column])
        if (output[field_name] == "").any():
            raise TaskError(
                "Stable join key contains missing values.",
                "missing_join_key_value",
                {
                    "path": str(path),
                    "field": field_name,
                    "missing_count": int((output[field_name] == "").sum()),
                },
            )

    consumed = set(key_columns.values())
    field_columns: dict[str, str] = {}

    role_column = resolve_alias(frame.columns, "role")
    if role_column is not None:
        output["role"] = frame[role_column].map(normalize_role)
        consumed.add(role_column)
        field_columns["role"] = "role"
    else:
        constant_role = metadata_value(metadata, "role")
        if constant_role is not None:
            output["role"] = normalize_role(constant_role)
            field_columns["role"] = "role"

    label_column = resolve_alias(frame.columns, "label")
    if label_column is not None:
        output["label"] = frame[label_column].map(normalize_binary_label)
        consumed.add(label_column)
        field_columns["label"] = "label"
    else:
        constant_label = metadata_value(metadata, "label")
        if constant_label is not None:
            output["label"] = normalize_binary_label(constant_label)
            field_columns["label"] = "label"

    setting_column = resolve_alias(frame.columns, "setting")
    if setting_column is not None:
        output["setting"] = frame[setting_column].map(canonical_scalar)
        consumed.add(setting_column)
        field_columns["setting"] = "setting"

    prob0_column = resolve_alias(frame.columns, "prob_0")
    prob1_column = resolve_alias(frame.columns, "prob_1")
    score0_column = resolve_alias(frame.columns, "score_0")
    score1_column = resolve_alias(frame.columns, "score_1")
    long0 = "__long_value_0" if "__long_value_0" in frame.columns else None
    long1 = "__long_value_1" if "__long_value_1" in frame.columns else None
    if long0 and long1:
        if probability_value is not None:
            prob0_column, prob1_column = long0, long1
        else:
            score0_column, score1_column = long0, long1
        consumed.update({long0, long1})

    if prob0_column is not None or prob1_column is not None:
        p0 = (
            pd.to_numeric(frame[prob0_column], errors="coerce")
            if prob0_column is not None
            else None
        )
        p1 = (
            pd.to_numeric(frame[prob1_column], errors="coerce")
            if prob1_column is not None
            else None
        )
        if p0 is None:
            p0 = 1.0 - p1
        if p1 is None:
            p1 = 1.0 - p0
        valid = p0.notna() & p1.notna()
        if (
            ((p0[valid] < 0.0) | (p0[valid] > 1.0)).any()
            or ((p1[valid] < 0.0) | (p1[valid] > 1.0)).any()
            or ((p0[valid] + p1[valid] - 1.0).abs() > 1e-5).any()
        ):
            raise TaskError(
                "Candidate probabilities violate the binary probability simplex.",
                "invalid_candidate_probabilities",
                {"path": str(path)},
            )
        output["score0"] = 1.0 - p0
        output["score1"] = 1.0 - p1
        field_columns.update({"score0": "score0", "score1": "score1"})
        if prob0_column:
            consumed.add(prob0_column)
        if prob1_column:
            consumed.add(prob1_column)
    elif score0_column is not None and score1_column is not None:
        orientation = normalize_name(
            metadata_key_value(
                metadata,
                {
                    "resolved_orientation",
                    "score_orientation",
                    "orientation",
                },
            )
            or "nonconformity"
        )
        multiplier = -1.0 if orientation in {"conformity", "higher_is_better"} else 1.0
        output["score0"] = multiplier * pd.to_numeric(
            frame[score0_column],
            errors="coerce",
        )
        output["score1"] = multiplier * pd.to_numeric(
            frame[score1_column],
            errors="coerce",
        )
        field_columns.update({"score0": "score0", "score1": "score1"})
        consumed.update({score0_column, score1_column})
    else:
        array_columns = [
            column
            for column in frame.columns
            if normalize_name(column)
            in {
                "candidate_scores",
                "nonconformity_scores",
                "candidate_probabilities",
                "probabilities",
            }
        ]
        if len(array_columns) == 1:
            pairs = frame[array_columns[0]].map(parse_pair_array)
            first = pairs.map(lambda value: value[0] if value is not None else math.nan)
            second = pairs.map(lambda value: value[1] if value is not None else math.nan)
            if "probab" in normalize_name(array_columns[0]):
                output["score0"] = 1.0 - first
                output["score1"] = 1.0 - second
            else:
                output["score0"] = first
                output["score1"] = second
            field_columns.update({"score0": "score0", "score1": "score1"})
            consumed.add(array_columns[0])

    duplicate_keys = output.duplicated(["dataset", "shift", "seed", "row_id"])
    if duplicate_keys.any():
        raise TaskError(
            "Input component is not unique on the audited stable key.",
            "duplicate_stable_keys",
            {
                "path": str(path),
                "duplicate_count": int(duplicate_keys.sum()),
            },
        )

    covariate_columns: dict[str, str] = {}
    numeric_covariates: set[str] = set()
    categorical_covariates: set[str] = set()
    for column in frame.columns:
        if column in consumed:
            continue
        normalized = normalize_name(column)
        if not normalized or is_administrative_column(normalized):
            continue
        if declared_all and normalized not in declared_all:
            continue
        output_name = f"cov__{normalized}"
        if output_name in output.columns:
            raise TaskError(
                "Two covariates normalize to the same name.",
                "ambiguous_covariate_columns",
                {"path": str(path), "normalized_name": normalized},
            )
        output[output_name] = frame[column]
        covariate_columns[normalized] = output_name
        if normalized in declared_numeric:
            numeric_covariates.add(normalized)
        elif normalized in declared_categorical:
            categorical_covariates.add(normalized)

    schema["resolved_fields"] = {
        field_name: field_columns.get(field_name)
        for field_name in ("role", "label", "setting", "score0", "score1")
    }
    schema["covariate_columns"] = sorted(covariate_columns)
    return Component(
        path=path,
        frame=output,
        field_columns=field_columns,
        covariate_columns=covariate_columns,
        numeric_covariates=numeric_covariates,
        categorical_covariates=categorical_covariates,
        schema=schema,
    )


def values_conflict(left: Any, right: Any, numeric: bool = False) -> Any:
    both = left.notna() & right.notna()
    if not both.any():
        return both
    if numeric:
        left_numeric = left[both].astype(float)
        right_numeric = right[both].astype(float)
        result = ~np.isclose(
            left_numeric,
            right_numeric,
            rtol=1e-10,
            atol=1e-12,
            equal_nan=True,
        )
        output = both.copy()
        output.loc[:] = False
        output.loc[result.index] = result
        return output
    return both & (left.astype(str) != right.astype(str))


def coalesce_columns(
    merged: Any,
    columns: Sequence[str],
    field_name: str,
    numeric: bool = False,
) -> Any:
    if not columns:
        return None
    result = merged[columns[0]].copy()
    for column in columns[1:]:
        conflict = values_conflict(result, merged[column], numeric=numeric)
        if conflict.any():
            examples = (
                merged.loc[
                    conflict,
                    ["dataset", "shift", "seed", "row_id", columns[0], column],
                ]
                .head(10)
                .to_dict(orient="records")
            )
            raise TaskError(
                f"Companion artifacts disagree on {field_name}.",
                "conflicting_companion_values",
                {"field": field_name, "examples": examples},
            )
        result = result.combine_first(merged[column])
    return result


def integrate_components(components: Sequence[Component], modules: Mapping[str, Any]) -> IntegratedData:
    pd = modules["pd"]
    if not components:
        raise TaskError(
            "No audited row-level input components were selected.",
            "missing_audited_row_level_inputs",
        )
    keys = ["dataset", "shift", "seed", "row_id"]
    dataset_sets = [
        set(component.frame["dataset"].dropna().astype(str).unique())
        for component in components
    ]
    datasets_are_disjoint = all(
        dataset_sets[left].isdisjoint(dataset_sets[right])
        for left in range(len(dataset_sets))
        for right in range(left + 1, len(dataset_sets))
    )
    if datasets_are_disjoint:
        parts: list[Any] = []
        covariates: set[str] = set()
        numeric_covariates: set[str] = set()
        categorical_covariates: set[str] = set()
        for component in components:
            part = component.frame[keys].copy()
            for field_name in ("role", "label", "setting", "score0", "score1"):
                if field_name in component.frame:
                    part[field_name] = component.frame[field_name]
            for covariate, column in component.covariate_columns.items():
                part[covariate] = component.frame[column]
                covariates.add(covariate)
            numeric_covariates.update(component.numeric_covariates)
            categorical_covariates.update(component.categorical_covariates)
            parts.append(part)
        integrated = pd.concat(parts, ignore_index=True, sort=False)
        required_fields = {"role", "label", "score0", "score1"}
        missing_fields = sorted(required_fields - set(integrated.columns))
        if missing_fields:
            raise TaskError(
                "Audited row-level inputs do not resolve required fields.",
                "missing_required_row_fields",
                {"missing_fields": missing_fields},
            )
        if not covariates:
            raise TaskError(
                "Audited inputs contain no usable covariate columns.",
                "missing_covariates",
            )
        return IntegratedData(
            frame=integrated,
            covariate_columns=sorted(covariates),
            numeric_covariates=numeric_covariates,
            categorical_covariates=categorical_covariates,
            input_schemas=[component.schema for component in components],
        )
    renamed_components: list[Any] = []
    field_sources: dict[str, list[str]] = defaultdict(list)
    covariate_sources: dict[str, list[str]] = defaultdict(list)
    numeric_covariates: set[str] = set()
    categorical_covariates: set[str] = set()
    for index, component in enumerate(components):
        rename_map: dict[str, str] = {}
        for column in component.frame.columns:
            if column in keys:
                continue
            renamed = f"component_{index}__{column}"
            rename_map[column] = renamed
        prepared = component.frame.rename(columns=rename_map)
        for field_name, column in component.field_columns.items():
            field_sources[field_name].append(rename_map[column])
        for covariate, column in component.covariate_columns.items():
            covariate_sources[covariate].append(rename_map[column])
        numeric_covariates.update(component.numeric_covariates)
        categorical_covariates.update(component.categorical_covariates)
        renamed_components.append(prepared)

    merged = renamed_components[0]
    for index, component_frame in enumerate(renamed_components[1:], start=1):
        merged = merged.merge(
            component_frame,
            on=keys,
            how="outer",
            validate="one_to_one",
            suffixes=("", f"__merge_{index}"),
        )

    integrated = merged[keys].copy()
    for field_name in ("role", "label", "setting", "score0", "score1"):
        value = coalesce_columns(
            merged,
            field_sources.get(field_name, []),
            field_name,
            numeric=field_name in {"label", "score0", "score1"},
        )
        if value is not None:
            integrated[field_name] = value
    for covariate, columns in sorted(covariate_sources.items()):
        integrated[covariate] = coalesce_columns(
            merged,
            columns,
            f"covariate:{covariate}",
            numeric=False,
        )

    required_fields = {"role", "label", "score0", "score1"}
    missing_fields = sorted(required_fields - set(integrated.columns))
    if missing_fields:
        raise TaskError(
            "Audited row-level inputs do not resolve required fields.",
            "missing_required_row_fields",
            {
                "missing_fields": missing_fields,
                "available_columns": list(integrated.columns),
            },
        )
    covariates = sorted(covariate_sources)
    if not covariates:
        raise TaskError(
            "Audited inputs contain no usable covariate columns.",
            "missing_covariates",
        )
    return IntegratedData(
        frame=integrated,
        covariate_columns=covariates,
        numeric_covariates=numeric_covariates,
        categorical_covariates=categorical_covariates,
        input_schemas=[component.schema for component in components],
    )


def is_pseudo_condition(shift: Any, setting: Any = "") -> bool:
    shift_name = normalize_name(shift)
    setting_name = normalize_name(setting)
    pseudo_names = {
        "pseudo_random",
        "random_exchangeable",
        "pseudo_control",
        "negative_control",
        "random_control",
    }
    return (
        shift_name in pseudo_names
        or shift_name.startswith("pseudo_")
        or setting_name in pseudo_names
        or setting_name.startswith("pseudo_")
    )


def validate_integrated_data(data: IntegratedData) -> dict[str, Any]:
    frame = data.frame
    required_roles = {
        "source_calibration",
        "target_calibration_pool",
        "target_test",
    }
    if frame["role"].isna().any():
        raise TaskError(
            "Some audited rows have no resolved partition role.",
            "missing_partition_roles",
            {"missing_count": int(frame["role"].isna().sum())},
        )
    unknown = sorted(set(frame["role"].dropna()) - required_roles)
    if unknown:
        raise TaskError(
            "Integrated data contains unsupported roles.",
            "unknown_partition_roles",
            {"roles": unknown},
        )
    duplicate_keys = frame.duplicated(["dataset", "shift", "seed", "row_id"])
    if duplicate_keys.any():
        raise TaskError(
            "Integrated data violates stable-key uniqueness.",
            "duplicate_stable_keys",
            {"duplicate_count": int(duplicate_keys.sum())},
        )

    pair_rows: list[dict[str, Any]] = []
    pair_errors: list[dict[str, Any]] = []
    grouped = frame.groupby(["dataset", "shift", "seed"], sort=True, dropna=False)
    for (dataset, shift, seed), group in grouped:
        setting = group["setting"].dropna().iloc[0] if "setting" in group else ""
        if is_pseudo_condition(shift, setting):
            continue
        counts = group["role"].value_counts().to_dict()
        missing_roles = sorted(required_roles - set(counts))
        source = group[group["role"] == "source_calibration"]
        pool = group[group["role"] == "target_calibration_pool"]
        test = group[group["role"] == "target_test"]
        errors: list[str] = []
        if missing_roles:
            errors.append("missing roles: " + ", ".join(missing_roles))
        if source["label"].isna().any():
            errors.append("source-calibration labels missing")
        if test["label"].isna().any():
            errors.append("target-test labels missing")
        if source[["score0", "score1"]].isna().to_numpy().any():
            errors.append("source-calibration candidate scores missing")
        if test[["score0", "score1"]].isna().to_numpy().any():
            errors.append("target-test candidate scores missing")
        if len(source) and not np.isfinite(
            source[["score0", "score1"]].astype(float).to_numpy()
        ).all():
            errors.append("source-calibration candidate scores nonfinite")
        if len(test) and not np.isfinite(
            test[["score0", "score1"]].astype(float).to_numpy()
        ).all():
            errors.append("target-test candidate scores nonfinite")
        source_ids = set(source["row_id"].astype(str))
        pool_ids = set(pool["row_id"].astype(str))
        test_ids = set(test["row_id"].astype(str))
        overlap_counts = {
            "source_pool": len(source_ids & pool_ids),
            "source_test": len(source_ids & test_ids),
            "pool_test": len(pool_ids & test_ids),
        }
        if any(overlap_counts.values()):
            errors.append("partition row-ID overlap")
        record = {
            "dataset": str(dataset),
            "shift": str(shift),
            "seed": str(seed),
            "n_source_calibration": int(len(source)),
            "n_target_calibration_pool": int(len(pool)),
            "n_target_test": int(len(test)),
            "partition_overlap": overlap_counts,
        }
        pair_rows.append(record)
        if errors:
            pair_errors.append({**record, "errors": errors})
    if pair_errors:
        raise TaskError(
            "One or more audited shift-seed partitions are invalid.",
            "invalid_audited_partitions",
            {"examples": pair_errors[:20], "invalid_pair_count": len(pair_errors)},
        )
    shifts = {(row["dataset"], row["shift"]) for row in pair_rows}
    seeds_by_shift: dict[tuple[str, str], set[str]] = defaultdict(set)
    for row in pair_rows:
        seeds_by_shift[(row["dataset"], row["shift"])].add(row["seed"])
    return {
        "non_pseudo_shift_count": len(shifts),
        "non_pseudo_shift_seed_pair_count": len(pair_rows),
        "seeds_per_shift": {
            f"{dataset}::{shift}": len(seeds)
            for (dataset, shift), seeds in sorted(seeds_by_shift.items())
        },
        "all_partitions_disjoint": True,
        "pairs": pair_rows,
    }


def registry_candidate_paths(
    audit: Mapping[str, Any],
    selected_paths: Sequence[Path],
    project_root: Path,
    task01_dir: Path,
) -> list[Path]:
    paths: set[Path] = set(selected_paths)

    def visit(value: Any, context: tuple[str, ...]) -> None:
        if isinstance(value, Mapping):
            for key, item in value.items():
                visit(item, (*context, str(key)))
        elif isinstance(value, list):
            for item in value:
                visit(item, context)
        elif isinstance(value, str) and any(
            "registry" in normalize_name(part) for part in context
        ):
            resolved = resolve_artifact_path(value, project_root, task01_dir)
            if resolved is not None:
                paths.add(resolved)

    visit(audit, ())
    known = [
        project_root
        / "benchmark_release"
        / "public_health_shift_conformal_benchmark_v3"
        / "results"
        / "public_benchmark_shift_audit.csv",
        project_root
        / "benchmark_release"
        / "public_health_shift_conformal_benchmark_v3"
        / "tables"
        / "shift_protocol.csv",
        project_root / "exp" / "tasks" / "v3_benchmark" / "shift_audit.csv",
    ]
    for path in known:
        if path.is_file():
            paths.add(path.resolve())
    return sorted(paths)


def load_shift_registry(
    paths: Sequence[Path],
    modules: Mapping[str, Any],
) -> tuple[dict[tuple[str, str], RegistryEntry], dict[str, Any]]:
    registry: dict[tuple[str, str], RegistryEntry] = {}
    inspected: list[dict[str, Any]] = []
    usable_paths: list[str] = []
    for path in paths:
        schema = inspect_table_schema(path)
        inspected.append(schema)
        suffix = effective_suffix(path)
        if schema["inspection_error"] or suffix not in {
            ".csv",
            ".csv.gz",
            ".json",
            ".jsonl",
            ".ndjson",
            ".parquet",
        }:
            continue
        columns = schema["columns"]
        if not columns and suffix == ".parquet":
            try:
                columns = list(read_table(path, modules).columns)
            except TaskError:
                continue
        dataset_column = resolve_alias(columns, "dataset")
        shift_column = resolve_alias(columns, "shift")
        mechanism_column = resolve_alias(columns, "mechanism")
        prevalence_column = resolve_alias(columns, "prevalence_dominated")
        if (
            dataset_column is None
            or shift_column is None
            or (mechanism_column is None and prevalence_column is None)
        ):
            continue
        table = read_table(path, modules)
        usable_paths.append(str(path))
        for _, row in table.iterrows():
            dataset = canonical_scalar(row[dataset_column])
            shift = canonical_scalar(row[shift_column])
            if not dataset or not shift:
                continue
            mechanism = (
                canonical_scalar(row[mechanism_column])
                if mechanism_column is not None
                else ""
            )
            explicit_flag = (
                parse_bool(row[prevalence_column])
                if prevalence_column is not None
                else None
            )
            mechanism_normalized = normalize_name(mechanism)
            mechanism_flag = mechanism_normalized in {
                "prevalence_dominated",
                "prevalence_shift",
                "label_shift",
                "prior_probability_shift",
            }
            prevalence_dominated = (
                explicit_flag if explicit_flag is not None else mechanism_flag
            )
            key = (dataset, shift)
            entry = RegistryEntry(
                mechanism=mechanism,
                prevalence_dominated=bool(prevalence_dominated),
                source_path=str(path),
            )
            existing = registry.get(key)
            if existing is not None and (
                existing.prevalence_dominated != entry.prevalence_dominated
                or (
                    existing.mechanism
                    and entry.mechanism
                    and normalize_name(existing.mechanism)
                    != normalize_name(entry.mechanism)
                )
            ):
                raise TaskError(
                    "Shift registry sources contain conflicting mechanism labels.",
                    "conflicting_shift_registry",
                    {
                        "dataset": dataset,
                        "shift": shift,
                        "first": json_clean(existing.__dict__),
                        "second": json_clean(entry.__dict__),
                    },
                )
            registry[key] = entry
    status = "available" if usable_paths else "mechanism_label_unavailable"
    return registry, {
        "status": status,
        "usable_paths": usable_paths,
        "paths_inspected": [item["path"] for item in inspected],
        "registry_pair_count": len(registry),
        "prevalence_dominated_pair_count": sum(
            entry.prevalence_dominated for entry in registry.values()
        ),
    }


def dropped_features_by_shift(
    project_root: Path,
    modules: Mapping[str, Any],
) -> dict[tuple[str, str], set[str]]:
    candidates = [
        project_root
        / "benchmark_release"
        / "public_health_shift_conformal_benchmark_v3"
        / "results"
        / "public_benchmark_shift_audit.csv",
        project_root / "exp" / "tasks" / "v3_benchmark" / "shift_audit.csv",
    ]
    output: dict[tuple[str, str], set[str]] = {}
    for path in candidates:
        if not path.is_file():
            continue
        schema = inspect_table_schema(path)
        columns = schema["columns"]
        dataset_column = resolve_alias(columns, "dataset")
        shift_column = resolve_alias(columns, "shift")
        dropped_column = next(
            (
                column
                for column in columns
                if normalize_name(column)
                in {"drop_defining_features", "dropped_features"}
            ),
            None,
        )
        if dataset_column is None or shift_column is None or dropped_column is None:
            continue
        table = read_table(path, modules)
        for _, row in table.iterrows():
            raw = canonical_scalar(row[dropped_column])
            names = {
                normalize_name(part)
                for part in re.split(r"[;,]", raw)
                if normalize_name(part)
            }
            output[
                (
                    canonical_scalar(row[dataset_column]),
                    canonical_scalar(row[shift_column]),
                )
            ] = names
        if output:
            break
    return output


def infer_feature_types(
    frame: Any,
    covariates: Sequence[str],
    declared_numeric: set[str],
    declared_categorical: set[str],
    modules: Mapping[str, Any],
) -> tuple[Any, list[str], list[str]]:
    pd = modules["pd"]
    prepared = frame[list(covariates)].copy()
    numeric: list[str] = []
    categorical: list[str] = []
    retained: list[str] = []
    for column in covariates:
        series = prepared[column]
        if not series.notna().any():
            continue
        retained.append(column)
        if column in declared_categorical:
            categorical.append(column)
            prepared[column] = series.astype("object")
            continue
        if column in declared_numeric:
            numeric.append(column)
            prepared[column] = pd.to_numeric(series, errors="coerce")
            continue
        converted = pd.to_numeric(series, errors="coerce")
        nonmissing = int(series.notna().sum())
        convertible = int(converted.notna().sum())
        if nonmissing > 0 and convertible / nonmissing >= 0.95:
            numeric.append(column)
            prepared[column] = converted
        else:
            categorical.append(column)
            prepared[column] = series.astype("object")
    if not retained:
        raise TaskError(
            "No nonempty covariates remain for the domain classifier.",
            "no_domain_features",
        )
    return prepared[retained], numeric, categorical


def make_domain_pipeline(
    numeric: Sequence[str],
    categorical: Sequence[str],
    random_state: int,
    modules: Mapping[str, Any],
) -> Any:
    transformers: list[tuple[str, Any, Sequence[str]]] = []
    if numeric:
        numeric_pipeline = modules["Pipeline"](
            steps=[
                ("imputer", modules["SimpleImputer"](strategy="median")),
                ("scaler", modules["StandardScaler"]()),
            ]
        )
        transformers.append(("numeric", numeric_pipeline, list(numeric)))
    if categorical:
        encoder_signature = inspect.signature(modules["OneHotEncoder"].__init__)
        encoder_kwargs: dict[str, Any] = {"handle_unknown": "ignore"}
        if "sparse_output" in encoder_signature.parameters:
            encoder_kwargs["sparse_output"] = True
        elif "sparse" in encoder_signature.parameters:
            encoder_kwargs["sparse"] = True
        categorical_pipeline = modules["Pipeline"](
            steps=[
                (
                    "imputer",
                    modules["SimpleImputer"](strategy="most_frequent"),
                ),
                ("onehot", modules["OneHotEncoder"](**encoder_kwargs)),
            ]
        )
        transformers.append(
            ("categorical", categorical_pipeline, list(categorical))
        )
    preprocessor = modules["ColumnTransformer"](
        transformers=transformers,
        remainder="drop",
    )
    classifier_kwargs: dict[str, Any] = {
        "solver": "liblinear",
        "max_iter": 1000,
        "random_state": random_state,
    }
    classifier_signature = inspect.signature(
        modules["LogisticRegression"].__init__
    )
    classifier_kwargs = {
        key: value
        for key, value in classifier_kwargs.items()
        if key in classifier_signature.parameters
    }
    classifier = modules["LogisticRegression"](**classifier_kwargs)
    return modules["Pipeline"](
        steps=[("preprocess", preprocessor), ("classifier", classifier)]
    )


def cross_fitted_density_ratios(
    source_covariates: Any,
    pool_covariates: Any,
    test_covariates: Any,
    numeric: Sequence[str],
    categorical: Sequence[str],
    random_state: int,
    modules: Mapping[str, Any],
) -> dict[str, Any]:
    pd = modules["pd"]
    n_source = len(source_covariates)
    n_pool = len(pool_covariates)
    if min(n_source, n_pool) < N_FOLDS:
        raise TaskError(
            "Each domain needs at least three rows for three-fold cross-fitting.",
            "insufficient_domain_rows",
            {"n_source": n_source, "n_target_pool": n_pool, "n_folds": N_FOLDS},
        )
    combined = pd.concat(
        [source_covariates, pool_covariates],
        axis=0,
        ignore_index=True,
    )
    domain = np.concatenate(
        [np.zeros(n_source, dtype=int), np.ones(n_pool, dtype=int)]
    )
    splitter = modules["StratifiedKFold"](
        n_splits=N_FOLDS,
        shuffle=True,
        random_state=random_state,
    )
    oof_propensity = np.full(len(combined), np.nan, dtype=float)
    test_log_odds: list[np.ndarray] = []
    convergence_warnings: list[str] = []
    for fold, (train_index, validation_index) in enumerate(
        splitter.split(combined, domain)
    ):
        fold_seed = deterministic_seed(random_state, fold)
        pipeline = make_domain_pipeline(
            numeric,
            categorical,
            fold_seed,
            modules,
        )
        train_domain = domain[train_index]
        n_train_source = int((train_domain == 0).sum())
        n_train_target = int((train_domain == 1).sum())
        n_train = len(train_index)
        sample_weight = np.where(
            train_domain == 0,
            n_train / (2.0 * n_train_source),
            n_train / (2.0 * n_train_target),
        )
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            pipeline.fit(
                combined.iloc[train_index],
                train_domain,
                classifier__sample_weight=sample_weight,
            )
        convergence_warnings.extend(
            str(item.message)
            for item in caught
            if "converg" in str(item.message).lower()
        )
        class_values = list(pipeline.named_steps["classifier"].classes_)
        if 1 not in class_values:
            raise TaskError(
                "Domain classifier fit omitted the target-domain class.",
                "invalid_domain_classifier",
            )
        target_index = class_values.index(1)
        oof_propensity[validation_index] = pipeline.predict_proba(
            combined.iloc[validation_index]
        )[:, target_index]
        decisions = np.asarray(pipeline.decision_function(test_covariates), dtype=float)
        if decisions.ndim != 1:
            decisions = decisions.reshape(-1)
        test_log_odds.append(decisions)
    if np.any(~np.isfinite(oof_propensity)):
        raise TaskError(
            "Cross-fitted domain propensities contain nonfinite values.",
            "nonfinite_domain_propensity",
        )
    epsilon = np.finfo(float).eps
    protected = np.minimum(
        np.maximum(oof_propensity, epsilon),
        1.0 - epsilon,
    )
    source_propensity = oof_propensity[:n_source]
    pool_propensity = oof_propensity[n_source:]
    source_protected = protected[:n_source]
    source_weights = source_protected / (1.0 - source_protected)
    averaged_test_log_odds = np.mean(np.vstack(test_log_odds), axis=0)
    with np.errstate(over="ignore", invalid="ignore"):
        test_weights = np.exp(averaged_test_log_odds)
    domain_auroc = float(modules["roc_auc_score"](domain, oof_propensity))
    return {
        "source_weights": source_weights,
        "test_weights": test_weights,
        "source_propensity": source_propensity,
        "pool_propensity": pool_propensity,
        "domain_auroc": domain_auroc,
        "convergence_warning_count": len(convergence_warnings),
        "machine_epsilon": epsilon,
    }


def effective_sample_size(weights: Sequence[float]) -> float:
    values = np.asarray(weights, dtype=float)
    denominator = float(np.square(values).sum())
    numerator = float(values.sum()) ** 2
    if denominator <= 0.0 or not math.isfinite(denominator):
        return math.nan
    return numerator / denominator


def overlap_diagnostic(
    dataset: str,
    shift: str,
    seed: str,
    density: Mapping[str, Any],
    n_source: int,
    n_pool: int,
    n_test: int,
    numeric: Sequence[str],
    categorical: Sequence[str],
) -> dict[str, Any]:
    weights = np.asarray(density["source_weights"], dtype=float)
    source_propensity = np.asarray(density["source_propensity"], dtype=float)
    pool_propensity = np.asarray(density["pool_propensity"], dtype=float)
    weight_sum = float(weights.sum())
    ess = effective_sample_size(weights)
    ess_fraction = ess / n_source if math.isfinite(ess) and n_source else math.nan
    ess_required = max(ESS_MIN_ABSOLUTE, ESS_MIN_FRACTION * n_source)
    normalized_max = (
        float(weights.max() / weight_sum)
        if weight_sum > 0.0 and math.isfinite(weight_sum)
        else math.nan
    )
    propensity_p01 = float(
        np.quantile(source_propensity, SOURCE_PROPENSITY_LOWER_QUANTILE)
    )
    propensity_p99 = float(
        np.quantile(source_propensity, SOURCE_PROPENSITY_UPPER_QUANTILE)
    )
    support_fraction = float(
        np.mean(
            (pool_propensity >= propensity_p01)
            & (pool_propensity <= propensity_p99)
        )
    )
    ess_pass = bool(math.isfinite(ess) and ess >= ess_required)
    normalized_pass = bool(
        math.isfinite(normalized_max)
        and normalized_max <= MAX_NORMALIZED_WEIGHT_LIMIT
    )
    support_pass = bool(support_fraction >= SUPPORT_FRACTION_MINIMUM)
    eligible = bool(ess_pass and normalized_pass and support_pass)
    return {
        "dataset": dataset,
        "shift": shift,
        "seed": seed,
        "n_source_calibration": n_source,
        "n_target_calibration_pool": n_pool,
        "n_target_test": n_test,
        "n_domain_features": len(numeric) + len(categorical),
        "n_numeric_features": len(numeric),
        "n_categorical_features": len(categorical),
        "crossfit_folds": N_FOLDS,
        "domain_classifier": (
            "cross_fitted_logistic_numeric_median_standardized_"
            "categorical_mode_onehot"
        ),
        "domain_classifier_auroc": float(density["domain_auroc"]),
        "source_weight_sum": weight_sum,
        "source_weight_min": float(weights.min()),
        "source_weight_median": float(np.median(weights)),
        "source_weight_max": float(weights.max()),
        "effective_sample_size": ess,
        "ess_fraction": ess_fraction,
        "ess_required": ess_required,
        "ess_gate_pass": ess_pass,
        "maximum_normalized_weight": normalized_max,
        "max_normalized_weight_gate_pass": normalized_pass,
        "source_propensity_p01": propensity_p01,
        "source_propensity_p99": propensity_p99,
        "target_pool_propensity_min": float(pool_propensity.min()),
        "target_pool_propensity_median": float(np.median(pool_propensity)),
        "target_pool_propensity_max": float(pool_propensity.max()),
        "support_fraction": support_fraction,
        "support_gate_pass": support_pass,
        "overlap_eligible": eligible,
        "include_in_primary_comparison": eligible,
        "analysis_scope": "primary" if eligible else "exploratory_overlap_ineligible",
        "weight_clipping": "none_machine_epsilon_probability_protection_only",
        "fit_mass_source": 0.5,
        "fit_mass_target": 0.5,
        "status": "ok",
        "error": "",
    }


def thresholds_for_test_weights(
    calibration_scores: Sequence[float],
    calibration_weights: Sequence[float],
    test_weights: Sequence[float],
    alpha: float = ALPHA,
) -> np.ndarray:
    scores = np.asarray(calibration_scores, dtype=float)
    weights = np.asarray(calibration_weights, dtype=float)
    tests = np.asarray(test_weights, dtype=float)
    if scores.ndim != 1 or weights.ndim != 1 or tests.ndim != 1:
        raise ValueError("Weighted conformal inputs must be one-dimensional")
    if scores.size != weights.size:
        raise ValueError("Calibration scores and weights differ in length")
    if np.any(~np.isfinite(scores)):
        raise ValueError("Calibration scores must be finite")
    if np.any(~np.isfinite(weights)) or np.any(weights < 0.0):
        raise ValueError("Calibration weights must be finite and nonnegative")
    if np.any(np.isnan(tests)) or np.any(tests < 0.0):
        raise ValueError("Test weights must be nonnegative and non-NaN")
    order = np.argsort(scores, kind="mergesort")
    sorted_scores = scores[order]
    cumulative = np.cumsum(weights[order])
    finite_total = float(weights.sum())
    targets = (1.0 - alpha) * (finite_total + tests)
    indices = np.searchsorted(cumulative, targets, side="left")
    thresholds = np.full(tests.shape, np.inf, dtype=float)
    finite = indices < sorted_scores.size
    thresholds[finite] = sorted_scores[indices[finite]]
    return thresholds


def threshold_summary(values: Sequence[float], prefix: str) -> dict[str, Any]:
    array = np.asarray(values, dtype=float)
    finite = array[np.isfinite(array)]
    return {
        f"{prefix}_min": float(finite.min()) if finite.size else math.inf,
        f"{prefix}_median": float(np.median(finite)) if finite.size else math.inf,
        f"{prefix}_max": float(finite.max()) if finite.size else math.inf,
        f"{prefix}_infinite_fraction": float(np.mean(np.isinf(array))),
    }


def prediction_set_string(include0: bool, include1: bool) -> str:
    if include0 and include1:
        return "{0,1}"
    if include0:
        return "{0}"
    if include1:
        return "{1}"
    return "{}"


def method_metrics(
    method: str,
    dataset: str,
    shift: str,
    seed: str,
    true_labels: Sequence[int],
    include0: Sequence[bool],
    include1: Sequence[bool],
    threshold0: Sequence[float],
    threshold1: Sequence[float],
    n_source: int,
    n_pool: int,
    test_point_aware: bool,
    overlap_eligible: bool | None,
    include_in_primary: bool,
    analysis_scope: str,
) -> dict[str, Any]:
    labels = np.asarray(true_labels, dtype=int)
    included0 = np.asarray(include0, dtype=bool)
    included1 = np.asarray(include1, dtype=bool)
    covered = np.where(labels == 0, included0, included1)
    set_sizes = included0.astype(int) + included1.astype(int)
    class_coverages: dict[int, float] = {}
    for label in (0, 1):
        mask = labels == label
        class_coverages[label] = (
            float(np.mean(covered[mask])) if mask.any() else math.nan
        )
    class_gap = (
        abs(class_coverages[1] - class_coverages[0])
        if all(math.isfinite(value) for value in class_coverages.values())
        else math.nan
    )
    coverage = float(np.mean(covered))
    return {
        "method": method,
        "dataset": dataset,
        "shift": shift,
        "seed": seed,
        "n_source_calibration": n_source,
        "n_target_calibration_pool": n_pool,
        "n_target_test": len(labels),
        "coverage": coverage,
        "coverage_shortfall": max(0.0, NOMINAL_COVERAGE - coverage),
        "mean_set_size": float(np.mean(set_sizes)),
        "empty_set_rate": float(np.mean(set_sizes == 0)),
        "singleton_rate": float(np.mean(set_sizes == 1)),
        "full_set_rate": float(np.mean(set_sizes == 2)),
        "class_0_coverage": class_coverages[0],
        "class_1_coverage": class_coverages[1],
        "class_coverage_gap": class_gap,
        **threshold_summary(threshold0, "threshold_0"),
        **threshold_summary(threshold1, "threshold_1"),
        "test_point_aware": test_point_aware,
        "overlap_eligible": overlap_eligible,
        "include_in_primary_comparison": include_in_primary,
        "analysis_scope": analysis_scope,
    }


def prediction_rows(
    method: str,
    dataset: str,
    shift: str,
    seed: str,
    row_ids: Sequence[Any],
    true_labels: Sequence[int],
    include0: Sequence[bool],
    include1: Sequence[bool],
    threshold0: Sequence[float],
    threshold1: Sequence[float],
    test_weight0: Sequence[float] | None,
    test_weight1: Sequence[float] | None,
    test_point_aware: bool,
    overlap_eligible: bool | None,
    include_in_primary: bool,
    analysis_scope: str,
) -> Iterator[dict[str, Any]]:
    n = len(row_ids)
    weights0 = (
        np.full(n, np.nan)
        if test_weight0 is None
        else np.asarray(test_weight0, dtype=float)
    )
    weights1 = (
        np.full(n, np.nan)
        if test_weight1 is None
        else np.asarray(test_weight1, dtype=float)
    )
    for index in range(n):
        included0 = bool(include0[index])
        included1 = bool(include1[index])
        true_label = int(true_labels[index])
        yield {
            "dataset": dataset,
            "shift": shift,
            "seed": seed,
            "row_id": canonical_scalar(row_ids[index]),
            "method": method,
            "true_label": true_label,
            "include_0": included0,
            "include_1": included1,
            "prediction_set": prediction_set_string(included0, included1),
            "set_size": int(included0) + int(included1),
            "covered": included0 if true_label == 0 else included1,
            "threshold_0": float(threshold0[index]),
            "threshold_1": float(threshold1[index]),
            "test_weight_0": (
                None if math.isnan(float(weights0[index])) else float(weights0[index])
            ),
            "test_weight_1": (
                None if math.isnan(float(weights1[index])) else float(weights1[index])
            ),
            "test_point_aware": test_point_aware,
            "overlap_eligible": overlap_eligible,
            "include_in_primary_comparison": include_in_primary,
            "analysis_scope": analysis_scope,
        }


def source_mondrian_result(
    dataset: str,
    shift: str,
    seed: str,
    source: Any,
    pool: Any,
    test: Any,
) -> dict[str, Any]:
    source_labels = source["label"].astype(int).to_numpy()
    qhats: dict[int, float] = {}
    for label in (0, 1):
        mask = source_labels == label
        score_column = "score0" if label == 0 else "score1"
        qhats[label] = ordinary_threshold(
            source.loc[mask, score_column].astype(float).to_numpy()
        )
    n_test = len(test)
    threshold0 = np.full(n_test, qhats[0], dtype=float)
    threshold1 = np.full(n_test, qhats[1], dtype=float)
    score0 = test["score0"].astype(float).to_numpy()
    score1 = test["score1"].astype(float).to_numpy()
    include0 = score0 <= threshold0
    include1 = score1 <= threshold1
    true_labels = test["label"].astype(int).to_numpy()
    metric = method_metrics(
        "source_mondrian",
        dataset,
        shift,
        seed,
        true_labels,
        include0,
        include1,
        threshold0,
        threshold1,
        len(source),
        len(pool),
        False,
        None,
        True,
        "all_non_pseudo_shifts_reference",
    )
    rows = prediction_rows(
        "source_mondrian",
        dataset,
        shift,
        seed,
        test["row_id"].to_numpy(),
        true_labels,
        include0,
        include1,
        threshold0,
        threshold1,
        None,
        None,
        False,
        None,
        True,
        "all_non_pseudo_shifts_reference",
    )
    return {"metric": metric, "predictions": rows}


def covariate_weighted_result(
    dataset: str,
    shift: str,
    seed: str,
    source: Any,
    pool: Any,
    test: Any,
    source_weights: Sequence[float],
    test_weights: Sequence[float],
    eligible: bool,
) -> dict[str, Any]:
    labels = source["label"].astype(int).to_numpy()
    true_scores = np.where(
        labels == 0,
        source["score0"].astype(float).to_numpy(),
        source["score1"].astype(float).to_numpy(),
    )
    test_weight_array = np.asarray(test_weights, dtype=float)
    thresholds = thresholds_for_test_weights(
        true_scores,
        source_weights,
        test_weight_array,
    )
    score0 = test["score0"].astype(float).to_numpy()
    score1 = test["score1"].astype(float).to_numpy()
    include0 = score0 <= thresholds
    include1 = score1 <= thresholds
    true_labels = test["label"].astype(int).to_numpy()
    scope = "primary" if eligible else "exploratory_overlap_ineligible"
    metric = method_metrics(
        "covariate_shift_weighted",
        dataset,
        shift,
        seed,
        true_labels,
        include0,
        include1,
        thresholds,
        thresholds,
        len(source),
        len(pool),
        True,
        eligible,
        eligible,
        scope,
    )
    rows = prediction_rows(
        "covariate_shift_weighted",
        dataset,
        shift,
        seed,
        test["row_id"].to_numpy(),
        true_labels,
        include0,
        include1,
        thresholds,
        thresholds,
        test_weight_array,
        test_weight_array,
        True,
        eligible,
        eligible,
        scope,
    )
    return {"metric": metric, "predictions": rows}


def empty_label_shift_diagnostic(
    dataset: str,
    shift: str,
    seed: str,
    source: Any,
    pool: Any,
    registry_status: str,
    registry_entry: RegistryEntry | None,
    reason: str,
    status: str = "not_applicable",
    error: str = "",
) -> dict[str, Any]:
    return {
        "dataset": dataset,
        "shift": shift,
        "seed": seed,
        "registry_status": registry_status,
        "registry_mechanism": (
            registry_entry.mechanism if registry_entry is not None else ""
        ),
        "registry_marked_prevalence_dominated": (
            registry_entry.prevalence_dominated
            if registry_entry is not None
            else False
        ),
        "applicable": False,
        "applicability_reason": reason,
        "n_source_calibration": len(source),
        "n_target_calibration_pool": len(pool),
        "test_point_aware": True,
        "result_available": False,
        "analysis_scope": "not_applicable",
        "status": status,
        "error": error,
    }


def bbse_estimate(
    dataset: str,
    shift: str,
    seed: str,
    source: Any,
    pool: Any,
    registry_status: str,
    registry_entry: RegistryEntry | None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    if registry_entry is None:
        reason = (
            "registry_mechanism_field_unavailable"
            if registry_status == "mechanism_label_unavailable"
            else "shift_absent_from_mechanism_registry"
        )
        return (
            empty_label_shift_diagnostic(
                dataset,
                shift,
                seed,
                source,
                pool,
                registry_status,
                registry_entry,
                reason,
            ),
            None,
        )
    if not registry_entry.prevalence_dominated:
        return (
            empty_label_shift_diagnostic(
                dataset,
                shift,
                seed,
                source,
                pool,
                registry_status,
                registry_entry,
                "not_registry_marked_prevalence_dominated",
            ),
            None,
        )
    if pool[["score0", "score1"]].isna().to_numpy().any():
        return (
            empty_label_shift_diagnostic(
                dataset,
                shift,
                seed,
                source,
                pool,
                registry_status,
                registry_entry,
                "target_pool_fixed_scores_unavailable",
                status="unavailable",
            ),
            None,
        )
    if not np.isfinite(
        pool[["score0", "score1"]].astype(float).to_numpy()
    ).all():
        return (
            empty_label_shift_diagnostic(
                dataset,
                shift,
                seed,
                source,
                pool,
                registry_status,
                registry_entry,
                "target_pool_fixed_scores_nonfinite",
                status="unavailable",
            ),
            None,
        )
    labels = source["label"].astype(int).to_numpy()
    counts = np.bincount(labels, minlength=2)
    if np.any(counts == 0):
        return (
            empty_label_shift_diagnostic(
                dataset,
                shift,
                seed,
                source,
                pool,
                registry_status,
                registry_entry,
                "source_calibration_class_absent",
                status="unavailable",
            ),
            None,
        )
    source_score0 = source["score0"].astype(float).to_numpy()
    source_score1 = source["score1"].astype(float).to_numpy()
    pool_score0 = pool["score0"].astype(float).to_numpy()
    pool_score1 = pool["score1"].astype(float).to_numpy()
    source_prediction = (source_score1 < source_score0).astype(int)
    pool_prediction = (pool_score1 < pool_score0).astype(int)
    confusion = np.zeros((2, 2), dtype=float)
    for true_label in (0, 1):
        mask = labels == true_label
        for predicted_label in (0, 1):
            confusion[predicted_label, true_label] = float(
                np.mean(source_prediction[mask] == predicted_label)
            )
    target_predicted = np.bincount(pool_prediction, minlength=2).astype(float)
    target_predicted /= target_predicted.sum()
    direction = confusion[:, 1] - confusion[:, 0]
    denominator = float(np.dot(direction, direction))
    if denominator <= np.finfo(float).eps:
        unconstrained_q1 = math.nan
        constrained_q1 = 0.5
    else:
        unconstrained_q1 = float(
            np.dot(direction, target_predicted - confusion[:, 0]) / denominator
        )
        constrained_q1 = float(min(1.0, max(0.0, unconstrained_q1)))
    target_prevalence = np.asarray(
        [1.0 - constrained_q1, constrained_q1],
        dtype=float,
    )
    source_prevalence = counts.astype(float) / counts.sum()
    singular_values = np.linalg.svd(confusion, compute_uv=False)
    maximum_singular = float(singular_values.max())
    minimum_singular = float(singular_values.min())
    condition_number = (
        maximum_singular / minimum_singular
        if minimum_singular > 0.0
        else math.inf
    )
    determinant = float(np.linalg.det(confusion))
    ill_conditioned = bool(
        not math.isfinite(condition_number)
        or condition_number > BBSE_MAX_CONDITION_NUMBER
    )
    class_weights = target_prevalence / source_prevalence
    boundary = bool(constrained_q1 in {0.0, 1.0})
    diagnostic = {
        "dataset": dataset,
        "shift": shift,
        "seed": seed,
        "registry_status": registry_status,
        "registry_mechanism": registry_entry.mechanism,
        "registry_marked_prevalence_dominated": True,
        "applicable": True,
        "applicability_reason": "registry_marked_prevalence_dominated",
        "n_source_calibration": len(source),
        "n_target_calibration_pool": len(pool),
        "source_class_0_n": int(counts[0]),
        "source_class_1_n": int(counts[1]),
        "source_prevalence_0": float(source_prevalence[0]),
        "source_prevalence_1": float(source_prevalence[1]),
        "target_predicted_prevalence_0": float(target_predicted[0]),
        "target_predicted_prevalence_1": float(target_predicted[1]),
        "bbse_unconstrained_prevalence_0": (
            1.0 - unconstrained_q1 if math.isfinite(unconstrained_q1) else math.nan
        ),
        "bbse_unconstrained_prevalence_1": unconstrained_q1,
        "bbse_prevalence_0": float(target_prevalence[0]),
        "bbse_prevalence_1": float(target_prevalence[1]),
        "bbse_solution_on_boundary": boundary,
        "confusion_pred0_given_y0": float(confusion[0, 0]),
        "confusion_pred1_given_y0": float(confusion[1, 0]),
        "confusion_pred0_given_y1": float(confusion[0, 1]),
        "confusion_pred1_given_y1": float(confusion[1, 1]),
        "confusion_determinant": determinant,
        "confusion_min_singular_value": minimum_singular,
        "confusion_max_singular_value": maximum_singular,
        "confusion_condition_number": condition_number,
        "ill_conditioned": ill_conditioned,
        "class_weight_0": float(class_weights[0]),
        "class_weight_1": float(class_weights[1]),
        "test_point_aware": True,
        "result_available": True,
        "analysis_scope": (
            "exploratory_ill_conditioned"
            if ill_conditioned
            else "prespecified_label_shift_sensitivity"
        ),
        "status": "ok",
        "error": "",
    }
    return (
        diagnostic,
        {
            "class_weights": class_weights,
            "ill_conditioned": ill_conditioned,
            "analysis_scope": diagnostic["analysis_scope"],
        },
    )


def label_shift_weighted_result(
    dataset: str,
    shift: str,
    seed: str,
    source: Any,
    pool: Any,
    test: Any,
    estimate: Mapping[str, Any],
) -> dict[str, Any]:
    labels = source["label"].astype(int).to_numpy()
    class_weights = np.asarray(estimate["class_weights"], dtype=float)
    calibration_weights = class_weights[labels]
    true_scores = np.where(
        labels == 0,
        source["score0"].astype(float).to_numpy(),
        source["score1"].astype(float).to_numpy(),
    )
    n_test = len(test)
    threshold0_value = weighted_threshold(
        true_scores,
        calibration_weights,
        float(class_weights[0]),
    )
    threshold1_value = weighted_threshold(
        true_scores,
        calibration_weights,
        float(class_weights[1]),
    )
    threshold0 = np.full(n_test, threshold0_value, dtype=float)
    threshold1 = np.full(n_test, threshold1_value, dtype=float)
    weight0 = np.full(n_test, class_weights[0], dtype=float)
    weight1 = np.full(n_test, class_weights[1], dtype=float)
    include0 = test["score0"].astype(float).to_numpy() <= threshold0
    include1 = test["score1"].astype(float).to_numpy() <= threshold1
    true_labels = test["label"].astype(int).to_numpy()
    analysis_scope = str(estimate["analysis_scope"])
    metric = method_metrics(
        "label_shift_bbse_weighted",
        dataset,
        shift,
        seed,
        true_labels,
        include0,
        include1,
        threshold0,
        threshold1,
        len(source),
        len(pool),
        True,
        None,
        False,
        analysis_scope,
    )
    rows = prediction_rows(
        "label_shift_bbse_weighted",
        dataset,
        shift,
        seed,
        test["row_id"].to_numpy(),
        true_labels,
        include0,
        include1,
        threshold0,
        threshold1,
        weight0,
        weight1,
        True,
        None,
        False,
        analysis_scope,
    )
    return {"metric": metric, "predictions": rows}


def failed_overlap_diagnostic(
    dataset: str,
    shift: str,
    seed: str,
    source: Any,
    pool: Any,
    test: Any,
    exc: Exception,
) -> dict[str, Any]:
    return {
        "dataset": dataset,
        "shift": shift,
        "seed": seed,
        "n_source_calibration": len(source),
        "n_target_calibration_pool": len(pool),
        "n_target_test": len(test),
        "crossfit_folds": N_FOLDS,
        "domain_classifier": (
            "cross_fitted_logistic_numeric_median_standardized_"
            "categorical_mode_onehot"
        ),
        "ess_gate_pass": False,
        "max_normalized_weight_gate_pass": False,
        "support_gate_pass": False,
        "overlap_eligible": False,
        "include_in_primary_comparison": False,
        "analysis_scope": "exploratory_unavailable",
        "weight_clipping": "none_machine_epsilon_probability_protection_only",
        "fit_mass_source": 0.5,
        "fit_mass_target": 0.5,
        "status": "error",
        "error": f"{type(exc).__name__}: {exc}",
    }


def numeric_mean(values: Iterable[Any]) -> float:
    finite: list[float] = []
    for value in values:
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(number):
            finite.append(number)
    return sum(finite) / len(finite) if finite else math.nan


def summarize_metrics(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    grouped: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row.get("method", ""))].append(row)
    output: dict[str, Any] = {}
    for method, method_rows in sorted(grouped.items()):
        eligible_rows = [
            row
            for row in method_rows
            if parse_bool(row.get("include_in_primary_comparison")) is True
        ]
        summary_rows = (
            eligible_rows
            if method == "covariate_shift_weighted"
            else method_rows
        )
        output[method] = {
            "row_count": len(method_rows),
            "primary_row_count": len(eligible_rows),
            "coverage_mean": numeric_mean(
                row.get("coverage") for row in summary_rows
            ),
            "coverage_shortfall_mean": numeric_mean(
                row.get("coverage_shortfall") for row in summary_rows
            ),
            "mean_set_size_mean": numeric_mean(
                row.get("mean_set_size") for row in summary_rows
            ),
            "class_coverage_gap_mean": numeric_mean(
                row.get("class_coverage_gap") for row in summary_rows
            ),
        }
    return output


def discover_metric_columns(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    prefixes = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
    available = {
        str(key)
        for row in rows
        for key in row
        if any(str(key).startswith(prefix) for prefix in prefixes)
    }
    return sorted(available)


def maybe_research_seed(
    metrics: Sequence[Mapping[str, Any]],
    overlap: Sequence[Mapping[str, Any]],
) -> dict[str, Any] | None:
    completed_overlap = [row for row in overlap if row.get("status") == "ok"]
    if len(completed_overlap) < 12:
        return None
    eligible = [
        row
        for row in completed_overlap
        if parse_bool(row.get("overlap_eligible")) is True
    ]
    if not eligible:
        return {
            "title": "Prespecified overlap gate rejects every covariate-shift condition",
            "summary": (
                "All successfully fitted shift-seed domain classifiers failed at least "
                "one preregistered overlap criterion, leaving no condition eligible for "
                "the primary covariate-weighting comparison."
            ),
            "seed_type": "broken_assumption",
            "trigger": {
                "evaluated_shift_seed_pairs": len(completed_overlap),
                "eligible_shift_seed_pairs": 0,
                "ess_gate_failure_count": sum(
                    not bool(row.get("ess_gate_pass")) for row in completed_overlap
                ),
                "max_weight_gate_failure_count": sum(
                    not bool(row.get("max_normalized_weight_gate_pass"))
                    for row in completed_overlap
                ),
                "support_gate_failure_count": sum(
                    not bool(row.get("support_gate_pass"))
                    for row in completed_overlap
                ),
            },
            "follow_up_questions": [
                "Which shift mechanisms cause the most severe support violations?",
                "Can representation learning improve overlap without using target outcomes?",
                "How should conformal adaptation abstain when overlap diagnostics fail?",
            ],
            "tags": [
                "covariate-shift",
                "overlap",
                "importance-weighting",
                "conformal-prediction",
            ],
            "confidence": "high",
            "evidence_paths": [
                "artifacts/remediation/task_02/overlap_diagnostics.csv",
                "artifacts/remediation/task_02/baseline_metrics.csv",
            ],
        }
    covariate_rows = {
        (str(row["dataset"]), str(row["shift"]), str(row["seed"])): row
        for row in metrics
        if row.get("method") == "covariate_shift_weighted"
        and parse_bool(row.get("include_in_primary_comparison")) is True
    }
    mondrian_rows = {
        (str(row["dataset"]), str(row["shift"]), str(row["seed"])): row
        for row in metrics
        if row.get("method") == "source_mondrian"
    }
    paired = [
        (
            float(covariate_rows[key]["coverage"]),
            float(mondrian_rows[key]["coverage"]),
        )
        for key in sorted(set(covariate_rows) & set(mondrian_rows))
    ]
    if len(paired) >= 10:
        mean_delta = numeric_mean(weighted - mondrian for weighted, mondrian in paired)
        if math.isfinite(mean_delta) and mean_delta <= -0.03:
            return {
                "title": "Overlap-eligible covariate weighting reduces coverage",
                "summary": (
                    "Even after restricting to preregistered overlap-eligible conditions, "
                    "test-point-aware covariate weighting had meaningfully lower coverage "
                    "than source Mondrian conformal on average."
                ),
                "seed_type": "surprising_negative_result",
                "trigger": {
                    "paired_shift_seed_count": len(paired),
                    "mean_coverage_delta_vs_source_mondrian": mean_delta,
                },
                "follow_up_questions": [
                    "Does conditional outcome shift explain the failure under adequate marginal overlap?",
                    "Are density-ratio estimation errors concentrated near conformal score tails?",
                    "Would doubly robust calibration stabilize the weighted threshold?",
                ],
                "tags": [
                    "covariate-shift",
                    "conformal-prediction",
                    "negative-result",
                    "conditional-shift",
                ],
                "confidence": "medium",
                "evidence_paths": [
                    "artifacts/remediation/task_02/baseline_metrics.csv",
                    "artifacts/remediation/task_02/overlap_diagnostics.csv",
                ],
            }
    return None


def prepare_test_features(
    frame: Any,
    columns: Sequence[str],
    numeric: Sequence[str],
    categorical: Sequence[str],
    modules: Mapping[str, Any],
) -> Any:
    pd = modules["pd"]
    output = frame[list(columns)].copy()
    for column in numeric:
        output[column] = pd.to_numeric(output[column], errors="coerce")
    for column in categorical:
        output[column] = output[column].astype("object")
    return output


def pair_sort_key(key: tuple[Any, Any, Any]) -> tuple[str, str, tuple[int, Any]]:
    dataset, shift, seed = key
    seed_text = str(seed)
    try:
        seed_key: tuple[int, Any] = (0, float(seed_text))
    except ValueError:
        seed_key = (1, seed_text)
    return str(dataset), str(shift), seed_key


def relative_output_paths() -> dict[str, str]:
    return {
        "baseline_predictions": "artifacts/remediation/task_02/baseline_predictions.csv",
        "baseline_metrics": "artifacts/remediation/task_02/baseline_metrics.csv",
        "overlap_diagnostics": "artifacts/remediation/task_02/overlap_diagnostics.csv",
        "label_shift_diagnostics": (
            "artifacts/remediation/task_02/label_shift_diagnostics.csv"
        ),
        "implementation_checks": (
            "artifacts/remediation/task_02/implementation_checks.json"
        ),
    }


def run_analysis(
    task01_dir: Path,
    project_root: Path,
    audit: Mapping[str, Any],
    protocol: Mapping[str, Any],
    checks: Mapping[str, Any],
) -> dict[str, Any]:
    status = normalize_name(audit.get("status", ""))
    if status not in {"complete", "completed", "success", "successful", "ok"}:
        raise UpstreamBlocked(
            "task_01 did not validate the required row-level artifacts.",
            "upstream_task_blocked",
            {
                "task_01_status": audit.get("status"),
                "task_01_error": audit.get("error"),
                "task_01_results": str(task01_dir / "results.json"),
                "artifact_audit": str(
                    task01_dir
                    / "artifacts"
                    / "remediation"
                    / "task_01"
                    / "artifact_audit.json"
                ),
            },
        )
    protocol_alpha = None
    if isinstance(protocol.get("estimand"), Mapping):
        protocol_alpha = protocol["estimand"].get("alpha")
    if protocol_alpha is not None and not math.isclose(
        float(protocol_alpha),
        ALPHA,
        rel_tol=0.0,
        abs_tol=1e-12,
    ):
        raise TaskError(
            "task_01 protocol alpha does not match the preregistered task_02 alpha.",
            "protocol_mismatch",
            {"task_01_alpha": protocol_alpha, "task_02_alpha": ALPHA},
        )

    path_metadata = audit_path_metadata(audit, project_root, task01_dir)
    if not path_metadata:
        raise UpstreamBlocked(
            "The successful task_01 audit does not identify its row-level input files.",
            "missing_audited_input_references",
            {"task_01_audit_keys": sorted(map(str, audit.keys()))},
        )
    modules = load_dependencies()
    declared_all, declared_numeric, declared_categorical = declared_covariates(audit)
    components: list[Component] = []
    skipped_paths: list[dict[str, Any]] = []
    for path, metadata in sorted(path_metadata.items(), key=lambda item: str(item[0])):
        schema = inspect_table_schema(path)
        columns = schema["columns"]
        has_row_id = resolve_alias(columns, "row_id") is not None if columns else False
        if not has_row_id and metadata_value(metadata, "row_id") is None:
            if effective_suffix(path) == ".parquet":
                try:
                    columns = list(read_table(path, modules).columns)
                    has_row_id = resolve_alias(columns, "row_id") is not None
                except TaskError as exc:
                    skipped_paths.append(
                        {"path": str(path), "reason": f"{type(exc).__name__}: {exc}"}
                    )
                    continue
            if not has_row_id:
                skipped_paths.append(
                    {"path": str(path), "reason": "no stable row-ID column"}
                )
                continue
        safe_print(f"[input] loading audited component: {path}")
        components.append(
            prepare_component(
                path,
                metadata,
                declared_all,
                declared_numeric,
                declared_categorical,
                modules,
            )
        )
    if not components:
        raise UpstreamBlocked(
            "No audited input file contains a stable row-level key.",
            "missing_audited_row_level_inputs",
            {
                "selected_paths": [str(path) for path in path_metadata],
                "skipped_paths": skipped_paths,
            },
        )
    integrated = integrate_components(components, modules)
    partition_audit = validate_integrated_data(integrated)
    registry, registry_audit = load_shift_registry(
        registry_candidate_paths(
            audit,
            list(path_metadata),
            project_root,
            task01_dir,
        ),
        modules,
    )
    dropped_by_shift = dropped_features_by_shift(project_root, modules)

    metrics: list[dict[str, Any]] = []
    overlap_rows: list[dict[str, Any]] = []
    label_rows: list[dict[str, Any]] = []
    pair_failures: list[dict[str, Any]] = []
    frame = integrated.frame
    grouped = frame.groupby(["dataset", "shift", "seed"], sort=True, dropna=False)
    keys = sorted(list(grouped.groups), key=pair_sort_key)
    non_pseudo_keys: list[tuple[Any, Any, Any]] = []
    for key in keys:
        group = grouped.get_group(key)
        setting = group["setting"].dropna().iloc[0] if "setting" in group else ""
        if not is_pseudo_condition(key[1], setting):
            non_pseudo_keys.append(key)

    with PredictionSink(OUTPUT_DIR / "baseline_predictions.csv") as prediction_sink:
        for pair_index, key in enumerate(non_pseudo_keys, start=1):
            dataset, shift, seed = map(str, key)
            safe_print(
                f"[pair {pair_index}/{len(non_pseudo_keys)}] "
                f"{dataset} / {shift} / seed={seed}"
            )
            group = grouped.get_group(key).copy()
            source = group[group["role"] == "source_calibration"].reset_index(drop=True)
            pool = group[
                group["role"] == "target_calibration_pool"
            ].reset_index(drop=True)
            test = group[group["role"] == "target_test"].reset_index(drop=True)

            try:
                mondrian = source_mondrian_result(
                    dataset,
                    shift,
                    seed,
                    source,
                    pool,
                    test,
                )
                metrics.append(mondrian["metric"])
                prediction_sink.write(mondrian["predictions"])
            except Exception as exc:
                pair_failures.append(
                    {
                        "dataset": dataset,
                        "shift": shift,
                        "seed": seed,
                        "method": "source_mondrian",
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )

            try:
                dropped = dropped_by_shift.get((dataset, shift), set())
                candidate_covariates = [
                    column
                    for column in integrated.covariate_columns
                    if normalize_name(column) not in dropped
                ]
                training_rows = modules["pd"].concat(
                    [
                        source[candidate_covariates],
                        pool[candidate_covariates],
                    ],
                    axis=0,
                    ignore_index=True,
                )
                prepared_training, numeric, categorical = infer_feature_types(
                    training_rows,
                    candidate_covariates,
                    integrated.numeric_covariates,
                    integrated.categorical_covariates,
                    modules,
                )
                retained = numeric + categorical
                source_covariates = prepared_training.iloc[: len(source)][
                    retained
                ].reset_index(drop=True)
                pool_covariates = prepared_training.iloc[len(source) :][
                    retained
                ].reset_index(drop=True)
                test_covariates = prepare_test_features(
                    test,
                    retained,
                    numeric,
                    categorical,
                    modules,
                ).reset_index(drop=True)
                density = cross_fitted_density_ratios(
                    source_covariates,
                    pool_covariates,
                    test_covariates,
                    numeric,
                    categorical,
                    deterministic_seed(
                        "domain_classifier",
                        dataset,
                        shift,
                        seed,
                        SCRIPT_VERSION,
                    ),
                    modules,
                )
                overlap = overlap_diagnostic(
                    dataset,
                    shift,
                    seed,
                    density,
                    len(source),
                    len(pool),
                    len(test),
                    numeric,
                    categorical,
                )
                overlap_rows.append(overlap)
                weighted = covariate_weighted_result(
                    dataset,
                    shift,
                    seed,
                    source,
                    pool,
                    test,
                    density["source_weights"],
                    density["test_weights"],
                    bool(overlap["overlap_eligible"]),
                )
                metrics.append(weighted["metric"])
                prediction_sink.write(weighted["predictions"])
            except Exception as exc:
                overlap_rows.append(
                    failed_overlap_diagnostic(
                        dataset,
                        shift,
                        seed,
                        source,
                        pool,
                        test,
                        exc,
                    )
                )
                pair_failures.append(
                    {
                        "dataset": dataset,
                        "shift": shift,
                        "seed": seed,
                        "method": "covariate_shift_weighted",
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )

            try:
                entry = registry.get((dataset, shift))
                label_diagnostic, estimate = bbse_estimate(
                    dataset,
                    shift,
                    seed,
                    source,
                    pool,
                    registry_audit["status"],
                    entry,
                )
                label_rows.append(label_diagnostic)
                if estimate is not None:
                    label_result = label_shift_weighted_result(
                        dataset,
                        shift,
                        seed,
                        source,
                        pool,
                        test,
                        estimate,
                    )
                    metrics.append(label_result["metric"])
                    prediction_sink.write(label_result["predictions"])
            except Exception as exc:
                entry = registry.get((dataset, shift))
                label_rows.append(
                    empty_label_shift_diagnostic(
                        dataset,
                        shift,
                        seed,
                        source,
                        pool,
                        registry_audit["status"],
                        entry,
                        "bbse_computation_failed",
                        status="error",
                        error=f"{type(exc).__name__}: {exc}",
                    )
                )
                pair_failures.append(
                    {
                        "dataset": dataset,
                        "shift": shift,
                        "seed": seed,
                        "method": "label_shift_bbse_weighted",
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )
        prediction_count = prediction_sink.count

    atomic_write_csv(OUTPUT_DIR / "baseline_metrics.csv", metrics, METRIC_COLUMNS)
    atomic_write_csv(
        OUTPUT_DIR / "overlap_diagnostics.csv",
        overlap_rows,
        OVERLAP_COLUMNS,
    )
    atomic_write_csv(
        OUTPUT_DIR / "label_shift_diagnostics.csv",
        label_rows,
        LABEL_SHIFT_COLUMNS,
    )

    mondrian_pairs = {
        (str(row["dataset"]), str(row["shift"]), str(row["seed"]))
        for row in metrics
        if row.get("method") == "source_mondrian"
    }
    weighted_pairs = {
        (str(row["dataset"]), str(row["shift"]), str(row["seed"]))
        for row in metrics
        if row.get("method") == "covariate_shift_weighted"
    }
    diagnostic_pairs = {
        (str(row["dataset"]), str(row["shift"]), str(row["seed"]))
        for row in overlap_rows
    }
    eligible_pairs = {
        (str(row["dataset"]), str(row["shift"]), str(row["seed"]))
        for row in overlap_rows
        if parse_bool(row.get("overlap_eligible")) is True
    }
    primary_weighted_rows = [
        row
        for row in metrics
        if row.get("method") == "covariate_shift_weighted"
        and parse_bool(row.get("include_in_primary_comparison")) is True
    ]
    success_criteria = {
        "exactly_12_non_pseudo_shifts": (
            partition_audit["non_pseudo_shift_count"]
            == EXPECTED_NON_PSEUDO_SHIFTS
        ),
        "exactly_60_non_pseudo_shift_seed_pairs": (
            partition_audit["non_pseudo_shift_seed_pair_count"]
            == EXPECTED_SHIFT_SEED_PAIRS
        ),
        "source_mondrian_all_60_pairs": len(mondrian_pairs)
        == EXPECTED_SHIFT_SEED_PAIRS,
        "every_weighted_pair_has_overlap_diagnostic": weighted_pairs
        <= diagnostic_pairs,
        "every_covariate_weighted_result_is_test_point_aware": all(
            parse_bool(row.get("test_point_aware")) is True
            for row in metrics
            if row.get("method") == "covariate_shift_weighted"
        ),
        "primary_weighting_restricted_to_eligible_pairs": all(
            (
                str(row["dataset"]),
                str(row["shift"]),
                str(row["seed"]),
            )
            in eligible_pairs
            for row in primary_weighted_rows
        ),
        "equal_weights_reproduce_split_conformal": bool(
            checks.get("equal_weight_equivalence", {}).get("passed")
        ),
        "implementation_checks_pass": bool(checks.get("all_passed")),
        "no_health_outcome_model_refit": True,
    }
    status = (
        "complete"
        if not pair_failures and all(success_criteria.values())
        else "partial"
    )
    result: dict[str, Any] = {
        "schema_version": "remediation.task_02.results.v1",
        "script_version": SCRIPT_VERSION,
        "task": "assumption-matched source adaptation baselines",
        "status": status,
        "created_at_utc": utc_now(),
        "alpha": ALPHA,
        "nominal_coverage": NOMINAL_COVERAGE,
        "project_root": str(project_root),
        "task_01_dir": str(task01_dir),
        "inputs": {
            "task_01_artifact_audit": str(
                task01_dir
                / "artifacts"
                / "remediation"
                / "task_01"
                / "artifact_audit.json"
            ),
            "task_01_analysis_protocol": str(
                task01_dir
                / "artifacts"
                / "remediation"
                / "task_01"
                / "analysis_protocol.json"
            ),
            "row_level_artifacts": [
                {
                    "path": schema["path"],
                    "sha256": schema["sha256"],
                    "row_count": schema["row_count"],
                    "columns": schema["columns"],
                }
                for schema in integrated.input_schemas
            ],
            "skipped_audit_paths": skipped_paths,
        },
        "runtime": {
            "python": sys.version,
            "package_versions": modules["versions"],
            "inspected_api_signatures": modules["api_signatures"],
            "device": "cpu",
            "max_parallel_jobs": 1,
        },
        "partition_audit": partition_audit,
        "shift_registry_audit": registry_audit,
        "counts": {
            "baseline_prediction_rows": prediction_count,
            "baseline_metric_rows": len(metrics),
            "overlap_diagnostic_rows": len(overlap_rows),
            "label_shift_diagnostic_rows": len(label_rows),
            "eligible_covariate_weighted_pairs": len(eligible_pairs),
            "pair_failures": len(pair_failures),
        },
        "key_metrics": summarize_metrics(metrics),
        "discovered_metric_family_columns": discover_metric_columns(metrics),
        "overlap_gate": {
            "effective_sample_size_minimum": (
                "max(100, 0.10 * n_source_calibration)"
            ),
            "maximum_normalized_weight_maximum": MAX_NORMALIZED_WEIGHT_LIMIT,
            "support_definition": (
                "target-pool propensity lies within source OOF propensity "
                "1st-99th percentile interval"
            ),
            "support_fraction_minimum": SUPPORT_FRACTION_MINIMUM,
            "all_components_required": True,
        },
        "bbse_conditioning_rule": {
            "maximum_condition_number": BBSE_MAX_CONDITION_NUMBER,
            "ill_conditioned_results_scope": "exploratory",
        },
        "pair_failures": pair_failures,
        "success_criteria": success_criteria,
        "outputs": relative_output_paths(),
    }
    seed_object = (
        maybe_research_seed(metrics, overlap_rows)
        if status == "complete"
        else None
    )
    if seed_object is not None:
        atomic_write_json(SCRIPT_DIR / "research_seed.json", seed_object)
        result["research_seed"] = seed_object
        result["outputs"]["research_seed"] = "research_seed.json"
    return result


def failure_result(
    exc: TaskError,
    task01_dir: Path | None,
    project_root: Path,
    checks: Mapping[str, Any],
) -> dict[str, Any]:
    status = (
        "blocked"
        if isinstance(exc, UpstreamBlocked)
        or exc.error_type
        in {
            "missing_runtime_dependency",
            "missing_audited_row_level_inputs",
            "missing_audited_input_references",
        }
        else "error"
    )
    return {
        "schema_version": "remediation.task_02.results.v1",
        "script_version": SCRIPT_VERSION,
        "task": "assumption-matched source adaptation baselines",
        "status": status,
        "created_at_utc": utc_now(),
        "alpha": ALPHA,
        "nominal_coverage": NOMINAL_COVERAGE,
        "project_root": str(project_root),
        "task_01_dir": str(task01_dir) if task01_dir is not None else None,
        "error_type": exc.error_type,
        "message": str(exc),
        "details": exc.details,
        "runtime": {
            "python": sys.version,
            "detected_package_versions": {
                name: package_version(name)
                for name in ("numpy", "pandas", "scikit-learn")
            },
        },
        "success_criteria": {
            "exactly_12_non_pseudo_shifts": False,
            "exactly_60_non_pseudo_shift_seed_pairs": False,
            "source_mondrian_all_60_pairs": False,
            "every_weighted_pair_has_overlap_diagnostic": False,
            "every_covariate_weighted_result_is_test_point_aware": False,
            "primary_weighting_restricted_to_eligible_pairs": False,
            "equal_weights_reproduce_split_conformal": bool(
                checks.get("equal_weight_equivalence", {}).get("passed")
            ),
            "implementation_checks_pass": bool(checks.get("all_passed")),
            "no_health_outcome_model_refit": True,
        },
        "outputs": relative_output_paths(),
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--task01-dir",
        type=Path,
        default=None,
        help=argparse.SUPPRESS,
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    checks = implementation_checks()
    atomic_write_json(OUTPUT_DIR / "implementation_checks.json", checks)
    project_root = find_project_root(SCRIPT_PATH)
    task01_dir: Path | None = None
    try:
        task01_dir = (
            args.task01_dir.resolve()
            if args.task01_dir is not None
            else find_task01_dir(SCRIPT_PATH, project_root)
        )
        audit_path = (
            task01_dir
            / "artifacts"
            / "remediation"
            / "task_01"
            / "artifact_audit.json"
        )
        protocol_path = (
            task01_dir
            / "artifacts"
            / "remediation"
            / "task_01"
            / "analysis_protocol.json"
        )
        if not audit_path.is_file() or not protocol_path.is_file():
            raise UpstreamBlocked(
                "task_01 audit or protocol artifact is missing.",
                "missing_task_01_artifacts",
                {
                    "artifact_audit": str(audit_path),
                    "analysis_protocol": str(protocol_path),
                },
            )
        safe_print(f"[task_01] audit: {audit_path}")
        audit = read_json(audit_path)
        protocol = read_json(protocol_path)
        if not isinstance(audit, Mapping) or not isinstance(protocol, Mapping):
            raise TaskError(
                "task_01 JSON artifacts must contain objects.",
                "invalid_task_01_schema",
            )
        result = run_analysis(
            task01_dir,
            project_root,
            audit,
            protocol,
            checks,
        )
        atomic_write_json(RESULTS_PATH, result)
        safe_print(
            f"[done] status={result['status']} "
            f"metrics={result['counts']['baseline_metric_rows']} "
            f"predictions={result['counts']['baseline_prediction_rows']}"
        )
        return 0
    except TaskError as exc:
        write_empty_outputs()
        result = failure_result(exc, task01_dir, project_root, checks)
        atomic_write_json(RESULTS_PATH, result)
        safe_print(f"[{result['status']}] {exc.error_type}: {exc}")
        return 0 if result["status"] == "blocked" else 1
    except Exception as exc:
        write_empty_outputs()
        wrapped = TaskError(
            "Unexpected task failure.",
            "unexpected_error",
            {
                "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc(),
            },
        )
        result = failure_result(wrapped, task01_dir, project_root, checks)
        atomic_write_json(RESULTS_PATH, result)
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
