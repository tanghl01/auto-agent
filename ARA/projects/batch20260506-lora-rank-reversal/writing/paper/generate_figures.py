import csv
import json
import math
import re
import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np


project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"
figures_dir.mkdir(parents=True, exist_ok=True)

ARTIFACT_PATHS = {
    "execution_report": project_root / "exp/execution_report.json",
    "results_summary": project_root / "exp/results_summary.json",
    "task01_status": project_root / "exp/task_01/.ara_codex_status.json",
    "budget_csv": project_root / "exp/task_01/artifacts/budgets/condition_budget_table.csv",
    "budget_json": project_root / "exp/task_01/artifacts/budgets/condition_budget_table.json",
}

PREFERRED_QUALITY_METRICS = [
    "test_accuracy_recomputed",
    "test_accuracy",
    "validation_accuracy_recomputed",
    "validation_accuracy",
    "test_macro_f1_recomputed",
    "test_macro_f1",
    "validation_macro_f1_recomputed",
    "validation_macro_f1",
]


def configure_style():
    mpl.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["Times New Roman", "Times", "STIXGeneral", "DejaVu Serif"],
            "mathtext.fontset": "stix",
            "font.size": 11.5,
            "axes.titlesize": 14.5,
            "axes.labelsize": 12.5,
            "axes.linewidth": 0.8,
            "xtick.labelsize": 10.5,
            "ytick.labelsize": 10.5,
            "xtick.major.width": 0.8,
            "ytick.major.width": 0.8,
            "grid.linewidth": 0.6,
            "lines.linewidth": 1.8,
            "figure.dpi": 140,
            "savefig.dpi": 320,
            "savefig.facecolor": "white",
            "savefig.pad_inches": 0.06,
            "legend.frameon": False,
            "legend.fontsize": 9.5,
            "figure.constrained_layout.use": True,
        }
    )


def save_figure(fig, output_path):
    fig.savefig(output_path, dpi=320, facecolor="white")
    plt.close(fig)


def read_json(path):
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def read_csv_rows(path):
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def to_float(value):
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return None
        return float(value)
    text = str(value).strip()
    if text == "" or text.lower() in {"nan", "none", "null"}:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def to_int(value):
    number = to_float(value)
    if number is None:
        return None
    return int(round(number))


def to_bool(value):
    if isinstance(value, bool):
        return value
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "y", "ok", "completed"}:
        return True
    if text in {"0", "false", "no", "n", "failed"}:
        return False
    return None


def safe_median(values):
    values = [v for v in values if v is not None]
    if not values:
        return None
    return statistics.median(values)


def safe_mean(values):
    values = [v for v in values if v is not None]
    if not values:
        return None
    return statistics.fmean(values)


def recursive_dicts(node):
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from recursive_dicts(value)
    elif isinstance(node, list):
        for value in node:
            yield from recursive_dicts(value)


def recursive_find_first(node, predicate):
    for item in recursive_dicts(node):
        if predicate(item):
            return item
    return None


def recursive_find_all(node, predicate):
    return [item for item in recursive_dicts(node) if predicate(item)]


def get_task_blob(results_summary, task_name):
    tasks = results_summary.get("tasks", {})
    blob = tasks.get(task_name, {})
    return blob if isinstance(blob, dict) else {}


def pretty_dataset(name):
    if not name:
        return "Unknown"
    name = str(name).strip()
    aliases = {
        "ag_news": "AG News",
        "sst_2": "SST-2",
        "sst2": "SST-2",
        "trec": "TREC",
        "cb": "CB",
        "emotion": "Emotion",
        "banking77": "Banking77",
        "financial_phrasebank": "Financial PhraseBank",
        "cola": "CoLA",
        "mnli": "MNLI",
        "mrpc": "MRPC",
        "qnli": "QNLI",
        "qqp": "QQP",
        "rte": "RTE",
        "wnli": "WNLI",
        "yelp_polarity": "Yelp Polarity",
    }
    lowered = name.lower()
    if lowered in aliases:
        return aliases[lowered]
    return name.replace("_", " ").title()


def compact_method_label(method_name):
    if not method_name:
        return "unknown"
    method_name = str(method_name)
    rank = extract_rank(method_name)
    lower = method_name.lower()
    if rank is not None:
        if "rslora" in lower or "rs_lora" in lower or "rs-lora" in lower:
            return f"rsLoRA r={rank}"
        if "lora" in lower:
            return f"LoRA r={rank}"
    if lower in {"baseline", "full_ft", "full_finetune", "full_finetuning"}:
        return "Full FT"
    return method_name.replace("_", " ")


