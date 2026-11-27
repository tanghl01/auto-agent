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

import gc
import hashlib
import inspect
import importlib.metadata as md
import json
import math
import os
import random
import sys
import time
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.nn.functional as F
from accelerate import Accelerator
from sklearn.datasets import fetch_openml
from sklearn.metrics import accuracy_score, log_loss
from sklearn.model_selection import StratifiedShuffleSplit
from torch.utils.data import DataLoader, Dataset


def safe_print(*args: Any, **kwargs: Any) -> None:
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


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
    if isinstance(obj, torch.dtype):
        return str(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=json_default) + "\n", encoding="utf-8")


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def detect_mixed_precision() -> str:
    if torch.cuda.is_available():
        if getattr(torch.cuda, "is_bf16_supported", None) and torch.cuda.is_bf16_supported():
            return "bf16"
        return "fp16"
    return "no"


def make_accelerator(mixed_precision: str) -> Accelerator:
    signature = inspect.signature(Accelerator.__init__)
    kwargs: Dict[str, Any] = {}
    if "mixed_precision" in signature.parameters:
        kwargs["mixed_precision"] = mixed_precision
    return Accelerator(**kwargs)


def package_version(name: str) -> Optional[str]:
    try:
        return md.version(name)
    except Exception:
        return None


def sha256_of_frame(frame: pd.DataFrame) -> str:
    hashed = pd.util.hash_pandas_object(frame, index=True).values.tobytes()
    return hashlib.sha256(hashed).hexdigest()


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_index_csv(path: Path) -> List[int]:
    df = pd.read_csv(path)
    if "index" in df.columns:
        series = df["index"]
    else:
        series = df.iloc[:, 0]
    return [int(x) for x in series.tolist()]


@dataclass
class DatasetSpec:
    dataset_slug: str
    dataset_name: str
    data_id: int
    target_name: str
    feature_schema_path: Path
    splits_path: Path
    metadata_path: Path
    train_indices_path: Path
    validation_indices_path: Path
    test_indices_path: Path
    n_classes: int


@dataclass
class PreparedData:
    X_num_train: np.ndarray
    X_cat_train: np.ndarray
    y_train: np.ndarray
    X_num_val: np.ndarray
    X_cat_val: np.ndarray
    y_val: np.ndarray
    X_num_test: np.ndarray
    X_cat_test: np.ndarray
    y_test: np.ndarray
    numeric_columns: List[str]
    categorical_columns: List[str]
    category_sizes: List[int]
    label_classes: List[str]
    dataset_hash: str
    train_size_before_cap: int
    train_size_after_cap: int
    split_sizes: Dict[str, int]


class TabularDataset(Dataset):
    def __init__(self, x_num: np.ndarray, x_cat: np.ndarray, y: np.ndarray):
        self.x_num = torch.from_numpy(x_num.astype(np.float32, copy=False))
        self.x_cat = torch.from_numpy(x_cat.astype(np.int64, copy=False))
        self.y = torch.from_numpy(y.astype(np.int64, copy=False))

    def __len__(self) -> int:
        return int(self.y.shape[0])

    def __getitem__(self, idx: int) -> Dict[str, torch.Tensor]:
        return {"x_num": self.x_num[idx], "x_cat": self.x_cat[idx], "labels": self.y[idx]}


class NumericTokenizer(nn.Module):
    def __init__(self, n_num_features: int, d_token: int):
        super().__init__()
        self.weight = nn.Parameter(torch.randn(n_num_features, d_token) * 0.02)
        self.bias = nn.Parameter(torch.zeros(n_num_features, d_token))

    def forward(self, x_num: torch.Tensor) -> torch.Tensor:
        if x_num.ndim != 2:
            raise ValueError(f"Expected numeric tensor shape [batch, features], got {tuple(x_num.shape)}")
        return x_num.unsqueeze(-1) * self.weight.unsqueeze(0) + self.bias.unsqueeze(0)


class CatTokenizer(nn.Module):
    def __init__(self, category_sizes: Sequence[int], d_token: int):
        super().__init__()
        self.category_sizes = list(category_sizes)
        self.embeddings = nn.ModuleList([nn.Embedding(size, d_token) for size in self.category_sizes])
        for emb in self.embeddings:
            nn.init.normal_(emb.weight, mean=0.0, std=0.02)

    def forward(self, x_cat: torch.Tensor) -> torch.Tensor:
        if not self.embeddings:
            return x_cat.new_zeros((x_cat.shape[0], 0, 1), dtype=torch.float32)
        tokens = [emb(x_cat[:, idx]) for idx, emb in enumerate(self.embeddings)]
        return torch.stack(tokens, dim=1)


