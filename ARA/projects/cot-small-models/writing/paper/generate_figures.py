from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np


project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"
figures_dir.mkdir(parents=True, exist_ok=True)

ARTIFACTS = {
    "results_summary": project_root / "exp/results_summary.json",
    "task01_compact_summary": project_root / "exp/rev01_task_01/outputs/compact_summary_table.csv",
    "task01_condition_summaries": project_root / "exp/rev01_task_01/outputs/condition_summaries.csv",
    "task01_per_example": project_root / "exp/rev01_task_01/outputs/per_example_records.json",
    "task01_results": project_root / "exp/rev01_task_01/results.json",
    "task02_condition_metrics": project_root / "exp/rev01_task_02/outputs/condition_metrics.csv",
    "task02_comparison_table": project_root / "exp/rev01_task_02/outputs/comparison_table.csv",
    "task02_per_example": project_root / "exp/rev01_task_02/outputs/per_example_adherence.json",
    "task02_results": project_root / "exp/rev01_task_02/results.json",
}

DATASET_ORDER = ["gsm8k", "syllogisms"]
FORMAT_ORDER = ["direct", "verbose_cot", "compressed_cot"]
DECODING_ORDER = ["greedy", "self_consistency"]
MODEL_ORDER = ["gpt2", "EleutherAI/pythia-160m", "EleutherAI/pythia-410m"]
ROLE_ORDER = ["base", "instruction_tuned"]

SAVE_DPI = 320
QUALITY_FIGSIZE = (15.6, 7.0)
DIAGNOSTIC_FIGSIZE = (15.6, 10.8)

COLORS = {
    "blue": "#2F6690",
    "green": "#3A7D44",
    "orange": "#D97706",
    "light_blue": "#A9C5D3",
    "light_green": "#9FC490",
    "light_orange": "#F2B880",
    "gray": "#666666",
    "grid": "#D9D9D9",
    "text": "#1F1F1F",
}

mpl.rcParams.update(
    {
        "font.family": "serif",
        "font.serif": ["DejaVu Serif", "Times New Roman", "Times"],
        "mathtext.fontset": "dejavuserif",
        "axes.titlesize": 12,
        "axes.labelsize": 11,
        "axes.linewidth": 0.8,
        "axes.edgecolor": "#4A4A4A",
        "axes.facecolor": "white",
        "figure.facecolor": "white",
        "savefig.facecolor": "white",
        "xtick.labelsize": 9.5,
        "ytick.labelsize": 9.5,
        "xtick.color": COLORS["text"],
        "ytick.color": COLORS["text"],
        "axes.labelcolor": COLORS["text"],
        "text.color": COLORS["text"],
        "legend.fontsize": 9,
        "legend.frameon": False,
        "grid.color": COLORS["grid"],
        "grid.linewidth": 0.6,
        "grid.alpha": 0.8,
    }
)


def ensure_exists(path: Path) -> Path:
    if not path.exists():
        raise FileNotFoundError(f"Required artifact not found: {path}")
    return path


def read_json(path: Path):
    ensure_exists(path)
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def read_csv_records(path: Path) -> list[dict]:
    ensure_exists(path)
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def as_float(value, default=0.0) -> float:
    if value is None or value == "":
        return float(default)
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def as_int(value, default=0) -> int:
    if value is None or value == "":
        return int(default)
    if isinstance(value, bool):
        return int(value)
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return int(default)


def as_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    return text in {"1", "true", "t", "yes", "y"}


def require_columns(records: list[dict], required: list[str], artifact_name: str) -> None:
    if not records:
        raise ValueError(f"{artifact_name} is empty.")
    available = set(records[0].keys())
    missing = [col for col in required if col not in available]
    if missing:
        raise KeyError(f"{artifact_name} is missing required columns: {missing}")


def choose_first_present(records: list[dict], candidates: list[str], artifact_name: str) -> str:
    if not records:
        raise ValueError(f"{artifact_name} is empty.")
    available = set(records[0].keys())
    for col in candidates:
        if col in available:
            return col
    raise KeyError(f"{artifact_name} does not contain any of the candidate columns: {candidates}")


