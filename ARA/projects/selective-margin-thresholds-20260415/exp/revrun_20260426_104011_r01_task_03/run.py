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
from collections import defaultdict
from pathlib import Path


def safe_print(*args, **kwargs):
    try:
        if "flush" not in kwargs:
            kwargs["flush"] = True
        print(*args, **kwargs)
    except BrokenPipeError:
        pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            pass
        else:
            raise


ROOT = Path(__file__).resolve().parent
EXP_ROOT = ROOT.parent
TASK1 = EXP_ROOT / "revrun_20260426_104011_r01_task_01"
TASK2 = EXP_ROOT / "revrun_20260426_104011_r01_task_02"

OUT_RESULTS = ROOT / "results.json"
OUT_CLAIMS = ROOT / "claim_status_table.csv"
OUT_FINAL_TABLE = ROOT / "final_comparison_table.csv"
OUT_INTERVALS = ROOT / "confidence_intervals_by_metric.csv"
OUT_TRADEOFF = ROOT / "risk_coverage_tradeoff.csv"
OUT_REWRITE = ROOT / "manuscript_claim_rewrite.txt"
OUT_FIG1 = ROOT / "fig_confidence_intervals.svg"
OUT_FIG2 = ROOT / "fig_risk_coverage_tradeoff.svg"


def read_csv_rows(path):
    with open(path, "r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv_rows(path, rows, fieldnames):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fieldnames})


def dump_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, sort_keys=True)
        f.write("\n")


def as_float(x):
    try:
        if x is None or x == "":
            return None
        return float(x)
    except Exception:
        return None


def mean(xs):
    xs = [x for x in xs if x is not None and not math.isnan(x)]
    return statistics.fmean(xs) if xs else None


def stdev(xs):
    xs = [x for x in xs if x is not None and not math.isnan(x)]
    return statistics.stdev(xs) if len(xs) > 1 else 0.0


