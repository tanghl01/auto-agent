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

import gc
import importlib
import importlib.metadata as importlib_metadata
import inspect
import json
import math
import os
import random
import re
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
        try:
            sys.stdout.flush()
        except BrokenPipeError:
            pass
    except BrokenPipeError:
        pass


def json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            return str(value)
    return str(value)


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=True, default=json_default)


def ensure_package(name: str):
    try:
        return importlib.import_module(name)
    except Exception as exc:
        raise RuntimeError(f"Required package '{name}' is not available: {exc}") from exc


def get_version(name: str) -> Optional[str]:
    try:
        return importlib_metadata.version(name)
    except importlib_metadata.PackageNotFoundError:
        return None


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def find_first_existing(paths: Sequence[Path]) -> Optional[Path]:
    for path in paths:
        if path.exists():
            return path
    return None


def infer_output_path_candidates(root: Path) -> Dict[str, List[Path]]:
    task02 = root / "task_02"
    task01 = root / "task_01"
    return {
        "gsm8k": [task02 / "data" / "gsm8k_500.json"],
        "syllogisms": [task02 / "data" / "syllogisms_300.json"],
        "sat": [task02 / "data" / "sat_200.json"],
        "fewshot": [task02 / "data" / "fewshot_examples.json"],
        "models_config": [task01 / "models_config.json"],
    }


def extract_available_columns(records: Sequence[Dict[str, Any]]) -> Dict[str, List[str]]:
    keys = sorted({key for record in records for key in record.keys()})
    families: Dict[str, List[str]] = {}
    for prefix in ["risk_at_cov_", "coverage_", "threshold_", "delta_"]:
        matches = sorted([key for key in keys if key.startswith(prefix)])
        if matches:
            families[prefix] = matches
    return {"all": keys, "families": families}


def pick_logical_dataset(candidates: Dict[str, Path]) -> Tuple[str, Path]:
    for name in ["syllogisms", "sat"]:
        path = candidates.get(name)
        if path and path.exists():
            return name, path
    raise FileNotFoundError("Could not find a logical evaluation dataset among syllogisms or sat artifacts.")


def sanitize_model_slug(model_name: str) -> str:
    return model_name.replace("/", "__").replace("-", "_")


def build_prompt_examples(prompt_examples: List[Dict[str, Any]], style: str) -> str:
    blocks: List[str] = []
    for example in prompt_examples:
        question = normalize_space(str(example.get("question", "")))
        reasoning = str(example.get("reasoning", "")).strip()
        answer = str(example.get("answer", "")).strip()
        if style == "direct":
            blocks.append(f"Q: {question}\nA: {answer}")
        else:
            blocks.append(f"Q: {question}\nA: {reasoning}\nFinal answer: {answer}")
    return "\n\n".join(blocks).strip()


def build_prompt(question: str, style: str, fewshot: Dict[str, List[Dict[str, Any]]]) -> str:
    if style not in fewshot:
        raise KeyError(f"Missing prompt template '{style}' in few-shot examples.")
    intro_by_style = {
        "direct": "Answer the question directly. Give only the final answer.",
        "verbose_cot": "Solve the problem with clear step-by-step reasoning, then give the final answer.",
        "compressed_cot": "Solve the problem with concise compressed reasoning, then give the final answer.",
    }
    example_block = build_prompt_examples(fewshot[style], style)
    suffix_by_style = {
        "direct": f"Q: {question}\nA:",
        "verbose_cot": f"Q: {question}\nA: Let's think step by step.",
        "compressed_cot": f"Q: {question}\nA:",
    }
    return "\n\n".join(
        part
        for part in [
            intro_by_style.get(style, ""),
            example_block,
            suffix_by_style[style],
        ]
        if part
    )


def normalize_numeric_string(text: str) -> Optional[str]:
    if text is None:
        return None
    cleaned = str(text).strip().replace(",", "").replace("$", "")
    matches = re.findall(r"-?\d+(?:\.\d+)?", cleaned)
    if not matches:
        return None
    try:
        value = float(matches[-1])
        if math.isfinite(value) and abs(value - round(value)) < 1e-9:
            return str(int(round(value)))
        return str(value)
    except Exception:
        return matches[-1]


