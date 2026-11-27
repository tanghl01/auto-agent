from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Iterable

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"

ARTIFACTS = {
    "results": project_root / "exp/revrun_20260514_224925_r01_task_03/results.json",
    "results_summary": project_root / "exp/revrun_20260514_224925_r01_task_03/results_summary.json",
    "claim_discipline_summary": project_root / "exp/revrun_20260514_224925_r01_task_03/claim_discipline_summary.csv",
    "incident_taxonomy_evidence": project_root / "exp/revrun_20260514_224925_r01_task_03/table_incident_taxonomy_evidence.csv",
    "uncertainty_accounting": project_root / "exp/revrun_20260514_224925_r01_task_03/table_uncertainty_and_accounting.csv",
    "baseline_comparison": project_root / "exp/revrun_20260514_224925_r01_task_02/baseline_comparison.csv",
    "baseline_metrics": project_root / "exp/revrun_20260514_224925_r01_task_02/baseline_metrics.json",
    "confusion_matrices": project_root / "exp/revrun_20260514_224925_r01_task_02/confusion_matrices.csv",
}

FIGURE_1_PATH = figures_dir / "quality_by_task.png"
FIGURE_2_PATH = figures_dir / "mechanism_diagnostics.png"

EXPORT_DPI = 320

PALETTE = {
    "blue_dark": "#1f4e79",
    "blue": "#4c78a8",
    "blue_light": "#9ecae9",
    "green_dark": "#2a6f55",
    "green": "#59a14f",
    "green_light": "#a8ddb5",
    "orange_dark": "#b85c00",
    "orange": "#f28e2b",
    "orange_light": "#fdd0a2",
    "gray_dark": "#4d4d4d",
    "gray": "#8f8f8f",
    "gray_light": "#d9d9d9",
}


def apply_publication_style() -> None:
    mpl.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["DejaVu Serif", "Times New Roman", "Times"],
            "mathtext.fontset": "dejavuserif",
            "axes.titlesize": 12.2,
            "axes.labelsize": 10.8,
            "xtick.labelsize": 9.2,
            "ytick.labelsize": 9.2,
            "legend.fontsize": 9.0,
            "figure.titlesize": 13.0,
            "axes.linewidth": 0.85,
            "xtick.major.width": 0.8,
            "ytick.major.width": 0.8,
            "xtick.minor.width": 0.6,
            "ytick.minor.width": 0.6,
            "xtick.major.size": 4.0,
            "ytick.major.size": 4.0,
            "grid.linewidth": 0.55,
            "grid.alpha": 0.24,
            "savefig.facecolor": "white",
            "savefig.bbox": None,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "figure.constrained_layout.use": True,
        }
    )


def ensure_exists(path: Path) -> Path:
    if not path.exists():
        raise FileNotFoundError(f"Required artifact not found: {path}")
    return path