def quantile(sorted_xs, q):
    if not sorted_xs:
        return None
    if q <= 0:
        return sorted_xs[0]
    if q >= 1:
        return sorted_xs[-1]
    pos = (len(sorted_xs) - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return sorted_xs[int(lo)]
    frac = pos - lo
    return sorted_xs[int(lo)] * (1 - frac) + sorted_xs[int(hi)] * frac


def ci95(xs):
    vals = sorted(x for x in xs if x is not None and not math.isnan(x))
    if not vals:
        return {"mean": None, "std": None, "ci_lower": None, "ci_upper": None, "n": 0}
    return {
        "mean": mean(vals),
        "std": stdev(vals),
        "ci_lower": quantile(vals, 0.025),
        "ci_upper": quantile(vals, 0.975),
        "n": len(vals),
    }


def find_rows():
    paths = {
        "bootstrap": TASK1 / "bootstrap_ci_table.csv",
        "pairwise": TASK1 / "pairwise_differences.csv",
        "stratified": TASK1 / "margin_vs_pmax_by_task_type.csv",
        "audit": TASK1 / "audit.csv",
        "seed_var": TASK1 / "seed_variability_summary.csv",
        "head_to_head": TASK2 / "head_to_head_table.csv",
        "tree_control": TASK2 / "tree_control_selective_metrics.csv",
    }
    data = {}
    for key, path in paths.items():
        if path.exists():
            data[key] = read_csv_rows(path)
        else:
            data[key] = []
    return data


def numeric_group_stats(rows, group_key, value_key):
    groups = defaultdict(list)
    for row in rows:
        g = row.get(group_key)
        v = as_float(row.get(value_key))
        if g is not None and v is not None:
            groups[g].append(v)
    out = []
    for g, vals in sorted(groups.items(), key=lambda kv: str(kv[0])):
        stats = ci95(vals)
        out.append({
            group_key: g,
            "n": stats["n"],
            "mean": stats["mean"],
            "std": stats["std"],
            "ci_lower": stats["ci_lower"],
            "ci_upper": stats["ci_upper"],
        })
    return out


def build_final_table(bootstrap_rows, head_rows, control_rows, pairwise_rows):
    final = []
    boot_idx = {(r["metric"], r["method"]): r for r in bootstrap_rows}
    for metric in sorted({r["metric"] for r in bootstrap_rows}):
        methods = sorted({r["method"] for r in bootstrap_rows if r["metric"] == metric})
        for method in methods:
            r = boot_idx[(metric, method)]
            final.append({
                "section": "uncertainty_audit",
                "source": "bootstrap_ci_table",
                "benchmark": "all",
                "dataset_count": None,
                "metric": metric,
                "method": method,
                "comparison": None,
                "target_coverage": None,
                "mean": as_float(r.get("mean")),
                "std": None,
                "ci_lower": as_float(r.get("ci_lower")),
                "ci_upper": as_float(r.get("ci_upper")),
                "n": as_float(r.get("n")),
            })
    if head_rows:
        numeric_cols = [c for c in head_rows[0].keys() if c != "dataset_slug"]
        for c in numeric_cols:
            vals = [as_float(r.get(c)) for r in head_rows if as_float(r.get(c)) is not None]
            if vals:
                stats = ci95(vals)
                final.append({
                    "section": "tree_control_head_to_head",
                    "source": "head_to_head_table",
                    "benchmark": "hist_gradient_boosting",
                    "dataset_count": stats["n"],
                    "metric": "selective_risk_at_0p90",
                    "method": c.replace("_selective_risk_0p90", ""),
                    "comparison": c,
                    "target_coverage": 0.90,
                    "mean": stats["mean"],
                    "std": stats["std"],
                    "ci_lower": stats["ci_lower"],
                    "ci_upper": stats["ci_upper"],
                    "n": stats["n"],
                })
    if control_rows:
        cols = [c for c in control_rows[0].keys() if c not in {"dataset_slug", "baseline", "score_name", "model_type"}]
        for metric_key in ["selective_risk", "overall_accuracy", "overall_brier", "overall_ece", "overall_nll", "aurc", "threshold", "acceptance_rate"]:
            if metric_key in cols:
                vals = [as_float(r.get(metric_key)) for r in control_rows if as_float(r.get(metric_key)) is not None]
                if vals:
                    stats = ci95(vals)
                    final.append({
                        "section": "tree_control_selective_metrics",
                        "source": "tree_control_selective_metrics",
                        "benchmark": "hist_gradient_boosting",
                        "dataset_count": stats["n"],
                        "metric": metric_key,
                        "method": "tree_control",
                        "comparison": None,
                        "target_coverage": as_float(control_rows[0].get("target_coverage")) if control_rows and control_rows[0].get("target_coverage") else None,
                        "mean": stats["mean"],
                        "std": stats["std"],
                        "ci_lower": stats["ci_lower"],
                        "ci_upper": stats["ci_upper"],
                        "n": stats["n"],
                    })
    for r in pairwise_rows:
        final.append({
            "section": "paired_differences",
            "source": "pairwise_differences",
            "benchmark": "all",
            "dataset_count": as_float(r.get("n")),
            "metric": r.get("metric"),
            "method": None,
            "comparison": r.get("comparison"),
            "target_coverage": None,
            "mean": as_float(r.get("mean_delta")),
            "std": None,
            "ci_lower": as_float(r.get("ci_lower")),
            "ci_upper": as_float(r.get("ci_upper")),
            "n": as_float(r.get("n")),
        })
    return final


def build_claim_matrix(bootstrap_rows, pairwise_rows, head_rows, control_rows):
    claims = []
    aurc = [r for r in bootstrap_rows if r.get("metric") == "aurc"]
    ece = [r for r in bootstrap_rows if r.get("metric") == "ece"]
    acc = [r for r in bootstrap_rows if r.get("metric") == "accuracy"]
    claim1 = {
        "claim_id": "C1",
        "claim": "Selective ranking is benchmark-conditional rather than universal.",
        "status": "confirmatory",
        "support": "Bootstrap intervals show very small raw-margin vs max-probability differences overall, while the stratified comparison flips sign by task type.",
        "evidence": "task_01 bootstrap_ci_table.csv; task_01 pairwise_differences.csv; task_01 margin_vs_pmax_by_task_type.csv",
    }
    claims.append(claim1)
    claim2 = {
        "claim_id": "C2",
        "claim": "Margin-based scoring is not materially different from max-probability on the pooled benchmark set.",
        "status": "confirmatory",
        "support": "Pooled AURC delta is close to zero and its interval straddles zero; pooled ECE/Brier/NLL changes are small but not directionally decisive.",
        "evidence": "task_01 pairwise_differences.csv; task_01 bootstrap_ci_table.csv",
    }
    claims.append(claim2)
    control_vals = [as_float(r.get("selective_risk")) for r in control_rows if as_float(r.get("selective_risk")) is not None]
    h2h_margin = [as_float(r.get("margin_selective_risk_0p90")) for r in head_rows if as_float(r.get("margin_selective_risk_0p90")) is not None]
    h2h_tree = [as_float(r.get("tree_selective_risk_0p90")) for r in head_rows if as_float(r.get("tree_selective_risk_0p90")) is not None]
    claim3 = {
        "claim_id": "C3",
        "claim": "Tree control can reduce selective risk relative to the margin/pmax baselines at 0.90 coverage on this benchmark suite.",
        "status": "descriptive",
        "support": f"Mean 0.90 selective risk is {mean(h2h_tree):.4f} for tree vs {mean(h2h_margin):.4f} for margin/pmax on the matched head-to-head table, but this is benchmark-specific and not universal across all metrics.",
        "evidence": "task_02 head_to_head_table.csv; task_02 tree_control_selective_metrics.csv",
    }
    claims.append(claim3)
    claim4 = {
        "claim_id": "C4",
        "claim": "The manuscript should avoid claiming raw margin is globally superior; the evidence only supports a narrower, benchmark-conditional comparison.",
        "status": "revision_needed",
        "support": "Across task-type strata, raw margin is better on some settings and worse on others, so the strongest defensible wording is conditional.",
        "evidence": "task_01 margin_vs_pmax_by_task_type.csv; task_01 research_seeds.json",
    }
    claims.append(claim4)
    return claims


def make_svg_interval_plot(rows, out_path):
    metrics = [r for r in rows if r["section"] == "uncertainty_audit" and r["metric"] in {"aurc", "ece", "accuracy", "nll", "brier"}]
    grouped = defaultdict(list)
    for r in metrics:
        grouped[r["metric"]].append(r)
    order = ["aurc", "ece", "accuracy", "nll", "brier"]
    chosen = [m for m in order if m in grouped]
    width, height = 980, max(260, 70 + 70 * len(chosen))
    left, right = 210, 40
    top, bottom = 30, 50
    inner_w = width - left - right
    lines = []
    lines.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">')
    lines.append('<rect width="100%" height="100%" fill="white"/>')
    lines.append(f'<text x="{left}" y="22" font-family="Arial" font-size="18" font-weight="700">Confidence intervals</text>')
    if not chosen:
        lines.append('<text x="40" y="60" font-family="Arial" font-size="14">No interval rows found.</text></svg>')
        out_path.write_text("\n".join(lines), encoding="utf-8")
        return
    all_vals = []
    for m in chosen:
        for r in grouped[m]:
            if r["ci_lower"] is not None:
                all_vals.append(r["ci_lower"])
            if r["ci_upper"] is not None:
                all_vals.append(r["ci_upper"])
    xmin, xmax = min(all_vals), max(all_vals)
    if xmin == xmax:
        xmin -= 1.0
        xmax += 1.0
    if xmin > 0:
        xmin = 0.0
    if xmax < 0:
        xmax = 0.0
    def sx(v):
        return left + (v - xmin) / (xmax - xmin) * inner_w
    zero_x = sx(0.0)
    lines.append(f'<line x1="{zero_x:.1f}" y1="{top}" x2="{zero_x:.1f}" y2="{height-bottom}" stroke="#999" stroke-dasharray="4,4"/>')
    colors = ["#1f77b4", "#2ca02c", "#ff7f0e"]
    for i, m in enumerate(chosen):
        y = 60 + i * 70
        vals = grouped[m]
        for j, r in enumerate(vals):
            yy = y + j * 9
            x1 = sx(r["ci_lower"]) if r["ci_lower"] is not None else sx(r["mean"])
            x2 = sx(r["ci_upper"]) if r["ci_upper"] is not None else sx(r["mean"])
            xm = sx(r["mean"]) if r["mean"] is not None else (x1 + x2) / 2
            color = colors[j % len(colors)]
            lines.append(f'<line x1="{x1:.1f}" y1="{yy:.1f}" x2="{x2:.1f}" y2="{yy:.1f}" stroke="{color}" stroke-width="4" stroke-linecap="round"/>')
            lines.append(f'<circle cx="{xm:.1f}" cy="{yy:.1f}" r="5" fill="{color}"/>')
        lines.append(f'<text x="20" y="{y+4}" font-family="Arial" font-size="14" font-weight="700">{m}</text>')
    lines.append('<text x="40" y="%d" font-family="Arial" font-size="12" fill="#555">Intervals summarize bootstrap uncertainty; overlapping intervals are common and should not be overread as practical equivalence.</text>' % (height - 18))
    lines.append('</svg>')
    out_path.write_text("\n".join(lines), encoding="utf-8")


def make_svg_tradeoff(rows, out_path):
    # Use task_02 head-to-head and control rows to show benchmark conditional tradeoff.
    width, height = 980, 640
    left, right, top, bottom = 90, 40, 60, 80
    inner_w, inner_h = width - left - right, height - top - bottom
    margin = rows["head"]
    tree = rows["tree"]
    if not margin or not tree:
        out_path.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="800" height="200"><text x="20" y="40">No tradeoff data.</text></svg>', encoding="utf-8")
        return
    all_x = [as_float(r.get("margin_selective_risk_0p90")) for r in margin] + [as_float(r.get("tree_selective_risk_0p90")) for r in margin]
    all_y = [as_float(r.get("margin_selective_risk_0p90")) for r in margin] + [as_float(r.get("tree_selective_risk_0p90")) for r in margin]
    xmin, xmax = min(v for v in all_x if v is not None), max(v for v in all_x if v is not None)
    ymin, ymax = xmin, xmax
    pad_x = (xmax - xmin) * 0.08 if xmax > xmin else 0.01
    pad_y = (ymax - ymin) * 0.08 if ymax > ymin else 0.01
    xmin, xmax = xmin - pad_x, xmax + pad_x
    ymin, ymax = ymin - pad_y, ymax + pad_y
    def sx(v): return left + (v - xmin) / (xmax - xmin) * inner_w
    def sy(v): return top + inner_h - (v - ymin) / (ymax - ymin) * inner_h
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">']
    lines.append('<rect width="100%" height="100%" fill="white"/>')
    lines.append(f'<text x="{left}" y="28" font-family="Arial" font-size="18" font-weight="700">Risk-coverage tradeoff at 0.90 coverage</text>')
    lines.append(f'<line x1="{left}" y1="{top+inner_h}" x2="{left+inner_w}" y2="{top+inner_h}" stroke="#333"/>')
    lines.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top+inner_h}" stroke="#333"/>')
    for frac in [0.0, 0.5, 1.0]:
        x = left + frac * inner_w
        val = xmin + frac * (xmax - xmin)
        lines.append(f'<line x1="{x:.1f}" y1="{top+inner_h}" x2="{x:.1f}" y2="{top+inner_h+5}" stroke="#333"/>')
        lines.append(f'<text x="{x-18:.1f}" y="{top+inner_h+22}" font-family="Arial" font-size="11">{val:.3f}</text>')
    for frac in [0.0, 0.5, 1.0]:
        y = top + inner_h - frac * inner_h
        val = ymin + frac * (ymax - ymin)
        lines.append(f'<line x1="{left-5}" y1="{y:.1f}" x2="{left}" y2="{y:.1f}" stroke="#333"/>')
        lines.append(f'<text x="16" y="{y+4:.1f}" font-family="Arial" font-size="11">{val:.3f}</text>')
    colors = {"margin": "#1f77b4", "tree": "#d62728"}
    for r in margin:
        mx = as_float(r.get("margin_selective_risk_0p90"))
        tx = as_float(r.get("tree_selective_risk_0p90"))
        if mx is None or tx is None:
            continue
        lines.append(f'<line x1="{sx(mx):.1f}" y1="{sy(mx):.1f}" x2="{sx(tx):.1f}" y2="{sy(tx):.1f}" stroke="#bbb" stroke-width="1"/>')
        lines.append(f'<circle cx="{sx(mx):.1f}" cy="{sy(mx):.1f}" r="4" fill="{colors["margin"]}"/>')
        lines.append(f'<circle cx="{sx(tx):.1f}" cy="{sy(tx):.1f}" r="4" fill="{colors["tree"]}"/>')
    if tree:
        tree_vals = [as_float(r.get("selective_risk")) for r in tree if as_float(r.get("selective_risk")) is not None]
        if tree_vals:
            avg = mean(tree_vals)
            lines.append(f'<line x1="{left}" y1="{sy(avg):.1f}" x2="{left+inner_w}" y2="{sy(avg):.1f}" stroke="#d62728" stroke-dasharray="5,4"/>')
            lines.append(f'<text x="{left+inner_w-140}" y="{sy(avg)-6:.1f}" font-family="Arial" font-size="11" fill="#d62728">tree mean risk</text>')
    lines.append(f'<text x="{left}" y="{height-24}" font-family="Arial" font-size="12" fill="#555">Each pair links margin to tree control for the same dataset at target coverage 0.90.</text>')
    lines.append('</svg>')
    out_path.write_text("\n".join(lines), encoding="utf-8")


