import os as __ara_os
import sys as __ara_sys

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
import pickle
import sys
import time
import traceback
import warnings
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from sklearn.datasets import fetch_openml
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, log_loss


_PRINT_ENABLED = True
COVERAGE_TARGETS = [0.60, 0.70, 0.80, 0.90, 0.95]
DEFAULT_SEEDS = [42]
ECE_BINS = 15
LOGREG_MAX_ITER = 2000
HGBT_MAX_ITER = 300
HGBT_LEARNING_RATE = 0.1
HGBT_MAX_LEAF_NODES = 31
MIN_SUCCESS_RATE = 0.90
MODEL_NAMES = ["logistic_regression", "hist_gradient_boosting"]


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


def find_project_root(script_path: Path) -> Path:
    resolved = script_path.resolve()
    for parent in resolved.parents:
        if parent.name == "projects":
            return parent.parent
    return resolved.parent


SCRIPT_PATH = Path(__file__).resolve()
SCRIPT_DIR = SCRIPT_PATH.parent
PROJECT_ROOT = find_project_root(SCRIPT_PATH)
TASK01_DIR = SCRIPT_DIR.parent / "task_01"
TASK01_OUTPUT_CANDIDATES = [
    TASK01_DIR / "benchmark_outputs",
    TASK01_DIR / "outputs",
]

RESULTS_PATH = SCRIPT_DIR / "results.json"
RUN_OUTPUTS_DIR = SCRIPT_DIR / "outputs"
MODELS_DIR = RUN_OUTPUTS_DIR / "models"
PREDICTIONS_DIR = RUN_OUTPUTS_DIR / "predictions"
SCORES_DIR = RUN_OUTPUTS_DIR / "scores"
METRICS_DIR = RUN_OUTPUTS_DIR / "metrics"


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def ensure_output_dirs() -> None:
    for path in [RUN_OUTPUTS_DIR, MODELS_DIR, PREDICTIONS_DIR, SCORES_DIR, METRICS_DIR]:
        ensure_dir(path)


def to_jsonable(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(v) for v in value]
    if isinstance(value, np.ndarray):
        return to_jsonable(value.tolist())
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        value = float(value)
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
    return value


def write_json(path: Path, payload: Any) -> None:
    ensure_dir(path.parent)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(to_jsonable(payload), handle, indent=2, ensure_ascii=False)


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def find_task01_output_dir() -> Path:
    for candidate in TASK01_OUTPUT_CANDIDATES:
        if (candidate / "manifest.json").exists():
            return candidate
    checked = ", ".join(str(p / "manifest.json") for p in TASK01_OUTPUT_CANDIDATES)
    raise FileNotFoundError(f"Could not find task_01 manifest.json in any expected location: {checked}")


TASK01_OUTPUT_DIR = find_task01_output_dir()


def resolve_task01_artifact(rel_path: str) -> Path:
    rel = Path(rel_path)
    if rel.is_absolute():
        return rel
    candidates = [
        TASK01_DIR / rel,
        TASK01_OUTPUT_DIR / rel,
    ]
    if rel.parts and rel.parts[0] in {"benchmark_outputs", "outputs"}:
        candidates.append(TASK01_DIR / Path(*rel.parts[1:]))
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return TASK01_DIR / rel


def load_manifest() -> List[Dict[str, Any]]:
    manifest_path = TASK01_OUTPUT_DIR / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing manifest.json at {manifest_path}")
    manifest = load_json(manifest_path)
    if not isinstance(manifest, list):
        raise ValueError(f"Expected manifest.json to contain a list, got {type(manifest).__name__}")
    return manifest


def get_seeds() -> List[int]:
    raw = os.environ.get("ARA_SEEDS", "").strip()
    if not raw:
        return list(DEFAULT_SEEDS)
    seeds: List[int] = []
    for token in raw.split(","):
        token = token.strip()
        if token:
            seeds.append(int(token))
    return seeds or list(DEFAULT_SEEDS)


def normalize_label_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (np.bool_, bool)):
        return "true" if bool(value) else "false"
    if isinstance(value, (np.integer, int)):
        return str(int(value))
    if isinstance(value, (np.floating, float)):
        numeric = float(value)
        if numeric.is_integer():
            return str(int(numeric))
        return format(numeric, "g")
    text = str(value).strip()
    lowered = text.lower()
    if lowered in {"true", "false"}:
        return lowered
    if lowered in {"nan", "none", "<na>", ""}:
        return ""
    return lowered


