#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
import math
import os
from collections import Counter, defaultdict
from pathlib import Path

os.environ.setdefault(
    "MPLCONFIGDIR", str((Path(__file__).resolve().parent / ".mplconfig").resolve())
)

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.ticker import PercentFormatter


project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"

RESULTS_SUMMARY_PATH = project_root / "exp/results_summary.json"
METRIC_DEFINITIONS_PATH = (
    project_root / "exp/rev01_task_01/canonical_metric_definitions.json"
)
EVALUATION_PATH = project_root / "exp/rev01_task_01/canonical_per_example_evaluation.csv"
PROMPT_TABLE_PATH = (
    project_root / "exp/rev01_task_01/canonical_per_example_prompt_table.csv"
)
SLOT_TABLE_PATH = project_root / "exp/rev01_task_01/canonical_per_example_slot_table.csv"

METHOD_LABELS = {
    "retrieval_only": "Retrieval-only",
    "intrinsic_verify": "Intrinsic verification",
    "metadata_verify": "Metadata-aware",
    "evidence_aware": "Evidence-aware",
}
METHOD_SHORT_LABELS = {
    "retrieval_only": "Retrieval",
    "intrinsic_verify": "Intrinsic",
    "metadata_verify": "Metadata",
    "evidence_aware": "Evidence",
}
METHOD_COLORS = {
    "retrieval_only": "#4C78A8",
    "intrinsic_verify": "#72B7B2",
    "metadata_verify": "#54A24B",
    "evidence_aware": "#1F5A91",
}
DOMAIN_ORDER = ["machine_learning", "biomedical_nlp", "software_engineering"]
DOMAIN_LABELS = {
    "machine_learning": "Machine Learning",
    "biomedical_nlp": "Biomedical NLP",
    "software_engineering": "Software Engineering",
}
DIAGNOSTIC_COLORS = {
    "used_metadata": "#4C78A8",
    "used_passages": "#54A24B",
    "revised_vs_retrieval": "#4C78A8",
    "revision_reference_changed": "#54A24B",
    "revision_label_changed": "#F58518",
}
FABRICATION_COLORS = {
    "wrong_paper": "#F58518",
    "metadata_error": "#54A24B",
    "unspecified": "#B8B8B8",
}


def configure_style() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "axes.edgecolor": "0.25",
            "axes.linewidth": 1.0,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.labelsize": 11,
            "axes.titlesize": 12,
            "axes.titleweight": "semibold",
            "font.family": "serif",
            "font.serif": ["Times New Roman", "Times", "Nimbus Roman", "DejaVu Serif"],
            "xtick.labelsize": 9,
            "ytick.labelsize": 9,
            "legend.fontsize": 9,
            "grid.color": "0.86",
            "grid.linewidth": 0.8,
            "grid.alpha": 0.9,
            "savefig.dpi": 300,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
        }
    )


def ensure_exists(path: Path) -> None:
    if not path.exists():
        raise FileNotFoundError(f"Required artifact not found: {path}")


def load_json(path: Path) -> dict:
    ensure_exists(path)
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def load_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    ensure_exists(path)
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        return list(reader.fieldnames or []), rows


def require_columns(name: str, fieldnames: list[str], required: list[str]) -> None:
    missing = [column for column in required if column not in fieldnames]
    if missing:
        raise ValueError(f"{name} is missing required columns: {missing}")


def first_available(fieldnames: list[str], candidates: list[str]) -> str | None:
    for candidate in candidates:
        if candidate in fieldnames:
            return candidate
    return None


def to_float(value: str | None) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def to_bool(value: str | None) -> bool | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in {"true", "1", "yes"}:
        return True
    if text in {"false", "0", "no"}:
        return False
    return None


def ordered_methods(metric_definitions: dict, prompt_rows: list[dict[str, str]]) -> list[str]:
    preferred = metric_definitions.get("primary_methods") or list(METHOD_LABELS)
    available = {row.get("regime", "").strip() for row in prompt_rows if row.get("regime")}
    methods = [method for method in preferred if method in available]
    for method in METHOD_LABELS:
        if method in available and method not in methods:
            methods.append(method)
    return methods


