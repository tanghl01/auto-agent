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
import random
import statistics
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


ROOT = Path(__file__).resolve().parent
EXP_ROOT = ROOT.parent
TASK02_DIR = EXP_ROOT / "rev01_task_02"
TASK01_DIR = EXP_ROOT / "rev01_task_01"
OUT_DIR = ROOT

CONTROL_FILES = {
    "truncation": TASK01_DIR.glob("predictions_truncation_*.jsonl"),
    "select_first": TASK01_DIR.glob("predictions_select_first_*.jsonl"),
    "score_baseline": TASK01_DIR.glob("predictions_score_baseline_*.jsonl"),
}

MAIN_FILES = [TASK02_DIR / "predictions.csv", TASK02_DIR / "per_example_logs.jsonl", TASK02_DIR / "per_example_records.jsonl"]

TARGET_BINS = [0.2, 0.3, 0.5, 0.7, 1.0]
BOUNDS = [0.25, 0.4, 0.6, 0.85]
BOOTSTRAP_REPS = 5000
RNG = random.Random(1337)


def read_jsonl(path):
    rows = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def read_csv(path):
    with path.open("r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def parse_float(x):
    if x is None or x == "":
        return None
    try:
        return float(x)
    except Exception:
        return None


def parse_int(x):
    if x is None or x == "":
        return None
    try:
        return int(float(x))
    except Exception:
        return None


def nearest_budget(x):
    if x is None:
        return None
    return min(TARGET_BINS, key=lambda t: (abs(x - t), t))


def quantize_bin(x):
    if x is None:
        return None
    if x < BOUNDS[0]:
        return "0.2"
    if x < BOUNDS[1]:
        return "0.3"
    if x < BOUNDS[2]:
        return "0.5"
    if x < BOUNDS[3]:
        return "0.7"
    return "1.0"


def mean(xs):
    return statistics.fmean(xs) if xs else None


def bootstrap_ci(values, reps=BOOTSTRAP_REPS, seed=1337):
    if not values:
        return None, None, None
    if len(values) == 1:
        v = values[0]
        return v, v, v
    rng = random.Random(seed)
    samples = []
    n = len(values)
    for _ in range(reps):
        draw = [values[rng.randrange(n)] for _ in range(n)]
        samples.append(statistics.fmean(draw))
    samples.sort()
    mid = statistics.fmean(values)
    lo = samples[int(0.025 * (reps - 1))]
    hi = samples[int(0.975 * (reps - 1))]
    return mid, lo, hi


def safe_num(v):
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else v


@dataclass
class Record:
    task: str
    example_id: str
    budget_bin: str
    budget_value: float
    method: str
    score: float
    realized_ratio: float
    target_ratio: float
    source: str
    retained_tokens: float | None
    orig_tokens: float | None
    row: dict


def extract_main_records():
    records = []
    rows = []
    for path in [TASK02_DIR / "per_example_records.jsonl", TASK02_DIR / "per_example_logs.jsonl"]:
        if path.exists():
            rows.extend(read_jsonl(path))
    if (TASK02_DIR / "predictions.csv").exists():
        rows.extend(read_csv(TASK02_DIR / "predictions.csv"))
    for row in rows:
        task = row.get("task_type") or row.get("task")
        example_id = row.get("example_id") or row.get("id")
        method = row.get("strategy_family") or row.get("strategy")
        if task not in {"qa", "summarization"} or not example_id or not method:
            continue
        score = row.get("primary_score")
        if score is None:
            score = row.get("qa_f1") if task == "qa" else row.get("rougeL")
        if score is None:
            score = row.get("quality_scalar") or row.get("f1") or row.get("em") or row.get("rougeL") or row.get("rougel")
        score = parse_float(score)
        if score is None:
            continue
        realized = parse_float(row.get("retention_ratio") or row.get("realized_ratio") or row.get("achieved_retention"))
        target = parse_float(row.get("target_retention") or row.get("target_ratio"))
        budget = nearest_budget(realized if realized is not None else target)
        if budget is None:
            continue
        retained_tokens = parse_float(row.get("compressed_source_tokens") or row.get("kept_tokens") or row.get("condition_words"))
        orig_tokens = parse_float(row.get("source_tokens") or row.get("orig_tokens") or row.get("original_tokens"))
        records.append(Record(
            task=task,
            example_id=str(example_id),
            budget_bin=f"{budget:.1f}",
            budget_value=budget,
            method=str(method),
            score=score,
            realized_ratio=safe_num(realized),
            target_ratio=safe_num(target),
            source="task02",
            retained_tokens=retained_tokens,
            orig_tokens=orig_tokens,
            row=row,
        ))
    dedup = {}
    for rec in records:
        key = (rec.task, rec.example_id, rec.budget_bin, rec.method)
        prev = dedup.get(key)
        if prev is None:
            dedup[key] = rec
            continue
        # Prefer richer examples with more source fields and non-null retained-token info.
        prev_score = int(prev.retained_tokens is not None) + int(prev.orig_tokens is not None)
        curr_score = int(rec.retained_tokens is not None) + int(rec.orig_tokens is not None)
        if curr_score > prev_score or (curr_score == prev_score and rec.source == "task02" and prev.source != "task02"):
            dedup[key] = rec
    return list(dedup.values())


def extract_control_records():
    records = []
    for method, paths in CONTROL_FILES.items():
        for path in paths:
            for row in read_jsonl(path):
                task = row.get("task")
                example_id = row.get("example_id")
                if task not in {"qa", "summarization"} or not example_id:
                    continue
                score = parse_float(row.get("f1")) if task == "qa" else parse_float(row.get("f1") or row.get("rougel") or row.get("rougeL"))
                if score is None:
                    score = parse_float(row.get("em") or row.get("quality_scalar") or row.get("rougeL") or row.get("rougel") or row.get("f1"))
                if score is None:
                    continue
                realized = parse_float(row.get("realized_ratio"))
                target = parse_float(row.get("target_ratio"))
                budget = nearest_budget(realized if realized is not None else target)
                if budget is None:
                    continue
                retained_tokens = parse_float(row.get("kept_tokens"))
                orig_tokens = parse_float(row.get("orig_tokens"))
                records.append(Record(
                    task=task,
                    example_id=str(example_id),
                    budget_bin=f"{budget:.1f}",
                    budget_value=budget,
                    method=method,
                    score=score,
                    realized_ratio=safe_num(realized),
                    target_ratio=safe_num(target),
                    source="control",
                    retained_tokens=retained_tokens,
                    orig_tokens=orig_tokens,
                    row=row,
                ))
    return records


def aggregate_examples(records):
    by = defaultdict(list)
    for r in records:
        by[(r.task, r.example_id, r.budget_bin, r.method)].append(r)
    agg = []
    for key, group in by.items():
        task, example_id, budget_bin, method = key
        score = mean([g.score for g in group])
        realized = mean([g.realized_ratio for g in group if g.realized_ratio is not None])
        target = mean([g.target_ratio for g in group if g.target_ratio is not None])
        retained = mean([g.retained_tokens for g in group if g.retained_tokens is not None])
        orig = mean([g.orig_tokens for g in group if g.orig_tokens is not None])
        source = group[0].source
        agg.append({
            "task": task,
            "example_id": example_id,
            "budget_bin": budget_bin,
            "budget_value": group[0].budget_value,
            "method": method,
            "score": score,
            "realized_ratio": realized,
            "target_ratio": target,
            "source": source,
            "retained_tokens": retained,
            "orig_tokens": orig,
            "n_rows": len(group),
        })
    return agg


def write_csv(path, rows, fieldnames):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fieldnames})