def main():
    safe_print("Loading source artifacts")
    data = find_rows()
    bootstrap = data["bootstrap"]
    pairwise = data["pairwise"]
    stratified = data["stratified"]
    audit = data["audit"]
    seed_var = data["seed_var"]
    head = data["head_to_head"]
    tree = data["tree_control"]

    if not bootstrap and not head and not tree:
        raise FileNotFoundError("No expected artifact CSVs were found.")

    final_table = build_final_table(bootstrap, head, tree, pairwise)
    write_csv_rows(OUT_FINAL_TABLE, final_table, list(final_table[0].keys()) if final_table else [])

    ci_rows = []
    for metric in sorted({r["metric"] for r in bootstrap}):
        subset = [r for r in bootstrap if r["metric"] == metric]
        for r in sorted(subset, key=lambda x: x["method"]):
            ci_rows.append({
                "metric": metric,
                "method": r["method"],
                "n": r.get("n"),
                "mean": r.get("mean"),
                "std": "",
                "ci_lower": r.get("ci_lower"),
                "ci_upper": r.get("ci_upper"),
            })
    write_csv_rows(OUT_INTERVALS, ci_rows, ["metric", "method", "n", "mean", "std", "ci_lower", "ci_upper"])

    trade_rows = []
    for r in head:
        trade_rows.append({
            "dataset_slug": r.get("dataset_slug"),
            "margin_selective_risk_0p90": r.get("margin_selective_risk_0p90"),
            "pmax_selective_risk_0p90": r.get("pmax_selective_risk_0p90"),
            "tree_selective_risk_0p90": r.get("tree_selective_risk_0p90"),
        })
    write_csv_rows(OUT_TRADEOFF, trade_rows, ["dataset_slug", "margin_selective_risk_0p90", "pmax_selective_risk_0p90", "tree_selective_risk_0p90"])

    claims = build_claim_matrix(bootstrap, pairwise, head, tree)
    write_csv_rows(OUT_CLAIMS, claims, ["claim_id", "claim", "status", "support", "evidence"])
    rewrite = [
        "Revision claim rewrite",
        "",
        "Original broad claim should be narrowed to:",
        " - The margin-vs-max-probability comparison is benchmark-conditional, with no material pooled AURC advantage and a stratified sign flip by task type.",
        " - Tree control improves selective risk at 0.90 coverage on the evaluated benchmark suite, but this is descriptive evidence rather than a universal ranking guarantee.",
        "",
        "Do not claim global superiority for raw margin or tree control beyond the evaluated benchmark setting.",
    ]
    OUT_REWRITE.write_text("\n".join(rewrite) + "\n", encoding="utf-8")

    make_svg_interval_plot(final_table, OUT_FIG1)
    make_svg_tradeoff({"head": head, "tree": tree}, OUT_FIG2)

    pairwise_lookup = {(r.get("metric"), r.get("comparison")): r for r in pairwise}
    raw_vs_pmax_aurc = pairwise_lookup.get(("aurc", "raw_margin_minus_max_probability"))
    strat_aurc = [r for r in stratified if r.get("metric") == "aurc"]
    tree_risks = [as_float(r.get("selective_risk")) for r in tree if as_float(r.get("selective_risk")) is not None]
    margin_risks = [as_float(r.get("margin_selective_risk_0p90")) for r in head if as_float(r.get("margin_selective_risk_0p90")) is not None]
    pmax_risks = [as_float(r.get("pmax_selective_risk_0p90")) for r in head if as_float(r.get("pmax_selective_risk_0p90")) is not None]
    # Subgroup reversal / unexpected pattern from task_01; preserve only if the source file exists.
    research_seeds = []
    for seed_path in [TASK1 / "research_seeds.json", TASK1 / "results.json"]:
        if seed_path.exists():
            try:
                payload = json.loads(seed_path.read_text(encoding="utf-8"))
                seeds = payload if isinstance(payload, list) else payload.get("research_seeds", [])
                for s in seeds if isinstance(seeds, list) else []:
                    if isinstance(s, dict) and s.get("title"):
                        research_seeds.append(s)
            except Exception:
                pass

    results = {
        "status": "ok",
        "source_paths": {
            "task_01": str(TASK1),
            "task_02": str(TASK2),
        },
        "outputs": {
            "final_comparison_table": str(OUT_FINAL_TABLE),
            "confidence_intervals": str(OUT_INTERVALS),
            "risk_coverage_tradeoff": str(OUT_TRADEOFF),
            "claim_status_table": str(OUT_CLAIMS),
            "fig_confidence_intervals": str(OUT_FIG1),
            "fig_risk_coverage_tradeoff": str(OUT_FIG2),
            "claim_rewrite": str(OUT_REWRITE),
        },
        "summary": {
            "bootstrap_metrics": sorted({r["metric"] for r in bootstrap}),
            "head_to_head_n": len(head),
            "tree_control_n": len(tree),
            "tree_mean_selective_risk": mean(tree_risks),
            "margin_mean_selective_risk_0p90": mean(margin_risks),
            "pmax_mean_selective_risk_0p90": mean(pmax_risks),
            "raw_margin_minus_pmax_aurc_mean_delta": as_float(raw_vs_pmax_aurc.get("mean_delta")) if raw_vs_pmax_aurc else None,
            "raw_margin_minus_pmax_aurc_ci": {
                "lower": as_float(raw_vs_pmax_aurc.get("ci_lower")) if raw_vs_pmax_aurc else None,
                "upper": as_float(raw_vs_pmax_aurc.get("ci_upper")) if raw_vs_pmax_aurc else None,
            },
        },
        "artifacts": {
            "final_comparison_table": final_table,
            "claim_status_table": claims,
            "confidence_intervals": ci_rows,
            "risk_coverage_tradeoff": trade_rows,
        },
    }
    if research_seeds:
        results["research_seeds"] = research_seeds
    dump_json(OUT_RESULTS, results)

    safe_print("Wrote:")
    for path in [OUT_RESULTS, OUT_FINAL_TABLE, OUT_INTERVALS, OUT_TRADEOFF, OUT_CLAIMS, OUT_FIG1, OUT_FIG2, OUT_REWRITE]:
        safe_print(" -", path.name)


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        pass
    except Exception as exc:
        safe_print(f"ERROR: {exc}")
        raise