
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


#!/usr/bin/env python3
import os
import sys
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve()
TASK_DIR = SCRIPT_PATH.parent
RUNTIME_ROOT = TASK_DIR / ".runtime"
TMP_ROOT = RUNTIME_ROOT / "tmp"
HF_CACHE_ROOT = RUNTIME_ROOT / "huggingface"

for path in (RUNTIME_ROOT, TMP_ROOT, HF_CACHE_ROOT):
    path.mkdir(parents=True, exist_ok=True)

os.environ.setdefault("TMPDIR", str(TMP_ROOT))
os.environ.setdefault("TEMP", str(TMP_ROOT))
os.environ.setdefault("TMP", str(TMP_ROOT))
os.environ.setdefault("HF_HOME", str(HF_CACHE_ROOT))
os.environ.setdefault("HUGGINGFACE_HUB_CACHE", str(HF_CACHE_ROOT / "hub"))
os.environ.setdefault("TRANSFORMERS_CACHE", str(HF_CACHE_ROOT / "transformers"))
os.environ.setdefault("HF_DATASETS_CACHE", str(HF_CACHE_ROOT / "datasets"))
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

_ORIGINAL_PRINT = print
_PRINT_ENABLED = True


def safe_print(*args, **kwargs):
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        _ORIGINAL_PRINT(*args, **kwargs)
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


import csv
import gzip
import hashlib
import json
import math
import random
import time
import traceback
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import torch
from accelerate import Accelerator
from datasets import Dataset, DatasetDict
from sklearn.metrics import accuracy_score, brier_score_loss, log_loss, roc_auc_score
from torch.utils.data import DataLoader
from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup, set_seed


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def path_str(path: Path) -> str:
    try:
        return str(path.relative_to(TASK_DIR))
    except Exception:
        return str(path)


def to_jsonable(value: Any) -> Any:
    if isinstance(value, Path):
        return path_str(value)
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        value = float(value)
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, torch.Tensor):
        return value.detach().cpu().tolist()
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(v) for v in value]
    return value


def write_json(path: Path, data: Any) -> None:
    ensure_dir(path.parent)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as handle:
        json.dump(to_jsonable(data), handle, indent=2, sort_keys=True, ensure_ascii=False)
    os.replace(tmp_path, path)


def stable_hash(data: Any) -> str:
    payload = json.dumps(to_jsonable(data), sort_keys=True, ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]


def find_project_root(script_path: Path) -> Path:
    current = script_path.resolve().parent
    for candidate in [current] + list(current.parents):
        if (candidate / "requirements.txt").exists() and (candidate / "projects").exists():
            return candidate
    raise RuntimeError(f"Could not determine project root from {script_path}")


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON in {path} at line {line_number}: {exc}") from exc
    if not rows:
        raise ValueError(f"No records found in {path}")
    return rows


def locate_dataset(task_dir: Path, project_root: Path) -> Tuple[Path, Dict[str, Any]]:
    candidates = [
        task_dir.parent / "task_01" / "data" / "rotten_tomatoes" / "metadata.json",
        task_dir.parent / "task_01" / "data" / "text_binary" / "metadata.json",
        project_root / "projects" / "entropy-threshold-calibration-20260414" / "exp" / "task_01" / "data" / "rotten_tomatoes" / "metadata.json",
        project_root / "projects" / "entropy-threshold-calibration-20260414" / "exp" / "task_01" / "data" / "text_binary" / "metadata.json",
    ]
    for meta_path in candidates:
        if meta_path.exists():
            with meta_path.open("r", encoding="utf-8") as handle:
                metadata = json.load(handle)
            return meta_path.parent, metadata
    raise FileNotFoundError("Could not locate prepared binary text dataset from task_01")


def normalize_binary_label(value: Any) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in {"0", "neg", "negative", "false", "no"}:
            return 0
        if text in {"1", "pos", "positive", "true", "yes"}:
            return 1
    raise ValueError(f"Unsupported binary label value: {value!r}")