def make_label_mapping(entry: Dict[str, Any], assignments: pd.DataFrame) -> Tuple[List[str], Dict[str, int]]:
    raw_labels = entry.get("class_labels")
    if not raw_labels:
        raw_labels = sorted(assignments["target"].astype(str).unique().tolist())
    class_labels = [str(label) for label in raw_labels]
    label_to_index: Dict[str, int] = {}
    for idx, label in enumerate(class_labels):
        normalized = normalize_label_text(label)
        if normalized and normalized not in label_to_index:
            label_to_index[normalized] = idx
        exact = str(label).strip()
        if exact and exact not in label_to_index:
            label_to_index[exact] = idx
    return class_labels, label_to_index


def encode_targets(targets: Sequence[Any], label_to_index: Dict[str, int]) -> np.ndarray:
    encoded: List[int] = []
    for value in targets:
        normalized = normalize_label_text(value)
        exact = str(value).strip()
        if normalized in label_to_index:
            encoded.append(label_to_index[normalized])
        elif exact in label_to_index:
            encoded.append(label_to_index[exact])
        else:
            raise ValueError(f"Encountered unknown target label {value!r}")
    return np.asarray(encoded, dtype=np.int64)


def load_split_assignments(entry: Dict[str, Any]) -> pd.DataFrame:
    rel_path = entry["artifacts"]["assignments_csv"]
    path = resolve_task01_artifact(rel_path)
    if not path.exists():
        raise FileNotFoundError(f"Missing split assignments at {path}")
    assignments = pd.read_csv(
        path,
        dtype={"row_id": "int64", "target": "string", "split": "string"},
        keep_default_na=False,
    )
    required = {"row_id", "target", "split"}
    missing = required.difference(assignments.columns)
    if missing:
        raise ValueError(f"Split assignments missing required columns {sorted(missing)} at {path}")
    assignments["target"] = assignments["target"].astype(str)
    assignments["split"] = assignments["split"].astype(str)
    assignments = assignments.sort_values("row_id").reset_index(drop=True)
    return assignments


def load_preprocessing_config(entry: Dict[str, Any]) -> Dict[str, Any]:
    rel_path = entry["artifacts"]["preprocessing_config_json"]
    path = resolve_task01_artifact(rel_path)
    if not path.exists():
        raise FileNotFoundError(f"Missing preprocessing config at {path}")
    config = load_json(path)
    if not isinstance(config, dict):
        raise ValueError(f"Invalid preprocessing config at {path}")
    return config


def try_fetch_bunch(entry: Dict[str, Any]) -> Any:
    errors: List[str] = []
    data_id = entry.get("data_id")
    dataset_name = entry.get("dataset_name")
    if data_id is not None:
        try:
            return fetch_openml(data_id=int(data_id), as_frame=True)
        except Exception as exc:
            errors.append(f"data_id={data_id}: {exc}")
    if dataset_name:
        try:
            return fetch_openml(name=str(dataset_name), as_frame=True)
        except Exception as exc:
            errors.append(f"name={dataset_name}: {exc}")
    raise RuntimeError(" | ".join(errors) if errors else "No valid OpenML fetch parameters")


def extract_frame_and_target(bunch: Any, requested_target_name: Optional[str] = None) -> Tuple[pd.DataFrame, str]:
    frame = getattr(bunch, "frame", None)
    data = getattr(bunch, "data", None)
    target_names = getattr(bunch, "target_names", None)
    feature_names = list(getattr(bunch, "feature_names", []) or [])
    details = getattr(bunch, "details", {}) or {}
    default_target_attribute = details.get("default_target_attribute")

    if frame is not None and isinstance(frame, pd.DataFrame):
        if requested_target_name and requested_target_name in frame.columns:
            return frame.drop(columns=[requested_target_name]).copy(), str(requested_target_name)

        if target_names:
            if isinstance(target_names, str):
                target_name = target_names
            elif isinstance(target_names, (list, tuple)) and len(target_names) == 1:
                target_name = str(target_names[0])
            else:
                target_name = None
            if target_name and target_name in frame.columns:
                return frame.drop(columns=[target_name]).copy(), str(target_name)

        if default_target_attribute and default_target_attribute in frame.columns:
            return frame.drop(columns=[default_target_attribute]).copy(), str(default_target_attribute)

        if requested_target_name and requested_target_name not in frame.columns:
            return frame.copy(), str(requested_target_name)

    if data is None:
        raise ValueError("OpenML dataset did not include usable feature payloads")

    if isinstance(data, pd.DataFrame):
        X = data.copy()
    else:
        X = pd.DataFrame(data, columns=feature_names if feature_names else None)

    target_name = requested_target_name or default_target_attribute or "target"
    return X, str(target_name)


