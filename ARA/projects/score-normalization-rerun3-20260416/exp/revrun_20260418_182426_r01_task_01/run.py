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

import csv
import inspect
import json
import math
import os
import sys
import traceback
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np


_PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def to_builtin(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): to_builtin(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_builtin(v) for v in value]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, np.ndarray):
        return [to_builtin(v) for v in value.tolist()]
    if isinstance(value, (np.floating, float)):
        value = float(value)
        if not math.isfinite(value):
            return None
        return value
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    return value


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(to_builtin(payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(to_builtin(row), sort_keys=True) + "\n")


def write_csv(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    rows = list(rows)
    columns: List[str] = []
    for row in rows:
        for key in row.keys():
            if key not in columns:
                columns.append(str(key))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: to_builtin(v) for k, v in row.items()})


def list_metric_columns(columns: Iterable[str], prefix: str) -> List[str]:
    return sorted([str(col) for col in columns if str(col).startswith(prefix)])


def softmax(logits: np.ndarray) -> np.ndarray:
    logits = np.asarray(logits, dtype=np.float64)
    shifted = logits - np.max(logits, axis=1, keepdims=True)
    exps = np.exp(shifted)
    denom = np.sum(exps, axis=1, keepdims=True)
    denom = np.where(denom <= 0.0, 1.0, denom)
    return exps / denom


def ensure_2d(name: str, array: np.ndarray) -> np.ndarray:
    array = np.asarray(array)
    if array.ndim != 2:
        raise ValueError(f"{name} must be 2D, got shape={array.shape}")
    return array


def infer_score_matrix(artifact: Dict[str, np.ndarray]) -> Tuple[np.ndarray, str]:
    if "probabilities" in artifact:
        probabilities = ensure_2d("probabilities", np.asarray(artifact["probabilities"], dtype=np.float64))
        row_sums = probabilities.sum(axis=1)
        if np.all(np.isfinite(probabilities)) and np.allclose(row_sums, 1.0, atol=1e-4):
            return probabilities, "probabilities"
    if "logits" in artifact:
        logits = ensure_2d("logits", np.asarray(artifact["logits"], dtype=np.float64))
        return softmax(logits), "logits"
    candidates = []
    for key, value in artifact.items():
        arr = np.asarray(value)
        if arr.ndim == 2:
            candidates.append((key, arr))
    if not candidates:
        raise ValueError(f"Unable to infer score matrix from keys={list(artifact)}")
    key, matrix = candidates[0]
    matrix = np.asarray(matrix, dtype=np.float64)
    row_sums = matrix.sum(axis=1)
    if np.all(np.isfinite(matrix)) and np.allclose(row_sums, 1.0, atol=1e-4):
        return matrix, key
    return softmax(matrix), key


def pick_labels(artifact: Dict[str, np.ndarray], probabilities: np.ndarray) -> np.ndarray:
    for key in ("labels", "y", "targets", "target", "true_labels"):
        if key in artifact:
            labels = np.asarray(artifact[key]).reshape(-1)
            if len(labels) == probabilities.shape[0]:
                return labels.astype(int)
    return np.argmax(probabilities, axis=1).astype(int)


def pick_indices(artifact: Dict[str, np.ndarray], n_rows: int) -> np.ndarray:
    for key in ("indices", "index", "row_indices"):
        if key in artifact:
            indices = np.asarray(artifact[key]).reshape(-1)
            if len(indices) == n_rows:
                return indices
    return np.arange(n_rows, dtype=int)


def pick_classes(artifact: Dict[str, np.ndarray], n_classes: int) -> np.ndarray:
    for key in ("classes", "class_names"):
        if key in artifact:
            classes = np.asarray(artifact[key]).reshape(-1)
            if len(classes) == n_classes:
                return classes
    return np.arange(n_classes, dtype=int)


def load_score_bundle(path: Path) -> Dict[str, Any]:
    with np.load(path, allow_pickle=True) as loaded:
        artifact = {key: loaded[key] for key in loaded.files}
    probabilities, source_key = infer_score_matrix(artifact)
    probabilities = np.clip(probabilities, 1e-12, 1.0)
    probabilities = probabilities / probabilities.sum(axis=1, keepdims=True)
    logits = None
    if "logits" in artifact:
        logits = ensure_2d("logits", np.asarray(artifact["logits"], dtype=np.float64))
    else:
        logits = np.log(probabilities)
    labels = pick_labels(artifact, probabilities)
    indices = pick_indices(artifact, probabilities.shape[0])
    classes = pick_classes(artifact, probabilities.shape[1])
    if len(labels) != probabilities.shape[0]:
        raise ValueError(f"Label length mismatch in {path}")
    return {
        "probabilities": probabilities,
        "logits": logits,
        "labels": labels,
        "indices": indices,
        "classes": classes,
        "schema_keys": list(artifact.keys()),
        "source_matrix_key": source_key,
    }


