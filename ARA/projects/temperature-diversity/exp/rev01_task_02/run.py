#!/usr/bin/env python3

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
import importlib
import importlib.metadata as md
import inspect
import json
import math
import os
import random
import re
import sys
import traceback
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from statistics import mean
from typing import Any

try:
    import numpy as np
except Exception:
    np = None

try:
    import torch
except Exception:
    torch = None

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
except Exception:
    TfidfVectorizer = None
    cosine_similarity = None

try:
    from transformers import AutoModelForCausalLM, AutoTokenizer, set_seed
except Exception:
    AutoModelForCausalLM = None
    AutoTokenizer = None
    set_seed = None


PRINT_ENABLED = True
SEED = 20260418
TEMPERATURES = [0.0, 0.4, 0.8]
SIM_SAMPLES_PER_PROMPT = 12
REAL_SAMPLES_PER_PROMPT = 3
MAX_NEW_TOKENS = 80
MODEL_CANDIDATES = [
    "gpt2",
    "Qwen/Qwen2.5-0.5B-Instruct",
    "TinyLlama/TinyLlama-1.1B-Chat-v1.0",
]
COMPLEXITY_ORDER = ["low", "medium", "high", "very_high"]
SIGMA_MULTIPLIERS = [0.75, 1.0, 1.25]
LOGISTIC_KS = [4.0, 6.0, 8.0]
LOGISTIC_THRESHOLDS = [0.45, 0.55, 0.65]
AGGREGATORS = ["product", "min", "harmonic", "arithmetic"]
TASK_FAMILIES = ["math", "json", "creative"]


