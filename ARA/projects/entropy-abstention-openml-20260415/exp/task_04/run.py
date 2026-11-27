#!/usr/bin/env python3
import json
import math
import os
import sys
import time
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
import torch
from sklearn.datasets import fetch_openml
from sklearn.metrics import accuracy_score, log_loss

MISSING_DEPENDENCIES: List[str] = []

try:
    from datasets import Dataset
except Exception:
    Dataset = None
    MISSING_DEPENDENCIES.append("datasets")

try:
    from peft import LoraConfig, TaskType, get_peft_model
except Exception:
    LoraConfig = None
    TaskType = None
    get_peft_model = None
    MISSING_DEPENDENCIES.append("peft")

try:
    from transformers import (
        AutoModelForSequenceClassification,
        AutoTokenizer,
        DataCollatorWithPadding,
        Trainer,
        TrainingArguments,
    )
except Exception:
    AutoModelForSequenceClassification = None
    AutoTokenizer = None
    DataCollatorWithPadding = None
    Trainer = None
    TrainingArguments = None
    MISSING_DEPENDENCIES.append("transformers")


PRINT_BROKEN = False
ORIG_PRINT = print
EPS = 1e-12


def safe_print(*args: Any, **kwargs: Any) -> None:
    global PRINT_BROKEN
    if PRINT_BROKEN:
        return
    kwargs.setdefault("flush", True)
    try:
        ORIG_PRINT(*args, **kwargs)
    except BrokenPipeError:
        PRINT_BROKEN = True
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            PRINT_BROKEN = True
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


def env_str(name: str, default: str) -> str:
    raw = os.environ.get(name, "").strip()
    return raw if raw else default


def env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "y", "on"}


def env_list(name: str, default: Sequence[str]) -> List[str]:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return list(default)
    return [item.strip() for item in raw.split(",") if item.strip()]


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def to_jsonable(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(v) for v in value]
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        value = float(value)
        return value if math.isfinite(value) else None
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    return value


def write_json(path: Path, payload: Any) -> None:
    ensure_dir(path.parent)
    path.write_text(json.dumps(to_jsonable(payload), indent=2) + "\n", encoding="utf-8")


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
EXP_DIR = SCRIPT_DIR.parent
TASK01_DIR = EXP_DIR / "task_01"
MANIFEST_PATH = TASK01_DIR / "datasets" / "manifest.json"
RESULTS_PATH = SCRIPT_DIR / "results.json"
ARTIFACT_DIR = SCRIPT_DIR / "artifacts"
PREDICTION_DIR = SCRIPT_DIR / "predictions"
MODEL_DIR = SCRIPT_DIR / "models"
LOG_DIR = SCRIPT_DIR / "logs"

DEFAULT_DATASETS = ["30-page-blocks", "182-satimage", "28-optdigits"]
MAX_DATASETS = env_int("ARA_MAX_DATASETS", 3)
MAX_TRAIN = env_int("ARA_MAX_TRAIN_EXAMPLES", 10000)
MAX_EVAL = env_int("ARA_MAX_EVAL_EXAMPLES", 2000)
MODEL_NAME = env_str("ARA_MODEL_NAME", "distilbert-base-uncased")
MAX_LENGTH = env_int("ARA_MAX_LENGTH", 256)
PER_DEVICE_TRAIN_BATCH = env_int("ARA_PER_DEVICE_TRAIN_BATCH_SIZE", 8)
PER_DEVICE_EVAL_BATCH = env_int("ARA_PER_DEVICE_EVAL_BATCH_SIZE", 16)
GRAD_ACCUM = env_int("ARA_GRADIENT_ACCUMULATION_STEPS", 2)
MAX_STEPS = env_int("ARA_MAX_STEPS", 150)
NUM_EPOCHS = env_float("ARA_NUM_TRAIN_EPOCHS", 2.0)
LR = env_float("ARA_LEARNING_RATE", 2e-4)
WEIGHT_DECAY = env_float("ARA_WEIGHT_DECAY", 0.01)
WARMUP_RATIO = env_float("ARA_WARMUP_RATIO", 0.05)
LORA_R = env_int("ARA_LORA_R", 8)
LORA_ALPHA = env_int("ARA_LORA_ALPHA", 16)
LORA_DROPOUT = env_float("ARA_LORA_DROPOUT", 0.05)
SEED = env_int("ARA_SEED", 42)
USE_FP16 = env_bool("ARA_USE_FP16", True)
USE_BF16 = env_bool("ARA_USE_BF16", False)
DATASET_FILTER = env_list("ARA_DATASET_SLUGS", DEFAULT_DATASETS)


