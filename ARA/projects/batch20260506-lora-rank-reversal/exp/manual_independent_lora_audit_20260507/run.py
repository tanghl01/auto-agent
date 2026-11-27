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
DATASET_ROOT = TASK01 / "artifacts" / "datasets" / "sst_2"
SLICE_PATH = TASK01 / "artifacts" / "few_shot_slices" / "sst_2" / "epc_008_draw_00.json"
OUT = ROOT / "artifacts"
RUNS = OUT / "runs"

RANKS = [2, 8, 16, 64]
SEEDS = [101, 202, 303]
INVERSE_STEPS = {2: 682, 8: 42, 16: 10, 64: 1}
EQUAL_STEPS = 42
MODEL_NAME = "roberta-base"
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
    missing = [rid for rid in record_ids if rid not in positions]
    if missing:
        raise KeyError(f"missing record_ids in normalized train split: {missing[:3]}")
    return split.select([positions[rid] for rid in record_ids])


def count_trainable(model: torch.nn.Module) -> tuple[int, int]:
    trainable = 0
    total = 0
    for param in model.parameters():
        n = int(param.numel())
        total += n
        if param.requires_grad:
            trainable += n
    return trainable, total


def compute_metrics(eval_pred: Any) -> dict[str, float]:
    logits, labels = eval_pred
    preds = np.asarray(logits).argmax(axis=-1)
    labels = np.asarray(labels)
    return {
        "accuracy": float(accuracy_score(labels, preds)),
        "macro_f1": float(f1_score(labels, preds, average="macro")),
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    grouped: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        if row.get("status") == "ok":
            grouped[(str(row["regime"]), int(row["rank"]))].append(row)

    summary_rows: list[dict[str, Any]] = []
    for (regime, rank), group in sorted(grouped.items()):
        acc = np.array([float(x["test_accuracy"]) for x in group], dtype=float)
        f1 = np.array([float(x["test_macro_f1"]) for x in group], dtype=float)
        summary_rows.append(
            {
                "regime": regime,
                "rank": rank,
                "n": len(group),
                "test_accuracy_mean": float(acc.mean()),
                "test_accuracy_std": float(acc.std(ddof=1)) if len(acc) > 1 else 0.0,
                "test_macro_f1_mean": float(f1.mean()),
                "test_macro_f1_std": float(f1.std(ddof=1)) if len(f1) > 1 else 0.0,
                "step_budget": int(group[0]["step_budget"]),
            }
        )

    pair_rows: list[dict[str, Any]] = []
    by_seed_regime: dict[tuple[str, int], dict[int, dict[str, Any]]] = defaultdict(dict)
    for row in rows:
        if row.get("status") == "ok":
            by_seed_regime[(str(row["regime"]), int(row["seed"]))][int(row["rank"])] = row
    for (regime, seed), rank_rows in sorted(by_seed_regime.items()):
        for i, low in enumerate(RANKS):
            for high in RANKS[i + 1 :]:
                if low not in rank_rows or high not in rank_rows:
                    continue
                delta = float(rank_rows[low]["test_accuracy"]) - float(rank_rows[high]["test_accuracy"])
                pair_rows.append(
                    {
                        "regime": regime,
                        "seed": seed,
                        "low_rank": low,
                        "high_rank": high,
                        "delta_low_minus_high": delta,
                        "low_wins": int(delta > 0),
                    }
                )

    pair_summary: list[dict[str, Any]] = []
    by_pair: dict[tuple[str, int, int], list[dict[str, Any]]] = defaultdict(list)
    for row in pair_rows:
        by_pair[(str(row["regime"]), int(row["low_rank"]), int(row["high_rank"]))].append(row)
    for (regime, low, high), group in sorted(by_pair.items()):
        deltas = np.array([float(x["delta_low_minus_high"]) for x in group], dtype=float)
        pair_summary.append(
            {
                "regime": regime,
                "low_rank": low,
                "high_rank": high,
                "n": len(group),
                "mean_delta_low_minus_high": float(deltas.mean()),
                "std_delta_low_minus_high": float(deltas.std(ddof=1)) if len(deltas) > 1 else 0.0,
                "low_win_rate": float(np.mean([int(x["low_wins"]) for x in group])),
            }
        )

    return {
        "summary_rows": summary_rows,
        "pair_rows": pair_rows,
        "pair_summary": pair_summary,
    }


def main() -> int:
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    OUT.mkdir(parents=True, exist_ok=True)
    RUNS.mkdir(parents=True, exist_ok=True)

    slice_meta = json.loads(SLICE_PATH.read_text(encoding="utf-8"))
    dataset = load_from_disk(str(DATASET_ROOT))
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME, local_files_only=True)
    train_raw = subset_by_record_ids(dataset["train"], list(slice_meta["slice_record_ids"]))
    test_raw = dataset["test"]
    validation_raw = dataset["validation"].select(range(min(1024, len(dataset["validation"]))))

    train_ds = tokenize_split(train_raw, tokenizer)
    test_ds = tokenize_split(test_raw, tokenizer)
    validation_ds = tokenize_split(validation_raw, tokenizer)

    regimes = [
        ("inverse_rank_original_steps", INVERSE_STEPS),
        ("equal_42_steps", {rank: EQUAL_STEPS for rank in RANKS}),
    ]
    rows: list[dict[str, Any]] = []

    for regime, step_map in regimes:
        for seed in SEEDS:
            for rank in RANKS:
                run_dir = RUNS / regime / f"seed_{seed}" / f"rank_{rank:03d}"
                metrics_path = run_dir / "metrics.json"
                if metrics_path.exists():
                    cached = json.loads(metrics_path.read_text(encoding="utf-8"))
                    if cached.get("status") == "ok":
                        rows.append(cached)
                        continue

                set_seed(seed)
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
                    torch.cuda.reset_peak_memory_stats()

                started = time.time()
                row: dict[str, Any] = {
                    "regime": regime,
                    "seed": seed,
                    "rank": rank,
                    "step_budget": int(step_map[rank]),
                    "dataset_slug": "sst_2",
                    "examples_per_class": 8,
                    "draw_id": 0,
                    "train_examples": int(len(train_ds)),
                    "test_examples": int(len(test_ds)),
                    "validation_examples": int(len(validation_ds)),
                    "status": "running",
                }
                write_json(metrics_path, row)

                try:
                    model = AutoModelForSequenceClassification.from_pretrained(
                        MODEL_NAME,
                        num_labels=2,
                        local_files_only=True,
                    )
                    config = LoraConfig(
                        r=rank,
                        lora_alpha=max(8, rank * 2),
                        lora_dropout=0.05,
                        bias="none",
                        task_type=TaskType.SEQ_CLS,
                        target_modules=["query", "value"],
                    )
                    model = get_peft_model(model, config)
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
                        seed=seed,
                        data_seed=seed,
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
                    elapsed = time.time() - started
                    max_memory_gb = (
                        float(torch.cuda.max_memory_allocated() / (1024**3)) if torch.cuda.is_available() else None
                    )
                    row.update(
                        {
                            "status": "ok",
                            "trainable_parameters": trainable,
                            "total_parameters": total,
                            "trainable_fraction": trainable / total,
                            "wall_time_sec": elapsed,
                            "max_memory_gb": max_memory_gb,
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
                    compact = {
                        "completed": sum(1 for x in rows if x.get("status") == "ok"),
                        "errors": sum(1 for x in rows if x.get("status") == "error"),
                        "planned": len(regimes) * len(SEEDS) * len(RANKS),
                    }
                    write_json(OUT / "progress.json", compact)

    fields = [
        "regime",
        "seed",
        "rank",
        "step_budget",
        "status",
        "test_accuracy",
        "test_macro_f1",
        "validation_accuracy",
        "validation_macro_f1",
        "trainable_parameters",
        "trainable_fraction",
        "wall_time_sec",
        "max_memory_gb",
        "error",
    ]
    write_csv(OUT / "runs.csv", rows, fields)
    summary = summarize(rows)
    write_json(OUT / "summary.json", summary)
    write_csv(
        OUT / "summary_by_regime_rank.csv",
        summary["summary_rows"],
        [
            "regime",
            "rank",
            "n",
            "step_budget",
            "test_accuracy_mean",
            "test_accuracy_std",
            "test_macro_f1_mean",
            "test_macro_f1_std",
        ],
    )
    write_csv(
        OUT / "rank_pair_summary.csv",
        summary["pair_summary"],
        [
            "regime",
            "low_rank",
            "high_rank",
            "n",
            "mean_delta_low_minus_high",
            "std_delta_low_minus_high",
            "low_win_rate",
        ],
    )
    return 0 if all(row.get("status") == "ok" for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
