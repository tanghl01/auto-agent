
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


#!/usr/bin/env python3
import json
import math
import os
import random
import sys
import time
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from accelerate import Accelerator
from sklearn.metrics import accuracy_score, log_loss


_ORIG_PRINT = print
_PRINT_BROKEN = False
COVERAGE_TARGETS = [0.60, 0.70, 0.80, 0.90, 0.95]
DEFAULT_SEEDS = [42, 43, 44]
DEFAULT_MAX_DATASETS = 5
DEFAULT_MAX_TRAIN_ROWS = 10000
DEFAULT_MAX_EPOCHS = 200
DEFAULT_PATIENCE = 20
DEFAULT_BATCH_SIZE = 256
DEFAULT_HIDDEN_DIMS = [256, 128]
DEFAULT_DROPOUT = 0.15
DEFAULT_LEARNING_RATE = 1e-3
DEFAULT_WEIGHT_DECAY = 1e-4
DEFAULT_LABEL_SMOOTHING = 0.0
DEFAULT_MAX_RUN_MINUTES = 30.0
DEFAULT_NUM_WORKERS = 0
DEFAULT_USE_BF16 = True
DEFAULT_MC_DROPOUT_PASSES = 0
DEFAULT_MODEL_NAMES = ["tabular_mlp"]
ECE_BINS = 15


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


def env_float(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    return float(raw) if raw else default


def env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "y", "on"}


def env_int_list(name: str, default: Sequence[int]) -> List[int]:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return list(default)
    values = []
    for token in raw.split(","):
        token = token.strip()
        if token:
            values.append(int(token))
    return values or list(default)


def env_str_list(name: str, default: Sequence[str]) -> List[str]:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return list(default)
    values = [token.strip() for token in raw.split(",") if token.strip()]
    return values or list(default)


MAX_DATASETS = env_int("ARA_MAX_DATASETS", DEFAULT_MAX_DATASETS)
MAX_TRAIN_ROWS = env_int("ARA_MAX_TRAIN_ROWS", DEFAULT_MAX_TRAIN_ROWS)
MAX_EPOCHS = env_int("ARA_MAX_EPOCHS", DEFAULT_MAX_EPOCHS)
PATIENCE = env_int("ARA_PATIENCE", DEFAULT_PATIENCE)
BATCH_SIZE = env_int("ARA_BATCH_SIZE", DEFAULT_BATCH_SIZE)
HIDDEN_DIMS = env_int_list("ARA_HIDDEN_DIMS", DEFAULT_HIDDEN_DIMS)
DROPOUT = env_float("ARA_DROPOUT", DEFAULT_DROPOUT)
LEARNING_RATE = env_float("ARA_LEARNING_RATE", DEFAULT_LEARNING_RATE)
WEIGHT_DECAY = env_float("ARA_WEIGHT_DECAY", DEFAULT_WEIGHT_DECAY)
LABEL_SMOOTHING = env_float("ARA_LABEL_SMOOTHING", DEFAULT_LABEL_SMOOTHING)
MAX_RUN_MINUTES = env_float("ARA_MAX_RUN_MINUTES", DEFAULT_MAX_RUN_MINUTES)
NUM_WORKERS = env_int("ARA_NUM_WORKERS", DEFAULT_NUM_WORKERS)
USE_BF16 = env_bool("ARA_USE_BF16", DEFAULT_USE_BF16)
MC_DROPOUT_PASSES = env_int("ARA_MC_DROPOUT_PASSES", DEFAULT_MC_DROPOUT_PASSES)
SEEDS = env_int_list("ARA_SEEDS", DEFAULT_SEEDS)
MODEL_NAMES = env_str_list("ARA_MODEL_NAMES", DEFAULT_MODEL_NAMES)
DATASET_FILTER = set(env_str_list("ARA_DATASET_FILTER", []))


def to_jsonable(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(v) for v in value]
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, torch.Tensor):
        return value.detach().cpu().tolist()
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        value = float(value)
        return value if math.isfinite(value) else None
    return value


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(to_jsonable(payload), handle, indent=2, ensure_ascii=False)


def find_project_root(script_path: Path) -> Path:
    resolved = script_path.resolve()
    parts = resolved.parts
    if "projects" in parts:
        idx = parts.index("projects")
        if idx > 0:
            return Path(*parts[:idx])
    return resolved.parent


SCRIPT_PATH = Path(__file__).resolve()
SCRIPT_DIR = SCRIPT_PATH.parent
PROJECT_ROOT = find_project_root(SCRIPT_PATH)
TASK01_DIR = SCRIPT_DIR.parent / "task_01"
TASK01_OUTPUT_DIR_CANDIDATES = [TASK01_DIR / "outputs", TASK01_DIR / "benchmark_outputs"]

RUN_OUTPUTS_DIR = SCRIPT_DIR / "outputs"
MODELS_DIR = RUN_OUTPUTS_DIR / "models"
PREDICTIONS_DIR = RUN_OUTPUTS_DIR / "predictions"
SCORES_DIR = RUN_OUTPUTS_DIR / "scores"
METRICS_DIR = RUN_OUTPUTS_DIR / "metrics"
LOGS_DIR = RUN_OUTPUTS_DIR / "logs"
RESULTS_PATH = SCRIPT_DIR / "results.json"


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def relpath_str(path: Path) -> str:
    try:
        return str(path.relative_to(SCRIPT_DIR))
    except Exception:
        return str(path)


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def find_task01_output_dir() -> Path:
    for candidate in TASK01_OUTPUT_DIR_CANDIDATES:
        if (candidate / "manifest.json").exists():
            return candidate
    checked = ", ".join(str(p / "manifest.json") for p in TASK01_OUTPUT_DIR_CANDIDATES)
    raise FileNotFoundError(f"Could not find task_01 manifest.json. Checked: {checked}")


