from __future__ import annotations

import json
import math
import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib-umbrellascreen-paper")

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"
figures_dir.mkdir(parents=True, exist_ok=True)

RESULTS_SUMMARY_PATH = project_root / "exp/results_summary.json"
CALIBRATION_METRICS_PATH = project_root / "exp/task_03/calibration_metrics.json"
ABLATION_OUTPUTS_PATH = project_root / "exp/task_03/ablation_outputs.json"
SUMMARY_TABLES_PATH = project_root / "exp/task_04/summary_tables.csv"

QUALITY_OUTPUT_PATH = figures_dir / "quality_by_task.png"
MECHANISM_OUTPUT_PATH = figures_dir / "mechanism_diagnostics.png"
SAVE_DPI = 320

METHOD_ORDER = [
    "temperature_scaling",
    "isotonic_regression",
    "beta_calibration",
    "conditional_score_only",
    "conditional_score_plus_missing_fraction",
    "conditional_score_plus_all_missingness",
]

METHOD_LABELS = {
    "temperature_scaling": "Temp scaling",
    "isotonic_regression": "Isotonic",
    "beta_calibration": "Beta",
    "conditional_score_only": "Cond: score",
    "conditional_score_plus_missing_fraction": "Cond: + miss frac",
    "conditional_score_plus_all_missingness": "Cond: + all miss",
}

METHOD_COLORS = {
    "temperature_scaling": "#4C78A8",
    "isotonic_regression": "#59A14F",
    "beta_calibration": "#F28E2B",
    "conditional_score_only": "#E15759",
    "conditional_score_plus_missing_fraction": "#76B7B2",
    "conditional_score_plus_all_missingness": "#B07AA1",
}

COMPARE_METHODS = [
    "temperature_scaling",
    "isotonic_regression",
    "conditional_score_only",
]

FAMILY_COLORS = {
    "global": "#4C78A8",
    "missingness_conditional": "#59A14F",
}

plt.rcParams.update(
    {
        "font.family": "serif",
        "font.serif": ["DejaVu Serif", "Times New Roman", "Times"],
        "mathtext.fontset": "dejavuserif",
        "axes.titlesize": 13.0,
        "axes.labelsize": 11.2,
        "axes.linewidth": 0.9,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "xtick.labelsize": 9.2,
        "ytick.labelsize": 9.2,
        "legend.fontsize": 8.8,
        "figure.titlesize": 14.0,
        "lines.linewidth": 2.1,
        "lines.markersize": 6.5,
        "grid.color": "#D9D9D9",
        "grid.alpha": 0.55,
        "grid.linewidth": 0.7,
        "savefig.facecolor": "white",
        "figure.facecolor": "white",
    }
)


def add_panel_label(ax: plt.Axes, label: str) -> None:
    ax.text(
        -0.14,
        1.03,
        label,
        transform=ax.transAxes,
        fontsize=13.5,
        fontweight="bold",
        ha="left",
        va="bottom",
    )


def slug_label(slug: str) -> str:
    parts = str(slug).split("-", 1)
    cleaned = parts[1] if len(parts) == 2 and parts[0].isdigit() else str(slug)
    if cleaned == "jungle-chess-2pcs-raw-endgame-complete":
        return "jungle-chess"
    if cleaned == "__overall__":
        return "overall"
    return cleaned.replace("-", " ")


def load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def require_columns(df: pd.DataFrame, required: list[str], name: str) -> None:
    missing = [column for column in required if column not in df.columns]
    if missing:
        raise ValueError(f"{name} is missing required columns: {missing}")


