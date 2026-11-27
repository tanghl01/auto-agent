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
from typing import Any


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs, flush=kwargs.pop("flush", True))
    except (BrokenPipeError, OSError):
        return


ROOT = Path(__file__).resolve().parent
SOURCE_DIR = ROOT.parent / "revrun_20260426_094028_r01_task_02"
OUT_DIR = ROOT

COMPARISON_CSV = SOURCE_DIR / "matched_budget_comparison.csv"
PAIRED_DELTAS_CSV = SOURCE_DIR / "matched_budget_paired_deltas.csv"
SEED_SUMMARY_CSV = SOURCE_DIR / "per_seed_delta_summary.csv"


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise FileNotFoundError(f"Missing required input: {path}")
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def parse_float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        v = float(text)
    except Exception:
        return None
    return v if math.isfinite(v) else None


def parse_int(value: Any) -> int | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(float(text))
    except Exception:
        return None


def fmt_num(v: float | None, digits: int = 4) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and math.isnan(v):
        return ""
    return f"{v:.{digits}f}"


def bootstrap_ci_from_pair_deltas(deltas: list[float], seed: int = 1337, reps: int = 2000) -> tuple[float | None, float | None, float | None]:
    if not deltas:
        return None, None, None
    if len(deltas) == 1:
        x = deltas[0]
        return x, x, x
    import random

    rng = random.Random(seed)
    n = len(deltas)
    samples = []
    for _ in range(reps):
        draw = [deltas[rng.randrange(n)] for _ in range(n)]
        samples.append(statistics.fmean(draw))
    samples.sort()
    mid = statistics.fmean(deltas)
    lo = samples[max(0, int(0.025 * (reps - 1)))]
    hi = samples[min(reps - 1, int(0.975 * (reps - 1)))]
    return mid, lo, hi


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def group_key(row: dict[str, str], keys: list[str]) -> tuple[str, ...]:
    return tuple(row.get(k, "") for k in keys)


def sanitize_label(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def svg_text(x: float, y: float, text: str, size: int = 12, anchor: str = "start", weight: str = "normal") -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" '
        f'font-family="DejaVu Sans, Arial, sans-serif" text-anchor="{anchor}" '
        f'font-weight="{weight}" fill="#1f2937">{sanitize_label(text)}</text>'
    )


def write_svg(path: Path, body: str, width: int, height: int) -> None:
    svg = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">\n'
        '<rect width="100%" height="100%" fill="white"/>\n'
        f"{body}\n"
        "</svg>\n"
    )
    path.write_text(svg, encoding="utf-8")


def save_table_csv(path: Path, rows: list[dict[str, Any]], columns: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in columns})


