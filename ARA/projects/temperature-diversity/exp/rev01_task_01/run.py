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

import json
import math
import re
import sys
import csv
import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from statistics import mean, pstdev
from typing import Any


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


@dataclass
class Paths:
    task_dir: Path
    exp_root: Path
    outputs_dir: Path
    results_dir: Path


SEED = 20260418
COMPLEXITY_ORDER = ["low", "medium", "high", "very_high"]
DEFAULT_TEMPERATURES = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
DEFAULT_SAMPLES_PER_PROMPT = 20
CREATIVE_NOUNS = [
    "cat", "library", "storm", "garden", "clock", "ocean", "mirror", "city",
    "lantern", "violin", "forest", "archive", "window", "signal", "ember",
]
CREATIVE_VERBS = [
    "drifted", "glimmered", "echoed", "curved", "bloomed", "trembled", "unfurled",
    "wandered", "spilled", "stitched", "hummed", "gathered", "whispered",
]
CREATIVE_ADJECTIVES = [
    "quiet", "luminous", "restless", "amber", "salt-blue", "patient", "velvet",
    "fractured", "delicate", "radiant", "hushed", "feral", "distant",
]
JSON_VALUE_BANK = {
    "name": ["Ava", "Milo", "Rin", "Iris", "Kai"],
    "age": [24, 31, 42, 28, 35],
    "email": ["ava@example.com", "milo@example.com", "rin@example.com"],
    "address": ["12 Cedar St", "88 Market Ave", "5 River Rd"],
    "phone": ["555-0101", "555-0199", "555-0137"],
    "user": ["user_17", "user_21", "user_34"],
    "orders": [[{"item": "book", "qty": 1}], [{"item": "pen", "qty": 3}], []],
    "users": [[{"name": "Ava", "orders": [{"item": "book", "qty": 1}]}]],
}


def resolve_paths() -> Paths:
    task_dir = Path(__file__).resolve().parent
    exp_root = task_dir.parent
    return Paths(
        task_dir=task_dir,
        exp_root=exp_root,
        outputs_dir=exp_root / "outputs",
        results_dir=exp_root / "results",
    )


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def normalize_temperature(value: Any) -> float:
    return round(float(value), 6)


def complexity_index(complexity: str) -> int:
    try:
        return COMPLEXITY_ORDER.index(complexity)
    except ValueError:
        return 0


def sigma_for(task_type: str, temperature: float, complexity: str) -> float:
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


def inspect_metric_columns(rows: list[dict[str, Any]]) -> dict[str, list[str]]:
    prefixes = ["risk_at_cov_", "coverage_", "threshold_", "delta_"]
    discovered: dict[str, list[str]] = {}
    columns = list(rows[0].keys()) if rows else []
    for prefix in prefixes:
        cols = sorted([col for col in columns if str(col).startswith(prefix)])
        if cols:
            discovered[prefix] = cols
    return discovered


def load_prompts(paths: Paths) -> list[dict[str, Any]]:
    prompt_path = paths.outputs_dir / "prompts.json"
    if prompt_path.exists():
        prompts = load_json(prompt_path)
        if isinstance(prompts, list) and prompts:
            return prompts
    raise FileNotFoundError(f"Missing prompt source: {prompt_path}")


def fallback_latent_quality(task_type: str, complexity: str, temperature: float) -> float:
    c_idx = complexity_index(complexity)
    t = float(temperature)
    if task_type == "math":
        q = 1.0 - (0.95 * t) * (1.0 + 0.25 * c_idx)
    elif task_type == "json":
        q = 1.0 - (0.55 * t) * (0.9 + 0.18 * c_idx)
    else:
        q = 0.95 - (0.10 * t) * (0.7 + 0.10 * c_idx)
    return float(min(1.0, max(0.02, q)))