def fetch_feature_frame(entry: Dict[str, Any]) -> pd.DataFrame:
    bunch = try_fetch_bunch(entry)
    requested_target_name = entry.get("target_name")
    X, _ = extract_frame_and_target(bunch, requested_target_name=requested_target_name)
    return X.reset_index(drop=True)


class DeterministicPreprocessor:
    def __init__(self, config: Dict[str, Any]) -> None:
        self.config = config
        self.numeric_cfg = config.get("numeric", {}) or {}
        self.categorical_cfg = config.get("categorical", {}) or {}
        self.numeric_cols = list(self.numeric_cfg.get("columns", []) or [])
        self.categorical_cols = list(self.categorical_cfg.get("columns", []) or [])
        self.numeric_stats = self.numeric_cfg.get("stats", {}) or {}
        self.categorical_stats = self.categorical_cfg.get("stats", {}) or {}
        self.standardize = bool(self.numeric_cfg.get("standardize", True))
        self.feature_names = self._build_feature_names()

    def _build_feature_names(self) -> List[str]:
        feature_names: List[str] = []
        for col in self.numeric_cols:
            feature_names.append(str(col))
        for col in self.categorical_cols:
            stats = self.categorical_stats.get(col, {}) or {}
            for category in stats.get("categories", []) or []:
                feature_names.append(f"{col}=={category}")
        return feature_names

    def transform(self, frame: pd.DataFrame) -> np.ndarray:
        n_rows = len(frame)
        blocks: List[np.ndarray] = []

        if self.numeric_cols:
            numeric_block = np.zeros((n_rows, len(self.numeric_cols)), dtype=np.float32)
            for idx, col in enumerate(self.numeric_cols):
                stats = self.numeric_stats.get(col, {}) or {}
                impute_value = float(stats.get("impute_value", 0.0))
                mean = float(stats.get("mean", impute_value))
                scale = float(stats.get("scale", 1.0))
                safe_scale = scale if abs(scale) > 1e-12 else 1.0
                if col in frame.columns:
                    series = pd.to_numeric(frame[col], errors="coerce")
                else:
                    series = pd.Series(np.nan, index=frame.index, dtype="float64")
                values = series.fillna(impute_value).to_numpy(dtype=np.float32, copy=False)
                if self.standardize:
                    values = (values - np.float32(mean)) / np.float32(safe_scale)
                numeric_block[:, idx] = values
            blocks.append(numeric_block)

        if self.categorical_cols:
            cat_parts: List[np.ndarray] = []
            for col in self.categorical_cols:
                stats = self.categorical_stats.get(col, {}) or {}
                impute_value = str(stats.get("impute_value", "__missing__"))
                categories = [str(v) for v in stats.get("categories", []) or []]
                if not categories:
                    continue
                if col in frame.columns:
                    series = frame[col]
                else:
                    series = pd.Series([None] * n_rows, index=frame.index, dtype="object")
                values = series.astype("object")
                values = values.where(~pd.isna(values), impute_value).astype(str).to_numpy()
                block = np.zeros((n_rows, len(categories)), dtype=np.float32)
                for idx, category in enumerate(categories):
                    block[:, idx] = (values == category).astype(np.float32, copy=False)
                cat_parts.append(block)
            if cat_parts:
                blocks.append(np.concatenate(cat_parts, axis=1))

        if not blocks:
            return np.zeros((n_rows, 0), dtype=np.float32)
        return np.concatenate(blocks, axis=1)


