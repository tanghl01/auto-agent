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

import csv
import hashlib
import importlib
import importlib.metadata as metadata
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


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def stable_json_dumps(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=True)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path: Path, payload: Any) -> None:
    path.write_text(stable_json_dumps(payload) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames: List[str] = []
    seen = set()
    for row in rows:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key) for key in fieldnames})


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def find_repo_root(task_dir: Path) -> Path:
    current = task_dir.resolve()
    for candidate in [current, *current.parents]:
        if (candidate / "projects" / "lora-rank-study").exists():
            return candidate
    raise FileNotFoundError("Could not derive project root from __file__")


def find_task01_dir(task_dir: Path) -> Path:
    sibling_name = task_dir.name.replace("task_02", "task_01")
    sibling = task_dir.parent / sibling_name
    if sibling.exists():
        return sibling
    matches = sorted(task_dir.parent.glob("*task_01"))
    if matches:
        return matches[-1]
    fallback = find_repo_root(task_dir) / "projects" / "lora-rank-study" / "exp" / "task_01"
    if fallback.exists():
        return fallback
    raise FileNotFoundError("Could not locate task_01 directory")


def package_versions(names: Sequence[str]) -> Dict[str, Optional[str]]:
    versions: Dict[str, Optional[str]] = {}
    for name in names:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def import_or_fail(module_name: str) -> Any:
    try:
        return importlib.import_module(module_name)
    except Exception as exc:
        raise RuntimeError(f"Required package '{module_name}' is unavailable: {exc}") from exc


def pick_first_present(columns: Iterable[str], preferred: Sequence[str]) -> Optional[str]:
    available = list(columns)
    available_set = set(available)
    for key in preferred:
        if key in available_set:
            return key
    return None


def metric_family_columns(columns: Iterable[str]) -> Dict[str, List[str]]:
    families = ["risk_at_cov_", "coverage_", "threshold_", "delta_"]
    available = list(columns)
    out: Dict[str, List[str]] = {}
    for prefix in families:
        matches = sorted([col for col in available if col.startswith(prefix)])
        if matches:
            out[prefix.rstrip("_")] = matches
    return out


def numeric_summary(values: Sequence[float]) -> Dict[str, Optional[float]]:
    clean = [float(v) for v in values if v is not None and not math.isnan(float(v))]
    n = len(clean)
    if n == 0:
        return {"n": 0, "mean": None, "std": None, "ci95_low": None, "ci95_high": None, "ci95_half_width": None}
    mean = sum(clean) / n
    if n > 1:
        variance = sum((v - mean) ** 2 for v in clean) / (n - 1)
        std = math.sqrt(variance)
        half = 1.96 * std / math.sqrt(n)
    else:
        std = 0.0
        half = 0.0
    return {
        "n": n,
        "mean": mean,
        "std": std,
        "ci95_low": mean - half,
        "ci95_high": mean + half,
        "ci95_half_width": half,
    }


def set_global_seed(seed: int) -> None:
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


