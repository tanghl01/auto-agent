from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any

import matplotlib as mpl

mpl.use("Agg", force=True)

import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"

TASK03_CLAIM_SUMMARY = Path("exp/revrun_20260514_224925_r01_task_03/claim_calibration_summary.json")
TASK03_RESULTS = Path("exp/revrun_20260514_224925_r01_task_03/results.json")
TASK03_TABLES = Path("exp/revrun_20260514_224925_r01_task_03/revision_tables.csv")
TASK02_PROTOCOL = Path("exp/revrun_20260514_224925_r01_task_02/baseline_vs_main_by_protocol.json")
TASK02_LOPO = Path("exp/revrun_20260514_224925_r01_task_02/lopo_robustness_summary.json")
TASK01_CHANNEL_LOO = Path("exp/revrun_20260514_224925_r01_task_01/channel_leave_one_out_metrics.json")

SAVE_DPI = 300

BLUE = "#2B6CB0"
GREEN = "#2F855A"
ORANGE = "#DD8A2E"
ORANGE_LIGHT = "#F2C38B"
SLATE = "#334155"
GRID = "#D7DEE8"
HEAT_NEG = "#D97706"
HEAT_ZERO = "#F8FAFC"
HEAT_POS = "#2B6CB0"

CONDITION_LABELS = {
    "Old pooled draft headline": "Old pooled draft",
    "Leakage-free main": "Leakage-free main",
    "Stronger structural baseline": "Structural baseline",
    "Leakage-free ablation file": "Ablation file",
}

CHANNEL_LABELS = {
    "protocol": "Protocol",
    "file_name": "File name",
    "function_name": "Function name",
    "line_span": "Line span",
    "normalized_category": "Category",
}

METRIC_LABELS = {
    "pair_f1": "Pair-F1",
    "adjusted_rand_index": "ARI",
    "exact_group_recovery_rate": "Exact recovery",
    "alert_reduction_rate": "Alert reduction",
    "split_reference_group_rate": "Split rate",
    "delta_pair_f1_from_combined": "Delta Pair-F1",
    "delta_ari_from_combined": "Delta ARI",
    "delta_exact_recovery_from_combined": "Delta exact recovery",
    "delta_split_rate_from_combined": "Delta split rate",
    "delta_pair_f1_main_minus_baseline": "Delta Pair-F1",
    "delta_exact_recovery_main_minus_baseline": "Delta exact recovery",
    "baseline_pair_f1": "Baseline Pair-F1",
    "main_pair_f1": "Main Pair-F1",
}

HEATMAP_METRICS = [
    "delta_pair_f1_from_combined",
    "delta_ari_from_combined",
    "delta_exact_recovery_from_combined",
    "delta_split_rate_from_combined",
]


def configure_style() -> None:
    mpl.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["STIX Two Text", "Times New Roman", "DejaVu Serif", "Times"],
            "mathtext.fontset": "stix",
            "font.size": 10.5,
            "axes.titlesize": 12,
            "axes.titleweight": "semibold",
            "axes.labelsize": 10.5,
            "axes.linewidth": 0.9,
            "axes.edgecolor": SLATE,
            "axes.facecolor": "white",
            "xtick.labelsize": 9.3,
            "ytick.labelsize": 9.3,
            "xtick.major.width": 0.8,
            "ytick.major.width": 0.8,
            "xtick.color": SLATE,
            "ytick.color": SLATE,
            "grid.color": GRID,
            "grid.linewidth": 0.7,
            "grid.alpha": 0.9,
            "lines.linewidth": 2.0,
            "patch.linewidth": 0.8,
            "legend.frameon": False,
            "legend.fontsize": 9,
            "figure.facecolor": "white",
            "savefig.facecolor": "white",
            "savefig.edgecolor": "white",
            "figure.constrained_layout.use": True,
        }
    )


def load_json(relative_path: Path) -> Any:
    path = project_root / relative_path
    if not path.exists():
        raise FileNotFoundError(f"Missing required artifact: {path}")
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_csv_rows(relative_path: Path) -> list[dict[str, str]]:
    path = project_root / relative_path
    if not path.exists():
        raise FileNotFoundError(f"Missing required artifact: {path}")
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def require_columns(rows: list[dict[str, str]], required: list[str], artifact_name: str) -> None:
    if not rows:
        raise ValueError(f"{artifact_name} is empty.")
    available = set(rows[0].keys())
    missing = [column for column in required if column not in available]
    if missing:
        raise ValueError(f"{artifact_name} is missing required columns: {missing}")