class MLPBaseline(nn.Module):
    def __init__(self, n_num_features: int, category_sizes: Sequence[int], n_classes: int, d_embed: int = 16, hidden_dims: Sequence[int] = (256, 128), dropout: float = 0.2):
        super().__init__()
        self.n_num_features = int(n_num_features)
        self.category_sizes = list(category_sizes)
        self.cat_embeddings = nn.ModuleList([nn.Embedding(size, min(d_embed, max(4, int(math.ceil(math.sqrt(size)))))) for size in self.category_sizes])
        embed_dim_total = sum(emb.embedding_dim for emb in self.cat_embeddings)
        input_dim = self.n_num_features + embed_dim_total
        layers: List[nn.Module] = []
        prev_dim = input_dim
        for hidden_dim in hidden_dims:
            layers.append(nn.Linear(prev_dim, int(hidden_dim)))
            layers.append(nn.ReLU())
            layers.append(nn.BatchNorm1d(int(hidden_dim)))
            layers.append(nn.Dropout(dropout))
            prev_dim = int(hidden_dim)
        self.backbone = nn.Sequential(*layers)
        self.head = nn.Linear(prev_dim, n_classes)

    def forward(self, x_num: torch.Tensor, x_cat: torch.Tensor) -> torch.Tensor:
        parts: List[torch.Tensor] = []
        if self.n_num_features > 0:
            parts.append(x_num)
        if self.cat_embeddings:
            cat_parts = [emb(x_cat[:, idx]) for idx, emb in enumerate(self.cat_embeddings)]
            parts.append(torch.cat(cat_parts, dim=1))
        if not parts:
            raise ValueError("Model received neither numeric nor categorical features")
        x = torch.cat(parts, dim=1)
        x = self.backbone(x)
        return self.head(x)