def read_csv_rows(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def build_latent_quality_lookup(paths: Paths, prompts: list[dict[str, Any]]) -> tuple[dict[tuple[Any, float], float], dict[str, Any]]:
    quality_path = paths.results_dir / "quality_metrics.csv"
    diagnostics: dict[str, Any] = {"source": str(quality_path), "columns": [], "discovered_prefix_metrics": {}}
    prompt_meta = {prompt["prompt_id"]: prompt for prompt in prompts}
    lookup: dict[tuple[Any, float], float] = {}
    if quality_path.exists():
        quality_rows = read_csv_rows(quality_path)
        diagnostics["columns"] = list(quality_rows[0].keys()) if quality_rows else []
        diagnostics["discovered_prefix_metrics"] = inspect_metric_columns(quality_rows)
        required = {"prompt_id", "temperature"}
        numeric_candidates: list[str] = []
        if quality_rows:
            for col in quality_rows[0].keys():
                if col in {"prompt_id", "task_type", "complexity", "temperature", "sample_idx"}:
                    continue
                try:
                    [float(row[col]) for row in quality_rows if row.get(col, "") != ""]
                    numeric_candidates.append(col)
                except Exception:
                    continue
        metric_col = "quality_score" if "quality_score" in diagnostics["columns"] else (numeric_candidates[0] if numeric_candidates else None)
        if metric_col is not None and required.issubset(diagnostics["columns"]):
            grouped_values: dict[tuple[Any, float], list[float]] = defaultdict(list)
            for row in quality_rows:
                try:
                    prompt_id = int(row["prompt_id"])
                except Exception:
                    prompt_id = row["prompt_id"]
                key = (prompt_id, normalize_temperature(row["temperature"]))
                try:
                    grouped_values[key].append(float(row[metric_col]))
                except Exception:
                    continue
            for key, values in grouped_values.items():
                lookup[key] = float(min(1.0, max(0.0, mean(values))))
    if lookup:
        return lookup, diagnostics
    for prompt_id, prompt in prompt_meta.items():
        for temp in DEFAULT_TEMPERATURES:
            lookup[(prompt_id, temp)] = fallback_latent_quality(prompt["task_type"], prompt["complexity"], temp)
    diagnostics["fallback_used"] = True
    return lookup, diagnostics


def infer_temperatures(latent_lookup: dict[tuple[Any, float], float]) -> list[float]:
    temps = sorted({temp for _, temp in latent_lookup})
    return temps or list(DEFAULT_TEMPERATURES)


def infer_samples_per_prompt(paths: Paths) -> int:
    quality_path = paths.results_dir / "quality_metrics.csv"
    if quality_path.exists():
        rows = read_csv_rows(quality_path)
        if rows and "sample_idx" in rows[0]:
            unique = {row["sample_idx"] for row in rows if row.get("sample_idx", "") != ""}
            return len(unique) or DEFAULT_SAMPLES_PER_PROMPT
    return DEFAULT_SAMPLES_PER_PROMPT


def extract_numbers(text: str) -> list[float]:
    numbers = re.findall(r"-?\d+(?:\.\d+)?", text)
    return [float(x) for x in numbers]


def score_math(output_text: str, answer: float) -> float:
    nums = extract_numbers(output_text)
    if not nums:
        return 0.0
    pred = nums[-1]
    return 1.0 if math.isclose(pred, float(answer), rel_tol=1e-9, abs_tol=1e-9) else 0.0


def score_json(output_text: str, schema: dict[str, Any]) -> float:
    try:
        obj = json.loads(output_text)
    except Exception:
        return 0.0
    required_fields = list(schema.get("fields", []))
    schema_type = schema.get("type", "object")
    if schema_type == "array":
        if not isinstance(obj, list):
            return 0.0
        if not obj:
            return 0.6
        first = obj[0]
        if not isinstance(first, dict):
            return 0.0
        keys_present = sum(1 for field in required_fields if field in first)
        return float(keys_present / max(1, len(required_fields)))
    if not isinstance(obj, dict):
        return 0.0
    score = sum(1 for field in required_fields if field in obj) / max(1, len(required_fields))
    if "orders" in required_fields and not isinstance(obj.get("orders"), list):
        score *= 0.5
    if schema.get("nested") and required_fields and score > 0.0:
        score = min(1.0, score * 1.0)
    return float(score)


def score_creative(output_text: str, prompt_text: str, sigma: float) -> float:
    tokens = re.findall(r"[A-Za-z']+", output_text.lower())
    if not tokens:
        return 0.0
    unique_ratio = len(set(tokens)) / max(1, len(tokens))
    punctuation_score = 1.0 if any(ch in output_text for ch in ".!?;") else 0.5
    prompt_overlap = len(set(tokens) & set(re.findall(r"[A-Za-z']+", prompt_text.lower()))) / max(1, len(set(re.findall(r"[A-Za-z']+", prompt_text.lower()))))
    repetition_penalty = max(Counter(tokens).values()) / max(3.0, len(tokens))
    fluency = max(0.0, 1.0 - 0.35 * sigma)
    score = 0.35 * unique_ratio + 0.25 * punctuation_score + 0.20 * fluency + 0.20 * prompt_overlap - 0.20 * repetition_penalty
    return float(min(1.0, max(0.0, score)))


def token_set(text: str) -> set[str]:
    return set(re.findall(r"[A-Za-z0-9_.-]+", text.lower()))


def pairwise_distance(task_type: str, outputs: list[str]) -> float:
    if len(outputs) < 2:
        return 0.0
    distances: list[float] = []
    if task_type == "math":
        values: list[float | None] = []
        for out in outputs:
            nums = extract_numbers(out)
            values.append(nums[-1] if nums else None)
        finite_vals = [v for v in values if v is not None]
        scale = max(1.0, pstdev(finite_vals) if len(finite_vals) > 1 else max((abs(v) for v in finite_vals), default=1.0))
        for a, b in combinations(values, 2):
            if a is None or b is None:
                distances.append(1.0)
            else:
                distances.append(float(min(1.0, abs(a - b) / (scale + 1.0))))
    else:
        sets = [token_set(out) for out in outputs]
        for a, b in combinations(sets, 2):
            union = len(a | b)
            if union == 0:
                distances.append(0.0)
            else:
                distances.append(1.0 - (len(a & b) / union))
    return float(mean(distances)) if distances else 0.0


def format_number(value: float) -> str:
    if math.isclose(value, round(value), abs_tol=1e-9):
        return str(int(round(value)))
    return f"{value:.2f}"


def sample_math_output(prompt: dict[str, Any], q_i: float, sigma: float, rng: random.Random) -> str:
    answer = float(prompt["answer"])
    if rng.random() < q_i:
        return format_number(answer)
    scale = max(1.0, abs(answer) * (0.10 + sigma))
    noisy = answer + rng.gauss(0.0, scale)
    if math.isclose(answer, round(answer), abs_tol=1e-9):
        noisy = float(int(round(noisy)))
    else:
        noisy = round(noisy, 2)
    if rng.random() < min(0.35, sigma):
        return f"The answer is {format_number(noisy)}"
    return format_number(noisy)


def build_json_object(schema: dict[str, Any], rng: random.Random) -> Any:
    schema_type = schema.get("type", "object")
    fields = list(schema.get("fields", []))
    if schema_type == "array":
        row = {}
        for field in fields:
            values = JSON_VALUE_BANK.get(field, [field])
            row[field] = values[rng.randrange(len(values))]
        return [row]
    obj = {}
    for field in fields:
        values = JSON_VALUE_BANK.get(field, [field])
        obj[field] = values[rng.randrange(len(values))]
    return obj


def sample_json_output(prompt: dict[str, Any], q_i: float, sigma: float, rng: random.Random) -> str:
    schema = prompt.get("schema", {})
    obj = build_json_object(schema, rng)
    if rng.random() < q_i:
        return json.dumps(obj, sort_keys=True)
    corruption = rng.randrange(4)
    if isinstance(obj, list):
        if corruption == 0 and obj and isinstance(obj[0], dict):
            obj[0].pop(next(iter(obj[0])), None)
            return json.dumps(obj, sort_keys=True)
        if corruption == 1:
            return json.dumps({"users": obj}, sort_keys=True)
        broken = json.dumps(obj, sort_keys=True)
        return broken[:-1] if broken else "["
    if corruption == 0 and obj:
        obj.pop(next(iter(obj)), None)
        return json.dumps(obj, sort_keys=True)
    if corruption == 1:
        text = json.dumps(obj, sort_keys=True)
        return text[:-1]
    if corruption == 2:
        text = json.dumps(obj, sort_keys=True)
        return text.replace('"', "", 1)
    obj["unexpected"] = None if sigma < 0.2 else "noise"
    return json.dumps(obj, sort_keys=True)


def creative_sentence(prompt_text: str, sigma: float, rng: random.Random, idx: int) -> str:
    subject = rng.choice(CREATIVE_NOUNS)
    verb = rng.choice(CREATIVE_VERBS)
    adjective = rng.choice(CREATIVE_ADJECTIVES)
    if idx == 0:
        return f"{prompt_text.rstrip('.')} with a {adjective} {subject} that {verb} through the scene."
    if sigma < 0.12:
        return f"The {adjective} {subject} {verb} softly, keeping the image precise and coherent."
    if sigma < 0.24:
        return f"A {adjective} {subject} {verb} past the frame while another detail turns unexpectedly warm."
    return f"The {subject} {verb}, the {rng.choice(CREATIVE_ADJECTIVES)} light bends, and the moment grows strange but vivid."


def sample_creative_output(prompt: dict[str, Any], q_i: float, sigma: float, rng: random.Random) -> str:
    prompt_text = prompt["text"]
    c_idx = complexity_index(prompt["complexity"])
    n_sentences = 1 + c_idx
    if rng.random() >= q_i:
        n_sentences = max(1, n_sentences - 1 + rng.randrange(3))
    sentences = [creative_sentence(prompt_text, sigma + 0.03 * i, rng, i) for i in range(n_sentences)]
    if rng.random() >= q_i and sigma > 0.12:
        sentences.append(f"It {rng.choice(CREATIVE_VERBS)} beyond the expected outline.")
    return " ".join(sentences)


def sample_output(prompt: dict[str, Any], q_i: float, sigma: float, rng: random.Random) -> str:
    task_type = prompt["task_type"]
    if task_type == "math":
        return sample_math_output(prompt, q_i, sigma, rng)
    if task_type == "json":
        return sample_json_output(prompt, q_i, sigma, rng)
    return sample_creative_output(prompt, q_i, sigma, rng)


def score_output(prompt: dict[str, Any], output_text: str, sigma: float) -> float:
    task_type = prompt["task_type"]
    if task_type == "math":
        return score_math(output_text, float(prompt["answer"]))
    if task_type == "json":
        return score_json(output_text, prompt.get("schema", {}))
    return score_creative(output_text, prompt["text"], sigma)


def build_config(paths: Paths, temperatures: list[float], samples_per_prompt: int, diagnostics: dict[str, Any]) -> dict[str, Any]:
    return {
        "project_root": str(paths.task_dir),
        "parent_experiment_root": str(paths.exp_root),
        "seed": SEED,
        "temperatures": temperatures,
        "samples_per_prompt": samples_per_prompt,
        "sigma_definition": {
            "description": "Temperature- and complexity-scaled stochasticity injected into observable outputs r_i.",
            "math": "sigma = min(0.95, (0.015 + 0.22*T + 0.05*T^2) * (1 + 0.3*c_idx))",
            "json": "sigma = min(0.95, (0.03 + 0.10*T + 0.03*T^2) * (0.9 + 0.18*c_idx))",
            "creative": "sigma = min(0.75, (0.05 + 0.08*T) * (0.8 + 0.12*c_idx))",
        },
        "generation_rules": {
            "math": "Sample exact answer with probability q_i; otherwise perturb the numeric answer using sigma-scaled Gaussian noise.",
            "json": "Emit valid schema-conforming JSON with probability q_i; otherwise remove keys, alter structure, or corrupt syntax.",
            "creative": "Compose template-based text with lexical variation; higher sigma increases stylistic drift and instability.",
        },
        "input_diagnostics": {
            "prompt_source": str(paths.outputs_dir / "prompts.json"),
            "quality_reference": diagnostics,
        },
    }


def compute_cliff_temperature(summary_df: list[dict[str, Any]], task_type: str) -> float | None:
    grouped: dict[float, list[float]] = defaultdict(list)
    for row in summary_df:
        if row["task_type"] == task_type:
            grouped[float(row["temperature"])].append(float(row["Q"]))
    if not grouped:
        return None
    pairs = sorted((temp, mean(values)) for temp, values in grouped.items())
    baseline = float(pairs[0][1])
    threshold = 0.8 * baseline
    for temperature, q_value in pairs:
        if float(q_value) < threshold:
            return float(temperature)
    return None


def main() -> int:
    try:
        paths = resolve_paths()
        rng = random.Random(SEED)
        safe_print("Loading prompts and latent quality references...")
        prompts = load_prompts(paths)
        latent_lookup, diagnostics = build_latent_quality_lookup(paths, prompts)
        temperatures = infer_temperatures(latent_lookup)
        samples_per_prompt = infer_samples_per_prompt(paths)
        config = build_config(paths, temperatures, samples_per_prompt, diagnostics)

        safe_print(f"Sampling explicit outputs for {len(prompts)} prompts across {len(temperatures)} temperatures...")
        sampled_rows: list[dict[str, Any]] = []
        grouped_outputs: dict[tuple[str, str, float, Any], list[str]] = defaultdict(list)

        for prompt in prompts:
            prompt_id = prompt["prompt_id"]
            for temperature in temperatures:
                q_i = float(latent_lookup.get((prompt_id, temperature), fallback_latent_quality(prompt["task_type"], prompt["complexity"], temperature)))
                sigma = sigma_for(prompt["task_type"], temperature, prompt["complexity"])
                for sample_idx in range(samples_per_prompt):
                    output_text = sample_output(prompt, q_i, sigma, rng)
                    observed_quality = score_output(prompt, output_text, sigma)
                    record = {
                        "prompt_id": prompt_id,
                        "task_type": prompt["task_type"],
                        "complexity": prompt["complexity"],
                        "temperature": temperature,
                        "sample_idx": sample_idx,
                        "sigma": round(sigma, 6),
                        "latent_quality_q": round(q_i, 6),
                        "prompt_text": prompt["text"],
                        "output_text": output_text,
                        "observed_quality": round(observed_quality, 6),
                    }
                    sampled_rows.append(record)
                    grouped_outputs[(prompt["task_type"], prompt["complexity"], temperature, prompt_id)].append(output_text)

        safe_print(f"Generated {len(sampled_rows)} sampled outputs. Computing diversity and baseline metrics...")

        per_prompt_rows: list[dict[str, Any]] = []
        for (task_type, complexity, temperature, prompt_id), outputs in grouped_outputs.items():
            subset = [row for row in sampled_rows if row["prompt_id"] == prompt_id and row["temperature"] == temperature]
            q_val = float(mean([row["observed_quality"] for row in subset])) if subset else 0.0
            d_val = pairwise_distance(task_type, outputs)
            per_prompt_rows.append(
                {
                    "prompt_id": prompt_id,
                    "task_type": task_type,
                    "complexity": complexity,
                    "temperature": temperature,
                    "n_outputs": len(outputs),
                    "Q": round(q_val, 6),
                    "D": round(d_val, 6),
                    "U": round(q_val * d_val, 6),
                    "mean_sigma": round(float(mean([row["sigma"] for row in subset])) if subset else 0.0, 6),
                    "mean_latent_quality_q": round(float(mean([row["latent_quality_q"] for row in subset])) if subset else 0.0, 6),
                }
            )

        grouped_summary: dict[tuple[str, str, float], list[dict[str, Any]]] = defaultdict(list)
        for row in per_prompt_rows:
            grouped_summary[(row["task_type"], row["complexity"], row["temperature"])].append(row)
        summary_rows: list[dict[str, Any]] = []
        for (task_type, complexity, temperature), rows in sorted(grouped_summary.items()):
            summary_rows.append(
                {
                    "task_type": task_type,
                    "complexity": complexity,
                    "temperature": temperature,
                    "n_prompts": len({row["prompt_id"] for row in rows}),
                    "n_outputs": sum(int(row["n_outputs"]) for row in rows),
                    "Q": round(mean([float(row["Q"]) for row in rows]), 6),
                    "D": round(mean([float(row["D"]) for row in rows]), 6),
                    "U": round(mean([float(row["U"]) for row in rows]), 6),
                    "mean_sigma": round(mean([float(row["mean_sigma"]) for row in rows]), 6),
                    "mean_latent_quality_q": round(mean([float(row["mean_latent_quality_q"]) for row in rows]), 6),
                }
            )
        summary_df = summary_rows

        family_summary_rows: list[dict[str, Any]] = []
        grouped_family: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for row in summary_rows:
            grouped_family[(row["task_type"], row["complexity"])].append(row)
        for (task_type, complexity), rows in sorted(grouped_family.items()):
            best = sorted(rows, key=lambda row: (-float(row["U"]), float(row["temperature"])))[0]
            family_summary_rows.append(
                {
                    "family": f"{task_type}_{complexity}",
                    "best_temperature_by_U": best["temperature"],
                    "best_Q": best["Q"],
                    "best_D": best["D"],
                    "best_U": best["U"],
                }
            )
        family_summary_df = family_summary_rows

        family_order = ["math", "json", "creative"]
        cliff_map = {family: compute_cliff_temperature(summary_df, family) for family in family_order}
        valid_cliffs = [(family, cliff) for family, cliff in cliff_map.items() if cliff is not None]
        qualitative_trend = (
            len(valid_cliffs) >= 2
            and cliff_map.get("math") is not None
            and cliff_map.get("json") is not None
            and cliff_map["math"] <= cliff_map["json"]
            and (cliff_map.get("creative") is None or cliff_map["json"] <= cliff_map["creative"])
        )

        config_path = paths.task_dir / "simulator_config.json"
        sampled_json_path = paths.task_dir / "sampled_outputs.json"
        sampled_csv_path = paths.task_dir / "sampled_outputs.csv"
        metrics_path = paths.task_dir / "baseline_metrics.csv"
        family_path = paths.task_dir / "family_summary.csv"
        results_path = paths.task_dir / "results.json"

        config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")
        sampled_json_path.write_text(json.dumps(sampled_rows, indent=2), encoding="utf-8")
        with sampled_csv_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(sampled_rows[0].keys()))
            writer.writeheader()
            writer.writerows(sampled_rows)
        with metrics_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(summary_rows[0].keys()))
            writer.writeheader()
            writer.writerows(summary_rows)
        with family_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(family_summary_rows[0].keys()))
            writer.writeheader()
            writer.writerows(family_summary_rows)

        results = {
            "seed": SEED,
            "project_root": str(paths.task_dir),
            "input_files": {
                "prompts": str(paths.outputs_dir / "prompts.json"),
                "quality_metrics": str(paths.results_dir / "quality_metrics.csv"),
            },
            "output_files": {
                "sampled_outputs_json": str(sampled_json_path.name),
                "sampled_outputs_csv": str(sampled_csv_path.name),
                "baseline_metrics_csv": str(metrics_path.name),
                "family_summary_csv": str(family_path.name),
                "simulator_config_json": str(config_path.name),
            },
            "counts": {
                "n_prompts": int(len(prompts)),
                "n_temperatures": int(len(temperatures)),
                "samples_per_prompt": int(samples_per_prompt),
                "n_sampled_outputs": int(len(sampled_rows)),
            },
            "qualitative_check": {
                "cliff_temperature_by_family": cliff_map,
                "trend_matches_paper": bool(qualitative_trend),
                "expected_trend": "math degrades earliest, structured/json later, creative most robust",
            },
            "metric_columns_detected": diagnostics,
            "summary": summary_rows,
            "best_by_family": family_summary_rows,
        }
        results_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

        safe_print("Wrote simulator_config.json, sampled_outputs.{json,csv}, baseline_metrics.csv, family_summary.csv, and results.json")
        safe_print(json.dumps(results["qualitative_check"], indent=2))
        return 0
    except FileNotFoundError as exc:
        safe_print(f"Input error: {exc}", file=sys.stderr)
        error_payload = {"status": "error", "error_type": "FileNotFoundError", "message": str(exc)}
        Path("results.json").write_text(json.dumps(error_payload, indent=2), encoding="utf-8")
        return 1
    except Exception as exc:
        safe_print(f"Execution failed: {exc}", file=sys.stderr)
        error_payload = {"status": "error", "error_type": type(exc).__name__, "message": str(exc)}
        Path("results.json").write_text(json.dumps(error_payload, indent=2), encoding="utf-8")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())