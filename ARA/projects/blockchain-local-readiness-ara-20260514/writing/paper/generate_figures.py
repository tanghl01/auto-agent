from __future__ import annotations

import json
import textwrap
from pathlib import Path

import matplotlib as mpl

mpl.use("Agg", force=True)

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"

LINKAGE_MANIFEST_REL = Path("exp/revrun_20260514_224925_r01_task_01/linkage_manifest.csv")
LINKAGE_AUDIT_JSON_REL = Path("exp/revrun_20260514_224925_r01_task_01/linkage_audit.json")
TASK03_RESULTS_REL = Path("exp/revrun_20260514_224925_r01_task_03/results.json")
FIG_SCORE_VS_OUTCOME_REL = Path("exp/revrun_20260514_224925_r01_task_03/figure_data_score_vs_outcome.csv")
FIG_LINKAGE_AUDIT_REL = Path("exp/revrun_20260514_224925_r01_task_03/figure_data_linkage_audit.csv")
FIG_SENSITIVITY_REL = Path("exp/revrun_20260514_224925_r01_task_03/figure_data_sensitivity.csv")
FINAL_TABLES_REL = Path("exp/revrun_20260514_224925_r01_task_03/final_tables.csv")
CLAIM_LEDGER_REL = Path("exp/revrun_20260514_224925_r01_task_03/claim_ledger.json")

SAVE_DPI = 300

BLUE = "#2B6CB0"
BLUE_LIGHT = "#A9C5E8"
GREEN = "#2F855A"
GREEN_LIGHT = "#B8DEC9"
ORANGE = "#DD8A2E"
ORANGE_LIGHT = "#F3D3A5"
SLATE = "#334155"
GRAY = "#64748B"
GRID = "#D7DEE8"
LIGHT_FILL = "#F8FAFC"

OUTCOME_COLORS = {
    "Verified": GREEN,
    "Attempted but failed": ORANGE,
    "No replay test": BLUE,
}

STAGE_COLORS = {
    "exact_slug": GREEN,
    "exact_target": BLUE,
    "slug_plus_loss": ORANGE_LIGHT,
    "target_plus_attack_loss": ORANGE,
}

METRIC_STYLES = {
    "balanced_accuracy": {"label": "Balanced accuracy", "color": BLUE, "marker": "o"},
    "verified_f1": {"label": "Verified-class F1", "color": GREEN, "marker": "s"},
    "ordinal_concordance": {"label": "Ordinal concordance", "color": ORANGE, "marker": "D"},
    "macro_f1": {"label": "Macro-F1", "color": BLUE, "marker": "o"},
}

MODEL_ORDER_HINT = [
    "readiness_score",
    "penalty_heavy",
    "artifact_count",
    "metadata_only",
    "binary_attempted",
]

STAGE_ORDER = ["exact_slug", "exact_target", "slug_plus_loss", "target_plus_attack_loss"]
OUTCOME_ORDER = ["Verified", "Attempted but failed", "No replay test"]


def configure_style() -> None:
    mpl.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["STIX Two Text", "Times New Roman", "DejaVu Serif", "Times"],
            "mathtext.fontset": "stix",
            "font.size": 11,
            "axes.titlesize": 12,
            "axes.titleweight": "semibold",
            "axes.labelsize": 10.5,
            "axes.linewidth": 0.9,
            "axes.edgecolor": SLATE,
            "axes.facecolor": "white",
            "xtick.labelsize": 9.5,
            "ytick.labelsize": 9.5,
            "xtick.major.width": 0.8,
            "ytick.major.width": 0.8,
            "xtick.color": SLATE,
            "ytick.color": SLATE,
            "grid.color": GRID,
            "grid.linewidth": 0.75,
            "grid.alpha": 0.75,
            "lines.linewidth": 2.0,
            "legend.frameon": False,
            "legend.fontsize": 9,
            "figure.facecolor": "white",
            "savefig.facecolor": "white",
            "savefig.edgecolor": "white",
            "figure.constrained_layout.use": True,
            "figure.constrained_layout.h_pad": 0.08,
            "figure.constrained_layout.w_pad": 0.08,
            "figure.constrained_layout.hspace": 0.06,
            "figure.constrained_layout.wspace": 0.06,
        }
    )