class TransformerBlock(nn.Module):
    def __init__(self, d_model: int, n_heads: int, attn_dropout: float, ff_dropout: float):
        super().__init__()
        self.norm1 = nn.LayerNorm(d_model)
        self.attn = nn.MultiheadAttention(d_model, n_heads, dropout=attn_dropout, batch_first=True)
        self.dropout1 = nn.Dropout(attn_dropout)
        self.norm2 = nn.LayerNorm(d_model)
        self.ff = nn.Sequential(
            nn.Linear(d_model, d_model * 4),
            nn.GELU(),
            nn.Dropout(ff_dropout),
            nn.Linear(d_model * 4, d_model),
            nn.Dropout(ff_dropout),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        attn_input = self.norm1(x)
        attn_out, _ = self.attn(attn_input, attn_input, attn_input, need_weights=False)
        x = x + self.dropout1(attn_out)
        x = x + self.ff(self.norm2(x))
        return x


class FTTransformerSmall(nn.Module):
    def __init__(self, n_num_features: int, category_sizes: Sequence[int], n_classes: int, d_token: int = 64, n_heads: int = 4, n_layers: int = 3, attn_dropout: float = 0.1, ff_dropout: float = 0.1):
        super().__init__()
        self.n_num_features = int(n_num_features)
        self.category_sizes = list(category_sizes)
        self.num_tokenizer = NumericTokenizer(self.n_num_features, d_token) if self.n_num_features > 0 else None
        self.cat_tokenizer = CatTokenizer(self.category_sizes, d_token) if self.category_sizes else None
        self.cls_token = nn.Parameter(torch.zeros(1, 1, d_token))
        self.blocks = nn.ModuleList([TransformerBlock(d_token, n_heads, attn_dropout, ff_dropout) for _ in range(n_layers)])
        self.norm = nn.LayerNorm(d_token)
        self.head = nn.Sequential(nn.Linear(d_token, d_token), nn.ReLU(), nn.Dropout(ff_dropout), nn.Linear(d_token, n_classes))
        nn.init.normal_(self.cls_token, mean=0.0, std=0.02)

    def forward(self, x_num: torch.Tensor, x_cat: torch.Tensor) -> torch.Tensor:
        tokens: List[torch.Tensor] = []
        if self.num_tokenizer is not None:
            tokens.append(self.num_tokenizer(x_num))
        if self.cat_tokenizer is not None:
            tokens.append(self.cat_tokenizer(x_cat).to(dtype=x_num.dtype if x_num.numel() else torch.float32))
        if not tokens:
            raise ValueError("Model received neither numeric nor categorical features")
        x = torch.cat(tokens, dim=1)
        cls = self.cls_token.expand(x.shape[0], -1, -1).to(dtype=x.dtype, device=x.device)
        x = torch.cat([cls, x], dim=1)
        for block in self.blocks:
            x = block(x)
        x = self.norm(x[:, 0])
        return self.head(x)


def select_datasets(manifest: Dict[str, Any], task01_root: Path) -> List[DatasetSpec]:
    specs: List[DatasetSpec] = []
    datasets = manifest.get("datasets", [])
    if not isinstance(datasets, list) or not datasets:
        raise RuntimeError("task_01 manifest does not contain a non-empty 'datasets' list")
    for item in datasets:
        dataset_slug = str(item["dataset_slug"])
        dataset_dir = task01_root / "datasets" / dataset_slug
        validation_path = dataset_dir / "calibration_indices.csv"
        if not validation_path.exists():
            validation_path = dataset_dir / "validation_indices.csv"
        spec = DatasetSpec(
            dataset_slug=dataset_slug,
            dataset_name=str(item["dataset_name"]),
            data_id=int(item["data_id"]),
            target_name=str(item["target_name"]),
            feature_schema_path=dataset_dir / "feature_schema.json",
            splits_path=dataset_dir / "splits.json",
            metadata_path=dataset_dir / "metadata.json",
            train_indices_path=dataset_dir / "train_indices.csv",
            validation_indices_path=validation_path,
            test_indices_path=dataset_dir / "test_indices.csv",
            n_classes=int(item["n_classes"]),
        )
        required = [
            spec.feature_schema_path,
            spec.splits_path,
            spec.metadata_path,
            spec.train_indices_path,
            spec.validation_indices_path,
            spec.test_indices_path,
        ]
        missing = [str(path) for path in required if not path.exists()]
        if missing:
            raise FileNotFoundError(f"Missing task_01 artifacts for {dataset_slug}: {missing}")
        specs.append(spec)
    return specs


def load_openml_frame(data_id: int, target_name: str) -> pd.DataFrame:
    bunch = fetch_openml(data_id=data_id, as_frame=True, parser="auto")
    frame = getattr(bunch, "frame", None)
    if frame is None:
        frame = pd.DataFrame(bunch.data)
        frame[target_name] = pd.Series(bunch.target, name=target_name)
    else:
        frame = frame.copy()
        if target_name not in frame.columns:
            frame[target_name] = pd.Series(bunch.target, index=frame.index, name=target_name)
    if target_name not in frame.columns:
        raise RuntimeError(f"Target column '{target_name}' not found after loading OpenML dataset {data_id}")
    return frame


def sample_train_indices(indices: Sequence[int], labels: Sequence[int], max_train_rows: int, seed: int) -> np.ndarray:
    indices_array = np.asarray(indices, dtype=np.int64)
    labels_array = np.asarray(labels, dtype=np.int64)
    if indices_array.shape[0] <= max_train_rows:
        return indices_array
    splitter = StratifiedShuffleSplit(n_splits=1, train_size=max_train_rows, random_state=seed)
    selected, _ = next(splitter.split(indices_array, labels_array))
    return np.sort(indices_array[selected])


def fit_numeric(train_df: pd.DataFrame, val_df: pd.DataFrame, test_df: pd.DataFrame, numeric_columns: Sequence[str]) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    if not numeric_columns:
        zeros = np.zeros((len(train_df), 0), dtype=np.float32)
        return zeros, np.zeros((len(val_df), 0), dtype=np.float32), np.zeros((len(test_df), 0), dtype=np.float32)
    train_num = train_df.loc[:, numeric_columns].apply(pd.to_numeric, errors="coerce").astype(np.float32)
    val_num = val_df.loc[:, numeric_columns].apply(pd.to_numeric, errors="coerce").astype(np.float32)
    test_num = test_df.loc[:, numeric_columns].apply(pd.to_numeric, errors="coerce").astype(np.float32)
    medians = train_num.median(axis=0).fillna(0.0)
    train_num = train_num.fillna(medians)
    val_num = val_num.fillna(medians)
    test_num = test_num.fillna(medians)
    means = train_num.mean(axis=0)
    stds = train_num.std(axis=0).replace(0.0, 1.0).fillna(1.0)
    train_arr = ((train_num - means) / stds).to_numpy(dtype=np.float32, copy=True)
    val_arr = ((val_num - means) / stds).to_numpy(dtype=np.float32, copy=True)
    test_arr = ((test_num - means) / stds).to_numpy(dtype=np.float32, copy=True)
    return train_arr, val_arr, test_arr


def fit_categorical(train_df: pd.DataFrame, val_df: pd.DataFrame, test_df: pd.DataFrame, categorical_columns: Sequence[str]) -> Tuple[np.ndarray, np.ndarray, np.ndarray, List[int]]:
    if not categorical_columns:
        zeros = np.zeros((len(train_df), 0), dtype=np.int64)
        return zeros, np.zeros((len(val_df), 0), dtype=np.int64), np.zeros((len(test_df), 0), dtype=np.int64), []
    train_codes: List[np.ndarray] = []
    val_codes: List[np.ndarray] = []
    test_codes: List[np.ndarray] = []
    category_sizes: List[int] = []
    for col in categorical_columns:
        train_series = train_df[col].astype("string").fillna("__MISSING__")
        val_series = val_df[col].astype("string").fillna("__MISSING__")
        test_series = test_df[col].astype("string").fillna("__MISSING__")
        known = pd.Index(sorted(train_series.dropna().unique().tolist()))
        mapping = {value: idx + 1 for idx, value in enumerate(known)}

        def encode(series: pd.Series) -> np.ndarray:
            return series.map(mapping).fillna(0).astype(np.int64).to_numpy(copy=True)

        train_codes.append(encode(train_series))
        val_codes.append(encode(val_series))
        test_codes.append(encode(test_series))
        category_sizes.append(len(mapping) + 1)
    return (
        np.stack(train_codes, axis=1).astype(np.int64, copy=False),
        np.stack(val_codes, axis=1).astype(np.int64, copy=False),
        np.stack(test_codes, axis=1).astype(np.int64, copy=False),
        category_sizes,
    )


def prepare_data(spec: DatasetSpec, train_cap: int, seed: int) -> PreparedData:
    schema = read_json(spec.feature_schema_path)
    frame = load_openml_frame(spec.data_id, spec.target_name)
    dataset_hash = sha256_of_frame(frame)
    train_indices = read_index_csv(spec.train_indices_path)
    validation_indices = read_index_csv(spec.validation_indices_path)
    test_indices = read_index_csv(spec.test_indices_path)
    if max(train_indices + validation_indices + test_indices) >= len(frame):
        raise IndexError(f"Split indices exceed frame length for {spec.dataset_slug}")
    label_series_full = frame[spec.target_name].astype("string")
    label_classes = sorted(label_series_full.dropna().unique().tolist())
    label_to_index = {label: idx for idx, label in enumerate(label_classes)}
    train_labels_full = [label_to_index[str(v)] for v in label_series_full.iloc[train_indices].tolist()]
    capped_train_indices = sample_train_indices(train_indices, train_labels_full, train_cap, seed)
    train_df = frame.iloc[capped_train_indices].reset_index(drop=True)
    val_df = frame.iloc[validation_indices].reset_index(drop=True)
    test_df = frame.iloc[test_indices].reset_index(drop=True)
    numeric_columns = list(schema.get("numeric_columns", []))
    categorical_columns = list(schema.get("categorical_columns", []))
    if not numeric_columns and not categorical_columns:
        for col in frame.columns:
            if col == spec.target_name:
                continue
            if pd.api.types.is_numeric_dtype(frame[col]):
                numeric_columns.append(col)
            else:
                categorical_columns.append(col)
    x_num_train, x_num_val, x_num_test = fit_numeric(train_df, val_df, test_df, numeric_columns)
    x_cat_train, x_cat_val, x_cat_test, category_sizes = fit_categorical(train_df, val_df, test_df, categorical_columns)

    def encode_labels(df: pd.DataFrame) -> np.ndarray:
        return df[spec.target_name].astype("string").map(label_to_index).astype(np.int64).to_numpy(copy=True)

    return PreparedData(
        X_num_train=x_num_train,
        X_cat_train=x_cat_train,
        y_train=encode_labels(train_df),
        X_num_val=x_num_val,
        X_cat_val=x_cat_val,
        y_val=encode_labels(val_df),
        X_num_test=x_num_test,
        X_cat_test=x_cat_test,
        y_test=encode_labels(test_df),
        numeric_columns=numeric_columns,
        categorical_columns=categorical_columns,
        category_sizes=category_sizes,
        label_classes=label_classes,
        dataset_hash=dataset_hash,
        train_size_before_cap=len(train_indices),
        train_size_after_cap=len(capped_train_indices),
        split_sizes={"train": len(capped_train_indices), "validation": len(validation_indices), "test": len(test_indices)},
    )


def make_loaders(data: PreparedData, batch_size: int) -> Tuple[DataLoader, DataLoader, DataLoader]:
    pin_memory = torch.cuda.is_available()
    train_loader = DataLoader(
        TabularDataset(data.X_num_train, data.X_cat_train, data.y_train),
        batch_size=batch_size,
        shuffle=True,
        drop_last=False,
        num_workers=0,
        pin_memory=pin_memory,
    )
    eval_batch_size = min(max(batch_size * 2, batch_size), 4096)
    val_loader = DataLoader(
        TabularDataset(data.X_num_val, data.X_cat_val, data.y_val),
        batch_size=eval_batch_size,
        shuffle=False,
        drop_last=False,
        num_workers=0,
        pin_memory=pin_memory,
    )
    test_loader = DataLoader(
        TabularDataset(data.X_num_test, data.X_cat_test, data.y_test),
        batch_size=eval_batch_size,
        shuffle=False,
        drop_last=False,
        num_workers=0,
        pin_memory=pin_memory,
    )
    return train_loader, val_loader, test_loader


def build_model(family: str, data: PreparedData, n_classes: int) -> nn.Module:
    if family == "mlp":
        return MLPBaseline(
            n_num_features=data.X_num_train.shape[1],
            category_sizes=data.category_sizes,
            n_classes=n_classes,
            d_embed=16,
            hidden_dims=(256, 128),
            dropout=0.2,
        )
    if family == "ft_transformer":
        return FTTransformerSmall(
            n_num_features=data.X_num_train.shape[1],
            category_sizes=data.category_sizes,
            n_classes=n_classes,
            d_token=64,
            n_heads=4,
            n_layers=3,
            attn_dropout=0.1,
            ff_dropout=0.1,
        )
    raise ValueError(f"Unknown model family: {family}")


def parameter_count(model: nn.Module) -> int:
    return sum(int(p.numel()) for p in model.parameters() if p.requires_grad)


def evaluate(model: nn.Module, loader: DataLoader, accelerator: Accelerator) -> Dict[str, Any]:
    model.eval()
    losses: List[float] = []
    logits_parts: List[np.ndarray] = []
    labels_parts: List[np.ndarray] = []
    with torch.no_grad():
        for batch in loader:
            logits = model(batch["x_num"], batch["x_cat"])
            loss = F.cross_entropy(logits, batch["labels"])
            losses.append(float(accelerator.gather_for_metrics(loss.detach()).mean().cpu().item()))
            logits_g = accelerator.gather_for_metrics(logits.detach())
            labels_g = accelerator.gather_for_metrics(batch["labels"].detach())
            if accelerator.is_main_process:
                logits_parts.append(logits_g.float().cpu().numpy())
                labels_parts.append(labels_g.long().cpu().numpy())
    if not accelerator.is_main_process:
        return {}
    logits = np.concatenate(logits_parts, axis=0) if logits_parts else np.zeros((0, 0), dtype=np.float32)
    labels = np.concatenate(labels_parts, axis=0) if labels_parts else np.zeros((0,), dtype=np.int64)
    probs = torch.softmax(torch.from_numpy(logits), dim=1).numpy() if logits.size else np.zeros_like(logits)
    preds = probs.argmax(axis=1).astype(np.int64, copy=False) if probs.size else np.zeros((0,), dtype=np.int64)
    metrics = {
        "loss": float(np.mean(losses)) if losses else float("nan"),
        "accuracy": float(accuracy_score(labels, preds)) if labels.size else float("nan"),
        "log_loss": float(log_loss(labels, probs, labels=list(range(probs.shape[1])))) if labels.size and probs.size else float("nan"),
        "n_examples": int(labels.shape[0]),
    }
    return {"metrics": metrics, "logits": logits, "probabilities": probs, "predictions": preds, "labels": labels}


def save_prediction_artifact(path: Path, payload: Dict[str, Any], label_classes: Sequence[str]) -> None:
    np.savez_compressed(
        path,
        logits=payload["logits"].astype(np.float32, copy=False),
        probabilities=payload["probabilities"].astype(np.float32, copy=False),
        predictions=payload["predictions"].astype(np.int64, copy=False),
        labels=payload["labels"].astype(np.int64, copy=False),
        label_classes=np.asarray(label_classes, dtype=object),
    )


def train_one_run(
    spec: DatasetSpec,
    data: PreparedData,
    family: str,
    seed: int,
    output_dir: Path,
    mixed_precision: str,
    max_runtime_seconds: int,
) -> Dict[str, Any]:
    set_seed(seed)
    config_by_family = {
        "mlp": {"batch_size": 512, "learning_rate": 1e-3, "weight_decay": 1e-5, "max_epochs": 50, "patience": 8},
        "ft_transformer": {"batch_size": 256, "learning_rate": 8e-4, "weight_decay": 1e-5, "max_epochs": 50, "patience": 8},
    }
    cfg = config_by_family[family]
    accelerator = make_accelerator(mixed_precision=mixed_precision)
    train_loader, val_loader, test_loader = make_loaders(data, batch_size=int(cfg["batch_size"]))
    model = build_model(family, data, n_classes=len(data.label_classes))
    optimizer = torch.optim.AdamW(model.parameters(), lr=float(cfg["learning_rate"]), weight_decay=float(cfg["weight_decay"]))
    steps_per_epoch = max(1, math.ceil(len(train_loader.dataset) / int(cfg["batch_size"])))
    total_steps = max(1, int(cfg["max_epochs"]) * steps_per_epoch)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=total_steps)
    model, optimizer, train_loader, val_loader, test_loader, scheduler = accelerator.prepare(
        model, optimizer, train_loader, val_loader, test_loader, scheduler
    )
    run_dir = ensure_dir(output_dir / spec.dataset_slug / family / f"seed_{seed}")
    epoch_logs: List[Dict[str, Any]] = []
    best_val_loss = float("inf")
    best_state: Optional[Dict[str, torch.Tensor]] = None
    patience_counter = 0
    start_time = time.perf_counter()
    completed_reason = "max_epochs"
    global_step = 0

    for epoch in range(1, int(cfg["max_epochs"]) + 1):
        model.train()
        train_losses: List[float] = []
        for batch in train_loader:
            optimizer.zero_grad(set_to_none=True)
            logits = model(batch["x_num"], batch["x_cat"])
            loss = F.cross_entropy(logits, batch["labels"])
            accelerator.backward(loss)
            optimizer.step()
            scheduler.step()
            train_losses.append(float(loss.detach().float().cpu().item()))
            global_step += 1
            if time.perf_counter() - start_time > max_runtime_seconds:
                completed_reason = "time_budget"
                break
        val_eval = evaluate(model, val_loader, accelerator)
        if accelerator.is_main_process:
            train_loss = float(np.mean(train_losses)) if train_losses else float("nan")
            val_metrics = val_eval["metrics"]
            epoch_log = {
                "epoch": epoch,
                "global_step": global_step,
                "train_loss": train_loss,
                "validation_loss": float(val_metrics["loss"]),
                "validation_accuracy": float(val_metrics["accuracy"]),
                "validation_log_loss": float(val_metrics["log_loss"]),
                "elapsed_seconds": float(time.perf_counter() - start_time),
                "learning_rate": float(optimizer.param_groups[0]["lr"]),
            }
            epoch_logs.append(epoch_log)
            safe_print(
                f"[{spec.dataset_slug}][{family}][seed={seed}] "
                f"epoch={epoch} train_loss={train_loss:.4f} val_loss={val_metrics['loss']:.4f} "
                f"val_acc={val_metrics['accuracy']:.4f} elapsed={epoch_log['elapsed_seconds']:.1f}s"
            )
            if val_metrics["loss"] < best_val_loss - 1e-6:
                best_val_loss = float(val_metrics["loss"])
                best_state = {k: v.detach().cpu().clone() for k, v in accelerator.unwrap_model(model).state_dict().items()}
                patience_counter = 0
            else:
                patience_counter += 1
                if patience_counter >= int(cfg["patience"]):
                    completed_reason = "early_stopping"
        accelerator.wait_for_everyone()
        stop_flag = completed_reason in {"time_budget", "early_stopping"}
        if stop_flag:
            break

    if accelerator.is_main_process and best_state is None:
        best_state = {k: v.detach().cpu().clone() for k, v in accelerator.unwrap_model(model).state_dict().items()}
    accelerator.wait_for_everyone()
    unwrapped = accelerator.unwrap_model(model)
    if best_state is not None:
        unwrapped.load_state_dict(best_state)
    accelerator.wait_for_everyone()

    val_eval = evaluate(model, val_loader, accelerator)
    test_eval = evaluate(model, test_loader, accelerator)
    train_eval = evaluate(model, train_loader, accelerator)
    accelerator.wait_for_everyone()

    if not accelerator.is_main_process:
        return {}

    checkpoint_path = run_dir / "model.pt"
    torch.save(
        {
            "model_family": family,
            "seed": seed,
            "dataset_slug": spec.dataset_slug,
            "dataset_name": spec.dataset_name,
            "data_id": spec.data_id,
            "target_name": spec.target_name,
            "state_dict": best_state if best_state is not None else unwrapped.state_dict(),
            "label_classes": data.label_classes,
            "numeric_columns": data.numeric_columns,
            "categorical_columns": data.categorical_columns,
            "category_sizes": data.category_sizes,
            "config": cfg,
            "mixed_precision": mixed_precision,
            "parameter_count": parameter_count(unwrapped),
        },
        checkpoint_path,
    )
    save_prediction_artifact(run_dir / "validation_predictions.npz", val_eval, data.label_classes)
    save_prediction_artifact(run_dir / "test_predictions.npz", test_eval, data.label_classes)
    pd.DataFrame(epoch_logs).to_csv(run_dir / "training_log.csv", index=False)

    metadata = {
        "dataset_slug": spec.dataset_slug,
        "dataset_name": spec.dataset_name,
        "data_id": spec.data_id,
        "target_name": spec.target_name,
        "seed": seed,
        "model_family": family,
        "n_rows_total": int(sum(data.split_sizes.values())),
        "n_features": int(len(data.numeric_columns) + len(data.categorical_columns)),
        "n_numeric_features": int(len(data.numeric_columns)),
        "n_categorical_features": int(len(data.categorical_columns)),
        "n_classes": int(len(data.label_classes)),
        "split_sizes": data.split_sizes,
        "train_size_before_cap": int(data.train_size_before_cap),
        "train_size_after_cap": int(data.train_size_after_cap),
        "validation_metrics": val_eval["metrics"],
        "test_metrics": test_eval["metrics"],
        "train_metrics": train_eval["metrics"],
        "training_time_seconds": float(time.perf_counter() - start_time),
        "completed_reason": completed_reason,
        "mixed_precision": mixed_precision,
        "parameter_count": parameter_count(unwrapped),
        "dataset_hash": data.dataset_hash,
        "artifact_paths": [
            str(checkpoint_path.relative_to(output_dir.parent)),
            str((run_dir / "validation_predictions.npz").relative_to(output_dir.parent)),
            str((run_dir / "test_predictions.npz").relative_to(output_dir.parent)),
            str((run_dir / "training_log.csv").relative_to(output_dir.parent)),
        ],
        "completed_at": utc_now(),
    }
    write_json(run_dir / "metadata.json", metadata)
    del accelerator, model, optimizer, scheduler, train_loader, val_loader, test_loader
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    return metadata