def parse_float(value: Any, default: float | None = None) -> float | None:
    if value is None:
        return default
    if isinstance(value, (int, float)):
        if isinstance(value, float) and math.isnan(value):
            return default
        return float(value)
    text = str(value).strip()
    if not text:
        return default
    try:
        return float(text)
    except ValueError:
        return default


def humanize_protocol(name: str) -> str:
    text = str(name).replace("_", " ").strip()
    return " ".join(part.upper() if part in {"v2", "sx"} else part.capitalize() for part in text.split())


def short_condition(name: str) -> str:
    return CONDITION_LABELS.get(name, name)


def humanize_channel(name: str) -> str:
    return CHANNEL_LABELS.get(name, str(name).replace("_", " ").title())


def panel_label(ax: plt.Axes, label: str) -> None:
    ax.text(
        0.0,
        0.995,
        label,
        transform=ax.transAxes,
        fontsize=12,
        fontweight="bold",
        color=SLATE,
        ha="left",
        va="top",
    )


def style_axis(ax: plt.Axes, grid_axis: str = "y") -> None:
    ax.set_axisbelow(True)
    ax.grid(True, axis=grid_axis, linestyle="-", linewidth=0.7)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(axis="both", pad=5)


def save_figure(fig: plt.Figure, filename: str) -> None:
    figures_dir.mkdir(parents=True, exist_ok=True)
    fig.savefig(figures_dir / filename, dpi=SAVE_DPI, pad_inches=0.18)
    plt.close(fig)


def filter_rows(
    rows: list[dict[str, str]],
    section: str | None = None,
    table: str | None = None,
    condition: str | None = None,
    metric: str | None = None,
) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for row in rows:
        if section is not None and row.get("section") != section:
            continue
        if table is not None and row.get("table") != table:
            continue
        if condition is not None and row.get("condition") != condition:
            continue
        if metric is not None and row.get("metric") != metric:
            continue
        out.append(row)
    return out


def table_metric_value(
    rows: list[dict[str, str]],
    section: str,
    table: str,
    condition: str,
    metric: str,
) -> float | None:
    matches = filter_rows(rows, section=section, table=table, condition=condition, metric=metric)
    values = [parse_float(row.get("value"), None) for row in matches]
    values = [value for value in values if value is not None]
    if not values:
        return None
    return sum(values) / len(values)


def build_headline_series(
    table_rows: list[dict[str, str]],
    task03_results: dict[str, Any],
    protocol_results: dict[str, Any],
) -> list[dict[str, Any]]:
    figure_summary = task03_results.get("figure_summary", {})
    ordered_conditions = figure_summary.get("comparison_conditions", [])
    fallback_conditions = [
        "Old pooled draft headline",
        "Leakage-free main",
        "Stronger structural baseline",
        "Leakage-free ablation file",
    ]
    conditions = ordered_conditions or fallback_conditions

    global_block = protocol_results.get("global", {})
    fallback_map: dict[str, dict[str, float | None]] = {
        "Leakage-free main": {
            "pair_f1": parse_float(global_block.get("main", {}).get("pair_f1")),
            "adjusted_rand_index": parse_float(global_block.get("main", {}).get("adjusted_rand_index")),
            "exact_group_recovery_rate": parse_float(global_block.get("main", {}).get("exact_group_recovery_rate")),
            "alert_reduction_rate": parse_float(global_block.get("main", {}).get("alert_reduction_rate")),
            "split_reference_group_rate": parse_float(global_block.get("main", {}).get("split_reference_group_rate")),
        },
        "Leakage-free ablation file": {
            "pair_f1": parse_float(global_block.get("main", {}).get("pair_f1")),
            "adjusted_rand_index": parse_float(global_block.get("main", {}).get("adjusted_rand_index")),
            "exact_group_recovery_rate": parse_float(global_block.get("main", {}).get("exact_group_recovery_rate")),
            "split_reference_group_rate": parse_float(global_block.get("main", {}).get("split_reference_group_rate")),
        },
        "Stronger structural baseline": {
            "pair_f1": parse_float(global_block.get("baseline", {}).get("pair_f1")),
            "adjusted_rand_index": parse_float(global_block.get("baseline", {}).get("adjusted_rand_index")),
            "exact_group_recovery_rate": parse_float(global_block.get("baseline", {}).get("exact_group_recovery_rate")),
            "alert_reduction_rate": parse_float(global_block.get("baseline", {}).get("alert_reduction_rate")),
            "split_reference_group_rate": parse_float(global_block.get("baseline", {}).get("split_reference_group_rate")),
        },
    }

    metrics = [
        "pair_f1",
        "adjusted_rand_index",
        "exact_group_recovery_rate",
        "alert_reduction_rate",
        "split_reference_group_rate",
    ]
    series: list[dict[str, Any]] = []
    for condition in conditions:
        row = {"condition": condition}
        for metric in metrics:
            value = table_metric_value(
                table_rows,
                section="headline_comparison",
                table="main_comparison",
                condition=condition,
                metric=metric,
            )
            if value is None:
                value = fallback_map.get(condition, {}).get(metric)
            row[metric] = value
        series.append(row)
    return series