def load_json(path: Path) -> dict:
    with ensure_exists(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(ensure_exists(path))


def require_columns(df: pd.DataFrame, required: list[str], name: str) -> None:
    missing = [column for column in required if column not in df.columns]
    if missing:
        raise ValueError(f"{name} is missing required columns: {missing}")


def pick_existing_column(df: pd.DataFrame, preferred: list[str], *, required: bool = True) -> str | None:
    for column in preferred:
        if column in df.columns:
            return column
    if required:
        raise ValueError(f"None of the preferred columns are available: {preferred}")
    return None


def prettify_label(value: object) -> str:
    if pd.isna(value):
        return "Missing"
    text = str(value).strip()
    if not text:
        return "Missing"

    replacements = {
        "archive_state_unavailable": "Archive-state unavailable",
        "replay_assertion_or_execution_failure": "Assertion or execution failure",
        "replay_test_not_implemented": "Replay test not implemented",
        "flash_loan_governance": "Flash-loan governance",
        "flash_loan": "Flash loan",
        "oracle_manipulation": "Oracle manipulation",
        "logic_bug": "Logic bug",
        "contract_bug": "Contract bug",
        "exploit_anchor_recheck": "Exploit-anchor recheck",
        "archive_provider_acquisition": "Archive-provider acquisition",
        "out_of_scope": "Out of scope",
        "replay_harness_repair": "Replay-harness repair",
        "verified_replay": "Verified replay",
        "implemented_execution_failure": "Implemented execution failure",
        "not_implemented_replay_logic": "Replay logic not implemented",
        "not_implemented_non_evm_harness": "Non-EVM harness boundary",
        "multi_evm": "Multi-EVM",
        "none": "None",
        "overall": "Overall",
    }
    if text in replacements:
        return replacements[text]

    normalized = text.replace("_", " ").replace("-", " ")
    normalized = " ".join(normalized.split())
    titled = normalized.title()
    titled = titled.replace("Evm", "EVM").replace("Dao", "DAO")
    titled = titled.replace("Sx", "sx")
    return titled


def wrap_label(value: object, width: int = 18) -> str:
    text = prettify_label(value)
    words = text.split()
    lines: list[str] = []
    current: list[str] = []
    length = 0
    for word in words:
        add_len = len(word) if not current else len(word) + 1
        if current and length + add_len > width:
            lines.append(" ".join(current))
            current = [word]
            length = len(word)
        else:
            current.append(word)
            length += add_len
    if current:
        lines.append(" ".join(current))
    return "\n".join(lines) if lines else text


def parse_pct(value: object) -> float:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return float("nan")
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return float("nan")
    return float(text.replace("%", "").strip())


def parse_ci95(text: object) -> tuple[float, float]:
    if text is None or (isinstance(text, float) and math.isnan(text)):
        return (float("nan"), float("nan"))
    matches = re.findall(r"[-+]?\d+(?:\.\d+)?", str(text))
    if len(matches) < 2:
        return (float("nan"), float("nan"))
    return (float(matches[0]), float(matches[1]))


def count_from_fraction(text: object) -> int | None:
    if text is None or (isinstance(text, float) and math.isnan(text)):
        return None
    match = re.match(r"\s*(\d+)\s*/\s*(\d+)\s*", str(text))
    if not match:
        return None
    return int(match.group(1))


def percent_to_text(value: float) -> str:
    return f"{value:.1f}%"


def save_figure(fig: plt.Figure, path: Path) -> None:
    fig.savefig(path, dpi=EXPORT_DPI, facecolor="white")
    plt.close(fig)


def annotate_hbars(ax: plt.Axes, bars: Iterable, values: list[str], dx: float = 1.1) -> None:
    for bar, label in zip(bars, values):
        x = float(bar.get_width())
        y = bar.get_y() + bar.get_height() / 2
        ax.text(
            x + dx,
            y,
            label,
            va="center",
            ha="left",
            fontsize=8.5,
            color=PALETTE["gray_dark"],
            clip_on=False,
        )


def annotate_vbars(ax: plt.Axes, bars: Iterable, labels: list[str], dy: float = 2.0) -> None:
    for bar, label in zip(bars, labels):
        x = bar.get_x() + bar.get_width() / 2
        y = float(bar.get_height())
        ax.text(
            x,
            y + dy,
            label,
            va="bottom",
            ha="center",
            fontsize=8.3,
            color=PALETTE["gray_dark"],
            clip_on=False,
        )


def draw_heatmap(
    ax: plt.Axes,
    matrix: pd.DataFrame,
    cmap: mpl.colors.Colormap,
    title: str,
    xlabel: str,
    ylabel: str,
    *,
    fmt: str = "{:.0f}",
    center: float | None = None,
) -> None:
    values = matrix.to_numpy(dtype=float)
    if center is None:
        im = ax.imshow(values, cmap=cmap, interpolation="nearest", aspect="equal")
    else:
        vmax = float(np.nanmax(np.abs(values))) if values.size else 1.0
        vmax = max(vmax, 1.0)
        norm = mpl.colors.TwoSlopeNorm(vmin=-vmax, vcenter=center, vmax=vmax)
        im = ax.imshow(values, cmap=cmap, norm=norm, interpolation="nearest", aspect="equal")

    n_rows = max(matrix.shape[0], 1)
    n_cols = max(matrix.shape[1], 1)
    ax.set_box_aspect(n_rows / n_cols)
    ax.set_title(title, pad=10)
    ax.set_xlabel(xlabel, labelpad=8)
    ax.set_ylabel(ylabel, labelpad=8)
    ax.set_xticks(range(matrix.shape[1]))
    ax.set_xticklabels([wrap_label(col, 14) for col in matrix.columns], rotation=0, ha="center")
    ax.set_yticks(range(matrix.shape[0]))
    ax.set_yticklabels([wrap_label(idx, 16) for idx in matrix.index])

    vmax_text = float(np.nanmax(np.abs(values))) if values.size else 0.0
    threshold = vmax_text * 0.45 if vmax_text > 0 else 0.0
    for i in range(matrix.shape[0]):
        for j in range(matrix.shape[1]):
            value = float(matrix.iat[i, j])
            color = "white" if abs(value) >= threshold and vmax_text > 0 else PALETTE["gray_dark"]
            ax.text(j, i, fmt.format(value), ha="center", va="center", fontsize=8.4, color=color)

    cbar = plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04, shrink=0.92)
    cbar.ax.tick_params(labelsize=8.1)
    cbar.outline.set_linewidth(0.6)