@dataclass
class Protocol:
    dataset: str
    shot: int
    seeds: List[int]
    methods: List[str]
    model_name: str
    task01_dir: Path
    datasets_dir: Path
    train_paths: Dict[int, Path]
    test_path: Path
    text_column: str
    label_column: str
    num_labels: int
    batch_size: int
    gradient_accumulation_steps: int
    max_length: int
    max_steps: int
    num_train_epochs: float
    learning_rates: Dict[str, float]
    task_dir: Path
    project_root: Path
    protocol_hash: str
    environment: Dict[str, Any]


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def canonical_protocol_from_task01(task_dir: Path) -> Protocol:
    task01_dir = find_task01_dir(task_dir)
    task01_results = load_json(task01_dir / "results.json")
    protocol_info = task01_results.get("canonical_protocol", {})
    dataset_candidates = list(protocol_info.get("datasets") or [])
    shot_candidates = list(protocol_info.get("shots") or [])
    seed_candidates = [int(x) for x in (protocol_info.get("seeds") or [])]
    model_name = protocol_info.get("backbone") or "distilbert-base-uncased"
    datasets_dir = find_repo_root(task_dir) / "projects" / "lora-rank-study" / "exp" / "task_01" / "datasets"
    if not datasets_dir.exists():
        datasets_dir = task01_dir / "datasets"
    if not datasets_dir.exists():
        raise FileNotFoundError(f"Canonical datasets directory not found: {datasets_dir}")

    selected_dataset = None
    selected_shot = None
    selected_paths: Dict[int, Path] = {}
    for dataset in dataset_candidates:
        for shot in shot_candidates:
            candidate_paths: Dict[int, Path] = {}
            ok = True
            for seed in seed_candidates:
                path = datasets_dir / f"{dataset}_{shot}shot_seed{seed}.parquet"
                if not path.exists():
                    ok = False
                    break
                candidate_paths[seed] = path
            test_path = datasets_dir / f"{dataset}_test.parquet"
            if ok and test_path.exists():
                selected_dataset = dataset
                selected_shot = int(shot)
                selected_paths = candidate_paths
                break
        if selected_dataset is not None:
            break
    if selected_dataset is None or selected_shot is None:
        raise RuntimeError("Could not find a canonical dataset/shot slice with all three seed splits and a test split")

    schema_probe = probe_schema(selected_paths[seed_candidates[0]], datasets_dir / f"{selected_dataset}_test.parquet")
    methods = ["lora_r2", "lora_r8", "full_ft"]
    batch_size = 8
    gradient_accumulation_steps = 1
    max_length = 256
    max_steps = 80
    num_train_epochs = 6.0
    learning_rates = {
        "lora_r2": 5e-4,
        "lora_r8": 3e-4,
        "full_ft": 5e-5,
    }
    project_root = find_repo_root(task_dir) / "projects" / "lora-rank-study"
    environment = {
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
        "packages": package_versions(["transformers", "datasets", "accelerate", "peft", "torch", "numpy", "pandas", "scikit-learn"]),
    }
    proto_dict = {
        "dataset": selected_dataset,
        "shot": selected_shot,
        "seeds": seed_candidates,
        "methods": methods,
        "model_name": model_name,
        "task01_dir": str(task01_dir),
        "project_root": str(project_root),
        "batch_size": batch_size,
        "gradient_accumulation_steps": gradient_accumulation_steps,
        "max_length": max_length,
        "max_steps": max_steps,
        "num_train_epochs": num_train_epochs,
        "learning_rates": learning_rates,
        "schema_probe": schema_probe,
    }
    return Protocol(
        dataset=selected_dataset,
        shot=selected_shot,
        seeds=seed_candidates,
        methods=methods,
        model_name=model_name,
        task01_dir=task01_dir,
        datasets_dir=datasets_dir,
        train_paths=selected_paths,
        test_path=datasets_dir / f"{selected_dataset}_test.parquet",
        text_column=schema_probe["text_column"],
        label_column=schema_probe["label_column"],
        num_labels=int(schema_probe["num_labels"]),
        batch_size=batch_size,
        gradient_accumulation_steps=gradient_accumulation_steps,
        max_length=max_length,
        max_steps=max_steps,
        num_train_epochs=num_train_epochs,
        learning_rates=learning_rates,
        task_dir=task_dir,
        project_root=project_root,
        protocol_hash=sha256_text(stable_json_dumps(proto_dict)),
        environment=environment,
    )


def probe_schema(train_path: Path, test_path: Path) -> Dict[str, Any]:
    datasets = import_or_fail("datasets")
    ds = datasets.load_dataset("parquet", data_files={"train": str(train_path), "test": str(test_path)})
    train = ds["train"]
    test = ds["test"]
    train_cols = list(train.column_names)
    test_cols = list(test.column_names)
    text_column = pick_first_present(train_cols, ["text", "sentence", "content", "input", "inputs"])
    label_column = pick_first_present(train_cols, ["label", "labels", "target", "class"])
    if text_column is None:
        text_column = next((col for col in train_cols if isinstance(train[col][0], str)), None)
    if label_column is None:
        non_text = [col for col in train_cols if col != text_column]
        label_column = non_text[0] if non_text else None
    if text_column is None or label_column is None:
        raise RuntimeError(f"Could not infer text/label columns from schema: train={train_cols} test={test_cols}")
    all_labels = list(train[label_column]) + list(test[label_column])
    unique_labels = sorted({str(x) for x in all_labels})
    label_mapping = {label: idx for idx, label in enumerate(unique_labels)}
    return {
        "train_path": str(train_path),
        "test_path": str(test_path),
        "train_schema": {
            "columns": train_cols,
            "num_rows": train.num_rows,
        },
        "test_schema": {
            "columns": test_cols,
            "num_rows": test.num_rows,
        },
        "text_column": text_column,
        "label_column": label_column,
        "num_labels": len(unique_labels),
        "label_mapping": label_mapping,
    }


