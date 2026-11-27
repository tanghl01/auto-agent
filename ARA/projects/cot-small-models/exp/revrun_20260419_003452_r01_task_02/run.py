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

import builtins
import csv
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
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


_PRINT_ENABLED = True
_ORIG_PRINT = builtins.print


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        _ORIG_PRINT(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            return str(value)
    return str(value)


def write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=True, default=json_default)


def write_csv(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    rows = list(rows)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames = sorted({key for row in rows for key in row.keys()})
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key) for key in fieldnames})


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def get_version(name: str) -> Optional[str]:
    try:
        return importlib_metadata.version(name)
    except importlib_metadata.PackageNotFoundError:
        return None


def ensure_package(name: str) -> Any:
    try:
        return importlib.import_module(name)
    except Exception as exc:
        raise RuntimeError(f"Required package '{name}' is not available: {exc}") from exc


def optional_package(name: str) -> Any:
    try:
        return importlib.import_module(name)
    except Exception:
        return None


def inspect_schema_records(records: Any) -> Dict[str, Any]:
    if isinstance(records, list) and records and all(isinstance(item, dict) for item in records):
        columns = sorted({key for row in records for key in row.keys()})
    elif isinstance(records, dict):
        columns = sorted(records.keys())
    else:
        columns = []
    families = {}
    for prefix in ("risk_at_cov_", "coverage_", "threshold_", "delta_"):
        matches = sorted(column for column in columns if column.startswith(prefix))
        if matches:
            families[prefix] = matches
    return {"columns": columns, "families": families}