def build_channel_ablation_matrix(
    channel_rows: list[dict[str, Any]],
    table_rows: list[dict[str, str]],
) -> tuple[list[str], list[str], list[list[float | None]]]:
    channels: list[str] = []
    matrix: dict[str, dict[str, float | None]] = {}

    if isinstance(channel_rows, list) and channel_rows:
        for row in channel_rows:
            channel = str(row.get("disabled_channel", "unknown"))
            channels.append(channel)
            matrix[channel] = {}
            for metric in HEATMAP_METRICS:
                matrix[channel][metric] = parse_float(row.get(metric))
    else:
        fallback_channels = sorted(
            {
                row["condition"]
                for row in filter_rows(table_rows, section="ablation_detail", table="leave_one_out")
                if row.get("condition")
            }
        )
        for channel in fallback_channels:
            channels.append(channel)
            matrix[channel] = {}
            for metric in HEATMAP_METRICS:
                matrix[channel][metric] = table_metric_value(
                    table_rows,
                    section="ablation_detail",
                    table="leave_one_out",
                    condition=channel,
                    metric=metric,
                )

    values = [[matrix[channel].get(metric) for metric in HEATMAP_METRICS] for channel in channels]
    return channels, HEATMAP_METRICS[:], values


def select_informative_protocol_rows(rows: list[dict[str, Any]], count_key: str) -> list[dict[str, Any]]:
    informative = [row for row in rows if (parse_float(row.get(count_key), 0.0) or 0.0) > 1.0]
    return informative or rows


