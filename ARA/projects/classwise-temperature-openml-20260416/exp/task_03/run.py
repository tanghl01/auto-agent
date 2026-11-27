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

import contextlib
import inspect
import io
import json
import math
import os
import random
import sys
import time
import traceback
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


def safe_print(*args: Any, **kwargs: Any) -> None:
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


ROOT = Path(__file__).resolve().parent
TASK01_ROOT = ROOT.parent / "task_01"
TASK01_DATASETS_DIR = TASK01_ROOT / "datasets"
RESULTS_PATH = ROOT / "results.json"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def json_default(obj: Any) -> Any:
    if isinstance(obj, Path):
        return str(obj)
    try:
        import numpy as np
    except Exception:
        np = None
    if np is not None:
        if isinstance(obj, np.integer):
            return int(obj)
        if isinstance(obj, np.floating):
            return float(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, np.bool_):
            return bool(obj)
    return str(obj)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=False, default=json_default) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, default=json_default) + "\n")


def sanitize_name(text: str) -> str:
    chars = []
    for ch in str(text):
        if ch.isalnum() or ch in ("-", "_", "."):
            chars.append(ch)
        else:
            chars.append("-")
    out = "".join(chars).strip("-")
    return out or "item"


def set_seed(seed: int) -> None:
    random.seed(seed)
    try:
        import numpy as np
        np.random.seed(seed)
    except Exception:
        pass
    try:
        import torch
        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
    except Exception:
        pass


def detect_versions() -> Dict[str, Optional[str]]:
    import importlib.metadata as md

    packages = [
        "numpy",
        "pandas",
        "scikit-learn",
        "torch",
        "accelerate",
        "transformers",
        "datasets",
        "peft",
    ]
    versions: Dict[str, Optional[str]] = {}
    for package in packages:
        try:
            versions[package] = md.version(package)
        except Exception:
            versions[package] = None
    return versions


def load_manifest() -> Dict[str, Any]:
    manifest_path = TASK01_DATASETS_DIR / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing manifest: {manifest_path}")
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def available_dataset_entries(manifest: Dict[str, Any]) -> List[Dict[str, Any]]:
    entries: List[Dict[str, Any]] = []
    for item in manifest.get("datasets", []):
        dataset_slug = item.get("dataset_slug")
        if not dataset_slug:
            continue
        dataset_dir = TASK01_DATASETS_DIR / dataset_slug
        metadata_path = dataset_dir / "metadata.json"
        schema_path = dataset_dir / "feature_schema.json"
        splits_path = dataset_dir / "splits.json"
        if not (dataset_dir.exists() and metadata_path.exists() and schema_path.exists() and splits_path.exists()):
            continue
        enriched = dict(item)
        enriched["dataset_dir"] = dataset_dir
        enriched["metadata_path"] = metadata_path
        enriched["schema_path_abs"] = schema_path
        enriched["splits_path_abs"] = splits_path
        entries.append(enriched)
    return entries


def choose_datasets(entries: List[Dict[str, Any]], limit: int) -> List[Dict[str, Any]]:
    preferred = sorted(
        entries,
        key=lambda row: (
            int(row.get("n_categorical_features", 0) > 0),
            int(row.get("n_rows", 0)),
            int(row.get("n_features_used", 0)),
        ),
    )
    if limit <= 0:
        return preferred
    return preferred[:limit]


def import_training_dependencies() -> Dict[str, Any]:
    missing: List[str] = []
    modules: Dict[str, Any] = {}
    for name, import_name in [
        ("numpy", "numpy"),
        ("pandas", "pandas"),
        ("sklearn.datasets", "sklearn.datasets"),
        ("sklearn.metrics", "sklearn.metrics"),
        ("torch", "torch"),
        ("accelerate", "accelerate"),
    ]:
        try:
            modules[name] = __import__(import_name, fromlist=["dummy"])
        except Exception:
            missing.append(import_name)
    if missing:
        raise ImportError("Missing required packages: " + ", ".join(missing))
    return modules


@dataclass
class Config:
    dataset_limit: int = 2
    seed_list: Tuple[int, ...] = (42,)
    max_train_rows: int = 10000
    max_epochs: int = 50
    early_stopping_patience: int = 8
    batch_size: int = 256
    eval_batch_size: int = 1024
    learning_rate: float = 1e-3
    weight_decay: float = 1e-5
    max_run_seconds: int = 1700
    num_workers: int = 0
    gradient_clip_norm: float = 1.0
    log_every_epochs: int = 1
    transformer_width: int = 128
    transformer_depth: int = 3
    transformer_heads: int = 8
    transformer_dropout: float = 0.1
    mlp_width: int = 256
    mlp_depth: int = 3
    mlp_dropout: float = 0.1


