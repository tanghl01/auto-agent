#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
import math
import os
import random
import time
from collections import defaultdict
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
MAX_LENGTH = 256
RANKS = [2, 8, 16, 64]
SEED = 404
INVERSE_STEPS = {2: 682, 8: 42, 16: 10, 64: 1}
EQUAL_STEPS = {rank: 42 for rank in RANKS}
CONDITIONS = [
    {"dataset_slug": "sst_2", "examples_per_class": 8, "draw_id": 1, "num_labels": 2},
    {"dataset_slug": "sst_2", "examples_per_class": 8, "draw_id": 2, "num_labels": 2},
    {"dataset_slug": "ag_news", "examples_per_class": 8, "draw_id": 0, "num_labels": 4},
]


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
    missing = [rid for rid in record_ids if rid not in positions]
    if missing:
        raise KeyError(f"missing record_ids in normalized train split: {missing[:3]}")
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


def load_condition(condition: dict[str, Any], tokenizer: Any) -> tuple[Any, Any, Any, int]:
    dataset_slug = str(condition["dataset_slug"])
    epc = int(condition["examples_per_class"])
    draw_id = int(condition["draw_id"])
    dataset = load_from_disk(str(TASK01 / "artifacts" / "datasets" / dataset_slug))
    slice_path = (
        TASK01
        / "artifacts"
        / "few_shot_slices"
        / dataset_slug
        / f"epc_{epc:03d}_draw_{draw_id:02d}.json"
    )
    slice_meta = json.loads(slice_path.read_text(encoding="utf-8"))
    train_raw = subset_by_record_ids(dataset["train"], list(slice_meta["slice_record_ids"]))
    validation_raw = dataset["validation"].select(range(min(1024, len(dataset["validation"]))))
    test_raw = dataset["test"]
    return (
        tokenize_split(train_raw, tokenizer),
        tokenize_split(validation_raw, tokenizer),
        tokenize_split(test_raw, tokenizer),
        int(slice_meta["num_examples"]),
    )