def load_csv(relative_path: Path) -> pd.DataFrame:
    path = project_root / relative_path
    if not path.exists():
        raise FileNotFoundError(f"Missing required artifact: {path}")
    return pd.read_csv(path)


def load_json(relative_path: Path):
    path = project_root / relative_path
    if not path.exists():
        raise FileNotFoundError(f"Missing required artifact: {path}")
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def first_present(columns, candidates):
    cols = list(columns)
    lower_map = {str(col).lower(): col for col in cols}
    for candidate in candidates:
        if candidate in cols:
            return candidate
        hit = lower_map.get(str(candidate).lower())
        if hit is not None:
            return hit
    return None


def require_column(df: pd.DataFrame, candidates, artifact_name: str) -> str:
    column = first_present(df.columns, candidates)
    if column is None:
        raise ValueError(f"{artifact_name} is missing one of the required columns: {candidates}")
    return column


def coerce_numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def truthy_mask(series: pd.Series) -> pd.Series:
    normalized = series.astype(str).str.strip().str.lower()
    return normalized.isin({"true", "1", "yes", "y"})


def canonical_outcome(value) -> str:
    raw = str(value).strip().lower().replace("-", "_")
    if raw == "verified":
        return "Verified"
    if raw in {"failed", "attempted", "attempted_but_unreplayable", "attempted_but_failed"}:
        return "Attempted but failed"
    if raw in {"no_test", "not_implemented", "replay_test_not_implemented"}:
        return "No replay test"
    return str(value)


def pretty_model(value: str) -> str:
    mapping = {
        "readiness_score": "Readiness score",
        "artifact_count": "Artifact count",
        "metadata_only": "Metadata only",
        "binary_attempted": "Binary attempted",
        "penalty_heavy": "Penalty heavy",
    }
    return mapping.get(str(value), str(value).replace("_", " ").title())


def pretty_stage(value: str) -> str:
    mapping = {
        "exact_slug": "Exact slug",
        "exact_target": "Exact target",
        "slug_plus_loss": "Slug + loss",
        "target_plus_attack_loss": "Target + attack + loss",
    }
    return mapping.get(str(value), str(value).replace("_", " ").title())


def pretty_blocker(value: str) -> str:
    mapping = {
        "archive_state_unavailable": "Archive state unavailable",
        "replay_assertion_or_execution_failure": "Assertion or execution failure",
        "replay_test_not_implemented": "Replay test not implemented",
        "historical_state": "Archive state unavailable",
        "replay_logic": "Assertion or execution failure",
        "replay_implementation_gap": "Replay test not implemented",
        "none": "None",
    }
    return mapping.get(str(value), str(value).replace("_", " ").title())


def pretty_attack_family(value: str) -> str:
    mapping = {
        "flash_loan": "Flash loan",
        "flash_loan_governance": "Flash-loan governance",
        "oracle_manipulation": "Oracle manipulation",
        "reentrancy": "Reentrancy",
        "contract_bug": "Contract bug",
        "logic_bug": "Logic bug",
    }
    return mapping.get(str(value), str(value).replace("_", " ").title())


def wrap_tick_labels(labels, width: int) -> list[str]:
    wrapped = []
    for label in labels:
        text = str(label)
        wrapped.append(textwrap.fill(text, width=width, break_long_words=False))
    return wrapped


def style_axis(ax: plt.Axes) -> None:
    ax.set_axisbelow(True)
    ax.tick_params(axis="both", pad=4)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def panel_label(ax: plt.Axes, text: str) -> None:
    ax.text(
        0.0,
        1.02,
        text,
        transform=ax.transAxes,
        fontsize=12,
        fontweight="bold",
        color=SLATE,
        ha="left",
        va="bottom",
    )


def save_figure(fig: plt.Figure, filename: str) -> None:
    figures_dir.mkdir(parents=True, exist_ok=True)
    fig.savefig(figures_dir / filename, dpi=SAVE_DPI, bbox_inches="tight", pad_inches=0.10)
    plt.close(fig)