def subset_split(
    X_all: pd.DataFrame,
    assignments: pd.DataFrame,
    split_name: str,
    label_to_index: Dict[str, int],
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, pd.DataFrame]:
    split_df = assignments[assignments["split"] == split_name].copy()
    if split_df.empty:
        raise ValueError(f"No rows for split={split_name}")
    row_ids = split_df["row_id"].to_numpy(dtype=np.int64, copy=False)
    if row_ids.min() < 0 or row_ids.max() >= len(X_all):
        raise IndexError(f"Row ids for split={split_name} are out of bounds for feature matrix of size {len(X_all)}")
    X_split = X_all.iloc[row_ids].reset_index(drop=True)
    y_text = split_df["target"].astype(str).to_numpy()
    y_encoded = encode_targets(y_text, label_to_index)
    return row_ids, y_text, y_encoded, X_split


def normalize_probabilities(probs: np.ndarray) -> np.ndarray:
    probs = np.asarray(probs, dtype=np.float64)
    if probs.ndim != 2:
        raise ValueError(f"Expected 2D probability array, got shape {probs.shape}")
    probs = np.clip(probs, 1e-12, 1.0)
    row_sums = probs.sum(axis=1, keepdims=True)
    row_sums = np.where(row_sums <= 0.0, 1.0, row_sums)
    return probs / row_sums


def align_probabilities(probs: np.ndarray, model_classes: Sequence[Any], n_classes: int) -> np.ndarray:
    probs = np.asarray(probs, dtype=np.float64)
    if probs.ndim != 2:
        raise ValueError(f"Expected 2D probability array, got shape {probs.shape}")
    if len(model_classes) == n_classes:
        return normalize_probabilities(probs)
    aligned = np.full((probs.shape[0], n_classes), 1e-12, dtype=np.float64)
    for source_idx, cls in enumerate(model_classes):
        target_idx = int(cls)
        if target_idx < 0 or target_idx >= n_classes:
            raise ValueError(f"Model class index out of range: {target_idx}")
        aligned[:, target_idx] = probs[:, source_idx]
    return normalize_probabilities(aligned)


