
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
import json
import math
import os
import random
import sys
import time
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.nn.functional as F
from accelerate import Accelerator
from datasets import Dataset
from sklearn.datasets import fetch_openml
from sklearn.metrics import accuracy_score, f1_score, log_loss
from torch.utils.data import DataLoader
from transformers import set_seed


SEED = 42
MAX_TRAIN_ROWS = 10_000
MAX_SECONDS_PER_DATASET = 30 * 60
TRAINING_BUDGET_SECONDS = 28 * 60
DEFAULT_MAX_EPOCHS = 40
DEFAULT_PATIENCE = 5
DEFAULT_BATCH_SIZE_GPU = 512
DEFAULT_BATCH_SIZE_CPU = 256
DEFAULT_LR = 3e-4
DEFAULT_WEIGHT_DECAY = 1e-4
DEFAULT_NUM_WORKERS = 0

_PRINT_OK = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_OK
    if not _PRINT_OK:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_OK = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_OK = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def json_default(obj: Any) -> Any:
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, (datetime, pd.Timestamp)):
        return obj.isoformat()
    if isinstance(obj, torch.dtype):
        return str(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=json_default) + "\n", encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_version(name: str) -> Optional[str]:
    try:
        return importlib_metadata.version(name)
    except importlib_metadata.PackageNotFoundError:
        return None


def get_runtime_info() -> Dict[str, Any]:
    return {
        "python_bin": sys.executable,
        "python_version": sys.version,
        "packages": {
            name: get_version(name)
            for name in ["torch", "transformers", "datasets", "accelerate", "peft", "numpy", "pandas", "scikit-learn"]
        },
        "cuda_available": bool(torch.cuda.is_available()),
        "cuda_device_count": int(torch.cuda.device_count()),
        "device_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu",
        "api_signatures": {
            "fetch_openml": str(inspect.signature(fetch_openml)),
            "Accelerator": str(inspect.signature(Accelerator)),
            "Dataset.from_dict": str(inspect.signature(Dataset.from_dict)),
        },
    }


def resolve_paths() -> Dict[str, Path]:
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    exp_dir = task_dir.parent
    project_dir = exp_dir.parent
    repo_root = script_path.parents[4]
    task01_dir = exp_dir / "task_01"
    datasets_dir = task01_dir / "datasets"
    return {
        "script_path": script_path,
        "task_dir": task_dir,
        "exp_dir": exp_dir,
        "project_dir": project_dir,
        "repo_root": repo_root,
        "task01_dir": task01_dir,
        "datasets_dir": datasets_dir,
        "manifest_path": datasets_dir / "manifest.json",
    }


def pick_mixed_precision() -> str:
    if not torch.cuda.is_available():
        return "no"
    if hasattr(torch.cuda, "is_bf16_supported") and torch.cuda.is_bf16_supported():
        return "bf16"
    return "fp16"


def make_accelerator() -> Accelerator:
    kwargs: Dict[str, Any] = {}
    sig = inspect.signature(Accelerator)
    if "mixed_precision" in sig.parameters:
        kwargs["mixed_precision"] = pick_mixed_precision()
    return Accelerator(**kwargs)


def load_manifest_records(paths: Dict[str, Path]) -> List[Dict[str, Any]]:
    manifest_path = paths["manifest_path"]
    if manifest_path.exists():
        payload = read_json(manifest_path)
        datasets = payload.get("datasets")
        if isinstance(datasets, list):
            return [row for row in datasets if isinstance(row, dict)]
    records: List[Dict[str, Any]] = []
    for metadata_path in sorted(paths["datasets_dir"].glob("*/metadata.json")):
        try:
            payload = read_json(metadata_path)
            if isinstance(payload, dict):
                records.append(payload)
        except Exception:
            continue
    if not records:
        raise RuntimeError(f"No dataset records found under {paths['datasets_dir']}")
    return records


