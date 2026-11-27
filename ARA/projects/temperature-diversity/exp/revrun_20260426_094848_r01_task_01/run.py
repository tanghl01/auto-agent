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
import hashlib
import json
import math
import os
import random
import statistics
import sys
import traceback
from collections import defaultdict
from dataclasses import dataclass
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


def to_float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except Exception:
        return None


def to_int(value: Any) -> int | None:
    val = to_float(value)
    if val is None or math.isnan(val):
        return None
    return int(val)


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def dump_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def read_csv_rows(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv_rows(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row:
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def sha256_file(path: Path, chunk_size: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def prefix_matches(columns: list[str], prefixes: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for prefix in prefixes:
        matched = sorted(c for c in columns if str(c).startswith(prefix))
        if matched:
            out[prefix] = matched
    return out


def is_numeric_column(rows: list[dict[str, Any]], column: str) -> bool:
    seen = 0
    for row in rows:
        val = row.get(column)
        if val in ("", None):
            continue
        try:
            float(val)
            seen += 1
        except Exception:
            return False
    return seen > 0


def select_numeric_metric(rows: list[dict[str, Any]], protected: set[str], preferred: list[str]) -> str | None:
    if not rows:
        return None
    columns = list(rows[0].keys())
    for name in preferred:
        if name in columns and is_numeric_column(rows, name):
            return name
    for col in columns:
        if col in protected:
            continue
        if is_numeric_column(rows, col):
            return col
    return None


def bootstrap_ci(values: list[float], rng: random.Random, n_boot: int = 2000, alpha: float = 0.05) -> tuple[float, float]:
    if not values:
        return (math.nan, math.nan)
    if len(values) == 1:
        v = float(values[0])
        return (v, v)
    n = len(values)
    samples: list[float] = []
    for _ in range(n_boot):
        draw = [values[rng.randrange(n)] for _ in range(n)]
        samples.append(sum(draw) / n)
    samples.sort()
    lo_idx = max(0, int((alpha / 2) * (len(samples) - 1)))
    hi_idx = min(len(samples) - 1, int((1 - alpha / 2) * (len(samples) - 1)))
    return float(samples[lo_idx]), float(samples[hi_idx])


def summarise_series(values: list[float], rng: random.Random) -> dict[str, float]:
    if not values:
        return {"mean": math.nan, "se": math.nan, "ci_low": math.nan, "ci_high": math.nan, "n": 0}
    mean = float(statistics.fmean(values))
    se = float(statistics.stdev(values) / math.sqrt(len(values))) if len(values) > 1 else 0.0
    lo, hi = bootstrap_ci(values, rng)
    return {"mean": mean, "se": se, "ci_low": lo, "ci_high": hi, "n": len(values)}


@dataclass
class Paths:
    task_dir: Path
    exp_root: Path


def resolve_paths() -> Paths:
    task_dir = Path(__file__).resolve().parent
    return Paths(task_dir=task_dir, exp_root=task_dir.parent)


def discover_artifacts(exp_root: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for path in sorted(exp_root.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        row = {
            "path": str(path),
            "relative_path": str(path.relative_to(exp_root)),
            "name": path.name,
            "suffix": path.suffix.lower(),
            "size_bytes": int(path.stat().st_size),
            "modified_time": float(path.stat().st_mtime),
            "sha256": sha256_file(path),
        }
        if row["relative_path"].startswith("outputs/"):
            row["artifact_source"] = "simulation_output"
        elif row["relative_path"].startswith("results/"):
            row["artifact_source"] = "analysis_output"
        elif row["relative_path"].startswith("empirical_sanity/"):
            row["artifact_source"] = "empirical_control"
        else:
            row["artifact_source"] = "prior_run"
        if row["suffix"] == ".csv":
            row["artifact_kind"] = "csv"
        elif row["suffix"] == ".json":
            row["artifact_kind"] = "json"
        elif row["suffix"] in {".png", ".pdf"}:
            row["artifact_kind"] = "figure"
        elif row["suffix"] == ".md":
            row["artifact_kind"] = "markdown"
        else:
            row["artifact_kind"] = "other"
        rows.append(row)
    return rows


def load_prompts(exp_root: Path) -> list[dict[str, Any]]:
    return load_json(exp_root / "outputs" / "prompts.json")


def load_quality(exp_root: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    path = exp_root / "results" / "quality_metrics.csv"
    rows = read_csv_rows(path)
    cols = list(rows[0].keys()) if rows else []
    metric = select_numeric_metric(rows, {"prompt_id", "task_type", "complexity", "temperature", "sample_idx"}, ["quality_score"])
    if metric is None:
        raise ValueError(f"No numeric quality metric found in {path}")
    for row in rows:
        row["quality"] = to_float(row.get(metric))
        row["prompt_id"] = to_int(row.get("prompt_id"))
        row["temperature"] = to_float(row.get("temperature"))
        row["sample_idx"] = to_int(row.get("sample_idx"))
    meta = {"source": str(path), "columns": cols, "selected_metric": metric, "prefix_metrics": prefix_matches(cols, ["risk_at_cov_", "coverage_", "threshold_", "delta_", "quality_", "diversity_", "utility_"])}
    return rows, meta


def load_diversity(exp_root: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    path = exp_root / "results" / "diversity_metrics.csv"
    rows = read_csv_rows(path)
    cols = list(rows[0].keys()) if rows else []
    metric = None
    for pref in ["semantic_diversity", "distinct_n", "self_bleu"]:
        if pref in cols and is_numeric_column(rows, pref):
            metric = pref
            break
    if metric is None:
        candidates = [c for c in cols if c not in {"prompt_id", "task_type", "complexity", "temperature"} and is_numeric_column(rows, c)]
        metric = candidates[0] if candidates else None
    if metric is None:
        raise ValueError(f"No numeric diversity metric found in {path}")
    for row in rows:
        row["diversity"] = to_float(row.get(metric))
        row["prompt_id"] = to_int(row.get("prompt_id"))
        row["temperature"] = to_float(row.get("temperature"))
    meta = {"source": str(path), "columns": cols, "selected_metric": metric, "prefix_metrics": prefix_matches(cols, ["risk_at_cov_", "coverage_", "threshold_", "delta_", "quality_", "diversity_", "utility_"])}
    return rows, meta


def build_prompt_level(prompts: list[dict[str, Any]], quality: list[dict[str, Any]], diversity: list[dict[str, Any]]) -> list[dict[str, Any]]:
    q_map: dict[tuple[Any, Any, Any, Any], list[float]] = defaultdict(list)
    for row in quality:
        key = (row.get("prompt_id"), row.get("task_type"), row.get("complexity"), row.get("temperature"))
        q = to_float(row.get("quality"))
        if q is not None:
            q_map[key].append(q)
    d_map: dict[tuple[Any, Any, Any, Any], list[float]] = defaultdict(list)
    for row in diversity:
        key = (row.get("prompt_id"), row.get("task_type"), row.get("complexity"), row.get("temperature"))
        d = to_float(row.get("diversity"))
        if d is not None:
            d_map[key].append(d)
    merged: list[dict[str, Any]] = []
    keys = sorted(set(q_map) & set(d_map), key=lambda x: (str(x[1]), str(x[2]), float(x[3]), int(x[0])))
    for key in keys:
        qvals = q_map[key]
        dvals = d_map[key]
        q_mean = float(statistics.fmean(qvals))
        d_mean = float(statistics.fmean(dvals))
        merged.append({
            "prompt_id": key[0],
            "task_type": key[1],
            "complexity": key[2],
            "temperature": float(key[3]),
            "quality_mean": q_mean,
            "diversity_mean": d_mean,
            "quality_se": float(statistics.stdev(qvals) / math.sqrt(len(qvals))) if len(qvals) > 1 else 0.0,
            "n_samples": len(qvals),
            "utility": q_mean * d_mean,
        })
    return merged


def condition_summary(prompt_level: list[dict[str, Any]], rng: random.Random) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str, float], list[dict[str, Any]]] = defaultdict(list)
    for row in prompt_level:
        grouped[(str(row["task_type"]), str(row["complexity"]), float(row["temperature"]))].append(row)
    out: list[dict[str, Any]] = []
    for (task_type, complexity, temperature), rows in sorted(grouped.items()):
        q = [float(r["quality_mean"]) for r in rows]
        d = [float(r["diversity_mean"]) for r in rows]
        u = [float(r["utility"]) for r in rows]
        q_stats = summarise_series(q, rng)
        d_stats = summarise_series(d, rng)
        u_stats = summarise_series(u, rng)
        out.append({
            "task_type": task_type,
            "complexity": complexity,
            "temperature": temperature,
            "n_prompts": len(rows),
            "quality_mean": q_stats["mean"],
            "quality_se": q_stats["se"],
            "quality_ci_low": q_stats["ci_low"],
            "quality_ci_high": q_stats["ci_high"],
            "diversity_mean": d_stats["mean"],
            "diversity_se": d_stats["se"],
            "diversity_ci_low": d_stats["ci_low"],
            "diversity_ci_high": d_stats["ci_high"],
            "utility_mean": u_stats["mean"],
            "utility_se": u_stats["se"],
            "utility_ci_low": u_stats["ci_low"],
            "utility_ci_high": u_stats["ci_high"],
        })
    return out


def best_temperature_stability(prompt_level: list[dict[str, Any]], temps: list[float], rng: random.Random, n_repeats: int = 1000) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in prompt_level:
        grouped[(str(row["task_type"]), str(row["complexity"]))].append(row)
    out: list[dict[str, Any]] = []
    for (task_type, complexity), rows in sorted(grouped.items()):
        prompt_ids = sorted({int(r["prompt_id"]) for r in rows if r.get("prompt_id") is not None})
        if not prompt_ids:
            continue
        util_by_temp: dict[float, float] = {}
        for temp in temps:
            vals = [float(r["utility"]) for r in rows if float(r["temperature"]) == float(temp)]
            if vals:
                util_by_temp[float(temp)] = float(statistics.fmean(vals))
        if not util_by_temp:
            continue
        baseline_best = max(util_by_temp.items(), key=lambda kv: (kv[1], -kv[0]))[0]
        repeat_best: list[float] = []
        for _ in range(n_repeats):
            sampled_ids = [rng.choice(prompt_ids) for _ in range(len(prompt_ids))]
            sampled_set = set(sampled_ids)
            sub = [r for r in rows if int(r["prompt_id"]) in sampled_set]
            by_temp: dict[float, list[float]] = defaultdict(list)
            for r in sub:
                by_temp[float(r["temperature"])].append(float(r["utility"]))
            if not by_temp:
                continue
            mean_by_temp = {t: float(statistics.fmean(vs)) for t, vs in by_temp.items() if vs}
            best = max(mean_by_temp.items(), key=lambda kv: (kv[1], -kv[0]))[0]
            repeat_best.append(float(best))
        freq = repeat_best.count(float(baseline_best)) / len(repeat_best) if repeat_best else 0.0
        uniq = len(set(repeat_best))
        sorted_util = sorted(util_by_temp.items(), key=lambda kv: (kv[1], kv[0]), reverse=True)
        runner_temp, runner_util = (float("nan"), float("nan"))
        if len(sorted_util) > 1:
            runner_temp, runner_util = float(sorted_util[1][0]), float(sorted_util[1][1])
        out.append({
            "task_type": task_type,
            "complexity": complexity,
            "baseline_best_temperature": baseline_best,
            "baseline_best_utility": util_by_temp[baseline_best],
            "runner_up_temperature": runner_temp,
            "runner_up_utility": runner_util,
            "best_temp_bootstrap_frequency": freq,
            "n_repeats": n_repeats,
            "rank_reversal_rate": float(sum(1 for t in repeat_best if t != baseline_best) / len(repeat_best)) if repeat_best else 0.0,
            "unique_best_temps": uniq,
            "stability_note": "stable" if freq >= 0.8 else ("mixed" if freq >= 0.5 else "unstable"),
        })
    return out


def sensitivity_reversals(summary: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in summary:
        grouped[(str(row["task_type"]), str(row["complexity"]))].append(row)
    out: list[dict[str, Any]] = []
    for (task_type, complexity), rows in sorted(grouped.items()):
        rows = sorted(rows, key=lambda r: float(r["temperature"]))
        temps = [float(r["temperature"]) for r in rows]
        utils = [float(r["utility_mean"]) for r in rows]
        best_idx = max(range(len(utils)), key=lambda i: utils[i])
        order = sorted(range(len(utils)), key=lambda i: utils[i], reverse=True)
        gap = float(utils[order[0]] - utils[order[1]]) if len(order) > 1 else float("nan")
        monotonic = all(utils[i] <= utils[i + 1] for i in range(len(utils) - 1)) or all(utils[i] >= utils[i + 1] for i in range(len(utils) - 1))
        out.append({
            "task_type": task_type,
            "complexity": complexity,
            "baseline_best_temperature": temps[best_idx],
            "best_to_runner_up_gap": gap,
            "utility_temperature_order": ">".join(str(temps[i]) for i in order),
            "monotonic_across_temps": monotonic,
            "rank_reversal_risk": "high" if gap < 0.01 else ("moderate" if gap < 0.03 else "low"),
        })
    return out


def build_manifest(exp_root: Path) -> list[dict[str, Any]]:
    return sorted(discover_artifacts(exp_root), key=lambda r: (r["artifact_source"], r["relative_path"]))


def research_seed_from_stability(stability: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unstable = [r for r in stability if r["stability_note"] != "stable"]
    if not unstable:
        return []
    top = sorted(unstable, key=lambda r: (r["best_temp_bootstrap_frequency"], -r["rank_reversal_rate"]))[0]
    return [{
        "title": "Best temperature is not fully stable under resampling",
        "summary": f"{top['task_type']} / {top['complexity']} shows bootstrap best-temperature frequency {top['best_temp_bootstrap_frequency']:.3f} and rank reversal rate {top['rank_reversal_rate']:.3f}.",
        "seed_type": "stability_break",
        "trigger": "Repeated resampling did not preserve the nominal best temperature.",
        "follow_up_questions": [
            "Would more prompts remove the instability?",
            "Which prompts drive the reversal?",
            "Does a hierarchical model shrink the optimum toward a shared temperature?"
        ],
        "tags": ["temperature", "bootstrap", "stability", "ranking"],
        "confidence": 0.74,
        "evidence_paths": ["condition_best_temperature_stability.csv", "sensitivity_rank_reversals.csv"],
    }]


def write_rows(path: Path, rows: list[dict[str, Any]]) -> None:
    write_csv_rows(path, rows)


def main() -> int:
    paths = resolve_paths()
    rng = random.Random(20260426)
    random.seed(20260426)
    safe_print(f"Task dir: {paths.task_dir}")
    safe_print(f"Experiment root: {paths.exp_root}")

    manifest = build_manifest(paths.exp_root)
    write_rows(paths.task_dir / "artifact_manifest.csv", manifest)
    dump_json(paths.task_dir / "artifact_manifest.json", manifest)
    safe_print(f"Wrote manifest with {len(manifest)} artifacts")

    prompts = load_prompts(paths.exp_root)
    quality, quality_meta = load_quality(paths.exp_root)
    diversity, diversity_meta = load_diversity(paths.exp_root)
    prompt_level = build_prompt_level(prompts, quality, diversity)
    temps = sorted({float(r["temperature"]) for r in prompt_level})

    summary = condition_summary(prompt_level, rng)
    stability = best_temperature_stability(prompt_level, temps, rng)
    sensitivity = sensitivity_reversals(summary)

    summary_csv = paths.task_dir / "condition_summary.csv"
    summary_json = paths.task_dir / "condition_summary.json"
    stability_csv = paths.task_dir / "condition_best_temperature_stability.csv"
    stability_json = paths.task_dir / "condition_best_temperature_stability.json"
    sensitivity_csv = paths.task_dir / "sensitivity_rank_reversals.csv"
    sensitivity_json = paths.task_dir / "sensitivity_rank_reversals.json"

    write_rows(summary_csv, summary)
    dump_json(summary_json, summary)
    write_rows(stability_csv, stability)
    dump_json(stability_json, stability)
    write_rows(sensitivity_csv, sensitivity)
    dump_json(sensitivity_json, sensitivity)

    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in summary:
        grouped[(row["task_type"], row["complexity"])].append(row)
    stab_map = {(r["task_type"], r["complexity"]): r for r in stability}
    best_rows: list[dict[str, Any]] = []
    for key, rows in sorted(grouped.items()):
        best = max(rows, key=lambda r: r["utility_mean"])
        combined = dict(best)
        combined.update(stab_map.get(key, {}))
        combined["best_temperature_stable"] = combined.get("temperature") == combined.get("baseline_best_temperature")
        best_rows.append(combined)
    best_rows_csv = paths.task_dir / "best_temperature_annotation.csv"
    write_rows(best_rows_csv, best_rows)

    seeds = research_seed_from_stability(stability)
    if seeds:
        dump_json(paths.task_dir / "research_seeds.json", seeds)

    results = {
        "project_root": str(paths.exp_root),
        "task_dir": str(paths.task_dir),
        "sources": {
            "quality": quality_meta,
            "diversity": diversity_meta,
            "prompt_rows": len(prompts),
            "prompt_level_rows": len(prompt_level),
        },
        "artifacts": {
            "manifest_csv": str(paths.task_dir / "artifact_manifest.csv"),
            "manifest_json": str(paths.task_dir / "artifact_manifest.json"),
            "condition_summary_csv": str(summary_csv),
            "condition_summary_json": str(summary_json),
            "best_temperature_stability_csv": str(stability_csv),
            "best_temperature_stability_json": str(stability_json),
            "sensitivity_rank_reversals_csv": str(sensitivity_csv),
            "sensitivity_rank_reversals_json": str(sensitivity_json),
            "best_temperature_annotation_csv": str(best_rows_csv),
        },
        "condition_counts": {
            "n_conditions": len(summary),
            "n_cells_with_instability": sum(1 for r in stability if r["stability_note"] != "stable"),
        },
        "best_temperature_stability": stability,
        "sensitivity_rank_reversals": sensitivity,
    }
    if seeds:
        results["research_seeds"] = seeds
    dump_json(paths.task_dir / "results.json", results)

    safe_print(f"Condition summaries: {len(summary)}")
    safe_print(f"Best-temp stability rows: {len(stability)}")
    safe_print(f"Sensitivity rows: {len(sensitivity)}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        safe_print(f"ERROR: {exc}")
        traceback.print_exc()
        raise