def top1_margin_scores(probs: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    probs = normalize_probabilities(probs)
    max_prob = probs.max(axis=1)
    if probs.shape[1] <= 1:
        margin = max_prob.copy()
    else:
        top2 = np.sort(probs, axis=1)[:, -2:]
        margin = top2[:, 1] - top2[:, 0]
    return max_prob, margin


def multiclass_brier_score(y_true: np.ndarray, probs: np.ndarray) -> float:
    probs = normalize_probabilities(probs)
    one_hot = np.zeros_like(probs)
    one_hot[np.arange(len(y_true)), y_true] = 1.0
    return float(np.mean(np.sum((probs - one_hot) ** 2, axis=1)))


def expected_calibration_error(y_true: np.ndarray, probs: np.ndarray, n_bins: int = ECE_BINS) -> float:
    probs = normalize_probabilities(probs)
    confidences = probs.max(axis=1)
    predictions = probs.argmax(axis=1)
    correctness = (predictions == y_true).astype(np.float64)
    bin_edges = np.linspace(0.0, 1.0, n_bins + 1)
    if len(y_true) == 0:
        return 0.0
    ece = 0.0
    for idx in range(n_bins):
        left = bin_edges[idx]
        right = bin_edges[idx + 1]
        if idx == n_bins - 1:
            mask = (confidences >= left) & (confidences <= right)
        else:
            mask = (confidences >= left) & (confidences < right)
        if not np.any(mask):
            continue
        avg_conf = float(np.mean(confidences[mask]))
        avg_acc = float(np.mean(correctness[mask]))
        ece += (np.sum(mask) / len(y_true)) * abs(avg_acc - avg_conf)
    return float(ece)


def aurc_from_scores(correct: np.ndarray, scores: np.ndarray) -> float:
    if len(correct) == 0:
        return 0.0
    order = np.argsort(-scores, kind="mergesort")
    sorted_correct = correct[order].astype(np.float64)
    sorted_errors = 1.0 - sorted_correct
    cumulative_errors = np.cumsum(sorted_errors)
    ranks = np.arange(1, len(sorted_errors) + 1, dtype=np.float64)
    risks = cumulative_errors / ranks
    return float(np.mean(risks))


def threshold_for_target_coverage(scores: np.ndarray, target_coverage: float) -> float:
    scores = np.asarray(scores, dtype=np.float64)
    n = len(scores)
    if n == 0:
        return float("nan")
    k = int(math.ceil(float(target_coverage) * n))
    k = min(max(k, 1), n)
    ordered = np.sort(scores)[::-1]
    return float(ordered[k - 1])


def selective_metrics_from_threshold(correct: np.ndarray, scores: np.ndarray, threshold: float) -> Dict[str, Optional[float]]:
    accepted = scores >= threshold
    coverage = float(np.mean(accepted)) if len(scores) else 0.0
    accepted_count = int(np.sum(accepted))
    if accepted_count == 0:
        return {"coverage": coverage, "accepted_count": accepted_count, "selective_risk": None}
    risk = float(1.0 - np.mean(correct[accepted]))
    return {"coverage": coverage, "accepted_count": accepted_count, "selective_risk": risk}


def full_metrics(y_true: np.ndarray, probs: np.ndarray) -> Dict[str, float]:
    probs = normalize_probabilities(probs)
    preds = probs.argmax(axis=1)
    return {
        "accuracy": float(accuracy_score(y_true, preds)),
        "nll": float(log_loss(y_true, probs, labels=list(range(probs.shape[1])))),
        "ece": expected_calibration_error(y_true, probs, n_bins=ECE_BINS),
        "brier": multiclass_brier_score(y_true, probs),
    }


def make_model(model_name: str, seed: int) -> Any:
    if model_name == "logistic_regression":
        return LogisticRegression(
            max_iter=LOGREG_MAX_ITER,
            solver="lbfgs",
            random_state=seed,
        )
    if model_name == "hist_gradient_boosting":
        return HistGradientBoostingClassifier(
            learning_rate=HGBT_LEARNING_RATE,
            max_iter=HGBT_MAX_ITER,
            max_leaf_nodes=HGBT_MAX_LEAF_NODES,
            early_stopping=True,
            random_state=seed,
        )
    raise ValueError(f"Unknown model name: {model_name}")


def prediction_tables(
    row_ids: np.ndarray,
    y_true_text: np.ndarray,
    y_true: np.ndarray,
    class_labels: List[str],
    probs: np.ndarray,
) -> Tuple[pd.DataFrame, pd.DataFrame, np.ndarray, np.ndarray]:
    probs = normalize_probabilities(probs)
    pred_idx = probs.argmax(axis=1)
    pred_labels = np.asarray([class_labels[idx] for idx in pred_idx], dtype=object)
    correct = (pred_idx == y_true).astype(np.int64)
    max_prob, margin = top1_margin_scores(probs)

    pred_df = pd.DataFrame(
        {
            "row_id": row_ids,
            "target": y_true_text,
            "target_index": y_true,
            "predicted_label": pred_labels,
            "predicted_index": pred_idx,
            "correct": correct,
        }
    )
    for class_idx, label in enumerate(class_labels):
        pred_df[f"prob__{label}"] = probs[:, class_idx]

    score_df = pd.DataFrame(
        {
            "row_id": row_ids,
            "target": y_true_text,
            "target_index": y_true,
            "predicted_label": pred_labels,
            "predicted_index": pred_idx,
            "correct": correct,
            "max_probability": max_prob,
            "margin": margin,
        }
    )
    return pred_df, score_df, pred_idx, correct.astype(np.float64)


def evaluate_selective(
    split_name: str,
    y_true: np.ndarray,
    probs: np.ndarray,
    correct: np.ndarray,
    thresholds: Optional[Dict[str, Dict[str, float]]] = None,
) -> Dict[str, Any]:
    metrics = full_metrics(y_true, probs)
    max_prob, margin = top1_margin_scores(probs)
    score_map = {"max_probability": max_prob, "margin": margin}

    selective: Dict[str, Any] = {}
    for score_name, scores in score_map.items():
        score_entry: Dict[str, Any] = {"aurc": aurc_from_scores(correct=correct, scores=scores), "targets": {}}
        for target in COVERAGE_TARGETS:
            target_key = f"{int(round(target * 100)):02d}"
            if split_name == "validation" or thresholds is None:
                threshold = threshold_for_target_coverage(scores, target)
            else:
                threshold = float(thresholds[score_name][target_key])
            score_entry["targets"][target_key] = {
                "target_coverage": target,
                "threshold": threshold,
                **selective_metrics_from_threshold(correct=correct, scores=scores, threshold=threshold),
            }
        selective[score_name] = score_entry

    return {**metrics, "selective": selective}


def derive_validation_thresholds(probs: np.ndarray) -> Dict[str, Dict[str, float]]:
    max_prob, margin = top1_margin_scores(probs)
    thresholds = {"max_probability": {}, "margin": {}}
    for target in COVERAGE_TARGETS:
        target_key = f"{int(round(target * 100)):02d}"
        thresholds["max_probability"][target_key] = threshold_for_target_coverage(max_prob, target)
        thresholds["margin"][target_key] = threshold_for_target_coverage(margin, target)
    return thresholds


def save_model_artifact(dataset_slug: str, model_name: str, seed: int, artifact: Dict[str, Any]) -> str:
    path = MODELS_DIR / dataset_slug / model_name / f"seed_{seed}.pkl"
    ensure_dir(path.parent)
    with path.open("wb") as handle:
        pickle.dump(artifact, handle)
    return str(path.relative_to(SCRIPT_DIR))


def save_prediction_files(
    dataset_slug: str,
    model_name: str,
    seed: int,
    split_name: str,
    pred_df: pd.DataFrame,
    score_df: pd.DataFrame,
) -> Dict[str, str]:
    pred_path = PREDICTIONS_DIR / dataset_slug / model_name / f"seed_{seed}_{split_name}_predictions.csv"
    score_path = SCORES_DIR / dataset_slug / model_name / f"seed_{seed}_{split_name}_scores.csv"
    ensure_dir(pred_path.parent)
    ensure_dir(score_path.parent)
    pred_df.to_csv(pred_path, index=False)
    score_df.to_csv(score_path, index=False)
    return {
        "predictions_csv": str(pred_path.relative_to(SCRIPT_DIR)),
        "scores_csv": str(score_path.relative_to(SCRIPT_DIR)),
    }


def save_metrics_file(dataset_slug: str, model_name: str, seed: int, metrics: Dict[str, Any]) -> str:
    path = METRICS_DIR / dataset_slug / model_name / f"seed_{seed}_metrics.json"
    write_json(path, metrics)
    return str(path.relative_to(SCRIPT_DIR))


def fit_model(model: Any, X_train: np.ndarray, y_train: np.ndarray) -> Any:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=ConvergenceWarning)
        model.fit(X_train, y_train)
    return model


