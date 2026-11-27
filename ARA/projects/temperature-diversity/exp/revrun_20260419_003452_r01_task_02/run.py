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

import gc
import copy
import inspect
import io
import json
import math
import os
import random
import re
import statistics
import sys
import time
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import numpy as np
import pandas as pd
import torch
import transformers
from sklearn.feature_extraction.text import CountVectorizer
from transformers import AutoModelForCausalLM, AutoTokenizer


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


PROJECT_ROOT = Path(__file__).resolve().parent
ARTIFACT_DIR = PROJECT_ROOT / "artifacts"
SAMPLE_DIR = ARTIFACT_DIR / "samples"
RESULTS_JSON = PROJECT_ROOT / "results.json"
GENERATIONS_CSV = PROJECT_ROOT / "generations.csv"
AGGREGATES_CSV = PROJECT_ROOT / "benchmark_table.csv"
SUMMARY_CSV = PROJECT_ROOT / "directional_summary.csv"

SEED = 42
TEMPERATURES = [0.2, 0.7, 1.0]
DECODING_CONDITIONS = [
    {"name": "standard_top_p", "top_p": 0.95, "do_sample": True},
    {"name": "controlled_low_top_p", "top_p": 0.80, "do_sample": True},
]
MODEL_CANDIDATES = [
    {"name": "Qwen/Qwen2.5-0.5B-Instruct", "quantize_if_possible": False},
    {"name": "TinyLlama/TinyLlama-1.1B-Chat-v1.0", "quantize_if_possible": True},
]
MAX_NEW_TOKENS = {"math": 64, "json": 96, "creative": 120}
NUM_RETURN_SEQUENCES = 2


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def package_versions() -> Dict[str, str]:
    versions = {}
    for name in ["transformers", "datasets", "accelerate", "peft", "torch", "sklearn", "numpy", "pandas"]:
        try:
            if name == "sklearn":
                import sklearn

                versions[name] = sklearn.__version__
            else:
                module = __import__(name)
                versions[name] = getattr(module, "__version__", "unknown")
        except Exception as exc:
            versions[name] = f"unavailable: {exc}"
    return versions


def ensure_dirs() -> None:
    ARTIFACT_DIR.mkdir(exist_ok=True)
    SAMPLE_DIR.mkdir(exist_ok=True)


def slugify(text: str) -> str:
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip()).strip("-").lower()
    return text or "item"


def try_parse_json(text: str) -> Tuple[bool, Optional[Any]]:
    text = text.strip()
    candidates = [text]
    match = re.search(r"(\{.*\}|\[.*\])", text, flags=re.DOTALL)
    if match:
        candidates.append(match.group(1))
    for candidate in candidates:
        try:
            return True, json.loads(candidate)
        except Exception:
            continue
    return False, None


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())


def token_f1(prediction: str, reference: str) -> float:
    pred_tokens = normalize_whitespace(prediction).lower().split()
    ref_tokens = normalize_whitespace(reference).lower().split()
    if not pred_tokens or not ref_tokens:
        return 0.0
    pred_counts = Counter(pred_tokens)
    ref_counts = Counter(ref_tokens)
    overlap = sum(min(pred_counts[token], ref_counts[token]) for token in pred_counts)
    precision = overlap / max(len(pred_tokens), 1)
    recall = overlap / max(len(ref_tokens), 1)
    if precision + recall == 0:
        return 0.0
    return 2 * precision * recall / (precision + recall)


def extract_last_number(text: str) -> Optional[float]:
    matches = re.findall(r"-?\d+(?:\.\d+)?", text.replace(",", ""))
    if not matches:
        return None
    try:
        return float(matches[-1])
    except Exception:
        return None