def extract_rank(text):
    if text is None:
        return None
    match = re.search(r"(?:^|[^a-zA-Z])r(?:ank)?[_=:-]?(\d+)", str(text).lower())
    if match:
        return int(match.group(1))
    match = re.search(r"lora[_-]?r(\d+)", str(text).lower())
    if match:
        return int(match.group(1))
    return None


def extract_task06_artifact_counts(task06_blob):
    return recursive_find_first(
        task06_blob,
        lambda d: {"baseline_runs", "lora_runs", "master_rows", "paired_bootstrap_rows"}.issubset(d.keys()),
    ) or {}


def extract_task06_conclusion(task06_blob):
    return recursive_find_first(
        task06_blob,
        lambda d: "conclusive_low_rank_wins" in d and "paired_comparison_count" in d,
    ) or {}


def choose_metric_from_rows(rows):
    metric_counts = defaultdict(int)
    for row in rows:
        metric = row.get("metric")
        if metric:
            metric_counts[metric] += 1
    for metric in PREFERRED_QUALITY_METRICS:
        if metric_counts.get(metric, 0) > 0:
            return metric
    if metric_counts:
        return max(metric_counts.items(), key=lambda item: item[1])[0]
    return None


def normalize_comparison_row(row):
    left_method = row.get("left_method") or row.get("method_a") or row.get("method_left")
    right_method = row.get("right_method") or row.get("method_b") or row.get("method_right")
    if left_method is None or right_method is None:
        return None

    effect = to_float(
        row.get("mean_diff")
        if "mean_diff" in row
        else row.get("mean_difference_a_minus_b")
    )
    if effect is None:
        effect = to_float(row.get("effect"))
    if effect is None:
        return None

    ci_low = to_float(
        row.get("bootstrap_ci95_low")
        if "bootstrap_ci95_low" in row
        else row.get("difference_ci95_low")
    )
    if ci_low is None:
        ci_low = to_float(row.get("ci95_low"))

    ci_high = to_float(
        row.get("bootstrap_ci95_high")
        if "bootstrap_ci95_high" in row
        else row.get("difference_ci95_high")
    )
    if ci_high is None:
        ci_high = to_float(row.get("ci95_high"))

    left_rank = extract_rank(left_method)
    right_rank = extract_rank(right_method)
    if left_rank is None or right_rank is None or left_rank == right_rank:
        return None

    dataset = row.get("dataset") or row.get("dataset_slug")
    shots = row.get("n") or row.get("shot") or row.get("examples_per_class") or row.get("n_per_class")
    pair_ids = row.get("pair_ids")
    comparison = row.get("comparison")

    if dataset is None and isinstance(pair_ids, str) and ":" in pair_ids:
        first_pair = pair_ids.split(";")[0]
        tokens = first_pair.split(":")
        if len(tokens) >= 2:
            dataset = tokens[0]
            shots = shots or tokens[1]

    if dataset is None and isinstance(comparison, str):
        match = re.search(r"([a-z0-9_]+)", comparison.lower())
        if match:
            dataset = match.group(1)

    metric = row.get("metric")

    lower_method, higher_method = left_method, right_method
    lower_rank, higher_rank = left_rank, right_rank
    effect_low_minus_high = effect
    ci_low_adj, ci_high_adj = ci_low, ci_high

    if left_rank > right_rank:
        lower_method, higher_method = right_method, left_method
        lower_rank, higher_rank = right_rank, left_rank
        effect_low_minus_high = -effect
        if ci_low is not None and ci_high is not None:
            ci_low_adj, ci_high_adj = -ci_high, -ci_low

    significance = "inconclusive"
    if ci_low_adj is not None and ci_high_adj is not None:
        if ci_low_adj > 0:
            significance = "low_rank_better"
        elif ci_high_adj < 0:
            significance = "high_rank_better"

    matched_pairs = to_int(row.get("matched_pairs") or row.get("n_pairs") or row.get("paired_n"))

    label_bits = [pretty_dataset(dataset)]
    if shots is not None and str(shots).strip() != "":
        label_bits.append(f"{shots}/class")
    label = f"{label_bits[0]} | {' '.join(label_bits[1:])}" if len(label_bits) > 1 else label_bits[0]
    label += f" | r{lower_rank} vs r{higher_rank}"

    return {
        "dataset": dataset,
        "shots": str(shots) if shots is not None else "",
        "metric": metric,
        "lower_method": lower_method,
        "higher_method": higher_method,
        "lower_rank": lower_rank,
        "higher_rank": higher_rank,
        "effect": effect_low_minus_high,
        "ci_low": ci_low_adj,
        "ci_high": ci_high_adj,
        "matched_pairs": matched_pairs,
        "label": label,
        "significance": significance,
    }