def build_training_arguments_kwargs(protocol: Protocol, output_dir: Path, seed: int, learning_rate: float, use_fp16: bool, use_bf16: bool) -> Dict[str, Any]:
    from transformers import TrainingArguments

    signature = inspect.signature(TrainingArguments.__init__)
    kwargs: Dict[str, Any] = {
        "output_dir": str(output_dir),
        "per_device_train_batch_size": protocol.batch_size,
        "per_device_eval_batch_size": protocol.batch_size,
        "gradient_accumulation_steps": protocol.gradient_accumulation_steps,
        "num_train_epochs": protocol.num_train_epochs,
        "max_steps": protocol.max_steps,
        "learning_rate": learning_rate,
        "weight_decay": 0.01,
        "logging_strategy": "steps",
        "logging_steps": 5,
        "save_strategy": "no",
        "report_to": "none",
        "seed": seed,
        "data_seed": seed,
        "remove_unused_columns": True,
        "disable_tqdm": True,
        "load_best_model_at_end": False,
        "dataloader_num_workers": 0,
        "dataloader_pin_memory": True,
    }
    if "eval_strategy" in signature.parameters:
        kwargs["eval_strategy"] = "epoch"
    elif "evaluation_strategy" in signature.parameters:
        kwargs["evaluation_strategy"] = "epoch"
    if "fp16" in signature.parameters:
        kwargs["fp16"] = use_fp16
    if "bf16" in signature.parameters:
        kwargs["bf16"] = use_bf16
    if "optim" in signature.parameters:
        kwargs["optim"] = "adamw_torch"
    if "save_only_model" in signature.parameters:
        kwargs["save_only_model"] = True
    if "label_names" in signature.parameters:
        kwargs["label_names"] = ["labels"]
    return kwargs


def load_data(protocol: Protocol, seed: int, tokenizer: Any) -> Tuple[Any, Any]:
    datasets = import_or_fail("datasets")
    ds = datasets.load_dataset(
        "parquet",
        data_files={"train": str(protocol.train_paths[seed]), "test": str(protocol.test_path)},
    )
    train_ds = ds["train"]
    test_ds = ds["test"]
    label_values = list(train_ds[protocol.label_column]) + list(test_ds[protocol.label_column])
    label_mapping = {label: idx for idx, label in enumerate(sorted(set(label_values)))}

    def preprocess(batch: Dict[str, List[Any]]) -> Dict[str, Any]:
        encoded = tokenizer(
            batch[protocol.text_column],
            truncation=True,
            max_length=protocol.max_length,
        )
        encoded["labels"] = [label_mapping[val] for val in batch[protocol.label_column]]
        return encoded

    remove_columns = list(train_ds.column_names)
    train_tokenized = train_ds.map(preprocess, batched=True, remove_columns=remove_columns, desc=f"tokenize-train-seed-{seed}")
    test_tokenized = test_ds.map(preprocess, batched=True, remove_columns=remove_columns, desc=f"tokenize-test-seed-{seed}")
    return train_tokenized, test_tokenized


def detect_lora_targets(model: Any) -> List[str]:
    candidates = ["q_lin", "k_lin", "v_lin", "out_lin"]
    present = []
    names = [name for name, _ in model.named_modules()]
    for candidate in candidates:
        if any(name.endswith(candidate) for name in names):
            present.append(candidate)
    if present:
        return present
    fallback = []
    for name in names:
        tail = name.rsplit(".", 1)[-1]
        if tail in {"query", "key", "value", "output", "q_proj", "k_proj", "v_proj", "o_proj"} and tail not in fallback:
            fallback.append(tail)
    if not fallback:
        raise RuntimeError("Could not infer LoRA target modules from model")
    return fallback