def main() -> None:
    safe_print(f"Reading inputs from {SOURCE_DIR}")
    comparison_rows = read_csv(COMPARISON_CSV)
    paired_rows = read_csv(PAIRED_DELTAS_CSV)
    seed_rows = read_csv(SEED_SUMMARY_CSV)

    # Inspect actual schema and derive all summaries dynamically.
    comp_cols = list(comparison_rows[0].keys()) if comparison_rows else []
    pair_cols = list(paired_rows[0].keys()) if paired_rows else []
    seed_cols = list(seed_rows[0].keys()) if seed_rows else []

    safe_print("Detected columns:")
    safe_print(f"  comparison: {comp_cols}")
    safe_print(f"  paired: {pair_cols}")
    safe_print(f"  seed summary: {seed_cols}")

    comp_groups = defaultdict(list)
    for row in comparison_rows:
        key = group_key(row, ["task", "budget_bin", "method", "baseline"])
        comp_groups[key].append(row)

    deltas_by_group = defaultdict(list)
    for row in paired_rows:
        key = group_key(row, ["task", "budget_bin", "method", "baseline"])
        delta = parse_float(row.get("delta"))
        if delta is not None:
            deltas_by_group[key].append(delta)

    budget_values = sorted({row.get("budget_bin", "") for row in comparison_rows}, key=lambda x: (parse_float(x) is None, parse_float(x) or 0.0, x))
    tasks = sorted({row.get("task", "") for row in comparison_rows})
    methods = sorted({row.get("method", "") for row in comparison_rows})
    baselines = sorted({row.get("baseline", "") for row in comparison_rows})

    summary_rows = []
    claim_rows = []
    research_seeds: list[dict[str, Any]] = []

    for row in comparison_rows:
        task = row.get("task", "")
        budget = row.get("budget_bin", "")
        method = row.get("method", "")
        baseline = row.get("baseline", "")
        mean_delta = parse_float(row.get("paired_delta_mean"))
        lo = parse_float(row.get("paired_delta_ci_low"))
        hi = parse_float(row.get("paired_delta_ci_high"))
        n_pairs = parse_int(row.get("n_pairs"))
        method_mean = parse_float(row.get("mean_score_method"))
        baseline_mean = parse_float(row.get("mean_score_baseline"))
        method_lo = parse_float(row.get("score_ci_low_method"))
        method_hi = parse_float(row.get("score_ci_high_method"))
        baseline_lo = parse_float(row.get("score_ci_low_baseline"))
        baseline_hi = parse_float(row.get("score_ci_high_baseline"))
        mean_ratio_method = parse_float(row.get("mean_realized_ratio_method"))
        mean_ratio_baseline = parse_float(row.get("mean_realized_ratio_baseline"))

        status = "confirmatory" if mean_delta is not None and lo is not None and hi is not None and lo > 0 else "descriptive"
        if mean_delta is not None and lo is not None and hi is not None and hi < 0:
            status = "confirmatory-negative"

        claim_type = "narrow benchmark-conditional" if budget else "descriptive"
        if task == "summarization" and method == "extractive" and baseline == "score_baseline":
            claim_type = "descriptive"

        claim_rows.append({
            "task": task,
            "budget_bin": budget,
            "method": method,
            "baseline": baseline,
            "n_pairs": n_pairs,
            "mean_score_method": method_mean,
            "score_ci_low_method": method_lo,
            "score_ci_high_method": method_hi,
            "mean_score_baseline": baseline_mean,
            "score_ci_low_baseline": baseline_lo,
            "score_ci_high_baseline": baseline_hi,
            "paired_delta_mean": mean_delta,
            "paired_delta_ci_low": lo,
            "paired_delta_ci_high": hi,
            "mean_realized_ratio_method": mean_ratio_method,
            "mean_realized_ratio_baseline": mean_ratio_baseline,
            "claim_status": status,
            "claim_scope": claim_type,
            "claim_note": (
                "Supports only a benchmark-matched comparison at budget "
                f"{budget}; do not generalize beyond the matched-retention setting."
            ),
        })

        summary_rows.append({
            "task": task,
            "budget_bin": budget,
            "method": method,
            "baseline": baseline,
            "n_pairs": n_pairs,
            "paired_delta_mean": mean_delta,
            "paired_delta_ci_low": lo,
            "paired_delta_ci_high": hi,
            "method_score_mean": method_mean,
            "baseline_score_mean": baseline_mean,
            "method_realized_ratio_mean": mean_ratio_method,
            "baseline_realized_ratio_mean": mean_ratio_baseline,
            "direction": "method_better" if mean_delta is not None and mean_delta > 0 else "baseline_better_or_tie",
        })

        if mean_delta is not None and mean_delta < -0.05:
            research_seeds.append({
                "title": f"{task} matched-budget regression for {method} vs {baseline}",
                "summary": f"At budget {budget}, the method underperforms the control by {mean_delta:.3f} on average.",
                "seed_type": "negative_result",
                "trigger": "paired_delta_mean < -0.05",
                "follow_up_questions": [
                    "Is the regression concentrated in a subset of examples or density buckets?",
                    "Does the gap persist if matched on exact realized retention rather than bin?",
                ],
                "tags": [task, method, baseline, budget],
                "confidence": 0.7,
                "evidence_paths": [
                    "matched_budget_comparison.csv",
                    "matched_budget_paired_deltas.csv",
                ],
            })

    # Claim reconciliation table with explicit confirmatory vs descriptive status.
    claim_rows.sort(key=lambda r: (r["task"], parse_float(r["budget_bin"]) or 0.0, r["method"], r["baseline"]))
    summary_rows.sort(key=lambda r: (r["task"], parse_float(r["budget_bin"]) or 0.0, r["method"], r["baseline"]))

    # Add a compact aggregate view by task/method/baseline.
    aggregate_rows = []
    by_key = defaultdict(list)
    for row in claim_rows:
        by_key[(row["task"], row["method"], row["baseline"])].append(row)
    for (task, method, baseline), rows in sorted(by_key.items()):
        deltas = [r["paired_delta_mean"] for r in rows if r["paired_delta_mean"] is not None]
        aggregate_rows.append({
            "task": task,
            "method": method,
            "baseline": baseline,
            "n_budgets": len(rows),
            "mean_of_budget_delta_means": statistics.fmean(deltas) if deltas else None,
            "min_budget_delta_mean": min(deltas) if deltas else None,
            "max_budget_delta_mean": max(deltas) if deltas else None,
            "confirmatory_budgets": sum(1 for r in rows if r["claim_status"] == "confirmatory"),
            "descriptive_budgets": sum(1 for r in rows if r["claim_status"] != "confirmatory"),
        })

    # Write tables.
    save_table_csv(
        OUT_DIR / "final_summary_table.csv",
        summary_rows,
        [
            "task", "budget_bin", "method", "baseline", "n_pairs",
            "paired_delta_mean", "paired_delta_ci_low", "paired_delta_ci_high",
            "method_score_mean", "baseline_score_mean",
            "method_realized_ratio_mean", "baseline_realized_ratio_mean", "direction"
        ],
    )
    save_table_csv(
        OUT_DIR / "claim_reconciliation_table.csv",
        claim_rows,
        [
            "task", "budget_bin", "method", "baseline", "n_pairs",
            "paired_delta_mean", "paired_delta_ci_low", "paired_delta_ci_high",
            "claim_status", "claim_scope", "claim_note",
        ],
    )
    save_table_csv(
        OUT_DIR / "aggregate_claim_table.csv",
        aggregate_rows,
        [
            "task", "method", "baseline", "n_budgets", "mean_of_budget_delta_means",
            "min_budget_delta_mean", "max_budget_delta_mean",
            "confirmatory_budgets", "descriptive_budgets",
        ],
    )

    # Build a compact research seed file only if needed.
    if research_seeds:
        (OUT_DIR / "research_seeds.json").write_text(json.dumps(research_seeds, indent=2), encoding="utf-8")

    # Create paper-ready SVG figures.
    make_plots(claim_rows, paired_rows)

    results = {
        "status": "ok",
        "input_dir": str(SOURCE_DIR.name),
        "source_files": {
            "matched_budget_comparison": COMPARISON_CSV.name,
            "matched_budget_paired_deltas": PAIRED_DELTAS_CSV.name,
            "per_seed_delta_summary": SEED_SUMMARY_CSV.name,
        },
        "schema": {
            "comparison_columns": comp_cols,
            "paired_columns": pair_cols,
            "seed_summary_columns": seed_cols,
        },
        "n_rows": {
            "comparison": len(comparison_rows),
            "paired_deltas": len(paired_rows),
            "seed_summary": len(seed_rows),
        },
        "levels": {
            "tasks": tasks,
            "methods": methods,
            "baselines": baselines,
            "budget_bins": budget_values,
        },
        "outputs": {
            "final_summary_table_csv": "final_summary_table.csv",
            "claim_reconciliation_table_csv": "claim_reconciliation_table.csv",
            "aggregate_claim_table_csv": "aggregate_claim_table.csv",
            "figure_budget_comparison_svg": "figure_budget_comparison.svg",
            "figure_paired_ci_svg": "figure_paired_ci.svg",
        },
        "n_claim_rows": len(claim_rows),
        "n_aggregate_rows": len(aggregate_rows),
        "n_research_seeds": len(research_seeds),
    }
    if research_seeds:
        results["research_seeds"] = research_seeds

    (OUT_DIR / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    safe_print("Wrote outputs:")
    for p in [
        "final_summary_table.csv",
        "claim_reconciliation_table.csv",
        "aggregate_claim_table.csv",
        "figure_budget_comparison.svg",
        "figure_paired_ci.svg",
        "results.json",
    ]:
        safe_print(f"  {p}")
    if research_seeds:
        safe_print("  research_seeds.json")


def make_plots(claim_rows: list[dict[str, Any]], paired_rows: list[dict[str, str]]) -> None:
    # Figure 1: performance-vs-budget plot, encoded as delta mean with CI bars by task/method.
    fig1_rows = [r for r in claim_rows if r["paired_delta_mean"] is not None]
    fig1_rows.sort(key=lambda r: (r["task"], parse_float(r["budget_bin"]) or 0.0, r["method"], r["baseline"]))
    width, height = 1200, 620
    left, right, top, bottom = 120, 40, 60, 90
    plot_w = width - left - right
    plot_h = height - top - bottom
    budgets = sorted({r["budget_bin"] for r in fig1_rows}, key=lambda x: parse_float(x) or 0.0)
    groups = sorted({(r["task"], r["method"], r["baseline"]) for r in fig1_rows})
    group_index = {g: i for i, g in enumerate(groups)}
    colors = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e", "#17becf"]
    color_map = {g: colors[i % len(colors)] for i, g in enumerate(groups)}

    y_vals = [v for r in fig1_rows for v in [r["paired_delta_ci_low"], r["paired_delta_ci_high"], r["paired_delta_mean"]] if v is not None]
    y_min = min(y_vals + [0.0])
    y_max = max(y_vals + [0.0])
    pad = max(0.05, (y_max - y_min) * 0.15)
    y_min -= pad
    y_max += pad

    def x_for(budget_idx: int) -> float:
        return left + (budget_idx + 0.5) * (plot_w / max(1, len(budgets)))

    def y_for(val: float) -> float:
        return top + (y_max - val) * plot_h / (y_max - y_min)

    body = []
    body.append(svg_text(width / 2, 26, "Matched-budget performance vs budget", size=18, anchor="middle", weight="bold"))
    body.append(svg_text(width / 2, 48, "Paired delta mean with 95% bootstrap CI; positive values favor the method", size=12, anchor="middle"))
    body.append(f'<line x1="{left}" y1="{y_for(0.0):.1f}" x2="{width-right}" y2="{y_for(0.0):.1f}" stroke="#374151" stroke-width="1.2" stroke-dasharray="5,5"/>')

    for i, budget in enumerate(budgets):
        x = x_for(i)
        body.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{height-bottom}" stroke="#e5e7eb" stroke-width="1"/>')
        body.append(svg_text(x, height - bottom + 20, f"budget {budget}", size=11, anchor="middle"))

    for task, method, baseline in groups:
        row = next(r for r in fig1_rows if r["task"] == task and r["method"] == method and r["baseline"] == baseline)
        idx = budgets.index(row["budget_bin"])
        x = x_for(idx) + (group_index[(task, method, baseline)] % 3 - 1) * 10
        mean = row["paired_delta_mean"]
        lo = row["paired_delta_ci_low"]
        hi = row["paired_delta_ci_high"]
        if mean is None or lo is None or hi is None:
            continue
        color = color_map[(task, method, baseline)]
        y_mean = y_for(mean)
        y_lo = y_for(lo)
        y_hi = y_for(hi)
        body.append(f'<line x1="{x:.1f}" y1="{y_lo:.1f}" x2="{x:.1f}" y2="{y_hi:.1f}" stroke="{color}" stroke-width="3" opacity="0.85"/>')
        body.append(f'<circle cx="{x:.1f}" cy="{y_mean:.1f}" r="5" fill="{color}"/>')

    legend_x = width - right - 250
    legend_y = top + 10
    body.append(f'<rect x="{legend_x}" y="{legend_y}" width="240" height="{len(groups)*18 + 18}" fill="white" stroke="#d1d5db"/>')
    body.append(svg_text(legend_x + 8, legend_y + 16, "Legend", size=12, weight="bold"))
    for i, g in enumerate(groups):
        y = legend_y + 34 + i * 18
        color = color_map[g]
        body.append(f'<rect x="{legend_x + 8}" y="{y - 10}" width="10" height="10" fill="{color}"/>')
        body.append(svg_text(legend_x + 24, y, f"{g[0]} / {g[1]} vs {g[2]}", size=10))

    write_svg(OUT_DIR / "figure_budget_comparison.svg", "\n".join(body), width, height)

    # Figure 2: CI bars from the matched comparison table.
    width, height = 1200, 620
    left, right, top, bottom = 420, 60, 60, 100
    plot_w = width - left - right
    plot_h = height - top - bottom
    rows = sorted(claim_rows, key=lambda r: (r["task"], r["method"], r["baseline"]))
    vals = [v for r in rows for v in [r["paired_delta_ci_low"], r["paired_delta_ci_high"], r["paired_delta_mean"]] if v is not None]
    if not vals:
        return
    y_min = min(vals + [0.0])
    y_max = max(vals + [0.0])
    pad = max(0.05, (y_max - y_min) * 0.15)
    y_min -= pad
    y_max += pad

    def y2(v: float) -> float:
        return top + (y_max - v) * plot_h / (y_max - y_min)

    body = []
    body.append(svg_text(width / 2, 26, "Matched-budget paired confidence intervals", size=18, anchor="middle", weight="bold"))
    body.append(svg_text(width / 2, 48, "Each bar is a paired-delta mean with 95% CI; zero line marks no difference", size=12, anchor="middle"))
    body.append(f'<line x1="{left}" y1="{y2(0.0):.1f}" x2="{width-right}" y2="{y2(0.0):.1f}" stroke="#111827" stroke-width="1.5" stroke-dasharray="5,4"/>')

    row_h = plot_h / len(rows)
    for i, r in enumerate(rows):
        y = top + (i + 0.5) * row_h
        lo = r["paired_delta_ci_low"]
        hi = r["paired_delta_ci_high"]
        mean = r["paired_delta_mean"]
        if lo is None or hi is None or mean is None:
            continue
        x0 = left + 30
        x1 = left + plot_w * 0.72
        xm = left + (mean - y_min) / (y_max - y_min) * plot_w * 0.72
        xl = left + (lo - y_min) / (y_max - y_min) * plot_w * 0.72
        xh = left + (hi - y_min) / (y_max - y_min) * plot_w * 0.72
        color = "#1f77b4" if mean > 0 else "#d62728"
        body.append(svg_text(18, y + 4, f'{r["task"]} | {r["method"]} vs {r["baseline"]} | b={r["budget_bin"]}', size=11))
        body.append(f'<line x1="{xl:.1f}" y1="{y:.1f}" x2="{xh:.1f}" y2="{y:.1f}" stroke="{color}" stroke-width="3"/>')
        body.append(f'<rect x="{xm - 4:.1f}" y="{y - 6:.1f}" width="8" height="12" fill="{color}"/>')
        body.append(f'<line x1="{x0:.1f}" y1="{y:.1f}" x2="{x1:.1f}" y2="{y:.1f}" stroke="#e5e7eb" stroke-width="1"/>')
        body.append(svg_text(x1 + 18, y + 4, f"{mean:+.3f}", size=11))
    write_svg(OUT_DIR / "figure_paired_ci.svg", "\n".join(body), width, height)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        safe_print(f"ERROR: {exc}")
        raise