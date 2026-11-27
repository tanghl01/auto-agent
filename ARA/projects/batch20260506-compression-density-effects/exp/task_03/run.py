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
from typing import Any


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


TASK_ROOT = Path(__file__).resolve().parent
DATA_PATH = TASK_ROOT / "silver_dataset.jsonl"
RESULTS_PATH = TASK_ROOT / "results.json"
RESEARCH_SEED_PATH = TASK_ROOT / "research_seed.json"
RESEARCH_SEEDS_PATH = TASK_ROOT / "research_seeds.json"
OUTPUT_DIR = TASK_ROOT / "outputs"
ADAPTER_DIR = OUTPUT_DIR / "adapter"
TOKENIZER_DIR = OUTPUT_DIR / "tokenizer"
LOG_DIR = OUTPUT_DIR / "logs"
CHECKPOINT_DIR = OUTPUT_DIR / "checkpoints"
SAMPLES_PATH = LOG_DIR / "validation_samples.jsonl"
HISTORY_PATH = LOG_DIR / "history.json"
LOSS_CSV_PATH = LOG_DIR / "loss_curves.csv"
LOSS_PNG_PATH = LOG_DIR / "loss_curves.png"
INFERENCE_CONFIG_PATH = OUTPUT_DIR / "inference_config.json"
RUN_METADATA_PATH = OUTPUT_DIR / "run_metadata.json"


def ensure_dirs() -> None:
    for path in [OUTPUT_DIR, ADAPTER_DIR, TOKENIZER_DIR, LOG_DIR, CHECKPOINT_DIR]:
        path.mkdir(parents=True, exist_ok=True)


def get_package_version(name: str) -> str | None:
    try:
        return md.version(name)
    except md.PackageNotFoundError:
        return None


def load_required_modules() -> dict[str, Any]:
    required = [
        "numpy",
        "torch",
        "datasets",
        "transformers",
        "accelerate",
        "peft",
    ]
    missing = []
    modules: dict[str, Any] = {}
    for name in required:
        try:
            modules[name] = importlib.import_module(name)
        except Exception:
            missing.append(name)
    if missing:
        raise RuntimeError(
            "Missing required packages in the active Python environment: "
            + ", ".join(missing)
        )
    return modules


def set_seed(seed: int) -> None:
    random.seed(seed)
    os.environ["PYTHONHASHSEED"] = str(seed)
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


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return " ".join(value.split())
    if isinstance(value, list):
        return " ".join(normalize_text(x) for x in value if x is not None).strip()
    if isinstance(value, dict):
        parts = []
        for key in sorted(value):
            parts.append(f"{key}: {normalize_text(value[key])}")
        return " ".join(part for part in parts if part).strip()
    return " ".join(str(value).split())


def inspect_jsonl_schema(path: Path, max_rows: int = 100) -> dict[str, Any]:
    key_types: dict[str, set[str]] = {}
    non_empty_counts: dict[str, int] = {}
    example = None
    total_rows = 0
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            obj = json.loads(line)
            total_rows += 1
            if example is None:
                example = obj
            if total_rows <= max_rows:
                for key, value in obj.items():
                    key_types.setdefault(key, set()).add(type(value).__name__)
                    if value not in (None, "", [], {}):
                        non_empty_counts[key] = non_empty_counts.get(key, 0) + 1
    return {
        "rows": total_rows,
        "keys": sorted(key_types),
        "key_types": {k: sorted(v) for k, v in sorted(key_types.items())},
        "non_empty_counts_first_rows": non_empty_counts,
        "example_keys": sorted(example.keys()) if isinstance(example, dict) else [],
    }


