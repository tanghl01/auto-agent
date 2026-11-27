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

import os as _os
import sys as _sys

_ORIGINAL_PRINT = print
_PRINT_ENABLED = True


def safe_print(*args, **kwargs) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        _ORIGINAL_PRINT(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
        try:
            _sys.stdout = open(_os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) != 32:
            raise
        _PRINT_ENABLED = False
        try:
            _sys.stdout = open(_os.devnull, "w", encoding="utf-8")
        except Exception:
            pass


for _thread_variable in (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
):
    _os.environ.setdefault(_thread_variable, "1")

import csv
import gzip
import hashlib
import importlib.metadata as importlib_metadata
import inspect
import json
import math
import os
import pwd
import re
import sys
import traceback
import warnings
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


def _add_interpreter_user_site() -> None:
    version = f"python{sys.version_info.major}.{sys.version_info.minor}"
    try:
        home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    except (KeyError, OSError):
        return
    candidate = home / ".local" / "lib" / version / "site-packages"
    if candidate.is_dir() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))


_add_interpreter_user_site()

try:
    import numpy as np
    import pandas as pd
except Exception as exc:
    raise RuntimeError(
        "This task requires NumPy and pandas from the configured Python environment"
    ) from exc


SEED = 20260724
RESAMPLE_COUNT = 20
MAX_WORKERS = 3
NLL_CLIP = 1e-6
CALIBRATOR_LOG_FLOOR = 1e-15
ACTION_TIE_TOLERANCE = 1e-12
PARITY_TOLERANCE = 1e-6
DIAGONAL_STEPS = 40
DIAGONAL_LEARNING_RATE = 0.05
DIAGONAL_L2 = 1e-4
MAX_STRATIFIED_FOLDS = 5
OBJECTIVE_NLL_WEIGHT = 0.5
OBJECTIVE_RANK_WEIGHT = 0.5
OBJECTIVE_SCALE_FLOOR = 1e-12
COVERAGES = (0.50, 0.70, 0.80, 0.90, 0.95)
ACTIONS = ("raw", "temperature_scaled", "diagonal_calibrated")
ACTION_RANK = {action: index for index, action in enumerate(ACTIONS)}
CALIBRATED_ACTIONS = ACTIONS[1:]
ACTION_TO_SOURCE_NAME = {
    "raw": "raw",
    "temperature_scaled": "temperature_scaling",
    "diagonal_calibrated": "dirichlet_calibration",
}
SOURCE_TO_ACTION = {
    "raw": "raw",
    "temperature_scaling": "temperature_scaled",
    "temperature_scaled": "temperature_scaled",
    "dirichlet_calibration": "diagonal_calibrated",
    "diagonal_calibrated": "diagonal_calibrated",
}
TREATMENTS = (
    "complete_case",
    "missing_indicator_fold_median",
    "conservative_raw_default",
)
POLICIES = (
    "raw",
    "always_temperature_scaled",
    "always_diagonal_calibrated",
    "same_split_selector",
    "direct_crossfitted_validation_selector",
    "existing_skip_policy",
)
PRESPECIFIED_METRICS = (
    "nll",
    "top1_error",
    "top1_accuracy",
    "aurc",
    "excess_aurc",
    "accuracy_normalized_excess_aurc",
    "error_detection_auroc",
    "frozen_label_aurc",
    "frozen_label_accuracy_normalized_excess_aurc",
    "frozen_label_error_detection_auroc",
    "risk_at_cov_0.50",
    "risk_at_cov_0.70",
    "risk_at_cov_0.80",
    "risk_at_cov_0.90",
    "risk_at_cov_0.95",
)
DIAGNOSTIC_METRICS = (
    "nll",
    "top1_error",
    "aurc",
    "accuracy_normalized_excess_aurc",
    "error_detection_auroc",
    "frozen_label_aurc",
    "risk_at_cov_0.50",
    "risk_at_cov_0.70",
    "risk_at_cov_0.80",
    "risk_at_cov_0.90",
    "risk_at_cov_0.95",
)
LOWER_IS_BETTER = {
    "nll": True,
    "top1_error": True,
    "top1_accuracy": False,
    "aurc": True,
    "excess_aurc": True,
    "accuracy_normalized_excess_aurc": True,
    "error_detection_auroc": False,
    "frozen_label_aurc": True,
    "frozen_label_accuracy_normalized_excess_aurc": True,
    "frozen_label_error_detection_auroc": False,
    **{f"risk_at_cov_{coverage:.2f}": True for coverage in COVERAGES},
}
METRIC_PREFIXES = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
TREATMENT_DESCRIPTIONS = {
    "complete_case": (
        "Restrict every policy to common-grid cells where both calibrated actions "
        "have feasible cross-fitted diagnostics."
    ),
    "missing_indicator_fold_median": (
        "Retain all common-grid cells; replace unavailable action-specific OOF gains "
        "with medians estimated from other dataset families in the outer fold and "
        "retain an explicit imputation indicator."
    ),
    "conservative_raw_default": (
        "Retain all common-grid cells and force cross-fit-dependent policies to raw "
        "when either calibrated action lacks feasible OOF features."
    ),
}


class TaskError(RuntimeError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def stable_seed(*parts: Any) -> int:
    payload = "|".join(str(part) for part in parts).encode("utf-8")
    return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big") % (
        2**32 - 1
    )


def stable_hash_indices(indices: np.ndarray) -> str:
    array = np.sort(np.asarray(indices, dtype=np.int64))
    return hashlib.sha256(array.astype("<i8", copy=False).tobytes()).hexdigest()


def jsonable(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [jsonable(item) for item in value]
    if isinstance(value, np.ndarray):
        return jsonable(value.tolist())
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, Path):
        return str(value)
    if value is pd.NA:
        return None
    return value


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(jsonable(payload), indent=2, sort_keys=True),
        encoding="utf-8",
    )
    os.replace(temporary, path)