def get_total_loss_usd(linkage_df: pd.DataFrame, final_tables: pd.DataFrame) -> float:
    value_col = first_present(final_tables.columns, ["value_num"])
    label_col = first_present(final_tables.columns, ["row_label"])
    if value_col is not None and label_col is not None:
        hit = final_tables.loc[
            final_tables[label_col].astype(str).str.lower().eq("replay-side loss total"),
            value_col,
        ]
        if not hit.empty:
            value = pd.to_numeric(hit.iloc[0], errors="coerce")
            if pd.notna(value):
                return float(value)

    loss_col = first_present(linkage_df.columns, ["replay_loss_usd", "matched_loss_usd"])
    if loss_col is None:
        return float("nan")
    return float(coerce_numeric(linkage_df[loss_col]).fillna(0).sum())


def format_usd_millions(value: float) -> str:
    if pd.isna(value):
        return "NA"
    return f"${value / 1_000_000:.1f}M"


def maybe_add_inline_note(ax: plt.Axes, text: str, y: float = 0.98, width: int = 58) -> None:
    clean = str(text).strip()
    if not clean:
        return
    ax.text(
        0.0,
        y,
        textwrap.fill(clean, width=width, break_long_words=False),
        transform=ax.transAxes,
        ha="left",
        va="top",
        color=GRAY,
        fontsize=8.7,
        wrap=True,
    )


def determine_heatmap_aspect(data: pd.DataFrame) -> float:
    rows, cols = data.shape
    if rows <= 0 or cols <= 0:
        return 1.0
    ratio = rows / cols
    return float(np.clip(ratio, 0.55, 1.45))


def add_cell_annotations(ax: plt.Axes, matrix: np.ndarray, value_format: str) -> None:
    finite_values = matrix[np.isfinite(matrix)]
    threshold = float(np.nanmedian(finite_values)) if finite_values.size else 0.0

    rows, cols = matrix.shape
    for row in range(rows):
        for col in range(cols):
            value = matrix[row, col]
            if np.isnan(value):
                continue
            text_color = "white" if value >= threshold else SLATE
            ax.text(
                col,
                row,
                format(value, value_format),
                ha="center",
                va="center",
                color=text_color,
                fontsize=8.4,
                fontweight="semibold",
            )


def draw_annotated_heatmap(
    ax: plt.Axes,
    data: pd.DataFrame,
    title: str,
    cmap: str,
    value_format: str,
    x_rotation: int = 0,
) -> None:
    if data.empty or data.shape[0] == 0 or data.shape[1] == 0:
        ax.text(0.5, 0.5, "No data available", ha="center", va="center", color=GRAY)
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_title(title, pad=12)
        style_axis(ax)
        return

    matrix = data.to_numpy(dtype=float)
    ax.imshow(matrix, cmap=cmap, aspect="equal", interpolation="nearest")
    ax.set_title(title, pad=12)
    ax.set_xticks(np.arange(data.shape[1]))
    ax.set_yticks(np.arange(data.shape[0]))

    xlabels = wrap_tick_labels(list(data.columns), width=14 if x_rotation else 18)
    ylabels = wrap_tick_labels(list(data.index), width=20)
    ax.set_xticklabels(xlabels, rotation=x_rotation, ha="right" if x_rotation else "center", rotation_mode="anchor")
    ax.set_yticklabels(ylabels)
    ax.tick_params(length=0)
    ax.set_box_aspect(determine_heatmap_aspect(data))

    add_cell_annotations(ax, matrix, value_format)

    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_xticks(np.arange(-0.5, data.shape[1], 1), minor=True)
    ax.set_yticks(np.arange(-0.5, data.shape[0], 1), minor=True)
    ax.grid(which="minor", color="white", linewidth=1.2)
    ax.tick_params(which="minor", bottom=False, left=False)