def build_comparisons(rows, controls, task, methods):
    task_rows = [r for r in rows if r["task"] == task]
    task_controls = [r for r in controls if r["task"] == task]
    controls_by = defaultdict(dict)
    for r in task_controls:
        controls_by[(r["example_id"], r["budget_bin"], r["method"])] = r
    main_by = defaultdict(dict)
    for r in task_rows:
        main_by[(r["example_id"], r["budget_bin"], r["method"])] = r
    comparisons = []
    pair_deltas = []
    for budget_bin in sorted({r["budget_bin"] for r in task_rows}, key=lambda x: float(x)):
        ex_ids = {r["example_id"] for r in task_rows if r["budget_bin"] == budget_bin}
        for method in methods:
            for control in ["truncation", "select_first", "score_baseline"]:
                paired = []
                for ex in ex_ids:
                    a = main_by.get((ex, budget_bin, method))
                    b = controls_by.get((ex, budget_bin, control))
                    if a and b:
                        paired.append((a, b))
                if not paired:
                    continue
                deltas = [a["score"] - b["score"] for a, b in paired]
                score_a = [a["score"] for a, _ in paired]
                score_b = [b["score"] for _, b in paired]
                score_mean_a, score_lo_a, score_hi_a = bootstrap_ci(score_a, seed=101)
                score_mean_b, score_lo_b, score_hi_b = bootstrap_ci(score_b, seed=102)
                delta_mean, delta_lo, delta_hi = bootstrap_ci(deltas, seed=103)
                realized_a = mean([a["realized_ratio"] for a, _ in paired if a["realized_ratio"] is not None])
                realized_b = mean([b["realized_ratio"] for _, b in paired if b["realized_ratio"] is not None])
                n = len(paired)
                comparisons.append({
                    "task": task,
                    "budget_bin": budget_bin,
                    "method": method,
                    "baseline": control,
                    "n_pairs": n,
                    "mean_score_method": score_mean_a,
                    "score_ci_low_method": score_lo_a,
                    "score_ci_high_method": score_hi_a,
                    "mean_score_baseline": score_mean_b,
                    "score_ci_low_baseline": score_lo_b,
                    "score_ci_high_baseline": score_hi_b,
                    "paired_delta_mean": delta_mean,
                    "paired_delta_ci_low": delta_lo,
                    "paired_delta_ci_high": delta_hi,
                    "mean_realized_ratio_method": realized_a,
                    "mean_realized_ratio_baseline": realized_b,
                })
                for a, b in paired:
                    pair_deltas.append({
                        "task": task,
                        "budget_bin": budget_bin,
                        "method": method,
                        "baseline": control,
                        "example_id": a["example_id"],
                        "score_method": a["score"],
                        "score_baseline": b["score"],
                        "delta": a["score"] - b["score"],
                        "realized_ratio_method": a["realized_ratio"],
                        "realized_ratio_baseline": b["realized_ratio"],
                    })
    return comparisons, pair_deltas


