from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import PercentFormatter
from matplotlib.transforms import blended_transform_factory


project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"
figures_dir.mkdir(parents=True, exist_ok=True)

RESULTS_SUMMARY_REL = "exp/results_summary.json"
AGGREGATE_METRICS_REL = "exp/revrun_20260420_121023_r01_task_01/aggregate_metrics.csv"
PAIRED_TESTS_REL = "exp/revrun_20260420_121023_r01_task_01/paired_significance_tests.csv"
PER_QUERY_REL = "exp/revrun_20260420_121023_r01_task_01/per_query_retrieval_comparison.csv"
FAILURE_AUDIT_REL = "exp/revrun_20260420_121023_r01_task_02/failure_mode_audit.csv"
FINAL_RETRIEVAL_REL = "exp/revrun_20260420_121023_r01_task_03/final_retrieval_results_table.csv"
HYPOTHESIS_QUALITY_REL = "exp/revrun_20260420_121023_r01_task_03/hypothesis_quality_table.csv"
STRONGER_BASELINE_REL = "exp/revrun_20260420_121023_r01_task_03/stronger_baseline_comparison_table.csv"

RESULTS_SUMMARY_PATH = project_root / RESULTS_SUMMARY_REL
AGGREGATE_METRICS_PATH = project_root / AGGREGATE_METRICS_REL
PAIRED_TESTS_PATH = project_root / PAIRED_TESTS_REL
PER_QUERY_PATH = project_root / PER_QUERY_REL
FAILURE_AUDIT_PATH = project_root / FAILURE_AUDIT_REL
FINAL_RETRIEVAL_PATH = project_root / FINAL_RETRIEVAL_REL
HYPOTHESIS_QUALITY_PATH = project_root / HYPOTHESIS_QUALITY_REL
STRONGER_BASELINE_PATH = project_root / STRONGER_BASELINE_REL

COLORS = {
    "baseline": "#4C78A8",
    "structured": "#59A14F",
    "orange": "#F28E2B",
    "light_orange": "#F7C58A",
    "blue": "#4C78A8",
    "light_blue": "#A0CBE8",
    "green": "#59A14F",
    "light_green": "#8CD17D",
    "slate": "#6B7280",
    "grid": "#D1D5DB",
    "dark": "#1F2937",
    "neutral": "#E5E7EB",
}

METRIC_LABELS = {
    "mrr": "MRR",
    "ndcg@5": "NDCG@5",
    "ndcg@10": "NDCG@10",
    "recall@5": "Recall@5",
    "recall@10": "Recall@10",
}
SLICE_LABELS = {
    "all": "All Queries",
    "failure": "Failure Queries",
    "success": "Success Queries",
    "all_queries": "All Queries",
    "failure_queries": "Failure Queries",
    "success_queries": "Success Queries",
}
SYSTEM_LABELS = {
    "raw": "Raw",
    "summarized": "Summarized",
    "polarity_control": "Control",
    "structured": "Structured",
}
OUTCOME_LABELS = {
    "failure": "Failure queries",
    "success": "Success queries",
}


def configure_style() -> None:
    mpl.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["Times New Roman", "STIXGeneral", "DejaVu Serif"],
            "mathtext.fontset": "stix",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.linewidth": 0.9,
            "axes.edgecolor": COLORS["dark"],
            "axes.labelsize": 12,
            "axes.titlesize": 13,
            "axes.titleweight": "semibold",
            "xtick.labelsize": 10,
            "ytick.labelsize": 10,
            "legend.fontsize": 9,
            "figure.dpi": 300,
            "savefig.dpi": 300,
            "savefig.facecolor": "white",
            "savefig.transparent": False,
            "lines.linewidth": 2.0,
            "grid.linewidth": 0.7,
            "grid.alpha": 0.28,
            "grid.color": COLORS["grid"],
            "axes.grid": False,
        }
    )