def short_model_name(name: str) -> str:
    if "/" in name:
        name = name.split("/", 1)[1]
    return name.replace("Qwen2.5-0.5B-Instruct", "Qwen 0.5B").replace("pythia-", "Pythia ").replace("m", "M")


def label_dataset(name: str) -> str:
    return "GSM8K" if name == "gsm8k" else "Syllogisms" if name == "syllogisms" else name


def label_format(name: str) -> str:
    return {
        "direct": "Direct",
        "verbose_cot": "Verbose CoT",
        "compressed_cot": "Compressed CoT",
    }.get(name, name)


def label_decoding(name: str) -> str:
    return {
        "greedy": "Greedy",
        "self_consistency": "Self-consistency",
    }.get(name, name)


def aggregate_mean(rows: list[dict], field: str) -> float:
    if not rows:
        return 0.0
    return sum(as_float(row.get(field, 0.0)) for row in rows) / len(rows)


def save_figure(fig: plt.Figure, output_path: Path) -> None:
    fig.savefig(output_path, dpi=SAVE_DPI, pad_inches=0.04)
    plt.close(fig)


def plot_heatmap(
    ax,
    matrix,
    row_labels,
    col_labels,
    cmap,
    vmin,
    vmax,
    title,
    cbar_label,
    fmt="{:.1f}",
):
    im = ax.imshow(matrix, cmap=cmap, vmin=vmin, vmax=vmax, interpolation="nearest", aspect="auto")
    if matrix.size:
        box_aspect = 0.42 * (matrix.shape[0] / max(matrix.shape[1], 1))
        ax.set_box_aspect(min(1.55, max(0.6, box_aspect)))
    ax.set_title(title, pad=10)
    ax.set_xticks(np.arange(len(col_labels)))
    ax.set_xticklabels(col_labels, rotation=25, ha="right")
    ax.set_yticks(np.arange(len(row_labels)))
    ax.set_yticklabels(row_labels)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_xticks(np.arange(-0.5, len(col_labels), 1), minor=True)
    ax.set_yticks(np.arange(-0.5, len(row_labels), 1), minor=True)
    ax.grid(which="minor", color="white", linewidth=1.0)
    ax.tick_params(which="minor", bottom=False, left=False)

    threshold = (vmin + vmax) / 2.0
    for i in range(matrix.shape[0]):
        for j in range(matrix.shape[1]):
            value = matrix[i, j]
            color = "white" if value > threshold else COLORS["text"]
            ax.text(j, i, fmt.format(value), ha="center", va="center", fontsize=8.2, color=color)

    cbar = plt.colorbar(im, ax=ax, fraction=0.045, pad=0.025)
    cbar.outline.set_linewidth(0.6)
    cbar.set_label(cbar_label)
    return im


def load_primary_audit_summary():
    condition_rows = read_csv_records(ARTIFACTS["task01_condition_summaries"])
    require_columns(
        condition_rows,
        [
            "model",
            "dataset",
            "format",
            "decoding_mode",
            "num_examples",
            "accuracy",
            "answer_rate",
            "avg_output_tokens_per_example",
            "avg_output_tokens_per_sample",
            "requested_samples_per_item",
        ],
        "task01_condition_summaries",
    )
    return condition_rows


def load_primary_per_example():
    records = read_json(ARTIFACTS["task01_per_example"])
    if not isinstance(records, list) or not records:
        raise ValueError("task01_per_example must be a non-empty JSON list.")
    return records


def load_budget_condition_metrics():
    rows = read_csv_records(ARTIFACTS["task02_condition_metrics"])
    require_columns(
        rows,
        [
            "model",
            "dataset",
            "format",
            "num_examples",
            "accuracy",
            "model_role",
        ],
        "task02_condition_metrics",
    )
    return rows


def load_budget_comparison_table():
    rows = read_csv_records(ARTIFACTS["task02_comparison_table"])
    require_columns(
        rows,
        [
            "dataset",
            "format",
            "accuracy_delta_instruction_minus_base",
        ],
        "task02_comparison_table",
    )
    return rows


