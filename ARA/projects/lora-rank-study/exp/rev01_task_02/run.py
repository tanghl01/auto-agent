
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


import json
import math
import os
import random
import time
import traceback
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, List, Tuple, Optional

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from datasets import load_dataset, Dataset
from sklearn.metrics import accuracy_score, f1_score
from transformers import (
    AutoConfig,
    AutoModel,
    AutoModelForSequenceClassification,
    AutoTokenizer,
    DataCollatorWithPadding,
    EarlyStoppingCallback,
    Trainer,
    TrainingArguments,
    set_seed,
)

try:
    from peft import LoraConfig, PrefixTuningConfig, TaskType, get_peft_model
except Exception:
    LoraConfig = None
    PrefixTuningConfig = None
    TaskType = None
    get_peft_model = None


def safe_print(*args, **kwargs):
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            import sys

            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            try:
                import sys

                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def set_all_seeds(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed) if torch.cuda.is_available() else None
    set_seed(seed)
    os.environ["PYTHONHASHSEED"] = str(seed)


@dataclass
class MethodConfig:
    name: str
    kind: str
    lora_r: Optional[int] = None
    prefix_tokens: Optional[int] = None
    adapter_dim: Optional[int] = None
    control_dim: Optional[int] = None


class PooledClassifier(nn.Module):
    def __init__(self, backbone: nn.Module, hidden_size: int, num_labels: int, dropout: float = 0.1):
        super().__init__()
        self.backbone = backbone
        self.dropout = nn.Dropout(dropout)
        self.classifier = nn.Linear(hidden_size, num_labels)

    def forward(self, input_ids=None, attention_mask=None, labels=None, **kwargs):
        outputs = self.backbone(input_ids=input_ids, attention_mask=attention_mask, **kwargs)
        hidden = outputs.last_hidden_state
        pooled = hidden[:, 0]
        logits = self.classifier(self.dropout(pooled))
        loss = None
        if labels is not None:
            loss = nn.functional.cross_entropy(logits, labels)
        return {"loss": loss, "logits": logits}


class ResidualBottleneckClassifier(nn.Module):
    def __init__(
        self,
        backbone: nn.Module,
        hidden_size: int,
        bottleneck_dim: int,
        num_labels: int,
        dropout: float = 0.1,
        freeze_backbone: bool = True,
        train_classifier: bool = True,
    ):
        super().__init__()
        self.backbone = backbone
        self.dropout = nn.Dropout(dropout)
        self.down = nn.Linear(hidden_size, bottleneck_dim)
        self.up = nn.Linear(bottleneck_dim, hidden_size)
        self.activation = nn.GELU()
        self.classifier = nn.Linear(hidden_size, num_labels)
        if freeze_backbone:
            for p in self.backbone.parameters():
                p.requires_grad = False
        if not train_classifier:
            for p in self.classifier.parameters():
                p.requires_grad = False

    def forward(self, input_ids=None, attention_mask=None, labels=None, **kwargs):
        outputs = self.backbone(input_ids=input_ids, attention_mask=attention_mask, **kwargs)
        hidden = outputs.last_hidden_state[:, 0]
        residual = self.up(self.activation(self.down(hidden)))
        pooled = hidden + residual
        logits = self.classifier(self.dropout(pooled))
        loss = None
        if labels is not None:
            loss = nn.functional.cross_entropy(logits, labels)
        return {"loss": loss, "logits": logits}


def compute_metrics(eval_pred):
    logits, labels = eval_pred
    preds = np.argmax(logits, axis=-1)
    return {
        "accuracy": float(accuracy_score(labels, preds)),
        "f1_macro": float(f1_score(labels, preds, average="macro", zero_division=0)),
    }


def load_rep_dataset(dataset_name: str = "glue", config: str = "sst2") -> Tuple[Dataset, Dataset, str, str, int]:
    ds = load_dataset(dataset_name, config)
    if dataset_name == "glue" and config == "sst2":
        return ds["train"], ds["validation"], "sentence", "label", 2
    raise ValueError(f"Unsupported dataset: {dataset_name}/{config}")


def stratified_few_shot_split(train_ds: Dataset, label_col: str, n_per_class: int, seed: int) -> Dataset:
    df = train_ds.to_pandas()
    chunks = []
    for label in sorted(df[label_col].unique()):
        part = df[df[label_col] == label].sample(n=min(n_per_class, int((df[label_col] == label).sum())), random_state=seed)
        chunks.append(part)
    out = pd.concat(chunks, ignore_index=True).sample(frac=1.0, random_state=seed).reset_index(drop=True)
    return Dataset.from_pandas(out, preserve_index=False)