def read_json(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"Missing artifact: {path}")
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def read_csv_rows(path: Path) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(f"Missing artifact: {path}")
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def ensure_columns(rows: list[dict], required: list[str], path: Path) -> None:
    if not rows:
        raise ValueError(f"No rows found in {path}")
    missing = [column for column in required if column not in rows[0]]
    if missing:
        raise ValueError(f"Missing columns in {path}: {missing}")


def first_available(columns: set[str], candidates: list[str], required: bool = False) -> str | None:
    for candidate in candidates:
        if candidate in columns:
            return candidate
    if required:
        raise ValueError(f"None of the candidate columns are available: {candidates}")
    return None


def to_float(value, default: float | None = None) -> float | None:
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if text == "":
        return default
    try:
        return float(text)
    except ValueError:
        return default


def safe_mean(values: list[float | None]) -> float | None:
    usable = [value for value in values if value is not None]
    if not usable:
        return None
    return sum(usable) / len(usable)


def safe_ratio(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator in (None, 0):
        return None
    return numerator / denominator


def parse_mean_ci(text: str) -> tuple[float | None, float | None, float | None]:
    if not text:
        return None, None, None
    clean = text.replace('"', "").strip()
    if "[" not in clean or "]" not in clean:
        value = to_float(clean)
        return value, None, None
    mean_part, ci_part = clean.split("[", 1)
    ci_part = ci_part.rstrip("]")
    mean_value = to_float(mean_part.strip())
    bounds = [segment.strip() for segment in ci_part.split(",")]
    if len(bounds) != 2:
        return mean_value, None, None
    low = to_float(bounds[0])
    high = to_float(bounds[1])
    return mean_value, low, high


def format_metric_value(metric: str, value: float | None) -> str:
    if value is None:
        return "NA"
    if "count" in metric:
        return f"{int(round(value))}"
    return f"{value:.3f}"


def label_with_linebreaks(text: str, width: int = 14) -> str:
    words = text.split()
    if len(text) <= width or len(words) <= 1:
        return text
    lines = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        if len(candidate) <= width:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return "\n".join(lines[:3])


def compact_retrieval_label(data_slice: str, metric: str) -> str:
    slice_label = "All" if data_slice == "all" else "Failure"
    return f"{slice_label}\n{METRIC_LABELS[metric]}"


def get_metadata(results_summary: dict) -> dict:
    tasks = results_summary.get("tasks", {})
    task02 = tasks.get("revrun_20260420_121023_r01_task_02", {})
    artifact_summary = task02.get("artifact_summary", {})
    audit_summary = task02.get("audit_summary", {})
    return {
        "query_count": artifact_summary.get("query_count"),
        "structured_memory_count": artifact_summary.get("structured_memory_count"),
        "success_same_dataset_bias_flag_rate": audit_summary.get("success_same_dataset_bias_flag_rate"),
        "success_overretrieval_flag_rate": audit_summary.get("success_overretrieval_flag_rate"),
    }


def load_retrieval_rows(aggregate_rows: list[dict], fallback_rows: list[dict]) -> list[dict]:
    required_numeric = [
        "baseline_mean",
        "baseline_ci_low",
        "baseline_ci_high",
        "structured_mean",
        "structured_ci_low",
        "structured_ci_high",
        "delta_mean",
    ]
    output = []
    if aggregate_rows:
        ensure_columns(
            aggregate_rows,
            ["metric", "slice", "query_count"] + required_numeric,
            AGGREGATE_METRICS_PATH,
        )
        for row in aggregate_rows:
            metric = row.get("metric", "").strip()
            data_slice = row.get("slice", "").strip()
            if metric not in METRIC_LABELS or data_slice not in {"all", "failure"}:
                continue
            output.append(
                {
                    "metric": metric,
                    "slice": data_slice,
                    "query_count": int(to_float(row.get("query_count"), 0) or 0),
                    "baseline_mean": to_float(row.get("baseline_mean")),
                    "baseline_ci_low": to_float(row.get("baseline_ci_low")),
                    "baseline_ci_high": to_float(row.get("baseline_ci_high")),
                    "structured_mean": to_float(row.get("structured_mean")),
                    "structured_ci_low": to_float(row.get("structured_ci_low")),
                    "structured_ci_high": to_float(row.get("structured_ci_high")),
                    "delta_mean": to_float(row.get("delta_mean")),
                }
            )
    if output:
        order = {"all": 0, "failure": 1}
        metric_order = {metric: index for index, metric in enumerate(METRIC_LABELS)}
        return sorted(output, key=lambda row: (order[row["slice"]], metric_order[row["metric"]]))

    if not fallback_rows:
        raise ValueError("No retrieval rows available from aggregate or fallback tables.")
    ensure_columns(
        fallback_rows,
        ["slice", "metric", "n_queries", "baseline_mean_ci95", "structured_mean_ci95", "delta_mean"],
        FINAL_RETRIEVAL_PATH,
    )
    for row in fallback_rows:
        metric = row.get("metric", "").strip()
        data_slice = row.get("slice", "").strip()
        if metric not in METRIC_LABELS or data_slice not in {"all", "failure"}:
            continue
        baseline_mean, baseline_low, baseline_high = parse_mean_ci(row.get("baseline_mean_ci95", ""))
        structured_mean, structured_low, structured_high = parse_mean_ci(row.get("structured_mean_ci95", ""))
        output.append(
            {
                "metric": metric,
                "slice": data_slice,
                "query_count": int(to_float(row.get("n_queries"), 0) or 0),
                "baseline_mean": baseline_mean,
                "baseline_ci_low": baseline_low,
                "baseline_ci_high": baseline_high,
                "structured_mean": structured_mean,
                "structured_ci_low": structured_low,
                "structured_ci_high": structured_high,
                "delta_mean": to_float(row.get("delta_mean")),
            }
        )
    order = {"all": 0, "failure": 1}
    metric_order = {metric: index for index, metric in enumerate(METRIC_LABELS)}
    return sorted(output, key=lambda row: (order[row["slice"]], metric_order[row["metric"]]))


def load_hypothesis_metrics(rows: list[dict]) -> list[dict]:
    ensure_columns(rows, ["system"], HYPOTHESIS_QUALITY_PATH)
    by_system = {row.get("system", "").strip(): row for row in rows}
    if "baseline" not in by_system or "structured" not in by_system:
        raise ValueError("Expected baseline and structured rows in hypothesis quality table.")

    baseline = by_system["baseline"]
    structured = by_system["structured"]
    available_columns = set(rows[0].keys())

    preferred = [
        ("hypothesis_count", "Hypothesis count"),
        ("novelty_proxy_mean", "Novelty proxy"),
        ("utility_proxy_mean", "Utility proxy"),
        ("utility_per_1k_tokens_mean", "Utility per 1k tokens"),
        ("retrieval_mrr_mean", "Retrieval MRR"),
    ]
    output = []
    for column, label in preferred:
        if column not in available_columns:
            continue
        baseline_value = to_float(baseline.get(column))
        structured_value = to_float(structured.get(column))
        if baseline_value is None or structured_value is None:
            continue
        output.append(
            {
                "column": column,
                "label": label,
                "baseline": baseline_value,
                "structured": structured_value,
                "structured_relative": safe_ratio(structured_value, baseline_value),
            }
        )

    if output:
        return output

    fallback_candidates = [
        ("retrieval_ndcg_proxy_at_k_mean", "Retrieval NDCG proxy"),
        ("retrieval_positive_rate_at_k_mean", "Positive rate@k"),
        ("retrieval_top1_proxy_utility_mean", "Top-1 utility"),
    ]
    for column, label in fallback_candidates:
        if column not in available_columns:
            continue
        baseline_value = to_float(baseline.get(column))
        structured_value = to_float(structured.get(column))
        if baseline_value is None or structured_value is None:
            continue
        output.append(
            {
                "column": column,
                "label": label,
                "baseline": baseline_value,
                "structured": structured_value,
                "structured_relative": safe_ratio(structured_value, baseline_value),
            }
        )
    if not output:
        raise ValueError("No usable downstream quality columns found.")
    return output


def plot_quality_retrieval(ax: plt.Axes, retrieval_rows: list[dict], metadata: dict) -> None:
    y_positions = []
    y_labels = []
    baseline_means = []
    structured_means = []
    baseline_lows = []
    baseline_highs = []
    structured_lows = []
    structured_highs = []
    delta_labels = []

    y = 0.0
    last_slice = None
    separator_positions = []
    for row in retrieval_rows:
        current_slice = row["slice"]
        if last_slice is not None and current_slice != last_slice:
            y += 0.9
            separator_positions.append(y - 0.45)
        y_positions.append(y)
        y_labels.append(compact_retrieval_label(current_slice, row["metric"]))
        baseline_means.append(row["baseline_mean"])
        structured_means.append(row["structured_mean"])
        baseline_lows.append(row["baseline_ci_low"])
        baseline_highs.append(row["baseline_ci_high"])
        structured_lows.append(row["structured_ci_low"])
        structured_highs.append(row["structured_ci_high"])
        delta = row["delta_mean"]
        delta_labels.append("NA" if delta is None else f"{delta:+.3f}")
        y += 1.0
        last_slice = current_slice

    upper_candidates = [value for value in baseline_highs + structured_highs if value is not None]
    max_x = max(upper_candidates + [0.01])

    ax.set_axisbelow(True)
    ax.grid(axis="x")

    for separator in separator_positions:
        ax.axhline(separator, color=COLORS["grid"], linewidth=0.9)

    for idx, ypos in enumerate(y_positions):
        if baseline_lows[idx] is not None and baseline_highs[idx] is not None:
            ax.hlines(
                ypos + 0.13,
                baseline_lows[idx],
                baseline_highs[idx],
                color=COLORS["light_blue"],
                linewidth=3.2,
                zorder=2,
            )
        if structured_lows[idx] is not None and structured_highs[idx] is not None:
            ax.hlines(
                ypos - 0.13,
                structured_lows[idx],
                structured_highs[idx],
                color=COLORS["light_green"],
                linewidth=3.2,
                zorder=2,
            )
        ax.plot(
            baseline_means[idx],
            ypos + 0.13,
            marker="o",
            markersize=7.0,
            color=COLORS["baseline"],
            zorder=3,
        )
        ax.plot(
            structured_means[idx],
            ypos - 0.13,
            marker="s",
            markersize=6.6,
            color=COLORS["structured"],
            zorder=3,
        )

    delta_transform = blended_transform_factory(ax.transAxes, ax.transData)
    for ypos, delta_label in zip(y_positions, delta_labels):
        ax.text(
            1.01,
            ypos,
            delta_label,
            transform=delta_transform,
            ha="left",
            va="center",
            fontsize=9,
            color=COLORS["dark"],
            clip_on=False,
        )

    ax.text(
        1.01,
        y_positions[0] - 0.9,
        "Δ structured - raw",
        transform=delta_transform,
        ha="left",
        va="bottom",
        fontsize=9,
        color=COLORS["dark"],
        clip_on=False,
    )

    ax.set_yticks(y_positions)
    ax.set_yticklabels(y_labels)
    ax.invert_yaxis()
    ax.set_xlim(0, max_x * 1.08)
    ax.set_xlabel("Retrieval score")
    ax.set_title("Retrieval quality with 95% intervals")

    query_count = metadata.get("query_count")
    memory_count = metadata.get("structured_memory_count")
    summary_parts = []
    if query_count is not None:
        summary_parts.append(f"n={int(query_count)} queries")
    if memory_count is not None:
        summary_parts.append(f"{int(memory_count)} memories")
    if summary_parts:
        ax.text(
            0.0,
            1.04,
            ", ".join(summary_parts),
            transform=ax.transAxes,
            ha="left",
            va="bottom",
            fontsize=10,
            color=COLORS["slate"],
        )

    ax.legend(
        handles=[
            Line2D([0], [0], marker="o", color=COLORS["baseline"], markersize=7.0, linewidth=0, label="Raw baseline"),
            Line2D([0], [0], marker="s", color=COLORS["structured"], markersize=6.6, linewidth=0, label="Structured memory"),
        ],
        loc="lower right",
        frameon=False,
    )


def plot_quality_downstream(ax: plt.Axes, hypothesis_metrics: list[dict]) -> None:
    labels = [label_with_linebreaks(item["label"], width=13) for item in hypothesis_metrics]
    x_positions = list(range(len(hypothesis_metrics)))
    width = 0.34

    baseline_heights = [1.0 for _ in hypothesis_metrics]
    structured_heights = [
        item["structured_relative"] if item["structured_relative"] is not None else 0.0
        for item in hypothesis_metrics
    ]

    baseline_bars = ax.bar(
        [x - width / 2 for x in x_positions],
        baseline_heights,
        width=width,
        color=COLORS["baseline"],
        alpha=0.92,
        label="Raw baseline",
    )
    structured_bars = ax.bar(
        [x + width / 2 for x in x_positions],
        structured_heights,
        width=width,
        color=COLORS["structured"],
        alpha=0.92,
        label="Structured memory",
    )

    ax.axhline(1.0, color=COLORS["slate"], linewidth=1.0, linestyle="--", alpha=0.8)
    ax.set_axisbelow(True)
    ax.grid(axis="y")
    ax.set_ylabel("Value relative to raw baseline")
    ax.set_xticks(x_positions)
    ax.set_xticklabels(labels)
    max_height = max([1.0] + structured_heights)
    ax.set_ylim(0, max(1.38, max_height * 1.34))
    ax.set_title("Downstream generation and utility")

    for bar, item in zip(baseline_bars, hypothesis_metrics):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.035,
            format_metric_value(item["column"], item["baseline"]),
            ha="center",
            va="bottom",
            fontsize=8.5,
            color=COLORS["dark"],
        )
    for bar, item in zip(structured_bars, hypothesis_metrics):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.035,
            format_metric_value(item["column"], item["structured"]),
            ha="center",
            va="bottom",
            fontsize=8.5,
            color=COLORS["dark"],
        )

    ax.legend(loc="upper right", frameon=False)


