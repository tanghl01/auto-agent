#!/usr/bin/env python3
from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.lines import Line2D

TASKS = ["qa", "summarization"]
MAIN_METHODS = ["extractive", "abstractive", "hybrid"]
DIAGNOSTIC_METHODS = ["extractive", "abstractive", "hybrid", "score_baseline", "select_first", "truncation"]
TARGET_RATIOS = (0.35, 0.55)
SAVE_DPI = 300

TASK_LABELS = {
    "qa": "Question Answering",
    "summarization": "Summarization",
}

METHOD_LABELS = {
    "uncompressed": "Uncompressed",
    "extractive": "Extractive",
    "abstractive": "Abstractive",
    "hybrid": "Hybrid",
    "score_baseline": "Score Baseline",
    "select_first": "Select First",
    "truncation": "Truncation",
}

METHOD_COLORS = {
    "extractive": "#1f5aa6",
    "abstractive": "#2f9d57",
    "hybrid": "#d9822b",
    "score_baseline": "#5b8cc0",
    "select_first": "#79b86d",
    "truncation": "#e7a35c",
    "uncompressed": "#4b5563",
}

TASK_MARKERS = {
    "qa": "o",
    "summarization": "s",
}

TASK_BAR_COLORS = {
    "qa": "#1f5aa6",
    "summarization": "#d9822b",
}


def configure_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["DejaVu Serif", "Times New Roman", "Times", "Liberation Serif"],
            "mathtext.fontset": "dejavuserif",
            "axes.titlesize": 12,
            "axes.labelsize": 11,
            "xtick.labelsize": 10,
            "ytick.labelsize": 10,
            "legend.fontsize": 9,
            "axes.linewidth": 0.8,
            "lines.linewidth": 2.0,
            "lines.markersize": 6.8,
            "grid.color": "#d5d9de",
            "grid.linewidth": 0.7,
            "grid.alpha": 0.6,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
            "savefig.edgecolor": "white",
        }
    )


def load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_jsonl(path: Path) -> list[dict]:
    rows: list[dict] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def ensure_keys(rows: list[dict], required: set[str], path: Path) -> None:
    if not rows:
        raise ValueError(f"No rows found in {path}")
    present: set[str] = set()
    for row in rows:
        present.update(row.keys())
    missing = sorted(required - present)
    if missing:
        raise ValueError(f"Missing required fields in {path}: {', '.join(missing)}")


def clamp_limits(values: list[float], pad_fraction: float = 0.08) -> tuple[float, float]:
    clean = [v for v in values if v is not None and not math.isnan(v)]
    if not clean:
        return 0.0, 1.0
    vmin = min(clean)
    vmax = max(clean)
    if math.isclose(vmin, vmax):
        delta = max(abs(vmin) * pad_fraction, 1.0)
        return vmin - delta, vmax + delta
    pad = (vmax - vmin) * pad_fraction
    return vmin - pad, vmax + pad


def pick_summarization_metric(rows: list[dict]) -> str:
    for candidate in ("rougel", "rouge1", "f1"):
        for row in rows:
            if row.get("task") == "summarization" and row.get(candidate) is not None:
                return candidate
    return "f1"


def quality_value(row: dict, summarization_metric: str) -> float:
    if row.get("task") == "qa":
        value = row.get("f1")
        return float(value) if value is not None else 0.0
    preferred = row.get(summarization_metric)
    if preferred is not None:
        return float(preferred)
    for fallback in ("rougel", "rouge1", "f1"):
        value = row.get(fallback)
        if value is not None:
            return float(value)
    return 0.0


def style_axis(ax, y_grid: bool = True) -> None:
    if y_grid:
        ax.grid(True, axis="y")
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def save_figure(fig: plt.Figure, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=SAVE_DPI)
    plt.close(fig)