def build_split_frames(metadata: Dict[str, Any]) -> Dict[str, pd.DataFrame]:
    text_column = metadata.get("text_column", "text")
    label_column = metadata.get("label_column", "label")
    files = metadata.get("files", {})
    if not files:
        raise ValueError("Dataset metadata missing 'files' section")

    split_frames: Dict[str, pd.DataFrame] = {}
    for split_name in ("train", "validation", "test"):
        split_path = Path(files.get(split_name, ""))
        if not split_path.exists():
            raise FileNotFoundError(f"Missing split file for '{split_name}': {split_path}")
        rows = load_jsonl(split_path)
        records: List[Dict[str, Any]] = []
        for idx, row in enumerate(rows):
            if text_column not in row:
                raise ValueError(f"Missing text column '{text_column}' in {split_path}")
            if label_column not in row:
                raise ValueError(f"Missing label column '{label_column}' in {split_path}")
            text_value = str(row[text_column]).strip()
            if not text_value:
                text_value = "[EMPTY]"
            label_value = normalize_binary_label(row[label_column])
            records.append({"row_index": idx, "text": text_value, "label": label_value})
        frame = pd.DataFrame.from_records(records)
        if frame.empty:
            raise ValueError(f"Split '{split_name}' is empty")
        unique_labels = sorted(frame["label"].unique().tolist())
        if unique_labels != [0, 1]:
            raise ValueError(f"Split '{split_name}' must contain both binary labels 0 and 1, got {unique_labels}")
        split_frames[split_name] = frame
    return split_frames


def cap_split_sizes(split_frames: Dict[str, pd.DataFrame], metadata: Dict[str, Any], seed: int) -> Dict[str, pd.DataFrame]:
    requested_caps = {"train": 10000, "validation": 2000, "test": 2000}
    metadata_caps = metadata.get("max_sizes", {})
    output: Dict[str, pd.DataFrame] = {}
    for split_name, frame in split_frames.items():
        cap = min(len(frame), requested_caps[split_name], int(metadata_caps.get(split_name, len(frame))))
        if len(frame) > cap:
            sampled = frame.sample(n=cap, replace=False, random_state=seed).sort_values("row_index").reset_index(drop=True)
        else:
            sampled = frame.sort_values("row_index").reset_index(drop=True)
        output[split_name] = sampled
    return output


def build_dataset_dict(split_frames: Dict[str, pd.DataFrame]) -> DatasetDict:
    return DatasetDict(
        {split_name: Dataset.from_pandas(frame, preserve_index=False) for split_name, frame in split_frames.items()}
    )


def locate_model_assets(task_dir: Path, project_root: Path, default_model_name: str) -> Tuple[str, Optional[str], Optional[Path], bool]:
    candidates = [
        task_dir.parent / "task_01" / "assets" / default_model_name,
        project_root / "projects" / "entropy-threshold-calibration-20260414" / "exp" / "task_01" / "assets" / default_model_name,
    ]
    for asset_root in candidates:
        model_dir = asset_root / "model"
        tokenizer_dir = asset_root / "tokenizer"
        if model_dir.exists() and tokenizer_dir.exists():
            return str(model_dir), str(tokenizer_dir), asset_root, True
    return default_model_name, None, None, False


def load_tokenizer_and_model(model_ref: str, tokenizer_ref: Optional[str], local_only: bool) -> Tuple[Any, Any]:
    tokenizer_source = tokenizer_ref or model_ref
    tokenizer = AutoTokenizer.from_pretrained(tokenizer_source, local_files_only=local_only, use_fast=True)
    model = AutoModelForSequenceClassification.from_pretrained(model_ref, local_files_only=local_only, num_labels=2)
    if tokenizer.pad_token is None:
        if tokenizer.eos_token is not None:
            tokenizer.pad_token = tokenizer.eos_token
        elif tokenizer.unk_token is not None:
            tokenizer.pad_token = tokenizer.unk_token
        else:
            tokenizer.add_special_tokens({"pad_token": "[PAD]"})
            model.resize_token_embeddings(len(tokenizer))
    if getattr(model.config, "pad_token_id", None) is None and tokenizer.pad_token_id is not None:
        model.config.pad_token_id = tokenizer.pad_token_id
    model.config.num_labels = 2
    model.config.id2label = {0: "NEGATIVE", 1: "POSITIVE"}
    model.config.label2id = {"NEGATIVE": 0, "POSITIVE": 1}
    return tokenizer, model


def tokenize_dataset(dataset: DatasetDict, tokenizer: Any, max_length: int) -> DatasetDict:
    def tokenize_batch(batch: Dict[str, List[Any]]) -> Dict[str, Any]:
        return tokenizer(batch["text"], truncation=True, max_length=max_length, padding=False)

    return dataset.map(tokenize_batch, batched=True, remove_columns=["text"], desc="Tokenizing dataset")


