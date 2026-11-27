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
import random
import re
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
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


def optional_package(name: str):
    try:
        return importlib.import_module(name)
    except Exception:
        return None


def get_version(name: str) -> Optional[str]:
    try:
        return importlib_metadata.version(name)
    except importlib_metadata.PackageNotFoundError:
        return None


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def extract_available_columns(records: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    keys = sorted({key for record in records for key in record.keys()})
    families: Dict[str, List[str]] = {}
    for prefix in ["risk_at_cov_", "coverage_", "threshold_", "delta_"]:
        matches = sorted(key for key in keys if key.startswith(prefix))
        if matches:
            families[prefix] = matches
    return {"all": keys, "families": families}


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
    lowered = f" {normalize_space(text).lower()} "
    if " yes " in lowered:
        return "yes"
    if " no " in lowered:
        return "no"
    return None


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
    parts = [intro_by_style.get(style, ""), example_block, suffix_by_style[style]]
    return "\n\n".join(part for part in parts if part)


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


def list_nonempty_lines(text: str) -> List[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def classify_output(
    generated_text: str,
    parsed_answer: str,
    dataset_name: str,
    prompt_style: str,
    output_tokens: int,
    max_new_tokens: int,
    generation_error: Optional[str] = None,
) -> Dict[str, Any]:
    text = generated_text or ""
    stripped = text.strip()
    lines = list_nonempty_lines(text)
    marker_matches = re.findall(r"final answer\s*[:\-]", text, flags=re.IGNORECASE)
    has_final_answer_marker = bool(marker_matches)
    final_answer_marker_count = len(marker_matches)
    parseable_output = parsed_answer != ""
    truncation_flag = bool(output_tokens >= max_new_tokens and max_new_tokens > 0)

    if dataset_name == "gsm8k":
        valid_answer_marker = normalize_numeric_string(parsed_answer) is not None
    else:
        valid_answer_marker = parsed_answer in {"yes", "no"}

    if prompt_style == "direct":
        schema_compliant = (
            parseable_output
            and valid_answer_marker
            and not has_final_answer_marker
            and len(lines) == 1
        )
    else:
        schema_pattern = re.compile(
            r"(?is)^.+?\nfinal answer\s*[:\-]\s*([^\n]+)\s*$"
        )
        schema_match = schema_pattern.match(stripped)
        schema_compliant = (
            parseable_output
            and valid_answer_marker
            and final_answer_marker_count == 1
            and schema_match is not None
        )

    if generation_error:
        category = "generation_error"
    elif not stripped:
        category = "empty_output"
    elif truncation_flag:
        category = "truncated"
    elif not parseable_output:
        category = "unparseable_output"
    elif not valid_answer_marker:
        category = "invalid_answer_value"
    elif prompt_style != "direct" and final_answer_marker_count == 0:
        category = "missing_final_answer_marker"
    elif prompt_style != "direct" and final_answer_marker_count > 1:
        category = "multiple_final_answer_markers"
    elif prompt_style == "direct" and has_final_answer_marker:
        category = "unexpected_final_answer_marker"
    elif not schema_compliant:
        category = "schema_violation"
    else:
        category = "ok"

    return {
        "parseable_output": parseable_output,
        "valid_answer_marker": valid_answer_marker,
        "schema_compliant": schema_compliant,
        "truncation_flag": truncation_flag,
        "has_final_answer_marker": has_final_answer_marker,
        "final_answer_marker_count": final_answer_marker_count,
        "invalid_output_category": category,
        "nonempty_line_count": len(lines),
    }


def majority_vote(predictions: Sequence[str]) -> Tuple[str, Dict[str, int]]:
    filtered = [prediction for prediction in predictions if prediction != ""]
    if not filtered:
        return "", {}
    counts = Counter(filtered)
    top = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[0][0]
    return top, dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def inspect_runtime() -> Dict[str, Any]:
    runtime: Dict[str, Any] = {
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
        "packages": {},
        "api_signatures": {},
    }
    package_names = [
        "transformers",
        "datasets",
        "accelerate",
        "peft",
        "torch",
        "numpy",
        "pandas",
        "scikit-learn",
        "bitsandbytes",
    ]
    for name in package_names:
        runtime["packages"][name] = get_version(name)
    transformers = optional_package("transformers")
    if transformers is not None:
        runtime["api_signatures"]["AutoModelForCausalLM.from_pretrained"] = str(
            inspect.signature(transformers.AutoModelForCausalLM.from_pretrained)
        )
        runtime["api_signatures"]["AutoTokenizer.from_pretrained"] = str(
            inspect.signature(transformers.AutoTokenizer.from_pretrained)
        )
    return runtime


def model_cache_path(cache_dir: Path, model_name: str) -> Path:
    return cache_dir / f"models--{model_name.replace('/', '--')}"


def choose_project_root(task_dir: Path) -> Path:
    candidates = [task_dir.parent, task_dir.parent.parent]
    for candidate in candidates:
        if (candidate / "rev01_task_01").exists() or (candidate / "task_02").exists():
            return candidate
    return task_dir.parent


def resolve_artifact_path(project_root: Path, candidates: Sequence[Path]) -> Path:
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError(f"Could not resolve any artifact from candidates: {[str(p) for p in candidates]}")


def infer_artifact_paths(project_root: Path) -> Dict[str, Path]:
    task01_candidates = [project_root / "rev01_task_01", project_root / "task_01"]
    task01_dir = None
    for path in task01_candidates:
        if path.exists():
            task01_dir = path
            break
    if task01_dir is None:
        raise FileNotFoundError("Could not find task_01 or rev01_task_01 directory.")

    data_dir = resolve_artifact_path(
        project_root,
        [project_root / "task_02" / "data", project_root / "rev01_task_02" / "data"],
    )
    return {
        "task01_dir": task01_dir,
        "task01_results": task01_dir / "results.json",
        "task01_per_example": task01_dir / "outputs" / "per_example_records.json",
        "gsm8k": data_dir / "gsm8k_500.json",
        "syllogisms": data_dir / "syllogisms_300.json",
        "sat": data_dir / "sat_200.json",
        "fewshot": data_dir / "fewshot_examples.json",
        "models_config": project_root / "task_01" / "models_config.json",
        "cache_dir": project_root / "task_01" / "models",
    }


def load_artifacts(project_root: Path) -> Dict[str, Any]:
    paths = infer_artifact_paths(project_root)
    required = ["gsm8k", "fewshot", "models_config"]
    for name in required:
        if not paths[name].exists():
            raise FileNotFoundError(f"Required artifact missing: {paths[name]}")
    logical_name = "syllogisms" if paths["syllogisms"].exists() else "sat"
    logical_path = paths[logical_name]
    if not logical_path.exists():
        raise FileNotFoundError("Could not find either syllogisms or sat dataset.")

    gsm8k_records = load_json(paths["gsm8k"])
    logical_records = load_json(logical_path)
    fewshot = load_json(paths["fewshot"])
    models_config = load_json(paths["models_config"])
    task01_results = load_json(paths["task01_results"]) if paths["task01_results"].exists() else {}
    task01_per_example = load_json(paths["task01_per_example"]) if paths["task01_per_example"].exists() else []

    schemas = {
        "gsm8k": extract_available_columns(gsm8k_records),
        logical_name: extract_available_columns(logical_records),
        "fewshot": {"all": sorted(fewshot.keys()), "families": {}},
        "task01_per_example": extract_available_columns(task01_per_example) if task01_per_example else {"all": [], "families": {}},
    }
    return {
        "paths": paths,
        "logical_name": logical_name,
        "gsm8k_records": gsm8k_records,
        "logical_records": logical_records,
        "fewshot": fewshot,
        "models_config": models_config,
        "task01_results": task01_results,
        "task01_per_example": task01_per_example,
        "schemas": schemas,
    }


def select_slice(records: Sequence[Dict[str, Any]], max_items: int) -> List[Dict[str, Any]]:
    return list(records[: min(len(records), max_items)])


def derive_slice_size(artifacts: Dict[str, Any], default_size: int = 50) -> int:
    task01_results = artifacts.get("task01_results") or {}
    config = task01_results.get("config") if isinstance(task01_results, dict) else None
    if isinstance(config, dict):
        value = config.get("max_examples_per_dataset")
        if isinstance(value, int) and value > 0:
            return value
    return default_size


def choose_base_model(models_config: Dict[str, Any]) -> str:
    models = models_config.get("models", {})
    downloaded: List[Tuple[float, str]] = []
    for name, meta in models.items():
        if isinstance(meta, dict) and meta.get("status") == "downloaded":
            params = float(meta.get("parameters_millions", 0.0))
            downloaded.append((params, name))
    if not downloaded:
        raise RuntimeError("No downloaded base models found in task_01/models_config.json.")
    downloaded.sort(reverse=True)
    return downloaded[0][1]


def choose_instruction_model(cache_dir: Path) -> Dict[str, Any]:
    candidates = [
        "Qwen/Qwen2.5-0.5B-Instruct",
        "TinyLlama/TinyLlama-1.1B-Chat-v1.0",
    ]
    for name in candidates:
        cache_path = model_cache_path(cache_dir, name)
        if cache_path.exists():
            return {"name": name, "cached_locally": True}
    return {"name": candidates[0], "cached_locally": False, "fallback_candidates": candidates[1:]}


def build_quantization_config(transformers_module: Any, runtime: Dict[str, Any]) -> Optional[Any]:
    if runtime.get("packages", {}).get("bitsandbytes") is None:
        return None
    bnb_cls = getattr(transformers_module, "BitsAndBytesConfig", None)
    if bnb_cls is None:
        return None
    try:
        return bnb_cls(load_in_8bit=True)
    except Exception:
        return None


def load_model(model_name: str, cache_dir: Path, runtime: Dict[str, Any], prefer_local_files: bool) -> Tuple[Any, Any, str, Dict[str, Any]]:
    torch = ensure_package("torch")
    transformers = ensure_package("transformers")
    AutoTokenizer = transformers.AutoTokenizer
    AutoModelForCausalLM = transformers.AutoModelForCausalLM

    tokenizer_kwargs: Dict[str, Any] = {"cache_dir": str(cache_dir), "trust_remote_code": False}
    tokenizer_sig = inspect.signature(AutoTokenizer.from_pretrained)
    if "local_files_only" in tokenizer_sig.parameters:
        tokenizer_kwargs["local_files_only"] = bool(prefer_local_files)
    tokenizer = AutoTokenizer.from_pretrained(model_name, **tokenizer_kwargs)

    if tokenizer.pad_token_id is None:
        if tokenizer.eos_token_id is not None:
            tokenizer.pad_token = tokenizer.eos_token
        else:
            tokenizer.add_special_tokens({"pad_token": "<|pad|>"})

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model_kwargs: Dict[str, Any] = {"cache_dir": str(cache_dir), "trust_remote_code": False}
    model_sig = inspect.signature(AutoModelForCausalLM.from_pretrained)
    if "low_cpu_mem_usage" in model_sig.parameters:
        model_kwargs["low_cpu_mem_usage"] = True
    if "local_files_only" in model_sig.parameters:
        model_kwargs["local_files_only"] = bool(prefer_local_files)

    quant_config = None
    if device == "cuda":
        quant_config = build_quantization_config(transformers, runtime)
        if quant_config is not None and "quantization_config" in model_sig.parameters:
            model_kwargs["quantization_config"] = quant_config
        elif "torch_dtype" in model_sig.parameters:
            model_kwargs["torch_dtype"] = torch.float16
        if "device_map" in model_sig.parameters:
            model_kwargs["device_map"] = "auto"
    elif "torch_dtype" in model_sig.parameters:
        model_kwargs["torch_dtype"] = torch.float32

    model = AutoModelForCausalLM.from_pretrained(model_name, **model_kwargs)
    if device == "cpu":
        model = model.to(device)
    if getattr(model, "config", None) is not None:
        if getattr(model.config, "pad_token_id", None) is None:
            model.config.pad_token_id = tokenizer.pad_token_id
        if tokenizer.eos_token_id is not None:
            model.config.eos_token_id = tokenizer.eos_token_id
    resize_token_embeddings = getattr(model, "resize_token_embeddings", None)
    if callable(resize_token_embeddings) and len(tokenizer) > getattr(model.get_input_embeddings(), "num_embeddings", 0):
        model.resize_token_embeddings(len(tokenizer))
    model.eval()
    load_meta = {
        "device": device,
        "quantized_8bit": quant_config is not None,
        "local_files_only": bool(prefer_local_files),
    }
    return model, tokenizer, device, load_meta


def cleanup_model(model: Any, tokenizer: Any) -> None:
    del model
    del tokenizer
    gc.collect()
    torch = optional_package("torch")
    if torch is not None and torch.cuda.is_available():
        try:
            torch.cuda.empty_cache()
        except Exception:
            pass


def safe_to_device(batch: Dict[str, Any], device: str) -> Dict[str, Any]:
    if device != "cuda":
        return batch
    return {key: value.to(device) for key, value in batch.items()}


def generate_one(
    model: Any,
    tokenizer: Any,
    device: str,
    prompt: str,
    max_new_tokens: int,
) -> Dict[str, Any]:
    torch = ensure_package("torch")
    encoded = tokenizer(prompt, return_tensors="pt", truncation=True, max_length=1024)
    encoded = safe_to_device(encoded, device)
    input_tokens = int(encoded["input_ids"].shape[1])
    generation_kwargs: Dict[str, Any] = {
        "max_new_tokens": int(max_new_tokens),
        "do_sample": False,
        "pad_token_id": tokenizer.pad_token_id,
    }
    if tokenizer.eos_token_id is not None:
        generation_kwargs["eos_token_id"] = tokenizer.eos_token_id
    with torch.no_grad():
        output = model.generate(**encoded, **generation_kwargs)
    generated_ids = output[0][input_tokens:]
    generated_text = tokenizer.decode(generated_ids, skip_special_tokens=True)
    return {
        "prompt": prompt,
        "input_tokens": input_tokens,
        "output_tokens": int(generated_ids.shape[0]),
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
    max_new_tokens: int,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    start = time.time()

    for example_index, record in enumerate(records):
        question = str(record.get("question", "")).strip()
        gold_answer = normalize_gold_answer(record.get("answer", ""), dataset_name)
        prompt = build_prompt(question, prompt_style, fewshot)
        safe_print(f"[{model_name}] {dataset_name} | {prompt_style} | {example_index + 1}/{len(records)}")

        generation_error = None
        try:
            sample = generate_one(
                model=model,
                tokenizer=tokenizer,
                device=device,
                prompt=prompt,
                max_new_tokens=max_new_tokens,
            )
        except Exception as exc:
            generation_error = f"{type(exc).__name__}: {exc}"
            sample = {
                "prompt": prompt,
                "input_tokens": 0,
                "output_tokens": 0,
                "generated_text": "",
            }

        parsed_answer = extract_final_answer(sample["generated_text"], dataset_name)
        adherence = classify_output(
            generated_text=sample["generated_text"],
            parsed_answer=parsed_answer,
            dataset_name=dataset_name,
            prompt_style=prompt_style,
            output_tokens=sample["output_tokens"],
            max_new_tokens=max_new_tokens,
            generation_error=generation_error,
        )
        row = {
            "model": model_name,
            "dataset": dataset_name,
            "format": prompt_style,
            "example_index": example_index,
            "question": question,
            "gold_answer": gold_answer,
            "final_prediction": parsed_answer,
            "correct": bool(parsed_answer == gold_answer),
            "raw_output": sample["generated_text"],
            "prompt": prompt,
            "input_tokens": int(sample["input_tokens"]),
            "output_tokens": int(sample["output_tokens"]),
            "generation_error": generation_error,
        }
        row.update(adherence)
        row["well_formed_but_incorrect"] = bool(
            row["schema_compliant"] and row["parseable_output"] and not row["correct"]
        )
        row["adherence_failure_but_correct"] = bool(
            (not row["schema_compliant"]) and row["correct"]
        )
        rows.append(row)

    summary = summarize_condition(rows, max_new_tokens=max_new_tokens, elapsed_seconds=time.time() - start)
    return rows, summary


def summarize_condition(rows: Sequence[Dict[str, Any]], max_new_tokens: int, elapsed_seconds: float) -> Dict[str, Any]:
    if not rows:
        return {
            "num_examples": 0,
            "accuracy": 0.0,
            "parseable_final_answer_rate": 0.0,
            "valid_answer_marker_rate": 0.0,
            "schema_compliance_rate": 0.0,
            "truncation_rate": 0.0,
            "elapsed_seconds": elapsed_seconds,
            "output_budget_tokens": max_new_tokens,
            "invalid_output_counts": {},
            "invalid_output_rates": {},
        }

    total = len(rows)
    invalid_counts = Counter(row["invalid_output_category"] for row in rows)

    def rate(field: str) -> float:
        return sum(1 for row in rows if row.get(field)) / total

    summary = {
        "model": rows[0]["model"],
        "dataset": rows[0]["dataset"],
        "format": rows[0]["format"],
        "num_examples": total,
        "accuracy": sum(1 for row in rows if row["correct"]) / total,
        "parseable_final_answer_rate": rate("parseable_output"),
        "valid_answer_marker_rate": rate("valid_answer_marker"),
        "schema_compliance_rate": rate("schema_compliant"),
        "truncation_rate": rate("truncation_flag"),
        "well_formed_but_incorrect_rate": rate("well_formed_but_incorrect"),
        "adherence_failure_but_correct_rate": rate("adherence_failure_but_correct"),
        "avg_input_tokens": sum(row["input_tokens"] for row in rows) / total,
        "avg_output_tokens": sum(row["output_tokens"] for row in rows) / total,
        "total_input_tokens": sum(row["input_tokens"] for row in rows),
        "total_output_tokens": sum(row["output_tokens"] for row in rows),
        "output_budget_tokens": max_new_tokens,
        "elapsed_seconds": elapsed_seconds,
        "invalid_output_counts": dict(sorted(invalid_counts.items())),
        "invalid_output_rates": {
            key: value / total for key, value in sorted(invalid_counts.items())
        },
    }
    return summary


def flatten_invalid_metrics(summaries: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    all_categories = sorted(
        {
            category
            for summary in summaries
            for category in summary.get("invalid_output_counts", {}).keys()
        }
    )
    flat_rows: List[Dict[str, Any]] = []
    for summary in summaries:
        row = {
            key: value
            for key, value in summary.items()
            if key not in {"invalid_output_counts", "invalid_output_rates"}
        }
        for category in all_categories:
            safe_category = re.sub(r"[^a-z0-9]+", "_", category.lower()).strip("_")
            row[f"invalid_count__{safe_category}"] = summary.get("invalid_output_counts", {}).get(category, 0)
            row[f"invalid_rate__{safe_category}"] = summary.get("invalid_output_rates", {}).get(category, 0.0)
        flat_rows.append(row)
    return flat_rows


def build_comparison_table(summaries: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    pandas = ensure_package("pandas")
    flat_rows = flatten_invalid_metrics(summaries)
    if not flat_rows:
        return []
    df = pandas.DataFrame(flat_rows)
    metric_columns = [
        column
        for column in df.columns
        if column
        not in {
            "model",
            "dataset",
            "format",
            "num_examples",
            "elapsed_seconds",
            "output_budget_tokens",
        }
    ]
    if not metric_columns:
        return df.to_dict(orient="records")
    base_df = df[df["model_role"] == "base"].copy()
    instruct_df = df[df["model_role"] == "instruction_tuned"].copy()
    if base_df.empty or instruct_df.empty:
        return df.to_dict(orient="records")
    merged = base_df.merge(
        instruct_df,
        on=["dataset", "format"],
        how="outer",
        suffixes=("_base", "_instruction"),
    )
    comparison_rows: List[Dict[str, Any]] = []
    for _, row in merged.iterrows():
        out: Dict[str, Any] = {
            "dataset": row.get("dataset"),
            "format": row.get("format"),
            "base_model": row.get("model_base"),
            "instruction_model": row.get("model_instruction"),
            "num_examples_base": row.get("num_examples_base"),
            "num_examples_instruction": row.get("num_examples_instruction"),
        }
        for column in metric_columns:
            base_col = f"{column}_base"
            instr_col = f"{column}_instruction"
            if base_col in merged.columns:
                out[base_col] = row.get(base_col)
            if instr_col in merged.columns:
                out[instr_col] = row.get(instr_col)
            if base_col in merged.columns and instr_col in merged.columns:
                base_val = row.get(base_col)
                instr_val = row.get(instr_col)
                if isinstance(base_val, (int, float)) and isinstance(instr_val, (int, float)):
                    out[f"{column}_delta_instruction_minus_base"] = instr_val - base_val
        comparison_rows.append(out)
    return comparison_rows


def save_outputs(task_dir: Path, per_example_rows: Sequence[Dict[str, Any]], summaries: Sequence[Dict[str, Any]], comparison_rows: Sequence[Dict[str, Any]]) -> Dict[str, str]:
    pandas = ensure_package("pandas")
    output_dir = task_dir / "outputs"
    output_dir.mkdir(exist_ok=True)

    per_example_json = output_dir / "per_example_adherence.json"
    per_example_csv = output_dir / "per_example_adherence.csv"
    summaries_json = output_dir / "condition_metrics.json"
    summaries_csv = output_dir / "condition_metrics.csv"
    comparison_json = output_dir / "comparison_table.json"
    comparison_csv = output_dir / "comparison_table.csv"

    write_json(per_example_json, list(per_example_rows))
    write_json(summaries_json, list(summaries))
    write_json(comparison_json, list(comparison_rows))

    pandas.DataFrame(list(per_example_rows)).to_csv(per_example_csv, index=False)
    pandas.DataFrame(flatten_invalid_metrics(summaries)).to_csv(summaries_csv, index=False)
    pandas.DataFrame(list(comparison_rows)).to_csv(comparison_csv, index=False)

    return {
        "per_example_json": str(per_example_json.relative_to(task_dir)),
        "per_example_csv": str(per_example_csv.relative_to(task_dir)),
        "condition_metrics_json": str(summaries_json.relative_to(task_dir)),
        "condition_metrics_csv": str(summaries_csv.relative_to(task_dir)),
        "comparison_json": str(comparison_json.relative_to(task_dir)),
        "comparison_csv": str(comparison_csv.relative_to(task_dir)),
    }


def main() -> int:
    start_time = time.time()
    task_dir = Path(__file__).resolve().parent
    project_root = choose_project_root(task_dir)
    results_path = task_dir / "results.json"
    random.seed(42)

    config: Dict[str, Any] = {
        "project_root": str(project_root),
        "task_dir": str(task_dir),
        "prompt_formats": ["direct", "verbose_cot", "compressed_cot"],
        "max_new_tokens": 96,
        "seed": 42,
    }

    try:
        runtime = inspect_runtime()
        artifacts = load_artifacts(project_root)

        fewshot = artifacts["fewshot"]
        missing_prompt_keys = sorted(set(config["prompt_formats"]).difference(fewshot.keys()))
        if missing_prompt_keys:
            raise KeyError(f"Missing prompt template groups in fewshot_examples.json: {missing_prompt_keys}")

        slice_size = derive_slice_size(artifacts, default_size=50)
        datasets_to_eval = {
            "gsm8k": select_slice(artifacts["gsm8k_records"], slice_size),
            artifacts["logical_name"]: select_slice(artifacts["logical_records"], slice_size),
        }
        config["datasets"] = {name: len(records) for name, records in datasets_to_eval.items()}
        config["slice_size"] = slice_size

        base_model_name = choose_base_model(artifacts["models_config"])
        instruction_model_info = choose_instruction_model(artifacts["paths"]["cache_dir"])
        config["base_model"] = base_model_name
        config["instruction_model"] = instruction_model_info

        models_to_run = [
            {"name": base_model_name, "role": "base", "prefer_local_files": True},
            {
                "name": instruction_model_info["name"],
                "role": "instruction_tuned",
                "prefer_local_files": bool(instruction_model_info.get("cached_locally", False)),
            },
        ]

        safe_print(f"Project root: {project_root}")
        safe_print(f"Datasets: {config['datasets']}")
        safe_print(f"Base model: {base_model_name}")
        safe_print(f"Instruction model: {instruction_model_info['name']}")
        safe_print(f"Output budget tokens: {config['max_new_tokens']}")

        per_example_rows: List[Dict[str, Any]] = []
        condition_summaries: List[Dict[str, Any]] = []
        model_load_details: Dict[str, Any] = {}
        errors: List[Dict[str, Any]] = []

        for model_spec in models_to_run:
            model = None
            tokenizer = None
            model_name = model_spec["name"]
            try:
                safe_print(f"Loading model: {model_name}")
                model, tokenizer, device, load_meta = load_model(
                    model_name=model_name,
                    cache_dir=artifacts["paths"]["cache_dir"],
                    runtime=runtime,
                    prefer_local_files=model_spec["prefer_local_files"],
                )
                load_meta["model_role"] = model_spec["role"]
                model_load_details[model_name] = load_meta
                for dataset_name, records in datasets_to_eval.items():
                    for prompt_style in config["prompt_formats"]:
                        rows, summary = evaluate_condition(
                            model=model,
                            tokenizer=tokenizer,
                            device=device,
                            model_name=model_name,
                            dataset_name=dataset_name,
                            records=records,
                            prompt_style=prompt_style,
                            fewshot=fewshot,
                            max_new_tokens=config["max_new_tokens"],
                        )
                        for row in rows:
                            row["model_role"] = model_spec["role"]
                        summary["model_role"] = model_spec["role"]
                        per_example_rows.extend(rows)
                        condition_summaries.append(summary)
            except Exception as exc:
                errors.append(
                    {
                        "scope": "model",
                        "model": model_name,
                        "model_role": model_spec["role"],
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )
                safe_print(f"Model failed: {model_name} | {type(exc).__name__}: {exc}")
            finally:
                if model is not None and tokenizer is not None:
                    cleanup_model(model, tokenizer)

        comparison_rows = build_comparison_table(condition_summaries)
        saved_files = save_outputs(task_dir, per_example_rows, condition_summaries, comparison_rows)

        results_payload = {
            "task": "instruction_tuned_control_and_format_adherence_diagnostics",
            "timestamp": utc_now_iso(),
            "status": "ok" if not errors else ("completed_with_errors" if condition_summaries else "failed"),
            "elapsed_seconds": time.time() - start_time,
            "runtime": runtime,
            "config": config,
            "artifact_paths": {key: str(value) for key, value in artifacts["paths"].items()},
            "artifact_schemas": artifacts["schemas"],
            "saved_files": saved_files,
            "model_load_details": model_load_details,
            "condition_metrics": condition_summaries,
            "comparison_table": comparison_rows,
            "num_per_example_rows": len(per_example_rows),
            "num_condition_rows": len(condition_summaries),
            "errors": errors,
        }
        write_json(results_path, results_payload)
        safe_print(f"Wrote {results_path.name}")
        return 0 if condition_summaries else 1

    except Exception as exc:
        failure_payload = {
            "task": "instruction_tuned_control_and_format_adherence_diagnostics",
            "timestamp": utc_now_iso(),
            "status": "failed",
            "elapsed_seconds": time.time() - start_time,
            "config": config,
            "error": f"{type(exc).__name__}: {exc}",
        }
        write_json(results_path, failure_payload)
        safe_print(f"Fatal error: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())