def predict_probabilities(model: Any, X_eval: np.ndarray, n_classes: int) -> np.ndarray:
    raw_probs = model.predict_proba(X_eval)
    model_classes = getattr(model, "classes_", None)
    if model_classes is None:
        raise ValueError(f"Model {type(model).__name__} did not expose classes_ after fitting")
    return align_probabilities(raw_probs, model_classes=model_classes, n_classes=n_classes)


def run_single_model(
    entry: Dict[str, Any],
    preprocessor: DeterministicPreprocessor,
    X_train_df: pd.DataFrame,
    X_val_df: pd.DataFrame,
    X_test_df: pd.DataFrame,
    y_train: np.ndarray,
    y_val: np.ndarray,
    y_test: np.ndarray,
    y_val_text: np.ndarray,
    y_test_text: np.ndarray,
    row_ids_val: np.ndarray,
    row_ids_test: np.ndarray,
    class_labels: List[str],
    model_name: str,
    seed: int,
) -> Dict[str, Any]:
    dataset_slug = str(entry["dataset_slug"])
    safe_print(f"[train] dataset={dataset_slug} model={model_name} seed={seed}")

    X_train = preprocessor.transform(X_train_df)
    X_val = preprocessor.transform(X_val_df)
    X_test = preprocessor.transform(X_test_df)
    n_classes = len(class_labels)

    if X_train.shape[1] == 0:
        raise ValueError("No usable features after preprocessing")

    t0 = time.time()
    model = make_model(model_name, seed)
    model = fit_model(model, X_train, y_train)
    val_probs = predict_probabilities(model, X_val, n_classes=n_classes)
    test_probs = predict_probabilities(model, X_test, n_classes=n_classes)
    train_seconds = time.time() - t0

    val_pred_df, val_score_df, _, val_correct = prediction_tables(
        row_ids=row_ids_val,
        y_true_text=y_val_text,
        y_true=y_val,
        class_labels=class_labels,
        probs=val_probs,
    )
    test_pred_df, test_score_df, _, test_correct = prediction_tables(
        row_ids=row_ids_test,
        y_true_text=y_test_text,
        y_true=y_test,
        class_labels=class_labels,
        probs=test_probs,
    )

    thresholds = derive_validation_thresholds(val_probs)
    validation_metrics = evaluate_selective("validation", y_val, val_probs, val_correct, thresholds=None)
    test_metrics = evaluate_selective("test", y_test, test_probs, test_correct, thresholds=thresholds)

    artifact = {
        "model_name": model_name,
        "seed": seed,
        "dataset_slug": dataset_slug,
        "class_labels": class_labels,
        "feature_names": preprocessor.feature_names,
        "preprocessing_config": preprocessor.config,
        "model": model,
    }
    model_path = save_model_artifact(dataset_slug, model_name, seed, artifact)
    val_paths = save_prediction_files(dataset_slug, model_name, seed, "validation", val_pred_df, val_score_df)
    test_paths = save_prediction_files(dataset_slug, model_name, seed, "test", test_pred_df, test_score_df)

    metrics_payload = {
        "dataset_slug": dataset_slug,
        "dataset_name": entry.get("dataset_name"),
        "data_id": entry.get("data_id"),
        "model_name": model_name,
        "seed": seed,
        "class_count": n_classes,
        "feature_count_after_preprocessing": int(X_train.shape[1]),
        "train_seconds": train_seconds,
        "validation": validation_metrics,
        "test": test_metrics,
        "thresholds": thresholds,
        "artifacts": {
            "model_pickle": model_path,
            "validation_predictions_csv": val_paths["predictions_csv"],
            "validation_scores_csv": val_paths["scores_csv"],
            "test_predictions_csv": test_paths["predictions_csv"],
            "test_scores_csv": test_paths["scores_csv"],
        },
    }
    metrics_path = save_metrics_file(dataset_slug, model_name, seed, metrics_payload)
    metrics_payload["artifacts"]["metrics_json"] = metrics_path
    return metrics_payload


