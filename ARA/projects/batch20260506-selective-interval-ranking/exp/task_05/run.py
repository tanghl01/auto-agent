from __future__ import annotations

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
from pathlib import Path
from statistics import NormalDist
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
import torch
from accelerate import Accelerator
from datasets import Dataset, DatasetDict, load_dataset
from peft import LoraConfig, TaskType, get_peft_model
from sklearn.metrics import accuracy_score
from torch.optim import AdamW
from torch.utils.data import DataLoader
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    DataCollatorWithPadding,
    get_linear_schedule_with_warmup,
)


PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global PRINT_ENABLED
    if not PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def clamp01(x: float) -> float:
    if x < 0.0:
        return 0.0
    if x > 1.0:
        return 1.0
    return float(x)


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
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, default=json_default) + "\n", encoding="utf-8")


def write_parquet_with_fallback(df: pd.DataFrame, path: Path) -> Dict[str, Any]:
    try:
        df.to_parquet(path, index=False)
        return {"path": path.name, "format": "parquet", "ok": True}
    except Exception as exc:
        fallback_csv = path.with_suffix(".csv")
        df.to_csv(fallback_csv, index=False)
        return {
            "path": path.name,
            "format": "csv_fallback",
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
            "fallback_csv": fallback_csv.name,
        }


def log_beta(a: float, b: float) -> float:
    return math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)


