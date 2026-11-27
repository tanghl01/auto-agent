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
from typing import Any, Dict, List, Optional, Sequence, Tuple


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
        with path.open("w", encoding="utf-8", newline="") as handle:
            handle.write("")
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


def optional_import(name: str) -> Any:
    try:
        return importlib.import_module(name)
    except Exception:
        return None


def inspect_schema_records(records: Any) -> Dict[str, Any]:
    if isinstance(records, list) and records and all(isinstance(x, dict) for x in records):
        columns = sorted({key for row in records for key in row.keys()})
    elif isinstance(records, dict):
        columns = sorted(records.keys())
    else:
        columns = []
    families = {}
    for prefix in ("risk_at_cov_", "coverage_", "threshold_", "delta_"):
        matches = sorted(col for col in columns if col.startswith(prefix))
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
    rendered = f"{value:.12f}".rstrip("0").rstrip(".")
    return rendered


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
    text = text or ""
    patterns = [
        r"final answer\s*[:\-]\s*([^\n]+)",
        r"the answer is\s*([^\n]+)",
        r"answer\s*[:\-]\s*([^\n]+)",
    ]
    candidate = ""
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            candidate = match.group(1).strip()
            break
    if not candidate:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        candidate = lines[-1] if lines else text.strip()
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
    marker_rate = 1 if marker_count > 0 else 0
    parseable = bool(parsed_answer)
    truncation = bool(max_new_tokens > 0 and output_tokens >= max_new_tokens)
    if dataset_name == "gsm8k":
        valid_value = normalize_numeric_string(parsed_answer) is not None
    else:
        valid_value = parsed_answer in {"yes", "no"}
    if prompt_style == "direct":
        schema_ok = parseable and valid_value and marker_count == 0 and len(lines) <= 1
    else:
        schema_ok = parseable and valid_value and marker_count == 1
    if generation_error:
        category = "generation_error"
    elif not stripped:
        category = "empty_output"
    elif truncation:
        category = "truncated"
    elif not parseable:
        category = "unparseable_output"
    elif not valid_value:
        category = "invalid_answer_value"
    elif not schema_ok:
        category = "schema_violation"
    else:
        category = "ok"
    return {
        "answer_rate": 1 if stripped else 0,
        "parseable_output": 1 if parseable else 0,
        "marker_rate": marker_rate,
        "exact_schema_compliance": 1 if schema_ok else 0,
        "truncation_rate": 1 if truncation else 0,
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


def bootstrap_ci(
    values: Sequence[float],
    rng: random.Random,
    n_bootstrap: int = 1000,
    alpha: float = 0.05,
) -> Tuple[float, float]:
    values = list(values)
    if not values:
        return 0.0, 0.0
    if len(values) == 1:
        return float(values[0]), float(values[0])
    n = len(values)
    estimates = []
    for _ in range(n_bootstrap):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        estimates.append(mean(sample))
    estimates.sort()
    return percentile(estimates, alpha / 2.0), percentile(estimates, 1.0 - alpha / 2.0)


def choose_project_root(task_dir: Path) -> Path:
    for candidate in (task_dir.parent, task_dir.parent.parent):
        if (candidate / "task_01").exists() and (candidate / "task_02").exists():
            return candidate
    return task_dir.parent


def derive_paths(task_dir: Path) -> Dict[str, Path]:
    project_root = choose_project_root(task_dir)
    task02_dir = project_root / "task_02"
    task01_dir = project_root / "task_01"
    outputs = {
        "task_dir": task_dir,
        "project_root": project_root,
        "task01_dir": task01_dir,
        "task02_dir": task02_dir,
        "models_config": task01_dir / "models_config.json",
        "model_cache_dir": task01_dir / "models",
        "fewshot_examples": task02_dir / "data" / "fewshot_examples.json",
        "gsm8k": task02_dir / "data" / "gsm8k_500.json",
        "syllogisms": task02_dir / "data" / "syllogisms_300.json",
        "sat": task02_dir / "data" / "sat_200.json",
    }
    return outputs


def discover_prior_artifacts(project_root: Path, task_dir: Path) -> List[Path]:
    candidates = []
    search_roots = [
        project_root / "task_03" / "results",
        project_root / "task_04" / "results",
        project_root / "task_05" / "results",
        project_root / "rev01_task_01" / "outputs",
        project_root / "rev01_task_02" / "outputs",
        task_dir,
    ]
    for root in search_roots:
        if not root.exists():
            continue
        for path in sorted(root.glob("*.json")):
            candidates.append(path)
        for path in sorted(root.glob("*.csv")):
            candidates.append(path)
    seen = set()
    unique = []
    for path in candidates:
        resolved = str(path.resolve())
        if resolved not in seen:
            unique.append(path)
            seen.add(resolved)
    return unique


def inspect_json_artifact(path: Path) -> Dict[str, Any]:
    report = {
        "path": str(path),
        "artifact_type": "json",
        "exists": path.exists(),
        "row_count": 0,
        "schema": {"columns": [], "families": {}},
        "anomaly_counts": {},
        "flagged": False,
    }
    if not path.exists():
        report["flagged"] = True
        report["anomaly_counts"] = {"missing_file": 1}
        return report
    try:
        payload = load_json(path)
    except Exception as exc:
        report["flagged"] = True
        report["anomaly_counts"] = {"unreadable_json": 1}
        report["error"] = f"{type(exc).__name__}: {exc}"
        return report
    report["schema"] = inspect_schema_records(payload)
    rows = payload if isinstance(payload, list) else [payload] if isinstance(payload, dict) else []
    report["row_count"] = len(rows)
    anomaly_counts: Dict[str, int] = Counter()
    for row in rows:
        if not isinstance(row, dict):
            continue
        keys = row.keys()
        token_keys = [k for k in keys if "token" in k.lower()]
        for token_key in token_keys:
            value = row.get(token_key)
            if isinstance(value, (int, float)) and value == 0:
                anomaly_counts[f"zero_{token_key}"] += 1
        for key in ("generated_text", "output_text", "decoded_text", "prompt"):
            if key in row and not str(row.get(key) or "").strip():
                anomaly_counts[f"empty_{key}"] += 1
    report["anomaly_counts"] = dict(sorted(anomaly_counts.items()))
    report["flagged"] = bool(report["anomaly_counts"])
    return report


def inspect_csv_artifact(path: Path) -> Dict[str, Any]:
    report = {
        "path": str(path),
        "artifact_type": "csv",
        "exists": path.exists(),
        "row_count": 0,
        "schema": {"columns": [], "families": {}},
        "anomaly_counts": {},
        "flagged": False,
    }
    if not path.exists():
        report["flagged"] = True
        report["anomaly_counts"] = {"missing_file": 1}
        return report
    try:
        with path.open("r", encoding="utf-8", errors="replace", newline="") as handle:
            reader = csv.DictReader(handle)
            rows = list(reader)
    except Exception as exc:
        report["flagged"] = True
        report["anomaly_counts"] = {"unreadable_csv": 1}
        report["error"] = f"{type(exc).__name__}: {exc}"
        return report
    report["row_count"] = len(rows)
    report["schema"] = inspect_schema_records(rows)
    anomaly_counts: Dict[str, int] = Counter()
    for row in rows:
        for key, value in row.items():
            if key and "token" in key.lower():
                stripped = str(value or "").strip()
                if stripped == "0":
                    anomaly_counts[f"zero_{key}"] += 1
    report["anomaly_counts"] = dict(sorted(anomaly_counts.items()))
    report["flagged"] = bool(report["anomaly_counts"])
    return report


def audit_prior_artifacts(project_root: Path, task_dir: Path) -> Dict[str, Any]:
    artifacts = discover_prior_artifacts(project_root, task_dir)
    reports = []
    for path in artifacts:
        if path.suffix.lower() == ".json":
            reports.append(inspect_json_artifact(path))
        elif path.suffix.lower() == ".csv":
            reports.append(inspect_csv_artifact(path))
    flagged = [report for report in reports if report.get("flagged")]
    return {
        "created_at": utc_now_iso(),
        "artifact_count": len(reports),
        "flagged_count": len(flagged),
        "flagged_paths": [report["path"] for report in flagged],
        "reports": reports,
    }


def load_required_inputs(paths: Dict[str, Path]) -> Dict[str, Any]:
    required = ["models_config", "fewshot_examples", "gsm8k"]
    for key in required:
        if not paths[key].exists():
            raise FileNotFoundError(f"Missing required input: {paths[key]}")
    logical_key = "syllogisms" if paths["syllogisms"].exists() else "sat"
    if not paths[logical_key].exists():
        raise FileNotFoundError("Missing both logical datasets: syllogisms and sat.")
    fewshot = load_json(paths["fewshot_examples"])
    gsm8k_records = load_json(paths["gsm8k"])
    logical_records = load_json(paths[logical_key])
    models_config = load_json(paths["models_config"])
    return {
        "logical_key": logical_key,
        "fewshot": fewshot,
        "gsm8k_records": gsm8k_records,
        "logical_records": logical_records,
        "models_config": models_config,
        "schemas": {
            "fewshot": inspect_schema_records(fewshot),
            "gsm8k": inspect_schema_records(gsm8k_records),
            logical_key: inspect_schema_records(logical_records),
        },
    }


def choose_models(models_config: Dict[str, Any]) -> List[str]:
    model_rows = []
    for model_name, meta in (models_config.get("models") or {}).items():
        if isinstance(meta, dict) and meta.get("status") == "downloaded":
            model_rows.append((float(meta.get("parameters_millions", 0.0)), model_name))
    model_rows.sort(key=lambda item: (item[0], item[1]))
    return [name for _, name in model_rows]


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


def sample_records(records: Sequence[Dict[str, Any]], n: int, seed: int) -> List[Dict[str, Any]]:
    records = list(records)
    if len(records) <= n:
        return records
    rng = random.Random(seed)
    indices = list(range(len(records)))
    rng.shuffle(indices)
    indices = sorted(indices[:n])
    return [records[i] for i in indices]


def inspect_runtime() -> Dict[str, Any]:
    packages = {}
    for name in (
        "transformers",
        "datasets",
        "accelerate",
        "peft",
        "torch",
        "numpy",
        "pandas",
        "scikit-learn",
    ):
        packages[name] = get_version(name)
    signatures = {}
    transformers_mod = optional_import("transformers")
    if transformers_mod is not None:
        signatures["AutoTokenizer.from_pretrained"] = str(
            inspect.signature(transformers_mod.AutoTokenizer.from_pretrained)
        )
        signatures["AutoModelForCausalLM.from_pretrained"] = str(
            inspect.signature(transformers_mod.AutoModelForCausalLM.from_pretrained)
        )
    return {
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
        "packages": packages,
        "api_signatures": signatures,
    }


def ensure_runtime_ready(runtime: Dict[str, Any]) -> Tuple[bool, List[str]]:
    missing = [name for name, version in runtime["packages"].items() if version is None]
    needed = {"transformers", "torch"}
    blocking = [name for name in missing if name in needed]
    return len(blocking) == 0, blocking


def model_cache_subdir(cache_dir: Path, model_name: str) -> Path:
    return cache_dir / f"models--{model_name.replace('/', '--')}"


def load_model_and_tokenizer(model_name: str, cache_dir: Path) -> Tuple[Any, Any, str, Dict[str, Any]]:
    transformers_mod = importlib.import_module("transformers")
    torch_mod = importlib.import_module("torch")
    AutoTokenizer = transformers_mod.AutoTokenizer
    AutoModelForCausalLM = transformers_mod.AutoModelForCausalLM
    tokenizer_sig = inspect.signature(AutoTokenizer.from_pretrained)
    model_sig = inspect.signature(AutoModelForCausalLM.from_pretrained)
    tokenizer_kwargs: Dict[str, Any] = {"cache_dir": str(cache_dir), "trust_remote_code": False}
    model_kwargs: Dict[str, Any] = {"cache_dir": str(cache_dir), "trust_remote_code": False}
    if "local_files_only" in tokenizer_sig.parameters:
        tokenizer_kwargs["local_files_only"] = True
    if "local_files_only" in model_sig.parameters:
        model_kwargs["local_files_only"] = True
    if "low_cpu_mem_usage" in model_sig.parameters:
        model_kwargs["low_cpu_mem_usage"] = True
    device = "cuda" if torch_mod.cuda.is_available() else "cpu"
    if "torch_dtype" in model_sig.parameters:
        model_kwargs["torch_dtype"] = torch_mod.float16 if device == "cuda" else torch_mod.float32
    if device == "cuda" and "device_map" in model_sig.parameters:
        model_kwargs["device_map"] = "auto"
    tokenizer = AutoTokenizer.from_pretrained(model_name, **tokenizer_kwargs)
    if tokenizer.pad_token_id is None:
        if tokenizer.eos_token_id is not None:
            tokenizer.pad_token = tokenizer.eos_token
        else:
            tokenizer.add_special_tokens({"pad_token": "<|pad|>"})
    model = AutoModelForCausalLM.from_pretrained(model_name, **model_kwargs)
    if device == "cpu":
        model = model.to(device)
    if getattr(model, "config", None) is not None and getattr(model.config, "pad_token_id", None) is None:
        model.config.pad_token_id = tokenizer.pad_token_id
    model.eval()
    meta = {
        "device": device,
        "cache_dir": str(cache_dir),
        "cache_subdir": str(model_cache_subdir(cache_dir, model_name)),
        "local_files_only": True,
    }
    return model, tokenizer, device, meta


def unload_model(model: Any, tokenizer: Any) -> None:
    del model
    del tokenizer
    gc.collect()
    torch_mod = optional_import("torch")
    if torch_mod is not None and torch_mod.cuda.is_available():
        try:
            torch_mod.cuda.empty_cache()
        except Exception:
            pass


def generate_text(
    model: Any,
    tokenizer: Any,
    device: str,
    prompt: str,
    max_new_tokens: int,
) -> Dict[str, Any]:
    torch_mod = importlib.import_module("torch")
    encoded = tokenizer(prompt, return_tensors="pt", truncation=True, max_length=1024)
    if device == "cuda":
        encoded = {key: value.to(device) for key, value in encoded.items()}
    input_token_count = int(encoded["input_ids"].shape[1])
    kwargs = {
        "max_new_tokens": max_new_tokens,
        "do_sample": False,
        "pad_token_id": tokenizer.pad_token_id,
    }
    if tokenizer.eos_token_id is not None:
        kwargs["eos_token_id"] = tokenizer.eos_token_id
    with torch_mod.no_grad():
        output = model.generate(**encoded, **kwargs)
    generated_ids = output[0][input_token_count:]
    generated_text = tokenizer.decode(generated_ids, skip_special_tokens=True)
    return {
        "generated_text": generated_text,
        "input_tokens": input_token_count,
        "output_tokens": int(generated_ids.shape[0]),
    }


def evaluate_condition(
    model: Any,
    tokenizer: Any,
    device: str,
    model_name: str,
    dataset_name: str,
    records: Sequence[Dict[str, Any]],
    prompt_style: str,
    fewshot: Dict[str, Any],
    max_new_tokens: int,
    seed: int,
) -> List[Dict[str, Any]]:
    rows = []
    total = len(records)
    for idx, record in enumerate(records, start=1):
        question = str(record.get("question", "")).strip()
        gold_answer = normalize_gold_answer(record.get("answer", ""), dataset_name)
        prompt = build_prompt(question, prompt_style, fewshot)
        safe_print(f"[seed={seed}] {model_name} | {dataset_name} | {prompt_style} | {idx}/{total}")
        generated_text = ""
        input_tokens = 0
        output_tokens = 0
        error_message = None
        started = time.time()
        try:
            sample = generate_text(
                model=model,
                tokenizer=tokenizer,
                device=device,
                prompt=prompt,
                max_new_tokens=max_new_tokens,
            )
            generated_text = sample["generated_text"]
            input_tokens = sample["input_tokens"]
            output_tokens = sample["output_tokens"]
        except Exception as exc:
            error_message = f"{type(exc).__name__}: {exc}"
        parsed_answer = extract_final_answer(generated_text, dataset_name)
        adherence = classify_output(
            generated_text=generated_text,
            parsed_answer=parsed_answer,
            dataset_name=dataset_name,
            prompt_style=prompt_style,
            output_tokens=output_tokens,
            max_new_tokens=max_new_tokens,
            generation_error=error_message,
        )
        exact_match = 1 if parsed_answer == gold_answer and parsed_answer != "" else 0
        rows.append(
            {
                "model": model_name,
                "dataset": dataset_name,
                "prompt_style": prompt_style,
                "seed": seed,
                "example_index": idx - 1,
                "question": question,
                "gold_answer": gold_answer,
                "predicted_answer": parsed_answer,
                "exact_match": exact_match,
                "prompt_length_chars": len(prompt),
                "output_length_chars": len(generated_text),
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "generation_seconds": round(time.time() - started, 6),
                "generation_error": error_message or "",
                "raw_output": generated_text,
                **adherence,
            }
        )
    return rows


def aggregate_condition_rows(
    rows: Sequence[Dict[str, Any]],
    rng: random.Random,
) -> Dict[str, Any]:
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
        1
        for row in rows
        if int(row.get("input_tokens", 0)) == 0 or int(row.get("output_tokens", 0)) == 0
    )
    summary["generation_error_count"] = sum(1 for row in rows if row.get("generation_error"))
    return summary