def plot_delta_boxplots(ax: plt.Axes, per_query_rows: list[dict]) -> None:
    ensure_columns(per_query_rows, ["query_outcome_label"], PER_QUERY_PATH)
    columns = set(per_query_rows[0].keys())
    primary_delta = first_available(columns, ["delta_mrr", "delta_ndcg@10", "delta_ndcg@5"], required=True)
    secondary_delta = first_available(
        columns,
        [candidate for candidate in ["delta_ndcg@10", "delta_ndcg@5", "delta_recall@10", "delta_recall@5"] if candidate != primary_delta],
        required=False,
    )
    chosen_metrics = [primary_delta] + ([secondary_delta] if secondary_delta else [])

    outcomes = [
        outcome
        for outcome in ["failure", "success"]
        if any(row.get("query_outcome_label") == outcome for row in per_query_rows)
    ]
    if not outcomes:
        raise ValueError("No query_outcome_label groups available in per-query comparison table.")

    box_data = []
    positions = []
    colors = []
    tick_positions = []
    tick_labels = []
    current_x = 0.0
    for metric in chosen_metrics:
        group_positions = []
        for offset, outcome in enumerate(outcomes):
            values = [
                to_float(row.get(metric))
                for row in per_query_rows
                if row.get("query_outcome_label") == outcome and to_float(row.get(metric)) is not None
            ]
            if not values:
                continue
            pos = current_x + offset * 0.38
            box_data.append(values)
            positions.append(pos)
            colors.append(COLORS["orange"] if outcome == "failure" else COLORS["blue"])
            group_positions.append(pos)
        if group_positions:
            tick_positions.append(sum(group_positions) / len(group_positions))
            tick_labels.append(METRIC_LABELS.get(metric.replace("delta_", ""), metric.replace("delta_", "").upper()))
        current_x += 1.25

    boxplot = ax.boxplot(
        box_data,
        positions=positions,
        widths=0.28,
        patch_artist=True,
        showfliers=False,
        medianprops={"color": "white", "linewidth": 1.4},
        whiskerprops={"color": COLORS["dark"], "linewidth": 1.0},
        capprops={"color": COLORS["dark"], "linewidth": 1.0},
    )
    for patch, color in zip(boxplot["boxes"], colors):
        patch.set_facecolor(color)
        patch.set_alpha(0.86)
        patch.set_edgecolor(COLORS["dark"])
        patch.set_linewidth(0.9)

    ax.axhline(0.0, color=COLORS["slate"], linestyle="--", linewidth=1.0)
    ax.grid(axis="y")
    ax.set_xticks(tick_positions)
    ax.set_xticklabels(tick_labels)
    ax.set_ylabel("Per-query delta")
    ax.set_title("Query-level retrieval deltas")
    ax.legend(
        handles=[
            Patch(facecolor=COLORS["orange"], edgecolor=COLORS["dark"], label=OUTCOME_LABELS["failure"]),
            Patch(facecolor=COLORS["blue"], edgecolor=COLORS["dark"], label=OUTCOME_LABELS["success"]),
        ],
        loc="upper right",
        frameon=False,
    )


