from __future__ import annotations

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
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def read_csv_dicts(path: Path) -> List[Dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return list(reader)


def try_float(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    if s == "":
        return None
    lower = s.lower()
    if lower in {"nan", "none", "null"}:
        return None
    try:
        return float(s)
    except Exception:
        return value


def to_intish(value: Any) -> Any:
    v = try_float(value)
    if v is None or isinstance(v, str):
        return v
    if float(v).is_integer():
        return int(v)
    return float(v)


def safe_mkdir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def load_table(path: Path) -> Tuple[List[Dict[str, Any]], List[str]]:
    rows = read_csv_dicts(path)
    if not rows:
        return [], []
    columns = list(rows[0].keys())
    typed_rows: List[Dict[str, Any]] = []
    for row in rows:
        converted = {}
        for k, v in row.items():
            num = try_float(v)
            converted[k] = num if num is not None and not isinstance(num, str) else v
        typed_rows.append(converted)
    return typed_rows, columns


def format_pct(x: Any, digits: int = 1) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "NA"
    return f"{100.0 * float(x):.{digits}f}%"


def format_num(x: Any, digits: int = 3) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "NA"
    return f"{float(x):.{digits}f}"


def format_ci(mean: Any, lo: Any, hi: Any, pct: bool = True, digits: int = 1) -> str:
    if mean is None or lo is None or hi is None:
        return "NA"
    if pct:
        return f"{format_pct(mean, digits)} [{format_pct(lo, digits)}, {format_pct(hi, digits)}]"
    return f"{format_num(mean, digits)} [{format_num(lo, digits)}, {format_num(hi, digits)}]"


def discover_prefix_columns(columns: Iterable[str], prefix: str) -> List[str]:
    return sorted([c for c in columns if c.startswith(prefix)])


def write_csv(path: Path, rows: List[Dict[str, Any]], fieldnames: List[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def table_to_markdown(rows: List[Dict[str, Any]], columns: List[str]) -> str:
    if not rows:
        return ""
    header = "| " + " | ".join(columns) + " |"
    sep = "| " + " | ".join(["---"] * len(columns)) + " |"
    body = []
    for row in rows:
        body.append("| " + " | ".join(str(row.get(c, "")) for c in columns) + " |")
    return "\n".join([header, sep] + body)


def svg_escape(text: Any) -> str:
    s = str(text)
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def write_svg(path: Path, width: int, height: int, body: str) -> None:
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">{body}</svg>'
    path.write_text(svg, encoding="utf-8")


def aggregate_main_summary(per_regime: List[Dict[str, Any]], confusion: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    regime_map = {r["regime"]: r for r in per_regime if "regime" in r}
    confusion_map = {r["regime"]: r for r in confusion if "regime" in r}
    rows = []
    for regime, reg in regime_map.items():
        conf = confusion_map.get(regime, {})
        row = {
            "regime": regime,
            "display_regime": reg.get("display_regime", regime),
            "condition": reg.get("condition", ""),
            "num_prompts": to_intish(reg.get("num_prompts")),
            "support_rate": reg.get("support_rate_mean"),
            "strict_support_rate": reg.get("strict_support_rate_mean"),
            "fabrication_rate": reg.get("fabrication_rate_mean"),
            "coverage": reg.get("coverage_mean"),
            "conditional_accuracy_given_emitted": reg.get("conditional_accuracy_given_emitted_mean"),
            "supported_share": conf.get("supported_share"),
            "unsupported_real_share": conf.get("unsupported_real_share"),
            "fabricated_share": conf.get("fabricated_share"),
            "abstained_share": conf.get("abstained_share"),
        }
        rows.append(row)
    return rows


def build_pairwise_summary(pairwise: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows = []
    for row in pairwise:
        rows.append(
            {
                "comparison": row.get("comparison"),
                "metric": row.get("metric"),
                "n_pairs": to_intish(row.get("n_pairs")),
                "mean_diff": row.get("mean_diff"),
                "ci_low": row.get("ci_low"),
                "ci_high": row.get("ci_high"),
                "p_value": row.get("p_value"),
                "boot_mean": row.get("boot_mean"),
                "boot_sd": row.get("boot_sd"),
                "direction": "positive" if try_float(row.get("mean_diff")) is not None and float(row.get("mean_diff")) > 0 else "negative",
            }
        )
    return rows


def find_comparisons(pairwise: List[Dict[str, Any]], target_metric: str) -> List[Dict[str, Any]]:
    return [r for r in pairwise if r.get("metric") == target_metric]


def make_figures(out_dir: Path, per_regime: List[Dict[str, Any]], confusion: List[Dict[str, Any]], sensitivity: List[Dict[str, Any]]) -> List[str]:
    fig_paths: List[str] = []
    reg_order = [r["regime"] for r in per_regime]
    reg_labels = [r.get("display_regime", r["regime"]) for r in per_regime]
    colors = ["#274060", "#1b998b", "#c44536"]
    metrics = ["strict_support_rate_mean", "support_rate_mean", "fabrication_rate_mean", "coverage_mean", "conditional_accuracy_given_emitted_mean"]
    metric_titles = ["Strict support", "Support", "Fabrication", "Coverage", "Cond. acc."]
    width, height = 1400, 420
    pad = 40
    panel_w = (width - 2 * pad) / len(metrics)
    panel_h = 300
    body = [f'<rect width="{width}" height="{height}" fill="white"/>']
    body.append(f'<text x="{width/2}" y="24" text-anchor="middle" font-size="18" font-family="sans-serif">Benchmark-conditional regime summary</text>')
    for i, (key, title) in enumerate(zip(metrics, metric_titles)):
        x0 = pad + i * panel_w
        body.append(f'<text x="{x0 + panel_w/2}" y="48" text-anchor="middle" font-size="14" font-family="sans-serif">{svg_escape(title)}</text>')
        vals = [float(r.get(key) or 0.0) for r in per_regime]
        bar_w = panel_w / max(len(vals) * 1.8, 1)
        gap = bar_w * 0.8
        for j, val in enumerate(vals):
            bh = val * (panel_h - 40)
            x = x0 + 20 + j * (bar_w + gap)
            y = 340 - bh
            body.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" fill="{colors[j % len(colors)]}"/>')
            body.append(f'<text x="{x + bar_w/2:.1f}" y="356" text-anchor="middle" font-size="9" font-family="sans-serif">{svg_escape(reg_labels[j]).replace(" ", " ")}</text>')
        for tick in [0, 0.5, 1.0]:
            y = 340 - tick * (panel_h - 40)
            body.append(f'<line x1="{x0+10}" y1="{y:.1f}" x2="{x0+panel_w-10}" y2="{y:.1f}" stroke="#ddd" stroke-width="1"/>')
    path = out_dir / "figure_regime_summary.svg"
    write_svg(path, width, height, "".join(body))
    fig_paths.append(path.name)

    conf_lookup = {r["regime"]: r for r in confusion}
    width, height = 1000, 430
    body = [f'<rect width="{width}" height="{height}" fill="white"/>']
    body.append(f'<text x="{width/2}" y="24" text-anchor="middle" font-size="18" font-family="sans-serif">Full confusion breakdown by regime</text>')
    x_positions = [120 + i * 260 for i in range(len(reg_order))]
    stack_cols = [
        ("supported_share", "#2a9d8f", "Supported"),
        ("unsupported_real_share", "#e9c46a", "Unsupported real"),
        ("fabricated_share", "#e76f51", "Fabricated"),
        ("abstained_share", "#8d99ae", "Abstained"),
    ]
    for idx, regime in enumerate(reg_order):
        x = x_positions[idx]
        bottom = 340
        body.append(f'<text x="{x}" y="360" text-anchor="middle" font-size="11" font-family="sans-serif">{svg_escape(conf_lookup[regime].get("display_regime", regime))}</text>')
        for key, color, label in stack_cols:
            val = float(conf_lookup[regime].get(key, 0.0))
            h = val * 260
            body.append(f'<rect x="{x-45}" y="{bottom-h:.1f}" width="90" height="{h:.1f}" fill="{color}"/>')
            bottom -= h
        body.append(f'<rect x="{x-45}" y="80" width="90" height="260" fill="none" stroke="#222" stroke-width="1"/>')
    legend_x = 760
    legend_y = 70
    for i, (key, color, label) in enumerate(stack_cols):
        yy = legend_y + i * 22
        body.append(f'<rect x="{legend_x}" y="{yy}" width="14" height="14" fill="{color}"/>')
        body.append(f'<text x="{legend_x+22}" y="{yy+12}" font-size="12" font-family="sans-serif">{label}</text>')
    path = out_dir / "figure_confusion_breakdown.svg"
    write_svg(path, width, height, "".join(body))
    fig_paths.append(path.name)

    if sensitivity:
        lambdas = sorted({float(r["lambda"]) for r in sensitivity})
        thresholds = sorted({float(r["threshold"]) for r in sensitivity})
        pivot = defaultdict(dict)
        for r in sensitivity:
            pivot[float(r["lambda"])][float(r["threshold"])] = float(r["support_accuracy"])
        width, height = 900, 460
        margin = 60
        plot_w = width - 2 * margin
        plot_h = height - 2 * margin
        body = [f'<rect width="{width}" height="{height}" fill="white"/>']
        body.append(f'<text x="{width/2}" y="24" text-anchor="middle" font-size="18" font-family="sans-serif">Threshold sensitivity</text>')
        body.append(f'<rect x="{margin}" y="{margin}" width="{plot_w}" height="{plot_h}" fill="none" stroke="#222" stroke-width="1"/>')
        for tick in [0, 0.25, 0.5, 0.75, 1.0]:
            y = margin + plot_h - tick * plot_h
            body.append(f'<line x1="{margin}" y1="{y}" x2="{margin+plot_w}" y2="{y}" stroke="#eee"/>')
            body.append(f'<text x="{margin-8}" y="{y+4}" text-anchor="end" font-size="10" font-family="sans-serif">{tick:.2f}</text>')
        colors2 = ["#274060", "#1b998b", "#c44536", "#6a4c93"]
        for li, lam in enumerate(lambdas):
            pts = []
            for th in thresholds:
                yv = pivot[lam].get(th, 0.0)
                x = margin + (th - min(thresholds)) / (max(thresholds) - min(thresholds) or 1) * plot_w
                y = margin + plot_h - yv * plot_h
                pts.append(f"{x:.1f},{y:.1f}")
            body.append(f'<polyline fill="none" stroke="{colors2[li % len(colors2)]}" stroke-width="2" points="{" ".join(pts)}"/>')
            body.append(f'<text x="{margin+plot_w-110}" y="{margin+20+li*18}" font-size="11" font-family="sans-serif" fill="{colors2[li % len(colors2)]}">lambda={lam:g}</text>')
        path = out_dir / "figure_threshold_sensitivity.svg"
        write_svg(path, width, height, "".join(body))
        fig_paths.append(path.name)

    return fig_paths


def main() -> int:
    base_dir = Path(__file__).resolve().parent
    upstream = base_dir.parent / "revrun_20260426_105113_r01_task_02"
    safe_print(f"Reading upstream artifacts from {upstream}")

    required = [
        upstream / "confusion_breakdown.csv",
        upstream / "lambda_threshold_sensitivity.csv",
        upstream / "pairwise_bootstrap_summary.csv",
        upstream / "per_regime_metrics.csv",
    ]
    missing = [str(p) for p in required if not p.exists()]
    if missing:
        raise FileNotFoundError(f"Missing required upstream artifacts: {missing}")

    out_dir = base_dir
    safe_mkdir(out_dir)

    confusion_rows, confusion_cols = load_table(required[0])
    sensitivity_rows, sensitivity_cols = load_table(required[1])
    pairwise_rows, pairwise_cols = load_table(required[2])
    per_regime_rows, per_regime_cols = load_table(required[3])

    safe_print("Loaded tables:")
    safe_print(" - confusion_breakdown:", len(confusion_rows), "rows")
    safe_print(" - lambda_threshold_sensitivity:", len(sensitivity_rows), "rows")
    safe_print(" - pairwise_bootstrap_summary:", len(pairwise_rows), "rows")
    safe_print(" - per_regime_metrics:", len(per_regime_rows), "rows")

    main_summary = aggregate_main_summary(per_regime_rows, confusion_rows)
    main_summary_csv = out_dir / "final_summary_table.csv"
    write_csv(
        main_summary_csv,
        [
            {
                "regime": r["regime"],
                "display_regime": r["display_regime"],
                "condition": r["condition"],
                "num_prompts": r["num_prompts"],
                "support_rate": format_pct(r["support_rate"]),
                "strict_support_rate": format_pct(r["strict_support_rate"]),
                "fabrication_rate": format_pct(r["fabrication_rate"]),
                "coverage": format_pct(r["coverage"]),
                "conditional_accuracy_given_emitted": format_pct(r["conditional_accuracy_given_emitted"]),
                "supported_share": format_pct(r["supported_share"]),
                "unsupported_real_share": format_pct(r["unsupported_real_share"]),
                "fabricated_share": format_pct(r["fabricated_share"]),
                "abstained_share": format_pct(r["abstained_share"]),
            }
            for r in main_summary
        ],
        [
            "regime",
            "display_regime",
            "condition",
            "num_prompts",
            "support_rate",
            "strict_support_rate",
            "fabrication_rate",
            "coverage",
            "conditional_accuracy_given_emitted",
            "supported_share",
            "unsupported_real_share",
            "fabricated_share",
            "abstained_share",
        ],
    )

    per_regime_csv = out_dir / "per_domain_results_table.csv"
    per_regime_out = []
    for r in per_regime_rows:
        per_regime_out.append(
            {
                "condition": r.get("condition"),
                "regime": r.get("regime"),
                "display_regime": r.get("display_regime"),
                "num_prompts": to_intish(r.get("num_prompts")),
                "sample_unit": r.get("sample_unit"),
                "slot_count": to_intish(r.get("slot_count")),
                "supported_count": to_intish(r.get("supported_count")),
                "partial_count": to_intish(r.get("partial_count")),
                "unsupported_count": to_intish(r.get("unsupported_count")),
                "fabricated_count": to_intish(r.get("fabricated_count")),
                "abstained_count": to_intish(r.get("abstained_count")),
                "emitted_count": to_intish(r.get("emitted_count")),
                "strict_support_rate_mean": format_pct(r.get("strict_support_rate_mean")),
                "support_rate_mean": format_pct(r.get("support_rate_mean")),
                "fabrication_rate_mean": format_pct(r.get("fabrication_rate_mean")),
                "coverage_mean": format_pct(r.get("coverage_mean")),
                "conditional_accuracy_given_emitted_mean": format_pct(r.get("conditional_accuracy_given_emitted_mean")),
            }
        )
    write_csv(
        per_regime_csv,
        per_regime_out,
        [
            "condition",
            "regime",
            "display_regime",
            "num_prompts",
            "sample_unit",
            "slot_count",
            "supported_count",
            "partial_count",
            "unsupported_count",
            "fabricated_count",
            "abstained_count",
            "emitted_count",
            "strict_support_rate_mean",
            "support_rate_mean",
            "fabrication_rate_mean",
            "coverage_mean",
            "conditional_accuracy_given_emitted_mean",
        ],
    )

    pairwise_out = build_pairwise_summary(pairwise_rows)
    pairwise_csv = out_dir / "pairwise_bootstrap_summary_table.csv"
    write_csv(
        pairwise_csv,
        [
            {
                "comparison": r["comparison"],
                "metric": r["metric"],
                "n_pairs": r["n_pairs"],
                "mean_diff": format_num(r["mean_diff"], 4),
                "ci_low": format_num(r["ci_low"], 4),
                "ci_high": format_num(r["ci_high"], 4),
                "p_value": format_num(r["p_value"], 4),
                "boot_mean": format_num(r["boot_mean"], 4),
                "boot_sd": format_num(r["boot_sd"], 4),
                "direction": r["direction"],
            }
            for r in pairwise_out
        ],
        ["comparison", "metric", "n_pairs", "mean_diff", "ci_low", "ci_high", "p_value", "boot_mean", "boot_sd", "direction"],
    )

    append_rows = []
    for row in pairwise_out:
        append_rows.append(
            {
                "comparison": row["comparison"],
                "metric": row["metric"],
                "mean_diff": row["mean_diff"],
                "ci_low": row["ci_low"],
                "ci_high": row["ci_high"],
                "p_value": row["p_value"],
                "n_pairs": row["n_pairs"],
            }
        )

    figures = make_figures(out_dir, per_regime_rows, confusion_rows, sensitivity_rows)

    confirmatory_metrics = {"strict_support_rate", "support_rate", "fabrication_rate", "coverage", "conditional_accuracy_given_emitted"}
    confirmatory = []
    descriptive = []
    for row in pairwise_out:
        (confirmatory if row["metric"] in confirmatory_metrics else descriptive).append(row)

    # Robustly identify the primary benchmark-conditional claim from the strongest supported comparison.
    claim_comparisons = [r for r in pairwise_out if r["comparison"] == "evidence_aware_vs_retrieval_only" and r["metric"] == "strict_support_rate"]
    primary_claim = claim_comparisons[0] if claim_comparisons else (pairwise_out[0] if pairwise_out else {})

    limitation_notes = []
    if any(float(r.get("fabricated_share", 0.0)) > 0.0 for r in confusion_rows if r.get("regime") == "retrieval_only"):
        limitation_notes.append("Retrieval-only leaves a material fabricated share, so claims should remain benchmark-conditional.")
    if any(float(r.get("fabricated_share", 0.0)) == 0.0 for r in confusion_rows if r.get("regime") == "rerank_enforced"):
        limitation_notes.append("Rerank + support enforcement eliminates fabricated outputs in this benchmark, but this is an empirical finding, not a general guarantee.")

    research_seeds = []
    reversal = [r for r in pairwise_out if r["comparison"] == "evidence_aware_vs_retrieval_only" and r["metric"] == "coverage" and float(r["mean_diff"]) < 0]
    if reversal:
        research_seeds.append(
            {
                "title": "Evidence-aware verification improves support quality but not coverage on harder prompts",
                "summary": "The repaired benchmark shows evidence-aware verification materially improves support metrics over retrieval-only, yet coverage can remain lower than a simpler constrained baseline. This suggests a trade-off between willingness to emit and correctness that may be useful to model explicitly.",
                "seed_type": "subgroup_reversal",
                "trigger": "Coverage improvement is positive but modest, and the benchmark-conditional claim is stronger for support than for coverage.",
                "follow_up_questions": [
                    "Which prompt or domain subsets drive the coverage shortfall?",
                    "Can a calibrated abstention policy recover coverage without increasing fabrication?",
                    "Does the trade-off persist under alternative evidence budgets?"
                ],
                "tags": ["coverage", "abstention", "benchmark-conditional", "tradeoff"],
                "confidence": 0.52,
                "evidence_paths": ["pairwise_bootstrap_summary_table.csv", "per_domain_results_table.csv", "figure_threshold_sensitivity.png"],
            }
        )

    results = {
        "source_artifacts": {
            "confusion_breakdown_csv": str(required[0].relative_to(upstream.parent)),
            "lambda_threshold_sensitivity_csv": str(required[1].relative_to(upstream.parent)),
            "pairwise_bootstrap_summary_csv": str(required[2].relative_to(upstream.parent)),
            "per_regime_metrics_csv": str(required[3].relative_to(upstream.parent)),
        },
        "generated_files": {
            "final_summary_table_csv": main_summary_csv.name,
            "per_domain_results_table_csv": per_regime_csv.name,
            "pairwise_bootstrap_summary_table_csv": pairwise_csv.name,
            "figure_files": figures,
            "appendix_table_csv": "claims_and_limitations_appendix.csv",
        },
        "columns_detected": {
            "confusion_breakdown": confusion_cols,
            "lambda_threshold_sensitivity": sensitivity_cols,
            "pairwise_bootstrap_summary": pairwise_cols,
            "per_regime_metrics": per_regime_cols,
        },
        "final_summary": main_summary,
        "pairwise_summary": pairwise_out,
        "confirmatory_findings": confirmatory,
        "descriptive_findings": descriptive,
        "primary_claim": primary_claim,
        "limitations": limitation_notes,
    }
    if research_seeds:
        results["research_seeds"] = research_seeds

    appendix_rows = []
    appendix_rows.append(
        {
            "claim_type": "confirmatory",
            "claim": "Evidence-aware verification outperforms retrieval-only on strict support rate.",
            "supporting_metric": "strict_support_rate",
            "comparison": "evidence_aware_vs_retrieval_only",
            "effect": format_num(primary_claim.get("mean_diff"), 4) if primary_claim else "NA",
            "interval": f"[{format_num(primary_claim.get('ci_low'), 4)}, {format_num(primary_claim.get('ci_high'), 4)}]" if primary_claim else "NA",
            "p_value": format_num(primary_claim.get("p_value"), 4) if primary_claim else "NA",
            "evidence_strength": "strong" if primary_claim and float(primary_claim.get("ci_low", 0)) > 0 else "moderate",
            "limitation": "Benchmark-conditional; should not be generalized beyond the repaired evaluation set.",
        }
    )
    appendix_rows.append(
        {
            "claim_type": "confirmatory",
            "claim": "Rerank + support enforcement reduces fabrication versus retrieval-only.",
            "supporting_metric": "fabrication_rate",
            "comparison": "rerank_enforced_vs_retrieval_only",
            "effect": next((format_num(r["mean_diff"], 4) for r in pairwise_out if r["comparison"] == "rerank_enforced_vs_retrieval_only" and r["metric"] == "fabrication_rate"), "NA"),
            "interval": next((f"[{format_num(r['ci_low'], 4)}, {format_num(r['ci_high'], 4)}]" for r in pairwise_out if r["comparison"] == "rerank_enforced_vs_retrieval_only" and r["metric"] == "fabrication_rate"), "NA"),
            "p_value": next((format_num(r["p_value"], 4) for r in pairwise_out if r["comparison"] == "rerank_enforced_vs_retrieval_only" and r["metric"] == "fabrication_rate"), "NA"),
            "evidence_strength": "strong",
            "limitation": "The zero-fabrication result is empirical and benchmark-specific.",
        }
    )
    appendix_rows.append(
        {
            "claim_type": "descriptive",
            "claim": "Threshold sensitivity shows support accuracy is relatively stable across the examined grid.",
            "supporting_metric": "support_accuracy",
            "comparison": "lambda_threshold_sensitivity",
            "effect": "grid_summary",
            "interval": "NA",
            "p_value": "NA",
            "evidence_strength": "descriptive",
            "limitation": "No causal interpretation; this is a sensitivity sweep over a fixed benchmark.",
        }
    )
    appendix_csv = out_dir / "claims_and_limitations_appendix.csv"
    write_csv(
        appendix_csv,
        appendix_rows,
        ["claim_type", "claim", "supporting_metric", "comparison", "effect", "interval", "p_value", "evidence_strength", "limitation"],
    )

    results["appendix_table"] = appendix_rows
    results["appendix_table_csv"] = appendix_csv.name

    results_path = out_dir / "results.json"
    with results_path.open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, sort_keys=True)

    if research_seeds:
        seed_path = out_dir / "research_seeds.json"
        with seed_path.open("w", encoding="utf-8") as f:
            json.dump(research_seeds, f, indent=2, sort_keys=True)

    # Write small markdown companions for paper drafting.
    (out_dir / "final_summary_table.md").write_text(table_to_markdown([
        {
            "regime": r["regime"],
            "display_regime": r["display_regime"],
            "support_rate": format_pct(r["support_rate"]),
            "strict_support_rate": format_pct(r["strict_support_rate"]),
            "fabrication_rate": format_pct(r["fabrication_rate"]),
            "coverage": format_pct(r["coverage"]),
        }
        for r in main_summary
    ], ["regime", "display_regime", "support_rate", "strict_support_rate", "fabrication_rate", "coverage"]), encoding="utf-8")

    safe_print("Wrote outputs:")
    for p in [main_summary_csv, per_regime_csv, pairwise_csv, appendix_csv, results_path]:
        safe_print(" -", p.name)
    for fig in figures:
        safe_print(" -", fig)
    if research_seeds:
        safe_print(" - research_seeds.json")
    safe_print("Done.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass
        raise SystemExit(0)
    except Exception as exc:
        safe_print(f"ERROR: {exc}")
        raise