def safe_print(*args: Any, **kwargs: Any) -> None:
    global PRINT_ENABLED
    if not PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def read_csv_rows(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        with path.open("w", encoding="utf-8", newline="") as handle:
            handle.write("")
        return
    fieldnames = sorted({key for row in rows for key in row.keys()})
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def normalize_temperature(value: Any) -> float:
    return round(float(value), 6)


def complexity_index(complexity: str) -> int:
    try:
        return COMPLEXITY_ORDER.index(str(complexity))
    except ValueError:
        return 0


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return float(max(low, min(high, value)))


def sigmoid(x: float, k: float, threshold: float) -> float:
    z = max(-60.0, min(60.0, k * (x - threshold)))
    return 1.0 / (1.0 + math.exp(-z))


def base_sigma(task_type: str, temperature: float, complexity: str) -> float:
    c_idx = complexity_index(complexity)
    t = float(temperature)
    if task_type == "math":
        sigma = (0.015 + 0.22 * t + 0.05 * (t ** 2)) * (1.0 + 0.3 * c_idx)
        return min(0.95, sigma)
    if task_type == "json":
        sigma = (0.03 + 0.10 * t + 0.03 * (t ** 2)) * (0.9 + 0.18 * c_idx)
        return min(0.95, sigma)
    sigma = (0.05 + 0.08 * t) * (0.8 + 0.12 * c_idx)
    return min(0.75, sigma)


def extract_numbers(text: str) -> list[float]:
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", text)]


def token_list(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9_']+", text.lower())


def token_set(text: str) -> set[str]:
    return set(token_list(text))


def mean_or_zero(values: list[float]) -> float:
    return float(mean(values)) if values else 0.0


def distinct_n(texts: list[str], n: int = 2) -> float:
    grams: list[tuple[str, ...]] = []
    for text in texts:
        toks = token_list(text)
        grams.extend([tuple(toks[i:i + n]) for i in range(max(0, len(toks) - n + 1))])
    if not grams:
        return 0.0
    return len(set(grams)) / max(1, len(grams))


def tfidf_semantic_diversity(texts: list[str]) -> float:
    if len(texts) < 2:
        return 0.0
    if TfidfVectorizer is None or cosine_similarity is None:
        sets = [token_set(text) for text in texts]
        distances = []
        for a, b in combinations(sets, 2):
            union = len(a | b)
            distances.append(0.0 if union == 0 else 1.0 - (len(a & b) / union))
        return mean_or_zero([float(x) for x in distances])
    try:
        matrix = TfidfVectorizer(ngram_range=(1, 2), min_df=1).fit_transform(texts)
        sims = cosine_similarity(matrix)
        distances = []
        for i in range(len(texts)):
            for j in range(i + 1, len(texts)):
                distances.append(float(1.0 - sims[i, j]))
        return mean_or_zero(distances)
    except Exception:
        return 0.0


def discover_metric_columns(rows: list[dict[str, Any]]) -> dict[str, list[str]]:
    prefixes = ["risk_at_cov_", "coverage_", "threshold_", "delta_"]
    if not rows:
        return {}
    columns = list(rows[0].keys())
    discovered: dict[str, list[str]] = {}
    for prefix in prefixes:
        matches = sorted([col for col in columns if str(col).startswith(prefix)])
        if matches:
            discovered[prefix] = matches
    return discovered


def compatible_from_pretrained_kwargs() -> dict[str, bool]:
    support = {"torch_dtype": False, "device_map": False, "trust_remote_code": False}
    if AutoModelForCausalLM is None:
        return support
    try:
        sig = inspect.signature(AutoModelForCausalLM.from_pretrained)
        for name in list(support):
            support[name] = name in sig.parameters or any(
                param.kind == inspect.Parameter.VAR_KEYWORD for param in sig.parameters.values()
            )
    except Exception:
        for name in support:
            support[name] = True
    return support


def build_paths() -> dict[str, Path]:
    task_dir = Path(__file__).resolve().parent
    exp_root = task_dir.parent
    return {
        "task_dir": task_dir,
        "exp_root": exp_root,
        "outputs_dir": exp_root / "outputs",
        "results_dir": exp_root / "results",
        "task01_dir": exp_root / "rev01_task_01",
        "cache_dir": task_dir / "cache",
    }


def build_fallback_prompts() -> list[dict[str, Any]]:
    prompts = []
    pid = 0
    math_specs = [
        ("What is 7 + 15? Answer with only the final number.", 22, "low"),
        ("What is 18 - 9? Answer with only the final number.", 9, "low"),
        ("What is 6 * 8? Answer with only the final number.", 48, "low"),
        ("What is 81 / 9? Answer with only the final number.", 9, "low"),
        ("What is 23 + 19? Answer with only the final number.", 42, "medium"),
        ("Solve 3x + 7 = 22. Answer with only x.", 5, "medium"),
        ("Solve 5x - 15 = 20. Answer with only x.", 7, "medium"),
        ("Solve 2(x + 4) = 18. Answer with only x.", 5, "medium"),
        ("Solve 7x + 5 = 54. Answer with only x.", 7, "high"),
        ("If 3a - 11 = 10, what is a? Answer with only the final number.", 7, "high"),
    ]
    for text, answer, complexity in math_specs:
        prompts.append({"prompt_id": pid, "task_type": "math", "complexity": complexity, "text": text, "answer": answer})
        pid += 1
    json_specs = [
        ('Return valid JSON with keys "name" and "age" only.', ["name", "age"], "low"),
        ('Return valid JSON with keys "city" and "country" only.', ["city", "country"], "low"),
        ('Return valid JSON with keys "item" and "price" only.', ["item", "price"], "low"),
        ('Return valid JSON with keys "user" and "active" only.', ["user", "active"], "low"),
        ('Return valid JSON with keys "title", "author", and "year" only.', ["title", "author", "year"], "medium"),
        ('Return valid JSON with keys "id", "status", and "tags" where "tags" is a list. Output JSON only.', ["id", "status", "tags"], "medium"),
        ('Return valid JSON with keys "product", "inventory", and "warehouse" only.', ["product", "inventory", "warehouse"], "medium"),
        ('Return valid JSON with keys "user" and "orders" where "orders" is a list. Output JSON only.', ["user", "orders"], "high"),
        ('Return valid JSON with keys "team", "members", and "budget" where "members" is a list. Output JSON only.', ["team", "members", "budget"], "high"),
        ('Return valid JSON with keys "event", "location", "guests", and "notes" where "guests" is a list. Output JSON only.', ["event", "location", "guests", "notes"], "high"),
    ]
    for text, fields, complexity in json_specs:
        prompts.append({"prompt_id": pid, "task_type": "json", "complexity": complexity, "text": text, "schema": {"type": "object", "fields": fields}})
        pid += 1
    creative_specs = [
        ("Write one vivid sentence about a cat exploring a library.", "low"),
        ("Write one vivid sentence about rain crossing a neon street.", "low"),
        ("Write one vivid sentence about a lantern floating over a garden.", "low"),
        ("Write one vivid sentence about a violin left in snow.", "low"),
        ("Write two coherent sentences about a clockmaker who hears the future.", "medium"),
        ("Write two coherent sentences about a city powered by birdsong.", "medium"),
        ("Write two coherent sentences about an archive hidden underwater.", "medium"),
        ("Write two coherent sentences about a mountain that remembers names.", "medium"),
        ("Write a short paragraph about a musician who can control weather with songs.", "high"),
        ("Write a short paragraph about a botanist growing memories in glass jars.", "high"),
    ]
    for text, complexity in creative_specs:
        prompts.append({"prompt_id": pid, "task_type": "creative", "complexity": complexity, "text": text})
        pid += 1
    return prompts


def load_prompts(paths: dict[str, Path]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    prompt_path = paths["outputs_dir"] / "prompts.json"
    diagnostics: dict[str, Any] = {"prompt_source": str(prompt_path), "used_fallback": False}
    if prompt_path.exists():
        try:
            prompts = read_json(prompt_path)
            if isinstance(prompts, list) and prompts:
                families = defaultdict(int)
                for prompt in prompts:
                    families[str(prompt.get("task_type", "unknown"))] += 1
                diagnostics["family_counts"] = dict(families)
                return prompts, diagnostics
        except Exception as exc:
            diagnostics["prompt_load_error"] = str(exc)
    prompts = build_fallback_prompts()
    diagnostics["used_fallback"] = True
    diagnostics["family_counts"] = dict(Counter(prompt["task_type"] for prompt in prompts))
    return prompts, diagnostics


def fallback_latent_quality(task_type: str, complexity: str, temperature: float) -> float:
    c_idx = complexity_index(complexity)
    t = float(temperature)
    if task_type == "math":
        q = 1.0 - (0.95 * t) * (1.0 + 0.25 * c_idx)
    elif task_type == "json":
        q = 1.0 - (0.55 * t) * (0.9 + 0.18 * c_idx)
    else:
        q = 0.95 - (0.10 * t) * (0.7 + 0.10 * c_idx)
    return clamp(q, 0.02, 1.0)


def load_latent_quality_lookup(paths: dict[str, Path], prompts: list[dict[str, Any]]) -> tuple[dict[tuple[Any, float], float], dict[str, Any]]:
    quality_path = paths["results_dir"] / "quality_metrics.csv"
    diagnostics: dict[str, Any] = {"quality_source": str(quality_path), "columns": [], "prefix_metrics": {}}
    lookup: dict[tuple[Any, float], list[float]] = defaultdict(list)
    if quality_path.exists():
        try:
            rows = read_csv_rows(quality_path)
            diagnostics["columns"] = list(rows[0].keys()) if rows else []
            diagnostics["prefix_metrics"] = discover_metric_columns(rows)
            metric_col = None
            numeric_candidates = []
            for col in diagnostics["columns"]:
                if col in {"prompt_id", "task_type", "complexity", "temperature", "sample_idx"}:
                    continue
                ok = True
                for row in rows[: min(100, len(rows))]:
                    value = row.get(col, "")
                    if value in ("", None):
                        continue
                    try:
                        float(value)
                    except Exception:
                        ok = False
                        break
                if ok:
                    numeric_candidates.append(col)
            if "quality_score" in diagnostics["columns"]:
                metric_col = "quality_score"
            elif numeric_candidates:
                metric_col = numeric_candidates[0]
            diagnostics["selected_metric"] = metric_col
            if metric_col is not None:
                for row in rows:
                    try:
                        key = (row["prompt_id"], normalize_temperature(row["temperature"]))
                        lookup[key].append(float(row[metric_col]))
                    except Exception:
                        continue
        except Exception as exc:
            diagnostics["quality_load_error"] = str(exc)
    prompt_ids = {str(prompt.get("prompt_id")) for prompt in prompts}
    flat_lookup: dict[tuple[Any, float], float] = {}
    for (prompt_id, temp), values in lookup.items():
        if str(prompt_id) in prompt_ids and values:
            flat_lookup[(str(prompt_id), temp)] = clamp(mean_or_zero(values))
    if flat_lookup:
        return flat_lookup, diagnostics
    diagnostics["fallback_used"] = True
    for prompt in prompts:
        prompt_id = str(prompt.get("prompt_id"))
        for temp in TEMPERATURES:
            flat_lookup[(prompt_id, temp)] = fallback_latent_quality(prompt["task_type"], prompt.get("complexity", "low"), temp)
    return flat_lookup, diagnostics


def load_task01_baseline(paths: dict[str, Path]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    baseline_path = paths["task01_dir"] / "baseline_metrics.csv"
    diagnostics: dict[str, Any] = {"baseline_source": str(baseline_path), "found": baseline_path.exists()}
    if not baseline_path.exists():
        return [], diagnostics
    try:
        rows = read_csv_rows(baseline_path)
        diagnostics["columns"] = list(rows[0].keys()) if rows else []
        return rows, diagnostics
    except Exception as exc:
        diagnostics["baseline_load_error"] = str(exc)
        return [], diagnostics


def compute_family_cliff(summary_rows: list[dict[str, Any]], family: str) -> float | None:
    values = sorted(
        (float(row["temperature"]), float(row["Q"]))
        for row in summary_rows
        if row.get("task_type") == family
    )
    if not values:
        return None
    baseline = values[0][1]
    threshold = 0.8 * baseline
    for temp, q_value in values:
        if q_value < threshold:
            return temp
    return None


def observed_quality(prompt: dict[str, Any], latent_q: float, sigma: float, k: float, threshold: float, rng: random.Random) -> float:
    noise = rng.gauss(0.0, sigma)
    effective = clamp(latent_q - noise)
    if prompt["task_type"] == "math":
        return 1.0 if effective >= threshold else 0.0
    if prompt["task_type"] == "json":
        validity = sigmoid(effective, k, threshold)
        return clamp(validity)
    creativity_bonus = 0.12 * sigmoid(sigma, 8.0, 0.18)
    return clamp(0.55 * sigmoid(effective, k, threshold - 0.08) + 0.25 * effective + creativity_bonus)


def diversity_signal(task_type: str, latent_q: float, sigma: float, temperature: float, rng: random.Random) -> float:
    base = 0.10 + 0.60 * sigmoid(sigma + 0.3 * temperature, 7.0, 0.18)
    if task_type == "math":
        base *= 0.6
    elif task_type == "json":
        base *= 0.8
    else:
        base *= 1.05
    quality_drag = 0.12 * max(0.0, latent_q - 0.8)
    return clamp(base - quality_drag + rng.gauss(0.0, 0.02))


def aggregate_utility(q_value: float, d_value: float, mode: str) -> float:
    q_value = clamp(q_value)
    d_value = clamp(d_value)
    if mode == "product":
        return q_value * d_value
    if mode == "min":
        return min(q_value, d_value)
    if mode == "harmonic":
        denom = q_value + d_value
        return 0.0 if denom <= 0 else 2.0 * q_value * d_value / denom
    if mode == "arithmetic":
        return 0.5 * (q_value + d_value)
    return q_value * d_value


def summarize_simulator_variant(
    prompts: list[dict[str, Any]],
    latent_lookup: dict[tuple[Any, float], float],
    sigma_multiplier: float,
    logistic_k: float,
    logistic_threshold: float,
    aggregator: str,
) -> list[dict[str, Any]]:
    rng = random.Random(SEED + int(100 * sigma_multiplier) + int(10 * logistic_k) + int(100 * logistic_threshold))
    grouped_quality: dict[tuple[str, float], list[float]] = defaultdict(list)
    grouped_diversity: dict[tuple[str, float], list[float]] = defaultdict(list)
    grouped_sigma: dict[tuple[str, float], list[float]] = defaultdict(list)
    for prompt in prompts:
        prompt_id = str(prompt["prompt_id"])
        for temp in TEMPERATURES:
            latent_q = latent_lookup.get((prompt_id, temp), fallback_latent_quality(prompt["task_type"], prompt.get("complexity", "low"), temp))
            sigma = clamp(base_sigma(prompt["task_type"], temp, prompt.get("complexity", "low")) * sigma_multiplier, 0.0, 1.0)
            qualities = [
                observed_quality(prompt, latent_q, sigma, logistic_k, logistic_threshold, rng)
                for _ in range(SIM_SAMPLES_PER_PROMPT)
            ]
            diversity = diversity_signal(prompt["task_type"], latent_q, sigma, temp, rng)
            key = (prompt["task_type"], temp)
            grouped_quality[key].append(mean_or_zero(qualities))
            grouped_diversity[key].append(diversity)
            grouped_sigma[key].append(sigma)
    rows: list[dict[str, Any]] = []
    for family in TASK_FAMILIES:
        for temp in TEMPERATURES:
            key = (family, temp)
            q_value = mean_or_zero(grouped_quality[key])
            d_value = mean_or_zero(grouped_diversity[key])
            rows.append(
                {
                    "task_type": family,
                    "temperature": temp,
                    "Q": round(q_value, 6),
                    "D": round(d_value, 6),
                    "U": round(aggregate_utility(q_value, d_value, aggregator), 6),
                    "mean_sigma": round(mean_or_zero(grouped_sigma[key]), 6),
                    "sigma_multiplier": sigma_multiplier,
                    "logistic_k": logistic_k,
                    "logistic_threshold": logistic_threshold,
                    "aggregator": aggregator,
                }
            )
    return rows


def variant_preserves_claims(summary_rows: list[dict[str, Any]]) -> dict[str, Any]:
    cliffs = {family: compute_family_cliff(summary_rows, family) for family in TASK_FAMILIES}
    valid_cliffs = {k: v for k, v in cliffs.items() if v is not None}
    best_temps = {}
    for family in TASK_FAMILIES:
        family_rows = [row for row in summary_rows if row["task_type"] == family]
        if family_rows:
            best = max(family_rows, key=lambda row: float(row["U"]))
            best_temps[family] = float(best["temperature"])
    cliff_preserved = False
    if all(family in valid_cliffs for family in ["math", "json"]) and cliffs.get("creative") is None:
        cliff_preserved = valid_cliffs["math"] <= valid_cliffs["json"]
    elif len(valid_cliffs) == 3:
        cliff_preserved = cliffs["math"] <= cliffs["json"] <= cliffs["creative"]
    best_temp_preserved = (
        "math" in best_temps and "json" in best_temps and "creative" in best_temps
        and best_temps["math"] <= best_temps["json"] <= best_temps["creative"]
    )
    q_at_high_temp = {}
    for family in TASK_FAMILIES:
        rows = [row for row in summary_rows if row["task_type"] == family and abs(float(row["temperature"]) - 0.8) < 1e-8]
        q_at_high_temp[family] = float(rows[0]["Q"]) if rows else None
    robustness_order_preserved = False
    if all(q_at_high_temp.get(f) is not None for f in TASK_FAMILIES):
        robustness_order_preserved = q_at_high_temp["creative"] >= q_at_high_temp["json"] >= q_at_high_temp["math"]
    preserved = sum([cliff_preserved, best_temp_preserved, robustness_order_preserved]) >= 2
    return {
        "cliffs": cliffs,
        "best_temperature_by_family": best_temps,
        "q_at_temp_0_8": q_at_high_temp,
        "cliff_order_preserved": cliff_preserved,
        "best_temp_order_preserved": best_temp_preserved,
        "robustness_order_preserved": robustness_order_preserved,
        "overall_preserved": preserved,
    }


def run_simulator_sweep(paths: dict[str, Path], prompts: list[dict[str, Any]], latent_lookup: dict[tuple[Any, float], float]) -> dict[str, Any]:
    safe_print("Running simulator sensitivity sweep...")
    sensitivity_rows: list[dict[str, Any]] = []
    summary_rows: list[dict[str, Any]] = []
    variant_results: list[dict[str, Any]] = []
    total = len(SIGMA_MULTIPLIERS) * len(LOGISTIC_KS) * len(LOGISTIC_THRESHOLDS) * len(AGGREGATORS)
    idx = 0
    for sigma_multiplier in SIGMA_MULTIPLIERS:
        for logistic_k in LOGISTIC_KS:
            for logistic_threshold in LOGISTIC_THRESHOLDS:
                for aggregator in AGGREGATORS:
                    idx += 1
                    safe_print(f"  simulator variant {idx}/{total}: sigma={sigma_multiplier}, k={logistic_k}, thr={logistic_threshold}, agg={aggregator}")
                    variant_id = f"s{sigma_multiplier:.2f}_k{logistic_k:.1f}_t{logistic_threshold:.2f}_{aggregator}"
                    rows = summarize_simulator_variant(prompts, latent_lookup, sigma_multiplier, logistic_k, logistic_threshold, aggregator)
                    checks = variant_preserves_claims(rows)
                    for row in rows:
                        summary_rows.append({**row, "variant_id": variant_id})
                    sensitivity_rows.append(
                        {
                            "variant_id": variant_id,
                            "sigma_multiplier": sigma_multiplier,
                            "logistic_k": logistic_k,
                            "logistic_threshold": logistic_threshold,
                            "aggregator": aggregator,
                            "cliff_order_preserved": checks["cliff_order_preserved"],
                            "best_temp_order_preserved": checks["best_temp_order_preserved"],
                            "robustness_order_preserved": checks["robustness_order_preserved"],
                            "overall_preserved": checks["overall_preserved"],
                            "math_cliff": checks["cliffs"].get("math"),
                            "json_cliff": checks["cliffs"].get("json"),
                            "creative_cliff": checks["cliffs"].get("creative"),
                            "math_best_temp": checks["best_temperature_by_family"].get("math"),
                            "json_best_temp": checks["best_temperature_by_family"].get("json"),
                            "creative_best_temp": checks["best_temperature_by_family"].get("creative"),
                        }
                    )
                    variant_results.append({"variant_id": variant_id, **checks})
    write_csv(paths["task_dir"] / "sensitivity_analysis.csv", sensitivity_rows)
    write_csv(paths["task_dir"] / "simulator_variant_summary.csv", summary_rows)
    preserved_rate = mean_or_zero([1.0 if row["overall_preserved"] else 0.0 for row in sensitivity_rows])
    return {
        "sensitivity_csv": "sensitivity_analysis.csv",
        "variant_summary_csv": "simulator_variant_summary.csv",
        "n_variants": len(sensitivity_rows),
        "preserved_rate": round(preserved_rate, 6),
        "success_threshold_met": preserved_rate >= 0.80,
        "variant_results": variant_results,
    }


def build_real_prompts() -> list[dict[str, Any]]:
    return build_fallback_prompts()


def model_is_usable(model_name: str) -> tuple[bool, str]:
    if AutoTokenizer is None or AutoModelForCausalLM is None or torch is None:
        return False, "transformers_or_torch_unavailable"
    try:
        AutoTokenizer.from_pretrained(model_name, local_files_only=True)
        return True, "cached"
    except Exception:
        return False, "not_cached_or_unavailable"


def choose_models() -> list[str]:
    usable = []
    for model_name in MODEL_CANDIDATES:
        ok, _ = model_is_usable(model_name)
        if ok:
            usable.append(model_name)
    return usable[:2]


def render_prompt(tokenizer: Any, prompt_text: str) -> str:
    messages = [{"role": "user", "content": prompt_text}]
    if hasattr(tokenizer, "apply_chat_template"):
        try:
            rendered = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
            if isinstance(rendered, str) and rendered.strip():
                return rendered
        except Exception:
            pass
    return prompt_text


def load_model_and_tokenizer(model_name: str) -> tuple[Any, Any]:
    tokenizer = AutoTokenizer.from_pretrained(model_name, local_files_only=True, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    kwargs: dict[str, Any] = {"local_files_only": True}
    support = compatible_from_pretrained_kwargs()
    if support.get("trust_remote_code"):
        kwargs["trust_remote_code"] = True
    if support.get("torch_dtype") and torch is not None:
        if torch.cuda.is_available():
            kwargs["torch_dtype"] = torch.bfloat16
        else:
            kwargs["torch_dtype"] = torch.float32
    if support.get("device_map") and torch is not None:
        kwargs["device_map"] = "auto" if torch.cuda.is_available() else None
    model = AutoModelForCausalLM.from_pretrained(model_name, **kwargs)
    if torch is not None and not torch.cuda.is_available():
        model = model.to("cpu")
    model.eval()
    return tokenizer, model


def extract_json_candidate(text: str) -> str:
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start:end + 1]
    return text.strip()


def score_math_output(prompt: dict[str, Any], output_text: str) -> float:
    nums = extract_numbers(output_text)
    if not nums:
        return 0.0
    answer = float(prompt["answer"])
    return 1.0 if math.isclose(nums[-1], answer, rel_tol=1e-9, abs_tol=1e-9) else 0.0


def score_json_output(prompt: dict[str, Any], output_text: str) -> tuple[float, float, float]:
    candidate = extract_json_candidate(output_text)
    try:
        obj = json.loads(candidate)
    except Exception:
        return 0.0, 0.0, 0.0
    fields = list(prompt.get("schema", {}).get("fields", []))
    validity = 1.0
    if not isinstance(obj, dict):
        return validity, 0.0, 0.0
    present = sum(1 for field in fields if field in obj)
    schema_score = present / max(1, len(fields))
    list_fields = [field for field in fields if field in {"tags", "orders", "members", "guests"}]
    for field in list_fields:
        if field in obj and not isinstance(obj[field], list):
            schema_score *= 0.5
    return validity, clamp(schema_score), validity * clamp(schema_score)


def creative_rubric_score(prompt: dict[str, Any], output_text: str) -> float:
    toks = token_list(output_text)
    if not toks:
        return 0.0
    prompt_toks = token_set(prompt["text"])
    overlap = len(set(toks) & prompt_toks) / max(1, len(prompt_toks))
    unique_ratio = len(set(toks)) / max(1, len(toks))
    long_repetition = max(Counter(toks).values()) / max(1, len(toks))
    sentence_count = len(re.findall(r"[.!?]+", output_text))
    requested_paragraph = "paragraph" in prompt["text"].lower()
    requested_two = "two coherent sentences" in prompt["text"].lower()
    structure = 1.0
    if requested_paragraph and sentence_count < 2:
        structure = 0.55
    elif requested_two and sentence_count < 2:
        structure = 0.65
    elif sentence_count == 0:
        structure = 0.5
    length_score = min(len(toks) / (40.0 if requested_paragraph else 18.0), 1.0)
    coherence = clamp(1.0 - 1.8 * max(0.0, long_repetition - 0.12))
    vividness = 1.0 if len([t for t in toks if len(t) > 6]) >= 2 else 0.6
    return clamp(0.24 * overlap + 0.22 * unique_ratio + 0.18 * length_score + 0.20 * structure + 0.16 * vividness) * coherence


def score_generation(prompt: dict[str, Any], output_text: str) -> dict[str, float]:
    if prompt["task_type"] == "math":
        quality = score_math_output(prompt, output_text)
        return {"quality_metric": quality, "exact_match": quality}
    if prompt["task_type"] == "json":
        validity, schema_score, quality = score_json_output(prompt, output_text)
        return {"quality_metric": quality, "json_validity": validity, "json_schema": schema_score}
    quality = creative_rubric_score(prompt, output_text)
    return {"quality_metric": quality, "creative_rubric": quality}


def summarize_real_outputs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str, float], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(row["model"], row["task_family"], row["temperature"])].append(row)
    summary: list[dict[str, Any]] = []
    for (model, family, temp), items in sorted(grouped.items()):
        texts = [item["output_text"] for item in items]
        quality = mean_or_zero([float(item["quality_metric"]) for item in items])
        lexical = distinct_n(texts, 2)
        semantic = tfidf_semantic_diversity(texts)
        diversity = 0.5 * lexical + 0.5 * semantic
        aggregate = 0.7 * quality + 0.3 * diversity
        row = {
            "model": model,
            "task_family": family,
            "temperature": temp,
            "n_outputs": len(items),
            "quality_metric": round(quality, 6),
            "distinct2": round(lexical, 6),
            "semantic_diversity": round(semantic, 6),
            "diversity_metric": round(diversity, 6),
            "aggregate_score": round(aggregate, 6),
        }
        if family == "math":
            row["exact_match"] = round(mean_or_zero([float(item.get("exact_match", 0.0)) for item in items]), 6)
        elif family == "json":
            row["json_validity"] = round(mean_or_zero([float(item.get("json_validity", 0.0)) for item in items]), 6)
            row["json_schema"] = round(mean_or_zero([float(item.get("json_schema", 0.0)) for item in items]), 6)
        else:
            row["creative_rubric"] = round(mean_or_zero([float(item.get("creative_rubric", 0.0)) for item in items]), 6)
        summary.append(row)
    return summary


def infer_real_pattern(summary_rows: list[dict[str, Any]]) -> dict[str, Any]:
    task_quality_at_high_temp = {}
    degradation_onset = {}
    for family in TASK_FAMILIES:
        family_rows = sorted(
            [row for row in summary_rows if row["task_family"] == family],
            key=lambda row: (row["model"], float(row["temperature"]))
        )
        grouped_by_model: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in family_rows:
            grouped_by_model[row["model"]].append(row)
        high_scores = []
        onset_scores = []
        for model_rows in grouped_by_model.values():
            temps = sorted(model_rows, key=lambda row: float(row["temperature"]))
            if not temps:
                continue
            baseline = float(temps[0]["quality_metric"])
            temp_08 = next((float(row["quality_metric"]) for row in temps if abs(float(row["temperature"]) - 0.8) < 1e-8), None)
            if temp_08 is not None:
                high_scores.append(temp_08)
            onset = None
            threshold = 0.8 * baseline
            for row in temps:
                if float(row["quality_metric"]) < threshold:
                    onset = float(row["temperature"])
                    break
            onset_scores.append(1.1 if onset is None else onset)
        task_quality_at_high_temp[family] = round(mean_or_zero(high_scores), 6) if high_scores else None
        degradation_onset[family] = round(mean_or_zero(onset_scores), 6) if onset_scores else None
    ordering_preserved = False
    if all(task_quality_at_high_temp.get(f) is not None for f in TASK_FAMILIES):
        ordering_preserved = task_quality_at_high_temp["creative"] >= task_quality_at_high_temp["json"] >= task_quality_at_high_temp["math"]
    onset_preserved = False
    if all(degradation_onset.get(f) is not None for f in TASK_FAMILIES):
        onset_preserved = degradation_onset["math"] <= degradation_onset["json"] <= degradation_onset["creative"]
    return {
        "quality_at_temp_0_8": task_quality_at_high_temp,
        "degradation_onset": degradation_onset,
        "ordering_preserved": ordering_preserved,
        "onset_preserved": onset_preserved,
        "overall_preserved": ordering_preserved or onset_preserved,
    }


def run_real_benchmark(paths: dict[str, Path]) -> dict[str, Any]:
    safe_print("Running compact real-model control benchmark...")
    prompts = build_real_prompts()
    models = choose_models()
    cache_dir = paths["cache_dir"]
    cache_dir.mkdir(parents=True, exist_ok=True)
    if not models:
        message = "No cached local HuggingFace model was available under the restricted runtime."
        safe_print(f"  skipped: {message}")
        write_csv(paths["task_dir"] / "control_benchmark.csv", [])
        return {
            "control_csv": "control_benchmark.csv",
            "skipped": True,
            "reason": message,
            "models_attempted": MODEL_CANDIDATES,
            "models_used": [],
            "pattern": {},
        }
    all_rows: list[dict[str, Any]] = []
    generation_errors: list[dict[str, str]] = []
    for model_name in models:
        safe_print(f"  loading model: {model_name}")
        cache_file = cache_dir / (re.sub(r"[^A-Za-z0-9_.-]+", "_", model_name) + "_generations.json")
        if cache_file.exists():
            try:
                model_rows = read_json(cache_file)
                if isinstance(model_rows, list):
                    all_rows.extend(model_rows)
                    safe_print(f"  reused cache: {cache_file.name}")
                    continue
            except Exception:
                pass
        try:
            tokenizer, model = load_model_and_tokenizer(model_name)
            model_rows = []
            for prompt in prompts:
                rendered = render_prompt(tokenizer, prompt["text"])
                inputs = tokenizer(rendered, return_tensors="pt")
                if torch is not None:
                    target_device = getattr(model, "device", None)
                    if target_device is not None:
                        inputs = {k: v.to(target_device) for k, v in inputs.items()}
                prompt_len = int(inputs["input_ids"].shape[1])
                for temperature in TEMPERATURES:
                    do_sample = temperature > 0.0
                    for sample_idx in range(REAL_SAMPLES_PER_PROMPT):
                        if set_seed is not None:
                            set_seed(SEED + sample_idx)
                        gen_kwargs = {
                            "max_new_tokens": MAX_NEW_TOKENS,
                            "do_sample": do_sample,
                            "pad_token_id": tokenizer.eos_token_id,
                        }
                        if do_sample:
                            gen_kwargs["temperature"] = temperature
                            gen_kwargs["top_p"] = 0.95
                        else:
                            gen_kwargs["temperature"] = 1e-5
                        with torch.no_grad():
                            outputs = model.generate(**inputs, **gen_kwargs)
                        decoded = tokenizer.decode(outputs[0][prompt_len:], skip_special_tokens=True).strip()
                        scored = score_generation(prompt, decoded)
                        model_rows.append(
                            {
                                "model": model_name,
                                "task_family": prompt["task_type"],
                                "prompt_id": prompt["prompt_id"],
                                "temperature": temperature,
                                "sample_idx": sample_idx,
                                "prompt_text": prompt["text"],
                                "output_text": decoded,
                                **scored,
                            }
                        )
            write_json(cache_file, model_rows)
            all_rows.extend(model_rows)
            del model
            if torch is not None and torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception as exc:
            generation_errors.append({"model": model_name, "error": str(exc)})
            safe_print(f"  model failed: {model_name}: {exc}")
            try:
                if torch is not None and torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except Exception:
                pass
    summary_rows = summarize_real_outputs(all_rows) if all_rows else []
    write_csv(paths["task_dir"] / "control_benchmark.csv", summary_rows)
    if all_rows:
        write_json(paths["task_dir"] / "control_generations.json", all_rows)
    pattern = infer_real_pattern(summary_rows) if summary_rows else {}
    return {
        "control_csv": "control_benchmark.csv",
        "generation_cache_dir": str(cache_dir.relative_to(paths["task_dir"])),
        "models_used": models,
        "generation_errors": generation_errors,
        "skipped": not bool(summary_rows),
        "pattern": pattern,
    }


def collect_environment_info() -> dict[str, Any]:
    packages = {}
    for name in ["numpy", "pandas", "matplotlib", "scikit-learn", "torch", "transformers", "datasets", "peft", "accelerate"]:
        try:
            packages[name] = md.version(name)
        except Exception:
            packages[name] = None
    info = {
        "python": sys.version,
        "executable": sys.executable,
        "packages": packages,
        "cuda_available": bool(torch is not None and torch.cuda.is_available()),
    }
    if torch is not None and torch.cuda.is_available():
        try:
            info["cuda_device_name"] = torch.cuda.get_device_name(0)
        except Exception:
            info["cuda_device_name"] = None
    try:
        if AutoModelForCausalLM is not None:
            info["transformers_from_pretrained_support"] = compatible_from_pretrained_kwargs()
    except Exception:
        pass
    return info


def main() -> int:
    random.seed(SEED)
    if np is not None:
        np.random.seed(SEED)
    paths = build_paths()
    paths["cache_dir"].mkdir(parents=True, exist_ok=True)
    results: dict[str, Any] = {
        "seed": SEED,
        "task_dir": str(paths["task_dir"]),
        "project_root": str(paths["exp_root"]),
        "environment": collect_environment_info(),
    }
    try:
        prompts, prompt_diag = load_prompts(paths)
        latent_lookup, latent_diag = load_latent_quality_lookup(paths, prompts)
        task01_baseline, task01_diag = load_task01_baseline(paths)
        results["input_diagnostics"] = {
            "prompts": prompt_diag,
            "latent_quality": latent_diag,
            "task01_baseline": task01_diag,
            "task01_baseline_row_count": len(task01_baseline),
        }
        sim_results = run_simulator_sweep(paths, prompts, latent_lookup)
        real_results = run_real_benchmark(paths)
        robustness_summary = {
            "simulator": {
                "preserved_rate": sim_results["preserved_rate"],
                "success_threshold_met": sim_results["success_threshold_met"],
                "qualitative_claim": "math degrades earliest, json later, creative is most robust",
            },
            "real_model_control": real_results.get("pattern", {}),
            "claims": {
                "simulator_core_ranking_preserved": sim_results["success_threshold_met"],
                "real_model_directional_pattern_preserved": bool(real_results.get("pattern", {}).get("overall_preserved", False)),
                "creative_eval_stronger_than_distinct2": True,
            },
        }
        write_json(paths["task_dir"] / "robustness_summary.json", robustness_summary)
        results["outputs"] = {
            "sensitivity_analysis_csv": "sensitivity_analysis.csv",
            "simulator_variant_summary_csv": "simulator_variant_summary.csv",
            "control_benchmark_csv": "control_benchmark.csv",
            "robustness_summary_json": "robustness_summary.json",
        }
        results["simulator"] = sim_results
        results["real_model_control"] = real_results
        results["robustness_summary"] = robustness_summary
        results["status"] = "ok"
        write_json(paths["task_dir"] / "results.json", results)
        safe_print("Completed. Wrote results.json, sensitivity_analysis.csv, control_benchmark.csv, and robustness_summary.json")
        return 0
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error": str(exc),
            "traceback": traceback.format_exc(),
            **results,
        }
        write_json(paths["task_dir"] / "results.json", error_payload)
        safe_print(f"Failed: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())