def aggregate_runs(rows: list[dict], summarization_metric: str) -> tuple[dict, dict]:
    grouped: dict[tuple[str, str, float], dict[str, float]] = defaultdict(
        lambda: {
            "n": 0,
            "quality_sum": 0.0,
            "realized_sum": 0.0,
            "latency_sum": 0.0,
            "input_sum": 0.0,
        }
    )
    examples_by_task: dict[str, set[str]] = defaultdict(set)

    for row in rows:
        task = row.get("task")
        method = row.get("method")
        if task not in TASKS or method is None:
            continue

        target_ratio = float(row.get("target_ratio", 0.0))
        key = (task, method, target_ratio)
        grouped[key]["n"] += 1
        grouped[key]["quality_sum"] += quality_value(row, summarization_metric)
        grouped[key]["realized_sum"] += float(row.get("realized_ratio", 0.0))
        grouped[key]["latency_sum"] += float(row.get("latency_sec", 0.0))
        grouped[key]["input_sum"] += float(row.get("answer_input_tokens", 0.0))
        if row.get("example_id") is not None:
            examples_by_task[task].add(str(row["example_id"]))

    summary: dict[tuple[str, str, float], dict[str, float]] = {}
    for key, values in grouped.items():
        n = int(values["n"])
        summary[key] = {
            "n": n,
            "quality": values["quality_sum"] / n,
            "realized_ratio": values["realized_sum"] / n,
            "latency_sec": values["latency_sum"] / n,
            "answer_input_tokens": values["input_sum"] / n,
        }
    example_counts = {task: len(ids) for task, ids in examples_by_task.items()}
    return summary, example_counts


def build_paired_records(rows: list[dict], summarization_metric: str) -> list[dict]:
    baseline: dict[tuple[str, str], dict[str, float]] = {}
    for row in rows:
        if row.get("method") != "uncompressed":
            continue
        task = row.get("task")
        example_id = row.get("example_id")
        if task not in TASKS or example_id is None:
            continue
        baseline[(task, str(example_id))] = {
            "quality": quality_value(row, summarization_metric),
            "answer_input_tokens": float(row.get("answer_input_tokens", 0.0)),
            "latency_sec": float(row.get("latency_sec", 0.0)),
        }

    paired_records: list[dict] = []
    for row in rows:
        task = row.get("task")
        method = row.get("method")
        example_id = row.get("example_id")
        if task not in TASKS or method in (None, "uncompressed") or example_id is None:
            continue
        base = baseline.get((task, str(example_id)))
        if base is None:
            continue

        quality = quality_value(row, summarization_metric)
        base_quality = base["quality"]
        answer_input_tokens = float(row.get("answer_input_tokens", 0.0))
        latency_sec = float(row.get("latency_sec", 0.0))
        target_ratio = float(row.get("target_ratio", 0.0))
        realized_ratio = float(row.get("realized_ratio", 0.0))

        paired_records.append(
            {
                "task": task,
                "method": method,
                "target_ratio": target_ratio,
                "realized_ratio": realized_ratio,
                "quality": quality,
                "quality_delta": quality - base_quality,
                "quality_retention": (quality / base_quality) if base_quality else None,
                "token_savings": (1.0 - answer_input_tokens / base["answer_input_tokens"])
                if base["answer_input_tokens"]
                else None,
                "latency_savings": (1.0 - latency_sec / base["latency_sec"]) if base["latency_sec"] else None,
                "compression_gap": target_ratio - realized_ratio,
                "better_or_equal": 1.0 if quality >= base_quality else 0.0,
            }
        )
    return paired_records