def build_model(method: str, model_name: str, num_labels: int) -> Any:
    transformers = import_or_fail("transformers")
    model = transformers.AutoModelForSequenceClassification.from_pretrained(
        model_name,
        num_labels=num_labels,
    )
    if method == "full_ft":
        return model
    peft = import_or_fail("peft")
    r_value = 2 if method == "lora_r2" else 8
    target_modules = detect_lora_targets(model)
    task_type = getattr(peft, "TaskType", None)
    lora_task = getattr(task_type, "SEQ_CLS", "SEQ_CLS") if task_type is not None else "SEQ_CLS"
    config = peft.LoraConfig(
        task_type=lora_task,
        r=r_value,
        lora_alpha=max(8, r_value * 2),
        lora_dropout=0.1,
        bias="none",
        target_modules=target_modules,
        modules_to_save=["pre_classifier", "classifier"],
    )
    return peft.get_peft_model(model, config)


def predictions_to_labels(pred_output: Any) -> List[int]:
    import numpy as np

    predictions = pred_output.predictions
    if isinstance(predictions, tuple):
        predictions = predictions[0]
    arr = np.asarray(predictions)
    if arr.ndim == 1:
        return arr.astype(int).tolist()
    return arr.argmax(axis=-1).astype(int).tolist()


def evaluate_predictions(true_labels: Sequence[int], pred_labels: Sequence[int]) -> Dict[str, float]:
    metrics: Dict[str, float] = {}
    sklearn_metrics = import_or_fail("sklearn.metrics")
    accuracy_score = getattr(sklearn_metrics, "accuracy_score")
    f1_score = getattr(sklearn_metrics, "f1_score")
    metrics["accuracy"] = float(accuracy_score(true_labels, pred_labels))
    metrics["f1_macro"] = float(f1_score(true_labels, pred_labels, average="macro"))
    return metrics