def build_examples(path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    schema = inspect_jsonl_schema(path)
    examples: list[dict[str, Any]] = []
    stats = {
        "rows_seen": 0,
        "rows_kept": 0,
        "rows_skipped": 0,
        "datasets": {},
        "source_char_lengths": [],
        "target_char_lengths": [],
        "input_char_lengths": [],
    }
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            stats["rows_seen"] += 1
            obj = json.loads(line)
            question = normalize_text(obj.get("question"))
            source_context = normalize_text(obj.get("source_context"))
            target = normalize_text(obj.get("target_compression"))
            input_text = normalize_text(obj.get("input_text"))
            dataset_name = normalize_text(obj.get("dataset")) or "unknown"
            if not input_text:
                input_text = (
                    "compress context for answering the question. "
                    f"question: {question} context: {source_context}"
                ).strip()
            if not target or not input_text:
                stats["rows_skipped"] += 1
                continue
            example = {
                "id": normalize_text(obj.get("id")) or f"row_{stats['rows_seen']}",
                "dataset": dataset_name,
                "question": question,
                "source_context": source_context,
                "input_text": input_text,
                "target_text": target,
                "source_char_len": len(source_context),
                "input_char_len": len(input_text),
                "target_char_len": len(target),
                "compression_ratio_chars": (
                    len(target) / max(1, len(source_context)) if source_context else None
                ),
                "silver_metadata": obj.get("silver_metadata", {}),
            }
            examples.append(example)
            stats["rows_kept"] += 1
            stats["datasets"][dataset_name] = stats["datasets"].get(dataset_name, 0) + 1
            stats["source_char_lengths"].append(example["source_char_len"])
            stats["target_char_lengths"].append(example["target_char_len"])
            stats["input_char_lengths"].append(example["input_char_len"])
    if not examples:
        raise RuntimeError(f"No usable training examples found in {path}")
    stats["schema"] = schema
    for key in ["source_char_lengths", "target_char_lengths", "input_char_lengths"]:
        values = stats[key]
        values_sorted = sorted(values)
        stats[key + "_summary"] = summarize_numeric(values_sorted)
    return examples, stats


def summarize_numeric(values: list[float | int]) -> dict[str, float | int | None]:
    if not values:
        return {"count": 0, "min": None, "p50": None, "p90": None, "max": None, "mean": None}
    n = len(values)
    return {
        "count": n,
        "min": values[0],
        "p50": values[n // 2],
        "p90": values[min(n - 1, int(0.9 * (n - 1)))],
        "max": values[-1],
        "mean": sum(values) / n,
    }


def split_examples(
    examples: list[dict[str, Any]],
    seed: int,
    max_train: int,
    max_val: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for ex in examples:
        grouped.setdefault(ex["dataset"], []).append(ex)
    rng = random.Random(seed)
    train: list[dict[str, Any]] = []
    val: list[dict[str, Any]] = []
    for dataset_name in sorted(grouped):
        rows = list(grouped[dataset_name])
        rng.shuffle(rows)
        n_total = len(rows)
        n_val = min(max(1, int(round(n_total * 0.1))), max_val - len(val))
        if len(examples) <= max_val:
            n_val = min(n_total // 5 if n_total >= 5 else 1, max_val - len(val))
        val.extend(rows[:n_val])
        train.extend(rows[n_val:])
    rng.shuffle(train)
    rng.shuffle(val)
    if len(val) > max_val:
        val = val[:max_val]
    if len(train) > max_train:
        train = train[:max_train]
    if not train or not val:
        raise RuntimeError(
            f"Invalid split sizes: train={len(train)} validation={len(val)}"
        )
    return train, val


def choose_dtype(torch_module: Any) -> dict[str, Any]:
    dtype = None
    use_fp16 = False
    use_bf16 = False
    if torch_module.cuda.is_available():
        if hasattr(torch_module.cuda, "is_bf16_supported") and torch_module.cuda.is_bf16_supported():
            dtype = torch_module.bfloat16
            use_bf16 = True
        else:
            dtype = torch_module.float16
            use_fp16 = True
    return {"torch_dtype": dtype, "fp16": use_fp16, "bf16": use_bf16}


def find_t5_lora_targets(model: Any) -> list[str]:
    suffixes = []
    for name, module in model.named_modules():
        if not hasattr(module, "weight"):
            continue
        leaf = name.split(".")[-1]
        if leaf in {"q", "k", "v", "o", "wi", "wo"}:
            suffixes.append(leaf)
    ordered = []
    for name in ["q", "v", "k", "o", "wi", "wo"]:
        if name in suffixes and name not in ordered:
            ordered.append(name)
    return ordered or ["q", "v"]


def maybe_extract_loss(eval_result: Any) -> float | None:
    if isinstance(eval_result, dict):
        for key in ["eval_loss", "loss"]:
            if key in eval_result and eval_result[key] is not None:
                return float(eval_result[key])
    return None


def count_trainable_parameters(model: Any) -> dict[str, int | float]:
    trainable = 0
    total = 0
    for param in model.parameters():
        n = param.numel()
        total += n
        if param.requires_grad:
            trainable += n
    pct = (100.0 * trainable / total) if total else 0.0
    return {
        "trainable_params": trainable,
        "total_params": total,
        "trainable_pct": pct,
    }


def safe_write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)


def get_gpu_info(torch_module: Any) -> dict[str, Any]:
    if not torch_module.cuda.is_available():
        return {"available": False}
    idx = torch_module.cuda.current_device()
    props = torch_module.cuda.get_device_properties(idx)
    return {
        "available": True,
        "name": props.name,
        "total_memory_gb": round(props.total_memory / (1024 ** 3), 3),
        "capability": f"{props.major}.{props.minor}",
    }


def truncate_for_display(text: str, limit: int = 240) -> str:
    text = text.replace("\n", " ").strip()
    return text if len(text) <= limit else text[: limit - 3] + "..."


def build_generation_samples(
    model: Any,
    tokenizer: Any,
    rows: list[dict[str, Any]],
    device: Any,
    gen_kwargs: dict[str, Any],
    max_source_length: int,
    limit: int = 16,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    import torch

    samples = []
    shorter_count = 0
    non_empty_count = 0
    effective = rows[:limit]
    model.eval()
    with torch.no_grad():
        for row in effective:
            encoded = tokenizer(
                row["input_text"],
                max_length=max_source_length,
                truncation=True,
                padding=False,
                return_tensors="pt",
            )
            encoded = {k: v.to(device) for k, v in encoded.items()}
            generated = model.generate(**encoded, **gen_kwargs)
            pred = tokenizer.batch_decode(generated, skip_special_tokens=True)[0].strip()
            source_len = len(row["source_context"])
            target_len = len(row["target_text"])
            pred_len = len(pred)
            if pred_len > 0:
                non_empty_count += 1
            if pred_len < source_len:
                shorter_count += 1
            samples.append(
                {
                    "id": row["id"],
                    "dataset": row["dataset"],
                    "question": row["question"],
                    "source_char_len": source_len,
                    "target_char_len": target_len,
                    "prediction_char_len": pred_len,
                    "shorter_than_source": pred_len < source_len,
                    "prediction_non_empty": pred_len > 0,
                    "prediction": pred,
                    "target": row["target_text"],
                    "source_preview": truncate_for_display(row["source_context"]),
                }
            )
    aggregate = {
        "sample_count": len(samples),
        "non_empty_rate": (non_empty_count / len(samples)) if samples else 0.0,
        "shorter_than_source_rate": (shorter_count / len(samples)) if samples else 0.0,
    }
    return samples, aggregate


def write_samples(samples: list[dict[str, Any]], path: Path) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in samples:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def save_loss_artifacts(history: list[dict[str, Any]]) -> None:
    train_rows = []
    eval_rows = []
    for row in history:
        if "train_loss" in row:
            train_rows.append((row.get("global_step", 0), row["train_loss"]))
        if "eval_loss" in row:
            eval_rows.append((row.get("global_step", 0), row["eval_loss"]))
    with LOSS_CSV_PATH.open("w", encoding="utf-8") as handle:
        handle.write("split,global_step,loss\n")
        for step, loss in train_rows:
            handle.write(f"train,{step},{loss}\n")
        for step, loss in eval_rows:
            handle.write(f"validation,{step},{loss}\n")
    try:
        import matplotlib.pyplot as plt

        plt.figure(figsize=(8, 5))
        if train_rows:
            plt.plot([x for x, _ in train_rows], [y for _, y in train_rows], label="train")
        if eval_rows:
            plt.plot([x for x, _ in eval_rows], [y for _, y in eval_rows], label="validation")
        plt.xlabel("Global step")
        plt.ylabel("Loss")
        plt.title("Training and Validation Loss")
        plt.legend()
        plt.tight_layout()
        plt.savefig(LOSS_PNG_PATH)
        plt.close()
    except Exception:
        pass


@dataclass
class Config:
    model_name: str = os.environ.get("BASE_MODEL_NAME", "google/flan-t5-small")
    seed: int = 42
    max_train_examples: int = 5000
    max_val_examples: int = 500
    max_source_length: int = 512
    max_target_length: int = 128
    per_device_train_batch_size: int = 4
    per_device_eval_batch_size: int = 4
    grad_accum_steps: int = 4
    learning_rate: float = 2e-4
    weight_decay: float = 0.01
    warmup_ratio: float = 0.06
    num_train_epochs: int = 3
    max_runtime_minutes: float = 29.0
    generation_max_new_tokens: int = 96
    generation_num_beams: int = 2
    lora_r: int = 16
    lora_alpha: int = 32
    lora_dropout: float = 0.1
    logging_steps: int = 20
    evals_per_epoch: int = 2
    save_every_eval: bool = True


def main() -> None:
    ensure_dirs()
    started_at = time.time()
    config = Config()
    results: dict[str, Any] = {
        "success": False,
        "task_root": str(TASK_ROOT),
        "artifacts": {},
        "runtime": {
            "python_executable": sys.executable,
            "python_version": sys.version,
            "package_versions": {
                name: get_package_version(name)
                for name in [
                    "transformers",
                    "datasets",
                    "accelerate",
                    "peft",
                    "torch",
                    "numpy",
                    "pandas",
                    "scikit-learn",
                    "matplotlib",
                ]
            },
        },
        "config": config.__dict__,
    }
    try:
        if not DATA_PATH.exists():
            raise FileNotFoundError(f"Missing input dataset: {DATA_PATH}")

        modules = load_required_modules()
        np = modules["numpy"]
        torch = modules["torch"]
        datasets = modules["datasets"]
        transformers = modules["transformers"]
        accelerate = modules["accelerate"]
        peft = modules["peft"]

        results["runtime"]["signatures"] = {
            "transformers.TrainingArguments.__init__": str(
                inspect.signature(transformers.TrainingArguments.__init__)
            ),
            "transformers.Seq2SeqTrainer.__init__": str(
                inspect.signature(transformers.Seq2SeqTrainer.__init__)
            ),
            "peft.LoraConfig.__init__": str(inspect.signature(peft.LoraConfig.__init__)),
        }

        set_seed(config.seed)
        if torch.cuda.is_available():
            torch.backends.cuda.matmul.allow_tf32 = True
            if hasattr(torch.backends, "cudnn"):
                torch.backends.cudnn.allow_tf32 = True

        results["runtime"]["gpu"] = get_gpu_info(torch)
        safe_print("Loading and validating dataset schema...")
        examples, dataset_stats = build_examples(DATA_PATH)
        train_examples, val_examples = split_examples(
            examples,
            seed=config.seed,
            max_train=config.max_train_examples,
            max_val=config.max_val_examples,
        )

        results["data"] = {
            "dataset_path": str(DATA_PATH),
            "full_example_count": len(examples),
            "train_count": len(train_examples),
            "validation_count": len(val_examples),
            "dataset_stats": dataset_stats,
            "train_dataset_mix": count_by_key(train_examples, "dataset"),
            "validation_dataset_mix": count_by_key(val_examples, "dataset"),
        }

        safe_print(
            f"Prepared {len(train_examples)} train and {len(val_examples)} validation examples."
        )

        hf_token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGINGFACE_HUB_TOKEN")
        if not hf_token:
            safe_print("HF_TOKEN not set; proceeding with anonymous model download if needed.")

        dtype_cfg = choose_dtype(torch)
        tokenizer = transformers.AutoTokenizer.from_pretrained(
            config.model_name,
            use_fast=True,
            token=hf_token,
        )

        if tokenizer.pad_token is None and tokenizer.eos_token is not None:
            tokenizer.pad_token = tokenizer.eos_token

        safe_print(f"Loading base model {config.model_name}...")
        model = transformers.AutoModelForSeq2SeqLM.from_pretrained(
            config.model_name,
            token=hf_token,
            torch_dtype=dtype_cfg["torch_dtype"],
        )

        try:
            model.config.use_cache = False
        except Exception:
            pass
        if hasattr(model, "gradient_checkpointing_enable"):
            with contextlib.suppress(Exception):
                model.gradient_checkpointing_enable()

        target_modules = find_t5_lora_targets(model)
        lora_config = peft.LoraConfig(
            task_type=peft.TaskType.SEQ_2_SEQ_LM,
            inference_mode=False,
            r=config.lora_r,
            lora_alpha=config.lora_alpha,
            lora_dropout=config.lora_dropout,
            target_modules=target_modules,
            bias="none",
        )
        model = peft.get_peft_model(model, lora_config)
        trainable_stats = count_trainable_parameters(model)
        results["model"] = {
            "base_model_name": config.model_name,
            "lora_target_modules": target_modules,
            **trainable_stats,
        }
        safe_print(
            f"LoRA attached with targets={target_modules}, "
            f"trainable={trainable_stats['trainable_params']:,} "
            f"({trainable_stats['trainable_pct']:.2f}%)."
        )

        def preprocess_batch(batch: dict[str, list[Any]]) -> dict[str, Any]:
            model_inputs = tokenizer(
                batch["input_text"],
                max_length=config.max_source_length,
                truncation=True,
                padding=False,
            )
            with tokenizer.as_target_tokenizer():
                labels = tokenizer(
                    batch["target_text"],
                    max_length=config.max_target_length,
                    truncation=True,
                    padding=False,
                )
            model_inputs["labels"] = labels["input_ids"]
            model_inputs["input_char_len"] = batch["input_char_len"]
            model_inputs["target_char_len"] = batch["target_char_len"]
            return model_inputs

        train_dataset = datasets.Dataset.from_list(train_examples)
        val_dataset = datasets.Dataset.from_list(val_examples)

        map_kwargs = {"batched": True, "remove_columns": train_dataset.column_names}
        train_tokenized = train_dataset.map(
            preprocess_batch,
            desc="Tokenizing train",
            **map_kwargs,
        )
        val_tokenized = val_dataset.map(
            preprocess_batch,
            desc="Tokenizing validation",
            **map_kwargs,
        )

        data_collator = transformers.DataCollatorForSeq2Seq(
            tokenizer=tokenizer,
            model=model,
            padding=True,
            label_pad_token_id=-100,
            return_tensors="pt",
        )

        train_loader = torch.utils.data.DataLoader(
            train_tokenized,
            batch_size=config.per_device_train_batch_size,
            shuffle=True,
            collate_fn=data_collator,
            pin_memory=torch.cuda.is_available(),
        )
        eval_loader = torch.utils.data.DataLoader(
            val_tokenized,
            batch_size=config.per_device_eval_batch_size,
            shuffle=False,
            collate_fn=data_collator,
            pin_memory=torch.cuda.is_available(),
        )

        optimizer = torch.optim.AdamW(
            [p for p in model.parameters() if p.requires_grad],
            lr=config.learning_rate,
            weight_decay=config.weight_decay,
        )

        steps_per_epoch = max(1, math.ceil(len(train_loader) / config.grad_accum_steps))
        total_optimization_steps = max(1, steps_per_epoch * config.num_train_epochs)
        warmup_steps = int(total_optimization_steps * config.warmup_ratio)
        scheduler = transformers.get_scheduler(
            "linear",
            optimizer=optimizer,
            num_warmup_steps=warmup_steps,
            num_training_steps=total_optimization_steps,
        )

        accelerator = accelerate.Accelerator(
            gradient_accumulation_steps=config.grad_accum_steps,
            mixed_precision=(
                "bf16" if dtype_cfg["bf16"] else "fp16" if dtype_cfg["fp16"] else "no"
            ),
        )
        model, optimizer, train_loader, eval_loader, scheduler = accelerator.prepare(
            model, optimizer, train_loader, eval_loader, scheduler
        )
        device = accelerator.device
        safe_print(f"Training on device: {device}")

        history: list[dict[str, Any]] = []
        best_eval_loss = float("inf")
        first_eval_loss = None
        global_step = 0
        stop_early = False
        log_loss_accum = 0.0
        log_loss_count = 0

        def run_eval(epoch_index: int, step_index: int) -> float:
            nonlocal best_eval_loss, first_eval_loss
            model.eval()
            losses = []
            with torch.no_grad():
                for batch in eval_loader:
                    outputs = model(**batch)
                    loss = outputs.loss
                    gathered = accelerator.gather_for_metrics(loss.detach().float().reshape(1))
                    losses.extend(gathered.cpu().tolist())
            eval_loss = float(sum(losses) / max(1, len(losses)))
            if first_eval_loss is None:
                first_eval_loss = eval_loss
            row = {
                "epoch": epoch_index,
                "global_step": global_step,
                "phase": "eval",
                "eval_loss": eval_loss,
                "step_in_epoch": step_index,
                "elapsed_minutes": (time.time() - started_at) / 60.0,
            }
            history.append(row)
            safe_print(
                f"[eval] epoch={epoch_index} step={global_step} eval_loss={eval_loss:.4f}"
            )
            if accelerator.is_main_process and eval_loss < best_eval_loss:
                best_eval_loss = eval_loss
                unwrapped = accelerator.unwrap_model(model)
                unwrapped.save_pretrained(
                    ADAPTER_DIR,
                    save_function=accelerator.save,
                )
                tokenizer.save_pretrained(TOKENIZER_DIR)
            model.train()
            return eval_loss

        model.train()
        eval_interval = max(1, len(train_loader) // max(1, config.evals_per_epoch))
        for epoch in range(1, config.num_train_epochs + 1):
            epoch_start = time.time()
            for step_in_epoch, batch in enumerate(train_loader, start=1):
                with accelerator.accumulate(model):
                    outputs = model(**batch)
                    loss = outputs.loss
                    accelerator.backward(loss)
                    if accelerator.sync_gradients:
                        accelerator.clip_grad_norm_(model.parameters(), 1.0)
                    optimizer.step()
                    scheduler.step()
                    optimizer.zero_grad(set_to_none=True)

                loss_value = float(loss.detach().float().item())
                log_loss_accum += loss_value
                log_loss_count += 1

                if accelerator.sync_gradients:
                    global_step += 1
                    if global_step % config.logging_steps == 0:
                        avg_loss = log_loss_accum / max(1, log_loss_count)
                        log_loss_accum = 0.0
                        log_loss_count = 0
                        row = {
                            "epoch": epoch,
                            "global_step": global_step,
                            "phase": "train",
                            "train_loss": avg_loss,
                            "learning_rate": float(scheduler.get_last_lr()[0]),
                            "elapsed_minutes": (time.time() - started_at) / 60.0,
                        }
                        history.append(row)
                        safe_print(
                            f"[train] epoch={epoch} step={global_step} loss={avg_loss:.4f} "
                            f"lr={row['learning_rate']:.6g}"
                        )

                    if step_in_epoch % eval_interval == 0:
                        run_eval(epoch, step_in_epoch)

                    elapsed_minutes = (time.time() - started_at) / 60.0
                    if elapsed_minutes >= config.max_runtime_minutes:
                        safe_print(
                            f"Stopping early at {elapsed_minutes:.2f} minutes to stay within budget."
                        )
                        stop_early = True
                        break
            run_eval(epoch, step_in_epoch)
            safe_print(
                f"Finished epoch {epoch} in {(time.time() - epoch_start) / 60.0:.2f} minutes."
            )
            if stop_early:
                break

        accelerator.wait_for_everyone()
        unwrapped_model = accelerator.unwrap_model(model)

        if accelerator.is_main_process:
            tokenizer.save_pretrained(TOKENIZER_DIR)
            if not any(ADAPTER_DIR.iterdir()):
                unwrapped_model.save_pretrained(
                    ADAPTER_DIR,
                    save_function=accelerator.save,
                )

            generation_kwargs = {
                "max_new_tokens": config.generation_max_new_tokens,
                "num_beams": config.generation_num_beams,
                "do_sample": False,
                "no_repeat_ngram_size": 3,
            }
            sample_rows = val_examples[:32]
            samples, sample_aggregate = build_generation_samples(
                unwrapped_model,
                tokenizer,
                sample_rows,
                device=device,
                gen_kwargs=generation_kwargs,
                max_source_length=config.max_source_length,
                limit=32,
            )
            write_samples(samples, SAMPLES_PATH)
            safe_write_json(HISTORY_PATH, history)
            save_loss_artifacts(history)

            shorter_rate = sample_aggregate["shorter_than_source_rate"]
            non_empty_rate = sample_aggregate["non_empty_rate"]
            success_criteria = {
                "validation_loss_improved_over_first_eval": (
                    best_eval_loss < first_eval_loss if first_eval_loss is not None else False
                ),
                "generated_non_empty_rate_on_sample": non_empty_rate,
                "generated_shorter_than_source_rate_on_sample": shorter_rate,
                "meets_95pct_non_empty_and_shorter": (
                    non_empty_rate >= 0.95 and shorter_rate >= 0.95
                ),
                "completed_within_30_minutes": ((time.time() - started_at) / 60.0) <= 30.0,
            }

            safe_write_json(
                INFERENCE_CONFIG_PATH,
                {
                    "base_model_name": config.model_name,
                    "adapter_path": str(ADAPTER_DIR.relative_to(TASK_ROOT)),
                    "tokenizer_path": str(TOKENIZER_DIR.relative_to(TASK_ROOT)),
                    "max_source_length": config.max_source_length,
                    "max_new_tokens": config.generation_max_new_tokens,
                    "num_beams": config.generation_num_beams,
                    "lora_target_modules": target_modules,
                    "prompt_template": "compress context for answering the question. question: {question} context: {context}",
                },
            )

            safe_write_json(
                RUN_METADATA_PATH,
                {
                    "started_at_unix": started_at,
                    "ended_at_unix": time.time(),
                    "elapsed_minutes": (time.time() - started_at) / 60.0,
                    "global_steps": global_step,
                    "history_rows": len(history),
                },
            )

            results["artifacts"] = {
                "adapter_dir": str(ADAPTER_DIR.relative_to(TASK_ROOT)),
                "tokenizer_dir": str(TOKENIZER_DIR.relative_to(TASK_ROOT)),
                "history_json": str(HISTORY_PATH.relative_to(TASK_ROOT)),
                "loss_csv": str(LOSS_CSV_PATH.relative_to(TASK_ROOT)),
                "loss_png": str(LOSS_PNG_PATH.relative_to(TASK_ROOT))
                if LOSS_PNG_PATH.exists()
                else None,
                "validation_samples": str(SAMPLES_PATH.relative_to(TASK_ROOT)),
                "inference_config": str(INFERENCE_CONFIG_PATH.relative_to(TASK_ROOT)),
                "run_metadata": str(RUN_METADATA_PATH.relative_to(TASK_ROOT)),
            }
            results["training"] = {
                "global_steps": global_step,
                "epochs_requested": config.num_train_epochs,
                "best_eval_loss": best_eval_loss,
                "first_eval_loss": first_eval_loss,
                "final_eval_loss": latest_metric(history, "eval_loss"),
                "final_train_loss": latest_metric(history, "train_loss"),
                "history_rows": len(history),
                "mixed_precision": (
                    "bf16" if dtype_cfg["bf16"] else "fp16" if dtype_cfg["fp16"] else "no"
                ),
            }
            results["validation_generation"] = {
                "sample_count": sample_aggregate["sample_count"],
                "non_empty_rate": non_empty_rate,
                "shorter_than_source_rate": shorter_rate,
                "sample_preview": samples[:3],
            }
            results["success_criteria"] = success_criteria
            results["success"] = bool(
                success_criteria["validation_loss_improved_over_first_eval"]
                and success_criteria["meets_95pct_non_empty_and_shorter"]
            )

            research_seed = maybe_build_research_seed(
                history=history,
                sample_aggregate=sample_aggregate,
                results=results,
            )
            if research_seed is not None:
                results["research_seed"] = research_seed
                safe_write_json(RESEARCH_SEED_PATH, research_seed)

        else:
            results["success"] = True

        if torch.cuda.is_available():
            with contextlib.suppress(Exception):
                torch.cuda.empty_cache()

    except Exception as exc:
        results["success"] = False
        results["error"] = str(exc)
        results["traceback"] = traceback.format_exc()
        safe_print(f"ERROR: {exc}")
    finally:
        results["runtime"]["elapsed_seconds"] = time.time() - started_at
        safe_write_json(RESULTS_PATH, results)
        safe_print(f"Saved results to {RESULTS_PATH}")


def latest_metric(history: list[dict[str, Any]], key: str) -> float | None:
    for row in reversed(history):
        if key in row:
            return float(row[key])
    return None


def count_by_key(rows: list[dict[str, Any]], key: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        value = str(row.get(key, "unknown"))
        counts[value] = counts.get(value, 0) + 1
    return counts


def maybe_build_research_seed(
    history: list[dict[str, Any]],
    sample_aggregate: dict[str, Any],
    results: dict[str, Any],
) -> dict[str, Any] | None:
    first_eval = None
    final_eval = None
    for row in history:
        if "eval_loss" in row and first_eval is None:
            first_eval = row["eval_loss"]
        if "eval_loss" in row:
            final_eval = row["eval_loss"]
    if first_eval is None or final_eval is None:
        return None
    shorter_rate = float(sample_aggregate.get("shorter_than_source_rate", 0.0))
    if final_eval > first_eval and shorter_rate >= 0.95:
        return {
            "title": "Compression length heuristic succeeded while validation loss regressed",
            "summary": "Generated compressions remained short and mostly non-empty, but validation loss worsened relative to the first evaluation. This suggests the silver objective may reward lexical fit differently from the desired compression behavior.",
            "seed_type": "broken_assumption",
            "trigger": {
                "first_eval_loss": first_eval,
                "final_eval_loss": final_eval,
                "shorter_than_source_rate": shorter_rate,
            },
            "follow_up_questions": [
                "Does answer retention improve even when token-level loss worsens?",
                "Would a retrieval-aware reward or answer-coverage metric be a better early-stopping signal?",
                "Are HotpotQA and TriviaQA driving different loss-generation tradeoffs?",
            ],
            "tags": ["compression", "silver-supervision", "loss-metric-mismatch"],
            "confidence": 0.66,
            "evidence_paths": [
                str(HISTORY_PATH.relative_to(TASK_ROOT)),
                str(SAMPLES_PATH.relative_to(TASK_ROOT)),
                str(RESULTS_PATH.relative_to(TASK_ROOT)),
            ],
        }
    return None


if __name__ == "__main__":
    main()