def atomic_write_csv(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        frame.to_csv(temporary, index=False)
    os.replace(temporary, path)


def as_bool(value: Any) -> bool:
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if value is None or value is pd.NA:
        return False
    if isinstance(value, (int, np.integer)):
        return bool(value)
    if isinstance(value, (float, np.floating)):
        return bool(value) if math.isfinite(float(value)) else False
    return str(value).strip().lower() in {"1", "true", "yes", "y", "t"}


def require_columns(
    frame: pd.DataFrame,
    required: Iterable[str],
    source: Path | str,
) -> None:
    missing = sorted(set(required) - set(frame.columns))
    if missing:
        raise TaskError(f"{source} is missing required columns: {missing}")


def inspect_csv_schema(path: Path) -> list[str]:
    if not path.is_file():
        raise FileNotFoundError(path)
    return pd.read_csv(path, nrows=0).columns.astype(str).tolist()


def discover_metric_families(columns: Iterable[str]) -> dict[str, list[str]]:
    names = {str(column) for column in columns}
    return {
        prefix: sorted(name for name in names if name.startswith(prefix))
        for prefix in METRIC_PREFIXES
    }


def package_version(name: str) -> str | None:
    try:
        return importlib_metadata.version(name)
    except importlib_metadata.PackageNotFoundError:
        return None


def derive_paths() -> dict[str, Path | None]:
    task_dir = Path(__file__).resolve().parent
    project_root: Path | None = None
    for candidate in (task_dir, *task_dir.parents):
        if (
            (candidate / "idea" / "metadata.json").is_file()
            and (candidate / "exp" / "task_02" / "artifacts" / "predictions").is_dir()
        ):
            project_root = candidate
            break
    if project_root is None:
        raise TaskError("Could not derive the project root from Path(__file__)")

    match = re.fullmatch(r"(.+_r\d+)_task_02", task_dir.name)
    if not match:
        raise TaskError(f"Unexpected task directory name: {task_dir.name}")
    audit_dir = task_dir.parent / f"{match.group(1)}_task_01"
    audit_artifacts = audit_dir / "artifacts" / "remediation"
    if not (audit_artifacts / "missingness_audit.csv").is_file():
        raise TaskError(f"Current-round task_01 artifacts are absent: {audit_artifacts}")

    prior_policy: Path | None = None
    timestamp_match = re.match(r"(revrun_\d+_\d+)_r\d+_task_02", task_dir.name)
    candidates: list[Path] = []
    if timestamp_match:
        candidates.extend(
            sorted(
                task_dir.parent.glob(
                    f"{timestamp_match.group(1)}_r*_task_02/"
                    "remediation/task_02/policy_decisions.csv"
                )
            )
        )
    candidates.extend(
        sorted(
            task_dir.parent.glob(
                "revrun_*_task_02/remediation/task_02/policy_decisions.csv"
            )
        )
    )
    candidates = [
        candidate
        for candidate in candidates
        if task_dir not in candidate.parents and candidate.is_file()
    ]
    if candidates:
        prior_policy = candidates[-1]

    exp_root = project_root / "exp"
    return {
        "task_dir": task_dir,
        "project_root": project_root,
        "audit_dir": audit_dir,
        "audit_results": audit_dir / "results.json",
        "missingness": audit_artifacts / "missingness_audit.csv",
        "feasibility": audit_artifacts / "crossfit_feasibility.csv",
        "fallback_rules": audit_artifacts / "fallback_rules.json",
        "diagnostic_features": exp_root / "task_04" / "diagnostic_feature_table.csv",
        "legacy_policy": exp_root / "task_04" / "policy_predictions.csv",
        "prior_policy": prior_policy,
        "output_dir": task_dir / "artifacts" / "remediation",
    }


def normalize_probabilities(values: Any) -> np.ndarray:
    probabilities = np.asarray(values, dtype=np.float64)
    if (
        probabilities.ndim != 2
        or probabilities.shape[0] == 0
        or probabilities.shape[1] < 2
    ):
        raise ValueError(f"Invalid probability array shape: {probabilities.shape}")
    probabilities = np.where(
        np.isfinite(probabilities) & (probabilities >= 0.0),
        probabilities,
        0.0,
    )
    totals = probabilities.sum(axis=1, keepdims=True)
    uniform = np.full_like(probabilities, 1.0 / probabilities.shape[1])
    return np.divide(
        probabilities,
        totals,
        out=uniform,
        where=totals > 0.0,
    )


def load_npz_probabilities(
    path: Path,
) -> tuple[np.ndarray, np.ndarray, np.ndarray | None, list[str]]:
    with np.load(path, allow_pickle=False) as payload:
        available = sorted(payload.files)
        required = {"y_true", "probabilities"}
        if not required.issubset(available):
            raise ValueError(
                f"{path} lacks {sorted(required)}; available arrays are {available}"
            )
        labels = np.asarray(payload["y_true"], dtype=np.int64)
        probabilities = normalize_probabilities(payload["probabilities"])
        row_indices = (
            np.asarray(payload["row_indices"], dtype=np.int64)
            if "row_indices" in available
            else None
        )
    if labels.ndim != 1 or len(labels) != len(probabilities):
        raise ValueError(f"Label/probability row mismatch in {path}")
    if len(labels) == 0:
        raise ValueError(f"Empty probability artifact: {path}")
    if int(labels.min()) < 0 or int(labels.max()) >= probabilities.shape[1]:
        raise ValueError(f"Labels are outside probability columns in {path}")
    if row_indices is not None and len(row_indices) != len(labels):
        raise ValueError(f"row_indices length mismatch in {path}")
    return labels, probabilities, row_indices, available


def load_stored_probabilities(path: Path) -> tuple[np.ndarray, list[str], list[str]]:
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError(f"Stored probability payload is not an object: {path}")
    top_keys = sorted(str(key) for key in payload)
    if "probabilities" not in payload:
        raise ValueError(
            f"Stored probability payload lacks probabilities: {path}; keys={top_keys}"
        )
    meta = payload.get("meta")
    meta_keys = (
        sorted(str(key) for key in meta)
        if isinstance(meta, dict)
        else []
    )
    return normalize_probabilities(payload["probabilities"]), top_keys, meta_keys


def softmax_scores(scores: np.ndarray) -> np.ndarray:
    array = np.asarray(scores, dtype=np.float64)
    shifted = np.clip(
        array - np.max(array, axis=1, keepdims=True),
        -700.0,
        700.0,
    )
    exponentiated = np.exp(shifted)
    totals = exponentiated.sum(axis=1, keepdims=True)
    return exponentiated / totals


def apply_temperature(probabilities: np.ndarray, temperature: float) -> np.ndarray:
    temperature = max(float(temperature), 1e-6)
    log_probabilities = np.log(
        np.clip(probabilities, CALIBRATOR_LOG_FLOOR, 1.0)
    )
    return softmax_scores(log_probabilities / temperature)


def fit_temperature(
    labels: np.ndarray,
    probabilities: np.ndarray,
) -> dict[str, Any]:
    lo = math.log(0.05)
    hi = math.log(20.0)
    phi = (1.0 + math.sqrt(5.0)) / 2.0
    invphi = 1.0 / phi
    log_probabilities = np.log(
        np.clip(probabilities, CALIBRATOR_LOG_FLOOR, 1.0)
    )
    row_numbers = np.arange(len(labels))

    def objective(log_temperature: float) -> float:
        calibrated = softmax_scores(
            log_probabilities / math.exp(float(log_temperature))
        )
        return float(
            np.mean(
                -np.log(
                    np.clip(
                        calibrated[row_numbers, labels],
                        CALIBRATOR_LOG_FLOOR,
                        1.0,
                    )
                )
            )
        )

    x1 = hi - (hi - lo) * invphi
    x2 = lo + (hi - lo) * invphi
    f1 = objective(x1)
    f2 = objective(x2)
    iterations = 0
    for _ in range(48):
        if abs(hi - lo) < 1e-4:
            break
        if f1 <= f2:
            hi = x2
            x2 = x1
            f2 = f1
            x1 = hi - (hi - lo) * invphi
            f1 = objective(x1)
        else:
            lo = x1
            x1 = x2
            f1 = f2
            x2 = lo + (hi - lo) * invphi
            f2 = objective(x2)
        iterations += 1
    temperature = math.exp((lo + hi) / 2.0)
    return {
        "temperature": temperature,
        "iterations": iterations,
        "objective": objective(math.log(temperature)),
    }


def apply_diagonal(
    probabilities: np.ndarray,
    scales: np.ndarray,
    bias: np.ndarray,
) -> np.ndarray:
    log_probabilities = np.log(
        np.clip(probabilities, CALIBRATOR_LOG_FLOOR, 1.0)
    )
    return softmax_scores(log_probabilities * scales + bias)


def fit_diagonal(
    labels: np.ndarray,
    probabilities: np.ndarray,
) -> dict[str, Any]:
    n_classes = probabilities.shape[1]
    scales = np.ones(n_classes, dtype=np.float64)
    bias = np.zeros(n_classes, dtype=np.float64)
    log_probabilities = np.log(
        np.clip(probabilities, CALIBRATOR_LOG_FLOOR, 1.0)
    )
    targets = np.zeros_like(probabilities)
    targets[np.arange(len(labels)), labels] = 1.0
    gradient_norm = math.nan
    for _ in range(DIAGONAL_STEPS):
        calibrated = softmax_scores(log_probabilities * scales + bias)
        errors = calibrated - targets
        gradient_bias = errors.mean(axis=0)
        gradient_scales = (
            (errors * log_probabilities).mean(axis=0)
            + DIAGONAL_L2 * (scales - 1.0)
        )
        bias -= DIAGONAL_LEARNING_RATE * gradient_bias
        scales -= DIAGONAL_LEARNING_RATE * gradient_scales
        gradient_norm = float(
            np.linalg.norm(np.concatenate([gradient_scales, gradient_bias]))
        )
    calibrated = apply_diagonal(probabilities, scales, bias)
    objective = float(
        np.mean(
            -np.log(
                np.clip(
                    calibrated[np.arange(len(labels)), labels],
                    CALIBRATOR_LOG_FLOOR,
                    1.0,
                )
            )
        )
        + 0.5 * DIAGONAL_L2 * np.sum((scales - 1.0) ** 2)
    )
    return {
        "scales": scales,
        "bias": bias,
        "iterations": DIAGONAL_STEPS,
        "objective": objective,
        "gradient_norm": gradient_norm,
    }


def fit_action(
    action: str,
    labels: np.ndarray,
    probabilities: np.ndarray,
) -> dict[str, Any]:
    if action == "temperature_scaled":
        return fit_temperature(labels, probabilities)
    if action == "diagonal_calibrated":
        return fit_diagonal(labels, probabilities)
    if action == "raw":
        return {}
    raise ValueError(f"Unknown action: {action}")


def apply_action(
    action: str,
    probabilities: np.ndarray,
    parameters: Mapping[str, Any],
) -> np.ndarray:
    if action == "raw":
        return probabilities
    if action == "temperature_scaled":
        return apply_temperature(probabilities, float(parameters["temperature"]))
    if action == "diagonal_calibrated":
        return apply_diagonal(
            probabilities,
            np.asarray(parameters["scales"], dtype=np.float64),
            np.asarray(parameters["bias"], dtype=np.float64),
        )
    raise ValueError(f"Unknown action: {action}")


def finite_sample_aurc(errors: np.ndarray, confidence: np.ndarray) -> float:
    errors = np.asarray(errors, dtype=np.float64)
    confidence = np.asarray(confidence, dtype=np.float64)
    order = np.argsort(-confidence, kind="stable")
    ordered_errors = errors[order]
    cumulative_risk = np.cumsum(ordered_errors) / np.arange(
        1, len(ordered_errors) + 1
    )
    return float(cumulative_risk.mean())


def oracle_aurc(errors: np.ndarray) -> float:
    errors = np.asarray(errors, dtype=np.float64)
    error_count = int(np.sum(errors))
    ordered = np.concatenate(
        [
            np.zeros(len(errors) - error_count, dtype=np.float64),
            np.ones(error_count, dtype=np.float64),
        ]
    )
    cumulative_risk = np.cumsum(ordered) / np.arange(1, len(ordered) + 1)
    return float(cumulative_risk.mean())


def average_ranks(values: np.ndarray) -> np.ndarray:
    values = np.asarray(values, dtype=np.float64)
    order = np.argsort(values, kind="stable")
    ranks = np.empty(len(values), dtype=np.float64)
    position = 0
    while position < len(order):
        end = position + 1
        current = values[order[position]]
        while end < len(order) and values[order[end]] == current:
            end += 1
        average = (position + 1 + end) / 2.0
        ranks[order[position:end]] = average
        position = end
    return ranks


def binary_auroc(
    positive: np.ndarray,
    score: np.ndarray,
) -> tuple[float, bool]:
    positive = np.asarray(positive, dtype=np.int64)
    score = np.asarray(score, dtype=np.float64)
    n_positive = int(np.sum(positive == 1))
    n_negative = int(np.sum(positive == 0))
    if n_positive == 0 or n_negative == 0:
        return 0.5, True
    ranks = average_ranks(score)
    rank_sum = float(np.sum(ranks[positive == 1]))
    auc = (
        rank_sum - n_positive * (n_positive + 1) / 2.0
    ) / (n_positive * n_negative)
    return float(np.clip(auc, 0.0, 1.0)), False


def probability_metrics(
    labels: np.ndarray,
    probabilities: np.ndarray,
    frozen_predictions: np.ndarray,
) -> dict[str, float]:
    labels = np.asarray(labels, dtype=np.int64)
    probabilities = normalize_probabilities(probabilities)
    predictions = np.argmax(probabilities, axis=1)
    confidence = np.max(probabilities, axis=1)
    errors = (predictions != labels).astype(np.float64)
    frozen_errors = (
        np.asarray(frozen_predictions, dtype=np.int64) != labels
    ).astype(np.float64)
    nll_value = float(
        np.mean(
            -np.log(
                np.clip(
                    probabilities[np.arange(len(labels)), labels],
                    NLL_CLIP,
                    1.0,
                )
            )
        )
    )
    aurc_value = finite_sample_aurc(errors, confidence)
    oracle_value = oracle_aurc(errors)
    excess = aurc_value - oracle_value
    frozen_aurc = finite_sample_aurc(frozen_errors, confidence)
    frozen_excess = frozen_aurc - oracle_aurc(frozen_errors)
    error_auc, error_auc_degenerate = binary_auroc(
        errors.astype(np.int64),
        1.0 - confidence,
    )
    frozen_auc, frozen_auc_degenerate = binary_auroc(
        frozen_errors.astype(np.int64),
        1.0 - confidence,
    )
    output: dict[str, float] = {
        "nll": nll_value,
        "top1_error": float(errors.mean()),
        "top1_accuracy": float(1.0 - errors.mean()),
        "aurc": aurc_value,
        "excess_aurc": excess,
        "accuracy_normalized_excess_aurc": excess,
        "error_detection_auroc": error_auc,
        "frozen_label_aurc": frozen_aurc,
        "frozen_label_accuracy_normalized_excess_aurc": frozen_excess,
        "frozen_label_error_detection_auroc": frozen_auc,
        "error_detection_auroc_degenerate": float(error_auc_degenerate),
        "frozen_label_error_detection_auroc_degenerate": float(
            frozen_auc_degenerate
        ),
    }
    order = np.argsort(-confidence, kind="stable")
    ordered_errors = errors[order]
    for coverage in COVERAGES:
        count = max(
            1,
            min(len(labels), int(math.ceil(float(coverage) * len(labels)))),
        )
        output[f"risk_at_cov_{coverage:.2f}"] = float(
            ordered_errors[:count].mean()
        )
    return output


def stratified_fold(
    labels: np.ndarray,
    n_splits: int,
    seed: int,
    fold: int,
) -> tuple[np.ndarray, np.ndarray]:
    labels = np.asarray(labels, dtype=np.int64)
    rng = np.random.default_rng(seed)
    validation_parts: list[np.ndarray] = []
    for label in sorted(np.unique(labels).tolist()):
        indices = np.flatnonzero(labels == label)
        indices = indices[rng.permutation(len(indices))]
        chunks = np.array_split(indices, n_splits)
        validation_parts.append(np.asarray(chunks[fold % n_splits], dtype=np.int64))
    validation = np.sort(np.concatenate(validation_parts))
    mask = np.ones(len(labels), dtype=bool)
    mask[validation] = False
    training = np.flatnonzero(mask)
    if len(training) == 0 or len(validation) == 0:
        raise ValueError("Stratified fold produced an empty partition")
    return training, validation


def stratified_sample_indices(
    labels: np.ndarray,
    sample_size: int,
    seed: int,
) -> np.ndarray:
    labels = np.asarray(labels, dtype=np.int64)
    sample_size = int(max(1, min(sample_size, len(labels))))
    if sample_size == len(labels):
        return np.arange(len(labels), dtype=np.int64)
    classes, counts = np.unique(labels, return_counts=True)
    allocation = np.zeros(len(classes), dtype=np.int64)
    if sample_size >= len(classes):
        allocation[:] = 1
    else:
        priority = np.lexsort((classes, -counts))
        allocation[priority[:sample_size]] = 1
    remaining = sample_size - int(allocation.sum())
    capacity = counts - allocation
    while remaining > 0:
        total_capacity = int(capacity.sum())
        if total_capacity <= 0:
            break
        ideal = remaining * capacity / total_capacity
        addition = np.minimum(np.floor(ideal).astype(np.int64), capacity)
        if int(addition.sum()) == 0:
            fractions = ideal - np.floor(ideal)
            eligible = np.flatnonzero(capacity > 0)
            chosen = sorted(
                eligible.tolist(),
                key=lambda index: (
                    -float(fractions[index]),
                    -int(capacity[index]),
                    int(classes[index]),
                ),
            )[0]
            addition[chosen] = 1
        allocation += addition
        capacity -= addition
        remaining = sample_size - int(allocation.sum())
    rng = np.random.default_rng(seed)
    selected: list[np.ndarray] = []
    for label, count in zip(classes, allocation):
        if count <= 0:
            continue
        indices = np.flatnonzero(labels == label)
        chosen = rng.choice(indices, size=int(count), replace=False)
        selected.append(np.asarray(chosen, dtype=np.int64))
    result = np.concatenate(selected)
    result = result[rng.permutation(len(result))]
    if len(result) != sample_size or len(np.unique(result)) != sample_size:
        raise AssertionError("Stratified sample did not produce unique requested rows")
    return result


def cell_metadata(case: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "case_key": case["case_key"],
        "dataset_family": case["dataset_family"],
        "dataset": case["dataset"],
        "model": case["model"],
        "repetition": int(case["repetition"]),
        "verified_outer_partition": case["verified_outer_partition"],
        "outer_partition_classification": case[
            "outer_partition_classification"
        ],
        "calibration_fraction": float(case["calibration_fraction"]),
        "in_630_common_grid": bool(case["in_630_common_grid"]),
    }


def process_cell(case: dict[str, Any]) -> dict[str, Any]:
    metadata = cell_metadata(case)
    try:
        calibration_path = Path(case["calibration_path"])
        test_path = Path(case["test_path"])
        labels_cal, raw_cal, cal_ids, cal_npz_keys = load_npz_probabilities(
            calibration_path
        )
        labels_test, raw_test, test_ids, test_npz_keys = load_npz_probabilities(
            test_path
        )
        if raw_cal.shape[1] != raw_test.shape[1]:
            raise ValueError("Calibration and test probability class counts differ")
        n_classes = int(raw_cal.shape[1])
        class_counts = np.bincount(labels_cal, minlength=n_classes)
        observed_counts = class_counts[class_counts > 0]
        n_observed = int(len(observed_counts))
        minimum_count = int(observed_counts.min()) if n_observed else 0
        derived_feasible = bool(
            len(labels_cal) >= 2
            and n_observed >= 2
            and minimum_count >= 2
        )
        audited_feasible = bool(case["crossfit_feasible"])
        if derived_feasible != audited_feasible:
            raise ValueError(
                "Derived cross-fit feasibility disagrees with task_01 audit: "
                f"derived={derived_feasible}, audited={audited_feasible}"
            )
        n_splits = (
            min(MAX_STRATIFIED_FOLDS, minimum_count)
            if derived_feasible
            else 0
        )
        raw_cal_predictions = np.argmax(raw_cal, axis=1)
        raw_test_predictions = np.argmax(raw_test, axis=1)
        raw_cal_metrics = probability_metrics(
            labels_cal,
            raw_cal,
            raw_cal_predictions,
        )
        raw_test_metrics = probability_metrics(
            labels_test,
            raw_test,
            raw_test_predictions,
        )

        action_rows: list[dict[str, Any]] = []
        full_parameters: dict[str, dict[str, Any]] = {"raw": {}}
        full_calibrated_cal: dict[str, np.ndarray] = {"raw": raw_cal}
        full_calibrated_test: dict[str, np.ndarray] = {"raw": raw_test}
        parity_rows: list[dict[str, Any]] = []
        for action in CALIBRATED_ACTIONS:
            parameters = fit_action(action, labels_cal, raw_cal)
            calibrated_cal = apply_action(action, raw_cal, parameters)
            calibrated_test = apply_action(action, raw_test, parameters)
            full_parameters[action] = parameters
            full_calibrated_cal[action] = calibrated_cal
            full_calibrated_test[action] = calibrated_test
            stored_path_text = case.get(f"{action}_stored_path", "")
            maximum_difference = math.nan
            mean_difference = math.nan
            parity_status = "stored_artifact_unavailable"
            stored_top_keys: list[str] = []
            stored_meta_keys: list[str] = []
            if stored_path_text and Path(stored_path_text).is_file():
                stored, stored_top_keys, stored_meta_keys = (
                    load_stored_probabilities(Path(stored_path_text))
                )
                if stored.shape == calibrated_test.shape:
                    differences = np.abs(stored - calibrated_test)
                    maximum_difference = float(np.max(differences))
                    mean_difference = float(np.mean(differences))
                    parity_status = (
                        "within_tolerance"
                        if maximum_difference <= PARITY_TOLERANCE
                        else "outside_tolerance"
                    )
                else:
                    parity_status = "shape_mismatch"
            parity_rows.append(
                {
                    **metadata,
                    "action": action,
                    "stored_probability_artifact": stored_path_text,
                    "maximum_absolute_probability_difference": maximum_difference,
                    "mean_absolute_probability_difference": mean_difference,
                    "parity_tolerance": PARITY_TOLERANCE,
                    "parity_status": parity_status,
                    "stored_json_keys": json.dumps(stored_top_keys),
                    "stored_json_meta_keys": json.dumps(stored_meta_keys),
                }
            )

        for action in ACTIONS:
            calibrated_cal = full_calibrated_cal[action]
            calibrated_test = full_calibrated_test[action]
            cal_metrics = (
                raw_cal_metrics
                if action == "raw"
                else probability_metrics(
                    labels_cal,
                    calibrated_cal,
                    raw_cal_predictions,
                )
            )
            test_metrics = (
                raw_test_metrics
                if action == "raw"
                else probability_metrics(
                    labels_test,
                    calibrated_test,
                    raw_test_predictions,
                )
            )
            row = {
                **metadata,
                "action": action,
                "n_calibration_examples": len(labels_cal),
                "n_test_examples": len(labels_test),
                "n_classes": n_classes,
                "n_observed_classes": n_observed,
                "minimum_observed_class_count": minimum_count,
                "crossfit_feasible": audited_feasible,
                "crossfit_n_splits": n_splits,
                "calibration_probability_artifact": str(calibration_path),
                "test_probability_artifact": str(test_path),
                "fit_iterations": (
                    0
                    if action == "raw"
                    else int(full_parameters[action].get("iterations", 0))
                ),
                "fit_objective": (
                    math.nan
                    if action == "raw"
                    else float(full_parameters[action].get("objective", math.nan))
                ),
            }
            for metric in PRESPECIFIED_METRICS:
                row[f"calibration_{metric}"] = float(cal_metrics[metric])
                row[f"test_{metric}"] = float(test_metrics[metric])
            action_rows.append(row)

        diagnostic_rows: list[dict[str, Any]] = []
        for repeat in range(RESAMPLE_COUNT):
            paired_seed = stable_seed(SEED, case["case_key"], repeat)
            base = {
                **metadata,
                "resample": repeat,
                "paired_seed": paired_seed,
                "n_calibration_examples": len(labels_cal),
                "n_test_examples": len(labels_test),
                "n_classes": n_classes,
                "n_observed_classes": n_observed,
                "minimum_observed_class_count": minimum_count,
                "crossfit_n_splits": n_splits,
                "crossfit_feasible": audited_feasible,
                "audited_failure_reason": case.get("failure_reason", ""),
            }
            if not audited_feasible:
                for action in CALIBRATED_ACTIONS:
                    diagnostic_rows.append(
                        {
                            **base,
                            "action": action,
                            "status": "infeasible",
                            "failure_reason": case.get(
                                "failure_reason",
                                "crossfit_infeasible",
                            ),
                            "apparent_fit_count": 0,
                            "oof_fit_count": 0,
                            "independent_test_fit_count": 0,
                            "apparent_evaluation_count": 0,
                            "oof_evaluation_count": 0,
                            "independent_test_evaluation_count": 0,
                        }
                    )
                continue

            fit_indices, oof_pool_indices = stratified_fold(
                labels_cal,
                n_splits,
                paired_seed,
                repeat % n_splits,
            )
            evaluation_count = min(len(fit_indices), len(oof_pool_indices))
            apparent_relative = stratified_sample_indices(
                labels_cal[fit_indices],
                evaluation_count,
                stable_seed(paired_seed, "apparent"),
            )
            apparent_indices = fit_indices[apparent_relative]
            oof_relative = stratified_sample_indices(
                labels_cal[oof_pool_indices],
                evaluation_count,
                stable_seed(paired_seed, "oof"),
            )
            oof_indices = oof_pool_indices[oof_relative]
            test_indices = stratified_sample_indices(
                labels_test,
                evaluation_count,
                stable_seed(paired_seed, "independent_test"),
            )
            fit_labels = labels_cal[fit_indices]
            fit_probabilities = raw_cal[fit_indices]
            evaluation_sets = {
                "apparent": (
                    labels_cal[apparent_indices],
                    raw_cal[apparent_indices],
                ),
                "oof": (
                    labels_cal[oof_indices],
                    raw_cal[oof_indices],
                ),
                "independent_test": (
                    labels_test[test_indices],
                    raw_test[test_indices],
                ),
            }
            index_hashes = {
                "fit_index_sha256": stable_hash_indices(fit_indices),
                "apparent_evaluation_index_sha256": stable_hash_indices(
                    apparent_indices
                ),
                "oof_evaluation_index_sha256": stable_hash_indices(oof_indices),
                "independent_test_evaluation_index_sha256": stable_hash_indices(
                    test_indices
                ),
            }
            for action in CALIBRATED_ACTIONS:
                parameters = fit_action(action, fit_labels, fit_probabilities)
                row: dict[str, Any] = {
                    **base,
                    **index_hashes,
                    "action": action,
                    "status": "ok",
                    "failure_reason": "",
                    "apparent_fit_count": len(fit_indices),
                    "oof_fit_count": len(fit_indices),
                    "independent_test_fit_count": len(fit_indices),
                    "apparent_evaluation_count": evaluation_count,
                    "oof_evaluation_count": evaluation_count,
                    "independent_test_evaluation_count": evaluation_count,
                    "fit_count_identity": True,
                    "evaluation_count_identity": True,
                }
                gains: dict[str, dict[str, float]] = {}
                for scope, (scope_labels, scope_raw) in evaluation_sets.items():
                    frozen_predictions = np.argmax(scope_raw, axis=1)
                    scope_calibrated = apply_action(
                        action,
                        scope_raw,
                        parameters,
                    )
                    raw_metrics = probability_metrics(
                        scope_labels,
                        scope_raw,
                        frozen_predictions,
                    )
                    calibrated_metrics = probability_metrics(
                        scope_labels,
                        scope_calibrated,
                        frozen_predictions,
                    )
                    gains[scope] = {}
                    for metric in DIAGNOSTIC_METRICS:
                        raw_value = float(raw_metrics[metric])
                        calibrated_value = float(calibrated_metrics[metric])
                        gain = calibrated_value - raw_value
                        row[f"{scope}_raw_{metric}"] = raw_value
                        row[f"{scope}_calibrated_{metric}"] = calibrated_value
                        row[f"{scope}_gain_{metric}"] = gain
                        gains[scope][metric] = gain
                for metric in DIAGNOSTIC_METRICS:
                    test_gain = gains["independent_test"][metric]
                    row[
                        f"apparent_minus_independent_test_gain_{metric}"
                    ] = gains["apparent"][metric] - test_gain
                    row[
                        f"oof_minus_independent_test_gain_{metric}"
                    ] = gains["oof"][metric] - test_gain
                    row[
                        f"apparent_absolute_error_to_independent_test_{metric}"
                    ] = abs(gains["apparent"][metric] - test_gain)
                    row[
                        f"oof_absolute_error_to_independent_test_{metric}"
                    ] = abs(gains["oof"][metric] - test_gain)
                diagnostic_rows.append(row)

        return {
            "case_key": case["case_key"],
            "action_rows": action_rows,
            "diagnostic_rows": diagnostic_rows,
            "parity_rows": parity_rows,
            "fit_count": len(CALIBRATED_ACTIONS)
            + (
                RESAMPLE_COUNT * len(CALIBRATED_ACTIONS)
                if audited_feasible
                else 0
            ),
            "schema": {
                "calibration_npz_keys": cal_npz_keys,
                "test_npz_keys": test_npz_keys,
                "calibration_has_row_indices": cal_ids is not None,
                "test_has_row_indices": test_ids is not None,
            },
            "error": None,
        }
    except Exception as exc:
        return {
            "case_key": case.get("case_key", ""),
            "action_rows": [],
            "diagnostic_rows": [],
            "parity_rows": [],
            "fit_count": 0,
            "schema": {},
            "error": {
                **metadata,
                "error_type": type(exc).__name__,
                "error": str(exc),
                "traceback": traceback.format_exc(),
            },
        }


def parse_evidence_paths(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value]
    try:
        parsed = json.loads(str(value))
    except (TypeError, json.JSONDecodeError):
        return []
    return [str(item) for item in parsed] if isinstance(parsed, list) else []


def make_case_key(row: Mapping[str, Any]) -> str:
    return "|".join(
        [
            str(row["dataset"]),
            str(row["dataset_family"]),
            str(row["model"]),
            format(float(row["calibration_fraction"]), ".12g"),
            str(int(row["repetition"])),
            str(row["verified_outer_partition"]),
        ]
    )


def locate_case_artifacts(
    evidence: Sequence[str],
    project_root: Path,
) -> dict[str, str]:
    output = {
        "calibration_path": "",
        "test_path": "",
        "temperature_scaled_stored_path": "",
        "diagonal_calibrated_stored_path": "",
    }
    for relative_text in evidence:
        relative = Path(relative_text)
        absolute = relative if relative.is_absolute() else project_root / relative
        name = absolute.name
        path_text = str(absolute)
        if name.endswith("_calibration.npz"):
            output["calibration_path"] = path_text
        elif name.endswith("_test.npz"):
            output["test_path"] = path_text
        elif "temperature_scaling" in absolute.parts and name.endswith(".json.gz"):
            output["temperature_scaled_stored_path"] = path_text
        elif "dirichlet_calibration" in absolute.parts and name.endswith(".json.gz"):
            output["diagonal_calibrated_stored_path"] = path_text
    return output


def build_cases(
    paths: Mapping[str, Path | None],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    missingness_path = Path(paths["missingness"])
    feasibility_path = Path(paths["feasibility"])
    missingness_columns = inspect_csv_schema(missingness_path)
    feasibility_columns = inspect_csv_schema(feasibility_path)
    missingness_required = [
        "dataset_family",
        "dataset",
        "model",
        "repetition",
        "calibration_fraction",
        "planned_cell",
        "base_cell_status",
        "derived_missing_cell",
        "calibration_artifact_available",
        "derived_in_630_common_grid",
        "verified_outer_partition",
        "outer_partition_classification",
        "prediction_evidence_paths",
    ]
    feasibility_required = [
        "dataset",
        "model",
        "repetition",
        "calibration_fraction",
        "action",
        "crossfit_feasible",
        "failure_reason",
        "source_artifact",
    ]
    if missing := sorted(set(missingness_required) - set(missingness_columns)):
        raise TaskError(
            f"{missingness_path} is missing required columns after schema inspection: "
            f"{missing}"
        )
    if missing := sorted(set(feasibility_required) - set(feasibility_columns)):
        raise TaskError(
            f"{feasibility_path} is missing required columns after schema inspection: "
            f"{missing}"
        )
    missingness = pd.read_csv(missingness_path)
    feasibility = pd.read_csv(feasibility_path)
    complete = missingness.loc[
        missingness["planned_cell"].map(as_bool)
        & ~missingness["derived_missing_cell"].map(as_bool)
        & missingness["calibration_artifact_available"].map(as_bool)
        & missingness["base_cell_status"].astype(str).eq("complete")
    ].copy()
    if complete.duplicated(
        ["dataset", "model", "repetition", "calibration_fraction"]
    ).any():
        raise TaskError("Complete-cell rows are not unique in missingness_audit.csv")

    feasibility = feasibility.loc[feasibility["source_artifact"].notna()].copy()
    feasibility["crossfit_feasible_bool"] = feasibility[
        "crossfit_feasible"
    ].map(as_bool)
    feasibility_key = [
        "dataset",
        "model",
        "repetition",
        "calibration_fraction",
        "action",
    ]
    feasibility_grouped: dict[tuple[str, str, int, float, str], dict[str, Any]] = {}
    for key, group in feasibility.groupby(feasibility_key, dropna=False, sort=False):
        normalized_key = (
            str(key[0]),
            str(key[1]),
            int(key[2]),
            round(float(key[3]), 12),
            str(key[4]),
        )
        values = group["crossfit_feasible_bool"].tolist()
        reasons = sorted(
            {
                str(value)
                for value in group["failure_reason"].dropna().tolist()
                if str(value) not in {"", "none", "nan"}
            }
        )
        feasibility_grouped[normalized_key] = {
            "feasible": bool(values and all(values)),
            "reason": ";".join(reasons),
            "repeat_count": len(group),
        }

    project_root = Path(paths["project_root"])
    cases: list[dict[str, Any]] = []
    for _, row in complete.sort_values(
        ["dataset", "model", "calibration_fraction", "repetition"]
    ).iterrows():
        evidence = parse_evidence_paths(row["prediction_evidence_paths"])
        artifact_paths = locate_case_artifacts(evidence, project_root)
        if not artifact_paths["calibration_path"] or not artifact_paths["test_path"]:
            raise TaskError(
                "Could not resolve calibration/test artifacts for "
                f"{row['dataset']} {row['model']} {row['calibration_fraction']} "
                f"{row['repetition']}"
            )
        action_statuses = []
        action_reasons = []
        for action in CALIBRATED_ACTIONS:
            lookup_key = (
                str(row["dataset"]),
                str(row["model"]),
                int(row["repetition"]),
                round(float(row["calibration_fraction"]), 12),
                action,
            )
            if lookup_key not in feasibility_grouped:
                raise TaskError(f"Missing audited feasibility row: {lookup_key}")
            action_statuses.append(feasibility_grouped[lookup_key]["feasible"])
            reason = feasibility_grouped[lookup_key]["reason"]
            if reason:
                action_reasons.append(reason)
        case = {
            "dataset_family": str(row["dataset_family"]),
            "dataset": str(row["dataset"]),
            "model": str(row["model"]),
            "repetition": int(row["repetition"]),
            "verified_outer_partition": str(row["verified_outer_partition"]),
            "outer_partition_classification": str(
                row["outer_partition_classification"]
            ),
            "calibration_fraction": float(row["calibration_fraction"]),
            "in_630_common_grid": as_bool(row["derived_in_630_common_grid"]),
            "crossfit_feasible": bool(all(action_statuses)),
            "failure_reason": (
                ";".join(sorted(set(action_reasons)))
                if action_reasons
                else ""
            ),
            **artifact_paths,
        }
        case["case_key"] = make_case_key(case)
        cases.append(case)
    if len(cases) != 652:
        raise TaskError(f"Expected 652 complete audited cells, found {len(cases)}")
    if len({case["case_key"] for case in cases}) != len(cases):
        raise TaskError("Derived case keys are not unique")
    common_count = sum(bool(case["in_630_common_grid"]) for case in cases)
    if common_count != 630:
        raise TaskError(f"Expected 630 common-grid cells, found {common_count}")
    schema = {
        "missingness_columns": missingness_columns,
        "feasibility_columns": feasibility_columns,
        "missingness_metric_families": discover_metric_families(
            missingness_columns
        ),
        "feasibility_metric_families": discover_metric_families(
            feasibility_columns
        ),
    }
    return cases, schema


def run_cells(
    cases: Sequence[dict[str, Any]],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, list[dict[str, Any]], dict[str, Any], int]:
    action_rows: list[dict[str, Any]] = []
    diagnostic_rows: list[dict[str, Any]] = []
    parity_rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    schemas: list[dict[str, Any]] = []
    calibrator_fit_count = 0
    worker_count = min(MAX_WORKERS, max(1, os.cpu_count() or 1))
    safe_print(
        f"[calibrators] processing {len(cases)} cells with {worker_count} workers; "
        f"{RESAMPLE_COUNT} paired stratified resamples per feasible cell"
    )
    with ProcessPoolExecutor(max_workers=worker_count) as executor:
        future_to_key = {
            executor.submit(process_cell, dict(case)): case["case_key"]
            for case in cases
        }
        completed = 0
        for future in as_completed(future_to_key):
            case_key = future_to_key[future]
            try:
                result = future.result()
            except Exception as exc:
                errors.append(
                    {
                        "case_key": case_key,
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                        "traceback": traceback.format_exc(),
                    }
                )
                continue
            action_rows.extend(result["action_rows"])
            diagnostic_rows.extend(result["diagnostic_rows"])
            parity_rows.extend(result["parity_rows"])
            calibrator_fit_count += int(result["fit_count"])
            if result["schema"]:
                schemas.append(result["schema"])
            if result["error"] is not None:
                errors.append(result["error"])
            completed += 1
            if completed == 1 or completed % 20 == 0 or completed == len(cases):
                safe_print(f"[calibrators] completed {completed}/{len(cases)} cells")
    action_frame = pd.DataFrame(action_rows)
    diagnostic_frame = pd.DataFrame(diagnostic_rows)
    parity_frame = pd.DataFrame(parity_rows)
    schema_summary = {
        "calibration_npz_key_sets": sorted(
            {
                tuple(schema.get("calibration_npz_keys", []))
                for schema in schemas
            }
        ),
        "test_npz_key_sets": sorted(
            {tuple(schema.get("test_npz_keys", [])) for schema in schemas}
        ),
        "all_calibration_artifacts_have_row_indices": bool(
            schemas
            and all(
                schema.get("calibration_has_row_indices", False)
                for schema in schemas
            )
        ),
        "all_test_artifacts_have_row_indices": bool(
            schemas
            and all(schema.get("test_has_row_indices", False) for schema in schemas)
        ),
    }
    return (
        action_frame,
        diagnostic_frame,
        parity_frame,
        errors,
        schema_summary,
        calibrator_fit_count,
    )


def normalize_action(value: Any) -> str | None:
    return SOURCE_TO_ACTION.get(str(value).strip())


def fraction_key(values: pd.Series) -> pd.Series:
    return pd.to_numeric(values, errors="coerce").round(12)


def load_existing_policy_actions(
    paths: Mapping[str, Path | None],
    common_metadata: pd.DataFrame,
) -> tuple[dict[str, str], dict[str, str], dict[str, Any]]:
    key_columns = ["dataset", "model", "_fraction_key", "repetition"]
    base = common_metadata[
        ["case_key", "dataset", "model", "calibration_fraction", "repetition"]
    ].copy()
    base["_fraction_key"] = fraction_key(base["calibration_fraction"])
    base["repetition"] = pd.to_numeric(
        base["repetition"], errors="raise"
    ).astype(int)
    merged = base.copy()
    merged["selected_action_existing"] = pd.NA
    merged["existing_policy_source"] = pd.NA
    schemas: dict[str, list[str]] = {}

    prior_path = paths.get("prior_policy")
    if isinstance(prior_path, Path) and prior_path.is_file():
        columns = inspect_csv_schema(prior_path)
        schemas["prior_policy_columns"] = columns
        required = {
            "dataset",
            "base_model",
            "calibration_fraction",
            "calibration_resample",
            "selector",
            "feature_ablation",
            "nll_objective_weight",
            "selected_action",
        }
        if required.issubset(columns):
            prior = pd.read_csv(prior_path)
            selected = prior.loc[
                prior["selector"].astype(str).eq("tree_policy")
                & prior["feature_ablation"]
                .astype(str)
                .eq("remove_resample_and_postfit")
                & np.isclose(
                    pd.to_numeric(
                        prior["nll_objective_weight"], errors="coerce"
                    ),
                    OBJECTIVE_NLL_WEIGHT,
                )
            ].copy()
            selected = selected.rename(
                columns={
                    "base_model": "model",
                    "calibration_resample": "repetition",
                    "selected_action": "selected_action_prior",
                }
            )
            selected["_fraction_key"] = fraction_key(
                selected["calibration_fraction"]
            )
            selected["repetition"] = pd.to_numeric(
                selected["repetition"], errors="raise"
            ).astype(int)
            selected = selected[
                [*key_columns, "selected_action_prior"]
            ].drop_duplicates(key_columns)
            merged = merged.merge(
                selected,
                on=key_columns,
                how="left",
                validate="one_to_one",
                suffixes=("_case", "_prior"),
            )
            mapped = merged["selected_action_prior"].map(normalize_action)
            available = mapped.notna()
            merged.loc[available, "selected_action_existing"] = mapped[available]
            merged.loc[available, "existing_policy_source"] = (
                "prior_tree_policy_remove_resample_and_postfit_weight_0.5"
            )

    legacy_path = Path(paths["legacy_policy"])
    columns = inspect_csv_schema(legacy_path)
    schemas["legacy_policy_columns"] = columns
    legacy_required = {
        "dataset_slug",
        "model",
        "fraction",
        "resample",
        "selected_action",
    }
    if not legacy_required.issubset(columns):
        raise TaskError(
            f"{legacy_path} does not contain the fallback frozen policy schema"
        )
    legacy = pd.read_csv(legacy_path).rename(
        columns={
            "dataset_slug": "dataset",
            "fraction": "calibration_fraction",
            "resample": "repetition",
            "selected_action": "selected_action_legacy",
        }
    )
    legacy["_fraction_key"] = fraction_key(legacy["calibration_fraction"])
    legacy["repetition"] = pd.to_numeric(
        legacy["repetition"], errors="raise"
    ).astype(int)
    legacy = legacy[
        [*key_columns, "selected_action_legacy"]
    ].drop_duplicates(key_columns)
    merged = merged.merge(
        legacy,
        on=key_columns,
        how="left",
        validate="one_to_one",
        suffixes=("_resolved", "_legacy"),
    )
    legacy_mapped = merged["selected_action_legacy"].map(normalize_action)
    missing = merged["selected_action_existing"].isna()
    fillable = missing & legacy_mapped.notna()
    merged.loc[fillable, "selected_action_existing"] = legacy_mapped[fillable]
    merged.loc[fillable, "existing_policy_source"] = (
        "legacy_leave_one_dataset_rule_policy"
    )
    if merged["selected_action_existing"].isna().any():
        unresolved = merged.loc[
            merged["selected_action_existing"].isna(), "case_key"
        ].tolist()
        raise TaskError(
            "Existing policy action could not be resolved for common-grid cells: "
            f"{unresolved[:10]}"
        )
    actions = {
        str(row.case_key): str(row.selected_action_existing)
        for row in merged.itertuples()
    }
    sources = {
        str(row.case_key): str(row.existing_policy_source)
        for row in merged.itertuples()
    }
    schemas["resolved_source_counts"] = (
        merged["existing_policy_source"].value_counts().to_dict()
    )
    schemas["resolved_action_counts"] = (
        merged["selected_action_existing"].value_counts().to_dict()
    )
    return actions, sources, schemas


def build_validation_estimates(
    action_frame: pd.DataFrame,
    diagnostic_frame: pd.DataFrame,
    common_keys: set[str],
) -> tuple[
    dict[str, dict[str, tuple[float, float]]],
    dict[str, dict[str, tuple[float, float]]],
    set[str],
]:
    rank_metric = "accuracy_normalized_excess_aurc"
    common_actions = action_frame.loc[
        action_frame["case_key"].isin(common_keys)
    ].copy()
    same: dict[str, dict[str, tuple[float, float]]] = {}
    for case_key, group in common_actions.groupby("case_key", sort=False):
        same[str(case_key)] = {}
        for row in group.itertuples():
            same[str(case_key)][str(row.action)] = (
                float(getattr(row, "calibration_nll")),
                float(getattr(row, f"calibration_{rank_metric}")),
            )
    valid = diagnostic_frame.loc[
        diagnostic_frame["case_key"].isin(common_keys)
        & diagnostic_frame["status"].astype(str).eq("ok")
    ].copy()
    direct: dict[str, dict[str, tuple[float, float]]] = {
        key: {} for key in common_keys
    }
    if not valid.empty:
        raw_aggregate = (
            valid.groupby("case_key", as_index=False)[
                [
                    "oof_raw_nll",
                    f"oof_raw_{rank_metric}",
                ]
            ]
            .mean()
        )
        for row in raw_aggregate.itertuples():
            direct[str(row.case_key)]["raw"] = (
                float(row.oof_raw_nll),
                float(getattr(row, f"oof_raw_{rank_metric}")),
            )
        calibrated_aggregate = (
            valid.groupby(["case_key", "action"], as_index=False)[
                [
                    "oof_calibrated_nll",
                    f"oof_calibrated_{rank_metric}",
                ]
            ]
            .mean()
        )
        for row in calibrated_aggregate.itertuples():
            direct[str(row.case_key)][str(row.action)] = (
                float(row.oof_calibrated_nll),
                float(getattr(row, f"oof_calibrated_{rank_metric}")),
            )
    for case_key in common_keys:
        if "raw" not in direct[case_key]:
            direct[case_key]["raw"] = same[case_key]["raw"]
    complete = {
        case_key
        for case_key, estimates in direct.items()
        if all(action in estimates for action in ACTIONS)
    }
    return same, direct, complete


def robust_scale(values: Sequence[float]) -> float:
    array = np.asarray(
        [value for value in values if math.isfinite(float(value))],
        dtype=np.float64,
    )
    if len(array) == 0:
        return 1.0
    value = float(np.std(array))
    if not math.isfinite(value) or value <= OBJECTIVE_SCALE_FLOOR:
        value = float(np.mean(np.abs(array)))
    return max(value, OBJECTIVE_SCALE_FLOOR)


def raw_first_argmin(scores: Mapping[str, float]) -> tuple[str, float]:
    finite = {
        action: float(value)
        for action, value in scores.items()
        if math.isfinite(float(value))
    }
    if not finite:
        return "raw", math.inf
    best_value = min(finite.values())
    candidates = [
        action
        for action in ACTIONS
        if action in finite
        and finite[action] <= best_value + ACTION_TIE_TOLERANCE
    ]
    action = min(candidates, key=lambda name: ACTION_RANK[name])
    return action, finite[action]


def prepare_fold_estimates(
    source: Mapping[str, Mapping[str, tuple[float, float]]],
    metadata: pd.DataFrame,
    holdout_family: str,
    treatment: str,
    complete_keys: set[str],
) -> tuple[
    dict[str, dict[str, tuple[float, float]]],
    dict[str, dict[str, bool]],
    tuple[float, float],
]:
    all_keys = metadata["case_key"].astype(str).tolist()
    train_keys = metadata.loc[
        metadata["dataset_family"].astype(str) != holdout_family,
        "case_key",
    ].astype(str).tolist()
    if treatment == "complete_case":
        all_keys = [key for key in all_keys if key in complete_keys]
        train_keys = [key for key in train_keys if key in complete_keys]
    prepared: dict[str, dict[str, tuple[float, float]]] = {}
    imputed: dict[str, dict[str, bool]] = {}
    medians: dict[tuple[str, int], float] = {}
    if treatment == "missing_indicator_fold_median":
        for action in CALIBRATED_ACTIONS:
            for metric_index in (0, 1):
                gains = []
                for case_key in train_keys:
                    values = source.get(case_key, {})
                    if "raw" in values and action in values:
                        gains.append(
                            values[action][metric_index]
                            - values["raw"][metric_index]
                        )
                medians[(action, metric_index)] = (
                    float(np.median(gains)) if gains else 0.0
                )
    for case_key in all_keys:
        available = source.get(case_key, {})
        raw_values = available.get("raw")
        if raw_values is None:
            continue
        prepared[case_key] = {"raw": raw_values}
        imputed[case_key] = {"raw": False}
        for action in CALIBRATED_ACTIONS:
            if action in available:
                prepared[case_key][action] = available[action]
                imputed[case_key][action] = False
            elif treatment == "missing_indicator_fold_median":
                prepared[case_key][action] = (
                    raw_values[0] + medians[(action, 0)],
                    raw_values[1] + medians[(action, 1)],
                )
                imputed[case_key][action] = True
            elif treatment == "conservative_raw_default":
                imputed[case_key][action] = True

    regret_nll: list[float] = []
    regret_rank: list[float] = []
    for case_key in train_keys:
        values = prepared.get(case_key, {})
        if not values:
            continue
        finite_actions = [
            action
            for action in ACTIONS
            if action in values
            and math.isfinite(values[action][0])
            and math.isfinite(values[action][1])
        ]
        if not finite_actions:
            continue
        best_nll = min(values[action][0] for action in finite_actions)
        best_rank = min(values[action][1] for action in finite_actions)
        for action in finite_actions:
            regret_nll.append(values[action][0] - best_nll)
            regret_rank.append(values[action][1] - best_rank)
    scales = (robust_scale(regret_nll), robust_scale(regret_rank))
    return prepared, imputed, scales


def select_validation_actions(
    source: Mapping[str, Mapping[str, tuple[float, float]]],
    metadata: pd.DataFrame,
    treatment: str,
    complete_keys: set[str],
) -> tuple[
    dict[str, str],
    dict[str, bool],
    dict[str, float],
]:
    selections: dict[str, str] = {}
    selected_imputed: dict[str, bool] = {}
    selected_scores: dict[str, float] = {}
    for holdout_family in sorted(metadata["dataset_family"].astype(str).unique()):
        prepared, imputed, scales = prepare_fold_estimates(
            source,
            metadata,
            holdout_family,
            treatment,
            complete_keys,
        )
        heldout_keys = metadata.loc[
            metadata["dataset_family"].astype(str) == holdout_family,
            "case_key",
        ].astype(str).tolist()
        if treatment == "complete_case":
            heldout_keys = [
                case_key
                for case_key in heldout_keys
                if case_key in complete_keys
            ]
        for case_key in heldout_keys:
            values = prepared.get(case_key, {})
            if treatment == "conservative_raw_default" and any(
                action not in values for action in CALIBRATED_ACTIONS
            ):
                selections[case_key] = "raw"
                selected_imputed[case_key] = True
                selected_scores[case_key] = 0.0
                continue
            finite_actions = [
                action
                for action in ACTIONS
                if action in values
                and math.isfinite(values[action][0])
                and math.isfinite(values[action][1])
            ]
            if not finite_actions:
                selections[case_key] = "raw"
                selected_imputed[case_key] = True
                selected_scores[case_key] = math.inf
                continue
            best_nll = min(values[action][0] for action in finite_actions)
            best_rank = min(values[action][1] for action in finite_actions)
            scores = {
                action: (
                    OBJECTIVE_NLL_WEIGHT
                    * (values[action][0] - best_nll)
                    / scales[0]
                    + OBJECTIVE_RANK_WEIGHT
                    * (values[action][1] - best_rank)
                    / scales[1]
                )
                for action in finite_actions
            }
            selected, score = raw_first_argmin(scores)
            selections[case_key] = selected
            selected_imputed[case_key] = bool(
                imputed.get(case_key, {}).get(selected, False)
            )
            selected_scores[case_key] = score
    return selections, selected_imputed, selected_scores


def build_policy_outputs(
    action_frame: pd.DataFrame,
    diagnostic_frame: pd.DataFrame,
    existing_actions: Mapping[str, str],
    existing_sources: Mapping[str, str],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    common_actions = action_frame.loc[
        action_frame["in_630_common_grid"].map(as_bool)
    ].copy()
    required_action_columns = [
        "case_key",
        "dataset_family",
        "dataset",
        "model",
        "repetition",
        "verified_outer_partition",
        "outer_partition_classification",
        "calibration_fraction",
        "action",
        *[f"test_{metric}" for metric in PRESPECIFIED_METRICS],
    ]
    require_columns(common_actions, required_action_columns, "computed action metrics")
    if common_actions.duplicated(["case_key", "action"]).any():
        raise TaskError("Computed action metrics are not unique by case/action")
    action_counts = common_actions.groupby("case_key")["action"].nunique()
    if len(action_counts) != 630 or not (action_counts == len(ACTIONS)).all():
        raise TaskError("The common grid does not have all three refitted actions")
    metadata_columns = [
        "case_key",
        "dataset_family",
        "dataset",
        "model",
        "repetition",
        "verified_outer_partition",
        "outer_partition_classification",
        "calibration_fraction",
    ]
    metadata = (
        common_actions[metadata_columns]
        .drop_duplicates("case_key")
        .sort_values("case_key")
        .reset_index(drop=True)
    )
    common_keys = set(metadata["case_key"].astype(str))
    same_estimates, direct_estimates, complete_keys = build_validation_estimates(
        action_frame,
        diagnostic_frame,
        common_keys,
    )
    if len(complete_keys) != 540:
        raise TaskError(
            f"Expected 540 complete-case common-grid cells, found {len(complete_keys)}"
        )
    lookup = {
        (str(row["case_key"]), str(row["action"])): row.to_dict()
        for _, row in common_actions.iterrows()
    }
    frequency_rows: list[dict[str, Any]] = []
    metric_rows: list[dict[str, Any]] = []
    selection_audit: dict[str, Any] = {}
    for treatment in TREATMENTS:
        eligible_keys = (
            complete_keys if treatment == "complete_case" else common_keys
        )
        same_actions, same_imputed, same_scores = select_validation_actions(
            same_estimates,
            metadata,
            treatment,
            complete_keys,
        )
        direct_actions, direct_imputed, direct_scores = select_validation_actions(
            direct_estimates,
            metadata,
            treatment,
            complete_keys,
        )
        policy_actions: dict[str, dict[str, str]] = {
            "raw": {case_key: "raw" for case_key in eligible_keys},
            "always_temperature_scaled": {
                case_key: "temperature_scaled" for case_key in eligible_keys
            },
            "always_diagonal_calibrated": {
                case_key: "diagonal_calibrated" for case_key in eligible_keys
            },
            "same_split_selector": {
                case_key: same_actions[case_key] for case_key in eligible_keys
            },
            "direct_crossfitted_validation_selector": {
                case_key: direct_actions[case_key] for case_key in eligible_keys
            },
            "existing_skip_policy": {},
        }
        for case_key in eligible_keys:
            action = existing_actions[case_key]
            if (
                treatment == "conservative_raw_default"
                and case_key not in complete_keys
            ):
                action = "raw"
            policy_actions["existing_skip_policy"][case_key] = action

        for policy in POLICIES:
            selections = policy_actions[policy]
            if set(selections) != set(eligible_keys):
                raise TaskError(
                    f"{policy}/{treatment} does not reconcile to eligible cells"
                )
            denominator = len(eligible_keys)
            counts = {
                action: sum(
                    selected == action for selected in selections.values()
                )
                for action in ACTIONS
            }
            if sum(counts.values()) != denominator:
                raise TaskError(
                    f"{policy}/{treatment} action counts do not reconcile"
                )
            for action in ACTIONS:
                frequency_rows.append(
                    {
                        "analysis_grid": "common_630",
                        "missing_feature_treatment": treatment,
                        "treatment_description": TREATMENT_DESCRIPTIONS[treatment],
                        "policy": policy,
                        "action": action,
                        "action_count": counts[action],
                        "eligible_cell_count": denominator,
                        "common_grid_cell_count": 630,
                        "excluded_infeasible_cell_count": 630 - denominator,
                        "action_frequency": counts[action] / denominator,
                        "frequency_reconciles": sum(counts.values()) == denominator,
                        "raw_first_tie_tolerance": ACTION_TIE_TOLERANCE,
                        "reported_all_raw_common_grid_count": (
                            630
                            if policy
                            == "direct_crossfitted_validation_selector"
                            else pd.NA
                        ),
                        "independent_raw_count": (
                            counts["raw"]
                            if policy
                            == "direct_crossfitted_validation_selector"
                            else pd.NA
                        ),
                        "reported_all_raw_result_matches": (
                            counts["raw"] == 630
                            if policy
                            == "direct_crossfitted_validation_selector"
                            and denominator == 630
                            else pd.NA
                        ),
                    }
                )

            for case_key in sorted(eligible_keys):
                selected_action = selections[case_key]
                selected_row = lookup[(case_key, selected_action)]
                raw_row = lookup[(case_key, "raw")]
                if policy == "same_split_selector":
                    feature_imputed = bool(same_imputed.get(case_key, False))
                    selection_score = same_scores.get(case_key, math.nan)
                    provenance = "refitted_full_calibration_apparent_metrics"
                elif policy == "direct_crossfitted_validation_selector":
                    feature_imputed = bool(direct_imputed.get(case_key, False))
                    selection_score = direct_scores.get(case_key, math.nan)
                    provenance = "matched_repeated_oof_metrics"
                elif policy == "existing_skip_policy":
                    feature_imputed = bool(
                        treatment == "conservative_raw_default"
                        and case_key not in complete_keys
                    )
                    selection_score = math.nan
                    provenance = existing_sources[case_key]
                else:
                    feature_imputed = False
                    selection_score = math.nan
                    provenance = "fixed_action_baseline"
                for metric in PRESPECIFIED_METRICS:
                    values_by_action = {
                        action: float(lookup[(case_key, action)][f"test_{metric}"])
                        for action in ACTIONS
                    }
                    value = values_by_action[selected_action]
                    raw_value = float(raw_row[f"test_{metric}"])
                    lower = LOWER_IS_BETTER[metric]
                    oracle_best = (
                        min(values_by_action.values())
                        if lower
                        else max(values_by_action.values())
                    )
                    regret = (
                        value - oracle_best if lower else oracle_best - value
                    )
                    metric_rows.append(
                        {
                            "analysis_grid": "common_630",
                            "missing_feature_treatment": treatment,
                            "treatment_description": TREATMENT_DESCRIPTIONS[
                                treatment
                            ],
                            "policy": policy,
                            "case_key": case_key,
                            "dataset_family": selected_row["dataset_family"],
                            "dataset": selected_row["dataset"],
                            "model": selected_row["model"],
                            "repetition": int(selected_row["repetition"]),
                            "verified_outer_partition": selected_row[
                                "verified_outer_partition"
                            ],
                            "outer_partition_classification": selected_row[
                                "outer_partition_classification"
                            ],
                            "calibration_fraction": float(
                                selected_row["calibration_fraction"]
                            ),
                            "selected_action": selected_action,
                            "selection_provenance": provenance,
                            "selected_action_feature_imputed": feature_imputed,
                            "selection_estimated_objective": selection_score,
                            "metric_name": metric,
                            "metric_lower_is_better": lower,
                            "value": value,
                            "raw_value": raw_value,
                            "delta_vs_raw": value - raw_value,
                            "oracle_best_value": oracle_best,
                            "regret_to_three_action_oracle": regret,
                            "nll_clip": NLL_CLIP,
                            "tie_rule": (
                                "raw_first_within_1e-12_then_temperature_then_diagonal"
                            ),
                        }
                    )
        selection_audit[treatment] = {
            "eligible_cell_count": len(eligible_keys),
            "complete_crossfit_cell_count": len(complete_keys),
            "same_split_action_counts": pd.Series(
                policy_actions["same_split_selector"]
            ).value_counts().to_dict(),
            "direct_crossfit_action_counts": pd.Series(
                policy_actions["direct_crossfitted_validation_selector"]
            ).value_counts().to_dict(),
            "existing_skip_action_counts": pd.Series(
                policy_actions["existing_skip_policy"]
            ).value_counts().to_dict(),
        }

    frequencies = pd.DataFrame(frequency_rows).sort_values(
        ["missing_feature_treatment", "policy", "action"]
    )
    metrics_long = pd.DataFrame(metric_rows).sort_values(
        [
            "missing_feature_treatment",
            "policy",
            "case_key",
            "metric_name",
        ]
    )
    expected_rows = 0
    for treatment in TREATMENTS:
        cell_count = 540 if treatment == "complete_case" else 630
        expected_rows += cell_count * len(POLICIES) * len(PRESPECIFIED_METRICS)
    if len(metrics_long) != expected_rows:
        raise TaskError(
            f"Policy metric row count mismatch: {len(metrics_long)} != {expected_rows}"
        )
    group_metric_counts = metrics_long.groupby(
        ["missing_feature_treatment", "policy", "case_key"]
    )["metric_name"].nunique()
    if not (group_metric_counts == len(PRESPECIFIED_METRICS)).all():
        raise TaskError("A policy/cell is missing one or more prespecified metrics")

    aggregate = (
        metrics_long.groupby(
            ["missing_feature_treatment", "policy", "metric_name"],
            as_index=False,
        )
        .agg(
            eligible_cell_count=("case_key", "nunique"),
            mean_value=("value", "mean"),
            mean_delta_vs_raw=("delta_vs_raw", "mean"),
            mean_regret_to_three_action_oracle=(
                "regret_to_three_action_oracle",
                "mean",
            ),
        )
    )
    frequency_wide = (
        frequencies.pivot_table(
            index=["missing_feature_treatment", "policy"],
            columns="action",
            values="action_count",
            aggfunc="first",
            fill_value=0,
        )
        .reset_index()
        .rename(
            columns={
                "raw": "raw_action_count",
                "temperature_scaled": "temperature_scaled_action_count",
                "diagonal_calibrated": "diagonal_calibrated_action_count",
            }
        )
    )
    sensitivity = aggregate.merge(
        frequency_wide,
        on=["missing_feature_treatment", "policy"],
        how="left",
        validate="many_to_one",
        suffixes=("_metric", "_frequency"),
    )
    sensitivity["crossfit_infeasible_common_grid_cell_count"] = 90
    sensitivity["treatment_description"] = sensitivity[
        "missing_feature_treatment"
    ].map(TREATMENT_DESCRIPTIONS)
    sensitivity["comparison_scope"] = "same eligible cells within each treatment"
    sensitivity = sensitivity.sort_values(
        ["policy", "metric_name", "missing_feature_treatment"]
    )
    return frequencies, metrics_long, sensitivity, selection_audit


def build_outer_evidence(
    paths: Mapping[str, Path | None],
    cases: Sequence[dict[str, Any]],
) -> tuple[pd.DataFrame, dict[str, Any]]:
    audit_results_path = Path(paths["audit_results"])
    audit_results = json.loads(audit_results_path.read_text(encoding="utf-8"))
    if not isinstance(audit_results, dict):
        raise TaskError("task_01 results.json is not a JSON object")
    outer_audit = audit_results.get("outer_partition_audit")
    if not isinstance(outer_audit, dict):
        raise TaskError("task_01 results.json lacks outer_partition_audit")
    verified_count = int(
        outer_audit.get("verified_independent_cached_cell_count", 0)
    )
    case_frame = pd.DataFrame(cases)
    rows = []
    for dataset, group in case_frame.groupby("dataset", sort=True):
        classifications = sorted(
            group["outer_partition_classification"].astype(str).unique()
        )
        partitions = sorted(group["verified_outer_partition"].astype(str).unique())
        repetitions = [
            int(value)
            for value in sorted(group["repetition"].astype(int).unique())
        ]
        independent_partitions = (
            len(partitions)
            if classifications == ["verified_independent"]
            else 0
        )
        rows.append(
            {
                "dataset": dataset,
                "dataset_family": str(group["dataset_family"].iloc[0]),
                "cached_partition_count": len(partitions),
                "cached_partition_ids": json.dumps(partitions),
                "partition_classifications": json.dumps(classifications),
                "calibration_repetition_values": json.dumps(repetitions),
                "verified_independent_partition_count": independent_partitions,
                "minimum_required_independent_partitions": 3,
                "outer_policy_comparison_estimable": independent_partitions >= 3,
                "status": (
                    "estimable"
                    if independent_partitions >= 3
                    else "not_estimable_shared_test_repetitions"
                ),
                "shared_test_repetitions_used_as_independent": False,
            }
        )
    frame = pd.DataFrame(rows)
    estimable = bool(
        verified_count > 0
        and (frame["verified_independent_partition_count"] >= 3).any()
    )
    status = {
        "generated_at": utc_now(),
        "status": "estimable" if estimable else "not_estimable",
        "outer_robustness_claim_allowed": estimable,
        "minimum_required_paired_partitions_per_dataset": 3,
        "verified_independent_cached_cell_count": verified_count,
        "dataset_count": len(frame),
        "datasets_with_at_least_three_independent_partitions": int(
            (frame["verified_independent_partition_count"] >= 3).sum()
        ),
        "shared_test_multi_repetition_group_count": int(
            outer_audit.get("shared_test_multi_repetition_group_count", 0)
        ),
        "classification_counts": outer_audit.get("classification_counts", {}),
        "reason": (
            "Task 1 classified every cached repetition as shared-test evidence; "
            "calibration repetitions are not independent outer partitions."
            if not estimable
            else "At least one dataset supplies three verified independent partitions."
        ),
        "shared_test_repetitions_used_as_independent": False,
        "source": str(audit_results_path),
    }
    return frame, status


def summarize_diagnostics(
    diagnostic_frame: pd.DataFrame,
) -> list[dict[str, Any]]:
    valid = diagnostic_frame.loc[
        diagnostic_frame["status"].astype(str).eq("ok")
    ].copy()
    summaries: list[dict[str, Any]] = []
    for action in CALIBRATED_ACTIONS:
        subset = valid.loc[valid["action"].astype(str).eq(action)]
        for metric in DIAGNOSTIC_METRICS:
            test_column = f"independent_test_gain_{metric}"
            apparent_column = f"apparent_gain_{metric}"
            oof_column = f"oof_gain_{metric}"
            apparent_bias_column = (
                f"apparent_minus_independent_test_gain_{metric}"
            )
            oof_bias_column = f"oof_minus_independent_test_gain_{metric}"
            required = [
                test_column,
                apparent_column,
                oof_column,
                apparent_bias_column,
                oof_bias_column,
            ]
            if any(column not in subset.columns for column in required):
                continue
            numeric = subset[required].apply(pd.to_numeric, errors="coerce")
            finite = numeric.replace([np.inf, -np.inf], np.nan).dropna()
            if finite.empty:
                continue
            apparent_correlation = float(
                finite[apparent_column].corr(
                    finite[test_column], method="spearman"
                )
            )
            oof_correlation = float(
                finite[oof_column].corr(
                    finite[test_column], method="spearman"
                )
            )
            summaries.append(
                {
                    "action": action,
                    "metric_name": metric,
                    "paired_resample_rows": len(finite),
                    "mean_apparent_gain": float(
                        finite[apparent_column].mean()
                    ),
                    "mean_oof_gain": float(finite[oof_column].mean()),
                    "mean_independent_test_gain": float(
                        finite[test_column].mean()
                    ),
                    "mean_apparent_minus_independent_test_gain": float(
                        finite[apparent_bias_column].mean()
                    ),
                    "mean_oof_minus_independent_test_gain": float(
                        finite[oof_bias_column].mean()
                    ),
                    "mean_absolute_apparent_error_to_test": float(
                        np.abs(finite[apparent_bias_column]).mean()
                    ),
                    "mean_absolute_oof_error_to_test": float(
                        np.abs(finite[oof_bias_column]).mean()
                    ),
                    "apparent_gain_spearman_with_test_gain": apparent_correlation,
                    "oof_gain_spearman_with_test_gain": oof_correlation,
                }
            )
    return summaries


def choose_research_seed(
    frequencies: pd.DataFrame,
) -> dict[str, Any] | None:
    target = frequencies.loc[
        frequencies["missing_feature_treatment"]
        .astype(str)
        .eq("conservative_raw_default")
        & frequencies["policy"]
        .astype(str)
        .eq("direct_crossfitted_validation_selector")
        & frequencies["action"].astype(str).eq("raw")
    ]
    if len(target) != 1:
        return None
    raw_count = int(target.iloc[0]["action_count"])
    if raw_count == 630:
        return {
            "title": (
                "Direct cross-fitted validation selects raw on every common-grid case"
            ),
            "summary": (
                "An independent 20-resample reconstruction with matched calibrator "
                "fit counts, matched diagnostic evaluation sizes, and a raw-first "
                "tie rule selected raw probabilities on all 630 common-grid cells "
                "under the conservative infeasibility treatment."
            ),
            "seed_type": "surprising_negative_result",
            "trigger": {
                "independently_reconstructed_raw_count": raw_count,
                "reported_raw_count": 630,
                "discrepancy": 0,
            },
            "follow_up_questions": [
                "Does the all-raw collapse persist under genuinely independent outer splits?",
                "Which diagnostic components fail to track independent-test gain?",
                "Can a shrinkage selector outperform raw without using post-selection test information?",
            ],
            "tags": [
                "calibration",
                "cross-fitting",
                "negative-result",
                "selective-classification",
                "selector-collapse",
            ],
            "confidence": 0.99,
            "evidence_paths": [
                "artifacts/remediation/policy_action_frequencies.csv",
                "artifacts/remediation/matched_diagnostic_validity.csv",
                "artifacts/remediation/missing_feature_sensitivity.csv",
                "results.json",
            ],
        }
    return {
        "title": (
            "Matched diagnostic reconstruction contradicts the reported all-raw selector"
        ),
        "summary": (
            "After matching calibrator fitting counts and evaluation sizes across "
            "apparent, OOF, and independent-test estimates, the direct cross-fitted "
            f"selector chose raw on {raw_count} of 630 common-grid cells rather than "
            "the previously reported 630 of 630."
        ),
        "seed_type": "contradiction",
        "trigger": {
            "independently_reconstructed_raw_count": raw_count,
            "reported_raw_count": 630,
            "discrepancy": raw_count - 630,
        },
        "follow_up_questions": [
            "Is the discrepancy caused by equalized fit size, evaluation size, or the larger resampling depth?",
            "Which dataset families account for the non-raw selections?",
            "Does the corrected selector improve independent-test metrics or merely change action frequency?",
        ],
        "tags": [
            "calibration",
            "cross-fitting",
            "contradiction",
            "matched-resampling",
        ],
        "confidence": 0.95,
        "evidence_paths": [
            "artifacts/remediation/policy_action_frequencies.csv",
            "artifacts/remediation/matched_diagnostic_validity.csv",
            "results.json",
        ],
    }


def validate_diagnostic_output(
    diagnostic_frame: pd.DataFrame,
) -> dict[str, Any]:
    required = [
        "case_key",
        "action",
        "resample",
        "status",
        "apparent_fit_count",
        "oof_fit_count",
        "independent_test_fit_count",
        "apparent_evaluation_count",
        "oof_evaluation_count",
        "independent_test_evaluation_count",
    ]
    require_columns(diagnostic_frame, required, "matched diagnostics")
    expected_rows = 652 * len(CALIBRATED_ACTIONS) * RESAMPLE_COUNT
    if len(diagnostic_frame) != expected_rows:
        raise TaskError(
            f"Matched diagnostic row count mismatch: {len(diagnostic_frame)} "
            f"!= {expected_rows}"
        )
    if diagnostic_frame.duplicated(
        ["case_key", "action", "resample"]
    ).any():
        raise TaskError("Matched diagnostics contain duplicate paired keys")
    valid = diagnostic_frame.loc[
        diagnostic_frame["status"].astype(str).eq("ok")
    ].copy()
    fit_identity = bool(
        (
            valid["apparent_fit_count"]
            == valid["oof_fit_count"]
        ).all()
        and (
            valid["apparent_fit_count"]
            == valid["independent_test_fit_count"]
        ).all()
    )
    evaluation_identity = bool(
        (
            valid["apparent_evaluation_count"]
            == valid["oof_evaluation_count"]
        ).all()
        and (
            valid["apparent_evaluation_count"]
            == valid["independent_test_evaluation_count"]
        ).all()
    )
    if not fit_identity or not evaluation_identity:
        raise TaskError("Matched diagnostic sample-count identity check failed")
    expected_valid = 562 * len(CALIBRATED_ACTIONS) * RESAMPLE_COUNT
    if len(valid) != expected_valid:
        raise TaskError(
            f"Expected {expected_valid} feasible paired rows, found {len(valid)}"
        )
    return {
        "row_count": len(diagnostic_frame),
        "feasible_row_count": len(valid),
        "infeasible_row_count": len(diagnostic_frame) - len(valid),
        "unique_cell_count": int(diagnostic_frame["case_key"].nunique()),
        "fit_counts_identical_within_every_pair": fit_identity,
        "evaluation_counts_identical_within_every_pair": evaluation_identity,
        "resample_values": sorted(
            diagnostic_frame["resample"].astype(int).unique().tolist()
        ),
    }


def main() -> int:
    started_at = utc_now()
    paths = derive_paths()
    task_dir = Path(paths["task_dir"])
    output_dir = Path(paths["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)
    safe_print("[setup] inspecting audited schemas and resolving cached artifacts")
    cases, input_schema = build_cases(paths)
    safe_print(
        "[setup] resolved 652 complete cells, including 630 common-grid cells; "
        f"feasible cells={sum(case['crossfit_feasible'] for case in cases)}"
    )

    feature_schema: list[str] = []
    diagnostic_features_path = Path(paths["diagnostic_features"])
    if diagnostic_features_path.is_file():
        feature_schema = inspect_csv_schema(diagnostic_features_path)
    input_schema["stored_policy_feature_columns"] = feature_schema
    input_schema["stored_policy_feature_metric_families"] = (
        discover_metric_families(feature_schema)
    )

    (
        action_frame,
        diagnostic_frame,
        parity_frame,
        processing_errors,
        probability_schema,
        calibrator_fit_count,
    ) = run_cells(cases)
    if processing_errors:
        error_path = output_dir / "processing_errors.csv"
        atomic_write_csv(pd.DataFrame(processing_errors), error_path)
        common_error_keys = {
            error["case_key"]
            for error in processing_errors
            if error.get("case_key")
            in {
                case["case_key"]
                for case in cases
                if case["in_630_common_grid"]
            }
        }
        raise TaskError(
            f"{len(processing_errors)} cell-processing errors occurred, including "
            f"{len(common_error_keys)} common-grid cells; see {error_path}"
        )
    if len(action_frame) != 652 * len(ACTIONS):
        raise TaskError(
            f"Expected {652 * len(ACTIONS)} action rows, found {len(action_frame)}"
        )
    diagnostic_validation = validate_diagnostic_output(diagnostic_frame)

    diagnostic_path = output_dir / "matched_diagnostic_validity.csv"
    frequency_path = output_dir / "policy_action_frequencies.csv"
    metrics_path = output_dir / "policy_metrics_long.csv"
    sensitivity_path = output_dir / "missing_feature_sensitivity.csv"
    outer_results_path = output_dir / "outer_partition_results.csv"
    outer_status_path = output_dir / "outer_evidence_status.json"
    safe_print("[output] writing matched diagnostic validity table")
    diagnostic_frame = diagnostic_frame.sort_values(
        ["case_key", "action", "resample"]
    ).reset_index(drop=True)
    atomic_write_csv(diagnostic_frame, diagnostic_path)

    common_metadata = (
        action_frame.loc[action_frame["in_630_common_grid"].map(as_bool)]
        [
            [
                "case_key",
                "dataset_family",
                "dataset",
                "model",
                "repetition",
                "calibration_fraction",
            ]
        ]
        .drop_duplicates("case_key")
    )
    existing_actions, existing_sources, existing_policy_schema = (
        load_existing_policy_actions(paths, common_metadata)
    )
    safe_print("[policies] evaluating fixed actions and selectors under three treatments")
    frequencies, metrics_long, sensitivity, selection_audit = build_policy_outputs(
        action_frame,
        diagnostic_frame,
        existing_actions,
        existing_sources,
    )
    atomic_write_csv(frequencies, frequency_path)
    atomic_write_csv(metrics_long, metrics_path)
    atomic_write_csv(sensitivity, sensitivity_path)

    outer_results, outer_status = build_outer_evidence(paths, cases)
    atomic_write_csv(outer_results, outer_results_path)
    atomic_write_json(outer_status_path, outer_status)

    diagnostic_summary = summarize_diagnostics(diagnostic_frame)
    parity_finite = pd.to_numeric(
        parity_frame.get(
            "maximum_absolute_probability_difference",
            pd.Series(dtype=float),
        ),
        errors="coerce",
    )
    parity_max = (
        float(parity_finite.max())
        if parity_finite.notna().any()
        else None
    )
    parity_failures = int(
        (parity_frame["parity_status"].astype(str) == "outside_tolerance").sum()
    )
    research_seed = choose_research_seed(frequencies)
    if research_seed is not None:
        atomic_write_json(task_dir / "research_seed.json", research_seed)

    direct_target = frequencies.loc[
        frequencies["missing_feature_treatment"]
        .astype(str)
        .eq("conservative_raw_default")
        & frequencies["policy"]
        .astype(str)
        .eq("direct_crossfitted_validation_selector")
        & frequencies["action"].astype(str).eq("raw")
    ]
    direct_raw_count = int(direct_target.iloc[0]["action_count"])
    frequency_reconciliation = bool(
        frequencies["frequency_reconciles"].map(as_bool).all()
    )
    metric_group_counts = (
        metrics_long.groupby(["missing_feature_treatment", "policy"])[
            "case_key"
        ]
        .nunique()
        .to_dict()
    )
    api_signatures = {
        "numpy.load": str(inspect.signature(np.load)),
        "pandas.read_csv": str(inspect.signature(pd.read_csv)),
        "concurrent.futures.ProcessPoolExecutor": str(
            inspect.signature(ProcessPoolExecutor)
        ),
    }
    results = {
        "task": "Validate diagnostics and selector baselines",
        "status": "completed",
        "started_at": started_at,
        "generated_at": utc_now(),
        "project_root": str(paths["project_root"]),
        "output_root": str(task_dir),
        "inputs": {
            "task_01_results": str(paths["audit_results"]),
            "missingness_audit": str(paths["missingness"]),
            "crossfit_feasibility": str(paths["feasibility"]),
            "fallback_rules": str(paths["fallback_rules"]),
            "stored_policy_features": str(paths["diagnostic_features"]),
            "prior_policy_decisions": (
                str(paths["prior_policy"])
                if paths["prior_policy"] is not None
                else None
            ),
            "legacy_policy_decisions": str(paths["legacy_policy"]),
        },
        "outputs": {
            "matched_diagnostic_validity": str(
                diagnostic_path.relative_to(task_dir)
            ),
            "policy_action_frequencies": str(
                frequency_path.relative_to(task_dir)
            ),
            "policy_metrics_long": str(metrics_path.relative_to(task_dir)),
            "missing_feature_sensitivity": str(
                sensitivity_path.relative_to(task_dir)
            ),
            "outer_partition_results": str(
                outer_results_path.relative_to(task_dir)
            ),
            "outer_evidence_status": str(
                outer_status_path.relative_to(task_dir)
            ),
        },
        "configuration": {
            "base_classifier_refits": 0,
            "calibrator_refits": calibrator_fit_count,
            "calibrators": {
                "temperature_scaled": {
                    "transform": "softmax(log(p) / temperature)",
                    "temperature_bounds": [0.05, 20.0],
                    "optimizer": "48-step bounded golden-section search",
                    "input_log_floor": CALIBRATOR_LOG_FLOOR,
                },
                "diagonal_calibrated": {
                    "transform": "softmax(scale * log(p) + bias)",
                    "steps": DIAGONAL_STEPS,
                    "learning_rate": DIAGONAL_LEARNING_RATE,
                    "scale_l2_to_identity": DIAGONAL_L2,
                    "input_log_floor": CALIBRATOR_LOG_FLOOR,
                },
            },
            "nll_clip": NLL_CLIP,
            "paired_stratified_resamples": RESAMPLE_COUNT,
            "paired_seed_root": SEED,
            "maximum_cpu_workers": min(
                MAX_WORKERS, max(1, os.cpu_count() or 1)
            ),
            "maximum_crossfit_folds": MAX_STRATIFIED_FOLDS,
            "objective_nll_weight": OBJECTIVE_NLL_WEIGHT,
            "objective_accuracy_normalized_excess_aurc_weight": (
                OBJECTIVE_RANK_WEIGHT
            ),
            "raw_first_tie_rule": {
                "tolerance": ACTION_TIE_TOLERANCE,
                "priority": list(ACTIONS),
            },
            "aurc_tie_rule": "stable_original_example_order",
            "degenerate_error_detection_auroc": 0.5,
            "coverage_targets": list(COVERAGES),
            "missing_feature_treatments": TREATMENT_DESCRIPTIONS,
        },
        "key_metrics": {
            "complete_cell_count": 652,
            "common_grid_cell_count": 630,
            "crossfit_feasible_cell_count": 562,
            "crossfit_infeasible_cell_count": 90,
            "complete_case_common_grid_cell_count": 540,
            "matched_diagnostic_rows": len(diagnostic_frame),
            "matched_feasible_diagnostic_rows": int(
                (diagnostic_frame["status"].astype(str) == "ok").sum()
            ),
            "policy_metric_rows": len(metrics_long),
            "policy_frequency_rows": len(frequencies),
            "direct_crossfitted_selector_raw_count_on_630": direct_raw_count,
            "reported_direct_selector_raw_count_on_630": 630,
            "reported_all_raw_result_matches": direct_raw_count == 630,
            "frequency_reconciliation_passed": frequency_reconciliation,
            "full_refit_parity_max_absolute_difference": parity_max,
            "full_refit_parity_failure_count": parity_failures,
            "outer_robustness_estimable": outer_status[
                "outer_robustness_claim_allowed"
            ],
            "base_models_fitted": 0,
        },
        "diagnostic_sample_count_validation": diagnostic_validation,
        "diagnostic_validity_summary": diagnostic_summary,
        "selection_audit": selection_audit,
        "policy_metric_cell_counts": {
            "|".join(map(str, key)): int(value)
            for key, value in metric_group_counts.items()
        },
        "prespecified_metrics": list(PRESPECIFIED_METRICS),
        "metric_directions": LOWER_IS_BETTER,
        "outer_evidence_status": outer_status,
        "schema_discovery": {
            **input_schema,
            "probability_artifacts": probability_schema,
            "existing_policy": existing_policy_schema,
            "computed_action_columns": action_frame.columns.astype(str).tolist(),
            "matched_diagnostic_columns": diagnostic_frame.columns.astype(
                str
            ).tolist(),
            "policy_metric_columns": metrics_long.columns.astype(str).tolist(),
            "computed_metric_families": discover_metric_families(
                [
                    *action_frame.columns.astype(str).tolist(),
                    *diagnostic_frame.columns.astype(str).tolist(),
                    *metrics_long["metric_name"].astype(str).unique().tolist(),
                ]
            ),
        },
        "runtime": {
            "python": sys.version,
            "python_executable": sys.executable,
            "versions": {
                "numpy": package_version("numpy"),
                "pandas": package_version("pandas"),
                "scikit-learn": package_version("scikit-learn"),
            },
            "api_signatures_inspected": api_signatures,
        },
        "no_downloads_performed": True,
        "research_seed": research_seed,
        "validation_errors": processing_errors,
        "success_criteria": {
            "identical_calibrator_fitting_counts": diagnostic_validation[
                "fit_counts_identical_within_every_pair"
            ],
            "identical_diagnostic_evaluation_counts": diagnostic_validation[
                "evaluation_counts_identical_within_every_pair"
            ],
            "twenty_fixed_paired_resamples": (
                len(diagnostic_validation["resample_values"]) == RESAMPLE_COUNT
            ),
            "all_policy_frequencies_reconcile": frequency_reconciliation,
            "explicit_630_case_check_present": True,
            "all_prespecified_metrics_present": set(PRESPECIFIED_METRICS)
            == set(metrics_long["metric_name"].astype(str).unique()),
            "three_missing_feature_treatments_present": set(TREATMENTS)
            == set(
                frequencies["missing_feature_treatment"].astype(str).unique()
            ),
            "shared_test_repetitions_not_called_independent": not outer_status[
                "shared_test_repetitions_used_as_independent"
            ],
            "no_base_classifier_fitted": True,
        },
    }
    atomic_write_json(task_dir / "results.json", results)
    safe_print(
        "[done] wrote remediation outputs; "
        f"matched rows={len(diagnostic_frame)}, policy rows={len(metrics_long)}, "
        f"direct-selector raw={direct_raw_count}/630, "
        f"outer robustness={outer_status['status']}"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        try:
            failure_path = Path(__file__).resolve().parent / "results.json"
            atomic_write_json(
                failure_path,
                {
                    "task": "Validate diagnostics and selector baselines",
                    "status": "failed",
                    "generated_at": utc_now(),
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                },
            )
        except Exception:
            pass
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        raise SystemExit(1)