def panel_quality_by_task(summary_tables: pd.DataFrame) -> None:
    require_columns(
        summary_tables,
        [
            "table_name",
            "split_name",
            "dataset_slug",
            "method",
            "nll",
            "ece_15",
            "aurc",
        ],
        "summary_tables.csv",
    )

    subset = summary_tables[
        (summary_tables["table_name"] == "dataset_split_metrics")
        & (summary_tables["split_name"] == "test")
        & (summary_tables["method"].isin(COMPARE_METHODS))
    ].copy()
    if subset.empty:
        raise ValueError("No dataset-level test rows found for quality_by_task.png")

    pivot_nll = subset.pivot_table(index="dataset_slug", columns="method", values="nll", aggfunc="mean")
    order = pivot_nll["conditional_score_only"].sort_values(ascending=False).index.tolist()
    x_positions = np.arange(len(order))

    fig, axes = plt.subplots(1, 3, figsize=(19.0, 7.8), constrained_layout=True)
    metric_specs = [
        ("nll", "Test NLL"),
        ("ece_15", r"Test ECE$_{15}$"),
        ("aurc", "Test AURC"),
    ]

    for idx, (metric, title) in enumerate(metric_specs):
        ax = axes[idx]
        pivot = subset.pivot_table(index="dataset_slug", columns="method", values=metric, aggfunc="mean")
        pivot = pivot.reindex(order)
        for method in COMPARE_METHODS:
            if method not in pivot.columns:
                continue
            ax.plot(
                x_positions,
                pivot[method].to_numpy(dtype=float),
                marker="o",
                linestyle="-",
                color=METHOD_COLORS[method],
                label=METHOD_LABELS[method],
            )
        ax.set_title(title)
        ax.set_xticks(x_positions)
        ax.set_xticklabels([slug_label(name) for name in order], rotation=55, ha="right")
        ax.set_xlabel("Dataset")
        ax.grid(axis="y")
        if idx == 0:
            ax.set_ylabel("Metric value")
            ax.legend(loc="upper right", frameon=False)
        add_panel_label(ax, chr(ord("A") + idx))

    fig.savefig(QUALITY_OUTPUT_PATH, dpi=SAVE_DPI, bbox_inches="tight")
    plt.close(fig)