def load_config() -> Config:
    cfg = Config()
    if os.environ.get("TASK03_DATASET_LIMIT"):
        cfg.dataset_limit = max(1, int(os.environ["TASK03_DATASET_LIMIT"]))
    if os.environ.get("TASK03_SEEDS"):
        seeds = [int(x.strip()) for x in os.environ["TASK03_SEEDS"].split(",") if x.strip()]
        if seeds:
            cfg.seed_list = tuple(seeds)
    for env_name, attr, cast in [
        ("TASK03_MAX_TRAIN_ROWS", "max_train_rows", int),
        ("TASK03_MAX_EPOCHS", "max_epochs", int),
        ("TASK03_PATIENCE", "early_stopping_patience", int),
        ("TASK03_BATCH_SIZE", "batch_size", int),
        ("TASK03_EVAL_BATCH_SIZE", "eval_batch_size", int),
        ("TASK03_LR", "learning_rate", float),
        ("TASK03_WEIGHT_DECAY", "weight_decay", float),
        ("TASK03_MAX_RUN_SECONDS", "max_run_seconds", int),
    ]:
        if os.environ.get(env_name):
            setattr(cfg, attr, cast(os.environ[env_name]))
    return cfg


def inspect_environment() -> Dict[str, Any]:
    info: Dict[str, Any] = {
        "python_executable": sys.executable,
        "python_version": sys.version,
        "cwd": str(Path.cwd()),
        "project_root": str(ROOT),
        "task01_root": str(TASK01_ROOT),
        "started_at": utc_now(),
        "package_versions": detect_versions(),
    }
    try:
        import torch

        info["cuda_available"] = bool(torch.cuda.is_available())
        info["cuda_device_count"] = int(torch.cuda.device_count())
        if torch.cuda.is_available():
            info["cuda_device_name"] = str(torch.cuda.get_device_name(0))
            props = torch.cuda.get_device_properties(0)
            info["cuda_total_memory_gb"] = round(props.total_memory / (1024 ** 3), 3)
        else:
            info["cuda_device_name"] = None
            info["cuda_total_memory_gb"] = None
    except Exception as exc:
        info["cuda_probe_error"] = repr(exc)
    return info


def build_accelerator():
    from accelerate import Accelerator
    import torch

    accelerator_sig = inspect.signature(Accelerator.__init__)
    kwargs: Dict[str, Any] = {}
    if "mixed_precision" in accelerator_sig.parameters:
        if torch.cuda.is_available():
            if torch.cuda.is_bf16_supported():
                kwargs["mixed_precision"] = "bf16"
            else:
                kwargs["mixed_precision"] = "fp16"
    return Accelerator(**kwargs)


def infer_target_name(bunch: Any, frame: Any) -> str:
    target_name = getattr(getattr(bunch, "target", None), "name", None)
    if not target_name:
        target_names = getattr(bunch, "target_names", None)
        if isinstance(target_names, list) and target_names:
            target_name = target_names[0]
    details = getattr(bunch, "details", {}) or {}
    if not target_name:
        target_name = details.get("default_target_attribute")
    if not target_name and frame is not None and getattr(frame, "columns", None) is not None and len(frame.columns) > 0:
        target_name = frame.columns[-1]
    return str(target_name or "target")


def fetch_openml_frame(dataset_name: str, metadata: Dict[str, Any]):
    from sklearn.datasets import fetch_openml
    import pandas as pd

    candidates: List[Dict[str, Any]] = []
    data_id = metadata.get("data_id")
    if data_id is not None:
        candidates.append({"data_id": int(data_id), "as_frame": True, "parser": "auto"})
    version = metadata.get("version")
    candidates.append({"name": metadata.get("dataset_name") or dataset_name, "version": version or "active", "as_frame": True, "parser": "auto"})
    if "_" in dataset_name:
        candidates.append({"name": dataset_name, "version": version or "active", "as_frame": True, "parser": "auto"})

    last_error: Optional[Exception] = None
    for kwargs in candidates:
        try:
            bunch = fetch_openml(**kwargs)
            frame = getattr(bunch, "frame", None)
            if frame is None:
                target_name = infer_target_name(bunch, None)
                frame = pd.DataFrame(bunch.data)
                frame[target_name] = pd.Series(bunch.target, name=target_name)
            else:
                frame = frame.copy()
                target_name = infer_target_name(bunch, frame)
                if target_name not in frame.columns and getattr(bunch, "target", None) is not None:
                    frame[target_name] = pd.Series(bunch.target, index=frame.index, name=target_name)
            return frame, target_name, dict(getattr(bunch, "details", {}) or {})
        except Exception as exc:
            last_error = exc
    if last_error is None:
        raise RuntimeError(f"Could not fetch dataset {dataset_name}")
    raise last_error


