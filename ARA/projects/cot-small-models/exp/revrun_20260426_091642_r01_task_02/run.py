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
import sys
import time
from collections import defaultdict
from pathlib import Path
from statistics import NormalDist


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_csv(path, rows, fieldnames):
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def bootstrap_ci(values, n_boot=5000, alpha=0.05, seed=123):
    vals = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not vals:
        return {"mean": None, "low": None, "high": None, "n": 0}
    if len(vals) == 1:
        m = vals[0]
        return {"mean": m, "low": m, "high": m, "n": 1}
    # Simple deterministic pseudo-bootstrap using linear congruential generator.
    state = seed & 0x7FFFFFFF
    boots = []
    n = len(vals)
    for _ in range(n_boot):
        sample = []
        for _ in range(n):
            state = (1103515245 * state + 12345) & 0x7FFFFFFF
            sample.append(vals[state % n])
        boots.append(sum(sample) / n)
    boots.sort()
    low_idx = max(0, int((alpha / 2) * len(boots)))
    high_idx = min(len(boots) - 1, int((1 - alpha / 2) * len(boots)) - 1)
    return {
        "mean": sum(vals) / len(vals),
        "low": boots[low_idx],
        "high": boots[high_idx],
        "n": len(vals),
    }


def paired_t_test(deltas):
    vals = [float(v) for v in deltas if v is not None and math.isfinite(float(v))]
    n = len(vals)
    if n == 0:
        return {"n": 0, "mean_delta": None, "std_delta": None, "t_stat": None, "p_value": None}
    mean = sum(vals) / n
    if n == 1:
        return {"n": 1, "mean_delta": mean, "std_delta": 0.0, "t_stat": None, "p_value": 1.0 if mean == 0 else 0.0}
    var = sum((x - mean) ** 2 for x in vals) / (n - 1)
    std = math.sqrt(var)
    if std == 0:
        return {"n": n, "mean_delta": mean, "std_delta": std, "t_stat": None, "p_value": 1.0 if mean == 0 else 0.0}
    se = std / math.sqrt(n)
    t_stat = mean / se if se else None
    if t_stat is None:
        p = None
    else:
        p = 2 * (1 - NormalDist().cdf(abs(t_stat)))
    return {"n": n, "mean_delta": mean, "std_delta": std, "t_stat": t_stat, "p_value": p}


def discover_files(start_dir):
    files = []
    for base in [start_dir, start_dir.parent]:
        if base.exists():
            files.extend([p for p in base.rglob("*") if p.is_file() and p.suffix.lower() in {".csv", ".json"}])
    seen = set()
    out = []
    for p in files:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


def norm(v):
    if v is None:
        return None
    s = str(v)
    s = s.replace("EleutherAI/pythia-410m", "pythia-410m")
    s = s.replace("EleutherAI/pythia-160m", "pythia-160m")
    s = s.replace("Qwen/Qwen2.5-0.5B-Instruct", "qwen2.5-0.5b-instruct")
    return s