def panel_mechanism_diagnostics(
    summary_tables: pd.DataFrame,
    calibration_metrics: dict,
    ablation_outputs: dict,
    results_summary: dict,
) -> None:
    overall = summary_tables[
        (summary_tables["table_name"] == "overall_method_metrics")
        & (summary_tables["split_name"] == "test")
        & (summary_tables["dataset_slug"] == "__overall__")
    ].copy()
    if overall.empty:
        raise ValueError("No overall test rows found for mechanism_diagnostics.png")

    family_rows = summary_tables[
        (summary_tables["table_name"] == "family_summary")
        & (summary_tables["split_name"] == "test")
    ].copy()
    if family_rows.empty:
        raise ValueError("No family summary rows found for mechanism_diagnostics.png")

    raw_baseline = calibration_metrics["raw_baseline"]["overall_test_metrics"]
    dataset_count = len(results_summary.get("tasks", {}).get("task_01", {}).get("datasets", []))
    ablation_methods = ablation_outputs.get("ablation_methods", {})
    conditional_variants = [
        method
        for method in (
            "conditional_score_only",
            "conditional_score_plus_missing_fraction",
            "conditional_score_plus_all_missingness",
        )
        if method in set(overall["method"])
    ]

    fig, axes = plt.subplots(2, 2, figsize=(14.2, 10.6), constrained_layout=True)

    ax = axes[0, 0]
    metric_keys = ["nll", "brier", "ece_15"]
    metric_labels = ["NLL / raw", "Brier / raw", r"ECE$_{15}$ / raw"]
    method_positions = np.arange(len(METHOD_ORDER))
    width = 0.22
    for offset, (metric_key, metric_label) in enumerate(zip(metric_keys, metric_labels)):
        values = []
        baseline_value = float(raw_baseline[metric_key])
        for method in METHOD_ORDER:
            record = overall.loc[overall["method"] == method]
            value = float(record.iloc[0][metric_key]) if not record.empty else math.nan
            values.append(value / baseline_value if baseline_value else math.nan)
        ax.bar(
            method_positions + (offset - 1) * width,
            values,
            width=width,
            label=metric_label,
            color=["#4C78A8", "#59A14F", "#F28E2B"][offset],
            alpha=0.92,
        )
    ax.axhline(1.0, color="#7F7F7F", linewidth=1.0, linestyle="--")
    ax.set_xticks(method_positions)
    ax.set_xticklabels([METHOD_LABELS[m] for m in METHOD_ORDER], rotation=28, ha="right")
    ax.set_ylabel("Relative to raw baseline")
    ax.set_title(f"Overall reliability gains across {dataset_count} datasets")
    ax.grid(axis="y")
    ax.legend(frameon=False, loc="upper right")
    add_panel_label(ax, "A")

    ax = axes[0, 1]
    family_map = {
        str(row["method_family"]): row
        for _, row in family_rows.drop_duplicates(subset=["method_family"]).iterrows()
        if str(row["method_family"]) in FAMILY_COLORS
    }
    baseline_family = family_map["global"]
    family_metrics = [
        ("nll_mean", "NLL"),
        ("ece_15_mean", r"ECE$_{15}$"),
        ("aurc_mean", "AURC"),
        ("risk_at_cov_0.90_mean", "Risk@90"),
        ("silent_error_rate_at_0.95_mean", "Silent err@95"),
    ]
    x = np.arange(len(family_metrics))
    for offset, family in enumerate(["global", "missingness_conditional"]):
        row = family_map[family]
        ratios = []
        for key, _ in family_metrics:
            denom = float(baseline_family[key])
            numer = float(row[key])
            ratios.append(numer / denom if denom else math.nan)
        ax.bar(
            x + (offset - 0.5) * 0.34,
            ratios,
            width=0.34,
            label=family.replace("_", " "),
            color=FAMILY_COLORS[family],
        )
    ax.axhline(1.0, color="#7F7F7F", linewidth=1.0, linestyle="--")
    ax.set_xticks(x)
    ax.set_xticklabels([label for _, label in family_metrics], rotation=20, ha="right")
    ax.set_ylabel("Family ratio (global = 1.0)")
    ax.set_title("Family-level means show only marginal shifts")
    ax.grid(axis="y")
    ax.legend(frameon=False, loc="upper right")
    add_panel_label(ax, "B")

    ax = axes[1, 0]
    conditional_rows = summary_tables[
        (summary_tables["table_name"] == "dataset_split_metrics")
        & (summary_tables["split_name"] == "test")
        & (summary_tables["method"].isin(conditional_variants))
    ].copy()
    spread_specs = [("nll", "NLL"), ("ece_15", r"ECE$_{15}$"), ("aurc", "AURC")]
    spread_frame = pd.DataFrame(index=sorted(conditional_rows["dataset_slug"].unique()))
    for metric_key, metric_label in spread_specs:
        spread = conditional_rows.pivot_table(
            index="dataset_slug",
            columns="method",
            values=metric_key,
            aggfunc="mean",
        )
        spread_frame[metric_label] = spread.max(axis=1) - spread.min(axis=1)
    if spread_frame.empty:
        raise ValueError("Conditional spread panel has no data")
    order = spread_frame["NLL"].sort_values(ascending=False).index.tolist()
    spread_frame = spread_frame.reindex(order)
    base_x = np.arange(len(spread_frame))
    for offset, column in enumerate(["NLL", r"ECE$_{15}$", "AURC"]):
        ax.bar(
            base_x + (offset - 1) * 0.24,
            np.maximum(spread_frame[column].to_numpy(dtype=float), 1e-15),
            width=0.24,
            label=column,
            color=["#4C78A8", "#59A14F", "#F28E2B"][offset],
        )
    ax.set_yscale("log")
    ax.set_xticks(base_x)
    ax.set_xticklabels([slug_label(name) for name in order], rotation=55, ha="right")
    ax.set_ylabel("Max spread across conditional variants")
    ax.set_title(
        f"Conditional variants collapse to the same solution ({len(ablation_methods)} ablations logged)"
    )
    ax.grid(axis="y", which="both")
    ax.legend(frameon=False, loc="upper right")
    add_panel_label(ax, "C")

    ax = axes[1, 1]
    for method in METHOD_ORDER:
        record = overall.loc[overall["method"] == method]
        if record.empty:
            continue
        row = record.iloc[0]
        ax.scatter(
            float(row["risk_at_cov_0.90"]),
            float(row["silent_error_rate_at_0.95"]),
            s=90,
            color=METHOD_COLORS[method],
            label=METHOD_LABELS[method],
            edgecolor="white",
            linewidth=0.6,
        )
        ax.annotate(
            METHOD_LABELS[method],
            (float(row["risk_at_cov_0.90"]), float(row["silent_error_rate_at_0.95"])),
            xytext=(6, 4),
            textcoords="offset points",
            fontsize=8.4,
        )
    ax.set_xlabel("Selective risk at 90% coverage")
    ax.set_ylabel("Silent error rate at 95% coverage")
    ax.set_title("Decision quality remains tightly clustered")
    ax.grid(True)
    add_panel_label(ax, "D")

    fig.savefig(MECHANISM_OUTPUT_PATH, dpi=SAVE_DPI, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    for path in [RESULTS_SUMMARY_PATH, CALIBRATION_METRICS_PATH, ABLATION_OUTPUTS_PATH, SUMMARY_TABLES_PATH]:
        if not path.exists():
            raise FileNotFoundError(f"Missing required artifact: {path}")

    results_summary = load_json(RESULTS_SUMMARY_PATH)
    calibration_metrics = load_json(CALIBRATION_METRICS_PATH)
    ablation_outputs = load_json(ABLATION_OUTPUTS_PATH)
    summary_tables = pd.read_csv(SUMMARY_TABLES_PATH)

    panel_quality_by_task(summary_tables)
    panel_mechanism_diagnostics(summary_tables, calibration_metrics, ablation_outputs, results_summary)


if __name__ == "__main__":
    main()