def build_accounting_dataframe(results: dict, uncertainty_df: pd.DataFrame) -> pd.DataFrame:
    require_columns(
        uncertainty_df,
        ["metric_name", "estimate_n_over_n", "point_estimate_pct", "ci95_pct"],
        "table_uncertainty_and_accounting.csv",
    )

    specs = [
        ("implemented_replay_logic_rate", "Implemented replay logic", PALETTE["blue"]),
        ("verified_replay_rate", "Fork-verified replay", PALETTE["green"]),
        ("missing_test_rate", "Missing replay test", PALETTE["orange"]),
        ("archive_blocked_rate", "Archive-state blocked", PALETTE["blue_light"]),
        ("execution_failure_rate", "Execution or assertion failure", PALETTE["orange_dark"]),
    ]

    key_numbers = results.get("key_numbers", {})
    rows: list[dict] = []
    for metric_name, label, color in specs:
        row = uncertainty_df.loc[uncertainty_df["metric_name"] == metric_name]
        low = high = point = float("nan")
        numerator = None
        if not row.empty:
            record = row.iloc[0]
            point = parse_pct(record.get("point_estimate_pct"))
            low, high = parse_ci95(record.get("ci95_pct"))
            numerator = count_from_fraction(record.get("estimate_n_over_n"))
        if math.isnan(point):
            raw_value = key_numbers.get(metric_name)
            if raw_value is not None:
                point = float(raw_value) * 100.0
        ci_key = metric_name.replace("_rate", "_ci95")
        if (math.isnan(low) or math.isnan(high)) and isinstance(key_numbers.get(ci_key), dict):
            low = 100.0 * float(key_numbers[ci_key].get("low", float("nan")))
            high = 100.0 * float(key_numbers[ci_key].get("high", float("nan")))
        rows.append(
            {
                "metric_name": metric_name,
                "label": label,
                "point": point,
                "low": low,
                "high": high,
                "numerator": numerator,
                "color": color,
            }
        )

    return pd.DataFrame(rows)


def build_quality_dataframe(baseline_metrics: dict) -> pd.DataFrame:
    specs = [
        ("accuracy", "Accuracy"),
        ("balanced_accuracy", "Balanced accuracy"),
        ("macro_f1", "Macro-F1"),
    ]
    models = [
        ("coarse_baseline", "Coarse baseline", PALETTE["orange"]),
        ("taxonomy", "Taxonomy-guided", PALETTE["green"]),
    ]
    rows: list[dict] = []
    bootstrap = baseline_metrics.get("bootstrap_confidence_intervals", {})

    for metric_key, metric_label in specs:
        for model_key, model_label, color in models:
            point = float(baseline_metrics.get(model_key, {}).get(metric_key, float("nan"))) * 100.0
            low = high = float("nan")
            boot = bootstrap.get(model_key, {}).get(metric_key, {})
            if boot:
                low = float(boot.get("low", float("nan"))) * 100.0
                high = float(boot.get("high", float("nan"))) * 100.0
            rows.append(
                {
                    "metric": metric_key,
                    "metric_label": metric_label,
                    "model": model_key,
                    "model_label": model_label,
                    "point": point,
                    "low": low,
                    "high": high,
                    "color": color,
                }
            )
    return pd.DataFrame(rows)