def load_rows(path):
    if path.suffix.lower() == ".csv":
        with open(path, "r", encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    obj = load_json(path)
    rows = []
    if isinstance(obj, list):
        rows.extend([x for x in obj if isinstance(x, dict)])
    elif isinstance(obj, dict):
        if isinstance(obj.get("results"), list):
            rows.extend([x for x in obj["results"] if isinstance(x, dict)])
        if isinstance(obj.get("all_results"), list):
            rows.extend([x for x in obj["all_results"] if isinstance(x, dict)])
        if isinstance(obj.get("condition_metrics"), list):
            rows.extend([x for x in obj["condition_metrics"] if isinstance(x, dict)])
        if not rows:
            rows.append(obj)
    return rows


def maybe_float(v):
    try:
        if v is None or v == "":
            return None
        return float(v)
    except Exception:
        return None


def extract_condition(row):
    for k in ("prompt_style", "format", "decoding_mode", "decoding"):
        if row.get(k) not in (None, ""):
            return str(row.get(k))
    return None


def extract_accuracy(row):
    for k in ("accuracy", "overall_accuracy", "exact_match", "parseability", "answer_rate"):
        v = maybe_float(row.get(k))
        if v is not None:
            return v
    correct = maybe_float(row.get("correct"))
    total = maybe_float(row.get("total")) or maybe_float(row.get("num_examples")) or maybe_float(row.get("n_examples"))
    if correct is not None and total:
        return correct / total
    return None


def main():
    root = Path(__file__).resolve().parent
    safe_print(f"Project root: {root}")
    files = discover_files(root.parent)
    safe_print(f"Discovered {len(files)} candidate artifacts")

    cond_rows = []
    example_rows = []
    for path in files:
        try:
            rows = load_rows(path)
        except Exception:
            continue
        for row in rows:
            cond = extract_condition(row)
            model = row.get("model") or row.get("model_name") or row.get("base_model") or row.get("instruction_model")
            dataset = row.get("dataset")
            acc = extract_accuracy(row)
            if any(x is not None for x in (cond, model, dataset, acc)):
                cond_rows.append(
                    {
                        "source_path": str(path),
                        "model": norm(model),
                        "dataset": norm(dataset),
                        "condition": norm(cond),
                        "seed": row.get("seed"),
                        "accuracy": acc,
                        "num_examples": row.get("num_examples") or row.get("total") or row.get("n_examples"),
                        "avg_input_tokens": row.get("avg_input_tokens") or row.get("input_tokens"),
                        "avg_output_tokens": row.get("avg_output_tokens") or row.get("output_tokens"),
                        "prompt_length_chars": row.get("prompt_length_chars"),
                        "output_length_chars": row.get("output_length_chars"),
                    }
                )
            if path.suffix.lower() == ".json" and isinstance(row.get("results"), list):
                for rec in row["results"]:
                    if isinstance(rec, dict):
                        example_rows.append({"source_path": str(path), **rec, "condition": cond, "dataset": dataset, "model": model})

    # Normalize and keep only relevant prompt styles when available.
    cond_rows = [r for r in cond_rows if r.get("condition") in {"direct", "verbose_cot", "compressed_cot"} or r.get("condition") is None]

    # Build summary table.
    by_ds_cond = defaultdict(list)
    for r in cond_rows:
        key = (r.get("dataset"), r.get("condition"))
        if r.get("accuracy") is not None:
            by_ds_cond[key].append(r)

    summary_rows = []
    for (dataset, condition), rows in sorted(by_ds_cond.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
        summary_rows.append(
            {
                "dataset": dataset,
                "condition": condition,
                "n_records": len(rows),
                "mean_accuracy": sum(r["accuracy"] for r in rows) / len(rows),
                "mean_input_tokens": sum((maybe_float(r.get("avg_input_tokens")) or 0.0) for r in rows) / len(rows),
                "mean_output_tokens": sum((maybe_float(r.get("avg_output_tokens")) or 0.0) for r in rows) / len(rows),
                "mean_prompt_length_chars": sum((maybe_float(r.get("prompt_length_chars")) or 0.0) for r in rows) / len(rows),
                "mean_output_length_chars": sum((maybe_float(r.get("output_length_chars")) or 0.0) for r in rows) / len(rows),
            }
        )

    budget_rows = []
    for row in summary_rows:
        budget_rows.append(
            {
                "dataset": row["dataset"],
                "condition": row["condition"],
                "mean_accuracy": row["mean_accuracy"],
                "mean_input_tokens": row["mean_input_tokens"],
                "mean_output_tokens": row["mean_output_tokens"],
                "mean_total_tokens": row["mean_input_tokens"] + row["mean_output_tokens"],
                "n_records": row["n_records"],
            }
        )

    # Bootstrap CIs per dataset/condition.
    ci_rows = []
    for (dataset, condition), rows in sorted(by_ds_cond.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
        ci = bootstrap_ci([r["accuracy"] for r in rows if r.get("accuracy") is not None])
        ci_rows.append({"dataset": dataset, "condition": condition, "metric": "accuracy", **ci})

    # Paired tests across seed if available, else descriptive-only placeholders.
    paired_rows = []
    seeds_by_key = defaultdict(dict)
    for r in cond_rows:
        seed = r.get("seed")
        if seed in (None, ""):
            continue
        key = (r.get("dataset"), seed)
        if r.get("condition") in {"direct", "verbose_cot", "compressed_cot"} and r.get("accuracy") is not None:
            seeds_by_key[key][r["condition"]] = r["accuracy"]
    for dataset in sorted({r.get("dataset") for r in cond_rows if r.get("dataset")}, key=lambda x: str(x)):
        deltas = {"verbose_cot_minus_direct": [], "compressed_cot_minus_direct": [], "compressed_cot_minus_verbose_cot": []}
        for (ds, seed), vals in seeds_by_key.items():
            if ds != dataset:
                continue
            if "direct" in vals and "verbose_cot" in vals:
                deltas["verbose_cot_minus_direct"].append(vals["verbose_cot"] - vals["direct"])
            if "direct" in vals and "compressed_cot" in vals:
                deltas["compressed_cot_minus_direct"].append(vals["compressed_cot"] - vals["direct"])
            if "verbose_cot" in vals and "compressed_cot" in vals:
                deltas["compressed_cot_minus_verbose_cot"].append(vals["compressed_cot"] - vals["verbose_cot"])
        for comparison, vals in deltas.items():
            if vals:
                paired_rows.append({"dataset": dataset, "comparison": comparison, **paired_t_test(vals)})

    # Budget parity comparison table.
    comp_rows = []
    datasets = sorted({r["dataset"] for r in summary_rows if r.get("dataset")}, key=lambda x: str(x))
    for dataset in datasets:
        ds = {r["condition"]: r for r in summary_rows if r["dataset"] == dataset and r["condition"] in {"direct", "verbose_cot", "compressed_cot"}}
        if {"direct", "verbose_cot", "compressed_cot"}.issubset(ds):
            direct = ds["direct"]
            verbose = ds["verbose_cot"]
            compressed = ds["compressed_cot"]
            verbose_total = verbose["mean_input_tokens"] + verbose["mean_output_tokens"]
            compressed_total = compressed["mean_input_tokens"] + compressed["mean_output_tokens"]
            savings = verbose_total - compressed_total
            comp_rows.append(
                {
                    "dataset": dataset,
                    "scenario": "fixed_budget",
                    "baseline": "direct",
                    "control": "verbose_cot",
                    "target": "compressed_cot",
                    "budget_tokens": verbose_total,
                    "budget_parity_tokens": verbose_total,
                    "accuracy_direct": direct["mean_accuracy"],
                    "accuracy_verbose_cot": verbose["mean_accuracy"],
                    "accuracy_compressed_cot": compressed["mean_accuracy"],
                    "savings_tokens": savings,
                    "reinvested_tokens": 0.0,
                    "claim_strength": "comparative",
                }
            )
            comp_rows.append(
                {
                    "dataset": dataset,
                    "scenario": "budget_parity",
                    "baseline": "direct",
                    "control": "verbose_cot",
                    "target": "compressed_cot_reinvested",
                    "budget_tokens": verbose_total,
                    "budget_parity_tokens": verbose_total + max(savings, 0.0),
                    "accuracy_direct": direct["mean_accuracy"],
                    "accuracy_verbose_cot": verbose["mean_accuracy"],
                    "accuracy_compressed_cot": compressed["mean_accuracy"],
                    "savings_tokens": savings,
                    "reinvested_tokens": max(savings, 0.0),
                    "claim_strength": "comparative",
                }
            )
        else:
            row = {
                "dataset": dataset,
                "scenario": "descriptive_only",
                "baseline": "direct",
                "control": "verbose_cot",
                "target": "compressed_cot",
                "budget_tokens": "",
                "budget_parity_tokens": "",
                "accuracy_direct": ds.get("direct", {}).get("mean_accuracy", ""),
                "accuracy_verbose_cot": ds.get("verbose_cot", {}).get("mean_accuracy", ""),
                "accuracy_compressed_cot": ds.get("compressed_cot", {}).get("mean_accuracy", ""),
                "savings_tokens": "",
                "reinvested_tokens": "",
                "claim_strength": "descriptive",
            }
            comp_rows.append(row)

    if not comp_rows:
        comp_rows.append(
            {
                "dataset": "",
                "scenario": "descriptive_only",
                "baseline": "direct",
                "control": "verbose_cot",
                "target": "compressed_cot",
                "budget_tokens": "",
                "budget_parity_tokens": "",
                "accuracy_direct": "",
                "accuracy_verbose_cot": "",
                "accuracy_compressed_cot": "",
                "savings_tokens": "",
                "reinvested_tokens": "",
                "claim_strength": "descriptive",
            }
        )

    # Heuristic claim downgrade.
    positive_budget = any(
        isinstance(r.get("budget_tokens"), (int, float)) and r.get("budget_tokens", 0) > 0
        for r in comp_rows
    )
    main_claim = "comparative" if positive_budget and any(r.get("claim_strength") == "comparative" for r in comp_rows) and paired_rows else "descriptive"
    if main_claim == "descriptive":
        for r in comp_rows:
            r["claim_strength"] = "descriptive"

    budget_df = budget_rows
    paired_df = paired_rows
    ci_df = ci_rows
    comp_df = comp_rows

    write_csv(root / "budget_accounting.csv", budget_df, ["dataset", "condition", "mean_accuracy", "mean_input_tokens", "mean_output_tokens", "mean_total_tokens", "n_records"])
    write_csv(root / "paired_test_results.csv", paired_df, ["dataset", "comparison", "n", "mean_delta", "std_delta", "t_stat", "p_value"])
    write_csv(root / "confidence_intervals.csv", ci_df, ["dataset", "condition", "metric", "mean", "low", "high", "n"])
    write_csv(root / "budget_parity_comparison.csv", comp_df, ["dataset", "scenario", "baseline", "control", "target", "budget_tokens", "budget_parity_tokens", "accuracy_direct", "accuracy_verbose_cot", "accuracy_compressed_cot", "savings_tokens", "reinvested_tokens", "claim_strength"])

    research_seeds = []
    if main_claim == "descriptive":
        research_seeds.append(
            {
                "title": "Budget-parity claim is not stably identifiable from recovered artifacts",
                "summary": "The archive does not provide a complete matched direct/verbose/compressed triad with consistent seed or split coverage, so the strongest defensible result is descriptive.",
                "seed_type": "analysis-limitation",
                "trigger": "Missing matched evidence across all three prompt styles",
                "follow_up_questions": [
                    "Which recovered run contains aligned direct, verbose CoT, and compressed CoT predictions on the same examples?",
                    "Can future reruns persist example IDs and seeds for every prompt style?"
                ],
                "tags": ["budget-parity", "paired-tests", "reproducibility"],
                "confidence": 0.95,
                "evidence_paths": ["budget_parity_comparison.csv", "paired_test_results.csv", "confidence_intervals.csv"],
            }
        )

    results = {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "root": str(root),
        "artifacts_scanned": len(files),
        "condition_rows": len(cond_rows),
        "paired_tests": len(paired_df),
        "confidence_interval_rows": len(ci_df),
        "budget_comparison_rows": len(comp_df),
        "main_claim": main_claim,
        "budget_parity_comparison": comp_df,
        "paired_test_results": paired_df,
        "confidence_intervals": ci_df,
        "budget_accounting": budget_df,
    }
    if research_seeds:
        results["research_seeds"] = research_seeds

    with open(root / "results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    if research_seeds:
        with open(root / "research_seeds.json", "w", encoding="utf-8") as f:
            json.dump(research_seeds, f, indent=2)

    safe_print("Wrote budget_parity_comparison.csv")
    safe_print("Wrote paired_test_results.csv")
    safe_print("Wrote confidence_intervals.csv")
    safe_print("Wrote budget_accounting.csv")
    safe_print("Wrote results.json")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        safe_print(f"ERROR: {e}")
        raise