def inspect_npz_schema(path: Path) -> Dict[str, Any]:
    with np.load(path, allow_pickle=True) as loaded:
        keys = list(loaded.files)
        n_rows = None
        n_classes = None
        shapes: Dict[str, List[int]] = {}
        for key in loaded.files:
            arr = np.asarray(loaded[key])
            shapes[key] = list(arr.shape)
            if n_rows is None and arr.ndim >= 1:
                n_rows = int(arr.shape[0])
            if n_classes is None and arr.ndim == 2:
                n_classes = int(arr.shape[1])
    return {
        "path": str(path),
        "keys": keys,
        "n_rows": n_rows,
        "n_classes": n_classes,
        "shapes_json": json.dumps(shapes, sort_keys=True),
    }


def compute_maxprob_scores(probabilities: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    pred = np.argmax(probabilities, axis=1).astype(int)
    score = np.max(probabilities, axis=1)
    return pred, score.astype(np.float64)


def compute_margin_scores(probabilities: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    pred = np.argmax(probabilities, axis=1).astype(int)
    if probabilities.shape[1] <= 1:
        return pred, np.ones(probabilities.shape[0], dtype=np.float64)
    part = np.partition(probabilities, -2, axis=1)
    return pred, (part[:, -1] - part[:, -2]).astype(np.float64)


class TemperatureScalingCalibrator:
    def __init__(self) -> None:
        self.temperature = 1.0

    def fit(self, logits: np.ndarray, labels: np.ndarray) -> "TemperatureScalingCalibrator":
        best_temp = 1.0
        best_loss = float("inf")
        grid = np.concatenate(
            [
                np.linspace(0.05, 0.5, 20),
                np.linspace(0.6, 3.0, 25),
                np.linspace(3.5, 10.0, 14),
            ]
        )
        labels = np.asarray(labels, dtype=int)
        logits = np.asarray(logits, dtype=np.float64)
        label_ok = (labels >= 0) & (labels < logits.shape[1])
        if not np.any(label_ok):
            return self
        labels = labels[label_ok]
        logits = logits[label_ok]
        for temp in grid:
            probs = softmax(logits / float(temp))
            chosen = probs[np.arange(len(labels)), labels]
            loss = -np.mean(np.log(np.clip(chosen, 1e-12, 1.0)))
            if math.isfinite(loss) and loss < best_loss:
                best_loss = float(loss)
                best_temp = float(temp)
        self.temperature = best_temp
        return self

    def transform(self, logits: np.ndarray) -> np.ndarray:
        return softmax(np.asarray(logits, dtype=np.float64) / max(self.temperature, 1e-6))


class VectorScalingCalibrator:
    def __init__(self) -> None:
        self.model = None
        self.feature_source = "logits"

    def fit(self, probabilities: np.ndarray, logits: np.ndarray, labels: np.ndarray) -> "VectorScalingCalibrator":
        try:
            from sklearn.linear_model import LogisticRegression
        except Exception as exc:
            raise RuntimeError(f"scikit-learn unavailable: {exc}") from exc
        features = np.asarray(logits, dtype=np.float64)
        if not np.all(np.isfinite(features)):
            features = np.log(np.clip(probabilities, 1e-12, 1.0))
            self.feature_source = "log_probs"
        kwargs: Dict[str, Any] = {"solver": "lbfgs", "max_iter": 1000, "random_state": 42}
        signature = inspect.signature(LogisticRegression.__init__)
        if "multi_class" in signature.parameters:
            kwargs["multi_class"] = "multinomial"
        model = LogisticRegression(**kwargs)
        model.fit(features, np.asarray(labels, dtype=int))
        self.model = model
        return self

    def transform(self, probabilities: np.ndarray, logits: np.ndarray) -> np.ndarray:
        if self.model is None:
            raise RuntimeError("Vector scaling calibrator is not fitted")
        if self.feature_source == "logits" and np.all(np.isfinite(logits)):
            features = np.asarray(logits, dtype=np.float64)
        else:
            features = np.log(np.clip(probabilities, 1e-12, 1.0))
        out = np.asarray(self.model.predict_proba(features), dtype=np.float64)
        out = np.clip(out, 1e-12, 1.0)
        return out / out.sum(axis=1, keepdims=True)


class ClasswiseZScoreNormalizer:
    def __init__(self, min_count_per_class: int = 10) -> None:
        self.min_count_per_class = int(min_count_per_class)
        self.valid_classes: set[int] = set()
        self.means: Dict[int, float] = {}
        self.stds: Dict[int, float] = {}
        self.global_mean = 0.0
        self.global_std = 1.0
        self.is_fallback = False

    def fit(self, probabilities: np.ndarray) -> "ClasswiseZScoreNormalizer":
        pred, conf = compute_maxprob_scores(probabilities)
        self.global_mean = float(np.mean(conf))
        self.global_std = float(np.std(conf))
        if self.global_std < 1e-12:
            self.global_std = 1.0
        for cls in np.unique(pred):
            cls = int(cls)
            cls_conf = conf[pred == cls]
            if len(cls_conf) >= self.min_count_per_class:
                std = float(np.std(cls_conf))
                self.means[cls] = float(np.mean(cls_conf))
                self.stds[cls] = std if std >= 1e-12 else 1.0
                self.valid_classes.add(cls)
        if not self.valid_classes:
            self.is_fallback = True
        return self

    def score(self, probabilities: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        pred, conf = compute_maxprob_scores(probabilities)
        out = np.zeros(len(conf), dtype=np.float64)
        for idx, cls in enumerate(pred):
            cls = int(cls)
            if cls in self.valid_classes:
                out[idx] = (conf[idx] - self.means[cls]) / self.stds[cls]
            else:
                out[idx] = (conf[idx] - self.global_mean) / self.global_std
        return pred, out


class ClasswisePercentileNormalizer:
    def __init__(self, min_count_per_class: int = 10) -> None:
        self.min_count_per_class = int(min_count_per_class)
        self.valid_classes: set[int] = set()
        self.class_values: Dict[int, np.ndarray] = {}
        self.global_values = np.empty(0, dtype=np.float64)
        self.is_fallback = False

    def fit(self, probabilities: np.ndarray) -> "ClasswisePercentileNormalizer":
        pred, conf = compute_maxprob_scores(probabilities)
        self.global_values = np.sort(conf)
        for cls in np.unique(pred):
            cls = int(cls)
            cls_conf = conf[pred == cls]
            if len(cls_conf) >= self.min_count_per_class:
                self.class_values[cls] = np.sort(cls_conf)
                self.valid_classes.add(cls)
        if not self.valid_classes:
            self.is_fallback = True
        return self

    @staticmethod
    def percentile_midrank(sorted_values: np.ndarray, value: float) -> float:
        if len(sorted_values) == 0:
            return 0.0
        left = int(np.searchsorted(sorted_values, value, side="left"))
        right = int(np.searchsorted(sorted_values, value, side="right"))
        midrank = 0.5 * (left + right)
        return float(midrank / float(len(sorted_values)))

    def score(self, probabilities: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        pred, conf = compute_maxprob_scores(probabilities)
        out = np.zeros(len(conf), dtype=np.float64)
        for idx, cls in enumerate(pred):
            cls = int(cls)
            values = self.class_values.get(cls, self.global_values)
            out[idx] = self.percentile_midrank(values, float(conf[idx]))
        return pred, out


def fit_and_score_method(
    method: str,
    val_bundle: Dict[str, Any],
    test_bundle: Dict[str, Any],
    min_class_count: int,
) -> Tuple[np.ndarray, np.ndarray, Dict[str, Any]]:
    meta: Dict[str, Any] = {"method": method}
    if method == "raw_max_probability":
        pred, score = compute_maxprob_scores(test_bundle["probabilities"])
        return pred, score, meta
    if method == "raw_margin":
        pred, score = compute_margin_scores(test_bundle["probabilities"])
        return pred, score, meta
    if method == "temperature_scaling":
        calibrator = TemperatureScalingCalibrator().fit(val_bundle["logits"], val_bundle["labels"])
        calibrated = calibrator.transform(test_bundle["logits"])
        pred, score = compute_maxprob_scores(calibrated)
        meta["temperature"] = calibrator.temperature
        return pred, score, meta
    if method == "vector_scaling":
        calibrator = VectorScalingCalibrator().fit(
            val_bundle["probabilities"], val_bundle["logits"], val_bundle["labels"]
        )
        calibrated = calibrator.transform(test_bundle["probabilities"], test_bundle["logits"])
        pred, score = compute_maxprob_scores(calibrated)
        meta["feature_source"] = calibrator.feature_source
        return pred, score, meta
    if method == "classwise_zscore":
        normalizer = ClasswiseZScoreNormalizer(min_count_per_class=min_class_count).fit(val_bundle["probabilities"])
        pred, score = normalizer.score(test_bundle["probabilities"])
        meta["valid_class_count"] = len(normalizer.valid_classes)
        meta["fallback_used"] = normalizer.is_fallback
        return pred, score, meta
    if method == "classwise_percentile":
        normalizer = ClasswisePercentileNormalizer(min_count_per_class=min_class_count).fit(val_bundle["probabilities"])
        pred, score = normalizer.score(test_bundle["probabilities"])
        meta["valid_class_count"] = len(normalizer.valid_classes)
        meta["fallback_used"] = normalizer.is_fallback
        return pred, score, meta
    raise KeyError(f"Unknown method: {method}")


def build_row_sensitive_curve(labels: np.ndarray, pred: np.ndarray, score: np.ndarray) -> List[Dict[str, Any]]:
    order = np.argsort(-np.asarray(score, dtype=np.float64), kind="mergesort")
    correct = (np.asarray(pred)[order] == np.asarray(labels)[order]).astype(np.int64)
    n = len(order)
    rows: List[Dict[str, Any]] = []
    retained = 0
    errors = 0
    for position, idx in enumerate(order, start=1):
        retained += 1
        errors += int(1 - correct[position - 1])
        rows.append(
            {
                "coverage": retained / float(n),
                "risk": errors / float(retained),
                "threshold": float(score[idx]),
                "retained": retained,
                "errors": errors,
                "group_size": 1,
            }
        )
    return rows


def build_tie_aware_curve(labels: np.ndarray, pred: np.ndarray, score: np.ndarray) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    labels = np.asarray(labels, dtype=int)
    pred = np.asarray(pred, dtype=int)
    score = np.asarray(score, dtype=np.float64)
    order = np.argsort(-score, kind="mergesort")
    sorted_score = score[order]
    sorted_correct = (pred[order] == labels[order]).astype(np.int64)
    n = len(sorted_score)
    curve: List[Dict[str, Any]] = []
    group_sizes: List[int] = []
    retained = 0
    errors = 0
    start = 0
    while start < n:
        end = start + 1
        while end < n and sorted_score[end] == sorted_score[start]:
            end += 1
        group_size = end - start
        group_errors = int(group_size - int(np.sum(sorted_correct[start:end])))
        retained += group_size
        errors += group_errors
        curve.append(
            {
                "coverage": retained / float(n),
                "risk": errors / float(retained),
                "threshold": float(sorted_score[start]),
                "retained": retained,
                "errors": errors,
                "group_size": group_size,
                "group_errors": group_errors,
                "group_accuracy": float((group_size - group_errors) / float(group_size)),
            }
        )
        group_sizes.append(group_size)
        start = end
    unique_scores = len(group_sizes)
    tied_group_sizes = [size for size in group_sizes if size > 1]
    tied_examples = int(sum(tied_group_sizes))
    stats = {
        "n_examples": n,
        "n_unique_scores": unique_scores,
        "unique_score_fraction": (unique_scores / float(n)) if n else None,
        "tied_group_count": int(len(tied_group_sizes)),
        "tied_example_count": tied_examples,
        "tie_example_fraction": (tied_examples / float(n)) if n else None,
        "max_tie_group_size": int(max(group_sizes)) if group_sizes else 0,
        "mean_group_size": float(np.mean(group_sizes)) if group_sizes else None,
        "mean_tied_group_size": float(np.mean(tied_group_sizes)) if tied_group_sizes else 1.0,
    }
    return curve, stats


def aurc_from_curve(curve: Sequence[Dict[str, Any]]) -> Optional[float]:
    if not curve:
        return None
    x = [0.0]
    y = [float(curve[0]["risk"])]
    for row in curve:
        x.append(float(row["coverage"]))
        y.append(float(row["risk"]))
    return float(np.trapezoid(np.asarray(y, dtype=np.float64), np.asarray(x, dtype=np.float64)))


def summarize_targets(
    curve: Sequence[Dict[str, Any]],
    labels: np.ndarray,
    pred: np.ndarray,
    score: np.ndarray,
    target_coverages: Sequence[float],
    target_risks: Sequence[float],
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    summary: Dict[str, Any] = {}
    threshold_rows: List[Dict[str, Any]] = []
    class_rows: List[Dict[str, Any]] = []
    if not curve:
        return summary, threshold_rows, class_rows
    labels = np.asarray(labels, dtype=int)
    pred = np.asarray(pred, dtype=int)
    score = np.asarray(score, dtype=np.float64)
    correctness = (pred == labels).astype(np.int64)
    summary["n_test"] = int(len(labels))
    summary["overall_accuracy"] = float(np.mean(correctness))
    summary["selective_risk_min"] = float(min(row["risk"] for row in curve))
    summary["selective_risk_max"] = float(max(row["risk"] for row in curve))
    summary["coverage_min"] = float(min(row["coverage"] for row in curve))
    summary["coverage_max"] = float(max(row["coverage"] for row in curve))
    for target_cov in target_coverages:
        eligible = [row for row in curve if float(row["coverage"]) >= float(target_cov)]
        if not eligible:
            continue
        row = eligible[0]
        target_name = f"{float(target_cov):.2f}"
        summary[f"risk_at_cov_{target_name}"] = float(row["risk"])
        summary[f"coverage_at_cov_{target_name}"] = float(row["coverage"])
        summary[f"threshold_at_cov_{target_name}"] = float(row["threshold"])
        threshold_rows.append(
            {
                "selection_type": "target_coverage",
                "target_value": float(target_cov),
                "achieved_coverage": float(row["coverage"]),
                "achieved_risk": float(row["risk"]),
                "selected_threshold": float(row["threshold"]),
                "retained": int(row["retained"]),
                "errors": int(row["errors"]),
                "violation": float(abs(float(row["coverage"]) - float(target_cov))),
                "group_size": int(row["group_size"]),
            }
        )
        mask = score >= float(row["threshold"])
        for cls in np.unique(labels):
            cls = int(cls)
            cls_mask = labels == cls
            count = int(np.sum(cls_mask))
            retained_count = int(np.sum(mask & cls_mask))
            class_rows.append(
                {
                    "selection_type": "target_coverage",
                    "target_value": float(target_cov),
                    "class_id": cls,
                    "class_count": count,
                    "retained_count": retained_count,
                    "retention_rate": (retained_count / float(count)) if count else None,
                }
            )
    for target_risk in target_risks:
        eligible = [row for row in curve if float(row["risk"]) <= float(target_risk)]
        if not eligible:
            continue
        row = eligible[-1]
        target_name = f"{float(target_risk):.2f}"
        summary[f"coverage_at_risk_{target_name}"] = float(row["coverage"])
        summary[f"risk_at_risk_{target_name}"] = float(row["risk"])
        summary[f"threshold_at_risk_{target_name}"] = float(row["threshold"])
        threshold_rows.append(
            {
                "selection_type": "target_risk",
                "target_value": float(target_risk),
                "achieved_coverage": float(row["coverage"]),
                "achieved_risk": float(row["risk"]),
                "selected_threshold": float(row["threshold"]),
                "retained": int(row["retained"]),
                "errors": int(row["errors"]),
                "violation": float(max(0.0, float(row["risk"]) - float(target_risk))),
                "group_size": int(row["group_size"]),
            }
        )
    return summary, threshold_rows, class_rows


def safe_mean(values: Sequence[float]) -> Optional[float]:
    vals = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not vals:
        return None
    return float(np.mean(np.asarray(vals, dtype=np.float64)))


def safe_median(values: Sequence[float]) -> Optional[float]:
    vals = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not vals:
        return None
    return float(np.median(np.asarray(vals, dtype=np.float64)))


def histogram_overlap(a: np.ndarray, b: np.ndarray, bins: int = 20) -> float:
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    if len(a) == 0 or len(b) == 0:
        return float("nan")
    lo = float(min(np.min(a), np.min(b)))
    hi = float(max(np.max(a), np.max(b)))
    if not math.isfinite(lo) or not math.isfinite(hi):
        return float("nan")
    if hi <= lo:
        return 1.0
    edges = np.linspace(lo, hi, bins + 1)
    hist_a, _ = np.histogram(a, bins=edges)
    hist_b, _ = np.histogram(b, bins=edges)
    pa = hist_a.astype(np.float64) / max(np.sum(hist_a), 1.0)
    pb = hist_b.astype(np.float64) / max(np.sum(hist_b), 1.0)
    return float(np.minimum(pa, pb).sum())


def resolution_step(values: np.ndarray) -> Optional[float]:
    unique = np.unique(np.asarray(values, dtype=np.float64))
    if len(unique) <= 1:
        return 0.0
    diffs = np.diff(np.sort(unique))
    diffs = diffs[np.isfinite(diffs)]
    if len(diffs) == 0:
        return None
    return float(np.median(diffs))


def nearest_coverage_target(targets: Sequence[float], preferred: float = 0.90) -> Optional[float]:
    if not targets:
        return None
    values = [float(v) for v in targets]
    return min(values, key=lambda x: abs(x - preferred))


def compute_mechanism_diagnostics(
    labels: np.ndarray,
    pred: np.ndarray,
    score: np.ndarray,
    class_rows: Sequence[Dict[str, Any]],
    target_coverages: Sequence[float],
) -> Dict[str, Any]:
    labels = np.asarray(labels, dtype=int)
    pred = np.asarray(pred, dtype=int)
    score = np.asarray(score, dtype=np.float64)
    diagnostics: Dict[str, Any] = {}
    groups: Dict[int, np.ndarray] = {}
    for cls in np.unique(pred):
        cls = int(cls)
        values = score[pred == cls]
        if len(values) > 0:
            groups[cls] = values
    spreads = []
    iqrs = []
    unique_fracs = []
    resolution_steps = []
    overlaps = []
    group_counts = {}
    sorted_groups = sorted(groups.items())
    for cls, values in sorted_groups:
        values = np.asarray(values, dtype=np.float64)
        group_counts[str(cls)] = int(len(values))
        if len(values) >= 2:
            spreads.append(float(np.std(values)))
            iqrs.append(float(np.percentile(values, 75) - np.percentile(values, 25)))
        else:
            spreads.append(0.0)
            iqrs.append(0.0)
        unique_fracs.append(float(len(np.unique(values)) / float(len(values))))
        step = resolution_step(values)
        if step is not None:
            resolution_steps.append(step)
    for idx in range(len(sorted_groups)):
        for jdx in range(idx + 1, len(sorted_groups)):
            overlaps.append(histogram_overlap(sorted_groups[idx][1], sorted_groups[jdx][1]))
    diagnostics["predicted_class_count"] = int(len(groups))
    diagnostics["predicted_class_support_json"] = json.dumps(group_counts, sort_keys=True)
    diagnostics["mean_pairwise_score_overlap"] = safe_mean(overlaps)
    diagnostics["mean_class_score_spread"] = safe_mean(spreads)
    diagnostics["mean_class_score_iqr"] = safe_mean(iqrs)
    diagnostics["mean_class_unique_score_fraction"] = safe_mean(unique_fracs)
    diagnostics["min_class_unique_score_fraction"] = min(unique_fracs) if unique_fracs else None
    diagnostics["median_class_resolution_step"] = safe_median(resolution_steps)
    diagnostics["mean_class_resolution_step"] = safe_mean(resolution_steps)
    chosen_target = nearest_coverage_target(target_coverages, preferred=0.90)
    if chosen_target is not None:
        matching = [
            row
            for row in class_rows
            if row.get("selection_type") == "target_coverage"
            and abs(float(row.get("target_value", -1.0)) - float(chosen_target)) < 1e-12
        ]
        retention_rates = [
            float(row["retention_rate"])
            for row in matching
            if row.get("retention_rate") is not None and math.isfinite(float(row["retention_rate"]))
        ]
        diagnostics["retention_balance_target_coverage"] = float(chosen_target)
        diagnostics["retention_rate_std_at_target_coverage"] = (
            float(np.std(np.asarray(retention_rates, dtype=np.float64))) if retention_rates else None
        )
        diagnostics["retention_rate_range_at_target_coverage"] = (
            float(max(retention_rates) - min(retention_rates)) if retention_rates else None
        )
    return diagnostics


def load_reference_table_headers(task_dir: Path) -> List[Dict[str, Any]]:
    references: List[Dict[str, Any]] = []
    parent = task_dir.parent
    candidates = sorted(parent.glob("*/results.json")) + sorted(parent.glob("*/recomputed_metrics.csv"))
    seen: set[str] = set()
    for path in candidates:
        path_str = str(path.resolve())
        if path_str in seen:
            continue
        seen.add(path_str)
        if path.suffix.lower() == ".csv":
            try:
                with path.open(newline="", encoding="utf-8") as handle:
                    reader = csv.reader(handle)
                    header = next(reader, [])
                references.append({"path": path_str, "type": "csv", "columns": header})
            except Exception:
                continue
        elif path.name == "results.json":
            try:
                with path.open(encoding="utf-8") as handle:
                    payload = json.load(handle)
                keys = list(payload.keys()) if isinstance(payload, dict) else []
                references.append({"path": path_str, "type": "json", "keys": keys})
            except Exception:
                continue
    return references


def discover_pairs(exp_dir: Path) -> List[Dict[str, Any]]:
    pairs: Dict[Tuple[str, str], Dict[str, Any]] = {}
    task02_root = exp_dir / "task_02" / "outputs"
    task03_root = exp_dir / "task_03"
    for path in sorted(task02_root.glob("*/*/validation_scores.npz")):
        dataset_slug = path.parents[1].name
        model_name = path.parent.name
        test_path = path.parent / "test_scores.npz"
        pairs[(dataset_slug, model_name)] = {
            "dataset_slug": dataset_slug,
            "model_name": model_name,
            "model_family": "baseline",
            "validation_scores_path": str(path.resolve()),
            "test_scores_path": str(test_path.resolve()),
        }
    for path in sorted(task03_root.glob("*/neural_tabular/validation_scores.npz")):
        dataset_slug = path.parents[1].name
        model_name = path.parent.name
        test_path = path.parent / "test_scores.npz"
        pairs[(dataset_slug, model_name)] = {
            "dataset_slug": dataset_slug,
            "model_name": model_name,
            "model_family": "neural",
            "validation_scores_path": str(path.resolve()),
            "test_scores_path": str(test_path.resolve()),
        }
    return [pairs[key] for key in sorted(pairs)]


def aggregate_method_summary(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row.get("method", ""))].append(row)
    out: List[Dict[str, Any]] = []
    for method in sorted(grouped):
        method_rows = grouped[method]
        summary: Dict[str, Any] = {"method": method, "n_runs": len(method_rows)}
        numeric_columns = sorted(
            {
                key
                for row in method_rows
                for key, value in row.items()
                if isinstance(value, (int, float, np.integer, np.floating))
            }
        )
        for column in numeric_columns:
            values = []
            for row in method_rows:
                value = row.get(column)
                if isinstance(value, (int, float, np.integer, np.floating)):
                    value = float(value)
                    if math.isfinite(value):
                        values.append(value)
            if values:
                summary[f"mean_{column}"] = float(np.mean(np.asarray(values, dtype=np.float64)))
        out.append(summary)
    return out


def main() -> int:
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    exp_dir = task_dir.parent
    project_root = exp_dir.parent

    methods = [
        "raw_max_probability",
        "raw_margin",
        "temperature_scaling",
        "vector_scaling",
        "classwise_zscore",
        "classwise_percentile",
    ]
    target_coverages = [0.50, 0.70, 0.80, 0.90, 0.95, 0.99]
    target_risks = [0.01, 0.02, 0.05, 0.10, 0.15, 0.20]
    min_class_count = 10

    results: Dict[str, Any] = {
        "generated_at": utc_now(),
        "task": "tie_aware_metric_recompute_and_mechanism_diagnostics",
        "status": "running",
        "task_dir": str(task_dir),
        "project_root": str(project_root),
        "script_path": str(script_path),
        "methods_requested": methods,
        "target_coverages_requested": target_coverages,
        "target_risks_requested": target_risks,
        "min_class_count_for_classwise_methods": min_class_count,
        "warnings": [],
        "errors": [],
    }

    safe_print(f"Project root: {project_root}")
    safe_print("Discovering prediction artifacts")
    pairs = discover_pairs(exp_dir)
    results["discovered_pairs"] = len(pairs)
    if not pairs:
        results["status"] = "no_artifacts_found"
        results["message"] = "No validation/test prediction artifacts discovered under exp/task_02 or exp/task_03."
        write_json(task_dir / "results.json", results)
        return 0

    artifact_schema_rows: List[Dict[str, Any]] = []
    recomputed_rows: List[Dict[str, Any]] = []
    threshold_rows: List[Dict[str, Any]] = []
    class_retention_rows: List[Dict[str, Any]] = []
    tie_rows: List[Dict[str, Any]] = []
    diagnostics_rows: List[Dict[str, Any]] = []
    curve_rows: List[Dict[str, Any]] = []

    for pair_index, pair in enumerate(pairs, start=1):
        dataset_slug = str(pair["dataset_slug"])
        model_name = str(pair["model_name"])
        model_family = str(pair["model_family"])
        val_path = Path(str(pair["validation_scores_path"]))
        test_path = Path(str(pair["test_scores_path"]))
        safe_print(f"[{pair_index}/{len(pairs)}] {dataset_slug} / {model_name}")

        if not val_path.exists() or not test_path.exists():
            results["warnings"].append(
                {
                    "dataset_slug": dataset_slug,
                    "model_name": model_name,
                    "warning": "missing_artifact",
                    "validation_exists": val_path.exists(),
                    "test_exists": test_path.exists(),
                }
            )
            continue

        try:
            val_schema = inspect_npz_schema(val_path)
            val_schema.update(
                {"dataset_slug": dataset_slug, "model_name": model_name, "model_family": model_family, "split": "validation"}
            )
            test_schema = inspect_npz_schema(test_path)
            test_schema.update(
                {"dataset_slug": dataset_slug, "model_name": model_name, "model_family": model_family, "split": "test"}
            )
            artifact_schema_rows.extend([val_schema, test_schema])

            val_bundle = load_score_bundle(val_path)
            test_bundle = load_score_bundle(test_path)
        except Exception as exc:
            results["errors"].append(
                {
                    "dataset_slug": dataset_slug,
                    "model_name": model_name,
                    "stage": "load",
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
            continue

        for method in methods:
            try:
                pred, score, meta = fit_and_score_method(method, val_bundle, test_bundle, min_class_count)
                tie_curve, tie_stats = build_tie_aware_curve(test_bundle["labels"], pred, score)
                row_curve = build_row_sensitive_curve(test_bundle["labels"], pred, score)
                tie_aurc = aurc_from_curve(tie_curve)
                row_aurc = aurc_from_curve(row_curve)
                summary, method_threshold_rows, method_class_rows = summarize_targets(
                    tie_curve,
                    test_bundle["labels"],
                    pred,
                    score,
                    target_coverages,
                    target_risks,
                )
                diagnostics = compute_mechanism_diagnostics(
                    test_bundle["labels"],
                    pred,
                    score,
                    method_class_rows,
                    target_coverages,
                )
                base_row: Dict[str, Any] = {
                    "dataset_slug": dataset_slug,
                    "model_name": model_name,
                    "model_family": model_family,
                    "method": method,
                    "status": "ok",
                    "n_classes": int(test_bundle["probabilities"].shape[1]),
                    "score_source_key": str(test_bundle["source_matrix_key"]),
                    "score_min": float(np.min(score)),
                    "score_max": float(np.max(score)),
                    "tie_aware_aurc": tie_aurc,
                    "row_sensitive_aurc": row_aurc,
                    "aurc_delta_tie_minus_row": (
                        (float(tie_aurc) - float(row_aurc))
                        if tie_aurc is not None and row_aurc is not None
                        else None
                    ),
                }
                base_row.update(summary)
                base_row.update(tie_stats)
                base_row.update(meta)
                recomputed_rows.append(base_row)

                tie_row = {
                    "dataset_slug": dataset_slug,
                    "model_name": model_name,
                    "model_family": model_family,
                    "method": method,
                }
                tie_row.update(tie_stats)
                tie_rows.append(tie_row)

                diag_row = {
                    "dataset_slug": dataset_slug,
                    "model_name": model_name,
                    "model_family": model_family,
                    "method": method,
                }
                diag_row.update(diagnostics)
                diagnostics_rows.append(diag_row)

                for row in method_threshold_rows:
                    out = {
                        "dataset_slug": dataset_slug,
                        "model_name": model_name,
                        "model_family": model_family,
                        "method": method,
                    }
                    out.update(row)
                    threshold_rows.append(out)

                for row in method_class_rows:
                    out = {
                        "dataset_slug": dataset_slug,
                        "model_name": model_name,
                        "model_family": model_family,
                        "method": method,
                    }
                    out.update(row)
                    class_retention_rows.append(out)

                for point in tie_curve:
                    curve_rows.append(
                        {
                            "dataset_slug": dataset_slug,
                            "model_name": model_name,
                            "model_family": model_family,
                            "method": method,
                            "protocol": "tie_aware",
                            **point,
                        }
                    )
                for point in row_curve:
                    curve_rows.append(
                        {
                            "dataset_slug": dataset_slug,
                            "model_name": model_name,
                            "model_family": model_family,
                            "method": method,
                            "protocol": "row_sensitive",
                            **point,
                        }
                    )
            except Exception as exc:
                results["errors"].append(
                    {
                        "dataset_slug": dataset_slug,
                        "model_name": model_name,
                        "method": method,
                        "stage": "score_or_summarize",
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )

    method_summary_rows = aggregate_method_summary(recomputed_rows)
    tie_method_summary_rows = aggregate_method_summary(tie_rows)
    diagnostics_method_summary_rows = aggregate_method_summary(diagnostics_rows)
    reference_headers = load_reference_table_headers(task_dir)

    outputs = {
        "artifact_schema_summary_csv": "artifact_schema_summary.csv",
        "recomputed_metrics_csv": "recomputed_metrics.csv",
        "recomputed_metrics_json": "recomputed_metrics.json",
        "tie_aware_threshold_metrics_csv": "tie_aware_threshold_metrics.csv",
        "tie_aware_threshold_metrics_json": "tie_aware_threshold_metrics.json",
        "tie_aware_class_retention_csv": "tie_aware_class_retention.csv",
        "tie_aware_class_retention_json": "tie_aware_class_retention.json",
        "tie_frequency_summary_csv": "tie_frequency_summary.csv",
        "tie_frequency_summary_json": "tie_frequency_summary.json",
        "mechanism_diagnostics_csv": "mechanism_diagnostics.csv",
        "mechanism_diagnostics_json": "mechanism_diagnostics.json",
        "tie_aware_curves_jsonl": "tie_aware_curves.jsonl",
        "method_summary_csv": "method_summary.csv",
        "method_summary_json": "method_summary.json",
        "tie_method_summary_csv": "tie_method_summary.csv",
        "diagnostics_method_summary_csv": "diagnostics_method_summary.csv",
    }

    write_csv(task_dir / outputs["artifact_schema_summary_csv"], artifact_schema_rows)
    write_csv(task_dir / outputs["recomputed_metrics_csv"], recomputed_rows)
    write_json(task_dir / outputs["recomputed_metrics_json"], recomputed_rows)
    write_csv(task_dir / outputs["tie_aware_threshold_metrics_csv"], threshold_rows)
    write_json(task_dir / outputs["tie_aware_threshold_metrics_json"], threshold_rows)
    write_csv(task_dir / outputs["tie_aware_class_retention_csv"], class_retention_rows)
    write_json(task_dir / outputs["tie_aware_class_retention_json"], class_retention_rows)
    write_csv(task_dir / outputs["tie_frequency_summary_csv"], tie_rows)
    write_json(task_dir / outputs["tie_frequency_summary_json"], tie_rows)
    write_csv(task_dir / outputs["mechanism_diagnostics_csv"], diagnostics_rows)
    write_json(task_dir / outputs["mechanism_diagnostics_json"], diagnostics_rows)
    write_jsonl(task_dir / outputs["tie_aware_curves_jsonl"], curve_rows)
    write_csv(task_dir / outputs["method_summary_csv"], method_summary_rows)
    write_json(task_dir / outputs["method_summary_json"], method_summary_rows)
    write_csv(task_dir / outputs["tie_method_summary_csv"], tie_method_summary_rows)
    write_csv(task_dir / outputs["diagnostics_method_summary_csv"], diagnostics_method_summary_rows)

    metric_columns = sorted({key for row in recomputed_rows for key in row.keys()})
    threshold_columns = sorted({key for row in threshold_rows for key in row.keys()})
    results.update(
        {
            "status": "ok" if recomputed_rows else "no_successful_runs",
            "completed_pairs": len({(row["dataset_slug"], row["model_name"]) for row in recomputed_rows}),
            "successful_method_runs": len(recomputed_rows),
            "failed_method_runs": len(results["errors"]),
            "artifact_rows": len(artifact_schema_rows),
            "outputs": outputs,
            "available_metric_prefix_columns": {
                "risk_at_cov_": list_metric_columns(metric_columns, "risk_at_cov_"),
                "coverage_at_cov_": list_metric_columns(metric_columns, "coverage_at_cov_"),
                "coverage_at_risk_": list_metric_columns(metric_columns, "coverage_at_risk_"),
                "threshold_at_cov_": list_metric_columns(metric_columns, "threshold_at_cov_"),
                "threshold_at_risk_": list_metric_columns(metric_columns, "threshold_at_risk_"),
            },
            "available_threshold_prefix_columns": {
                "selection_": list_metric_columns(threshold_columns, "selection_"),
                "target_": list_metric_columns(threshold_columns, "target_"),
                "achieved_": list_metric_columns(threshold_columns, "achieved_"),
            },
            "reference_table_headers": reference_headers,
            "method_summary_preview": method_summary_rows[:10],
            "tie_summary_preview": tie_method_summary_rows[:10],
            "diagnostics_summary_preview": diagnostics_method_summary_rows[:10],
        }
    )
    write_json(task_dir / "results.json", results)
    safe_print(f"Wrote {task_dir / 'results.json'}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        payload = {
            "generated_at": utc_now(),
            "task": "tie_aware_metric_recompute_and_mechanism_diagnostics",
            "status": "error",
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", payload)
        except Exception:
            pass
        safe_print(payload["error"], file=sys.stderr)
        raise SystemExit(1)