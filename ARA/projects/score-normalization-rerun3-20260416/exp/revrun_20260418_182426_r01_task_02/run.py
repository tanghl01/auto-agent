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

import inspect
import importlib.metadata as md
import json
import math
import os
import sys
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global PRINT_ENABLED
    if not PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def to_builtin(value: Any) -> Any:
    try:
        import numpy as np
    except Exception:
        np = None
    if isinstance(value, dict):
        return {str(k): to_builtin(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_builtin(v) for v in value]
    if isinstance(value, Path):
        return str(value)
    if np is not None and isinstance(value, np.ndarray):
        return [to_builtin(v) for v in value.tolist()]
    if np is not None and isinstance(value, np.integer):
        return int(value)
    if np is not None and isinstance(value, np.floating):
        value = float(value)
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    return value


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(to_builtin(payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def ensure_runtime_dependencies() -> Dict[str, Any]:
    required = ["numpy", "pandas", "scikit-learn"]
    versions: Dict[str, Optional[str]] = {}
    missing: List[str] = []
    for pkg in required:
        try:
            versions[pkg] = md.version(pkg)
        except md.PackageNotFoundError:
            versions[pkg] = None
            missing.append(pkg)
    if missing:
        raise RuntimeError(
            "Missing required packages in runtime interpreter: "
            + ", ".join(missing)
            + ". Expected common stack including numpy, pandas, scikit-learn."
        )
    return versions


RUNTIME_VERSIONS = ensure_runtime_dependencies()

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss


def discover_metric_columns(columns: Iterable[str], prefixes: Sequence[str]) -> Dict[str, List[str]]:
    cols = [str(col) for col in columns]
    return {prefix: sorted([col for col in cols if col.startswith(prefix)]) for prefix in prefixes}


def choose_existing_path(candidates: Sequence[Path]) -> Optional[Path]:
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def find_artifact_schema(task_dir: Path, project_root: Path) -> Path:
    candidates = [
        task_dir / "artifact_schema_summary.csv",
        task_dir.parent / "rev01_task_02" / "artifact_schema_summary.csv",
        task_dir.parent / "revrun_20260418_182426_r01_task_01" / "artifact_schema_summary.csv",
        task_dir.parent / "rev01_task_01" / "artifact_schema_summary.csv",
        task_dir.parent / "task_04" / "artifact_schema_summary.csv",
    ]
    chosen = choose_existing_path(candidates)
    if chosen is None:
        raise FileNotFoundError("Could not locate artifact_schema_summary.csv in the current revision tree.")
    return chosen


def softmax(logits: np.ndarray) -> np.ndarray:
    logits = np.asarray(logits, dtype=np.float64)
    shifted = logits - np.max(logits, axis=1, keepdims=True)
    exps = np.exp(shifted)
    denom = np.sum(exps, axis=1, keepdims=True)
    denom = np.where(denom <= 0.0, 1.0, denom)
    return exps / denom


def top2_margin(probs: np.ndarray) -> np.ndarray:
    if probs.shape[1] <= 1:
        return probs[:, 0].copy()
    part = np.partition(probs, -2, axis=1)
    return part[:, -1] - part[:, -2]


def ensure_probabilities(matrix: np.ndarray) -> np.ndarray:
    probs = np.asarray(matrix, dtype=np.float64)
    probs = np.clip(probs, 1e-12, None)
    row_sums = probs.sum(axis=1, keepdims=True)
    row_sums = np.where(row_sums <= 0.0, 1.0, row_sums)
    probs = probs / row_sums
    return probs


@dataclass
class ScoreBundle:
    probabilities: np.ndarray
    logits: np.ndarray
    labels: np.ndarray
    predicted_labels: np.ndarray
    indices: np.ndarray
    schema_keys: List[str]
    probability_key: str
    logit_key: str
    label_key: str
    predicted_label_key: str
    index_key: str


def load_bundle(
    path: Path,
    probability_key: Optional[str] = None,
    logit_key: Optional[str] = None,
    label_key: Optional[str] = None,
    predicted_label_key: Optional[str] = None,
    index_key: Optional[str] = None,
) -> ScoreBundle:
    with np.load(path, allow_pickle=True) as loaded:
        arrays = {key: loaded[key] for key in loaded.files}
    keys = list(arrays.keys())

    if probability_key and probability_key in arrays:
        probs = np.asarray(arrays[probability_key], dtype=np.float64)
        used_probability_key = probability_key
    elif "probabilities" in arrays:
        probs = np.asarray(arrays["probabilities"], dtype=np.float64)
        used_probability_key = "probabilities"
    else:
        probs = None
        used_probability_key = ""

    if logit_key and logit_key in arrays:
        logits = np.asarray(arrays[logit_key], dtype=np.float64)
        used_logit_key = logit_key
    elif "logits" in arrays:
        logits = np.asarray(arrays["logits"], dtype=np.float64)
        used_logit_key = "logits"
    elif probs is not None:
        logits = np.log(np.clip(probs, 1e-12, 1.0))
        used_logit_key = "derived_log_probs"
    else:
        two_d = [(name, np.asarray(value)) for name, value in arrays.items() if np.asarray(value).ndim == 2]
        if not two_d:
            raise ValueError(f"No usable 2D score matrix found in {path}")
        used_logit_key, logits = two_d[0][0], np.asarray(two_d[0][1], dtype=np.float64)

    if probs is None:
        probs = softmax(logits)
        used_probability_key = "derived_from_logits"
    probs = ensure_probabilities(probs)

    if label_key and label_key in arrays:
        labels = np.asarray(arrays[label_key], dtype=int)
        used_label_key = label_key
    else:
        for key in ("labels", "y", "targets", "target", "true_labels"):
            if key in arrays:
                labels = np.asarray(arrays[key], dtype=int)
                used_label_key = key
                break
        else:
            raise ValueError(f"No label key found in {path}; keys={keys}")

    if predicted_label_key and predicted_label_key in arrays:
        predicted_labels = np.asarray(arrays[predicted_label_key], dtype=int)
        used_predicted_key = predicted_label_key
    else:
        for key in ("predicted_labels", "predictions", "preds"):
            if key in arrays:
                predicted_labels = np.asarray(arrays[key], dtype=int)
                used_predicted_key = key
                break
        else:
            predicted_labels = np.argmax(probs, axis=1).astype(int)
            used_predicted_key = "derived_argmax"

    if index_key and index_key in arrays:
        indices = np.asarray(arrays[index_key])
        used_index_key = index_key
    else:
        for key in ("indices", "index", "row_indices"):
            if key in arrays:
                indices = np.asarray(arrays[key])
                used_index_key = key
                break
        else:
            indices = np.arange(len(labels), dtype=int)
            used_index_key = "derived_range"

    if probs.ndim != 2 or logits.ndim != 2:
        raise ValueError(f"Scores must be 2D for {path}")
    if len(labels) != probs.shape[0]:
        raise ValueError(f"Label length mismatch for {path}: {len(labels)} != {probs.shape[0]}")
    if len(predicted_labels) != probs.shape[0]:
        predicted_labels = np.argmax(probs, axis=1).astype(int)
        used_predicted_key = "derived_argmax"

    return ScoreBundle(
        probabilities=probs,
        logits=logits,
        labels=labels,
        predicted_labels=predicted_labels,
        indices=indices,
        schema_keys=keys,
        probability_key=used_probability_key,
        logit_key=used_logit_key,
        label_key=used_label_key,
        predicted_label_key=used_predicted_key,
        index_key=used_index_key,
    )


class TemperatureScalingCalibrator:
    def __init__(self) -> None:
        self.temperature = 1.0
        self.grid_size = 0

    def fit(self, logits: np.ndarray, labels: np.ndarray) -> "TemperatureScalingCalibrator":
        search_grid = np.unique(
            np.concatenate(
                [
                    np.linspace(0.05, 0.5, 19),
                    np.linspace(0.6, 3.0, 25),
                    np.linspace(3.5, 10.0, 14),
                ]
            )
        )
        best_t = 1.0
        best_loss = float("inf")
        label_space = np.arange(logits.shape[1])
        self.grid_size = int(len(search_grid))
        for t in search_grid:
            probs = softmax(logits / float(t))
            try:
                value = float(log_loss(labels, probs, labels=label_space))
            except Exception:
                continue
            if np.isfinite(value) and value < best_loss:
                best_loss = value
                best_t = float(t)
        self.temperature = best_t
        return self

    def predict_proba(self, logits: np.ndarray) -> np.ndarray:
        return softmax(np.asarray(logits, dtype=np.float64) / max(self.temperature, 1e-6))


class VectorScalingCalibrator:
    def __init__(self, random_state: int = 42) -> None:
        self.random_state = random_state
        self.feature_source = "logits"
        self.model: Optional[LogisticRegression] = None
        self.metadata: Dict[str, Any] = {}

    def fit(self, probabilities: np.ndarray, logits: np.ndarray, labels: np.ndarray) -> "VectorScalingCalibrator":
        features = np.asarray(logits, dtype=np.float64)
        if not np.all(np.isfinite(features)):
            features = np.log(np.clip(probabilities, 1e-12, 1.0))
            self.feature_source = "log_probs"
        else:
            self.feature_source = "logits"
        signature = inspect.signature(LogisticRegression.__init__)
        kwargs: Dict[str, Any] = {
            "solver": "lbfgs",
            "max_iter": 2000,
            "random_state": self.random_state,
        }
        if "multi_class" in signature.parameters:
            kwargs["multi_class"] = "multinomial"
        model = LogisticRegression(**kwargs)
        model.fit(features, labels)
        self.model = model
        self.metadata = {
            "solver": kwargs["solver"],
            "max_iter": kwargs["max_iter"],
            "multi_class": kwargs.get("multi_class", "default"),
            "feature_source": self.feature_source,
        }
        return self

    def predict_proba(self, probabilities: np.ndarray, logits: np.ndarray) -> np.ndarray:
        if self.model is None:
            raise RuntimeError("VectorScalingCalibrator is not fitted")
        if self.feature_source == "logits" and np.all(np.isfinite(logits)):
            features = np.asarray(logits, dtype=np.float64)
        else:
            features = np.log(np.clip(probabilities, 1e-12, 1.0))
        calibrated = self.model.predict_proba(features)
        return ensure_probabilities(calibrated)


class ClasswisePercentileNormalizer:
    def __init__(self, min_count_per_class: int = 10) -> None:
        self.min_count_per_class = int(min_count_per_class)
        self.class_values: Dict[int, np.ndarray] = {}
        self.global_values = np.empty(0, dtype=np.float64)
        self.valid_class_count = 0
        self.fallback_used = False

    def fit(self, probabilities: np.ndarray) -> "ClasswisePercentileNormalizer":
        probs = np.asarray(probabilities, dtype=np.float64)
        pred = np.argmax(probs, axis=1)
        conf = np.max(probs, axis=1)
        self.global_values = np.sort(conf)
        for cls in np.unique(pred):
            cls = int(cls)
            mask = pred == cls
            if int(mask.sum()) >= self.min_count_per_class:
                self.class_values[cls] = np.sort(conf[mask])
        self.valid_class_count = len(self.class_values)
        self.fallback_used = self.valid_class_count == 0
        return self

    @staticmethod
    def percentile(sorted_values: np.ndarray, value: float) -> float:
        if len(sorted_values) == 0:
            return 0.0
        rank = int(np.searchsorted(sorted_values, value, side="right"))
        return float(rank) / float(len(sorted_values))

    def score(self, probabilities: np.ndarray) -> np.ndarray:
        probs = np.asarray(probabilities, dtype=np.float64)
        pred = np.argmax(probs, axis=1).astype(int)
        conf = np.max(probs, axis=1)
        score = np.zeros(len(conf), dtype=np.float64)
        for i, cls in enumerate(pred):
            values = self.class_values.get(int(cls), self.global_values)
            score[i] = self.percentile(values, float(conf[i]))
        return score


class ClasswiseZScoreNormalizer:
    def __init__(self, min_count_per_class: int = 10) -> None:
        self.min_count_per_class = int(min_count_per_class)
        self.class_mean: Dict[int, float] = {}
        self.class_std: Dict[int, float] = {}
        self.global_mean = 0.0
        self.global_std = 1.0
        self.valid_class_count = 0
        self.fallback_used = False

    def fit(self, probabilities: np.ndarray) -> "ClasswiseZScoreNormalizer":
        probs = np.asarray(probabilities, dtype=np.float64)
        pred = np.argmax(probs, axis=1)
        conf = np.max(probs, axis=1)
        self.global_mean = float(np.mean(conf))
        self.global_std = max(float(np.std(conf)), 1e-6)
        for cls in np.unique(pred):
            cls = int(cls)
            mask = pred == cls
            if int(mask.sum()) >= self.min_count_per_class:
                values = conf[mask]
                self.class_mean[cls] = float(np.mean(values))
                self.class_std[cls] = max(float(np.std(values)), 1e-6)
        self.valid_class_count = len(self.class_mean)
        self.fallback_used = self.valid_class_count == 0
        return self

    def score(self, probabilities: np.ndarray) -> np.ndarray:
        probs = np.asarray(probabilities, dtype=np.float64)
        pred = np.argmax(probs, axis=1).astype(int)
        conf = np.max(probs, axis=1)
        score = np.zeros(len(conf), dtype=np.float64)
        for i, cls in enumerate(pred):
            if int(cls) in self.class_mean:
                score[i] = (conf[i] - self.class_mean[int(cls)]) / self.class_std[int(cls)]
            else:
                score[i] = (conf[i] - self.global_mean) / self.global_std
        return score


def choose_threshold_for_coverage(scores: np.ndarray, target_coverage: float) -> float:
    scores = np.asarray(scores, dtype=np.float64)
    n = len(scores)
    retain = min(max(int(math.ceil(float(target_coverage) * n)), 1), n)
    sorted_scores = np.sort(scores)
    return float(sorted_scores[-retain])


def evaluate_threshold(scores: np.ndarray, predictions: np.ndarray, labels: np.ndarray, threshold: float) -> Dict[str, Any]:
    keep = np.asarray(scores, dtype=np.float64) >= float(threshold)
    retained = int(np.sum(keep))
    total = int(len(scores))
    coverage = float(retained / total) if total else 0.0
    if retained == 0:
        return {
            "coverage": coverage,
            "selective_risk": None,
            "retained_count": retained,
            "error_count": 0,
            "accuracy": None,
            "class_retention_min": None,
            "class_retention_max": None,
            "class_retention_disparity": None,
        }
    kept_pred = np.asarray(predictions)[keep]
    kept_labels = np.asarray(labels)[keep]
    errors = int(np.sum(kept_pred != kept_labels))
    risk = float(errors / retained)
    unique_classes = np.unique(labels)
    retention_rates: List[float] = []
    for cls in unique_classes:
        cls_mask = np.asarray(labels) == int(cls)
        denom = int(np.sum(cls_mask))
        if denom <= 0:
            continue
        retention_rates.append(float(np.sum(keep & cls_mask) / denom))
    return {
        "coverage": coverage,
        "selective_risk": risk,
        "retained_count": retained,
        "error_count": errors,
        "accuracy": float(1.0 - risk),
        "class_retention_min": float(min(retention_rates)) if retention_rates else None,
        "class_retention_max": float(max(retention_rates)) if retention_rates else None,
        "class_retention_disparity": float(max(retention_rates) - min(retention_rates)) if retention_rates else None,
    }


def compute_method_scores(
    method: str,
    validation_bundle: ScoreBundle,
    test_bundle: ScoreBundle,
    min_count_per_class: int,
) -> Tuple[np.ndarray, np.ndarray, Dict[str, Any]]:
    vp = validation_bundle.probabilities
    tp = test_bundle.probabilities
    vl = validation_bundle.logits
    tl = test_bundle.logits
    meta: Dict[str, Any] = {
        "method": method,
        "feature_source": "probabilities",
        "fallback_used": False,
        "valid_class_count": int(len(np.unique(np.argmax(vp, axis=1)))),
        "calibrator_status": "ok",
        "temperature": None,
    }

    if method == "raw_max_probability":
        return np.max(vp, axis=1), np.max(tp, axis=1), meta

    if method == "raw_margin":
        return top2_margin(vp), top2_margin(tp), meta

    if method == "temperature_scaling":
        calibrator = TemperatureScalingCalibrator().fit(vl, validation_bundle.labels)
        calibrated_val = calibrator.predict_proba(vl)
        calibrated_test = calibrator.predict_proba(tl)
        meta["feature_source"] = "logits"
        meta["temperature"] = float(calibrator.temperature)
        return np.max(calibrated_val, axis=1), np.max(calibrated_test, axis=1), meta

    if method == "vector_scaling":
        calibrator = VectorScalingCalibrator(random_state=42).fit(vp, vl, validation_bundle.labels)
        calibrated_val = calibrator.predict_proba(vp, vl)
        calibrated_test = calibrator.predict_proba(tp, tl)
        meta["feature_source"] = calibrator.feature_source
        meta["temperature"] = 1.0
        meta["calibrator_metadata"] = calibrator.metadata
        return np.max(calibrated_val, axis=1), np.max(calibrated_test, axis=1), meta

    if method == "classwise_quantile":
        calibrator = ClasswisePercentileNormalizer(min_count_per_class=min_count_per_class).fit(vp)
        meta["fallback_used"] = bool(calibrator.fallback_used)
        meta["valid_class_count"] = int(calibrator.valid_class_count)
        return calibrator.score(vp), calibrator.score(tp), meta

    if method == "classwise_zscore":
        calibrator = ClasswiseZScoreNormalizer(min_count_per_class=min_count_per_class).fit(vp)
        meta["fallback_used"] = bool(calibrator.fallback_used)
        meta["valid_class_count"] = int(calibrator.valid_class_count)
        return calibrator.score(vp), calibrator.score(tp), meta

    raise ValueError(f"Unsupported method: {method}")


def summarize_method_rows(df: pd.DataFrame, group_name: str) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(
            columns=[
                "scope",
                "method",
                "rows",
                "pairs",
                "datasets",
                "models",
                "mean_absolute_coverage_error",
                "median_absolute_coverage_error",
                "mean_test_selective_risk",
                "median_test_selective_risk",
                "mean_calibration_selective_risk",
                "mean_realized_test_coverage",
            ]
        )

    rows: List[Dict[str, Any]] = []
    for method, group in df.groupby("method", sort=True):
        row = {
            "scope": group_name,
            "method": method,
            "rows": int(len(group)),
            "pairs": int(group[["dataset_slug", "model_name"]].drop_duplicates().shape[0]),
            "datasets": int(group["dataset_slug"].nunique()),
            "models": int(group["model_name"].nunique()),
            "mean_absolute_coverage_error": float(group["absolute_coverage_error"].mean()),
            "median_absolute_coverage_error": float(group["absolute_coverage_error"].median()),
            "mean_test_selective_risk": float(group["test_selective_risk"].dropna().mean()) if group["test_selective_risk"].notna().any() else None,
            "median_test_selective_risk": float(group["test_selective_risk"].dropna().median()) if group["test_selective_risk"].notna().any() else None,
            "mean_calibration_selective_risk": float(group["calibration_selective_risk"].dropna().mean()) if group["calibration_selective_risk"].notna().any() else None,
            "mean_realized_test_coverage": float(group["achieved_test_coverage"].mean()),
        }
        rows.append(row)
    return pd.DataFrame(rows)


def build_paired_comparison(df: pd.DataFrame, baseline_method: str = "vector_scaling") -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame()
    keys = ["dataset_slug", "model_name", "model_family", "target_coverage"]
    base = df[df["method"] == baseline_method].copy()
    if base.empty:
        return pd.DataFrame()
    base = base.rename(
        columns={
            "absolute_coverage_error": "baseline_absolute_coverage_error",
            "test_selective_risk": "baseline_test_selective_risk",
            "achieved_test_coverage": "baseline_achieved_test_coverage",
            "calibration_selected_threshold": "baseline_threshold",
            "test_retained_count": "baseline_test_retained_count",
        }
    )
    keep_cols = keys + [
        "method",
        "absolute_coverage_error",
        "test_selective_risk",
        "achieved_test_coverage",
        "calibration_selected_threshold",
        "test_retained_count",
    ]
    merged = df[keep_cols].merge(
        base[keys + [c for c in base.columns if c.startswith("baseline_")]],
        on=keys,
        how="left",
        suffixes=("", "_baseline_unused"),
    )
    merged = merged[merged["method"] != baseline_method].copy()
    if merged.empty:
        return merged
    merged["delta_absolute_coverage_error_vs_vector_scaling"] = merged["absolute_coverage_error"] - merged["baseline_absolute_coverage_error"]
    merged["delta_test_selective_risk_vs_vector_scaling"] = merged["test_selective_risk"] - merged["baseline_test_selective_risk"]
    merged["delta_achieved_test_coverage_vs_vector_scaling"] = merged["achieved_test_coverage"] - merged["baseline_achieved_test_coverage"]
    merged["delta_retained_count_vs_vector_scaling"] = merged["test_retained_count"] - merged["baseline_test_retained_count"]
    return merged


def build_pair_level_summary(df: pd.DataFrame, exclude_neural: bool) -> pd.DataFrame:
    working = df.copy()
    if exclude_neural:
        working = working[working["model_family"] != "neural"].copy()
    if working.empty:
        return pd.DataFrame()
    summary = (
        working.groupby(["method", "target_coverage"], dropna=False)
        .agg(
            rows=("method", "size"),
            pairs=("dataset_slug", "nunique"),
            mean_absolute_coverage_error=("absolute_coverage_error", "mean"),
            mean_test_selective_risk=("test_selective_risk", "mean"),
            median_test_selective_risk=("test_selective_risk", "median"),
            mean_achieved_test_coverage=("achieved_test_coverage", "mean"),
            mean_coverage_error=("coverage_error", "mean"),
        )
        .reset_index()
    )
    summary.insert(0, "scope", "non_neural_only" if exclude_neural else "all_models")
    return summary


def main() -> None:
    task_dir = Path(__file__).resolve().parent
    project_root = Path(__file__).resolve().parents[2]
    safe_print(f"[info] task_dir={task_dir}")
    safe_print(f"[info] project_root={project_root}")

    schema_path = find_artifact_schema(task_dir, project_root)
    safe_print(f"[info] schema={schema_path}")
    schema_df = pd.read_csv(schema_path)
    schema_df.to_csv(task_dir / "artifact_schema_summary.csv", index=False)
    safe_print(f"[info] discovered {len(schema_df)} artifact rows")

    target_coverages = [0.6, 0.7, 0.8, 0.9]
    methods = [
        "raw_max_probability",
        "raw_margin",
        "temperature_scaling",
        "classwise_zscore",
        "classwise_quantile",
        "vector_scaling",
    ]
    min_count_per_class = 10
    sensitivity_exclude_neural = True

    transfer_rows: List[Dict[str, Any]] = []
    failure_rows: List[Dict[str, Any]] = []
    baseline_rows: List[Dict[str, Any]] = []

    for row_idx, schema_row in schema_df.iterrows():
        dataset_slug = str(schema_row.get("dataset_slug", ""))
        model_name = str(schema_row.get("model_name", ""))
        model_family = str(schema_row.get("model_family", ""))
        safe_print(f"[pair {row_idx + 1}/{len(schema_df)}] {dataset_slug} :: {model_name}")
        try:
            validation_path = Path(str(schema_row["validation_path"]))
            test_path = Path(str(schema_row["test_path"]))
            validation_bundle = load_bundle(
                validation_path,
                probability_key=str(schema_row.get("validation_probability_key") or "") or None,
                logit_key=str(schema_row.get("validation_logit_key") or "") or None,
                label_key=str(schema_row.get("validation_label_key") or "") or None,
                predicted_label_key=str(schema_row.get("validation_predicted_label_key") or "") or None,
                index_key=str(schema_row.get("validation_index_key") or "") or None,
            )
            test_bundle = load_bundle(
                test_path,
                probability_key=str(schema_row.get("test_probability_key") or "") or None,
                logit_key=str(schema_row.get("test_logit_key") or "") or None,
                label_key=str(schema_row.get("test_label_key") or "") or None,
                predicted_label_key=str(schema_row.get("test_predicted_label_key") or "") or None,
                index_key=str(schema_row.get("test_index_key") or "") or None,
            )
            pair_base = {
                "dataset_slug": dataset_slug,
                "model_name": model_name,
                "model_family": model_family,
                "validation_path": str(validation_path),
                "test_path": str(test_path),
                "n_validation": int(len(validation_bundle.labels)),
                "n_test": int(len(test_bundle.labels)),
                "n_classes": int(validation_bundle.probabilities.shape[1]),
                "contaminated_calibration_split": bool(model_family == "neural"),
                "schema_probability_key_validation": validation_bundle.probability_key,
                "schema_logit_key_validation": validation_bundle.logit_key,
                "schema_probability_key_test": test_bundle.probability_key,
                "schema_logit_key_test": test_bundle.logit_key,
            }

            for method in methods:
                val_scores, test_scores, method_meta = compute_method_scores(
                    method=method,
                    validation_bundle=validation_bundle,
                    test_bundle=test_bundle,
                    min_count_per_class=min_count_per_class,
                )
                if method == "vector_scaling":
                    baseline_rows.append(
                        {
                            **pair_base,
                            "method": method,
                            "feature_source": method_meta.get("feature_source"),
                            "calibrator_status": method_meta.get("calibrator_status"),
                            "fallback_used": method_meta.get("fallback_used"),
                            "valid_class_count": method_meta.get("valid_class_count"),
                            "calibrator_metadata_json": json.dumps(to_builtin(method_meta.get("calibrator_metadata", {})), sort_keys=True),
                        }
                    )
                for target_coverage in target_coverages:
                    threshold = choose_threshold_for_coverage(val_scores, target_coverage)
                    calibration_eval = evaluate_threshold(
                        val_scores,
                        validation_bundle.predicted_labels,
                        validation_bundle.labels,
                        threshold,
                    )
                    test_eval = evaluate_threshold(
                        test_scores,
                        test_bundle.predicted_labels,
                        test_bundle.labels,
                        threshold,
                    )
                    transfer_rows.append(
                        {
                            **pair_base,
                            "method": method,
                            "split_mode": "original",
                            "target_coverage": float(target_coverage),
                            "calibration_selected_threshold": float(threshold),
                            "calibration_achieved_coverage": calibration_eval["coverage"],
                            "calibration_selective_risk": calibration_eval["selective_risk"],
                            "calibration_retained_count": calibration_eval["retained_count"],
                            "calibration_error_count": calibration_eval["error_count"],
                            "achieved_test_coverage": test_eval["coverage"],
                            "coverage_error": None if test_eval["coverage"] is None else float(test_eval["coverage"] - float(target_coverage)),
                            "absolute_coverage_error": None if test_eval["coverage"] is None else float(abs(test_eval["coverage"] - float(target_coverage))),
                            "test_selective_risk": test_eval["selective_risk"],
                            "test_retained_accuracy": test_eval["accuracy"],
                            "test_retained_count": test_eval["retained_count"],
                            "test_error_count": test_eval["error_count"],
                            "test_class_retention_min": test_eval["class_retention_min"],
                            "test_class_retention_max": test_eval["class_retention_max"],
                            "test_class_retention_disparity": test_eval["class_retention_disparity"],
                            "threshold_source": "calibration_split_only",
                            "fallback_used": bool(method_meta.get("fallback_used", False)),
                            "valid_class_count": int(method_meta.get("valid_class_count", 0)),
                            "temperature": method_meta.get("temperature"),
                            "feature_source": method_meta.get("feature_source"),
                            "strong_baseline": bool(method == "vector_scaling"),
                        }
                    )
        except Exception as exc:
            failure_rows.append(
                {
                    "dataset_slug": dataset_slug,
                    "model_name": model_name,
                    "model_family": model_family,
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                }
            )
            safe_print(f"[warn] failed {dataset_slug} :: {model_name}: {type(exc).__name__}: {exc}")

    transfer_df = pd.DataFrame(transfer_rows)
    failures_df = pd.DataFrame(failure_rows)
    baseline_df = pd.DataFrame(baseline_rows)

    method_summary_all = summarize_method_rows(transfer_df, "all_models")
    method_summary_non_neural = summarize_method_rows(transfer_df[transfer_df["model_family"] != "neural"].copy(), "non_neural_only")
    method_summary_df = pd.concat([method_summary_all, method_summary_non_neural], ignore_index=True)

    paired_df = build_paired_comparison(transfer_df, baseline_method="vector_scaling")
    paired_summary_df = pd.DataFrame()
    if not paired_df.empty:
        paired_summary_df = (
            paired_df.groupby(["method", "target_coverage"], dropna=False)
            .agg(
                rows=("method", "size"),
                mean_delta_absolute_coverage_error=("delta_absolute_coverage_error_vs_vector_scaling", "mean"),
                median_delta_absolute_coverage_error=("delta_absolute_coverage_error_vs_vector_scaling", "median"),
                mean_delta_test_selective_risk=("delta_test_selective_risk_vs_vector_scaling", "mean"),
                median_delta_test_selective_risk=("delta_test_selective_risk_vs_vector_scaling", "median"),
            )
            .reset_index()
        )

    sensitivity_df = build_pair_level_summary(transfer_df, exclude_neural=sensitivity_exclude_neural)

    transfer_df.to_csv(task_dir / "threshold_transfer_table.csv", index=False)
    baseline_df.to_csv(task_dir / "strong_baseline_results.csv", index=False)
    method_summary_df.to_csv(task_dir / "method_summary.csv", index=False)
    paired_df.to_csv(task_dir / "paired_comparison_table.csv", index=False)
    paired_summary_df.to_csv(task_dir / "paired_comparison_summary.csv", index=False)
    sensitivity_df.to_csv(task_dir / "sensitivity_non_neural_summary.csv", index=False)
    failures_df.to_csv(task_dir / "calibration_failures.csv", index=False)

    all_metric_columns = discover_metric_columns(
        transfer_df.columns if not transfer_df.empty else [],
        prefixes=["risk_at_cov_", "coverage_", "threshold_", "delta_"],
    )
    discovered_outputs = {
        "threshold_transfer_table_csv": "threshold_transfer_table.csv",
        "strong_baseline_results_csv": "strong_baseline_results.csv",
        "method_summary_csv": "method_summary.csv",
        "paired_comparison_table_csv": "paired_comparison_table.csv",
        "paired_comparison_summary_csv": "paired_comparison_summary.csv",
        "sensitivity_non_neural_summary_csv": "sensitivity_non_neural_summary.csv",
        "calibration_failures_csv": "calibration_failures.csv",
        "artifact_schema_summary_csv": "artifact_schema_summary.csv",
    }
    results = {
        "generated_at": now_utc(),
        "status": "ok" if failures_df.empty or not transfer_df.empty else "partial",
        "task": "compact_strong_baseline_and_threshold_transfer_evaluation",
        "task_dir": str(task_dir),
        "project_root": str(project_root),
        "script_path": str(Path(__file__).resolve()),
        "runtime": {
            "python": sys.version,
            "package_versions": RUNTIME_VERSIONS,
            "logistic_regression_signature": str(inspect.signature(LogisticRegression.__init__)),
        },
        "config": {
            "target_coverages": target_coverages,
            "methods": methods,
            "strong_baseline_method": "vector_scaling",
            "vector_scaling_fallback": "multinomial_logistic_calibration_via_sklearn",
            "min_count_per_class": min_count_per_class,
            "threshold_protocol": "fit_threshold_on_calibration_scores_only_then_transfer_to_test",
            "exclude_neural_sensitivity_enabled": sensitivity_exclude_neural,
            "neural_pairs_marked_contaminated": True,
        },
        "counts": {
            "artifact_pairs_discovered": int(len(schema_df)),
            "artifact_pairs_succeeded": int(transfer_df[["dataset_slug", "model_name"]].drop_duplicates().shape[0]) if not transfer_df.empty else 0,
            "artifact_pairs_failed": int(len(failures_df)),
            "threshold_transfer_rows": int(len(transfer_df)),
            "strong_baseline_rows": int(len(baseline_df)),
        },
        "schemas": {
            "artifact_schema_columns": list(schema_df.columns),
            "threshold_transfer_columns": list(transfer_df.columns),
            "method_summary_columns": list(method_summary_df.columns),
            "paired_comparison_columns": list(paired_df.columns),
            "discovered_metric_columns": all_metric_columns,
        },
        "outputs": discovered_outputs,
        "previews": {
            "threshold_transfer": transfer_df.head(5).to_dict(orient="records") if not transfer_df.empty else [],
            "method_summary": method_summary_df.head(10).to_dict(orient="records") if not method_summary_df.empty else [],
            "paired_comparison_summary": paired_summary_df.head(10).to_dict(orient="records") if not paired_summary_df.empty else [],
            "failures": failures_df.head(10).to_dict(orient="records") if not failures_df.empty else [],
        },
    }
    write_json(task_dir / "results.json", results)
    safe_print(f"[done] wrote {task_dir / 'results.json'}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "generated_at": now_utc(),
            "status": "error",
            "task": "compact_strong_baseline_and_threshold_transfer_evaluation",
            "script_path": str(Path(__file__).resolve()),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        safe_print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)