def aggregate_paired(records: list[dict]) -> dict:
    grouped: dict[tuple[str, str, float], dict[str, float]] = defaultdict(
        lambda: {
            "n": 0,
            "quality_sum": 0.0,
            "delta_sum": 0.0,
            "retention_sum": 0.0,
            "retention_n": 0,
            "token_savings_sum": 0.0,
            "token_savings_n": 0,
            "latency_savings_sum": 0.0,
            "latency_savings_n": 0,
            "compression_gap_sum": 0.0,
            "better_or_equal_sum": 0.0,
            "realized_ratio_sum": 0.0,
        }
    )

    for record in records:
        key = (record["task"], record["method"], float(record["target_ratio"]))
        grouped[key]["n"] += 1
        grouped[key]["quality_sum"] += float(record["quality"])
        grouped[key]["delta_sum"] += float(record["quality_delta"])
        grouped[key]["compression_gap_sum"] += float(record["compression_gap"])
        grouped[key]["better_or_equal_sum"] += float(record["better_or_equal"])
        grouped[key]["realized_ratio_sum"] += float(record["realized_ratio"])

        if record["quality_retention"] is not None:
            grouped[key]["retention_sum"] += float(record["quality_retention"])
            grouped[key]["retention_n"] += 1
        if record["token_savings"] is not None:
            grouped[key]["token_savings_sum"] += float(record["token_savings"])
            grouped[key]["token_savings_n"] += 1
        if record["latency_savings"] is not None:
            grouped[key]["latency_savings_sum"] += float(record["latency_savings"])
            grouped[key]["latency_savings_n"] += 1

    summary: dict[tuple[str, str, float], dict[str, float]] = {}
    for key, values in grouped.items():
        n = int(values["n"])
        summary[key] = {
            "n": n,
            "quality": values["quality_sum"] / n,
            "quality_delta": values["delta_sum"] / n,
            "quality_retention": values["retention_sum"] / values["retention_n"]
            if values["retention_n"]
            else float("nan"),
            "token_savings": values["token_savings_sum"] / values["token_savings_n"]
            if values["token_savings_n"]
            else float("nan"),
            "latency_savings": values["latency_savings_sum"] / values["latency_savings_n"]
            if values["latency_savings_n"]
            else float("nan"),
            "compression_gap": values["compression_gap_sum"] / n,
            "better_or_equal": values["better_or_equal_sum"] / n,
            "realized_ratio": values["realized_ratio_sum"] / n,
        }
    return summary


def draw_heatmap(
    ax,
    matrix: list[list[float]],
    row_labels: list[str],
    col_labels: list[str],
    title: str,
    cmap,
    vmin=None,
    vmax=None,
):
    image = ax.imshow(matrix, cmap=cmap, vmin=vmin, vmax=vmax, aspect="equal")
    ax.set_title(title, pad=10)
    ax.set_xticks(range(len(col_labels)))
    ax.set_xticklabels(col_labels)
    ax.set_yticks(range(len(row_labels)))
    ax.set_yticklabels(row_labels)
    ax.tick_params(length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)

    if vmin is not None and vmax is not None and not math.isclose(vmax, vmin):
        midpoint = 0.5 * (vmin + vmax)
        span = abs(vmax - vmin)
    else:
        midpoint = 0.0
        span = 1.0

    for row_index, row in enumerate(matrix):
        for col_index, value in enumerate(row):
            if value is None or math.isnan(value):
                continue
            contrast = abs(value - midpoint) / span
            text_color = "white" if contrast > 0.22 else "#24313f"
            ax.text(col_index, row_index, f"{value:.1f}", ha="center", va="center", fontsize=8.5, color=text_color)
    return image