def build_chain_status_matrix(evidence_df: pd.DataFrame) -> pd.DataFrame:
    require_columns(evidence_df, ["chain"], "table_incident_taxonomy_evidence.csv")
    status_col = pick_existing_column(evidence_df, ["replay_status", "coarse_status"])
    matrix = (
        evidence_df.assign(
            chain_display=evidence_df["chain"].map(prettify_label),
            status_display=evidence_df[status_col].map(prettify_label),
        )
        .pivot_table(
            index="chain_display",
            columns="status_display",
            values=status_col,
            aggfunc="count",
            fill_value=0,
        )
        .sort_index()
    )
    preferred_columns = [
        "Verified",
        "Failed",
        "No Test",
        "Implemented Execution Failure",
        "Verified Replay",
        "Replay Logic Not Implemented",
        "Non-EVM Harness Boundary",
    ]
    existing = [col for col in preferred_columns if col in matrix.columns]
    remaining = [col for col in matrix.columns if col not in existing]
    return matrix.reindex(columns=existing + remaining)


def build_confusion_shift_matrix(confusion_df: pd.DataFrame) -> pd.DataFrame:
    require_columns(
        confusion_df,
        ["model", "actual_action", "predicted_action", "count"],
        "confusion_matrices.csv",
    )

    def pivot_for(model_name: str) -> pd.DataFrame:
        subset = confusion_df.loc[confusion_df["model"] == model_name]
        if subset.empty:
            return pd.DataFrame()
        return subset.pivot_table(
            index="actual_action",
            columns="predicted_action",
            values="count",
            aggfunc="sum",
            fill_value=0,
        )

    taxonomy = pivot_for("taxonomy")
    baseline = pivot_for("coarse_baseline")

    if taxonomy.empty and baseline.empty:
        raise ValueError("confusion_matrices.csv contains no usable model rows.")
    if taxonomy.empty:
        matrix = baseline
    elif baseline.empty:
        matrix = taxonomy
    else:
        all_rows = sorted(set(taxonomy.index).union(baseline.index))
        all_cols = sorted(set(taxonomy.columns).union(baseline.columns))
        taxonomy = taxonomy.reindex(index=all_rows, columns=all_cols, fill_value=0)
        baseline = baseline.reindex(index=all_rows, columns=all_cols, fill_value=0)
        matrix = taxonomy - baseline

    matrix.index = [prettify_label(idx) for idx in matrix.index]
    matrix.columns = [prettify_label(col) for col in matrix.columns]
    return matrix


def build_utility_breakdown(results: dict, baseline_comparison_df: pd.DataFrame) -> pd.DataFrame:
    utility = results.get("utility_breakdown", [])
    if utility:
        df = pd.DataFrame(utility)
        required = ["group", "taxonomy_rate", "baseline_rate", "n"]
        if all(column in df.columns for column in required):
            df = df.copy()
            df["group_label"] = df["group"].map(prettify_label)
            df["taxonomy_pct"] = df["taxonomy_rate"].astype(float) * 100.0
            df["baseline_pct"] = df["baseline_rate"].astype(float) * 100.0
            return df

    require_columns(
        baseline_comparison_df,
        ["gold_next_action", "taxonomy_correct", "coarse_baseline_correct"],
        "baseline_comparison.csv",
    )
    grouped = (
        baseline_comparison_df.groupby("gold_next_action", dropna=False)
        .agg(
            taxonomy_rate=("taxonomy_correct", lambda s: pd.Series(s).astype(str).str.lower().eq("true").mean()),
            baseline_rate=("coarse_baseline_correct", lambda s: pd.Series(s).astype(str).str.lower().eq("true").mean()),
            n=("gold_next_action", "size"),
        )
        .reset_index()
        .rename(columns={"gold_next_action": "group"})
    )
    overall = pd.DataFrame(
        [
            {
                "group": "overall",
                "taxonomy_rate": grouped["taxonomy_rate"].mean() if not grouped.empty else float("nan"),
                "baseline_rate": grouped["baseline_rate"].mean() if not grouped.empty else float("nan"),
                "n": int(grouped["n"].sum()) if not grouped.empty else 0,
            }
        ]
    )
    df = pd.concat([overall, grouped], ignore_index=True)
    df["group_label"] = df["group"].map(prettify_label)
    df["taxonomy_pct"] = df["taxonomy_rate"].astype(float) * 100.0
    df["baseline_pct"] = df["baseline_rate"].astype(float) * 100.0
    return df