def extract_paired_comparison_rows(task06_blob):
    candidate_rows = recursive_find_all(
        task06_blob,
        lambda d: (
            any(key in d for key in ("left_method", "method_a"))
            and any(key in d for key in ("right_method", "method_b"))
            and any(key in d for key in ("mean_diff", "mean_difference_a_minus_b", "effect"))
        ),
    )
    normalized = []
    for row in candidate_rows:
        item = normalize_comparison_row(row)
        if item is not None:
            normalized.append(item)

    if not normalized:
        return []

    preferred_metric = choose_metric_from_rows(normalized)
    if preferred_metric is not None:
        metric_filtered = [row for row in normalized if row.get("metric") == preferred_metric]
        if metric_filtered:
            normalized = metric_filtered

    normalized.sort(
        key=lambda row: (
            pretty_dataset(row.get("dataset")),
            to_int(row.get("shots")) if str(row.get("shots")).isdigit() else 10**9,
            row["lower_rank"],
            row["higher_rank"],
        )
    )
    return normalized


def extract_budget_rows():
    rows = read_csv_rows(ARTIFACT_PATHS["budget_csv"])
    if not rows and ARTIFACT_PATHS["budget_json"].exists():
        raw_json = read_json(ARTIFACT_PATHS["budget_json"])
        if isinstance(raw_json, list):
            rows = raw_json
    normalized = []
    for row in rows:
        dataset = row.get("dataset_slug") or row.get("dataset")
        rank = to_int(row.get("rank"))
        if dataset is None or rank is None:
            continue
        normalized.append(
            {
                "dataset_slug": str(dataset),
                "rank": rank,
                "examples_per_class": to_int(row.get("examples_per_class")),
                "approx_compute_units": to_float(row.get("approx_compute_units")),
                "max_steps": to_float(row.get("max_steps")),
                "epoch_steps": to_float(row.get("epoch_steps")),
                "approx_epochs": to_float(row.get("approx_epochs")),
                "feasible_slice": to_bool(row.get("feasible_slice")),
                "pilot_grid_complete": to_bool(row.get("pilot_grid_complete")),
            }
        )
    return normalized


def aggregate_budget_matrix(rows, value_getter, aggfunc=safe_median):
    datasets = sorted({row["dataset_slug"] for row in rows}, key=lambda x: pretty_dataset(x))
    ranks = sorted({row["rank"] for row in rows})
    matrix = []
    for dataset in datasets:
        row_values = []
        for rank in ranks:
            values = [value_getter(r) for r in rows if r["dataset_slug"] == dataset and r["rank"] == rank]
            row_values.append(aggfunc(values))
        matrix.append(row_values)
    return datasets, ranks, matrix


def draw_heatmap(ax, datasets, ranks, matrix, title, cmap, value_formatter):
    if not datasets or not ranks:
        ax.axis("off")
        ax.set_title(title, pad=10)
        ax.text(0.5, 0.5, "No data available", ha="center", va="center", fontsize=11)
        return None

    array = np.array(
        [[np.nan if value is None else value for value in row] for row in matrix],
        dtype=float,
    )
    masked = np.ma.masked_invalid(array)
    cmap_obj = mpl.cm.get_cmap(cmap).copy()
    cmap_obj.set_bad(color="#f2f2f2")

    image = ax.imshow(masked, cmap=cmap_obj, interpolation="nearest", aspect="equal")
    ax.set_box_aspect(max(0.62, len(datasets) / max(1, len(ranks))))
    ax.set_title(title, pad=10)
    ax.set_xticks(np.arange(len(ranks)))
    ax.set_yticks(np.arange(len(datasets)))
    ax.set_xticklabels([f"r={rank}" for rank in ranks])
    ax.set_yticklabels([pretty_dataset(dataset) for dataset in datasets])

    for i in range(len(datasets)):
        for j in range(len(ranks)):
            value = matrix[i][j]
            if value is None:
                ax.text(j, i, "NA", ha="center", va="center", fontsize=8.0, color="#666666")
                continue
            text = value_formatter(value)
            norm = image.norm(value) if image.norm is not None else 0.0
            text_color = "white" if norm >= 0.55 else "#1a1a1a"
            ax.text(j, i, text, ha="center", va="center", fontsize=8.5, color=text_color)

    ax.set_xlabel("LoRA rank")
    ax.set_ylabel("Dataset")
    return image


