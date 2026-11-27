#!/usr/bin/env python3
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


from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve()
SCRIPT_DIR = SCRIPT_PATH.parent
TMP_DIR = SCRIPT_DIR / ".tmp"
TMP_DIR.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("TMPDIR", str(TMP_DIR))
os.environ.setdefault("TEMP", str(TMP_DIR))
os.environ.setdefault("TMP", str(TMP_DIR))

import json
import math
import random
import time
import traceback
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from accelerate import Accelerator
from sklearn.datasets import fetch_openml
from sklearn.metrics import accuracy_score, log_loss


_ORIG_PRINT = print
_PRINT_BROKEN = False
EPS = 1e-12

DEFAULT_ENSEMBLE_SIZE = 3
DEFAULT_MC_PASSES = 20
DEFAULT_BATCH_SIZE = 2048
DEFAULT_MAX_DATASETS = 5
DEFAULT_COVERAGE_TARGETS = [0.60, 0.70, 0.80, 0.90, 0.95]
DEFAULT_REFERENCE_SEED = 42


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_BROKEN
    if _PRINT_BROKEN:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        _ORIG_PRINT(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_BROKEN = True
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_BROKEN = True
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    return int(raw) if raw else default


def env_float_list(name: str, default: Sequence[float]) -> List[float]:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return list(default)
    values: List[float] = []
    for token in raw.split(","):
        token = token.strip()
        if token:
            values.append(float(token))
    return values or list(default)


def env_str_list(name: str, default: Sequence[str]) -> List[str]:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return list(default)
    values = [token.strip() for token in raw.split(",") if token.strip()]
    return values or list(default)


ENSEMBLE_SIZE = max(1, env_int("ARA_ENSEMBLE_SIZE", DEFAULT_ENSEMBLE_SIZE))
MC_PASSES = max(2, env_int("ARA_MC_PASSES", DEFAULT_MC_PASSES))
BATCH_SIZE = max(32, env_int("ARA_BATCH_SIZE", DEFAULT_BATCH_SIZE))
MAX_DATASETS = max(1, env_int("ARA_MAX_DATASETS", DEFAULT_MAX_DATASETS))
REFERENCE_SEED = env_int("ARA_REFERENCE_SEED", DEFAULT_REFERENCE_SEED)
COVERAGE_TARGETS = env_float_list("ARA_COVERAGE_TARGETS", DEFAULT_COVERAGE_TARGETS)
DATASET_FILTER = set(env_str_list("ARA_DATASET_FILTER", []))
SEED_FILTER = env_str_list("ARA_ENSEMBLE_SEEDS", [])


def find_project_root(script_path: Path) -> Path:
    resolved = script_path.resolve()
    parts = resolved.parts
    if "projects" in parts:
        idx = parts.index("projects")
        if idx > 0:
            return Path(*parts[:idx])
    return resolved.parent


PROJECT_ROOT = find_project_root(SCRIPT_PATH)
EXP_DIR = SCRIPT_DIR.parent
TASK01_DIR = EXP_DIR / "task_01"
TASK02_DIR = EXP_DIR / "task_02"
TASK03_DIR = EXP_DIR / "task_03"

TASK01_OUTPUT_CANDIDATES = [
    TASK01_DIR / "benchmark_outputs",
    TASK01_DIR / "outputs",
]

OUTPUT_DIR = SCRIPT_DIR / "outputs"
ENSEMBLE_DIR = OUTPUT_DIR / "ensemble_predictions"
MC_DROPOUT_DIR = OUTPUT_DIR / "mc_dropout"
CONFORMAL_DIR = OUTPUT_DIR / "conformal"
TABLES_DIR = OUTPUT_DIR / "tables"
RESULTS_PATH = SCRIPT_DIR / "results.json"

for _path in [OUTPUT_DIR, ENSEMBLE_DIR, MC_DROPOUT_DIR, CONFORMAL_DIR, TABLES_DIR]:
    _path.mkdir(parents=True, exist_ok=True)


def to_jsonable(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(v) for v in value]
    if isinstance(value, np.ndarray):
        return to_jsonable(value.tolist())
    if isinstance(value, torch.Tensor):
        return to_jsonable(value.detach().cpu().tolist())
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        value = float(value)
        return value if math.isfinite(value) else None
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    return value


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(to_jsonable(payload), handle, indent=2, ensure_ascii=False)


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def rel_to_script(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(SCRIPT_DIR.resolve()))
    except Exception:
        return str(path)


def choose_mixed_precision() -> str:
    if not torch.cuda.is_available():
        return "no"
    if torch.cuda.is_bf16_supported():
        return "bf16"
    return "fp16"


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def normalize_probabilities(probs: np.ndarray) -> np.ndarray:
    probs = np.asarray(probs, dtype=np.float64)
    if probs.ndim == 1:
        probs = probs[:, None]
    probs = np.clip(probs, EPS, None)
    denom = np.clip(probs.sum(axis=1, keepdims=True), EPS, None)
    return probs / denom


def softmax_np(logits: np.ndarray) -> np.ndarray:
    logits = np.asarray(logits, dtype=np.float64)
    logits = logits - logits.max(axis=1, keepdims=True)
    exp_logits = np.exp(logits)
    return exp_logits / np.clip(exp_logits.sum(axis=1, keepdims=True), EPS, None)


def probs_to_logits(probs: np.ndarray) -> np.ndarray:
    probs = normalize_probabilities(probs)
    log_probs = np.log(np.clip(probs, EPS, 1.0))
    return log_probs - log_probs.mean(axis=1, keepdims=True)


def entropy_np(probs: np.ndarray) -> np.ndarray:
    probs = np.clip(np.asarray(probs, dtype=np.float64), EPS, 1.0)
    return -(probs * np.log(probs)).sum(axis=-1)


def mutual_information_np(samples: np.ndarray) -> np.ndarray:
    samples = np.asarray(samples, dtype=np.float64)
    mean_probs = np.clip(samples.mean(axis=0), EPS, 1.0)
    predictive_entropy = entropy_np(mean_probs)
    expected_entropy = entropy_np(np.clip(samples, EPS, 1.0)).mean(axis=0)
    return predictive_entropy - expected_entropy


def margin_np(probs: np.ndarray) -> np.ndarray:
    probs = normalize_probabilities(probs)
    if probs.shape[1] <= 1:
        return probs[:, 0].astype(np.float64)
    top2 = np.partition(probs, kth=probs.shape[1] - 2, axis=1)[:, -2:]
    top2.sort(axis=1)
    return (top2[:, 1] - top2[:, 0]).astype(np.float64)


def multiclass_brier(y_true: np.ndarray, probs: np.ndarray) -> float:
    y_true = np.asarray(y_true, dtype=np.int64)
    probs = normalize_probabilities(probs)
    one_hot = np.zeros_like(probs, dtype=np.float64)
    one_hot[np.arange(len(y_true)), y_true] = 1.0
    return float(np.mean(np.sum((probs - one_hot) ** 2, axis=1)))


def expected_calibration_error(y_true: np.ndarray, probs: np.ndarray, bins: int = 15) -> float:
    y_true = np.asarray(y_true, dtype=np.int64)
    probs = normalize_probabilities(probs)
    if y_true.size == 0:
        return float("nan")
    confidence = probs.max(axis=1)
    prediction = probs.argmax(axis=1)
    correctness = (prediction == y_true).astype(np.float64)
    edges = np.linspace(0.0, 1.0, bins + 1)
    ece = 0.0
    for i in range(bins):
        left = edges[i]
        right = edges[i + 1]
        if i == bins - 1:
            in_bin = (confidence >= left) & (confidence <= right)
        else:
            in_bin = (confidence >= left) & (confidence < right)
        if not np.any(in_bin):
            continue
        ece += float(in_bin.mean()) * abs(float(correctness[in_bin].mean()) - float(confidence[in_bin].mean()))
    return float(ece)


def compute_aurc(y_true: np.ndarray, probs: np.ndarray, accept_scores: np.ndarray) -> float:
    y_true = np.asarray(y_true, dtype=np.int64)
    probs = normalize_probabilities(probs)
    accept_scores = np.asarray(accept_scores, dtype=np.float64)
    if y_true.size == 0:
        return float("nan")
    order = np.argsort(-accept_scores, kind="mergesort")
    sorted_errors = (probs.argmax(axis=1) != y_true).astype(np.float64)[order]
    accepted = np.arange(1, len(y_true) + 1, dtype=np.float64)
    coverage = accepted / max(1, len(y_true))
    risk = np.cumsum(sorted_errors) / accepted
    if hasattr(np, "trapezoid"):
        return float(np.trapezoid(risk, coverage))
    return float(np.trapz(risk, coverage))


def coverage_threshold(validation_scores: np.ndarray, target_coverage: float) -> float:
    validation_scores = np.asarray(validation_scores, dtype=np.float64)
    if validation_scores.size == 0:
        return float("nan")
    q = float(np.clip(1.0 - float(target_coverage), 0.0, 1.0))
    try:
        return float(np.quantile(validation_scores, q, method="lower"))
    except TypeError:
        return float(np.quantile(validation_scores, q, interpolation="lower"))


def acceptance_from_threshold(scores: np.ndarray, threshold: float) -> np.ndarray:
    return np.asarray(np.asarray(scores, dtype=np.float64) >= float(threshold), dtype=bool)


def metrics_for_acceptance(y_true: np.ndarray, probs: np.ndarray, accept_mask: np.ndarray) -> Dict[str, Any]:
    y_true = np.asarray(y_true, dtype=np.int64)
    probs = normalize_probabilities(probs)
    accept_mask = np.asarray(accept_mask, dtype=bool)
    total = int(accept_mask.size)
    accepted = int(accept_mask.sum())
    coverage = float(accepted / total) if total else float("nan")
    if accepted == 0:
        return {
            "accepted_count": 0,
            "coverage": coverage,
            "selective_accuracy": None,
            "selective_risk": None,
            "nll": None,
            "ece": None,
            "brier": None,
        }
    y_sel = y_true[accept_mask]
    p_sel = probs[accept_mask]
    pred_sel = p_sel.argmax(axis=1)
    return {
        "accepted_count": accepted,
        "coverage": coverage,
        "selective_accuracy": float(np.mean(pred_sel == y_sel)),
        "selective_risk": float(np.mean(pred_sel != y_sel)),
        "nll": float(log_loss(y_sel, p_sel, labels=list(range(p_sel.shape[1])))),
        "ece": expected_calibration_error(y_sel, p_sel),
        "brier": multiclass_brier(y_sel, p_sel),
    }


def selective_evaluation(
    y_val: np.ndarray,
    p_val: np.ndarray,
    val_accept_scores: np.ndarray,
    y_test: np.ndarray,
    p_test: np.ndarray,
    test_accept_scores: np.ndarray,
    coverage_targets: Sequence[float],
) -> Dict[str, Any]:
    summary: Dict[str, Any] = {
        "aurc": compute_aurc(y_test, p_test, test_accept_scores),
        "targets": {},
    }
    for target in coverage_targets:
        threshold = coverage_threshold(val_accept_scores, target)
        accept_mask = acceptance_from_threshold(test_accept_scores, threshold)
        summary["targets"][f"{float(target):.2f}"] = {
            "target_coverage": float(target),
            "threshold": float(threshold),
            **metrics_for_acceptance(y_test, p_test, accept_mask),
        }
    return summary


def prediction_metrics(y_true: np.ndarray, probs: np.ndarray, accept_scores: np.ndarray) -> Dict[str, Any]:
    y_true = np.asarray(y_true, dtype=np.int64)
    probs = normalize_probabilities(probs)
    return {
        "accuracy": float(accuracy_score(y_true, probs.argmax(axis=1))),
        "nll": float(log_loss(y_true, probs, labels=list(range(probs.shape[1])))),
        "ece": expected_calibration_error(y_true, probs),
        "brier": multiclass_brier(y_true, probs),
        "aurc": compute_aurc(y_true, probs, accept_scores),
    }


def find_task01_output_dir() -> Path:
    for candidate in TASK01_OUTPUT_CANDIDATES:
        if (candidate / "manifest.json").exists():
            return candidate
    checked = ", ".join(str(path / "manifest.json") for path in TASK01_OUTPUT_CANDIDATES)
    raise FileNotFoundError(f"Could not find task_01 manifest.json. Checked: {checked}")


TASK01_OUTPUT_DIR = find_task01_output_dir()


def load_manifest() -> List[Dict[str, Any]]:
    manifest_path = TASK01_OUTPUT_DIR / "manifest.json"
    manifest = load_json(manifest_path)
    if not isinstance(manifest, list):
        raise ValueError(f"Expected manifest list at {manifest_path}")
    return [dict(item) for item in manifest]


def load_npz_predictions(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Missing npz prediction file: {path}")
    data = np.load(path, allow_pickle=True)
    payload = {
        "row_ids": np.asarray(data["row_ids"], dtype=np.int64),
        "targets": np.asarray(data["targets"], dtype=np.int64),
        "probabilities": normalize_probabilities(np.asarray(data["probabilities"], dtype=np.float64)),
        "class_names": [str(x) for x in data["class_names"].tolist()] if "class_names" in data.files else None,
    }
    if "logits" in data.files:
        payload["logits"] = np.asarray(data["logits"], dtype=np.float64)
    else:
        payload["logits"] = probs_to_logits(payload["probabilities"])
    return payload


def extract_prob_columns(df: pd.DataFrame) -> List[str]:
    return [col for col in df.columns if col.startswith("prob__")]


def load_csv_predictions(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Missing csv prediction file: {path}")
    df = pd.read_csv(path)
    if "row_id" not in df.columns:
        raise ValueError(f"row_id column missing in {path}")
    prob_cols = extract_prob_columns(df)
    if not prob_cols:
        raise ValueError(f"No probability columns found in {path}")
    if "target_index" not in df.columns:
        raise ValueError(f"target_index column missing in {path}")
    df = df.sort_values("row_id").reset_index(drop=True)
    probabilities = normalize_probabilities(df[prob_cols].to_numpy(dtype=np.float64))
    return {
        "row_ids": df["row_id"].astype(np.int64).to_numpy(),
        "targets": df["target_index"].astype(np.int64).to_numpy(),
        "probabilities": probabilities,
        "class_names": [col.replace("prob__", "", 1) for col in prob_cols],
        "logits": probs_to_logits(probabilities),
    }


def align_prediction_payloads(payloads: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not payloads:
        raise ValueError("No prediction payloads to align.")
    aligned: List[Dict[str, Any]] = []
    base_ids = None
    base_targets = None
    for payload in payloads:
        order = np.argsort(payload["row_ids"], kind="mergesort")
        item = {
            "row_ids": payload["row_ids"][order],
            "targets": payload["targets"][order],
            "probabilities": normalize_probabilities(payload["probabilities"][order]),
            "class_names": payload.get("class_names"),
            "logits": np.asarray(payload["logits"][order], dtype=np.float64),
        }
        if base_ids is None:
            base_ids = item["row_ids"]
            base_targets = item["targets"]
        else:
            if not np.array_equal(base_ids, item["row_ids"]):
                raise ValueError("Prediction files have mismatched row_ids.")
            if not np.array_equal(base_targets, item["targets"]):
                raise ValueError("Prediction files have mismatched targets.")
        aligned.append(item)
    return aligned


def save_npz_payload(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    kwargs = {
        "row_ids": np.asarray(payload["row_ids"], dtype=np.int64),
        "targets": np.asarray(payload["targets"], dtype=np.int64),
        "probabilities": np.asarray(payload["probabilities"], dtype=np.float32),
        "logits": np.asarray(payload["logits"], dtype=np.float32),
    }
    if payload.get("class_names") is not None:
        kwargs["class_names"] = np.asarray(payload["class_names"], dtype=object)
    np.savez_compressed(path, **kwargs)


def get_available_neural_datasets() -> List[str]:
    pred_root = TASK03_DIR / "outputs" / "predictions"
    if not pred_root.exists():
        return []
    datasets: List[str] = []
    for ds_dir in sorted(pred_root.iterdir()):
        model_dir = ds_dir / "tabular_mlp"
        if model_dir.exists() and any(model_dir.glob("seed_*_validation_predictions.npz")):
            datasets.append(ds_dir.name)
    return datasets


def get_available_seed_ids(dataset_slug: str) -> List[int]:
    model_dir = TASK03_DIR / "outputs" / "predictions" / dataset_slug / "tabular_mlp"
    seeds: List[int] = []
    if not model_dir.exists():
        return seeds
    for path in model_dir.glob("seed_*_validation_predictions.npz"):
        stem = path.stem
        parts = stem.split("_")
        if len(parts) >= 3:
            try:
                seeds.append(int(parts[1]))
            except Exception:
                continue
    return sorted(set(seeds))


def choose_ensemble_seeds(dataset_slug: str) -> List[int]:
    available = get_available_seed_ids(dataset_slug)
    if SEED_FILTER:
        wanted = {int(token) for token in SEED_FILTER if token.strip().isdigit()}
        available = [seed for seed in available if seed in wanted]
    if not available:
        raise FileNotFoundError(f"No neural seeds found for dataset {dataset_slug}.")
    return available[:ENSEMBLE_SIZE]


def select_dataset_records(manifest: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    available_neural = set(get_available_neural_datasets())
    selected: List[Dict[str, Any]] = []
    for item in manifest:
        dataset_slug = str(item.get("dataset_slug", ""))
        if DATASET_FILTER and dataset_slug not in DATASET_FILTER:
            continue
        if dataset_slug not in available_neural:
            continue
        logreg_val = TASK02_DIR / "outputs" / "predictions" / dataset_slug / "logistic_regression" / "seed_42_validation_predictions.csv"
        hgb_val = TASK02_DIR / "outputs" / "predictions" / dataset_slug / "hist_gradient_boosting" / "seed_42_validation_predictions.csv"
        ckpt = TASK03_DIR / "outputs" / "models" / dataset_slug / "tabular_mlp" / f"seed_{REFERENCE_SEED}.pt"
        if logreg_val.exists() and hgb_val.exists() and ckpt.exists():
            selected.append(item)
    selected.sort(key=lambda x: str(x.get("dataset_slug", "")))
    return selected[:MAX_DATASETS]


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
        candidates.append(TASK01_OUTPUT_DIR / Path(*rel.parts[1:]))
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return TASK01_OUTPUT_DIR / rel


def load_split_row_ids(dataset_record: Dict[str, Any]) -> Dict[str, np.ndarray]:
    artifacts = dataset_record.get("artifacts", {})
    split_map = {
        "train": artifacts.get("train_csv"),
        "validation": artifacts.get("validation_csv"),
        "test": artifacts.get("test_csv"),
    }
    out: Dict[str, np.ndarray] = {}
    for split, rel_path in split_map.items():
        if not rel_path:
            raise FileNotFoundError(f"Missing {split}_csv artifact for {dataset_record.get('dataset_slug')}")
        path = resolve_task01_artifact(rel_path)
        df = pd.read_csv(path)
        if "row_id" not in df.columns:
            raise ValueError(f"Expected row_id column in {path}")
        out[split] = df["row_id"].astype(np.int64).to_numpy()
    return out


def openml_fetch_dataframe(data_id: int) -> Tuple[pd.DataFrame, pd.Series]:
    try:
        bunch = fetch_openml(data_id=data_id, as_frame=True, parser="auto")
    except TypeError:
        bunch = fetch_openml(data_id=data_id, as_frame=True)
    X = bunch.data
    y = bunch.target
    if not isinstance(X, pd.DataFrame):
        X = pd.DataFrame(X)
    if not isinstance(y, pd.Series):
        y = pd.Series(y, name="target")
    return X.reset_index(drop=True), y.reset_index(drop=True)


def fit_tabular_preprocessor(
    X_train: pd.DataFrame,
) -> Tuple[List[str], List[str], Dict[str, float], Dict[str, Tuple[float, float]], Dict[str, List[str]]]:
    numeric_cols = [col for col in X_train.columns if pd.api.types.is_numeric_dtype(X_train[col])]
    categorical_cols = [col for col in X_train.columns if col not in numeric_cols]
    numeric_impute: Dict[str, float] = {}
    numeric_stats: Dict[str, Tuple[float, float]] = {}
    categories: Dict[str, List[str]] = {}

    for col in numeric_cols:
        series = pd.to_numeric(X_train[col], errors="coerce")
        median = float(series.median()) if series.notna().any() else 0.0
        filled = series.fillna(median)
        mean = float(filled.mean()) if len(filled) else 0.0
        std = float(filled.std(ddof=0)) if len(filled) else 1.0
        if not math.isfinite(std) or std <= 1e-12:
            std = 1.0
        numeric_impute[col] = median
        numeric_stats[col] = (mean, std)

    for col in categorical_cols:
        series = X_train[col].astype("string").fillna("__missing__")
        values = pd.Index(series.astype(str).unique()).sort_values()
        categories[col] = [str(v) for v in values.tolist()]

    return numeric_cols, categorical_cols, numeric_impute, numeric_stats, categories


def transform_tabular(
    X: pd.DataFrame,
    numeric_cols: List[str],
    categorical_cols: List[str],
    numeric_impute: Dict[str, float],
    numeric_stats: Dict[str, Tuple[float, float]],
    categories: Dict[str, List[str]],
) -> np.ndarray:
    parts: List[np.ndarray] = []

    if numeric_cols:
        num_df = pd.DataFrame(index=X.index)
        for col in numeric_cols:
            if col in X.columns:
                series = pd.to_numeric(X[col], errors="coerce")
            else:
                series = pd.Series(np.nan, index=X.index)
            filled = series.fillna(numeric_impute[col]).astype(np.float32)
            mean, std = numeric_stats[col]
            num_df[col] = ((filled - mean) / std).astype(np.float32)
        parts.append(num_df.to_numpy(dtype=np.float32, copy=False))

    if categorical_cols:
        cat_frames: List[pd.DataFrame] = []
        for col in categorical_cols:
            if col in X.columns:
                raw = X[col].astype("string")
            else:
                raw = pd.Series(["__missing__"] * len(X), index=X.index, dtype="string")
            series = raw.fillna("__missing__").astype(str)
            allowed = set(categories[col])
            series = series.where(series.isin(allowed), "__unknown__")
            cats = list(categories[col])
            if "__unknown__" in set(series) and "__unknown__" not in cats:
                cats = cats + ["__unknown__"]
            cat = pd.Categorical(series, categories=cats)
            dummies = pd.get_dummies(cat, prefix=col, dtype=np.float32)
            expected_columns = [f"{col}_{value}" for value in cats]
            dummies = dummies.reindex(columns=expected_columns, fill_value=0.0)
            cat_frames.append(dummies)
        if cat_frames:
            cat_df = pd.concat(cat_frames, axis=1)
            parts.append(cat_df.to_numpy(dtype=np.float32, copy=False))

    if not parts:
        return np.zeros((len(X), 1), dtype=np.float32)
    return np.concatenate(parts, axis=1).astype(np.float32, copy=False)


class TabularMLP(nn.Module):
    def __init__(self, input_dim: int, output_dim: int, hidden_dims: Sequence[int], dropout: float):
        super().__init__()
        dims = [input_dim] + list(hidden_dims)
        layers: List[nn.Module] = []
        for in_dim, out_dim in zip(dims[:-1], dims[1:]):
            layers.append(nn.Linear(in_dim, out_dim))
            layers.append(nn.ReLU())
            layers.append(nn.BatchNorm1d(out_dim))
            layers.append(nn.Dropout(dropout))
        self.backbone = nn.Sequential(*layers)
        self.head = nn.Linear(dims[-1], output_dim)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        if len(self.backbone) > 0:
            x = self.backbone(x)
        return self.head(x)


def load_neural_seed_predictions(dataset_slug: str, split: str, seed: int) -> Dict[str, Any]:
    path = TASK03_DIR / "outputs" / "predictions" / dataset_slug / "tabular_mlp" / f"seed_{seed}_{split}_predictions.npz"
    return load_npz_predictions(path)


def build_ensemble_predictions(dataset_slug: str) -> Dict[str, Any]:
    seeds = choose_ensemble_seeds(dataset_slug)
    val_members = align_prediction_payloads([load_neural_seed_predictions(dataset_slug, "validation", seed) for seed in seeds])
    test_members = align_prediction_payloads([load_neural_seed_predictions(dataset_slug, "test", seed) for seed in seeds])

    val_probs_stack = np.stack([item["probabilities"] for item in val_members], axis=0)
    test_probs_stack = np.stack([item["probabilities"] for item in test_members], axis=0)
    val_logits_stack = np.stack([item["logits"] for item in val_members], axis=0)
    test_logits_stack = np.stack([item["logits"] for item in test_members], axis=0)

    val_probs = normalize_probabilities(val_probs_stack.mean(axis=0))
    test_probs = normalize_probabilities(test_probs_stack.mean(axis=0))
    val_logits = val_logits_stack.mean(axis=0)
    test_logits = test_logits_stack.mean(axis=0)

    val_payload = {
        "row_ids": val_members[0]["row_ids"],
        "targets": val_members[0]["targets"],
        "probabilities": val_probs,
        "class_names": val_members[0]["class_names"],
        "logits": val_logits,
    }
    test_payload = {
        "row_ids": test_members[0]["row_ids"],
        "targets": test_members[0]["targets"],
        "probabilities": test_probs,
        "class_names": test_members[0]["class_names"],
        "logits": test_logits,
    }

    val_path = ENSEMBLE_DIR / f"{dataset_slug}_validation_ensemble.npz"
    test_path = ENSEMBLE_DIR / f"{dataset_slug}_test_ensemble.npz"
    save_npz_payload(val_path, val_payload)
    save_npz_payload(test_path, test_payload)

    val_accept_scores = margin_np(val_probs)
    test_accept_scores = margin_np(test_probs)
    selective = selective_evaluation(
        y_val=val_payload["targets"],
        p_val=val_probs,
        val_accept_scores=val_accept_scores,
        y_test=test_payload["targets"],
        p_test=test_probs,
        test_accept_scores=test_accept_scores,
        coverage_targets=COVERAGE_TARGETS,
    )

    return {
        "seeds": seeds,
        "validation": val_payload,
        "test": test_payload,
        "metrics": prediction_metrics(test_payload["targets"], test_probs, test_accept_scores),
        "selective": selective,
        "artifacts": {
            "validation_predictions_npz": rel_to_script(val_path),
            "test_predictions_npz": rel_to_script(test_path),
            "member_checkpoints": [
                rel_to_script(TASK03_DIR / "outputs" / "models" / dataset_slug / "tabular_mlp" / f"seed_{seed}.pt")
                for seed in seeds
            ],
        },
    }


def load_checkpoint(dataset_slug: str, seed: int) -> Dict[str, Any]:
    path = TASK03_DIR / "outputs" / "models" / dataset_slug / "tabular_mlp" / f"seed_{seed}.pt"
    if not path.exists():
        raise FileNotFoundError(f"Missing checkpoint: {path}")
    checkpoint = torch.load(path, map_location="cpu")
    if not isinstance(checkpoint, dict):
        raise ValueError(f"Unexpected checkpoint format in {path}")
    return checkpoint


def run_model_with_mc_dropout(
    checkpoint: Dict[str, Any],
    features: np.ndarray,
    accelerator: Accelerator,
    mc_passes: int,
    batch_size: int,
) -> np.ndarray:
    input_dim = int(checkpoint["input_dim"])
    output_dim = int(checkpoint["output_dim"])
    hidden_dims = [int(v) for v in checkpoint["hidden_dims"]]
    dropout = float(checkpoint["dropout"])

    model = TabularMLP(input_dim=input_dim, output_dim=output_dim, hidden_dims=hidden_dims, dropout=dropout)
    model.load_state_dict(checkpoint["state_dict"])
    model.eval()
    for module in model.modules():
        if isinstance(module, nn.Dropout):
            module.train()

    dataset = torch.utils.data.TensorDataset(torch.from_numpy(features.astype(np.float32, copy=False)))
    loader = torch.utils.data.DataLoader(
        dataset,
        batch_size=max(1, min(batch_size, len(dataset))),
        shuffle=False,
        drop_last=False,
        pin_memory=torch.cuda.is_available(),
    )
    model, loader = accelerator.prepare(model, loader)

    outputs: List[np.ndarray] = []
    with torch.no_grad():
        for _ in range(mc_passes):
            chunks: List[np.ndarray] = []
            for (xb,) in loader:
                logits = model(xb)
                probs = torch.softmax(logits, dim=1)
                gathered = accelerator.gather_for_metrics(probs).detach().cpu().numpy()
                chunks.append(gathered.astype(np.float32, copy=False))
            outputs.append(np.concatenate(chunks, axis=0))
    return np.stack(outputs, axis=0)


def build_mc_dropout_predictions(dataset_record: Dict[str, Any], reference_seed: int) -> Dict[str, Any]:
    dataset_slug = str(dataset_record["dataset_slug"])
    data_id = int(dataset_record["data_id"])
    checkpoint = load_checkpoint(dataset_slug, reference_seed)
    split_ids = load_split_row_ids(dataset_record)

    X_all, _ = openml_fetch_dataframe(data_id)
    train_df = X_all.iloc[split_ids["train"]].reset_index(drop=True)
    val_df = X_all.iloc[split_ids["validation"]].reset_index(drop=True)
    test_df = X_all.iloc[split_ids["test"]].reset_index(drop=True)

    numeric_cols, categorical_cols, numeric_impute, numeric_stats, categories = fit_tabular_preprocessor(train_df)
    X_val = transform_tabular(val_df, numeric_cols, categorical_cols, numeric_impute, numeric_stats, categories)
    X_test = transform_tabular(test_df, numeric_cols, categorical_cols, numeric_impute, numeric_stats, categories)

    reference_val = load_neural_seed_predictions(dataset_slug, "validation", reference_seed)
    reference_test = load_neural_seed_predictions(dataset_slug, "test", reference_seed)

    accelerator = Accelerator(mixed_precision=choose_mixed_precision(), cpu=not torch.cuda.is_available())
    try:
        mc_val_samples = run_model_with_mc_dropout(checkpoint, X_val, accelerator, MC_PASSES, BATCH_SIZE)
        mc_test_samples = run_model_with_mc_dropout(checkpoint, X_test, accelerator, MC_PASSES, BATCH_SIZE)
    finally:
        try:
            accelerator.free_memory()
        except Exception:
            pass

    val_mean_probs = normalize_probabilities(mc_val_samples.mean(axis=0))
    test_mean_probs = normalize_probabilities(mc_test_samples.mean(axis=0))

    if reference_val["row_ids"].shape[0] != val_mean_probs.shape[0]:
        raise ValueError(f"Validation row mismatch for MC dropout on {dataset_slug}")
    if reference_test["row_ids"].shape[0] != test_mean_probs.shape[0]:
        raise ValueError(f"Test row mismatch for MC dropout on {dataset_slug}")

    val_samples_path = MC_DROPOUT_DIR / f"{dataset_slug}_validation_mc_samples.npz"
    test_samples_path = MC_DROPOUT_DIR / f"{dataset_slug}_test_mc_samples.npz"
    np.savez_compressed(
        val_samples_path,
        row_ids=reference_val["row_ids"],
        targets=reference_val["targets"],
        probabilities=mc_val_samples.astype(np.float32),
        class_names=np.asarray(reference_val["class_names"], dtype=object),
    )
    np.savez_compressed(
        test_samples_path,
        row_ids=reference_test["row_ids"],
        targets=reference_test["targets"],
        probabilities=mc_test_samples.astype(np.float32),
        class_names=np.asarray(reference_test["class_names"], dtype=object),
    )

    val_accept_scores = -mutual_information_np(mc_val_samples)
    test_accept_scores = -mutual_information_np(mc_test_samples)

    selective = selective_evaluation(
        y_val=reference_val["targets"],
        p_val=val_mean_probs,
        val_accept_scores=val_accept_scores,
        y_test=reference_test["targets"],
        p_test=test_mean_probs,
        test_accept_scores=test_accept_scores,
        coverage_targets=COVERAGE_TARGETS,
    )

    summary_path = MC_DROPOUT_DIR / f"{dataset_slug}_mc_summary.json"
    summary_payload = {
        "dataset_slug": dataset_slug,
        "seed": reference_seed,
        "mc_passes": MC_PASSES,
        "validation_mutual_information_mean": float(mutual_information_np(mc_val_samples).mean()),
        "test_mutual_information_mean": float(mutual_information_np(mc_test_samples).mean()),
        "validation_predictive_entropy_mean": float(entropy_np(val_mean_probs).mean()),
        "test_predictive_entropy_mean": float(entropy_np(test_mean_probs).mean()),
    }
    write_json(summary_path, summary_payload)

    return {
        "seed": reference_seed,
        "mc_passes": MC_PASSES,
        "validation": {
            "row_ids": reference_val["row_ids"],
            "targets": reference_val["targets"],
            "probabilities": val_mean_probs,
            "class_names": reference_val["class_names"],
            "logits": probs_to_logits(val_mean_probs),
        },
        "test": {
            "row_ids": reference_test["row_ids"],
            "targets": reference_test["targets"],
            "probabilities": test_mean_probs,
            "class_names": reference_test["class_names"],
            "logits": probs_to_logits(test_mean_probs),
        },
        "metrics": prediction_metrics(reference_test["targets"], test_mean_probs, test_accept_scores),
        "selective": selective,
        "artifacts": {
            "validation_samples_npz": rel_to_script(val_samples_path),
            "test_samples_npz": rel_to_script(test_samples_path),
            "summary_json": rel_to_script(summary_path),
            "checkpoint": rel_to_script(TASK03_DIR / "outputs" / "models" / dataset_slug / "tabular_mlp" / f"seed_{reference_seed}.pt"),
        },
    }


def split_conformal_nonconformity(probs: np.ndarray, y_true: np.ndarray) -> np.ndarray:
    probs = normalize_probabilities(probs)
    y_true = np.asarray(y_true, dtype=np.int64)
    return 1.0 - probs[np.arange(len(y_true)), y_true]


def conformal_quantile(scores: np.ndarray, alpha: float) -> float:
    scores = np.asarray(scores, dtype=np.float64)
    if scores.size == 0:
        return 1.0
    alpha = float(np.clip(alpha, 1e-6, 1.0))
    n = int(scores.size)
    rank = int(np.ceil((n + 1) * (1.0 - alpha))) - 1
    rank = min(max(rank, 0), n - 1)
    return float(np.sort(scores)[rank])


def prediction_set_sizes(probs: np.ndarray, qhat: float) -> np.ndarray:
    probs = normalize_probabilities(probs)
    return ((1.0 - probs) <= qhat).sum(axis=1)


def evaluate_conformal_rejection(
    y_val: np.ndarray,
    p_val: np.ndarray,
    y_test: np.ndarray,
    p_test: np.ndarray,
    coverage_targets: Sequence[float],
) -> Dict[str, Any]:
    y_val = np.asarray(y_val, dtype=np.int64)
    y_test = np.asarray(y_test, dtype=np.int64)
    p_val = normalize_probabilities(p_val)
    p_test = normalize_probabilities(p_test)

    cal_scores = split_conformal_nonconformity(p_val, y_val)
    pred_test = p_test.argmax(axis=1)
    result: Dict[str, Any] = {
        "nonconformity_summary": {
            "mean": float(np.mean(cal_scores)),
            "std": float(np.std(cal_scores)),
            "min": float(np.min(cal_scores)),
            "max": float(np.max(cal_scores)),
        },
        "targets": {},
    }
    for target in coverage_targets:
        alpha = max(1e-6, 1.0 - float(target))
        qhat = conformal_quantile(cal_scores, alpha)
        test_set_sizes = prediction_set_sizes(p_test, qhat)
        accept_mask = test_set_sizes == 1
        accepted = int(accept_mask.sum())
        coverage = float(accept_mask.mean()) if len(accept_mask) else float("nan")
        if accepted > 0:
            selective_accuracy = float(np.mean(pred_test[accept_mask] == y_test[accept_mask]))
            selective_risk = float(np.mean(pred_test[accept_mask] != y_test[accept_mask]))
        else:
            selective_accuracy = None
            selective_risk = None
        result["targets"][f"{float(target):.2f}"] = {
            "target_set_coverage": float(target),
            "alpha": float(alpha),
            "qhat": float(qhat),
            "coverage": coverage,
            "accepted_count": accepted,
            "mean_set_size": float(test_set_sizes.mean()),
            "singleton_fraction": float((test_set_sizes == 1).mean()),
            "selective_accuracy": selective_accuracy,
            "selective_risk": selective_risk,
        }
    return result


def build_conformal_baselines(
    dataset_slug: str,
    ensemble_result: Dict[str, Any],
    mc_dropout_result: Dict[str, Any],
) -> Dict[str, Any]:
    baselines: Dict[str, Dict[str, Any]] = {}

    baselines["logistic_regression"] = {
        "validation": load_csv_predictions(
            TASK02_DIR / "outputs" / "predictions" / dataset_slug / "logistic_regression" / "seed_42_validation_predictions.csv"
        ),
        "test": load_csv_predictions(
            TASK02_DIR / "outputs" / "predictions" / dataset_slug / "logistic_regression" / "seed_42_test_predictions.csv"
        ),
    }
    baselines["hist_gradient_boosting"] = {
        "validation": load_csv_predictions(
            TASK02_DIR / "outputs" / "predictions" / dataset_slug / "hist_gradient_boosting" / "seed_42_validation_predictions.csv"
        ),
        "test": load_csv_predictions(
            TASK02_DIR / "outputs" / "predictions" / dataset_slug / "hist_gradient_boosting" / "seed_42_test_predictions.csv"
        ),
    }
    baselines["tabular_mlp"] = {
        "validation": load_neural_seed_predictions(dataset_slug, "validation", REFERENCE_SEED),
        "test": load_neural_seed_predictions(dataset_slug, "test", REFERENCE_SEED),
    }
    baselines["deep_ensemble"] = {
        "validation": ensemble_result["validation"],
        "test": ensemble_result["test"],
    }
    baselines["mc_dropout"] = {
        "validation": mc_dropout_result["validation"],
        "test": mc_dropout_result["test"],
    }

    summary: Dict[str, Any] = {}
    rows: List[Dict[str, Any]] = []

    for method_name, payloads in baselines.items():
        val_payload = align_prediction_payloads([payloads["validation"]])[0]
        test_payload = align_prediction_payloads([payloads["test"]])[0]
        evaluation = evaluate_conformal_rejection(
            val_payload["targets"],
            val_payload["probabilities"],
            test_payload["targets"],
            test_payload["probabilities"],
            COVERAGE_TARGETS,
        )
        summary[method_name] = evaluation
        for coverage_key, metrics in evaluation["targets"].items():
            rows.append(
                {
                    "dataset_slug": dataset_slug,
                    "baseline": method_name,
                    "target_coverage": float(coverage_key),
                    "qhat": metrics["qhat"],
                    "acceptance_rate": metrics["coverage"],
                    "accepted_count": metrics["accepted_count"],
                    "mean_set_size": metrics["mean_set_size"],
                    "singleton_fraction": metrics["singleton_fraction"],
                    "selective_accuracy": metrics["selective_accuracy"],
                    "selective_risk": metrics["selective_risk"],
                }
            )

    table_path = CONFORMAL_DIR / f"{dataset_slug}_conformal_thresholds.csv"
    pd.DataFrame(rows).to_csv(table_path, index=False)

    scores_path = CONFORMAL_DIR / f"{dataset_slug}_conformal_nonconformity.json"
    write_json(scores_path, {name: value["nonconformity_summary"] for name, value in summary.items()})

    summary_path = CONFORMAL_DIR / f"{dataset_slug}_conformal_summary.json"
    write_json(summary_path, summary)

    return {
        "baselines": summary,
        "artifacts": {
            "threshold_table_csv": rel_to_script(table_path),
            "nonconformity_json": rel_to_script(scores_path),
            "summary_json": rel_to_script(summary_path),
        },
    }


def flatten_selective_rows(dataset_slug: str, baseline_name: str, block: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    metrics = block["metrics"]
    selective = block["selective"]
    for coverage_key, item in selective["targets"].items():
        rows.append(
            {
                "dataset_slug": dataset_slug,
                "baseline": baseline_name,
                "target_coverage": float(coverage_key),
                "threshold": item["threshold"],
                "acceptance_rate": item["coverage"],
                "accepted_count": item["accepted_count"],
                "selective_accuracy": item["selective_accuracy"],
                "selective_risk": item["selective_risk"],
                "overall_accuracy": metrics["accuracy"],
                "overall_nll": metrics["nll"],
                "overall_ece": metrics["ece"],
                "overall_brier": metrics["brier"],
                "aurc": selective["aurc"],
            }
        )
    return rows


def summarize_overall(dataset_results: Dict[str, Any]) -> Dict[str, Any]:
    summary: Dict[str, Any] = {
        "dataset_count": len(dataset_results),
        "baselines": {},
        "paired_deltas_vs_tabular_mlp": {},
    }
    baseline_names = ["tabular_mlp", "deep_ensemble", "mc_dropout"]
    for baseline in baseline_names:
        aurcs: List[float] = []
        accuracies: List[float] = []
        for item in dataset_results.values():
            block = item.get(baseline)
            if not block:
                continue
            aurcs.append(float(block["metrics"]["aurc"]))
            accuracies.append(float(block["metrics"]["accuracy"]))
        if aurcs:
            summary["baselines"][baseline] = {
                "mean_aurc": float(np.mean(aurcs)),
                "mean_accuracy": float(np.mean(accuracies)),
            }

    for baseline in ["deep_ensemble", "mc_dropout"]:
        deltas: List[float] = []
        for item in dataset_results.values():
            if baseline in item and "tabular_mlp" in item:
                deltas.append(float(item[baseline]["metrics"]["aurc"]) - float(item["tabular_mlp"]["metrics"]["aurc"]))
        summary["paired_deltas_vs_tabular_mlp"][baseline] = float(np.mean(deltas)) if deltas else None
    return summary


def main() -> int:
    start_time = time.time()
    result_payload: Dict[str, Any] = {
        "status": "error",
        "script_dir": str(SCRIPT_DIR),
        "project_root": str(PROJECT_ROOT),
        "device": "cuda" if torch.cuda.is_available() else "cpu",
        "mixed_precision": choose_mixed_precision(),
        "ensemble_size": ENSEMBLE_SIZE,
        "mc_dropout_passes": MC_PASSES,
        "batch_size": BATCH_SIZE,
        "reference_seed": REFERENCE_SEED,
        "coverage_targets": COVERAGE_TARGETS,
        "datasets": {},
        "errors": [],
    }

    try:
        set_seed(REFERENCE_SEED)
        manifest = load_manifest()
        selected_records = select_dataset_records(manifest)
        result_payload["selected_dataset_slugs"] = [str(item["dataset_slug"]) for item in selected_records]

        if not selected_records:
            raise RuntimeError("No common dataset subset found with task_02 classical predictions, task_03 neural predictions, and checkpoints.")

        all_metric_rows: List[Dict[str, Any]] = []
        all_conformal_rows: List[Dict[str, Any]] = []

        for dataset_record in selected_records:
            dataset_slug = str(dataset_record["dataset_slug"])
            safe_print(f"[{dataset_slug}] starting heavy uncertainty baselines")
            try:
                tabular_mlp = {
                    "validation": load_neural_seed_predictions(dataset_slug, "validation", REFERENCE_SEED),
                    "test": load_neural_seed_predictions(dataset_slug, "test", REFERENCE_SEED),
                }
                tabular_val_scores = margin_np(tabular_mlp["validation"]["probabilities"])
                tabular_test_scores = margin_np(tabular_mlp["test"]["probabilities"])
                tabular_block = {
                    "seed": REFERENCE_SEED,
                    "metrics": prediction_metrics(
                        tabular_mlp["test"]["targets"],
                        tabular_mlp["test"]["probabilities"],
                        tabular_test_scores,
                    ),
                    "selective": selective_evaluation(
                        y_val=tabular_mlp["validation"]["targets"],
                        p_val=tabular_mlp["validation"]["probabilities"],
                        val_accept_scores=tabular_val_scores,
                        y_test=tabular_mlp["test"]["targets"],
                        p_test=tabular_mlp["test"]["probabilities"],
                        test_accept_scores=tabular_test_scores,
                        coverage_targets=COVERAGE_TARGETS,
                    ),
                    "artifacts": {
                        "validation_predictions_npz": rel_to_script(
                            TASK03_DIR / "outputs" / "predictions" / dataset_slug / "tabular_mlp" / f"seed_{REFERENCE_SEED}_validation_predictions.npz"
                        ),
                        "test_predictions_npz": rel_to_script(
                            TASK03_DIR / "outputs" / "predictions" / dataset_slug / "tabular_mlp" / f"seed_{REFERENCE_SEED}_test_predictions.npz"
                        ),
                        "checkpoint": rel_to_script(
                            TASK03_DIR / "outputs" / "models" / dataset_slug / "tabular_mlp" / f"seed_{REFERENCE_SEED}.pt"
                        ),
                    },
                }

                ensemble = build_ensemble_predictions(dataset_slug)
                safe_print(f"[{dataset_slug}] deep ensemble complete using seeds={ensemble['seeds']}")

                mc_dropout = build_mc_dropout_predictions(dataset_record, reference_seed=REFERENCE_SEED)
                safe_print(f"[{dataset_slug}] MC dropout complete with {MC_PASSES} passes")

                conformal = build_conformal_baselines(dataset_slug, ensemble, mc_dropout)
                safe_print(f"[{dataset_slug}] split conformal complete")

                dataset_block = {
                    "dataset_name": str(dataset_record.get("dataset_name", dataset_slug)),
                    "data_id": int(dataset_record["data_id"]),
                    "tabular_mlp": tabular_block,
                    "deep_ensemble": ensemble,
                    "mc_dropout": mc_dropout,
                    "conformal": conformal,
                }
                result_payload["datasets"][dataset_slug] = dataset_block

                all_metric_rows.extend(flatten_selective_rows(dataset_slug, "tabular_mlp", tabular_block))
                all_metric_rows.extend(flatten_selective_rows(dataset_slug, "deep_ensemble", ensemble))
                all_metric_rows.extend(flatten_selective_rows(dataset_slug, "mc_dropout", mc_dropout))

                conformal_csv = CONFORMAL_DIR / f"{dataset_slug}_conformal_thresholds.csv"
                if conformal_csv.exists():
                    all_conformal_rows.extend(pd.read_csv(conformal_csv).to_dict(orient="records"))

            except Exception as exc:
                safe_print(f"[{dataset_slug}] failed: {type(exc).__name__}: {exc}")
                result_payload["errors"].append(
                    {
                        "dataset_slug": dataset_slug,
                        "error": f"{type(exc).__name__}: {exc}",
                        "traceback": traceback.format_exc(),
                    }
                )

        metric_table_path = TABLES_DIR / "heavy_baseline_metrics.csv"
        conformal_table_path = TABLES_DIR / "conformal_rejection_metrics.csv"

        pd.DataFrame(all_metric_rows).to_csv(metric_table_path, index=False)
        pd.DataFrame(all_conformal_rows).to_csv(conformal_table_path, index=False)

        result_payload["artifacts"] = {
            "metric_table_csv": rel_to_script(metric_table_path),
            "conformal_table_csv": rel_to_script(conformal_table_path),
        }
        result_payload["summary"] = summarize_overall(result_payload["datasets"])
        result_payload["successful_dataset_count"] = len(result_payload["datasets"])
        result_payload["failed_dataset_count"] = len(result_payload["errors"])
        result_payload["elapsed_seconds"] = float(time.time() - start_time)

        if result_payload["datasets"] and result_payload["errors"]:
            result_payload["status"] = "partial_failure"
        elif result_payload["datasets"]:
            result_payload["status"] = "success"
        else:
            result_payload["status"] = "error"

        write_json(RESULTS_PATH, result_payload)
        safe_print(
            f"finished status={result_payload['status']} "
            f"successful_datasets={result_payload['successful_dataset_count']} "
            f"failed_datasets={result_payload['failed_dataset_count']}"
        )
        return 0 if result_payload["datasets"] else 1

    except Exception as exc:
        result_payload["status"] = "error"
        result_payload["fatal_error"] = f"{type(exc).__name__}: {exc}"
        result_payload["traceback"] = traceback.format_exc()
        result_payload["elapsed_seconds"] = float(time.time() - start_time)
        write_json(RESULTS_PATH, result_payload)
        safe_print(f"fatal error: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())