def build_quality_by_task(
    linkage_df: pd.DataFrame,
    score_vs_outcome: pd.DataFrame,
    final_tables: pd.DataFrame,
    results_json: dict,
) -> None:
    replay_status_col = require_column(linkage_df, ["replay_status"], "figure_data_linkage_audit.csv")
    match_type_col = require_column(linkage_df, ["match_type"], "figure_data_linkage_audit.csv")
    manual_review_col = require_column(linkage_df, ["manual_review_flag"], "figure_data_linkage_audit.csv")

    outcome_counts = (
        linkage_df[replay_status_col]
        .map(canonical_outcome)
        .value_counts()
        .reindex(OUTCOME_ORDER, fill_value=0)
    )
    total_cases = int(outcome_counts.sum())
    exact_count = int(linkage_df[match_type_col].astype(str).str.strip().str.lower().eq("exact").sum())
    heuristic_count = int(linkage_df[match_type_col].astype(str).str.strip().str.lower().eq("heuristic").sum())
    manual_review_count = int(truthy_mask(linkage_df[manual_review_col]).sum())
    total_loss = get_total_loss_usd(linkage_df, final_tables)

    fig, axes = plt.subplots(
        1,
        2,
        figsize=(16.8, 8.4),
        constrained_layout=True,
        gridspec_kw={"width_ratios": [1.05, 1.55]},
    )

    ax = axes[0]
    panel_label(ax, "A")
    left = 0.0
    for label in OUTCOME_ORDER:
        value = int(outcome_counts.get(label, 0))
        if value <= 0:
            continue
        ax.barh(
            [0],
            [value],
            left=left,
            height=0.60,
            color=OUTCOME_COLORS[label],
            edgecolor="white",
            linewidth=1.0,
            label=label,
        )
        ax.text(
            left + value / 2.0,
            0,
            f"{value}\n({value / total_cases:.0%})",
            ha="center",
            va="center",
            color="white",
            fontsize=10,
            fontweight="semibold",
        )
        left += value

    ax.set_xlim(0, max(total_cases + 0.8, 12))
    ax.set_yticks([0])
    ax.set_yticklabels(["Linked pilot sample"])
    ax.set_xlabel("Incident count")
    ax.set_title("Replay evidence distribution across linked incidents", pad=12)
    ax.grid(axis="x")
    style_axis(ax)
    ax.legend(loc="upper left", bbox_to_anchor=(0.0, -0.14), ncol=3)

    exact_pct = exact_count / total_cases if total_cases else 0.0
    heuristic_pct = heuristic_count / total_cases if total_cases else 0.0
    review_pct = manual_review_count / total_cases if total_cases else 0.0
    maybe_add_inline_note(
        ax,
        (
            f"Linkage summary: {exact_count} exact ({exact_pct:.0%}), "
            f"{heuristic_count} heuristic ({heuristic_pct:.0%}), "
            f"{manual_review_count} review-flagged ({review_pct:.0%}), "
            f"sample loss {format_usd_millions(total_loss)}."
        ),
    )

    ax = axes[1]
    panel_label(ax, "B")
    model_col = require_column(score_vs_outcome, ["model"], "figure_data_score_vs_outcome.csv")
    metric_col = require_column(score_vs_outcome, ["outcome_metric"], "figure_data_score_vs_outcome.csv")
    value_col = require_column(score_vs_outcome, ["outcome_value"], "figure_data_score_vs_outcome.csv")
    score_value_col = require_column(score_vs_outcome, ["score_value"], "figure_data_score_vs_outcome.csv")

    candidate_metrics = ["balanced_accuracy", "verified_f1", "ordinal_concordance"]
    available_metrics = [
        metric
        for metric in candidate_metrics
        if metric in set(score_vs_outcome[metric_col].astype(str))
    ]
    if len(available_metrics) < 2:
        fallback_metrics = ["macro_f1", "balanced_accuracy", "ordinal_concordance"]
        available_metrics = [
            metric
            for metric in fallback_metrics
            if metric in set(score_vs_outcome[metric_col].astype(str))
        ]
    if not available_metrics:
        raise ValueError("figure_data_score_vs_outcome.csv does not contain any expected outcome metrics.")

    plot_df = score_vs_outcome.copy()
    plot_df[value_col] = coerce_numeric(plot_df[value_col])
    plot_df[score_value_col] = coerce_numeric(plot_df[score_value_col])

    pivot = (
        plot_df.loc[plot_df[metric_col].isin(available_metrics)]
        .pivot_table(index=model_col, columns=metric_col, values=value_col, aggfunc="mean")
        .sort_index()
    )
    mean_scores = plot_df.groupby(model_col, dropna=False)[score_value_col].mean()

    models = [model for model in MODEL_ORDER_HINT if model in pivot.index]
    models += [model for model in pivot.index if model not in models]
    if not models:
        raise ValueError("figure_data_score_vs_outcome.csv yielded no models for plotting.")
    pivot = pivot.reindex(models)
    mean_scores = mean_scores.reindex(models)

    y_positions = np.arange(len(models))
    if "readiness_score" in models:
        idx = models.index("readiness_score")
        ax.axhspan(idx - 0.48, idx + 0.48, color=GREEN_LIGHT, alpha=0.30, zorder=0)

    for metric in available_metrics:
        style = METRIC_STYLES.get(metric, {"label": metric, "color": BLUE, "marker": "o"})
        series = pivot[metric] if metric in pivot.columns else pd.Series(index=pivot.index, dtype=float)
        ax.scatter(
            series.values,
            y_positions,
            s=68,
            marker=style["marker"],
            color=style["color"],
            edgecolor="white",
            linewidth=0.7,
            label=style["label"],
            zorder=3,
        )

    ax.set_yticks(y_positions)
    ax.set_yticklabels([pretty_model(model) for model in models])
    ax.invert_yaxis()
    ax.set_xlim(0, 1.16)
    ax.set_xlabel("Evaluation score")
    ax.set_title("Model-quality profile on replay-outcome prediction", pad=12)
    ax.grid(axis="x")
    style_axis(ax)

    value_x = 1.03
    for ypos, model in zip(y_positions, models):
        score = mean_scores.get(model)
        label = "NA" if pd.isna(score) else f"{score:.3f}"
        ax.text(value_x, ypos, label, ha="left", va="center", color=SLATE, fontsize=9)

    ax.text(
        value_x,
        0.98,
        "Mean\nscore",
        transform=ax.get_xaxis_transform(),
        ha="left",
        va="top",
        color=GRAY,
        fontsize=9,
        fontweight="semibold",
    )

    primary_macro = results_json.get("key_metrics", {}).get("primary_macro_f1")
    primary_ord = results_json.get("key_metrics", {}).get("primary_ordinal_concordance")
    note_bits = []
    if primary_macro is not None:
        note_bits.append(f"macro-F1 {primary_macro:.3f}")
    if primary_ord is not None:
        note_bits.append(f"ordinal concordance {primary_ord:.3f}")
    if note_bits:
        maybe_add_inline_note(ax, "Primary readiness model: " + "; ".join(note_bits) + ".", width=48)

    ax.legend(loc="upper left", bbox_to_anchor=(0.0, -0.16), ncol=len(available_metrics))

    save_figure(fig, "quality_by_task.png")