TASK01_OUTPUT_DIR = find_task01_output_dir()


def choose_mixed_precision() -> str:
    if not torch.cuda.is_available():
        return "no"
    if USE_BF16 and torch.cuda.is_bf16_supported():
        return "bf16"
    return "fp16"


def set_global_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def sanitize_label_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (bool, np.bool_)):
        return "true" if bool(value) else "false"
    if isinstance(value, (np.integer, int)):
        return str(int(value))
    if isinstance(value, (np.floating, float)):
        numeric = float(value)
        if numeric.is_integer():
            return str(int(numeric))
        return format(numeric, "g")
    text = str(value).strip()
    if text.lower() in {"nan", "none", "<na>"}:
        return ""
    return text


def resolve_task01_artifact(rel_path: str) -> Path:
    rel = Path(rel_path)
    if rel.is_absolute():
        return rel
    candidates = [
        TASK01_DIR / rel,
        TASK01_OUTPUT_DIR / rel,
    ]
    if rel.parts and rel.parts[0] in {"outputs", "benchmark_outputs"}:
        candidates.append(TASK01_DIR / Path(*rel.parts[1:]))
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return TASK01_DIR / rel


def load_manifest() -> List[Dict[str, Any]]:
    manifest_path = TASK01_OUTPUT_DIR / "manifest.json"
    manifest = load_json(manifest_path)
    if not isinstance(manifest, list):
        raise ValueError(f"Expected manifest list in {manifest_path}")
    rows = [dict(item) for item in manifest if str(item.get("status", "selected")) == "selected"]
    if DATASET_FILTER:
        filtered = []
        for row in rows:
            dataset_slug = str(row.get("dataset_slug", ""))
            dataset_name = str(row.get("dataset_name", ""))
            data_id = str(row.get("openml_data_id", row.get("data_id", "")))
            composite = f"{dataset_slug}-{data_id}" if data_id else dataset_slug
            if dataset_slug in DATASET_FILTER or dataset_name in DATASET_FILTER or composite in DATASET_FILTER:
                filtered.append(row)
        rows = filtered
    return rows[:MAX_DATASETS]


def load_preprocessing_spec(dataset_record: Dict[str, Any]) -> Dict[str, Any]:
    rel_path = str(dataset_record.get("preprocessing_json", "")).strip()
    if not rel_path:
        return {}
    path = resolve_task01_artifact(rel_path)
    if not path.exists():
        return {}
    payload = load_json(path)
    return payload if isinstance(payload, dict) else {}


def load_split_dataframes(dataset_record: Dict[str, Any]) -> Dict[str, pd.DataFrame]:
    data_files = dataset_record.get("data_files", {})
    if not isinstance(data_files, dict):
        raise ValueError(f"Dataset record missing data_files mapping: {dataset_record}")
    candidates = {
        "train": data_files.get("train_csv"),
        "validation": data_files.get("val_csv") or data_files.get("validation_csv"),
        "test": data_files.get("test_csv"),
    }
    frames: Dict[str, pd.DataFrame] = {}
    for split_name, rel_path in candidates.items():
        if not rel_path:
            raise FileNotFoundError(f"Missing {split_name} csv path in manifest record for {dataset_record.get('dataset_slug')}")
        path = resolve_task01_artifact(str(rel_path))
        if not path.exists():
            raise FileNotFoundError(f"Missing split file: {path}")
        frames[split_name] = pd.read_csv(path)
    return frames


def infer_row_id_column(df: pd.DataFrame) -> str:
    for candidate in ["row_id", "row_idx", "index", "id"]:
        if candidate in df.columns:
            return candidate
    raise ValueError(f"Could not find row id column in dataframe columns={list(df.columns)}")


def infer_target_column(df: pd.DataFrame, dataset_record: Dict[str, Any]) -> str:
    for candidate in ["_target", str(dataset_record.get("target_name", "")).strip(), "target", "label", "y"]:
        if candidate and candidate in df.columns:
            return candidate
    raise ValueError(f"Could not find target column in dataframe columns={list(df.columns)}")


def stratified_subsample_indices(y: np.ndarray, max_rows: int, seed: int) -> np.ndarray:
    n = int(y.shape[0])
    if n <= max_rows:
        return np.arange(n, dtype=np.int64)
    rng = np.random.default_rng(seed)
    classes, counts = np.unique(y, return_counts=True)
    selected_parts: List[np.ndarray] = []
    total_selected = 0
    for cls, count in zip(classes, counts):
        share = max_rows * (int(count) / max(1, n))
        take = max(1, min(int(count), int(round(share))))
        cls_indices = np.flatnonzero(y == cls)
        picked = rng.choice(cls_indices, size=take, replace=False)
        selected_parts.append(np.sort(picked))
        total_selected += int(take)
    merged = np.concatenate(selected_parts)
    while total_selected > max_rows:
        remove_at = rng.integers(0, merged.shape[0])
        merged = np.delete(merged, remove_at)
        total_selected -= 1
    while total_selected < max_rows:
        remaining = np.setdiff1d(np.arange(n, dtype=np.int64), merged, assume_unique=False)
        if remaining.size == 0:
            break
        add_one = rng.choice(remaining, size=1, replace=False)
        merged = np.sort(np.concatenate([merged, add_one]))
        total_selected += 1
    merged.sort()
    return merged.astype(np.int64)