def load_dataset_frame(entry: Dict[str, Any]):
    metadata = read_json(Path(entry["metadata_path"]))
    schema = read_json(Path(entry["schema_path_abs"]))
    splits = read_json(Path(entry["splits_path_abs"]))
    frame, fetched_target_name, fetched_details = fetch_openml_frame(entry.get("dataset_name") or entry["dataset_slug"], metadata)
    target_name = metadata.get("target_name") or schema.get("target_name") or fetched_target_name
    if target_name != fetched_target_name and target_name not in frame.columns:
        target_name = fetched_target_name
    if target_name not in frame.columns:
        raise KeyError(f"Target column {target_name!r} missing from fetched frame")
    return frame, metadata, schema, splits, target_name, fetched_details


def build_split_indices(splits: Dict[str, Any]) -> Dict[str, List[int]]:
    resolved: Dict[str, List[int]] = {}
    for split_name in ("train", "calibration", "test"):
        values = splits.get(split_name)
        if not isinstance(values, list):
            raise KeyError(f"Missing split {split_name!r} in splits.json")
        resolved[split_name] = [int(v) for v in values]
    return resolved


def limit_train_indices(indices: List[int], labels, max_rows: int, seed: int) -> List[int]:
    import numpy as np
    from sklearn.model_selection import train_test_split

    if len(indices) <= max_rows:
        return indices
    label_series = labels.iloc[indices].astype(str)
    selected_idx, _ = train_test_split(
        np.array(indices),
        train_size=max_rows,
        random_state=seed,
        shuffle=True,
        stratify=label_series,
    )
    return sorted(int(x) for x in selected_idx.tolist())


def fit_preprocessor(
    frame,
    schema: Dict[str, Any],
    target_name: str,
    train_indices: List[int],
):
    import numpy as np
    import pandas as pd

    numeric_columns = [col for col in schema.get("numeric_columns", []) if col in frame.columns and col != target_name]
    categorical_columns = [col for col in schema.get("categorical_columns", []) if col in frame.columns and col != target_name]

    if not numeric_columns and not categorical_columns:
        for column in frame.columns:
            if column == target_name:
                continue
            if pd.api.types.is_numeric_dtype(frame[column]):
                numeric_columns.append(column)
            else:
                categorical_columns.append(column)

    train_frame = frame.iloc[train_indices]
    numeric_means: Dict[str, float] = {}
    numeric_stds: Dict[str, float] = {}
    for column in numeric_columns:
        series = pd.to_numeric(train_frame[column], errors="coerce")
        mean = float(series.mean()) if series.notna().any() else 0.0
        std = float(series.std(ddof=0)) if series.notna().any() else 1.0
        if not math.isfinite(std) or std < 1e-6:
            std = 1.0
        numeric_means[column] = mean
        numeric_stds[column] = std

    categorical_maps: Dict[str, Dict[str, int]] = {}
    categorical_cardinalities: List[int] = []
    for column in categorical_columns:
        raw = train_frame[column].astype("string").fillna("__missing__")
        values = sorted(v for v in raw.dropna().unique().tolist() if v is not None)
        mapping = {"__unk__": 0}
        for idx, value in enumerate(values, start=1):
            mapping[str(value)] = idx
        categorical_maps[column] = mapping
        categorical_cardinalities.append(len(mapping))

    classes = sorted(frame[target_name].astype("string").unique().tolist())
    label_to_int = {label: idx for idx, label in enumerate(classes)}
    int_to_label = {idx: label for label, idx in label_to_int.items()}

    preprocessor = {
        "numeric_columns": numeric_columns,
        "categorical_columns": categorical_columns,
        "numeric_means": numeric_means,
        "numeric_stds": numeric_stds,
        "categorical_maps": categorical_maps,
        "categorical_cardinalities": categorical_cardinalities,
        "label_to_int": label_to_int,
        "int_to_label": int_to_label,
        "n_classes": len(classes),
    }

    # Ensure arrays have stable dtypes and no NaN leakage before torch conversion.
    def transform(split_frame):
        numeric_array = np.zeros((len(split_frame), len(numeric_columns)), dtype=np.float32)
        for col_idx, column in enumerate(numeric_columns):
            series = pd.to_numeric(split_frame[column], errors="coerce").fillna(numeric_means[column])
            numeric_array[:, col_idx] = ((series.to_numpy(dtype=np.float32) - numeric_means[column]) / numeric_stds[column]).astype(np.float32)

        categorical_array = np.zeros((len(split_frame), len(categorical_columns)), dtype=np.int64)
        for col_idx, column in enumerate(categorical_columns):
            mapping = categorical_maps[column]
            raw = split_frame[column].astype("string").fillna("__missing__")
            categorical_array[:, col_idx] = np.array([mapping.get(str(v), 0) for v in raw.tolist()], dtype=np.int64)

        labels = split_frame[target_name].astype("string").map(label_to_int)
        if labels.isna().any():
            missing = sorted(split_frame.loc[labels.isna(), target_name].astype("string").unique().tolist())
            raise ValueError(f"Encountered unseen labels: {missing}")
        label_array = labels.to_numpy(dtype=np.int64)
        return numeric_array, categorical_array, label_array

    return preprocessor, transform