def draw_quality_figure(
    table_rows: list[dict[str, str]],
    task03_results: dict[str, Any],
    protocol_results: dict[str, Any],
) -> None:
    headline_rows = build_headline_series(table_rows, task03_results, protocol_results)

    fig, axes = plt.subplots(
        1,
        2,
        figsize=(15.5, 8.2),
        constrained_layout=True,
        gridspec_kw={"width_ratios": [1.45, 1.05]},
    )
    ax_a, ax_b = axes

    quality_metrics = ["pair_f1", "adjusted_rand_index", "exact_group_recovery_rate"]
    metric_colors = [BLUE, GREEN, ORANGE]
    x_positions = list(range(len(headline_rows)))
    bar_width = 0.2
    offsets = [-bar_width, 0.0, bar_width]

    for idx, metric in enumerate(quality_metrics):
        xs = [x + offsets[idx] for x in x_positions]
        ys = [parse_float(row.get(metric), float("nan")) for row in headline_rows]
        ax_a.bar(
            xs,
            ys,
            width=bar_width,
            color=metric_colors[idx],
            edgecolor="white",
            label=METRIC_LABELS[metric],
            zorder=3,
        )
        for x, y in zip(xs, ys):
            if y is None or math.isnan(y):
                continue
            ax_a.text(
                x,
                min(y + 0.028, 1.035),
                f"{y:.3f}",
                ha="center",
                va="bottom",
                fontsize=8.1,
                color=SLATE,
                rotation=90,
            )

    ax_a.set_xticks(x_positions)
    ax_a.set_xticklabels([short_condition(row["condition"]) for row in headline_rows], rotation=16, ha="right")
    ax_a.set_ylim(0.0, 1.08)
    ax_a.set_ylabel("Score")
    ax_a.set_title("Benchmark Quality Comparison", pad=10)
    style_axis(ax_a, grid_axis="y")
    ax_a.legend(loc="upper right", ncols=1)
    panel_label(ax_a, "A")

    condition_labels = [short_condition(row["condition"]) for row in headline_rows]
    y_positions = list(range(len(condition_labels)))[::-1]
    label_to_y = {row["condition"]: y for row, y in zip(headline_rows, y_positions)}

    for row in headline_rows:
        y = label_to_y[row["condition"]]
        reduction = parse_float(row.get("alert_reduction_rate"))
        split_rate = parse_float(row.get("split_reference_group_rate"))
        if reduction is not None and split_rate is not None:
            ax_b.plot([reduction, split_rate], [y, y], color=GRID, linewidth=1.2, zorder=1)
        if reduction is not None:
            ax_b.scatter(reduction, y, s=76, color=GREEN, edgecolor="white", linewidth=0.8, zorder=3)
            ax_b.text(
                min(reduction + 0.025, 0.99),
                y + 0.12,
                f"{reduction:.3f}",
                color=GREEN,
                fontsize=8.1,
                va="center",
                ha="left",
            )
        if split_rate is not None:
            ax_b.scatter(split_rate, y, s=62, marker="s", color=ORANGE, edgecolor="white", linewidth=0.8, zorder=3)
            x_text = split_rate - 0.025 if split_rate > 0.15 else split_rate + 0.025
            ha = "right" if split_rate > 0.15 else "left"
            ax_b.text(x_text, y - 0.12, f"{split_rate:.3f}", color=ORANGE, fontsize=8.1, va="center", ha=ha)

    ax_b.set_yticks(y_positions)
    ax_b.set_yticklabels(condition_labels)
    ax_b.set_xlim(0.0, 1.02)
    ax_b.set_ylim(-0.55, len(condition_labels) - 0.45)
    ax_b.set_xlabel("Rate")
    ax_b.set_title("Reduction and Split Trade-offs", pad=10)
    style_axis(ax_b, grid_axis="x")
    ax_b.legend(
        handles=[
            Line2D([0], [0], marker="o", color="none", markerfacecolor=GREEN, markeredgecolor="white", markersize=8, label="Alert reduction"),
            Line2D([0], [0], marker="s", color="none", markerfacecolor=ORANGE, markeredgecolor="white", markersize=8, label="Split rate"),
        ],
        loc="lower right",
    )
    panel_label(ax_b, "B")

    save_figure(fig, "quality_by_task.png")


def draw_channel_heatmap(
    ax: plt.Axes,
    channel_rows: list[dict[str, Any]],
    table_rows: list[dict[str, str]],
) -> None:
    channels, metrics, values = build_channel_ablation_matrix(channel_rows, table_rows)

    finite_values = [value for row in values for value in row if value is not None]
    max_abs = max(abs(v) for v in finite_values) if finite_values else 1.0
    max_abs = max(max_abs, 0.05)

    plot_values = [[0.0 if value is None else value for value in row] for row in values]

    cmap = LinearSegmentedColormap.from_list("diagnostic_diverging", [HEAT_NEG, HEAT_ZERO, HEAT_POS])
    norm = TwoSlopeNorm(vmin=-max_abs, vcenter=0.0, vmax=max_abs)

    image = ax.imshow(plot_values, cmap=cmap, norm=norm, interpolation="nearest", aspect="equal")
    if hasattr(ax, "set_box_aspect"):
        n_rows = max(len(channels), 1)
        n_cols = max(len(metrics), 1)
        ax.set_box_aspect(n_rows / n_cols)

    ax.set_xticks(list(range(len(metrics))))
    ax.set_xticklabels([METRIC_LABELS.get(metric, metric) for metric in metrics], rotation=18, ha="right")
    ax.set_yticks(list(range(len(channels))))
    ax.set_yticklabels([humanize_channel(channel) for channel in channels])
    ax.set_title("Leave-One-Channel Diagnostics", pad=10)
    ax.tick_params(axis="both", length=0)

    for i, row in enumerate(values):
        for j, value in enumerate(row):
            label = "NA" if value is None else f"{value:+.3f}"
            text_color = "white" if value is not None and abs(value) > max_abs * 0.42 else SLATE
            ax.text(j, i, label, ha="center", va="center", fontsize=8.0, color=text_color)

    cbar = plt.colorbar(image, ax=ax, fraction=0.05, pad=0.03, shrink=0.92)
    cbar.set_label("Metric delta")
    panel_label(ax, "A")