def load_budget_per_example():
    records = read_json(ARTIFACTS["task02_per_example"])
    if not isinstance(records, list) or not records:
        raise ValueError("task02_per_example must be a non-empty JSON list.")
    return records


def summarize_task01_by_dataset(per_example_records: list[dict]) -> dict[str, dict[str, float]]:
    grouped = defaultdict(list)
    for rec in per_example_records:
        grouped[rec.get("dataset", "unknown")].append(rec)

    summary = {}
    for dataset, rows in grouped.items():
        exact_rate = sum(1 for row in rows if as_bool(row.get("correct"))) / len(rows)
        answer_rate = sum(1 for row in rows if as_bool(row.get("answerable"))) / len(rows)

        example_nonempty = 0
        example_generation_error = 0
        total_sample_slots = 0
        nonempty_sample_slots = 0

        for row in rows:
            samples = row.get("samples", []) or []
            had_nonempty = False
            had_error = False
            for sample in samples:
                total_sample_slots += 1
                if as_bool(sample.get("is_nonempty")):
                    had_nonempty = True
                    nonempty_sample_slots += 1
                if str(sample.get("error", "")).strip():
                    had_error = True
            if had_nonempty:
                example_nonempty += 1
            if had_error:
                example_generation_error += 1

        summary[dataset] = {
            "exact_rate": exact_rate,
            "answer_rate": answer_rate,
            "nonempty_example_rate": example_nonempty / len(rows),
            "nonempty_sample_rate": (nonempty_sample_slots / total_sample_slots) if total_sample_slots else 0.0,
            "generation_error_rate": example_generation_error / len(rows),
            "n_examples": float(len(rows)),
        }
    return summary


def summarize_task02_by_dataset(per_example_records: list[dict]) -> dict[str, dict[str, float]]:
    grouped = defaultdict(list)
    for rec in per_example_records:
        grouped[rec.get("dataset", "unknown")].append(rec)

    parseable_col = choose_first_present(
        per_example_records,
        ["parseable_output", "valid_answer_marker", "schema_compliant"],
        "task02_per_example",
    )
    schema_col = choose_first_present(
        per_example_records,
        ["schema_compliant", "valid_answer_marker", "parseable_output"],
        "task02_per_example",
    )
    nonempty_col = choose_first_present(
        per_example_records,
        ["nonempty_line_count", "output_tokens"],
        "task02_per_example",
    )

    summary = {}
    for dataset, rows in grouped.items():
        exact_rate = sum(1 for row in rows if as_bool(row.get("correct"))) / len(rows)
        parseable_rate = sum(1 for row in rows if as_bool(row.get(parseable_col))) / len(rows)
        schema_rate = sum(1 for row in rows if as_bool(row.get(schema_col))) / len(rows)
        nonempty_rate = sum(1 for row in rows if as_int(row.get(nonempty_col)) > 0) / len(rows)

        generation_error_rate = (
            sum(
                1
                for row in rows
                if str(row.get("generation_error", "")).strip()
                or str(row.get("invalid_output_category", "")).strip() == "generation_error"
            )
            / len(rows)
        )

        summary[dataset] = {
            "exact_rate": exact_rate,
            "parseable_rate": parseable_rate,
            "schema_rate": schema_rate,
            "nonempty_rate": nonempty_rate,
            "generation_error_rate": generation_error_rate,
            "n_examples": float(len(rows)),
        }
    return summary