def fit_preprocessor(
    train_df: pd.DataFrame,
    feature_columns: List[str],
    preprocessing_spec: Dict[str, Any],
) -> Dict[str, Any]:
    categorical_from_spec = preprocessing_spec.get("categorical", {}).get("columns", [])
    numeric_from_spec = preprocessing_spec.get("numeric", {}).get("columns", [])
    categorical_columns = [col for col in categorical_from_spec if col in feature_columns]
    numeric_columns = [col for col in numeric_from_spec if col in feature_columns]

    if not categorical_columns and not numeric_columns:
        numeric_columns = [col for col in feature_columns if pd.api.types.is_numeric_dtype(train_df[col])]
        categorical_columns = [col for col in feature_columns if col not in numeric_columns]
    else:
        remaining = [col for col in feature_columns if col not in set(categorical_columns) | set(numeric_columns)]
        for col in remaining:
            if pd.api.types.is_numeric_dtype(train_df[col]):
                numeric_columns.append(col)
            else:
                categorical_columns.append(col)

    numeric_impute: Dict[str, float] = {}
    numeric_stats: Dict[str, Dict[str, float]] = {}
    for col in numeric_columns:
        series = pd.to_numeric(train_df[col], errors="coerce")
        median = float(series.median()) if series.notna().any() else 0.0
        filled = series.fillna(median).astype(np.float32)
        mean = float(filled.mean()) if filled.shape[0] else 0.0
        std = float(filled.std(ddof=0)) if filled.shape[0] else 1.0
        if not math.isfinite(std) or std <= 1e-12:
            std = 1.0
        numeric_impute[col] = median
        numeric_stats[col] = {"mean": mean, "std": std}

    category_map_from_spec = preprocessing_spec.get("categorical", {}).get("encoding", {}).get("categories", {})
    categorical_levels: Dict[str, List[str]] = {}
    for col in categorical_columns:
        if col in category_map_from_spec:
            levels = [sanitize_label_text(v) for v in category_map_from_spec.get(col, [])]
            levels = [v for v in levels if v != ""]
            if "__unknown__" not in levels:
                levels.append("__unknown__")
            categorical_levels[col] = levels
        else:
            series = train_df[col].astype("string").fillna("__missing__").astype(str).map(sanitize_label_text)
            levels = sorted({v if v != "" else "__missing__" for v in series.tolist()})
            if "__unknown__" not in levels:
                levels.append("__unknown__")
            categorical_levels[col] = levels

    feature_names: List[str] = []
    for col in numeric_columns:
        feature_names.append(col)
    for col in categorical_columns:
        for value in categorical_levels[col]:
            feature_names.append(f"{col}={value}")

    return {
        "feature_columns": list(feature_columns),
        "numeric_columns": numeric_columns,
        "categorical_columns": categorical_columns,
        "numeric_impute": numeric_impute,
        "numeric_stats": numeric_stats,
        "categorical_levels": categorical_levels,
        "feature_names": feature_names,
    }


def transform_features(df: pd.DataFrame, preprocessor: Dict[str, Any]) -> np.ndarray:
    parts: List[np.ndarray] = []

    numeric_columns = preprocessor["numeric_columns"]
    if numeric_columns:
        num_df = pd.DataFrame(index=df.index)
        for col in numeric_columns:
            if col in df.columns:
                series = pd.to_numeric(df[col], errors="coerce")
            else:
                series = pd.Series(np.nan, index=df.index)
            median = float(preprocessor["numeric_impute"][col])
            mean = float(preprocessor["numeric_stats"][col]["mean"])
            std = float(preprocessor["numeric_stats"][col]["std"])
            filled = series.fillna(median).astype(np.float32)
            standardized = ((filled - mean) / std).astype(np.float32)
            num_df[col] = standardized
        parts.append(num_df.to_numpy(dtype=np.float32, copy=False))

    categorical_columns = preprocessor["categorical_columns"]
    if categorical_columns:
        cat_parts: List[np.ndarray] = []
        for col in categorical_columns:
            levels = list(preprocessor["categorical_levels"][col])
            if col in df.columns:
                series = df[col].astype("string").fillna("__missing__").astype(str).map(sanitize_label_text)
            else:
                series = pd.Series(["__missing__"] * len(df), index=df.index)
            normalized = series.replace("", "__missing__")
            allowed = set(levels)
            normalized = normalized.where(normalized.isin(allowed), "__unknown__")
            categories = levels
            cat = pd.Categorical(normalized, categories=categories)
            dummies = pd.get_dummies(cat, dtype=np.float32)
            dummies = dummies.reindex(columns=categories, fill_value=0.0)
            cat_parts.append(dummies.to_numpy(dtype=np.float32, copy=False))
        if cat_parts:
            parts.append(np.concatenate(cat_parts, axis=1).astype(np.float32, copy=False))

    if not parts:
        return np.zeros((len(df), 1), dtype=np.float32)
    return np.concatenate(parts, axis=1).astype(np.float32, copy=False)