def extract_yes_no(text: str) -> Optional[str]:
    lowered = f" {text.lower()} "
    if " yes " in lowered:
        return "yes"
    if " no " in lowered:
        return "no"
    return None


def extract_final_answer(text: str, dataset_name: str) -> str:
    raw = text.strip()
    if not raw:
        return ""
    patterns = [
        r"final answer\s*[:\-]\s*(.+)",
        r"answer\s*[:\-]\s*(.+)",
        r"therefore[, ]+(.+)",
        r"therefore the answer is\s+(.+)",
    ]
    candidate = None
    for pattern in patterns:
        match = re.search(pattern, raw, flags=re.IGNORECASE | re.DOTALL)
        if match:
            candidate = match.group(1).strip()
            break
    if candidate is None:
        lines = [line.strip() for line in raw.splitlines() if line.strip()]
        candidate = lines[-1] if lines else raw
    if dataset_name == "gsm8k":
        numeric = normalize_numeric_string(candidate)
        if numeric is not None:
            return numeric
        numeric = normalize_numeric_string(raw)
        return numeric or normalize_space(candidate)
    yes_no = extract_yes_no(candidate)
    if yes_no is not None:
        return yes_no
    yes_no = extract_yes_no(raw)
    if yes_no is not None:
        return yes_no
    return normalize_space(candidate)


def normalize_gold_answer(answer: Any, dataset_name: str) -> str:
    text = str(answer).strip()
    if dataset_name == "gsm8k":
        return normalize_numeric_string(text) or normalize_space(text)
    yes_no = extract_yes_no(text)
    if yes_no is not None:
        return yes_no
    lowered = normalize_space(text).lower()
    if lowered in {"true", "valid"}:
        return "yes"
    if lowered in {"false", "invalid"}:
        return "no"
    return lowered


def majority_vote(predictions: Sequence[str]) -> Tuple[str, Dict[str, int]]:
    filtered = [prediction for prediction in predictions if prediction != ""]
    if not filtered:
        return "", {}
    counts = Counter(filtered)
    top = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[0][0]
    return top, dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def inspect_runtime() -> Dict[str, Any]:
    runtime: Dict[str, Any] = {
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
        "packages": {},
        "api_signatures": {},
    }
    for pkg_name in ["transformers", "datasets", "accelerate", "peft", "torch", "numpy", "pandas"]:
        runtime["packages"][pkg_name] = get_version(pkg_name)
    if runtime["packages"].get("transformers"):
        transformers = ensure_package("transformers")
        runtime["api_signatures"]["AutoModelForCausalLM.from_pretrained"] = str(
            inspect.signature(transformers.AutoModelForCausalLM.from_pretrained)
        )
        runtime["api_signatures"]["AutoTokenizer.from_pretrained"] = str(
            inspect.signature(transformers.AutoTokenizer.from_pretrained)
        )
    return runtime


def load_artifacts(project_root: Path) -> Dict[str, Any]:
    candidates = infer_output_path_candidates(project_root)
    resolved: Dict[str, Path] = {}
    for name, path_list in candidates.items():
        path = find_first_existing(path_list)
        if path is None:
            if name in {"gsm8k", "fewshot", "models_config"}:
                raise FileNotFoundError(f"Required artifact '{name}' was not found in: {path_list}")
            continue
        resolved[name] = path
    logical_name, logical_path = pick_logical_dataset(resolved)
    gsm8k_records = load_json(resolved["gsm8k"])
    logical_records = load_json(logical_path)
    fewshot_records = load_json(resolved["fewshot"])
    model_config = load_json(resolved["models_config"])
    schemas = {
        "gsm8k": extract_available_columns(gsm8k_records),
        logical_name: extract_available_columns(logical_records),
        "fewshot": {
            "all": sorted(fewshot_records.keys()),
            "families": {},
        },
    }
    return {
        "paths": resolved,
        "logical_name": logical_name,
        "gsm8k_records": gsm8k_records,
        "logical_records": logical_records,
        "fewshot": fewshot_records,
        "model_config": model_config,
        "schemas": schemas,
    }