def format_compute(value):
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M"
    if value >= 1_000:
        return f"{value / 1_000:.0f}k"
    return f"{value:.0f}"


def format_steps(value):
    return f"{value:.0f}"


def format_percent(value):
    return f"{100.0 * value:.0f}%"


def extract_execution_counts(execution_report):
    candidates = {
        "Completed": to_float(execution_report.get("completed_task_count")),
        "Failed": to_float(execution_report.get("failed_task_count")),
        "Reused": to_float(execution_report.get("reused_task_count")),
        "Executed": to_float(execution_report.get("executed_task_count")),
    }
    return {key: int(value) for key, value in candidates.items() if value is not None}


def choose_artifact_bar_data(task06_blob, execution_report):
    artifact_counts = extract_task06_artifact_counts(task06_blob)
    bars = []
    preferred_order = [
        ("baseline_runs", "Baseline runs", "#4c78a8"),
        ("lora_runs", "LoRA runs", "#54a24b"),
        ("rslora_runs", "rsLoRA runs", "#72b7b2"),
        ("paired_bootstrap_rows", "Paired tests", "#f58518"),
        ("master_rows", "Master rows", "#e45756"),
    ]
    for key, label, color in preferred_order:
        value = to_float(artifact_counts.get(key))
        if value is not None:
            bars.append((label, int(value), color))

    if bars:
        return bars, artifact_counts

    execution_counts = extract_execution_counts(execution_report)
    fallback_colors = {
        "Completed": "#54a24b",
        "Failed": "#e45756",
        "Reused": "#72b7b2",
        "Executed": "#4c78a8",
    }
    if execution_counts:
        return [(label, value, fallback_colors[label]) for label, value in execution_counts.items()], artifact_counts

    return [], artifact_counts


def extract_task01_dataset_rows(task01_blob):
    rows = []
    for item in task01_blob.get("datasets", []):
        if not isinstance(item, dict):
            continue
        split_sizes = item.get("split_sizes") or {}
        rows.append(
            {
                "dataset": item.get("dataset") or pretty_dataset(item.get("dataset_slug")),
                "dataset_slug": item.get("dataset_slug"),
                "status": item.get("status"),
                "train": to_int(split_sizes.get("train")),
                "validation": to_int(split_sizes.get("validation")),
                "test": to_int(split_sizes.get("test")),
                "error": item.get("error"),
            }
        )
    return rows


def draw_bar_chart(ax, bars, title):
    if not bars:
        ax.axis("off")
        ax.set_title(title, pad=10)
        ax.text(0.5, 0.5, "No accounting counts found", ha="center", va="center", fontsize=11)
        return

    labels = [label for label, _, _ in bars]
    values = [value for _, value, _ in bars]
    colors = [color for _, _, color in bars]
    x = np.arange(len(labels))
    ymax = max(values) if values else 1

    chart = ax.bar(x, values, color=colors, width=0.72, edgecolor="none")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=15, ha="right")
    ax.set_ylabel("Count")
    ax.set_title(title, pad=10)
    ax.grid(axis="y", color="#d9d9d9", alpha=0.85)
    ax.set_axisbelow(True)
    ax.set_ylim(0, ymax * 1.22 + 1)

    for bar, value in zip(chart, values):
        ax.text(
            bar.get_x() + bar.get_width() / 2.0,
            value + max(1.0, 0.03 * ymax),
            f"{value}",
            ha="center",
            va="bottom",
            fontsize=10,
        )