def draw_protocol_delta_panel(ax: plt.Axes, protocol_results: dict[str, Any]) -> None:
    rows = protocol_results.get("per_protocol", [])
    if not isinstance(rows, list) or not rows:
        raise ValueError("baseline_vs_main_by_protocol.json does not contain usable per_protocol rows.")

    rows = select_informative_protocol_rows(rows, "alert_count")
    rows = sorted(rows, key=lambda row: parse_float(row.get("delta_pair_f1_main_minus_baseline"), 0.0) or 0.0)

    labels = [humanize_protocol(str(row.get("protocol", "unknown"))) for row in rows]
    deltas = [parse_float(row.get("delta_pair_f1_main_minus_baseline"), 0.0) or 0.0 for row in rows]
    sizes = [parse_float(row.get("alert_count"), 1.0) or 1.0 for row in rows]
    y = list(range(len(rows)))

    colors = [ORANGE if delta < 0 else BLUE for delta in deltas]
    ax.barh(y, deltas, color=colors, edgecolor="white", zorder=3)
    ax.axvline(0.0, color=SLATE, linewidth=1.0)
    ax.set_yticks(y)
    ax.set_yticklabels(labels)
    ax.set_xlabel("Main minus baseline Pair-F1")
    ax.set_title("Protocol-Level Pair-F1 Delta", pad=10)
    style_axis(ax, grid_axis="x")

    size_min = min(sizes) if sizes else 1.0
    size_max = max(sizes) if sizes else 1.0
    span = max(size_max - size_min, 1.0)
    for ypos, delta, alert_count in zip(y, deltas, sizes):
        marker_size = 34 + 86 * (alert_count - size_min) / span
        ax.scatter(delta, ypos, s=marker_size, color=SLATE, alpha=0.16, zorder=4)
        x_text = delta - 0.017 if delta < 0 else delta + 0.017
        ha = "right" if delta < 0 else "left"
        ax.text(x_text, ypos, f"{delta:+.3f}", va="center", ha=ha, fontsize=8.0, color=SLATE)

    ax.margins(y=0.08)
    ax.legend(
        handles=[
            Patch(facecolor=ORANGE, edgecolor="white", label="Main below baseline"),
            Patch(facecolor=BLUE, edgecolor="white", label="Main above baseline"),
        ],
        loc="lower right",
    )
    panel_label(ax, "B")


def draw_lopo_exact_recovery_panel(ax: plt.Axes, lopo_results: dict[str, Any]) -> None:
    rows = lopo_results.get("held_out_protocol_metrics", [])
    if not isinstance(rows, list) or not rows:
        raise ValueError("lopo_robustness_summary.json does not contain usable held_out_protocol_metrics rows.")

    rows = select_informative_protocol_rows(rows, "n_alerts")
    rows = sorted(rows, key=lambda row: parse_float(row.get("main", {}).get("exact_group_recovery_rate"), 0.0) or 0.0)

    labels = [humanize_protocol(str(row.get("held_out_protocol", "unknown"))) for row in rows]
    main_vals = [parse_float(row.get("main", {}).get("exact_group_recovery_rate"), 0.0) or 0.0 for row in rows]
    baseline_vals = [parse_float(row.get("baseline", {}).get("exact_group_recovery_rate"), 0.0) or 0.0 for row in rows]
    y = list(range(len(rows)))
    offset = 0.18

    ax.hlines(y, xmin=main_vals, xmax=baseline_vals, color=GRID, linewidth=1.3, zorder=1)
    ax.scatter(main_vals, [value - offset for value in y], s=60, color=BLUE, edgecolor="white", linewidth=0.7, zorder=3, label="Main")
    ax.scatter(baseline_vals, [value + offset for value in y], s=60, color=GREEN, edgecolor="white", linewidth=0.7, zorder=3, label="Baseline")

    for ypos, main_val, baseline_val in zip(y, main_vals, baseline_vals):
        main_ha = "right" if main_val > 0.18 else "left"
        main_x = main_val - 0.015 if main_val > 0.18 else main_val + 0.015
        ax.text(main_x, ypos - offset, f"{main_val:.3f}", fontsize=8.0, va="center", ha=main_ha, color=BLUE)
        ax.text(min(baseline_val + 0.015, 0.99), ypos + offset, f"{baseline_val:.3f}", fontsize=8.0, va="center", ha="left", color=GREEN)

    ax.set_yticks(y)
    ax.set_yticklabels(labels)
    ax.set_xlim(0.0, 1.02)
    ax.set_xlabel("Exact group recovery rate")
    ax.set_title("LOPO Exact Recovery", pad=10)
    style_axis(ax, grid_axis="x")
    ax.margins(y=0.08)
    ax.legend(loc="lower right")
    panel_label(ax, "C")