def jaccard_diversity(texts: Iterable[str]) -> float:
    sets = [set(normalize_whitespace(text).lower().split()) for text in texts if text.strip()]
    if len(sets) < 2:
        return 0.0
    scores = []
    for i in range(len(sets)):
        for j in range(i + 1, len(sets)):
            union = sets[i] | sets[j]
            inter = sets[i] & sets[j]
            if union:
                scores.append(1.0 - (len(inter) / len(union)))
    return float(np.mean(scores)) if scores else 0.0


def distinct_n(texts: Iterable[str], n: int = 2) -> float:
    all_ngrams = []
    for text in texts:
        tokens = normalize_whitespace(text).lower().split()
        if len(tokens) < n:
            continue
        all_ngrams.extend(tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1))
    if not all_ngrams:
        return 0.0
    return len(set(all_ngrams)) / len(all_ngrams)


def lexical_entropy(texts: Iterable[str]) -> float:
    tokens = []
    for text in texts:
        tokens.extend(normalize_whitespace(text).lower().split())
    if not tokens:
        return 0.0
    counts = np.array(list(Counter(tokens).values()), dtype=np.float64)
    probs = counts / counts.sum()
    return float(-(probs * np.log2(probs + 1e-12)).sum())


def mean_pairwise_cosine_distance(texts: List[str]) -> float:
    cleaned = [normalize_whitespace(text) for text in texts if text.strip()]
    if len(cleaned) < 2:
        return 0.0
    try:
        vectorizer = CountVectorizer(ngram_range=(1, 2), min_df=1)
        matrix = vectorizer.fit_transform(cleaned).astype(np.float64)
        norms = np.sqrt(matrix.multiply(matrix).sum(axis=1)).A1
        distances = []
        for i in range(matrix.shape[0]):
            for j in range(i + 1, matrix.shape[0]):
                denom = norms[i] * norms[j]
                if denom == 0:
                    continue
                cosine = matrix[i].multiply(matrix[j]).sum() / denom
                distances.append(1.0 - float(cosine))
        return float(np.mean(distances)) if distances else 0.0
    except Exception:
        return 0.0


def prompt_set() -> List[Dict[str, Any]]:
    return [
        {
            "prompt_id": "math_1",
            "family": "math",
            "instruction": "Solve the problem and end with 'Answer: <number>'. What is 17 * 19 + 23?",
            "reference": "346",
        },
        {
            "prompt_id": "math_2",
            "family": "math",
            "instruction": "Solve the problem and end with 'Answer: <number>'. A train travels 45 miles per hour for 2.5 hours. How many miles does it travel?",
            "reference": "112.5",
        },
        {
            "prompt_id": "math_3",
            "family": "math",
            "instruction": "Solve the problem and end with 'Answer: <number>'. If x = 7, what is 3x^2 - 5?",
            "reference": "142",
        },
        {
            "prompt_id": "json_1",
            "family": "json",
            "instruction": 'Return only valid JSON with keys "title", "priority", and "tags". Create a bug ticket for a login page that freezes after wrong-password retry.',
            "reference_json": {"title": "Login retry freeze", "priority": "high", "tags": ["bug", "login", "frontend"]},
            "required_keys": ["title", "priority", "tags"],
        },
        {
            "prompt_id": "json_2",
            "family": "json",
            "instruction": 'Return only valid JSON with keys "name", "age", and "skills". Make up a concise profile for a data scientist.',
            "reference_json": {"name": "Ava", "age": 29, "skills": ["python", "statistics", "machine learning"]},
            "required_keys": ["name", "age", "skills"],
        },
        {
            "prompt_id": "json_3",
            "family": "json",
            "instruction": 'Return only valid JSON with keys "city", "temperature_c", and "conditions". Give a plausible weather report for Kyoto in spring.',
            "reference_json": {"city": "Kyoto", "temperature_c": 18, "conditions": "partly cloudy"},
            "required_keys": ["city", "temperature_c", "conditions"],
        },
        {
            "prompt_id": "creative_1",
            "family": "creative",
            "instruction": "Write a short 4-line poem about a lighthouse during fog. Make it vivid but concise.",
            "reference_style": ["lighthouse", "fog"],
        },
        {
            "prompt_id": "creative_2",
            "family": "creative",
            "instruction": "Write a micro-story under 80 words about a botanist discovering a flower that opens only at noon.",
            "reference_style": ["botanist", "flower", "noon"],
        },
        {
            "prompt_id": "creative_3",
            "family": "creative",
            "instruction": "Write a playful product tagline and two-sentence description for a notebook that helps people remember dreams.",
            "reference_style": ["dream", "notebook"],
        },
    ]


