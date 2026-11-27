from __future__ import annotations

import json
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.lines import Line2D
from matplotlib.ticker import PercentFormatter


project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"

ARTIFACTS = {
    "reconciled_metrics": Path(
        "exp/revrun_20260522_140154_r01_task_01/reconciled_metrics.csv"
    ),
    "baseline_ablation": Path(
        "exp/revrun_20260522_140154_r01_task_02/baseline_ablation_table.csv"
    ),
    "per_domain_model_breakdown": Path(
        "exp/revrun_20260522_140154_r01_task_02/per_domain_model_breakdown.csv"
    ),
    "headline_reconciled": Path(
        "exp/revrun_20260522_140154_r01_task_03/paper_table_headline_reconciled.csv"
    ),
    "paper_per_domain_model": Path(
        "exp/revrun_20260522_140154_r01_task_03/paper_table_per_domain_model.csv"
    ),
    "protocol_sensitivity": Path(
        "exp/revrun_20260522_140154_r01_task_03/paper_table_protocol_sensitivity.csv"
    ),
    "claim_summary": Path(
        "exp/revrun_20260522_140154_r01_task_03/claim_summary.json"
    ),
    "fresh_stratified": Path(
        "exp/revrun_20260523_fresh_panel_stratified_audit/fresh_stratified_comparisons.csv"
    ),
    "mechanism_policy_metrics": Path(
        "exp/revrun_20260523_fresh_panel_mechanism_audit/mechanism_policy_metrics.csv"
    ),
    "mechanism_overlap": Path(
        "exp/revrun_20260523_fresh_panel_mechanism_audit/mechanism_overlap_summary.csv"
    ),
    "mechanism_action_distribution": Path(
        "exp/revrun_20260523_fresh_panel_mechanism_audit/mechanism_action_distribution.csv"
    ),
    "domain_frontier": Path(
        "exp/revrun_20260523_domain_conditional_experiment/risk_coverage_frontier_by_domain.csv"
    ),
}

METHOD_ORDER = [
    "confirmed_policy",
    "fresh_matched_verifier_threshold",
    "fresh_verifier_cost_aware_topk_p0p025",
]

METHOD_LABELS = {
    "confirmed_policy": "Conformal policy",
    "confirmed_p0p0250_d0p0000": "Conformal policy",
    "fresh_matched_verifier_threshold": "Verifier threshold",
    "fresh_verifier_cost_aware_topk_p0p025": "Cost-aware top-k",
    "fresh_verifier_topk_matched_count": "Verifier top-k",
    "fresh_confidence_topk_matched_count": "Confidence top-k",
    "same_selector_raw_verifier_topk_matched_count": "Same selector raw top-k",
    "same_selector_policy_score_topk_matched_count": "Same selector policy top-k",
}

MODEL_ORDER = ["gpt-4.1-mini", "gpt-4.1-nano", "gpt-4o-mini"]

PALETTE = {
    "confirmed_policy": "#1f5aa6",
    "fresh_matched_verifier_threshold": "#d97706",
    "fresh_verifier_cost_aware_topk_p0p025": "#2e8b57",
}

LINESTYLES = {
    "confirmed_policy": "-",
    "fresh_matched_verifier_threshold": "--",
    "fresh_verifier_cost_aware_topk_p0p025": "-.",
}


def configure_style() -> None:
    mpl.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["DejaVu Serif", "Times New Roman", "STIXGeneral"],
            "mathtext.fontset": "stix",
            "axes.titlesize": 12,
            "axes.labelsize": 11,
            "axes.linewidth": 0.9,
            "axes.edgecolor": "#333333",
            "xtick.labelsize": 10,
            "ytick.labelsize": 10,
            "xtick.major.width": 0.8,
            "ytick.major.width": 0.8,
            "grid.linewidth": 0.6,
            "grid.alpha": 0.25,
            "legend.frameon": False,
            "legend.fontsize": 9.2,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
            "savefig.bbox": "tight",
            "axes.titlepad": 10,
            "axes.labelpad": 6,
        }
    )


def load_csv(relative_path: Path) -> pd.DataFrame:
    path = project_root / relative_path
    if not path.exists():
        raise FileNotFoundError(f"Required artifact not found: {path}")
    return pd.read_csv(path)