def build_quality_figure(task01_summary: dict[str, dict[str, float]], task02_summary: dict[str, dict[str, float]]) -> None:
    fig, axes = plt.subplots(1, 2, figsize=QUALITY_FIGSIZE, constrained_layout=True)

    x = np.arange(len(DATASET_ORDER))
    width = 0.17

    primary_metrics = [
        ("Exact match", "exact_rate", COLORS["blue"]),
        ("Answer rate", "answer_rate", COLORS["green"]),
        ("Non-empty output", "nonempty_example_rate", COLORS["light_blue"]),
        ("Generation error", "generation_error_rate", COLORS["orange"]),
    ]
    budget_metrics = [
        ("Exact match", "exact_rate", COLORS["blue"]),
        ("Parseable output", "parseable_rate", COLORS["green"]),
        ("Schema compliant", "schema_rate", COLORS["light_green"]),
        ("Generation error", "generation_error_rate", COLORS["orange"]),
    ]

    primary_ax = axes[0]
    for idx, (label, key, color) in enumerate(primary_metrics):
        values = [task01_summary.get(dataset, {}).get(key, 0.0) for dataset in DATASET_ORDER]
        primary_ax.bar(
            x + (idx - 1.5) * width,
            values,
            width=width,
            color=color,
            label=label,
            edgecolor="white",
            linewidth=0.6,
        )
    primary_ax.set_title("Primary Audit: Condition Quality by Task")
    primary_ax.set_xticks(x)
    primary_ax.set_xticklabels([label_dataset(dataset) for dataset in DATASET_ORDER])
    primary_ax.set_ylabel("Rate")
    primary_ax.set_ylim(0.0, 1.05)
    primary_ax.grid(axis="y")
    primary_ax.legend(loc="upper left", ncol=2, handlelength=1.4, columnspacing=1.2)
    total_primary_examples = int(sum(task01_summary.get(dataset, {}).get("n_examples", 0) for dataset in DATASET_ORDER))
    primary_ax.text(
        0.985,
        0.015,
        f"n={total_primary_examples:,}",
        transform=primary_ax.transAxes,
        ha="right",
        va="bottom",
        fontsize=8.4,
        color=COLORS["gray"],
    )

    budget_ax = axes[1]
    for idx, (label, key, color) in enumerate(budget_metrics):
        values = [task02_summary.get(dataset, {}).get(key, 0.0) for dataset in DATASET_ORDER]
        budget_ax.bar(
            x + (idx - 1.5) * width,
            values,
            width=width,
            color=color,
            label=label,
            edgecolor="white",
            linewidth=0.6,
        )
    budget_ax.set_title("Budget-Parity Audit: Condition Quality by Task")
    budget_ax.set_xticks(x)
    budget_ax.set_xticklabels([label_dataset(dataset) for dataset in DATASET_ORDER])
    budget_ax.set_ylabel("Rate")
    budget_ax.set_ylim(0.0, 1.05)
    budget_ax.grid(axis="y")
    budget_ax.legend(loc="upper left", ncol=2, handlelength=1.4, columnspacing=1.2)
    total_budget_examples = int(sum(task02_summary.get(dataset, {}).get("n_examples", 0) for dataset in DATASET_ORDER))
    budget_ax.text(
        0.985,
        0.015,
        f"n={total_budget_examples:,}",
        transform=budget_ax.transAxes,
        ha="right",
        va="bottom",
        fontsize=8.4,
        color=COLORS["gray"],
    )

    save_figure(fig, figures_dir / "quality_by_task.png")


def build_primary_zero_token_heatmap(condition_rows: list[dict]):
    row_labels = []
    matrix_rows = []
    ordered_conditions = [(d, f, dec) for d in DATASET_ORDER for f in FORMAT_ORDER for dec in DECODING_ORDER]

    for dataset, fmt, decoding in ordered_conditions:
        row = []
        for model in MODEL_ORDER:
            matching = [
                r
                for r in condition_rows
                if r.get("dataset") == dataset
                and r.get("format") == fmt
                and r.get("decoding_mode") == decoding
                and r.get("model") == model
            ]
            row.append(aggregate_mean(matching, "avg_output_tokens_per_example"))
        matrix_rows.append(row)
        row_labels.append(f"{label_dataset(dataset)} | {label_format(fmt)} | {label_decoding(decoding)}")

    return np.array(matrix_rows, dtype=float), row_labels, [short_model_name(m) for m in MODEL_ORDER]