def build_prompt(tokenizer: AutoTokenizer, instruction: str) -> str:
    messages = [{"role": "user", "content": instruction}]
    if hasattr(tokenizer, "apply_chat_template"):
        try:
            return tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        except Exception:
            return instruction
    return instruction


def supports_kwarg(callable_obj: Any, name: str) -> bool:
    try:
        return name in inspect.signature(callable_obj).parameters
    except Exception:
        return False


def load_model_and_tokenizer(model_name: str, quantize_if_possible: bool) -> Tuple[AutoTokenizer, AutoModelForCausalLM, str]:
    tokenizer = AutoTokenizer.from_pretrained(model_name, trust_remote_code=True)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token

    model_kwargs: Dict[str, Any] = {"trust_remote_code": True}
    if torch.cuda.is_available():
        model_kwargs["device_map"] = "auto"
        if supports_kwarg(AutoModelForCausalLM.from_pretrained, "torch_dtype"):
            model_kwargs["torch_dtype"] = torch.float16
        if quantize_if_possible and supports_kwarg(AutoModelForCausalLM.from_pretrained, "load_in_8bit"):
            model_kwargs["load_in_8bit"] = True
    else:
        model_kwargs["device_map"] = None

    last_error = None
    attempts = [dict(model_kwargs)]
    if model_kwargs.get("load_in_8bit"):
        fallback = dict(model_kwargs)
        fallback.pop("load_in_8bit", None)
        attempts.append(fallback)

    for kwargs in attempts:
        try:
            model = AutoModelForCausalLM.from_pretrained(model_name, **kwargs)
            model.eval()
            device = "cuda" if torch.cuda.is_available() else "cpu"
            return tokenizer, model, device
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f"failed to load {model_name}: {last_error}")


def clear_model(model: Optional[AutoModelForCausalLM]) -> None:
    try:
        del model
    except Exception:
        pass
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def generate_batch(
    model: AutoModelForCausalLM,
    tokenizer: AutoTokenizer,
    prompts: List[str],
    max_new_tokens: int,
    temperature: float,
    top_p: float,
    num_return_sequences: int,
) -> List[List[str]]:
    encoded = tokenizer(
        prompts,
        return_tensors="pt",
        padding=True,
        truncation=True,
        max_length=min(getattr(tokenizer, "model_max_length", 2048), 2048),
    )
    model_device = next(model.parameters()).device
    encoded = {k: v.to(model_device) for k, v in encoded.items()}

    generation_config = copy.deepcopy(model.generation_config)
    generation_config.max_new_tokens = int(max_new_tokens)
    generation_config.max_length = None
    generation_config.do_sample = True
    generation_config.temperature = float(temperature)
    generation_config.top_p = float(top_p)
    generation_config.num_return_sequences = int(num_return_sequences)
    generation_config.pad_token_id = tokenizer.pad_token_id
    generation_config.eos_token_id = tokenizer.eos_token_id
    if hasattr(generation_config, "min_p"):
        generation_config.min_p = None

    with torch.no_grad():
        outputs = model.generate(
            **encoded,
            generation_config=generation_config,
            use_cache=True,
            return_dict_in_generate=False,
        )

    input_len = encoded["input_ids"].shape[1]
    decoded = tokenizer.batch_decode(outputs[:, input_len:], skip_special_tokens=True)
    regrouped = []
    index = 0
    for _ in prompts:
        regrouped.append(decoded[index : index + num_return_sequences])
        index += num_return_sequences
    return regrouped