def plot_quality_by_task(
    run_summary: dict,
    example_counts: dict[str, int],
    summarization_metric: str,
    n_runs: int,
    out_path: Path,
) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(14.5, 8.2), constrained_layout=True)
    fig.set_constrained_layout_pads(w_pad=0.04, h_pad=0.05, wspace=0.08, hspace=0.08)

    metric_label = "ROUGE-L" if summarization_metric == "rougel" else summarization_metric.upper()

    for ax, task in zip(axes, TASKS):
        style_axis(ax)
        baseline = run_summary.get((task, "uncompressed", 1.0))
        if baseline is None:
            ax.set_visible(False)
            continue

        baseline_y = baseline["quality"] * 100.0
        ax.axhline(
            baseline_y,
            color=METHOD_COLORS["uncompressed"],
            linestyle=(0, (4, 2)),
            linewidth=1.5,
            alpha=0.9,
        )
        ax.scatter(
            [100.0],
            [baseline_y],
            color=METHOD_COLORS["uncompressed"],
            marker="*",
            s=150,
            zorder=4,
        )

        for method in MAIN_METHODS:
            points = []
            for ratio in TARGET_RATIOS:
                summary = run_summary.get((task, method, ratio))
                if summary is None:
                    continue
                points.append(
                    (
                        summary["realized_ratio"] * 100.0,
                        summary["quality"] * 100.0,
                        ratio,
                    )
                )
            if not points:
                continue
            points.sort(key=lambda item: item[0])

            xs = [point[0] for point in points]
            ys = [point[1] for point in points]
            ax.plot(
                xs,
                ys,
                color=METHOD_COLORS[method],
                marker="o",
                label=METHOD_LABELS[method],
                zorder=3,
            )
            ax.scatter(xs, ys, color=METHOD_COLORS[method], s=52, zorder=4, edgecolor="white", linewidth=0.7)

            for x_value, y_value, target_ratio in points:
                ax.annotate(
                    f"{int(round(target_ratio * 100))}%",
                    (x_value, y_value),
                    xytext=(0, 8),
                    textcoords="offset points",
                    ha="center",
                    fontsize=8,
                    color=METHOD_COLORS[method],
                )

        task_metric = "F1" if task == "qa" else metric_label
        ax.set_title(f"{TASK_LABELS[task]} ({task_metric}, n={example_counts.get(task, 0)})", pad=10)
        ax.set_xlabel("Mean realized prompt retention (%)")
        if task == "qa":
            ax.set_ylabel("Mean task score (%)")

        x_values = [100.0]
        y_values = [baseline_y]
        for method in MAIN_METHODS:
            for ratio in TARGET_RATIOS:
                summary = run_summary.get((task, method, ratio))
                if summary is not None:
                    x_values.append(summary["realized_ratio"] * 100.0)
                    y_values.append(summary["quality"] * 100.0)

        x_min, x_max = clamp_limits(x_values, pad_fraction=0.18)
        y_min, y_max = clamp_limits(y_values, pad_fraction=0.18)
        ax.set_xlim(max(0.0, x_min), max(102.0, x_max))
        ax.set_ylim(max(0.0, y_min), y_max)
        ax.set_xticks([20, 40, 60, 80, 100])

    legend_handles = [
        Line2D([0], [0], color=METHOD_COLORS["extractive"], marker="o", label=METHOD_LABELS["extractive"]),
        Line2D([0], [0], color=METHOD_COLORS["abstractive"], marker="o", label=METHOD_LABELS["abstractive"]),
        Line2D([0], [0], color=METHOD_COLORS["hybrid"], marker="o", label=METHOD_LABELS["hybrid"]),
        Line2D(
            [0],
            [0],
            color=METHOD_COLORS["uncompressed"],
            marker="*",
            linestyle=(0, (4, 2)),
            label=METHOD_LABELS["uncompressed"],
        ),
    ]
    fig.legend(handles=legend_handles, loc="upper center", ncol=4, frameon=False, bbox_to_anchor=(0.5, 0.985))
    fig.suptitle(f"Quality by task across executed prompt-compression runs (n={n_runs})", y=0.995, fontsize=13)

    save_figure(fig, out_path)