@dataclass
class SequenceClassificationCollator:
    tokenizer: Any
    pad_to_multiple_of: Optional[int] = None

    def __call__(self, features: List[Dict[str, Any]]) -> Dict[str, torch.Tensor]:
        labels = torch.tensor([int(feature["label"]) for feature in features], dtype=torch.long)
        row_index = torch.tensor([int(feature["row_index"]) for feature in features], dtype=torch.long)
        model_features = []
        for feature in features:
            model_features.append(
                {k: feature[k] for k in feature.keys() if k not in {"label", "row_index"}}
            )
        batch = self.tokenizer.pad(
            model_features,
            padding=True,
            pad_to_multiple_of=self.pad_to_multiple_of,
            return_tensors="pt",
        )
        batch["labels"] = labels
        batch["row_index"] = row_index
        return batch


def softmax_np(logits: np.ndarray) -> np.ndarray:
    logits = np.asarray(logits, dtype=np.float64)
    logits = logits - np.max(logits, axis=1, keepdims=True)
    exp_logits = np.exp(logits)
    return exp_logits / np.clip(exp_logits.sum(axis=1, keepdims=True), 1e-12, None)


def binary_entropy_bits(prob_pos: np.ndarray) -> np.ndarray:
    prob_pos = np.clip(np.asarray(prob_pos, dtype=np.float64), 1e-12, 1.0 - 1e-12)
    prob_neg = 1.0 - prob_pos
    return -(prob_pos * np.log2(prob_pos) + prob_neg * np.log2(prob_neg))


def expected_calibration_error(y_true: np.ndarray, prob_pos: np.ndarray, n_bins: int = 15) -> float:
    y_true = np.asarray(y_true, dtype=np.int64)
    prob_pos = np.clip(np.asarray(prob_pos, dtype=np.float64), 1e-12, 1.0 - 1e-12)
    pred = (prob_pos >= 0.5).astype(np.int64)
    conf = np.where(pred == 1, prob_pos, 1.0 - prob_pos)
    correct = (pred == y_true).astype(np.float64)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(y_true)
    if n == 0:
        return float("nan")
    for left, right in zip(bins[:-1], bins[1:]):
        if right >= 1.0:
            mask = (conf >= left) & (conf <= right)
        else:
            mask = (conf >= left) & (conf < right)
        if not np.any(mask):
            continue
        ece += float(mask.mean()) * abs(float(correct[mask].mean()) - float(conf[mask].mean()))
    return float(ece)


def compute_binary_metrics(y_true: np.ndarray, prob_pos: np.ndarray) -> Dict[str, float]:
    y_true = np.asarray(y_true, dtype=np.int64)
    prob_pos = np.clip(np.asarray(prob_pos, dtype=np.float64), 1e-12, 1.0 - 1e-12)
    pred = (prob_pos >= 0.5).astype(np.int64)
    metrics: Dict[str, float] = {
        "n_examples": float(len(y_true)),
        "accuracy": float(accuracy_score(y_true, pred)),
        "brier_score": float(brier_score_loss(y_true, prob_pos)),
        "log_loss": float(log_loss(y_true, np.column_stack([1.0 - prob_pos, prob_pos]), labels=[0, 1])),
        "ece_15": float(expected_calibration_error(y_true, prob_pos, n_bins=15)),
        "mean_entropy_bits": float(binary_entropy_bits(prob_pos).mean()),
        "positive_rate": float(y_true.mean()),
    }
    try:
        metrics["roc_auc"] = float(roc_auc_score(y_true, prob_pos))
    except Exception:
        metrics["roc_auc"] = float("nan")
    return metrics