def evaluate_math(output: str, reference: str) -> Dict[str, float]:
    pred_num = extract_last_number(output)
    try:
        ref_num = float(reference)
    except Exception:
        ref_num = None
    exact = 1.0 if pred_num is not None and ref_num is not None and abs(pred_num - ref_num) < 1e-9 else 0.0
    abs_error = abs(pred_num - ref_num) if pred_num is not None and ref_num is not None else float("nan")
    return {
        "quality_exact_match": exact,
        "quality_abs_error": abs_error,
        "format_has_number": 1.0 if pred_num is not None else 0.0,
        "quality_token_f1": token_f1(str(pred_num) if pred_num is not None else output, reference),
    }


def evaluate_json(output: str, required_keys: List[str], reference_json: Dict[str, Any]) -> Dict[str, float]:
    valid, parsed = try_parse_json(output)
    score = {"quality_json_valid": 1.0 if valid else 0.0, "quality_required_key_fraction": 0.0, "quality_reference_token_f1": 0.0}
    if valid and isinstance(parsed, dict):
        present = sum(1 for key in required_keys if key in parsed)
        score["quality_required_key_fraction"] = present / max(len(required_keys), 1)
        score["quality_reference_token_f1"] = token_f1(json.dumps(parsed, sort_keys=True), json.dumps(reference_json, sort_keys=True))
    return score


def evaluate_creative(output: str, reference_style: List[str]) -> Dict[str, float]:
    cleaned = output.strip()
    words = normalize_whitespace(cleaned).split()
    hits = sum(1 for token in reference_style if token.lower() in cleaned.lower())
    line_count = len([line for line in cleaned.splitlines() if line.strip()])
    return {
        "quality_prompt_term_recall": hits / max(len(reference_style), 1),
        "quality_length_score": 1.0 if 15 <= len(words) <= 90 else max(0.0, 1.0 - (abs(len(words) - 50) / 80.0)),
        "format_line_count": float(line_count),
    }


def evaluate_record(record: Dict[str, Any]) -> Dict[str, float]:
    family = record["family"]
    output = record["output_text"]
    prompt = record["prompt"]
    if family == "math":
        return evaluate_math(output, prompt["reference"])
    if family == "json":
        return evaluate_json(output, prompt["required_keys"], prompt["reference_json"])
    return evaluate_creative(output, prompt["reference_style"])


def analyze_metric_columns(df: pd.DataFrame) -> Dict[str, List[str]]:
    columns = list(df.columns)
    discovered = {}
    for prefix in ["quality_", "diversity_", "risk_at_cov_", "coverage_", "threshold_", "delta_", "format_"]:
        matches = sorted([col for col in columns if col.startswith(prefix)])
        if matches:
            discovered[prefix] = matches
    return discovered


def aggregate_metrics(df: pd.DataFrame) -> pd.DataFrame:
    schema = analyze_metric_columns(df)
    metric_columns = []
    for cols in schema.values():
        metric_columns.extend(cols)
    metric_columns = sorted(set(metric_columns))
    group_cols = ["model", "family", "decoding", "temperature"]
    rows = []
    for keys, group in df.groupby(group_cols, dropna=False):
        row = dict(zip(group_cols, keys))
        row["n_samples"] = int(len(group))
        for col in metric_columns:
            if col in group.columns:
                numeric = pd.to_numeric(group[col], errors="coerce")
                if numeric.notna().any():
                    row[col] = float(numeric.mean())
        outputs = group["output_text"].astype(str).tolist()
        row["diversity_distinct_1"] = distinct_n(outputs, n=1)
        row["diversity_distinct_2"] = distinct_n(outputs, n=2)
        row["diversity_jaccard"] = jaccard_diversity(outputs)
        row["diversity_cosine_distance"] = mean_pairwise_cosine_distance(outputs)
        row["diversity_lexical_entropy"] = lexical_entropy(outputs)
        rows.append(row)
    agg = pd.DataFrame(rows)
    if not agg.empty:
        numeric_cols = [col for col in agg.columns if col not in group_cols]
        for col in numeric_cols:
            agg[col] = pd.to_numeric(agg[col], errors="coerce")
    return agg.sort_values(group_cols).reset_index(drop=True)


