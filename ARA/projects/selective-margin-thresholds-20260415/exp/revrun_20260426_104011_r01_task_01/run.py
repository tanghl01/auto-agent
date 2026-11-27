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
import random
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def dump_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, sort_keys=True)
        f.write("\n")


def write_csv(path, rows, fieldnames):
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def median(values):
    values = [v for v in values if v is not None and not math.isnan(v)]
    return statistics.median(values) if values else None


def mean(values):
    values = [v for v in values if v is not None and not math.isnan(v)]
    return statistics.fmean(values) if values else None


def stdev(values):
    values = [v for v in values if v is not None and not math.isnan(v)]
    return statistics.stdev(values) if len(values) >= 2 else 0.0


def quantile(sorted_values, q):
    if not sorted_values:
        return None
    if q <= 0:
        return sorted_values[0]
    if q >= 1:
        return sorted_values[-1]
    pos = (len(sorted_values) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_values[lo]
    frac = pos - lo
    return sorted_values[lo] * (1.0 - frac) + sorted_values[hi] * frac


def ci_95(samples):
    vals = sorted(v for v in samples if v is not None and not math.isnan(v))
    if not vals:
        return {"lower": None, "upper": None, "mean": None, "median": None, "n": 0}
    return {
        "lower": quantile(vals, 0.025),
        "upper": quantile(vals, 0.975),
        "mean": mean(vals),
        "median": median(vals),
        "n": len(vals),
    }


def bootstrap_indices(rng, n, size):
    return [rng.randrange(n) for _ in range(size)]


def bootstrap_stat(values, stat_fn, n_boot=2000, seed=0):
    values = list(values)
    if not values:
        return []
    rng = random.Random(seed)
    n = len(values)
    out = []
    for _ in range(n_boot):
        sample = [values[i] for i in bootstrap_indices(rng, n, n)]
        out.append(stat_fn(sample))
    return out


def safe_float(v):
    try:
        if v is None:
            return None
        if isinstance(v, bool):
            return float(v)
        return float(v)
    except Exception:
        return None


def flatten_selected_targets(metric_block, method_name):
    rows = {}
    if not isinstance(metric_block, dict):
        return rows
    targets = metric_block.get("targets", {})
    for cov_key, payload in targets.items():
        row = {
            "coverage_target": safe_float(payload.get("target_coverage")),
            "threshold": safe_float(payload.get("threshold")),
            "coverage": safe_float(payload.get("coverage")),
            "accepted_count": safe_float(payload.get("accepted_count")),
            "selective_risk": safe_float(payload.get("selective_risk")),
        }
        rows[(method_name, cov_key)] = row
    return rows


def extract_metrics_from_record(record):
    metrics = {}
    if "test_metrics" in record:
        source = record.get("test_metrics", {})
        if not isinstance(source, dict):
            return metrics
        for method_name, block in source.items():
            if not isinstance(block, dict):
                continue
            overall = block.get("overall", {})
            metrics[method_name] = {
                "aurc": safe_float(block.get("aurc")),
                "ece": safe_float(overall.get("ece")),
                "accuracy": safe_float(overall.get("accuracy")),
                "nll": safe_float(overall.get("nll")),
                "brier": safe_float(overall.get("brier")),
                "curve": block.get("curve"),
                "selective_risk_at_coverage": block.get("selective_risk_at_coverage", {}),
                "coverage_at_fixed_risk": block.get("coverage_at_fixed_risk", {}),
            }
    elif "test" in record:
        source = record.get("test", {})
        if not isinstance(source, dict):
            return metrics
        selective = source.get("selective", {})
        if not isinstance(selective, dict):
            return metrics
        for method_name, block in selective.items():
            if not isinstance(block, dict):
                continue
            metrics[method_name] = {
                "aurc": safe_float(block.get("aurc")),
                "ece": safe_float(source.get("ece")),
                "accuracy": safe_float(source.get("accuracy")),
                "nll": safe_float(source.get("nll")),
                "brier": safe_float(source.get("brier")),
                "curve": None,
                "selective_risk_at_coverage": {},
                "coverage_at_fixed_risk": {},
            }
    return metrics


def discover_dataset_metadata(exp_root):
    candidates = [
        exp_root / "task_01" / "outputs" / "manifest.json",
        exp_root / "task_01" / "benchmark_outputs" / "manifest.json",
        exp_root / "task_01" / "benchmark_outputs" / "manifest.csv",
    ]
    meta = {}
    for path in candidates:
        if not path.exists():
            continue
        try:
            if path.suffix == ".json":
                data = load_json(path)
                if isinstance(data, list):
                    for item in data:
                        slug = item.get("dataset_slug") or item.get("dataset_name")
                        if slug:
                            meta[slug] = {
                                "dataset_name": item.get("dataset_name"),
                                "dataset_slug": slug,
                                "class_count": item.get("class_count") or item.get("num_classes"),
                                "rows": item.get("rows") or item.get("n_rows"),
                            }
                elif isinstance(data, dict):
                    for slug, item in data.items():
                        if isinstance(item, dict):
                            meta[slug] = {
                                "dataset_name": item.get("dataset_name"),
                                "dataset_slug": slug,
                                "class_count": item.get("class_count") or item.get("num_classes"),
                                "rows": item.get("rows") or item.get("n_rows"),
                            }
            else:
                with open(path, "r", encoding="utf-8", newline="") as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        slug = row.get("dataset_slug") or row.get("dataset_name")
                        if slug:
                            meta[slug] = {
                                "dataset_name": row.get("dataset_name"),
                                "dataset_slug": slug,
                                "class_count": safe_float(row.get("class_count") or row.get("num_classes")),
                                "rows": safe_float(row.get("rows") or row.get("n_rows")),
                            }
        except Exception:
            continue
    return meta


def discover_metric_records(exp_root):
    records = []
    search_roots = [exp_root / "task_03" / "outputs" / "metrics", exp_root / "task_04" / "outputs" / "metrics"]
    for root in search_roots:
        if not root.exists():
            continue
        for path in root.rglob("*_metrics.json"):
            try:
                obj = load_json(path)
                if not isinstance(obj, dict):
                    continue
                if "task_04" in path.parts:
                    dataset_slug = path.parent.name
                elif "task_03" in path.parts:
                    dataset_slug = path.parents[1].name
                else:
                    dataset_slug = obj.get("dataset_slug")
                rec = {
                    "path": str(path),
                    "source": "task_03" if "task_03" in path.parts else "task_04",
                    "dataset_slug": dataset_slug,
                    "dataset_name": obj.get("dataset_name"),
                    "model_name": obj.get("model_name") or obj.get("calibration"),
                    "seed": obj.get("seed"),
                    "class_count": obj.get("class_count"),
                    "calibration": obj.get("calibration"),
                    "validation": obj.get("validation"),
                    "test": obj.get("test"),
                    "test_metrics": obj.get("test_metrics"),
                }
                records.append(rec)
            except Exception:
                continue
    return records


def summarize_seed_variability(rows, group_keys, value_key):
    grouped = defaultdict(list)
    for row in rows:
        key = tuple(row.get(k) for k in group_keys)
        if row.get(value_key) is not None:
            grouped[key].append(row[value_key])
    out = []
    for key, vals in sorted(grouped.items()):
        item = {k: v for k, v in zip(group_keys, key)}
        item.update({
            "n_seeds": len(vals),
            "mean": mean(vals),
            "median": median(vals),
            "std": stdev(vals),
            "min": min(vals),
            "max": max(vals),
        })
        out.append(item)
    return out


def main():
    start = time.time()
    script_dir = Path(__file__).resolve().parent
    exp_root = None
    for parent in [script_dir] + list(script_dir.parents):
        if parent.name == "exp":
            exp_root = parent
            break
    if exp_root is None:
        raise RuntimeError("Could not locate exp root from script path")
    safe_print(f"script_dir={script_dir}")
    safe_print(f"exp_root={exp_root}")

    dataset_meta = discover_dataset_metadata(exp_root)
    safe_print(f"discovered dataset metadata for {len(dataset_meta)} datasets")

    records = discover_metric_records(exp_root)
    safe_print(f"discovered {len(records)} metric records")

    long_rows = []
    selective_rows = []
    for rec in records:
        metrics = extract_metrics_from_record(rec)
        dataset_slug = rec.get("dataset_slug")
        if not dataset_slug:
            continue
        meta = dataset_meta.get(dataset_slug, {})
        class_count = rec.get("class_count") or meta.get("class_count")
        task_type = "binary" if class_count == 2 else "multiclass" if class_count else None
        seed = rec.get("seed")
        source = rec.get("source")
        method_name = rec.get("calibration") or rec.get("model_name")
        for method, block in metrics.items():
            row = {
                "dataset_slug": dataset_slug,
                "dataset_name": rec.get("dataset_name") or meta.get("dataset_name"),
                "task_type": task_type,
                "class_count": class_count,
                "seed": seed,
                "source": source,
                "method": method,
                "model_name": rec.get("model_name"),
                "calibration": rec.get("calibration"),
                "aurc": block.get("aurc"),
                "ece": block.get("ece"),
                "accuracy": block.get("accuracy"),
                "nll": block.get("nll"),
                "brier": block.get("brier"),
                "path": rec.get("path"),
            }
            long_rows.append(row)
            selective = block.get("selective_risk_at_coverage") or {}
            if isinstance(selective, dict):
                for cov_key, cov_val in selective.items():
                    selective_rows.append({
                        **row,
                        "coverage_target": safe_float(cov_key),
                        "selective_risk": safe_float(cov_val),
                    })
        if source == "task_04" and rec.get("test_metrics"):
            for method, block in rec["test_metrics"].items():
                for cov_key, cov_row in flatten_selected_targets(block, method).items():
                    selective_rows.append({
                        "dataset_slug": dataset_slug,
                        "dataset_name": rec.get("dataset_name") or meta.get("dataset_name"),
                        "task_type": task_type,
                        "class_count": class_count,
                        "seed": seed,
                        "source": source,
                        "method": method,
                        "model_name": rec.get("model_name"),
                        "calibration": rec.get("calibration"),
                        "coverage_target": cov_row["coverage_target"],
                        "selective_risk": cov_row["selective_risk"],
                        "coverage": cov_row["coverage"],
                        "threshold": cov_row["threshold"],
                        "accepted_count": cov_row["accepted_count"],
                        "path": rec.get("path"),
                    })

    if not long_rows:
        raise RuntimeError("No metric rows discovered under task_03/task_04 outputs")

    audit_rows = []
    for row in long_rows:
        if row["method"] in {"raw_margin", "calibrated_margin", "max_probability"}:
            audit_rows.append(row)
    if not audit_rows:
        audit_rows = list(long_rows)

    methods = sorted({r["method"] for r in long_rows if r.get("method")})
    safe_print(f"methods discovered: {methods}")

    pair_rows = [r for r in audit_rows if r["method"] in {"raw_margin", "max_probability", "calibrated_margin"}]
    pair_groups = defaultdict(dict)
    for row in pair_rows:
        key = (row["dataset_slug"], row["seed"], row["source"])
        pair_groups[key][row["method"]] = row

    pairwise = []
    for (dataset_slug, seed, source), group in pair_groups.items():
        if "raw_margin" in group and "max_probability" in group:
            for metric_name in ["aurc", "ece", "accuracy", "nll", "brier"]:
                a = group["raw_margin"].get(metric_name)
                b = group["max_probability"].get(metric_name)
                if a is not None and b is not None:
                    pairwise.append({
                        "dataset_slug": dataset_slug,
                        "seed": seed,
                        "source": source,
                        "comparison": "raw_margin_minus_max_probability",
                        "metric": metric_name,
                        "delta": a - b,
                    })

    ci_rows = []
    for metric_name in ["aurc", "ece", "accuracy", "nll", "brier"]:
        for method in sorted(set(r["method"] for r in long_rows)):
            vals = [r[metric_name] for r in long_rows if r["method"] == method and r[metric_name] is not None]
            if not vals:
                continue
            boot = bootstrap_stat(vals, mean, n_boot=2000, seed=1234)
            c = ci_95(boot)
            ci_rows.append({
                "metric": metric_name,
                "method": method,
                "n": len(vals),
                "mean": mean(vals),
                "median": median(vals),
                "ci_lower": c["lower"],
                "ci_upper": c["upper"],
            })

    pairwise_rows = []
    for metric_name in ["aurc", "ece", "accuracy", "nll", "brier"]:
        vals = [r["delta"] for r in pairwise if r["metric"] == metric_name]
        if not vals:
            continue
        boot = bootstrap_stat(vals, mean, n_boot=2000, seed=4321)
        c = ci_95(boot)
        pairwise_rows.append({
            "comparison": "raw_margin_minus_max_probability",
            "metric": metric_name,
            "n": len(vals),
            "mean_delta": mean(vals),
            "median_delta": median(vals),
            "ci_lower": c["lower"],
            "ci_upper": c["upper"],
        })

    strat_rows = []
    for task_type in ["binary", "multiclass"]:
        subgroup = [r for r in pairwise if any(x.get("task_type") == task_type for x in long_rows if x.get("dataset_slug") == r["dataset_slug"])]
        by_metric = defaultdict(list)
        for row in subgroup:
            by_metric[row["metric"]].append(row["delta"])
        for metric_name, vals in by_metric.items():
            boot = bootstrap_stat(vals, mean, n_boot=2000, seed=5678)
            c = ci_95(boot)
            strat_rows.append({
                "task_type": task_type,
                "comparison": "raw_margin_minus_max_probability",
                "metric": metric_name,
                "n": len(vals),
                "mean_delta": mean(vals),
                "median_delta": median(vals),
                "ci_lower": c["lower"],
                "ci_upper": c["upper"],
            })

    seed_var_rows = summarize_seed_variability(long_rows, ["dataset_slug", "method"], "aurc")

    out_dir = script_dir
    audit_csv = out_dir / "audit.csv"
    ci_csv = out_dir / "bootstrap_ci_table.csv"
    pairwise_csv = out_dir / "pairwise_differences.csv"
    strat_csv = out_dir / "margin_vs_pmax_by_task_type.csv"
    seed_csv = out_dir / "seed_variability_summary.csv"

    write_csv(audit_csv, audit_rows, ["dataset_slug", "dataset_name", "task_type", "class_count", "seed", "source", "method", "model_name", "calibration", "aurc", "ece", "accuracy", "nll", "brier", "path"])
    write_csv(ci_csv, ci_rows, ["metric", "method", "n", "mean", "median", "ci_lower", "ci_upper"])
    write_csv(pairwise_csv, pairwise_rows, ["comparison", "metric", "n", "mean_delta", "median_delta", "ci_lower", "ci_upper"])
    write_csv(strat_csv, strat_rows, ["task_type", "comparison", "metric", "n", "mean_delta", "median_delta", "ci_lower", "ci_upper"])
    write_csv(seed_csv, seed_var_rows, ["dataset_slug", "method", "n_seeds", "mean", "median", "std", "min", "max"])

    # Research seed: margin and max-probability should coincide in binary, but differences can reverse across strata.
    research_seeds = []
    if pairwise_rows and strat_rows:
        binary = [r for r in strat_rows if r["task_type"] == "binary" and r["metric"] == "aurc"]
        multi = [r for r in strat_rows if r["task_type"] == "multiclass" and r["metric"] == "aurc"]
        if binary and multi:
            b = binary[0]["mean_delta"]
            m = multi[0]["mean_delta"]
            if b is not None and m is not None and abs(b - m) > 1e-6 and (b > 0) != (m > 0):
                research_seeds.append({
                    "title": "Margin-vs-p_max flips sign by task type",
                    "summary": "The paired AURC difference between raw margin and max-probability changes sign between binary and multiclass datasets, consistent with the theoretical rejection-rule mismatch in multiclass settings.",
                    "seed_type": "subgroup_reversal",
                    "trigger": "Stratified bootstrap comparison shows opposite-signed mean delta for binary versus multiclass datasets.",
                    "follow_up_questions": [
                        "Does the sign flip persist under dataset-level aggregation by class balance or calibration method?",
                        "Is the reversal driven by a small number of high-variance multiclass tasks?",
                        "Does calibrated margin reduce the subgroup gap relative to raw margin?"
                    ],
                    "tags": ["selective-classification", "margin", "p_max", "binary", "multiclass", "bootstrap"],
                    "confidence": 0.62,
                    "evidence_paths": [str(strat_csv), str(pairwise_csv), str(audit_csv)],
                })

    results = {
        "status": "success",
        "script_dir": str(script_dir),
        "exp_root": str(exp_root),
        "dataset_count": len({r["dataset_slug"] for r in long_rows}),
        "row_count": len(long_rows),
        "metric_rows": len(audit_rows),
        "outputs": {
            "audit_csv": str(audit_csv.name),
            "bootstrap_ci_csv": str(ci_csv.name),
            "pairwise_csv": str(pairwise_csv.name),
            "stratified_csv": str(strat_csv.name),
            "seed_variability_csv": str(seed_csv.name),
        },
        "bootstrap_ci": ci_rows,
        "pairwise_differences": pairwise_rows,
        "stratified_margin_vs_pmax": strat_rows,
        "seed_variability_summary": seed_var_rows,
    }
    if research_seeds:
        results["research_seeds"] = research_seeds
        dump_json(out_dir / "research_seeds.json", research_seeds)

    dump_json(out_dir / "results.json", results)

    elapsed = time.time() - start
    safe_print(f"wrote outputs to {out_dir}")
    safe_print(f"elapsed_seconds={elapsed:.2f}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        safe_print(f"ERROR: {exc}")
        raise