def plot_mechanism_diagnostics(
    paired_summary: dict,
    n_runs: int,
    out_path: Path,
) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(14.5, 10.8), constrained_layout=True)
    fig.set_constrained_layout_pads(w_pad=0.04, h_pad=0.05, wspace=0.08, hspace=0.08)
    ax_a, ax_b, ax_c, ax_d = axes.flat

    heatmap_columns = [("qa", 0.35), ("qa", 0.55), ("summarization", 0.35), ("summarization", 0.55)]
    heatmap_col_labels = ["QA\n35%", "QA\n55%", "Summ.\n35%", "Summ.\n55%"]
    heatmap_row_labels = [METHOD_LABELS[method] for method in DIAGNOSTIC_METHODS]

    quality_delta_matrix: list[list[float]] = []
    compression_gap_matrix: list[list[float]] = []

    for method in DIAGNOSTIC_METHODS:
        quality_row: list[float] = []
        gap_row: list[float] = []
        for task, ratio in heatmap_columns:
            summary = paired_summary.get((task, method, ratio))
            if summary is None:
                quality_row.append(float("nan"))
                gap_row.append(float("nan"))
            else:
                quality_row.append(summary["quality_delta"] * 100.0)
                gap_row.append(summary["compression_gap"] * 100.0)
        quality_delta_matrix.append(quality_row)
        compression_gap_matrix.append(gap_row)

    quality_values = [
        value
        for row in quality_delta_matrix
        for value in row
        if value is not None and not math.isnan(value)
    ]
    gap_values = [
        value
        for row in compression_gap_matrix
        for value in row
        if value is not None and not math.isnan(value)
    ]

    quality_extent = max(1.0, max(abs(value) for value in quality_values)) if quality_values else 1.0
    gap_max = max(gap_values) if gap_values else 1.0

    quality_cmap = LinearSegmentedColormap.from_list(
        "quality_delta",
        ["#1f5aa6", "#f8fafc", "#d9822b"],
    )
    gap_cmap = LinearSegmentedColormap.from_list(
        "compression_gap",
        ["#f4fbf6", "#bfe3cb", "#2f9d57"],
    )

    image_a = draw_heatmap(
        ax_a,
        quality_delta_matrix,
        heatmap_row_labels,
        heatmap_col_labels,
        "A. Mean quality delta vs uncompressed (pp)",
        cmap=quality_cmap,
        vmin=-quality_extent,
        vmax=quality_extent,
    )
    cbar_a = fig.colorbar(image_a, ax=ax_a, fraction=0.046, pad=0.03)
    cbar_a.ax.tick_params(labelsize=8)

    image_b = draw_heatmap(
        ax_b,
        compression_gap_matrix,
        heatmap_row_labels,
        heatmap_col_labels,
        "B. Mean target minus realized retention (pp)",
        cmap=gap_cmap,
        vmin=0.0,
        vmax=max(1.0, gap_max),
    )
    cbar_b = fig.colorbar(image_b, ax=ax_b, fraction=0.046, pad=0.03)
    cbar_b.ax.tick_params(labelsize=8)

    style_axis(ax_c)
    ax_c.axhline(0.0, color="#6b7280", linewidth=1.0, linestyle=(0, (3, 2)))
    ax_c.set_title("C. Token savings versus quality loss")
    ax_c.set_xlabel("Mean answer-token savings (%)")
    ax_c.set_ylabel("Mean quality delta (pp)")

    for method in DIAGNOSTIC_METHODS:
        for task in TASKS:
            points = []
            for ratio in TARGET_RATIOS:
                summary = paired_summary.get((task, method, ratio))
                if summary is None or math.isnan(summary["token_savings"]) or math.isnan(summary["quality_delta"]):
                    continue
                points.append(
                    (
                        summary["token_savings"] * 100.0,
                        summary["quality_delta"] * 100.0,
                        ratio,
                    )
                )
            if not points:
                continue
            points.sort(key=lambda item: item[0])

            ax_c.plot(
                [point[0] for point in points],
                [point[1] for point in points],
                color=METHOD_COLORS[method],
                linewidth=1.4,
                alpha=0.8,
            )
            ax_c.scatter(
                [point[0] for point in points],
                [point[1] for point in points],
                color=METHOD_COLORS[method],
                marker=TASK_MARKERS[task],
                s=52,
                edgecolor="white",
                linewidth=0.7,
                zorder=3,
            )
            for x_value, y_value, ratio in points:
                ax_c.annotate(
                    f"{int(round(ratio * 100))}",
                    (x_value, y_value),
                    xytext=(5, 4),
                    textcoords="offset points",
                    fontsize=7.5,
                    color=METHOD_COLORS[method],
                )

    token_values = []
    delta_values = []
    for method in DIAGNOSTIC_METHODS:
        for task in TASKS:
            for ratio in TARGET_RATIOS:
                summary = paired_summary.get((task, method, ratio))
                if summary is None:
                    continue
                if not math.isnan(summary["token_savings"]):
                    token_values.append(summary["token_savings"] * 100.0)
                if not math.isnan(summary["quality_delta"]):
                    delta_values.append(summary["quality_delta"] * 100.0)
    x_min, x_max = clamp_limits(token_values, pad_fraction=0.12)
    y_min, y_max = clamp_limits(delta_values + [0.0], pad_fraction=0.12)
    ax_c.set_xlim(max(0.0, x_min), min(100.0, x_max))
    ax_c.set_ylim(y_min, y_max)

    style_axis(ax_d)
    ax_d.set_title("D. Share of examples matching or beating baseline")
    ax_d.set_ylabel("Examples at or above uncompressed (%)")
    group_order = [
        ("extractive", 0.35),
        ("extractive", 0.55),
        ("abstractive", 0.35),
        ("abstractive", 0.55),
        ("hybrid", 0.35),
        ("hybrid", 0.55),
    ]
    x_positions = list(range(len(group_order)))
    bar_width = 0.36

    qa_values = []
    summarization_values = []
    for method, ratio in group_order:
        qa_summary = paired_summary.get(("qa", method, ratio))
        summ_summary = paired_summary.get(("summarization", method, ratio))
        qa_values.append((qa_summary["better_or_equal"] * 100.0) if qa_summary is not None else float("nan"))
        summarization_values.append(
            (summ_summary["better_or_equal"] * 100.0) if summ_summary is not None else float("nan")
        )

    ax_d.bar(
        [x - bar_width / 2 for x in x_positions],
        qa_values,
        width=bar_width,
        color=TASK_BAR_COLORS["qa"],
        label=TASK_LABELS["qa"],
    )
    ax_d.bar(
        [x + bar_width / 2 for x in x_positions],
        summarization_values,
        width=bar_width,
        color=TASK_BAR_COLORS["summarization"],
        label=TASK_LABELS["summarization"],
    )

    ax_d.set_xticks(x_positions)
    ax_d.set_xticklabels(
        [f"{METHOD_LABELS[method].split()[0]}\n{int(round(ratio * 100))}%" for method, ratio in group_order]
    )
    ax_d.set_ylim(0.0, 100.0)
    ax_d.legend(frameon=False, loc="upper right")

    method_handles = [
        Line2D([0], [0], color=METHOD_COLORS[method], linewidth=2.0, label=METHOD_LABELS[method])
        for method in DIAGNOSTIC_METHODS
    ]
    task_handles = [
        Line2D(
            [0],
            [0],
            color="#374151",
            marker=TASK_MARKERS[task],
            linestyle="None",
            markersize=6,
            label=TASK_LABELS[task],
        )
        for task in TASKS
    ]
    fig.legend(
        handles=method_handles + task_handles,
        loc="upper center",
        ncol=4,
        frameon=False,
        bbox_to_anchor=(0.5, 0.985),
    )
    fig.suptitle(f"Mechanism diagnostics from paired runs (n={n_runs})", y=0.995, fontsize=13)

    save_figure(fig, out_path)