def build_taxonomy_distribution(results: dict, evidence_df: pd.DataFrame) -> pd.Series:
    mapping = results.get("taxonomy_distribution", {})
    if mapping:
        series = pd.Series(mapping, dtype="int64")
    else:
        taxonomy_col = pick_existing_column(
            evidence_df,
            ["taxonomy_label", "final_taxonomy_label", "raw_attack_method"],
        )
        series = evidence_df[taxonomy_col].value_counts(dropna=False)
    series.index = [prettify_label(idx) for idx in series.index]
    return series.sort_values(ascending=True)


def build_blocker_distribution(results: dict, evidence_df: pd.DataFrame) -> pd.Series:
    mapping = results.get("blocker_distribution", {})
    if mapping:
        series = pd.Series(mapping, dtype="int64")
    else:
        blocker_col = pick_existing_column(evidence_df, ["blocker", "replay_status", "coarse_status"])
        series = evidence_df[blocker_col].fillna("none").value_counts(dropna=False)
    series.index = [prettify_label(idx) for idx in series.index]
    return series.sort_values(ascending=True)


def plot_quality_by_task(accounting_df: pd.DataFrame, quality_df: pd.DataFrame, n_incidents: int, output_path: Path) -> None:
    fig = plt.figure(figsize=(16.6, 8.8), constrained_layout=True)
    fig.set_constrained_layout_pads(w_pad=0.06, h_pad=0.08, wspace=0.08, hspace=0.06)
    gs = fig.add_gridspec(1, 2, width_ratios=[1.18, 1.0])

    ax_left = fig.add_subplot(gs[0, 0])
    ax_right = fig.add_subplot(gs[0, 1])

    ordered = accounting_df.iloc[::-1].reset_index(drop=True)
    y_pos = np.arange(len(ordered))
    bars = ax_left.barh(
        y_pos,
        ordered["point"],
        color=ordered["color"],
        edgecolor="white",
        linewidth=0.8,
        height=0.68,
    )

    low_err = np.where(np.isfinite(ordered["low"]), ordered["point"] - ordered["low"], 0.0)
    high_err = np.where(np.isfinite(ordered["high"]), ordered["high"] - ordered["point"], 0.0)
    mask = np.isfinite(ordered["low"]) & np.isfinite(ordered["high"])
    if mask.any():
        ax_left.errorbar(
            ordered.loc[mask, "point"],
            y_pos[mask],
            xerr=np.vstack([low_err[mask], high_err[mask]]),
            fmt="none",
            ecolor=PALETTE["gray_dark"],
            elinewidth=1.0,
            capsize=3.0,
            zorder=3,
        )

    labels = []
    for _, row in ordered.iterrows():
        count_text = f"{int(row['numerator'])}/{n_incidents}" if pd.notna(row["numerator"]) else ""
        pct_text = percent_to_text(float(row["point"])) if pd.notna(row["point"]) else "NA"
        labels.append(f"{count_text} ({pct_text})" if count_text else pct_text)

    ax_left.set_yticks(y_pos)
    ax_left.set_yticklabels(ordered["label"])
    ax_left.set_xlabel("Incidents (%)")
    ax_left.set_title("Replay accounting across the 12-incident audit", pad=12)
    ax_left.set_xlim(0, 118)
    ax_left.set_xticks(np.arange(0, 101, 20))
    ax_left.grid(axis="x", color=PALETTE["gray_light"])
    ax_left.set_axisbelow(True)
    annotate_hbars(ax_left, bars, labels, dx=1.4)

    metric_order = ["Accuracy", "Balanced accuracy", "Macro-F1"]
    x = np.arange(len(metric_order))
    width = 0.34
    model_order = ["Coarse baseline", "Taxonomy-guided"]

    for idx, model_label in enumerate(model_order):
        subset = quality_df.loc[quality_df["model_label"] == model_label].copy()
        subset["metric_label"] = pd.Categorical(subset["metric_label"], categories=metric_order, ordered=True)
        subset = subset.sort_values("metric_label")
        offsets = x + (idx - 0.5) * width

        lower = np.where(np.isfinite(subset["low"]), subset["point"] - subset["low"], 0.0)
        upper = np.where(np.isfinite(subset["high"]), subset["high"] - subset["point"], 0.0)
        yerr = None
        if np.isfinite(subset["low"]).any() and np.isfinite(subset["high"]).any():
            yerr = np.vstack([lower, upper])

        bars = ax_right.bar(
            offsets,
            subset["point"],
            width=width,
            label=model_label,
            color=subset["color"].iloc[0],
            edgecolor="white",
            linewidth=0.8,
            yerr=yerr,
            capsize=3.0 if yerr is not None else 0.0,
            error_kw={"elinewidth": 1.0, "ecolor": PALETTE["gray_dark"]},
        )
        annotate_vbars(ax_right, bars, [percent_to_text(v) for v in subset["point"].tolist()], dy=2.0)

    ax_right.set_xticks(x)
    ax_right.set_xticklabels(metric_order)
    ax_right.set_ylabel("Performance (%)")
    ax_right.set_ylim(0, 114)
    ax_right.set_yticks(np.arange(0, 101, 20))
    ax_right.set_title("Action-routing quality on the same incident set", pad=12)
    ax_right.grid(axis="y", color=PALETTE["gray_light"])
    ax_right.set_axisbelow(True)
    ax_right.legend(loc="upper left", frameon=False)

    save_figure(fig, output_path)