def split_train_val(ds: Dataset, label_col: str, val_frac: float, seed: int) -> Tuple[Dataset, Dataset]:
    df = ds.to_pandas()
    train_parts = []
    val_parts = []
    for label in sorted(df[label_col].unique()):
        part = df[df[label_col] == label].sample(frac=1.0, random_state=seed).reset_index(drop=True)
        n_val = max(1, int(round(len(part) * val_frac)))
        val_parts.append(part.iloc[:n_val])
        train_parts.append(part.iloc[n_val:])
    train_df = pd.concat(train_parts, ignore_index=True).sample(frac=1.0, random_state=seed).reset_index(drop=True)
    val_df = pd.concat(val_parts, ignore_index=True).sample(frac=1.0, random_state=seed).reset_index(drop=True)
    return Dataset.from_pandas(train_df, preserve_index=False), Dataset.from_pandas(val_df, preserve_index=False)


def tokenize_dataset(ds: Dataset, tokenizer, text_col: str, label_col: str, max_length: int) -> Dataset:
    def fn(batch):
        return tokenizer(batch[text_col], truncation=True, max_length=max_length)
    tokenized = ds.map(fn, batched=True)
    if "labels" not in tokenized.column_names:
        tokenized = tokenized.rename_column(label_col, "labels")
    cols_to_remove = [c for c in tokenized.column_names if c not in {"input_ids", "attention_mask", "token_type_ids", "labels"}]
    tokenized = tokenized.remove_columns(cols_to_remove)
    tokenized.set_format("torch")
    return tokenized


def trainable_param_count(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters() if p.requires_grad)


def total_param_count(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters())


def build_model(method: MethodConfig, model_name: str, num_labels: int, hidden_size: int, target_lora_r: int):
    if method.kind == "full_ft":
        model = AutoModelForSequenceClassification.from_pretrained(model_name, num_labels=num_labels)
        return model

    if method.kind == "lora":
        if get_peft_model is None:
            raise RuntimeError("peft is required for LoRA")
        model = AutoModelForSequenceClassification.from_pretrained(model_name, num_labels=num_labels)
        cfg = LoraConfig(
            task_type=TaskType.SEQ_CLS,
            r=int(method.lora_r or target_lora_r),
            lora_alpha=int((method.lora_r or target_lora_r) * 2),
            lora_dropout=0.1,
            target_modules=["q_lin", "v_lin"],
            bias="none",
        )
        model = get_peft_model(model, cfg)
        return model

    if method.kind == "prefix":
        if get_peft_model is None:
            raise RuntimeError("peft is required for prefix tuning")
        model = AutoModelForSequenceClassification.from_pretrained(model_name, num_labels=num_labels)
        cfg = PrefixTuningConfig(
            task_type=TaskType.SEQ_CLS,
            num_virtual_tokens=int(method.prefix_tokens or 10),
        )
        model = get_peft_model(model, cfg)
        return model

    if method.kind == "adapter":
        backbone = AutoModel.from_pretrained(model_name)
        return ResidualBottleneckClassifier(
            backbone=backbone,
            hidden_size=hidden_size,
            bottleneck_dim=int(method.adapter_dim or 16),
            num_labels=num_labels,
            freeze_backbone=True,
            train_classifier=True,
        )

    if method.kind == "control":
        backbone = AutoModel.from_pretrained(model_name)
        return ResidualBottleneckClassifier(
            backbone=backbone,
            hidden_size=hidden_size,
            bottleneck_dim=int(method.control_dim or 32),
            num_labels=num_labels,
            freeze_backbone=True,
            train_classifier=True,
        )

    raise ValueError(f"Unknown method kind: {method.kind}")


def estimate_lora_budget(hidden_size: int, num_layers: int, target_r: int, target_modules: int = 2) -> int:
    return int(num_layers * target_modules * (hidden_size + hidden_size) * target_r)


def choose_control_dim(hidden_size: int, target_params: int) -> int:
    dim = max(2, int(round(target_params / (2 * hidden_size))))
    return max(2, dim)


def clean_outputs_dir(root: Path):
    for name in ["training_logs", "checkpoints"]:
        ensure_dir(root / name)