def aggregate_seed_metrics(
    all_rows: Sequence[Dict[str, Any]],
    bootstrap_seed: int = 12345,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    groups: Dict[Tuple[str, str, str, int], List[Dict[str, Any]]] = {}
    for row in all_rows:
        key = (row["model"], row["dataset"], row["prompt_style"], int(row["seed"]))
        groups.setdefault(key, []).append(row)
    per_seed = []
    for key in sorted(groups):
        model_name, dataset_name, prompt_style, seed = key
        summary = aggregate_condition_rows(groups[key], random.Random(bootstrap_seed + seed))
        per_seed.append(
            {
                "model": model_name,
                "dataset": dataset_name,
                "prompt_style": prompt_style,
                "seed": seed,
                **summary,
            }
        )
    condition_groups: Dict[Tuple[str, str, str], List[Dict[str, Any]]] = {}
    for row in per_seed:
        key = (row["model"], row["dataset"], row["prompt_style"])
        condition_groups.setdefault(key, []).append(row)
    per_condition = []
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
    for key in sorted(condition_groups):
        model_name, dataset_name, prompt_style = key
        seed_rows = condition_groups[key]
        summary = {
            "model": model_name,
            "dataset": dataset_name,
            "prompt_style": prompt_style,
            "n_seeds": len(seed_rows),
            "seed_list": ",".join(str(row["seed"]) for row in seed_rows),
            "n_examples_per_seed_mean": mean([float(row["n_examples"]) for row in seed_rows]),
            "zero_token_anomalies_total": int(sum(float(row["zero_token_anomalies"]) for row in seed_rows)),
            "generation_error_count_total": int(sum(float(row["generation_error_count"]) for row in seed_rows)),
        }
        for metric_name in metric_names:
            values = [float(row[metric_name]) for row in seed_rows]
            summary[metric_name] = mean(values)
            if len(values) > 1:
                summary[f"{metric_name}_seed_std"] = math.sqrt(
                    sum((value - summary[metric_name]) ** 2 for value in values) / (len(values) - 1)
                )
            else:
                summary[f"{metric_name}_seed_std"] = 0.0
        per_condition.append(summary)
    return per_seed, per_condition


def aggregate_condition_from_seed_rows(per_seed_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    condition_groups: Dict[Tuple[str, str, str], List[Dict[str, Any]]] = {}
    for row in per_seed_rows:
        key = (row["model"], row["dataset"], row["prompt_style"])
        condition_groups.setdefault(key, []).append(row)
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
    for key in sorted(condition_groups):
        model_name, dataset_name, prompt_style = key
        seed_rows = condition_groups[key]
        summary = {
            "model": model_name,
            "dataset": dataset_name,
            "prompt_style": prompt_style,
            "n_seeds": len(seed_rows),
            "seed_list": ",".join(str(row["seed"]) for row in seed_rows),
            "n_examples_per_seed_mean": mean([float(row.get("n_examples", 0)) for row in seed_rows]),
            "zero_token_anomalies_total": int(sum(float(row.get("zero_token_anomalies", 0)) for row in seed_rows)),
            "generation_error_count_total": int(sum(float(row.get("generation_error_count", 0)) for row in seed_rows)),
        }
        for metric_name in metric_names:
            values = [float(row.get(metric_name, 0.0)) for row in seed_rows]
            summary[metric_name] = mean(values)
            if len(values) > 1:
                summary[f"{metric_name}_seed_std"] = math.sqrt(
                    sum((value - summary[metric_name]) ** 2 for value in values) / (len(values) - 1)
                )
            else:
                summary[f"{metric_name}_seed_std"] = 0.0
        per_condition.append(summary)
    return per_condition


def save_outputs(
    task_dir: Path,
    audit_report: Dict[str, Any],
    per_example_rows: Sequence[Dict[str, Any]],
    per_seed_rows: Sequence[Dict[str, Any]],
    per_condition_rows: Sequence[Dict[str, Any]],
    results_payload: Dict[str, Any],
) -> None:
    write_json(task_dir / "audit_report.json", audit_report)
    write_json(task_dir / "per_example_results.json", list(per_example_rows))
    write_csv(task_dir / "per_seed_metrics.csv", list(per_seed_rows))
    write_csv(task_dir / "per_condition_metrics.csv", list(per_condition_rows))
    write_json(task_dir / "results.json", results_payload)


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    paths = derive_paths(task_dir)
    runtime = inspect_runtime()
    audit_report = audit_prior_artifacts(paths["project_root"], task_dir)
    per_example_rows: List[Dict[str, Any]] = []
    per_seed_rows: List[Dict[str, Any]] = []
    per_condition_rows: List[Dict[str, Any]] = []
    errors: List[str] = []
    safe_print("Starting evaluation audit and compact rerun")
    safe_print(f"Task directory: {task_dir}")
    safe_print(f"Project root: {paths['project_root']}")
    try:
        inputs = load_required_inputs(paths)
    except Exception as exc:
        errors.append(f"{type(exc).__name__}: {exc}")
        results_payload = {
            "status": "failed",
            "created_at": utc_now_iso(),
            "runtime": runtime,
            "paths": {key: str(value) for key, value in paths.items()},
            "audit_report_path": str(task_dir / "audit_report.json"),
            "errors": errors,
        }
        save_outputs(task_dir, audit_report, per_example_rows, per_seed_rows, per_condition_rows, results_payload)
        safe_print("Failed during input loading.")
        return 1

    runtime_ready, missing_blockers = ensure_runtime_ready(runtime)
    if not runtime_ready:
        errors.append(f"Missing required packages for generation: {', '.join(missing_blockers)}")
        results_payload = {
            "status": "failed",
            "created_at": utc_now_iso(),
            "runtime": runtime,
            "paths": {key: str(value) for key, value in paths.items()},
            "input_schemas": inputs["schemas"],
            "audit_report_path": str(task_dir / "audit_report.json"),
            "errors": errors,
        }
        save_outputs(task_dir, audit_report, per_example_rows, per_seed_rows, per_condition_rows, results_payload)
        safe_print("Blocked by missing local ML packages; audit report was still saved.")
        return 1

    try:
        available_models = choose_models(inputs["models_config"])
        prompt_styles = ["direct", "verbose_cot", "compressed_cot"]
        seeds = [11, 17, 23, 31, 47]
        dataset_sources = {
            "gsm8k": list(inputs["gsm8k_records"]),
            inputs["logical_key"]: list(inputs["logical_records"]),
        }
        target_sizes = {
            "gsm8k": min(200, len(dataset_sources["gsm8k"])),
            inputs["logical_key"]: min(120, len(dataset_sources[inputs["logical_key"]])),
        }
        max_new_tokens_by_style = {
            "direct": 32,
            "verbose_cot": 160,
            "compressed_cot": 96,
        }
        evaluation_plan = []
        for model_name in available_models:
            for dataset_name in dataset_sources:
                for prompt_style in prompt_styles:
                    for seed in seeds:
                        evaluation_plan.append(
                            {
                                "model": model_name,
                                "dataset": dataset_name,
                                "prompt_style": prompt_style,
                                "seed": seed,
                                "n_examples": target_sizes[dataset_name],
                            }
                        )
        safe_print(f"Prepared {len(evaluation_plan)} conditions across {len(available_models)} models.")

        for model_name in available_models:
            safe_print(f"Loading model: {model_name}")
            model = tokenizer = device = load_meta = None
            try:
                model, tokenizer, device, load_meta = load_model_and_tokenizer(model_name, paths["model_cache_dir"])
            except Exception as exc:
                error_message = f"Model load failed for {model_name}: {type(exc).__name__}: {exc}"
                errors.append(error_message)
                safe_print(error_message)
                for dataset_name in dataset_sources:
                    for prompt_style in prompt_styles:
                        for seed in seeds:
                            per_seed_rows.append(
                                {
                                    "model": model_name,
                                    "dataset": dataset_name,
                                    "prompt_style": prompt_style,
                                    "seed": seed,
                                    "n_examples": 0,
                                    "exact_match": 0.0,
                                    "answer_rate": 0.0,
                                    "parseability": 0.0,
                                    "marker_rate": 0.0,
                                    "exact_schema_compliance": 0.0,
                                    "prompt_length_chars": 0.0,
                                    "output_length_chars": 0.0,
                                    "input_tokens": 0.0,
                                    "output_tokens": 0.0,
                                    "truncation_rate": 0.0,
                                    "zero_token_anomalies": 0,
                                    "generation_error_count": 1,
                                }
                            )
                continue
            try:
                for dataset_name, dataset_records in dataset_sources.items():
                    for prompt_style in prompt_styles:
                        max_new_tokens = max_new_tokens_by_style[prompt_style]
                        for seed in seeds:
                            seed_records = sample_records(dataset_records, target_sizes[dataset_name], seed)
                            rows = evaluate_condition(
                                model=model,
                                tokenizer=tokenizer,
                                device=device,
                                model_name=model_name,
                                dataset_name=dataset_name,
                                records=seed_records,
                                prompt_style=prompt_style,
                                fewshot=inputs["fewshot"],
                                max_new_tokens=max_new_tokens,
                                seed=seed,
                            )
                            for row in rows:
                                row["model_device"] = load_meta["device"]
                                row["local_files_only"] = load_meta["local_files_only"]
                            per_example_rows.extend(rows)
            finally:
                if model is not None and tokenizer is not None:
                    unload_model(model, tokenizer)

        derived_per_seed, _ = aggregate_seed_metrics(per_example_rows)
        existing_seed_keys = {
            (row["model"], row["dataset"], row["prompt_style"], row["seed"]) for row in derived_per_seed
        }
        for row in per_seed_rows:
            key = (row["model"], row["dataset"], row["prompt_style"], row["seed"])
            if key not in existing_seed_keys:
                derived_per_seed.append(row)
        per_seed_rows = sorted(
            derived_per_seed,
            key=lambda row: (row["model"], row["dataset"], row["prompt_style"], int(row["seed"])),
        )
        per_condition_rows = sorted(
            aggregate_condition_from_seed_rows(per_seed_rows),
            key=lambda row: (row["model"], row["dataset"], row["prompt_style"]),
        )
        repaired_conditions = [
            row
            for row in per_condition_rows
            if int(row.get("zero_token_anomalies_total", 0)) == 0
            and int(row.get("generation_error_count_total", 0)) == 0
        ]
        results_payload = {
            "status": "ok" if not errors else "partial",
            "created_at": utc_now_iso(),
            "runtime": runtime,
            "paths": {key: str(value) for key, value in paths.items()},
            "input_schemas": inputs["schemas"],
            "logical_dataset": inputs["logical_key"],
            "models": available_models,
            "prompt_styles": prompt_styles,
            "seeds": seeds,
            "slice_sizes": dict(target_sizes),
            "evaluation_plan_count": len(evaluation_plan),
            "audit_report_path": str(task_dir / "audit_report.json"),
            "per_example_results_path": str(task_dir / "per_example_results.json"),
            "per_seed_metrics_path": str(task_dir / "per_seed_metrics.csv"),
            "per_condition_metrics_path": str(task_dir / "per_condition_metrics.csv"),
            "summary": {
                "n_per_example_rows": len(per_example_rows),
                "n_per_seed_rows": len(per_seed_rows),
                "n_per_condition_rows": len(per_condition_rows),
                "conditions_without_zero_token_anomalies": len(repaired_conditions),
                "all_conditions_clean": len(repaired_conditions) == len(per_condition_rows) and len(per_condition_rows) > 0,
                "flagged_prior_artifact_count": audit_report["flagged_count"],
            },
            "condition_table_preview": per_condition_rows[:10],
            "errors": errors,
        }
        save_outputs(task_dir, audit_report, per_example_rows, per_seed_rows, per_condition_rows, results_payload)
        safe_print("Completed.")
        safe_print(f"Saved: {task_dir / 'results.json'}")
        return 0 if not errors else 1
    except Exception as exc:
        errors.append(f"{type(exc).__name__}: {exc}")
        results_payload = {
            "status": "failed",
            "created_at": utc_now_iso(),
            "runtime": runtime,
            "paths": {key: str(value) for key, value in paths.items()},
            "input_schemas": inputs["schemas"],
            "audit_report_path": str(task_dir / "audit_report.json"),
            "errors": errors,
        }
        save_outputs(task_dir, audit_report, per_example_rows, per_seed_rows, per_condition_rows, results_payload)
        safe_print("Execution failed.")
        safe_print(errors[-1])
        return 1


if __name__ == "__main__":
    raise SystemExit(main())