from __future__ import annotations

import json
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch


PROJECT_TASK01_KEY = "revrun_20260420_041332_r01_task_01"
PROJECT_TASK02_KEY = "revrun_20260420_041332_r01_task_02"

ARTIFACTS = {
    "results_summary": "exp/results_summary.json",
    "earliest_actionable": "exp/revrun_20260420_041332_r01_task_01/earliest_actionable_state_only.csv",
    "best_score": "exp/revrun_20260420_041332_r01_task_01/one_state_per_project_best_score.csv",
    "agreement_summary": "exp/revrun_20260420_041332_r01_task_01/label_agreement_summary.json",
    "evaluation_splits": "exp/revrun_20260420_041332_r01_task_01/evaluation_splits.json",
}


def configure_style() -> None:
    mpl.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["DejaVu Serif", "Times New Roman", "Times"],
            "mathtext.fontset": "dejavuserif",
            "font.size": 11.5,
            "axes.titlesize": 14,
            "axes.labelsize": 11.5,
            "axes.linewidth": 0.9,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "xtick.labelsize": 10.5,
            "ytick.labelsize": 10.5,
            "xtick.major.width": 0.8,
            "ytick.major.width": 0.8,
            "grid.linewidth": 0.6,
            "grid.alpha": 0.18,
            "legend.frameon": False,
            "legend.fontsize": 9.5,
            "figure.dpi": 120,
            "savefig.dpi": 300,
            "savefig.facecolor": "white",
        }
    )


def save_figure(fig: plt.Figure, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=300, facecolor="white")
    plt.close(fig)


def load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def load_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, low_memory=False)


def get_task_payload(results_summary: dict, preferred_key: str, fallback_suffix: str | None = None) -> dict:
    tasks = results_summary.get("tasks", {})
    if preferred_key in tasks:
        return tasks[preferred_key]
    if fallback_suffix is not None:
        for key, value in tasks.items():
            if key.endswith(fallback_suffix):
                return value
    raise KeyError(f"Could not find task payload for {preferred_key!r}")


def choose_existing_column(df: pd.DataFrame, candidates: list[str], fallback_numeric: bool = False) -> str:
    for col in candidates:
        if col in df.columns:
            return col
    if fallback_numeric:
        numeric_candidates = []
        for col in df.columns:
            series = pd.to_numeric(df[col], errors="coerce")
            valid = int(series.notna().sum())
            if valid > 0:
                numeric_candidates.append((valid, col))
        if numeric_candidates:
            numeric_candidates.sort(reverse=True)
            return numeric_candidates[0][1]
    raise KeyError(f"Missing required columns. Tried: {candidates}")


def shorten_model_name(name: str) -> str:
    mapping = {
        "continue_all": "Continue-all",
        "score_threshold": "Score threshold",
        "blocker_rule": "Blocker rule",
        "score_only_logreg": "Score-only logreg",
        "score_progress_logreg": "Failure-aware logreg",
        "logreg": "Full logreg",
        "linear_svm": "Linear SVM",
        "forest": "Random forest",
        "majority_train": "Majority baseline",
    }
    return mapping.get(name, name.replace("_", " ").title())


def shorten_label_name(name: str) -> str:
    mapping = {
        "original_score_label": "Original score",
        "alternative_revision_label": "Revision-based",
        "alternative_evidence_label": "Evidence-based",
        "continue": "Continue",
        "minimal_repair": "Minimal repair",
        "stop": "Stop",
    }
    return mapping.get(name, name.replace("_", " ").title())


def prettify_feature_name(name: str) -> str:
    mapping = {
        "overall": "Overall score",
        "prefix_best_overall": "Best prefix score",
        "best_known_score": "Best known score",
        "final_known_score": "Final known score",
        "current_blocker_proxy_count": "Blocking issues",
        "required_change_count": "Required changes",
        "change_request_count": "Change requests",
        "history_scientific_gap_count": "Scientific gaps",
        "remaining_states_after": "Remaining future states",
    }
    return mapping.get(name, name.replace("_", " ").replace("::", " ").title())


