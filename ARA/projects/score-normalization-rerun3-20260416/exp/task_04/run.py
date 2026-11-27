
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


import json
import math
import os
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, log_loss
from sklearn.preprocessing import StandardScaler


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def to_builtin(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): to_builtin(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_builtin(v) for v in value]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (np.floating,)):
        val = float(value)
        if math.isnan(val) or math.isinf(val):
            return None
        return val
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, np.ndarray):
        return [to_builtin(v) for v in value.tolist()]
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
    return value


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(to_builtin(payload), indent=2, sort_keys=True), encoding="utf-8")


def save_dataframe(df: pd.DataFrame, parquet_path: Path, csv_fallback_name: Optional[str] = None) -> Dict[str, Any]:
    info: Dict[str, Any] = {"path": str(parquet_path), "rows": int(len(df)), "status": "ok"}
    try:
        df.to_parquet(parquet_path, index=False)
    except Exception as exc:
        info["status"] = "parquet_failed"
        info["error"] = f"{type(exc).__name__}: {exc}"
        if csv_fallback_name:
            csv_path = parquet_path.with_name(csv_fallback_name)
            df.to_csv(csv_path, index=False)
            info["csv_fallback_path"] = str(csv_path)
    return info


def softmax(logits: np.ndarray) -> np.ndarray:
    logits = np.asarray(logits, dtype=np.float64)
    shifted = logits - np.max(logits, axis=1, keepdims=True)
    exps = np.exp(shifted)
    denom = np.sum(exps, axis=1, keepdims=True)
    denom = np.where(denom <= 0.0, 1.0, denom)
    return exps / denom


def ensure_2d(array: np.ndarray, name: str) -> np.ndarray:
    arr = np.asarray(array)
    if arr.ndim != 2:
        raise ValueError(f"{name} must be 2D, got shape={arr.shape}")
    return arr


def discover_columns_by_prefix(columns: Sequence[str], prefixes: Sequence[str]) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = {}
    for prefix in prefixes:
        matches = sorted([col for col in columns if str(col).startswith(prefix)])
        out[prefix] = matches
    return out


def infer_score_matrix(artifact: Dict[str, np.ndarray]) -> Tuple[np.ndarray, str]:
    keys = list(artifact.keys())
    if "probabilities" in artifact:
        probs = ensure_2d(np.asarray(artifact["probabilities"], dtype=np.float64), "probabilities")
        row_sums = probs.sum(axis=1)
        if np.all(np.isfinite(probs)) and np.allclose(row_sums, 1.0, atol=1e-4):
            return probs, "probabilities"
    if "logits" in artifact:
        logits = ensure_2d(np.asarray(artifact["logits"], dtype=np.float64), "logits")
        return softmax(logits), "logits"
    two_d_keys = [k for k in keys if np.asarray(artifact[k]).ndim == 2]
    if not two_d_keys:
        raise ValueError(f"Could not infer score matrix from keys={keys}")
    candidate = two_d_keys[0]
    matrix = ensure_2d(np.asarray(artifact[candidate], dtype=np.float64), candidate)
    row_sums = matrix.sum(axis=1)
    if np.all(np.isfinite(matrix)) and np.allclose(row_sums, 1.0, atol=1e-4):
        return matrix, candidate
    return softmax(matrix), candidate


def pick_labels(artifact: Dict[str, np.ndarray], probs: np.ndarray) -> np.ndarray:
    for key in ("labels", "y", "targets", "target", "true_labels"):
        if key in artifact:
            labels = np.asarray(artifact[key])
            return labels.astype(int)
    return np.argmax(probs, axis=1).astype(int)


def pick_classes(artifact: Dict[str, np.ndarray], n_classes: int) -> np.ndarray:
    if "classes" in artifact:
        classes = np.asarray(artifact["classes"])
        if classes.ndim == 1 and len(classes) == n_classes:
            return classes
    return np.arange(n_classes, dtype=int)


def pick_indices(artifact: Dict[str, np.ndarray], n_rows: int) -> np.ndarray:
    for key in ("indices", "index", "row_indices"):
        if key in artifact:
            arr = np.asarray(artifact[key])
            if len(arr) == n_rows:
                return arr
    return np.arange(n_rows, dtype=int)


@dataclass
class ScoreBundle:
    probabilities: np.ndarray
    logits: np.ndarray
    labels: np.ndarray
    indices: np.ndarray
    classes: np.ndarray
    schema_keys: List[str]
    source_matrix_key: str


