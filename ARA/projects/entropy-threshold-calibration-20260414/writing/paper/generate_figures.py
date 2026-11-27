from __future__ import annotations

import json
import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib-entropy-threshold-paper")

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"
figures_dir.mkdir(parents=True, exist_ok=True)

RESULTS_SUMMARY_REL = Path("exp/results_summary.json")
ALL_RUNS_REL = Path("exp/rev01_task_01/benchmark_outputs/all_runs.csv")
PAPER_DATASET_SUMMARY_REL = Path("exp/rev01_task_01/benchmark_outputs/paper_dataset_summary.csv")
OVERALL_SUMMARY_REL = Path("exp/rev01_task_01/benchmark_outputs/overall_summary.json")
PAPER_METHOD_EQUIVALENCE_REL = Path("exp/rev01_task_01/benchmark_outputs/paper_method_equivalence.json")
ENTROPY_RECORD_RELS = [
    Path("exp/rev01_task_01/benchmark_outputs/records/adult_entropy.csv"),
    Path("exp/rev01_task_01/benchmark_outputs/records/breast_cancer_entropy.csv"),
    Path("exp/rev01_task_01/benchmark_outputs/records/credit_g_entropy.csv"),
]

QUALITY_OUTPUT_PATH = figures_dir / "quality_by_task.png"
MECHANISM_OUTPUT_PATH = figures_dir / "mechanism_diagnostics.png"
SAVE_DPI = 320

DATASET_COLORS = {
    "adult": "#4C78A8",
    "breast_cancer": "#59A14F",
    "credit_g": "#F28E2B",
}
METHOD_COLORS = {
    "entropy": "#4C78A8",
    "max_probability": "#59A14F",
    "margin": "#F28E2B",
    "split_conformal_max_probability": "#76B7B2",
}
METHOD_LABELS = {
    "entropy": "Entropy",
    "max_probability": "Max probability",
    "margin": "Margin",
    "split_conformal_max_probability": "Split-conformal max prob.",
}

plt.rcParams.update(
    {
        "font.family": "serif",
        "font.serif": ["DejaVu Serif", "Times New Roman", "Times"],
        "mathtext.fontset": "dejavuserif",
        "axes.titlesize": 13.0,
        "axes.labelsize": 11.0,
        "axes.linewidth": 0.9,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "xtick.labelsize": 9.8,
        "ytick.labelsize": 9.8,
        "legend.fontsize": 9.0,
        "figure.titlesize": 14.5,
        "lines.linewidth": 2.0,
        "lines.markersize": 6.2,
        "grid.color": "#D8D8D8",
        "grid.alpha": 0.7,
        "grid.linewidth": 0.7,
        "savefig.facecolor": "white",
        "figure.facecolor": "white",
    }
)


def artifact_path(rel_path: Path) -> Path:
    path = project_root / rel_path
    if not path.exists():
        raise FileNotFoundError(f"Missing required artifact: {path}")
    return path


