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
import importlib.metadata as md
import inspect
import json
import math
import os
import random
import sys
import time
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


_ORIG_PRINT = print
_PRINT_BROKEN = False


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_BROKEN
    if _PRINT_BROKEN:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        _ORIG_PRINT(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_BROKEN = True
        with contextlib.suppress(Exception):
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_BROKEN = True
            with contextlib.suppress(Exception):
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
        else:
            raise


PROJECT_ROOT = Path(__file__).resolve().parent
TASK01_ROOT = PROJECT_ROOT.parent / "task_01"
TASK03_ROOT = PROJECT_ROOT.parent / "task_03"
TASK04_ROOT = PROJECT_ROOT.parent / "task_04"

ARTIFACTS_DIR = PROJECT_ROOT / "artifacts"
RUNS_DIR = ARTIFACTS_DIR / "runs"
TABLES_DIR = ARTIFACTS_DIR / "tables"
MANIFESTS_DIR = ARTIFACTS_DIR / "manifests"
LOGS_DIR = ARTIFACTS_DIR / "logs"
RESULTS_PATH = PROJECT_ROOT / "results.json"
RESEARCH_SEED_PATH = PROJECT_ROOT / "research_seed.json"
RESEARCH_SEEDS_PATH = PROJECT_ROOT / "research_seeds.json"

MAX_TOTAL_TRAIN_SECONDS = 30 * 60
GPU_MEMORY_BUDGET_BYTES = int(9.6 * (1024 ** 3))
GLOBAL_SEED = 20260507
BACKBONES = [
    {"name": "roberta-base", "slug": "roberta_base"},
    {"name": "microsoft/deberta-v3-base", "slug": "deberta_v3_base"},
]
FULL_RANK_GRID = [2, 4, 8, 16, 32, 64]
PREFERRED_EPC = [32, 64, 128]
MAX_PROMOTED_REGIMES = 4
MAX_RUNS_DEFAULT = 12
DEFAULT_MAX_LENGTH = 192
DEFAULT_BATCH_SIZE = 4
DEFAULT_GRAD_ACCUM = 4
MIN_EVAL_EXAMPLES = 16

os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

IMPORT_ERROR: Optional[BaseException] = None
try:
    import numpy as np
    import pandas as pd
    import torch
    from accelerate import Accelerator
    from datasets import Dataset, DatasetDict, load_from_disk
    from peft import LoraConfig, TaskType, get_peft_model
    from sklearn.metrics import accuracy_score, f1_score
    from transformers import (
        AutoModelForSequenceClassification,
        AutoTokenizer,
        DataCollatorWithPadding,
        Trainer,
        TrainingArguments,
    )
except BaseException as exc:
    IMPORT_ERROR = exc


def json_default(value: Any) -> Any:
    if "np" in globals():
        if isinstance(value, (np.integer,)):
            return int(value)
        if isinstance(value, (np.floating,)):
            return float(value)
        if isinstance(value, np.ndarray):
            return value.tolist()
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"Unsupported JSON type: {type(value).__name__}")


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True, default=json_default)


def ensure_dirs() -> None:
    for path in [ARTIFACTS_DIR, RUNS_DIR, TABLES_DIR, MANIFESTS_DIR, LOGS_DIR]:
        path.mkdir(parents=True, exist_ok=True)


def set_seed(seed: int) -> None:
    random.seed(seed)
    if "np" in globals():
        np.random.seed(seed)
    if "torch" in globals():
        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)


def get_version_map() -> Dict[str, Optional[str]]:
    versions: Dict[str, Optional[str]] = {}
    for pkg in ["transformers", "datasets", "accelerate", "peft", "torch", "scikit-learn", "numpy", "pandas"]:
        try:
            versions[pkg] = md.version(pkg)
        except md.PackageNotFoundError:
            versions[pkg] = None
    return versions


def load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def read_task01_registry() -> Dict[str, Any]:
    results = load_json(TASK01_ROOT / "results.json", {})
    budget_summary = results.get("budget_summary", {})
    manifest_rel = budget_summary.get("full_condition_manifest")
    datasets = results.get("datasets", [])
    dataset_map = {row.get("dataset_slug"): row for row in datasets if isinstance(row, dict)}
    full_manifest = []
    if manifest_rel:
        full_manifest = load_json(TASK01_ROOT / manifest_rel, [])
    return {
        "results": results,
        "budget_summary": budget_summary,
        "dataset_map": dataset_map,
        "full_manifest": full_manifest if isinstance(full_manifest, list) else [],
    }


