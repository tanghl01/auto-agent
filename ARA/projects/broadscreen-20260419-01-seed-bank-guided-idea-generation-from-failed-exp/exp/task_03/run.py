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
import importlib
import importlib.metadata as importlib_metadata
import json
import math
import os
import random
import sys
import time
import traceback
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def detect_package_version(name: str) -> Optional[str]:
    try:
        return importlib_metadata.version(name)
    except importlib_metadata.PackageNotFoundError:
        return None


def import_optional(module_name: str) -> Optional[Any]:
    try:
        return importlib.import_module(module_name)
    except Exception:
        return None


def project_root() -> Path:
    return Path(__file__).resolve().parent


def candidate_paths(root: Path, name: str) -> List[Path]:
    candidates = [
        root / name,
        root.parent / "task_02" / name,
        root.parent / "task_01" / name,
        root.parent.parent / name,
    ]
    seen = set()
    unique = []
    for path in candidates:
        resolved = str(path)
        if resolved not in seen:
            unique.append(path)
            seen.add(resolved)
    return unique


def first_existing(paths: Sequence[Path]) -> Optional[Path]:
    for path in paths:
        if path.exists():
            return path
    return None


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, raw_line in enumerate(handle, start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON in {path} at line {line_number}: {exc}") from exc
            if isinstance(obj, dict):
                rows.append(obj)
    return rows


def schema_summary(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    key_counts: Counter[str] = Counter()
    value_type_examples: Dict[str, str] = {}
    for row in rows:
        for key, value in row.items():
            key_counts[key] += 1
            if key not in value_type_examples:
                value_type_examples[key] = type(value).__name__
    return {
        "num_rows": len(rows),
        "keys": sorted(key_counts),
        "key_non_null_counts": {k: key_counts[k] for k in sorted(key_counts)},
        "value_type_examples": value_type_examples,
    }


def choose_label_field(rows: Sequence[Dict[str, Any]]) -> Optional[str]:
    candidates = [
        "mechanism_label",
        "label",
        "mechanism",
        "gold_mechanism",
        "target",
    ]
    keys = set()
    for row in rows[:100]:
        keys.update(row.keys())
    for candidate in candidates:
        if candidate in keys:
            return candidate
    return None


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return " ".join(value.split())
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, list):
        parts = [clean_text(item) for item in value]
        return " ".join(part for part in parts if part)
    if isinstance(value, dict):
        parts = [f"{k}: {clean_text(v)}" for k, v in value.items() if clean_text(v)]
        return " ".join(parts)
    return ""


def build_text(record: Dict[str, Any]) -> str:
    preferred_fields = [
        "snippet",
        "snippet_context",
        "topic_hint",
        "anchor_title",
        "paper_title",
        "title",
        "abstract",
        "summary",
        "description",
        "task_domain_tags",
        "negative_cues",
        "nearby_success_references",
    ]
    pieces: List[str] = []
    for field in preferred_fields:
        if field in record:
            text = clean_text(record.get(field))
            if text:
                pieces.append(f"{field}: {text}")
    if not pieces:
        for key, value in record.items():
            text = clean_text(value)
            if text:
                pieces.append(f"{key}: {text}")
    combined = "\n".join(pieces).strip()
    return combined[:8000]


def normalize_label(value: Any) -> Optional[str]:
    text = clean_text(value).strip()
    return text if text else None


def stratified_split_indices(labels: Sequence[int], test_size: float, seed: int) -> Tuple[List[int], List[int]]:
    rng = random.Random(seed)
    by_label: Dict[int, List[int]] = {}
    for idx, label in enumerate(labels):
        by_label.setdefault(label, []).append(idx)
    train_indices: List[int] = []
    eval_indices: List[int] = []
    for label_indices in by_label.values():
        shuffled = label_indices[:]
        rng.shuffle(shuffled)
        if len(shuffled) == 1:
            train_indices.extend(shuffled)
            continue
        n_eval = max(1, int(round(len(shuffled) * test_size)))
        n_eval = min(n_eval, len(shuffled) - 1)
        eval_indices.extend(shuffled[:n_eval])
        train_indices.extend(shuffled[n_eval:])
    rng.shuffle(train_indices)
    rng.shuffle(eval_indices)
    return train_indices, eval_indices


def keyword_baseline_predict(texts: Sequence[str], label_names: Sequence[str]) -> List[int]:
    labels_lower = [label.lower() for label in label_names]
    predictions: List[int] = []
    for text in texts:
        text_lower = text.lower()
        score_by_idx = []
        for idx, label in enumerate(labels_lower):
            variants = [label] + [part.strip() for part in label.replace("/", " ").replace("-", " ").split() if part.strip()]
            score = 0
            for variant in variants:
                if len(variant) >= 3 and variant in text_lower:
                    score += len(variant)
            score_by_idx.append((score, idx))
        score_by_idx.sort(reverse=True)
        predictions.append(score_by_idx[0][1] if score_by_idx and score_by_idx[0][0] > 0 else 0)
    return predictions


def compute_metrics_from_predictions(
    y_true: Sequence[int],
    y_pred: Sequence[int],
    label_names: Sequence[str],
) -> Dict[str, Any]:
    from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

    precision, recall, f1, support = precision_recall_fscore_support(
        y_true,
        y_pred,
        labels=list(range(len(label_names))),
        zero_division=0,
    )
    macro_precision = float(sum(float(x) for x in precision) / len(precision)) if len(precision) else 0.0
    macro_recall = float(sum(float(x) for x in recall) / len(recall)) if len(recall) else 0.0
    macro_f1 = float(sum(float(x) for x in f1) / len(f1)) if len(f1) else 0.0
    accuracy = float(sum(int(a == b) for a, b in zip(y_true, y_pred)) / len(y_true)) if y_true else 0.0
    per_class = {}
    for idx, label in enumerate(label_names):
        per_class[label] = {
            "precision": float(precision[idx]),
            "recall": float(recall[idx]),
            "f1": float(f1[idx]),
            "support": int(support[idx]),
        }
    matrix = confusion_matrix(y_true, y_pred, labels=list(range(len(label_names))))
    return {
        "accuracy": accuracy,
        "macro_precision": macro_precision,
        "macro_recall": macro_recall,
        "macro_f1": macro_f1,
        "per_class": per_class,
        "confusion_matrix": [[int(value) for value in row] for row in matrix.tolist()],
        "labels": list(label_names),
    }


def build_training_arguments(transformers_module: Any, output_dir: Path, use_fp16: bool, use_bf16: bool) -> Any:
    TrainingArguments = transformers_module.TrainingArguments
    params = inspect.signature(TrainingArguments.__init__).parameters
    kwargs: Dict[str, Any] = {
        "output_dir": str(output_dir),
        "per_device_train_batch_size": 8,
        "per_device_eval_batch_size": 16,
        "num_train_epochs": 4.0,
        "learning_rate": 5e-5,
        "weight_decay": 0.01,
        "gradient_accumulation_steps": 1,
        "warmup_ratio": 0.1,
        "logging_steps": 10,
        "save_strategy": "epoch",
        "report_to": "none",
        "seed": 42,
        "dataloader_num_workers": 0,
        "disable_tqdm": False,
        "load_best_model_at_end": True,
        "metric_for_best_model": "macro_f1",
        "greater_is_better": True,
        "save_total_limit": 2,
        "max_steps": 300,
        "remove_unused_columns": True,
        "do_train": True,
        "do_eval": True,
    }
    if "eval_strategy" in params:
        kwargs["eval_strategy"] = "epoch"
    elif "evaluation_strategy" in params:
        kwargs["evaluation_strategy"] = "epoch"
    if "fp16" in params:
        kwargs["fp16"] = bool(use_fp16)
    if "bf16" in params:
        kwargs["bf16"] = bool(use_bf16)
    if "logging_dir" in params:
        kwargs["logging_dir"] = str(output_dir / "logs")
    if "optim" in params:
        kwargs["optim"] = "adamw_torch"
    filtered = {k: v for k, v in kwargs.items() if k in params}
    return TrainingArguments(**filtered)


def train_classifier(
    train_rows: Sequence[Dict[str, Any]],
    eval_rows: Sequence[Dict[str, Any]],
    label_field: str,
    output_dir: Path,
    model_name: str,
) -> Tuple[Optional[Any], Dict[str, Any], Optional[List[int]], Dict[str, Any]]:
    transformers_module = import_optional("transformers")
    datasets_module = import_optional("datasets")
    torch_module = import_optional("torch")
    peft_module = import_optional("peft")
    if transformers_module is None or datasets_module is None or torch_module is None:
        missing = [
            name
            for name, module in [
                ("transformers", transformers_module),
                ("datasets", datasets_module),
                ("torch", torch_module),
            ]
            if module is None
        ]
        raise RuntimeError(f"Missing required training packages: {', '.join(missing)}")

    from datasets import Dataset
    from sklearn.metrics import precision_recall_fscore_support
    import numpy as np
    from transformers import (
        AutoModelForSequenceClassification,
        AutoTokenizer,
        DataCollatorWithPadding,
        Trainer,
    )

    label_names = sorted({normalize_label(row[label_field]) for row in list(train_rows) + list(eval_rows) if normalize_label(row.get(label_field))})
    label_to_id = {label: idx for idx, label in enumerate(label_names)}
    id_to_label = {idx: label for label, idx in label_to_id.items()}

    def convert(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
        converted = []
        for idx, row in enumerate(rows):
            label = normalize_label(row.get(label_field))
            if label is None:
                continue
            text = build_text(row)
            if not text:
                continue
            converted.append(
                {
                    "id": clean_text(row.get("failure_id") or row.get("problem_id") or idx),
                    "text": text,
                    "label": label_to_id[label],
                }
            )
        return converted

    train_records = convert(train_rows)
    eval_records = convert(eval_rows)
    if not train_records or not eval_records:
        raise RuntimeError("Training or evaluation split has no usable text-label pairs after schema inspection.")

    tokenizer = AutoTokenizer.from_pretrained(model_name)

    max_length = 256

    def tokenize_batch(batch: Dict[str, List[Any]]) -> Dict[str, Any]:
        return tokenizer(batch["text"], truncation=True, max_length=max_length)

    train_dataset = Dataset.from_list(train_records).map(tokenize_batch, batched=True)
    eval_dataset = Dataset.from_list(eval_records).map(tokenize_batch, batched=True)

    model_kwargs = {
        "num_labels": len(label_names),
        "id2label": id_to_label,
        "label2id": label_to_id,
    }
    model = AutoModelForSequenceClassification.from_pretrained(model_name, **model_kwargs)

    peft_applied = False
    if peft_module is not None:
        try:
            from peft import LoraConfig, TaskType, get_peft_model

            target_modules = []
            model_type = getattr(model.config, "model_type", "")
            if model_type == "distilbert":
                target_modules = ["q_lin", "k_lin", "v_lin"]
            elif model_type == "bert":
                target_modules = ["query", "key", "value"]
            if target_modules:
                lora_config = LoraConfig(
                    task_type=TaskType.SEQ_CLS,
                    r=8,
                    lora_alpha=16,
                    lora_dropout=0.1,
                    target_modules=target_modules,
                    bias="none",
                )
                model = get_peft_model(model, lora_config)
                peft_applied = True
        except Exception as exc:
            safe_print(f"LoRA setup skipped: {exc}")

    use_cuda = bool(torch_module.cuda.is_available())
    use_bf16 = bool(use_cuda and torch_module.cuda.is_bf16_supported())
    use_fp16 = bool(use_cuda and not use_bf16)
    training_args = build_training_arguments(transformers_module, output_dir, use_fp16=use_fp16, use_bf16=use_bf16)

    def trainer_metrics(eval_pred: Any) -> Dict[str, float]:
        logits, labels = eval_pred
        predictions = np.argmax(logits, axis=-1)
        precision, recall, f1, _ = precision_recall_fscore_support(
            labels,
            predictions,
            labels=list(range(len(label_names))),
            zero_division=0,
        )
        return {
            "accuracy": float(np.mean(predictions == labels)),
            "macro_precision": float(np.mean(precision)),
            "macro_recall": float(np.mean(recall)),
            "macro_f1": float(np.mean(f1)),
        }

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_dataset,
        eval_dataset=eval_dataset,
        tokenizer=tokenizer,
        data_collator=DataCollatorWithPadding(tokenizer=tokenizer),
        compute_metrics=trainer_metrics,
    )

    trainer.train()
    eval_output = trainer.predict(eval_dataset)
    eval_predictions = np.argmax(eval_output.predictions, axis=-1).tolist()
    metrics = compute_metrics_from_predictions(eval_output.label_ids.tolist(), eval_predictions, label_names)
    trainer.save_model(str(output_dir))
    tokenizer.save_pretrained(str(output_dir))
    training_metadata = {
        "model_name": model_name,
        "num_labels": len(label_names),
        "max_length": max_length,
        "peft_applied": peft_applied,
        "train_size": len(train_records),
        "eval_size": len(eval_records),
        "use_cuda": use_cuda,
        "use_fp16": use_fp16,
        "use_bf16": use_bf16,
    }
    return trainer, metrics, eval_predictions, training_metadata


def predict_with_trainer(
    trainer: Any,
    rows: Sequence[Dict[str, Any]],
    label_names: Sequence[str],
) -> List[Dict[str, Any]]:
    from datasets import Dataset
    import numpy as np

    prepared = []
    for idx, row in enumerate(rows):
        text = build_text(row)
        if not text:
            continue
        prepared.append(
            {
                "id": clean_text(row.get("failure_id") or row.get("problem_id") or idx),
                "text": text,
                "source_type": clean_text(row.get("source_type") or ("problem" if "problem_id" in row else "failure")),
                "topic_hint": clean_text(row.get("topic_hint") or row.get("topic")),
            }
        )
    if not prepared:
        return []
    dataset = Dataset.from_list(prepared)
    predictions = trainer.predict(dataset.map(lambda batch: trainer.tokenizer(batch["text"], truncation=True, max_length=256), batched=True))
    pred_ids = np.argmax(predictions.predictions, axis=-1).tolist()
    rows_out = []
    for record, pred_id, logits in zip(prepared, pred_ids, predictions.predictions.tolist()):
        scores = softmax(logits)
        rows_out.append(
            {
                "id": record["id"],
                "source_type": record["source_type"],
                "topic_hint": record["topic_hint"],
                "predicted_mechanism": label_names[pred_id],
                "confidence": float(max(scores)),
                "class_probabilities": {label_names[i]: float(scores[i]) for i in range(len(label_names))},
            }
        )
    return rows_out


def softmax(logits: Sequence[float]) -> List[float]:
    if not logits:
        return []
    max_logit = max(logits)
    exps = [math.exp(x - max_logit) for x in logits]
    denom = sum(exps)
    if denom <= 0:
        return [0.0 for _ in exps]
    return [x / denom for x in exps]


def main() -> int:
    start_time = time.time()
    root = project_root()
    results_path = root / "results.json"
    eval_metrics_path = root / "eval_metrics.json"
    predictions_path = root / "predicted_mechanisms.jsonl"
    checkpoint_dir = root / "fine_tuned_classifier"

    package_versions = {
        name: detect_package_version(name)
        for name in ["numpy", "pandas", "scikit-learn", "torch", "transformers", "datasets", "accelerate", "peft"]
    }

    dataset_path = first_existing(candidate_paths(root, "mechanism_label_dataset.jsonl"))
    failures_path = first_existing(candidate_paths(root, "failures_raw.jsonl"))
    problems_path = first_existing(candidate_paths(root, "problems.jsonl"))

    safe_print(f"Project root: {root}")
    safe_print(f"Dataset path: {dataset_path}")

    base_results: Dict[str, Any] = {
        "status": "started",
        "project_root": str(root),
        "dataset_path": str(dataset_path) if dataset_path else None,
        "failures_path": str(failures_path) if failures_path else None,
        "problems_path": str(problems_path) if problems_path else None,
        "package_versions": package_versions,
        "artifacts": {
            "checkpoint_dir": str(checkpoint_dir.relative_to(root)),
            "eval_metrics_json": eval_metrics_path.name,
            "predicted_mechanisms_jsonl": predictions_path.name,
        },
    }

    try:
        if dataset_path is None:
            raise FileNotFoundError("Could not find mechanism_label_dataset.jsonl in the task directory or expected sibling task directories.")

        dataset_rows = load_jsonl(dataset_path)
        base_results["dataset_schema"] = schema_summary(dataset_rows)
        if not dataset_rows:
            raise ValueError(f"{dataset_path.name} exists but contains no labeled rows. Training cannot proceed without supervision.")

        label_field = choose_label_field(dataset_rows)
        if not label_field:
            raise ValueError("Could not find a mechanism label field after inspecting the dataset schema.")

        usable_rows = []
        for row in dataset_rows:
            label = normalize_label(row.get(label_field))
            text = build_text(row)
            if label and text:
                usable_rows.append(row)
        if not usable_rows:
            raise ValueError("No usable training rows remain after requiring both a non-empty label and a non-empty text representation.")

        if len(usable_rows) > 10000:
            usable_rows = usable_rows[:10000]

        label_names = sorted({normalize_label(row[label_field]) for row in usable_rows if normalize_label(row.get(label_field))})
        label_to_id = {label: idx for idx, label in enumerate(label_names)}
        labels_numeric = [label_to_id[normalize_label(row[label_field])] for row in usable_rows]
        train_indices, eval_indices = stratified_split_indices(labels_numeric, test_size=0.2, seed=42)
        if not eval_indices:
            raise ValueError("Unable to create a non-empty evaluation split from the available labels.")

        train_rows = [usable_rows[i] for i in train_indices]
        eval_rows = [usable_rows[i] for i in eval_indices]
        eval_texts = [build_text(row) for row in eval_rows]
        eval_true = [label_to_id[normalize_label(row[label_field])] for row in eval_rows]

        baseline_predictions = keyword_baseline_predict(eval_texts, label_names)
        baseline_metrics = compute_metrics_from_predictions(eval_true, baseline_predictions, label_names)
        safe_print(f"Rule baseline macro F1: {baseline_metrics['macro_f1']:.4f}")

        model_name = os.environ.get("MODEL_NAME", "distilbert-base-uncased")
        trainer = None
        eval_metrics = baseline_metrics
        training_metadata: Dict[str, Any] = {}
        trained = False
        train_error: Optional[str] = None

        try:
            trainer, eval_metrics, _, training_metadata = train_classifier(
                train_rows=train_rows,
                eval_rows=eval_rows,
                label_field=label_field,
                output_dir=checkpoint_dir,
                model_name=model_name,
            )
            trained = True
        except Exception as exc:
            train_error = f"{type(exc).__name__}: {exc}"
            safe_print(f"Training failed, keeping baseline-only outputs: {train_error}")

        prediction_rows: List[Dict[str, Any]] = []
        failures_rows = load_jsonl(failures_path) if failures_path and failures_path.exists() else []
        problems_rows = load_jsonl(problems_path) if problems_path and problems_path.exists() else []

        if trained and trainer is not None:
            prediction_rows.extend(predict_with_trainer(trainer, failures_rows, label_names))
            prediction_rows.extend(predict_with_trainer(trainer, problems_rows, label_names))
            for row, pred_id in zip(eval_rows, keyword_baseline_predict([build_text(r) for r in eval_rows], label_names)):
                _ = pred_id
        else:
            combined = []
            for row in failures_rows + problems_rows:
                text = build_text(row)
                if not text:
                    continue
                pred_id = keyword_baseline_predict([text], label_names)[0]
                combined.append(
                    {
                        "id": clean_text(row.get("failure_id") or row.get("problem_id")),
                        "source_type": clean_text(row.get("source_type") or ("problem" if "problem_id" in row else "failure")),
                        "topic_hint": clean_text(row.get("topic_hint") or row.get("topic")),
                        "predicted_mechanism": label_names[pred_id],
                        "confidence": None,
                        "class_probabilities": None,
                    }
                )
            prediction_rows = combined

        write_jsonl(predictions_path, prediction_rows)

        eval_payload = {
            "status": "ok" if trained else "degraded",
            "model_name": model_name,
            "trained_model_used": trained,
            "training_error": train_error,
            "baseline_rule_metrics": baseline_metrics,
            "selected_metrics": eval_metrics,
            "training_metadata": training_metadata,
            "dataset_summary": {
                "label_field": label_field,
                "num_usable_rows": len(usable_rows),
                "num_train_rows": len(train_rows),
                "num_eval_rows": len(eval_rows),
                "labels": label_names,
                "label_counts": dict(Counter(normalize_label(row[label_field]) for row in usable_rows)),
            },
        }
        write_json(eval_metrics_path, eval_payload)

        result_status = "ok" if trained else "degraded"
        improvement = float(eval_metrics.get("macro_f1", 0.0) - baseline_metrics.get("macro_f1", 0.0))
        results = {
            **base_results,
            "status": result_status,
            "model_name": model_name,
            "trained_model_used": trained,
            "training_error": train_error,
            "baseline_macro_f1": baseline_metrics.get("macro_f1"),
            "eval_macro_f1": eval_metrics.get("macro_f1"),
            "macro_f1_improvement_over_rule_baseline": improvement,
            "success_criteria": {
                "target_macro_f1": 0.60,
                "meets_target_macro_f1": bool(eval_metrics.get("macro_f1", 0.0) >= 0.60),
                "beats_rule_baseline": bool(improvement > 0.0),
            },
            "elapsed_seconds": round(time.time() - start_time, 3),
            "prediction_count": len(prediction_rows),
        }
        if trained and eval_metrics.get("macro_f1", 0.0) < baseline_metrics.get("macro_f1", 0.0) - 0.05:
            research_seed = {
                "title": "Fine-tuned mechanism classifier underperforms a simple lexical rule baseline",
                "summary": "The learned classifier failed to beat a label-name keyword baseline on the held-out mechanism split, suggesting the labels may be highly lexicalized or the text construction is discarding discriminative structure.",
                "seed_type": "broken_assumption",
                "trigger": {
                    "baseline_macro_f1": baseline_metrics.get("macro_f1"),
                    "model_macro_f1": eval_metrics.get("macro_f1"),
                    "improvement": improvement,
                },
                "follow_up_questions": [
                    "Are mechanism labels explicitly mentioned in topic hints or snippets often enough that a lexical baseline dominates?",
                    "Does removing topic_hint from the text input reduce leakage and improve generalization?",
                    "Would pairwise retrieval plus reranking outperform direct classification on this dataset size?"
                ],
                "tags": ["mechanism-classification", "lexical-leakage", "baseline-dominance"],
                "confidence": 0.76,
                "evidence_paths": [eval_metrics_path.name, predictions_path.name],
            }
            results["research_seed"] = research_seed
            write_json(root / "research_seed.json", research_seed)

        write_json(results_path, results)
        safe_print(json.dumps({"status": results["status"], "eval_macro_f1": results.get("eval_macro_f1")}, ensure_ascii=False))
        return 0

    except Exception as exc:
        error_payload = {
            **base_results,
            "status": "error",
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(),
            "elapsed_seconds": round(time.time() - start_time, 3),
        }
        write_json(eval_metrics_path, {"status": "error", "error": error_payload["error"]})
        write_json(results_path, error_payload)
        write_jsonl(predictions_path, [])
        safe_print(json.dumps({"status": "error", "error": error_payload["error"]}, ensure_ascii=False))
        return 0


if __name__ == "__main__":
    sys.exit(main())