def normalize_space(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def normalize_numeric_string(text: Any) -> Optional[str]:
    cleaned = str(text or "").strip().replace(",", "").replace("$", "")
    matches = re.findall(r"-?\d+(?:\.\d+)?", cleaned)
    if not matches:
        return None
    candidate = matches[-1]
    try:
        value = float(candidate)
    except Exception:
        return candidate
    if not math.isfinite(value):
        return None
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return f"{value:.12f}".rstrip("0").rstrip(".")


def extract_yes_no(text: Any) -> Optional[str]:
    lowered = f" {normalize_space(text).lower()} "
    if " yes " in lowered:
        return "yes"
    if " no " in lowered:
        return "no"
    return None


def normalize_gold_answer(answer: Any, dataset_name: str) -> str:
    if dataset_name == "gsm8k":
        return normalize_numeric_string(answer) or normalize_space(answer)
    yes_no = extract_yes_no(answer)
    if yes_no is not None:
        return yes_no
    lowered = normalize_space(answer).lower()
    if lowered in {"true", "valid"}:
        return "yes"
    if lowered in {"false", "invalid"}:
        return "no"
    return lowered


def extract_final_answer(text: str, dataset_name: str) -> str:
    patterns = [
        r"final answer\s*[:\-]\s*([^\n]+)",
        r"the answer is\s*([^\n]+)",
        r"answer\s*[:\-]\s*([^\n]+)",
        r"therefore[, ]+([^\n]+)",
    ]
    candidate = ""
    for pattern in patterns:
        match = re.search(pattern, text or "", flags=re.IGNORECASE)
        if match:
            candidate = match.group(1).strip()
            break
    if not candidate:
        lines = [line.strip() for line in str(text or "").splitlines() if line.strip()]
        candidate = lines[-1] if lines else str(text or "").strip()
    if dataset_name == "gsm8k":
        return normalize_numeric_string(candidate) or normalize_numeric_string(text) or ""
    yes_no = extract_yes_no(candidate)
    if yes_no is not None:
        return yes_no
    yes_no = extract_yes_no(text)
    if yes_no is not None:
        return yes_no
    lowered = normalize_space(candidate).lower()
    if lowered in {"true", "valid"}:
        return "yes"
    if lowered in {"false", "invalid"}:
        return "no"
    return lowered


def classify_output(
    generated_text: str,
    parsed_answer: str,
    dataset_name: str,
    prompt_style: str,
    output_tokens: int,
    max_new_tokens: int,
    generation_error: Optional[str],
) -> Dict[str, Any]:
    text = generated_text or ""
    stripped = text.strip()
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    marker_count = len(re.findall(r"final answer\s*[:\-]", text, flags=re.IGNORECASE))
    answer_rate = 1 if stripped else 0
    parseable_output = 1 if parsed_answer else 0
    marker_rate = 1 if marker_count > 0 else 0
    truncation_rate = 1 if max_new_tokens > 0 and output_tokens >= max_new_tokens else 0
    if dataset_name == "gsm8k":
        valid_value = normalize_numeric_string(parsed_answer) is not None
    else:
        valid_value = parsed_answer in {"yes", "no"}
    if prompt_style == "direct":
        schema_ok = parseable_output and valid_value and marker_count == 0 and len(lines) <= 1
    else:
        schema_ok = parseable_output and valid_value and marker_count == 1
    if generation_error:
        category = "generation_error"
    elif not stripped:
        category = "empty_output"
    elif truncation_rate:
        category = "truncated"
    elif not parseable_output:
        category = "unparseable_output"
    elif not valid_value:
        category = "invalid_answer_value"
    elif not schema_ok:
        category = "schema_violation"
    else:
        category = "ok"
    return {
        "answer_rate": answer_rate,
        "parseable_output": parseable_output,
        "marker_rate": marker_rate,
        "exact_schema_compliance": 1 if schema_ok else 0,
        "truncation_rate": truncation_rate,
        "invalid_output_category": category,
        "marker_count": marker_count,
        "nonempty_line_count": len(lines),
    }


def mean(values: Sequence[float]) -> float:
    values = list(values)
    return float(sum(values) / len(values)) if values else 0.0


def percentile(sorted_values: Sequence[float], q: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    pos = (len(sorted_values) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return float(sorted_values[lo])
    frac = pos - lo
    return float(sorted_values[lo] * (1.0 - frac) + sorted_values[hi] * frac)


def bootstrap_ci(values: Sequence[float], rng: random.Random, n_bootstrap: int = 1000) -> Tuple[float, float]:
    values = list(values)
    if not values:
        return 0.0, 0.0
    if len(values) == 1:
        return float(values[0]), float(values[0])
    estimates = []
    n = len(values)
    for _ in range(n_bootstrap):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        estimates.append(mean(sample))
    estimates.sort()
    return percentile(estimates, 0.025), percentile(estimates, 0.975)


def choose_project_root(task_dir: Path) -> Path:
    resolved = task_dir.resolve()
    for candidate in [resolved.parent, resolved.parent.parent]:
        if (candidate / "task_01").exists():
            return candidate
    return resolved.parent


def derive_paths(task_dir: Path) -> Dict[str, Path]:
    project_root = choose_project_root(task_dir)
    data_dir_candidates = [project_root / "task_02" / "data", project_root / "rev01_task_02" / "data"]
    data_dir = None
    for candidate in data_dir_candidates:
        if candidate.exists():
            data_dir = candidate
            break
    if data_dir is None:
        data_dir = data_dir_candidates[0]
    return {
        "task_dir": task_dir,
        "project_root": project_root,
        "task01_dir": project_root / "task_01",
        "rev_task01_dir": project_root / "revrun_20260419_003452_r01_task_01",
        "models_config": project_root / "task_01" / "models_config.json",
        "model_cache_dir": project_root / "task_01" / "models",
        "fewshot_examples": data_dir / "fewshot_examples.json",
        "gsm8k": data_dir / "gsm8k_500.json",
        "syllogisms": data_dir / "syllogisms_300.json",
        "sat": data_dir / "sat_200.json",
    }


def inspect_runtime() -> Dict[str, Any]:
    runtime = {
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
        "packages": {},
        "api_signatures": {},
    }
    for name in (
        "transformers",
        "datasets",
        "accelerate",
        "peft",
        "torch",
        "numpy",
        "pandas",
        "scikit-learn",
        "bitsandbytes",
    ):
        runtime["packages"][name] = get_version(name)
    transformers_mod = optional_package("transformers")
    if transformers_mod is not None:
        runtime["api_signatures"]["AutoTokenizer.from_pretrained"] = str(
            inspect.signature(transformers_mod.AutoTokenizer.from_pretrained)
        )
        runtime["api_signatures"]["AutoModelForCausalLM.from_pretrained"] = str(
            inspect.signature(transformers_mod.AutoModelForCausalLM.from_pretrained)
        )
    return runtime


def ensure_runtime_ready(runtime: Dict[str, Any]) -> Tuple[bool, List[str]]:
    required = {"transformers", "torch", "pandas"}
    missing = [name for name in required if runtime["packages"].get(name) is None]
    return len(missing) == 0, sorted(missing)


def load_required_inputs(paths: Dict[str, Path]) -> Dict[str, Any]:
    for key in ("models_config", "fewshot_examples", "gsm8k"):
        if not paths[key].exists():
            raise FileNotFoundError(f"Missing required input: {paths[key]}")
    logical_key = "syllogisms" if paths["syllogisms"].exists() else "sat"
    if not paths[logical_key].exists():
        raise FileNotFoundError("Missing both logical datasets: syllogisms and sat.")
    inputs = {
        "fewshot": load_json(paths["fewshot_examples"]),
        "gsm8k_records": load_json(paths["gsm8k"]),
        "logical_records": load_json(paths[logical_key]),
        "models_config": load_json(paths["models_config"]),
        "logical_key": logical_key,
    }
    inputs["schemas"] = {
        "fewshot": inspect_schema_records(inputs["fewshot"]),
        "gsm8k": inspect_schema_records(inputs["gsm8k_records"]),
        logical_key: inspect_schema_records(inputs["logical_records"]),
    }
    return inputs


def choose_base_model(models_config: Dict[str, Any]) -> str:
    downloaded = []
    for model_name, meta in (models_config.get("models") or {}).items():
        if isinstance(meta, dict) and meta.get("status") == "downloaded":
            downloaded.append((float(meta.get("parameters_millions", 0.0)), model_name))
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
        if (cache_dir / f"models--{name.replace('/', '--')}").exists():
            return {"name": name, "cached_locally": True}
    return {"name": candidates[0], "cached_locally": False, "fallback_candidates": candidates[1:]}


def resolve_best_compressed_format(task_dir: Path, base_model_name: str, logical_key: str) -> str:
    candidate_paths = [
        task_dir.parent / "revrun_20260419_003452_r01_task_01" / "per_condition_metrics.csv",
        task_dir.parent / "rev01_task_01" / "outputs" / "condition_summaries.csv",
    ]
    pandas = optional_package("pandas")
    if pandas is None:
        return "compressed_cot"
    for path in candidate_paths:
        if not path.exists():
            continue
        try:
            df = pandas.read_csv(path)
        except Exception:
            continue
        columns = set(df.columns)
        prompt_col = "prompt_style" if "prompt_style" in columns else "format" if "format" in columns else None
        model_col = "model" if "model" in columns else None
        dataset_col = "dataset" if "dataset" in columns else None
        metric_candidates = [col for col in ("exact_match", "accuracy") if col in columns]
        if not all([prompt_col, model_col, dataset_col]) or not metric_candidates:
            continue
        metric_col = metric_candidates[0]
        subset = df[df[model_col] == base_model_name].copy()
        if subset.empty:
            subset = df.copy()
        relevant = subset[subset[dataset_col].isin(["gsm8k", logical_key])]
        if relevant.empty:
            relevant = subset
        compressed_rows = relevant[relevant[prompt_col].astype(str).str.contains("compressed", case=False, na=False)]
        if not compressed_rows.empty:
            scores = compressed_rows.groupby(prompt_col, dropna=False)[metric_col].mean().sort_values(ascending=False)
            best = str(scores.index[0])
            if best:
                return best
    return "compressed_cot"


def derive_slice_sizes(paths: Dict[str, Path], inputs: Dict[str, Any]) -> Dict[str, int]:
    results_candidates = [
        paths["rev_task01_dir"] / "results.json",
        paths["project_root"] / "rev01_task_01" / "results.json",
    ]
    for path in results_candidates:
        if not path.exists():
            continue
        try:
            payload = load_json(path)
        except Exception:
            continue
        slice_sizes = payload.get("slice_sizes")
        if isinstance(slice_sizes, dict):
            sizes = {}
            for key in ("gsm8k", inputs["logical_key"]):
                value = slice_sizes.get(key)
                if isinstance(value, int) and value > 0:
                    sizes[key] = min(value, len(inputs[f"{key}_records"] if key == "gsm8k" else "logical_records"))
            if len(sizes) == 2:
                return sizes
    return {
        "gsm8k": min(200, len(inputs["gsm8k_records"])),
        inputs["logical_key"]: min(120, len(inputs["logical_records"])),
    }


def sample_records(records: Sequence[Dict[str, Any]], n: int, seed: int) -> List[Dict[str, Any]]:
    records = list(records)
    if len(records) <= n:
        return records
    rng = random.Random(seed)
    indices = list(range(len(records)))
    rng.shuffle(indices)
    indices = sorted(indices[:n])
    return [records[index] for index in indices]


def build_prompt(question: str, prompt_style: str, fewshot: Dict[str, Any]) -> str:
    style_examples = fewshot.get(prompt_style)
    if not isinstance(style_examples, list) or not style_examples:
        raise KeyError(f"Few-shot examples missing for style '{prompt_style}'")
    instructions = {
        "direct": "Answer the question directly. Output only the final answer.",
        "verbose_cot": "Solve the question with clear step-by-step reasoning, then end with 'Final answer: ...'.",
        "compressed_cot": "Solve the question with concise compressed reasoning, then end with 'Final answer: ...'.",
    }
    parts = [instructions[prompt_style]]
    for example in style_examples:
        q = normalize_space(example.get("question", ""))
        reasoning = str(example.get("reasoning", "")).strip()
        answer = str(example.get("answer", "")).strip()
        if prompt_style == "direct":
            parts.append(f"Q: {q}\nA: {answer}")
        else:
            parts.append(f"Q: {q}\nA: {reasoning}\nFinal answer: {answer}")
    if prompt_style == "direct":
        parts.append(f"Q: {question}\nA:")
    elif prompt_style == "verbose_cot":
        parts.append(f"Q: {question}\nA: Let's think step by step.")
    else:
        parts.append(f"Q: {question}\nA:")
    return "\n\n".join(parts)


def build_quantization_config(transformers_mod: Any, runtime: Dict[str, Any]) -> Optional[Any]:
    if runtime["packages"].get("bitsandbytes") is None:
        return None
    bnb_cls = getattr(transformers_mod, "BitsAndBytesConfig", None)
    if bnb_cls is None:
        return None
    for kwargs in ({"load_in_4bit": True}, {"load_in_8bit": True}):
        try:
            return bnb_cls(**kwargs)
        except Exception:
            continue
    return None


def load_model_and_tokenizer(
    model_name: str,
    cache_dir: Path,
    runtime: Dict[str, Any],
    prefer_local_files: bool,
) -> Tuple[Any, Any, str, Dict[str, Any]]:
    torch_mod = ensure_package("torch")
    transformers_mod = ensure_package("transformers")
    AutoTokenizer = transformers_mod.AutoTokenizer
    AutoModelForCausalLM = transformers_mod.AutoModelForCausalLM
    tokenizer_sig = inspect.signature(AutoTokenizer.from_pretrained)
    model_sig = inspect.signature(AutoModelForCausalLM.from_pretrained)
    tokenizer_kwargs: Dict[str, Any] = {"cache_dir": str(cache_dir), "trust_remote_code": False}
    model_kwargs: Dict[str, Any] = {"cache_dir": str(cache_dir), "trust_remote_code": False}
    if "local_files_only" in tokenizer_sig.parameters:
        tokenizer_kwargs["local_files_only"] = bool(prefer_local_files)
    if "local_files_only" in model_sig.parameters:
        model_kwargs["local_files_only"] = bool(prefer_local_files)
    if "low_cpu_mem_usage" in model_sig.parameters:
        model_kwargs["low_cpu_mem_usage"] = True
    tokenizer = AutoTokenizer.from_pretrained(model_name, **tokenizer_kwargs)
    if tokenizer.pad_token_id is None:
        if tokenizer.eos_token_id is not None:
            tokenizer.pad_token = tokenizer.eos_token
        else:
            tokenizer.add_special_tokens({"pad_token": "<|pad|>"})
    device = "cuda" if torch_mod.cuda.is_available() else "cpu"
    quant_config = None
    if device == "cuda":
        quant_config = build_quantization_config(transformers_mod, runtime)
        if quant_config is not None and "quantization_config" in model_sig.parameters:
            model_kwargs["quantization_config"] = quant_config
        elif "torch_dtype" in model_sig.parameters:
            model_kwargs["torch_dtype"] = torch_mod.float16
        if "device_map" in model_sig.parameters:
            model_kwargs["device_map"] = "auto"
    elif "torch_dtype" in model_sig.parameters:
        model_kwargs["torch_dtype"] = torch_mod.float32
    model = AutoModelForCausalLM.from_pretrained(model_name, **model_kwargs)
    if device == "cpu":
        model = model.to(device)
    if getattr(model, "config", None) is not None and getattr(model.config, "pad_token_id", None) is None:
        model.config.pad_token_id = tokenizer.pad_token_id
    resize_token_embeddings = getattr(model, "resize_token_embeddings", None)
    get_input_embeddings = getattr(model, "get_input_embeddings", None)
    if callable(resize_token_embeddings) and callable(get_input_embeddings):
        input_embeddings = get_input_embeddings()
        if input_embeddings is not None and len(tokenizer) > getattr(input_embeddings, "num_embeddings", 0):
            model.resize_token_embeddings(len(tokenizer))
    model.eval()
    return model, tokenizer, device, {
        "device": device,
        "local_files_only": bool(prefer_local_files),
        "quantized": quant_config is not None,
    }


def unload_model(model: Any, tokenizer: Any) -> None:
    del model
    del tokenizer
    gc.collect()
    torch_mod = optional_package("torch")
    if torch_mod is not None and torch_mod.cuda.is_available():
        try:
            torch_mod.cuda.empty_cache()
        except Exception:
            pass


def safe_to_device(batch: Dict[str, Any], device: str) -> Dict[str, Any]:
    if device != "cuda":
        return batch
    return {key: value.to(device) for key, value in batch.items()}


def generate_samples(
    model: Any,
    tokenizer: Any,
    device: str,
    prompt: str,
    max_new_tokens: int,
    decoding: str,
    sample_count: int,
    sampling_seed: int,
) -> List[Dict[str, Any]]:
    torch_mod = ensure_package("torch")
    encoded = tokenizer(prompt, return_tensors="pt", truncation=True, max_length=1024)
    encoded = safe_to_device(encoded, device)
    input_tokens = int(encoded["input_ids"].shape[1])
    common_kwargs: Dict[str, Any] = {
        "max_new_tokens": int(max_new_tokens),
        "pad_token_id": tokenizer.pad_token_id,
    }
    if tokenizer.eos_token_id is not None:
        common_kwargs["eos_token_id"] = tokenizer.eos_token_id
    outputs = []
    n_return_sequences = 1 if decoding == "greedy" else int(sample_count)
    generation_kwargs = dict(common_kwargs)
    if decoding == "greedy":
        generation_kwargs.update({"do_sample": False, "num_return_sequences": 1})
    else:
        generation_kwargs.update(
            {
                "do_sample": True,
                "temperature": 0.7,
                "top_p": 0.9,
                "num_return_sequences": n_return_sequences,
            }
        )
    if decoding != "greedy":
        torch_mod.manual_seed(int(sampling_seed))
        if torch_mod.cuda.is_available():
            torch_mod.cuda.manual_seed_all(int(sampling_seed))
    with torch_mod.no_grad():
        generated = model.generate(**encoded, **generation_kwargs)
    for idx in range(generated.shape[0]):
        generated_ids = generated[idx][input_tokens:]
        outputs.append(
            {
                "generated_text": tokenizer.decode(generated_ids, skip_special_tokens=True),
                "input_tokens": input_tokens,
                "output_tokens": int(generated_ids.shape[0]),
            }
        )
    return outputs


def majority_vote(predictions: Sequence[str]) -> Tuple[str, Dict[str, int]]:
    filtered = [prediction for prediction in predictions if prediction != ""]
    if not filtered:
        return "", {}
    counts = Counter(filtered)
    voted = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[0][0]
    return voted, dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def evaluate_condition(
    model: Any,
    tokenizer: Any,
    device: str,
    model_name: str,
    model_role: str,
    dataset_name: str,
    records: Sequence[Dict[str, Any]],
    prompt_style: str,
    fewshot: Dict[str, Any],
    decoding: str,
    sample_count: int,
    max_new_tokens: int,
    seed: int,
) -> List[Dict[str, Any]]:
    rows = []
    total = len(records)
    for idx, record in enumerate(records, start=1):
        question = str(record.get("question", "")).strip()
        gold_answer = normalize_gold_answer(record.get("answer", ""), dataset_name)
        prompt = build_prompt(question, prompt_style, fewshot)
        generation_error = None
        started = time.time()
        samples: List[Dict[str, Any]] = []
        safe_print(f"[{model_name}] {dataset_name} | {prompt_style} | {decoding} | {idx}/{total}")
        try:
            samples = generate_samples(
                model=model,
                tokenizer=tokenizer,
                device=device,
                prompt=prompt,
                max_new_tokens=max_new_tokens,
                decoding=decoding,
                sample_count=sample_count,
                sampling_seed=seed * 100000 + idx,
            )
        except Exception as exc:
            generation_error = f"{type(exc).__name__}: {exc}"
        sample_rows = []
        for sample_idx, sample in enumerate(samples):
            parsed = extract_final_answer(sample["generated_text"], dataset_name)
            adherence = classify_output(
                generated_text=sample["generated_text"],
                parsed_answer=parsed,
                dataset_name=dataset_name,
                prompt_style=prompt_style,
                output_tokens=sample["output_tokens"],
                max_new_tokens=max_new_tokens,
                generation_error=None,
            )
            sample_rows.append(
                {
                    "sample_index": sample_idx,
                    "generated_text": sample["generated_text"],
                    "parsed_answer": parsed,
                    "input_tokens": int(sample["input_tokens"]),
                    "output_tokens": int(sample["output_tokens"]),
                    "adherence": adherence,
                }
            )
        if decoding == "greedy":
            selected_sample = sample_rows[0] if sample_rows else None
            final_prediction = selected_sample["parsed_answer"] if selected_sample else ""
            vote_counts = {final_prediction: 1} if final_prediction else {}
            final_text = selected_sample["generated_text"] if selected_sample else ""
            input_tokens = int(selected_sample["input_tokens"]) if selected_sample else 0
            output_tokens = int(selected_sample["output_tokens"]) if selected_sample else 0
            adherence = (
                selected_sample["adherence"]
                if selected_sample is not None
                else classify_output("", "", dataset_name, prompt_style, 0, max_new_tokens, generation_error)
            )
        else:
            final_prediction, vote_counts = majority_vote([sample["parsed_answer"] for sample in sample_rows])
            chosen = None
            if final_prediction:
                for sample in sample_rows:
                    if sample["parsed_answer"] == final_prediction:
                        chosen = sample
                        break
            chosen = chosen or (sample_rows[0] if sample_rows else None)
            final_text = chosen["generated_text"] if chosen else ""
            input_tokens = sum(sample["input_tokens"] for sample in sample_rows)
            output_tokens = sum(sample["output_tokens"] for sample in sample_rows)
            adherence = classify_output(
                generated_text=final_text,
                parsed_answer=final_prediction,
                dataset_name=dataset_name,
                prompt_style=prompt_style,
                output_tokens=max(sample["output_tokens"] for sample in sample_rows) if sample_rows else 0,
                max_new_tokens=max_new_tokens,
                generation_error=generation_error,
            )
        exact_match = 1 if final_prediction == gold_answer and final_prediction != "" else 0
        rows.append(
            {
                "model": model_name,
                "model_role": model_role,
                "dataset": dataset_name,
                "prompt_style": prompt_style,
                "decoding": decoding,
                "seed": seed,
                "example_index": idx - 1,
                "question": question,
                "gold_answer": gold_answer,
                "predicted_answer": final_prediction,
                "exact_match": exact_match,
                "prompt_length_chars": len(prompt),
                "output_length_chars": len(final_text),
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "generation_seconds": round(time.time() - started, 6),
                "generation_error": generation_error or "",
                "raw_output": final_text,
                "sample_count": sample_count if decoding != "greedy" else 1,
                "vote_counts": vote_counts,
                "samples": sample_rows,
                **adherence,
            }
        )
    return rows


def aggregate_condition_rows(rows: Sequence[Dict[str, Any]], rng: random.Random) -> Dict[str, Any]:
    rows = list(rows)
    metrics = {
        "exact_match": [float(row["exact_match"]) for row in rows],
        "answer_rate": [float(row["answer_rate"]) for row in rows],
        "parseability": [float(row["parseable_output"]) for row in rows],
        "marker_rate": [float(row["marker_rate"]) for row in rows],
        "exact_schema_compliance": [float(row["exact_schema_compliance"]) for row in rows],
        "prompt_length_chars": [float(row["prompt_length_chars"]) for row in rows],
        "output_length_chars": [float(row["output_length_chars"]) for row in rows],
        "input_tokens": [float(row["input_tokens"]) for row in rows],
        "output_tokens": [float(row["output_tokens"]) for row in rows],
        "truncation_rate": [float(row["truncation_rate"]) for row in rows],
    }
    summary = {"n_examples": len(rows)}
    for metric_name, values in metrics.items():
        summary[metric_name] = mean(values)
        low, high = bootstrap_ci(values, rng)
        summary[f"{metric_name}_ci_low"] = low
        summary[f"{metric_name}_ci_high"] = high
    summary["zero_token_anomalies"] = sum(
        1 for row in rows if int(row.get("input_tokens", 0)) == 0 or int(row.get("output_tokens", 0)) == 0
    )
    summary["generation_error_count"] = sum(1 for row in rows if row.get("generation_error"))
    invalid_counts = Counter(str(row.get("invalid_output_category", "")) for row in rows)
    summary["invalid_output_counts"] = dict(sorted(invalid_counts.items()))
    return summary


def aggregate_seed_metrics(all_rows: Sequence[Dict[str, Any]], bootstrap_seed: int = 12345) -> List[Dict[str, Any]]:
    groups: Dict[Tuple[str, str, str, str, int], List[Dict[str, Any]]] = {}
    for row in all_rows:
        key = (row["model"], row["dataset"], row["prompt_style"], row["decoding"], int(row["seed"]))
        groups.setdefault(key, []).append(row)
    per_seed = []
    for key in sorted(groups):
        model_name, dataset_name, prompt_style, decoding, seed = key
        summary = aggregate_condition_rows(groups[key], random.Random(bootstrap_seed + seed))
        per_seed.append(
            {
                "model": model_name,
                "model_role": groups[key][0]["model_role"],
                "dataset": dataset_name,
                "prompt_style": prompt_style,
                "decoding": decoding,
                "seed": seed,
                **summary,
            }
        )
    return per_seed


def aggregate_condition_from_seed_rows(per_seed_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    groups: Dict[Tuple[str, str, str, str], List[Dict[str, Any]]] = {}
    for row in per_seed_rows:
        key = (row["model"], row["dataset"], row["prompt_style"], row["decoding"])
        groups.setdefault(key, []).append(row)
    metric_names = [
        "exact_match",
        "answer_rate",
        "parseability",
        "marker_rate",
        "exact_schema_compliance",
        "prompt_length_chars",
        "output_length_chars",
        "input_tokens",
        "output_tokens",
        "truncation_rate",
    ]
    per_condition = []
    for key in sorted(groups):
        model_name, dataset_name, prompt_style, decoding = key
        seed_rows = groups[key]
        summary = {
            "model": model_name,
            "model_role": seed_rows[0]["model_role"],
            "dataset": dataset_name,
            "prompt_style": prompt_style,
            "decoding": decoding,
            "n_seeds": len(seed_rows),
            "seed_list": ",".join(str(row["seed"]) for row in seed_rows),
            "n_examples_per_seed_mean": mean([float(row["n_examples"]) for row in seed_rows]),
            "zero_token_anomalies_total": int(sum(float(row["zero_token_anomalies"]) for row in seed_rows)),
            "generation_error_count_total": int(sum(float(row["generation_error_count"]) for row in seed_rows)),
        }
        invalid_categories = sorted(
            {category for row in seed_rows for category in row.get("invalid_output_counts", {}).keys()}
        )
        for metric_name in metric_names:
            values = [float(row.get(metric_name, 0.0)) for row in seed_rows]
            summary[metric_name] = mean(values)
            if len(values) > 1:
                summary[f"{metric_name}_seed_std"] = math.sqrt(
                    sum((value - summary[metric_name]) ** 2 for value in values) / (len(values) - 1)
                )
            else:
                summary[f"{metric_name}_seed_std"] = 0.0
        for category in invalid_categories:
            safe_key = re.sub(r"[^a-z0-9]+", "_", category.lower()).strip("_")
            values = [float(row.get("invalid_output_counts", {}).get(category, 0)) for row in seed_rows]
            summary[f"invalid_count__{safe_key}"] = mean(values)
        per_condition.append(summary)
    return per_condition


def build_comparison_table(per_condition_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    pandas = ensure_package("pandas")
    if not per_condition_rows:
        return []
    df = pandas.DataFrame(list(per_condition_rows))
    key_cols = ["dataset", "prompt_style", "decoding"]
    metric_cols = [
        col
        for col in df.columns
        if col not in {"model", "model_role", "dataset", "prompt_style", "decoding", "seed_list"}
    ]
    base_df = df[df["model_role"] == "base"].copy()
    inst_df = df[df["model_role"] == "instruction_tuned"].copy()
    if base_df.empty or inst_df.empty:
        return df.to_dict(orient="records")
    merged = base_df.merge(inst_df, on=key_cols, how="outer", suffixes=("_base", "_instruction"))
    rows = []
    for _, row in merged.iterrows():
        out = {
            "dataset": row.get("dataset"),
            "prompt_style": row.get("prompt_style"),
            "decoding": row.get("decoding"),
            "base_model": row.get("model_base"),
            "instruction_model": row.get("model_instruction"),
        }
        for metric in metric_cols:
            base_col = f"{metric}_base"
            inst_col = f"{metric}_instruction"
            if base_col in merged.columns:
                out[base_col] = row.get(base_col)
            if inst_col in merged.columns:
                out[inst_col] = row.get(inst_col)
            base_val = row.get(base_col)
            inst_val = row.get(inst_col)
            if isinstance(base_val, (int, float)) and isinstance(inst_val, (int, float)):
                out[f"{metric}_delta_instruction_minus_base"] = inst_val - base_val
        rows.append(out)
    return rows


def build_compact_table(per_condition_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows = []
    for row in per_condition_rows:
        rows.append(
            {
                "model": row.get("model"),
                "model_role": row.get("model_role"),
                "dataset": row.get("dataset"),
                "prompt_style": row.get("prompt_style"),
                "decoding": row.get("decoding"),
                "exact_match": row.get("exact_match"),
                "answer_rate": row.get("answer_rate"),
                "parseability": row.get("parseability"),
                "exact_schema_compliance": row.get("exact_schema_compliance"),
                "input_tokens": row.get("input_tokens"),
                "output_tokens": row.get("output_tokens"),
                "truncation_rate": row.get("truncation_rate"),
                "n_examples_per_seed_mean": row.get("n_examples_per_seed_mean"),
            }
        )
    return rows


def save_outputs(
    task_dir: Path,
    per_example_rows: Sequence[Dict[str, Any]],
    per_seed_rows: Sequence[Dict[str, Any]],
    per_condition_rows: Sequence[Dict[str, Any]],
    comparison_rows: Sequence[Dict[str, Any]],
    compact_rows: Sequence[Dict[str, Any]],
) -> Dict[str, str]:
    output_dir = task_dir / "outputs"
    output_dir.mkdir(exist_ok=True)
    paths = {
        "per_example_json": output_dir / "per_example_results.json",
        "per_seed_csv": output_dir / "per_seed_metrics.csv",
        "per_condition_csv": output_dir / "per_condition_metrics.csv",
        "comparison_csv": output_dir / "baseline_comparison_table.csv",
        "compact_csv": output_dir / "compact_baseline_table.csv",
    }
    write_json(paths["per_example_json"], list(per_example_rows))
    write_csv(paths["per_seed_csv"], list(per_seed_rows))
    write_csv(paths["per_condition_csv"], list(per_condition_rows))
    write_csv(paths["comparison_csv"], list(comparison_rows))
    write_csv(paths["compact_csv"], list(compact_rows))
    return {key: str(value.relative_to(task_dir)) for key, value in paths.items()}


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    start_time = time.time()
    paths = derive_paths(task_dir)
    runtime = inspect_runtime()
    per_example_rows: List[Dict[str, Any]] = []
    per_seed_rows: List[Dict[str, Any]] = []
    per_condition_rows: List[Dict[str, Any]] = []
    comparison_rows: List[Dict[str, Any]] = []
    compact_rows: List[Dict[str, Any]] = []
    errors: List[str] = []
    saved_files: Dict[str, str] = {}
    safe_print("Starting strong baseline check")
    safe_print(f"Task directory: {task_dir}")
    try:
        inputs = load_required_inputs(paths)
        runtime_ready, missing_blockers = ensure_runtime_ready(runtime)
        if not runtime_ready:
            raise RuntimeError(f"Missing required packages: {', '.join(missing_blockers)}")
        missing_prompt_keys = sorted({"direct", "verbose_cot", "compressed_cot"}.difference(inputs["fewshot"].keys()))
        if missing_prompt_keys:
            raise KeyError(f"Missing prompt template groups in fewshot_examples.json: {missing_prompt_keys}")
        base_model_name = choose_base_model(inputs["models_config"])
        instruction_model = choose_instruction_model(paths["model_cache_dir"])
        best_compressed = resolve_best_compressed_format(task_dir, base_model_name, inputs["logical_key"])
        prompt_styles = ["direct", "verbose_cot", best_compressed]
        slice_sizes = derive_slice_sizes(paths, inputs)
        dataset_sources = {
            "gsm8k": list(inputs["gsm8k_records"]),
            inputs["logical_key"]: list(inputs["logical_records"]),
        }
        seeds = [11, 17, 23]
        sample_count = 5
        max_new_tokens_by_style = {
            "direct": 32,
            "verbose_cot": 160,
            "compressed_cot": 96,
        }
        if best_compressed not in max_new_tokens_by_style:
            max_new_tokens_by_style[best_compressed] = 96
        models_to_run = [
            {"name": base_model_name, "role": "base", "prefer_local_files": True},
            {
                "name": instruction_model["name"],
                "role": "instruction_tuned",
                "prefer_local_files": bool(instruction_model.get("cached_locally", False)),
            },
        ]
        safe_print(f"Base model: {base_model_name}")
        safe_print(f"Instruction model: {instruction_model['name']}")
        safe_print(f"Prompt styles: {prompt_styles}")
        safe_print(f"Slice sizes: {slice_sizes}")
        for model_spec in models_to_run:
            model = tokenizer = None
            try:
                safe_print(f"Loading model: {model_spec['name']}")
                model, tokenizer, device, load_meta = load_model_and_tokenizer(
                    model_name=model_spec["name"],
                    cache_dir=paths["model_cache_dir"],
                    runtime=runtime,
                    prefer_local_files=model_spec["prefer_local_files"],
                )
                for dataset_name, dataset_records in dataset_sources.items():
                    target_size = slice_sizes[dataset_name]
                    for prompt_style in prompt_styles:
                        for decoding in ("greedy", "self_consistency"):
                            for seed in seeds:
                                selected_records = sample_records(dataset_records, target_size, seed)
                                rows = evaluate_condition(
                                    model=model,
                                    tokenizer=tokenizer,
                                    device=device,
                                    model_name=model_spec["name"],
                                    model_role=model_spec["role"],
                                    dataset_name=dataset_name,
                                    records=selected_records,
                                    prompt_style=prompt_style,
                                    fewshot=inputs["fewshot"],
                                    decoding=decoding,
                                    sample_count=sample_count,
                                    max_new_tokens=max_new_tokens_by_style[prompt_style],
                                    seed=seed,
                                )
                                for row in rows:
                                    row["model_device"] = load_meta["device"]
                                    row["local_files_only"] = load_meta["local_files_only"]
                                    row["quantized"] = load_meta["quantized"]
                                per_example_rows.extend(rows)
            except Exception as exc:
                errors.append(f"Model failure for {model_spec['name']}: {type(exc).__name__}: {exc}")
                safe_print(errors[-1])
            finally:
                if model is not None and tokenizer is not None:
                    unload_model(model, tokenizer)
        per_seed_rows = aggregate_seed_metrics(per_example_rows)
        per_condition_rows = aggregate_condition_from_seed_rows(per_seed_rows)
        comparison_rows = build_comparison_table(per_condition_rows)
        compact_rows = build_compact_table(per_condition_rows)
        saved_files = save_outputs(
            task_dir=task_dir,
            per_example_rows=per_example_rows,
            per_seed_rows=per_seed_rows,
            per_condition_rows=per_condition_rows,
            comparison_rows=comparison_rows,
            compact_rows=compact_rows,
        )
        results_payload = {
            "task": "strong_baseline_check_self_consistency_and_instruction_tuned_small_model",
            "created_at": utc_now_iso(),
            "status": "ok" if per_condition_rows and not errors else ("partial" if per_condition_rows else "failed"),
            "elapsed_seconds": round(time.time() - start_time, 6),
            "runtime": runtime,
            "paths": {key: str(value) for key, value in paths.items()},
            "input_schemas": inputs["schemas"],
            "config": {
                "base_model": base_model_name,
                "instruction_model": instruction_model,
                "logical_dataset": inputs["logical_key"],
                "slice_sizes": slice_sizes,
                "prompt_styles": prompt_styles,
                "decodings": ["greedy", "self_consistency"],
                "self_consistency_sample_count": sample_count,
                "seeds": seeds,
                "max_new_tokens_by_style": max_new_tokens_by_style,
            },
            "saved_files": saved_files,
            "summary": {
                "n_per_example_rows": len(per_example_rows),
                "n_per_seed_rows": len(per_seed_rows),
                "n_per_condition_rows": len(per_condition_rows),
                "comparison_row_count": len(comparison_rows),
            },
            "condition_table_preview": per_condition_rows[:10],
            "comparison_table_preview": comparison_rows[:10],
            "errors": errors,
        }
        write_json(task_dir / "results.json", results_payload)
        safe_print(f"Saved: {task_dir / 'results.json'}")
        return 0 if per_condition_rows else 1
    except Exception as exc:
        errors.append(f"{type(exc).__name__}: {exc}")
        write_json(
            task_dir / "results.json",
            {
                "task": "strong_baseline_check_self_consistency_and_instruction_tuned_small_model",
                "created_at": utc_now_iso(),
                "status": "failed",
                "elapsed_seconds": round(time.time() - start_time, 6),
                "runtime": runtime,
                "paths": {key: str(value) for key, value in paths.items()},
                "saved_files": saved_files,
                "errors": errors,
            },
        )
        safe_print(errors[-1])
        return 1


if __name__ == "__main__":
    raise SystemExit(main())