def mean_and_ci(values: list[float]) -> tuple[float, float]:
    if not values:
        return 0.0, 0.0
    mean_value = sum(values) / len(values)
    if len(values) == 1:
        return mean_value, 0.0
    variance = sum((value - mean_value) ** 2 for value in values) / (len(values) - 1)
    ci_half_width = 1.96 * math.sqrt(variance / len(values))
    return mean_value, ci_half_width


def prompt_metric_summary(
    prompt_rows: list[dict[str, str]], methods: list[str], metric_column: str
) -> dict[str, dict[str, float]]:
    grouped: dict[str, list[float]] = defaultdict(list)
    for row in prompt_rows:
        regime = row.get("regime", "").strip()
        value = to_float(row.get(metric_column))
        if regime in methods and value is not None:
            grouped[regime].append(value)
    summary: dict[str, dict[str, float]] = {}
    for method in methods:
        mean_value, ci_half_width = mean_and_ci(grouped.get(method, []))
        summary[method] = {
            "mean": mean_value,
            "ci": ci_half_width,
            "n": float(len(grouped.get(method, []))),
        }
    return summary


def rate_by_boolean_flag(
    rows: list[dict[str, str]], methods: list[str], flag_column: str
) -> dict[str, float]:
    counts = {method: {"true": 0, "total": 0} for method in methods}
    for row in rows:
        regime = row.get("regime", "").strip()
        flag = to_bool(row.get(flag_column))
        if regime in counts and flag is not None:
            counts[regime]["total"] += 1
            if flag:
                counts[regime]["true"] += 1
    return {
        method: (
            counts[method]["true"] / counts[method]["total"]
            if counts[method]["total"]
            else 0.0
        )
        for method in methods
    }


def domain_metric_matrix(
    prompt_rows: list[dict[str, str]], methods: list[str], metric_column: str
) -> tuple[list[str], list[list[float]]]:
    grouped: dict[tuple[str, str], list[float]] = defaultdict(list)
    for row in prompt_rows:
        regime = row.get("regime", "").strip()
        domain = (row.get("domain") or "").strip()
        value = to_float(row.get(metric_column))
        if regime in methods and domain and value is not None:
            grouped[(domain, regime)].append(value)

    observed_domains = {domain for domain, _ in grouped}
    domains = [domain for domain in DOMAIN_ORDER if domain in observed_domains]
    for domain in sorted(observed_domains):
        if domain not in domains:
            domains.append(domain)

    matrix: list[list[float]] = []
    for domain in domains:
        row_values = []
        for method in methods:
            values = grouped.get((domain, method), [])
            row_values.append(sum(values) / len(values) if values else 0.0)
        matrix.append(row_values)
    return domains, matrix


def fabrication_subtype_mix(
    rows: list[dict[str, str]], methods: list[str], subtype_column: str
) -> tuple[list[str], dict[str, dict[str, float]]]:
    counts = {method: Counter() for method in methods}
    for row in rows:
        regime = row.get("regime", "").strip()
        label = row.get("label", "").strip()
        subtype = (row.get(subtype_column) or "").strip() or "unspecified"
        if regime in counts and label == "fabricated":
            counts[regime][subtype] += 1

    preferred_order = ["wrong_paper", "metadata_error", "unspecified"]
    subtype_order: list[str] = []
    seen: set[str] = set()
    for subtype in preferred_order:
        if any(counts[method][subtype] > 0 for method in methods):
            subtype_order.append(subtype)
            seen.add(subtype)
    for method in methods:
        for subtype, count in counts[method].items():
            if count > 0 and subtype not in seen:
                subtype_order.append(subtype)
                seen.add(subtype)

    shares: dict[str, dict[str, float]] = {}
    for method in methods:
        total = sum(counts[method].values())
        shares[method] = {
            subtype: (counts[method][subtype] / total if total else 0.0)
            for subtype in subtype_order
        }
    return subtype_order, shares