def load_json(rel_path: Path) -> dict:
    with artifact_path(rel_path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_csv(rel_path: Path) -> pd.DataFrame:
    return pd.read_csv(artifact_path(rel_path), low_memory=False)


def require_columns(df: pd.DataFrame, required: list[str], df_name: str) -> None:
    missing = [column for column in required if column not in df.columns]
    if missing:
        raise ValueError(f"{df_name} is missing required columns: {missing}")


def first_present(df: pd.DataFrame, candidates: list[str], label: str) -> str:
    for candidate in candidates:
        if candidate in df.columns:
            return candidate
    raise ValueError(f"Could not find a column for {label}. Tried: {candidates}")


def coerce_numeric(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    out = df.copy()
    for column in columns:
        if column in out.columns:
            out[column] = pd.to_numeric(out[column], errors="coerce")
    return out


def stable_offsets(n: int, half_width: float = 0.16) -> np.ndarray:
    if n <= 1:
        return np.array([0.0])
    return np.linspace(-half_width, half_width, n)


def add_panel_label(ax: plt.Axes, label: str) -> None:
    ax.text(
        -0.12,
        1.04,
        label,
        transform=ax.transAxes,
        fontsize=13.5,
        fontweight="bold",
        ha="left",
        va="bottom",
    )


def dataset_tick_label(dataset_name: str, n_validation: float | int | None) -> str:
    if n_validation is None or pd.isna(n_validation):
        return dataset_name
    return f"{dataset_name}\n$n_{{val}}={int(n_validation)}$"


def filter_target_coverage(all_runs: pd.DataFrame, target: float = 0.9) -> pd.DataFrame:
    target_series = pd.to_numeric(all_runs.get("target_coverage"), errors="coerce")
    if target_series.notna().any() and np.isclose(target_series, target).any():
        return all_runs.loc[np.isclose(target_series, target)].copy()
    return all_runs.copy()


def build_entropy_records(all_runs: pd.DataFrame) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    for rel_path in ENTROPY_RECORD_RELS:
        record_df = coerce_numeric(
            load_csv(rel_path),
            [
                "split_id",
                "target_coverage",
                "selected_threshold",
                "threshold",
                "realized_coverage",
                "achieved_coverage",
                "accepted_count",
                "selective_risk",
                "n_validation",
            ],
        )
        frames.append(record_df)

    entropy_df = pd.concat(frames, ignore_index=True) if frames else all_runs.copy()
    require_columns(
        entropy_df,
        ["dataset_slug", "dataset_name", "method", "target_coverage"],
        "entropy records",
    )
    threshold_col = first_present(entropy_df, ["selected_threshold", "threshold"], "threshold")
    coverage_col = first_present(
        entropy_df, ["realized_coverage", "achieved_coverage", "mean_cov"], "coverage"
    )
    risk_col = first_present(entropy_df, ["selective_risk", "mean_risk"], "selective risk")
    validation_col = first_present(entropy_df, ["n_validation", "n_rows"], "validation size")

    entropy_df = entropy_df.loc[entropy_df["method"] == "entropy"].copy()
    entropy_df = filter_target_coverage(entropy_df, target=0.9)
    entropy_df["threshold_value"] = pd.to_numeric(entropy_df[threshold_col], errors="coerce")
    entropy_df["coverage_value"] = pd.to_numeric(entropy_df[coverage_col], errors="coerce")
    entropy_df["risk_value"] = pd.to_numeric(entropy_df[risk_col], errors="coerce")
    entropy_df["n_validation_value"] = pd.to_numeric(entropy_df[validation_col], errors="coerce")
    entropy_df["abs_coverage_error"] = (
        entropy_df["coverage_value"] - pd.to_numeric(entropy_df["target_coverage"], errors="coerce")
    ).abs()
    entropy_df["threshold_centered"] = entropy_df["threshold_value"] - entropy_df.groupby(
        "dataset_slug"
    )["threshold_value"].transform("mean")
    if "split_id" in entropy_df.columns:
        entropy_df = entropy_df.sort_values(["dataset_slug", "split_id"]).reset_index(drop=True)
    return entropy_df


def draw_colored_boxplot(
    ax: plt.Axes,
    series_by_group: list[pd.Series],
    positions: list[int],
    colors: list[str],
) -> None:
    box = ax.boxplot(
        [series.dropna().to_numpy() for series in series_by_group],
        positions=positions,
        widths=0.56,
        patch_artist=True,
        showfliers=False,
        medianprops={"color": "#2F2F2F", "linewidth": 1.5},
        whiskerprops={"color": "#666666", "linewidth": 1.0},
        capprops={"color": "#666666", "linewidth": 1.0},
        boxprops={"linewidth": 1.0, "edgecolor": "#666666"},
    )
    for patch, color in zip(box["boxes"], colors, strict=False):
        patch.set_facecolor(color)
        patch.set_alpha(0.30)


def save_figure(fig: plt.Figure, output_path: Path) -> None:
    fig.savefig(output_path, dpi=SAVE_DPI, bbox_inches="tight", pad_inches=0.08)


def annotate_summary_stat(
    ax: plt.Axes,
    x_position: float,
    text: str,
) -> None:
    ax.text(
        x_position,
        0.975,
        text,
        transform=ax.get_xaxis_transform(),
        ha="center",
        va="top",
        fontsize=8.8,
        bbox={"boxstyle": "round,pad=0.20", "facecolor": "white", "edgecolor": "#DDDDDD", "alpha": 0.92},
    )


def plot_quality_by_task(entropy_df: pd.DataFrame, dataset_summary: pd.DataFrame) -> None:
    dataset_order = dataset_summary["dataset_slug"].tolist()
    dataset_name_map = dict(zip(dataset_summary["dataset_slug"], dataset_summary["dataset_name"]))
    validation_map = (
        entropy_df.groupby("dataset_slug")["n_validation_value"].median().to_dict()
        if "n_validation_value" in entropy_df.columns
        else {}
    )
    positions = list(range(len(dataset_order)))
    colors = [DATASET_COLORS.get(slug, "#4C78A8") for slug in dataset_order]

    fig, axes = plt.subplots(
        1,
        3,
        figsize=(18.5, 6.8),
        constrained_layout=True,
        gridspec_kw={"wspace": 0.06},
    )
    fig.suptitle("Calibration quality at target coverage 0.9 across repeated entropy audits")

    panel_specs = [
        (
            "threshold_centered",
            "Threshold variation",
            "Centered entropy threshold",
            "std_threshold",
            lambda row: rf"$\sigma_\tau={row['std_threshold']:.4f}$",
        ),
        (
            "abs_coverage_error",
            "Coverage error",
            r"$|$realized coverage$-0.9|$",
            "mean_abs_cov_error",
            lambda row: rf"$\overline{{|\Delta C|}}={row['mean_abs_cov_error']:.4f}$",
        ),
        (
            "risk_value",
            "Selective risk",
            "Risk on accepted predictions",
            "mean_risk",
            lambda row: rf"$\overline{{R}}={row['mean_risk']:.4f}$",
        ),
    ]

    for ax, (column, title, ylabel, summary_column, formatter), panel_label in zip(
        axes, panel_specs, ["A", "B", "C"], strict=False
    ):
        series_by_group = [
            entropy_df.loc[entropy_df["dataset_slug"] == slug, column] for slug in dataset_order
        ]
        draw_colored_boxplot(ax, series_by_group, positions, colors)

        for pos, slug in enumerate(dataset_order):
            subset = entropy_df.loc[entropy_df["dataset_slug"] == slug].copy()
            offsets = stable_offsets(len(subset), half_width=0.15)
            ax.scatter(
                pos + offsets,
                subset[column].to_numpy(),
                s=28,
                color=DATASET_COLORS.get(slug, "#4C78A8"),
                alpha=0.72,
                linewidths=0.30,
                edgecolors="white",
                zorder=3,
            )
            summary_row = dataset_summary.loc[dataset_summary["dataset_slug"] == slug]
            if not summary_row.empty and summary_column in summary_row.columns:
                annotate_summary_stat(ax, pos, formatter(summary_row.iloc[0]))

        if column == "threshold_centered":
            ax.axhline(0.0, color="#8C8C8C", linewidth=0.9, linestyle="--", zorder=1)

        ax.set_title(title)
        ax.set_ylabel(ylabel)
        ax.set_xticks(positions)
        ax.set_xticklabels(
            [
                dataset_tick_label(dataset_name_map.get(slug, slug), validation_map.get(slug))
                for slug in dataset_order
            ]
        )
        ax.tick_params(axis="x", pad=7)
        ax.margins(x=0.08)
        ax.grid(axis="y")
        add_panel_label(ax, panel_label)

    save_figure(fig, QUALITY_OUTPUT_PATH)
    plt.close(fig)


def summarize_methods(all_runs: pd.DataFrame) -> pd.DataFrame:
    threshold_col = first_present(all_runs, ["selected_threshold", "threshold"], "threshold")
    coverage_col = first_present(
        all_runs, ["realized_coverage", "achieved_coverage"], "coverage"
    )
    risk_col = first_present(all_runs, ["selective_risk"], "selective risk")
    require_columns(all_runs, ["dataset_slug", "dataset_name", "method"], "all_runs")

    group_cols = ["dataset_slug", "dataset_name", "method"]
    aggregations: dict[str, tuple[str, str]] = {
        "mean_threshold": (threshold_col, "mean"),
        "std_threshold": (threshold_col, "std"),
        "mean_coverage": (coverage_col, "mean"),
        "std_coverage": (coverage_col, "std"),
        "mean_risk": (risk_col, "mean"),
        "std_risk": (risk_col, "std"),
    }
    if "accepted_count" in all_runs.columns:
        aggregations["mean_accepted"] = ("accepted_count", "mean")

    return all_runs.groupby(group_cols, as_index=False).agg(**aggregations)


def pair_entropy_and_max_probability(all_runs: pd.DataFrame) -> pd.DataFrame:
    threshold_col = first_present(all_runs, ["selected_threshold", "threshold"], "threshold")
    coverage_col = first_present(
        all_runs, ["realized_coverage", "achieved_coverage"], "coverage"
    )
    join_keys = ["dataset_slug", "split_id"]
    if "dataset_name" in all_runs.columns:
        join_keys.append("dataset_name")

    pair_keys = join_keys + ["method", threshold_col, coverage_col, "selective_risk"]
    if "accepted_count" in all_runs.columns:
        pair_keys.append("accepted_count")

    deduped = all_runs.loc[:, [column for column in pair_keys if column in all_runs.columns]].copy()
    deduped = deduped.drop_duplicates()

    entropy = deduped.loc[deduped["method"] == "entropy"].drop(columns=["method"])
    maxp = deduped.loc[deduped["method"] == "max_probability"].drop(columns=["method"])
    paired = entropy.merge(maxp, on=join_keys, suffixes=("_entropy", "_maxp"))
    paired["coverage_gap"] = paired[f"{coverage_col}_entropy"] - paired[f"{coverage_col}_maxp"]
    paired["risk_gap"] = paired["selective_risk_entropy"] - paired["selective_risk_maxp"]
    if "accepted_count_entropy" in paired.columns and "accepted_count_maxp" in paired.columns:
        paired["accepted_gap"] = paired["accepted_count_entropy"] - paired["accepted_count_maxp"]
    return paired


def plot_grouped_bars(
    ax: plt.Axes,
    summary: pd.DataFrame,
    dataset_order: list[str],
    methods: list[str],
    value_col: str,
    ylabel: str,
    title: str,
) -> None:
    x = np.arange(len(dataset_order))
    offsets = np.linspace(-0.27, 0.27, len(methods))
    width = 0.16
    for offset, method in zip(offsets, methods, strict=False):
        method_summary = (
            summary.loc[summary["method"] == method]
            .set_index("dataset_slug")
            .reindex(dataset_order)
        )
        ax.bar(
            x + offset,
            method_summary[value_col].to_numpy(),
            width=width,
            color=METHOD_COLORS.get(method, "#4C78A8"),
            edgecolor="white",
            linewidth=0.7,
            label=METHOD_LABELS.get(method, method.replace("_", " ").title()),
        )

    label_frame = summary.drop_duplicates(subset=["dataset_slug"]).set_index("dataset_slug")
    ax.set_xticks(x)
    ax.set_xticklabels([label_frame.loc[slug, "dataset_name"] for slug in dataset_order])
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.tick_params(axis="x", rotation=0, pad=6)
    ax.grid(axis="y")


def plot_method_errorbars(
    ax: plt.Axes,
    summary: pd.DataFrame,
    dataset_order: list[str],
    methods: list[str],
    mean_col: str,
    std_col: str,
    ylabel: str,
    title: str,
) -> None:
    x = np.arange(len(dataset_order))
    label_frame = summary.drop_duplicates(subset=["dataset_slug"]).set_index("dataset_slug")
    for method in methods:
        method_summary = (
            summary.loc[summary["method"] == method]
            .set_index("dataset_slug")
            .reindex(dataset_order)
        )
        ax.errorbar(
            x,
            method_summary[mean_col].to_numpy(),
            yerr=method_summary[std_col].fillna(0.0).to_numpy(),
            color=METHOD_COLORS.get(method, "#4C78A8"),
            marker="o",
            capsize=3.0,
            linewidth=1.8,
            label=METHOD_LABELS.get(method, method.replace("_", " ").title()),
        )

    ax.set_xticks(x)
    ax.set_xticklabels([label_frame.loc[slug, "dataset_name"] for slug in dataset_order])
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.tick_params(axis="x", rotation=0, pad=6)
    ax.grid(axis="y")


def plot_pair_heatmap(ax: plt.Axes, paired: pd.DataFrame, dataset_order: list[str]) -> None:
    metric_columns: list[tuple[str, str]] = []
    if "coverage_gap" in paired.columns:
        metric_columns.append(("coverage_gap", "Coverage"))
    if "risk_gap" in paired.columns:
        metric_columns.append(("risk_gap", "Risk"))
    if "accepted_gap" in paired.columns:
        metric_columns.append(("accepted_gap", "Accepted"))

    if not metric_columns:
        ax.set_axis_off()
        return

    rows = []
    labels = []
    for slug in dataset_order:
        subset = paired.loc[paired["dataset_slug"] == slug]
        labels.append(
            subset["dataset_name"].iloc[0]
            if not subset.empty and "dataset_name" in subset.columns
            else slug
        )
        rows.append(
            [subset[column].abs().max() if not subset.empty else np.nan for column, _ in metric_columns]
        )

    matrix = np.asarray(rows, dtype=float)
    vmax = np.nanmax(matrix) if np.isfinite(matrix).any() else 1.0
    image = ax.imshow(
        matrix,
        cmap="Blues",
        vmin=0.0,
        vmax=max(vmax, 1e-12),
        aspect="auto",
        interpolation="nearest",
    )
    ax.set_xticks(np.arange(len(metric_columns)))
    ax.set_xticklabels([label for _, label in metric_columns])
    ax.set_yticks(np.arange(len(labels)))
    ax.set_yticklabels(labels)
    ax.set_title("D. Max absolute entropy vs. max-probability gap")
    ax.set_box_aspect(max(0.82, len(labels) / max(len(metric_columns) * 1.7, 1.0)))

    for i in range(matrix.shape[0]):
        for j in range(matrix.shape[1]):
            value = matrix[i, j]
            if np.isfinite(value):
                ax.text(
                    j,
                    i,
                    f"{value:.3g}",
                    ha="center",
                    va="center",
                    fontsize=8.7,
                    color="#1F1F1F",
                )

    cbar = plt.colorbar(image, ax=ax, fraction=0.050, pad=0.03)
    cbar.ax.set_ylabel("Absolute gap", rotation=90, va="center")


def plot_threshold_pair_scatter(
    ax: plt.Axes,
    paired: pd.DataFrame,
    dataset_order: list[str],
    equivalence_summary: dict,
) -> None:
    entropy_col = first_present(
        paired,
        ["selected_threshold_entropy", "threshold_entropy"],
        "entropy threshold",
    )
    maxp_col = first_present(
        paired,
        ["selected_threshold_maxp", "threshold_maxp"],
        "max-probability threshold",
    )

    finite_x = pd.to_numeric(paired[entropy_col], errors="coerce")
    finite_y = pd.to_numeric(paired[maxp_col], errors="coerce")
    valid = finite_x.notna() & finite_y.notna()
    finite_x = finite_x.loc[valid]
    finite_y = finite_y.loc[valid]

    if not finite_x.empty:
        x_pad = 0.05 * max(finite_x.max() - finite_x.min(), 1e-6)
        y_pad = 0.05 * max(finite_y.max() - finite_y.min(), 1e-6)
        ax.set_xlim(finite_x.min() - x_pad, finite_x.max() + x_pad)
        ax.set_ylim(finite_y.min() - y_pad, finite_y.max() + y_pad)

    for slug in dataset_order:
        subset = paired.loc[paired["dataset_slug"] == slug].copy()
        if subset.empty:
            continue
        dataset_name = subset["dataset_name"].iloc[0] if "dataset_name" in subset.columns else slug
        corr = subset[[entropy_col, maxp_col]].corr().iloc[0, 1]
        corr_text = "nan" if pd.isna(corr) else f"{corr:.3f}"
        ax.scatter(
            subset[entropy_col],
            subset[maxp_col],
            color=DATASET_COLORS.get(slug, "#4C78A8"),
            s=34,
            alpha=0.8,
            edgecolors="white",
            linewidths=0.35,
            label=f"{dataset_name} ($r={corr_text}$)",
        )

        x_values = pd.to_numeric(subset[entropy_col], errors="coerce").to_numpy()
        y_values = pd.to_numeric(subset[maxp_col], errors="coerce").to_numpy()
        finite_mask = np.isfinite(x_values) & np.isfinite(y_values)
        x_values = x_values[finite_mask]
        y_values = y_values[finite_mask]
        if np.unique(x_values).size > 1:
            coeffs = np.polyfit(x_values, y_values, deg=1)
            x_line = np.linspace(x_values.min(), x_values.max(), 100)
            ax.plot(
                x_line,
                coeffs[0] * x_line + coeffs[1],
                color=DATASET_COLORS.get(slug, "#4C78A8"),
                linewidth=1.3,
                alpha=0.9,
            )

    max_cov_spread = max(
        value.get("max_coverage_spread", 0.0) for value in equivalence_summary.values()
    )
    max_risk_spread = max(
        value.get("max_selective_risk_spread", 0.0) for value in equivalence_summary.values()
    )
    ax.text(
        0.03,
        0.97,
        f"Audit max spread\ncoverage={max_cov_spread:.3f}\nrisk={max_risk_spread:.3f}",
        transform=ax.transAxes,
        ha="left",
        va="top",
        fontsize=8.4,
        bbox={"boxstyle": "round,pad=0.25", "facecolor": "white", "edgecolor": "#CCCCCC"},
    )
    ax.set_xlabel("Entropy threshold")
    ax.set_ylabel("Max-probability threshold")
    ax.set_title("C. Threshold scales differ but ranks co-move")
    ax.grid(True)
    ax.legend(loc="lower right", frameon=False, handletextpad=0.4)


def plot_mechanism_diagnostics(
    all_runs: pd.DataFrame,
    overall_summary: dict,
    equivalence_summary: dict,
) -> None:
    summary = summarize_methods(all_runs)
    paired = pair_entropy_and_max_probability(all_runs)

    dataset_order = overall_summary.get("datasets") or summary["dataset_slug"].drop_duplicates().tolist()
    methods = [
        method
        for method in [
            "entropy",
            "max_probability",
            "margin",
            "split_conformal_max_probability",
        ]
        if method in summary["method"].unique()
    ]

    fig, axes = plt.subplots(
        2,
        2,
        figsize=(15.4, 11.2),
        constrained_layout=True,
        gridspec_kw={"wspace": 0.12, "hspace": 0.14},
    )
    fig.suptitle("Mechanism diagnostics for repeated binary calibration audits")

    ax_a, ax_b, ax_c, ax_d = axes.ravel()

    plot_grouped_bars(
        ax_a,
        summary,
        dataset_order,
        methods,
        "std_threshold",
        "Threshold standard deviation",
        "A. Threshold dispersion by dataset and score",
    )
    ax_a.legend(loc="upper left", frameon=False, ncols=2, columnspacing=0.8)

    plot_method_errorbars(
        ax_b,
        summary,
        dataset_order,
        methods,
        "mean_coverage",
        "std_coverage",
        "Realized coverage",
        "B. Coverage remains unchanged across score definitions",
    )
    ax_b.axhline(0.9, color="#666666", linewidth=1.0, linestyle="--")
    ax_b.set_ylim(bottom=max(0.0, summary["mean_coverage"].min() - 0.05), top=0.98)

    plot_threshold_pair_scatter(ax_c, paired, dataset_order, equivalence_summary)
    plot_pair_heatmap(ax_d, paired, dataset_order)

    for label, ax in zip(["A", "B", "C", "D"], axes.ravel(), strict=False):
        add_panel_label(ax, label)

    save_figure(fig, MECHANISM_OUTPUT_PATH)
    plt.close(fig)


def main() -> None:
    results_summary = load_json(RESULTS_SUMMARY_REL)
    all_runs = load_csv(ALL_RUNS_REL)
    dataset_summary = load_csv(PAPER_DATASET_SUMMARY_REL)
    overall_summary = load_json(OVERALL_SUMMARY_REL)
    equivalence_summary = load_json(PAPER_METHOD_EQUIVALENCE_REL)

    if "rev01_task_01" not in results_summary.get("tasks", {}):
        raise ValueError("exp/results_summary.json does not contain rev01_task_01.")

    require_columns(
        all_runs,
        ["dataset_slug", "dataset_name", "method", "target_coverage"],
        "all_runs",
    )
    require_columns(
        dataset_summary,
        ["dataset_slug", "dataset_name", "mean_abs_cov_error", "mean_risk", "std_threshold"],
        "paper_dataset_summary",
    )

    all_runs = coerce_numeric(
        all_runs,
        [
            "split_id",
            "target_coverage",
            "selected_threshold",
            "threshold",
            "realized_coverage",
            "achieved_coverage",
            "accepted_count",
            "selective_risk",
            "n_validation",
        ],
    )
    dataset_summary = coerce_numeric(
        dataset_summary,
        [
            "repeats",
            "n_rows",
            "mean_cov",
            "std_cov",
            "mean_abs_cov_error",
            "mean_risk",
            "std_risk",
            "std_threshold",
            "max_cov_spread",
            "max_risk_spread",
        ],
    )

    all_runs = filter_target_coverage(all_runs, target=0.9)
    entropy_df = build_entropy_records(all_runs)
    if entropy_df.empty:
        raise ValueError("No entropy records were available for figure generation.")

    plot_quality_by_task(entropy_df, dataset_summary)
    plot_mechanism_diagnostics(all_runs, overall_summary, equivalence_summary)


if __name__ == "__main__":
    main()