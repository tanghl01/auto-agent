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
import importlib
import importlib.metadata as importlib_metadata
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


_PRINT_ENABLED = True
_ORIG_PRINT = print


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        _ORIG_PRINT(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
        with contextlib.suppress(Exception):
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
            with contextlib.suppress(Exception):
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
        else:
            raise


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=False), encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def normalize_for_json(value: Any) -> Any:
    try:
        import numpy as np  # type: ignore
    except Exception:
        np = None
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if np is not None and isinstance(value, (np.integer, np.floating, np.bool_)):
        return value.item()
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): normalize_for_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [normalize_for_json(v) for v in value]
    return str(value)


def set_seed(seed: int) -> None:
    random.seed(seed)
    try:
        import numpy as np  # type: ignore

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


def import_required_modules() -> Dict[str, Any]:
    module_names = [
        "numpy",
        "pandas",
        "torch",
        "datasets",
        "transformers",
        "accelerate",
        "peft",
        "sklearn.metrics",
    ]
    modules: Dict[str, Any] = {}
    for name in module_names:
        try:
            modules[name] = importlib.import_module(name)
        except Exception as exc:
            raise RuntimeError(f"Required package import failed for {name}: {exc}") from exc
    return modules


def discover_versions() -> Dict[str, str]:
    versions: Dict[str, str] = {}
    for pkg in ["numpy", "pandas", "torch", "datasets", "transformers", "accelerate", "peft", "scikit-learn"]:
        try:
            versions[pkg] = importlib_metadata.version(pkg)
        except Exception:
            versions[pkg] = "unknown"
    return versions


def build_record_id(split_name: str, index: int, example: Dict[str, Any]) -> str:
    existing = example.get("record_id")
    if existing is not None:
        return str(existing)
    return f"{split_name}-{index:07d}"


def flatten_metrics(prefix: str, metrics: Dict[str, Any]) -> Dict[str, Any]:
    flat: Dict[str, Any] = {}
    for key, value in (metrics or {}).items():
        flat[f"{prefix}_{key}"] = value
    return flat


def discover_prefixed_columns(columns: Iterable[str], prefixes: Sequence[str]) -> List[str]:
    matches: List[str] = []
    for prefix in prefixes:
        matches.extend(sorted(col for col in columns if col.startswith(prefix)))
    return sorted(dict.fromkeys(matches))


@dataclass
class RunPlan:
    dataset: str
    dataset_slug: str
    draw_id: int
    examples_per_class: int
    rank: int
    slice_definition_path: str
    slice_num_examples: int
    batch_size: int
    gradient_accumulation_steps: int
    effective_batch_size: int
    budget_table_max_steps: int
    resolved_matched_max_steps: int
    matched_compute_units: Optional[float]
    vanilla_metrics_path: Path
    vanilla_train_log_path: Path
    vanilla_artifact_dir: Path
    learning_rate: float
    warmup_steps: int
    weight_decay: float
    target_modules: List[str]


