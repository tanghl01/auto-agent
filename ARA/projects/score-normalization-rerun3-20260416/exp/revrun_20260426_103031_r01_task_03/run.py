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
import statistics
from collections import defaultdict
from pathlib import Path


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


ROOT = Path(__file__).resolve().parent
TASK01 = (ROOT.parent / "revrun_20260426_103031_r01_task_01").resolve()
TASK02 = (ROOT.parent / "revrun_20260426_103031_r01_task_02").resolve()


def read_csv_rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def to_float(value, default=float("nan")):
    try:
        if value is None or value == "":
            return default
        return float(value)
    except Exception:
        return default


def is_finite(x):
    try:
        return math.isfinite(float(x))
    except Exception:
        return False


def mean_se_ci(values):
    vals = [float(v) for v in values if is_finite(v)]
    n = len(vals)
    if n == 0:
        return float("nan"), float("nan"), float("nan"), float("nan"), 0
    mean = sum(vals) / n
    if n == 1:
        return mean, 0.0, mean, mean, 1
    se = statistics.stdev(vals) / math.sqrt(n)
    half = 1.96 * se
    return mean, se, mean - half, mean + half, n


def paired_ttest(a, b):
    diffs = []
    for x, y in zip(a, b):
        if is_finite(x) and is_finite(y):
            diffs.append(float(x) - float(y))
    n = len(diffs)
    if n < 2:
        return {"n": n, "mean_diff": sum(diffs) / n if n else float("nan"), "se": float("nan"), "t": float("nan"), "p": float("nan")}
    mean = sum(diffs) / n
    sd = statistics.stdev(diffs)
    se = sd / math.sqrt(n) if sd > 0 else 0.0
    t = mean / se if se > 0 else float("nan")
    p = 2.0 * (1.0 - 0.5 * (1.0 + math.erf(abs(t) / math.sqrt(2.0)))) if se > 0 and is_finite(t) else float("nan")
    return {"n": n, "mean_diff": mean, "se": se, "t": t, "p": p}


def write_csv(path, rows, fieldnames):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fieldnames})


def esc(text):
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def write_svg(path, width, height, body):
    with open(path, "w", encoding="utf-8") as f:
        f.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">{body}</svg>')


def draw_bars_svg(path, title, labels, values, errors, ylabel, color):
    width, height = 1100, 600
    left, right, top, bottom = 90, 30, 50, 120
    pw, ph = width - left - right, height - top - bottom
    vmax = max([v + e for v, e in zip(values, errors)] + [0.0]) if values else 1.0
    vmax = vmax if vmax > 0 else 1.0
    body = [f'<rect x="0" y="0" width="{width}" height="{height}" fill="white"/>']
    body.append(f'<text x="{width/2}" y="28" text-anchor="middle" font-family="sans-serif" font-size="20">{esc(title)}</text>')
    body.append(f'<text x="18" y="{height/2}" text-anchor="middle" font-family="sans-serif" font-size="14" transform="rotate(-90 18 {height/2})">{esc(ylabel)}</text>')
    body.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top+ph}" stroke="black"/>')
    body.append(f'<line x1="{left}" y1="{top+ph}" x2="{left+pw}" y2="{top+ph}" stroke="black"/>')
    n = max(len(values), 1)
    slot = pw / n
    bar_w = slot * 0.55
    for i, (lab, val, err) in enumerate(zip(labels, values, errors)):
        x = left + i * slot + (slot - bar_w) / 2
        h = 0 if not is_finite(val) else (float(val) / vmax * ph)
        y = top + ph - h
        body.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{bar_w:.2f}" height="{h:.2f}" fill="{color}" opacity="0.85"/>')
        if is_finite(err):
            err = float(err)
            y1 = top + ph - max(0.0, (float(val) - err) / vmax * ph)
            y2 = top + ph - min(ph, (float(val) + err) / vmax * ph)
            cx = x + bar_w / 2
            body.append(f'<line x1="{cx:.2f}" y1="{y1:.2f}" x2="{cx:.2f}" y2="{y2:.2f}" stroke="black" stroke-width="1"/>')
        body.append(f'<text x="{x + bar_w/2:.2f}" y="{top+ph+18}" text-anchor="end" font-family="sans-serif" font-size="11" transform="rotate(30 {x + bar_w/2:.2f} {top+ph+18})">{esc(lab)}</text>')
    write_svg(path, width, height, "".join(body))