def load_score_bundle(path: Path) -> ScoreBundle:
    with np.load(path, allow_pickle=True) as loaded:
        artifact = {key: loaded[key] for key in loaded.files}
    probs, source_key = infer_score_matrix(artifact)
    probs = np.clip(probs, 1e-12, 1.0)
    probs = probs / np.sum(probs, axis=1, keepdims=True)
    if "logits" in artifact:
        logits = ensure_2d(np.asarray(artifact["logits"], dtype=np.float64), "logits")
    else:
        logits = np.log(probs)
    labels = pick_labels(artifact, probs)
    indices = pick_indices(artifact, probs.shape[0])
    classes = pick_classes(artifact, probs.shape[1])
    if len(labels) != probs.shape[0]:
        raise ValueError(f"Label length mismatch for {path}: {len(labels)} vs {probs.shape[0]}")
    return ScoreBundle(
        probabilities=probs,
        logits=logits,
        labels=labels,
        indices=indices,
        classes=classes,
        schema_keys=list(artifact.keys()),
        source_matrix_key=source_key,
    )


class IdentityCalibrator:
    def fit(self, val_probs: np.ndarray, val_logits: np.ndarray, val_labels: np.ndarray) -> "IdentityCalibrator":
        return self

    def transform(self, probs: np.ndarray, logits: np.ndarray) -> np.ndarray:
        out = np.asarray(probs, dtype=np.float64)
        out = np.clip(out, 1e-12, 1.0)
        return out / np.sum(out, axis=1, keepdims=True)


class TemperatureScalingCalibrator:
    def __init__(self) -> None:
        self.temperature = 1.0
        self.fitted = False

    def fit(self, val_probs: np.ndarray, val_logits: np.ndarray, val_labels: np.ndarray) -> "TemperatureScalingCalibrator":
        logits = np.asarray(val_logits, dtype=np.float64)
        labels = np.asarray(val_labels, dtype=int)
        grid = np.concatenate(
            [
                np.linspace(0.05, 0.5, 20),
                np.linspace(0.6, 3.0, 25),
                np.linspace(3.5, 10.0, 14),
            ]
        )
        best_t = 1.0
        best_loss = float("inf")
        for t in grid:
            probs = softmax(logits / float(t))
            try:
                loss = float(log_loss(labels, probs, labels=np.arange(probs.shape[1])))
            except ValueError:
                continue
            if np.isfinite(loss) and loss < best_loss:
                best_loss = loss
                best_t = float(t)
        self.temperature = best_t
        self.fitted = True
        return self

    def transform(self, probs: np.ndarray, logits: np.ndarray) -> np.ndarray:
        logits = np.asarray(logits, dtype=np.float64)
        return softmax(logits / float(max(self.temperature, 1e-6)))


class VectorScalingCalibrator:
    def __init__(self, random_state: int = 42) -> None:
        self.model: Optional[LogisticRegression] = None
        self.random_state = random_state
        self.feature_source = "logits"

    def fit(self, val_probs: np.ndarray, val_logits: np.ndarray, val_labels: np.ndarray) -> "VectorScalingCalibrator":
        labels = np.asarray(val_labels, dtype=int)
        features = np.asarray(val_logits, dtype=np.float64)
        if not np.all(np.isfinite(features)):
            features = np.log(np.clip(val_probs, 1e-12, 1.0))
            self.feature_source = "log_probs"
        else:
            self.feature_source = "logits"
        model = LogisticRegression(
            multi_class="multinomial",
            solver="lbfgs",
            max_iter=1000,
            random_state=self.random_state,
        )
        model.fit(features, labels)
        self.model = model
        return self

    def transform(self, probs: np.ndarray, logits: np.ndarray) -> np.ndarray:
        if self.model is None:
            raise RuntimeError("VectorScalingCalibrator not fitted")
        if self.feature_source == "logits" and np.all(np.isfinite(logits)):
            features = np.asarray(logits, dtype=np.float64)
        else:
            features = np.log(np.clip(probs, 1e-12, 1.0))
        calibrated = self.model.predict_proba(features)
        calibrated = np.clip(calibrated, 1e-12, 1.0)
        return calibrated / np.sum(calibrated, axis=1, keepdims=True)