def load_task03_success_plans(task03_root: Path, task01_root: Path) -> List[RunPlan]:
    metrics_paths = sorted(task03_root.glob("artifacts/runs/*/*/*/lora_r*/metrics.json"))
    if not metrics_paths:
        raise FileNotFoundError("No successful task_03 metrics.json files found.")
    manifest_rows = read_json(task01_root / "artifacts" / "budgets" / "pilot_condition_manifest.json")
    manifest_map = {
        (row["dataset_slug"], int(row["examples_per_class"]), int(row["draw_id"]), int(row["rank"])): row
        for row in manifest_rows
    }
    plans: List[RunPlan] = []
    for metrics_path in metrics_paths:
        metrics = read_json(metrics_path)
        key = (
            metrics["dataset_slug"],
            int(metrics["examples_per_class"]),
            int(metrics["draw_id"]),
            int(metrics["rank"]),
        )
        manifest = manifest_map.get(key)
        if manifest is None:
            raise KeyError(f"Missing matching pilot manifest row for {key}")
        if not metrics.get("completed_schedule", False):
            continue
        train_log_path = metrics_path.parent / "train_log.json"
        if not train_log_path.exists():
            raise FileNotFoundError(f"Missing train log for {metrics_path}")
        target_modules = metrics.get("target_modules") or ["query", "value"]
        if not isinstance(target_modules, list) or not target_modules:
            target_modules = ["query", "value"]
        plans.append(
            RunPlan(
                dataset=metrics["dataset"],
                dataset_slug=metrics["dataset_slug"],
                draw_id=int(metrics["draw_id"]),
                examples_per_class=int(metrics["examples_per_class"]),
                rank=int(metrics["rank"]),
                slice_definition_path=str(manifest["slice_definition_path"]),
                slice_num_examples=int(metrics.get("slice_train_examples", manifest["slice_num_examples"])),
                batch_size=int(metrics.get("per_device_train_batch_size", manifest["batch_size"])),
                gradient_accumulation_steps=int(
                    metrics.get("gradient_accumulation_steps", manifest["gradient_accumulation_steps"])
                ),
                effective_batch_size=int(metrics.get("effective_batch_size", manifest["effective_batch_size"])),
                budget_table_max_steps=int(metrics.get("budget_table_max_steps", manifest["max_steps"])),
                resolved_matched_max_steps=int(metrics["resolved_matched_max_steps"]),
                matched_compute_units=metrics.get("matched_compute_units"),
                vanilla_metrics_path=metrics_path,
                vanilla_train_log_path=train_log_path,
                vanilla_artifact_dir=metrics_path.parent,
                learning_rate=float(metrics.get("learning_rate", 2e-4)),
                warmup_steps=int(metrics.get("warmup_steps", 0)),
                weight_decay=float(metrics.get("weight_decay", 0.0)),
                target_modules=[str(x) for x in target_modules],
            )
        )
    return plans


def sample_validation_indices(
    total_train_size: int,
    train_indices: Sequence[int],
    vanilla_train_log: Dict[str, Any],
    seed: int,
) -> List[int]:
    excluded = set(int(x) for x in train_indices)
    remaining = [idx for idx in range(total_train_size) if idx not in excluded]
    requested = vanilla_train_log.get("validation_record_ids_count")
    if not isinstance(requested, int) or requested <= 0:
        requested = max(1, int(total_train_size * 0.1))
    requested = min(requested, len(remaining))
    rng = random.Random(seed)
    if requested >= len(remaining):
        return remaining
    return sorted(rng.sample(remaining, requested))


def collate_features(tokenizer: Any):
    from transformers import DataCollatorWithPadding

    return DataCollatorWithPadding(tokenizer=tokenizer)


def resolve_label_column(example: Dict[str, Any]) -> str:
    for candidate in ("label", "labels"):
        if candidate in example:
            return candidate
    raise KeyError("Could not find label column in dataset example.")


def tokenize_dataset(dataset: Any, tokenizer: Any, text_key: str):
    def tok_fn(batch: Dict[str, List[Any]]) -> Dict[str, Any]:
        return tokenizer(batch[text_key], truncation=True, max_length=256)

    return dataset.map(tok_fn, batched=True)


def make_lora_config(peft_module: Any, plan: RunPlan, task_type: Any) -> Any:
    lora_signature = inspect.signature(peft_module.LoraConfig.__init__)
    if "use_rslora" not in lora_signature.parameters:
        raise RuntimeError("Installed PEFT does not support rsLoRA via LoraConfig(use_rslora=...).")
    kwargs = {
        "r": plan.rank,
        "lora_alpha": max(8, plan.rank * 2),
        "lora_dropout": 0.05,
        "bias": "none",
        "task_type": task_type,
        "target_modules": plan.target_modules,
        "use_rslora": True,
    }
    if "inference_mode" in lora_signature.parameters:
        kwargs["inference_mode"] = False
    return peft_module.LoraConfig(**kwargs)


def count_trainable_parameters(model: Any) -> Tuple[int, int]:
    trainable = 0
    total = 0
    for param in model.parameters():
        numel = int(param.numel())
        total += numel
        if param.requires_grad:
            trainable += numel
    return trainable, total


def count_target_modules(model: Any, target_modules: Sequence[str]) -> int:
    suffixes = tuple(str(x) for x in target_modules)
    count = 0
    for name, module in model.named_modules():
        if name.endswith(suffixes):
            count += 1
    return count