def build_model_metrics_frame(results_summary: dict) -> pd.DataFrame:
    task_02 = get_task_payload(results_summary, "task_02")
    task_03 = get_task_payload(results_summary, "task_03")

    records = []
    for model_name, metrics in task_02.get("metrics", {}).items():
        records.append(
            {
                "family": "Baselines",
                "model": model_name,
                "display_name": shorten_model_name(model_name),
                "macro_f1": metrics.get("macro_f1", np.nan),
                "accuracy": metrics.get("accuracy", np.nan),
                "continue_recall": metrics.get("continue_recall", np.nan),
                "stop_precision": metrics.get("stop_precision", np.nan),
            }
        )
    for model_name, metrics in task_03.get("metrics", {}).items():
        records.append(
            {
                "family": "Learned policies",
                "model": model_name,
                "display_name": shorten_model_name(model_name),
                "macro_f1": metrics.get("macro_f1", np.nan),
                "accuracy": metrics.get("accuracy", np.nan),
                "continue_recall": metrics.get("continue_recall", np.nan),
                "stop_precision": metrics.get("stop_precision", np.nan),
            }
        )

    df = pd.DataFrame.from_records(records)
    df["macro_f1"] = pd.to_numeric(df["macro_f1"], errors="coerce")
    return df.dropna(subset=["macro_f1"]).sort_values(["family", "macro_f1"], ascending=[True, False]).reset_index(
        drop=True
    )