def summarize_seeds(comp_rows, pair_rows):
    seeds = []
    for row in comp_rows:
        if row["paired_delta_mean"] is None:
            continue
        if row["paired_delta_mean"] < -0.05 and row["n_pairs"] >= 5:
            seeds.append({
                "title": f"{row['task']} matched-budget regression for {row['method']} vs {row['baseline']}",
                "summary": f"At budget {row['budget_bin']}, the method underperforms the control by {row['paired_delta_mean']:.3f} on average.",
                "seed_type": "negative_result",
                "trigger": "paired_delta_mean < -0.05",
                "follow_up_questions": [
                    "Is the regression concentrated in a subset of examples or density buckets?",
                    "Does the gap persist if matched on exact realized retention rather than bin?",
                ],
                "tags": [row["task"], row["method"], row["baseline"], row["budget_bin"]],
                "confidence": 0.7,
                "evidence_paths": ["matched_budget_comparison.csv", "matched_budget_paired_deltas.csv"],
            })
    return seeds


def main():
    safe_print("Loading artifacts...")
    main_records = extract_main_records()
    control_records = extract_control_records()
    if not main_records:
        raise RuntimeError("No main records found in task02 artifacts.")
    if not control_records:
        safe_print("Warning: no control records found; control comparisons will be empty.")

    main_rows = aggregate_examples(main_records)
    control_rows = aggregate_examples(control_records)

    main_methods = sorted({r["method"] for r in main_rows if r["method"] not in {"control"}})
    if "uncompressed" in main_methods:
        main_methods.remove("uncompressed")
    comparisons_all = []
    pair_deltas_all = []
    for task in ["qa", "summarization"]:
        comp, deltas = build_comparisons(main_rows, control_rows, task, main_methods)
        comparisons_all.extend(comp)
        pair_deltas_all.extend(deltas)

    if not comparisons_all:
        raise RuntimeError("No matched-budget comparisons could be constructed.")

    # Seed summaries
    seeds = summarize_seeds(comparisons_all, pair_deltas_all)

    # Write tables
    comparison_fields = [
        "task", "budget_bin", "method", "baseline", "n_pairs",
        "mean_score_method", "score_ci_low_method", "score_ci_high_method",
        "mean_score_baseline", "score_ci_low_baseline", "score_ci_high_baseline",
        "paired_delta_mean", "paired_delta_ci_low", "paired_delta_ci_high",
        "mean_realized_ratio_method", "mean_realized_ratio_baseline",
    ]
    delta_fields = [
        "task", "budget_bin", "method", "baseline", "example_id",
        "score_method", "score_baseline", "delta",
        "realized_ratio_method", "realized_ratio_baseline",
    ]
    write_csv(OUT_DIR / "matched_budget_comparison.csv", comparisons_all, comparison_fields)
    write_csv(OUT_DIR / "matched_budget_paired_deltas.csv", pair_deltas_all, delta_fields)

    # Example-level summary at seed granularity
    per_seed_rows = []
    by_seed = defaultdict(list)
    for row in pair_deltas_all:
        by_seed[(row["task"], row["budget_bin"], row["method"], row["baseline"])].append(row["delta"])
    for (task, budget_bin, method, baseline), deltas in by_seed.items():
        per_seed_rows.append({
            "task": task,
            "budget_bin": budget_bin,
            "method": method,
            "baseline": baseline,
            "n": len(deltas),
            "mean_delta": mean(deltas),
            "median_delta": statistics.median(deltas),
            "min_delta": min(deltas),
            "max_delta": max(deltas),
        })
    write_csv(OUT_DIR / "per_seed_delta_summary.csv", per_seed_rows,
              ["task", "budget_bin", "method", "baseline", "n", "mean_delta", "median_delta", "min_delta", "max_delta"])

    results = {
        "status": "ok",
        "n_main_rows": len(main_rows),
        "n_control_rows": len(control_rows),
        "n_comparisons": len(comparisons_all),
        "n_pair_deltas": len(pair_deltas_all),
        "tasks": ["qa", "summarization"],
        "methods": sorted({r["method"] for r in main_rows}),
        "baselines": ["truncation", "select_first", "score_baseline"],
        "matched_budget_comparison_csv": str((OUT_DIR / "matched_budget_comparison.csv").name),
        "matched_budget_paired_deltas_csv": str((OUT_DIR / "matched_budget_paired_deltas.csv").name),
        "per_seed_delta_summary_csv": str((OUT_DIR / "per_seed_delta_summary.csv").name),
        "research_seeds": seeds,
    }
    with (OUT_DIR / "results.json").open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, sort_keys=True)

    if seeds:
        with (OUT_DIR / "research_seeds.json").open("w", encoding="utf-8") as f:
            json.dump(seeds, f, indent=2, sort_keys=True)

    safe_print(f"Wrote {len(comparisons_all)} comparisons and {len(pair_deltas_all)} paired deltas.")
    safe_print("Done.")


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        pass
    except Exception as e:
        err = {"status": "error", "error": f"{type(e).__name__}: {e}"}
        try:
            with (OUT_DIR / "results.json").open("w", encoding="utf-8") as f:
                json.dump(err, f, indent=2, sort_keys=True)
        except Exception:
            pass
        raise