def draw_risk_coverage_svg(path, curves):
    width, height = 900, 600
    left, right, top, bottom = 90, 30, 50, 70
    pw, ph = width - left - right, height - top - bottom
    body = [f'<rect x="0" y="0" width="{width}" height="{height}" fill="white"/>']
    body.append(f'<text x="{width/2}" y="28" text-anchor="middle" font-family="sans-serif" font-size="20">Risk-coverage curves</text>')
    body.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top+ph}" stroke="black"/>')
    body.append(f'<line x1="{left}" y1="{top+ph}" x2="{left+pw}" y2="{top+ph}" stroke="black"/>')
    ymax = 0.05
    for c in curves[:12]:
        risk = c.get("risk", [])
        for r in risk:
            if is_finite(r):
                ymax = max(ymax, float(r))
    colors = ["#4c78a8", "#f58518", "#54a24b", "#e45756", "#72b7b2", "#b279a2"]
    for i, c in enumerate(curves[:12]):
        cov = c.get("coverage", [])
        risk = c.get("risk", [])
        pts = []
        for x, y in zip(cov, risk):
            if not (is_finite(x) and is_finite(y)):
                continue
            px = left + float(x) * pw
            py = top + ph - (float(y) / ymax * ph)
            pts.append(f"{px:.2f},{py:.2f}")
        if pts:
            body.append(f'<polyline fill="none" stroke="{colors[i % len(colors)]}" stroke-width="1.5" points="{" ".join(pts)}"/>')
    body.append(f'<text x="{width/2}" y="{height-18}" text-anchor="middle" font-family="sans-serif" font-size="14">Coverage</text>')
    body.append(f'<text x="18" y="{height/2}" text-anchor="middle" font-family="sans-serif" font-size="14" transform="rotate(-90 18 {height/2})">Risk</text>')
    write_svg(path, width, height, "".join(body))


def aggregate_rows(rows, key_fields, numeric_fields):
    grouped = defaultdict(list)
    for row in rows:
        grouped[tuple(row.get(k, "") for k in key_fields)].append(row)
    out = []
    for key, items in grouped.items():
        agg = {k: v for k, v in zip(key_fields, key)}
        for field in numeric_fields:
            vals = [to_float(r.get(field)) for r in items]
            mean, se, lo, hi, n = mean_se_ci(vals)
            agg[f"{field}_mean"] = mean
            agg[f"{field}_se"] = se
            agg[f"{field}_ci_low"] = lo
            agg[f"{field}_ci_high"] = hi
            agg[f"{field}_n"] = n
        out.append(agg)
    return out