def pick_primary_metric(record: Dict[str, Any]) -> Tuple[Optional[str], Optional[float]]:
    keys = list(record.keys())
    preferred = [
        "test_accuracy",
        "eval_accuracy",
        "accuracy",
        "test_f1_macro",
        "eval_f1_macro",
        "f1_macro",
    ]
    key = pick_first_present(keys, preferred)
    if key is not None:
        value = record.get(key)
        return key, None if value is None else float(value)
    numeric_keys = [k for k, v in record.items() if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if not numeric_keys:
        return None, None
    chosen = sorted(numeric_keys)[0]
    return chosen, float(record[chosen])


def load_completed_run(run_dir: Path, expected_config_hash: str, expected_protocol_hash: str) -> Optional[Dict[str, Any]]:
    metrics_path = run_dir / "run_metrics.json"
    if not metrics_path.exists():
        return None
    try:
        payload = load_json(metrics_path)
    except Exception:
        return None
    if payload.get("status") != "completed":
        return None
    if payload.get("config_hash") != expected_config_hash:
        return None
    if payload.get("protocol_hash") != expected_protocol_hash:
        return None
    return payload


def save_run_error(run_dir: Path, payload: Dict[str, Any]) -> None:
    ensure_parent(run_dir / "run_error.json")
    write_json(run_dir / "run_error.json", payload)
    write_json(run_dir / "run_metrics.json", payload)


def train_one(protocol: Protocol, seed: int, method: str) -> Dict[str, Any]:
    transformers = import_or_fail("transformers")
    import torch

    set_global_seed(seed)
    run_name = f"{protocol.dataset}_shot{protocol.shot}_seed{seed}_{method}"
    run_dir = protocol.task_dir / "checkpoints" / run_name
    run_dir.mkdir(parents=True, exist_ok=True)
    split_hash = sha256_file(protocol.train_paths[seed])
    config_payload = {
        "dataset": protocol.dataset,
        "shot": protocol.shot,
        "seed": seed,
        "method": method,
        "model_name": protocol.model_name,
        "label_col": protocol.label_column,
        "text_col": protocol.text_column,
        "num_labels": protocol.num_labels,
        "batch_size": protocol.batch_size,
        "gradient_accumulation_steps": protocol.gradient_accumulation_steps,
        "max_length": protocol.max_length,
        "max_steps": protocol.max_steps,
        "num_train_epochs": protocol.num_train_epochs,
        "learning_rate": protocol.learning_rates[method],
        "fp16": bool(torch.cuda.is_available() and not torch.cuda.is_bf16_supported()),
        "bf16": bool(torch.cuda.is_available() and torch.cuda.is_bf16_supported()),
        "protocol_hash": protocol.protocol_hash,
    }
    config_hash = sha256_text(stable_json_dumps(config_payload))
    config_payload["config_hash"] = config_hash
    write_json(run_dir / "config.json", config_payload)

    completed = load_completed_run(run_dir, config_hash, protocol.protocol_hash)
    if completed is not None:
        safe_print(f"[resume] {run_name}: using completed metrics")
        return completed

    tokenizer = transformers.AutoTokenizer.from_pretrained(protocol.model_name, use_fast=True)
    train_ds, test_ds = load_data(protocol, seed, tokenizer)
    model = build_model(method, protocol.model_name, protocol.num_labels)

    data_collator = transformers.DataCollatorWithPadding(tokenizer=tokenizer)
    use_bf16 = bool(torch.cuda.is_available() and torch.cuda.is_bf16_supported())
    use_fp16 = bool(torch.cuda.is_available() and not use_bf16)
    args_kwargs = build_training_arguments_kwargs(
        protocol=protocol,
        output_dir=run_dir / "hf_output",
        seed=seed,
        learning_rate=protocol.learning_rates[method],
        use_fp16=use_fp16,
        use_bf16=use_bf16,
    )
    training_args = transformers.TrainingArguments(**args_kwargs)
    trainer = transformers.Trainer(
        model=model,
        args=training_args,
        train_dataset=train_ds,
        eval_dataset=test_ds,
        data_collator=data_collator,
    )

    safe_print(f"[train] {run_name}: starting")
    start_time = time.time()
    trainer.train()
    elapsed = time.time() - start_time
    safe_print(f"[train] {run_name}: finished in {elapsed:.1f}s")

    train_pred = trainer.predict(train_ds)
    test_pred = trainer.predict(test_ds)
    train_true = list(train_ds["labels"])
    test_true = list(test_ds["labels"])
    train_labels = predictions_to_labels(train_pred)
    test_labels = predictions_to_labels(test_pred)
    train_metrics = evaluate_predictions(train_true, train_labels)
    test_metrics = evaluate_predictions(test_true, test_labels)
    output = {
        "status": "completed",
        "dataset": protocol.dataset,
        "shot": protocol.shot,
        "seed": seed,
        "method": method,
        "model_name": protocol.model_name,
        "protocol_hash": protocol.protocol_hash,
        "config_hash": config_hash,
        "split_hash": split_hash,
        "run_name": run_name,
        "device": "cuda" if torch.cuda.is_available() else "cpu",
        "elapsed_seconds": elapsed,
        "train_samples": len(train_ds),
        "test_samples": len(test_ds),
        "train_accuracy": train_metrics["accuracy"],
        "train_f1_macro": train_metrics["f1_macro"],
        "test_accuracy": test_metrics["accuracy"],
        "test_f1_macro": test_metrics["f1_macro"],
        "train_test_gap_accuracy": train_metrics["accuracy"] - test_metrics["accuracy"],
        "train_test_gap_f1_macro": train_metrics["f1_macro"] - test_metrics["f1_macro"],
        "trainer_metrics": {
            "train": getattr(train_pred, "metrics", {}),
            "test": getattr(test_pred, "metrics", {}),
        },
        "available_metric_columns": [],
        "metric_family_columns": {},
        "error": None,
        "error_type": None,
    }
    available_metrics = sorted(
        key
        for key, value in output.items()
        if isinstance(value, (int, float)) and not isinstance(value, bool)
    )
    output["available_metric_columns"] = available_metrics
    output["metric_family_columns"] = metric_family_columns(available_metrics)
    primary_name, primary_value = pick_primary_metric(output)
    output["primary_metric_name"] = primary_name
    output["primary_metric"] = primary_value
    write_json(run_dir / "run_metrics.json", output)
    return output


def summarize_runs(protocol: Protocol, rows: Sequence[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    completed = [row for row in rows if row.get("status") == "completed"]
    methods = sorted({row.get("method") for row in rows})
    summary_rows: List[Dict[str, Any]] = []
    method_to_primary: Dict[str, Dict[str, Any]] = {}
    for method in methods:
        subset = [row for row in completed if row.get("method") == method]
        primary_names = [row.get("primary_metric_name") for row in subset if row.get("primary_metric_name")]
        primary_metric_name = primary_names[0] if primary_names else None
        primary_values = [float(row["primary_metric"]) for row in subset if row.get("primary_metric") is not None]
        gap_values = [float(row["train_test_gap_accuracy"]) for row in subset if row.get("train_test_gap_accuracy") is not None]
        primary_stats = numeric_summary(primary_values)
        gap_stats = numeric_summary(gap_values)
        row = {
            "method": method,
            "status": "completed" if len(subset) == len(protocol.seeds) else "partial_or_failed",
            "runs_completed": len(subset),
            "runs_expected": len(protocol.seeds),
            "primary_metric_name": primary_metric_name,
            "primary_metric_mean": primary_stats["mean"],
            "primary_metric_std": primary_stats["std"],
            "primary_metric_ci95_low": primary_stats["ci95_low"],
            "primary_metric_ci95_high": primary_stats["ci95_high"],
            "train_test_gap_accuracy_mean": gap_stats["mean"],
            "train_test_gap_accuracy_std": gap_stats["std"],
            "train_test_gap_accuracy_ci95_low": gap_stats["ci95_low"],
            "train_test_gap_accuracy_ci95_high": gap_stats["ci95_high"],
        }
        summary_rows.append(row)
        method_to_primary[method] = row

    paired_comparisons: List[Dict[str, Any]] = []
    baseline_method = "full_ft"
    for method in ["lora_r2", "lora_r8"]:
        left_rows = {row["seed"]: row for row in completed if row.get("method") == method}
        for other in [m for m in methods if m != method]:
            right_rows = {row["seed"]: row for row in completed if row.get("method") == other}
            common_seeds = sorted(set(left_rows) & set(right_rows))
            deltas = []
            metric_name = None
            for seed in common_seeds:
                left = left_rows[seed]
                right = right_rows[seed]
                metric_name = left.get("primary_metric_name") or right.get("primary_metric_name")
                if left.get("primary_metric") is not None and right.get("primary_metric") is not None:
                    deltas.append(float(left["primary_metric"]) - float(right["primary_metric"]))
            stats = numeric_summary(deltas)
            paired_comparisons.append(
                {
                    "left_method": method,
                    "right_method": other,
                    "primary_metric_name": metric_name,
                    "matched_seeds": common_seeds,
                    "delta_mean": stats["mean"],
                    "delta_std": stats["std"],
                    "delta_ci95_low": stats["ci95_low"],
                    "delta_ci95_high": stats["ci95_high"],
                }
            )

    conclusion: Dict[str, Any] = {"status": "insufficient_completed_runs"}
    if method_to_primary.get("lora_r2", {}).get("primary_metric_mean") is not None:
        r2 = float(method_to_primary["lora_r2"]["primary_metric_mean"])
        r8 = method_to_primary.get("lora_r8", {}).get("primary_metric_mean")
        baseline = method_to_primary.get(baseline_method, {}).get("primary_metric_mean")
        conclusion = {
            "status": "ok",
            "primary_metric_name": method_to_primary["lora_r2"].get("primary_metric_name"),
            "lora_r2_vs_lora_r8": None if r8 is None else ("better" if r2 > float(r8) else "worse_or_equal"),
            "lora_r2_vs_baseline": None if baseline is None else ("better" if r2 > float(baseline) else "worse_or_equal"),
        }
    results_payload = {
        "protocol": {
            "dataset": protocol.dataset,
            "shot": protocol.shot,
            "seeds": protocol.seeds,
            "methods": protocol.methods,
            "model_name": protocol.model_name,
            "task01_dir": str(protocol.task01_dir),
            "datasets_dir": str(protocol.datasets_dir),
            "test_path": str(protocol.test_path),
            "train_paths": {str(seed): str(path) for seed, path in protocol.train_paths.items()},
            "text_column": protocol.text_column,
            "label_column": protocol.label_column,
            "num_labels": protocol.num_labels,
            "max_length": protocol.max_length,
            "max_steps": protocol.max_steps,
            "num_train_epochs": protocol.num_train_epochs,
            "batch_size": protocol.batch_size,
            "gradient_accumulation_steps": protocol.gradient_accumulation_steps,
            "learning_rates": protocol.learning_rates,
            "project_root": str(protocol.project_root),
            "protocol_hash": protocol.protocol_hash,
            "environment": protocol.environment,
        },
        "seed_level_results": list(rows),
        "summary": summary_rows,
        "paired_comparisons": paired_comparisons,
        "conclusion": conclusion,
    }
    return summary_rows, results_payload


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    start = time.time()
    try:
        protocol = canonical_protocol_from_task01(task_dir)
        protocol_json = {
            "dataset": protocol.dataset,
            "shot": protocol.shot,
            "seeds": protocol.seeds,
            "methods": protocol.methods,
            "model_name": protocol.model_name,
            "task01_dir": str(protocol.task01_dir),
            "task_dir": str(protocol.task_dir),
            "project_root": str(protocol.project_root),
            "batch_size": protocol.batch_size,
            "gradient_accumulation_steps": protocol.gradient_accumulation_steps,
            "max_length": protocol.max_length,
            "max_steps": protocol.max_steps,
            "num_train_epochs": protocol.num_train_epochs,
            "learning_rates": protocol.learning_rates,
            "protocol_hash": protocol.protocol_hash,
            "schema_probe": probe_schema(protocol.train_paths[protocol.seeds[0]], protocol.test_path),
        }
        write_json(task_dir / "protocol.json", protocol_json)
        rows: List[Dict[str, Any]] = []
        failures = 0
        for seed in protocol.seeds:
            for method in protocol.methods:
                run_name = f"{protocol.dataset}_shot{protocol.shot}_seed{seed}_{method}"
                safe_print(f"[run] {run_name}")
                try:
                    row = train_one(protocol, seed, method)
                except Exception as exc:
                    failures += 1
                    split_hash = sha256_file(protocol.train_paths[seed]) if protocol.train_paths.get(seed) and protocol.train_paths[seed].exists() else None
                    error_payload = {
                        "status": "failed",
                        "dataset": protocol.dataset,
                        "shot": protocol.shot,
                        "seed": seed,
                        "method": method,
                        "model_name": protocol.model_name,
                        "protocol_hash": protocol.protocol_hash,
                        "config_hash": None,
                        "split_hash": split_hash,
                        "run_name": run_name,
                        "primary_metric_name": None,
                        "primary_metric": None,
                        "train_test_gap": None,
                        "available_metric_columns": [],
                        "metric_family_columns": {},
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                        "traceback": traceback.format_exc(),
                    }
                    save_run_error(task_dir / "checkpoints" / run_name, error_payload)
                    row = error_payload
                    safe_print(f"[error] {run_name}: {exc}")
                rows.append(row)

        for row in rows:
            primary_name, primary_value = pick_primary_metric(row)
            row["primary_metric_name"] = row.get("primary_metric_name") or primary_name
            row["primary_metric"] = row.get("primary_metric") if row.get("primary_metric") is not None else primary_value
            if row.get("available_metric_columns") is None:
                row["available_metric_columns"] = []
            if not row.get("metric_family_columns"):
                row["metric_family_columns"] = metric_family_columns(row.get("available_metric_columns", []))
            if row.get("train_test_gap") is None and row.get("train_test_gap_accuracy") is not None:
                row["train_test_gap"] = row.get("train_test_gap_accuracy")

        write_json(task_dir / "seed_metrics.json", rows)
        write_csv(task_dir / "seed_metrics.csv", rows)

        summary_rows, results_payload = summarize_runs(protocol, rows)
        write_json(task_dir / "summary_metrics.json", summary_rows)
        write_csv(task_dir / "summary_metrics.csv", summary_rows)
        results_payload["elapsed_seconds_total"] = time.time() - start
        results_payload["status"] = "completed" if failures == 0 and all(row.get("status") == "completed" for row in rows) else "partial_or_failed"
        results_payload["failure_count"] = failures
        write_json(task_dir / "results.json", results_payload)
        safe_print(f"[done] wrote {task_dir / 'results.json'}")
        return 0 if failures == 0 else 1
    except Exception as exc:
        payload = {
            "status": "failed",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
            "python_executable": sys.executable,
            "python_version": sys.version.split()[0],
            "packages": package_versions(["transformers", "datasets", "accelerate", "peft", "torch", "numpy", "pandas", "scikit-learn"]),
        }
        write_json(task_dir / "results.json", payload)
        safe_print(f"[fatal] {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())