def maybe_build_research_seeds(results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not results:
        return []
    df = pd.DataFrame(results)
    required = {"dataset_slug", "seed", "model_family"}
    if not required.issubset(df.columns):
        return []
    metric_columns = [col for col in df.columns if col.endswith("_metrics")]
    selected_metric_key = None
    for key in ("validation_metrics", "test_metrics", "train_metrics"):
        if key in metric_columns:
            selected_metric_key = key
            break
    if selected_metric_key is None:
        return []
    expanded = pd.json_normalize(df[selected_metric_key]).add_prefix(f"{selected_metric_key}.")
    merged = pd.concat([df.drop(columns=[selected_metric_key]), expanded], axis=1)
    score_col = f"{selected_metric_key}.accuracy"
    if score_col not in merged.columns:
        available_accuracy_cols = sorted([col for col in merged.columns if col.endswith(".accuracy")])
        if available_accuracy_cols:
            score_col = available_accuracy_cols[0]
        else:
            return []
    pivot = merged.pivot_table(index=["dataset_slug", "seed"], columns="model_family", values=score_col, aggfunc="mean").reset_index()
    if "mlp" not in pivot.columns or "ft_transformer" not in pivot.columns:
        return []
    pivot["gap"] = pivot["ft_transformer"] - pivot["mlp"]
    surprising = pivot[pivot["gap"] <= -0.05].sort_values("gap")
    seeds: List[Dict[str, Any]] = []
    for _, row in surprising.iterrows():
        dataset_slug = str(row["dataset_slug"])
        seed = int(row["seed"])
        dataset_rows = merged[(merged["dataset_slug"] == dataset_slug) & (merged["seed"] == seed)]
        evidence_paths = sorted({path for paths in dataset_rows["artifact_paths"].tolist() for path in paths[:3]})
        seeds.append(
            {
                "title": f"Small FT-Transformer underperforms compact MLP on {dataset_slug} for seed {seed}",
                "summary": (
                    f"Using identical splits and capped training size, the transformer-style model trailed the MLP by "
                    f"{abs(float(row['gap'])):.3f} absolute validation accuracy."
                ),
                "seed_type": "negative_result",
                "trigger": {
                    "dataset_slug": dataset_slug,
                    "seed": seed,
                    "metric": score_col,
                    "mlp_score": float(row["mlp"]),
                    "ft_transformer_score": float(row["ft_transformer"]),
                    "absolute_gap": float(row["gap"]),
                },
                "follow_up_questions": [
                    "Is the gap driven by low-cardinality categorical features, class imbalance, or limited training rows?",
                    "Does increasing transformer depth or token width close the gap under the same runtime budget?",
                    "Are calibration metrics worse even when accuracy is similar?",
                ],
                "tags": ["tabular", "neural", "negative_result", "mlp", "transformer"],
                "confidence": "medium",
                "evidence_paths": evidence_paths,
            }
        )
    return seeds


def main() -> int:
    project_root = Path(__file__).resolve().parent
    task01_root = project_root.parent / "task_01"
    results_path = project_root / "results.json"
    artifacts_dir = ensure_dir(project_root / "artifacts")
    run_started_at = utc_now()

    config = {
        "seeds": [0, 1, 2],
        "model_families": ["mlp", "ft_transformer"],
        "max_train_rows": 10000,
        "max_runtime_seconds_per_run": 1800,
        "mixed_precision": detect_mixed_precision(),
        "device": "cuda" if torch.cuda.is_available() else "cpu",
    }

    summary: Dict[str, Any] = {
        "started_at": run_started_at,
        "project_root": str(project_root),
        "task01_root": str(task01_root),
        "config": config,
        "environment": {
            "python": sys.version,
            "torch": package_version("torch"),
            "accelerate": package_version("accelerate"),
            "transformers": package_version("transformers"),
            "numpy": package_version("numpy"),
            "pandas": package_version("pandas"),
            "scikit_learn": package_version("scikit-learn"),
            "cuda_available": bool(torch.cuda.is_available()),
            "cuda_device_count": int(torch.cuda.device_count()) if torch.cuda.is_available() else 0,
            "cuda_device_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
            "accelerator_signature": str(inspect.signature(Accelerator.__init__)),
        },
        "runs": [],
        "errors": [],
    }

    try:
        manifest_path = task01_root / "datasets" / "manifest.json"
        if not manifest_path.exists():
            manifest_path = task01_root / "manifest.json"
        if not manifest_path.exists():
            raise FileNotFoundError(f"Could not find task_01 manifest under {task01_root}")
        manifest = read_json(manifest_path)
        dataset_specs = select_datasets(manifest, task01_root)
        safe_print(f"Found {len(dataset_specs)} datasets in task_01 manifest")

        for spec in dataset_specs:
            safe_print(f"Loading dataset {spec.dataset_slug} (OpenML data_id={spec.data_id})")
            try:
                for seed in config["seeds"]:
                    prepared = prepare_data(spec, train_cap=int(config["max_train_rows"]), seed=int(seed))
                    for family in config["model_families"]:
                        safe_print(f"Training {family} on {spec.dataset_slug} seed={seed}")
                        metadata = train_one_run(
                            spec=spec,
                            data=prepared,
                            family=str(family),
                            seed=int(seed),
                            output_dir=artifacts_dir,
                            mixed_precision=str(config["mixed_precision"]),
                            max_runtime_seconds=int(config["max_runtime_seconds_per_run"]),
                        )
                        if metadata:
                            summary["runs"].append(metadata)
                    del prepared
                    gc.collect()
                    if torch.cuda.is_available():
                        torch.cuda.empty_cache()
            except Exception as exc:
                error = {
                    "dataset_slug": spec.dataset_slug,
                    "error_type": type(exc).__name__,
                    "message": str(exc),
                    "traceback": traceback.format_exc(),
                    "failed_at": utc_now(),
                }
                summary["errors"].append(error)
                safe_print(f"ERROR [{spec.dataset_slug}]: {exc}")

        if summary["runs"]:
            runs_df = pd.DataFrame(summary["runs"])
            summary["aggregate"] = {
                "n_completed_runs": int(len(summary["runs"])),
                "n_failed_datasets": int(len(summary["errors"])),
                "mean_validation_accuracy": float(
                    np.nanmean([row.get("validation_metrics", {}).get("accuracy", np.nan) for row in summary["runs"]])
                ),
                "mean_test_accuracy": float(
                    np.nanmean([row.get("test_metrics", {}).get("accuracy", np.nan) for row in summary["runs"]])
                ),
                "max_training_time_seconds": float(runs_df["training_time_seconds"].max()) if "training_time_seconds" in runs_df.columns else None,
            }
        else:
            summary["aggregate"] = {"n_completed_runs": 0, "n_failed_datasets": int(len(summary["errors"]))}

        research_seeds = maybe_build_research_seeds(summary["runs"])
        if research_seeds:
            summary["research_seeds"] = research_seeds
            write_json(project_root / "research_seeds.json", research_seeds)
        summary["completed_at"] = utc_now()
        write_json(results_path, summary)
        safe_print(f"Wrote summary to {results_path}")
        return 0 if summary["runs"] else 1
    except Exception as exc:
        failure = {
            "started_at": run_started_at,
            "failed_at": utc_now(),
            "error_type": type(exc).__name__,
            "message": str(exc),
            "traceback": traceback.format_exc(),
            "partial_summary": summary,
        }
        write_json(results_path, failure)
        safe_print(f"Fatal error: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())