class ClasswiseZScoreNormalizer:
    def __init__(self, min_count_per_class: int = 10) -> None:
        self.min_count_per_class = min_count_per_class
        self.means: Dict[int, float] = {}
        self.stds: Dict[int, float] = {}
        self.valid_classes: set[int] = set()
        self.global_mean = 0.0
        self.global_std = 1.0
        self.is_fallback = False

    def fit(self, val_probs: np.ndarray, val_logits: np.ndarray, val_labels: np.ndarray) -> "ClasswiseZScoreNormalizer":
        probs = np.asarray(val_probs, dtype=np.float64)
        pred = np.argmax(probs, axis=1)
        conf = np.max(probs, axis=1)
        self.global_mean = float(np.mean(conf))
        self.global_std = float(np.std(conf))
        if self.global_std < 1e-6:
            self.global_std = 1.0
        for cls in np.unique(pred):
            mask = pred == cls
            count = int(mask.sum())
            if count >= self.min_count_per_class:
                cls_conf = conf[mask]
                mean = float(np.mean(cls_conf))
                std = float(np.std(cls_conf))
                self.means[int(cls)] = mean
                self.stds[int(cls)] = std if std >= 1e-6 else 1.0
                self.valid_classes.add(int(cls))
        if not self.valid_classes:
            self.is_fallback = True
        return self

    def score(self, probs: np.ndarray, logits: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        probs = np.asarray(probs, dtype=np.float64)
        pred = np.argmax(probs, axis=1).astype(int)
        conf = np.max(probs, axis=1)
        scores = np.zeros(len(conf), dtype=np.float64)
        for i, cls in enumerate(pred):
            if int(cls) in self.valid_classes:
                scores[i] = (conf[i] - self.means[int(cls)]) / self.stds[int(cls)]
            else:
                scores[i] = (conf[i] - self.global_mean) / self.global_std
        return pred, scores


class ClasswisePercentileNormalizer:
    def __init__(self, min_count_per_class: int = 10) -> None:
        self.min_count_per_class = min_count_per_class
        self.class_values: Dict[int, np.ndarray] = {}
        self.global_values = np.empty(0, dtype=np.float64)
        self.valid_classes: set[int] = set()
        self.is_fallback = False

    def fit(self, val_probs: np.ndarray, val_logits: np.ndarray, val_labels: np.ndarray) -> "ClasswisePercentileNormalizer":
        probs = np.asarray(val_probs, dtype=np.float64)
        pred = np.argmax(probs, axis=1)
        conf = np.max(probs, axis=1)
        self.global_values = np.sort(conf)
        for cls in np.unique(pred):
            mask = pred == cls
            if int(mask.sum()) >= self.min_count_per_class:
                self.class_values[int(cls)] = np.sort(conf[mask])
                self.valid_classes.add(int(cls))
        if not self.valid_classes:
            self.is_fallback = True
        return self

    @staticmethod
    def _percentile(sorted_values: np.ndarray, value: float) -> float:
        if len(sorted_values) == 0:
            return 0.0
        rank = int(np.searchsorted(sorted_values, value, side="right"))
        return float(rank) / float(len(sorted_values))

    def score(self, probs: np.ndarray, logits: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        probs = np.asarray(probs, dtype=np.float64)
        pred = np.argmax(probs, axis=1).astype(int)
        conf = np.max(probs, axis=1)
        scores = np.zeros(len(conf), dtype=np.float64)
        for i, cls in enumerate(pred):
            values = self.class_values.get(int(cls), self.global_values)
            scores[i] = self._percentile(values, float(conf[i]))
        return pred, scores


def compute_margin_scores(probs: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    pred = np.argmax(probs, axis=1).astype(int)
    part = np.partition(probs, -2, axis=1)
    top1 = part[:, -1]
    top2 = part[:, -2] if probs.shape[1] > 1 else np.zeros(len(probs), dtype=np.float64)
    return pred, top1 - top2


def compute_maxprob_scores(probs: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    return np.argmax(probs, axis=1).astype(int), np.max(probs, axis=1)


def build_curve(labels: np.ndarray, pred: np.ndarray, score: np.ndarray) -> pd.DataFrame:
    labels = np.asarray(labels, dtype=int)
    pred = np.asarray(pred, dtype=int)
    score = np.asarray(score, dtype=np.float64)
    if len(labels) == 0:
        return pd.DataFrame(columns=["rank", "coverage", "risk", "threshold", "retained", "errors"])
    order = np.argsort(-score, kind="mergesort")
    sorted_score = score[order]
    sorted_correct = (pred[order] == labels[order]).astype(np.int64)
    retained = np.arange(1, len(labels) + 1, dtype=np.int64)
    errors = retained - np.cumsum(sorted_correct)
    coverage = retained / float(len(labels))
    risk = errors / retained
    return pd.DataFrame(
        {
            "rank": retained,
            "coverage": coverage,
            "risk": risk,
            "threshold": sorted_score,
            "retained": retained,
            "errors": errors,
        }
    )


def area_under_curve(curve: pd.DataFrame) -> float:
    if len(curve) == 0:
        return float("nan")
    x = np.concatenate([[0.0], curve["coverage"].to_numpy(dtype=np.float64)])
    y = np.concatenate([[curve["risk"].iloc[0]], curve["risk"].to_numpy(dtype=np.float64)])
    return float(np.trapz(y, x))


def summarize_curve(
    curve: pd.DataFrame,
    labels: np.ndarray,
    pred: np.ndarray,
    score: np.ndarray,
    target_coverages: Sequence[float],
    target_risks: Sequence[float],
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    summary: Dict[str, Any] = {}
    threshold_rows: List[Dict[str, Any]] = []
    class_rows: List[Dict[str, Any]] = []
    if len(curve) == 0:
        summary["n_test"] = 0
        summary["aurc"] = None
        return summary, threshold_rows, class_rows

    labels = np.asarray(labels, dtype=int)
    pred = np.asarray(pred, dtype=int)
    score = np.asarray(score, dtype=np.float64)
    correctness = (pred == labels).astype(np.int64)

    summary["n_test"] = int(len(labels))
    summary["overall_accuracy"] = float(np.mean(correctness))
    summary["macro_f1"] = float(f1_score(labels, pred, average="macro"))
    summary["aurc"] = area_under_curve(curve)
    summary["coverage_min"] = float(curve["coverage"].min())
    summary["coverage_max"] = float(curve["coverage"].max())
    summary["risk_min"] = float(curve["risk"].min())
    summary["risk_max"] = float(curve["risk"].max())

    cov_prefixes = []
    for target_cov in target_coverages:
        eligible = curve[curve["coverage"] >= float(target_cov)]
        if len(eligible) == 0:
            continue
        row = eligible.iloc[0]
        cov_name = f"{target_cov:.2f}"
        summary[f"risk_at_cov_{cov_name}"] = float(row["risk"])
        summary[f"threshold_at_cov_{cov_name}"] = float(row["threshold"])
        cov_prefixes.append(cov_name)
        threshold_rows.append(
            {
                "selection_type": "target_coverage",
                "target_value": float(target_cov),
                "selected_threshold": float(row["threshold"]),
                "achieved_coverage": float(row["coverage"]),
                "achieved_risk": float(row["risk"]),
                "retained": int(row["retained"]),
                "errors": int(row["errors"]),
                "violation": float(abs(row["coverage"] - float(target_cov))),
            }
        )
        mask = score >= float(row["threshold"])
        for cls in np.unique(labels):
            cls_mask = labels == int(cls)
            denom = int(cls_mask.sum())
            kept = int(np.sum(mask & cls_mask))
            class_rows.append(
                {
                    "selection_type": "target_coverage",
                    "target_value": float(target_cov),
                    "class_id": int(cls),
                    "class_count": denom,
                    "retained_count": kept,
                    "retention_rate": float(kept / denom) if denom else None,
                }
            )

    for target_risk in target_risks:
        eligible = curve[curve["risk"] <= float(target_risk)]
        if len(eligible) == 0:
            continue
        row = eligible.iloc[-1]
        risk_name = f"{target_risk:.2f}"
        summary[f"coverage_at_risk_{risk_name}"] = float(row["coverage"])
        summary[f"threshold_at_risk_{risk_name}"] = float(row["threshold"])
        threshold_rows.append(
            {
                "selection_type": "target_risk",
                "target_value": float(target_risk),
                "selected_threshold": float(row["threshold"]),
                "achieved_coverage": float(row["coverage"]),
                "achieved_risk": float(row["risk"]),
                "retained": int(row["retained"]),
                "errors": int(row["errors"]),
                "violation": float(max(0.0, float(row["risk"]) - float(target_risk))),
            }
        )
        mask = score >= float(row["threshold"])
        for cls in np.unique(labels):
            cls_mask = labels == int(cls)
            denom = int(cls_mask.sum())
            kept = int(np.sum(mask & cls_mask))
            class_rows.append(
                {
                    "selection_type": "target_risk",
                    "target_value": float(target_risk),
                    "class_id": int(cls),
                    "class_count": denom,
                    "retained_count": kept,
                    "retention_rate": float(kept / denom) if denom else None,
                }
            )

    retention_rates = [row["retention_rate"] for row in class_rows if row.get("retention_rate") is not None]
    if retention_rates:
        summary["retention_rate_std"] = float(np.std(retention_rates))
        summary["retention_rate_range"] = float(max(retention_rates) - min(retention_rates))
    return summary, threshold_rows, class_rows


def discover_experiment_pairs(project_root: Path) -> List[Dict[str, Any]]:
    exp_root = project_root / "exp"
    results_summary_path = exp_root / "results_summary.json"
    pairs: List[Dict[str, Any]] = []
    task02_data: Dict[str, Any] = {}
    task03_data: Dict[str, Any] = {}
    if results_summary_path.exists():
        data = json.loads(results_summary_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            tasks_block = data.get("tasks") or {}
            if isinstance(tasks_block, dict):
                task02_data = tasks_block.get("task_02") or {}
                task03_data = tasks_block.get("task_03") or {}
            task02_data = task02_data or data.get("task_02") or {}
            task03_data = task03_data or data.get("task_03") or {}
    if not task02_data:
        task02_path = exp_root / "task_02" / "results.json"
        if task02_path.exists():
            task02_data = json.loads(task02_path.read_text(encoding="utf-8"))
    if not task03_data:
        task03_path = exp_root / "task_03" / "results.json"
        if task03_path.exists():
            task03_data = json.loads(task03_path.read_text(encoding="utf-8"))

    if task02_data or task03_data:
        baseline_entries = (task02_data.get("datasets") or []) if isinstance(task02_data, dict) else []
        for dataset_entry in baseline_entries:
            dataset_slug = dataset_entry.get("dataset_slug")
            models = dataset_entry.get("models") or {}
            for model_name, model_entry in models.items():
                if not isinstance(model_entry, dict) or model_entry.get("status") != "ok":
                    continue
                pairs.append(
                    {
                        "dataset_slug": dataset_slug,
                        "model_name": model_name,
                        "model_family": "baseline",
                        "validation_scores_path": model_entry.get("validation_scores_path"),
                        "test_scores_path": model_entry.get("test_scores_path"),
                    }
                )
        neural_entries = (task03_data.get("datasets") or []) if isinstance(task03_data, dict) else []
        for dataset_entry in neural_entries:
            if not isinstance(dataset_entry, dict) or dataset_entry.get("status") != "ok":
                continue
            dataset_slug = dataset_entry.get("dataset_slug")
            validation_path = dataset_entry.get("validation_scores_path")
            test_path = dataset_entry.get("test_scores_path")
            if validation_path:
                validation_path = str((exp_root / "task_03" / validation_path).resolve()) if not os.path.isabs(validation_path) else validation_path
            if test_path:
                test_path = str((exp_root / "task_03" / test_path).resolve()) if not os.path.isabs(test_path) else test_path
            pairs.append(
                {
                    "dataset_slug": dataset_slug,
                    "model_name": "neural_tabular",
                    "model_family": "neural",
                    "validation_scores_path": validation_path,
                    "test_scores_path": test_path,
                }
            )
    else:
        for path in sorted((exp_root / "task_02").glob("outputs/*/*/validation_scores.npz")):
            pairs.append(
                {
                    "dataset_slug": path.parents[1].name,
                    "model_name": path.parent.name,
                    "model_family": "baseline",
                    "validation_scores_path": str(path),
                    "test_scores_path": str(path.parent / "test_scores.npz"),
                }
            )
        for path in sorted((exp_root / "task_03").glob("*/neural_tabular/validation_scores.npz")):
            pairs.append(
                {
                    "dataset_slug": path.parents[1].name,
                    "model_name": path.parent.name,
                    "model_family": "neural",
                    "validation_scores_path": str(path),
                    "test_scores_path": str(path.parent / "test_scores.npz"),
                }
            )

    deduped: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for row in pairs:
        key = (str(row.get("dataset_slug")), str(row.get("model_name")))
        deduped[key] = row
    return [deduped[key] for key in sorted(deduped)]


def fit_and_score_method(
    method_name: str,
    val_bundle: ScoreBundle,
    test_bundle: ScoreBundle,
    min_class_count: int,
) -> Tuple[np.ndarray, np.ndarray, Dict[str, Any]]:
    meta: Dict[str, Any] = {"method": method_name}
    if method_name == "raw_max_probability":
        pred, score = compute_maxprob_scores(test_bundle.probabilities)
        return pred, score, meta
    if method_name == "raw_margin":
        pred, score = compute_margin_scores(test_bundle.probabilities)
        return pred, score, meta
    if method_name == "temperature_scaling":
        calibrator = TemperatureScalingCalibrator().fit(
            val_bundle.probabilities, val_bundle.logits, val_bundle.labels
        )
        calibrated = calibrator.transform(test_bundle.probabilities, test_bundle.logits)
        pred, score = compute_maxprob_scores(calibrated)
        meta["temperature"] = calibrator.temperature
        return pred, score, meta
    if method_name == "vector_scaling":
        calibrator = VectorScalingCalibrator().fit(
            val_bundle.probabilities, val_bundle.logits, val_bundle.labels
        )
        calibrated = calibrator.transform(test_bundle.probabilities, test_bundle.logits)
        pred, score = compute_maxprob_scores(calibrated)
        meta["feature_source"] = calibrator.feature_source
        return pred, score, meta
    if method_name == "classwise_zscore":
        normalizer = ClasswiseZScoreNormalizer(min_count_per_class=min_class_count).fit(
            val_bundle.probabilities, val_bundle.logits, val_bundle.labels
        )
        pred, score = normalizer.score(test_bundle.probabilities, test_bundle.logits)
        meta["valid_class_count"] = len(normalizer.valid_classes)
        meta["fallback_used"] = normalizer.is_fallback
        return pred, score, meta
    if method_name == "classwise_percentile":
        normalizer = ClasswisePercentileNormalizer(min_count_per_class=min_class_count).fit(
            val_bundle.probabilities, val_bundle.logits, val_bundle.labels
        )
        pred, score = normalizer.score(test_bundle.probabilities, test_bundle.logits)
        meta["valid_class_count"] = len(normalizer.valid_classes)
        meta["fallback_used"] = normalizer.is_fallback
        return pred, score, meta
    raise KeyError(f"Unknown method: {method_name}")


def inspect_artifact_schema(path: Path) -> Dict[str, Any]:
    with np.load(path, allow_pickle=True) as loaded:
        schema_keys = list(loaded.files)
        row_count = None
        n_classes = None
        for key in loaded.files:
            arr = np.asarray(loaded[key])
            if row_count is None and arr.ndim >= 1:
                row_count = int(arr.shape[0])
            if n_classes is None and arr.ndim == 2:
                n_classes = int(arr.shape[1])
        return {
            "path": str(path),
            "keys": schema_keys,
            "n_rows": row_count,
            "n_classes": n_classes,
        }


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
        "task": "calibration_and_class_conditional_normalization_benchmark",
        "task_dir": str(task_dir),
        "project_root": str(project_root),
        "methods_requested": methods,
        "target_coverages_requested": target_coverages,
        "target_risks_requested": target_risks,
        "min_class_count_for_classwise_methods": min_class_count,
        "status": "running",
        "errors": [],
        "warnings": [],
    }

    selective_rows: List[Dict[str, Any]] = []
    curve_rows: List[Dict[str, Any]] = []
    threshold_rows: List[Dict[str, Any]] = []
    class_rows: List[Dict[str, Any]] = []
    schema_rows: List[Dict[str, Any]] = []
    pair_rows = discover_experiment_pairs(project_root)
    results["discovered_pairs"] = len(pair_rows)
    safe_print(f"Discovered {len(pair_rows)} dataset-model pairs")

    if not pair_rows:
        results["status"] = "no_artifacts_found"
        results["message"] = "No validation/test score artifacts were discovered."
        write_json(task_dir / "results.json", results)
        write_json(task_dir / "threshold_selection_results.json", [])
        return 0

    completed_pairs = 0
    for pair_idx, pair in enumerate(pair_rows, start=1):
        dataset_slug = str(pair.get("dataset_slug") or "")
        model_name = str(pair.get("model_name") or "")
        model_family = str(pair.get("model_family") or "")
        val_path = Path(str(pair.get("validation_scores_path") or ""))
        test_path = Path(str(pair.get("test_scores_path") or ""))
        safe_print(f"[{pair_idx}/{len(pair_rows)}] Processing {dataset_slug} / {model_name}")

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
            val_schema = inspect_artifact_schema(val_path)
            test_schema = inspect_artifact_schema(test_path)
            schema_rows.append(
                {
                    "dataset_slug": dataset_slug,
                    "model_name": model_name,
                    "model_family": model_family,
                    "split": "validation",
                    "path": str(val_path),
                    "keys": json.dumps(val_schema["keys"]),
                    "n_rows": val_schema["n_rows"],
                    "n_classes": val_schema["n_classes"],
                }
            )
            schema_rows.append(
                {
                    "dataset_slug": dataset_slug,
                    "model_name": model_name,
                    "model_family": model_family,
                    "split": "test",
                    "path": str(test_path),
                    "keys": json.dumps(test_schema["keys"]),
                    "n_rows": test_schema["n_rows"],
                    "n_classes": test_schema["n_classes"],
                }
            )

            val_bundle = load_score_bundle(val_path)
            test_bundle = load_score_bundle(test_path)
            if val_bundle.probabilities.shape[1] != test_bundle.probabilities.shape[1]:
                raise ValueError(
                    f"Class count mismatch: validation={val_bundle.probabilities.shape[1]} test={test_bundle.probabilities.shape[1]}"
                )

            base_info = {
                "dataset_slug": dataset_slug,
                "model_name": model_name,
                "model_family": model_family,
                "n_validation": int(len(val_bundle.labels)),
                "n_test": int(len(test_bundle.labels)),
                "n_classes": int(test_bundle.probabilities.shape[1]),
                "validation_schema_keys": val_bundle.schema_keys,
                "test_schema_keys": test_bundle.schema_keys,
                "validation_source_matrix_key": val_bundle.source_matrix_key,
                "test_source_matrix_key": test_bundle.source_matrix_key,
            }

            for method_name in methods:
                try:
                    pred, score, method_meta = fit_and_score_method(
                        method_name=method_name,
                        val_bundle=val_bundle,
                        test_bundle=test_bundle,
                        min_class_count=min_class_count,
                    )
                    curve = build_curve(test_bundle.labels, pred, score)
                    summary, method_threshold_rows, method_class_rows = summarize_curve(
                        curve=curve,
                        labels=test_bundle.labels,
                        pred=pred,
                        score=score,
                        target_coverages=target_coverages,
                        target_risks=target_risks,
                    )
                    row = {**base_info, **method_meta, **summary, "method": method_name}
                    selective_rows.append(row)
                    for prefix, cols in discover_columns_by_prefix(
                        row.keys(),
                        ["risk_at_cov_", "coverage_at_risk_", "threshold_at_cov_", "threshold_at_risk_", "delta_"],
                    ).items():
                        if cols:
                            row[f"discovered_{prefix.rstrip('_')}_columns"] = cols

                    curve_with_meta = curve.copy()
                    curve_with_meta.insert(0, "method", method_name)
                    curve_with_meta.insert(0, "model_family", model_family)
                    curve_with_meta.insert(0, "model_name", model_name)
                    curve_with_meta.insert(0, "dataset_slug", dataset_slug)
                    curve_rows.extend(curve_with_meta.to_dict(orient="records"))

                    for tr in method_threshold_rows:
                        threshold_rows.append(
                            {
                                "dataset_slug": dataset_slug,
                                "model_name": model_name,
                                "model_family": model_family,
                                "method": method_name,
                                **tr,
                            }
                        )
                    for cr in method_class_rows:
                        class_rows.append(
                            {
                                "dataset_slug": dataset_slug,
                                "model_name": model_name,
                                "model_family": model_family,
                                "method": method_name,
                                **cr,
                            }
                        )
                except Exception as exc:
                    results["errors"].append(
                        {
                            "dataset_slug": dataset_slug,
                            "model_name": model_name,
                            "method": method_name,
                            "error": f"{type(exc).__name__}: {exc}",
                        }
                    )
            completed_pairs += 1
        except Exception as exc:
            results["errors"].append(
                {
                    "dataset_slug": dataset_slug,
                    "model_name": model_name,
                    "stage": "pair_loading",
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )

    selective_df = pd.DataFrame(selective_rows)
    curves_df = pd.DataFrame(curve_rows)
    thresholds_df = pd.DataFrame(threshold_rows)
    classwise_df = pd.DataFrame(class_rows)
    schema_df = pd.DataFrame(schema_rows)

    if not selective_df.empty:
        selective_df = selective_df.sort_values(["dataset_slug", "model_name", "method"]).reset_index(drop=True)
    if not curves_df.empty:
        curves_df = curves_df.sort_values(["dataset_slug", "model_name", "method", "coverage"]).reset_index(drop=True)
    if not thresholds_df.empty:
        thresholds_df = thresholds_df.sort_values(
            ["dataset_slug", "model_name", "method", "selection_type", "target_value"]
        ).reset_index(drop=True)
    if not classwise_df.empty:
        classwise_df = classwise_df.sort_values(
            ["dataset_slug", "model_name", "method", "selection_type", "target_value", "class_id"]
        ).reset_index(drop=True)

    selective_table_path = task_dir / "selective_evaluation_tables.parquet"
    curves_path = task_dir / "coverage_risk_curves.parquet"
    classwise_path = task_dir / "classwise_retention_tables.parquet"
    schema_path = task_dir / "artifact_schema_summary.csv"

    outputs_info = {
        "selective_evaluation_tables": save_dataframe(
            selective_df, selective_table_path, "selective_evaluation_tables.csv"
        ),
        "coverage_risk_curves": save_dataframe(curves_df, curves_path, "coverage_risk_curves.csv"),
        "classwise_retention_tables": save_dataframe(
            classwise_df, classwise_path, "classwise_retention_tables.csv"
        ),
    }
    schema_df.to_csv(schema_path, index=False)
    write_json(task_dir / "threshold_selection_results.json", thresholds_df.to_dict(orient="records"))

    results["completed_pairs"] = completed_pairs
    results["successful_method_runs"] = int(len(selective_df))
    results["failed_method_runs"] = int(len(results["errors"]))
    results["outputs"] = outputs_info
    results["artifact_schema_summary_path"] = str(schema_path)
    results["threshold_selection_results_path"] = str(task_dir / "threshold_selection_results.json")
    results["available_metric_prefix_columns"] = (
        discover_columns_by_prefix(selective_df.columns.tolist(), ["risk_at_cov_", "coverage_at_risk_", "threshold_"])
        if not selective_df.empty
        else {}
    )

    if not selective_df.empty:
        aggregate = (
            selective_df.groupby("method", dropna=False)
            .agg(
                n_runs=("method", "size"),
                mean_overall_accuracy=("overall_accuracy", "mean"),
                mean_macro_f1=("macro_f1", "mean"),
                mean_aurc=("aurc", "mean"),
            )
            .reset_index()
        )
        results["method_summary"] = aggregate.to_dict(orient="records")

        key_cols = ["dataset_slug", "model_name", "model_family", "method", "aurc", "overall_accuracy", "macro_f1"]
        summary_subset = selective_df[[col for col in key_cols if col in selective_df.columns]].copy()
        raw_df = summary_subset[summary_subset["method"] == "raw_max_probability"].rename(
            columns={
                "aurc": "raw_aurc",
                "overall_accuracy": "raw_overall_accuracy",
                "macro_f1": "raw_macro_f1",
            }
        )
        merged = summary_subset.merge(
            raw_df[
                [col for col in ["dataset_slug", "model_name", "raw_aurc", "raw_overall_accuracy", "raw_macro_f1"] if col in raw_df.columns]
            ],
            on=["dataset_slug", "model_name"],
            how="left",
            suffixes=("", "_rawref"),
        )
        if "aurc" in merged.columns and "raw_aurc" in merged.columns:
            merged["delta_aurc_vs_raw"] = merged["aurc"] - merged["raw_aurc"]
        if "overall_accuracy" in merged.columns and "raw_overall_accuracy" in merged.columns:
            merged["delta_accuracy_vs_raw"] = merged["overall_accuracy"] - merged["raw_overall_accuracy"]
        results["relative_to_raw_summary"] = (
            merged.groupby("method", dropna=False)[
                [col for col in merged.columns if col.startswith("delta_")]
            ]
            .mean(numeric_only=True)
            .reset_index()
            .to_dict(orient="records")
        )

    results["status"] = "ok" if not results["errors"] else "partial_ok"
    write_json(task_dir / "results.json", results)
    safe_print(
        f"Finished with status={results['status']} completed_pairs={completed_pairs} method_runs={len(selective_df)}"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        safe_print("Interrupted")
        raise
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(error_payload["error"])
        raise