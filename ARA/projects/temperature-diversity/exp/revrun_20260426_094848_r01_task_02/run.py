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
import json
import math
import os
import statistics
import sys
import traceback
from collections import defaultdict
from pathlib import Path
from typing import Any


_PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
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


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def read_csv_rows(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv_rows(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def as_float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        val = float(text)
    except Exception:
        return None
    if math.isnan(val):
        return None
    return val


def as_int(value: Any) -> int | None:
    val = as_float(value)
    if val is None:
        return None
    return int(val)


def mean(values: list[float]) -> float:
    return float(statistics.fmean(values)) if values else math.nan


def stderr(values: list[float]) -> float:
    if len(values) <= 1:
        return 0.0
    return float(statistics.stdev(values) / math.sqrt(len(values)))


def bootstrap_ci(values: list[float], seed: int = 0, n_boot: int = 2000, alpha: float = 0.05) -> tuple[float, float]:
    if not values:
        return (math.nan, math.nan)
    if len(values) == 1:
        v = float(values[0])
        return (v, v)
    import random

    rng = random.Random(seed)
    samples: list[float] = []
    n = len(values)
    for _ in range(n_boot):
        draw = [values[rng.randrange(n)] for _ in range(n)]
        samples.append(sum(draw) / n)
    samples.sort()
    lo = samples[max(0, int((alpha / 2) * (len(samples) - 1)))]
    hi = samples[min(len(samples) - 1, int((1 - alpha / 2) * (len(samples) - 1)))]
    return float(lo), float(hi)


def group_rows(rows: list[dict[str, Any]], keys: list[str]) -> dict[tuple[Any, ...], list[dict[str, Any]]]:
    grouped: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[tuple(row.get(k) for k in keys)].append(row)
    return grouped


def pick_metric_column(rows: list[dict[str, Any]], preferred: list[str], prefixes: list[str]) -> str | None:
    if not rows:
        return None
    columns = list(rows[0].keys())
    for name in preferred:
        if name in columns:
            return name
    for prefix in prefixes:
        matches = sorted(c for c in columns if c.startswith(prefix))
        if matches:
            return matches[0]
    for col in columns:
        if col in {"prompt_id", "task_type", "complexity", "temperature", "sample_idx", "model"}:
            continue
        numeric_seen = 0
        numeric = True
        for row in rows:
            val = row.get(col)
            if val in ("", None):
                continue
            if as_float(val) is None:
                numeric = False
                break
            numeric_seen += 1
        if numeric and numeric_seen:
            return col
    return None


def discover_local_model_candidates() -> list[dict[str, Any]]:
    cache_roots = [
        Path.home() / ".cache" / "huggingface" / "hub",
        Path.home() / ".cache" / "huggingface" / "transformers",
        Path("/tmp"),
    ]
    candidates: list[dict[str, Any]] = []
    for root in cache_roots:
        if not root.exists():
            continue
        for config_path in root.rglob("config.json"):
            model_dir = config_path.parent
            tokenizer_ok = any((model_dir / name).exists() for name in ["tokenizer.json", "tokenizer.model", "vocab.json"])
            weights_ok = any((model_dir / name).exists() for name in ["model.safetensors", "pytorch_model.bin", "model.bin"])
            if tokenizer_ok and weights_ok:
                candidates.append(
                    {
                        "model_dir": str(model_dir),
                        "config_path": str(config_path),
                        "has_tokenizer": tokenizer_ok,
                        "has_weights": weights_ok,
                    }
                )
    uniq: list[dict[str, Any]] = []
    seen: set[str] = set()
    for cand in candidates:
        if cand["model_dir"] not in seen:
            seen.add(cand["model_dir"])
            uniq.append(cand)
    return uniq


def maybe_load_transformers() -> tuple[Any, Any, Any, str | None]:
    try:
        import importlib.metadata as md
        import inspect
        import torch  # type: ignore
        from transformers import AutoModelForCausalLM, AutoTokenizer  # type: ignore
        _ = inspect.signature(AutoModelForCausalLM.from_pretrained)
        _ = md.version("transformers")
        return AutoModelForCausalLM, AutoTokenizer, torch, None
    except Exception as exc:
        return None, None, None, f"{type(exc).__name__}: {exc}"


def select_representative_prompts(prompts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_cond: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in prompts:
        by_cond[(str(row["task_type"]), str(row["complexity"]))].append(row)
    selected: list[dict[str, Any]] = []
    for task_type in ["math", "json", "creative"]:
        for complexity in ["low", "medium", "high", "very_high"]:
            rows = by_cond.get((task_type, complexity), [])
            if rows:
                selected.append(sorted(rows, key=lambda r: int(r["prompt_id"]))[0])
    return selected


def compute_prompt_level_metrics(
    prompts: list[dict[str, Any]],
    quality_rows: list[dict[str, Any]],
    diversity_rows: list[dict[str, Any]],
) -> dict[tuple[int, float], dict[str, float]]:
    q_by = {(int(r["prompt_id"]), float(r["temperature"])): r for r in quality_rows}
    d_by = {(int(r["prompt_id"]), float(r["temperature"])): r for r in diversity_rows}
    out: dict[tuple[int, float], dict[str, float]] = {}
    temps = sorted({float(r["temperature"]) for r in quality_rows})
    for prompt in prompts:
        pid = int(prompt["prompt_id"])
        for temp in temps:
            q_row = q_by.get((pid, temp))
            d_row = d_by.get((pid, temp))
            if not q_row or not d_row:
                continue
            q = as_float(q_row.get("quality_score"))
            div = as_float(d_row.get("semantic_diversity"))
            if q is None or div is None:
                continue
            out[(pid, temp)] = {
                "quality": float(q),
                "diversity": float(div),
                "utility": float(q * div),
            }
    return out


def summarize_condition_subset(
    prompts: list[dict[str, Any]],
    prompt_metrics: dict[tuple[int, float], dict[str, float]],
) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str, float], list[dict[str, float]]] = defaultdict(list)
    by_pid = {int(p["prompt_id"]): p for p in prompts}
    for (pid, temp), metrics in prompt_metrics.items():
        p = by_pid[pid]
        grouped[(str(p["task_type"]), str(p["complexity"]), float(temp))].append(metrics)
    rows: list[dict[str, Any]] = []
    for (task_type, complexity, temp), vals in sorted(grouped.items()):
        qualities = [v["quality"] for v in vals]
        diversities = [v["diversity"] for v in vals]
        utilities = [v["utility"] for v in vals]
        rows.append(
            {
                "task_type": task_type,
                "complexity": complexity,
                "temperature": temp,
                "n_prompts": len(vals),
                "quality_mean": mean(qualities),
                "quality_se": stderr(qualities),
                "quality_ci_low": bootstrap_ci(qualities, seed=1)[0],
                "quality_ci_high": bootstrap_ci(qualities, seed=1)[1],
                "diversity_mean": mean(diversities),
                "diversity_se": stderr(diversities),
                "diversity_ci_low": bootstrap_ci(diversities, seed=2)[0],
                "diversity_ci_high": bootstrap_ci(diversities, seed=2)[1],
                "utility_mean": mean(utilities),
                "utility_se": stderr(utilities),
                "utility_ci_low": bootstrap_ci(utilities, seed=3)[0],
                "utility_ci_high": bootstrap_ci(utilities, seed=3)[1],
            }
        )
    return rows


def condition_key(row: dict[str, Any]) -> tuple[str, str]:
    return str(row["task_type"]), str(row["complexity"])


def choose_control_temperature(temps: list[float], utilities: dict[float, list[float]], lambda_se: float = 1.0) -> tuple[float, dict[float, dict[str, float]]]:
    stats: dict[float, dict[str, float]] = {}
    for temp in temps:
        vals = utilities.get(temp, [])
        stats[temp] = {
            "mean_utility": mean(vals),
            "se_utility": stderr(vals),
            "lcb_utility": mean(vals) - lambda_se * stderr(vals),
            "n_prompts": float(len(vals)),
        }
    best_temp = sorted(
        temps,
        key=lambda t: (
            -(stats[t]["lcb_utility"]),
            -(stats[t]["mean_utility"]),
            t,
        ),
    )[0]
    return best_temp, stats


def try_local_model_sanity_check(
    prompts: list[dict[str, Any]],
    subset_prompt_ids: list[int],
    paper_temps: dict[tuple[str, str], float],
    control_temps: dict[tuple[str, str], float],
    output_dir: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    model_rows: list[dict[str, Any]] = []
    summary: dict[str, Any] = {
        "available": False,
        "status": "unavailable",
        "reason": "",
        "model_id": None,
        "n_rows": 0,
    }
    AutoModelForCausalLM, AutoTokenizer, torch, import_error = maybe_load_transformers()
    candidates = discover_local_model_candidates()
    if AutoModelForCausalLM is None or AutoTokenizer is None or torch is None:
        summary["reason"] = import_error or "transformers stack unavailable"
        return model_rows, summary
    if not candidates:
        summary["reason"] = "no cached local model with weights and tokenizer found"
        return model_rows, summary

    model_dir = candidates[0]["model_dir"]
    summary["model_id"] = model_dir
    summary["available"] = True
    try:
        tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
        model = AutoModelForCausalLM.from_pretrained(model_dir, local_files_only=True)
        model.eval()
        if torch.cuda.is_available():
            model = model.to("cuda")
        selected_prompts = [p for p in prompts if int(p["prompt_id"]) in subset_prompt_ids]
        for prompt in selected_prompts:
            key = (str(prompt["task_type"]), str(prompt["complexity"]))
            temps = sorted({paper_temps[key], control_temps[key]})
            for temp in temps:
                inputs = tokenizer(prompt["text"], return_tensors="pt")
                if torch.cuda.is_available():
                    inputs = {k: v.to("cuda") for k, v in inputs.items()}
                with torch.no_grad():
                    out = model.generate(
                        **inputs,
                        do_sample=False,
                        temperature=float(temp) if temp > 0 else 1.0,
                        max_new_tokens=24,
                        pad_token_id=getattr(tokenizer, "eos_token_id", None),
                    )
                decoded = tokenizer.decode(out[0], skip_special_tokens=True)
                model_rows.append(
                    {
                        "prompt_id": int(prompt["prompt_id"]),
                        "task_type": prompt["task_type"],
                        "complexity": prompt["complexity"],
                        "temperature": float(temp),
                        "model_id": model_dir,
                        "generated_text": decoded,
                    }
                )
        summary["status"] = "ok"
        summary["n_rows"] = len(model_rows)
    except Exception as exc:
        summary["status"] = "failed"
        summary["reason"] = f"{type(exc).__name__}: {exc}"
    return model_rows, summary


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    project_root = task_dir.parent
    out_dir = task_dir

    safe_print("Loading benchmark artifacts...")
    prompts_path = project_root / "outputs" / "prompts.json"
    generated_path = project_root / "outputs" / "generated_outputs.json"
    quality_path = project_root / "results" / "quality_metrics.csv"
    diversity_path = project_root / "results" / "diversity_metrics.csv"
    optimal_path = project_root / "results" / "optimal_temperatures.json"

    prompts = read_json(prompts_path)
    generated = read_json(generated_path)
    quality_rows = read_csv_rows(quality_path)
    diversity_rows = read_csv_rows(diversity_path)
    paper_opt = read_json(optimal_path)

    subset_prompts = select_representative_prompts(prompts)
    subset_prompt_ids = [int(p["prompt_id"]) for p in subset_prompts]
    safe_print(f"Selected {len(subset_prompts)} representative prompts across task families/complexities.")

    temps = sorted({float(r["temperature"]) for r in quality_rows})
    prompt_metrics = compute_prompt_level_metrics(subset_prompts, quality_rows, diversity_rows)
    condition_rows = summarize_condition_subset(subset_prompts, prompt_metrics)

    subset_by_condition: dict[tuple[str, str], dict[str, Any]] = {}
    for row in condition_rows:
        subset_by_condition[(row["task_type"], row["complexity"])] = row

    paper_table: list[dict[str, Any]] = []
    control_table: list[dict[str, Any]] = []
    delta_rows: list[dict[str, Any]] = []
    control_by_condition: dict[tuple[str, str], float] = {}
    paper_by_condition: dict[tuple[str, str], float] = {}

    for cond_key, subset_row in sorted(subset_by_condition.items()):
        task_type, complexity = cond_key
        paper_row_key = f"{task_type}_{complexity}"
        paper_entry = paper_opt.get(paper_row_key)
        if isinstance(paper_entry, dict):
            paper_temp = as_float(paper_entry.get("optimal_temperature"))
        else:
            paper_temp = as_float(paper_entry)
        if paper_temp is None:
            continue
        paper_by_condition[cond_key] = float(paper_temp)
        cond_metrics = {temp: [] for temp in temps}
        for prompt in subset_prompts:
            if str(prompt["task_type"]) != task_type or str(prompt["complexity"]) != complexity:
                continue
            for temp in temps:
                metric = prompt_metrics.get((int(prompt["prompt_id"]), float(temp)))
                if metric:
                    cond_metrics[temp].append(metric["utility"])
        control_temp, control_stats = choose_control_temperature(temps, cond_metrics, lambda_se=1.0)
        control_by_condition[cond_key] = float(control_temp)

        for temp in temps:
            vals = cond_metrics[temp]
            if not vals:
                continue
            row = {
                "task_type": task_type,
                "complexity": complexity,
                "temperature": float(temp),
                "policy": "paper" if float(temp) == float(paper_temp) else ("control" if float(temp) == float(control_temp) else "other"),
                "n_prompts": len(vals),
                "utility_mean": mean(vals),
                "utility_se": stderr(vals),
                "utility_ci_low": bootstrap_ci(vals, seed=11)[0],
                "utility_ci_high": bootstrap_ci(vals, seed=11)[1],
                "mean_utility_lcb": control_stats[temp]["lcb_utility"],
            }
            if float(temp) == float(paper_temp):
                paper_table.append(row)
            if float(temp) == float(control_temp):
                control_table.append(row)

        delta_rows.append(
            {
                "task_type": task_type,
                "complexity": complexity,
                "paper_temperature": float(paper_temp),
                "control_temperature": float(control_temp),
                "temperature_delta": float(control_temp - paper_temp),
                "paper_subset_utility_mean": subset_row["utility_mean"],
                "control_subset_utility_mean": control_stats[control_temp]["mean_utility"],
                "paper_subset_utility_se": subset_row["utility_se"],
                "control_subset_utility_se": control_stats[control_temp]["se_utility"],
                "recommendation_changed": bool(float(paper_temp) != float(control_temp)),
            }
        )

    # Save matched tables.
    baseline_rows: list[dict[str, Any]] = []
    for row in condition_rows:
        cond_key = (row["task_type"], row["complexity"])
        control_temp = control_by_condition.get(cond_key)
        paper_temp = paper_by_condition.get(cond_key)
        baseline_rows.append(
            {
                **row,
                "paper_temperature": paper_temp,
                "control_temperature": control_temp,
                "is_paper_temperature": bool(paper_temp is not None and float(row["temperature"]) == float(paper_temp)),
                "is_control_temperature": bool(control_temp is not None and float(row["temperature"]) == float(control_temp)),
            }
        )
    write_csv_rows(out_dir / "baseline_comparison_table.csv", sorted(
        baseline_rows,
        key=lambda r: (r["task_type"], r["complexity"], r["temperature"]),
    ))
    write_csv_rows(out_dir / "paper_recommendation_table.csv", paper_table)
    write_csv_rows(out_dir / "control_recommendation_table.csv", control_table)
    write_csv_rows(out_dir / "temperature_delta_table.csv", delta_rows)

    total_changed = sum(1 for row in delta_rows if row["recommendation_changed"])
    mean_abs_delta = mean([abs(float(row["temperature_delta"])) for row in delta_rows]) if delta_rows else 0.0
    lcb_improved = sum(
        1
        for row in delta_rows
        if row["control_subset_utility_mean"] >= row["paper_subset_utility_mean"]
    )

    local_model_rows, local_model_summary = try_local_model_sanity_check(
        prompts=prompts,
        subset_prompt_ids=subset_prompt_ids,
        paper_temps=paper_by_condition,
        control_temps=control_by_condition,
        output_dir=out_dir,
    )
    write_csv_rows(out_dir / "local_model_sanity_check.csv", local_model_rows)

    local_model_audit: list[dict[str, Any]] = []
    if local_model_summary.get("available") and local_model_rows:
        by_prompt_temp = defaultdict(list)
        for row in local_model_rows:
            by_prompt_temp[(row["prompt_id"], row["temperature"])].append(row["generated_text"])
        local_model_audit.append(
            {
                "status": "available",
                "model_id": local_model_summary.get("model_id"),
                "n_rows": local_model_summary.get("n_rows", 0),
                "note": "Generated local sanity outputs for paper and control temperatures on the representative subset.",
            }
        )
    else:
        local_model_audit.append(
            {
                "status": local_model_summary.get("status", "unavailable"),
                "model_id": local_model_summary.get("model_id"),
                "reason": local_model_summary.get("reason"),
                "note": "No cached, importable local open-weight model was available; sanity check skipped.",
            }
        )

    seed: dict[str, Any] | None = None
    negative_conditions = [row for row in delta_rows if row["control_subset_utility_mean"] + 1e-12 < row["paper_subset_utility_mean"] and row["recommendation_changed"]]
    if negative_conditions:
        worst = min(negative_conditions, key=lambda r: float(r["control_subset_utility_mean"] - r["paper_subset_utility_mean"]))
        seed = {
            "title": "Uncertainty-aware control does not uniformly dominate the paper temperature on the representative subset",
            "summary": "On at least one matched condition, the lower-confidence-bound control selected a different temperature but achieved lower subset utility than the paper recommendation.",
            "seed_type": "counterexample",
            "trigger": "Control policy changed the recommended temperature yet lost utility on the same prompt subset.",
            "follow_up_questions": [
                "Does the reversal persist with a larger prompt subset or a different uncertainty penalty?",
                "Is the effect concentrated in one task family or complexity band?",
                "Would a posterior/variance-aware control outperform the simple LCB rule?"
            ],
            "tags": ["baseline", "control", "uncertainty", "temperature", "subset-reversal"],
            "confidence": 0.67,
            "evidence_paths": [
                "baseline_comparison_table.csv",
                "temperature_delta_table.csv",
            ],
            "condition": {
                "task_type": worst["task_type"],
                "complexity": worst["complexity"],
                "paper_temperature": worst["paper_temperature"],
                "control_temperature": worst["control_temperature"],
            },
        }
        write_json(out_dir / "research_seed.json", seed)

    if local_model_summary.get("available") and local_model_rows:
        local_model_audit_status = "ran"
    else:
        local_model_audit_status = "skipped"

    results = {
        "project_root": str(project_root),
        "task_dir": str(task_dir),
        "subset_prompt_ids": subset_prompt_ids,
        "n_subset_prompts": len(subset_prompts),
        "available_temperatures": temps,
        "paper_recommendations": {f"{k[0]}::{k[1]}": v for k, v in paper_by_condition.items()},
        "control_recommendations": {f"{k[0]}::{k[1]}": v for k, v in control_by_condition.items()},
        "n_conditions": len(delta_rows),
        "n_changed_conditions": total_changed,
        "mean_abs_temperature_delta": mean_abs_delta,
        "control_beats_or_matches_paper_conditions": lcb_improved,
        "local_model_audit_status": local_model_audit_status,
        "local_model_summary": local_model_summary,
        "artifacts": {
            "baseline_comparison_table": "baseline_comparison_table.csv",
            "paper_recommendation_table": "paper_recommendation_table.csv",
            "control_recommendation_table": "control_recommendation_table.csv",
            "temperature_delta_table": "temperature_delta_table.csv",
            "local_model_sanity_check": "local_model_sanity_check.csv",
        },
    }
    if seed is not None:
        results["research_seed"] = seed
    write_json(out_dir / "results.json", results)

    safe_print("Wrote baseline comparison tables and results.json")
    safe_print(f"Changed recommendations: {total_changed}/{len(delta_rows)}")
    safe_print(f"Local model audit: {local_model_audit_status}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BrokenPipeError:
        raise SystemExit(0)
    except Exception:
        traceback.print_exc()
        raise SystemExit(1)