def plot_mechanism_diagnostics(
    taxonomy_series: pd.Series,
    blocker_series: pd.Series,
    chain_status_matrix: pd.DataFrame,
    utility_df: pd.DataFrame,
    confusion_shift: pd.DataFrame,
    output_path: Path,
) -> None:
    fig = plt.figure(figsize=(16.6, 12.4), constrained_layout=True)
    fig.set_constrained_layout_pads(w_pad=0.06, h_pad=0.08, wspace=0.08, hspace=0.10)
    gs = fig.add_gridspec(2, 2, width_ratios=[1.0, 1.08], height_ratios=[0.92, 1.08])

    ax_a = fig.add_subplot(gs[0, 0])
    ax_b = fig.add_subplot(gs[0, 1])
    ax_c = fig.add_subplot(gs[1, 0])
    ax_d = fig.add_subplot(gs[1, 1])

    bars_a = ax_a.barh(
        taxonomy_series.index,
        taxonomy_series.values,
        color=PALETTE["blue"],
        edgecolor="white",
        linewidth=0.8,
        height=0.7,
    )
    ax_a.set_title("Failure-taxonomy composition", pad=12)
    ax_a.set_xlabel("Incident count")
    ax_a.set_xlim(0, max(float(taxonomy_series.max()) + 1.8, 3.2))
    ax_a.grid(axis="x", color=PALETTE["gray_light"])
    ax_a.set_axisbelow(True)
    annotate_hbars(ax_a, bars_a, [f"{int(v)}" for v in taxonomy_series.values], dx=0.10)

    blocker_colors = []
    for label in blocker_series.index:
        lowered = label.lower()
        if "not implemented" in lowered:
            blocker_colors.append(PALETTE["orange"])
        elif "none" in lowered:
            blocker_colors.append(PALETTE["green"])
        elif "archive" in lowered:
            blocker_colors.append(PALETTE["blue_light"])
        else:
            blocker_colors.append(PALETTE["green_dark"])

    bars_b = ax_b.barh(
        blocker_series.index,
        blocker_series.values,
        color=blocker_colors,
        edgecolor="white",
        linewidth=0.8,
        height=0.7,
    )
    ax_b.set_title("Observed replay blockers", pad=12)
    ax_b.set_xlabel("Incident count")
    ax_b.set_xlim(0, max(float(blocker_series.max()) + 1.8, 3.2))
    ax_b.grid(axis="x", color=PALETTE["gray_light"])
    ax_b.set_axisbelow(True)
    annotate_hbars(ax_b, bars_b, [f"{int(v)}" for v in blocker_series.values], dx=0.10)

    heatmap_cmap = mpl.colors.LinearSegmentedColormap.from_list(
        "paper_blues",
        ["#f7fbff", PALETTE["blue_light"], PALETTE["blue_dark"]],
    )
    draw_heatmap(
        ax_c,
        chain_status_matrix,
        heatmap_cmap,
        "Replay outcome by chain family",
        "Replay outcome",
        "Chain",
        fmt="{:.0f}",
    )

    if not utility_df.empty:
        utility_df = utility_df.copy()
        preferred_group_order = [
            "Overall",
            "Archive-provider acquisition",
            "Exploit-anchor recheck",
            "Out of scope",
            "Replay-harness repair",
        ]
        utility_df["group_label"] = utility_df["group_label"].astype(str)
        present = [label for label in preferred_group_order if label in utility_df["group_label"].tolist()]
        remaining = [label for label in utility_df["group_label"].tolist() if label not in present]
        ordered_labels = present + remaining
        utility_df["group_label"] = pd.Categorical(
            utility_df["group_label"],
            categories=ordered_labels,
            ordered=True,
        )
        utility_df = utility_df.sort_values("group_label").reset_index(drop=True)

        y = np.arange(len(utility_df))
        ax_d.hlines(
            y=y,
            xmin=utility_df["baseline_pct"],
            xmax=utility_df["taxonomy_pct"],
            color=PALETTE["gray"],
            linewidth=1.4,
        )
        ax_d.scatter(utility_df["baseline_pct"], y, color=PALETTE["orange"], s=56, label="Coarse baseline", zorder=3)
        ax_d.scatter(utility_df["taxonomy_pct"], y, color=PALETTE["green"], s=56, label="Taxonomy-guided", zorder=3)

        for ypos, row in utility_df.iterrows():
            x_text = max(float(row["baseline_pct"]), float(row["taxonomy_pct"])) + 2.2
            ax_d.text(
                x_text,
                ypos,
                f"n={int(row['n'])}",
                va="center",
                ha="left",
                fontsize=8.2,
                color=PALETTE["gray_dark"],
                clip_on=False,
            )

        ax_d.set_yticks(y)
        ax_d.set_yticklabels([wrap_label(label, 20) for label in utility_df["group_label"].astype(str)])
        ax_d.set_xlim(0, 118)
        ax_d.set_xticks(np.arange(0, 101, 20))
        ax_d.set_xlabel("Correct recommendation rate (%)")
        ax_d.set_title("Routing accuracy by action group", pad=12)
        ax_d.grid(axis="x", color=PALETTE["gray_light"])
        ax_d.set_axisbelow(True)
        ax_d.legend(loc="lower right", frameon=False)
    else:
        diff_cmap = mpl.colors.LinearSegmentedColormap.from_list(
            "paper_diverging",
            [PALETTE["orange_dark"], "#fff7ec", PALETTE["blue_dark"]],
        )
        draw_heatmap(
            ax_d,
            confusion_shift,
            diff_cmap,
            "Action confusion shift (taxonomy minus baseline)",
            "Predicted action",
            "Gold action",
            fmt="{:+.0f}",
            center=0.0,
        )

    save_figure(fig, output_path)