def compare_directional_trends(agg: pd.DataFrame) -> pd.DataFrame:
    rows = []
    schema = analyze_metric_columns(agg)
    candidate_quality = schema.get("quality_", [])
    candidate_diversity = schema.get("diversity_", [])
    for family, family_df in agg.groupby("family"):
        for decoding, dec_df in family_df.groupby("decoding"):
            dec_df = dec_df.sort_values("temperature")
            if len(dec_df) < 2:
                continue
            quality_col = next((col for col in candidate_quality if col in dec_df.columns and dec_df[col].notna().any()), None)
            diversity_col = next((col for col in candidate_diversity if col in dec_df.columns and dec_df[col].notna().any()), None)
            if quality_col:
                first = float(dec_df.iloc[0][quality_col])
                last = float(dec_df.iloc[-1][quality_col])
                direction = "up" if last > first + 1e-9 else "down" if last < first - 1e-9 else "flat"
                rows.append(
                    {
                        "family": family,
                        "decoding": decoding,
                        "claim": "quality_vs_temperature",
                        "metric": quality_col,
                        "real_direction": direction,
                        "simulator_direction": "unavailable",
                        "agreement": "descriptive_only",
                    }
                )
            if diversity_col:
                first = float(dec_df.iloc[0][diversity_col])
                last = float(dec_df.iloc[-1][diversity_col])
                direction = "up" if last > first + 1e-9 else "down" if last < first - 1e-9 else "flat"
                rows.append(
                    {
                        "family": family,
                        "decoding": decoding,
                        "claim": "diversity_vs_temperature",
                        "metric": diversity_col,
                        "real_direction": direction,
                        "simulator_direction": "unavailable",
                        "agreement": "descriptive_only",
                    }
                )
    return pd.DataFrame(rows)


def merge_with_suffixes(left: pd.DataFrame, right: pd.DataFrame, on: List[str]) -> pd.DataFrame:
    left_cols = set(left.columns) - set(on)
    right_renamed = right.copy()
    rename_map = {}
    for col in right.columns:
        if col in on:
            continue
        if col in left_cols:
            rename_map[col] = f"{col}_right"
    if rename_map:
        right_renamed = right_renamed.rename(columns=rename_map)
    return left.merge(right_renamed, on=on, how="left", suffixes=("_left", "_right"))


def model_short_name(model_name: str) -> str:
    return model_name.split("/")[-1]