def trainer_for(
    model,
    tokenizer,
    train_ds,
    val_ds,
    method_name: str,
    seed: int,
    root: Path,
    max_steps: int,
    batch_size: int,
    learning_rate: float,
    num_epochs: int,
):
    output_dir = root / "checkpoints" / f"{method_name}_seed{seed}"
    args = TrainingArguments(
        output_dir=str(output_dir),
        per_device_train_batch_size=batch_size,
        per_device_eval_batch_size=batch_size,
        learning_rate=learning_rate,
        num_train_epochs=num_epochs,
        max_steps=max_steps,
        evaluation_strategy="epoch",
        save_strategy="epoch",
        save_total_limit=1,
        load_best_model_at_end=True,
        metric_for_best_model="accuracy",
        greater_is_better=True,
        logging_strategy="steps",
        logging_steps=5,
        report_to="none",
        seed=seed,
        data_seed=seed,
        fp16=torch.cuda.is_available(),
        dataloader_num_workers=0,
    )
    return Trainer(
        model=model,
        args=args,
        train_dataset=train_ds,
        eval_dataset=val_ds,
        tokenizer=tokenizer,
        data_collator=DataCollatorWithPadding(tokenizer=tokenizer),
        compute_metrics=compute_metrics,
        callbacks=[EarlyStoppingCallback(early_stopping_patience=2)],
    )


def eval_and_predict(trainer: Trainer, ds: Dataset) -> Tuple[Dict[str, float], np.ndarray]:
    metrics = trainer.evaluate(ds)
    pred = trainer.predict(ds)
    logits = pred.predictions
    if isinstance(logits, tuple):
        logits = logits[0]
    return metrics, logits


def run_one(
    method: MethodConfig,
    seed: int,
    train_split: Dataset,
    val_split: Dataset,
    test_split: Dataset,
    tokenizer,
    text_col: str,
    label_col: str,
    num_labels: int,
    hidden_size: int,
    model_name: str,
    root: Path,
    max_length: int,
    max_steps: int,
    batch_size: int,
    lr: float,
    epochs: int,
    target_lora_r: int,
):
    set_all_seeds(seed)
    token_train = tokenize_dataset(train_split, tokenizer, text_col, label_col, max_length)
    token_val = tokenize_dataset(val_split, tokenizer, text_col, label_col, max_length)
    token_test = tokenize_dataset(test_split, tokenizer, text_col, label_col, max_length)

    model = build_model(method, model_name, num_labels, hidden_size, target_lora_r)

    logs = {
        "method": method.name,
        "kind": method.kind,
        "seed": seed,
        "train_size": len(token_train),
        "val_size": len(token_val),
        "test_size": len(token_test),
        "trainable_params": int(trainable_param_count(model)),
        "total_params": int(total_param_count(model)),
        "model_name": model_name,
    }

    trainer = trainer_for(
        model=model,
        tokenizer=tokenizer,
        train_ds=token_train,
        val_ds=token_val,
        method_name=method.name,
        seed=seed,
        root=root,
        max_steps=max_steps,
        batch_size=batch_size,
        learning_rate=lr,
        num_epochs=epochs,
    )

    start = time.time()
    train_output = trainer.train()
    val_metrics, _ = eval_and_predict(trainer, token_val)
    test_metrics, test_logits = eval_and_predict(trainer, token_test)
    train_metrics = trainer.evaluate(token_train)
    elapsed = time.time() - start

    pred_labels = np.argmax(test_logits, axis=-1)
    probs = torch.softmax(torch.tensor(test_logits), dim=-1).cpu().numpy()
    labels = np.array(token_test["labels"])

    per_example = []
    for idx, ex in enumerate(test_split):
        per_example.append(
            {
                "seed": seed,
                "method": method.name,
                "kind": method.kind,
                "example_idx": int(idx),
                "text": ex[text_col],
                "label": int(ex[label_col]),
                "prediction": int(pred_labels[idx]),
                "correct": bool(int(pred_labels[idx]) == int(ex[label_col])),
                "probabilities": probs[idx].tolist(),
            }
        )

    record = {
        **logs,
        "elapsed_seconds": round(elapsed, 3),
        "train_metrics": {k: float(v) for k, v in train_metrics.items() if isinstance(v, (int, float, np.floating))},
        "val_metrics": {k: float(v) for k, v in val_metrics.items() if isinstance(v, (int, float, np.floating))},
        "test_metrics": {k: float(v) for k, v in test_metrics.items() if isinstance(v, (int, float, np.floating))},
        "train_accuracy": float(train_metrics.get("eval_accuracy", train_metrics.get("accuracy", np.nan))),
        "val_accuracy": float(val_metrics.get("eval_accuracy", val_metrics.get("accuracy", np.nan))),
        "test_accuracy": float(test_metrics.get("eval_accuracy", test_metrics.get("accuracy", np.nan))),
        "train_test_gap": float(train_metrics.get("eval_accuracy", train_metrics.get("accuracy", np.nan)) - test_metrics.get("eval_accuracy", test_metrics.get("accuracy", np.nan))),
        "train_val_gap": float(train_metrics.get("eval_accuracy", train_metrics.get("accuracy", np.nan)) - val_metrics.get("eval_accuracy", val_metrics.get("accuracy", np.nan))),
        "best_checkpoint": getattr(trainer.state, "best_model_checkpoint", None),
    }

    return record, per_example