def build_budget_error_heatmap(condition_rows: list[dict]):
    invalid_rate_col = choose_first_present(
        condition_rows,
        ["invalid_rate__generation_error", "invalid_count__generation_error"],
        "task02_condition_metrics",
    )
    row_labels = [label_format(fmt) for fmt in FORMAT_ORDER]
    col_labels = [f"{label_dataset(d)}\n{role.replace('_', ' ')}" for d in DATASET_ORDER for role in ROLE_ORDER]
    matrix = np.zeros((len(FORMAT_ORDER), len(DATASET_ORDER) * len(ROLE_ORDER)), dtype=float)

    for i, fmt in enumerate(FORMAT_ORDER):
        for j, (dataset, role) in enumerate((d, r) for d in DATASET_ORDER for r in ROLE_ORDER):
            matching = [
                r
                for r in condition_rows
                if r.get("dataset") == dataset and r.get("format") == fmt and r.get("model_role") == role
            ]
            if not matching:
                continue
            if invalid_rate_col == "invalid_rate__generation_error":
                matrix[i, j] = aggregate_mean(matching, invalid_rate_col)
            else:
                numer = sum(as_float(r.get("invalid_count__generation_error")) for r in matching)
                denom = sum(as_float(r.get("num_examples")) for r in matching)
                matrix[i, j] = numer / denom if denom else 0.0

    return matrix, row_labels, col_labels


def build_sampling_budget_series(condition_rows: list[dict]):
    requested = []
    observed = []
    labels = []
    for decoding in DECODING_ORDER:
        subset = [r for r in condition_rows if r.get("decoding_mode") == decoding]
        labels.append(label_decoding(decoding))
        requested.append(aggregate_mean(subset, "requested_samples_per_item"))
        observed.append(aggregate_mean(subset, "avg_output_tokens_per_sample"))
    return labels, np.array(requested, dtype=float), np.array(observed, dtype=float)


def build_failure_boundary_summary(results_summary: dict):
    task_key = "revrun_20260426_081653_r01_task_03"
    task = results_summary.get("tasks", {}).get(task_key, {})
    taxonomy_counts = task.get("taxonomy_counts", {}) or {}
    failure = task.get("failure", {}) or {}
    validation = task.get("validation_boundary", {}) or {}
    budget_parity = task.get("budget_parity", {}) or {}

    labels = [
        "Schema failure\ncount",
        "Failure\nreproduced",
        "Reached\nDataset Load",
        "Downstream metrics\navailable",
        "Budget-parity\navailable",
    ]
    values = [
        float(sum(as_float(v) for v in taxonomy_counts.values())) if taxonomy_counts else 0.0,
        1.0 if failure.get("reproduced") else 0.0,
        1.0 if validation.get("reached_stage") == "dataset_load" else 0.0,
        1.0 if validation.get("downstream_metrics_available") else 0.0,
        1.0 if budget_parity.get("available") else 0.0,
    ]
    return labels, values, failure.get("error_type", "RuntimeError"), failure.get("benchmark_subset", "")