def main() -> None:
    apply_publication_style()
    figures_dir.mkdir(parents=True, exist_ok=True)

    results = load_json(ARTIFACTS["results"])
    uncertainty_df = load_csv(ARTIFACTS["uncertainty_accounting"])
    evidence_df = load_csv(ARTIFACTS["incident_taxonomy_evidence"])
    baseline_comparison_df = load_csv(ARTIFACTS["baseline_comparison"])
    baseline_metrics = load_json(ARTIFACTS["baseline_metrics"])
    confusion_df = load_csv(ARTIFACTS["confusion_matrices"])

    accounting_df = build_accounting_dataframe(results, uncertainty_df)
    quality_df = build_quality_dataframe(baseline_metrics)
    taxonomy_series = build_taxonomy_distribution(results, evidence_df)
    blocker_series = build_blocker_distribution(results, evidence_df)
    chain_status_matrix = build_chain_status_matrix(evidence_df)
    utility_df = build_utility_breakdown(results, baseline_comparison_df)
    confusion_shift = build_confusion_shift_matrix(confusion_df)

    n_incidents = int(results.get("key_numbers", {}).get("n_incidents", baseline_metrics.get("n_incidents", 12)))

    plot_quality_by_task(accounting_df, quality_df, n_incidents, FIGURE_1_PATH)
    plot_mechanism_diagnostics(
        taxonomy_series,
        blocker_series,
        chain_status_matrix,
        utility_df,
        confusion_shift,
        FIGURE_2_PATH,
    )


if __name__ == "__main__":
    main()