def plot_win_tie_loss(ax: plt.Axes, paired_rows: list[dict]) -> None:
    ensure_columns(
        paired_rows,
        ["metric", "slice", "positive_deltas", "negative_deltas", "ties", "query_count"],
        PAIRED_TESTS_PATH,
    )
    preferred_rows = []
    for data_slice in ["all", "failure"]:
        for metric in ["mrr", "ndcg@5", "ndcg@10"]:
            match = next(
                (row for row in paired_rows if row.get("slice") == data_slice and row.get("metric") == metric),
                None,
            )
            if match is not None:
                preferred_rows.append(match)

    labels = []
    negative = []
    tied = []
    positive = []
    for row in preferred_rows:
        total = to_float(row.get("query_count"), 0) or 1.0
        negative.append((to_float(row.get("negative_deltas"), 0) or 0.0) / total)
        tied.append((to_float(row.get("ties"), 0) or 0.0) / total)
        positive.append((to_float(row.get("positive_deltas"), 0) or 0.0) / total)
        labels.append(f"{'All' if row['slice'] == 'all' else 'Failure'} | {METRIC_LABELS[row['metric']]}")

    y_positions = list(range(len(labels)))
    ax.barh(y_positions, negative, color=COLORS["orange"], label="Structured worse")
    ax.barh(y_positions, tied, left=negative, color=COLORS["neutral"], label="Tie")
    ax.barh(
        y_positions,
        positive,
        left=[negative[i] + tied[i] for i in range(len(labels))],
        color=COLORS["green"],
        label="Structured better",
    )

    ax.set_yticks(y_positions)
    ax.set_yticklabels(labels)
    ax.invert_yaxis()
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(PercentFormatter(1.0))
    ax.grid(axis="x")
    ax.set_title("Win-tie-loss pattern")
    ax.set_xlabel("Share of paired comparisons")
    ax.legend(loc="lower right", frameon=False)