def draw_summary_card(ax, task06_blob, task01_blob, execution_report, budget_rows):
    ax.axis("off")

    conclusion = extract_task06_conclusion(task06_blob)
    artifact_counts = extract_task06_artifact_counts(task06_blob)
    budget_summary = task01_blob.get("budget_summary", {}) if isinstance(task01_blob, dict) else {}
    dataset_rows = extract_task01_dataset_rows(task01_blob)

    ok_datasets = sum(1 for row in dataset_rows if str(row.get("status")).lower() == "ok")
    total_datasets = len(dataset_rows)
    execution_completed = to_int(execution_report.get("completed_task_count"))
    execution_total = to_int(execution_report.get("task_count"))
    wins = to_int(conclusion.get("conclusive_low_rank_wins"))
    paired = to_int(conclusion.get("paired_comparison_count"))
    baseline_runs = to_int(artifact_counts.get("baseline_runs"))
    lora_runs = to_int(artifact_counts.get("lora_runs"))
    master_rows = to_int(artifact_counts.get("master_rows"))
    actual_pilot_rows = to_int(budget_summary.get("actual_pilot_rows"))
    expected_pilot_rows = to_int(budget_summary.get("expected_pilot_rows"))

    lines = ["Available evidence"]
    if wins is not None and paired is not None:
        lines.append(f"Lower-rank wins in {wins}/{paired} paired comparisons.")
    if baseline_runs is not None and lora_runs is not None and master_rows is not None:
        lines.append(f"Artifacts include {baseline_runs} baseline runs, {lora_runs} LoRA runs, and {master_rows} master rows.")
    if actual_pilot_rows is not None and expected_pilot_rows is not None:
        lines.append(f"Pilot coverage reached {actual_pilot_rows}/{expected_pilot_rows} planned rows.")
    if ok_datasets and total_datasets:
        lines.append(f"Dataset preparation succeeded for {ok_datasets}/{total_datasets} listed benchmarks.")
    if execution_completed is not None and execution_total is not None:
        lines.append(f"Execution report shows {execution_completed}/{execution_total} tasks completed.")
    if budget_rows:
        rank_values = sorted({row['rank'] for row in budget_rows})
        dataset_values = sorted({pretty_dataset(row['dataset_slug']) for row in budget_rows})
        lines.append(f"Budget table covers {len(dataset_values)} datasets and {len(rank_values)} ranks.")

    headline = lines[0]
    body = "\n".join(lines[1:]) if len(lines) > 1 else "No summary statistics were found."

    ax.text(
        0.03,
        0.95,
        headline,
        ha="left",
        va="top",
        fontsize=14,
        fontweight="bold",
        color="#1f1f1f",
        transform=ax.transAxes,
    )
    ax.text(
        0.03,
        0.84,
        body,
        ha="left",
        va="top",
        fontsize=11,
        linespacing=1.5,
        color="#333333",
        transform=ax.transAxes,
        bbox=dict(boxstyle="round,pad=0.5", facecolor="#f7f7f7", edgecolor="#dddddd"),
    )