def _betacf(a: float, b: float, x: float) -> float:
    max_iter = 200
    eps = 3.0e-14
    fpmin = 1.0e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def regularized_incomplete_beta(x: float, a: float, b: float) -> float:
    if a <= 0.0 or b <= 0.0:
        raise ValueError(f"Beta parameters must be positive, got a={a}, b={b}")
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    ln_bt = a * math.log(x) + b * math.log1p(-x) - log_beta(a, b)
    bt = math.exp(ln_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def beta_ppf(q: float, a: float, b: float, tol: float = 1e-12, max_iter: int = 200) -> float:
    if not (0.0 <= q <= 1.0):
        raise ValueError(f"q must be in [0, 1], got {q}")
    if a <= 0.0 or b <= 0.0:
        raise ValueError(f"Beta parameters must be positive, got a={a}, b={b}")
    if q == 0.0:
        return 0.0
    if q == 1.0:
        return 1.0
    lo = 0.0
    hi = 1.0
    x = a / (a + b)
    for _ in range(max_iter):
        cdf = regularized_incomplete_beta(x, a, b)
        if abs(cdf - q) <= tol:
            return clamp01(x)
        if cdf < q:
            lo = x
        else:
            hi = x
        x = 0.5 * (lo + hi)
        if hi - lo <= tol:
            return clamp01(x)
    return clamp01(x)


def empirical_quantile(values: Sequence[float], q: float) -> float:
    if not values:
        raise ValueError("Cannot compute quantile of an empty sequence")
    if q <= 0.0:
        return float(min(values))
    if q >= 1.0:
        return float(max(values))
    sorted_values = sorted(float(v) for v in values)
    idx = math.ceil(q * len(sorted_values)) - 1
    idx = max(0, min(idx, len(sorted_values) - 1))
    return float(sorted_values[idx])


def standard_normal_quantile(q: float) -> float:
    return NormalDist().inv_cdf(q)


def wilson_upper(k: int, n: int, confidence: float) -> float:
    alpha = 1.0 - confidence
    z = standard_normal_quantile(1.0 - alpha)
    phat = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = phat + z2 / (2.0 * n)
    rad = z * math.sqrt((phat * (1.0 - phat) / n) + (z2 / (4.0 * n * n)))
    return clamp01((center + rad) / denom)


def jeffreys_upper(k: int, n: int, confidence: float) -> float:
    alpha = 1.0 - confidence
    return clamp01(beta_ppf(1.0 - alpha, k + 0.5, n - k + 0.5))


def clopper_pearson_upper(k: int, n: int, confidence: float) -> float:
    if k >= n:
        return 1.0
    alpha = 1.0 - confidence
    return clamp01(beta_ppf(1.0 - alpha, k + 1.0, n - k))


@dataclass
class BootstrapResult:
    upper: float
    status: str
    diagnostics: Dict[str, Any]


def bootstrap_upper_bounds(
    k: int,
    n: int,
    confidence: float,
    rng: random.Random,
    n_boot: int = 1000,
    include_smoothed: bool = True,
) -> Dict[str, BootstrapResult]:
    alpha = 1.0 - confidence
    p_hat = k / n
    samples = [sum(1 for _ in range(n) if rng.random() < p_hat) / n for _ in range(n_boot)]
    unique_count = len(set(samples))
    degenerate = unique_count == 1
    diagnostics = {
        "B": int(n_boot),
        "unique_values": int(unique_count),
        "degenerate": bool(degenerate),
        "sample_min": float(min(samples)),
        "sample_max": float(max(samples)),
    }

    out: Dict[str, BootstrapResult] = {}
    out["bootstrap_percentile"] = BootstrapResult(
        upper=clamp01(empirical_quantile(samples, confidence)),
        status="degenerate_resamples" if degenerate else "ok",
        diagnostics=dict(diagnostics),
    )

    basic_q = empirical_quantile(samples, alpha)
    out["bootstrap_basic"] = BootstrapResult(
        upper=clamp01(2.0 * p_hat - basic_q),
        status="degenerate_resamples" if degenerate else "ok",
        diagnostics=dict(diagnostics),
    )

    prop_less_raw = sum(1 for x in samples if x < p_hat) / n_boot
    prop_less = min(max(prop_less_raw, 1e-12), 1.0 - 1e-12)
    z0 = standard_normal_quantile(prop_less)
    if p_hat <= 0.0 or p_hat >= 1.0:
        accel = 0.0
        accel_status = "boundary_jackknife_flat"
    else:
        jackknife_props = []
        for i in range(n):
            successes_minus_i = k - 1 if i < k else k
            jackknife_props.append(successes_minus_i / max(n - 1, 1))
        jack_mean = sum(jackknife_props) / len(jackknife_props)
        diffs = [jack_mean - x for x in jackknife_props]
        sum_sq = sum(d * d for d in diffs)
        denom = 6.0 * (sum_sq ** 1.5)
        if denom <= 1e-18:
            accel = 0.0
            accel_status = "jackknife_flat"
        else:
            accel = sum(d ** 3 for d in diffs) / denom
            accel_status = "ok"
    z_alpha = standard_normal_quantile(confidence)
    denom_term = 1.0 - accel * (z0 + z_alpha)
    if abs(denom_term) <= 1e-12:
        adjusted = confidence
        bca_status = "unstable_bca"
    else:
        adjusted = NormalDist().cdf(z0 + (z0 + z_alpha) / denom_term)
        adjusted = min(max(adjusted, 1e-12), 1.0 - 1e-12)
        bca_status = "ok" if not degenerate and accel_status == "ok" else accel_status
    out["bootstrap_bca"] = BootstrapResult(
        upper=clamp01(empirical_quantile(samples, adjusted)),
        status=bca_status,
        diagnostics={
            **diagnostics,
            "z0": float(z0),
            "acceleration": float(accel),
            "adjusted_quantile": float(adjusted),
            "prop_less": float(prop_less_raw),
        },
    )

    if include_smoothed:
        smoothed_ps = [rng.betavariate(k + 0.5, n - k + 0.5) for _ in range(n_boot)]
        out["bootstrap_smoothed"] = BootstrapResult(
            upper=clamp01(empirical_quantile(smoothed_ps, confidence)),
            status="ok",
            diagnostics={
                "B": int(n_boot),
                "sample_min": float(min(smoothed_ps)),
                "sample_max": float(max(smoothed_ps)),
                "note": "beta_smoothed_parametric_bootstrap",
            },
        )
    return out


def compute_interval_bounds(k: int, n: int, confidence: float, rng: random.Random, n_boot: int) -> Dict[str, Dict[str, Any]]:
    methods: Dict[str, Dict[str, Any]] = {
        "wilson": {"upper_bound": wilson_upper(k, n, confidence), "status": "ok", "diagnostics": {}},
        "jeffreys": {"upper_bound": jeffreys_upper(k, n, confidence), "status": "ok", "diagnostics": {}},
        "clopper_pearson": {"upper_bound": clopper_pearson_upper(k, n, confidence), "status": "ok", "diagnostics": {}},
    }
    boot_methods = bootstrap_upper_bounds(k, n, confidence, rng=rng, n_boot=n_boot, include_smoothed=True)
    for name, result in boot_methods.items():
        methods[name] = {
            "upper_bound": float(result.upper),
            "status": str(result.status),
            "diagnostics": dict(result.diagnostics),
        }
    return methods


def choose_threshold(scores: Sequence[float], n_accept_target: int) -> float:
    if not scores:
        raise ValueError("scores is empty")
    n_accept_target = int(max(1, min(n_accept_target, len(scores))))
    ordered = sorted(float(x) for x in scores)
    kth_index = len(scores) - n_accept_target
    return float(ordered[kth_index])


def evaluate_threshold(scores: Sequence[float], incorrect: Sequence[int], threshold: float) -> Dict[str, Any]:
    accepted_indices = [i for i, score in enumerate(scores) if float(score) >= threshold]
    accepted_count = int(len(accepted_indices))
    if accepted_count <= 0:
        return {"accepted_count": 0, "error_count": 0, "empirical_risk": None, "score_min": None, "score_max": None}
    accepted_errors = [int(incorrect[i]) for i in accepted_indices]
    return {
        "accepted_count": accepted_count,
        "error_count": int(sum(accepted_errors)),
        "empirical_risk": float(sum(accepted_errors) / accepted_count),
        "score_min": float(min(float(scores[i]) for i in accepted_indices)),
        "score_max": float(max(float(scores[i]) for i in accepted_indices)),
    }


def set_global_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def read_manifest(task_dir: Path) -> Dict[str, Any]:
    manifest_path = task_dir / "experiment_manifest.json"
    if not manifest_path.exists():
        return {"path": manifest_path.name, "exists": False}
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        return {
            "path": manifest_path.name,
            "exists": True,
            "top_level_type": type(data).__name__,
            "keys": sorted(list(data.keys())) if isinstance(data, dict) else [],
        }
    except Exception as exc:
        return {"path": manifest_path.name, "exists": True, "read_error": f"{type(exc).__name__}: {exc}"}


def get_runtime_info() -> Dict[str, Any]:
    try:
        import importlib.metadata as md
    except Exception:
        md = None
    versions: Dict[str, Optional[str]] = {}
    for name in ["transformers", "datasets", "accelerate", "peft", "torch", "numpy", "pandas", "scikit-learn"]:
        try:
            versions[name] = md.version(name) if md is not None else None
        except Exception:
            versions[name] = None
    return {
        "python": sys.version.split()[0],
        "torch_cuda_available": bool(torch.cuda.is_available()),
        "device_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu",
        "package_versions": versions,
        "model_from_pretrained_signature": str(inspect.signature(AutoModelForSequenceClassification.from_pretrained)),
        "tokenizer_from_pretrained_signature": str(inspect.signature(AutoTokenizer.from_pretrained)),
        "lora_config_signature": str(inspect.signature(LoraConfig.__init__)),
    }


def build_dataset_splits(seed: int) -> Tuple[Dataset, Dataset, Dataset, Dict[str, Any]]:
    safe_print("[data] loading GLUE SST-2")
    raw = load_dataset("glue", "sst2")
    train_full = raw["train"]
    valid_full = raw["validation"]
    train_n = min(8000, len(train_full))
    eval_n = min(2000, len(valid_full))
    train_split = train_full.shuffle(seed=seed).select(range(train_n))
    eval_subset = valid_full.shuffle(seed=seed).select(range(eval_n))
    calib_n = eval_n // 2
    test_n = eval_n - calib_n
    calib_split = eval_subset.select(range(calib_n))
    test_split = eval_subset.select(range(calib_n, calib_n + test_n))
    meta = {
        "dataset_name": "glue",
        "dataset_config": "sst2",
        "train_examples": int(len(train_split)),
        "calibration_examples": int(len(calib_split)),
        "test_examples": int(len(test_split)),
        "source_validation_examples": int(len(valid_full)),
    }
    return train_split, calib_split, test_split, meta


def tokenize_splits(
    tokenizer: Any,
    train_split: Dataset,
    calib_split: Dataset,
    test_split: Dataset,
    max_length: int,
) -> Tuple[Dataset, Dataset, Dataset]:
    def preprocess(batch: Dict[str, List[Any]]) -> Dict[str, Any]:
        return tokenizer(batch["sentence"], truncation=True, max_length=max_length)

    mapped_train = train_split.map(preprocess, batched=True, desc="Tokenizing train")
    mapped_calib = calib_split.map(preprocess, batched=True, desc="Tokenizing calibration")
    mapped_test = test_split.map(preprocess, batched=True, desc="Tokenizing test")

    columns = ["input_ids", "attention_mask", "label"]
    for dataset in [mapped_train, mapped_calib, mapped_test]:
        existing = [col for col in columns if col in dataset.column_names]
        dataset.set_format(type="torch", columns=existing)
    return mapped_train, mapped_calib, mapped_test


def infer_lora_targets(model: torch.nn.Module) -> List[str]:
    preferred = ["q_lin", "k_lin", "v_lin", "out_lin", "query", "key", "value", "dense"]
    seen = set()
    for name, module in model.named_modules():
        if isinstance(module, torch.nn.Linear):
            leaf = name.split(".")[-1]
            if leaf in preferred:
                seen.add(leaf)
    ordered = [name for name in preferred if name in seen]
    if ordered:
        return ordered
    fallback = []
    for name, module in model.named_modules():
        if isinstance(module, torch.nn.Linear):
            leaf = name.split(".")[-1]
            if leaf not in fallback:
                fallback.append(leaf)
        if len(fallback) >= 4:
            break
    return fallback or ["classifier"]


def build_model_and_tokenizer(model_name: str, num_labels: int) -> Tuple[Any, Any, Dict[str, Any]]:
    tokenizer = AutoTokenizer.from_pretrained(model_name, use_fast=True)
    model = AutoModelForSequenceClassification.from_pretrained(model_name, num_labels=num_labels)
    if tokenizer.pad_token is None:
        if tokenizer.eos_token is not None:
            tokenizer.pad_token = tokenizer.eos_token
        elif tokenizer.sep_token is not None:
            tokenizer.pad_token = tokenizer.sep_token
    lora_targets = infer_lora_targets(model)
    lora_kwargs: Dict[str, Any] = {
        "r": 8,
        "lora_alpha": 16,
        "lora_dropout": 0.05,
        "bias": "none",
        "task_type": TaskType.SEQ_CLS,
        "target_modules": lora_targets,
    }
    lora_sig = inspect.signature(LoraConfig.__init__)
    if "modules_to_save" in lora_sig.parameters:
        lora_kwargs["modules_to_save"] = ["pre_classifier", "classifier"]
    lora_config = LoraConfig(**lora_kwargs)
    model = get_peft_model(model, lora_config)
    trainable = 0
    total = 0
    for param in model.parameters():
        total += param.numel()
        if param.requires_grad:
            trainable += param.numel()
    info = {
        "model_name": model_name,
        "num_labels": int(num_labels),
        "lora_target_modules": lora_targets,
        "trainable_params": int(trainable),
        "total_params": int(total),
        "trainable_fraction": float(trainable / max(total, 1)),
    }
    return model, tokenizer, info


def select_mixed_precision() -> str:
    if not torch.cuda.is_available():
        return "no"
    if torch.cuda.is_bf16_supported():
        return "bf16"
    return "fp16"


def create_accelerator() -> Accelerator:
    mixed_precision = select_mixed_precision()
    return Accelerator(mixed_precision=mixed_precision)


def make_dataloaders(
    train_ds: Dataset,
    calib_ds: Dataset,
    test_ds: Dataset,
    tokenizer: Any,
    train_batch_size: int,
    eval_batch_size: int,
) -> Tuple[DataLoader, DataLoader, DataLoader]:
    collator = DataCollatorWithPadding(tokenizer=tokenizer, pad_to_multiple_of=8 if torch.cuda.is_available() else None)
    train_loader = DataLoader(train_ds, batch_size=train_batch_size, shuffle=True, collate_fn=collator)
    calib_loader = DataLoader(calib_ds, batch_size=eval_batch_size, shuffle=False, collate_fn=collator)
    test_loader = DataLoader(test_ds, batch_size=eval_batch_size, shuffle=False, collate_fn=collator)
    return train_loader, calib_loader, test_loader


def move_batch_to_device(batch: Dict[str, Any], device: torch.device) -> Dict[str, Any]:
    moved: Dict[str, Any] = {}
    for key, value in batch.items():
        if isinstance(value, torch.Tensor):
            moved["labels" if key == "label" else key] = value.to(device)
        else:
            moved["labels" if key == "label" else key] = value
    return moved


def evaluate_loss_and_accuracy(model: torch.nn.Module, loader: DataLoader, accelerator: Accelerator) -> Dict[str, float]:
    model.eval()
    losses: List[float] = []
    preds_all: List[int] = []
    labels_all: List[int] = []
    with torch.no_grad():
        for batch in loader:
            batch = move_batch_to_device(batch, accelerator.device)
            outputs = model(**batch)
            loss = outputs.loss
            logits = outputs.logits
            losses.append(float(loss.detach().item()))
            preds = torch.argmax(logits, dim=-1)
            preds_all.extend(int(x) for x in preds.detach().cpu().numpy().tolist())
            labels_all.extend(int(x) for x in batch["labels"].detach().cpu().numpy().tolist())
    accuracy = accuracy_score(labels_all, preds_all) if labels_all else 0.0
    avg_loss = float(sum(losses) / max(len(losses), 1))
    return {"loss": avg_loss, "accuracy": float(accuracy)}


def train_model(
    model: torch.nn.Module,
    train_loader: DataLoader,
    calib_loader: DataLoader,
    accelerator: Accelerator,
    seed: int,
    max_minutes: float,
) -> Dict[str, Any]:
    learning_rate = 2e-4
    weight_decay = 0.01
    num_epochs = 2
    gradient_accumulation_steps = 2
    warmup_ratio = 0.1

    optimizer = AdamW((p for p in model.parameters() if p.requires_grad), lr=learning_rate, weight_decay=weight_decay)
    total_update_steps = max(1, math.ceil((len(train_loader) * num_epochs) / gradient_accumulation_steps))
    max_steps = min(total_update_steps, 300)
    warmup_steps = int(max(1, round(max_steps * warmup_ratio)))
    scheduler = get_linear_schedule_with_warmup(optimizer, num_warmup_steps=warmup_steps, num_training_steps=max_steps)

    model.to(accelerator.device)

    start_time = time.time()
    completed_steps = 0
    train_loss_values: List[float] = []
    epoch_summaries: List[Dict[str, Any]] = []

    for epoch in range(num_epochs):
        model.train()
        running_loss = 0.0
        running_batches = 0
        for step, batch in enumerate(train_loader, start=1):
            batch = move_batch_to_device(batch, accelerator.device)
            if completed_steps >= max_steps:
                break
            elapsed_minutes = (time.time() - start_time) / 60.0
            if elapsed_minutes >= max_minutes:
                safe_print(f"[train] time budget reached at step={completed_steps}")
                break
            outputs = model(**batch)
            loss = outputs.loss / gradient_accumulation_steps
            accelerator.backward(loss)
            running_loss += float(loss.detach().item()) * gradient_accumulation_steps
            running_batches += 1
            if step % gradient_accumulation_steps == 0 or step == len(train_loader):
                optimizer.step()
                scheduler.step()
                optimizer.zero_grad(set_to_none=True)
                completed_steps += 1
                train_loss_values.append(float(running_loss / max(running_batches, 1)))
                if completed_steps == 1 or completed_steps % 20 == 0:
                    safe_print(f"[train] epoch={epoch + 1} step={completed_steps}/{max_steps} loss={train_loss_values[-1]:.4f}")
                if completed_steps >= max_steps:
                    break
        eval_metrics = evaluate_loss_and_accuracy(model, calib_loader, accelerator)
        epoch_summaries.append(
            {
                "epoch": int(epoch + 1),
                "completed_steps": int(completed_steps),
                "train_loss_running": float(train_loss_values[-1]) if train_loss_values else None,
                "eval_loss": float(eval_metrics["loss"]),
                "eval_accuracy": float(eval_metrics["accuracy"]),
            }
        )
        if completed_steps >= max_steps or ((time.time() - start_time) / 60.0) >= max_minutes:
            break

    train_metrics = {
        "seed": int(seed),
        "learning_rate": float(learning_rate),
        "weight_decay": float(weight_decay),
        "num_epochs_configured": int(num_epochs),
        "gradient_accumulation_steps": int(gradient_accumulation_steps),
        "warmup_steps": int(warmup_steps),
        "max_steps_configured": int(max_steps),
        "completed_steps": int(completed_steps),
        "elapsed_minutes": float((time.time() - start_time) / 60.0),
        "train_loss_final": float(train_loss_values[-1]) if train_loss_values else None,
        "epoch_summaries": epoch_summaries,
    }
    return train_metrics


def predict_table(
    model: torch.nn.Module,
    loader: DataLoader,
    accelerator: Accelerator,
    split_name: str,
) -> pd.DataFrame:
    model.eval()
    rows: List[Dict[str, Any]] = []
    with torch.no_grad():
        example_offset = 0
        for batch in loader:
            batch = move_batch_to_device(batch, accelerator.device)
            labels_tensor = batch["labels"] if "labels" in batch else batch["label"]
            outputs = model(**batch)
            logits = outputs.logits
            probs = torch.softmax(logits, dim=-1)
            entropy = -(probs * torch.log(torch.clamp(probs, min=1e-12))).sum(dim=-1)
            top2 = torch.topk(probs, k=min(2, probs.shape[-1]), dim=-1).values
            if probs.shape[-1] == 1:
                margin = probs[:, 0]
            else:
                margin = top2[:, 0] - top2[:, 1]
            max_prob, pred = torch.max(probs, dim=-1)

            logits_np = logits.detach().cpu().numpy()
            probs_np = probs.detach().cpu().numpy()
            entropy_np = entropy.detach().cpu().numpy()
            margin_np = margin.detach().cpu().numpy()
            max_prob_np = max_prob.detach().cpu().numpy()
            pred_np = pred.detach().cpu().numpy()
            labels_np = labels_tensor.detach().cpu().numpy()
            batch_size = len(labels_np)
            for i in range(batch_size):
                row = {
                    "split": split_name,
                    "example_id": int(example_offset + i),
                    "label": int(labels_np[i]),
                    "pred": int(pred_np[i]),
                    "correct": bool(int(pred_np[i]) == int(labels_np[i])),
                    "incorrect": int(int(pred_np[i]) != int(labels_np[i])),
                    "max_prob": float(max_prob_np[i]),
                    "margin": float(margin_np[i]),
                    "neg_entropy": float(-entropy_np[i]),
                }
                for j in range(logits_np.shape[1]):
                    row[f"logit_{j}"] = float(logits_np[i, j])
                    row[f"prob_{j}"] = float(probs_np[i, j])
                rows.append(row)
            example_offset += batch_size
    return pd.DataFrame(rows)


def selective_results_for_score(
    score_name: str,
    calib_df: pd.DataFrame,
    test_df: pd.DataFrame,
    confidence: float,
    coverages: Sequence[float],
    rng: random.Random,
    n_boot: int,
) -> List[Dict[str, Any]]:
    calib_scores = calib_df[score_name].astype(float).tolist()
    calib_incorrect = calib_df["incorrect"].astype(int).tolist()
    test_scores = test_df[score_name].astype(float).tolist()
    test_incorrect = test_df["incorrect"].astype(int).tolist()

    rows: List[Dict[str, Any]] = []
    for coverage in coverages:
        n_accept_target = int(max(1, round(float(coverage) * len(calib_scores))))
        threshold = choose_threshold(calib_scores, n_accept_target)
        calib_eval = evaluate_threshold(calib_scores, calib_incorrect, threshold)
        test_eval = evaluate_threshold(test_scores, test_incorrect, threshold)
        accepted_n = int(calib_eval["accepted_count"])
        k = int(calib_eval["error_count"])
        tie_excess = int(accepted_n - n_accept_target)
        methods = compute_interval_bounds(k=k, n=accepted_n, confidence=confidence, rng=rng, n_boot=n_boot)
        for method_name, payload in methods.items():
            test_risk = test_eval["empirical_risk"]
            upper_bound = float(payload["upper_bound"])
            rows.append(
                {
                    "score_name": score_name,
                    "method": method_name,
                    "confidence": float(confidence),
                    "target_coverage": float(coverage),
                    "n_accept_target": int(n_accept_target),
                    "threshold": float(threshold),
                    "calib_accepted_count": int(calib_eval["accepted_count"]),
                    "calib_error_count": int(calib_eval["error_count"]),
                    "calib_empirical_risk": None if calib_eval["empirical_risk"] is None else float(calib_eval["empirical_risk"]),
                    "calib_tie_excess": int(tie_excess),
                    "test_accepted_count": int(test_eval["accepted_count"]),
                    "test_error_count": int(test_eval["error_count"]),
                    "test_true_risk": None if test_risk is None else float(test_risk),
                    "upper_bound": upper_bound,
                    "bound_slack": None if test_risk is None else float(upper_bound - test_risk),
                    "violation": None if test_risk is None else bool(test_risk > upper_bound + 1e-12),
                    "status": str(payload["status"]),
                    "bootstrap_problem": bool(method_name.startswith("bootstrap_") and str(payload["status"]) != "ok"),
                    "diagnostics_json": json.dumps(payload["diagnostics"], sort_keys=True),
                }
            )
    return rows


def detect_research_seeds(selective_df: pd.DataFrame, output_paths: Dict[str, str]) -> List[Dict[str, Any]]:
    seeds: List[Dict[str, Any]] = []
    required_cols = {"score_name", "method", "target_coverage", "violation", "bootstrap_problem"}
    if not required_cols.issubset(set(selective_df.columns)):
        return seeds

    grouped = (
        selective_df.dropna(subset=["violation"])
        .groupby(["score_name", "method"], dropna=False)["violation"]
        .mean()
        .reset_index()
    )
    if grouped.empty:
        return seeds

    pivot = grouped.pivot(index="score_name", columns="method", values="violation")
    if "bootstrap_percentile" in pivot.columns and "jeffreys" in pivot.columns:
        diff = (pivot["bootstrap_percentile"] - pivot["jeffreys"]).dropna()
        if not diff.empty and float(diff.max()) >= 0.10:
            score_name = str(diff.idxmax())
            seeds.append(
                {
                    "title": "Bootstrap percentile undercovers relative to Jeffreys on transformer confidence thresholds",
                    "summary": "For at least one confidence score, percentile bootstrap intervals violated more often than Jeffreys on held-out selective prediction risk after real-model fine-tuning.",
                    "seed_type": "negative_result",
                    "trigger": {
                        "score_name": score_name,
                        "violation_rate_gap": float(diff.max()),
                    },
                    "follow_up_questions": [
                        "Does the gap persist across datasets other than SST-2?",
                        "Is the issue concentrated at the highest coverage thresholds where accepted sets are largest but near-boundary?",
                        "Do temperature-scaled scores reduce the bootstrap gap?",
                    ],
                    "tags": ["selective_prediction", "transformers", "bootstrap", "real_model", "calibration"],
                    "confidence": 0.65,
                    "evidence_paths": [output_paths["selective_results"], output_paths["calibration_scores"], output_paths["test_scores"]],
                }
            )

    problem_fraction = float(selective_df["bootstrap_problem"].mean()) if "bootstrap_problem" in selective_df.columns else 0.0
    if problem_fraction >= 0.15:
        seeds.append(
            {
                "title": "Bootstrap diagnostics become unstable in real-model selective calibration",
                "summary": "A noticeable fraction of bootstrap interval estimates produced unstable diagnostics when applied to accepted-set error counts from transformer confidence thresholds.",
                "seed_type": "broken_assumption",
                "trigger": {"bootstrap_problem_fraction": problem_fraction},
                "follow_up_questions": [
                    "Which score families cause the most instability?",
                    "Does larger calibration size remove the instability without changing the model?",
                    "Should beta-binomial methods replace empirical bootstrap for accepted-set risk bounds?",
                ],
                "tags": ["bootstrap", "diagnostics", "selective_prediction", "transformers"],
                "confidence": 0.6,
                "evidence_paths": [output_paths["selective_results"]],
            }
        )
    return seeds


def summarize_selective_results(selective_df: pd.DataFrame) -> Dict[str, Any]:
    columns = list(selective_df.columns)
    coverage_cols = sorted(col for col in columns if col.startswith("coverage_") or col.startswith("target_coverage"))
    metric_cols = sorted(
        col
        for col in columns
        if col.endswith("_risk") or col.endswith("_bound") or col.endswith("_rate") or col.endswith("_count")
    )
    summary: Dict[str, Any] = {
        "n_rows": int(len(selective_df)),
        "methods": sorted(selective_df["method"].astype(str).unique().tolist()) if "method" in selective_df.columns else [],
        "score_names": sorted(selective_df["score_name"].astype(str).unique().tolist()) if "score_name" in selective_df.columns else [],
        "coverage_like_columns": coverage_cols,
        "metric_like_columns": metric_cols,
    }
    if {"method", "violation"}.issubset(selective_df.columns):
        viol = (
            selective_df.dropna(subset=["violation"])
            .groupby("method", dropna=False)["violation"]
            .mean()
            .sort_index()
        )
        summary["method_violation_rates"] = {str(k): float(v) for k, v in viol.items()}
    if {"score_name", "method", "upper_bound"}.issubset(selective_df.columns):
        mean_bounds = selective_df.groupby(["score_name", "method"], dropna=False)["upper_bound"].mean().reset_index()
        summary["mean_upper_bounds"] = [
            {"score_name": str(row["score_name"]), "method": str(row["method"]), "upper_bound": float(row["upper_bound"])}
            for _, row in mean_bounds.iterrows()
        ]
    return summary


def save_model_artifacts(model: Any, tokenizer: Any, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(out_dir)
    tokenizer.save_pretrained(out_dir)


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    project_root = task_dir
    started_at = time.time()
    manifest_info = read_manifest(task_dir)
    runtime_info = get_runtime_info()
    seed = 20260507
    set_global_seed(seed)
    py_rng = random.Random(seed)

    results_path = task_dir / "results.json"
    training_metrics_path = task_dir / "hf_training_metrics.json"
    selective_results_path = task_dir / "hf_selective_results.parquet"
    calib_scores_path = task_dir / "hf_calibration_scores.parquet"
    test_scores_path = task_dir / "hf_test_scores.parquet"
    adapter_dir = task_dir / "hf_adapter_checkpoint"

    try:
        safe_print(
            f"[env] torch.cuda.is_available={torch.cuda.is_available()} device="
            f"{torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'cpu'}"
        )

        train_split, calib_split, test_split, dataset_meta = build_dataset_splits(seed=seed)
        model_name = "distilbert-base-uncased"
        model, tokenizer, model_info = build_model_and_tokenizer(model_name=model_name, num_labels=2)

        max_length = 128
        train_ds, calib_ds, test_ds = tokenize_splits(
            tokenizer=tokenizer,
            train_split=train_split,
            calib_split=calib_split,
            test_split=test_split,
            max_length=max_length,
        )

        train_batch_size = 16 if torch.cuda.is_available() else 8
        eval_batch_size = 32 if torch.cuda.is_available() else 8
        train_loader, calib_loader, test_loader = make_dataloaders(
            train_ds=train_ds,
            calib_ds=calib_ds,
            test_ds=test_ds,
            tokenizer=tokenizer,
            train_batch_size=train_batch_size,
            eval_batch_size=eval_batch_size,
        )

        accelerator = create_accelerator()
        safe_print(f"[train] mixed_precision={accelerator.mixed_precision} train_batch_size={train_batch_size}")
        train_metrics = train_model(
            model=model,
            train_loader=train_loader,
            calib_loader=calib_loader,
            accelerator=accelerator,
            seed=seed,
            max_minutes=28.0,
        )

        calib_eval_metrics = evaluate_loss_and_accuracy(model, calib_loader, accelerator)
        test_eval_metrics = evaluate_loss_and_accuracy(model, test_loader, accelerator)
        train_metrics["eval_loss"] = float(calib_eval_metrics["loss"])
        train_metrics["eval_accuracy"] = float(calib_eval_metrics["accuracy"])
        train_metrics["test_loss"] = float(test_eval_metrics["loss"])
        train_metrics["test_accuracy"] = float(test_eval_metrics["accuracy"])
        if accelerator.is_main_process:
            write_json(training_metrics_path, train_metrics)

        safe_print("[predict] collecting calibration/test logits and confidence scores")
        calib_df = predict_table(model=model, loader=calib_loader, accelerator=accelerator, split_name="calibration")
        test_df = predict_table(model=model, loader=test_loader, accelerator=accelerator, split_name="test")
        accelerator.wait_for_everyone()

        if not accelerator.is_main_process:
            return 0

        if calib_df.empty or test_df.empty:
            raise RuntimeError("Prediction tables are empty on the main process")

        calib_save_status = write_parquet_with_fallback(calib_df, calib_scores_path)
        test_save_status = write_parquet_with_fallback(test_df, test_scores_path)

        confidence = 0.90
        coverages = [0.50, 0.60, 0.70, 0.80, 0.90, 0.95]
        selective_rows: List[Dict[str, Any]] = []
        for score_name in ["max_prob", "margin", "neg_entropy"]:
            selective_rows.extend(
                selective_results_for_score(
                    score_name=score_name,
                    calib_df=calib_df,
                    test_df=test_df,
                    confidence=confidence,
                    coverages=coverages,
                    rng=py_rng,
                    n_boot=400,
                )
            )
        selective_df = pd.DataFrame(selective_rows)
        selective_save_status = write_parquet_with_fallback(selective_df, selective_results_path)

        save_model_artifacts(model, tokenizer, adapter_dir)

        output_paths = {
            "training_metrics": training_metrics_path.name,
            "selective_results": selective_results_path.name,
            "calibration_scores": calib_scores_path.name,
            "test_scores": test_scores_path.name,
            "adapter_dir": adapter_dir.name,
        }
        seeds = detect_research_seeds(selective_df, output_paths)
        if seeds:
            seed_path = task_dir / ("research_seed.json" if len(seeds) == 1 else "research_seeds.json")
            write_json(seed_path, seeds[0] if len(seeds) == 1 else seeds)
            output_paths["research_seed_file"] = seed_path.name

        selective_summary = summarize_selective_results(selective_df)
        results = {
            "status": "ok",
            "started_at_unix": float(started_at),
            "finished_at_utc": datetime.now(timezone.utc).isoformat(),
            "project_root": str(project_root),
            "manifest": manifest_info,
            "runtime": runtime_info,
            "dataset": dataset_meta,
            "model": model_info,
            "training": train_metrics,
            "selective_summary": selective_summary,
            "artifacts": {
                **output_paths,
                "calibration_scores_write": calib_save_status,
                "test_scores_write": test_save_status,
                "selective_results_write": selective_save_status,
            },
        }
        if seeds:
            results["research_seeds"] = seeds
        write_json(results_path, results)
        safe_print("[done] benchmark completed successfully")
        return 0
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
            "project_root": str(project_root),
            "started_at_unix": float(started_at),
            "manifest": manifest_info,
            "runtime": runtime_info,
        }
        write_json(results_path, error_payload)
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())