def save_sample_artifact(record: Dict[str, Any]) -> None:
    filename = (
        f"{slugify(record['model'])}__{record['prompt_id']}__"
        f"{slugify(record['decoding'])}__t{str(record['temperature']).replace('.', '_')}__"
        f"s{record['sample_index']}.json"
    )
    path = SAMPLE_DIR / filename
    payload = {k: v for k, v in record.items() if k != "prompt"}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def run_model_sweep(model_spec: Dict[str, Any], prompts: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    model_name = model_spec["name"]
    safe_print(f"[load] {model_name}")
    tokenizer = None
    model = None
    try:
        tokenizer, model, _ = load_model_and_tokenizer(model_name, model_spec.get("quantize_if_possible", False))
        all_records = []
        for condition in DECODING_CONDITIONS:
            for temperature in TEMPERATURES:
                family_groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
                for prompt in prompts:
                    family_groups[prompt["family"]].append(prompt)
                for family, family_prompts in family_groups.items():
                    batch_prompts = [build_prompt(tokenizer, p["instruction"]) for p in family_prompts]
                    safe_print(
                        f"[generate] model={model_short_name(model_name)} family={family} "
                        f"decoding={condition['name']} temperature={temperature}"
                    )
                    generations = generate_batch(
                        model=model,
                        tokenizer=tokenizer,
                        prompts=batch_prompts,
                        max_new_tokens=MAX_NEW_TOKENS[family],
                        temperature=temperature,
                        top_p=condition["top_p"],
                        num_return_sequences=NUM_RETURN_SEQUENCES,
                    )
                    for prompt_obj, outputs in zip(family_prompts, generations):
                        for sample_index, output in enumerate(outputs):
                            record = {
                                "model": model_name,
                                "model_short": model_short_name(model_name),
                                "family": family,
                                "prompt_id": prompt_obj["prompt_id"],
                                "instruction": prompt_obj["instruction"],
                                "decoding": condition["name"],
                                "temperature": float(temperature),
                                "top_p": float(condition["top_p"]),
                                "sample_index": int(sample_index),
                                "output_text": output.strip(),
                                "timestamp": time.time(),
                                "prompt": prompt_obj,
                            }
                            record.update(evaluate_record(record))
                            save_sample_artifact(record)
                            all_records.append(record)
        return all_records, None
    except Exception as exc:
        return [], f"{model_name}: {exc}"
    finally:
        clear_model(model)


def confirmatory_note(agg: pd.DataFrame) -> Dict[str, Any]:
    notes = []
    if agg.empty:
        return {
            "confirmatory": [],
            "descriptive": ["No model completed the sweep; no grounded claim is available."],
        }
    schema = analyze_metric_columns(agg)
    quality_cols = schema.get("quality_", [])
    diversity_cols = schema.get("diversity_", [])
    for family, family_df in agg.groupby("family"):
        quality_col = next((col for col in quality_cols if col in family_df.columns and family_df[col].notna().any()), None)
        diversity_col = next((col for col in diversity_cols if col in family_df.columns and family_df[col].notna().any()), None)
        if quality_col and diversity_col:
            baseline = family_df.sort_values("temperature")
            q_first = float(baseline.iloc[0][quality_col])
            q_last = float(baseline.iloc[-1][quality_col])
            d_first = float(baseline.iloc[0][diversity_col])
            d_last = float(baseline.iloc[-1][diversity_col])
            if d_last > d_first and q_last <= q_first:
                notes.append(
                    {
                        "family": family,
                        "status": "confirmatory",
                        "note": f"Higher temperature increased {diversity_col} while not improving {quality_col}.",
                    }
                )
            else:
                notes.append(
                    {
                        "family": family,
                        "status": "descriptive",
                        "note": f"Observed trend depends on metric choice ({quality_col}, {diversity_col}) and is not strongly confirmatory.",
                    }
                )
    return {
        "confirmatory": [item["note"] for item in notes if item["status"] == "confirmatory"],
        "descriptive": [item["note"] for item in notes if item["status"] == "descriptive"],
    }


def main() -> int:
    set_seed(SEED)
    ensure_dirs()
    start_time = time.time()

    safe_print("[info] project_root=", PROJECT_ROOT)
    safe_print("[info] transformers=", transformers.__version__)
    safe_print("[info] torch=", torch.__version__)
    safe_print("[info] cuda_available=", torch.cuda.is_available())

    prompts = prompt_set()
    all_records: List[Dict[str, Any]] = []
    errors: List[str] = []
    completed_models: List[str] = []

    for model_spec in MODEL_CANDIDATES:
        records, error = run_model_sweep(model_spec, prompts)
        if records:
            all_records.extend(records)
            completed_models.append(model_spec["name"])
            tmp_df = pd.DataFrame([{k: v for k, v in rec.items() if k != "prompt"} for rec in all_records])
            tmp_df.to_csv(GENERATIONS_CSV, index=False)
        if error:
            errors.append(error)
            safe_print(f"[warn] {error}")

    if all_records:
        gen_df = pd.DataFrame([{k: v for k, v in rec.items() if k != "prompt"} for rec in all_records])
    else:
        gen_df = pd.DataFrame(
            columns=[
                "model",
                "model_short",
                "family",
                "prompt_id",
                "instruction",
                "decoding",
                "temperature",
                "top_p",
                "sample_index",
                "output_text",
            ]
        )
    gen_df.to_csv(GENERATIONS_CSV, index=False)

    agg_df = aggregate_metrics(gen_df) if not gen_df.empty else pd.DataFrame()
    if not agg_df.empty:
        family_sizes = (
            gen_df.groupby(["model", "family", "decoding", "temperature"], dropna=False)["prompt_id"]
            .nunique()
            .reset_index(name="n_unique_prompts")
        )
        agg_df = merge_with_suffixes(agg_df, family_sizes, ["model", "family", "decoding", "temperature"])
    agg_df.to_csv(AGGREGATES_CSV, index=False)

    directional_df = compare_directional_trends(agg_df) if not agg_df.empty else pd.DataFrame()
    directional_df.to_csv(SUMMARY_CSV, index=False)

    metric_schema = analyze_metric_columns(gen_df)
    aggregate_schema = analyze_metric_columns(agg_df) if not agg_df.empty else {}
    notes = confirmatory_note(agg_df)

    results = {
        "status": "ok" if completed_models else "failed",
        "project_root": str(PROJECT_ROOT),
        "device": "cuda" if torch.cuda.is_available() else "cpu",
        "completed_models": completed_models,
        "errors": errors,
        "runtime_seconds": round(time.time() - start_time, 2),
        "package_versions": package_versions(),
        "prompt_count": len(prompts),
        "temperatures": TEMPERATURES,
        "decoding_conditions": [item["name"] for item in DECODING_CONDITIONS],
        "artifact_files": {
            "generations_csv": str(GENERATIONS_CSV.relative_to(PROJECT_ROOT)),
            "benchmark_table_csv": str(AGGREGATES_CSV.relative_to(PROJECT_ROOT)),
            "directional_summary_csv": str(SUMMARY_CSV.relative_to(PROJECT_ROOT)),
            "sample_dir": str(SAMPLE_DIR.relative_to(PROJECT_ROOT)),
        },
        "discovered_generation_metric_columns": metric_schema,
        "discovered_aggregate_metric_columns": aggregate_schema,
        "n_generation_rows": int(len(gen_df)),
        "n_aggregate_rows": int(len(agg_df)),
        "benchmark_preview": agg_df.head(12).replace({np.nan: None}).to_dict(orient="records") if not agg_df.empty else [],
        "directional_agreement_summary": directional_df.replace({np.nan: None}).to_dict(orient="records"),
        "conclusion_note": {
            "confirmatory": notes["confirmatory"],
            "descriptive": notes["descriptive"] or [
                "Simulator comparison inputs were not provided, so directional agreement is descriptive-only for the real-model sweep."
            ],
        },
    }

    RESULTS_JSON.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    safe_print(f"[done] wrote {RESULTS_JSON.name}, {GENERATIONS_CSV.name}, {AGGREGATES_CSV.name}, {SUMMARY_CSV.name}")
    return 0 if completed_models else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        safe_print("[error] interrupted")
        raise
    except Exception as exc:
        error_payload = {
            "status": "failed",
            "error": str(exc),
            "traceback": traceback.format_exc(),
            "project_root": str(PROJECT_ROOT),
            "package_versions": package_versions(),
        }
        try:
            RESULTS_JSON.write_text(json.dumps(error_payload, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
        safe_print(f"[error] {exc}")
        safe_print(traceback.format_exc())
        raise SystemExit(1)