def annotate_bars(ax: plt.Axes, values: list[float], x_positions: list[float]) -> None:
    for x, value in zip(x_positions, values):
        ax.text(
            x,
            min(value + 0.03, 1.02),
            f"{value * 100:.1f}%",
            ha="center",
            va="bottom",
            fontsize=8,
            color="0.15",
        )


def infer_num_prompts(results_summary: dict, prompt_rows: list[dict[str, str]]) -> int:
    task_candidates = ["rev01_task_01", "task_02", "task_01"]
    for task_name in task_candidates:
        task_payload = results_summary.get("tasks", {}).get(task_name, {})
        for key in ["num_prompts", "prompt_count"]:
            value = task_payload.get(key)
            if isinstance(value, int) and value > 0:
                return value
    return len({row.get("prompt_id") for row in prompt_rows if row.get("prompt_id")})


def plot_main_figure(
    prompt_rows: list[dict[str, str]],
    prompt_fieldnames: list[str],
    methods: list[str],
    n_prompts: int,
) -> None:
    metric_specs = [
        (["support_rate", "usefulness", "strict_support_rate"], "Supported citations"),
        (["fabricated_citation_rate"], "Fabricated citations"),
        (["coverage", "correctness_given_emitted"], "Citation coverage"),
    ]

    fig, axes = plt.subplots(1, 3, figsize=(18.5, 7.4), constrained_layout=True)
    x_positions = list(range(len(methods)))
    bar_colors = [METHOD_COLORS.get(method, "#4C78A8") for method in methods]

    for axis, (candidates, title) in zip(axes, metric_specs):
        metric_column = first_available(prompt_fieldnames, candidates)
        if metric_column is None:
            raise ValueError(f"Prompt table is missing all candidates for {title}: {candidates}")

        summary = prompt_metric_summary(prompt_rows, methods, metric_column)
        means = [summary[method]["mean"] for method in methods]
        cis = [summary[method]["ci"] for method in methods]

        axis.bar(
            x_positions,
            means,
            color=bar_colors,
            width=0.72,
            edgecolor="0.25",
            linewidth=0.8,
            zorder=2,
        )
        axis.errorbar(
            x_positions,
            means,
            yerr=cis,
            fmt="none",
            ecolor="0.15",
            elinewidth=1.1,
            capsize=3.5,
            capthick=1.1,
            zorder=3,
        )
        annotate_bars(axis, means, x_positions)
        axis.set_title(title)
        axis.set_xticks(x_positions, [METHOD_SHORT_LABELS.get(method, method) for method in methods])
        axis.tick_params(axis="x", rotation=18)
        axis.set_ylim(0.0, 1.08)
        axis.yaxis.set_major_formatter(PercentFormatter(1.0))
        axis.grid(axis="y", zorder=1)

    axes[0].set_ylabel("Prompt-level mean")
    fig.suptitle(f"Main citation-quality outcomes across {n_prompts} prompts", fontsize=13, y=1.02)
    fig.savefig(figures_dir / "quality_by_task.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_diagnostic_figure(
    prompt_rows: list[dict[str, str]],
    prompt_fieldnames: list[str],
    slot_rows: list[dict[str, str]],
    slot_fieldnames: list[str],
    evaluation_rows: list[dict[str, str]],
    evaluation_fieldnames: list[str],
    methods: list[str],
) -> None:
    bool_rows = slot_rows
    bool_fieldnames = slot_fieldnames
    if "used_metadata" not in bool_fieldnames or "used_passages" not in bool_fieldnames:
        bool_rows = evaluation_rows
        bool_fieldnames = evaluation_fieldnames

    used_metadata_col = first_available(bool_fieldnames, ["used_metadata"])
    used_passages_col = first_available(bool_fieldnames, ["used_passages"])
    revised_col = first_available(
        bool_fieldnames, ["revised_vs_retrieval", "revision_reference_changed", "revision_label_changed"]
    )
    ref_change_col = first_available(bool_fieldnames, ["revision_reference_changed"])
    label_change_col = first_available(bool_fieldnames, ["revision_label_changed"])

    support_metric_col = first_available(
        prompt_fieldnames, ["support_rate", "usefulness", "strict_support_rate"]
    )
    if support_metric_col is None:
        raise ValueError("Prompt table is missing support-rate candidates.")

    subtype_col = first_available(slot_fieldnames, ["fabrication_subtype", "passage_support"])
    if subtype_col is None:
        raise ValueError("Slot table is missing fabrication subtype fallbacks.")

    fig, axes = plt.subplots(2, 2, figsize=(13.8, 10.2), constrained_layout=True)
    method_positions = list(range(len(methods)))
    method_labels = [METHOD_SHORT_LABELS.get(method, method) for method in methods]

    ax = axes[0, 0]
    evidence_metrics: list[tuple[str, str, str]] = []
    if used_metadata_col is not None:
        evidence_metrics.append(("Metadata consulted", used_metadata_col, DIAGNOSTIC_COLORS["used_metadata"]))
    if used_passages_col is not None:
        evidence_metrics.append(("Passages consulted", used_passages_col, DIAGNOSTIC_COLORS["used_passages"]))
    width = 0.34 if len(evidence_metrics) > 1 else 0.56
    for index, (label, column, color) in enumerate(evidence_metrics):
        rates = rate_by_boolean_flag(bool_rows, methods, column)
        offset = (index - (len(evidence_metrics) - 1) / 2.0) * width
        x_values = [position + offset for position in method_positions]
        y_values = [rates[method] for method in methods]
        ax.bar(
            x_values,
            y_values,
            width=width,
            color=color,
            edgecolor="0.25",
            linewidth=0.8,
            label=label,
            zorder=2,
        )
    ax.set_title("Evidence access at the citation-slot level")
    ax.set_ylabel("Share of citation slots")
    ax.set_xticks(method_positions, method_labels)
    ax.tick_params(axis="x", rotation=18)
    ax.set_ylim(0.0, 1.0)
    ax.yaxis.set_major_formatter(PercentFormatter(1.0))
    ax.grid(axis="y", zorder=1)
    if evidence_metrics:
        ax.legend(frameon=False, loc="upper left")

    ax = axes[0, 1]
    revision_metrics: list[tuple[str, str]] = []
    if revised_col is not None:
        revision_metrics.append(("Any revision", revised_col))
    if ref_change_col is not None and ref_change_col != revised_col:
        revision_metrics.append(("Reference changed", ref_change_col))
    if label_change_col is not None and label_change_col not in {revised_col, ref_change_col}:
        revision_metrics.append(("Label changed", label_change_col))
    width = 0.24 if len(revision_metrics) >= 3 else 0.32
    for index, (label, column) in enumerate(revision_metrics):
        rates = rate_by_boolean_flag(bool_rows, methods, column)
        offset = (index - (len(revision_metrics) - 1) / 2.0) * width
        ax.bar(
            [position + offset for position in method_positions],
            [rates[method] for method in methods],
            width=width,
            color=DIAGNOSTIC_COLORS.get(column, "#4C78A8"),
            edgecolor="0.25",
            linewidth=0.8,
            label=label,
            zorder=2,
        )
    ax.set_title("Revision dynamics relative to retrieval-only")
    ax.set_ylabel("Share of citation slots")
    ax.set_xticks(method_positions, method_labels)
    ax.tick_params(axis="x", rotation=18)
    ax.set_ylim(0.0, 1.0)
    ax.yaxis.set_major_formatter(PercentFormatter(1.0))
    ax.grid(axis="y", zorder=1)
    if revision_metrics:
        ax.legend(frameon=False, loc="upper left")

    ax = axes[1, 0]
    domains, matrix = domain_metric_matrix(prompt_rows, methods, support_metric_col)
    cmap = LinearSegmentedColormap.from_list(
        "academic_blues", ["#EAF2F8", "#B7D4EA", "#6BAED6", "#2C7FB8", "#0B4F6C"]
    )
    heatmap = ax.imshow(matrix, cmap=cmap, vmin=0.20, vmax=0.80, aspect="equal")
    ax.set_title("Support rate by domain")
    ax.set_xticks(method_positions, method_labels)
    ax.set_yticks(
        list(range(len(domains))),
        [DOMAIN_LABELS.get(domain, domain.replace("_", " ").title()) for domain in domains],
    )
    ax.tick_params(axis="x", rotation=18)
    for row_index, row_values in enumerate(matrix):
        for col_index, value in enumerate(row_values):
            ax.text(
                col_index,
                row_index,
                f"{value * 100:.0f}",
                ha="center",
                va="center",
                fontsize=8,
                color="white" if value >= 0.55 else "0.15",
            )
    colorbar = fig.colorbar(heatmap, ax=ax, fraction=0.05, pad=0.04)
    colorbar.ax.yaxis.set_major_formatter(PercentFormatter(1.0))
    colorbar.set_label("Prompt-level mean")

    ax = axes[1, 1]
    subtype_order, subtype_shares = fabrication_subtype_mix(slot_rows, methods, subtype_col)
    baseline = [0.0] * len(methods)
    for subtype in subtype_order:
        heights = [subtype_shares[method].get(subtype, 0.0) for method in methods]
        ax.bar(
            method_positions,
            heights,
            bottom=baseline,
            width=0.72,
            color=FABRICATION_COLORS.get(subtype, "#72B7B2"),
            edgecolor="white",
            linewidth=0.7,
            label=subtype.replace("_", " ").title(),
            zorder=2,
        )
        baseline = [base + height for base, height in zip(baseline, heights)]
    ax.set_title("Fabrication subtype composition")
    ax.set_ylabel("Share within fabricated citations")
    ax.set_xticks(method_positions, method_labels)
    ax.tick_params(axis="x", rotation=18)
    ax.set_ylim(0.0, 1.0)
    ax.yaxis.set_major_formatter(PercentFormatter(1.0))
    ax.grid(axis="y", zorder=1)
    if subtype_order:
        ax.legend(frameon=False, loc="upper right")

    fig.savefig(figures_dir / "mechanism_diagnostics.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    configure_style()
    figures_dir.mkdir(parents=True, exist_ok=True)

    results_summary = load_json(RESULTS_SUMMARY_PATH)
    metric_definitions = load_json(METRIC_DEFINITIONS_PATH)
    evaluation_fieldnames, evaluation_rows = load_csv(EVALUATION_PATH)
    prompt_fieldnames, prompt_rows = load_csv(PROMPT_TABLE_PATH)
    slot_fieldnames, slot_rows = load_csv(SLOT_TABLE_PATH)

    require_columns(
        "canonical_per_example_prompt_table.csv",
        prompt_fieldnames,
        ["prompt_id", "regime", "domain", "support_rate", "fabricated_citation_rate"],
    )
    require_columns(
        "canonical_per_example_slot_table.csv",
        slot_fieldnames,
        ["prompt_id", "regime", "label"],
    )
    require_columns(
        "canonical_per_example_evaluation.csv",
        evaluation_fieldnames,
        ["prompt_id", "regime"],
    )

    methods = ordered_methods(metric_definitions, prompt_rows)
    if not methods:
        raise ValueError("No evaluation methods were recovered from the canonical prompt table.")

    n_prompts = infer_num_prompts(results_summary, prompt_rows)

    plot_main_figure(prompt_rows, prompt_fieldnames, methods, n_prompts)
    plot_diagnostic_figure(
        prompt_rows,
        prompt_fieldnames,
        slot_rows,
        slot_fieldnames,
        evaluation_rows,
        evaluation_fieldnames,
        methods,
    )


if __name__ == "__main__":
    main()