def choose_datasets(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    chosen = [row for row in records if str(row.get("status", "active")).lower() == "active"]
    if chosen:
        return chosen
    return records


def normalize_openml_columns(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.copy()
    frame.columns = [str(col) for col in frame.columns]
    return frame


def fetch_openml_frame(data_id: int) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    signature = inspect.signature(fetch_openml)
    param_names = signature.parameters
    call_kwargs: Dict[str, Any] = {"data_id": int(data_id), "as_frame": True}
    if "parser" in param_names:
        call_kwargs["parser"] = "auto"
    errors: List[str] = []
    for use_data_home in (False, True):
        kwargs = dict(call_kwargs)
        if use_data_home and "data_home" in param_names:
            kwargs["data_home"] = str(Path.home() / ".cache" / "scikit_learn_data")
        try:
            bunch = fetch_openml(**kwargs)
            frame = getattr(bunch, "frame", None)
            if frame is None:
                raise RuntimeError(f"OpenML data_id={data_id} returned no DataFrame")
            return normalize_openml_columns(frame), dict(getattr(bunch, "details", {}) or {})
        except Exception as exc:
            errors.append(f"{type(exc).__name__}: {exc}")
    raise RuntimeError(f"Failed to load OpenML data_id={data_id}. Attempts: {' | '.join(errors)}")


def load_dataset_inputs(paths: Dict[str, Path], record: Dict[str, Any]) -> Tuple[pd.DataFrame, Dict[str, Any], Dict[str, Any], Dict[str, List[int]]]:
    slug = str(record.get("dataset_slug") or record.get("dataset_name") or record.get("data_id"))
    dataset_dir = paths["datasets_dir"] / slug
    metadata_path = dataset_dir / "metadata.json"
    schema_path = dataset_dir / "feature_schema.json"
    splits_path = dataset_dir / "splits.json"
    metadata = read_json(metadata_path) if metadata_path.exists() else dict(record)
    schema = read_json(schema_path)
    splits = read_json(splits_path)
    data_id = metadata.get("data_id", record.get("data_id"))
    if data_id is None:
        raise RuntimeError(f"Missing data_id for dataset {slug}")
    frame, details = fetch_openml_frame(int(data_id))
    target_name = str(schema.get("target_name") or metadata.get("target_name") or record.get("target_name") or "")
    if not target_name:
        raise RuntimeError(f"Target column not found for {slug}")
    if target_name not in frame.columns:
        raise RuntimeError(f"Target column '{target_name}' missing for {slug}")
    metadata = dict(metadata)
    metadata["openml_details"] = details
    return frame, metadata, schema, {str(k): [int(v) for v in values] for k, values in splits.items()}


def get_split_indices(splits: Dict[str, List[int]]) -> Dict[str, np.ndarray]:
    alias_map = {"train": ["train"], "validation": ["validation", "val", "calibration", "dev"], "test": ["test"]}
    lower_keys = {str(key).lower(): key for key in splits}
    resolved: Dict[str, np.ndarray] = {}
    for wanted, aliases in alias_map.items():
        found_key = None
        for alias in aliases:
            if alias.lower() in lower_keys:
                found_key = lower_keys[alias.lower()]
                break
        if found_key is None:
            raise RuntimeError(f"Missing split '{wanted}' in available keys {sorted(splits)}")
        resolved[wanted] = np.asarray(splits[found_key], dtype=np.int64)
    return resolved


def infer_feature_columns(frame: pd.DataFrame, schema: Dict[str, Any], target_name: str) -> Tuple[List[str], List[str]]:
    numeric_columns = [str(col) for col in schema.get("numeric_columns", []) if str(col) in frame.columns and str(col) != target_name]
    categorical_columns = [str(col) for col in schema.get("categorical_columns", []) if str(col) in frame.columns and str(col) != target_name]
    known = set(numeric_columns) | set(categorical_columns)
    for col in frame.columns:
        col = str(col)
        if col == target_name or col in known:
            continue
        if pd.api.types.is_numeric_dtype(frame[col]):
            numeric_columns.append(col)
        else:
            categorical_columns.append(col)
    return numeric_columns, categorical_columns


def fit_numeric_stats(frame: pd.DataFrame, indices: np.ndarray, numeric_columns: Sequence[str]) -> Dict[str, Dict[str, float]]:
    train_df = frame.iloc[indices]
    stats: Dict[str, Dict[str, float]] = {}
    for col in numeric_columns:
        values = pd.to_numeric(train_df[col], errors="coerce")
        median = float(values.median()) if values.notna().any() else 0.0
        filled = values.fillna(median).to_numpy(dtype=np.float32, copy=False)
        mean = float(np.mean(filled)) if filled.size else 0.0
        std = float(np.std(filled)) if filled.size else 1.0
        if not math.isfinite(std) or std < 1e-6:
            std = 1.0
        stats[col] = {"median": median, "mean": mean, "std": std}
    return stats


def encode_numeric(frame: pd.DataFrame, indices: np.ndarray, numeric_columns: Sequence[str], stats: Dict[str, Dict[str, float]]) -> np.ndarray:
    if not numeric_columns:
        return np.zeros((len(indices), 0), dtype=np.float32)
    split_df = frame.iloc[indices]
    arrays: List[np.ndarray] = []
    for col in numeric_columns:
        values = pd.to_numeric(split_df[col], errors="coerce")
        median = stats[col]["median"]
        mean = stats[col]["mean"]
        std = stats[col]["std"]
        arr = values.fillna(median).to_numpy(dtype=np.float32, copy=False)
        arr = (arr - mean) / std
        arrays.append(arr.reshape(-1, 1))
    return np.concatenate(arrays, axis=1).astype(np.float32, copy=False)


def fit_categorical_maps(frame: pd.DataFrame, indices: np.ndarray, categorical_columns: Sequence[str]) -> Dict[str, Dict[str, int]]:
    train_df = frame.iloc[indices]
    vocab: Dict[str, Dict[str, int]] = {}
    for col in categorical_columns:
        values = train_df[col].astype("string").fillna("__MISSING__")
        unique = sorted({str(v) for v in values.tolist()})
        vocab[col] = {value: idx + 1 for idx, value in enumerate(unique)}
    return vocab


def encode_categorical(frame: pd.DataFrame, indices: np.ndarray, categorical_columns: Sequence[str], vocab: Dict[str, Dict[str, int]]) -> np.ndarray:
    if not categorical_columns:
        return np.zeros((len(indices), 0), dtype=np.int64)
    split_df = frame.iloc[indices]
    arrays: List[np.ndarray] = []
    for col in categorical_columns:
        mapping = vocab[col]
        values = split_df[col].astype("string").fillna("__MISSING__").map(lambda x: mapping.get(str(x), 0))
        arrays.append(values.to_numpy(dtype=np.int64, copy=False).reshape(-1, 1))
    return np.concatenate(arrays, axis=1).astype(np.int64, copy=False)


def build_label_mapping(frame: pd.DataFrame, target_name: str, train_indices: np.ndarray, eval_indices: Sequence[np.ndarray]) -> Tuple[Dict[str, int], List[str]]:
    train_labels = frame.iloc[train_indices][target_name].astype(str)
    classes = sorted(train_labels.unique().tolist())
    label_to_id = {label: idx for idx, label in enumerate(classes)}
    for indices in eval_indices:
        eval_labels = frame.iloc[indices][target_name].astype(str).unique().tolist()
        missing = [label for label in eval_labels if label not in label_to_id]
        if missing:
            raise RuntimeError(f"Found unseen labels outside training split: {missing}")
    return label_to_id, classes


def encode_labels(frame: pd.DataFrame, target_name: str, indices: np.ndarray, label_to_id: Dict[str, int]) -> np.ndarray:
    labels = frame.iloc[indices][target_name].astype(str).map(label_to_id)
    if labels.isna().any():
        missing = frame.iloc[indices][target_name].astype(str)[labels.isna()].unique().tolist()
        raise RuntimeError(f"Label mapping missing values: {missing}")
    return labels.to_numpy(dtype=np.int64, copy=False)


def maybe_downsample_train_indices(train_indices: np.ndarray, labels: np.ndarray, max_rows: int, seed: int) -> np.ndarray:
    if len(train_indices) <= max_rows:
        return np.sort(train_indices.astype(np.int64, copy=False))
    rng = np.random.default_rng(seed)
    selected_parts: List[np.ndarray] = []
    class_ids = np.unique(labels)
    min_per_class = max(1, max_rows // max(len(class_ids), 1))
    used = 0
    for class_id in class_ids:
        class_rows = train_indices[labels == class_id]
        take = min(len(class_rows), min_per_class)
        chosen = np.sort(rng.choice(class_rows, size=take, replace=False))
        selected_parts.append(chosen)
        used += len(chosen)
    remaining = max_rows - used
    selected = np.unique(np.concatenate(selected_parts)) if selected_parts else np.empty(0, dtype=np.int64)
    if remaining > 0:
        leftover = np.setdiff1d(train_indices, selected, assume_unique=False)
        if len(leftover) > 0:
            extra = np.sort(rng.choice(leftover, size=min(remaining, len(leftover)), replace=False))
            selected = np.unique(np.concatenate([selected, extra]))
    if len(selected) > max_rows:
        selected = np.sort(rng.choice(selected, size=max_rows, replace=False))
    return np.sort(selected.astype(np.int64, copy=False))


def build_hf_dataset(numeric: np.ndarray, categorical: np.ndarray, labels: np.ndarray) -> Dataset:
    payload: Dict[str, Any] = {"labels": labels.astype(np.int64, copy=False)}
    if numeric.shape[1] > 0:
        payload["numeric_features"] = numeric.astype(np.float32, copy=False)
    if categorical.shape[1] > 0:
        payload["categorical_features"] = categorical.astype(np.int64, copy=False)
    dataset = Dataset.from_dict(payload)
    columns = []
    if "numeric_features" in payload:
        columns.append("numeric_features")
    if "categorical_features" in payload:
        columns.append("categorical_features")
    columns.append("labels")
    dataset.set_format(type="numpy", columns=columns)
    return dataset


class HFDatasetWrapper:
    def __init__(self, dataset: Dataset):
        self.dataset = dataset

    def __len__(self) -> int:
        return len(self.dataset)

    def __getitem__(self, index: int) -> Dict[str, np.ndarray]:
        return self.dataset[int(index)]


def collate_batch(batch: List[Dict[str, Any]]) -> Dict[str, torch.Tensor]:
    first = batch[0]
    output: Dict[str, torch.Tensor] = {
        "labels": torch.as_tensor(np.asarray([item["labels"] for item in batch], dtype=np.int64))
    }
    if "numeric_features" in first:
        output["numeric_features"] = torch.as_tensor(
            np.stack([np.asarray(item["numeric_features"], dtype=np.float32) for item in batch], axis=0)
        )
    else:
        output["numeric_features"] = torch.zeros((len(batch), 0), dtype=torch.float32)
    if "categorical_features" in first:
        output["categorical_features"] = torch.as_tensor(
            np.stack([np.asarray(item["categorical_features"], dtype=np.int64) for item in batch], axis=0)
        )
    else:
        output["categorical_features"] = torch.zeros((len(batch), 0), dtype=torch.int64)
    return output


class NumericalTokenizer(nn.Module):
    def __init__(self, n_features: int, dim: int):
        super().__init__()
        self.weight = nn.Parameter(torch.randn(n_features, dim) * 0.02)
        self.bias = nn.Parameter(torch.zeros(n_features, dim))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        if x.shape[1] == 0:
            return x.new_zeros((x.shape[0], 0, self.weight.shape[1]))
        return x.unsqueeze(-1) * self.weight.unsqueeze(0) + self.bias.unsqueeze(0)


class CompactTabTransformer(nn.Module):
    def __init__(
        self,
        n_numeric: int,
        categorical_cardinalities: Sequence[int],
        num_classes: int,
        dim: int = 64,
        depth: int = 2,
        heads: int = 4,
        dropout: float = 0.1,
    ):
        super().__init__()
        self.n_numeric = int(n_numeric)
        self.n_categorical = int(len(categorical_cardinalities))
        self.dim = int(dim)
        self.num_tokenizer = NumericalTokenizer(n_numeric, dim)
        offsets = [0]
        for size in categorical_cardinalities[:-1]:
            offsets.append(offsets[-1] + int(size))
        total_embeddings = max(1, int(sum(categorical_cardinalities)))
        self.register_buffer("cat_offsets", torch.tensor(offsets, dtype=torch.long), persistent=False)
        self.cat_embedding = nn.Embedding(total_embeddings, dim)
        self.cls_token = nn.Parameter(torch.zeros(1, 1, dim))
        self.token_dropout = nn.Dropout(dropout)
        encoder_layer = nn.TransformerEncoderLayer(
            d_model=dim,
            nhead=heads,
            dim_feedforward=dim * 2,
            dropout=dropout,
            batch_first=True,
            activation="gelu",
            norm_first=True,
        )
        self.encoder = nn.TransformerEncoder(encoder_layer, num_layers=depth)
        self.head = nn.Sequential(nn.LayerNorm(dim), nn.Linear(dim, num_classes))
        nn.init.normal_(self.cls_token, mean=0.0, std=0.02)

    def forward(self, numeric_features: torch.Tensor, categorical_features: torch.Tensor) -> torch.Tensor:
        tokens: List[torch.Tensor] = []
        batch_size = numeric_features.shape[0] if numeric_features is not None else categorical_features.shape[0]
        tokens.append(self.cls_token.expand(batch_size, -1, -1))
        if self.n_numeric > 0:
            tokens.append(self.num_tokenizer(numeric_features))
        if self.n_categorical > 0:
            cat_inputs = categorical_features + self.cat_offsets.unsqueeze(0)
            tokens.append(self.cat_embedding(cat_inputs))
        x = torch.cat(tokens, dim=1)
        x = self.token_dropout(x)
        x = self.encoder(x)
        return self.head(x[:, 0])


def infer_model_config(n_numeric: int, n_categorical: int, num_classes: int, n_train: int) -> Dict[str, Any]:
    width = 64
    depth = 2
    if n_numeric + n_categorical >= 128 or num_classes >= 20:
        width = 96
    if n_train >= 5000 and (n_numeric + n_categorical) <= 64:
        depth = 3
    heads = 4 if width % 4 == 0 else 2
    return {"dim": width, "depth": depth, "heads": heads, "dropout": 0.1}


def compute_ece(labels: np.ndarray, probabilities: np.ndarray, n_bins: int = 15) -> float:
    confidences = probabilities.max(axis=1)
    predictions = probabilities.argmax(axis=1)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for i in range(n_bins):
        if i == n_bins - 1:
            mask = (confidences >= bins[i]) & (confidences <= bins[i + 1])
        else:
            mask = (confidences >= bins[i]) & (confidences < bins[i + 1])
        if np.any(mask):
            accuracy = float(np.mean(predictions[mask] == labels[mask]))
            confidence = float(np.mean(confidences[mask]))
            weight = float(np.mean(mask))
            ece += weight * abs(accuracy - confidence)
    return float(ece)


def compute_metrics(labels: np.ndarray, probabilities: np.ndarray) -> Dict[str, float]:
    predictions = probabilities.argmax(axis=1)
    metrics = {
        "accuracy": float(accuracy_score(labels, predictions)),
        "macro_f1": float(f1_score(labels, predictions, average="macro")),
        "nll": float(log_loss(labels, probabilities, labels=list(range(probabilities.shape[1])))),
        "ece": float(compute_ece(labels, probabilities)),
    }
    if probabilities.shape[1] > 1:
        top2 = np.sort(probabilities, axis=1)[:, -2:]
        metrics["mean_margin"] = float(np.mean(top2[:, 1] - top2[:, 0]))
    return metrics


def run_inference(
    accelerator: Accelerator,
    model: nn.Module,
    dataloader: DataLoader,
    n_examples: int,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    model.eval()
    labels_parts: List[np.ndarray] = []
    logits_parts: List[np.ndarray] = []
    probs_parts: List[np.ndarray] = []
    with torch.no_grad():
        for batch in dataloader:
            logits = model(batch["numeric_features"], batch["categorical_features"])
            probabilities = torch.softmax(logits, dim=1)
            gathered_labels = accelerator.gather_for_metrics(batch["labels"])
            gathered_logits = accelerator.gather_for_metrics(logits)
            gathered_probs = accelerator.gather_for_metrics(probabilities)
            labels_parts.append(gathered_labels.detach().cpu().numpy())
            logits_parts.append(gathered_logits.detach().cpu().numpy())
            probs_parts.append(gathered_probs.detach().cpu().numpy())
    labels = np.concatenate(labels_parts, axis=0)[:n_examples]
    logits = np.concatenate(logits_parts, axis=0)[:n_examples]
    probabilities = np.concatenate(probs_parts, axis=0)[:n_examples]
    return labels, logits, probabilities


def save_scores(
    path: Path,
    indices: np.ndarray,
    labels: np.ndarray,
    logits: np.ndarray,
    probabilities: np.ndarray,
    class_names: Sequence[str],
) -> None:
    predictions = probabilities.argmax(axis=1).astype(np.int64, copy=False)
    max_probability = probabilities.max(axis=1).astype(np.float32, copy=False)
    if probabilities.shape[1] > 1:
        top2 = np.sort(probabilities, axis=1)[:, -2:]
        margin = (top2[:, 1] - top2[:, 0]).astype(np.float32, copy=False)
    else:
        margin = probabilities[:, 0].astype(np.float32, copy=False)
    np.savez(
        path,
        indices=np.asarray(indices, dtype=np.int64),
        labels=np.asarray(labels, dtype=np.int64),
        predictions=predictions,
        logits=np.asarray(logits, dtype=np.float32),
        probabilities=np.asarray(probabilities, dtype=np.float32),
        max_probability=max_probability,
        margin=margin,
        class_names=np.asarray(list(class_names), dtype=object),
    )


@dataclass
class PreparedData:
    train_numeric: np.ndarray
    train_categorical: np.ndarray
    train_labels: np.ndarray
    val_numeric: np.ndarray
    val_categorical: np.ndarray
    val_labels: np.ndarray
    test_numeric: np.ndarray
    test_categorical: np.ndarray
    test_labels: np.ndarray
    train_indices: np.ndarray
    val_indices: np.ndarray
    test_indices: np.ndarray
    numeric_columns: List[str]
    categorical_columns: List[str]
    class_names: List[str]
    categorical_cardinalities: List[int]
    numeric_stats: Dict[str, Dict[str, float]]


def prepare_data(frame: pd.DataFrame, schema: Dict[str, Any], splits: Dict[str, np.ndarray], seed: int) -> PreparedData:
    target_name = str(schema["target_name"])
    numeric_columns, categorical_columns = infer_feature_columns(frame, schema, target_name)
    train_indices = splits["train"]
    val_indices = splits["validation"]
    test_indices = splits["test"]
    base_label_to_id, _ = build_label_mapping(frame, target_name, train_indices, [val_indices, test_indices])
    full_train_labels = encode_labels(frame, target_name, train_indices, base_label_to_id)
    train_indices = maybe_downsample_train_indices(train_indices, full_train_labels, MAX_TRAIN_ROWS, seed)
    label_to_id, class_names = build_label_mapping(frame, target_name, train_indices, [val_indices, test_indices])
    numeric_stats = fit_numeric_stats(frame, train_indices, numeric_columns)
    categorical_maps = fit_categorical_maps(frame, train_indices, categorical_columns)
    categorical_cardinalities = [len(categorical_maps[col]) + 1 for col in categorical_columns]
    return PreparedData(
        train_numeric=encode_numeric(frame, train_indices, numeric_columns, numeric_stats),
        train_categorical=encode_categorical(frame, train_indices, categorical_columns, categorical_maps),
        train_labels=encode_labels(frame, target_name, train_indices, label_to_id),
        val_numeric=encode_numeric(frame, val_indices, numeric_columns, numeric_stats),
        val_categorical=encode_categorical(frame, val_indices, categorical_columns, categorical_maps),
        val_labels=encode_labels(frame, target_name, val_indices, label_to_id),
        test_numeric=encode_numeric(frame, test_indices, numeric_columns, numeric_stats),
        test_categorical=encode_categorical(frame, test_indices, categorical_columns, categorical_maps),
        test_labels=encode_labels(frame, target_name, test_indices, label_to_id),
        train_indices=train_indices,
        val_indices=val_indices,
        test_indices=test_indices,
        numeric_columns=list(numeric_columns),
        categorical_columns=list(categorical_columns),
        class_names=class_names,
        categorical_cardinalities=categorical_cardinalities,
        numeric_stats=numeric_stats,
    )


def make_dataloader(dataset: Dataset, batch_size: int, shuffle: bool) -> DataLoader:
    return DataLoader(
        HFDatasetWrapper(dataset),
        batch_size=batch_size,
        shuffle=shuffle,
        num_workers=DEFAULT_NUM_WORKERS,
        pin_memory=torch.cuda.is_available(),
        collate_fn=collate_batch,
    )


def train_one_dataset(paths: Dict[str, Path], record: Dict[str, Any], seed: int) -> Dict[str, Any]:
    slug = str(record.get("dataset_slug") or record.get("dataset_name") or record.get("data_id"))
    dataset_out_dir = paths["task_dir"] / slug / "neural_tabular"
    dataset_out_dir.mkdir(parents=True, exist_ok=True)
    started = time.time()
    safe_print(f"[{slug}] loading inputs")
    frame, metadata, schema, raw_splits = load_dataset_inputs(paths, record)
    splits = get_split_indices(raw_splits)
    prepared = prepare_data(frame, schema, splits, seed)
    if len(prepared.class_names) < 2:
        raise RuntimeError(f"{slug} has fewer than 2 classes after preprocessing")
    config = infer_model_config(
        n_numeric=prepared.train_numeric.shape[1],
        n_categorical=prepared.train_categorical.shape[1],
        num_classes=len(prepared.class_names),
        n_train=len(prepared.train_labels),
    )
    batch_size = DEFAULT_BATCH_SIZE_GPU if torch.cuda.is_available() else DEFAULT_BATCH_SIZE_CPU
    train_ds = build_hf_dataset(prepared.train_numeric, prepared.train_categorical, prepared.train_labels)
    val_ds = build_hf_dataset(prepared.val_numeric, prepared.val_categorical, prepared.val_labels)
    test_ds = build_hf_dataset(prepared.test_numeric, prepared.test_categorical, prepared.test_labels)
    train_loader = make_dataloader(train_ds, batch_size=batch_size, shuffle=True)
    eval_batch_size = min(batch_size * 2, 2048)
    val_loader = make_dataloader(val_ds, batch_size=eval_batch_size, shuffle=False)
    test_loader = make_dataloader(test_ds, batch_size=eval_batch_size, shuffle=False)
    accelerator = make_accelerator()
    model = CompactTabTransformer(
        n_numeric=prepared.train_numeric.shape[1],
        categorical_cardinalities=prepared.categorical_cardinalities,
        num_classes=len(prepared.class_names),
        **config,
    )
    optimizer = torch.optim.AdamW(model.parameters(), lr=DEFAULT_LR, weight_decay=DEFAULT_WEIGHT_DECAY)
    model, optimizer, train_loader, val_loader, test_loader = accelerator.prepare(
        model, optimizer, train_loader, val_loader, test_loader
    )
    best_val_nll = float("inf")
    best_epoch = 0
    epochs_completed = 0
    epochs_without_improvement = 0
    best_state: Optional[Dict[str, torch.Tensor]] = None
    history: List[Dict[str, Any]] = []
    stop_reason = "max_epochs"
    safe_print(f"[{slug}] training on {accelerator.device} with {len(prepared.train_labels)} train rows")
    for epoch in range(1, DEFAULT_MAX_EPOCHS + 1):
        if time.time() - started > MAX_SECONDS_PER_DATASET:
            stop_reason = "hard_time_limit"
            break
        model.train()
        epoch_loss = 0.0
        seen = 0
        for batch in train_loader:
            if time.time() - started > TRAINING_BUDGET_SECONDS:
                stop_reason = "time_budget"
                break
            optimizer.zero_grad(set_to_none=True)
            with accelerator.autocast():
                logits = model(batch["numeric_features"], batch["categorical_features"])
                loss = F.cross_entropy(logits, batch["labels"])
            accelerator.backward(loss)
            optimizer.step()
            batch_rows = int(batch["labels"].shape[0])
            epoch_loss += float(loss.detach().item()) * batch_rows
            seen += batch_rows
        if seen == 0:
            raise RuntimeError(f"{slug} produced zero training rows in epoch {epoch}")
        train_loss = epoch_loss / seen
        val_labels, val_logits, val_probabilities = run_inference(accelerator, model, val_loader, len(prepared.val_labels))
        val_metrics = compute_metrics(val_labels, val_probabilities)
        val_nll = float(val_metrics["nll"])
        history.append({"epoch": epoch, "train_loss": train_loss, "validation_metrics": val_metrics})
        epochs_completed = epoch
        safe_print(
            f"[{slug}] epoch={epoch} train_loss={train_loss:.4f} "
            f"val_nll={val_nll:.4f} val_acc={val_metrics['accuracy']:.4f}"
        )
        if val_nll + 1e-5 < best_val_nll:
            best_val_nll = val_nll
            best_epoch = epoch
            epochs_without_improvement = 0
            best_state = {
                key: value.detach().cpu().clone()
                for key, value in accelerator.unwrap_model(model).state_dict().items()
            }
        else:
            epochs_without_improvement += 1
        if stop_reason in {"time_budget", "hard_time_limit"}:
            break
        if epochs_without_improvement >= DEFAULT_PATIENCE:
            stop_reason = "early_stopping"
            break
    if best_state is None:
        raise RuntimeError(f"{slug} ended without producing a valid checkpoint")
    unwrapped_model = accelerator.unwrap_model(model)
    unwrapped_model.load_state_dict(best_state)
    checkpoint_path = dataset_out_dir / "model.pt"
    torch.save(
        {
            "state_dict": best_state,
            "class_names": prepared.class_names,
            "numeric_columns": prepared.numeric_columns,
            "categorical_columns": prepared.categorical_columns,
            "categorical_cardinalities": prepared.categorical_cardinalities,
            "numeric_stats": prepared.numeric_stats,
            "model_config": config,
            "metadata": metadata,
        },
        checkpoint_path,
    )
    val_labels, val_logits, val_probabilities = run_inference(accelerator, model, val_loader, len(prepared.val_labels))
    test_labels, test_logits, test_probabilities = run_inference(accelerator, model, test_loader, len(prepared.test_labels))
    val_scores_path = dataset_out_dir / "validation_scores.npz"
    test_scores_path = dataset_out_dir / "test_scores.npz"
    save_scores(val_scores_path, prepared.val_indices, val_labels, val_logits, val_probabilities, prepared.class_names)
    save_scores(test_scores_path, prepared.test_indices, test_labels, test_logits, test_probabilities, prepared.class_names)
    return {
        "dataset_slug": slug,
        "status": "ok",
        "runtime_sec": round(time.time() - started, 3),
        "epochs_completed": epochs_completed,
        "best_epoch": best_epoch,
        "stop_reason": stop_reason,
        "n_train_rows": int(len(prepared.train_labels)),
        "n_validation_rows": int(len(prepared.val_labels)),
        "n_test_rows": int(len(prepared.test_labels)),
        "n_numeric_features": int(len(prepared.numeric_columns)),
        "n_categorical_features": int(len(prepared.categorical_columns)),
        "n_classes": int(len(prepared.class_names)),
        "validation_metrics": compute_metrics(val_labels, val_probabilities),
        "test_metrics": compute_metrics(test_labels, test_probabilities),
        "checkpoint_path": str(checkpoint_path.relative_to(paths["task_dir"])),
        "validation_scores_path": str(val_scores_path.relative_to(paths["task_dir"])),
        "test_scores_path": str(test_scores_path.relative_to(paths["task_dir"])),
        "model_config": config,
        "history": history,
    }


def summarize_results(rows: List[Dict[str, Any]], started_at: float, runtime_info: Dict[str, Any], paths: Dict[str, Path]) -> Dict[str, Any]:
    successes = [row for row in rows if row.get("status") == "ok"]
    completion_rate = float(len(successes) / max(len(rows), 1))
    runtimes = [float(row["runtime_sec"]) for row in successes if "runtime_sec" in row]
    val_acc = [
        float(row["validation_metrics"]["accuracy"])
        for row in successes
        if isinstance(row.get("validation_metrics"), dict) and "accuracy" in row["validation_metrics"]
    ]
    test_acc = [
        float(row["test_metrics"]["accuracy"])
        for row in successes
        if isinstance(row.get("test_metrics"), dict) and "accuracy" in row["test_metrics"]
    ]
    return {
        "task": "compact_neural_tabular_model_training",
        "generated_at": utc_now_iso(),
        "project_root": str(paths["project_dir"]),
        "task_dir": str(paths["task_dir"]),
        "repo_root": str(paths["repo_root"]),
        "runtime_info": runtime_info,
        "n_datasets": len(rows),
        "n_completed": len(successes),
        "completion_rate": completion_rate,
        "success": bool(completion_rate >= 0.8),
        "total_runtime_sec": round(time.time() - started_at, 3),
        "mean_dataset_runtime_sec": float(np.mean(runtimes)) if runtimes else None,
        "mean_validation_accuracy": float(np.mean(val_acc)) if val_acc else None,
        "mean_test_accuracy": float(np.mean(test_acc)) if test_acc else None,
        "datasets": rows,
    }


def main() -> int:
    started_at = time.time()
    set_seed(SEED)
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(SEED)
    paths = resolve_paths()
    runtime_info = get_runtime_info()
    rows: List[Dict[str, Any]] = []
    try:
        records = choose_datasets(load_manifest_records(paths))
        safe_print(f"Found {len(records)} datasets under {paths['datasets_dir']}")
        for index, record in enumerate(records, start=1):
            slug = str(record.get("dataset_slug") or record.get("dataset_name") or record.get("data_id") or f"dataset_{index}")
            safe_print(f"[{index}/{len(records)}] starting {slug}")
            dataset_started = time.time()
            try:
                row = train_one_dataset(paths, record, seed=SEED + index)
            except Exception as exc:
                row = {
                    "dataset_slug": slug,
                    "status": "error",
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                    "runtime_sec": round(time.time() - dataset_started, 3),
                }
                safe_print(f"[{slug}] failed: {exc}")
            rows.append(row)
    except Exception as exc:
        fatal = {
            "task": "compact_neural_tabular_model_training",
            "generated_at": utc_now_iso(),
            "status": "error",
            "error": str(exc),
            "traceback": traceback.format_exc(),
            "runtime_info": runtime_info,
        }
        write_json(paths["task_dir"] / "training_logs.json", {"generated_at": utc_now_iso(), "datasets": rows, "fatal_error": fatal["error"]})
        write_json(paths["task_dir"] / "results.json", fatal)
        safe_print(f"fatal: {exc}")
        return 1
    summary = summarize_results(rows, started_at, runtime_info, paths)
    write_json(paths["task_dir"] / "training_logs.json", {"generated_at": utc_now_iso(), "runtime_info": runtime_info, "datasets": rows})
    write_json(paths["task_dir"] / "results.json", summary)
    safe_print(
        json.dumps(
            {
                "n_datasets": summary["n_datasets"],
                "n_completed": summary["n_completed"],
                "completion_rate": summary["completion_rate"],
                "success": summary["success"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())