def build_leakage_frame(results_summary: dict) -> pd.DataFrame:
    task_06 = get_task_payload(results_summary, "task_06")
    df = pd.DataFrame(task_06.get("metrics", []))
    if df.empty:
        return df
    for col in ["feature_count", "accuracy", "macro_f1", "continue_recall", "stop_precision"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def build_label_count_frame(task01_summary: dict) -> pd.DataFrame:
    label_counts = task01_summary.get("label_counts", {})
    label_order = ["continue", "minimal_repair", "stop"]
    rows = []
    for scheme, counts in label_counts.items():
        for label in label_order:
            rows.append(
                {
                    "scheme": scheme,
                    "scheme_display": shorten_label_name(scheme),
                    "label": label,
                    "label_display": shorten_label_name(label),
                    "count": counts.get(label, 0),
                }
            )
    return pd.DataFrame(rows)


def build_agreement_matrix(agreement_summary: dict) -> tuple[np.ndarray, list[str]]:
    labels = [
        "original_score_label",
        "alternative_revision_label",
        "alternative_evidence_label",
    ]
    matrix = np.eye(len(labels), dtype=float)
    pair_lookup = {
        frozenset(["original_score_label", "alternative_revision_label"]): agreement_summary.get(
            "original_vs_alternative_revision", {}
        ).get("agreement_rate", np.nan),
        frozenset(["original_score_label", "alternative_evidence_label"]): agreement_summary.get(
            "original_vs_alternative_evidence", {}
        ).get("agreement_rate", np.nan),
        frozenset(["alternative_revision_label", "alternative_evidence_label"]): agreement_summary.get(
            "alternative_revision_vs_evidence", {}
        ).get("agreement_rate", np.nan),
    }
    for i, left in enumerate(labels):
        for j, right in enumerate(labels):
            if i != j:
                matrix[i, j] = pair_lookup.get(frozenset([left, right]), np.nan)
    return matrix, [shorten_label_name(x) for x in labels]


def build_split_frame(evaluation_splits: dict) -> pd.DataFrame:
    rows = []
    rename = {
        "leave_one_project_out_full": "Full trace",
        "leave_one_project_out_earliest_actionable": "Earliest",
        "leave_one_project_out_latest": "Latest",
        "leave_one_project_out_best_score": "Best score",
    }
    for split_name, split_rows in evaluation_splits.items():
        split_df = pd.DataFrame(split_rows)
        if split_df.empty:
            continue
        rows.append(
            {
                "split_name": split_name,
                "display_name": rename.get(split_name, split_name),
                "folds": len(split_df),
                "mean_train_rows": pd.to_numeric(split_df.get("n_train_rows"), errors="coerce").mean(),
                "mean_test_rows": pd.to_numeric(split_df.get("n_test_rows"), errors="coerce").mean(),
            }
        )
    order = ["Full trace", "Earliest", "Latest", "Best score"]
    df = pd.DataFrame(rows)
    if not df.empty:
        df["display_name"] = pd.Categorical(df["display_name"], categories=order, ordered=True)
        df = df.sort_values("display_name").reset_index(drop=True)
    return df


def build_state_scatter_frame(df: pd.DataFrame) -> tuple[pd.DataFrame, str, str, str]:
    label_col = choose_existing_column(
        df,
        ["original_score_label", "alternative_evidence_label", "alternative_revision_label"],
    )
    x_col = choose_existing_column(
        df,
        ["best_known_score", "final_known_score", "overall", "prefix_best_overall"],
        fallback_numeric=True,
    )
    y_col = choose_existing_column(
        df,
        [
            "current_blocker_proxy_count",
            "change_request_count",
            "required_change_count",
            "history_scientific_gap_count",
            "remaining_states_after",
        ],
        fallback_numeric=True,
    )

    plot_df = df[[x_col, y_col, label_col]].copy()
    plot_df[x_col] = pd.to_numeric(plot_df[x_col], errors="coerce")
    plot_df[y_col] = pd.to_numeric(plot_df[y_col], errors="coerce")
    plot_df = plot_df.dropna(subset=[x_col, y_col, label_col])

    return plot_df, x_col, y_col, label_col


def plot_main_figure(
    model_df: pd.DataFrame,
    leakage_df: pd.DataFrame,
    task05_summary: dict,
    output_path: Path,
) -> None:
    blue = "#4C78A8"
    light_blue = "#9EC1E6"
    green = "#59A14F"
    orange = "#F28E2B"
    dark = "#2F3E46"

    fig, axes = plt.subplots(
        1,
        2,
        figsize=(16.8, 9.6),
        constrained_layout=True,
        gridspec_kw={"width_ratios": [1.5, 1.0]},
    )

    ax = axes[0]
    plot_df = model_df.sort_values("macro_f1", ascending=True).reset_index(drop=True)
    colors = plot_df["family"].map({"Baselines": light_blue, "Learned policies": blue}).fillna(blue)
    bars = ax.barh(plot_df["display_name"], plot_df["macro_f1"], color=colors, edgecolor="none", height=0.72)
    x_max = max(0.60, float(plot_df["macro_f1"].max()) + 0.11)

    ax.set_xlabel("Macro-F1")
    ax.set_ylabel("")
    ax.set_title("Full-trace policy quality")
    ax.set_xlim(0, x_max)
    ax.grid(axis="x")

    for bar, value in zip(bars, plot_df["macro_f1"]):
        ax.text(
            min(bar.get_width() + 0.012, x_max - 0.01),
            bar.get_y() + bar.get_height() / 2.0,
            f"{value:.3f}",
            va="center",
            ha="left",
            color=dark,
            fontsize=10,
        )

    best_policy = task05_summary.get("best_policy")
    best_ci = task05_summary.get("best_policy_ci", {})
    if best_policy in set(plot_df["model"]):
        y_idx = int(plot_df.index[plot_df["model"] == best_policy][0])
        ci_mean = pd.to_numeric(best_ci.get("mean"), errors="coerce")
        ci_low = pd.to_numeric(best_ci.get("ci_low"), errors="coerce")
        ci_high = pd.to_numeric(best_ci.get("ci_high"), errors="coerce")
        if np.isfinite(ci_mean) and np.isfinite(ci_low) and np.isfinite(ci_high):
            ax.errorbar(
                ci_mean,
                y_idx,
                xerr=[[ci_mean - ci_low], [ci_high - ci_mean]],
                fmt="D",
                color=green,
                markersize=5.5,
                elinewidth=1.4,
                capsize=3,
                zorder=5,
            )

    legend_handles = [
        Patch(facecolor=light_blue, label="Task 02 baselines"),
        Patch(facecolor=blue, label="Task 03 learned policies"),
    ]
    if best_policy in set(plot_df["model"]):
        legend_handles.append(
            Line2D([0], [0], marker="D", color=green, linestyle="None", markersize=5.5, label="Task 05 bootstrap CI")
        )
    ax.legend(handles=legend_handles, loc="lower right")

    ax2 = axes[1]
    if leakage_df.empty:
        ax2.text(0.5, 0.5, "No leakage ablation data available", ha="center", va="center", color=dark)
        ax2.axis("off")
    else:
        leakage_df = leakage_df.copy()
        leakage_df["model_display"] = leakage_df["model"].map(shorten_model_name)
        model_order = [name for name in ["Full logreg", "Random forest"] if name in set(leakage_df["model_display"])]
        regime_order = [name for name in ["safe", "leaky"] if name in set(leakage_df["regime"])]
        x = np.arange(len(model_order))
        width = 0.34 if len(regime_order) > 1 else 0.5
        palette = {"safe": orange, "leaky": green}

        for i, regime in enumerate(regime_order):
            subset = leakage_df.loc[leakage_df["regime"] == regime].copy()
            subset["model_display"] = pd.Categorical(subset["model_display"], categories=model_order, ordered=True)
            subset = subset.sort_values("model_display")
            y = subset["macro_f1"].to_numpy()
            xpos = x + (i - (len(regime_order) - 1) / 2.0) * width
            bars = ax2.bar(
                xpos,
                y,
                width=width,
                color=palette.get(regime, blue),
                edgecolor="none",
                label=regime.title(),
            )
            for bar, val in zip(bars, y):
                if np.isfinite(val):
                    ax2.text(
                        bar.get_x() + bar.get_width() / 2.0,
                        bar.get_height() + 0.012,
                        f"{val:.3f}",
                        ha="center",
                        va="bottom",
                        fontsize=9.5,
                        color=dark,
                    )

        ax2.set_xticks(x)
        ax2.set_xticklabels(model_order)
        ax2.set_ylabel("Macro-F1")
        ax2.set_title("Leakage ablation")
        ax2.set_ylim(0, max(0.55, float(pd.to_numeric(leakage_df["macro_f1"], errors="coerce").max()) + 0.09))
        ax2.grid(axis="y")
        ax2.legend(loc="upper left", title="Feature regime")

    save_figure(fig, output_path)


def plot_diagnostics_figure(
    label_count_df: pd.DataFrame,
    agreement_matrix: np.ndarray,
    agreement_labels: list[str],
    scatter_df: pd.DataFrame,
    x_col: str,
    y_col: str,
    label_col: str,
    split_df: pd.DataFrame,
    output_path: Path,
) -> None:
    blue = "#4C78A8"
    green = "#59A14F"
    orange = "#F28E2B"
    light_blue = "#A0CBE8"
    dark = "#2F3E46"

    fig, axes = plt.subplots(2, 2, figsize=(16.0, 12.0), constrained_layout=True)

    ax = axes[0, 0]
    schemes = list(dict.fromkeys(label_count_df["scheme_display"]))
    labels = ["Continue", "Minimal repair", "Stop"]
    x = np.arange(len(labels))
    width = 0.22
    scheme_colors = [light_blue, orange, green]

    for i, scheme in enumerate(schemes):
        subset = label_count_df.loc[label_count_df["scheme_display"] == scheme].copy()
        subset["label_display"] = pd.Categorical(subset["label_display"], categories=labels, ordered=True)
        subset = subset.sort_values("label_display")
        counts = subset["count"].to_numpy()
        bars = ax.bar(
            x + (i - (len(schemes) - 1) / 2.0) * width,
            counts,
            width=width,
            color=scheme_colors[i % len(scheme_colors)],
            edgecolor="none",
            label=scheme,
        )
        for bar, count in zip(bars, counts):
            ax.text(
                bar.get_x() + bar.get_width() / 2.0,
                bar.get_height() + 0.18,
                f"{int(count)}",
                ha="center",
                va="bottom",
                fontsize=9,
                color=dark,
            )

    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("State count")
    ax.set_title("Label distributions across schemes")
    ax.grid(axis="y")
    ax.legend(loc="upper center", ncol=min(3, max(1, len(schemes))))

    ax = axes[0, 1]
    cmap = mpl.colors.LinearSegmentedColormap.from_list("agreements", ["#F7FBFF", "#6BAED6", "#2171B5"])
    image = ax.imshow(agreement_matrix, cmap=cmap, vmin=0.0, vmax=1.0, interpolation="nearest")
    ax.set_xticks(np.arange(len(agreement_labels)))
    ax.set_yticks(np.arange(len(agreement_labels)))
    ax.set_xticklabels(agreement_labels, rotation=18, ha="right")
    ax.set_yticklabels(agreement_labels)
    ax.set_title("Pairwise label agreement")
    ax.set_aspect("equal")

    for i in range(agreement_matrix.shape[0]):
        for j in range(agreement_matrix.shape[1]):
            value = agreement_matrix[i, j]
            text = "1.000" if i == j else ("NA" if not np.isfinite(value) else f"{value:.3f}")
            ax.text(
                j,
                i,
                text,
                ha="center",
                va="center",
                color="white" if np.isfinite(value) and value > 0.55 else dark,
                fontsize=10,
            )

    cbar = fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
    cbar.set_label("Agreement rate")

    ax = axes[1, 0]
    scatter_palette = {
        "continue": blue,
        "minimal_repair": orange,
        "stop": green,
    }
    for label_value, group in scatter_df.groupby(label_col, dropna=False):
        color = scatter_palette.get(str(label_value), "#7F7F7F")
        ax.scatter(
            group[x_col],
            group[y_col],
            s=64,
            alpha=0.88,
            color=color,
            edgecolors="white",
            linewidths=0.6,
            label=shorten_label_name(str(label_value)),
        )

    ax.set_xlabel(prettify_feature_name(x_col))
    ax.set_ylabel(prettify_feature_name(y_col))
    ax.set_title("Earliest-state score versus blocker burden")
    ax.grid(True)
    if not scatter_df.empty:
        ax.legend(loc="upper right")

    ax = axes[1, 1]
    if split_df.empty:
        ax.text(0.5, 0.5, "No split geometry data available", ha="center", va="center", color=dark)
        ax.axis("off")
    else:
        x = np.arange(len(split_df))
        width = 0.34
        bars1 = ax.bar(
            x - width / 2,
            split_df["mean_train_rows"],
            width=width,
            color=blue,
            edgecolor="none",
            label="Mean train rows",
        )
        bars2 = ax.bar(
            x + width / 2,
            split_df["mean_test_rows"],
            width=width,
            color=orange,
            edgecolor="none",
            label="Mean test rows",
        )
        ax.set_xticks(x)
        ax.set_xticklabels(split_df["display_name"])
        ax.set_ylabel("Rows per LOPO fold")
        ax.set_title("Evaluation split geometry")
        ax.grid(axis="y")
        ax.legend(loc="upper right")

        for bars in [bars1, bars2]:
            for bar in bars:
                val = bar.get_height()
                if np.isfinite(val):
                    ax.text(
                        bar.get_x() + bar.get_width() / 2.0,
                        val + 0.18,
                        f"{val:.1f}",
                        ha="center",
                        va="bottom",
                        fontsize=9,
                        color=dark,
                    )

    save_figure(fig, output_path)


def main() -> None:
    configure_style()

    paper_dir = Path(__file__).resolve().parent
    project_root = Path(__file__).resolve().parents[2]
    figures_dir = paper_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    results_summary = load_json(project_root / ARTIFACTS["results_summary"])
    earliest_df = load_csv(project_root / ARTIFACTS["earliest_actionable"])
    _best_score_df = load_csv(project_root / ARTIFACTS["best_score"])
    agreement_summary = load_json(project_root / ARTIFACTS["agreement_summary"])
    evaluation_splits = load_json(project_root / ARTIFACTS["evaluation_splits"])

    task01_summary = get_task_payload(results_summary, PROJECT_TASK01_KEY, fallback_suffix="task_01")
    task05_summary = get_task_payload(results_summary, "task_05")

    model_df = build_model_metrics_frame(results_summary)
    leakage_df = build_leakage_frame(results_summary)
    label_count_df = build_label_count_frame(task01_summary)
    agreement_matrix, agreement_labels = build_agreement_matrix(agreement_summary)
    scatter_df, x_col, y_col, label_col = build_state_scatter_frame(earliest_df)
    split_df = build_split_frame(evaluation_splits)

    plot_main_figure(
        model_df=model_df,
        leakage_df=leakage_df,
        task05_summary=task05_summary,
        output_path=figures_dir / "quality_by_task.png",
    )
    plot_diagnostics_figure(
        label_count_df=label_count_df,
        agreement_matrix=agreement_matrix,
        agreement_labels=agreement_labels,
        scatter_df=scatter_df,
        x_col=x_col,
        y_col=y_col,
        label_col=label_col,
        split_df=split_df,
        output_path=figures_dir / "mechanism_diagnostics.png",
    )


if __name__ == "__main__":
    main()