def main() -> int:
    root = Path(__file__).resolve().parent
    ensure_dir(root / "training_logs")
    ensure_dir(root / "checkpoints")

    results_path = root / "results.json"
    baseline_results_path = root / "baseline_control_results.json"
    comparison_path = root / "baseline_comparison_table.csv"
    preds_path = root / "seed_level_predictions.jsonl"

    started = time.time()
    max_runtime_seconds = 30 * 60

    config = {
        "dataset": "sst2",
        "model_name": "distilbert-base-uncased",
        "n_per_class": 32,
        "seeds": [42, 123, 456],
        "max_length": 128,
        "batch_size": 16,
        "lr": 5e-5,
        "epochs": 8,
        "max_steps": 80,
        "target_lora_r": 4,
        "adapter_dim": 16,
        "prefix_tokens": 16,
    }

    try:
        safe_print(f"[{now()}] Loading data and tokenizer")
        set_all_seeds(config["seeds"][0])

        train_raw, test_raw, text_col, label_col, num_labels = load_rep_dataset()
        few_shot = stratified_few_shot_split(train_raw, label_col, config["n_per_class"], config["seeds"][0])
        hidden_config = AutoConfig.from_pretrained(config["model_name"])
        hidden_size = int(getattr(hidden_config, "dim", getattr(hidden_config, "hidden_size", 768)))
        num_layers = int(getattr(hidden_config, "n_layers", getattr(hidden_config, "num_hidden_layers", 6)))

        tokenizer = AutoTokenizer.from_pretrained(config["model_name"], use_fast=True)
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token or tokenizer.cls_token or tokenizer.sep_token

        split_records = []
        prediction_rows = []
        comparison_rows = []
        errors = []

        target_lora_budget = estimate_lora_budget(hidden_size, num_layers, config["target_lora_r"])
        control_dim = choose_control_dim(hidden_size, target_lora_budget)
        methods = [
            MethodConfig(name="full_finetuning", kind="full_ft"),
            MethodConfig(name="lora_r4", kind="lora", lora_r=config["target_lora_r"]),
            MethodConfig(name="prefix_tuning", kind="prefix", prefix_tokens=config["prefix_tokens"]),
            MethodConfig(name="adapter", kind="adapter", adapter_dim=config["adapter_dim"]),
            MethodConfig(name="low_rank_control", kind="control", control_dim=control_dim),
        ]

        safe_print(f"[{now()}] Using few-shot split: {len(few_shot)} examples ({config['n_per_class']} per class)")
        safe_print(f"[{now()}] Methods: {', '.join(m.name for m in methods)}")

        for seed in config["seeds"]:
            if time.time() - started > max_runtime_seconds:
                raise TimeoutError("Exceeded 30 minute runtime budget")

            safe_print(f"[{now()}] Building seed {seed} split")
            set_all_seeds(seed)
            per_seed_few_shot = stratified_few_shot_split(train_raw, label_col, config["n_per_class"], seed)
            train_split, val_split = split_train_val(per_seed_few_shot, label_col, val_frac=0.2, seed=seed)

            for method in methods:
                if time.time() - started > max_runtime_seconds:
                    raise TimeoutError("Exceeded 30 minute runtime budget")

                safe_print(f"[{now()}] Training {method.name} | seed={seed}")
                try:
                    record, preds = run_one(
                        method=method,
                        seed=seed,
                        train_split=train_split,
                        val_split=val_split,
                        test_split=test_raw,
                        tokenizer=tokenizer,
                        text_col=text_col,
                        label_col=label_col,
                        num_labels=num_labels,
                        hidden_size=hidden_size,
                        model_name=config["model_name"],
                        root=root,
                        max_length=config["max_length"],
                        max_steps=config["max_steps"],
                        batch_size=config["batch_size"],
                        lr=config["lr"],
                        epochs=config["epochs"],
                        target_lora_r=config["target_lora_r"],
                    )
                    split_records.append(record)
                    comparison_rows.append(
                        {
                            "seed": seed,
                            "method": method.name,
                            "kind": method.kind,
                            "train_accuracy": record["train_accuracy"],
                            "val_accuracy": record["val_accuracy"],
                            "test_accuracy": record["test_accuracy"],
                            "train_test_gap": record["train_test_gap"],
                            "train_val_gap": record["train_val_gap"],
                            "trainable_params": record["trainable_params"],
                            "total_params": record["total_params"],
                            "elapsed_seconds": record["elapsed_seconds"],
                        }
                    )
                    for idx, row in enumerate(preds):
                        prediction_rows.append(
                            {
                                "seed": seed,
                                "method": method.name,
                                "kind": method.kind,
                                "example_idx": idx,
                                "text": row["text"],
                                "label": row["label"],
                                "prediction": row["prediction"],
                                "correct": row["correct"],
                                "probabilities": json.dumps(row["probabilities"]),
                            }
                        )
                    log_path = root / "training_logs" / f"{method.name}_seed{seed}.json"
                    log_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
                except Exception as exc:
                    err = {
                        "seed": seed,
                        "method": method.name,
                        "kind": method.kind,
                        "error": f"{type(exc).__name__}: {exc}",
                        "traceback": traceback.format_exc(),
                    }
                    errors.append(err)
                    (root / "training_logs" / f"{method.name}_seed{seed}_error.json").write_text(
                        json.dumps(err, indent=2) + "\n",
                        encoding="utf-8",
                    )
                    safe_print(f"[{now()}] ERROR in {method.name} seed={seed}: {exc}")

        df = pd.DataFrame(comparison_rows)
        if not df.empty:
            summary = (
                df.groupby(["method", "kind"], as_index=False)
                .agg(
                    seeds=("seed", "nunique"),
                    mean_train_accuracy=("train_accuracy", "mean"),
                    std_train_accuracy=("train_accuracy", "std"),
                    mean_val_accuracy=("val_accuracy", "mean"),
                    std_val_accuracy=("val_accuracy", "std"),
                    mean_test_accuracy=("test_accuracy", "mean"),
                    std_test_accuracy=("test_accuracy", "std"),
                    mean_train_test_gap=("train_test_gap", "mean"),
                    std_train_test_gap=("train_test_gap", "std"),
                    mean_train_val_gap=("train_val_gap", "mean"),
                    std_train_val_gap=("train_val_gap", "std"),
                    mean_trainable_params=("trainable_params", "mean"),
                    mean_elapsed_seconds=("elapsed_seconds", "mean"),
                )
                .sort_values("mean_test_accuracy", ascending=False)
            )
            summary.to_csv(comparison_path, index=False)
            df.to_csv(root / "baseline_control_results.csv", index=False)
        else:
            summary = pd.DataFrame()

        preds_df = pd.DataFrame(prediction_rows)
        preds_df.to_json(preds_path, orient="records", lines=True)

        baseline_bundle = {
            "config": config,
            "dataset": {
                "name": "sst2",
                "train_size": int(len(train_raw)),
                "test_size": int(len(test_raw)),
                "few_shot_size": int(len(few_shot)),
                "text_col": text_col,
                "label_col": label_col,
                "num_labels": num_labels,
            },
            "model": {
                "name": config["model_name"],
                "hidden_size": hidden_size,
                "num_layers": num_layers,
                "control_dim": control_dim,
            },
            "per_seed_metrics": split_records,
            "comparison_table_csv": str(comparison_path.resolve()),
            "predictions_jsonl": str(preds_path.resolve()),
            "training_logs_dir": str((root / "training_logs").resolve()),
            "errors": errors,
        }
        baseline_results_path.write_text(json.dumps(baseline_bundle, indent=2) + "\n", encoding="utf-8")

        result_payload = {
            "success": len(split_records) > 0,
            "dataset": "sst2",
            "methods_run": [m.name for m in methods],
            "num_seeds": len(config["seeds"]),
            "few_shot_per_class": config["n_per_class"],
            "few_shot_examples": int(len(few_shot)),
            "comparison_table": comparison_path.name,
            "baseline_control_results": baseline_results_path.name,
            "predictions": preds_path.name,
            "training_logs_dir": "training_logs",
            "rows": int(len(df)),
            "best_method": None if df.empty else str(df.groupby("method")["test_accuracy"].mean().sort_values(ascending=False).index[0]),
            "best_test_accuracy": None if df.empty else float(df["test_accuracy"].max()),
            "elapsed_seconds": round(time.time() - started, 3),
            "errors": errors,
        }
        results_path.write_text(json.dumps(result_payload, indent=2) + "\n", encoding="utf-8")

        safe_print(f"[{now()}] Finished")
        safe_print(json.dumps(result_payload, indent=2))
        return 0

    except Exception as exc:
        err = {
            "success": False,
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(),
            "elapsed_seconds": round(time.time() - started, 3),
        }
        results_path.write_text(json.dumps(err, indent=2) + "\n", encoding="utf-8")
        safe_print(json.dumps(err, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())