def select_records(records: Sequence[Dict[str, Any]], max_items: int) -> List[Dict[str, Any]]:
    return list(records[: min(max_items, len(records))])


def load_model(model_name: str, cache_dir: Path):
    torch = ensure_package("torch")
    transformers = ensure_package("transformers")
    AutoTokenizer = transformers.AutoTokenizer
    AutoModelForCausalLM = transformers.AutoModelForCausalLM

    tokenizer = AutoTokenizer.from_pretrained(model_name, cache_dir=str(cache_dir), trust_remote_code=False)
    if tokenizer.pad_token_id is None:
        if tokenizer.eos_token_id is not None:
            tokenizer.pad_token = tokenizer.eos_token
        else:
            tokenizer.add_special_tokens({"pad_token": "<|pad|>"})

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model_kwargs: Dict[str, Any] = {"cache_dir": str(cache_dir), "trust_remote_code": False}
    signature = inspect.signature(AutoModelForCausalLM.from_pretrained)
    if "low_cpu_mem_usage" in signature.parameters:
        model_kwargs["low_cpu_mem_usage"] = True
    if "torch_dtype" in signature.parameters:
        model_kwargs["torch_dtype"] = torch.float16 if device == "cuda" else torch.float32
    if "device_map" in signature.parameters and device == "cuda":
        model_kwargs["device_map"] = "auto"

    model = AutoModelForCausalLM.from_pretrained(model_name, **model_kwargs)
    if device == "cpu":
        model = model.to(device)
    if getattr(model, "config", None) is not None and getattr(model.config, "pad_token_id", None) is None:
        model.config.pad_token_id = tokenizer.pad_token_id
    if getattr(model, "config", None) is not None and tokenizer.eos_token_id is not None:
        model.config.eos_token_id = tokenizer.eos_token_id
    model.eval()
    return model, tokenizer, device


def safe_to_device(tensor_map: Dict[str, Any], device: str) -> Dict[str, Any]:
    if device != "cuda":
        return tensor_map
    return {key: value.to(device) for key, value in tensor_map.items()}


def generate_one(
    model: Any,
    tokenizer: Any,
    device: str,
    prompt: str,
    max_new_tokens: int,
    do_sample: bool,
    temperature: float,
    top_p: float,
) -> Dict[str, Any]:
    torch = ensure_package("torch")
    encoded = tokenizer(prompt, return_tensors="pt", truncation=True, max_length=1024)
    encoded = safe_to_device(encoded, device)
    input_tokens = int(encoded["input_ids"].shape[1])
    generation_kwargs: Dict[str, Any] = {
        "max_new_tokens": int(max_new_tokens),
        "do_sample": bool(do_sample),
        "pad_token_id": tokenizer.pad_token_id,
    }
    if tokenizer.eos_token_id is not None:
        generation_kwargs["eos_token_id"] = tokenizer.eos_token_id
    if do_sample:
        generation_kwargs["temperature"] = float(temperature)
        generation_kwargs["top_p"] = float(top_p)
    else:
        generation_kwargs["temperature"] = None
        generation_kwargs["top_p"] = None
    cleaned_kwargs = {k: v for k, v in generation_kwargs.items() if v is not None}
    with torch.no_grad():
        output = model.generate(**encoded, **cleaned_kwargs)
    generated_ids = output[0][input_tokens:]
    generated_text = tokenizer.decode(generated_ids, skip_special_tokens=True)
    output_tokens = int(generated_ids.shape[0])
    return {
        "prompt": prompt,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "generated_text": generated_text,
    }