def summarize(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    ok_rows = [row for row in rows if row.get("status") == "ok"]
    grouped: dict[tuple[str, int, int, str, int], list[dict[str, Any]]] = defaultdict(list)
    for row in ok_rows:
        key = (
            str(row["dataset_slug"]),
            int(row["examples_per_class"]),
            int(row["draw_id"]),
            str(row["regime"]),
            int(row["rank"]),
        )
        grouped[key].append(row)

    summary_rows: list[dict[str, Any]] = []
    for (dataset_slug, epc, draw_id, regime, rank), group in sorted(grouped.items()):
        acc = np.asarray([float(x["test_accuracy"]) for x in group], dtype=float)
        f1 = np.asarray([float(x["test_macro_f1"]) for x in group], dtype=float)
        summary_rows.append(
            {
                "dataset_slug": dataset_slug,
                "examples_per_class": epc,
                "draw_id": draw_id,
                "regime": regime,
                "rank": rank,
                "n": len(group),
                "step_budget": int(group[0]["step_budget"]),
                "test_accuracy_mean": float(acc.mean()),
                "test_macro_f1_mean": float(f1.mean()),
                "train_loss_mean": float(np.mean([float(x["train_loss"]) for x in group])),
            }
        )

    pair_rows: list[dict[str, Any]] = []
    by_condition: dict[tuple[str, int, int, str], dict[int, dict[str, Any]]] = defaultdict(dict)
    for row in ok_rows:
        key = (str(row["dataset_slug"]), int(row["examples_per_class"]), int(row["draw_id"]), str(row["regime"]))
        by_condition[key][int(row["rank"])] = row
    for (dataset_slug, epc, draw_id, regime), rank_rows in sorted(by_condition.items()):
        for low, high in [(2, 64), (8, 64), (16, 64), (2, 8)]:
            if low not in rank_rows or high not in rank_rows:
                continue
            pair_rows.append(
                {
                    "dataset_slug": dataset_slug,
                    "examples_per_class": epc,
                    "draw_id": draw_id,
                    "regime": regime,
                    "low_rank": low,
                    "high_rank": high,
                    "delta_low_minus_high": float(rank_rows[low]["test_accuracy"])
                    - float(rank_rows[high]["test_accuracy"]),
                    "low_wins": int(float(rank_rows[low]["test_accuracy"]) > float(rank_rows[high]["test_accuracy"])),
                }
            )
    return summary_rows, pair_rows


def main() -> int:
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    OUT.mkdir(parents=True, exist_ok=True)
    RUNS.mkdir(parents=True, exist_ok=True)

    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME, local_files_only=True)
    cached_splits: dict[tuple[str, int, int], tuple[Any, Any, Any, int]] = {}
    rows: list[dict[str, Any]] = []
    regimes = [
        ("inverse_rank_original_steps", INVERSE_STEPS),
        ("equal_42_steps", EQUAL_STEPS),
    ]

    for condition in CONDITIONS:
        key = (
            str(condition["dataset_slug"]),
            int(condition["examples_per_class"]),
            int(condition["draw_id"]),
        )
        cached_splits[key] = load_condition(condition, tokenizer)
        train_ds, validation_ds, test_ds, train_examples = cached_splits[key]
        for regime, step_map in regimes:
            for rank in RANKS:
                run_dir = RUNS / key[0] / f"epc_{key[1]:03d}" / f"draw_{key[2]:02d}" / regime / f"rank_{rank:03d}"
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
                    "dataset_slug": key[0],
                    "examples_per_class": key[1],
                    "draw_id": key[2],
                    "regime": regime,
                    "seed": SEED,
                    "rank": rank,
                    "step_budget": int(step_map[rank]),
                    "train_examples": train_examples,
                    "test_examples": int(len(test_ds)),
                    "validation_examples": int(len(validation_ds)),
                    "status": "running",
                }
                write_json(metrics_path, row)
                try:
                    model = AutoModelForSequenceClassification.from_pretrained(
                        MODEL_NAME,
                        num_labels=int(condition["num_labels"]),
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
                        max_steps=int(step_map[rank]),
                        learning_rate=2e-4,
                        warmup_ratio=0.06,
                        weight_decay=0.01,
                        logging_steps=max(1, int(step_map[rank]) // 4),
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
                    validation_metrics = trainer.evaluate(eval_dataset=validation_ds)
                    test_metrics = trainer.evaluate(eval_dataset=test_ds, metric_key_prefix="test")
                    row.update(
                        {
                            "status": "ok",
                            "trainable_parameters": trainable,
                            "total_parameters": total,
                            "trainable_fraction": trainable / total,
                            "wall_time_sec": time.time() - started,
                            "max_memory_gb": float(torch.cuda.max_memory_allocated() / (1024**3))
                            if torch.cuda.is_available()
                            else None,
                            "train_loss": float(train_metrics.get("train_loss", math.nan)),
                            "validation_accuracy": float(validation_metrics.get("eval_accuracy", math.nan)),
                            "validation_macro_f1": float(validation_metrics.get("eval_macro_f1", math.nan)),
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
                            "planned": len(CONDITIONS) * len(regimes) * len(RANKS),
                        },
                    )

    fields = [
        "dataset_slug",
        "examples_per_class",
        "draw_id",
        "regime",
        "seed",
        "rank",
        "step_budget",
        "status",
        "train_examples",
        "test_examples",
        "validation_examples",
        "test_accuracy",
        "test_macro_f1",
        "validation_accuracy",
        "validation_macro_f1",
        "train_loss",
        "trainable_parameters",
        "trainable_fraction",
        "wall_time_sec",
        "max_memory_gb",
        "error",
    ]
    write_csv(OUT / "runs.csv", rows, fields)
    summary_rows, pair_rows = summarize(rows)
    write_csv(
        OUT / "summary_by_condition_regime_rank.csv",
        summary_rows,
        [
            "dataset_slug",
            "examples_per_class",
            "draw_id",
            "regime",
            "rank",
            "n",
            "step_budget",
            "test_accuracy_mean",
            "test_macro_f1_mean",
            "train_loss_mean",
        ],
    )
    write_csv(
        OUT / "pairwise_rank64_deltas.csv",
        pair_rows,
        [
            "dataset_slug",
            "examples_per_class",
            "draw_id",
            "regime",
            "low_rank",
            "high_rank",
            "delta_low_minus_high",
            "low_wins",
        ],
    )
    write_json(
        OUT / "summary.json",
        {
            "conditions": CONDITIONS,
            "seed": SEED,
            "ranks": RANKS,
            "regimes": [name for name, _ in regimes],
            "completed": sum(1 for x in rows if x.get("status") == "ok"),
            "errors": sum(1 for x in rows if x.get("status") == "error"),
            "summary_rows": summary_rows,
            "pair_rows": pair_rows,
        },
    )
    return 0 if all(row.get("status") == "ok" for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
