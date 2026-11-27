from __future__ import annotations

import json
from pathlib import Path

import matplotlib as mpl

mpl.use("Agg", force=True)

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator, PercentFormatter

project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"

RESULTS_SUMMARY_REL = Path("exp/results_summary.json")
METRIC_SUMMARY_REL = Path("exp/revrun_20260507_052900_r01_task_01/metric_summary.csv")
CANONICAL_EXCLUDED_REL = Path("exp/revrun_20260507_052900_r01_task_01/canonical_excluded_metrics.csv")
PREDICTION_TABLE_REL = Path("exp/revrun_20260507_052900_r01_task_01/prediction_table.csv")
RESULTS_JSON_REL = Path("exp/revrun_20260507_052900_r01_task_01/results.json")

QUALITY_FIGSIZE = (18.8, 7.8)
DIAGNOSTIC_FIGSIZE = (14.8, 10.8)
SAVE_DPI = 300

BLUE = "#2b6cb0"
BLUE_LIGHT = "#9ecae1"
GREEN = "#2f855a"
GREEN_LIGHT = "#9fd3b5"
ORANGE = "#dd6b20"
ORANGE_LIGHT = "#f3c18a"
SLATE = "#4a5568"
GRAY = "#718096"
GRID = "#d9dde3"

MODEL_LABELS = {
    "original_boundary_logistic": "Boundary logistic",
    "margin_only_logistic": "Margin-only logistic",
    "family_plus_margin_logistic": "Family + margin logistic",
    "family_template_rate": "Family-template rate",
}

FAMILY_LABELS = {
    "canonical": "Canonical",
    "criterion_reordering": "Criterion reorder.",
    "weight_adjustment": "Weight adjustment",
    "wording_paraphrase": "Wording paraphrase",
}

MODEL_COLORS = {
    "original_boundary_logistic": GREEN,
    "margin_only_logistic": BLUE,
    "family_plus_margin_logistic": ORANGE,
    "family_template_rate": BLUE_LIGHT,
}


def configure_style() -> None:
    mpl.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["STIX Two Text", "Times New Roman", "DejaVu Serif", "STIXGeneral"],
            "mathtext.fontset": "stix",
            "font.size": 11,
            "axes.titlesize": 12,
            "axes.labelsize": 10.5,
            "axes.linewidth": 0.9,
            "axes.edgecolor": "#2d3748",
            "xtick.labelsize": 9.5,
            "ytick.labelsize": 9.5,
            "xtick.major.width": 0.8,
            "ytick.major.width": 0.8,
            "lines.linewidth": 2.0,
            "grid.linewidth": 0.7,
            "grid.alpha": 0.35,
            "grid.color": GRID,
            "legend.frameon": False,
            "legend.fontsize": 9,
            "savefig.facecolor": "white",
            "figure.facecolor": "white",
            "figure.constrained_layout.use": True,
        }
    )


def load_json(relative_path: Path) -> dict:
    path = project_root / relative_path
    if not path.exists():
        raise FileNotFoundError(f"Missing required artifact: {path}")
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_csv(relative_path: Path) -> pd.DataFrame:
    path = project_root / relative_path
    if not path.exists():
        raise FileNotFoundError(f"Missing required artifact: {path}")
    return pd.read_csv(path)


def first_present(columns: list[str], candidates: list[str]) -> str | None:
    lowered = {col.lower(): col for col in columns}
    for candidate in candidates:
        if candidate in columns:
            return candidate
        hit = lowered.get(candidate.lower())
        if hit is not None:
            return hit
    return None


def require_column(columns: list[str], candidates: list[str], artifact_name: str) -> str:
    column = first_present(columns, candidates)
    if column is None:
        raise ValueError(f"{artifact_name} is missing one of the required columns: {candidates}")
    return column