def build_heatmap_matrix(stronger_rows: list[dict]) -> tuple[list[str], list[str], list[list[float]]]:
    ensure_columns(stronger_rows, ["slice", "metric", "structured"], STRONGER_BASELINE_PATH)
    columns = set(stronger_rows[0].keys())
    systems = [system for system in ["raw", "summarized", "polarity_control", "structured"] if system in columns]
    preferred_pairs = [
        ("all_queries", "mrr"),
        ("all_queries", "ndcg@10"),
        ("failure_queries", "mrr"),
        ("failure_queries", "ndcg@10"),
    ]

    rows = []
    row_labels = []
    for data_slice, metric in preferred_pairs:
        match = next(
            (row for row in stronger_rows if row.get("slice") == data_slice and row.get("metric") == metric),
            None,
        )
        if match is None:
            fallback_metric = next(
                (
                    row
                    for row in stronger_rows
                    if row.get("slice") == data_slice and row.get("metric") in {"ndcg@5", "recall@10", "recall@5"}
                ),
                None,
            )
            match = fallback_metric
        if match is None:
            continue
        matrix_row = []
        usable = True
        for system in systems:
            value = to_float(match.get(system))
            if value is None:
                usable = False
                break
            matrix_row.append(value)
        if usable:
            rows.append(matrix_row)
            row_labels.append(
                f"{SLICE_LABELS.get(match['slice'], match['slice'])} | {METRIC_LABELS.get(match['metric'], match['metric'])}"
            )

    if not rows:
        raise ValueError("No usable rows available for stronger baseline heatmap.")
    col_labels = [SYSTEM_LABELS.get(system, system.title()) for system in systems]
    return row_labels, col_labels, rows