def fit_temperature(logits: np.ndarray, labels: np.ndarray, device: torch.device) -> Dict[str, float]:
    logits_tensor = torch.tensor(np.asarray(logits), dtype=torch.float32, device=device)
    labels_tensor = torch.tensor(np.asarray(labels), dtype=torch.long, device=device)
    if logits_tensor.ndim != 2 or logits_tensor.shape[1] != 2:
        raise ValueError("Temperature scaling expects logits with shape [n_examples, 2]")
    log_temperature = torch.nn.Parameter(torch.zeros(1, device=device))
    optimizer = torch.optim.LBFGS([log_temperature], lr=0.1, max_iter=50, line_search_fn="strong_wolfe")
    criterion = torch.nn.CrossEntropyLoss()
    best_loss = [float("inf")]

    def closure() -> torch.Tensor:
        optimizer.zero_grad(set_to_none=True)
        temperature = torch.exp(log_temperature).clamp_min(1e-4)
        loss = criterion(logits_tensor / temperature, labels_tensor)
        loss.backward()
        loss_value = float(loss.detach().cpu().item())
        if loss_value < best_loss[0]:
            best_loss[0] = loss_value
        return loss

    optimizer.step(closure)
    temperature = float(torch.exp(log_temperature).detach().cpu().item())
    return {"temperature": max(temperature, 1e-4), "validation_nll": float(best_loss[0])}


def apply_temperature(logits: np.ndarray, temperature: float) -> np.ndarray:
    temperature = max(float(temperature), 1e-4)
    return np.asarray(logits, dtype=np.float64) / temperature


def make_prediction_frame(
    dataset_name: str,
    dataset_kind: str,
    split_id: str,
    model_family: str,
    calibration_method: str,
    eval_split: str,
    row_indices: np.ndarray,
    y_true: np.ndarray,
    prob_pos: np.ndarray,
) -> pd.DataFrame:
    prob_pos = np.asarray(prob_pos, dtype=np.float64)
    prob_neg = 1.0 - prob_pos
    entropy_bits = binary_entropy_bits(prob_pos)
    base = pd.DataFrame(
        {
            "dataset": dataset_name,
            "dataset_kind": dataset_kind,
            "split_id": split_id,
            "model_family": model_family,
            "calibration_method": calibration_method,
            "eval_split": eval_split,
            "row_index": np.asarray(row_indices, dtype=np.int64),
            "y_true": np.asarray(y_true, dtype=np.int64),
            "entropy_bits": entropy_bits,
        }
    )
    long_frame = pd.concat(
        [
            base.assign(class_label=0, probability=prob_neg),
            base.assign(class_label=1, probability=prob_pos),
        ],
        ignore_index=True,
    )
    return long_frame.sort_values(["row_index", "class_label"]).reset_index(drop=True)


def make_wide_prediction_frame(
    row_indices: np.ndarray,
    y_true: np.ndarray,
    logits: np.ndarray,
    probs: np.ndarray,
    entropy_bits: np.ndarray,
    split_name: str,
    calibration_method: str,
) -> pd.DataFrame:
    pred_label = np.argmax(probs, axis=1)
    return pd.DataFrame(
        {
            "row_index": np.asarray(row_indices, dtype=np.int64),
            "y_true": np.asarray(y_true, dtype=np.int64),
            "eval_split": split_name,
            "calibration_method": calibration_method,
            "logit_neg": np.asarray(logits[:, 0], dtype=np.float64),
            "logit_pos": np.asarray(logits[:, 1], dtype=np.float64),
            "raw_score": np.asarray(logits[:, 1] - logits[:, 0], dtype=np.float64),
            "prob_neg": np.asarray(probs[:, 0], dtype=np.float64),
            "prob_pos": np.asarray(probs[:, 1], dtype=np.float64),
            "pred_label": np.asarray(pred_label, dtype=np.int64),
            "entropy_bits": np.asarray(entropy_bits, dtype=np.float64),
        }
    ).sort_values("row_index").reset_index(drop=True)


def save_frame(path: Path, frame: pd.DataFrame) -> None:
    ensure_dir(path.parent)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    frame.to_csv(tmp_path, index=False, compression="gzip")
    os.replace(tmp_path, path)


def save_numpy_archive(path: Path, **arrays: Any) -> None:
    ensure_dir(path.parent)
    np.savez_compressed(path, **arrays)


def save_jsonl(path: Path, rows: List[Dict[str, Any]]) -> None:
    ensure_dir(path.parent)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with gzip.open(tmp_path, "wt", encoding="utf-8") if path.suffix == ".gz" else tmp_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(to_jsonable(row), ensure_ascii=False) + "\n")
    os.replace(tmp_path, path)


def create_dataloader(dataset: Dataset, tokenizer: Any, batch_size: int, shuffle: bool, use_cuda: bool) -> DataLoader:
    collator = SequenceClassificationCollator(tokenizer=tokenizer, pad_to_multiple_of=8 if use_cuda else None)
    return DataLoader(dataset, batch_size=batch_size, shuffle=shuffle, collate_fn=collator, num_workers=0)