class NumpyDataset:
    def __init__(self, torch_module, numeric_array, categorical_array, labels):
        self.torch = torch_module
        self.numeric_array = numeric_array
        self.categorical_array = categorical_array
        self.labels = labels

    def __len__(self) -> int:
        return int(self.labels.shape[0])

    def __getitem__(self, index: int):
        return {
            "x_num": self.torch.from_numpy(self.numeric_array[index]),
            "x_cat": self.torch.from_numpy(self.categorical_array[index]),
            "y": self.torch.tensor(int(self.labels[index]), dtype=self.torch.long),
        }


def infer_batch_device(module_or_tensor) -> str:
    try:
        return str(next(module_or_tensor.parameters()).device)
    except Exception:
        return "cpu"


def make_mlp(torch):
    class MLP(torch.nn.Module):
        def __init__(self, n_num_features: int, cat_cardinalities: List[int], n_classes: int, width: int, depth: int, dropout: float):
            super().__init__()
            emb_dim = min(32, max(4, width // 8))
            self.cat_embeddings = torch.nn.ModuleList(
                [torch.nn.Embedding(cardinality, emb_dim) for cardinality in cat_cardinalities]
            )
            input_dim = n_num_features + emb_dim * len(cat_cardinalities)
            layers: List[torch.nn.Module] = []
            hidden_dim = max(width, input_dim if input_dim > 0 else width)
            prev_dim = input_dim if input_dim > 0 else 1
            for _ in range(max(depth, 1)):
                layers.append(torch.nn.Linear(prev_dim, hidden_dim))
                layers.append(torch.nn.ReLU())
                layers.append(torch.nn.Dropout(dropout))
                prev_dim = hidden_dim
            self.backbone = torch.nn.Sequential(*layers)
            self.head = torch.nn.Linear(prev_dim, n_classes)

        def forward(self, x_num, x_cat):
            pieces = []
            if x_num.shape[1] > 0:
                pieces.append(x_num)
            if len(self.cat_embeddings) > 0 and x_cat.shape[1] > 0:
                embeddings = [emb(x_cat[:, idx]) for idx, emb in enumerate(self.cat_embeddings)]
                pieces.append(torch.cat(embeddings, dim=1))
            if not pieces:
                features = torch.zeros((x_num.shape[0], 1), dtype=x_num.dtype, device=x_num.device)
            else:
                features = torch.cat(pieces, dim=1)
            hidden = self.backbone(features)
            return self.head(hidden)

    return MLP


def make_ft_transformer(torch):
    class NumericalFeatureTokenizer(torch.nn.Module):
        def __init__(self, n_features: int, d_token: int):
            super().__init__()
            self.weight = torch.nn.Parameter(torch.empty(n_features, d_token))
            self.bias = torch.nn.Parameter(torch.empty(n_features, d_token))
            torch.nn.init.xavier_uniform_(self.weight)
            torch.nn.init.zeros_(self.bias)

        def forward(self, x_num):
            return x_num.unsqueeze(-1) * self.weight.unsqueeze(0) + self.bias.unsqueeze(0)

    class FTTransformer(torch.nn.Module):
        def __init__(
            self,
            n_num_features: int,
            cat_cardinalities: List[int],
            n_classes: int,
            d_token: int,
            n_blocks: int,
            n_heads: int,
            dropout: float,
        ):
            super().__init__()
            self.n_num_features = n_num_features
            self.cat_cardinalities = cat_cardinalities
            self.num_tokenizer = NumericalFeatureTokenizer(n_num_features, d_token) if n_num_features > 0 else None
            self.cat_embeddings = torch.nn.ModuleList(
                [torch.nn.Embedding(cardinality, d_token) for cardinality in cat_cardinalities]
            )
            encoder_layer = torch.nn.TransformerEncoderLayer(
                d_model=d_token,
                nhead=n_heads,
                dim_feedforward=max(4 * d_token, 128),
                dropout=dropout,
                activation="gelu",
                batch_first=True,
                norm_first=True,
            )
            self.encoder = torch.nn.TransformerEncoder(encoder_layer, num_layers=n_blocks)
            self.cls_token = torch.nn.Parameter(torch.zeros(1, 1, d_token))
            self.norm = torch.nn.LayerNorm(d_token)
            self.head = torch.nn.Linear(d_token, n_classes)

        def forward(self, x_num, x_cat):
            tokens = []
            if self.num_tokenizer is not None and x_num.shape[1] > 0:
                tokens.append(self.num_tokenizer(x_num))
            if len(self.cat_embeddings) > 0 and x_cat.shape[1] > 0:
                cat_tokens = [emb(x_cat[:, idx]).unsqueeze(1) for idx, emb in enumerate(self.cat_embeddings)]
                tokens.append(torch.cat(cat_tokens, dim=1))
            if not tokens:
                raise ValueError("FTTransformer requires at least one feature token")
            x = torch.cat(tokens, dim=1)
            cls = self.cls_token.expand(x.shape[0], -1, -1)
            x = torch.cat([cls, x], dim=1)
            encoded = self.encoder(x)
            pooled = self.norm(encoded[:, 0])
            return self.head(pooled)

    return FTTransformer


def expected_calibration_error(probabilities, labels, n_bins: int = 15) -> float:
    import numpy as np

    confidences = probabilities.max(axis=1)
    predictions = probabilities.argmax(axis=1)
    correctness = (predictions == labels).astype(np.float64)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for left, right in zip(bins[:-1], bins[1:]):
        if right >= 1.0:
            mask = (confidences >= left) & (confidences <= right)
        else:
            mask = (confidences >= left) & (confidences < right)
        if not np.any(mask):
            continue
        acc = correctness[mask].mean()
        conf = confidences[mask].mean()
        ece += (mask.mean()) * abs(acc - conf)
    return float(ece)


def compute_metrics(probabilities, logits, labels) -> Dict[str, Any]:
    import numpy as np
    from sklearn.metrics import accuracy_score, log_loss

    metrics: Dict[str, Any] = {}
    preds = probabilities.argmax(axis=1)
    metrics["accuracy"] = float(accuracy_score(labels, preds))
    metrics["nll"] = float(log_loss(labels, probabilities, labels=list(range(probabilities.shape[1]))))
    one_hot = np.eye(probabilities.shape[1], dtype=np.float64)[labels]
    metrics["brier"] = float(np.mean(np.sum((probabilities - one_hot) ** 2, axis=1)))
    metrics["ece_15"] = expected_calibration_error(probabilities, labels, n_bins=15)
    metrics["avg_confidence"] = float(probabilities.max(axis=1).mean())
    metrics["mean_logit_norm"] = float(np.linalg.norm(logits, axis=1).mean())
    return metrics


def softmax_numpy(logits):
    import numpy as np

    shifted = logits - logits.max(axis=1, keepdims=True)
    exp = np.exp(shifted)
    return exp / exp.sum(axis=1, keepdims=True)


def evaluate_model(model, data_loader, accelerator, torch, loss_fn):
    model.eval()
    total_loss = 0.0
    total_examples = 0
    logits_chunks = []
    labels_chunks = []
    with torch.no_grad():
        for batch in data_loader:
            logits = model(batch["x_num"], batch["x_cat"])
            loss = loss_fn(logits, batch["y"])
            batch_size = int(batch["y"].shape[0])
            total_loss += float(loss.detach().float().item()) * batch_size
            total_examples += batch_size
            gathered_logits = accelerator.gather_for_metrics(logits)
            gathered_labels = accelerator.gather_for_metrics(batch["y"])
            if accelerator.is_main_process:
                logits_chunks.append(gathered_logits.detach().cpu())
                labels_chunks.append(gathered_labels.detach().cpu())
    if accelerator.is_main_process:
        logits_tensor = torch.cat(logits_chunks, dim=0)
        labels_tensor = torch.cat(labels_chunks, dim=0)
        logits_np = logits_tensor.numpy()
        labels_np = labels_tensor.numpy()
        probabilities = softmax_numpy(logits_np)
        metrics = compute_metrics(probabilities, logits_np, labels_np)
        metrics["loss"] = float(total_loss / max(total_examples, 1))
    else:
        logits_np = None
        labels_np = None
        probabilities = None
        metrics = None
    return metrics, logits_np, probabilities, labels_np


def save_predictions(path: Path, split_name: str, indices: List[int], labels, logits, probabilities, int_to_label: Dict[int, str]) -> None:
    import pandas as pd

    rows: Dict[str, Any] = {
        "index": list(indices),
        "label": [int(x) for x in labels.tolist()],
        "label_name": [int_to_label[int(x)] for x in labels.tolist()],
    }
    for class_idx in range(probabilities.shape[1]):
        rows[f"logit_{class_idx}"] = logits[:, class_idx].tolist()
        rows[f"prob_{class_idx}"] = probabilities[:, class_idx].tolist()
    df = pd.DataFrame(rows)
    df.to_csv(path, index=False)
    safe_print(f"Saved {split_name} predictions to {path}")


def train_one_run(entry: Dict[str, Any], seed: int, model_name: str, cfg: Config, accelerator, torch) -> Dict[str, Any]:
    start_time = time.time()
    dataset_slug = entry["dataset_slug"]
    run_name = f"{dataset_slug}__{model_name}__seed{seed}"
    output_dir = ROOT / "artifacts" / sanitize_name(run_name)
    output_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path = output_dir / "best.pt"
    epoch_log_path = output_dir / "epoch_log.jsonl"

    frame, metadata, schema, splits, target_name, fetched_details = load_dataset_frame(entry)
    split_indices = build_split_indices(splits)
    split_indices["train"] = limit_train_indices(split_indices["train"], frame[target_name], cfg.max_train_rows, seed)

    preprocessor, transform = fit_preprocessor(frame, schema, target_name, split_indices["train"])
    train_num, train_cat, train_y = transform(frame.iloc[split_indices["train"]])
    calib_num, calib_cat, calib_y = transform(frame.iloc[split_indices["calibration"]])
    test_num, test_cat, test_y = transform(frame.iloc[split_indices["test"]])

    train_dataset = NumpyDataset(torch, train_num, train_cat, train_y)
    calib_dataset = NumpyDataset(torch, calib_num, calib_cat, calib_y)
    test_dataset = NumpyDataset(torch, test_num, test_cat, test_y)

    train_loader = torch.utils.data.DataLoader(
        train_dataset,
        batch_size=cfg.batch_size,
        shuffle=True,
        num_workers=cfg.num_workers,
        pin_memory=torch.cuda.is_available(),
    )
    calib_loader = torch.utils.data.DataLoader(
        calib_dataset,
        batch_size=cfg.eval_batch_size,
        shuffle=False,
        num_workers=cfg.num_workers,
        pin_memory=torch.cuda.is_available(),
    )
    test_loader = torch.utils.data.DataLoader(
        test_dataset,
        batch_size=cfg.eval_batch_size,
        shuffle=False,
        num_workers=cfg.num_workers,
        pin_memory=torch.cuda.is_available(),
    )

    MLP = make_mlp(torch)
    FTTransformer = make_ft_transformer(torch)
    if model_name == "mlp":
        model = MLP(
            n_num_features=train_num.shape[1],
            cat_cardinalities=preprocessor["categorical_cardinalities"],
            n_classes=preprocessor["n_classes"],
            width=cfg.mlp_width,
            depth=cfg.mlp_depth,
            dropout=cfg.mlp_dropout,
        )
    elif model_name == "ft_transformer":
        model = FTTransformer(
            n_num_features=train_num.shape[1],
            cat_cardinalities=preprocessor["categorical_cardinalities"],
            n_classes=preprocessor["n_classes"],
            d_token=cfg.transformer_width,
            n_blocks=cfg.transformer_depth,
            n_heads=cfg.transformer_heads,
            dropout=cfg.transformer_dropout,
        )
    else:
        raise ValueError(f"Unknown model_name={model_name}")

    optimizer = torch.optim.AdamW(model.parameters(), lr=cfg.learning_rate, weight_decay=cfg.weight_decay)
    loss_fn = torch.nn.CrossEntropyLoss()
    train_loader, calib_loader, test_loader, model, optimizer = accelerator.prepare(
        train_loader, calib_loader, test_loader, model, optimizer
    )

    best_state: Optional[Dict[str, Any]] = None
    best_metrics: Optional[Dict[str, Any]] = None
    best_epoch = -1
    best_val_loss = float("inf")
    epochs_without_improvement = 0
    epoch_rows: List[Dict[str, Any]] = []

    autocast_context = accelerator.autocast if hasattr(accelerator, "autocast") else contextlib.nullcontext

    for epoch in range(1, cfg.max_epochs + 1):
        model.train()
        total_train_loss = 0.0
        total_examples = 0
        for batch in train_loader:
            optimizer.zero_grad(set_to_none=True)
            with autocast_context():
                logits = model(batch["x_num"], batch["x_cat"])
                loss = loss_fn(logits, batch["y"])
            accelerator.backward(loss)
            if cfg.gradient_clip_norm and cfg.gradient_clip_norm > 0:
                accelerator.clip_grad_norm_(model.parameters(), cfg.gradient_clip_norm)
            optimizer.step()
            batch_size = int(batch["y"].shape[0])
            total_train_loss += float(loss.detach().float().item()) * batch_size
            total_examples += batch_size

        val_metrics, _, _, _ = evaluate_model(model, calib_loader, accelerator, torch, loss_fn)
        elapsed = time.time() - start_time
        train_loss = float(total_train_loss / max(total_examples, 1))

        row = {
            "epoch": epoch,
            "train_loss": train_loss,
            "elapsed_seconds": round(elapsed, 3),
        }
        if accelerator.is_main_process and val_metrics is not None:
            row.update({f"val_{k}": v for k, v in val_metrics.items()})
            if val_metrics["loss"] < best_val_loss - 1e-6:
                best_val_loss = float(val_metrics["loss"])
                best_epoch = epoch
                epochs_without_improvement = 0
                best_metrics = dict(val_metrics)
                unwrapped = accelerator.unwrap_model(model)
                best_state = {k: v.detach().cpu() for k, v in unwrapped.state_dict().items()}
                torch.save(best_state, checkpoint_path)
            else:
                epochs_without_improvement += 1
        accelerator.wait_for_everyone()

        if accelerator.is_main_process:
            epoch_rows.append(row)
            if epoch % cfg.log_every_epochs == 0:
                safe_print(
                    f"[{run_name}] epoch={epoch} train_loss={train_loss:.4f} "
                    f"val_loss={row.get('val_loss', float('nan')):.4f} elapsed={elapsed:.1f}s"
                )

        stop_for_patience = best_epoch > 0 and epochs_without_improvement >= cfg.early_stopping_patience
        stop_for_time = elapsed >= cfg.max_run_seconds
        should_stop = stop_for_patience or stop_for_time
        if should_stop:
            if accelerator.is_main_process:
                reason = "patience" if stop_for_patience else "time_budget"
                safe_print(f"[{run_name}] stopping early due to {reason}")
            break

    if accelerator.is_main_process:
        write_jsonl(epoch_log_path, epoch_rows)
    accelerator.wait_for_everyone()

    if best_state is None:
        raise RuntimeError(f"No best checkpoint captured for run {run_name}")

    unwrapped = accelerator.unwrap_model(model)
    unwrapped.load_state_dict(best_state)
    accelerator.wait_for_everyone()

    calib_metrics, calib_logits, calib_probs, calib_labels = evaluate_model(unwrapped, calib_loader, accelerator, torch, loss_fn)
    test_metrics, test_logits, test_probs, test_labels = evaluate_model(unwrapped, test_loader, accelerator, torch, loss_fn)

    train_eval_loader = torch.utils.data.DataLoader(
        train_dataset,
        batch_size=cfg.eval_batch_size,
        shuffle=False,
        num_workers=cfg.num_workers,
        pin_memory=torch.cuda.is_available(),
    )
    train_eval_loader = accelerator.prepare(train_eval_loader)
    train_metrics, train_logits, train_probs, train_labels = evaluate_model(unwrapped, train_eval_loader, accelerator, torch, loss_fn)

    result: Dict[str, Any] = {
        "dataset_slug": dataset_slug,
        "dataset_name": metadata.get("dataset_name"),
        "data_id": metadata.get("data_id"),
        "model_name": model_name,
        "seed": seed,
        "run_name": run_name,
        "output_dir": str(output_dir.relative_to(ROOT)),
        "checkpoint_path": str(checkpoint_path.relative_to(ROOT)),
        "epoch_log_path": str(epoch_log_path.relative_to(ROOT)),
        "train_rows_used": len(split_indices["train"]),
        "calibration_rows": len(split_indices["calibration"]),
        "test_rows": len(split_indices["test"]),
        "n_features_numeric": len(preprocessor["numeric_columns"]),
        "n_features_categorical": len(preprocessor["categorical_columns"]),
        "n_classes": preprocessor["n_classes"],
        "best_epoch": best_epoch,
        "best_val_loss": best_val_loss,
        "runtime_seconds": round(time.time() - start_time, 3),
        "fetched_details": {
            "id": fetched_details.get("id"),
            "name": fetched_details.get("name"),
            "version": fetched_details.get("version"),
        },
        "split_metrics": {},
    }

    if accelerator.is_main_process:
        split_payloads = [
            ("train", split_indices["train"], train_metrics, train_logits, train_probs, train_labels),
            ("calibration", split_indices["calibration"], calib_metrics, calib_logits, calib_probs, calib_labels),
            ("test", split_indices["test"], test_metrics, test_logits, test_probs, test_labels),
        ]
        for split_name, indices, metrics, logits, probs, labels in split_payloads:
            if metrics is None or logits is None or probs is None or labels is None:
                continue
            pred_path = output_dir / f"{split_name}_predictions.csv"
            save_predictions(pred_path, split_name, indices, labels, logits, probs, preprocessor["int_to_label"])
            result["split_metrics"][split_name] = metrics
            result[f"{split_name}_predictions_path"] = str(pred_path.relative_to(ROOT))

        summary = {
            "run_name": run_name,
            "dataset_slug": dataset_slug,
            "model_name": model_name,
            "seed": seed,
            "best_epoch": best_epoch,
            "runtime_seconds": result["runtime_seconds"],
            "split_metrics": result["split_metrics"],
        }
        write_json(output_dir / "summary.json", summary)

    return result


def maybe_extract_research_seeds(run_results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seeds: List[Dict[str, Any]] = []
    grouped: Dict[Tuple[str, int], Dict[str, Dict[str, Any]]] = {}
    for result in run_results:
        key = (result.get("dataset_slug"), int(result.get("seed", 0)))
        grouped.setdefault(key, {})[result.get("model_name")] = result

    for (dataset_slug, seed), row in grouped.items():
        if "mlp" not in row or "ft_transformer" not in row:
            continue
        mlp_test = row["mlp"].get("split_metrics", {}).get("test", {})
        ft_test = row["ft_transformer"].get("split_metrics", {}).get("test", {})
        if not mlp_test or not ft_test:
            continue
        ece_gap = float(ft_test.get("ece_15", 0.0) - mlp_test.get("ece_15", 0.0))
        acc_gap = float(ft_test.get("accuracy", 0.0) - mlp_test.get("accuracy", 0.0))
        if ece_gap > 0.05 and acc_gap >= 0.02:
            seeds.append(
                {
                    "title": f"Transformer wins accuracy but loses calibration on {dataset_slug}",
                    "summary": (
                        "On the same real OpenML split, the FT-style transformer improved test accuracy "
                        "relative to the MLP while showing materially worse ECE."
                    ),
                    "seed_type": "model_family_calibration_tradeoff",
                    "trigger": {
                        "dataset_slug": dataset_slug,
                        "seed": seed,
                        "ft_transformer_test_accuracy": ft_test.get("accuracy"),
                        "mlp_test_accuracy": mlp_test.get("accuracy"),
                        "ft_transformer_test_ece_15": ft_test.get("ece_15"),
                        "mlp_test_ece_15": mlp_test.get("ece_15"),
                    },
                    "follow_up_questions": [
                        "Does temperature scaling erase the model-family calibration gap or only shift it?",
                        "Is the gap larger on higher-class-count datasets or on smaller datasets?",
                        "Does the same reversal appear on the calibration split and persist across seeds?",
                    ],
                    "tags": ["calibration", "tabular", "transformer", "mlp", "openml"],
                    "confidence": "medium",
                    "evidence_paths": [
                        row["mlp"].get("test_predictions_path"),
                        row["ft_transformer"].get("test_predictions_path"),
                        row["mlp"].get("epoch_log_path"),
                        row["ft_transformer"].get("epoch_log_path"),
                    ],
                }
            )
    return seeds


def main() -> int:
    top_level: Dict[str, Any] = {
        "status": "running",
        "started_at": utc_now(),
        "project_root": str(ROOT),
        "config": asdict(load_config()),
        "environment": inspect_environment(),
        "runs": [],
        "errors": [],
    }
    write_json(RESULTS_PATH, top_level)

    try:
        deps = import_training_dependencies()
        torch = deps["torch"]
        accelerator = build_accelerator()
        cfg = load_config()
        top_level["config"] = asdict(cfg)
        manifest = load_manifest()
        entries = available_dataset_entries(manifest)
        selected_entries = choose_datasets(entries, cfg.dataset_limit)
        top_level["selected_datasets"] = [
            {
                "dataset_slug": row.get("dataset_slug"),
                "dataset_name": row.get("dataset_name"),
                "n_rows": row.get("n_rows"),
                "n_features_used": row.get("n_features_used"),
                "n_numeric_features": row.get("n_numeric_features"),
                "n_categorical_features": row.get("n_categorical_features"),
            }
            for row in selected_entries
        ]
        if not selected_entries:
            raise RuntimeError("No dataset entries with complete task_01 artifacts were found")

        safe_print(f"Using accelerator={accelerator.__class__.__name__} device={accelerator.device}")
        safe_print(f"Selected datasets: {[row['dataset_slug'] for row in selected_entries]}")

        for entry in selected_entries:
            for seed in cfg.seed_list:
                set_seed(seed)
                for model_name in ("mlp", "ft_transformer"):
                    safe_print(f"Starting run dataset={entry['dataset_slug']} seed={seed} model={model_name}")
                    try:
                        run_result = train_one_run(entry, seed, model_name, cfg, accelerator, torch)
                        if accelerator.is_main_process:
                            top_level["runs"].append(run_result)
                            write_json(RESULTS_PATH, top_level)
                    except Exception as exc:
                        error_payload = {
                            "dataset_slug": entry.get("dataset_slug"),
                            "model_name": model_name,
                            "seed": seed,
                            "error": str(exc),
                            "traceback": traceback.format_exc(),
                        }
                        if accelerator.is_main_process:
                            top_level["errors"].append(error_payload)
                            write_json(RESULTS_PATH, top_level)
                        safe_print(f"Run failed for dataset={entry['dataset_slug']} model={model_name} seed={seed}: {exc}")
                    finally:
                        if torch.cuda.is_available():
                            torch.cuda.empty_cache()

        if accelerator.is_main_process:
            research_seeds = maybe_extract_research_seeds(top_level["runs"])
            if research_seeds:
                top_level["research_seeds"] = research_seeds
                if len(research_seeds) == 1:
                    write_json(ROOT / "research_seed.json", research_seeds[0])
                else:
                    write_json(ROOT / "research_seeds.json", research_seeds)

            top_level["finished_at"] = utc_now()
            top_level["status"] = "success" if top_level["runs"] else "failed"
            write_json(RESULTS_PATH, top_level)
        accelerator.wait_for_everyone()
        return 0 if top_level.get("runs") else 1
    except Exception as exc:
        top_level["status"] = "failed"
        top_level["finished_at"] = utc_now()
        top_level["fatal_error"] = {"error": str(exc), "traceback": traceback.format_exc()}
        write_json(RESULTS_PATH, top_level)
        safe_print(f"Fatal error: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())