def plot_stronger_baseline_heatmap(ax: plt.Axes, stronger_rows: list[dict]) -> None:
    row_labels, col_labels, matrix = build_heatmap_matrix(stronger_rows)
    flat_values = [value for row in matrix for value in row]
    vmin = min(flat_values)
    vmax = max(flat_values)
    if math.isclose(vmin, vmax):
        vmax = vmin + 1e-6

    image = ax.imshow(matrix, cmap="YlGnBu", vmin=vmin, vmax=vmax, aspect="equal")
    ax.set_box_aspect(max(0.78, len(matrix) / max(len(col_labels), 1)))
    ax.set_xticks(range(len(col_labels)))
    ax.set_xticklabels(col_labels)
    ax.set_yticks(range(len(row_labels)))
    ax.set_yticklabels([label_with_linebreaks(label, width=18) for label in row_labels])
    ax.set_title("Stronger-baseline comparison")
    ax.tick_params(axis="x", rotation=0)

    midpoint = (vmin + vmax) / 2
    for row_idx, row in enumerate(matrix):
        for col_idx, value in enumerate(row):
            text_color = "white" if value >= midpoint else COLORS["dark"]
            ax.text(
                col_idx,
                row_idx,
                f"{value:.3f}",
                ha="center",
                va="center",
                fontsize=8.5,
                color=text_color,
            )

    plt.colorbar(image, ax=ax, fraction=0.05, pad=0.03)