def bootstrap_triplet(summary: dict[str, Any], key: str) -> tuple[float, float, float] | None:
    block = summary.get(key, {})
    mean = parse_float(block.get("mean"))
    lower = parse_float(block.get("ci_lower"))
    upper = parse_float(block.get("ci_upper"))
    if mean is None or lower is None or upper is None:
        return None
    return mean, lower, upper


def draw_bootstrap_panel(ax: plt.Axes, lopo_results: dict[str, Any]) -> None:
    summary = lopo_results.get("bootstrap_summary", {})
    candidates = [
        "baseline_pair_f1",
        "main_pair_f1",
        "delta_pair_f1_main_minus_baseline",
        "delta_exact_recovery_main_minus_baseline",
    ]
    rows: list[tuple[str, float, float, float]] = []
    for key in candidates:
        triple = bootstrap_triplet(summary, key)
        if triple is not None:
            mean, lower, upper = triple
            rows.append((METRIC_LABELS.get(key, key), mean, lower, upper))

    if not rows:
        raise ValueError("No usable bootstrap summary rows were found in lopo_robustness_summary.json.")

    y = list(range(len(rows)))[::-1]
    colors = [GREEN, BLUE, ORANGE, ORANGE_LIGHT][: len(rows)]

    for ypos, (label, mean, lower, upper), color in zip(y, rows, colors):
        ax.plot([lower, upper], [ypos, ypos], color=color, linewidth=2.2, solid_capstyle="round", zorder=2)
        ax.scatter(mean, ypos, s=68, color=color, edgecolor="white", linewidth=0.8, zorder=3)
        text_x = min(max(mean + 0.018, -0.285), 0.985)
        ax.text(text_x, ypos + 0.12, f"{mean:.3f}", fontsize=8.0, color=SLATE, ha="left")

    ax.axvline(0.0, color=GRID, linewidth=1.0, zorder=1)
    ax.set_yticks(y)
    ax.set_yticklabels([label for label, _, _, _ in rows])
    ax.set_xlim(-0.30, 1.02)
    ax.set_xlabel("Mean with 95% bootstrap interval")
    ax.set_title("LOPO Bootstrap Summary", pad=10)
    style_axis(ax, grid_axis="x")
    ax.margins(y=0.12)
    panel_label(ax, "D")


def draw_mechanism_diagnostics(
    table_rows: list[dict[str, str]],
    channel_rows: list[dict[str, Any]],
    protocol_results: dict[str, Any],
    lopo_results: dict[str, Any],
) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(14.2, 10.8), constrained_layout=True)
    ax_a, ax_b, ax_c, ax_d = axes.flatten()

    draw_channel_heatmap(ax_a, channel_rows, table_rows)
    draw_protocol_delta_panel(ax_b, protocol_results)
    draw_lopo_exact_recovery_panel(ax_c, lopo_results)
    draw_bootstrap_panel(ax_d, lopo_results)

    save_figure(fig, "mechanism_diagnostics.png")


def main() -> None:
    configure_style()

    table_rows = load_csv_rows(TASK03_TABLES)
    require_columns(
        table_rows,
        ["section", "table", "condition", "metric", "value", "formatted_value", "source"],
        str(TASK03_TABLES),
    )

    task03_results = load_json(TASK03_RESULTS)
    _ = load_json(TASK03_CLAIM_SUMMARY)
    protocol_results = load_json(TASK02_PROTOCOL)
    lopo_results = load_json(TASK02_LOPO)
    channel_rows = load_json(TASK01_CHANNEL_LOO)

    draw_quality_figure(table_rows, task03_results, protocol_results)
    draw_mechanism_diagnostics(table_rows, channel_rows, protocol_results, lopo_results)


if __name__ == "__main__":
    main()