class TabularTensorDataset(torch.utils.data.Dataset):
    def __init__(self, x: np.ndarray, y: np.ndarray):
        self.x = torch.from_numpy(np.asarray(x, dtype=np.float32))
        self.y = torch.from_numpy(np.asarray(y, dtype=np.int64))

    def __len__(self) -> int:
        return int(self.x.shape[0])

    def __getitem__(self, index: int) -> Tuple[torch.Tensor, torch.Tensor]:
        return self.x[index], self.y[index]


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


def build_model(model_name: str, input_dim: int, output_dim: int) -> nn.Module:
    if model_name != "tabular_mlp":
        raise ValueError(f"Unsupported model_name={model_name!r}")
    return TabularMLP(input_dim=input_dim, output_dim=output_dim, hidden_dims=HIDDEN_DIMS, dropout=DROPOUT)


def softmax_np(logits: np.ndarray) -> np.ndarray:
    shifted = logits - logits.max(axis=1, keepdims=True)
    exp = np.exp(shifted)
    denom = np.clip(exp.sum(axis=1, keepdims=True), 1e-12, None)
    return exp / denom


def multiclass_brier_score(y_true: np.ndarray, probs: np.ndarray) -> float:
    n_classes = int(probs.shape[1])
    onehot = np.zeros((len(y_true), n_classes), dtype=np.float64)
    onehot[np.arange(len(y_true)), y_true.astype(int)] = 1.0
    return float(np.mean(np.sum((probs - onehot) ** 2, axis=1)))


def expected_calibration_error(y_true: np.ndarray, probs: np.ndarray, num_bins: int = ECE_BINS) -> float:
    confidences = probs.max(axis=1)
    predictions = probs.argmax(axis=1)
    correctness = (predictions == y_true).astype(np.float64)
    bins = np.linspace(0.0, 1.0, num_bins + 1)
    ece = 0.0
    n = max(1, len(y_true))
    for start, end in zip(bins[:-1], bins[1:]):
        if end >= 1.0:
            mask = (confidences >= start) & (confidences <= end)
        else:
            mask = (confidences >= start) & (confidences < end)
        if not np.any(mask):
            continue
        acc = float(correctness[mask].mean())
        conf = float(confidences[mask].mean())
        ece += (float(mask.sum()) / float(n)) * abs(acc - conf)
    return float(ece)


def compute_margin_scores(probs: np.ndarray) -> np.ndarray:
    if probs.shape[1] < 2:
        return probs.max(axis=1)
    top2 = np.partition(probs, kth=-2, axis=1)[:, -2:]
    top2 = np.sort(top2, axis=1)
    return top2[:, 1] - top2[:, 0]


def selective_metrics_from_scores(y_true: np.ndarray, probs: np.ndarray, coverage_targets: Sequence[float]) -> Dict[str, Any]:
    preds = probs.argmax(axis=1)
    errors = (preds != y_true).astype(np.float64)
    score_map = {
        "max_probability": probs.max(axis=1),
        "margin": compute_margin_scores(probs),
    }

    def summarize_curve(score: np.ndarray) -> Dict[str, Any]:
        order = np.argsort(-score, kind="mergesort")
        sorted_errors = errors[order]
        sorted_scores = score[order]
        accepted = np.arange(1, len(score) + 1)
        coverage = accepted / max(1, len(score))
        cumulative_errors = np.cumsum(sorted_errors)
        risk = cumulative_errors / accepted
        aurc = float(np.trapz(risk, coverage))
        targets: Dict[str, Any] = {}
        for target in coverage_targets:
            idx = int(np.searchsorted(coverage, target, side="left"))
            idx = min(idx, len(coverage) - 1)
            targets[str(int(round(target * 100)))] = {
                "target_coverage": float(target),
                "threshold": float(sorted_scores[idx]),
                "coverage": float(coverage[idx]),
                "accepted_count": int(accepted[idx]),
                "selective_risk": float(risk[idx]),
            }
        return {"aurc": aurc, "targets": targets}

    return {name: summarize_curve(score) for name, score in score_map.items()}


def compute_metrics(y_true: np.ndarray, logits: np.ndarray) -> Dict[str, Any]:
    probs = softmax_np(logits)
    labels = list(range(probs.shape[1]))
    return {
        "accuracy": float(accuracy_score(y_true, probs.argmax(axis=1))),
        "nll": float(log_loss(y_true, probs, labels=labels)),
        "ece": float(expected_calibration_error(y_true, probs)),
        "brier": float(multiclass_brier_score(y_true, probs)),
        "selective": selective_metrics_from_scores(y_true, probs, COVERAGE_TARGETS),
    }


def current_gpu_memory_mb() -> float:
    if not torch.cuda.is_available():
        return 0.0
    try:
        return float(torch.cuda.max_memory_allocated() / (1024.0 * 1024.0))
    except Exception:
        return 0.0


def predict_logits(
    accelerator: Accelerator,
    model: nn.Module,
    features: np.ndarray,
    batch_size: int,
    mc_dropout_passes: int = 0,
) -> np.ndarray:
    dataset = torch.utils.data.TensorDataset(torch.from_numpy(np.asarray(features, dtype=np.float32)))
    loader = torch.utils.data.DataLoader(
        dataset,
        batch_size=max(8, batch_size),
        shuffle=False,
        drop_last=False,
        num_workers=NUM_WORKERS,
        pin_memory=torch.cuda.is_available(),
    )
    loader = accelerator.prepare(loader)

    def run_once(train_mode: bool) -> np.ndarray:
        model.train(mode=train_mode)
        chunks: List[np.ndarray] = []
        with torch.no_grad():
            for (xb,) in loader:
                logits = model(xb)
                gathered = accelerator.gather_for_metrics(logits).detach().cpu().numpy()
                chunks.append(gathered)
        return np.concatenate(chunks, axis=0)

    if mc_dropout_passes and mc_dropout_passes > 0:
        logits_runs = [run_once(True) for _ in range(mc_dropout_passes)]
        return np.mean(logits_runs, axis=0)
    return run_once(False)