def plot_main_figure(task06_blob, task01_blob, execution_report, budget_rows):
    paired_rows = extract_paired_comparison_rows(task06_blob)
    conclusion = extract_task06_conclusion(task06_blob)

    if paired_rows:
        fig_height = max(8.8, 0.62 * len(paired_rows) + 3.2)
        fig = plt.figure(figsize=(14.8, fig_height), constrained_layout=True)
        gs = fig.add_gridspec(2, 2, height_ratios=[3.2, 1.5], width_ratios=[1.7, 1.0])

        ax = fig.add_subplot(gs[0, :])
        ax_bar = fig.add_subplot(gs[1, 0])
        ax_text = fig.add_subplot(gs[1, 1])

        y_positions = np.arange(len(paired_rows))[::-1]
        color_map = {
            "low_rank_better": "#54a24b",
            "high_rank_better": "#f58518",
            "inconclusive": "#4c78a8",
        }

        for y_pos, row in zip(y_positions, paired_rows):
            color = color_map[row["significance"]]
            ci_low = row["ci_low"]
            ci_high = row["ci_high"]
            effect = row["effect"]

            if ci_low is not None and ci_high is not None:
                ax.hlines(y_pos, ci_low, ci_high, color=color, linewidth=2.1, alpha=0.95)
                ax.vlines([ci_low, ci_high], y_pos - 0.13, y_pos + 0.13, color=color, linewidth=1.2)

            ax.scatter(effect, y_pos, s=58, color=color, edgecolor="white", linewidth=0.8, zorder=3)

            if row["matched_pairs"] is not None:
                x_annotate = ci_high if ci_high is not None else effect
                ax.text(
                    x_annotate + 0.0025,
                    y_pos,
                    f"n={row['matched_pairs']}",
                    va="center",
                    ha="left",
                    fontsize=8.5,
                    color="#444444",
                )

        ax.axvline(0.0, color="#444444", linestyle="--", linewidth=1.0, alpha=0.9)
        ax.grid(axis="x", color="#d9d9d9", alpha=0.85)
        ax.set_axisbelow(True)
        ax.set_yticks(y_positions)
        ax.set_yticklabels([row["label"] for row in paired_rows])
        ax.set_xlabel("Paired effect on quality metric (lower-rank minus higher-rank)")
        ax.set_ylabel("Matched-compute comparison")

        title = "Matched-compute LoRA rank comparisons"
        if conclusion:
            wins = to_int(conclusion.get("conclusive_low_rank_wins"))
            total = to_int(conclusion.get("paired_comparison_count"))
            if wins is not None and total is not None:
                title += f"\n{wins} of {total} paired comparisons favored the lower rank"
        ax.set_title(title, pad=12)

        legend_handles = [
            mpl.lines.Line2D([0], [0], marker="o", color="none", markerfacecolor="#54a24b", markeredgecolor="white", markersize=8, label="Lower rank better"),
            mpl.lines.Line2D([0], [0], marker="o", color="none", markerfacecolor="#f58518", markeredgecolor="white", markersize=8, label="Higher rank better"),
            mpl.lines.Line2D([0], [0], marker="o", color="none", markerfacecolor="#4c78a8", markeredgecolor="white", markersize=8, label="CI overlaps zero"),
        ]
        ax.legend(handles=legend_handles, loc="lower right")

        values = []
        for row in paired_rows:
            if row["ci_low"] is not None and row["ci_high"] is not None:
                values.extend([row["ci_low"], row["ci_high"]])
            values.append(row["effect"])
        xmin = min(values) if values else -0.02
        xmax = max(values) if values else 0.02
        pad = max(0.012, 0.08 * (xmax - xmin if xmax > xmin else 0.05))
        ax.set_xlim(xmin - pad, xmax + 4.0 * pad)

        bars, _ = choose_artifact_bar_data(task06_blob, execution_report)
        draw_bar_chart(ax_bar, bars, "Artifact accounting")
        draw_summary_card(ax_text, task06_blob, task01_blob, execution_report, budget_rows)

        save_figure(fig, figures_dir / "quality_by_task.png")
        return

    fig = plt.figure(figsize=(15.2, 10.8), constrained_layout=True)
    gs = fig.add_gridspec(2, 2, height_ratios=[1.1, 1.25], width_ratios=[1.15, 1.0])

    ax_a = fig.add_subplot(gs[0, 0])
    ax_b = fig.add_subplot(gs[0, 1])
    ax_c = fig.add_subplot(gs[1, 0])
    ax_d = fig.add_subplot(gs[1, 1])

    bars, _ = choose_artifact_bar_data(task06_blob, execution_report)
    draw_bar_chart(ax_a, bars, "Available experiment artifacts")

    draw_summary_card(ax_b, task06_blob, task01_blob, execution_report, budget_rows)

    if budget_rows:
        feasible_key = "feasible_slice"
        feasible_title = "Feasible matched-budget slice rate"
        if not any(row.get("feasible_slice") is not None for row in budget_rows):
            feasible_key = "pilot_grid_complete"
            feasible_title = "Pilot grid completion rate"

        datasets, ranks, feasible_matrix = aggregate_budget_matrix(
            budget_rows,
            lambda row: 1.0 if row.get(feasible_key) is True else (0.0 if row.get(feasible_key) is False else None),
            aggfunc=safe_mean,
        )
        draw_heatmap(
            ax_c,
            datasets,
            ranks,
            feasible_matrix,
            feasible_title,
            "Greens",
            format_percent,
        )

        step_key = "max_steps"
        formatter = format_steps
        if not any(row.get("max_steps") is not None for row in budget_rows):
            step_key = "epoch_steps"
        if not any(row.get(step_key) is not None for row in budget_rows):
            step_key = "approx_epochs"
            formatter = lambda x: f"{x:.1f}"

        datasets2, ranks2, step_matrix = aggregate_budget_matrix(
            budget_rows,
            lambda row: row.get(step_key),
            aggfunc=safe_median,
        )
        draw_heatmap(
            ax_d,
            datasets2,
            ranks2,
            step_matrix,
            "Matched training opportunity",
            "Oranges",
            formatter,
        )
    else:
        for ax, title in (
            (ax_c, "Coverage by dataset and rank"),
            (ax_d, "Matched training opportunity"),
        ):
            ax.axis("off")
            ax.set_title(title, pad=10)
            ax.text(0.5, 0.5, "Budget artifact unavailable", ha="center", va="center", fontsize=11)

    fig.suptitle("Matched-compute study coverage and available outcome evidence", y=0.995, fontsize=15.5)
    save_figure(fig, figures_dir / "quality_by_task.png")