def load_pilot_records() -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    for source_name, root in [("task_03", TASK03_ROOT), ("task_04", TASK04_ROOT)]:
        payload = load_json(root / "results.json", {})
        for row in payload.get("runs", []) if isinstance(payload, dict) else []:
            if not isinstance(row, dict):
                continue
            item = dict(row)
            item["pilot_source"] = source_name
            item["status"] = item.get("status", "unknown")
            records.append(item)
        paired_meta = payload.get("paired_comparison", {}) if isinstance(payload, dict) else {}
        paired_rel = paired_meta.get("path_json") if isinstance(paired_meta, dict) else None
        if paired_rel:
            paired_rows = load_json(root / paired_rel, [])
            if isinstance(paired_rows, list):
                for row in paired_rows:
                    if isinstance(row, dict):
                        item = dict(row)
                        item["pilot_source"] = f"{source_name}_paired"
                        records.append(item)
    return records


def numeric_or_none(value: Any) -> Optional[float]:
    try:
        if value is None:
            return None
        if isinstance(value, str) and not value.strip():
            return None
        out = float(value)
        if math.isnan(out) or math.isinf(out):
            return None
        return out
    except Exception:
        return None


def discover_metric_columns(rows: Sequence[Dict[str, Any]]) -> Dict[str, List[str]]:
    keys = sorted({key for row in rows for key in row.keys()})
    families = {}
    for prefix in ["risk_at_cov_", "coverage_", "threshold_", "delta_"]:
        matches = [key for key in keys if key.startswith(prefix)]
        families[prefix.rstrip("_")] = sorted(matches)
    numeric_cols = []
    for key in keys:
        for row in rows:
            value = numeric_or_none(row.get(key))
            if value is not None:
                numeric_cols.append(key)
                break
    return {"all_columns": keys, "numeric_columns": sorted(set(numeric_cols)), **families}


def choose_primary_metric(rows: Sequence[Dict[str, Any]]) -> Optional[str]:
    preferred = [
        "eval_accuracy",
        "accuracy",
        "eval_macro_f1",
        "macro_f1",
        "eval_f1",
        "f1",
        "eval_loss",
        "loss",
    ]
    available = discover_metric_columns(rows)["all_columns"]
    for key in preferred:
        if key in available:
            return key
    family_map = discover_metric_columns(rows)
    for family in ["risk_at_cov", "coverage", "delta", "threshold"]:
        cols = family_map.get(family, [])
        if cols:
            return cols[0]
    return None


