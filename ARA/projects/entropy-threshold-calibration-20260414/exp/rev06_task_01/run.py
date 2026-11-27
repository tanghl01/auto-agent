#!/usr/bin/env python3
from __future__ import annotations

import json
import math
import traceback
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


METHOD_ORDER = [
    "naive_quantile",
    "wilson_lcb_70",
    "wilson_lcb_80",
    "wilson_lcb_90",
    "exact_cp_lcb_70",
    "exact_cp_lcb_80",
    "exact_cp_lcb_90",
    "dkw_lcb_70",
    "dkw_lcb_80",
    "dkw_lcb_90",
]
FOCUSED_METHODS_80 = ["naive_quantile", "wilson_lcb_80", "exact_cp_lcb_80", "dkw_lcb_80"]
LABEL_MAP = {
    "naive_quantile": "Naive",
    "wilson_lcb_70": "Wilson-LCB 70%",
    "wilson_lcb_80": "Wilson-LCB 80%",
    "wilson_lcb_90": "Wilson-LCB 90%",
    "exact_cp_lcb_70": "Exact/Beta-LCB 70%",
    "exact_cp_lcb_80": "Exact/Beta-LCB 80%",
    "exact_cp_lcb_90": "Exact/Beta-LCB 90%",
    "dkw_lcb_70": "DKW-LCB 70%",
    "dkw_lcb_80": "DKW-LCB 80%",
    "dkw_lcb_90": "DKW-LCB 90%",
}
SETTING_ORDER = [
    "Adult / Logistic Regression",
    "Adult / Random Forest",
    "Adult / HistGradientBoosting",
    "Default Credit / Logistic Regression",
    "Default Credit / Random Forest",
]


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def to_native(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): to_native(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_native(v) for v in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        numeric = float(value)
        if math.isnan(numeric) or math.isinf(numeric):
            return None
        return numeric
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if pd.isna(value):
        return None
    return value


def write_json(path: Path, payload: dict[str, Any]) -> None:
    ensure_dir(path.parent)
    path.write_text(json.dumps(to_native(payload), indent=2, sort_keys=True), encoding="utf-8")


def find_project_root(task_dir: Path) -> Path:
    for parent in [task_dir] + list(task_dir.parents):
        if (parent / "exp" / "rev05_task_01" / "results.json").exists():
            return parent
    raise FileNotFoundError("Could not derive project root from rev06_task_01 path.")


def wilson_interval(successes: int, total: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if total <= 0:
        return 0.0, 0.0
    phat = float(successes) / float(total)
    denom = 1.0 + (z * z) / float(total)
    center = phat + (z * z) / (2.0 * float(total))
    radius = z * math.sqrt((phat * (1.0 - phat) / float(total)) + ((z * z) / (4.0 * total * total)))
    lo = max(0.0, (center - radius) / denom)
    hi = min(1.0, (center + radius) / denom)
    return lo, hi


def mean_ci(values: pd.Series, z: float = 1.959963984540054) -> tuple[float, float, float]:
    arr = pd.to_numeric(values, errors="coerce").dropna().to_numpy(dtype=float)
    if len(arr) == 0:
        return 0.0, 0.0, 0.0
    mean = float(arr.mean())
    if len(arr) == 1:
        return mean, mean, mean
    se = float(arr.std(ddof=1) / math.sqrt(len(arr)))
    return mean, mean - z * se, mean + z * se


def format_ci(mean: float, lo: float, hi: float) -> str:
    return f"{mean:.3f} [{lo:.3f}, {hi:.3f}]"


def build_ci_table(ci_df: pd.DataFrame) -> str:
    lines = [
        "\\begin{table*}[t]",
        "\\centering",
        (
            "\\caption{Operating-point sweep with Monte Carlo uncertainty. Each row averages over five fixed-model "
            "tabular settings and four target coverages; each setting-target cell uses 400 repeated threshold-selection "
            "resamples, so each row aggregates 8{,}000 realized selections. The Exact/Beta rows use the lower "
            "$\\mathrm{Beta}(k,m+1-k)$ quantile, which is numerically identical to the exact Clopper--Pearson lower "
            "bound for the selected rank.}"
        ),
        "\\label{tab:rev06_operating_sweep}",
        "\\begin{adjustbox}{max width=\\textwidth}",
        "\\begin{tabular}{lccccc}",
        "\\hline",
        "Method & $n$ & Mean $P(\\hat{C}<\\kappa-0.05)$ [95\\% CI] & Mean $P(\\hat{C}>\\kappa+0.05)$ & Mean risk [95\\% CI] & Best undercov. / Best risk (of 4) \\\\",
        "\\hline",
    ]
    for _, row in ci_df.iterrows():
        latex_label = str(row["method_label"]).replace("%", "\\%")
        lines.append(
            f"{latex_label} & {int(row['subset_size'])} & {row['undercoverage_ci_text']} & "
            f"{row['mean_overcoverage_rate']:.3f} & {row['risk_ci_text']} & "
            f"{int(row['best_undercoverage_wins'])}/{int(row['best_risk_wins'])} \\\\"
        )
    lines.extend(
        [
            "\\hline",
            "\\end{tabular}",
            "\\end{adjustbox}",
            "\\end{table*}",
        ]
    )
    return "\n".join(lines) + "\n"


def annotate_heatmap(ax, matrix: np.ndarray, row_labels: list[str], col_labels: list[str], cmap: str, title: str) -> None:
    im = ax.imshow(matrix, aspect="auto", cmap=cmap)
    ax.set_xticks(range(len(col_labels)))
    ax.set_xticklabels(col_labels, rotation=20, ha="right")
    ax.set_yticks(range(len(row_labels)))
    ax.set_yticklabels(row_labels)
    ax.set_title(title, fontsize=11)
    for i in range(matrix.shape[0]):
        for j in range(matrix.shape[1]):
            value = matrix[i, j]
            color = "white" if value > float(np.nanmax(matrix)) * 0.55 else "black"
            ax.text(j, i, f"{value:.3f}", ha="center", va="center", fontsize=8, color=color)
    plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04)


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    project_root = find_project_root(task_dir)
    rev05_root = project_root / "exp" / "rev05_task_01"
    raw_csv = rev05_root / "outputs" / "operating_point_runs.csv"
    summary_csv = rev05_root / "outputs" / "tables" / "operating_point_summary.csv"
    ordering_csv = rev05_root / "outputs" / "tables" / "operating_point_ordering.csv"
    if not raw_csv.exists() or not summary_csv.exists() or not ordering_csv.exists():
        raise FileNotFoundError("rev05_task_01 outputs are required before running rev06_task_01.")

    outputs_dir = task_dir / "outputs"
    tables_dir = outputs_dir / "tables"
    figures_dir = outputs_dir / "figures"
    ensure_dir(tables_dir)
    ensure_dir(figures_dir)

    raw_df = pd.read_csv(raw_csv)
    summary_df = pd.read_csv(summary_csv)
    ordering_df = pd.read_csv(ordering_csv)

    raw_df["method_label"] = raw_df["method_key"].map(LABEL_MAP).fillna(raw_df["method_label"])
    summary_df["method_label"] = summary_df["method_key"].map(LABEL_MAP).fillna(summary_df["method_label"])
    ordering_df["method_label"] = ordering_df["method_key"].map(LABEL_MAP).fillna(ordering_df["method_label"])

    raw_df["undercoverage_event"] = raw_df["realized_coverage"] < (raw_df["target_coverage"] - 0.05)
    raw_df["overcoverage_event"] = raw_df["realized_coverage"] > np.minimum(1.0, raw_df["target_coverage"] + 0.05)

    ci_rows: list[dict[str, Any]] = []
    for (method_key, subset_size), group in raw_df.groupby(["method_key", "subset_size"], sort=False):
        wins = ordering_df[(ordering_df["method_key"] == method_key) & (ordering_df["subset_size"] == subset_size)].iloc[0]
        under_successes = int(group["undercoverage_event"].sum())
        total = int(len(group))
        under_mean = float(group["undercoverage_event"].mean())
        under_lo, under_hi = wilson_interval(under_successes, total)
        risk_mean, risk_lo, risk_hi = mean_ci(group["selective_risk"])
        ci_rows.append(
            {
                "method_key": method_key,
                "method_label": LABEL_MAP.get(method_key, str(method_key)),
                "subset_size": int(subset_size),
                "total_repeats": total,
                "undercoverage_successes": under_successes,
                "mean_undercoverage_rate": under_mean,
                "undercoverage_ci_lo": under_lo,
                "undercoverage_ci_hi": under_hi,
                "undercoverage_ci_text": format_ci(under_mean, under_lo, under_hi),
                "mean_overcoverage_rate": float(group["overcoverage_event"].mean()),
                "mean_selective_risk": risk_mean,
                "risk_ci_lo": risk_lo,
                "risk_ci_hi": risk_hi,
                "risk_ci_text": format_ci(risk_mean, risk_lo, risk_hi),
                "best_undercoverage_wins": int(wins["best_undercoverage_wins"]),
                "best_risk_wins": int(wins["best_risk_wins"]),
            }
        )

    ci_df = pd.DataFrame(ci_rows)
    ci_df["method_order"] = ci_df["method_key"].map({key: idx for idx, key in enumerate(METHOD_ORDER)})
    ci_df = ci_df.sort_values(["subset_size", "method_order", "method_label"]).reset_index(drop=True)

    ci_csv = tables_dir / "operating_point_ci_summary.csv"
    ci_df.drop(columns=["method_order"]).to_csv(ci_csv, index=False)

    table_text = build_ci_table(ci_df.drop(columns=["method_order"]))
    table_path = tables_dir / "operating_point_ci_table.tex"
    paper_table_path = project_root / "writing" / "paper" / "sections" / "rev06_operating_sweep_table.tex"
    table_path.write_text(table_text, encoding="utf-8")
    paper_table_path.write_text(table_text, encoding="utf-8")

    focus_df = summary_df[summary_df["method_key"].isin(FOCUSED_METHODS_80)].copy()
    focus_df = focus_df[np.isclose(focus_df["one_sided_confidence"], 0.80) | (focus_df["method_key"] == "naive_quantile")]
    heterogeneity_df = (
        focus_df.groupby(["setting_label", "subset_size", "method_key", "method_label"], as_index=False)
        .agg(
            mean_undercoverage_rate=("undercoverage_rate", "mean"),
            mean_selective_risk=("selective_risk_mean", "mean"),
            mean_overcoverage_rate=("overcoverage_rate", "mean"),
            repeats=("repeats", "sum"),
        )
    )
    heterogeneity_df["setting_order"] = heterogeneity_df["setting_label"].map(
        {label: idx for idx, label in enumerate(SETTING_ORDER)}
    )
    heterogeneity_df["method_order"] = heterogeneity_df["method_key"].map(
        {key: idx for idx, key in enumerate(FOCUSED_METHODS_80)}
    )
    heterogeneity_df = heterogeneity_df.sort_values(["subset_size", "setting_order", "method_order"]).reset_index(drop=True)

    heterogeneity_csv = tables_dir / "per_setting_heterogeneity.csv"
    heterogeneity_df.drop(columns=["setting_order", "method_order"]).to_csv(heterogeneity_csv, index=False)

    fig, axes = plt.subplots(2, 2, figsize=(12, 8), constrained_layout=True)
    method_labels = [LABEL_MAP[key] for key in FOCUSED_METHODS_80]
    for col_idx, subset_size in enumerate([50, 250]):
        subset_df = heterogeneity_df[heterogeneity_df["subset_size"] == subset_size]
        under_matrix = np.full((len(SETTING_ORDER), len(FOCUSED_METHODS_80)), np.nan, dtype=float)
        risk_matrix = np.full((len(SETTING_ORDER), len(FOCUSED_METHODS_80)), np.nan, dtype=float)
        for _, row in subset_df.iterrows():
            i = SETTING_ORDER.index(row["setting_label"])
            j = FOCUSED_METHODS_80.index(row["method_key"])
            under_matrix[i, j] = float(row["mean_undercoverage_rate"])
            risk_matrix[i, j] = float(row["mean_selective_risk"])
        annotate_heatmap(
            axes[0, col_idx],
            under_matrix,
            SETTING_ORDER,
            method_labels,
            cmap="YlOrRd",
            title=f"Mean severe-undercoverage rate, n={subset_size}",
        )
        annotate_heatmap(
            axes[1, col_idx],
            risk_matrix,
            SETTING_ORDER,
            method_labels,
            cmap="YlGnBu",
            title=f"Mean selective risk, n={subset_size}",
        )
    figure_path = figures_dir / "per_setting_heterogeneity.png"
    paper_figure_path = project_root / "writing" / "paper" / "figures" / "rev06_per_setting_heterogeneity.png"
    fig.savefig(figure_path, dpi=220, bbox_inches="tight")
    fig.savefig(paper_figure_path, dpi=220, bbox_inches="tight")
    plt.close(fig)

    results = {
        "status": "completed",
        "project_root": str(project_root),
        "inputs": {
            "rev05_raw_csv": str(raw_csv),
            "rev05_summary_csv": str(summary_csv),
            "rev05_ordering_csv": str(ordering_csv),
        },
        "outputs": {
            "ci_summary_csv": str(ci_csv),
            "ci_table_tex": str(table_path),
            "paper_ci_table_tex": str(paper_table_path),
            "heterogeneity_csv": str(heterogeneity_csv),
            "figure_png": str(figure_path),
            "paper_figure_png": str(paper_figure_path),
        },
        "ci_rows": ci_df.drop(columns=["method_order"]).to_dict(orient="records"),
        "heterogeneity_rows": heterogeneity_df.drop(columns=["setting_order", "method_order"]).to_dict(orient="records"),
    }
    write_json(task_dir / "results.json", results)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        error_payload = {
            "status": "failed",
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        (Path(__file__).resolve().parent / "results.json").write_text(
            json.dumps(error_payload, indent=2),
            encoding="utf-8",
        )
        raise