def summarize_results(
    manifest: List[Dict[str, Any]],
    run_records: List[Dict[str, Any]],
    failures: List[Dict[str, Any]],
    seeds: List[int],
    elapsed_seconds: float,
) -> Dict[str, Any]:
    datasets_total = len(manifest)
    expected_runs = datasets_total * len(MODEL_NAMES) * len(seeds)

    summary_by_model: Dict[str, Any] = {}
    for model_name in MODEL_NAMES:
        model_records = [record for record in run_records if record["model_name"] == model_name]
        model_failures = [failure for failure in failures if failure.get("model_name") == model_name]
        successful_datasets = sorted({record["dataset_slug"] for record in model_records})
        summary_by_model[model_name] = {
            "successful_run_count": len(model_records),
            "failed_run_count": len(model_failures),
            "successful_dataset_count": len(successful_datasets),
            "dataset_success_rate": (len(successful_datasets) / datasets_total) if datasets_total else 0.0,
        }

    status = "success"
    if failures:
        status = "partial_failure"
    if any(summary_by_model[name]["dataset_success_rate"] < MIN_SUCCESS_RATE for name in MODEL_NAMES):
        status = "partial_failure"

    return {
        "status": status,
        "project_root": str(PROJECT_ROOT),
        "script_dir": str(SCRIPT_DIR),
        "task01_dir": str(TASK01_DIR),
        "task01_output_dir": str(TASK01_OUTPUT_DIR),
        "coverage_targets": COVERAGE_TARGETS,
        "seeds": seeds,
        "elapsed_seconds": elapsed_seconds,
        "datasets_total": datasets_total,
        "expected_run_count": expected_runs,
        "successful_run_count": len(run_records),
        "failed_run_count": len(failures),
        "summary_by_model": summary_by_model,
        "successful_runs": run_records,
        "failures": failures,
    }