def plot_audit_scatter(ax: plt.Axes, audit_rows: list[dict]) -> None:
    ensure_columns(audit_rows, ["query_polarity"], FAILURE_AUDIT_PATH)
    columns = set(audit_rows[0].keys())
    x_column = first_available(
        columns,
        [
            "summary_failure_heavy_top10_rate",
            "summary_threshold_miss_top10_rate",
            "summary_avg_severity_gap_top10",
            "summary_same_dataset_top10_rate",
        ],
        required=True,
    )

    y_pair_candidates = [
        ("structured_mrr", "summary_mrr", "Structured - summarized MRR"),
        ("structured_recall@10", "summary_recall@10", "Structured - summarized Recall@10"),
        ("structured_mrr", "controlled_mrr", "Structured - control MRR"),
        ("structured_recall@10", "controlled_recall@10", "Structured - control Recall@10"),
    ]
    y_left = y_right = y_label = None
    for left, right, label in y_pair_candidates:
        if left in columns and right in columns:
            y_left, y_right, y_label = left, right, label
            break
    if y_left is None:
        raise ValueError("No usable diagnostic delta pair found in failure mode audit table.")

    x_values_by_group: defaultdict[str, list[float]] = defaultdict(list)
    y_values_by_group: defaultdict[str, list[float]] = defaultdict(list)

    for row in audit_rows:
        polarity = row.get("query_polarity", "").strip() or "unknown"
        x_value = to_float(row.get(x_column))
        left_value = to_float(row.get(y_left))
        right_value = to_float(row.get(y_right))
        y_value = None if left_value is None or right_value is None else left_value - right_value
        if x_value is None or y_value is None:
            continue
        x_values_by_group[polarity].append(x_value)
        y_values_by_group[polarity].append(y_value)

    color_map = {"failure": COLORS["orange"], "success": COLORS["blue"], "unknown": COLORS["slate"]}

    for polarity in ["failure", "success", "unknown"]:
        if polarity not in x_values_by_group:
            continue
        ax.scatter(
            x_values_by_group[polarity],
            y_values_by_group[polarity],
            s=30,
            alpha=0.68,
            color=color_map.get(polarity, COLORS["slate"]),
            edgecolor="white",
            linewidth=0.4,
            label=OUTCOME_LABELS.get(polarity, polarity.title()),
        )
        mean_x = safe_mean(x_values_by_group[polarity])
        mean_y = safe_mean(y_values_by_group[polarity])
        if mean_x is not None and mean_y is not None:
            ax.scatter(
                [mean_x],
                [mean_y],
                s=115,
                color=color_map.get(polarity, COLORS["slate"]),
                edgecolor=COLORS["dark"],
                linewidth=0.8,
                zorder=4,
            )

    ax.axhline(0.0, color=COLORS["slate"], linestyle="--", linewidth=1.0)
    ax.grid(True)
    ax.set_xlabel(label_with_linebreaks(x_column.replace("_", " "), width=22))
    ax.set_ylabel(y_label)
    ax.set_title("Failure-memory diagnostic scatter")
    ax.legend(loc="best", frameon=False)