def create_prediction_dataframe(
    row_ids: np.ndarray,
    y_true_idx: np.ndarray,
    probs: np.ndarray,
    class_names: Sequence[str],
) -> pd.DataFrame:
    predicted_idx = probs.argmax(axis=1).astype(int)
    predicted_label = [class_names[i] for i in predicted_idx]
    target_labels = [class_names[i] for i in y_true_idx.astype(int)]
    df = pd.DataFrame(
        {
            "row_id": row_ids.astype(int),
            "target": target_labels,
            "target_index": y_true_idx.astype(int),
            "predicted_label": predicted_label,
            "predicted_index": predicted_idx,
            "correct": (predicted_idx == y_true_idx.astype(int)).astype(int),
        }
    )
    for class_idx, class_name in enumerate(class_names):
        df[f"prob__{class_name}"] = probs[:, class_idx].astype(np.float64)
    return df


def create_scores_dataframe(
    row_ids: np.ndarray,
    y_true_idx: np.ndarray,
    probs: np.ndarray,
    class_names: Sequence[str],
) -> pd.DataFrame:
    pred_df = create_prediction_dataframe(row_ids=row_ids, y_true_idx=y_true_idx, probs=probs, class_names=class_names)
    score_df = pred_df[["row_id", "target", "target_index", "predicted_label", "predicted_index", "correct"]].copy()
    score_df["max_probability"] = probs.max(axis=1).astype(np.float64)
    score_df["margin"] = compute_margin_scores(probs).astype(np.float64)
    return score_df


def prepare_dataset_bundle(dataset_record: Dict[str, Any], seed: int) -> Dict[str, Any]:
    frames = load_split_dataframes(dataset_record)
    train_df = frames["train"].copy()
    val_df = frames["validation"].copy()
    test_df = frames["test"].copy()

    row_id_col = infer_row_id_column(train_df)
    target_col = infer_target_column(train_df, dataset_record)

    feature_columns = [c for c in train_df.columns if c not in {row_id_col, target_col}]
    if not feature_columns:
        raise ValueError(f"No feature columns found for dataset {dataset_record.get('dataset_slug')}")

    train_targets_raw = train_df[target_col].map(sanitize_label_text)
    class_names = sorted(pd.Index(train_targets_raw.unique()).tolist())
    if not class_names:
        raise ValueError(f"No classes found in train split for dataset {dataset_record.get('dataset_slug')}")
    label_to_index = {label: idx for idx, label in enumerate(class_names)}

    def encode_targets(df: pd.DataFrame) -> np.ndarray:
        raw = df[target_col].map(sanitize_label_text)
        unknown = sorted(set(raw.tolist()) - set(class_names))
        if unknown:
            raise ValueError(f"Found unseen labels outside train split: {unknown}")
        return raw.map(label_to_index).astype(int).to_numpy()

    y_train_full = encode_targets(train_df)
    y_val = encode_targets(val_df)
    y_test = encode_targets(test_df)

    train_sub_idx = stratified_subsample_indices(y_train_full, MAX_TRAIN_ROWS, seed)
    train_df = train_df.iloc[train_sub_idx].reset_index(drop=True)
    y_train = y_train_full[train_sub_idx]

    preprocessing_spec = load_preprocessing_spec(dataset_record)
    preprocessor = fit_preprocessor(train_df=train_df, feature_columns=feature_columns, preprocessing_spec=preprocessing_spec)

    X_train = transform_features(train_df[feature_columns], preprocessor)
    X_val = transform_features(val_df[feature_columns], preprocessor)
    X_test = transform_features(test_df[feature_columns], preprocessor)

    base_slug = str(dataset_record.get("dataset_slug", dataset_record.get("dataset_name", "dataset")))
    data_id = str(dataset_record.get("openml_data_id", dataset_record.get("data_id", ""))).strip()
    dataset_run_slug = f"{base_slug}-{data_id}" if data_id else base_slug

    return {
        "dataset_slug": dataset_run_slug,
        "dataset_base_slug": base_slug,
        "dataset_name": str(dataset_record.get("dataset_name", base_slug)),
        "data_id": int(data_id) if data_id else None,
        "class_names": class_names,
        "label_to_index": label_to_index,
        "feature_columns": feature_columns,
        "feature_count_after_preprocessing": int(X_train.shape[1]),
        "preprocessor": preprocessor,
        "train_row_ids": train_df[row_id_col].astype(int).to_numpy(),
        "validation_row_ids": val_df[row_id_col].astype(int).to_numpy(),
        "test_row_ids": test_df[row_id_col].astype(int).to_numpy(),
        "X_train": X_train,
        "y_train": y_train,
        "X_val": X_val,
        "y_val": y_val,
        "X_test": X_test,
        "y_test": y_test,
    }