def evaluate_predictions(
    model: Any,
    accelerator: Any,
    dataloader: Any,
    split_name: str,
    label_column: str,
    source_indices: Sequence[int],
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    import numpy as np  # type: ignore
    import torch
    from sklearn.metrics import accuracy_score, f1_score

    model.eval()
    rows: List[Dict[str, Any]] = []
    preds_all: List[int] = []
    labels_all: List[int] = []
    cursor = 0
    for batch in dataloader:
        labels = batch[label_column]
        with torch.no_grad():
            outputs = model(**batch)
        logits = outputs.logits
        preds = torch.argmax(logits, dim=-1)
        gathered_preds = accelerator.gather_for_metrics(preds)
        gathered_labels = accelerator.gather_for_metrics(labels)
        preds_list = gathered_preds.detach().cpu().tolist()
        labels_list = gathered_labels.detach().cpu().tolist()
        for local_i, (pred, label) in enumerate(zip(preds_list, labels_list)):
            idx = source_indices[cursor + local_i] if cursor + local_i < len(source_indices) else cursor + local_i
            rows.append(
                {
                    "record_id": f"{split_name}-{idx:07d}",
                    "label": int(label),
                    "prediction": int(pred),
                    "split": split_name,
                }
            )
        preds_all.extend(int(x) for x in preds_list)
        labels_all.extend(int(x) for x in labels_list)
        cursor += len(preds_list)
    metrics = {
        "accuracy": float(accuracy_score(labels_all, preds_all)) if labels_all else None,
        "macro_f1": float(f1_score(labels_all, preds_all, average="macro")) if labels_all else None,
        "num_examples": int(len(labels_all)),
    }
    return rows, metrics


def save_jsonl(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(normalize_for_json(row), ensure_ascii=True) + "\n")


def build_comparison_outputs(task03_root: Path, task04_root: Path, results: Dict[str, Any]) -> None:
    import pandas as pd  # type: ignore

    vanilla_paths = sorted(task03_root.glob("artifacts/runs/*/*/*/lora_r*/metrics.json"))
    rslora_paths = sorted(task04_root.glob("artifacts/runs/*/*/*/rslora_r*/metrics.json"))
    vanilla_rows: List[Dict[str, Any]] = []
    rslora_rows: List[Dict[str, Any]] = []

    for path in vanilla_paths:
        metrics = read_json(path)
        row = {
            "dataset_slug": metrics.get("dataset_slug"),
            "examples_per_class": metrics.get("examples_per_class"),
            "draw_id": metrics.get("draw_id"),
            "rank": metrics.get("rank"),
            "method": "vanilla_lora",
            "metrics_path": str(path.relative_to(task03_root)),
        }
        row.update(flatten_metrics("validation", metrics.get("validation_metrics", {})))
        row.update(flatten_metrics("test", metrics.get("test_metrics", {})))
        for key in [
            "actual_update_steps",
            "resolved_matched_max_steps",
            "budget_table_max_steps",
            "effective_batch_size",
            "gradient_accumulation_steps",
            "per_device_train_batch_size",
            "wall_clock_seconds",
            "trainable_parameters",
            "trainable_fraction",
        ]:
            if key in metrics:
                row[key] = metrics[key]
        vanilla_rows.append(row)

    for path in rslora_paths:
        metrics = read_json(path)
        row = {
            "dataset_slug": metrics.get("dataset_slug"),
            "examples_per_class": metrics.get("examples_per_class"),
            "draw_id": metrics.get("draw_id"),
            "rank": metrics.get("rank"),
            "method": "rslora",
            "metrics_path": str(path.relative_to(task04_root)),
        }
        row.update(flatten_metrics("validation", metrics.get("validation_metrics", {})))
        row.update(flatten_metrics("test", metrics.get("test_metrics", {})))
        for key in [
            "actual_update_steps",
            "resolved_matched_max_steps",
            "budget_table_max_steps",
            "effective_batch_size",
            "gradient_accumulation_steps",
            "per_device_train_batch_size",
            "wall_clock_seconds",
            "trainable_parameters",
            "trainable_fraction",
        ]:
            if key in metrics:
                row[key] = metrics[key]
        rslora_rows.append(row)

    vanilla_df = pd.DataFrame(vanilla_rows)
    rslora_df = pd.DataFrame(rslora_rows)
    key_cols = ["dataset_slug", "examples_per_class", "draw_id", "rank"]
    if vanilla_df.empty or rslora_df.empty:
        comparison_df = pd.DataFrame(columns=key_cols)
    else:
        comparison_df = vanilla_df.merge(
            rslora_df,
            on=key_cols,
            how="outer",
            suffixes=("_vanilla", "_rslora"),
        )
        numeric_metric_stems = [
            col[: -len("_vanilla")]
            for col in comparison_df.columns
            if col.endswith("_vanilla") and f"{col[: -len('_vanilla')]}_rslora" in comparison_df.columns
        ]
        for stem in sorted(numeric_metric_stems):
            left = comparison_df[f"{stem}_vanilla"]
            right = comparison_df[f"{stem}_rslora"]
            if pd.api.types.is_numeric_dtype(left) and pd.api.types.is_numeric_dtype(right):
                comparison_df[f"{stem}_delta_rslora_minus_vanilla"] = right - left

    comparison_json_path = task04_root / "paired_comparison.json"
    comparison_csv_path = task04_root / "paired_comparison.csv"
    comparison_rows = comparison_df.to_dict(orient="records")
    write_json(comparison_json_path, normalize_for_json(comparison_rows))
    comparison_df.to_csv(comparison_csv_path, index=False)

    interesting_metric_cols = discover_prefixed_columns(
        comparison_df.columns,
        prefixes=[
            "validation_",
            "test_",
            "coverage_",
            "threshold_",
            "delta_",
            "risk_at_cov_",
        ],
    )
    results["paired_comparison"] = {
        "path_json": str(comparison_json_path.relative_to(task04_root)),
        "path_csv": str(comparison_csv_path.relative_to(task04_root)),
        "rows": int(len(comparison_df)),
        "columns": list(comparison_df.columns),
        "discovered_metric_columns": interesting_metric_cols,
    }

    seed_candidates: List[Dict[str, Any]] = []
    if not comparison_df.empty:
        for split in ["validation", "test"]:
            acc_delta_col = f"{split}_accuracy_delta_rslora_minus_vanilla"
            if acc_delta_col in comparison_df.columns:
                valid = comparison_df[acc_delta_col].dropna()
                if len(valid) >= 2:
                    all_negative = bool((valid < 0).all())
                    mean_delta = float(valid.mean())
                    if all_negative and mean_delta <= -0.02:
                        evidence_paths = []
                        for _, row in comparison_df.iterrows():
                            rslora_metrics_path = row.get("metrics_path_rslora")
                            vanilla_metrics_path = row.get("metrics_path_vanilla")
                            if isinstance(rslora_metrics_path, str):
                                evidence_paths.append(rslora_metrics_path)
                            if isinstance(vanilla_metrics_path, str):
                                evidence_paths.append(vanilla_metrics_path)
                        seed_candidates.append(
                            {
                                "title": f"rsLoRA underperforms vanilla LoRA on {split} across matched pilot conditions",
                                "summary": f"All paired {split} accuracy deltas favored vanilla LoRA, with mean delta {mean_delta:.4f}.",
                                "seed_type": "negative_result",
                                "trigger": acc_delta_col,
                                "follow_up_questions": [
                                    "Does rsLoRA need retuned alpha or optimizer settings at very small data budgets?",
                                    "Is the effect specific to RoBERTa classification heads or sequence length regime?",
                                    "Does the pattern hold on non-SST-2 pilot slices once slice indexing is repaired?",
                                ],
                                "tags": ["rslora", "lora", "matched-compute", split, "few-shot"],
                                "confidence": "medium",
                                "evidence_paths": sorted(dict.fromkeys(evidence_paths)),
                            }
                        )
    if seed_candidates:
        if len(seed_candidates) == 1:
            write_json(task04_root / "research_seed.json", normalize_for_json(seed_candidates[0]))
            results["research_seed"] = seed_candidates[0]
        else:
            write_json(task04_root / "research_seeds.json", normalize_for_json(seed_candidates))
            results["research_seeds"] = seed_candidates


def main() -> int:
    root = Path(__file__).resolve().parent
    task01_root = root.parent / "task_01"
    task03_root = root.parent / "task_03"
    artifacts_root = root / "artifacts"
    artifacts_root.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

    results: Dict[str, Any] = {
        "task": "rsLoRA-Corrected Matched-Compute Pilot",
        "task_type": "ablation",
        "project_root": str(root),
        "python_executable": sys.executable,
        "versions": discover_versions(),
        "runs": [],
        "errors": [],
        "status": "running",
    }
    write_json(root / "results.json", normalize_for_json(results))

    try:
        modules = import_required_modules()
        np = modules["numpy"]
        pd = modules["pandas"]
        torch = modules["torch"]
        datasets_mod = modules["datasets"]
        transformers = modules["transformers"]
        accelerate = modules["accelerate"]
        peft = modules["peft"]
        sklearn_metrics = modules["sklearn.metrics"]
        _ = np, sklearn_metrics
    except Exception as exc:
        results["status"] = "error"
        results["fatal_error"] = f"{type(exc).__name__}: {exc}"
        results["traceback"] = traceback.format_exc()
        write_json(root / "results.json", normalize_for_json(results))
        safe_print(results["fatal_error"])
        return 1

    try:
        plans = load_task03_success_plans(task03_root, task01_root)
        results["plan_summary"] = {
            "successful_task03_conditions": len(plans),
            "datasets": sorted({plan.dataset_slug for plan in plans}),
            "ranks": sorted({plan.rank for plan in plans}),
            "examples_per_class": sorted({plan.examples_per_class for plan in plans}),
            "draw_ids": sorted({plan.draw_id for plan in plans}),
        }
        safe_print("planned_runs", len(plans))

        dataset_specs = {
            "sst_2": {"text_key": "sentence", "num_labels": 2},
            "ag_news": {"text_key": "text", "num_labels": 4},
            "cb": {"text_key": "premise", "num_labels": 3},
            "emotion": {"text_key": "text", "num_labels": 6},
        }

        tokenizer = transformers.AutoTokenizer.from_pretrained("roberta-base")
        accelerator = accelerate.Accelerator(mixed_precision="fp16" if torch.cuda.is_available() else "no")
        task_type = getattr(peft.TaskType, "SEQ_CLS")
        lora_signature = inspect.signature(peft.LoraConfig.__init__)
        results["rslora_config"] = {
            "use_rslora_supported": "use_rslora" in lora_signature.parameters,
            "peft_lora_signature": str(lora_signature),
        }
        if "use_rslora" not in lora_signature.parameters:
            raise RuntimeError("This environment's PEFT build does not expose use_rslora in LoraConfig.")

        train_log_schema: Optional[Dict[str, Any]] = None
        metrics_schema: Optional[Dict[str, Any]] = None

        for plan in plans:
            run_seed = int(plan.draw_id + plan.rank)
            run_name = f"rslora_r{plan.rank:03d}"
            run_dir = (
                artifacts_root
                / "runs"
                / plan.dataset_slug
                / f"epc_{plan.examples_per_class:03d}"
                / f"draw_{plan.draw_id:02d}"
                / run_name
            )
            adapter_dir = run_dir / "adapter_checkpoint"
            metrics_path = run_dir / "metrics.json"
            train_log_path = run_dir / "train_log.json"
            validation_pred_path = run_dir / "validation_predictions.jsonl"
            test_pred_path = run_dir / "test_predictions.jsonl"

            vanilla_metrics = read_json(plan.vanilla_metrics_path)
            vanilla_train_log = read_json(plan.vanilla_train_log_path)

            if metrics_path.exists() and train_log_path.exists() and adapter_dir.exists():
                safe_print("reuse_existing", run_dir.relative_to(root))
                existing_metrics = read_json(metrics_path)
                if metrics_schema is None:
                    metrics_schema = {"keys": sorted(existing_metrics.keys())}
                if train_log_schema is None:
                    existing_log = read_json(train_log_path)
                    train_log_schema = {"keys": sorted(existing_log.keys())}
                results["runs"].append(
                    {
                        "dataset_slug": plan.dataset_slug,
                        "examples_per_class": plan.examples_per_class,
                        "draw_id": plan.draw_id,
                        "rank": plan.rank,
                        "run_dir": str(run_dir.relative_to(root)),
                        "status": "cached",
                        "metrics_path": str(metrics_path.relative_to(root)),
                    }
                )
                write_json(root / "results.json", normalize_for_json(results))
                continue

            safe_print(
                "train",
                plan.dataset_slug,
                f"epc={plan.examples_per_class}",
                f"draw={plan.draw_id}",
                f"rank={plan.rank}",
                f"steps={plan.resolved_matched_max_steps}",
            )
            run_start = time.time()
            run_record: Dict[str, Any] = {
                "dataset_slug": plan.dataset_slug,
                "examples_per_class": plan.examples_per_class,
                "draw_id": plan.draw_id,
                "rank": plan.rank,
                "run_dir": str(run_dir.relative_to(root)),
                "status": "running",
            }
            try:
                set_seed(run_seed)
                spec = dataset_specs.get(plan.dataset_slug)
                if spec is None:
                    raise KeyError(f"No dataset spec for {plan.dataset_slug}")
                ds_path = task01_root / "artifacts" / "datasets" / plan.dataset_slug
                if not ds_path.exists():
                    raise FileNotFoundError(f"Missing dataset directory: {ds_path}")
                ds_dict = datasets_mod.load_from_disk(str(ds_path))
                train_split = ds_dict["train"]
                eval_split_name = "validation" if "validation" in ds_dict else ("test" if "test" in ds_dict else list(ds_dict.keys())[-1])
                eval_split = ds_dict[eval_split_name]
                slice_def = read_json(task01_root / plan.slice_definition_path)
                slice_indices = [int(x) for x in slice_def["slice_indices"]]
                validation_indices = sample_validation_indices(
                    total_train_size=len(train_split),
                    train_indices=slice_indices,
                    vanilla_train_log=vanilla_train_log,
                    seed=run_seed + 17,
                )
                test_limit = vanilla_train_log.get("test_record_ids_count")
                if not isinstance(test_limit, int) or test_limit <= 0:
                    test_limit = len(eval_split)
                test_limit = min(int(test_limit), len(eval_split))
                test_indices = list(range(test_limit))

                train_ds = train_split.select(slice_indices)
                validation_ds = train_split.select(validation_indices)
                test_ds = eval_split.select(test_indices)
                label_column = resolve_label_column(train_ds[0])

                train_ds_tok = tokenize_dataset(train_ds, tokenizer, spec["text_key"])
                validation_ds_tok = tokenize_dataset(validation_ds, tokenizer, spec["text_key"])
                test_ds_tok = tokenize_dataset(test_ds, tokenizer, spec["text_key"])

                keep_cols = {"input_ids", "attention_mask", label_column}
                if "token_type_ids" in train_ds_tok.column_names:
                    keep_cols.add("token_type_ids")

                def format_dataset(ds: Any) -> Any:
                    remove_cols = [c for c in ds.column_names if c not in keep_cols]
                    ds = ds.remove_columns(remove_cols)
                    ds = ds.rename_column(label_column, "labels") if label_column != "labels" else ds
                    ds.set_format(type="torch")
                    return ds

                train_ds_tok = format_dataset(train_ds_tok)
                validation_ds_tok = format_dataset(validation_ds_tok)
                test_ds_tok = format_dataset(test_ds_tok)

                model = transformers.AutoModelForSequenceClassification.from_pretrained(
                    "roberta-base",
                    num_labels=spec["num_labels"],
                )
                lora_config = make_lora_config(peft, plan, task_type)
                model = peft.get_peft_model(model, lora_config)
                model.train()

                collator = collate_features(tokenizer)
                train_generator = torch.Generator()
                train_generator.manual_seed(run_seed)
                train_loader = torch.utils.data.DataLoader(
                    train_ds_tok,
                    batch_size=plan.batch_size,
                    shuffle=True,
                    collate_fn=collator,
                    generator=train_generator,
                )
                eval_loader = torch.utils.data.DataLoader(
                    validation_ds_tok,
                    batch_size=min(32, max(1, plan.batch_size * 2)),
                    shuffle=False,
                    collate_fn=collator,
                )
                test_loader = torch.utils.data.DataLoader(
                    test_ds_tok,
                    batch_size=min(32, max(1, plan.batch_size * 2)),
                    shuffle=False,
                    collate_fn=collator,
                )

                optimizer = torch.optim.AdamW(
                    [param for param in model.parameters() if param.requires_grad],
                    lr=plan.learning_rate,
                    weight_decay=plan.weight_decay,
                )
                scheduler = transformers.get_linear_schedule_with_warmup(
                    optimizer=optimizer,
                    num_warmup_steps=int(plan.warmup_steps),
                    num_training_steps=int(plan.resolved_matched_max_steps),
                )
                model, optimizer, train_loader, eval_loader, test_loader, scheduler = accelerator.prepare(
                    model,
                    optimizer,
                    train_loader,
                    eval_loader,
                    test_loader,
                    scheduler,
                )

                if torch.cuda.is_available():
                    with contextlib.suppress(Exception):
                        torch.cuda.empty_cache()
                        torch.cuda.reset_peak_memory_stats()

                step_logs: List[Dict[str, Any]] = []
                recent_losses: List[float] = []
                completed_steps = 0
                micro_steps = 0
                optimizer.zero_grad(set_to_none=True)
                train_iter = iter(train_loader)
                while completed_steps < plan.resolved_matched_max_steps:
                    try:
                        batch = next(train_iter)
                    except StopIteration:
                        train_iter = iter(train_loader)
                        batch = next(train_iter)
                    outputs = model(**batch)
                    loss = outputs.loss / plan.gradient_accumulation_steps
                    accelerator.backward(loss)
                    micro_steps += 1
                    recent_losses.append(float(loss.detach().float().cpu().item() * plan.gradient_accumulation_steps))
                    should_step = (micro_steps % plan.gradient_accumulation_steps) == 0
                    if should_step:
                        optimizer.step()
                        scheduler.step()
                        optimizer.zero_grad(set_to_none=True)
                        completed_steps += 1
                        should_log = (
                            completed_steps == 1
                            or completed_steps == plan.resolved_matched_max_steps
                            or completed_steps % 25 == 0
                        )
                        if should_log and accelerator.is_main_process:
                            current_loss = recent_losses[-1]
                            avg_recent_loss = sum(recent_losses[-25:]) / min(25, len(recent_losses))
                            current_lr = float(scheduler.get_last_lr()[0]) if scheduler.get_last_lr() else plan.learning_rate
                            step_logs.append(
                                {
                                    "avg_recent_loss": float(avg_recent_loss),
                                    "elapsed_minutes": float((time.time() - run_start) / 60.0),
                                    "global_step": int(completed_steps),
                                    "learning_rate": current_lr,
                                    "loss": float(current_loss),
                                }
                            )

                accelerator.wait_for_everyone()

                validation_rows, validation_metrics = evaluate_predictions(
                    model=model,
                    accelerator=accelerator,
                    dataloader=eval_loader,
                    split_name="validation",
                    label_column="labels",
                    source_indices=validation_indices,
                )
                test_rows, test_metrics = evaluate_predictions(
                    model=model,
                    accelerator=accelerator,
                    dataloader=test_loader,
                    split_name="test",
                    label_column="labels",
                    source_indices=test_indices,
                )

                unwrapped_model = accelerator.unwrap_model(model)
                adapter_dir.mkdir(parents=True, exist_ok=True)
                unwrapped_model.save_pretrained(str(adapter_dir))
                tokenizer.save_pretrained(str(adapter_dir))

                if accelerator.is_main_process:
                    save_jsonl(validation_pred_path, validation_rows)
                    save_jsonl(test_pred_path, test_rows)
                    train_log_payload = {
                        "step_logs": step_logs,
                        "test_record_ids_count": int(len(test_rows)),
                        "validation_record_ids_count": int(len(validation_rows)),
                    }
                    write_json(train_log_path, normalize_for_json(train_log_payload))
                    if train_log_schema is None:
                        train_log_schema = {"keys": sorted(train_log_payload.keys())}

                    trainable_params, total_params = count_trainable_parameters(unwrapped_model)
                    memory = {
                        "device": str(accelerator.device),
                        "allocated_bytes": int(torch.cuda.memory_allocated()) if torch.cuda.is_available() else 0,
                        "reserved_bytes": int(torch.cuda.memory_reserved()) if torch.cuda.is_available() else 0,
                        "max_allocated_bytes": int(torch.cuda.max_memory_allocated()) if torch.cuda.is_available() else 0,
                    }
                    metrics_payload = {
                        "dataset": plan.dataset,
                        "dataset_slug": plan.dataset_slug,
                        "draw_id": plan.draw_id,
                        "examples_per_class": plan.examples_per_class,
                        "rank": plan.rank,
                        "model_name": "roberta-base",
                        "adapter_method": "rslora",
                        "rslora_enabled": True,
                        "slice_source": "task01_slice",
                        "slice_train_examples": int(len(slice_indices)),
                        "validation_examples": int(len(validation_rows)),
                        "test_examples": int(len(test_rows)),
                        "budget_table_max_steps": plan.budget_table_max_steps,
                        "resolved_matched_max_steps": plan.resolved_matched_max_steps,
                        "actual_update_steps": int(completed_steps),
                        "completed_schedule": bool(completed_steps == plan.resolved_matched_max_steps),
                        "stop_reason": "max_steps_reached",
                        "effective_batch_size": plan.effective_batch_size,
                        "per_device_train_batch_size": plan.batch_size,
                        "gradient_accumulation_steps": plan.gradient_accumulation_steps,
                        "learning_rate": plan.learning_rate,
                        "warmup_steps": plan.warmup_steps,
                        "weight_decay": plan.weight_decay,
                        "matched_compute_units": plan.matched_compute_units,
                        "nominal_epochs": float(
                            completed_steps * plan.effective_batch_size / max(1, len(slice_indices))
                        ),
                        "target_modules": plan.target_modules,
                        "actual_target_module_count": count_target_modules(unwrapped_model, plan.target_modules),
                        "trainable_parameters": int(trainable_params),
                        "total_parameters": int(total_params),
                        "trainable_fraction": float(trainable_params / total_params) if total_params else None,
                        "validation_metrics": validation_metrics,
                        "test_metrics": test_metrics,
                        "memory": memory,
                        "wall_clock_seconds": float(time.time() - run_start),
                        "artifacts": {
                            "adapter_checkpoint_dir": str(adapter_dir.relative_to(root)),
                            "train_log": str(train_log_path.relative_to(root)),
                            "validation_predictions": str(validation_pred_path.relative_to(root)),
                            "test_predictions": str(test_pred_path.relative_to(root)),
                        },
                    }
                    write_json(metrics_path, normalize_for_json(metrics_payload))
                    if metrics_schema is None:
                        metrics_schema = {"keys": sorted(metrics_payload.keys())}
                    run_record.update(
                        {
                            "status": "ok",
                            "metrics_path": str(metrics_path.relative_to(root)),
                            "validation_accuracy": validation_metrics.get("accuracy"),
                            "test_accuracy": test_metrics.get("accuracy"),
                        }
                    )
                accelerator.wait_for_everyone()
            except Exception as exc:
                run_record.update(
                    {
                        "status": "error",
                        "error": f"{type(exc).__name__}: {exc}",
                        "traceback": traceback.format_exc(),
                    }
                )
                error_log = {
                    "dataset_slug": plan.dataset_slug,
                    "examples_per_class": plan.examples_per_class,
                    "draw_id": plan.draw_id,
                    "rank": plan.rank,
                    "status": "error",
                    "error": run_record["error"],
                    "traceback": run_record["traceback"],
                }
                write_json(train_log_path, normalize_for_json(error_log))
                results["errors"].append(
                    {
                        "dataset_slug": plan.dataset_slug,
                        "examples_per_class": plan.examples_per_class,
                        "draw_id": plan.draw_id,
                        "rank": plan.rank,
                        "error": run_record["error"],
                    }
                )
            results["runs"].append(run_record)
            write_json(root / "results.json", normalize_for_json(results))

        results["artifact_schemas"] = {
            "metrics_json": metrics_schema,
            "train_log_json": train_log_schema,
        }
        build_comparison_outputs(task03_root, root, results)
        completed = sum(1 for row in results["runs"] if row.get("status") in {"ok", "cached"})
        results["summary"] = {
            "planned_runs": len(plans),
            "completed_or_cached_runs": completed,
            "fresh_successful_runs": sum(1 for row in results["runs"] if row.get("status") == "ok"),
            "error_runs": sum(1 for row in results["runs"] if row.get("status") == "error"),
        }
        results["status"] = "ok" if completed == len(plans) and not results["errors"] else "partial_ok"
    except Exception as exc:
        results["status"] = "error"
        results["fatal_error"] = f"{type(exc).__name__}: {exc}"
        results["traceback"] = traceback.format_exc()
        safe_print(results["fatal_error"])

    write_json(root / "results.json", normalize_for_json(results))
    safe_print("status", results["status"])
    return 0 if results["status"] in {"ok", "partial_ok"} else 1


if __name__ == "__main__":
    raise SystemExit(main())