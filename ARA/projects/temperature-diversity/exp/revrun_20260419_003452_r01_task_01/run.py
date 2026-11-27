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
import importlib.util
import json
import math
import os
import random
import re
import sys
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean


PRINT_ENABLED = True
SEED = 20260419
COMPLEXITY_ORDER = ["low", "medium", "high", "very_high"]
COMPLEXITY_MAP = {name: idx for idx, name in enumerate(COMPLEXITY_ORDER)}


def safe_print(*args, **kwargs):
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


def clamp(value, low=0.0, high=1.0):
    return float(max(low, min(high, value)))


def normalize_temperature(value):
    return round(float(value), 6)


def sigmoid(x, k, threshold):
    z = max(-60.0, min(60.0, k * (x - threshold)))
    return 1.0 / (1.0 + math.exp(-z))


def safe_mean(values, default=0.0):
    return float(mean(values)) if values else float(default)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, payload):
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def read_csv_rows(path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv_rows(path, rows):
    if not rows:
        with path.open("w", encoding="utf-8", newline="") as handle:
            handle.write("")
        return
    fieldnames = []
    seen = set()
    for row in rows:
        for key in row:
            if key not in seen:
                fieldnames.append(key)
                seen.add(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def detect_environment():
    packages = {}
    for name in ["numpy", "pandas", "matplotlib", "sklearn", "statsmodels"]:
        spec = importlib.util.find_spec(name)
        packages[name] = bool(spec)
    return {
        "python_executable": sys.executable,
        "python_version": sys.version,
        "package_available": packages,
        "cwd": str(Path.cwd()),
    }


def derive_paths():
    task_dir = Path(__file__).resolve().parent
    exp_root = task_dir.parent
    return {
        "task_dir": task_dir,
        "exp_root": exp_root,
        "outputs_dir": exp_root / "outputs",
        "results_dir": exp_root / "results",
        "prior_task_dir": exp_root / "rev01_task_01",
    }


def discover_metric_columns(rows):
    prefixes = ["risk_at_cov_", "coverage_", "threshold_", "delta_"]
    columns = list(rows[0].keys()) if rows else []
    found = {}
    for prefix in prefixes:
        matched = sorted(col for col in columns if str(col).startswith(prefix))
        if matched:
            found[prefix] = matched
    return found


def is_numeric_column(rows, column, sample_limit=200):
    checked = 0
    for row in rows:
        value = row.get(column, "")
        if value in ("", None):
            continue
        try:
            float(value)
        except Exception:
            return False
        checked += 1
        if checked >= sample_limit:
            break
    return checked > 0


def choose_metric_column(rows, protected_columns, preferred_names):
    columns = list(rows[0].keys()) if rows else []
    for name in preferred_names:
        if name in columns and is_numeric_column(rows, name):
            return name
    numeric_candidates = [
        col for col in columns
        if col not in protected_columns and is_numeric_column(rows, col)
    ]
    return numeric_candidates[0] if numeric_candidates else None


def load_prompts(paths):
    prompt_path = paths["outputs_dir"] / "prompts.json"
    prompts = read_json(prompt_path)
    if not isinstance(prompts, list) or not prompts:
        raise ValueError(f"Unexpected prompt payload in {prompt_path}")
    families = Counter(str(prompt.get("task_type", "unknown")) for prompt in prompts)
    complexities = Counter(str(prompt.get("complexity", "unknown")) for prompt in prompts)
    return prompts, {
        "prompt_source": str(prompt_path),
        "n_prompts": len(prompts),
        "family_counts": dict(sorted(families.items())),
        "complexity_counts": dict(sorted(complexities.items())),
    }


def load_quality_rows(paths):
    path = paths["results_dir"] / "quality_metrics.csv"
    rows = read_csv_rows(path)
    if not rows:
        raise ValueError(f"No rows in {path}")
    protected = {"prompt_id", "task_type", "complexity", "temperature", "sample_idx"}
    metric_col = choose_metric_column(rows, protected, ["quality_score"])
    if metric_col is None:
        raise ValueError("Could not find a numeric quality metric column")
    return rows, {
        "source": str(path),
        "row_count": len(rows),
        "columns": list(rows[0].keys()),
        "selected_metric": metric_col,
        "prefix_metrics": discover_metric_columns(rows),
    }


def load_diversity_rows(paths):
    path = paths["results_dir"] / "diversity_metrics.csv"
    rows = read_csv_rows(path)
    if not rows:
        raise ValueError(f"No rows in {path}")
    protected = {"prompt_id", "task_type", "complexity", "temperature"}
    columns = list(rows[0].keys())
    prefix_metrics = discover_metric_columns(rows)
    component_cols = []
    for name in ["semantic_diversity", "distinct_n", "self_bleu"]:
        if name in columns and is_numeric_column(rows, name):
            component_cols.append(name)
    if not component_cols:
        fallback = choose_metric_column(rows, protected, [])
        if fallback:
            component_cols.append(fallback)
    if not component_cols:
        raise ValueError("Could not find numeric diversity metric columns")
    return rows, {
        "source": str(path),
        "row_count": len(rows),
        "columns": columns,
        "selected_components": component_cols,
        "prefix_metrics": prefix_metrics,
    }


def get_temperatures(quality_rows):
    temps = sorted({normalize_temperature(row["temperature"]) for row in quality_rows if row.get("temperature", "") != ""})
    if not temps:
        raise ValueError("No temperatures discovered in quality rows")
    return temps


def get_samples_per_prompt(quality_rows):
    sample_keys = defaultdict(set)
    for row in quality_rows:
        pid = str(row.get("prompt_id"))
        sidx = row.get("sample_idx", "")
        if sidx != "":
            sample_keys[pid].add(str(sidx))
    counts = [len(v) for v in sample_keys.values() if v]
    return max(counts) if counts else 1


def complexity_index(value):
    return COMPLEXITY_MAP.get(str(value), 0)


def sigma_tc(temperature, complexity):
    c = complexity_index(complexity)
    t = float(temperature)
    base = 0.04 + 0.08 * t + 0.06 * (t ** 2)
    scale = 1.0 + 0.18 * c
    return clamp(base * scale, 0.01, 0.95)


def diversity_from_components(row, columns):
    values = []
    if "semantic_diversity" in columns and row.get("semantic_diversity", "") not in ("", None):
        values.append(clamp(float(row["semantic_diversity"])))
    if "distinct_n" in columns and row.get("distinct_n", "") not in ("", None):
        values.append(clamp(float(row["distinct_n"])))
    if "self_bleu" in columns and row.get("self_bleu", "") not in ("", None):
        values.append(clamp(1.0 - float(row["self_bleu"])))
    for col in columns:
        if col in {"semantic_diversity", "distinct_n", "self_bleu"}:
            continue
        value = row.get(col, "")
        if value in ("", None):
            continue
        values.append(clamp(float(value)))
    return safe_mean(values)


def build_latent_quality_lookup(quality_rows, metric_col):
    grouped = defaultdict(list)
    for row in quality_rows:
        try:
            key = (str(row["prompt_id"]), normalize_temperature(row["temperature"]))
            grouped[key].append(clamp(float(row[metric_col])))
        except Exception:
            continue
    return {key: safe_mean(values) for key, values in grouped.items()}


def build_observed_diversity_lookup(diversity_rows, component_cols):
    lookup = {}
    for row in diversity_rows:
        try:
            key = (str(row["prompt_id"]), normalize_temperature(row["temperature"]))
            lookup[key] = diversity_from_components(row, component_cols)
        except Exception:
            continue
    return lookup


def observed_quality_from_latent(task_type, latent_q, sigma_value, logistic_k, threshold, rng):
    noise = rng.gauss(0.0, sigma_value)
    effective = clamp(latent_q - noise)
    if task_type == "math":
        return 1.0 if effective >= threshold else 0.0
    if task_type == "json":
        return clamp(0.15 + 0.85 * sigmoid(effective, logistic_k, threshold))
    creative_boost = 0.08 * sigmoid(sigma_value + 0.1, 8.0, 0.22)
    return clamp(0.45 * effective + 0.40 * sigmoid(effective, logistic_k, threshold - 0.05) + creative_boost)


def combine_structured_quality(base_quality, structured_quality, mode):
    q = clamp(base_quality)
    s = clamp(structured_quality)
    if mode == "multiplicative":
        return q * s
    if mode == "min":
        return min(q, s)
    if mode == "harmonic_mean":
        denom = q + s
        return 0.0 if denom <= 0 else 2.0 * q * s / denom
    return 0.5 * (q + s)


def compute_utility(quality, diversity, utility_def):
    q = clamp(quality)
    d = clamp(diversity)
    if utility_def == "product":
        return q * d
    if utility_def == "harmonic":
        denom = q + d
        return 0.0 if denom <= 0 else 2.0 * q * d / denom
    if utility_def == "quality_weighted":
        return 0.7 * q + 0.3 * d
    if utility_def == "balanced":
        return 0.5 * q + 0.5 * d
    return q * d


def structured_quality_score(task_type, observed_diversity):
    d = clamp(observed_diversity)
    if task_type == "creative":
        return clamp(0.92 + 0.05 * (1.0 - d))
    if task_type == "json":
        return clamp(1.0 - 0.55 * d)
    if task_type == "math":
        return clamp(1.0 - 0.35 * d)
    return clamp(1.0 - 0.45 * d)


def bootstrap_interval(values, rng, n_boot=400):
    clean = [float(x) for x in values if x is not None]
    if not clean:
        return {"mean": None, "ci_low": None, "ci_high": None}
    if len(clean) == 1:
        value = clean[0]
        return {"mean": value, "ci_low": value, "ci_high": value}
    means = []
    for _ in range(n_boot):
        sample = [clean[rng.randrange(len(clean))] for _ in range(len(clean))]
        means.append(safe_mean(sample))
    means.sort()
    lo = means[int(0.025 * (len(means) - 1))]
    hi = means[int(0.975 * (len(means) - 1))]
    return {"mean": safe_mean(clean), "ci_low": lo, "ci_high": hi}


def make_design_row(record):
    task = str(record["task_type"])
    return [
        1.0,
        float(record["temperature"]),
        float(record["temperature"]) ** 2,
        1.0 if task == "json" else 0.0,
        1.0 if task == "creative" else 0.0,
        float(record["temperature"]) * (1.0 if task == "json" else 0.0),
        float(record["temperature"]) * (1.0 if task == "creative" else 0.0),
        float(record["complexity_num"]),
        float(record["temperature"]) * float(record["complexity_num"]),
    ]


def make_task_subset_design_row(record):
    return [
        1.0,
        float(record["temperature"]),
        float(record["temperature"]) ** 2,
        float(record["complexity_num"]),
        float(record["temperature"]) * float(record["complexity_num"]),
    ]


def solve_linear_system(matrix, vector):
    n = len(vector)
    aug = [list(matrix[i]) + [vector[i]] for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) < 1e-10:
            raise ValueError("Singular system")
        aug[col], aug[pivot] = aug[pivot], aug[col]
        scale = aug[col][col]
        aug[col] = [v / scale for v in aug[col]]
        for row in range(n):
            if row == col:
                continue
            factor = aug[row][col]
            if factor == 0:
                continue
            aug[row] = [aug[row][k] - factor * aug[col][k] for k in range(n + 1)]
    return [aug[i][-1] for i in range(n)]


def fit_ols(records, target_key, design_fn=None, coef_names=None):
    if not records:
        raise ValueError("No records for regression")
    if design_fn is None:
        design_fn = make_design_row
    x_rows = [design_fn(record) for record in records]
    y_vals = [float(record[target_key]) for record in records]
    p = len(x_rows[0])
    xtx = [[0.0] * p for _ in range(p)]
    xty = [0.0] * p
    for row, y in zip(x_rows, y_vals):
        for i in range(p):
            xty[i] += row[i] * y
            for j in range(p):
                xtx[i][j] += row[i] * row[j]
    beta = solve_linear_system(xtx, xty)
    preds = [sum(beta[i] * row[i] for i in range(p)) for row in x_rows]
    resid = [y - pred for y, pred in zip(y_vals, preds)]
    sse = sum(r * r for r in resid)
    y_bar = safe_mean(y_vals)
    sst = sum((y - y_bar) ** 2 for y in y_vals)
    r2 = None if sst <= 0 else 1.0 - sse / sst
    if coef_names is None:
        coef_names = [
            "intercept",
            "temperature",
            "temperature_sq",
            "task_json",
            "task_creative",
            "temp_x_json",
            "temp_x_creative",
            "complexity_num",
            "temp_x_complexity",
        ]
    if len(coef_names) != len(beta):
        raise ValueError("Coefficient names do not match design width")
    return {"coefficients": dict(zip(coef_names, beta)), "r2": r2, "n_obs": len(records)}


def bootstrap_prompt_model(records, target_key, rng, n_boot=250, design_fn=None, coef_names=None):
    by_prompt = defaultdict(list)
    for record in records:
        by_prompt[str(record["prompt_id"])].append(record)
    prompt_ids = sorted(by_prompt)
    if not prompt_ids:
        raise ValueError("No prompt groups for bootstrap")
    baseline_fit = fit_ols(records, target_key, design_fn=design_fn, coef_names=coef_names)
    coeff_names = list(baseline_fit["coefficients"].keys())
    boot = {name: [] for name in coeff_names}
    for _ in range(n_boot):
        sampled_ids = [prompt_ids[rng.randrange(len(prompt_ids))] for _ in range(len(prompt_ids))]
        sampled_records = []
        for new_idx, prompt_id in enumerate(sampled_ids):
            for record in by_prompt[prompt_id]:
                copied = dict(record)
                copied["prompt_id"] = f"boot_{new_idx}_{prompt_id}"
                sampled_records.append(copied)
        try:
            fit = fit_ols(sampled_records, target_key, design_fn=design_fn, coef_names=coef_names)
        except Exception:
            continue
        for name, value in fit["coefficients"].items():
            boot[name].append(value)
    intervals = {}
    for name, values in boot.items():
        summary = bootstrap_interval(values, rng)
        intervals[name] = {
            "estimate": baseline_fit["coefficients"][name],
            "ci_low": summary["ci_low"],
            "ci_high": summary["ci_high"],
        }
    baseline_fit["bootstrap_coefficients"] = intervals
    baseline_fit["method"] = "prompt_cluster_bootstrap_ols"
    return baseline_fit


def bootstrap_curve_intervals(records, family_key, metric_key, rng, n_boot=300):
    by_prompt = defaultdict(list)
    for record in records:
        by_prompt[str(record["prompt_id"])].append(record)
    prompt_ids = sorted(by_prompt)
    grouped = defaultdict(list)
    for record in records:
        grouped[(str(record[family_key]), normalize_temperature(record["temperature"]))].append(float(record[metric_key]))
    baseline = {}
    for key, values in grouped.items():
        baseline[key] = safe_mean(values)
    boot_values = defaultdict(list)
    for _ in range(n_boot):
        sampled_ids = [prompt_ids[rng.randrange(len(prompt_ids))] for _ in range(len(prompt_ids))]
        sampled_records = []
        for prompt_id in sampled_ids:
            sampled_records.extend(by_prompt[prompt_id])
        temp_group = defaultdict(list)
        for record in sampled_records:
            temp_group[(str(record[family_key]), normalize_temperature(record["temperature"]))].append(float(record[metric_key]))
        for key, values in temp_group.items():
            boot_values[key].append(safe_mean(values))
    rows = []
    for (family, temp), estimate in sorted(baseline.items(), key=lambda x: (x[0][0], x[0][1])):
        vals = sorted(boot_values.get((family, temp), [estimate]))
        lo = vals[int(0.025 * (len(vals) - 1))]
        hi = vals[int(0.975 * (len(vals) - 1))]
        rows.append({
            family_key: family,
            "temperature": temp,
            f"{metric_key}_mean": estimate,
            f"{metric_key}_ci_low": lo,
            f"{metric_key}_ci_high": hi,
        })
    return rows


def build_complexity_interactions(records, metric_keys, rng):
    rows = []
    coef_names = [
        "intercept",
        "temperature",
        "temperature_sq",
        "complexity_num",
        "temp_x_complexity",
    ]
    for task_type in sorted({str(record["task_type"]) for record in records}):
        task_records = [record for record in records if str(record["task_type"]) == task_type]
        for metric_key in metric_keys:
            if len(task_records) < 8:
                continue
            fit = bootstrap_prompt_model(
                task_records,
                metric_key,
                rng,
                n_boot=200,
                design_fn=make_task_subset_design_row,
                coef_names=coef_names,
            )
            coef = fit["bootstrap_coefficients"]["temp_x_complexity"]
            rows.append({
                "task_type": task_type,
                "metric": metric_key,
                "interaction_term": "temperature_x_complexity",
                "estimate": coef["estimate"],
                "ci_low": coef["ci_low"],
                "ci_high": coef["ci_high"],
                "material_shift": (
                    coef["ci_low"] is not None
                    and coef["ci_high"] is not None
                    and not (coef["ci_low"] <= 0.0 <= coef["ci_high"])
                ),
                "n_obs": fit["n_obs"],
            })
    return rows


def summarize_variant_rankings(summary_rows, baseline_best):
    best_temp = {}
    best_u = {}
    for task_type in sorted({row["task_type"] for row in summary_rows}):
        current = [row for row in summary_rows if row["task_type"] == task_type]
        chosen = max(current, key=lambda row: (float(row["U"]), -float(row["temperature"])))
        best_temp[task_type] = float(chosen["temperature"])
        best_u[task_type] = float(chosen["U"])
    ranking = [task for task, _ in sorted(best_u.items(), key=lambda item: item[1], reverse=True)]
    baseline_ranking = baseline_best["ranking"]
    return {
        "best_temps": best_temp,
        "utility_ranking": ranking,
        "ranking_preserved": ranking == baseline_ranking,
        "best_temp_preserved": all(best_temp.get(task) == baseline_best["best_temps"].get(task) for task in baseline_best["best_temps"]),
    }


def run_simulation(prompts, temperatures, latent_lookup, observed_diversity_lookup, quality_metric_col, diversity_component_cols, samples_per_prompt, spec):
    rng = random.Random(spec["seed"])
    sample_rows = []
    prompt_rows = []
    family_groups = defaultdict(list)
    for prompt in prompts:
        prompt_id = str(prompt.get("prompt_id"))
        task_type = str(prompt.get("task_type", "unknown"))
        complexity = str(prompt.get("complexity", "low"))
        complexity_num = complexity_index(complexity)
        for temperature in temperatures:
            latent_q = latent_lookup.get((prompt_id, temperature))
            if latent_q is None:
                continue
            sigma_value = clamp(sigma_tc(temperature, complexity) * spec["noise_multiplier"])
            observed_div = observed_diversity_lookup.get((prompt_id, temperature), 0.0)
            structured_quality = structured_quality_score(task_type, observed_div)
            quality_samples = []
            diversity_samples = []
            utility_samples = []
            for sample_idx in range(samples_per_prompt):
                base_quality = observed_quality_from_latent(
                    task_type=task_type,
                    latent_q=latent_q,
                    sigma_value=sigma_value,
                    logistic_k=spec["logistic_k"],
                    threshold=spec["logistic_threshold"],
                    rng=rng,
                )
                combined_quality = combine_structured_quality(base_quality, structured_quality, spec["quality_aggregation"])
                diversity_noise = rng.gauss(0.0, 0.025 + 0.01 * spec["noise_multiplier"])
                diversity_value = clamp(0.15 + 0.55 * observed_div + diversity_noise)
                utility_value = compute_utility(combined_quality, diversity_value, spec["utility_def"])
                quality_samples.append(combined_quality)
                diversity_samples.append(diversity_value)
                utility_samples.append(utility_value)
                sample_rows.append({
                    "variant_id": spec["variant_id"],
                    "prompt_id": prompt_id,
                    "task_type": task_type,
                    "complexity": complexity,
                    "complexity_num": complexity_num,
                    "temperature": temperature,
                    "sample_idx": sample_idx,
                    "latent_quality": round(latent_q, 6),
                    "observed_diversity": round(observed_div, 6),
                    "sigma_tc": round(sigma_tc(temperature, complexity), 6),
                    "sigma_used": round(sigma_value, 6),
                    "quality": round(combined_quality, 6),
                    "diversity": round(diversity_value, 6),
                    "utility": round(utility_value, 6),
                    "quality_metric_source": quality_metric_col,
                    "diversity_metric_sources": ",".join(diversity_component_cols),
                    "quality_aggregation": spec["quality_aggregation"],
                    "utility_def": spec["utility_def"],
                    "noise_multiplier": spec["noise_multiplier"],
                    "logistic_k": spec["logistic_k"],
                    "logistic_threshold": spec["logistic_threshold"],
                })
            prompt_row = {
                "variant_id": spec["variant_id"],
                "prompt_id": prompt_id,
                "task_type": task_type,
                "complexity": complexity,
                "complexity_num": complexity_num,
                "temperature": temperature,
                "n_samples": samples_per_prompt,
                "latent_quality": round(latent_q, 6),
                "observed_diversity": round(observed_div, 6),
                "sigma_tc": round(sigma_tc(temperature, complexity), 6),
                "sigma_used": round(sigma_value, 6),
                "quality": round(safe_mean(quality_samples), 6),
                "diversity": round(safe_mean(diversity_samples), 6),
                "utility": round(safe_mean(utility_samples), 6),
                "quality_aggregation": spec["quality_aggregation"],
                "utility_def": spec["utility_def"],
                "noise_multiplier": spec["noise_multiplier"],
                "logistic_k": spec["logistic_k"],
                "logistic_threshold": spec["logistic_threshold"],
            }
            prompt_rows.append(prompt_row)
            family_groups[(task_type, temperature)].append(prompt_row)
    summary_rows = []
    for (task_type, temperature), rows in sorted(family_groups.items(), key=lambda x: (x[0][0], x[0][1])):
        summary_rows.append({
            "variant_id": spec["variant_id"],
            "task_type": task_type,
            "temperature": temperature,
            "n_prompts": len(rows),
            "Q": round(safe_mean([row["quality"] for row in rows]), 6),
            "D": round(safe_mean([row["diversity"] for row in rows]), 6),
            "U": round(safe_mean([row["utility"] for row in rows]), 6),
            "mean_sigma": round(safe_mean([row["sigma_used"] for row in rows]), 6),
            "mean_latent_quality": round(safe_mean([row["latent_quality"] for row in rows]), 6),
            "quality_aggregation": spec["quality_aggregation"],
            "utility_def": spec["utility_def"],
            "noise_multiplier": spec["noise_multiplier"],
            "logistic_k": spec["logistic_k"],
            "logistic_threshold": spec["logistic_threshold"],
        })
    return sample_rows, prompt_rows, summary_rows


def main():
    random.seed(SEED)
    paths = derive_paths()
    task_dir = paths["task_dir"]
    rng = random.Random(SEED)

    safe_print("Loading prompt and metric artifacts...")
    prompts, prompt_diag = load_prompts(paths)
    quality_rows, quality_diag = load_quality_rows(paths)
    diversity_rows, diversity_diag = load_diversity_rows(paths)
    temperatures = get_temperatures(quality_rows)
    samples_per_prompt = get_samples_per_prompt(quality_rows)
    latent_lookup = build_latent_quality_lookup(quality_rows, quality_diag["selected_metric"])
    observed_div_lookup = build_observed_diversity_lookup(diversity_rows, diversity_diag["selected_components"])

    baseline_spec = {
        "variant_id": "baseline",
        "seed": SEED,
        "logistic_k": 6.0,
        "logistic_threshold": 0.55,
        "quality_aggregation": "multiplicative",
        "noise_multiplier": 1.0,
        "utility_def": "product",
    }

    safe_print("Running baseline simulator reanalysis...")
    baseline_samples, baseline_prompt_rows, baseline_summary_rows = run_simulation(
        prompts=prompts,
        temperatures=temperatures,
        latent_lookup=latent_lookup,
        observed_diversity_lookup=observed_div_lookup,
        quality_metric_col=quality_diag["selected_metric"],
        diversity_component_cols=diversity_diag["selected_components"],
        samples_per_prompt=samples_per_prompt,
        spec=baseline_spec,
    )

    best_by_family = {}
    best_ranking_source = {}
    for task_type in sorted({row["task_type"] for row in baseline_summary_rows}):
        rows = [row for row in baseline_summary_rows if row["task_type"] == task_type]
        chosen = max(rows, key=lambda row: (float(row["U"]), -float(row["temperature"])))
        best_by_family[task_type] = float(chosen["temperature"])
        best_ranking_source[task_type] = float(chosen["U"])
    baseline_best = {
        "best_temps": best_by_family,
        "ranking": [task for task, _ in sorted(best_ranking_source.items(), key=lambda item: item[1], reverse=True)],
    }

    safe_print("Running sensitivity grid...")
    sensitivity_rows = []
    grid_specs = []
    for noise_multiplier in [0.75, 1.0, 1.25]:
        for logistic_k in [4.0, 6.0, 8.0]:
            for logistic_threshold in [0.45, 0.55, 0.65]:
                for quality_aggregation in ["multiplicative", "min", "harmonic_mean"]:
                    for utility_def in ["product", "harmonic", "quality_weighted"]:
                        variant_id = (
                            f"n{noise_multiplier:.2f}_k{logistic_k:.1f}_t{logistic_threshold:.2f}"
                            f"_{quality_aggregation}_{utility_def}"
                        )
                        grid_specs.append({
                            "variant_id": variant_id,
                            "seed": SEED + len(grid_specs) + 1,
                            "logistic_k": logistic_k,
                            "logistic_threshold": logistic_threshold,
                            "quality_aggregation": quality_aggregation,
                            "noise_multiplier": noise_multiplier,
                            "utility_def": utility_def,
                        })

    for idx, spec in enumerate(grid_specs, start=1):
        if idx % 20 == 0 or idx == 1 or idx == len(grid_specs):
            safe_print(f"Sensitivity variant {idx}/{len(grid_specs)}: {spec['variant_id']}")
        _, _, variant_summary = run_simulation(
            prompts=prompts,
            temperatures=temperatures,
            latent_lookup=latent_lookup,
            observed_diversity_lookup=observed_div_lookup,
            quality_metric_col=quality_diag["selected_metric"],
            diversity_component_cols=diversity_diag["selected_components"],
            samples_per_prompt=samples_per_prompt,
            spec=spec,
        )
        preserved = summarize_variant_rankings(variant_summary, baseline_best)
        row = dict(spec)
        row.update({
            "ranking_preserved": preserved["ranking_preserved"],
            "best_temp_preserved": preserved["best_temp_preserved"],
            "utility_ranking": ">".join(preserved["utility_ranking"]),
        })
        for task_type, temp in sorted(preserved["best_temps"].items()):
            row[f"{task_type}_best_temp"] = temp
        sensitivity_rows.append(row)

    safe_print("Fitting prompt-aware repeated-measures regressions...")
    model_summaries = {}
    for metric_key in ["quality", "diversity", "utility"]:
        model_summaries[metric_key] = bootstrap_prompt_model(baseline_prompt_rows, metric_key, rng, n_boot=300)

    safe_print("Computing uncertainty intervals for core curves...")
    curve_rows = []
    for family_key in ["task_type", "complexity"]:
        for metric_key in ["quality", "diversity", "utility"]:
            curve_rows.extend(bootstrap_curve_intervals(baseline_prompt_rows, family_key, metric_key, rng, n_boot=300))

    safe_print("Quantifying prompt-complexity interactions...")
    complexity_rows = build_complexity_interactions(baseline_prompt_rows, ["quality", "diversity", "utility"], rng)

    write_csv_rows(task_dir / "recomputed_sample_results.csv", baseline_samples)
    write_csv_rows(task_dir / "recomputed_prompt_temperature_results.csv", baseline_prompt_rows)
    write_csv_rows(task_dir / "recomputed_family_summary.csv", baseline_summary_rows)
    write_csv_rows(task_dir / "sensitivity_results.csv", sensitivity_rows)
    write_csv_rows(task_dir / "core_curve_intervals.csv", curve_rows)
    write_csv_rows(task_dir / "complexity_interaction_table.csv", complexity_rows)
    write_json(task_dir / "mixed_effects_summaries.json", model_summaries)

    robust_fraction = safe_mean([1.0 if row["ranking_preserved"] else 0.0 for row in sensitivity_rows], default=0.0)
    best_temp_fraction = safe_mean([1.0 if row["best_temp_preserved"] else 0.0 for row in sensitivity_rows], default=0.0)
    material_complexity = [row for row in complexity_rows if row["material_shift"]]
    results = {
        "status": "ok",
        "seed": SEED,
        "environment": detect_environment(),
        "project_root": str(paths["exp_root"]),
        "task_dir": str(task_dir),
        "inputs": {
            "prompts": prompt_diag,
            "quality_metrics": quality_diag,
            "diversity_metrics": diversity_diag,
            "temperatures": temperatures,
            "samples_per_prompt": samples_per_prompt,
        },
        "baseline_parameters": {
            "sigma_definition": "sigma(T,c)=clamp((0.04 + 0.08*T + 0.06*T^2) * (1 + 0.18*c_index), 0.01, 0.95)",
            "logistic_k": baseline_spec["logistic_k"],
            "logistic_threshold": baseline_spec["logistic_threshold"],
            "quality_aggregation": baseline_spec["quality_aggregation"],
            "noise_multiplier": baseline_spec["noise_multiplier"],
            "utility_def": baseline_spec["utility_def"],
        },
        "outputs": {
            "recomputed_sample_results_csv": "recomputed_sample_results.csv",
            "recomputed_prompt_temperature_results_csv": "recomputed_prompt_temperature_results.csv",
            "recomputed_family_summary_csv": "recomputed_family_summary.csv",
            "sensitivity_results_csv": "sensitivity_results.csv",
            "core_curve_intervals_csv": "core_curve_intervals.csv",
            "complexity_interaction_table_csv": "complexity_interaction_table.csv",
            "mixed_effects_summaries_json": "mixed_effects_summaries.json",
        },
        "summary": {
            "baseline_best_temperature_by_family": baseline_best["best_temps"],
            "baseline_utility_ranking": baseline_best["ranking"],
            "sensitivity_variants": len(sensitivity_rows),
            "ranking_preserved_rate": robust_fraction,
            "best_temp_preserved_rate": best_temp_fraction,
            "material_complexity_interactions": len(material_complexity),
        },
    }
    write_json(task_dir / "results.json", results)
    safe_print("Wrote results.json and analysis tables.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {exc}")
        sys.exit(1)