def train_one_run(dataset_bundle: Dict[str, Any], model_name: str, seed: int) -> Dict[str, Any]:
    set_global_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
        try:
            torch.cuda.reset_peak_memory_stats()
        except Exception:
            pass

    run_start = time.time()
    accelerator = Accelerator(cpu=not torch.cuda.is_available(), mixed_precision=choose_mixed_precision())

    dataset_slug = dataset_bundle["dataset_slug"]
    dataset_name = dataset_bundle["dataset_name"]
    class_names = dataset_bundle["class_names"]
    X_train = dataset_bundle["X_train"]
    y_train = dataset_bundle["y_train"]
    X_val = dataset_bundle["X_val"]
    y_val = dataset_bundle["y_val"]
    X_test = dataset_bundle["X_test"]
    y_test = dataset_bundle["y_test"]

    input_dim = int(X_train.shape[1])
    output_dim = int(len(class_names))
    model = build_model(model_name=model_name, input_dim=input_dim, output_dim=output_dim)
    optimizer = torch.optim.AdamW(model.parameters(), lr=LEARNING_RATE, weight_decay=WEIGHT_DECAY)
    criterion = nn.CrossEntropyLoss(label_smoothing=LABEL_SMOOTHING)

    train_ds = TabularTensorDataset(X_train, y_train)
    batch_size = max(8, min(BATCH_SIZE, len(train_ds)))
    train_loader = torch.utils.data.DataLoader(
        train_ds,
        batch_size=batch_size,
        shuffle=True,
        drop_last=False,
        num_workers=NUM_WORKERS,
        pin_memory=torch.cuda.is_available(),
    )

    model, optimizer, train_loader = accelerator.prepare(model, optimizer, train_loader)

    best_state: Optional[Dict[str, torch.Tensor]] = None
    best_val_metrics: Optional[Dict[str, Any]] = None
    best_epoch = -1
    best_val_nll = float("inf")
    patience_used = 0
    total_steps = 0
    history: List[Dict[str, Any]] = []

    for epoch in range(1, MAX_EPOCHS + 1):
        epoch_start = time.time()
        model.train()
        running_loss = 0.0
        example_count = 0

        for xb, yb in train_loader:
            optimizer.zero_grad(set_to_none=True)
            logits = model(xb)
            loss = criterion(logits, yb)
            accelerator.backward(loss)
            optimizer.step()

            batch_n = int(yb.shape[0])
            running_loss += float(loss.detach().item()) * batch_n
            example_count += batch_n
            total_steps += 1

        train_loss = running_loss / max(1, example_count)
        val_logits = predict_logits(accelerator, model, X_val, batch_size=batch_size, mc_dropout_passes=MC_DROPOUT_PASSES)
        val_metrics = compute_metrics(y_val, val_logits)
        elapsed_seconds = time.time() - run_start
        epoch_seconds = time.time() - epoch_start

        history.append(
            {
                "epoch": int(epoch),
                "train_loss": float(train_loss),
                "validation_accuracy": float(val_metrics["accuracy"]),
                "validation_nll": float(val_metrics["nll"]),
                "epoch_seconds": float(epoch_seconds),
                "elapsed_seconds": float(elapsed_seconds),
            }
        )

        safe_print(
            f"[{dataset_slug}][{model_name}][seed={seed}] "
            f"epoch={epoch} train_loss={train_loss:.5f} "
            f"val_acc={val_metrics['accuracy']:.4f} val_nll={val_metrics['nll']:.5f} "
            f"elapsed={elapsed_seconds:.1f}s"
        )

        if val_metrics["nll"] < best_val_nll - 1e-6:
            best_val_nll = float(val_metrics["nll"])
            best_val_metrics = val_metrics
            best_epoch = epoch
            patience_used = 0
            unwrapped = accelerator.unwrap_model(model)
            best_state = {k: v.detach().cpu().clone() for k, v in unwrapped.state_dict().items()}
        else:
            patience_used += 1

        if patience_used >= PATIENCE:
            safe_print(f"[{dataset_slug}][{model_name}][seed={seed}] early stopping at epoch {epoch}")
            break
        if elapsed_seconds >= MAX_RUN_MINUTES * 60.0:
            safe_print(f"[{dataset_slug}][{model_name}][seed={seed}] stopping on time budget")
            break

    if best_state is None or best_val_metrics is None:
        raise RuntimeError(f"Training did not produce a valid checkpoint for {dataset_slug} seed={seed}")

    accelerator.unwrap_model(model).load_state_dict(best_state)
    val_logits = predict_logits(accelerator, model, X_val, batch_size=batch_size, mc_dropout_passes=MC_DROPOUT_PASSES)
    test_logits = predict_logits(accelerator, model, X_test, batch_size=batch_size, mc_dropout_passes=MC_DROPOUT_PASSES)
    val_probs = softmax_np(val_logits)
    test_probs = softmax_np(test_logits)
    test_metrics = compute_metrics(y_test, test_logits)

    train_seconds = float(time.time() - run_start)
    peak_gpu_memory_mb = float(current_gpu_memory_mb())

    model_dir = MODELS_DIR / dataset_slug / model_name
    prediction_dir = PREDICTIONS_DIR / dataset_slug / model_name
    score_dir = SCORES_DIR / dataset_slug / model_name
    metric_dir = METRICS_DIR / dataset_slug / model_name
    log_dir = LOGS_DIR / dataset_slug / model_name
    for path in [model_dir, prediction_dir, score_dir, metric_dir, log_dir]:
        ensure_dir(path)

    checkpoint_path = model_dir / f"seed_{seed}.pt"
    val_npz_path = prediction_dir / f"seed_{seed}_validation_predictions.npz"
    test_npz_path = prediction_dir / f"seed_{seed}_test_predictions.npz"
    val_pred_csv = prediction_dir / f"seed_{seed}_validation_predictions.csv"
    test_pred_csv = prediction_dir / f"seed_{seed}_test_predictions.csv"
    val_score_csv = score_dir / f"seed_{seed}_validation_scores.csv"
    test_score_csv = score_dir / f"seed_{seed}_test_scores.csv"
    metrics_path = metric_dir / f"seed_{seed}_metrics.json"
    log_path = log_dir / f"seed_{seed}_training_log.json"

    checkpoint_payload = {
        "dataset_slug": dataset_slug,
        "dataset_name": dataset_name,
        "data_id": dataset_bundle["data_id"],
        "model_name": model_name,
        "seed": seed,
        "input_dim": input_dim,
        "output_dim": output_dim,
        "hidden_dims": list(HIDDEN_DIMS),
        "dropout": float(DROPOUT),
        "feature_names": dataset_bundle["preprocessor"]["feature_names"],
        "class_names": class_names,
        "preprocessor": dataset_bundle["preprocessor"],
        "state_dict": best_state,
    }
    torch.save(checkpoint_payload, checkpoint_path)

    np.savez_compressed(
        val_npz_path,
        row_ids=dataset_bundle["validation_row_ids"].astype(np.int64),
        targets=y_val.astype(np.int64),
        logits=val_logits.astype(np.float32),
        probabilities=val_probs.astype(np.float32),
        class_names=np.asarray(class_names, dtype=object),
    )
    np.savez_compressed(
        test_npz_path,
        row_ids=dataset_bundle["test_row_ids"].astype(np.int64),
        targets=y_test.astype(np.int64),
        logits=test_logits.astype(np.float32),
        probabilities=test_probs.astype(np.float32),
        class_names=np.asarray(class_names, dtype=object),
    )

    create_prediction_dataframe(dataset_bundle["validation_row_ids"], y_val, val_probs, class_names).to_csv(val_pred_csv, index=False)
    create_prediction_dataframe(dataset_bundle["test_row_ids"], y_test, test_probs, class_names).to_csv(test_pred_csv, index=False)
    create_scores_dataframe(dataset_bundle["validation_row_ids"], y_val, val_probs, class_names).to_csv(val_score_csv, index=False)
    create_scores_dataframe(dataset_bundle["test_row_ids"], y_test, test_probs, class_names).to_csv(test_score_csv, index=False)

    thresholds = {
        score_name: {k: float(v["threshold"]) for k, v in score_blob["targets"].items()}
        for score_name, score_blob in best_val_metrics["selective"].items()
    }

    log_payload = {
        "dataset_slug": dataset_slug,
        "dataset_name": dataset_name,
        "data_id": dataset_bundle["data_id"],
        "model_name": model_name,
        "seed": seed,
        "history": history,
        "best_epoch": int(best_epoch),
        "train_seconds": float(train_seconds),
        "peak_gpu_memory_mb": float(peak_gpu_memory_mb),
        "device": str(accelerator.device),
        "mixed_precision": accelerator.mixed_precision,
        "total_steps": int(total_steps),
    }
    write_json(log_path, log_payload)

    run_result = {
        "dataset_slug": dataset_slug,
        "dataset_name": dataset_name,
        "data_id": dataset_bundle["data_id"],
        "model_name": model_name,
        "seed": seed,
        "class_count": output_dim,
        "feature_count_after_preprocessing": input_dim,
        "train_rows_used": int(X_train.shape[0]),
        "validation_rows": int(X_val.shape[0]),
        "test_rows": int(X_test.shape[0]),
        "train_seconds": float(train_seconds),
        "runtime_seconds": float(train_seconds),
        "peak_gpu_memory_mb": float(peak_gpu_memory_mb),
        "best_epoch": int(best_epoch),
        "validation": best_val_metrics,
        "test": test_metrics,
        "thresholds": thresholds,
        "artifacts": {
            "model_checkpoint": relpath_str(checkpoint_path),
            "validation_predictions_npz": relpath_str(val_npz_path),
            "test_predictions_npz": relpath_str(test_npz_path),
            "validation_predictions_csv": relpath_str(val_pred_csv),
            "test_predictions_csv": relpath_str(test_pred_csv),
            "validation_scores_csv": relpath_str(val_score_csv),
            "test_scores_csv": relpath_str(test_score_csv),
            "metrics_json": relpath_str(metrics_path),
            "training_log_json": relpath_str(log_path),
        },
    }
    write_json(metrics_path, run_result)
    return run_result