def save_figure(fig: plt.Figure, filename: str) -> None:
    fig.savefig(figures_dir / filename, dpi=300, bbox_inches="tight", pad_inches=0.08)
    plt.close(fig)


def make_quality_figure(
    metadata: dict,
    aggregate_rows: list[dict],
    final_retrieval_rows: list[dict],
    hypothesis_quality_rows: list[dict],
) -> None:
    retrieval_rows = load_retrieval_rows(aggregate_rows, final_retrieval_rows)
    hypothesis_metrics = load_hypothesis_metrics(hypothesis_quality_rows)

    fig = plt.figure(figsize=(16.8, 8.8), constrained_layout=True)
    grid = fig.add_gridspec(1, 2, width_ratios=[1.7, 1.0])

    ax_left = fig.add_subplot(grid[0, 0])
    ax_right = fig.add_subplot(grid[0, 1])

    plot_quality_retrieval(ax_left, retrieval_rows, metadata)
    plot_quality_downstream(ax_right, hypothesis_metrics)

    save_figure(fig, "quality_by_task.png")


def make_mechanism_figure(
    per_query_rows: list[dict],
    paired_rows: list[dict],
    stronger_rows: list[dict],
    audit_rows: list[dict],
) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(15.5, 11.2), constrained_layout=True)

    plot_delta_boxplots(axes[0, 0], per_query_rows)
    plot_win_tie_loss(axes[0, 1], paired_rows)
    plot_stronger_baseline_heatmap(axes[1, 0], stronger_rows)
    plot_audit_scatter(axes[1, 1], audit_rows)

    save_figure(fig, "mechanism_diagnostics.png")


def main() -> None:
    configure_style()

    results_summary = read_json(RESULTS_SUMMARY_PATH)
    aggregate_rows = read_csv_rows(AGGREGATE_METRICS_PATH)
    paired_rows = read_csv_rows(PAIRED_TESTS_PATH)
    per_query_rows = read_csv_rows(PER_QUERY_PATH)
    audit_rows = read_csv_rows(FAILURE_AUDIT_PATH)
    final_retrieval_rows = read_csv_rows(FINAL_RETRIEVAL_PATH)
    hypothesis_quality_rows = read_csv_rows(HYPOTHESIS_QUALITY_PATH)
    stronger_rows = read_csv_rows(STRONGER_BASELINE_PATH)

    metadata = get_metadata(results_summary)

    make_quality_figure(
        metadata=metadata,
        aggregate_rows=aggregate_rows,
        final_retrieval_rows=final_retrieval_rows,
        hypothesis_quality_rows=hypothesis_quality_rows,
    )
    make_mechanism_figure(
        per_query_rows=per_query_rows,
        paired_rows=paired_rows,
        stronger_rows=stronger_rows,
        audit_rows=audit_rows,
    )


if __name__ == "__main__":
    main()