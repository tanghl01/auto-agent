#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch


project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"
figures_dir.mkdir(parents=True, exist_ok=True)

ARTIFACTS = {
    "results_summary": project_root / "exp/results_summary.json",
    "task01_results": project_root / "exp/revrun_20260418_190849_r01_task_01/results.json",
    "artifact_inventory": project_root / "exp/revrun_20260418_190849_r01_task_01/artifact_inventory.json",
    "benchmark_audit": project_root / "exp/revrun_20260418_190849_r01_task_01/benchmark_audit.csv",
    "dataset_accounting": project_root / "exp/revrun_20260418_190849_r01_task_01/dataset_accounting_summary.json",
    "task02_results": project_root / "exp/revrun_20260418_190849_r01_task_02/results.json",
    "task02_metrics": project_root / "exp/revrun_20260418_190849_r01_task_02/per_dataset_metrics.csv",
    "aggregate_comparisons": project_root / "exp/revrun_20260418_190849_r01_task_02/aggregate_comparisons.json",
    "baseline_method_card": project_root / "exp/revrun_20260418_190849_r01_task_02/baseline_method_card.json",
}

RULE_LABELS = {
    "calibrated_margin": "Calibrated margin",
    "calibrated_confidence": "Calibrated confidence",
    "split_conformal_singleton": "Split conformal singleton",
}

PALETTE = {
    "blue": "#1f4e79",
    "green": "#4c956c",
    "orange": "#d17c2f",
    "light_blue": "#dbe8f3",
    "light_green": "#dfeee4",
    "light_orange": "#f6e6d3",
    "slate": "#4a5568",
    "soft_gray": "#c7ccd4",
    "grid": "#d7dbe2",
    "binary": "#4c956c",
    "multiclass": "#d17c2f",
    "unknown": "#7b8794",
}

RULE_COLORS = {
    "calibrated_margin": PALETTE["blue"],
    "calibrated_confidence": PALETTE["green"],
    "split_conformal_singleton": PALETTE["orange"],
}


def configure_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["STIX Two Text", "Times New Roman", "DejaVu Serif", "STIXGeneral"],
            "mathtext.fontset": "stix",
            "font.size": 11,
            "axes.titlesize": 13,
            "axes.labelsize": 11.5,
            "axes.linewidth": 0.9,
            "axes.edgecolor": "#4f5b66",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "xtick.labelsize": 10.5,
            "ytick.labelsize": 10.0,
            "xtick.color": "#2f3a45",
            "ytick.color": "#2f3a45",
            "grid.color": PALETTE["grid"],
            "grid.linewidth": 0.7,
            "grid.alpha": 0.85,
            "legend.frameon": False,
            "legend.fontsize": 10.5,
            "figure.facecolor": "white",
            "savefig.facecolor": "white",
            "savefig.dpi": 300,
        }
    )


def load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_csv(path: Path) -> list[dict]:
    csv.field_size_limit(10**8)
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def require_path(path: Path) -> Path:
    if not path.exists():
        raise FileNotFoundError(f"Required artifact is missing: {path}")
    return path


def require_columns(rows: list[dict], required: list[str], artifact_name: str) -> None:
    if not rows:
        raise ValueError(f"{artifact_name} is empty.")
    fieldnames = set(rows[0].keys())
    missing = [col for col in required if col not in fieldnames]
    if missing:
        raise KeyError(f"{artifact_name} is missing required columns: {missing}")


def parse_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    text = str(value).strip().lower()
    return text in {"1", "true", "yes", "y"}


def safe_float(value: object) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null"}:
        return None
    try:
        val = float(text)
    except (TypeError, ValueError):
        return None
    if math.isnan(val) or math.isinf(val):
        return None
    return val


def most_common_nonempty(values: list[object], default: str = "") -> str:
    cleaned = [str(v).strip() for v in values if str(v).strip()]
    if not cleaned:
        return default
    return Counter(cleaned).most_common(1)[0][0]