def plot_diagnostics_figure(task06_blob, task01_blob, execution_report, budget_rows):
    fig, axes = plt.subplots(2, 2, figsize=(15.4, 11.6), constrained_layout=True)
    ax_a, ax_b, ax_c, ax_d = axes.flatten()

    if budget_rows:
        datasets, ranks, compute_matrix = aggregate_budget_matrix(
            budget_rows,
            lambda row: row.get("approx_compute_units"),
            aggfunc=safe_median,
        )
        draw_heatmap(
            ax_a,
            datasets,
            ranks,
            compute_matrix,
            "Median adaptation compute budget",
            "Blues",
            format_compute,
        )

        step_key = "max_steps"
        formatter = format_steps
        if not any(row.get("max_steps") is not None for row in budget_rows):
            step_key = "epoch_steps"
        if not any(row.get(step_key) is not None for row in budget_rows):
            step_key = "approx_epochs"
            formatter = lambda x: f"{x:.1f}"

        datasets2, ranks2, step_matrix = aggregate_budget_matrix(
            budget_rows,
            lambda row: row.get(step_key),
            aggfunc=safe_median,
        )
        draw_heatmap(
            ax_b,
            datasets2,
            ranks2,
            step_matrix,
            "Matched training opportunity",
            "Oranges",
            formatter,
        )

        feasible_key = "feasible_slice"
        feasible_title = "Feasible matched-budget slice rate"
        if not any(row.get("feasible_slice") is not None for row in budget_rows):
            feasible_key = "pilot_grid_complete"
            feasible_title = "Pilot grid completion rate"

        datasets3, ranks3, feasible_matrix = aggregate_budget_matrix(
            budget_rows,
            lambda row: 1.0 if row.get(feasible_key) is True else (0.0 if row.get(feasible_key) is False else None),
            aggfunc=safe_mean,
        )
        draw_heatmap(
            ax_c,
            datasets3,
            ranks3,
            feasible_matrix,
            feasible_title,
            "Greens",
            format_percent,
        )
    else:
        for ax, title in zip(
            [ax_a, ax_b, ax_c],
            ["Median adaptation compute budget", "Matched training opportunity", "Feasibility diagnostics"],
        ):
            ax.axis("off")
            ax.set_title(title, pad=10)
            ax.text(0.5, 0.5, "Budget artifact unavailable", ha="center", va="center", fontsize=11)

    conclusion = extract_task06_conclusion(task06_blob)
    bars, _ = choose_artifact_bar_data(task06_blob, execution_report)
    draw_bar_chart(ax_d, bars, "Artifact and execution accounting")

    if conclusion:
        wins = to_int(conclusion.get("conclusive_low_rank_wins"))
        total = to_int(conclusion.get("paired_comparison_count"))
        regression_status = conclusion.get("regression_status")
        note_parts = []
        if wins is not None and total is not None:
            note_parts.append(f"Lower-rank wins: {wins}/{total}")
        if regression_status:
            note_parts.append(f"Regression: {regression_status}")
        if note_parts:
            ax_d.text(
                0.02,
                0.97,
                " | ".join(note_parts),
                transform=ax_d.transAxes,
                ha="left",
                va="top",
                fontsize=10,
                color="#333333",
            )

    fig.suptitle("Budget diagnostics and study accounting", y=0.995, fontsize=15.5)
    save_figure(fig, figures_dir / "mechanism_diagnostics.png")


def main():
    configure_style()

    results_summary = read_json(ARTIFACT_PATHS["results_summary"])
    execution_report = read_json(ARTIFACT_PATHS["execution_report"])
    task01_blob = get_task_blob(results_summary, "task_01")
    task06_blob = get_task_blob(results_summary, "task_06")
    budget_rows = extract_budget_rows()

    plot_main_figure(task06_blob, task01_blob, execution_report, budget_rows)
    plot_diagnostics_figure(task06_blob, task01_blob, execution_report, budget_rows)


if __name__ == "__main__":
    main()