def evaluate_model(model: Any, dataloader: DataLoader, accelerator: Accelerator, split_name: str) -> Dict[str, np.ndarray]:
    model.eval()
    gathered_logits: List[np.ndarray] = []
    gathered_labels: List[np.ndarray] = []
    gathered_rows: List[np.ndarray] = []
    total_batches = 0

    for batch in dataloader:
        row_index = batch.pop("row_index")
        labels = batch["labels"]
        with torch.no_grad():
            outputs = model(**batch)
            logits = outputs.logits
        logits, labels, row_index = accelerator.gather_for_metrics((logits, labels, row_index))
        gathered_logits.append(logits.detach().cpu().numpy())
        gathered_labels.append(labels.detach().cpu().numpy())
        gathered_rows.append(row_index.detach().cpu().numpy())
        total_batches += 1

    logits_np = np.concatenate(gathered_logits, axis=0)
    labels_np = np.concatenate(gathered_labels, axis=0)
    rows_np = np.concatenate(gathered_rows, axis=0)
    order = np.argsort(rows_np, kind="stable")
    logits_np = logits_np[order]
    labels_np = labels_np[order]
    rows_np = rows_np[order]
    probs_np = softmax_np(logits_np)
    entropy_np = binary_entropy_bits(probs_np[:, 1])

    if accelerator.is_main_process:
        safe_print(f"Evaluated {split_name}: {len(labels_np)} examples across {total_batches} batches")

    return {
        "logits": logits_np,
        "labels": labels_np,
        "row_indices": rows_np,
        "probs": probs_np,
        "entropy_bits": entropy_np,
    }