def main() -> int:
    start_time = time.time()
    ensure_output_dirs()
    seeds = get_seeds()

    safe_print(f"[setup] script_dir={SCRIPT_DIR}")
    safe_print(f"[setup] task01_dir={TASK01_DIR}")
    safe_print(f"[setup] task01_output_dir={TASK01_OUTPUT_DIR}")
    safe_print(f"[setup] project_root={PROJECT_ROOT}")
    safe_print(f"[setup] seeds={seeds}")
    safe_print(f"[setup] coverage_targets={COVERAGE_TARGETS}")

    manifest = load_manifest()
    run_records: List[Dict[str, Any]] = []
    failures: List[Dict[str, Any]] = []

    for entry in manifest:
        dataset_slug = str(entry.get("dataset_slug", "unknown"))
        safe_print(f"[dataset] loading {dataset_slug}")
        try:
            X_all = fetch_feature_frame(entry)
            assignments = load_split_assignments(entry)
            preproc_config = load_preprocessing_config(entry)
            class_labels, label_to_index = make_label_mapping(entry, assignments)

            if len(X_all) != len(assignments):
                raise ValueError(
                    f"Row count mismatch for {dataset_slug}: features={len(X_all)} assignments={len(assignments)}"
                )

            _, _, y_train, X_train_df = subset_split(X_all, assignments, "train", label_to_index)
            row_ids_val, y_val_text, y_val, X_val_df = subset_split(X_all, assignments, "validation", label_to_index)
            row_ids_test, y_test_text, y_test, X_test_df = subset_split(X_all, assignments, "test", label_to_index)

            preprocessor = DeterministicPreprocessor(preproc_config)

            for seed in seeds:
                for model_name in MODEL_NAMES:
                    try:
                        record = run_single_model(
                            entry=entry,
                            preprocessor=preprocessor,
                            X_train_df=X_train_df,
                            X_val_df=X_val_df,
                            X_test_df=X_test_df,
                            y_train=y_train,
                            y_val=y_val,
                            y_test=y_test,
                            y_val_text=y_val_text,
                            y_test_text=y_test_text,
                            row_ids_val=row_ids_val,
                            row_ids_test=row_ids_test,
                            class_labels=class_labels,
                            model_name=model_name,
                            seed=seed,
                        )
                        run_records.append(record)
                        safe_print(
                            f"[done] dataset={dataset_slug} model={model_name} seed={seed} "
                            f"val_acc={record['validation']['accuracy']:.4f} "
                            f"test_acc={record['test']['accuracy']:.4f}"
                        )
                    except Exception as exc:
                        failure = {
                            "dataset_slug": dataset_slug,
                            "dataset_name": entry.get("dataset_name"),
                            "model_name": model_name,
                            "seed": seed,
                            "error": str(exc),
                            "traceback": traceback.format_exc(),
                        }
                        failures.append(failure)
                        safe_print(f"[error] dataset={dataset_slug} model={model_name} seed={seed}: {exc}")
        except Exception as exc:
            for seed in seeds:
                for model_name in MODEL_NAMES:
                    failures.append(
                        {
                            "dataset_slug": dataset_slug,
                            "dataset_name": entry.get("dataset_name"),
                            "model_name": model_name,
                            "seed": seed,
                            "error": str(exc),
                            "traceback": traceback.format_exc(),
                        }
                    )
            safe_print(f"[error] dataset={dataset_slug}: {exc}")

    elapsed_seconds = time.time() - start_time
    results = summarize_results(
        manifest=manifest,
        run_records=run_records,
        failures=failures,
        seeds=seeds,
        elapsed_seconds=elapsed_seconds,
    )
    write_json(RESULTS_PATH, results)

    safe_print(
        f"[summary] status={results['status']} "
        f"successful_runs={results['successful_run_count']} "
        f"failed_runs={results['failed_run_count']} "
        f"elapsed_seconds={elapsed_seconds:.2f}"
    )
    for model_name, model_summary in results["summary_by_model"].items():
        safe_print(
            f"[summary] model={model_name} "
            f"successful_datasets={model_summary['successful_dataset_count']}/{results['datasets_total']} "
            f"dataset_success_rate={model_summary['dataset_success_rate']:.3f}"
        )

    return 0 if results["status"] == "success" else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        failure_payload = {
            "status": "error",
            "error": str(exc),
            "traceback": traceback.format_exc(),
            "script_dir": str(SCRIPT_DIR),
            "task01_dir": str(TASK01_DIR),
            "task01_output_dir": str(TASK01_OUTPUT_DIR),
        }
        try:
            write_json(RESULTS_PATH, failure_payload)
        except Exception:
            pass
        safe_print(f"[fatal] {exc}")
        raise SystemExit(1)