def main() -> None:
    configure_style()

    project_root = Path(__file__).resolve().parents[2]
    paper_dir = Path(__file__).resolve().parent
    figures_dir = paper_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    summary_path = project_root / "exp/results_summary.json"
    logs_path = project_root / "exp/rev01_task_01/per_example_logs.jsonl"

    summary = load_json(summary_path)
    rows = load_jsonl(logs_path)

    ensure_keys(
        rows,
        {
            "task",
            "example_id",
            "method",
            "target_ratio",
            "realized_ratio",
            "answer_input_tokens",
            "latency_sec",
            "f1",
        },
        logs_path,
    )

    summarization_metric = pick_summarization_metric(rows)
    run_summary, example_counts = aggregate_runs(rows, summarization_metric)
    paired_records = build_paired_records(rows, summarization_metric)
    paired_summary = aggregate_paired(paired_records)

    n_runs = int(summary.get("tasks", {}).get("rev01_task_01", {}).get("n_runs", len(rows)))

    plot_quality_by_task(
        run_summary=run_summary,
        example_counts=example_counts,
        summarization_metric=summarization_metric,
        n_runs=n_runs,
        out_path=figures_dir / "quality_by_task.png",
    )
    plot_mechanism_diagnostics(
        paired_summary=paired_summary,
        n_runs=n_runs,
        out_path=figures_dir / "mechanism_diagnostics.png",
    )


if __name__ == "__main__":
    main()