def evaluate_condition(
    model: Any,
    tokenizer: Any,
    device: str,
    model_name: str,
    dataset_name: str,
    records: Sequence[Dict[str, Any]],
    prompt_style: str,
    fewshot: Dict[str, List[Dict[str, Any]]],
    output_budget_tokens: int,
    decoding_mode: str,
    sample_count: int,
    temperature: float,
    top_p: float,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    per_example: List[Dict[str, Any]] = []
    started = time.time()
    for idx, record in enumerate(records, start=1):
        question = str(record.get("question", "")).strip()
        gold = normalize_gold_answer(record.get("answer", ""), dataset_name)
        prompt = build_prompt(question, prompt_style, fewshot)
        samples: List[Dict[str, Any]] = []
        requested_samples = 1 if decoding_mode == "greedy" else int(sample_count)
        safe_print(
            f"[{model_name}] {dataset_name} | {prompt_style} | {decoding_mode} | {idx}/{len(records)}"
        )
        for sample_idx in range(requested_samples):
            try:
                sample_result = generate_one(
                    model=model,
                    tokenizer=tokenizer,
                    device=device,
                    prompt=prompt,
                    max_new_tokens=output_budget_tokens,
                    do_sample=(decoding_mode == "self_consistency"),
                    temperature=temperature,
                    top_p=top_p,
                )
                parsed_answer = extract_final_answer(sample_result["generated_text"], dataset_name)
                sample_result.update(
                    {
                        "sample_index": sample_idx,
                        "parsed_answer": parsed_answer,
                        "is_nonempty": parsed_answer != "",
                    }
                )
            except Exception as exc:
                sample_result = {
                    "sample_index": sample_idx,
                    "prompt": prompt,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "generated_text": "",
                    "parsed_answer": "",
                    "is_nonempty": False,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            samples.append(sample_result)
        voted_answer, vote_counts = majority_vote([sample["parsed_answer"] for sample in samples])
        example_record = {
            "model": model_name,
            "dataset": dataset_name,
            "format": prompt_style,
            "decoding_mode": decoding_mode,
            "example_index": idx - 1,
            "question": question,
            "gold_answer": gold,
            "final_prediction": voted_answer,
            "correct": voted_answer == gold,
            "answerable": voted_answer != "",
            "vote_counts": vote_counts,
            "num_samples": requested_samples,
            "samples": samples,
            "total_input_tokens": int(sum(sample["input_tokens"] for sample in samples)),
            "total_output_tokens": int(sum(sample["output_tokens"] for sample in samples)),
            "avg_output_tokens_per_sample": float(
                sum(sample["output_tokens"] for sample in samples) / max(len(samples), 1)
            ),
        }
        per_example.append(example_record)
    duration = time.time() - started
    total = len(per_example)
    correct = sum(1 for row in per_example if row["correct"])
    answered = sum(1 for row in per_example if row["answerable"])
    total_input_tokens = sum(row["total_input_tokens"] for row in per_example)
    total_output_tokens = sum(row["total_output_tokens"] for row in per_example)
    summary = {
        "model": model_name,
        "dataset": dataset_name,
        "format": prompt_style,
        "decoding_mode": decoding_mode,
        "num_examples": total,
        "num_correct": correct,
        "num_answered": answered,
        "accuracy": (correct / total) if total else 0.0,
        "answer_rate": (answered / total) if total else 0.0,
        "total_input_tokens": total_input_tokens,
        "total_output_tokens": total_output_tokens,
        "total_decode_tokens": total_input_tokens + total_output_tokens,
        "avg_input_tokens_per_example": (total_input_tokens / total) if total else 0.0,
        "avg_output_tokens_per_example": (total_output_tokens / total) if total else 0.0,
        "avg_decode_tokens_per_example": ((total_input_tokens + total_output_tokens) / total) if total else 0.0,
        "avg_output_tokens_per_sample": (
            sum(row["avg_output_tokens_per_sample"] for row in per_example) / total if total else 0.0
        ),
        "requested_samples_per_item": 1 if decoding_mode == "greedy" else int(sample_count),
        "output_budget_tokens": output_budget_tokens,
        "elapsed_seconds": duration,
    }
    return per_example, summary


def save_long_form_outputs(
    output_dir: Path,
    all_examples: Sequence[Dict[str, Any]],
    all_summaries: Sequence[Dict[str, Any]],
) -> Dict[str, str]:
    pandas = ensure_package("pandas")
    examples_path = output_dir / "per_example_records.json"
    summaries_path = output_dir / "condition_summaries.json"
    summary_csv_path = output_dir / "condition_summaries.csv"
    compact_table_path = output_dir / "compact_summary_table.csv"

    write_json(examples_path, list(all_examples))
    write_json(summaries_path, list(all_summaries))

    summary_df = pandas.DataFrame(list(all_summaries))
    summary_df.to_csv(summary_csv_path, index=False)

    compact_columns = [
        column
        for column in [
            "model",
            "dataset",
            "format",
            "decoding_mode",
            "num_examples",
            "accuracy",
            "answer_rate",
            "requested_samples_per_item",
            "output_budget_tokens",
            "avg_output_tokens_per_example",
            "total_output_tokens",
            "total_decode_tokens",
        ]
        if column in summary_df.columns
    ]
    summary_df.loc[:, compact_columns].to_csv(compact_table_path, index=False)

    return {
        "per_example_records_json": str(examples_path.relative_to(output_dir.parent)),
        "condition_summaries_json": str(summaries_path.relative_to(output_dir.parent)),
        "condition_summaries_csv": str(summary_csv_path.relative_to(output_dir.parent)),
        "compact_summary_table_csv": str(compact_table_path.relative_to(output_dir.parent)),
    }


def cleanup_model(model: Any, tokenizer: Any) -> None:
    del model
    del tokenizer
    gc.collect()
    try:
        torch = ensure_package("torch")
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


def build_results_payload(
    artifacts: Dict[str, Any],
    runtime: Dict[str, Any],
    config: Dict[str, Any],
    all_examples: Sequence[Dict[str, Any]],
    all_summaries: Sequence[Dict[str, Any]],
    saved_files: Dict[str, str],
    errors: Sequence[Dict[str, Any]],
    started_at: float,
) -> Dict[str, Any]:
    datasets_evaluated = sorted({row["dataset"] for row in all_summaries})
    models_evaluated = sorted({row["model"] for row in all_summaries})
    prompt_formats = sorted({row["format"] for row in all_summaries})
    decoding_modes = sorted({row["decoding_mode"] for row in all_summaries})
    conclusion_table: List[Dict[str, Any]] = []
    by_key = {
        (row["model"], row["dataset"], row["format"], row["decoding_mode"]): row
        for row in all_summaries
    }
    for model in models_evaluated:
        for dataset in datasets_evaluated:
            for fmt in prompt_formats:
                greedy = by_key.get((model, dataset, fmt, "greedy"))
                sc = by_key.get((model, dataset, fmt, "self_consistency"))
                if greedy and sc:
                    conclusion_table.append(
                        {
                            "model": model,
                            "dataset": dataset,
                            "format": fmt,
                            "greedy_accuracy": greedy["accuracy"],
                            "self_consistency_accuracy": sc["accuracy"],
                            "accuracy_delta": sc["accuracy"] - greedy["accuracy"],
                            "greedy_avg_output_tokens": greedy["avg_output_tokens_per_example"],
                            "self_consistency_avg_output_tokens": sc["avg_output_tokens_per_example"],
                            "self_consistency_total_output_tokens": sc["total_output_tokens"],
                        }
                    )
    return {
        "task": "self_consistency_baseline_under_matched_budgets",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "elapsed_seconds": time.time() - started_at,
        "status": "ok" if not errors else "completed_with_errors",
        "runtime": runtime,
        "config": config,
        "artifacts": {
            "resolved_paths": artifacts["paths"],
            "dataset_schemas": artifacts["schemas"],
        },
        "datasets_evaluated": datasets_evaluated,
        "models_evaluated": models_evaluated,
        "prompt_formats": prompt_formats,
        "decoding_modes": decoding_modes,
        "num_per_example_records": len(all_examples),
        "num_condition_summaries": len(all_summaries),
        "saved_files": saved_files,
        "condition_summaries": list(all_summaries),
        "conclusion_table": conclusion_table,
        "errors": list(errors),
    }


def main() -> int:
    start_time = time.time()
    task_dir = Path(__file__).resolve().parent
    project_root = Path(__file__).resolve().parents[1]
    output_dir = task_dir / "outputs"
    output_dir.mkdir(exist_ok=True)
    results_json_path = task_dir / "results.json"
    errors: List[Dict[str, Any]] = []

    config: Dict[str, Any] = {
        "project_root": str(project_root),
        "task_dir": str(task_dir),
        "random_seed": 42,
        "max_examples_per_dataset": 50,
        "sample_count": 5,
        "temperature": 0.7,
        "top_p": 0.9,
        "output_budget_tokens": 96,
        "prompt_formats": ["direct", "verbose_cot", "compressed_cot"],
        "decoding_modes": ["greedy", "self_consistency"],
    }
    random.seed(config["random_seed"])

    try:
        runtime = inspect_runtime()
        artifacts = load_artifacts(project_root)

        model_entries = artifacts["model_config"].get("models", {})
        model_names = [
            model_name
            for model_name, meta in model_entries.items()
            if meta.get("status") == "downloaded"
        ]
        if not model_names:
            raise RuntimeError("No downloaded models were found in task_01/models_config.json.")
        config["models"] = model_names

        fewshot = artifacts["fewshot"]
        required_prompt_keys = set(config["prompt_formats"])
        missing_prompt_keys = sorted(required_prompt_keys.difference(fewshot.keys()))
        if missing_prompt_keys:
            raise KeyError(f"Missing prompt template groups in fewshot_examples.json: {missing_prompt_keys}")

        datasets_to_eval = {
            "gsm8k": select_records(artifacts["gsm8k_records"], config["max_examples_per_dataset"]),
            artifacts["logical_name"]: select_records(
                artifacts["logical_records"], config["max_examples_per_dataset"]
            ),
        }
        config["datasets"] = {
            dataset_name: len(records) for dataset_name, records in datasets_to_eval.items()
        }

        all_examples: List[Dict[str, Any]] = []
        all_summaries: List[Dict[str, Any]] = []

        cache_dir = project_root / "task_01" / "models"
        safe_print(f"Project root: {project_root}")
        safe_print(f"Datasets: {config['datasets']}")
        safe_print(f"Models: {model_names}")
        safe_print(f"Output budget tokens per sample: {config['output_budget_tokens']}")

        for model_name in model_names:
            model = None
            tokenizer = None
            try:
                safe_print(f"Loading model: {model_name}")
                model, tokenizer, device = load_model(model_name, cache_dir)
                for dataset_name, records in datasets_to_eval.items():
                    for prompt_style in config["prompt_formats"]:
                        for decoding_mode in config["decoding_modes"]:
                            try:
                                per_example, summary = evaluate_condition(
                                    model=model,
                                    tokenizer=tokenizer,
                                    device=device,
                                    model_name=model_name,
                                    dataset_name=dataset_name,
                                    records=records,
                                    prompt_style=prompt_style,
                                    fewshot=fewshot,
                                    output_budget_tokens=config["output_budget_tokens"],
                                    decoding_mode=decoding_mode,
                                    sample_count=config["sample_count"],
                                    temperature=config["temperature"],
                                    top_p=config["top_p"],
                                )
                                all_examples.extend(per_example)
                                all_summaries.append(summary)
                            except Exception as exc:
                                errors.append(
                                    {
                                        "scope": "condition",
                                        "model": model_name,
                                        "dataset": dataset_name,
                                        "format": prompt_style,
                                        "decoding_mode": decoding_mode,
                                        "error": f"{type(exc).__name__}: {exc}",
                                    }
                                )
            except Exception as exc:
                errors.append(
                    {
                        "scope": "model_load",
                        "model": model_name,
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )
            finally:
                if model is not None and tokenizer is not None:
                    cleanup_model(model, tokenizer)

        saved_files = save_long_form_outputs(output_dir, all_examples, all_summaries)
        results_payload = build_results_payload(
            artifacts=artifacts,
            runtime=runtime,
            config=config,
            all_examples=all_examples,
            all_summaries=all_summaries,
            saved_files=saved_files,
            errors=errors,
            started_at=start_time,
        )
        write_json(results_json_path, results_payload)
        safe_print(f"Wrote {results_json_path.name}")
        return 0

    except Exception as exc:
        error_payload = {
            "task": "self_consistency_baseline_under_matched_budgets",
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "status": "failed",
            "error": f"{type(exc).__name__}: {exc}",
            "elapsed_seconds": time.time() - start_time,
            "config": config,
        }
        write_json(results_json_path, error_payload)
        safe_print(f"Fatal error: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())