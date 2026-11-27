from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Tuple

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def load_csv_rows(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def to_float(value: Any, default: float | None = None) -> float | None:
    if value is None or value == "":
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if math.isnan(number):
        return default
    return number


def to_int(value: Any, default: int | None = None) -> int | None:
    if value is None or value == "":
        return default
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def ensure_paths_exist(paths: Sequence[Path]) -> None:
    missing = [str(path) for path in paths if not path.exists()]
    if missing:
        raise FileNotFoundError("Missing required artifact(s):\n" + "\n".join(missing))


def label_case(text: str) -> str:
    mapping = {
        "lit_only": "Literature Only",
        "lit_plus_random_failures": "Literature + Random Failures",
        "unstructured_failures": "Unstructured Failures",
        "rule_filtered": "Rule-Filtered Failures",
        "mechanism_filtered": "Mechanism-Filtered Failures",
        "context_matched_non_mechanistic": "Context-Matched Non-Mechanistic",
        "raw_problem_candidates": "Raw Problem\nCandidates",
        "topic_stratified_test_split": "Held-Out Test\nSubset",
        "baseline_generation_parseable_problems": "Parseable\nBaseline Problems",
        "random_failure_generation_parseable_problems": "Parseable Random-\nFailure Problems",
        "mechanism_filtered_generation_parseable_problems": "Parseable Mechanism-\nFiltered Problems",
        "scored_in_task06": "Scored in\nTask 06",
        "paired_problem_comparisons": "Validated Paired\nComparisons",
        "novelty_score": "Novelty",
        "feasibility_score": "Feasibility",
        "actionability_score": "Actionability",
        "failure_avoidance_score": "Failure Avoidance",
        "overall_score": "Overall Quality",
        "mechanism_alignment_score": "Mechanism Alignment",
        "retrieved_mechanism_overlap_score": "Retrieved Mechanism Overlap",
    }
    if text in mapping:
        return mapping[text]
    return text.replace("_", " ").title()


def short_topic(text: str, width: int = 24) -> str:
    if len(text) <= width:
        return text
    truncated = text[: width - 1].rstrip()
    return truncated + "…"


def metric_keys(base_metric: str) -> Tuple[str, str, str]:
    return (
        f"{base_metric}_mean",
        f"{base_metric}_ci_low",
        f"{base_metric}_ci_high",
    )


def get_numeric_metric(
    row: Dict[str, Any],
    preferred_metric: str,
    fallback_metrics: Sequence[str] | None = None,
) -> Tuple[str | None, float | None]:
    candidates = [preferred_metric]
    if fallback_metrics:
        candidates.extend(fallback_metrics)
    for metric in candidates:
        value = to_float(row.get(metric))
        if value is not None:
            return metric, value
    return None, None


def get_condition_rows_from_summary(
    results_summary: Dict[str, Any],
    rerun_results: Dict[str, Any],
) -> List[Dict[str, Any]]:
    rows_by_condition: Dict[str, Dict[str, Any]] = {}
    for row in results_summary.get("tasks", {}).get("task_06", {}).get("condition_summary", []):
        condition = row.get("condition")
        if condition:
            rows_by_condition[condition] = dict(row)

    rerun_metric_rows = rerun_results.get("metrics", {}).get("condition_summary", [])
    for row in rerun_metric_rows:
        condition = row.get("condition")
        if condition:
            rows_by_condition[condition] = dict(row)

    ordered_conditions = [
        "lit_only",
        "lit_plus_random_failures",
        "unstructured_failures",
        "rule_filtered",
        "mechanism_filtered",
        "context_matched_non_mechanistic",
    ]
    return [rows_by_condition[c] for c in ordered_conditions if c in rows_by_condition]


def build_condition_color_map() -> Dict[str, str]:
    return {
        "lit_only": "#4C78A8",
        "lit_plus_random_failures": "#F58518",
        "unstructured_failures": "#F2A541",
        "rule_filtered": "#54A24B",
        "mechanism_filtered": "#1B7F3B",
        "context_matched_non_mechanistic": "#2E86AB",
    }


def set_academic_style() -> None:
    plt.rcParams.update(
        {
            "figure.dpi": 150,
            "savefig.dpi": 300,
            "font.family": "serif",
            "font.serif": ["DejaVu Serif", "Times New Roman", "Times"],
            "mathtext.fontset": "dejavuserif",
            "axes.linewidth": 0.8,
            "axes.titlesize": 12,
            "axes.labelsize": 10.5,
            "xtick.labelsize": 9,
            "ytick.labelsize": 9,
            "legend.fontsize": 8.5,
            "lines.linewidth": 1.8,
            "grid.linewidth": 0.6,
            "grid.alpha": 0.22,
            "axes.grid": False,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )


def plot_interval_panel(
    ax: plt.Axes,
    rows: Sequence[Dict[str, Any]],
    metric: str,
    fallback_metrics: Sequence[str],
    colors: Dict[str, str],
    show_ylabels: bool = False,
) -> None:
    labels: List[str] = []
    means: List[float] = []
    lows: List[float] = []
    highs: List[float] = []
    color_values: List[str] = []

    for row in rows:
        condition = row.get("condition", "")
        mean_key, low_key, high_key = metric_keys(metric)
        chosen_metric = metric
        mean = to_float(row.get(mean_key))
        low = to_float(row.get(low_key))
        high = to_float(row.get(high_key))

        if mean is None:
            chosen_metric, mean = get_numeric_metric(
                row,
                preferred_metric=mean_key,
                fallback_metrics=[f"{m}_mean" for m in fallback_metrics],
            )
            if chosen_metric is not None:
                metric_base = chosen_metric[:-5]
                low = to_float(row.get(f"{metric_base}_ci_low"), mean)
                high = to_float(row.get(f"{metric_base}_ci_high"), mean)

        if mean is None:
            continue

        if low is None:
            low = mean
        if high is None:
            high = mean

        labels.append(label_case(condition))
        means.append(mean)
        lows.append(low)
        highs.append(high)
        color_values.append(colors.get(condition, "#4C78A8"))

    positions = list(range(len(labels)))[::-1]
    for y, label, mean, low, high, color in zip(positions, labels, means, lows, highs, color_values):
        ax.hlines(y, low, high, color=color, linewidth=2.4, alpha=0.95, zorder=2)
        ax.scatter(mean, y, s=44, color=color, edgecolor="white", linewidth=0.6, zorder=3)
        if show_ylabels:
            ax.text(
                0.0,
                y,
                label,
                transform=ax.get_yaxis_transform(),
                ha="right",
                va="center",
                fontsize=9,
            )

    all_values = lows + highs
    if all_values:
        xmin = max(0.0, min(all_values) - 0.03)
        xmax = min(1.0, max(all_values) + 0.03)
        ax.set_xlim(xmin, xmax)

    ax.set_ylim(-0.7, len(labels) - 0.3)
    ax.set_yticks(positions)
    ax.set_yticklabels([""] * len(positions))
    ax.grid(axis="x", color="#8A8A8A", alpha=0.24)
    ax.set_xlabel("Mean score")
    ax.set_title(label_case(metric))


def create_quality_figure(
    figures_dir: Path,
    results_summary: Dict[str, Any],
    rerun_results: Dict[str, Any],
    task02_results: Dict[str, Any],
) -> None:
    condition_rows = get_condition_rows_from_summary(results_summary, rerun_results)
    colors = build_condition_color_map()

    fig, axes = plt.subplots(1, 3, figsize=(15.2, 7.1), constrained_layout=True, sharey=True)

    plot_interval_panel(
        axes[0],
        condition_rows,
        metric="overall_score",
        fallback_metrics=["novelty_score", "feasibility_score"],
        colors=colors,
        show_ylabels=True,
    )
    plot_interval_panel(
        axes[1],
        condition_rows,
        metric="novelty_score",
        fallback_metrics=["overall_score", "diversity_contribution"],
        colors=colors,
        show_ylabels=False,
    )
    plot_interval_panel(
        axes[2],
        condition_rows,
        metric="failure_avoidance_score",
        fallback_metrics=["mechanism_alignment_score", "overall_score"],
        colors=colors,
        show_ylabels=False,
    )

    n_pairs = task02_results.get("counts", {}).get("test_problems")
    paired_rows = task02_results.get("counts", {}).get("paired_rows")
    title_suffix = []
    if n_pairs is not None:
        title_suffix.append(f"{n_pairs} held-out problems")
    if paired_rows is not None:
        title_suffix.append(f"{paired_rows} paired comparison rows")
    fig.suptitle(
        "Held-Out Idea Quality Across Retrieval Conditions"
        + (f" ({', '.join(title_suffix)})" if title_suffix else ""),
        fontsize=14,
        y=1.02,
    )

    legend_handles = [
        Patch(facecolor="#4C78A8", edgecolor="none", label="Literature-only baseline"),
        Patch(facecolor="#F58518", edgecolor="none", label="Non-mechanistic failure baselines"),
        Patch(facecolor="#54A24B", edgecolor="none", label="Failure-filtered variants"),
        Patch(facecolor="#2E86AB", edgecolor="none", label="Context-matched rerun baseline"),
    ]
    axes[1].legend(
        handles=legend_handles,
        loc="lower center",
        bbox_to_anchor=(0.5, -0.22),
        ncol=2,
        frameon=False,
    )

    output_path = figures_dir / "quality_by_task.png"
    fig.savefig(output_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def stage_rows_from_task02(
    task02_results: Dict[str, Any],
    dataset_accounting_rows: Sequence[Dict[str, Any]],
    task01_results: Dict[str, Any],
) -> List[Dict[str, Any]]:
    rows = [dict(row) for row in task02_results.get("dataset_accounting", [])]
    if not rows:
        rows = [dict(row) for row in dataset_accounting_rows]

    if not rows:
        counts = task02_results.get("counts", {})
        task01_counts = task01_results.get("counts", {})
        raw_count = counts.get("raw_problem_candidates", task01_counts.get("problem_record_count"))
        test_count = counts.get("test_problems", task01_counts.get("test_problem_count"))
        paired_count = counts.get("paired_rows")
        provisional = [
            {"stage": "raw_problem_candidates", "count": raw_count, "retention_from_raw": 1.0},
            {
                "stage": "topic_stratified_test_split",
                "count": test_count,
                "retention_from_raw": (test_count / raw_count) if raw_count and test_count is not None else None,
            },
            {
                "stage": "paired_problem_comparisons",
                "count": paired_count,
                "retention_from_raw": (paired_count / raw_count) if raw_count and paired_count is not None else None,
            },
        ]
        rows = [row for row in provisional if row["count"] is not None]

    normalized: List[Dict[str, Any]] = []
    for row in rows:
        normalized.append(
            {
                "stage": row.get("stage", ""),
                "count": to_int(row.get("count")),
                "retention_from_raw": to_float(row.get("retention_from_raw")),
            }
        )
    return [row for row in normalized if row["count"] is not None]


def plot_accounting_panel(
    ax: plt.Axes,
    task02_results: Dict[str, Any],
    dataset_accounting_rows: Sequence[Dict[str, Any]],
    task01_results: Dict[str, Any],
) -> None:
    rows = stage_rows_from_task02(task02_results, dataset_accounting_rows, task01_results)
    if not rows:
        ax.set_axis_off()
        return

    counts = [row["count"] for row in rows]
    labels = [label_case(row["stage"]) for row in rows]
    retentions = [row["retention_from_raw"] for row in rows]

    positions = list(range(len(labels)))[::-1]
    bars = ax.barh(
        positions,
        counts,
        color=["#9ECAE1", "#6BAED6", "#4292C6", "#3182BD", "#2171B5", "#08519C", "#08306B"][: len(labels)],
        edgecolor="white",
        linewidth=0.8,
        height=0.72,
    )
    ax.set_yticks(positions)
    ax.set_yticklabels(labels)
    ax.set_xlabel("Problem count")
    ax.set_title("A. Survivorship-Audited Dataset Accounting")
    ax.grid(axis="x", color="#8A8A8A", alpha=0.22)

    max_count = max(counts) if counts else 1
    ax.set_xlim(0, max_count * 1.22)

    for bar, count, retention in zip(bars, counts, retentions):
        annotation = f"{count}"
        if retention is not None:
            annotation += f" ({retention * 100:.1f}%)"
        ax.text(
            bar.get_width() + max_count * 0.02,
            bar.get_y() + bar.get_height() / 2,
            annotation,
            va="center",
            ha="left",
            fontsize=8.5,
        )

    raw_failures = task02_results.get("counts", {}).get("raw_failure_candidates")
    if raw_failures is None:
        raw_failures = task01_results.get("counts", {}).get("failure_candidate_count")
    if raw_failures is not None:
        ax.text(
            0.98,
            0.03,
            f"Failure pool: {raw_failures}",
            transform=ax.transAxes,
            ha="right",
            va="bottom",
            fontsize=8.5,
            color="#4A4A4A",
        )


def heatmap_source_rows(
    task02_results: Dict[str, Any],
    paired_table_rows: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    rows = [dict(row) for row in task02_results.get("paired_comparison_summary", [])]
    if rows:
        return rows
    return [dict(row) for row in paired_table_rows]


def plot_pairwise_heatmap(
    ax: plt.Axes,
    task02_results: Dict[str, Any],
    paired_table_rows: Sequence[Dict[str, Any]],
) -> None:
    rows = heatmap_source_rows(task02_results, paired_table_rows)
    if not rows:
        ax.set_axis_off()
        return

    preferred_metric_order = [
        "overall_score",
        "failure_avoidance_score",
        "novelty_score",
        "feasibility_score",
        "actionability_score",
    ]
    preferred_condition_order = [
        "lit_only",
        "lit_plus_random_failures",
        "unstructured_failures",
        "rule_filtered",
    ]

    available_metrics = []
    available_conditions = []
    for metric in preferred_metric_order:
        if any(row.get("metric") == metric for row in rows):
            available_metrics.append(metric)
    for condition in preferred_condition_order:
        if any(row.get("condition_b") == condition for row in rows):
            available_conditions.append(condition)

    if not available_metrics:
        available_metrics = sorted({str(row.get("metric")) for row in rows if row.get("metric")})
    if not available_conditions:
        available_conditions = sorted({str(row.get("condition_b")) for row in rows if row.get("condition_b")})

    lookup: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for row in rows:
        metric = str(row.get("metric"))
        comparator = str(row.get("condition_b"))
        if not metric or not comparator:
            continue
        lookup[(comparator, metric)] = row

    matrix: List[List[float]] = []
    annotation_matrix: List[List[str]] = []
    for comparator in available_conditions:
        row_values: List[float] = []
        row_ann: List[str] = []
        for metric in available_metrics:
            entry = lookup.get((comparator, metric), {})
            value = to_float(entry.get("mean_diff_a_minus_b"), 0.0) or 0.0
            p_bh = to_float(entry.get("permutation_p_value_bh"))
            star = "*" if p_bh is not None and p_bh < 0.05 else ""
            row_values.append(value)
            row_ann.append(f"{value:+.03f}{star}")
        matrix.append(row_values)
        annotation_matrix.append(row_ann)

    max_abs = max((abs(v) for row in matrix for v in row), default=0.1)
    max_abs = max(max_abs, 0.02)
    cmap = LinearSegmentedColormap.from_list(
        "orange_white_green",
        ["#F58518", "#FFF9F2", "#1B7F3B"],
        N=256,
    )
    im = ax.imshow(matrix, cmap=cmap, vmin=-max_abs, vmax=max_abs, interpolation="nearest", aspect="equal")
    ax.set_title("B. Paired Improvement of Mechanism-Filtered Retrieval")
    ax.set_xticks(range(len(available_metrics)))
    ax.set_xticklabels([label_case(metric) for metric in available_metrics], rotation=25, ha="right")
    ax.set_yticks(range(len(available_conditions)))
    ax.set_yticklabels([label_case(cond) for cond in available_conditions])

    for i in range(len(available_conditions)):
        for j in range(len(available_metrics)):
            value = matrix[i][j]
            text_color = "#1F1F1F" if abs(value) < max_abs * 0.48 else "white"
            ax.text(j, i, annotation_matrix[i][j], ha="center", va="center", fontsize=8.5, color=text_color)

    cbar = plt.colorbar(im, ax=ax, fraction=0.046, pad=0.03)
    cbar.set_label("Mean difference: mechanism-filtered minus comparator", fontsize=8.8)
    cbar.ax.tick_params(labelsize=8)


def choose_mechanism_panel_metrics(condition_rows: Sequence[Dict[str, Any]]) -> Tuple[str, str]:
    first_choice = "mechanism_alignment_score"
    second_choice = "retrieved_mechanism_overlap_score"

    first_present = any(to_float(row.get(f"{first_choice}_mean")) is not None for row in condition_rows)
    second_present = any(to_float(row.get(f"{second_choice}_mean")) is not None for row in condition_rows)

    if not first_present:
        first_choice = "failure_avoidance_score"
    if not second_present:
        second_choice = "overall_score"
    return first_choice, second_choice


def plot_mechanism_metric_panel(
    ax: plt.Axes,
    condition_rows: Sequence[Dict[str, Any]],
) -> None:
    if not condition_rows:
        ax.set_axis_off()
        return

    conditions = [
        "lit_only",
        "unstructured_failures",
        "rule_filtered",
        "mechanism_filtered",
        "context_matched_non_mechanistic",
    ]
    row_lookup = {row.get("condition"): row for row in condition_rows if row.get("condition")}
    rows = [row_lookup[c] for c in conditions if c in row_lookup]

    metric_a, metric_b = choose_mechanism_panel_metrics(rows)
    labels = [label_case(row["condition"]) for row in rows]
    x_positions = list(range(len(rows)))
    width = 0.34

    values_a = [to_float(row.get(f"{metric_a}_mean"), 0.0) or 0.0 for row in rows]
    values_b = [to_float(row.get(f"{metric_b}_mean"), 0.0) or 0.0 for row in rows]

    bars_a = ax.bar(
        [x - width / 2 for x in x_positions],
        values_a,
        width=width,
        color="#4C78A8",
        edgecolor="white",
        linewidth=0.7,
        label=label_case(metric_a),
    )
    bars_b = ax.bar(
        [x + width / 2 for x in x_positions],
        values_b,
        width=width,
        color="#54A24B",
        edgecolor="white",
        linewidth=0.7,
        label=label_case(metric_b),
    )

    ax.set_xticks(x_positions)
    ax.set_xticklabels(labels, rotation=28, ha="right")
    ax.set_ylim(0, max(values_a + values_b + [0.05]) * 1.2)
    ax.set_ylabel("Mean score")
    ax.set_title("C. Mechanism-Specific Retrieval Diagnostics")
    ax.grid(axis="y", color="#8A8A8A", alpha=0.22)
    ax.legend(loc="upper left", frameon=False)

    for bars in (bars_a, bars_b):
        for bar in bars:
            height = bar.get_height()
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                height + ax.get_ylim()[1] * 0.018,
                f"{height:.2f}",
                ha="center",
                va="bottom",
                fontsize=8,
            )


def topic_pairs_from_summary(results_summary: Dict[str, Any]) -> List[Dict[str, Any]]:
    topic_rows = results_summary.get("tasks", {}).get("task_06", {}).get("topic_summary", [])
    grouped: Dict[str, Dict[str, Dict[str, Any]]] = defaultdict(dict)
    for row in topic_rows:
        topic = row.get("topic")
        condition = row.get("condition")
        if topic and condition:
            grouped[str(topic)][str(condition)] = dict(row)

    preferred_metric = "failure_avoidance_score_mean"
    fallback_metric = "overall_score_mean"

    pairs: List[Dict[str, Any]] = []
    for topic, by_condition in grouped.items():
        if "lit_only" not in by_condition or "mechanism_filtered" not in by_condition:
            continue
        lit_row = by_condition["lit_only"]
        mech_row = by_condition["mechanism_filtered"]
        lit = to_float(lit_row.get(preferred_metric))
        mech = to_float(mech_row.get(preferred_metric))
        metric_used = preferred_metric
        if lit is None or mech is None:
            lit = to_float(lit_row.get(fallback_metric))
            mech = to_float(mech_row.get(fallback_metric))
            metric_used = fallback_metric
        if lit is None or mech is None:
            continue
        pairs.append(
            {
                "topic": topic,
                "lit": lit,
                "mechanism": mech,
                "diff": mech - lit,
                "metric_used": metric_used,
            }
        )

    pairs.sort(key=lambda row: abs(row["diff"]), reverse=True)
    return pairs


def plot_topic_slope_panel(ax: plt.Axes, results_summary: Dict[str, Any]) -> None:
    pairs = topic_pairs_from_summary(results_summary)
    if not pairs:
        ax.set_axis_off()
        return

    selected = pairs[:12]
    selected.sort(key=lambda row: row["mechanism"])

    x_left = 0.0
    x_right = 1.0
    y_values = [row["lit"] for row in selected] + [row["mechanism"] for row in selected]
    y_min = max(0.0, min(y_values) - 0.05)
    y_max = min(1.0, max(y_values) + 0.05)

    for row in selected:
        color = "#1B7F3B" if row["diff"] >= 0 else "#F58518"
        ax.plot([x_left, x_right], [row["lit"], row["mechanism"]], color=color, alpha=0.9, linewidth=1.9)
        ax.scatter([x_left], [row["lit"]], color="#4C78A8", s=22, zorder=3)
        ax.scatter([x_right], [row["mechanism"]], color=color, s=24, zorder=3)
        ax.text(
            x_right + 0.05,
            row["mechanism"],
            short_topic(row["topic"]),
            fontsize=8.1,
            va="center",
            ha="left",
            color="#2F2F2F",
        )

    metric_used = selected[0]["metric_used"]
    ax.set_xlim(-0.15, 1.85)
    ax.set_ylim(y_min, y_max)
    ax.set_xticks([x_left, x_right])
    ax.set_xticklabels(["Literature Only", "Mechanism-Filtered"])
    ax.set_ylabel("Topic-level mean score")
    ax.set_title(f"D. Largest Topic Shifts in {label_case(metric_used[:-5])}")
    ax.grid(axis="y", color="#8A8A8A", alpha=0.22)

    legend_handles = [
        Line2D([0], [0], color="#1B7F3B", lw=2, label="Improved under mechanism filtering"),
        Line2D([0], [0], color="#F58518", lw=2, label="Declined under mechanism filtering"),
    ]
    ax.legend(handles=legend_handles, loc="lower left", frameon=False)


def create_mechanism_diagnostics_figure(
    figures_dir: Path,
    results_summary: Dict[str, Any],
    rerun_results: Dict[str, Any],
    task01_results: Dict[str, Any],
    task02_results: Dict[str, Any],
    dataset_accounting_rows: Sequence[Dict[str, Any]],
    paired_table_rows: Sequence[Dict[str, Any]],
) -> None:
    condition_rows = get_condition_rows_from_summary(results_summary, rerun_results)

    fig, axes = plt.subplots(2, 2, figsize=(13.8, 10.4), constrained_layout=True)

    plot_accounting_panel(axes[0, 0], task02_results, dataset_accounting_rows, task01_results)
    plot_pairwise_heatmap(axes[0, 1], task02_results, paired_table_rows)
    plot_mechanism_metric_panel(axes[1, 0], condition_rows)
    plot_topic_slope_panel(axes[1, 1], results_summary)

    output_path = figures_dir / "mechanism_diagnostics.png"
    fig.savefig(output_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    project_root = Path(__file__).resolve().parents[2]
    paper_dir = Path(__file__).resolve().parent
    figures_dir = paper_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    artifact_paths = {
        "results_summary": project_root / "exp/results_summary.json",
        "task01_results": project_root / "exp/task_01/results.json",
        "rerun_task01_results": project_root / "exp/revrun_20260420_123515_r01_task_01/results.json",
        "task02_results": project_root / "exp/revrun_20260420_123515_r01_task_02/results.json",
        "task02_dataset_accounting": project_root / "exp/revrun_20260420_123515_r01_task_02/dataset_accounting_table.csv",
        "task02_paired_table": project_root / "exp/revrun_20260420_123515_r01_task_02/paired_comparison_table.csv",
    }
    ensure_paths_exist(list(artifact_paths.values()))

    set_academic_style()

    results_summary = load_json(artifact_paths["results_summary"])
    task01_results = load_json(artifact_paths["task01_results"])
    rerun_task01_results = load_json(artifact_paths["rerun_task01_results"])
    task02_results = load_json(artifact_paths["task02_results"])
    task02_dataset_accounting = load_csv_rows(artifact_paths["task02_dataset_accounting"])
    task02_paired_table = load_csv_rows(artifact_paths["task02_paired_table"])

    create_quality_figure(figures_dir, results_summary, rerun_task01_results, task02_results)
    create_mechanism_diagnostics_figure(
        figures_dir,
        results_summary,
        rerun_task01_results,
        task01_results,
        task02_results,
        task02_dataset_accounting,
        task02_paired_table,
    )


if __name__ == "__main__":
    main()