def choose_target_coverage(target_coverages: list[float]) -> float:
    if not target_coverages:
        return 0.80
    sorted_targets = sorted(target_coverages)
    for candidate in sorted_targets:
        if abs(candidate - 0.80) < 1e-12:
            return candidate
    return sorted_targets[len(sorted_targets) // 2]


def choose_metric_column(fieldnames: list[str], prefix: str, preferred_target: float | None = None) -> str | None:
    candidates = []
    for column in fieldnames:
        if not column.startswith(prefix):
            continue
        suffix = column[len(prefix) :]
        target_value = safe_float(suffix)
        if target_value is None:
            continue
        candidates.append((column, target_value))
    if not candidates:
        return None
    if preferred_target is None:
        return sorted(candidates, key=lambda item: item[1])[0][0]
    return min(candidates, key=lambda item: abs(item[1] - preferred_target))[0]


def pretty_coverage_label(column_name: str, fallback: str = "target") -> str:
    if not column_name:
        return fallback
    try:
        return f"{float(column_name.rsplit('_', 1)[-1]):.0%}"
    except (ValueError, TypeError):
        return fallback


def aggregate_per_dataset_metrics(rows: list[dict], target_cov: float) -> tuple[list[dict], str]:
    if not rows:
        raise ValueError("Per-dataset metrics table is empty.")

    fieldnames = list(rows[0].keys())
    primary_quality_col = "aurc" if "aurc" in fieldnames else choose_metric_column(fieldnames, "risk_at_cov_", target_cov)
    if primary_quality_col is None:
        raise KeyError("No usable quality metric was found in per_dataset_metrics.csv.")

    risk_col = choose_metric_column(fieldnames, "risk_at_cov_", target_cov)
    coverage_col = choose_metric_column(fieldnames, "coverage_at_cov_", target_cov)

    grouped: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in rows:
        dataset = str(row.get("canonical_dataset", "")).strip()
        rule = str(row.get("rule", "")).strip()
        if dataset and rule:
            grouped[(dataset, rule)].append(row)

    aggregated = []
    for (dataset, rule), group in grouped.items():
        record = {
            "canonical_dataset": dataset,
            "rule": rule,
            "task_type": most_common_nonempty([row.get("task_type", "") for row in group], default="unknown").lower(),
            "model_name": most_common_nonempty([row.get("model_name", "") for row in group]),
            "binary_redundant": parse_bool(most_common_nonempty([row.get("binary_margin_maxprob_redundant", "") for row in group])),
            "quality": None,
            "risk": None,
            "coverage": None,
        }

        quality_values = [safe_float(row.get(primary_quality_col)) for row in group]
        quality_values = [val for val in quality_values if val is not None]
        if quality_values:
            record["quality"] = sum(quality_values) / len(quality_values)

        if risk_col is not None:
            risk_values = [safe_float(row.get(risk_col)) for row in group]
            risk_values = [val for val in risk_values if val is not None]
            if risk_values:
                record["risk"] = sum(risk_values) / len(risk_values)

        if coverage_col is not None:
            coverage_values = [safe_float(row.get(coverage_col)) for row in group]
            coverage_values = [val for val in coverage_values if val is not None]
            if coverage_values:
                record["coverage"] = sum(coverage_values) / len(coverage_values)

        aggregated.append(record)

    return aggregated, risk_col or ""


def build_dataset_summary(
    aggregated_metrics: list[dict],
    audit_rows: list[dict],
) -> list[dict]:
    display_name_map = {row["canonical_dataset"]: row.get("display_name", row["canonical_dataset"]) for row in audit_rows}
    audit_task_type = {row["canonical_dataset"]: row.get("task_type", "unknown").strip().lower() for row in audit_rows}

    by_dataset: dict[str, dict] = {}
    for record in aggregated_metrics:
        dataset = record["canonical_dataset"]
        entry = by_dataset.setdefault(
            dataset,
            {
                "canonical_dataset": dataset,
                "display_name": display_name_map.get(dataset, dataset),
                "task_type": audit_task_type.get(dataset, record["task_type"] or "unknown"),
                "rules": {},
            },
        )
        entry["rules"][record["rule"]] = record

    dataset_rows = []
    for dataset, entry in by_dataset.items():
        margin_record = entry["rules"].get("calibrated_margin")
        if margin_record and margin_record.get("quality") is not None:
            sort_key = margin_record["quality"]
        else:
            observed = [rule_row.get("quality") for rule_row in entry["rules"].values() if rule_row.get("quality") is not None]
            sort_key = min(observed) if observed else float("inf")
        entry["sort_key"] = sort_key
        dataset_rows.append(entry)

    dataset_rows.sort(key=lambda row: (row["sort_key"], row["display_name"].lower()))
    return dataset_rows


def plot_metric_panel(ax, dataset_rows: list[dict], metric_key: str, x_label: str, title: str) -> None:
    y_positions = list(range(len(dataset_rows)))

    for y_pos, dataset in zip(y_positions, dataset_rows):
        values = []
        for rule_name in RULE_LABELS:
            rule_record = dataset["rules"].get(rule_name)
            if rule_record and rule_record.get(metric_key) is not None:
                values.append(rule_record[metric_key])
        if values:
            ax.hlines(y=y_pos, xmin=min(values), xmax=max(values), color=PALETTE["soft_gray"], lw=1.0, zorder=1)

    for rule_name, label in RULE_LABELS.items():
        xs = []
        ys = []
        for y_pos, dataset in zip(y_positions, dataset_rows):
            rule_record = dataset["rules"].get(rule_name)
            value = rule_record.get(metric_key) if rule_record else None
            if value is None:
                continue
            xs.append(value)
            ys.append(y_pos)
        ax.scatter(
            xs,
            ys,
            s=42,
            color=RULE_COLORS[rule_name],
            edgecolor="white",
            linewidth=0.7,
            zorder=3,
            label=label,
        )

    ax.set_yticks(y_positions, [dataset["display_name"] for dataset in dataset_rows])
    ax.invert_yaxis()
    ax.set_xlabel(x_label)
    ax.set_title(title, pad=10)
    ax.grid(axis="x")
    ax.tick_params(axis="y", length=0)


def plot_quality_by_task(dataset_rows: list[dict], risk_col: str, target_cov: float, output_path: Path) -> None:
    fig, axes = plt.subplots(
        1,
        2,
        figsize=(14.2, 9.6),
        constrained_layout=True,
        sharey=True,
        gridspec_kw={"width_ratios": [1.05, 1.0]},
    )

    plot_metric_panel(
        axes[0],
        dataset_rows,
        metric_key="quality",
        x_label="AURC (lower is better)",
        title="Dataset-Level AURC",
    )

    risk_title = f"Selective Risk at {pretty_coverage_label(risk_col, fallback=f'{target_cov:.0%}')}"
    plot_metric_panel(
        axes[1],
        dataset_rows,
        metric_key="risk",
        x_label="Selective risk (lower is better)",
        title=risk_title,
    )
    axes[1].tick_params(axis="y", labelleft=False)

    legend_handles = [
        Line2D(
            [0],
            [0],
            marker="o",
            linestyle="",
            markerfacecolor=RULE_COLORS[rule_name],
            markeredgecolor="white",
            markersize=7.5,
            label=RULE_LABELS[rule_name],
        )
        for rule_name in RULE_LABELS
    ]
    fig.legend(handles=legend_handles, loc="upper center", ncol=3, bbox_to_anchor=(0.5, 1.02), columnspacing=1.4)

    multiclass_count = sum(1 for row in dataset_rows if row["task_type"] == "multiclass")
    binary_count = sum(1 for row in dataset_rows if row["task_type"] == "binary")
    fig.suptitle(
        f"Selective-classification quality across {len(dataset_rows)} datasets ({binary_count} binary, {multiclass_count} multiclass)",
        y=1.03,
        fontsize=14,
    )

    fig.savefig(output_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_completion_heatmap(ax, benchmark_rows: list[dict], ordered_datasets: list[str], display_map: dict[str, str]) -> None:
    task_columns = [
        ("completed_task02", "Task 02"),
        ("completed_task03", "Task 03"),
        ("completed_task04", "Task 04"),
        ("completed_task05", "Task 05"),
        ("completed_any", "Any"),
    ]
    available_task_columns = [(col, label) for col, label in task_columns if col in benchmark_rows[0]]

    matrix = []
    labels = []
    benchmark_lookup = {row["canonical_dataset"]: row for row in benchmark_rows}
    for dataset in ordered_datasets:
        row = benchmark_lookup.get(dataset)
        if row is None:
            continue
        matrix.append([1 if parse_bool(row.get(col)) else 0 for col, _ in available_task_columns])
        labels.append(display_map.get(dataset, dataset))

    cmap = ListedColormap(["#f7f8fb", PALETTE["blue"]])
    ax.imshow(matrix, cmap=cmap, vmin=0, vmax=1, aspect="equal")
    ax.set_xticks(range(len(available_task_columns)), [label for _, label in available_task_columns])
    ax.set_yticks(range(len(labels)), labels)
    ax.set_title("Benchmark Artifact Completion", pad=8)
    ax.tick_params(axis="x", rotation=0)
    ax.tick_params(axis="y", length=0)

    ax.set_xticks([x - 0.5 for x in range(1, len(available_task_columns))], minor=True)
    ax.set_yticks([y - 0.5 for y in range(1, len(labels))], minor=True)
    ax.grid(which="minor", color="white", linewidth=1.2)
    ax.tick_params(which="minor", bottom=False, left=False)


def plot_reusable_combinations(ax, artifact_inventory: dict, audit_rows: list[dict]) -> None:
    task_type_map = {row["canonical_dataset"]: row.get("task_type", "unknown").strip().lower() for row in audit_rows}
    display_map = {row["canonical_dataset"]: row.get("display_name", row["canonical_dataset"]) for row in audit_rows}

    dataset_counts = []
    for dataset, payload in artifact_inventory.items():
        if dataset == "_summary" or not isinstance(payload, dict):
            continue
        combinations = payload.get("reusable_combinations", [])
        dataset_counts.append(
            {
                "dataset": dataset,
                "display_name": display_map.get(dataset, dataset),
                "count": len(combinations),
                "task_type": task_type_map.get(dataset, "unknown"),
            }
        )

    dataset_counts.sort(key=lambda item: (-item["count"], item["display_name"].lower()))
    names = [item["display_name"] for item in dataset_counts]
    counts = [item["count"] for item in dataset_counts]
    colors = [PALETTE.get(item["task_type"], PALETTE["unknown"]) for item in dataset_counts]
    y_positions = list(range(len(dataset_counts)))

    ax.barh(y_positions, counts, color=colors, edgecolor="none", height=0.72)
    ax.set_yticks(y_positions, names)
    ax.invert_yaxis()
    ax.set_xlabel("Reusable combinations")
    ax.set_title("Reusable Prediction Combinations", pad=8)
    ax.grid(axis="x")
    for y_pos, count in zip(y_positions, counts):
        ax.text(count + 0.18, y_pos, str(count), va="center", ha="left", fontsize=9.5, color=PALETTE["slate"])

    legend_handles = [
        Patch(facecolor=PALETTE["binary"], label="Binary"),
        Patch(facecolor=PALETTE["multiclass"], label="Multiclass"),
        Patch(facecolor=PALETTE["unknown"], label="Unknown"),
    ]
    ax.legend(handles=legend_handles, loc="lower right")


def plot_selection_audit(ax, accounting_summary: dict, task01_results: dict) -> None:
    status_counts = accounting_summary.get("selection_status_counts", {})
    ordered_categories = [
        ("benchmark_subset_15", "Benchmark"),
        ("selected_in_task01_27_only", "Selected only"),
        ("candidate_only", "Candidate only"),
        ("unseen", "Unseen"),
    ]
    labels = [label for key, label in ordered_categories if key in status_counts]
    values = [status_counts[key] for key, _ in ordered_categories if key in status_counts]
    colors = [PALETTE["blue"], PALETTE["green"], PALETTE["orange"], PALETTE["unknown"]][: len(values)]

    bars = ax.bar(labels, values, color=colors, edgecolor="none", width=0.72)
    ax.set_ylabel("Dataset rows")
    ledger_rows = task01_results.get("ledger_row_count")
    error_count = len(task01_results.get("errors_detected", []))
    if ledger_rows is not None:
        ax.set_title(f"Selection Audit ({ledger_rows} ledger rows, {error_count} recorded error)", pad=8)
    else:
        ax.set_title("Selection Audit", pad=8)
    ax.grid(axis="y")

    for bar, value in zip(bars, values):
        ax.text(
            bar.get_x() + bar.get_width() / 2.0,
            bar.get_height() + max(values) * 0.02,
            str(value),
            ha="center",
            va="bottom",
            fontsize=10,
            color=PALETTE["slate"],
        )


def choose_aggregate_metric_key(aggregate_comparisons: dict, preferred_target: float) -> str:
    sample = aggregate_comparisons["overall"]["comparisons"]
    first_baseline = next(iter(sample.values()))
    keys = list(first_baseline.get("mean_deltas", {}).keys())
    preferred = f"delta_risk_at_cov_{preferred_target:.2f}"
    if preferred in keys:
        return preferred
    candidates = []
    for key in keys:
        if not key.startswith("delta_risk_at_cov_"):
            continue
        target = safe_float(key.rsplit("_", 1)[-1])
        if target is not None:
            candidates.append((key, target))
    if not candidates:
        return "delta_aurc"
    return min(candidates, key=lambda item: abs(item[1] - preferred_target))[0]


def plot_comparison_deltas(ax, aggregate_comparisons: dict, metric_key: str) -> None:
    subgroup_order = ["overall", "binary_only", "multiclass_only"]
    subgroup_labels = ["Overall", "Binary", "Multiclass"]
    baselines = ["calibrated_confidence", "split_conformal_singleton"]
    bar_width = 0.34
    centers = list(range(len(subgroup_order)))

    for offset_index, baseline in enumerate(baselines):
        values = []
        for subgroup in subgroup_order:
            value = aggregate_comparisons.get(subgroup, {}).get("comparisons", {}).get(baseline, {}).get("mean_deltas", {}).get(metric_key)
            values.append(0.0 if value is None else value)
        offsets = [center + (offset_index - 0.5) * bar_width for center in centers]
        bars = ax.bar(
            offsets,
            values,
            width=bar_width,
            color=RULE_COLORS[baseline],
            edgecolor="none",
            label=RULE_LABELS[baseline],
        )
        for bar, value in zip(bars, values):
            text_y = value + (0.0006 if value >= 0 else -0.0006)
            va = "bottom" if value >= 0 else "top"
            ax.text(
                bar.get_x() + bar.get_width() / 2.0,
                text_y,
                f"{value:.3f}",
                ha="center",
                va=va,
                fontsize=9.2,
                color=PALETTE["slate"],
            )

    ax.axhline(0.0, color=PALETTE["slate"], linewidth=1.0)
    ax.set_xticks(centers, subgroup_labels)
    metric_label = metric_key.replace("delta_", "").replace("_", " ")
    ax.set_ylabel("Comparator minus margin")
    ax.set_title(f"Mean {metric_label.title()}", pad=8)
    ax.grid(axis="y")
    ax.legend(loc="upper right")


def plot_mechanism_diagnostics(
    dataset_rows: list[dict],
    audit_rows: list[dict],
    artifact_inventory: dict,
    accounting_summary: dict,
    task01_results: dict,
    aggregate_comparisons: dict,
    target_cov: float,
    output_path: Path,
) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(14.2, 10.6), constrained_layout=True)

    benchmark_rows = [row for row in audit_rows if parse_bool(row.get("benchmark_selected_15"))]
    display_map = {row["canonical_dataset"]: row.get("display_name", row["canonical_dataset"]) for row in audit_rows}
    ordered_benchmark = [row["canonical_dataset"] for row in dataset_rows if row["canonical_dataset"] in {item["canonical_dataset"] for item in benchmark_rows}]
    if not ordered_benchmark:
        ordered_benchmark = sorted((row["canonical_dataset"] for row in benchmark_rows), key=lambda name: display_map.get(name, name).lower())

    plot_completion_heatmap(axes[0, 0], benchmark_rows, ordered_benchmark, display_map)
    plot_reusable_combinations(axes[0, 1], artifact_inventory, audit_rows)
    plot_selection_audit(axes[1, 0], accounting_summary, task01_results)

    metric_key = choose_aggregate_metric_key(aggregate_comparisons, target_cov)
    plot_comparison_deltas(axes[1, 1], aggregate_comparisons, metric_key)

    for panel_label, ax in zip(["A", "B", "C", "D"], axes.flat):
        ax.text(
            -0.12,
            1.04,
            panel_label,
            transform=ax.transAxes,
            fontsize=13,
            fontweight="bold",
            color=PALETTE["slate"],
        )

    fig.suptitle("Mechanism Diagnostics for Margin-Based Selective Classification", y=1.02, fontsize=14)
    fig.savefig(output_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    configure_style()

    for artifact_path in ARTIFACTS.values():
        require_path(artifact_path)

    _results_summary = load_json(ARTIFACTS["results_summary"])
    task01_results = load_json(ARTIFACTS["task01_results"])
    artifact_inventory = load_json(ARTIFACTS["artifact_inventory"])
    accounting_summary = load_json(ARTIFACTS["dataset_accounting"])
    task02_results = load_json(ARTIFACTS["task02_results"])
    aggregate_comparisons = load_json(ARTIFACTS["aggregate_comparisons"])
    baseline_method_card = load_json(ARTIFACTS["baseline_method_card"])
    audit_rows = load_csv(ARTIFACTS["benchmark_audit"])
    metrics_rows = load_csv(ARTIFACTS["task02_metrics"])

    require_columns(
        audit_rows,
        ["canonical_dataset", "display_name", "benchmark_selected_15", "completed_any", "task_type"],
        "benchmark_audit.csv",
    )
    require_columns(metrics_rows, ["canonical_dataset", "rule"], "per_dataset_metrics.csv")

    target_cov = choose_target_coverage(baseline_method_card.get("target_coverages", task02_results.get("target_coverages", [])))
    aggregated_metrics, risk_col = aggregate_per_dataset_metrics(metrics_rows, target_cov)
    dataset_rows = build_dataset_summary(aggregated_metrics, audit_rows)

    quality_path = figures_dir / "quality_by_task.png"
    diagnostics_path = figures_dir / "mechanism_diagnostics.png"

    plot_quality_by_task(dataset_rows, risk_col, target_cov, quality_path)
    plot_mechanism_diagnostics(
        dataset_rows=dataset_rows,
        audit_rows=audit_rows,
        artifact_inventory=artifact_inventory,
        accounting_summary=accounting_summary,
        task01_results=task01_results,
        aggregate_comparisons=aggregate_comparisons,
        target_cov=target_cov,
        output_path=diagnostics_path,
    )


if __name__ == "__main__":
    main()