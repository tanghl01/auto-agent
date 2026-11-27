#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
import math
import os
import random
import time
from pathlib import Path
from typing import Any

import numpy as np
import torch
from datasets import load_from_disk
from peft import LoraConfig, TaskType, get_peft_model
from sklearn.metrics import accuracy_score, f1_score
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    DataCollatorWithPadding,
    Trainer,
    TrainingArguments,
)


ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = ROOT.parents[1]
TASK01 = PROJECT_ROOT / "exp" / "task_01"
OUT = ROOT / "artifacts"
RUNS = OUT / "runs"

MODEL_NAME = "roberta-base"
SEED = 505
RANKS = [2, 64]
BUDGETS = [1, 10, 42, 170, 682]
MAX_LENGTH = 256


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key) for key in fieldnames})


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    try:
        torch.use_deterministic_algorithms(True, warn_only=True)
    except Exception:
        pass


def tokenize_split(split: Any, tokenizer: Any) -> Any:
    def tok(batch: dict[str, list[Any]]) -> dict[str, Any]:
        return tokenizer(batch["text"], truncation=True, max_length=MAX_LENGTH)

    return split.map(tok, batched=True)


def subset_by_record_ids(split: Any, record_ids: list[str]) -> Any:
    positions = {str(row["record_id"]): idx for idx, row in enumerate(split)}
    return split.select([positions[rid] for rid in record_ids])


def compute_metrics(eval_pred: Any) -> dict[str, float]:
    logits, labels = eval_pred
    preds = np.asarray(logits).argmax(axis=-1)
    labels = np.asarray(labels)
    return {
        "accuracy": float(accuracy_score(labels, preds)),
        "macro_f1": float(f1_score(labels, preds, average="macro")),
    }


def count_trainable(model: torch.nn.Module) -> tuple[int, int]:
    trainable = 0
    total = 0
    for param in model.parameters():
        n = int(param.numel())
        total += n
        if param.requires_grad:
            trainable += n
    return trainable, total


def main() -> int:
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    OUT.mkdir(parents=True, exist_ok=True)
    RUNS.mkdir(parents=True, exist_ok=True)

    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME, local_files_only=True)
    dataset = load_from_disk(str(TASK01 / "artifacts" / "datasets" / "sst_2"))
    slice_meta = json.loads(
        (TASK01 / "artifacts" / "few_shot_slices" / "sst_2" / "epc_008_draw_00.json").read_text(
            encoding="utf-8"
        )
    )
    train_raw = subset_by_record_ids(dataset["train"], list(slice_meta["slice_record_ids"]))
    validation_raw = dataset["validation"].select(range(min(1024, len(dataset["validation"]))))
    train_ds = tokenize_split(train_raw, tokenizer)
    validation_ds = tokenize_split(validation_raw, tokenizer)
    test_ds = tokenize_split(dataset["test"], tokenizer)

    rows: list[dict[str, Any]] = []
    for rank in RANKS:
        for steps in BUDGETS:
            run_dir = RUNS / f"rank_{rank:03d}" / f"steps_{steps:03d}"
            metrics_path = run_dir / "metrics.json"
            if metrics_path.exists():
                cached = json.loads(metrics_path.read_text(encoding="utf-8"))
                if cached.get("status") == "ok":
                    rows.append(cached)
                    continue

            set_seed(SEED)
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                torch.cuda.reset_peak_memory_stats()
            started = time.time()
            row: dict[str, Any] = {
                "dataset_slug": "sst_2",
                "examples_per_class": 8,
                "draw_id": 0,
                "seed": SEED,
                "rank": rank,
                "step_budget": steps,
                "train_examples": int(len(train_ds)),
                "test_examples": int(len(test_ds)),
                "status": "running",
            }
            write_json(metrics_path, row)
            try:
                model = AutoModelForSequenceClassification.from_pretrained(
                    MODEL_NAME,
                    num_labels=2,
                    local_files_only=True,
                )
                model = get_peft_model(
                    model,
                    LoraConfig(
                        r=rank,
                        lora_alpha=max(8, rank * 2),
                        lora_dropout=0.05,
                        bias="none",
                        task_type=TaskType.SEQ_CLS,
                        target_modules=["query", "value"],
                    ),
                )
                trainable, total = count_trainable(model)
                args = TrainingArguments(
                    output_dir=str(run_dir / "trainer"),
                    per_device_train_batch_size=8,
                    per_device_eval_batch_size=64,
                    gradient_accumulation_steps=8,
                    max_steps=steps,
                    learning_rate=2e-4,
                    warmup_ratio=0.06,
                    weight_decay=0.01,
                    logging_steps=max(1, steps // 4),
                    save_strategy="no",
                    eval_strategy="no",
                    report_to="none",
                    fp16=torch.cuda.is_available(),
                    bf16=False,
                    dataloader_num_workers=0,
                    remove_unused_columns=True,
                    seed=SEED,
                    data_seed=SEED,
                    disable_tqdm=True,
                    skip_memory_metrics=True,
                )
                trainer = Trainer(
                    model=model,
                    args=args,
                    train_dataset=train_ds,
                    eval_dataset=validation_ds,
                    processing_class=tokenizer,
                    data_collator=DataCollatorWithPadding(tokenizer),
                    compute_metrics=compute_metrics,
                )
                train_metrics = trainer.train().metrics
                val_metrics = trainer.evaluate(eval_dataset=validation_ds)
                test_metrics = trainer.evaluate(eval_dataset=test_ds, metric_key_prefix="test")
                row.update(
                    {
                        "status": "ok",
                        "trainable_parameters": trainable,
                        "trainable_fraction": trainable / total,
                        "wall_time_sec": time.time() - started,
                        "train_loss": float(train_metrics.get("train_loss", math.nan)),
                        "validation_accuracy": float(val_metrics.get("eval_accuracy", math.nan)),
                        "validation_macro_f1": float(val_metrics.get("eval_macro_f1", math.nan)),
                        "test_accuracy": float(test_metrics.get("test_accuracy", math.nan)),
                        "test_macro_f1": float(test_metrics.get("test_macro_f1", math.nan)),
                    }
                )
            except Exception as exc:
                row.update({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
            finally:
                write_json(metrics_path, row)
                rows.append(row)
                write_json(
                    OUT / "progress.json",
                    {
                        "completed": sum(1 for x in rows if x.get("status") == "ok"),
                        "errors": sum(1 for x in rows if x.get("status") == "error"),
                        "planned": len(RANKS) * len(BUDGETS),
                    },
                )

    fields = [
        "dataset_slug",
        "examples_per_class",
        "draw_id",
        "seed",
        "rank",
        "step_budget",
        "status",
        "train_examples",
        "test_examples",
        "test_accuracy",
        "test_macro_f1",
        "validation_accuracy",
        "validation_macro_f1",
        "train_loss",
        "trainable_parameters",
        "trainable_fraction",
        "wall_time_sec",
        "error",
    ]
    write_csv(OUT / "budget_response_runs.csv", rows, fields)
    write_json(OUT / "summary.json", {"seed": SEED, "ranks": RANKS, "budgets": BUDGETS, "rows": rows})
    return 0 if all(row.get("status") == "ok" for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