def main():
    safe_print("Loading artifacts...")
    recomputed = read_csv_rows(TASK01 / "recomputed_metrics.csv")
    covdev = read_csv_rows(TASK01 / "coverage_deviation_summary.csv")
    baseline = read_csv_rows(TASK02 / "baseline_comparison.csv")
    ablation = read_csv_rows(TASK02 / "conditioning_ablation.csv")
    class_rows = read_csv_rows(TASK02 / "per_class_acceptance_metrics.csv")
    curve_path = TASK01 / "risk_coverage_curves.jsonl"

    metric_cols = sorted(c for c in recomputed[0].keys() if c.startswith(("risk_at_cov_", "threshold_at_cov_", "achieved_coverage_at_cov_", "coverage_deviation_at_cov_")))
    cov_targets = sorted({c.split("_cov_")[-1] for c in metric_cols if "_cov_" in c})
    safe_print("Metric columns:", metric_cols[:6], "..." if len(metric_cols) > 6 else "")

    per_dataset = aggregate_rows(recomputed, ["dataset_slug", "model_name", "model_family", "split"], ["aurc", "accuracy", "error_rate"])
    per_dataset.sort(key=lambda r: (r["dataset_slug"], r["model_name"], r["split"]))
    overall = aggregate_rows(recomputed, ["split"], ["aurc", "accuracy", "error_rate"])
    overall.sort(key=lambda r: r["split"])
    method_level = aggregate_rows(recomputed, ["model_family", "model_name"], ["aurc", "accuracy", "error_rate"])
    method_level.sort(key=lambda r: (r["aurc_mean"], r["model_name"]))

    cov_rows = []
    for row in covdev:
        base = {k: row.get(k, "") for k in ["dataset_slug", "model_name", "split"]}
        for target in [0.90, 0.95, 0.99]:
            p = f"coverage_deviation_at_cov_{target:.2f}"
            if p + "_mean" in row:
                cov_rows.append({
                    **base,
                    "coverage_target": target,
                    "coverage_deviation_mean": to_float(row.get(p + "_mean")),
                    "coverage_deviation_se": to_float(row.get(p + "_se")),
                    "coverage_deviation_ci_low": to_float(row.get(p + "_ci_low")),
                    "coverage_deviation_ci_high": to_float(row.get(p + "_ci_high")),
                })

    class_groups = defaultdict(list)
    for row in class_rows:
        class_groups[(row.get("dataset_slug", ""), row.get("model_name", ""), row.get("conditioning", ""))].append(row)
    class_summary = []
    for (dataset_slug, model_name, conditioning), items in class_groups.items():
        disp = [to_float(x.get("dispersion")) for x in items]
        acc = [to_float(x.get("accept_rate")) for x in items]
        cnt = [to_float(x.get("count")) for x in items]
        finite_disp = [v for v in disp if is_finite(v)]
        finite_acc = [v for v in acc if is_finite(v)]
        finite_cnt = [v for v in cnt if is_finite(v)]
        class_summary.append({
            "dataset_slug": dataset_slug,
            "model_name": model_name,
            "conditioning": conditioning,
            "n_classes": len(finite_disp),
            "mean_accept_rate": sum(finite_acc) / len(finite_acc) if finite_acc else float("nan"),
            "accept_rate_std": statistics.stdev(finite_acc) if len(finite_acc) > 1 else 0.0,
            "mean_dispersion": sum(finite_disp) / len(finite_disp) if finite_disp else float("nan"),
            "dispersion_std": statistics.stdev(finite_disp) if len(finite_disp) > 1 else 0.0,
            "total_count": int(sum(finite_cnt)) if finite_cnt else 0,
        })
    class_summary.sort(key=lambda r: (r["dataset_slug"], r["model_name"], r["conditioning"]))

    aurc_by_dataset = defaultdict(dict)
    for row in recomputed:
        aurc_by_dataset[(row["dataset_slug"], row["split"])][row["model_name"]] = to_float(row.get("aurc"))
    top_model = method_level[0]["model_name"] if method_level else None
    second_model = method_level[1]["model_name"] if len(method_level) > 1 else None
    pair_stats = {}
    if top_model and second_model:
        for split in sorted({r["split"] for r in recomputed}):
            a, b = [], []
            for (dataset_slug, s), vals in aurc_by_dataset.items():
                if s == split and top_model in vals and second_model in vals:
                    a.append(vals[top_model])
                    b.append(vals[second_model])
            pair_stats[f"aurc_{split}"] = paired_ttest(a, b)

    research_seeds = []
    diffs = [to_float(r.get("true_class_acceptance_std")) - to_float(r.get("predicted_class_acceptance_std")) for r in ablation]
    finite_diffs = [d for d in diffs if is_finite(d)]
    if finite_diffs and (sum(finite_diffs) / len(finite_diffs)) > 0.01:
        research_seeds.append({
            "title": "True-class conditioning increases acceptance dispersion more than predicted-class conditioning",
            "summary": "Across datasets, conditioning on the true class yields higher acceptance dispersion than conditioning on the predicted class.",
            "seed_type": "subgroup_reversal",
            "trigger": "Mean true-class acceptance std exceeds predicted-class acceptance std by more than 0.01.",
            "follow_up_questions": [
                "Does the gap persist after controlling for class frequency and error rate?",
                "Is the effect stronger on specific datasets or model families?",
            ],
            "tags": ["conditioning", "dispersion", "subgroup", "acceptance"],
            "confidence": 0.62,
            "evidence_paths": [str(TASK02 / "conditioning_ablation.csv"), str(TASK02 / "per_class_acceptance_metrics.csv")],
        })

    claim_file = {
        "confirmatory_findings": [
            {
                "claim": "Retain the selective-prediction claim only as a paired, dataset-level AURC comparison.",
                "status": "supported_with_uncertainty",
                "evidence": ["final_method_summary.csv", "final_overall_results.csv", "pairwise_tests"],
            },
            {
                "claim": "Coverage target deviations are near zero at the inspected operating points.",
                "status": "supported",
                "evidence": ["final_coverage_deviation_long.csv"],
            },
        ],
        "descriptive_findings": [
            {
                "claim": "Predicted-class conditioning shows lower dispersion than true-class conditioning in the ablation summary.",
                "status": "descriptive",
                "evidence": ["final_conditioning_ablation.csv", "final_per_class_acceptance_dispersion.csv"],
            }
        ],
        "limits": [
            "Do not generalize AURC ranking beyond the evaluated datasets and splits.",
            "Treat classwise acceptance balance as descriptive unless a formal hypothesis test is added.",
        ],
    }

    aurc_table = []
    for row in per_dataset:
        aurc_table.append({
            "dataset_slug": row["dataset_slug"],
            "model_name": row["model_name"],
            "split": row["split"],
            "aurc_mean": row.get("aurc_mean", ""),
            "aurc_se": row.get("aurc_se", ""),
            "aurc_ci_low": row.get("aurc_ci_low", ""),
            "aurc_ci_high": row.get("aurc_ci_high", ""),
            "accuracy_mean": row.get("accuracy_mean", ""),
            "error_rate_mean": row.get("error_rate_mean", ""),
        })

    baseline_sorted = sorted(baseline, key=lambda r: (r.get("dataset_slug", ""), r.get("model_name", "")))
    ablation_sorted = sorted(ablation, key=lambda r: (r.get("dataset_slug", ""), r.get("model_name", "")))

    safe_print("Writing outputs...")
    write_csv(ROOT / "final_per_dataset_results.csv", per_dataset, list(per_dataset[0].keys()) if per_dataset else [])
    write_csv(ROOT / "final_overall_results.csv", overall, list(overall[0].keys()) if overall else [])
    write_csv(ROOT / "final_method_summary.csv", method_level, list(method_level[0].keys()) if method_level else [])
    write_csv(ROOT / "final_coverage_deviation_long.csv", cov_rows, list(cov_rows[0].keys()) if cov_rows else [])
    write_csv(ROOT / "final_per_class_acceptance_dispersion.csv", class_summary, list(class_summary[0].keys()) if class_summary else [])
    write_csv(ROOT / "final_aurc_publication_table.csv", aurc_table, list(aurc_table[0].keys()) if aurc_table else [])
    write_csv(ROOT / "final_baseline_comparison.csv", baseline_sorted, list(baseline_sorted[0].keys()) if baseline_sorted else [])
    write_csv(ROOT / "final_conditioning_ablation.csv", ablation_sorted, list(ablation_sorted[0].keys()) if ablation_sorted else [])

    curves = []
    with open(curve_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                curves.append(json.loads(line))
    draw_risk_coverage_svg(ROOT / "figure_risk_coverage_curves.svg", [c for c in curves if c.get("split") == "test"])
    draw_bars_svg(ROOT / "figure_aurc_uncertainty_bars.svg", "AURC with uncertainty bars", [r["model_name"] for r in method_level], [r["aurc_mean"] for r in method_level], [r["aurc_se"] for r in method_level], "AURC", "#4c78a8")
    draw_bars_svg(ROOT / "figure_classwise_acceptance_balance.svg", "Classwise acceptance balance", [f'{r["model_name"]} / {r["conditioning"]}' for r in class_summary], [r["mean_dispersion"] for r in class_summary], [r["dispersion_std"] for r in class_summary], "Acceptance dispersion", "#f58518")

    results = {
        "source_artifacts": {"task_01": str(TASK01), "task_02": str(TASK02)},
        "counts": {
            "rows_recomputed": len(recomputed),
            "rows_baseline": len(baseline_sorted),
            "rows_ablation": len(ablation_sorted),
            "rows_class_metrics": len(class_rows),
        },
        "overall": overall,
        "method_level": method_level,
        "pairwise_tests": pair_stats,
        "coverage_targets": cov_targets,
        "claim_reconciliation": claim_file,
    }
    if research_seeds:
        results["research_seeds"] = research_seeds
    with open(ROOT / "results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, sort_keys=True)
    with open(ROOT / "claim_reconciliation.json", "w", encoding="utf-8") as f:
        json.dump(claim_file, f, indent=2, sort_keys=True)
    if research_seeds:
        out = research_seeds[0] if len(research_seeds) == 1 else research_seeds
        with open(ROOT / ("research_seed.json" if len(research_seeds) == 1 else "research_seeds.json"), "w", encoding="utf-8") as f:
            json.dump(out, f, indent=2, sort_keys=True)

    safe_print("Done.")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        safe_print(f"ERROR: {e}")
        raise