def summarize_runs(successful_runs: List[Dict[str, Any]], failed_runs: List[Dict[str, Any]], datasets_total: int) -> Dict[str, Any]:
    summary: Dict[str, Any] = {}
    for model_name in MODEL_NAMES:
        model_success = [r for r in successful_runs if r["model_name"] == model_name]
        model_fail = [r for r in failed_runs if r.get("model_name") == model_name]
        datasets = sorted({r["dataset_slug"] for r in model_success})
        val_acc = [float(r["validation"]["accuracy"]) for r in model_success]
        test_acc = [float(r["test"]["accuracy"]) for r in model_success]
        summary[model_name] = {
            "successful_run_count": len(model_success),
            "failed_run_count": len(model_fail),
            "successful_dataset_count": len(datasets),
            "dataset_success_rate": float(len(datasets) / max(1, datasets_total)),
            "mean_validation_accuracy": float(np.mean(val_acc)) if val_acc else None,
            "mean_test_accuracy": float(np.mean(test_acc)) if test_acc else None,
        }
    return summary


def main() -> int:
    for path in [RUN_OUTPUTS_DIR, MODELS_DIR, PREDICTIONS_DIR, SCORES_DIR, METRICS_DIR, LOGS_DIR]:
        ensure_dir(path)

    overall_start = time.time()
    result_payload: Dict[str, Any] = {
        "status": "error",
        "project_root": str(PROJECT_ROOT),
        "script_dir": str(SCRIPT_DIR),
        "task01_dir": str(TASK01_DIR),
        "task01_output_dir": str(TASK01_OUTPUT_DIR),
        "device": "cuda" if torch.cuda.is_available() else "cpu",
        "mixed_precision": choose_mixed_precision(),
        "coverage_targets": COVERAGE_TARGETS,
        "seeds": SEEDS,
        "model_names": MODEL_NAMES,
        "max_datasets": MAX_DATASETS,
        "max_train_rows": MAX_TRAIN_ROWS,
        "max_epochs": MAX_EPOCHS,
        "patience": PATIENCE,
        "batch_size": BATCH_SIZE,
        "hidden_dims": HIDDEN_DIMS,
        "dropout": DROPOUT,
        "learning_rate": LEARNING_RATE,
        "weight_decay": WEIGHT_DECAY,
        "label_smoothing": LABEL_SMOOTHING,
        "max_run_minutes": MAX_RUN_MINUTES,
        "mc_dropout_passes": MC_DROPOUT_PASSES,
        "successful_runs": [],
        "failed_runs": [],
    }

    try:
        manifest = load_manifest()
        datasets_total = len(manifest)
        result_payload["datasets_total"] = datasets_total
        result_payload["expected_run_count"] = datasets_total * len(MODEL_NAMES) * len(SEEDS)
        safe_print(f"Loaded {datasets_total} dataset records from {TASK01_OUTPUT_DIR / 'manifest.json'}")

        successful_runs: List[Dict[str, Any]] = []
        failed_runs: List[Dict[str, Any]] = []

        for dataset_record in manifest:
            base_slug = str(dataset_record.get("dataset_slug", dataset_record.get("dataset_name", "dataset")))
            for seed in SEEDS:
                try:
                    dataset_bundle = prepare_dataset_bundle(dataset_record, seed)
                except Exception as exc:
                    err = {
                        "dataset_slug": base_slug,
                        "dataset_name": str(dataset_record.get("dataset_name", base_slug)),
                        "data_id": dataset_record.get("openml_data_id", dataset_record.get("data_id")),
                        "seed": seed,
                        "stage": "data_preparation",
                        "error": f"{type(exc).__name__}: {exc}",
                        "traceback": traceback.format_exc(),
                    }
                    safe_print(f"[{base_slug}][seed={seed}] data preparation failed: {exc}")
                    for model_name in MODEL_NAMES:
                        failed_runs.append(dict(err, model_name=model_name))
                    continue

                for model_name in MODEL_NAMES:
                    try:
                        safe_print(f"[{dataset_bundle['dataset_slug']}][{model_name}][seed={seed}] starting")
                        run_result = train_one_run(dataset_bundle=dataset_bundle, model_name=model_name, seed=seed)
                        successful_runs.append(run_result)
                    except Exception as exc:
                        safe_print(f"[{dataset_bundle['dataset_slug']}][{model_name}][seed={seed}] failed: {exc}")
                        failed_runs.append(
                            {
                                "dataset_slug": dataset_bundle["dataset_slug"],
                                "dataset_name": dataset_bundle["dataset_name"],
                                "data_id": dataset_bundle["data_id"],
                                "model_name": model_name,
                                "seed": seed,
                                "stage": "training",
                                "error": f"{type(exc).__name__}: {exc}",
                                "traceback": traceback.format_exc(),
                            }
                        )

        result_payload["successful_runs"] = successful_runs
        result_payload["failed_runs"] = failed_runs
        result_payload["successful_run_count"] = len(successful_runs)
        result_payload["failed_run_count"] = len(failed_runs)
        result_payload["summary_by_model"] = summarize_runs(successful_runs, failed_runs, datasets_total)
        result_payload["elapsed_seconds"] = float(time.time() - overall_start)

        if successful_runs and failed_runs:
            result_payload["status"] = "partial_failure"
        elif successful_runs:
            result_payload["status"] = "success"
        else:
            result_payload["status"] = "error"

        write_json(RESULTS_PATH, result_payload)
        safe_print(
            f"Finished status={result_payload['status']} "
            f"successful_runs={len(successful_runs)} failed_runs={len(failed_runs)}"
        )
        return 0 if successful_runs else 1

    except Exception as exc:
        result_payload["status"] = "error"
        result_payload["error"] = f"{type(exc).__name__}: {exc}"
        result_payload["traceback"] = traceback.format_exc()
        result_payload["elapsed_seconds"] = float(time.time() - overall_start)
        write_json(RESULTS_PATH, result_payload)
        safe_print(f"Fatal error: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())