def build_diagnostics_figure(
    task01_condition_rows: list[dict],
    task02_condition_rows: list[dict],
    results_summary: dict,
) -> None:
    fig, axes = plt.subplots(
        2,
        2,
        figsize=DIAGNOSTIC_FIGSIZE,
        constrained_layout=True,
        gridspec_kw={"width_ratios": [1.25, 1.0]},
    )
    ax1, ax2, ax3, ax4 = axes.flat

    zero_token_matrix, zero_token_rows, zero_token_cols = build_primary_zero_token_heatmap(task01_condition_rows)
    plot_heatmap(
        ax1,
        zero_token_matrix,
        zero_token_rows,
        zero_token_cols,
        cmap=mpl.cm.Blues,
        vmin=0.0,
        vmax=max(1.0, float(np.max(zero_token_matrix)) if zero_token_matrix.size else 1.0),
        title="A. Primary Audit: Average Output Tokens per Example",
        cbar_label="Tokens",
        fmt="{:.1f}",
    )

    error_matrix, error_rows, error_cols = build_budget_error_heatmap(task02_condition_rows)
    plot_heatmap(
        ax2,
        error_matrix,
        error_rows,
        error_cols,
        cmap=mpl.cm.Oranges,
        vmin=0.0,
        vmax=1.0,
        title="B. Budget-Parity Audit: Generation-Error Rate",
        cbar_label="Rate",
        fmt="{:.2f}",
    )

    budget_labels, requested_samples, observed_tokens = build_sampling_budget_series(task01_condition_rows)
    xpos = np.arange(len(budget_labels))
    bars = ax3.bar(
        xpos,
        requested_samples,
        width=0.56,
        color=COLORS["light_green"],
        edgecolor="white",
        linewidth=0.7,
        label="Requested samples per item",
    )
    ax3.set_xticks(xpos)
    ax3.set_xticklabels(budget_labels)
    ax3.set_ylabel("Requested samples")
    ax3.set_title("C. Decoding Budget Requested vs. Output Realized")
    ax3.grid(axis="y")
    ax3.set_ylim(0.0, max(5.5, requested_samples.max() + 0.5 if requested_samples.size else 1.0))

    ax3b = ax3.twinx()
    ax3b.plot(
        xpos,
        observed_tokens,
        color=COLORS["blue"],
        marker="o",
        linewidth=1.8,
        markersize=5.5,
        label="Observed output tokens per sample",
    )
    ax3b.set_ylabel("Observed output tokens")
    ax3b.set_ylim(0.0, max(1.0, observed_tokens.max() + 0.2 if observed_tokens.size else 1.0))

    for rect, value in zip(bars, requested_samples):
        ax3.text(
            rect.get_x() + rect.get_width() / 2.0,
            rect.get_height() + 0.08,
            f"{value:.0f}",
            ha="center",
            va="bottom",
            fontsize=8.4,
        )
    for x, value in zip(xpos, observed_tokens):
        ax3b.text(
            x,
            value + 0.03,
            f"{value:.1f}",
            ha="center",
            va="bottom",
            fontsize=8.4,
            color=COLORS["blue"],
        )

    h1, l1 = ax3.get_legend_handles_labels()
    h2, l2 = ax3b.get_legend_handles_labels()
    ax3.legend(h1 + h2, l1 + l2, loc="upper right")

    failure_labels, failure_values, error_type, benchmark_subset = build_failure_boundary_summary(results_summary)
    y = np.arange(len(failure_labels))
    failure_colors = [
        COLORS["orange"],
        COLORS["light_orange"],
        COLORS["light_blue"],
        COLORS["gray"],
        COLORS["green"],
    ]
    ax4.barh(y, failure_values, color=failure_colors, edgecolor="white", linewidth=0.7)
    ax4.set_yticks(y)
    ax4.set_yticklabels(failure_labels)
    ax4.set_xlim(0.0, max(1.05, max(failure_values) + 0.05 if failure_values else 1.0))
    ax4.set_xlabel("Observed value")
    ax4.set_title("D. Rerun Failure Localization and Validation Boundary")
    ax4.grid(axis="x")

    for yi, value in zip(y, failure_values):
        ax4.text(value + 0.02, yi, f"{value:.0f}", va="center", ha="left", fontsize=8.4)

    note = error_type if error_type else "RuntimeError"
    if benchmark_subset:
        note = f"{note}: {benchmark_subset}"
    ax4.text(
        0.99,
        0.02,
        note,
        transform=ax4.transAxes,
        ha="right",
        va="bottom",
        fontsize=8.1,
        color=COLORS["gray"],
    )

    save_figure(fig, figures_dir / "mechanism_diagnostics.png")


def main():
    for path in ARTIFACTS.values():
        ensure_exists(path)

    results_summary = read_json(ARTIFACTS["results_summary"])
    task01_condition_rows = load_primary_audit_summary()
    task01_per_example = load_primary_per_example()
    task02_condition_rows = load_budget_condition_metrics()
    _ = load_budget_comparison_table()
    task02_per_example = load_budget_per_example()

    task01_summary = summarize_task01_by_dataset(task01_per_example)
    task02_summary = summarize_task02_by_dataset(task02_per_example)

    build_quality_figure(task01_summary, task02_summary)
    build_diagnostics_figure(task01_condition_rows, task02_condition_rows, results_summary)


if __name__ == "__main__":
    main()