def train_model(
    model: Any,
    tokenizer: Any,
    tokenized: DatasetDict,
    accelerator: Accelerator,
    seed: int,
    started_at: float,
    max_runtime_seconds: int,
) -> Tuple[Any, Dict[str, Any], DataLoader, DataLoader]:
    use_cuda = torch.cuda.is_available()
    train_batch_size = 16 if use_cuda else 8
    eval_batch_size = 32 if use_cuda else 8
    gradient_accumulation_steps = 1
    learning_rate = 2e-5
    weight_decay = 0.01
    num_train_epochs = 2
    train_loader = create_dataloader(tokenized["train"], tokenizer, train_batch_size, True, use_cuda)
    validation_loader = create_dataloader(tokenized["validation"], tokenizer, eval_batch_size, False, use_cuda)
    test_loader = create_dataloader(tokenized["test"], tokenizer, eval_batch_size, False, use_cuda)

    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=weight_decay)
    steps_per_epoch = max(1, math.ceil(len(tokenized["train"]) / train_batch_size / gradient_accumulation_steps))
    max_steps = min(1200, steps_per_epoch * num_train_epochs)
    warmup_steps = max(1, int(0.1 * max_steps))
    scheduler = get_linear_schedule_with_warmup(optimizer, num_warmup_steps=warmup_steps, num_training_steps=max_steps)

    model, optimizer, train_loader, validation_loader, test_loader, scheduler = accelerator.prepare(
        model, optimizer, train_loader, validation_loader, test_loader, scheduler
    )

    model.train()
    optimizer.zero_grad(set_to_none=True)
    global_step = 0
    completed_epochs = 0
    loss_history: List[float] = []
    logging_every = max(10, steps_per_epoch // 10)
    stop_reason = "completed"

    safe_print(
        f"Starting training: epochs={num_train_epochs}, max_steps={max_steps}, "
        f"train_batch_size={train_batch_size}, eval_batch_size={eval_batch_size}, "
        f"device={accelerator.device}, mixed_precision={accelerator.mixed_precision}"
    )

    for epoch in range(num_train_epochs):
        if time.time() - started_at > max_runtime_seconds:
            stop_reason = "time_limit"
            break

        epoch_loss_sum = 0.0
        epoch_batches = 0

        for step, batch in enumerate(train_loader, start=1):
            if time.time() - started_at > max_runtime_seconds:
                stop_reason = "time_limit"
                break

            batch.pop("row_index", None)
            outputs = model(**batch)
            loss = outputs.loss / gradient_accumulation_steps
            accelerator.backward(loss)

            epoch_loss_sum += float(loss.detach().cpu().item()) * gradient_accumulation_steps
            epoch_batches += 1

            if step % gradient_accumulation_steps == 0:
                optimizer.step()
                scheduler.step()
                optimizer.zero_grad(set_to_none=True)
                global_step += 1
                current_loss = epoch_loss_sum / max(1, epoch_batches)
                loss_history.append(current_loss)

                if accelerator.is_main_process and (global_step % logging_every == 0 or global_step == 1):
                    elapsed = time.time() - started_at
                    safe_print(
                        f"step={global_step}/{max_steps} epoch={epoch + 1}/{num_train_epochs} "
                        f"avg_loss={current_loss:.4f} lr={scheduler.get_last_lr()[0]:.2e} elapsed={elapsed:.1f}s"
                    )

                if global_step >= max_steps:
                    stop_reason = "max_steps"
                    break

        completed_epochs = epoch + 1
        if accelerator.is_main_process:
            epoch_loss = epoch_loss_sum / max(1, epoch_batches)
            safe_print(f"finished epoch={epoch + 1} avg_loss={epoch_loss:.4f}")

        if stop_reason != "completed":
            break

    accelerator.wait_for_everyone()
    train_info = {
        "global_steps": global_step,
        "completed_epochs": completed_epochs,
        "max_steps": max_steps,
        "learning_rate": learning_rate,
        "weight_decay": weight_decay,
        "warmup_steps": warmup_steps,
        "train_batch_size": train_batch_size,
        "eval_batch_size": eval_batch_size,
        "gradient_accumulation_steps": gradient_accumulation_steps,
        "stop_reason": stop_reason,
        "loss_history_tail": loss_history[-10:],
    }
    return model, train_info, validation_loader, test_loader


def main() -> int:
    results_path = TASK_DIR / "results.json"
    started_at = time.time()
    seed = 42

    try:
        random.seed(seed)
        np.random.seed(seed)
        torch.manual_seed(seed)
        set_seed(seed)

        project_root = find_project_root(SCRIPT_PATH)
        use_cuda = torch.cuda.is_available()
        if use_cuda:
            torch.backends.cudnn.benchmark = True

        mixed_precision = "fp16" if use_cuda else "no"
        accelerator = Accelerator(mixed_precision=mixed_precision)

        dataset_dir, metadata = locate_dataset(TASK_DIR, project_root)
        split_frames = cap_split_sizes(build_split_frames(metadata), metadata, seed=seed)
        dataset_name = metadata.get("dataset_slug") or metadata.get("dataset_name") or dataset_dir.name
        dataset_kind = "text_public"
        label_names = metadata.get("label_names", ["neg", "pos"])
        dataset = build_dataset_dict(split_frames)

        train_majority_label = int(split_frames["train"]["label"].value_counts().idxmax())
        majority_baseline_accuracy = float((split_frames["test"]["label"].to_numpy() == train_majority_label).mean())

        if accelerator.is_main_process:
            safe_print(
                f"Loaded dataset '{dataset_name}' with sizes "
                f"train={len(split_frames['train'])}, validation={len(split_frames['validation'])}, test={len(split_frames['test'])}"
            )

        model_name = os.environ.get("MODEL_NAME", "distilbert-base-uncased")
        model_ref, tokenizer_ref, local_asset_root, local_only = locate_model_assets(TASK_DIR, project_root, model_name)

        if accelerator.is_main_process:
            source_desc = "local assets" if local_only else model_ref
            safe_print(f"Loading model from {source_desc}")

        tokenizer, model = load_tokenizer_and_model(model_ref, tokenizer_ref, local_only=local_only)
        max_length = int(os.environ.get("MAX_LENGTH", "256"))
        tokenized = tokenize_dataset(dataset, tokenizer=tokenizer, max_length=max_length)

        config_fingerprint = {
            "dataset_name": dataset_name,
            "model_name": model_name,
            "seed": seed,
            "max_length": max_length,
            "train_size": len(split_frames["train"]),
            "validation_size": len(split_frames["validation"]),
            "test_size": len(split_frames["test"]),
            "epochs": 2,
            "learning_rate": 2e-5,
        }
        split_id = stable_hash(config_fingerprint)

        model, train_info, validation_loader, test_loader = train_model(
            model=model,
            tokenizer=tokenizer,
            tokenized=tokenized,
            accelerator=accelerator,
            seed=seed,
            started_at=started_at,
            max_runtime_seconds=28 * 60,
        )

        validation_predictions = evaluate_model(model, validation_loader, accelerator, "validation")
        test_predictions = evaluate_model(model, test_loader, accelerator, "test")

        temperature_info = fit_temperature(
            validation_predictions["logits"],
            validation_predictions["labels"],
            device=accelerator.device,
        )
        temperature = float(temperature_info["temperature"])

        checkpoint_dir = TASK_DIR / "model_checkpoint"
        ensure_dir(checkpoint_dir)

        if accelerator.is_main_process:
            unwrapped_model = accelerator.unwrap_model(model)
            unwrapped_model.save_pretrained(checkpoint_dir, save_function=accelerator.save)
            tokenizer.save_pretrained(checkpoint_dir / "tokenizer")

        accelerator.wait_for_everyone()

        summary_metrics: Dict[str, Dict[str, float]] = {}
        all_predictions = {"validation": validation_predictions, "test": test_predictions}
        long_frames: Dict[Tuple[str, str], pd.DataFrame] = {}
        wide_frames: Dict[Tuple[str, str], pd.DataFrame] = {}

        for split_name, pred in all_predictions.items():
            raw_logits = pred["logits"]
            raw_probs = pred["probs"]
            raw_entropy = pred["entropy_bits"]
            temp_logits = apply_temperature(raw_logits, temperature)
            temp_probs = softmax_np(temp_logits)
            temp_entropy = binary_entropy_bits(temp_probs[:, 1])

            long_frames[(split_name, "raw")] = make_prediction_frame(
                dataset_name=dataset_name,
                dataset_kind=dataset_kind,
                split_id=split_id,
                model_family="distilbert",
                calibration_method="raw",
                eval_split=split_name,
                row_indices=pred["row_indices"],
                y_true=pred["labels"],
                prob_pos=raw_probs[:, 1],
            )
            long_frames[(split_name, "temperature")] = make_prediction_frame(
                dataset_name=dataset_name,
                dataset_kind=dataset_kind,
                split_id=split_id,
                model_family="distilbert",
                calibration_method="temperature",
                eval_split=split_name,
                row_indices=pred["row_indices"],
                y_true=pred["labels"],
                prob_pos=temp_probs[:, 1],
            )

            wide_frames[(split_name, "raw")] = make_wide_prediction_frame(
                row_indices=pred["row_indices"],
                y_true=pred["labels"],
                logits=raw_logits,
                probs=raw_probs,
                entropy_bits=raw_entropy,
                split_name=split_name,
                calibration_method="raw",
            )
            wide_frames[(split_name, "temperature")] = make_wide_prediction_frame(
                row_indices=pred["row_indices"],
                y_true=pred["labels"],
                logits=temp_logits,
                probs=temp_probs,
                entropy_bits=temp_entropy,
                split_name=split_name,
                calibration_method="temperature",
            )

            summary_metrics[f"{split_name}_raw"] = compute_binary_metrics(pred["labels"], raw_probs[:, 1])
            summary_metrics[f"{split_name}_temperature"] = compute_binary_metrics(pred["labels"], temp_probs[:, 1])

        if accelerator.is_main_process:
            save_frame(TASK_DIR / "raw_validation_predictions.csv.gz", long_frames[("validation", "raw")])
            save_frame(TASK_DIR / "raw_test_predictions.csv.gz", long_frames[("test", "raw")])
            save_frame(TASK_DIR / "temperature_validation_predictions.csv.gz", long_frames[("validation", "temperature")])
            save_frame(TASK_DIR / "temperature_test_predictions.csv.gz", long_frames[("test", "temperature")])

            save_frame(TASK_DIR / "validation_predictions_wide.csv.gz", wide_frames[("validation", "raw")])
            save_frame(TASK_DIR / "test_predictions_wide.csv.gz", wide_frames[("test", "raw")])
            save_frame(TASK_DIR / "validation_predictions_temperature_wide.csv.gz", wide_frames[("validation", "temperature")])
            save_frame(TASK_DIR / "test_predictions_temperature_wide.csv.gz", wide_frames[("test", "temperature")])

            save_numpy_archive(
                TASK_DIR / "prediction_arrays.npz",
                validation_logits=validation_predictions["logits"],
                validation_labels=validation_predictions["labels"],
                validation_row_indices=validation_predictions["row_indices"],
                validation_probs_raw=validation_predictions["probs"],
                validation_probs_temperature=softmax_np(apply_temperature(validation_predictions["logits"], temperature)),
                test_logits=test_predictions["logits"],
                test_labels=test_predictions["labels"],
                test_row_indices=test_predictions["row_indices"],
                test_probs_raw=test_predictions["probs"],
                test_probs_temperature=softmax_np(apply_temperature(test_predictions["logits"], temperature)),
                temperature=np.array([temperature], dtype=np.float64),
            )

            temperature_scaling_payload = {
                "temperature": temperature,
                "fit_on_split": "validation",
                "metrics": {
                    "validation_raw_log_loss": summary_metrics["validation_raw"]["log_loss"],
                    "validation_temperature_log_loss": summary_metrics["validation_temperature"]["log_loss"],
                },
            }
            write_json(TASK_DIR / "temperature_scaling.json", temperature_scaling_payload)

            elapsed_seconds = time.time() - started_at
            raw_test_accuracy = summary_metrics["test_raw"]["accuracy"]
            success = bool(raw_test_accuracy > majority_baseline_accuracy)

            results = {
                "success": success,
                "project_root": project_root,
                "dataset": {
                    "name": dataset_name,
                    "kind": dataset_kind,
                    "dir": dataset_dir,
                    "sizes": {split: len(frame) for split, frame in split_frames.items()},
                    "label_names": label_names,
                    "majority_baseline_label": train_majority_label,
                    "majority_baseline_test_accuracy": majority_baseline_accuracy,
                    "metadata_path_hint": dataset_dir / "metadata.json",
                },
                "model": {
                    "model_name": model_name,
                    "model_ref": model_ref,
                    "tokenizer_ref": tokenizer_ref or model_ref,
                    "local_asset_root": local_asset_root,
                    "checkpoint_dir": checkpoint_dir,
                    "max_length": max_length,
                },
                "runtime": {
                    "elapsed_seconds": elapsed_seconds,
                    "device": str(accelerator.device),
                    "cuda_available": use_cuda,
                    "mixed_precision": accelerator.mixed_precision,
                },
                "training": {
                    "seed": seed,
                    "split_id": split_id,
                    **train_info,
                },
                "temperature_scaling": temperature_scaling_payload,
                "metrics": summary_metrics,
                "artifacts": {
                    "results_json": results_path,
                    "checkpoint_dir": checkpoint_dir,
                    "raw_validation_predictions": TASK_DIR / "raw_validation_predictions.csv.gz",
                    "raw_test_predictions": TASK_DIR / "raw_test_predictions.csv.gz",
                    "temperature_validation_predictions": TASK_DIR / "temperature_validation_predictions.csv.gz",
                    "temperature_test_predictions": TASK_DIR / "temperature_test_predictions.csv.gz",
                    "validation_predictions_wide": TASK_DIR / "validation_predictions_wide.csv.gz",
                    "test_predictions_wide": TASK_DIR / "test_predictions_wide.csv.gz",
                    "validation_predictions_temperature_wide": TASK_DIR / "validation_predictions_temperature_wide.csv.gz",
                    "test_predictions_temperature_wide": TASK_DIR / "test_predictions_temperature_wide.csv.gz",
                    "prediction_arrays": TASK_DIR / "prediction_arrays.npz",
                    "temperature_scaling_json": TASK_DIR / "temperature_scaling.json",
                },
            }
            write_json(results_path, results)

            safe_print(
                f"Finished successfully in {elapsed_seconds:.1f}s. "
                f"test_accuracy={raw_test_accuracy:.4f}, "
                f"majority_baseline={majority_baseline_accuracy:.4f}, "
                f"temperature={temperature:.4f}"
            )

        accelerator.wait_for_everyone()
        return 0

    except Exception as exc:
        error_payload = {
            "success": False,
            "error": {
                "type": type(exc).__name__,
                "message": str(exc),
                "traceback": traceback.format_exc(),
            },
            "runtime": {
                "elapsed_seconds": time.time() - started_at,
            },
        }
        try:
            write_json(results_path, error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {type(exc).__name__}: {exc}")
        safe_print(traceback.format_exc())
        if torch.cuda.is_available():
            try:
                torch.cuda.empty_cache()
            except Exception:
                pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())