def to_numeric(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    out = df.copy()
    for column in columns:
        if column in out.columns:
            out[column] = pd.to_numeric(out[column], errors="coerce")
    return out


def format_model_name(name: str) -> str:
    return MODEL_LABELS.get(name, name.replace("_", " ").title())


def format_family_name(name: str) -> str:
    return FAMILY_LABELS.get(name, name.replace("_", " ").title())


def save_figure(fig: plt.Figure, output_name: str) -> None:
    figures_dir.mkdir(parents=True, exist_ok=True)
    fig.savefig(figures_dir / output_name, dpi=SAVE_DPI)
    plt.close(fig)


def get_task(results_summary: dict, task_id: str) -> dict:
    return results_summary.get("tasks", {}).get(task_id, {}) or {}


def canonical_condition_summary(results_summary: dict, fallback_df: pd.DataFrame) -> pd.DataFrame:
    rerun_task = get_task(results_summary, "revrun_20260507_052900_r01_task_02")
    rows = rerun_task.get("summary_table", [])
    if isinstance(rows, list) and rows:
        df = pd.DataFrame(rows)
        if "condition" in df.columns:
            df = df[df["condition"].astype(str) == "canonical_excluded"].copy()
        if not df.empty:
            numeric_cols = [col for col in df.columns if col not in {"model", "condition"}]
            return to_numeric(df, numeric_cols)

    df = fallback_df.copy()
    if "condition" in df.columns:
        df = df[df["condition"].astype(str) == "canonical_excluded"].copy()
    numeric_cols = [col for col in df.columns if col not in {"model", "condition"}]
    df = to_numeric(df, numeric_cols)
    for metric in ["auroc", "auprc", "brier", "ece", "accuracy_at_0p5"]:
        for suffix in ["_ci_low", "_ci_high"]:
            col = f"{metric}{suffix}"
            if col not in df.columns:
                df[col] = np.nan
    return df


def calibration_comparison(results_summary: dict, eval_df: pd.DataFrame) -> pd.DataFrame:
    rerun_task = get_task(results_summary, "revrun_20260507_052900_r01_task_02")
    details = rerun_task.get("calibration", {}).get("details", {})
    rows: list[dict] = []

    if isinstance(details, dict) and details:
        for model, info in details.items():
            pre = info.get("pre_metrics", {}) or {}
            post = info.get("best_metrics", {}) or {}
            rows.append(
                {
                    "model": model,
                    "method": info.get("best_method", "none"),
                    "pre_brier": pre.get("brier"),
                    "post_brier": post.get("brier", pre.get("brier")),
                    "pre_ece": pre.get("ece"),
                    "post_ece": post.get("ece", pre.get("ece")),
                    "pre_auroc": pre.get("auroc"),
                    "post_auroc": post.get("auroc", pre.get("auroc")),
                    "pre_auprc": pre.get("auprc"),
                    "post_auprc": post.get("auprc", pre.get("auprc")),
                }
            )
        df = pd.DataFrame(rows)
        numeric_cols = [col for col in df.columns if col not in {"model", "method"}]
        return to_numeric(df, numeric_cols)

    rows = []
    for _, row in eval_df.iterrows():
        rows.append(
            {
                "model": row.get("model"),
                "method": "none",
                "pre_brier": row.get("brier"),
                "post_brier": row.get("brier"),
                "pre_ece": row.get("ece"),
                "post_ece": row.get("ece"),
                "pre_auroc": row.get("auroc"),
                "post_auroc": row.get("auroc"),
                "pre_auprc": row.get("auprc"),
                "post_auprc": row.get("auprc"),
            }
        )
    return pd.DataFrame(rows)


def order_models(eval_df: pd.DataFrame, boundary_model: str) -> list[str]:
    preferred = [
        boundary_model,
        "family_plus_margin_logistic",
        "margin_only_logistic",
        "family_template_rate",
    ]
    available = set(eval_df["model"].dropna().astype(str))
    ordered = [name for name in preferred if name in available]
    remaining = sorted(available - set(ordered))
    return ordered + remaining


def boundary_predictions(prediction_df: pd.DataFrame, boundary_model: str) -> pd.DataFrame:
    model_col = require_column(prediction_df.columns.tolist(), ["model"], "prediction_table.csv")
    subset = prediction_df[prediction_df[model_col].astype(str) == boundary_model].copy()
    if subset.empty:
        raise ValueError(f"No prediction rows found for boundary model '{boundary_model}'.")
    return subset


def get_probability_column(df: pd.DataFrame) -> str:
    return require_column(df.columns.tolist(), ["predicted_probability"], "prediction_table.csv")


def get_flip_column(df: pd.DataFrame) -> str:
    return require_column(df.columns.tolist(), ["true_flip_label", "flip"], "prediction_table.csv")


def get_margin_column(df: pd.DataFrame) -> str:
    return require_column(df.columns.tolist(), ["abs_margin", "signed_margin"], "prediction_table.csv")


def noncanonical_rows(df: pd.DataFrame) -> pd.DataFrame:
    canonical_col = first_present(df.columns.tolist(), ["canonical_replay"])
    if canonical_col is None:
        return df.copy()
    canonical = pd.to_numeric(df[canonical_col], errors="coerce").fillna(0).astype(int)
    return df[canonical == 0].copy()


def margin_profile(df: pd.DataFrame) -> pd.DataFrame:
    prob_col = get_probability_column(df)
    flip_col = get_flip_column(df)
    margin_col = get_margin_column(df)

    profile = df.copy()
    if margin_col.lower() == "signed_margin":
        profile["margin_abs"] = pd.to_numeric(profile[margin_col], errors="coerce").abs()
    else:
        profile["margin_abs"] = pd.to_numeric(profile[margin_col], errors="coerce")
    profile["flip_num"] = pd.to_numeric(profile[flip_col], errors="coerce")
    profile["prob_num"] = pd.to_numeric(profile[prob_col], errors="coerce")
    profile = profile.dropna(subset=["margin_abs", "flip_num", "prob_num"])
    profile["margin_abs"] = profile["margin_abs"].round(6)

    grouped = (
        profile.groupby("margin_abs", as_index=False)
        .agg(
            n=("flip_num", "size"),
            observed_flip_rate=("flip_num", "mean"),
            predicted_probability=("prob_num", "mean"),
        )
        .sort_values("margin_abs")
        .reset_index(drop=True)
    )
    return grouped


def family_breakdown(df: pd.DataFrame) -> pd.DataFrame:
    family_col = require_column(df.columns.tolist(), ["perturbation_family"], "prediction_table.csv")
    prob_col = get_probability_column(df)
    flip_col = get_flip_column(df)
    mag_col = first_present(df.columns.tolist(), ["perturbation_magnitude"])

    work = df.copy()
    work["flip_num"] = pd.to_numeric(work[flip_col], errors="coerce")
    work["prob_num"] = pd.to_numeric(work[prob_col], errors="coerce")
    if mag_col is not None:
        work["mag_num"] = pd.to_numeric(work[mag_col], errors="coerce")

    grouped = (
        work.groupby(family_col, as_index=False)
        .agg(
            n=("flip_num", "size"),
            observed_flip_rate=("flip_num", "mean"),
            predicted_probability=("prob_num", "mean"),
            perturbation_magnitude_mean=("mag_num", "mean") if "mag_num" in work.columns else ("prob_num", "size"),
        )
        .rename(columns={family_col: "perturbation_family"})
    )

    preferred = ["canonical", "criterion_reordering", "wording_paraphrase", "weight_adjustment"]
    order_index = {name: idx for idx, name in enumerate(preferred)}
    grouped = grouped.sort_values(
        by=["perturbation_family"],
        key=lambda s: s.astype(str).map(lambda x: order_index.get(x, 999)),
    ).reset_index(drop=True)
    return grouped


def heatmap_table(df: pd.DataFrame) -> pd.DataFrame:
    family_col = require_column(df.columns.tolist(), ["perturbation_family"], "prediction_table.csv")
    flip_col = get_flip_column(df)
    margin_col = get_margin_column(df)

    work = noncanonical_rows(df)
    if work.empty:
        work = df.copy()

    if margin_col.lower() == "signed_margin":
        work["margin_abs"] = pd.to_numeric(work[margin_col], errors="coerce").abs()
    else:
        work["margin_abs"] = pd.to_numeric(work[margin_col], errors="coerce")
    work["flip_num"] = pd.to_numeric(work[flip_col], errors="coerce")
    work = work.dropna(subset=["margin_abs", "flip_num"])

    unique_margins = work["margin_abs"].nunique()
    q = min(4, max(2, unique_margins))
    try:
        work["margin_bin"] = pd.qcut(work["margin_abs"], q=q, duplicates="drop")
    except ValueError:
        edges = np.unique(np.quantile(work["margin_abs"], np.linspace(0.0, 1.0, q + 1)))
        if len(edges) < 2:
            edges = np.array([work["margin_abs"].min(), work["margin_abs"].max() + 1e-9])
        work["margin_bin"] = pd.cut(work["margin_abs"], bins=edges, include_lowest=True, duplicates="drop")

    table = pd.pivot_table(
        work,
        index=family_col,
        columns="margin_bin",
        values="flip_num",
        aggfunc="mean",
    )

    preferred = ["criterion_reordering", "wording_paraphrase", "weight_adjustment", "canonical"]
    present_rows = [row for row in preferred if row in table.index]
    other_rows = [row for row in table.index if row not in present_rows]
    table = table.reindex(present_rows + other_rows)

    pretty_cols: list[str] = []
    for col in table.columns:
        if isinstance(col, pd.Interval):
            pretty_cols.append(f"{100 * col.left:.2f}-{100 * col.right:.2f}")
        else:
            pretty_cols.append(str(col))
    table.columns = pretty_cols
    table.index = [format_family_name(name) for name in table.index]
    return table


def threshold_sensitivity(results_summary: dict) -> tuple[pd.DataFrame, dict]:
    task06 = get_task(results_summary, "task_06")
    threshold_info = task06.get("threshold_sensitivity", {})
    rows = threshold_info.get("grid_rows", [])
    base_point = threshold_info.get("base_point", {}) or {}

    if isinstance(rows, list) and rows:
        df = pd.DataFrame(rows)
        numeric_cols = [col for col in df.columns if col not in set()]
        df = to_numeric(df, numeric_cols)
        if "total_flips" in df.columns and (df["total_flips"] > 0).any():
            df = df[df["total_flips"] > 0].copy()
        if "threshold" in df.columns:
            df = df.sort_values("threshold").reset_index(drop=True)
        return df, base_point

    far_near = task06.get("far_from_threshold_sanity_check", {}) or {}
    fallback = pd.DataFrame(
        [
            {
                "zone": "Near threshold",
                "rows": far_near.get("near_rows"),
                "flip_rate": far_near.get("near_flip_rate"),
            },
            {
                "zone": "Far from threshold",
                "rows": far_near.get("far_rows"),
                "flip_rate": far_near.get("far_flip_rate"),
            },
        ]
    )
    fallback = to_numeric(fallback, ["rows", "flip_rate"])
    return fallback, base_point


def metric_error_arrays(df: pd.DataFrame, metric: str) -> tuple[np.ndarray | None, np.ndarray | None]:
    low_col = f"{metric}_ci_low"
    high_col = f"{metric}_ci_high"
    if low_col not in df.columns or high_col not in df.columns:
        return None, None

    value = pd.to_numeric(df[metric], errors="coerce").to_numpy(dtype=float)
    low = pd.to_numeric(df[low_col], errors="coerce").to_numpy(dtype=float)
    high = pd.to_numeric(df[high_col], errors="coerce").to_numpy(dtype=float)

    if np.isnan(low).all() or np.isnan(high).all():
        return None, None

    lower = np.where(np.isfinite(low), np.maximum(value - low, 0.0), 0.0)
    upper = np.where(np.isfinite(high), np.maximum(high - value, 0.0), 0.0)
    return lower, upper


def draw_discrimination_axis(ax: plt.Axes, df: pd.DataFrame, metric: str, title: str, color: str, show_ylabels: bool) -> None:
    y = np.arange(len(df))
    values = pd.to_numeric(df[metric], errors="coerce").to_numpy(dtype=float)
    lower, upper = metric_error_arrays(df, metric)

    if lower is not None and upper is not None:
        ax.errorbar(
            values,
            y,
            xerr=np.vstack([lower, upper]),
            fmt="o",
            color=color,
            mec=color,
            mfc="white",
            mew=1.4,
            ms=6.5,
            capsize=3.0,
            lw=1.6,
            zorder=3,
        )
    else:
        ax.scatter(values, y, color=color, s=46, zorder=3)

    ax.set_title(title)
    ax.set_xlabel(metric.upper())
    ax.set_yticks(y)
    if show_ylabels:
        ax.set_yticklabels([format_model_name(name) for name in df["model"]])
    else:
        ax.set_yticklabels([])
    ax.grid(axis="x")
    ax.set_axisbelow(True)
    ax.margins(y=0.18)

    finite = values[np.isfinite(values)]
    if finite.size:
        span = finite.max() - finite.min()
        pad = max(0.02, span * 0.25)
        left = max(0.0, finite.min() - pad)
        right = min(1.0, finite.max() + pad)
        ax.set_xlim(left, right)


def draw_dumbbell_axis(ax: plt.Axes, df: pd.DataFrame, pre_col: str, post_col: str, title: str, show_ylabels: bool) -> None:
    y = np.arange(len(df))
    for idx, row in df.reset_index(drop=True).iterrows():
        model = str(row["model"])
        color = MODEL_COLORS.get(model, SLATE)
        pre = row.get(pre_col)
        post = row.get(post_col)
        if pd.notna(pre) and pd.notna(post):
            ax.hlines(idx, pre, post, color=color, lw=2.2, alpha=0.9, zorder=2)
            ax.scatter(pre, idx, s=46, facecolor="white", edgecolor=GRAY, linewidth=1.2, zorder=3)
            ax.scatter(post, idx, s=48, facecolor=color, edgecolor=color, linewidth=0.8, zorder=4)

    ax.set_title(title)
    ax.set_xlabel(title.split(" ", 1)[0])
    ax.set_yticks(y)
    if show_ylabels:
        ax.set_yticklabels([format_model_name(name) for name in df["model"]])
    else:
        ax.set_yticklabels([])
    ax.grid(axis="x")
    ax.set_axisbelow(True)
    ax.margins(y=0.18)

    values = pd.concat(
        [
            pd.to_numeric(df[pre_col], errors="coerce"),
            pd.to_numeric(df[post_col], errors="coerce"),
        ]
    ).dropna()
    if not values.empty:
        span = float(values.max() - values.min())
        pad = max(0.003, span * 0.18)
        left = max(0.0, float(values.min()) - pad)
        right = min(1.0, float(values.max()) + pad)
        ax.set_xlim(left, right)


def draw_quality_figure(eval_df: pd.DataFrame, calib_df: pd.DataFrame, boundary_model: str, bootstrap_reps: int) -> None:
    ordered_models = order_models(eval_df, boundary_model)
    eval_plot = eval_df.set_index("model").loc[ordered_models].reset_index()
    calib_plot = calib_df.set_index("model").loc[[m for m in ordered_models if m in set(calib_df["model"])]].reset_index()

    fig = plt.figure(figsize=QUALITY_FIGSIZE, constrained_layout=True)
    fig.set_constrained_layout_pads(w_pad=0.08, h_pad=0.08, wspace=0.08, hspace=0.05)
    gs = fig.add_gridspec(1, 3, width_ratios=[1.08, 1.08, 1.22])

    ax_auroc = fig.add_subplot(gs[0, 0])
    ax_auprc = fig.add_subplot(gs[0, 1], sharey=ax_auroc)
    right_gs = gs[0, 2].subgridspec(2, 1, hspace=0.18)
    ax_brier = fig.add_subplot(right_gs[0, 0], sharey=ax_auroc)
    ax_ece = fig.add_subplot(right_gs[1, 0], sharey=ax_auroc)

    draw_discrimination_axis(
        ax=ax_auroc,
        df=eval_plot,
        metric="auroc",
        title=f"AUROC on canonical-excluded perturbations ({bootstrap_reps} bootstraps)",
        color=BLUE,
        show_ylabels=True,
    )
    draw_discrimination_axis(
        ax=ax_auprc,
        df=eval_plot,
        metric="auprc",
        title="AUPRC on canonical-excluded perturbations",
        color=ORANGE,
        show_ylabels=False,
    )

    positive_rate = pd.to_numeric(eval_plot.get("positive_rate"), errors="coerce").dropna()
    if not positive_rate.empty:
        baseline = float(positive_rate.iloc[0])
        ax_auprc.axvline(baseline, color=GRAY, lw=1.1, ls="--", alpha=0.9)
        ax_auprc.text(
            baseline,
            len(eval_plot) - 0.1,
            "base rate",
            color=GRAY,
            fontsize=8.5,
            ha="left",
            va="bottom",
        )

    draw_dumbbell_axis(ax_brier, calib_plot, "pre_brier", "post_brier", "Brier (lower is better)", False)
    draw_dumbbell_axis(ax_ece, calib_plot, "pre_ece", "post_ece", "ECE (lower is better)", False)

    boundary_row = calib_plot[calib_plot["model"].astype(str) == boundary_model]
    if not boundary_row.empty and pd.notna(boundary_row["post_brier"].iloc[0]) and pd.notna(boundary_row["post_ece"].iloc[0]):
        ax_brier.axvspan(
            float(boundary_row["post_brier"].iloc[0]) - 0.0008,
            float(boundary_row["post_brier"].iloc[0]) + 0.0008,
            color=GREEN_LIGHT,
            alpha=0.22,
            zorder=0,
        )
        ax_ece.axvspan(
            float(boundary_row["post_ece"].iloc[0]) - 0.0006,
            float(boundary_row["post_ece"].iloc[0]) + 0.0006,
            color=GREEN_LIGHT,
            alpha=0.22,
            zorder=0,
        )

    legend_handles = [
        Line2D([0], [0], marker="o", linestyle="None", markerfacecolor="white", markeredgecolor=GRAY, markersize=6, label="Raw"),
        Line2D([0], [0], marker="o", linestyle="None", markerfacecolor=GREEN, markeredgecolor=GREEN, markersize=6, label="Best calibrated"),
    ]
    ax_brier.legend(handles=legend_handles, loc="lower right")

    for ax in [ax_auroc, ax_auprc, ax_brier, ax_ece]:
        ax.spines["top"].set_visible(False)
        if "right" in ax.spines:
            ax.spines["right"].set_visible(False)

    save_figure(fig, "quality_by_task.png")


def draw_margin_profile(ax: plt.Axes, profile_df: pd.DataFrame) -> None:
    x = 100 * pd.to_numeric(profile_df["margin_abs"], errors="coerce").to_numpy(dtype=float)
    n = pd.to_numeric(profile_df["n"], errors="coerce").to_numpy(dtype=float)
    observed = pd.to_numeric(profile_df["observed_flip_rate"], errors="coerce").to_numpy(dtype=float)
    predicted = pd.to_numeric(profile_df["predicted_probability"], errors="coerce").to_numpy(dtype=float)

    if len(x) > 1:
        width = max(np.diff(np.sort(x)).min() * 0.72, 0.12)
    else:
        width = 0.2

    ax_count = ax.twinx()
    ax_count.bar(x, n, width=width, color=BLUE_LIGHT, alpha=0.35, edgecolor="none", zorder=0)
    ax_count.set_ylabel("Rows")
    ax_count.yaxis.set_major_locator(MaxNLocator(integer=True, nbins=4))
    ax_count.spines["top"].set_visible(False)

    ax.plot(x, predicted, color=BLUE, marker="o", ms=5.5, label="Predicted flip probability", zorder=3)
    ax.plot(x, observed, color=ORANGE, marker="s", ms=5.2, label="Observed flip rate", zorder=4)
    ax.set_title("Instability is concentrated near the boundary")
    ax.set_xlabel("Absolute pre-perturbation margin (percentage points)")
    ax.set_ylabel("Probability")
    ax.yaxis.set_major_formatter(PercentFormatter(1.0))
    ax.grid(axis="y")
    ax.set_axisbelow(True)
    ax.legend(loc="upper right")


def draw_family_breakdown(ax: plt.Axes, family_df: pd.DataFrame) -> None:
    x = np.arange(len(family_df))
    width = 0.36

    observed = pd.to_numeric(family_df["observed_flip_rate"], errors="coerce").to_numpy(dtype=float)
    predicted = pd.to_numeric(family_df["predicted_probability"], errors="coerce").to_numpy(dtype=float)

    ax.bar(x - width / 2, observed, width=width, color=ORANGE, label="Observed")
    ax.bar(x + width / 2, predicted, width=width, color=BLUE, label="Predicted")
    ax.set_xticks(x)
    ax.set_xticklabels([format_family_name(name) for name in family_df["perturbation_family"]], rotation=15, ha="right")
    ax.set_ylabel("Probability")
    ax.yaxis.set_major_formatter(PercentFormatter(1.0))
    ax.set_title("Family-level instability profile")
    ax.grid(axis="y")
    ax.set_axisbelow(True)
    ax.legend(loc="upper right")


def draw_heatmap(ax: plt.Axes, heatmap_df: pd.DataFrame) -> None:
    values = heatmap_df.to_numpy(dtype=float)
    vmax = float(np.nanmax(values)) if np.isfinite(values).any() else 0.1
    vmax = max(vmax, 0.01)

    image = ax.imshow(values, cmap="Blues", vmin=0.0, vmax=vmax, aspect="equal")
    ax.set_title("Observed flip rate by family and margin quartile")
    ax.set_xticks(np.arange(heatmap_df.shape[1]))
    ax.set_xticklabels(heatmap_df.columns, rotation=0)
    ax.set_yticks(np.arange(heatmap_df.shape[0]))
    ax.set_yticklabels(heatmap_df.index)
    ax.set_xlabel("Absolute margin quartile (percentage points)")
    ax.set_ylabel("Perturbation family")

    for i in range(heatmap_df.shape[0]):
        for j in range(heatmap_df.shape[1]):
            val = values[i, j]
            if np.isfinite(val):
                text_color = "white" if val > 0.55 * vmax else "#1a202c"
                ax.text(j, i, f"{100 * val:.1f}%", ha="center", va="center", fontsize=8.4, color=text_color)

    cbar = plt.colorbar(image, ax=ax, fraction=0.05, pad=0.03)
    cbar.ax.set_ylabel("Flip rate", rotation=90)
    cbar.ax.yaxis.set_major_formatter(PercentFormatter(1.0))


def draw_threshold_sensitivity(ax: plt.Axes, threshold_df: pd.DataFrame, base_point: dict) -> None:
    if "threshold" in threshold_df.columns and "critical_band_coverage" in threshold_df.columns:
        x = pd.to_numeric(threshold_df["threshold"], errors="coerce").to_numpy(dtype=float)
        coverage = pd.to_numeric(threshold_df["critical_band_coverage"], errors="coerce").to_numpy(dtype=float)
        total_flips = (
            pd.to_numeric(threshold_df["total_flips"], errors="coerce").to_numpy(dtype=float)
            if "total_flips" in threshold_df.columns
            else np.full_like(coverage, np.nan)
        )

        ax2 = ax.twinx()
        ax.plot(x, coverage, color=GREEN, marker="o", ms=5.2, label="Critical-band coverage", zorder=3)
        if np.isfinite(total_flips).any():
            ax2.plot(x, total_flips, color=BLUE, marker="s", ms=4.8, ls="--", label="Total flips", zorder=2)
            ax2.set_ylabel("Flips")
            ax2.yaxis.set_major_locator(MaxNLocator(integer=True, nbins=5))
            ax2.spines["top"].set_visible(False)

        base_threshold = base_point.get("threshold")
        base_coverage = base_point.get("critical_band_coverage")
        base_flips = base_point.get("total_flips")

        if base_threshold is not None and base_coverage is not None:
            ax.axvline(float(base_threshold), color=GRAY, lw=1.0, ls=":", alpha=0.9)
            ax.scatter([float(base_threshold)], [float(base_coverage)], color=ORANGE, s=55, zorder=4)
            if base_flips is not None and np.isfinite(float(base_flips)):
                ax2.scatter([float(base_threshold)], [float(base_flips)], color=ORANGE, s=45, zorder=4)

        ax.set_title("Threshold sensitivity of the critical band")
        ax.set_xlabel("Decision threshold")
        ax.set_ylabel("Rows needed for 80% flip capture")
        ax.yaxis.set_major_formatter(PercentFormatter(1.0))
        ax.grid(axis="y")
        ax.set_axisbelow(True)

        handles = [Line2D([0], [0], color=GREEN, marker="o", lw=2, label="Critical-band coverage")]
        if np.isfinite(total_flips).any():
            handles.append(Line2D([0], [0], color=BLUE, marker="s", lw=1.8, ls="--", label="Total flips"))
        handles.append(Line2D([0], [0], color=ORANGE, marker="o", lw=0, markersize=6, label="Base threshold"))
        ax.legend(handles=handles, loc="upper left")
        return

    zone_col = require_column(threshold_df.columns.tolist(), ["zone"], "task_06 threshold fallback")
    flip_col = require_column(threshold_df.columns.tolist(), ["flip_rate"], "task_06 threshold fallback")
    rows_col = first_present(threshold_df.columns.tolist(), ["rows"])

    x = np.arange(len(threshold_df))
    flip = pd.to_numeric(threshold_df[flip_col], errors="coerce").to_numpy(dtype=float)
    bars = ax.bar(x, flip, color=[ORANGE, BLUE], width=0.58)
    ax.set_xticks(x)
    ax.set_xticklabels(threshold_df[zone_col].astype(str))
    ax.set_ylabel("Flip rate")
    ax.yaxis.set_major_formatter(PercentFormatter(1.0))
    ax.set_title("Near-vs-far threshold sanity check")
    ax.grid(axis="y")
    ax.set_axisbelow(True)

    if rows_col is not None:
        rows = pd.to_numeric(threshold_df[rows_col], errors="coerce").to_numpy(dtype=float)
        for bar, count in zip(bars, rows):
            if np.isfinite(count):
                ax.text(
                    bar.get_x() + bar.get_width() / 2,
                    bar.get_height(),
                    f"n={int(count)}",
                    ha="center",
                    va="bottom",
                    fontsize=8.5,
                )


def draw_diagnostics_figure(boundary_df: pd.DataFrame, results_summary: dict) -> None:
    profile_df = margin_profile(noncanonical_rows(boundary_df))
    family_df = family_breakdown(boundary_df)
    heatmap_df = heatmap_table(boundary_df)
    threshold_df, base_point = threshold_sensitivity(results_summary)

    fig = plt.figure(figsize=DIAGNOSTIC_FIGSIZE, constrained_layout=True)
    fig.set_constrained_layout_pads(w_pad=0.08, h_pad=0.08, wspace=0.08, hspace=0.08)
    gs = fig.add_gridspec(2, 2, width_ratios=[1.1, 1.0], height_ratios=[1.0, 1.0])

    ax_margin = fig.add_subplot(gs[0, 0])
    ax_family = fig.add_subplot(gs[0, 1])
    ax_heatmap = fig.add_subplot(gs[1, 0])
    ax_threshold = fig.add_subplot(gs[1, 1])

    draw_margin_profile(ax_margin, profile_df)
    draw_family_breakdown(ax_family, family_df)
    draw_heatmap(ax_heatmap, heatmap_df)
    draw_threshold_sensitivity(ax_threshold, threshold_df, base_point)

    for ax in [ax_margin, ax_family, ax_heatmap, ax_threshold]:
        ax.spines["top"].set_visible(False)

    save_figure(fig, "mechanism_diagnostics.png")


def main() -> None:
    configure_style()

    results_summary = load_json(RESULTS_SUMMARY_REL)
    metric_summary_df = load_csv(METRIC_SUMMARY_REL)
    canonical_excluded_df = load_csv(CANONICAL_EXCLUDED_REL)
    prediction_df = load_csv(PREDICTION_TABLE_REL)
    results_json = load_json(RESULTS_JSON_REL)

    rerun_task = get_task(results_summary, "revrun_20260507_052900_r01_task_02")
    boundary_model = rerun_task.get("boundary_model")
    if not isinstance(boundary_model, str) or not boundary_model:
        boundary_model = "original_boundary_logistic"

    bootstrap_reps = rerun_task.get("bootstrap_replicates")
    if not isinstance(bootstrap_reps, int):
        bootstrap_reps = 300

    eval_df = canonical_condition_summary(results_summary, canonical_excluded_df)
    if eval_df.empty:
        fallback = metric_summary_df.copy()
        if "condition" in fallback.columns:
            fallback = fallback[fallback["condition"].astype(str) == "canonical_excluded"].copy()
        eval_df = to_numeric(fallback, [col for col in fallback.columns if col not in {"model", "condition"}])

    if "model" not in eval_df.columns:
        raise ValueError("Evaluation summary is missing the 'model' column.")

    calib_df = calibration_comparison(results_summary, eval_df)
    boundary_df = boundary_predictions(prediction_df, boundary_model)

    if "metrics" in results_json and boundary_model not in set(eval_df["model"].astype(str)):
        metrics_from_results = pd.DataFrame(
            [
                {
                    "model": model_name,
                    "condition": "canonical_excluded",
                    "auroc": metrics.get("canonical_excluded_overall", {}).get("auroc"),
                    "auprc": metrics.get("canonical_excluded_overall", {}).get("auprc"),
                    "brier": metrics.get("canonical_excluded_overall", {}).get("brier"),
                    "ece": metrics.get("canonical_excluded_overall", {}).get("ece"),
                    "positive_rate": metrics.get("canonical_excluded_overall", {}).get("positive_rate"),
                    "n": metrics.get("canonical_excluded_overall", {}).get("n"),
                }
                for model_name, metrics in results_json["metrics"].items()
            ]
        )
        if not metrics_from_results.empty:
            metrics_from_results = to_numeric(
                metrics_from_results,
                [col for col in metrics_from_results.columns if col not in {"model", "condition"}],
            )
            eval_df = metrics_from_results

    draw_quality_figure(eval_df=eval_df, calib_df=calib_df, boundary_model=boundary_model, bootstrap_reps=bootstrap_reps)
    draw_diagnostics_figure(boundary_df=boundary_df, results_summary=results_summary)


if __name__ == "__main__":
    main()