def build_mechanism_diagnostics(
    linkage_audit_df: pd.DataFrame,
    linkage_manifest_df: pd.DataFrame,
    sensitivity_df: pd.DataFrame,
    final_tables: pd.DataFrame,
) -> None:
    fig, axes = plt.subplots(
        2,
        2,
        figsize=(17.6, 13.0),
        constrained_layout=True,
        gridspec_kw={"width_ratios": [1.0, 1.10], "height_ratios": [0.95, 1.20]},
    )
    axes = axes.ravel()

    stage_source = linkage_manifest_df.copy()
    stage_col = first_present(stage_source.columns, ["match_stage"])
    if stage_col is None:
        stage_source = linkage_audit_df.copy()
        stage_col = require_column(stage_source, ["match_stage"], "figure_data_linkage_audit.csv")

    stage_counts = (
        stage_source[stage_col]
        .astype(str)
        .replace({"nan": np.nan, "": np.nan})
        .dropna()
        .value_counts()
        .reindex(STAGE_ORDER, fill_value=0)
    )
    nonzero_stage_counts = stage_counts[stage_counts > 0]

    ax = axes[0]
    panel_label(ax, "A")
    stage_labels = [pretty_stage(stage) for stage in nonzero_stage_counts.index]
    stage_labels = wrap_tick_labels(stage_labels, width=14)
    stage_values = nonzero_stage_counts.values
    stage_colors = [STAGE_COLORS.get(stage, BLUE_LIGHT) for stage in nonzero_stage_counts.index]
    if len(stage_values) > 0:
        ax.bar(stage_labels, stage_values, color=stage_colors, edgecolor="white", linewidth=0.8, width=0.68)
        ymax = float(np.max(stage_values))
        for idx, value in enumerate(stage_values):
            ax.text(idx, value + max(0.08, ymax * 0.03), str(int(value)), ha="center", va="bottom", color=SLATE, fontsize=9)
        ax.set_ylim(0, ymax + max(0.9, ymax * 0.18))
    else:
        ax.text(0.5, 0.5, "No stage counts available", transform=ax.transAxes, ha="center", va="center", color=GRAY)
    ax.set_ylabel("Incident count")
    ax.set_title("Linkage resolution stage", pad=12)
    ax.grid(axis="y")
    style_axis(ax)
    ax.tick_params(axis="x", rotation=0)

    blocker_source = linkage_manifest_df.copy()
    blocker_col = first_present(blocker_source.columns, ["blocker"])
    if blocker_col is None:
        blocker_source = linkage_audit_df.copy()
        blocker_col = require_column(blocker_source, ["blocker"], "figure_data_linkage_audit.csv")

    blocker_counts = (
        blocker_source[blocker_col]
        .astype(str)
        .replace({"nan": np.nan, "": np.nan})
        .dropna()
        .value_counts()
        .sort_values(ascending=True)
    )

    ax = axes[1]
    panel_label(ax, "B")
    blocker_labels = [pretty_blocker(value) for value in blocker_counts.index]
    blocker_labels = wrap_tick_labels(blocker_labels, width=22)
    blocker_values = blocker_counts.values
    if len(blocker_values) > 0:
        ax.barh(blocker_labels, blocker_values, color=BLUE, edgecolor="white", linewidth=0.8, height=0.66)
        xmax = float(np.max(blocker_values))
        for idx, value in enumerate(blocker_values):
            ax.text(value + max(0.06, xmax * 0.03), idx, str(int(value)), ha="left", va="center", color=SLATE, fontsize=9)
        ax.set_xlim(0, xmax + max(1.0, xmax * 0.18))
    else:
        ax.text(0.5, 0.5, "No blocker data available", transform=ax.transAxes, ha="center", va="center", color=GRAY)
    ax.set_xlabel("Incident count")
    ax.set_title("Observed replay blockers", pad=12)
    ax.grid(axis="x")
    style_axis(ax)

    sens_model_col = require_column(sensitivity_df, ["model"], "figure_data_sensitivity.csv")
    sens_metric_col = require_column(sensitivity_df, ["metric"], "figure_data_sensitivity.csv")
    sens_value_col = require_column(sensitivity_df, ["metric_value"], "figure_data_sensitivity.csv")
    low_col = require_column(sensitivity_df, ["low_threshold"], "figure_data_sensitivity.csv")
    high_col = require_column(sensitivity_df, ["high_threshold"], "figure_data_sensitivity.csv")

    sensitivity_df = sensitivity_df.copy()
    sensitivity_df[sens_value_col] = coerce_numeric(sensitivity_df[sens_value_col])
    sensitivity_df[low_col] = coerce_numeric(sensitivity_df[low_col])
    sensitivity_df[high_col] = coerce_numeric(sensitivity_df[high_col])

    metric_preference = ["macro_f1", "balanced_accuracy", "verified_f1", "ordinal_concordance"]
    present_metrics = set(sensitivity_df[sens_metric_col].astype(str))
    selected_metric = next((metric for metric in metric_preference if metric in present_metrics), None)
    if selected_metric is None:
        raise ValueError("figure_data_sensitivity.csv does not contain any expected metric field.")

    metric_df = sensitivity_df.loc[sensitivity_df[sens_metric_col].astype(str) == selected_metric].copy()
    if metric_df.empty:
        raise ValueError(f"figure_data_sensitivity.csv does not contain rows for metric={selected_metric!r}.")

    metric_df["threshold_pair"] = metric_df.apply(
        lambda row: f"{row[low_col]:.2f}/{row[high_col]:.2f}"
        if pd.notna(row[low_col]) and pd.notna(row[high_col])
        else "NA",
        axis=1,
    )

    threshold_order = (
        metric_df[["threshold_pair", low_col, high_col]]
        .drop_duplicates()
        .sort_values(by=[low_col, high_col, "threshold_pair"], na_position="last")
        ["threshold_pair"]
        .tolist()
    )

    heatmap_models = [model for model in MODEL_ORDER_HINT if model in set(metric_df[sens_model_col])]
    heatmap_models += [model for model in metric_df[sens_model_col].unique() if model not in heatmap_models]

    sens_heatmap = metric_df.pivot_table(
        index=sens_model_col,
        columns="threshold_pair",
        values=sens_value_col,
        aggfunc="mean",
    )
    sens_heatmap = sens_heatmap.reindex(index=heatmap_models, columns=threshold_order)
    sens_heatmap.index = [pretty_model(model) for model in sens_heatmap.index]

    ax = axes[2]
    panel_label(ax, "C")
    metric_label = METRIC_STYLES.get(selected_metric, {"label": selected_metric})["label"].lower()
    draw_annotated_heatmap(
        ax=ax,
        data=sens_heatmap,
        title=f"Threshold sensitivity of {metric_label}",
        cmap="Blues",
        value_format=".2f",
        x_rotation=28,
    )
    ax.set_xlabel("Low/high threshold")
    ax.set_ylabel("Model")

    family_col = first_present(linkage_manifest_df.columns, ["replay_attack_family"])
    outcome_col = first_present(linkage_manifest_df.columns, ["replay_status"])
    if family_col is None or outcome_col is None:
        raise ValueError(
            "linkage_manifest.csv must contain replay_attack_family and replay_status for mechanism diagnostics."
        )

    family_df = linkage_manifest_df.copy()
    family_df["canonical_outcome"] = family_df[outcome_col].map(canonical_outcome)
    diagnostic_heatmap = family_df.groupby([family_col, "canonical_outcome"], dropna=False).size().unstack(fill_value=0)
    ordered_columns = [label for label in OUTCOME_ORDER if label in diagnostic_heatmap.columns]
    diagnostic_heatmap = diagnostic_heatmap.reindex(columns=ordered_columns, fill_value=0)
    diagnostic_heatmap["__total__"] = diagnostic_heatmap.sum(axis=1)
    diagnostic_heatmap = diagnostic_heatmap.sort_values("__total__", ascending=False).drop(columns="__total__")
    diagnostic_heatmap.index = [pretty_attack_family(value) for value in diagnostic_heatmap.index]

    ax = axes[3]
    panel_label(ax, "D")
    draw_annotated_heatmap(
        ax=ax,
        data=diagnostic_heatmap,
        title="Attack-family composition by replay outcome",
        cmap="Greens",
        value_format=".0f",
        x_rotation=0,
    )
    ax.set_xlabel("Replay outcome")
    ax.set_ylabel("Attack family")

    label_col = first_present(final_tables.columns, ["row_label"])
    value_num_col = first_present(final_tables.columns, ["value_num"])
    if label_col is not None and value_num_col is not None:
        linked_hit = final_tables.loc[
            final_tables[label_col].astype(str).str.lower().eq("linked replay incidents"),
            value_num_col,
        ]
        if not linked_hit.empty:
            linked_value = pd.to_numeric(linked_hit.iloc[0], errors="coerce")
            if pd.notna(linked_value):
                maybe_add_inline_note(
                    axes[3],
                    f"Heatmaps summarize the linked sample of {int(float(linked_value))} incidents.",
                    width=44,
                )

    save_figure(fig, "mechanism_diagnostics.png")


def main() -> None:
    configure_style()
    figures_dir.mkdir(parents=True, exist_ok=True)

    linkage_manifest_df = load_csv(LINKAGE_MANIFEST_REL)
    linkage_audit_df = load_csv(FIG_LINKAGE_AUDIT_REL)
    score_vs_outcome_df = load_csv(FIG_SCORE_VS_OUTCOME_REL)
    sensitivity_df = load_csv(FIG_SENSITIVITY_REL)
    final_tables_df = load_csv(FINAL_TABLES_REL)

    _ = load_json(LINKAGE_AUDIT_JSON_REL)
    results_json = load_json(TASK03_RESULTS_REL)
    _ = load_json(CLAIM_LEDGER_REL)

    build_quality_by_task(
        linkage_df=linkage_audit_df,
        score_vs_outcome=score_vs_outcome_df,
        final_tables=final_tables_df,
        results_json=results_json,
    )
    build_mechanism_diagnostics(
        linkage_audit_df=linkage_audit_df,
        linkage_manifest_df=linkage_manifest_df,
        sensitivity_df=sensitivity_df,
        final_tables=final_tables_df,
    )


if __name__ == "__main__":
    main()