def load_json(relative_path: Path) -> dict:
    path = project_root / relative_path
    if not path.exists():
        raise FileNotFoundError(f"Required artifact not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def require_columns(df: pd.DataFrame, columns: list[str], label: str) -> None:
    missing = [column for column in columns if column not in df.columns]
    if missing:
        raise KeyError(f"{label} is missing required columns: {missing}")


def to_numeric(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    for column in columns:
        if column in df.columns:
            df[column] = pd.to_numeric(df[column], errors="coerce")
    return df


def shorten_method(method: str) -> str:
    return METHOD_LABELS.get(method, method.replace("_", " "))


def compact_method(method: str) -> str:
    labels = {
        "confirmed_p0p0250_d0p0000": "Policy",
        "confirmed_policy": "Policy",
        "fresh_matched_verifier_threshold": "Threshold",
        "fresh_verifier_cost_aware_topk_p0p025": "Cost top-k",
        "fresh_confidence_topk_matched_count": "Conf. top-k",
        "same_selector_raw_verifier_topk_matched_count": "Same raw",
        "same_selector_policy_score_topk_matched_count": "Same policy",
    }
    return labels.get(method, shorten_method(method))


def protocol_family(protocol: str) -> str:
    value = str(protocol).lower()
    if "legacy" in value:
        return "Legacy"
    if "heuristic" in value:
        return "Heuristic"
    if "stored" in value:
        return "Stored replay"
    if "prior" in value:
        return "Prior replay"
    if "locked_current_summary" in value:
        return "Locked current"
    return "Other"


def ordered_models(values: pd.Series) -> list[str]:
    clean = [str(v) for v in values.dropna().unique()]
    present = [model for model in MODEL_ORDER if model in clean]
    extras = sorted(v for v in clean if v not in present)
    return present + extras


def ordered_panels(values: pd.Series) -> list[str]:
    def panel_key(name: str) -> tuple[int, str]:
        parts = str(name).split("_")
        if parts and parts[-1].isdigit():
            return (int(parts[-1]), str(name))
        return (10**9, str(name))

    unique = [str(value) for value in values.dropna().unique()]
    return sorted(unique, key=panel_key)


def build_overall_frame(
    reconciled: pd.DataFrame, headline: pd.DataFrame
) -> pd.DataFrame:
    needed = ["method", "level_type", "coverage", "risk", "cost", "accepted_count"]
    if all(column in reconciled.columns for column in needed):
        overall = reconciled[
            reconciled["method"].isin(METHOD_ORDER)
            & reconciled["level_type"].astype(str).eq("overall")
        ].copy()
        if "protocol" in overall.columns:
            locked = overall[
                overall["protocol"].astype(str).eq("locked_current_summary")
            ]
            if not locked.empty:
                overall = locked
        overall = (
            overall.sort_values(
                "method",
                key=lambda s: s.map({m: i for i, m in enumerate(METHOD_ORDER)}),
            )
            .drop_duplicates(subset=["method"], keep="first")
            .reset_index(drop=True)
        )
        if not overall.empty:
            return overall

    require_columns(
        headline,
        [
            "comparison",
            "policy_method",
            "baseline_method",
            "policy_coverage",
            "policy_risk",
            "policy_cost",
            "baseline_coverage",
            "baseline_risk",
            "baseline_cost",
            "n_items",
        ],
        "headline_reconciled",
    )
    rows = []
    policy_rows = headline[headline["policy_method"].astype(str).eq("confirmed_policy")]
    if not policy_rows.empty:
        policy_row = policy_rows.iloc[0]
        rows.append(
            {
                "method": "confirmed_policy",
                "coverage": float(policy_row["policy_coverage"]),
                "risk": float(policy_row["policy_risk"]),
                "cost": float(policy_row["policy_cost"]),
                "accepted_count": float(policy_row["policy_coverage"])
                * float(policy_row["n_items"]),
            }
        )
    for _, row in headline.iterrows():
        baseline_method = str(row["baseline_method"])
        if baseline_method not in METHOD_ORDER:
            continue
        rows.append(
            {
                "method": baseline_method,
                "coverage": float(row["baseline_coverage"]),
                "risk": float(row["baseline_risk"]),
                "cost": float(row["baseline_cost"]),
                "accepted_count": float(row["baseline_coverage"])
                * float(row["n_items"]),
            }
        )
    overall = pd.DataFrame(rows)
    if overall.empty:
        raise ValueError("Unable to construct overall summary from available artifacts.")
    return (
        overall.sort_values(
            "method", key=lambda s: s.map({m: i for i, m in enumerate(METHOD_ORDER)})
        )
        .drop_duplicates(subset=["method"], keep="first")
        .reset_index(drop=True)
    )


def build_model_frame(
    reconciled: pd.DataFrame, per_domain_breakdown: pd.DataFrame
) -> pd.DataFrame:
    required = ["method", "level_type", "level", "coverage", "risk", "cost"]
    if all(column in reconciled.columns for column in required):
        model_frame = reconciled[
            reconciled["method"].isin(METHOD_ORDER)
            & reconciled["level_type"].astype(str).eq("model")
        ].copy()
        if "protocol" in model_frame.columns:
            locked = model_frame[
                model_frame["protocol"].astype(str).eq("locked_current_summary")
            ]
            if not locked.empty:
                model_frame = locked
        model_frame = (
            model_frame.sort_values(["level", "method"])
            .drop_duplicates(subset=["level", "method"], keep="first")
            .reset_index(drop=True)
        )
        if not model_frame.empty:
            return model_frame.rename(columns={"level": "subject_model"})

    require_columns(
        per_domain_breakdown,
        ["level_type", "subject_model", "method", "coverage", "risk", "cost"],
        "per_domain_model_breakdown",
    )
    model_frame = per_domain_breakdown[
        per_domain_breakdown["level_type"].astype(str).eq("subject_model_summary")
        & per_domain_breakdown["method"].isin(METHOD_ORDER)
    ].copy()
    return (
        model_frame.sort_values(["subject_model", "method"])
        .drop_duplicates(subset=["subject_model", "method"], keep="first")
        .reset_index(drop=True)
    )


def add_series_legend(ax: plt.Axes, methods: list[str], loc: str = "best") -> None:
    handles = [
        Line2D(
            [0],
            [0],
            color=PALETTE[method],
            lw=2.2,
            linestyle=LINESTYLES.get(method, "-"),
            marker="o",
            markersize=5.2,
            label=shorten_method(method),
        )
        for method in methods
        if method in PALETTE
    ]
    if handles:
        ax.legend(handles=handles, loc=loc, ncol=1)


def style_axes(ax: plt.Axes) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def build_stratified_long(stratified: pd.DataFrame, group: str) -> pd.DataFrame:
    require_columns(
        stratified,
        [
            "group",
            "key",
            "baseline",
            "n_items",
            "policy_accepted",
            "baseline_accepted",
            "policy_errors",
            "baseline_errors",
            "policy_coverage",
            "baseline_coverage",
            "policy_risk",
            "baseline_risk",
            "policy_cost",
            "baseline_cost",
        ],
        "fresh_stratified_comparisons",
    )
    subset = stratified[stratified["group"].astype(str).eq(group)].copy()
    if subset.empty:
        raise ValueError(f"No rows found for stratified group: {group}")
    subset = to_numeric(
        subset,
        [
            "n_items",
            "policy_accepted",
            "baseline_accepted",
            "policy_errors",
            "baseline_errors",
            "policy_coverage",
            "baseline_coverage",
            "policy_risk",
            "baseline_risk",
            "policy_cost",
            "baseline_cost",
        ],
    )

    rows: list[dict] = []
    for key, key_df in subset.groupby("key", sort=False):
        policy_row = key_df.iloc[0]
        rows.append(
            {
                "key": str(key),
                "method": "confirmed_policy",
                "accepted_count": policy_row["policy_accepted"],
                "accepted_errors": policy_row["policy_errors"],
                "coverage": policy_row["policy_coverage"],
                "risk": policy_row["policy_risk"],
                "cost": policy_row["policy_cost"],
            }
        )
        for _, row in key_df.iterrows():
            baseline = str(row["baseline"])
            if baseline not in METHOD_ORDER:
                continue
            rows.append(
                {
                    "key": str(key),
                    "method": baseline,
                    "accepted_count": row["baseline_accepted"],
                    "accepted_errors": row["baseline_errors"],
                    "coverage": row["baseline_coverage"],
                    "risk": row["baseline_risk"],
                    "cost": row["baseline_cost"],
                }
            )

    return pd.DataFrame(rows)


def plot_grouped_bars(
    ax: plt.Axes,
    frame: pd.DataFrame,
    *,
    keys: list[str],
    metric: str,
    title: str,
    ylabel: str,
    percent: bool = False,
    annotate_missing_risk: bool = False,
) -> None:
    width = 0.24
    x = np.arange(len(keys))
    for offset_index, method in enumerate(METHOD_ORDER):
        subset = frame[frame["method"].astype(str).eq(method)].copy()
        subset = subset.set_index("key").reindex(keys)
        values = pd.to_numeric(subset[metric], errors="coerce").to_numpy(dtype=float)
        positions = x + (offset_index - 1) * width
        plot_values = np.nan_to_num(values, nan=0.0)
        bars = ax.bar(
            positions,
            plot_values,
            width=width,
            color=PALETTE[method],
            alpha=0.88,
            label=shorten_method(method),
        )
        if annotate_missing_risk:
            accepted = pd.to_numeric(
                subset["accepted_count"], errors="coerce"
            ).to_numpy(dtype=float)
            for pos, value, accepted_count in zip(positions, values, accepted):
                if (not np.isfinite(value)) and np.isfinite(accepted_count) and accepted_count == 0:
                    ax.text(
                        pos,
                        0.015,
                        "none",
                        rotation=90,
                        ha="center",
                        va="bottom",
                        fontsize=8.0,
                        color="#555555",
                    )
        if metric == "accepted_count":
            for bar, value in zip(bars, values):
                if np.isfinite(value) and value > 0:
                    ax.text(
                        bar.get_x() + bar.get_width() / 2,
                        bar.get_height() + 3,
                        f"{int(value)}",
                        ha="center",
                        va="bottom",
                        fontsize=8.2,
                    )

    ax.set_xticks(x)
    ax.set_xticklabels(keys)
    ax.set_title(title)
    ax.set_ylabel(ylabel)
    ax.grid(axis="y")
    if percent:
        ax.yaxis.set_major_formatter(PercentFormatter(1.0))
        ax.set_ylim(bottom=0)
    else:
        ax.set_ylim(bottom=0)
    style_axes(ax)


def plot_main_figure(
    stratified: pd.DataFrame, out_path: Path
) -> None:
    domain_frame = build_stratified_long(stratified, "domain")
    model_frame = build_stratified_long(stratified, "model")
    domain_order = ["code", "factual", "math"]
    model_order = ordered_models(model_frame["key"])

    fig, axes = plt.subplots(2, 2, figsize=(16.5, 11.2), constrained_layout=True)

    plot_grouped_bars(
        axes[0, 0],
        domain_frame,
        keys=domain_order,
        metric="accepted_count",
        title="Accepted answers by task family",
        ylabel="Accepted count",
    )
    plot_grouped_bars(
        axes[0, 1],
        domain_frame,
        keys=domain_order,
        metric="risk",
        title="Accepted-answer risk by task family",
        ylabel="Accepted-answer risk",
        percent=True,
        annotate_missing_risk=True,
    )
    plot_grouped_bars(
        axes[1, 0],
        domain_frame,
        keys=domain_order,
        metric="cost",
        title="Normalized cost by task family",
        ylabel="Normalized cost",
    )
    plot_grouped_bars(
        axes[1, 1],
        model_frame,
        keys=model_order,
        metric="risk",
        title="Accepted-answer risk by subject model",
        ylabel="Accepted-answer risk",
        percent=True,
    )

    handles, labels = axes[0, 0].get_legend_handles_labels()
    for ax in axes.flat:
        ax.legend().remove() if ax.get_legend() else None
    fig.legend(handles, labels, loc="lower center", ncol=3, frameon=False)

    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def plot_ablation_delta(
    ax: plt.Axes,
    ablation: pd.DataFrame,
    center_col: str,
    low_col: str,
    high_col: str,
    title: str,
    xlabel: str,
    color: str,
) -> None:
    available = ablation.copy()
    if "status" in available.columns:
        available = available[available["status"].astype(str).eq("available")]

    if available.empty or center_col not in available.columns:
        ax.text(0.5, 0.5, "No available ablation rows", ha="center", va="center")
        ax.set_axis_off()
        return

    available = to_numeric(available, [center_col, low_col, high_col])
    available["label"] = available["comparison_method"].map(shorten_method)
    available = available.sort_values(center_col, ascending=True).reset_index(drop=True)

    y = np.arange(len(available))
    centers = available[center_col].to_numpy(dtype=float)
    lows = (
        available[low_col].to_numpy(dtype=float)
        if low_col in available.columns
        else np.full_like(centers, np.nan)
    )
    highs = (
        available[high_col].to_numpy(dtype=float)
        if high_col in available.columns
        else np.full_like(centers, np.nan)
    )

    left_err = np.where(np.isfinite(lows), centers - lows, 0.0)
    right_err = np.where(np.isfinite(highs), highs - centers, 0.0)

    ax.axvline(0, color="#555555", linewidth=1.0, linestyle=":")
    ax.errorbar(
        centers,
        y,
        xerr=np.vstack([left_err, right_err]),
        fmt="o",
        color=color,
        ecolor=color,
        elinewidth=1.4,
        capsize=3.0,
        markersize=6.0,
        zorder=3,
    )
    ax.set_yticks(y)
    ax.set_yticklabels(available["label"])
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.grid(axis="x")
    ax.margins(y=0.18)
    style_axes(ax)


def build_heatmap_matrix(
    paper_per_domain: pd.DataFrame, per_domain_breakdown: pd.DataFrame
) -> tuple[pd.DataFrame, str, str]:
    panel_required = ["level_type", "domain", "subject_model", "method", "risk"]
    if all(column in paper_per_domain.columns for column in panel_required):
        panel = paper_per_domain[
            paper_per_domain["level_type"].astype(str).eq("panel_model")
            & paper_per_domain["method"].isin(
                [
                    "fresh_matched_verifier_threshold",
                    "fresh_verifier_cost_aware_topk_p0p025",
                ]
            )
        ].copy()
        panel = to_numeric(panel, ["risk"])
        if not panel.empty:
            wide = (
                panel.pivot_table(
                    index=["subject_model", "domain"],
                    columns="method",
                    values="risk",
                    aggfunc="mean",
                )
                .reset_index()
            )
            threshold = "fresh_matched_verifier_threshold"
            topk = "fresh_verifier_cost_aware_topk_p0p025"
            if threshold in wide.columns and topk in wide.columns:
                wide["risk_gap"] = wide[threshold] - wide[topk]
                matrix = wide.pivot_table(
                    index="subject_model",
                    columns="domain",
                    values="risk_gap",
                    aggfunc="mean",
                )
                if not matrix.empty:
                    matrix = matrix.reindex(
                        index=ordered_models(matrix.index.to_series()),
                        columns=ordered_panels(matrix.columns.to_series()),
                    )
                    return (
                        matrix,
                        "Risk gap: threshold minus cost-aware top-k",
                        "Evaluation panel",
                    )

    fallback_required = [
        "level_type",
        "subject_model",
        "comparison_method",
        "risk_delta_vs_confirmed",
    ]
    if all(column in per_domain_breakdown.columns for column in fallback_required):
        summary = per_domain_breakdown[
            per_domain_breakdown["level_type"].astype(str).eq("subject_model_summary")
        ].copy()
        summary = to_numeric(summary, ["risk_delta_vs_confirmed"])
        if not summary.empty:
            summary["policy_advantage"] = -summary["risk_delta_vs_confirmed"]
            matrix = summary.pivot_table(
                index="subject_model",
                columns="comparison_method",
                values="policy_advantage",
                aggfunc="mean",
            )
            if not matrix.empty:
                ordered_columns = [
                    method for method in METHOD_ORDER[1:] if method in matrix.columns
                ] + [col for col in matrix.columns if col not in METHOD_ORDER[1:]]
                matrix = matrix.reindex(
                    index=ordered_models(matrix.index.to_series()),
                    columns=ordered_columns,
                )
                matrix.columns = [shorten_method(col) for col in matrix.columns]
                return (
                    matrix,
                    "Policy risk advantage over baselines",
                    "Comparator",
                )

    raise ValueError("Unable to construct a diagnostic heatmap from available artifacts.")


def plot_protocol_sensitivity(ax: plt.Axes, protocol_df: pd.DataFrame) -> None:
    require_columns(
        protocol_df,
        ["candidate_protocol", "candidate_method", "delta_risk", "delta_cost"],
        "protocol_sensitivity",
    )
    protocol_df = to_numeric(protocol_df.copy(), ["delta_risk", "delta_cost"])
    protocol_df = protocol_df.dropna(subset=["delta_risk", "delta_cost"]).copy()
    protocol_df["family"] = protocol_df["candidate_protocol"].map(protocol_family)

    family_colors = {
        "Locked current": "#1f5aa6",
        "Legacy": "#d97706",
        "Heuristic": "#2e8b57",
        "Stored replay": "#5b8def",
        "Prior replay": "#8c6bb1",
        "Other": "#6b7280",
    }

    for family, family_df in protocol_df.groupby("family", dropna=False):
        ax.scatter(
            family_df["delta_cost"],
            family_df["delta_risk"],
            s=46,
            alpha=0.88,
            color=family_colors.get(family, "#6b7280"),
            edgecolor="white",
            linewidth=0.45,
            label=family,
        )

    if not protocol_df.empty:
        protocol_df["annotation_score"] = (
            protocol_df["delta_risk"].abs() + 0.2 * protocol_df["delta_cost"].abs()
        )
        top_rows = protocol_df.nlargest(min(4, len(protocol_df)), "annotation_score")
        for _, row in top_rows.iterrows():
            label = shorten_method(str(row["candidate_method"]))
            ax.text(
                float(row["delta_cost"]) + 0.02,
                float(row["delta_risk"]) + 0.008,
                label,
                fontsize=8.0,
                color="#333333",
            )

    ax.axhline(0, color="#555555", linewidth=0.9, linestyle=":")
    ax.axvline(0, color="#555555", linewidth=0.9, linestyle=":")
    ax.set_title("Protocol sensitivity across replay variants")
    ax.set_xlabel("Delta normalized cost")
    ax.set_ylabel("Delta risk")
    ax.grid(True)
    ax.legend(loc="upper left", ncol=2, fontsize=8.2)
    style_axes(ax)


def plot_heatmap(
    ax: plt.Axes, matrix: pd.DataFrame, title: str, xlabel: str, cbar_label: str
) -> None:
    values = matrix.to_numpy(dtype=float)
    finite_values = values[np.isfinite(values)]
    if finite_values.size == 0:
        ax.text(0.5, 0.5, "No finite heatmap values", ha="center", va="center")
        ax.set_axis_off()
        return

    vmax = max(abs(float(finite_values.min())), abs(float(finite_values.max())), 1e-6)
    cmap = LinearSegmentedColormap.from_list(
        "orange_white_blue",
        ["#d97706", "#fffaf0", "#1f5aa6"],
    )
    im = ax.imshow(values, cmap=cmap, vmin=-vmax, vmax=vmax, aspect="equal")
    ax.set_box_aspect(max(0.7, matrix.shape[0] / max(matrix.shape[1], 1)))

    ax.set_xticks(np.arange(matrix.shape[1]))
    ax.set_xticklabels([str(col) for col in matrix.columns], rotation=22, ha="right")
    ax.set_yticks(np.arange(matrix.shape[0]))
    ax.set_yticklabels([str(idx) for idx in matrix.index])
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel("Subject model")

    for i in range(matrix.shape[0]):
        for j in range(matrix.shape[1]):
            value = values[i, j]
            if np.isfinite(value):
                text_color = "white" if abs(value) > 0.55 * vmax else "#222222"
                ax.text(
                    j,
                    i,
                    f"{value:.2f}",
                    ha="center",
                    va="center",
                    fontsize=8.3,
                    color=text_color,
                )

    cbar = plt.colorbar(im, ax=ax, fraction=0.05, pad=0.03, shrink=0.92)
    cbar.ax.set_ylabel(cbar_label, rotation=90, labelpad=8)
    style_axes(ax)


def plot_diagnostics_figure(
    ablation: pd.DataFrame,
    protocol_df: pd.DataFrame,
    paper_per_domain: pd.DataFrame,
    per_domain_breakdown: pd.DataFrame,
    mechanism_policy: pd.DataFrame,
    mechanism_overlap: pd.DataFrame,
    action_distribution: pd.DataFrame,
    domain_frontier: pd.DataFrame,
    out_path: Path,
) -> None:
    _ = (ablation, protocol_df, paper_per_domain, per_domain_breakdown)
    fig, axes = plt.subplots(2, 2, figsize=(18.4, 13.4), constrained_layout=False)

    policy_order = [
        "confirmed_p0p0250_d0p0000",
        "fresh_matched_verifier_threshold",
        "fresh_verifier_cost_aware_topk_p0p025",
        "fresh_confidence_topk_matched_count",
        "same_selector_raw_verifier_topk_matched_count",
        "same_selector_policy_score_topk_matched_count",
    ]
    policy_frame = mechanism_policy[
        mechanism_policy["policy"].astype(str).isin(policy_order)
    ].copy()
    policy_frame["policy"] = pd.Categorical(
        policy_frame["policy"], categories=policy_order, ordered=True
    )
    policy_frame = policy_frame.sort_values("policy")
    x = np.arange(len(policy_frame))
    correct = policy_frame["accepted_correct"].to_numpy(dtype=float)
    errors = policy_frame["accepted_errors"].to_numpy(dtype=float)
    axes[0, 0].bar(x, correct, color="#4f8cc9", label="Correct accepted")
    axes[0, 0].bar(x, errors, bottom=correct, color="#c44e52", label="Wrong accepted")
    axes[0, 0].set_xticks(x)
    axes[0, 0].set_xticklabels(
        [compact_method(str(v)) for v in policy_frame["policy"]],
        rotation=0,
        ha="center",
    )
    axes[0, 0].set_ylabel("Accepted answers")
    axes[0, 0].set_title("Accepted-set composition across stored policies")
    axes[0, 0].grid(axis="y")
    composition_handles, composition_labels = axes[0, 0].get_legend_handles_labels()
    axes[0, 0].legend().remove()
    style_axes(axes[0, 0])

    overlap = mechanism_overlap[
        mechanism_overlap["baseline"].astype(str).isin(
            [
                "fresh_matched_verifier_threshold",
                "fresh_verifier_cost_aware_topk_p0p025",
            ]
        )
    ].copy()
    overlap_labels = [compact_method(str(v)) for v in overlap["baseline"]]
    y = np.arange(len(overlap))
    left = np.zeros(len(overlap))
    overlap_specs = [
        ("both_accept", "Shared accepts", "#7f7f7f"),
        ("policy_only_correct", "Policy-only correct", "#4f8cc9"),
        ("policy_only_wrong", "Policy-only wrong", "#d98c4a"),
        ("baseline_only_correct", "Baseline-only correct", "#8fbf7f"),
        ("baseline_only_wrong", "Baseline-only wrong", "#c44e52"),
    ]
    for column, label, color in overlap_specs:
        values = overlap[column].to_numpy(dtype=float)
        axes[0, 1].barh(y, values, left=left, color=color, label=label)
        left += values
    axes[0, 1].set_yticks(y)
    axes[0, 1].set_yticklabels(overlap_labels)
    axes[0, 1].set_xlabel("Items out of 540")
    axes[0, 1].set_title("Accepted-set exchange against baselines")
    exchange_handles, exchange_labels = axes[0, 1].get_legend_handles_labels()
    axes[0, 1].legend().remove()
    axes[0, 1].grid(axis="x")
    style_axes(axes[0, 1])

    action_frame = action_distribution[
        action_distribution["policy"].astype(str).isin(
            [
                "confirmed_p0p0250_d0p0000",
                "fresh_matched_verifier_threshold",
                "fresh_verifier_cost_aware_topk_p0p025",
            ]
        )
        & ~action_distribution["action"].astype(str).eq("abstain")
    ].copy()
    action_names = {
        "deliberate_verified": "delib.",
        "direct_verified": "direct",
        "self_consistency_verified": "self-cons.",
    }
    action_frame["label"] = (
        action_frame["policy"].astype(str).map(compact_method)
        + "\n"
        + action_frame["action"].astype(str).map(action_names).fillna(
            action_frame["action"].astype(str)
        )
    )
    x = np.arange(len(action_frame))
    axes[1, 0].bar(
        x,
        action_frame["accepted_count"].to_numpy(dtype=float),
        color="#4f8cc9",
        label="Accepted",
    )
    axes[1, 0].bar(
        x,
        action_frame["accepted_errors"].to_numpy(dtype=float),
        color="#c44e52",
        label="Errors",
    )
    axes[1, 0].set_xticks(x)
    axes[1, 0].set_xticklabels(action_frame["label"], rotation=0, ha="center")
    axes[1, 0].set_ylabel("Accepted answers")
    axes[1, 0].set_title("Accepted actions and errors")
    axes[1, 0].legend().remove()
    axes[1, 0].grid(axis="y")
    style_axes(axes[1, 0])

    frontier = domain_frontier[
        domain_frontier["group"].astype(str).isin(["overall", "math", "factual", "code"])
        & domain_frontier["selector"].astype(str).eq("raw_verifier")
        & domain_frontier["risk"].notna()
    ].copy()
    frontier_colors = {
        "overall": "#222222",
        "math": "#c44e52",
        "factual": "#4f8cc9",
        "code": "#2e8b57",
    }
    for group, group_frame in frontier.groupby("group", sort=False):
        group_frame = group_frame.sort_values("coverage")
        axes[1, 1].plot(
            group_frame["coverage"],
            group_frame["risk"],
            marker="o",
            markersize=4.0,
            linewidth=1.8,
            color=frontier_colors.get(str(group), "#777777"),
            label=str(group),
        )
    axes[1, 1].set_title("Risk-coverage frontier by task family")
    axes[1, 1].set_xlabel("Coverage")
    axes[1, 1].set_ylabel("Accepted-answer risk")
    axes[1, 1].xaxis.set_major_formatter(PercentFormatter(1.0))
    axes[1, 1].yaxis.set_major_formatter(PercentFormatter(1.0))
    axes[1, 1].grid(True)
    axes[1, 1].legend(loc="upper right")
    style_axes(axes[1, 1])

    fig.subplots_adjust(left=0.07, right=0.98, top=0.94, bottom=0.14, hspace=0.34, wspace=0.24)
    fig.legend(
        composition_handles,
        composition_labels,
        loc="lower left",
        bbox_to_anchor=(0.10, 0.045),
        ncol=2,
        frameon=False,
        title="Composition/action colors",
    )
    fig.legend(
        exchange_handles,
        exchange_labels,
        loc="lower center",
        bbox_to_anchor=(0.62, 0.045),
        ncol=5,
        frameon=False,
        title="Accepted-set exchange colors",
    )

    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def main() -> None:
    configure_style()
    figures_dir.mkdir(parents=True, exist_ok=True)

    reconciled = load_csv(ARTIFACTS["reconciled_metrics"])
    headline = load_csv(ARTIFACTS["headline_reconciled"])
    ablation = load_csv(ARTIFACTS["baseline_ablation"])
    protocol_df = load_csv(ARTIFACTS["protocol_sensitivity"])
    paper_per_domain = load_csv(ARTIFACTS["paper_per_domain_model"])
    per_domain_breakdown = load_csv(ARTIFACTS["per_domain_model_breakdown"])
    fresh_stratified = load_csv(ARTIFACTS["fresh_stratified"])
    mechanism_policy = load_csv(ARTIFACTS["mechanism_policy_metrics"])
    mechanism_overlap = load_csv(ARTIFACTS["mechanism_overlap"])
    action_distribution = load_csv(ARTIFACTS["mechanism_action_distribution"])
    domain_frontier = load_csv(ARTIFACTS["domain_frontier"])
    _ = load_json(ARTIFACTS["claim_summary"])

    numeric_candidates = [
        "coverage",
        "risk",
        "cost",
        "accepted_count",
        "accepted_errors",
        "accepted_correct",
        "n_items",
        "delta_risk",
        "delta_cost",
        "risk_delta_policy_minus_comparison",
        "risk_delta_ci95_low",
        "risk_delta_ci95_high",
        "cost_delta_policy_minus_comparison",
        "cost_delta_ci95_low",
        "cost_delta_ci95_high",
        "risk_delta_vs_confirmed",
        "cost_delta_vs_confirmed",
    ]
    reconciled = to_numeric(reconciled, numeric_candidates)
    headline = to_numeric(
        headline,
        [
            "n_items",
            "policy_coverage",
            "policy_risk",
            "policy_cost",
            "baseline_coverage",
            "baseline_risk",
            "baseline_cost",
            "risk_delta_policy_minus_baseline",
            "cost_delta_policy_minus_baseline",
        ],
    )
    ablation = to_numeric(ablation, numeric_candidates)
    protocol_df = to_numeric(protocol_df, numeric_candidates)
    paper_per_domain = to_numeric(paper_per_domain, numeric_candidates)
    per_domain_breakdown = to_numeric(per_domain_breakdown, numeric_candidates)
    fresh_stratified = to_numeric(fresh_stratified, numeric_candidates)
    mechanism_policy = to_numeric(mechanism_policy, numeric_candidates)
    mechanism_overlap = to_numeric(mechanism_overlap, numeric_candidates)
    action_distribution = to_numeric(action_distribution, numeric_candidates)
    domain_frontier = to_numeric(domain_frontier, numeric_candidates)

    _ = build_overall_frame(reconciled, headline)
    _ = build_model_frame(reconciled, per_domain_breakdown)

    quality_path = figures_dir / "quality_by_task.png"
    diagnostics_path = figures_dir / "mechanism_diagnostics.png"

    plot_main_figure(fresh_stratified, quality_path)
    plot_diagnostics_figure(
        ablation,
        protocol_df,
        paper_per_domain,
        per_domain_breakdown,
        mechanism_policy,
        mechanism_overlap,
        action_distribution,
        domain_frontier,
        diagnostics_path,
    )

    print(f"Saved {quality_path}")
    print(f"Saved {diagnostics_path}")


if __name__ == "__main__":
    main()