@dataclass
class PreparedDataset:
    metadata: Dict[str, Any]
    frame: pd.DataFrame
    train_df: pd.DataFrame
    val_df: pd.DataFrame
    test_df: pd.DataFrame
    target_name: str
    label_list: List[str]
    text_columns: List[str]


def load_manifest(path: Path) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    if not path.exists():
        raise FileNotFoundError(f"Task 01 manifest not found: {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise RuntimeError("Manifest schema is not a JSON object")
    dataset_key = None
    for candidate in payload.keys():
        value = payload.get(candidate)
        if isinstance(value, list) and value and isinstance(value[0], dict):
            dataset_key = candidate
            break
    if dataset_key is None:
        raise RuntimeError("Could not locate dataset list in manifest")
    return payload, list(payload.get(dataset_key, []))


def dataset_slug_key(record: Dict[str, Any]) -> str:
    slug = record.get("dataset_slug")
    if slug:
        return str(slug)
    dataset_name = str(record.get("dataset_name", "dataset"))
    data_id = record.get("data_id", "unknown")
    return f"{data_id}-{dataset_name}".replace(" ", "-").lower()


def choose_dataset_records(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    keyed = {dataset_slug_key(record): record for record in records}
    chosen: List[Dict[str, Any]] = []
    for slug in DATASET_FILTER:
        if slug in keyed:
            chosen.append(keyed[slug])
    if chosen:
        return chosen[:MAX_DATASETS]
    ranked = sorted(
        records,
        key=lambda item: (
            int(item.get("n_features_used", 10**9)),
            int(item.get("n_classes", 10**9)),
            int(item.get("n_rows", 10**9)),
        ),
    )
    return ranked[:MAX_DATASETS]


def load_openml_frame(record: Dict[str, Any]) -> pd.DataFrame:
    data_id = record.get("data_id")
    name = record.get("dataset_name")
    kwargs: Dict[str, Any] = {"as_frame": True, "parser": "auto"}
    if data_id is not None:
        kwargs["data_id"] = int(data_id)
    elif name:
        kwargs["name"] = str(name)
        kwargs["version"] = "active"
    else:
        raise RuntimeError("Dataset record has neither data_id nor dataset_name")
    bunch = fetch_openml(**kwargs)
    frame = getattr(bunch, "frame", None)
    target_name = str(record.get("target_name", "target"))
    if frame is None:
        frame = pd.DataFrame(bunch.data)
        frame[target_name] = pd.Series(bunch.target, name=target_name)
    else:
        frame = frame.copy()
        if target_name not in frame.columns and getattr(bunch, "target", None) is not None:
            frame[target_name] = pd.Series(bunch.target, index=frame.index, name=target_name)
    if target_name not in frame.columns:
        raise RuntimeError(f"Target column {target_name!r} not found for dataset {record.get('dataset_slug')}")
    return frame


def load_split_indices(dataset_dir: Path) -> Dict[str, List[int]]:
    splits_path = dataset_dir / "splits.json"
    if not splits_path.exists():
        raise FileNotFoundError(f"Split file not found: {splits_path}")
    payload = json.loads(splits_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise RuntimeError(f"Unexpected split schema in {splits_path}")
    result: Dict[str, List[int]] = {}
    for key, value in payload.items():
        if isinstance(value, list):
            result[str(key)] = [int(x) for x in value]
    return result


def cap_frame(df: pd.DataFrame, limit: int) -> pd.DataFrame:
    if limit <= 0 or len(df) <= limit:
        return df.reset_index(drop=True)
    return df.sample(n=limit, random_state=SEED, replace=False).sort_index().reset_index(drop=True)


def pick_text_columns(feature_schema_path: Path, target_name: str, frame: pd.DataFrame) -> List[str]:
    if feature_schema_path.exists():
        schema = json.loads(feature_schema_path.read_text(encoding="utf-8"))
        columns = schema.get("columns", [])
        if isinstance(columns, list):
            names = [str(item.get("name")) for item in columns if isinstance(item, dict) and item.get("name") in frame.columns]
            if names:
                return [name for name in names if name != target_name]
    return [column for column in frame.columns if column != target_name]


def format_value(value: Any) -> str:
    if pd.isna(value):
        return "NA"
    if isinstance(value, (np.floating, float)):
        return f"{float(value):.6g}"
    if isinstance(value, (np.integer, int)):
        return str(int(value))
    text = str(value).strip().replace("\n", " ").replace("\r", " ")
    return text if text else "EMPTY"


def serialize_row(row: pd.Series, columns: Sequence[str]) -> str:
    parts = [f"{col}:{format_value(row[col])}" for col in columns]
    return " | ".join(parts)


def prepare_dataset(record: Dict[str, Any]) -> PreparedDataset:
    dataset_slug = dataset_slug_key(record)
    dataset_dir = TASK01_DIR / "datasets" / dataset_slug
    frame = load_openml_frame(record)
    target_name = str(record.get("target_name", "target"))
    splits = load_split_indices(dataset_dir)
    feature_schema_path = dataset_dir / "feature_schema.json"
    text_columns = pick_text_columns(feature_schema_path, target_name, frame)
    train_df = frame.iloc[splits.get("train", [])].copy()
    val_df = frame.iloc[splits.get("calibration", [])].copy()
    test_df = frame.iloc[splits.get("test", [])].copy()
    if train_df.empty or val_df.empty or test_df.empty:
        raise RuntimeError(f"One or more splits are empty for {dataset_slug}")
    train_df = cap_frame(train_df, MAX_TRAIN)
    val_df = cap_frame(val_df, MAX_EVAL)
    test_df = cap_frame(test_df, MAX_EVAL)
    label_list = sorted({str(value) for value in train_df[target_name].astype(str).tolist()})
    return PreparedDataset(
        metadata=record,
        frame=frame,
        train_df=train_df,
        val_df=val_df,
        test_df=test_df,
        target_name=target_name,
        label_list=label_list,
        text_columns=text_columns,
    )


def build_hf_dataset(df: pd.DataFrame, text_columns: Sequence[str], target_name: str, label_to_id: Dict[str, int]) -> Dataset:
    texts = [serialize_row(row, text_columns) for _, row in df.iterrows()]
    labels = [label_to_id[str(value)] for value in df[target_name].astype(str).tolist()]
    return Dataset.from_dict({"text": texts, "labels": labels})


def pick_lora_targets(model: torch.nn.Module) -> List[str]:
    candidates = set()
    for name, module in model.named_modules():
        if not isinstance(module, torch.nn.Linear):
            continue
        leaf = name.split(".")[-1]
        if leaf in {
            "q_lin",
            "k_lin",
            "v_lin",
            "out_lin",
            "q_proj",
            "k_proj",
            "v_proj",
            "o_proj",
            "query",
            "key",
            "value",
            "dense",
        }:
            candidates.add(leaf)
    preferred = ["q_lin", "v_lin", "q_proj", "v_proj", "query", "value", "k_lin", "k_proj", "key", "out_lin", "o_proj", "dense"]
    targets = [name for name in preferred if name in candidates]
    return targets or ["q_lin", "v_lin"]


def build_model_and_tokenizer(num_labels: int, label_list: Sequence[str]) -> Tuple[Any, Any, List[str]]:
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME, use_fast=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token or tokenizer.unk_token
    if tokenizer.pad_token is None:
        tokenizer.add_special_tokens({"pad_token": "[PAD]"})
    model = AutoModelForSequenceClassification.from_pretrained(
        MODEL_NAME,
        num_labels=num_labels,
        problem_type="single_label_classification",
    )
    if getattr(model.config, "pad_token_id", None) is None:
        model.config.pad_token_id = tokenizer.pad_token_id
    label2id = {label: idx for idx, label in enumerate(label_list)}
    id2label = {idx: label for label, idx in label2id.items()}
    model.config.label2id = label2id
    model.config.id2label = id2label
    if hasattr(model, "resize_token_embeddings"):
        try:
            model.resize_token_embeddings(len(tokenizer))
        except Exception:
            pass
    targets = pick_lora_targets(model)
    lora_config = LoraConfig(
        task_type=TaskType.SEQ_CLS,
        r=LORA_R,
        lora_alpha=LORA_ALPHA,
        lora_dropout=LORA_DROPOUT,
        target_modules=targets,
        bias="none",
    )
    model = get_peft_model(model, lora_config)
    return model, tokenizer, targets


def tokenize_dataset(dataset: Dataset, tokenizer: Any) -> Dataset:
    def tokenize_batch(batch: Dict[str, List[Any]]) -> Dict[str, Any]:
        return tokenizer(batch["text"], truncation=True, max_length=MAX_LENGTH)

    return dataset.map(tokenize_batch, batched=True, remove_columns=["text"])


def compute_metrics(eval_pred: Any) -> Dict[str, float]:
    logits, labels = eval_pred
    logits = np.asarray(logits)
    labels = np.asarray(labels)
    logits = logits - logits.max(axis=1, keepdims=True)
    probs = np.exp(logits)
    probs = probs / np.clip(probs.sum(axis=1, keepdims=True), EPS, None)
    preds = probs.argmax(axis=1)
    return {
        "accuracy": float(accuracy_score(labels, preds)),
        "nll": float(log_loss(labels, probs, labels=list(range(probs.shape[1])))),
    }


def normalize_probs(logits: np.ndarray) -> np.ndarray:
    logits = np.asarray(logits, dtype=np.float64)
    logits = logits - logits.max(axis=1, keepdims=True)
    probs = np.exp(logits)
    return probs / np.clip(probs.sum(axis=1, keepdims=True), EPS, None)


def entropy_rows(probabilities: np.ndarray) -> np.ndarray:
    logp = np.log(np.clip(probabilities, EPS, 1.0))
    return -np.sum(probabilities * logp, axis=1)


def make_prediction_table(
    df: pd.DataFrame,
    probabilities: np.ndarray,
    logits: np.ndarray,
    label_list: Sequence[str],
    target_name: str,
) -> pd.DataFrame:
    probabilities = np.asarray(probabilities, dtype=np.float64)
    logits = np.asarray(logits, dtype=np.float64)
    top1 = probabilities.argmax(axis=1)
    if probabilities.shape[1] > 1:
        top2_idx = np.argsort(-probabilities, axis=1)[:, :2]
        second = top2_idx[:, 1]
    else:
        second = np.zeros(len(df), dtype=np.int64)
    actual = df[target_name].astype(str).to_numpy()
    pred = np.array([label_list[i] for i in top1], dtype=object)
    pred2 = np.array([label_list[i] for i in second], dtype=object)
    top1_conf = probabilities[np.arange(len(df)), top1]
    top2_conf = probabilities[np.arange(len(df)), second]
    entropy = entropy_rows(probabilities)
    margin = top1_conf - top2_conf
    table = pd.DataFrame(
        {
            "row_id": np.arange(len(df), dtype=np.int64),
            "target": actual,
            "prediction_top1": pred,
            "prediction_top2": pred2,
            "confidence_top1": top1_conf,
            "confidence_top2": top2_conf,
            "margin": margin,
            "entropy": entropy,
            "correct": (actual == pred).astype(np.int64),
        }
    )
    for idx, label in enumerate(label_list):
        table[f"prob_{label}"] = probabilities[:, idx]
    for idx, label in enumerate(label_list):
        table[f"logit_{label}"] = logits[:, idx]
    return table


def gpu_stats() -> Dict[str, Any]:
    if not torch.cuda.is_available():
        return {"device": "cpu", "max_memory_allocated_mb": 0.0, "max_memory_reserved_mb": 0.0}
    return {
        "device": torch.cuda.get_device_name(0),
        "max_memory_allocated_mb": round(torch.cuda.max_memory_allocated() / (1024 ** 2), 2),
        "max_memory_reserved_mb": round(torch.cuda.max_memory_reserved() / (1024 ** 2), 2),
    }


def run_single_dataset(record: Dict[str, Any]) -> Dict[str, Any]:
    dataset_slug = dataset_slug_key(record)
    safe_print(f"[dataset] {dataset_slug}")
    prepared = prepare_dataset(record)
    label_to_id = {label: idx for idx, label in enumerate(prepared.label_list)}

    train_raw = build_hf_dataset(prepared.train_df, prepared.text_columns, prepared.target_name, label_to_id)
    val_raw = build_hf_dataset(prepared.val_df, prepared.text_columns, prepared.target_name, label_to_id)
    test_raw = build_hf_dataset(prepared.test_df, prepared.text_columns, prepared.target_name, label_to_id)

    model, tokenizer, lora_targets = build_model_and_tokenizer(len(prepared.label_list), prepared.label_list)
    train_ds = tokenize_dataset(train_raw, tokenizer)
    val_ds = tokenize_dataset(val_raw, tokenizer)
    test_ds = tokenize_dataset(test_raw, tokenizer)
    collator = DataCollatorWithPadding(tokenizer=tokenizer, pad_to_multiple_of=8 if torch.cuda.is_available() else None)

    output_dir = MODEL_DIR / dataset_slug
    log_dir = LOG_DIR / dataset_slug
    ensure_dir(output_dir)
    ensure_dir(log_dir)
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()

    train_steps = max(1, min(MAX_STEPS, math.ceil(len(train_ds) / max(1, PER_DEVICE_TRAIN_BATCH * GRAD_ACCUM)) * max(1, int(math.ceil(NUM_EPOCHS)))))
    fp16 = bool(torch.cuda.is_available() and USE_FP16 and not USE_BF16)
    bf16 = bool(torch.cuda.is_available() and USE_BF16)

    training_args = TrainingArguments(
        output_dir=str(output_dir),
        overwrite_output_dir=True,
        per_device_train_batch_size=PER_DEVICE_TRAIN_BATCH,
        per_device_eval_batch_size=PER_DEVICE_EVAL_BATCH,
        gradient_accumulation_steps=GRAD_ACCUM,
        learning_rate=LR,
        weight_decay=WEIGHT_DECAY,
        warmup_ratio=WARMUP_RATIO,
        max_steps=train_steps,
        num_train_epochs=NUM_EPOCHS,
        eval_strategy="epoch",
        save_strategy="epoch",
        logging_strategy="steps",
        logging_steps=max(1, min(25, train_steps)),
        save_total_limit=1,
        load_best_model_at_end=True,
        metric_for_best_model="accuracy",
        greater_is_better=True,
        remove_unused_columns=False,
        report_to=[],
        seed=SEED,
        data_seed=SEED,
        fp16=fp16,
        bf16=bf16,
        dataloader_num_workers=0,
    )

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_ds,
        eval_dataset=val_ds,
        tokenizer=tokenizer,
        data_collator=collator,
        compute_metrics=compute_metrics,
    )

    started_at = time.time()
    train_output = trainer.train()
    runtime_seconds = time.time() - started_at
    eval_metrics = trainer.evaluate(eval_dataset=val_ds)
    test_metrics = trainer.evaluate(eval_dataset=test_ds, metric_key_prefix="test")

    adapter_dir = output_dir / "adapter"
    ensure_dir(adapter_dir)
    trainer.model.save_pretrained(str(adapter_dir))
    tokenizer.save_pretrained(str(adapter_dir))

    val_pred = trainer.predict(val_ds)
    test_pred = trainer.predict(test_ds)
    val_probs = normalize_probs(val_pred.predictions)
    test_probs = normalize_probs(test_pred.predictions)
    val_table = make_prediction_table(prepared.val_df, val_probs, val_pred.predictions, prepared.label_list, prepared.target_name)
    test_table = make_prediction_table(prepared.test_df, test_probs, test_pred.predictions, prepared.label_list, prepared.target_name)

    val_pred_path = PREDICTION_DIR / f"{dataset_slug}_validation_predictions.csv"
    test_pred_path = PREDICTION_DIR / f"{dataset_slug}_test_predictions.csv"
    ensure_dir(PREDICTION_DIR)
    val_table.to_csv(val_pred_path, index=False)
    test_table.to_csv(test_pred_path, index=False)

    train_state = trainer.state.log_history
    train_log_path = LOG_DIR / f"{dataset_slug}_train_log.json"
    write_json(train_log_path, train_state)

    summary = {
        "dataset_slug": dataset_slug,
        "dataset_name": prepared.metadata.get("dataset_name"),
        "data_id": prepared.metadata.get("data_id"),
        "model_name": MODEL_NAME,
        "num_labels": len(prepared.label_list),
        "label_list": prepared.label_list,
        "text_columns": prepared.text_columns,
        "train_examples": len(prepared.train_df),
        "validation_examples": len(prepared.val_df),
        "test_examples": len(prepared.test_df),
        "max_steps": train_steps,
        "runtime_seconds": runtime_seconds,
        "gpu": gpu_stats(),
        "lora": {
            "r": LORA_R,
            "alpha": LORA_ALPHA,
            "dropout": LORA_DROPOUT,
            "target_modules": lora_targets,
        },
        "metrics": {
            "train_loss": float(getattr(train_output, "training_loss", float("nan"))),
            "validation_accuracy": float(eval_metrics.get("eval_accuracy", float("nan"))),
            "validation_nll": float(eval_metrics.get("eval_nll", float("nan"))),
            "test_accuracy": float(test_metrics.get("test_accuracy", float("nan"))),
            "test_nll": float(test_metrics.get("test_nll", float("nan"))),
        },
        "artifacts": {
            "adapter_dir": str(adapter_dir.relative_to(SCRIPT_DIR)),
            "validation_predictions": str(val_pred_path.relative_to(SCRIPT_DIR)),
            "test_predictions": str(test_pred_path.relative_to(SCRIPT_DIR)),
            "train_log": str(train_log_path.relative_to(SCRIPT_DIR)),
        },
    }
    return summary


def main() -> int:
    ensure_dir(ARTIFACT_DIR)
    ensure_dir(PREDICTION_DIR)
    ensure_dir(MODEL_DIR)
    ensure_dir(LOG_DIR)

    results: Dict[str, Any] = {
        "script_dir": str(SCRIPT_DIR),
        "project_root": str(PROJECT_ROOT),
        "task01_manifest": str(MANIFEST_PATH),
        "config": {
            "model_name": MODEL_NAME,
            "max_datasets": MAX_DATASETS,
            "max_train_examples": MAX_TRAIN,
            "max_eval_examples": MAX_EVAL,
            "max_length": MAX_LENGTH,
            "per_device_train_batch_size": PER_DEVICE_TRAIN_BATCH,
            "per_device_eval_batch_size": PER_DEVICE_EVAL_BATCH,
            "gradient_accumulation_steps": GRAD_ACCUM,
            "num_train_epochs": NUM_EPOCHS,
            "max_steps": MAX_STEPS,
            "learning_rate": LR,
            "weight_decay": WEIGHT_DECAY,
            "warmup_ratio": WARMUP_RATIO,
            "seed": SEED,
        },
        "datasets": [],
        "errors": [],
        "summary": {},
    }

    try:
        if MISSING_DEPENDENCIES:
            raise RuntimeError(f"Missing required packages: {', '.join(sorted(set(MISSING_DEPENDENCIES)))}")
        manifest_payload, manifest_records = load_manifest(MANIFEST_PATH)
        manifest_keys = sorted(manifest_payload.keys())
        safe_print(f"[manifest] keys={manifest_keys}")
        chosen = choose_dataset_records(manifest_records)
        safe_print(f"[plan] selected {len(chosen)} datasets")
        start_time = time.time()
        for record in chosen:
            try:
                dataset_summary = run_single_dataset(record)
                results["datasets"].append(dataset_summary)
            except Exception as exc:
                error_record = {
                    "dataset_slug": dataset_slug_key(record),
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                }
                safe_print(f"[error] {error_record['dataset_slug']}: {exc}")
                results["errors"].append(error_record)
        runtime_seconds = time.time() - start_time
        val_accs = [item["metrics"]["validation_accuracy"] for item in results["datasets"] if math.isfinite(item["metrics"]["validation_accuracy"])]
        test_accs = [item["metrics"]["test_accuracy"] for item in results["datasets"] if math.isfinite(item["metrics"]["test_accuracy"])]
        results["summary"] = {
            "completed_datasets": len(results["datasets"]),
            "failed_datasets": len(results["errors"]),
            "mean_validation_accuracy": float(np.mean(val_accs)) if val_accs else None,
            "mean_test_accuracy": float(np.mean(test_accs)) if test_accs else None,
            "runtime_seconds": runtime_seconds,
            "device": "cuda" if torch.cuda.is_available() else "cpu",
        }
        write_json(RESULTS_PATH, results)
        safe_print("[done] wrote results.json")
        return 0 if results["datasets"] else 1
    except Exception as exc:
        results["fatal_error"] = str(exc)
        results["fatal_traceback"] = traceback.format_exc()
        write_json(RESULTS_PATH, results)
        safe_print(f"[fatal] {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