def promote_conditions(
    full_manifest: Sequence[Dict[str, Any]],
    pilot_records: Sequence[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    informative: List[Dict[str, Any]] = []
    fallback_used = False
    grouped_errors: Dict[Tuple[str, int, int], int] = {}
    grouped_scores: Dict[Tuple[str, int, int], List[float]] = {}
    primary_metric = choose_primary_metric(pilot_records)
    for row in pilot_records:
        dataset_slug = row.get("dataset_slug")
        epc = row.get("examples_per_class")
        draw_id = row.get("draw_id")
        if dataset_slug is None or epc is None or draw_id is None:
            continue
        key = (str(dataset_slug), int(epc), int(draw_id))
        status = str(row.get("status", "")).lower()
        score = numeric_or_none(row.get(primary_metric)) if primary_metric else None
        if score is not None:
            grouped_scores.setdefault(key, []).append(score)
        if "error" in status or row.get("error"):
            grouped_errors[key] = grouped_errors.get(key, 0) + 1

    candidates: Dict[Tuple[str, int, int], Dict[str, Any]] = {}
    for row in full_manifest:
        if not isinstance(row, dict):
            continue
        if row.get("model_family") != "distilbert":
            continue
        if not row.get("feasible_slice", False):
            continue
        epc = int(row.get("examples_per_class", -1))
        if epc not in PREFERRED_EPC:
            continue
        draw_id = int(row.get("draw_id", -1))
        dataset_slug = str(row.get("dataset_slug"))
        key = (dataset_slug, epc, draw_id)
        candidates.setdefault(key, row)

    ranked: List[Tuple[Tuple[Any, ...], Dict[str, Any]]] = []
    for key, row in candidates.items():
        score_list = grouped_scores.get(key, [])
        mean_score = float(sum(score_list) / len(score_list)) if score_list else None
        error_count = grouped_errors.get(key, 0)
        sort_key = (
            0 if mean_score is not None else 1,
            -(mean_score if mean_score is not None else -9999.0),
            error_count,
            -int(row.get("examples_per_class", 0)),
            str(row.get("dataset_slug")),
            int(row.get("draw_id", 0)),
        )
        ranked.append((sort_key, row))
    ranked.sort(key=lambda item: item[0])

    selected = [row for _, row in ranked[:MAX_PROMOTED_REGIMES]]
    if not any(grouped_scores.get((str(r["dataset_slug"]), int(r["examples_per_class"]), int(r["draw_id"]))) for r in selected):
        fallback_used = True
        selected = []
        per_dataset: Dict[str, Dict[str, Any]] = {}
        for _, row in ranked:
            slug = str(row.get("dataset_slug"))
            current = per_dataset.get(slug)
            if current is None or int(row.get("examples_per_class", 0)) > int(current.get("examples_per_class", 0)):
                per_dataset[slug] = row
        selected = sorted(
            per_dataset.values(),
            key=lambda row: (-int(row.get("examples_per_class", 0)), str(row.get("dataset_slug")), int(row.get("draw_id", 0))),
        )[:MAX_PROMOTED_REGIMES]

    promotion_rows: List[Dict[str, Any]] = []
    for row in selected:
        key = (str(row.get("dataset_slug")), int(row.get("examples_per_class", 0)), int(row.get("draw_id", 0)))
        promotion_rows.append(
            {
                "dataset": row.get("dataset"),
                "dataset_slug": row.get("dataset_slug"),
                "draw_id": row.get("draw_id"),
                "examples_per_class": row.get("examples_per_class"),
                "slice_definition_path": row.get("slice_definition_path"),
                "slice_num_examples": row.get("slice_num_examples"),
                "pilot_mean_metric": (
                    float(sum(grouped_scores[key]) / len(grouped_scores[key])) if grouped_scores.get(key) else None
                ),
                "pilot_metric_name": primary_metric,
                "pilot_error_count": grouped_errors.get(key, 0),
                "promotion_reason": (
                    "pilot_metric_ranked" if grouped_scores.get(key) else "fallback_high_slice_size_with_feasible_manifest"
                ),
            }
        )

    metadata = {
        "primary_metric": primary_metric,
        "pilot_record_count": len(pilot_records),
        "candidate_count": len(candidates),
        "fallback_used": fallback_used,
        "selection_policy": (
            "rank by discovered pilot metric; fallback to largest feasible slice per dataset when pilot has no usable scores"
        ),
    }
    return promotion_rows, metadata


@dataclass
class DatasetBundle:
    train: Dataset
    validation: Dataset
    test: Dataset
    text_column: str
    label_column: str
    num_labels: int
    label_names: List[str]


def infer_columns(dataset: Dataset) -> Tuple[str, str]:
    cols = list(dataset.column_names)
    label_candidates = [col for col in cols if col.lower() == "label" or col.lower().endswith("_label")]
    text_candidates = [col for col in cols if col.lower() in {"text", "sentence", "content"}]
    if "premise" in cols and "hypothesis" in cols:
        return "pair_text", label_candidates[0] if label_candidates else "label"
    if not text_candidates:
        text_candidates = [col for col in cols if dataset.features[col].dtype == "string"] if hasattr(dataset.features, "__getitem__") else []
    if not text_candidates or not label_candidates:
        raise ValueError(f"Could not infer text/label columns from {cols}")
    return text_candidates[0], label_candidates[0]


def load_dataset_bundle(dataset_slug: str, dataset_row: Dict[str, Any]) -> DatasetBundle:
    rel_dir = dataset_row.get("saved_dataset_dir")
    if not rel_dir:
        raise FileNotFoundError(f"No saved_dataset_dir for dataset {dataset_slug}")
    ds_path = TASK01_ROOT / rel_dir
    ds = load_from_disk(str(ds_path))
    if not isinstance(ds, DatasetDict):
        raise TypeError(f"Expected DatasetDict at {ds_path}")
    train_split = ds["train"]
    validation_split = ds["validation"] if "validation" in ds else ds["test"]
    test_split = ds["test"] if "test" in ds else validation_split
    text_col, label_col = infer_columns(train_split)

    def with_pair_text(split: Dataset) -> Dataset:
        if text_col != "pair_text":
            return split
        def map_pair(batch: Dict[str, List[Any]]) -> Dict[str, List[str]]:
            return {
                "pair_text": [
                    f"Premise: {premise}\nHypothesis: {hypothesis}"
                    for premise, hypothesis in zip(batch["premise"], batch["hypothesis"])
                ]
            }
        return split.map(map_pair, batched=True)

    train_split = with_pair_text(train_split)
    validation_split = with_pair_text(validation_split)
    test_split = with_pair_text(test_split)

    labels = sorted({int(value) for value in train_split[label_col] if value is not None and int(value) >= 0})
    label_names: List[str] = []
    feature = train_split.features.get(label_col) if hasattr(train_split, "features") else None
    if hasattr(feature, "names"):
        label_names = [str(name) for name in feature.names]
    if not label_names:
        label_names = [str(label) for label in labels]
    return DatasetBundle(
        train=train_split,
        validation=validation_split,
        test=test_split,
        text_column=text_col,
        label_column=label_col,
        num_labels=len(label_names),
        label_names=label_names,
    )


def load_slice(path_str: str) -> Dict[str, Any]:
    return load_json(TASK01_ROOT / path_str, {})


def sanitize_indices(indices: Sequence[Any], dataset_len: int) -> Tuple[List[int], List[int]]:
    valid: List[int] = []
    dropped: List[int] = []
    for value in indices:
        try:
            index = int(value)
        except Exception:
            continue
        if 0 <= index < dataset_len:
            valid.append(index)
        else:
            dropped.append(index)
    return sorted(set(valid)), dropped


def split_train_eval(indices: Sequence[int], labels: Sequence[int], seed: int) -> Tuple[List[int], List[int]]:
    label_to_indices: Dict[int, List[int]] = {}
    for idx, label in zip(indices, labels):
        label_to_indices.setdefault(int(label), []).append(int(idx))
    rng = random.Random(seed)
    train_idx: List[int] = []
    eval_idx: List[int] = []
    for label, group in sorted(label_to_indices.items()):
        group = list(group)
        rng.shuffle(group)
        if len(group) <= 2:
            train_idx.extend(group)
            continue
        eval_count = max(1, int(round(len(group) * 0.2)))
        eval_count = min(eval_count, len(group) - 1)
        eval_idx.extend(group[:eval_count])
        train_idx.extend(group[eval_count:])
    if not eval_idx and len(train_idx) > 1:
        eval_idx.append(train_idx.pop())
    return sorted(train_idx), sorted(eval_idx)


def tokenize_bundle(
    tokenizer: Any,
    train_ds: Dataset,
    eval_ds: Dataset,
    test_ds: Dataset,
    text_column: str,
    max_length: int,
) -> Tuple[Dataset, Dataset, Dataset]:
    def tok(batch: Dict[str, List[Any]]) -> Dict[str, Any]:
        return tokenizer(batch[text_column], truncation=True, max_length=max_length)
    train_tok = train_ds.map(tok, batched=True)
    eval_tok = eval_ds.map(tok, batched=True) if len(eval_ds) else eval_ds
    test_tok = test_ds.map(tok, batched=True)
    keep_cols = {"input_ids", "attention_mask", "label"}
    if "token_type_ids" in train_tok.column_names:
        keep_cols.add("token_type_ids")
    remove_train = [c for c in train_tok.column_names if c not in keep_cols]
    remove_eval = [c for c in eval_tok.column_names if c not in keep_cols]
    remove_test = [c for c in test_tok.column_names if c not in keep_cols]
    train_tok = train_tok.remove_columns(remove_train)
    eval_tok = eval_tok.remove_columns(remove_eval) if len(eval_tok) else eval_tok
    test_tok = test_tok.remove_columns(remove_test)
    return train_tok, eval_tok, test_tok


def find_lora_targets(model: Any) -> List[str]:
    candidate_suffixes = [
        "query_proj",
        "key_proj",
        "value_proj",
        "q_proj",
        "k_proj",
        "v_proj",
        "query",
        "key",
        "value",
    ]
    matched: List[str] = []
    for name, module in model.named_modules():
        if not name:
            continue
        if not hasattr(module, "weight"):
            continue
        if module.__class__.__name__ != "Linear":
            continue
        leaf = name.split(".")[-1]
        if leaf in candidate_suffixes or any(name.endswith(f".{suffix}") for suffix in candidate_suffixes):
            matched.append(name)
    unique = sorted(set(matched))
    if unique:
        return unique
    fallback = []
    for name, module in model.named_modules():
        if module.__class__.__name__ == "Linear" and "classifier" not in name and "pooler" not in name:
            fallback.append(name)
    return sorted(set(fallback[:24]))


def has_training_arguments_kwarg(name: str) -> bool:
    signature = inspect.signature(TrainingArguments.__init__)
    return name in signature.parameters


def create_training_arguments(output_dir: Path, run_name: str, max_steps: int, batch_size: int, grad_accum: int) -> Any:
    kwargs: Dict[str, Any] = {
        "output_dir": str(output_dir),
        "per_device_train_batch_size": batch_size,
        "per_device_eval_batch_size": batch_size,
        "gradient_accumulation_steps": grad_accum,
        "max_steps": max_steps,
        "learning_rate": 2e-4,
        "warmup_ratio": 0.1,
        "weight_decay": 0.01,
        "logging_steps": 5,
        "logging_first_step": True,
        "save_strategy": "no",
        "report_to": "none",
        "disable_tqdm": True,
        "seed": GLOBAL_SEED,
        "remove_unused_columns": True,
        "dataloader_num_workers": 0,
        "dataloader_pin_memory": torch.cuda.is_available(),
        "skip_memory_metrics": False,
        "run_name": run_name,
    }
    if has_training_arguments_kwarg("eval_strategy"):
        kwargs["eval_strategy"] = "steps"
        kwargs["eval_steps"] = max(5, min(max_steps, 20))
    if has_training_arguments_kwarg("bf16"):
        kwargs["bf16"] = bool(torch.cuda.is_available() and torch.cuda.is_bf16_supported())
    if has_training_arguments_kwarg("fp16"):
        kwargs["fp16"] = bool(torch.cuda.is_available() and not kwargs.get("bf16", False))
    if has_training_arguments_kwarg("gradient_checkpointing"):
        kwargs["gradient_checkpointing"] = True
    if has_training_arguments_kwarg("save_total_limit"):
        kwargs["save_total_limit"] = 1
    return TrainingArguments(**kwargs)


def build_compute_metrics() -> Any:
    def compute_metrics(eval_pred: Any) -> Dict[str, float]:
        logits, labels = eval_pred
        predictions = np.argmax(logits, axis=-1)
        metrics: Dict[str, float] = {
            "accuracy": float(accuracy_score(labels, predictions)),
            "macro_f1": float(f1_score(labels, predictions, average="macro")),
        }
        confidences = np.max(softmax_np(logits), axis=-1)
        for cutoff in [0.50, 0.70, 0.90]:
            covered = confidences >= cutoff
            metrics[f"coverage_{cutoff:.2f}"] = float(np.mean(covered))
            if np.any(covered):
                metrics[f"risk_at_cov_{cutoff:.2f}"] = float(1.0 - accuracy_score(labels[covered], predictions[covered]))
                metrics[f"threshold_{cutoff:.2f}"] = float(cutoff)
        return metrics
    return compute_metrics


def softmax_np(logits: Any) -> Any:
    logits = np.asarray(logits)
    logits = logits - np.max(logits, axis=-1, keepdims=True)
    exp = np.exp(logits)
    return exp / np.sum(exp, axis=-1, keepdims=True)


def get_gpu_snapshot() -> Dict[str, Any]:
    if not torch.cuda.is_available():
        return {"available": False}
    device = torch.cuda.current_device()
    props = torch.cuda.get_device_properties(device)
    reserved = torch.cuda.memory_reserved(device)
    allocated = torch.cuda.memory_allocated(device)
    max_allocated = torch.cuda.max_memory_allocated(device)
    free_bytes = props.total_memory - reserved
    return {
        "available": True,
        "device_index": device,
        "device_name": props.name,
        "total_bytes": int(props.total_memory),
        "reserved_bytes": int(reserved),
        "allocated_bytes": int(allocated),
        "max_allocated_bytes": int(max_allocated),
        "free_estimate_bytes": int(max(0, free_bytes)),
        "ara_budget_bytes": GPU_MEMORY_BUDGET_BYTES,
    }


def maybe_write_research_seed(results_rows: Sequence[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not results_rows:
        return None
    df = pd.DataFrame(results_rows)
    required = {"backbone", "rank", "eval_accuracy", "dataset_slug", "examples_per_class"}
    if not required.issubset(df.columns):
        return None
    seed_rows = []
    for (_, dataset_slug, epc), subdf in df.groupby(["backbone", "dataset_slug", "examples_per_class"]):
        subdf = subdf.dropna(subset=["eval_accuracy"])
        if len(subdf) < 3:
            continue
        ordered = subdf.sort_values("rank")
        best_row = ordered.loc[ordered["eval_accuracy"].idxmax()]
        worst_row = ordered.loc[ordered["eval_accuracy"].idxmin()]
        if float(best_row["eval_accuracy"]) - float(worst_row["eval_accuracy"]) >= 0.20 and int(best_row["rank"]) < int(worst_row["rank"]):
            seed_rows.append((ordered, best_row, worst_row))
    if not seed_rows:
        return None
    ordered, best_row, worst_row = seed_rows[0]
    seed = {
        "title": "Higher LoRA rank underperforms sharply in a promoted low-resource regime",
        "summary": (
            f"For backbone {best_row['backbone']} on {best_row['dataset_slug']} at "
            f"{int(best_row['examples_per_class'])} examples/class, rank {int(best_row['rank'])} "
            f"beat rank {int(worst_row['rank'])} by at least 0.20 eval accuracy."
        ),
        "seed_type": "negative_result",
        "trigger": "Expanded rank sweep revealed a strong non-monotonic rank-performance curve.",
        "follow_up_questions": [
            "Does the reversal persist across additional draws for the same slice size?",
            "Is the degradation explained by optimization instability, calibration drift, or overfitting?",
            "Does matched-compute scaling or rsLoRA alter the reversal boundary?",
        ],
        "tags": ["lora", "rank-sweep", "few-shot", "non-monotonicity"],
        "confidence": 0.56,
        "evidence_paths": [
            str(TABLES_DIR / "metrics_all_runs.csv"),
            str(TABLES_DIR / "metrics_summary_by_backbone.csv"),
        ],
    }
    write_json(RESEARCH_SEED_PATH, seed)
    return seed


def prepare_run_dataset(bundle: DatasetBundle, promoted: Dict[str, Any]) -> Tuple[Dataset, Dataset, Dataset, Dict[str, Any]]:
    slice_meta = load_slice(str(promoted["slice_definition_path"]))
    slice_indices = slice_meta.get("slice_indices", [])
    valid_indices, dropped_indices = sanitize_indices(slice_indices, len(bundle.train))
    if not valid_indices:
        raise ValueError("No valid slice indices after sanitization")
    slice_train = bundle.train.select(valid_indices)
    train_labels = [int(v) for v in slice_train[bundle.label_column]]
    train_idx_local, eval_idx_local = split_train_eval(list(range(len(slice_train))), train_labels, GLOBAL_SEED + int(promoted["draw_id"]))
    if not train_idx_local:
        raise ValueError("Training subset became empty after local split")
    train_ds = slice_train.select(train_idx_local)
    eval_ds = slice_train.select(eval_idx_local) if eval_idx_local else bundle.validation.select(range(min(len(bundle.validation), MIN_EVAL_EXAMPLES)))
    test_ds = bundle.test
    for ds in [train_ds, eval_ds, test_ds]:
        if bundle.label_column != "label":
            ds = ds.rename_column(bundle.label_column, "label")
    if bundle.label_column != "label":
        train_ds = train_ds.rename_column(bundle.label_column, "label")
        eval_ds = eval_ds.rename_column(bundle.label_column, "label")
        test_ds = test_ds.rename_column(bundle.label_column, "label")
    meta = {
        "requested_indices": len(slice_indices),
        "valid_indices": len(valid_indices),
        "dropped_indices": dropped_indices[:20],
        "train_examples": len(train_ds),
        "eval_examples": len(eval_ds),
        "test_examples": len(test_ds),
    }
    return train_ds, eval_ds, test_ds, meta


def run_single_training(
    promoted: Dict[str, Any],
    backbone: Dict[str, str],
    rank: int,
    dataset_map: Dict[str, Dict[str, Any]],
    per_run_budget_seconds: int,
) -> Dict[str, Any]:
    dataset_slug = str(promoted["dataset_slug"])
    dataset_row = dataset_map.get(dataset_slug)
    if dataset_row is None:
        raise KeyError(f"Dataset {dataset_slug} not present in task_01 registry")
    bundle = load_dataset_bundle(dataset_slug, dataset_row)
    train_ds, eval_ds, test_ds, slice_meta = prepare_run_dataset(bundle, promoted)
    run_id = (
        f"{dataset_slug}_epc{int(promoted['examples_per_class']):03d}_draw{int(promoted['draw_id']):02d}_"
        f"{backbone['slug']}_r{rank:03d}"
    )
    run_dir = RUNS_DIR / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    max_length = DEFAULT_MAX_LENGTH if "deberta" in backbone["slug"] else 256
    batch_size = DEFAULT_BATCH_SIZE
    grad_accum = DEFAULT_GRAD_ACCUM
    steps_per_epoch = max(1, math.ceil(len(train_ds) / max(1, batch_size * grad_accum)))
    max_steps_from_epochs = steps_per_epoch * 8
    time_limited_steps = max(12, min(80, max_steps_from_epochs))
    max_steps = time_limited_steps

    accelerator = Accelerator()
    del accelerator
    tokenizer = AutoTokenizer.from_pretrained(backbone["name"], use_fast=True)
    model = AutoModelForSequenceClassification.from_pretrained(
        backbone["name"],
        num_labels=bundle.num_labels,
    )
    if getattr(model.config, "pad_token_id", None) is None and tokenizer.pad_token_id is not None:
        model.config.pad_token_id = tokenizer.pad_token_id
    target_modules = find_lora_targets(model)
    lora_config = LoraConfig(
        task_type=TaskType.SEQ_CLS,
        r=rank,
        lora_alpha=max(8, rank * 2),
        lora_dropout=0.1,
        bias="none",
        target_modules=target_modules,
    )
    model = get_peft_model(model, lora_config)
    if hasattr(model, "print_trainable_parameters"):
        model.print_trainable_parameters()

    train_tok, eval_tok, test_tok = tokenize_bundle(tokenizer, train_ds, eval_ds, test_ds, bundle.text_column, max_length)
    collator = DataCollatorWithPadding(tokenizer=tokenizer, pad_to_multiple_of=8 if torch.cuda.is_available() else None)
    args = create_training_arguments(run_dir, run_id, max_steps=max_steps, batch_size=batch_size, grad_accum=grad_accum)
    compute_metrics = build_compute_metrics()

    trainer = Trainer(
        model=model,
        args=args,
        train_dataset=train_tok,
        eval_dataset=eval_tok,
        tokenizer=tokenizer,
        data_collator=collator,
        compute_metrics=compute_metrics,
    )

    pre_gpu = get_gpu_snapshot()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()

    start = time.time()
    train_result = trainer.train()
    elapsed = time.time() - start
    if elapsed > per_run_budget_seconds:
        safe_print(f"[warn] run {run_id} exceeded soft budget: {elapsed:.1f}s > {per_run_budget_seconds}s")

    eval_metrics = trainer.evaluate(eval_dataset=eval_tok) if len(eval_tok) else {}
    test_metrics = trainer.evaluate(eval_dataset=test_tok, metric_key_prefix="test")
    train_metrics = dict(getattr(train_result, "metrics", {}) or {})
    final_gpu = get_gpu_snapshot()

    checkpoint_dir = run_dir / "adapter_checkpoint"
    trainer.model.save_pretrained(checkpoint_dir)
    tokenizer.save_pretrained(checkpoint_dir)

    all_metrics = {}
    all_metrics.update({f"train_{k}" if not k.startswith("train_") else k: v for k, v in train_metrics.items()})
    all_metrics.update(eval_metrics)
    all_metrics.update(test_metrics)
    metrics_path = run_dir / "metrics.json"
    write_json(metrics_path, all_metrics)

    trainable_params = 0
    total_params = 0
    for param in trainer.model.parameters():
        count = int(param.numel())
        total_params += count
        if param.requires_grad:
            trainable_params += count

    result = {
        "run_id": run_id,
        "status": "ok",
        "dataset_slug": dataset_slug,
        "dataset": promoted.get("dataset"),
        "examples_per_class": int(promoted["examples_per_class"]),
        "draw_id": int(promoted["draw_id"]),
        "backbone": backbone["name"],
        "backbone_slug": backbone["slug"],
        "rank": int(rank),
        "max_length": max_length,
        "per_device_train_batch_size": batch_size,
        "gradient_accumulation_steps": grad_accum,
        "max_steps": max_steps,
        "actual_runtime_seconds": elapsed,
        "soft_time_budget_seconds": per_run_budget_seconds,
        "checkpoint_dir": str(checkpoint_dir.relative_to(PROJECT_ROOT)),
        "metrics_path": str(metrics_path.relative_to(PROJECT_ROOT)),
        "target_modules": target_modules,
        "slice_meta": slice_meta,
        "gpu_before": pre_gpu,
        "gpu_after": final_gpu,
        "trainable_params": trainable_params,
        "total_params": total_params,
        "memory_budget_bytes": GPU_MEMORY_BUDGET_BYTES,
    }
    result.update({k: v for k, v in all_metrics.items() if isinstance(v, (int, float))})
    return result


def save_tables(rows: Sequence[Dict[str, Any]]) -> Dict[str, str]:
    if not rows:
        return {}
    df = pd.DataFrame(rows)
    all_csv = TABLES_DIR / "metrics_all_runs.csv"
    all_json = TABLES_DIR / "metrics_all_runs.json"
    df.to_csv(all_csv, index=False)
    df.to_json(all_json, orient="records", indent=2)

    metric_cols = []
    for col in discover_metric_columns(rows)["numeric_columns"]:
        if col.startswith(("eval_", "test_", "train_")) or col in {"actual_runtime_seconds", "trainable_params", "total_params"}:
            metric_cols.append(col)
    group_cols = ["dataset_slug", "examples_per_class", "backbone", "rank"]
    summary = df[group_cols + metric_cols].groupby(group_cols, dropna=False).mean(numeric_only=True).reset_index()
    summary_csv = TABLES_DIR / "metrics_summary_by_backbone.csv"
    summary_json = TABLES_DIR / "metrics_summary_by_backbone.json"
    summary.to_csv(summary_csv, index=False)
    summary.to_json(summary_json, orient="records", indent=2)
    return {
        "metrics_all_runs_csv": str(all_csv.relative_to(PROJECT_ROOT)),
        "metrics_all_runs_json": str(all_json.relative_to(PROJECT_ROOT)),
        "metrics_summary_csv": str(summary_csv.relative_to(PROJECT_ROOT)),
        "metrics_summary_json": str(summary_json.relative_to(PROJECT_ROOT)),
    }


def main() -> int:
    ensure_dirs()
    start_time = time.time()
    result_payload: Dict[str, Any] = {
        "task": "Expanded Backbone and Rank Sweep",
        "task_type": "training",
        "project_root": str(PROJECT_ROOT),
        "python_executable": sys.executable,
        "python_version": sys.version,
        "package_versions": get_version_map(),
        "api_signatures": {},
        "status": "error",
        "runs": [],
        "errors": [],
    }
    if IMPORT_ERROR is not None:
        result_payload["errors"].append({"stage": "imports", "error": repr(IMPORT_ERROR)})
        write_json(RESULTS_PATH, result_payload)
        safe_print("Import failure:", repr(IMPORT_ERROR))
        return 1

    result_payload["api_signatures"] = {
        "TrainingArguments.__init__": str(inspect.signature(TrainingArguments.__init__)),
        "LoraConfig.__init__": str(inspect.signature(LoraConfig.__init__)),
    }
    set_seed(GLOBAL_SEED)
    registry = read_task01_registry()
    pilot_records = load_pilot_records()
    promoted, promotion_meta = promote_conditions(registry["full_manifest"], pilot_records)
    manifest_path = MANIFESTS_DIR / "promoted_conditions.json"
    write_json(
        manifest_path,
        {
            "promotion_metadata": promotion_meta,
            "promoted_conditions": promoted,
            "backbones": [item["name"] for item in BACKBONES],
            "rank_grid": FULL_RANK_GRID,
        },
    )
    result_payload["subset_manifest"] = str(manifest_path.relative_to(PROJECT_ROOT))
    result_payload["promotion_metadata"] = promotion_meta
    result_payload["promoted_conditions"] = promoted
    result_payload["discovered_metric_columns"] = discover_metric_columns(pilot_records)

    if not promoted:
        result_payload["status"] = "no_conditions"
        result_payload["errors"].append({"stage": "promotion", "error": "No promotable conditions found"})
        write_json(RESULTS_PATH, result_payload)
        return 0

    planned_runs = []
    for promoted_row in promoted:
        for backbone in BACKBONES:
            for rank in FULL_RANK_GRID:
                planned_runs.append((promoted_row, backbone, rank))
    if len(planned_runs) > MAX_RUNS_DEFAULT:
        planned_runs = planned_runs[:MAX_RUNS_DEFAULT]
        result_payload["run_cap_applied"] = MAX_RUNS_DEFAULT
    soft_budget = max(90, int(MAX_TOTAL_TRAIN_SECONDS / max(1, len(planned_runs))))
    safe_print(f"Promoted {len(promoted)} regimes; planning {len(planned_runs)} runs with ~{soft_budget}s soft budget per run.")

    for idx, (promoted_row, backbone, rank) in enumerate(planned_runs, start=1):
        if time.time() - start_time >= MAX_TOTAL_TRAIN_SECONDS:
            result_payload["errors"].append(
                {"stage": "budget", "error": "Global time budget exhausted before all runs completed"}
            )
            break
        safe_print(
            f"[{idx}/{len(planned_runs)}] {promoted_row['dataset_slug']} "
            f"epc={promoted_row['examples_per_class']} draw={promoted_row['draw_id']} "
            f"backbone={backbone['slug']} rank={rank}"
        )
        try:
            run_result = run_single_training(
                promoted=promoted_row,
                backbone=backbone,
                rank=rank,
                dataset_map=registry["dataset_map"],
                per_run_budget_seconds=soft_budget,
            )
            result_payload["runs"].append(run_result)
        except Exception as exc:
            err = {
                "dataset_slug": promoted_row.get("dataset_slug"),
                "examples_per_class": promoted_row.get("examples_per_class"),
                "draw_id": promoted_row.get("draw_id"),
                "backbone": backbone["name"],
                "rank": rank,
                "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc(),
            }
            result_payload["runs"].append({**{k: v for k, v in err.items() if k != "traceback"}, "status": "error"})
            result_payload["errors"].append(err)
            safe_print(f"[error] {err['error']}")

    table_paths = save_tables([row for row in result_payload["runs"] if row.get("status") == "ok"])
    result_payload["table_paths"] = table_paths
    result_payload["completed_runs"] = sum(1 for row in result_payload["runs"] if row.get("status") == "ok")
    result_payload["failed_runs"] = sum(1 for row in result_payload["runs"] if row.get("status") != "ok")
    result_payload["actual_runtime_seconds"] = time.time() - start_time
    result_payload["status"] = "ok" if result_payload["completed_runs"] else "partial_ok"
    result_payload["gpu_environment"] = get_gpu_snapshot()
    result_payload["research_seed"] = maybe_write_research_seed([row for row in result_payload["runs"] if row.get("status") == "ok"])
    write_json(RESULTS_PATH, result_payload)
    safe_print(
        f"Finished with {result_payload['completed_runs']} successful runs and "
        f"{result_payload['failed_runs']} failures. Results: {RESULTS_PATH.name}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())