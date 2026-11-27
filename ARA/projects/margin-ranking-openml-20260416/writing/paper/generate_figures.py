import json
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm


PROJECT_RESULTS_REL = "exp/results_summary.json"
TASK06_RESULTS_REL = "exp/task_06/results.json"
DATASET_LEVEL_SUMMARY_REL = "exp/task_06/tables/dataset_level_summary.csv"
FINAL_METRICS_REL = "exp/task_06/tables/final_metrics_table.csv"
RISK_COVERAGE_REL = "exp/task_06/tables/risk_coverage_curves.csv"
WIN_RATE_REL = "exp/task_06/tables/win_rate_summary.csv"


def load_json(project_root: Path, rel_path: str):
    path = project_root / rel_path
    if not path.exists():
        raise FileNotFoundError(f"Required artifact not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def load_csv(project_root: Path, rel_path: str) -> pd.DataFrame:
    path = project_root / rel_path
    if not path.exists():
        raise FileNotFoundError(f"Required artifact not found: {path}")
    return pd.read_csv(path)


def choose_column(df: pd.DataFrame, candidates, context: str) -> str:
    for col in candidates:
        if col in df.columns:
            return col
    raise KeyError(f"None of the expected columns were found for {context}: {candidates}")


def maybe_numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def pretty_method_name(method_id: str) -> str:
    mapping = {
        "raw_top2_margin": "Raw top-2 margin",
        "temperature_scaled_max_softmax": "Temp-scaled max-softmax",
        "max_softmax": "Max-softmax",
        "predictive_entropy": "Predictive entropy",
    }
    return mapping.get(method_id, str(method_id).replace("_", " ").title())


def pretty_calibrator_name(name: str) -> str:
    mapping = {
        "isotonic": "Isotonic",
        "logistic": "Logistic",
        "uncalibrated": "Uncalibrated",
    }
    return mapping.get(name, str(name).replace("_", " ").title())


def pretty_model_family(name: str) -> str:
    mapping = {
        "ft_transformer": "FT-Transformer",
        "gbdt": "GBDT",
        "mlp": "MLP",
    }
    return mapping.get(name, str(name).replace("_", " ").title())


def clean_dataset_label(label: str) -> str:
    text = str(label)
    text = re.sub(r"^\d+-", "", text)
    return text.replace("-", " ")


def build_diverging_cmap():
    return LinearSegmentedColormap.from_list(
        "orange_white_blue",
        ["#d67a2c", "#f7f7f7", "#2b6cb0"],
        N=256,
    )


def apply_style():
    plt.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["DejaVu Serif", "Times New Roman", "Times"],
            "axes.titlesize": 12,
            "axes.labelsize": 11,
            "xtick.labelsize": 9.5,
            "ytick.labelsize": 9.5,
            "legend.fontsize": 9,
            "axes.linewidth": 0.8,
            "grid.linewidth": 0.6,
            "lines.linewidth": 2.0,
            "savefig.dpi": 300,
            "figure.dpi": 120,
        }
    )


def extract_threshold_table(df: pd.DataFrame, prefix: str, group_col: str = "calibrator_type") -> pd.DataFrame:
    threshold_cols = [c for c in df.columns if c.startswith(prefix)]
    if not threshold_cols:
        return pd.DataFrame(columns=[group_col, "threshold", "value"])
    rows = []
    for col in threshold_cols:
        try:
            threshold = float(col.replace(prefix, ""))
        except ValueError:
            continue
        cols_to_use = [col]
        if group_col in df.columns:
            cols_to_use.insert(0, group_col)
        tmp = df[cols_to_use].copy()
        if group_col not in tmp.columns:
            tmp[group_col] = "overall"
        tmp["threshold"] = threshold
        tmp = tmp.rename(columns={col: "value"})
        rows.append(tmp[[group_col, "threshold", "value"]])
    if not rows:
        return pd.DataFrame(columns=[group_col, "threshold", "value"])
    out = pd.concat(rows, ignore_index=True)
    out["value"] = maybe_numeric(out["value"])
    out = out.dropna(subset=["value", "threshold"])
    return out


def add_panel_label(ax, label: str):
    ax.text(
        -0.12,
        1.04,
        label,
        transform=ax.transAxes,
        fontsize=12,
        fontweight="bold",
        va="bottom",
        ha="left",
    )


def generate_quality_by_task(
    figures_dir: Path,
    dataset_summary: pd.DataFrame,
    win_rate: pd.DataFrame,
    candidate_label: str,
    baseline_label: str,
):
    delta_col = choose_column(
        dataset_summary,
        ["mean_delta_aurc", "mean_delta_norm_aurc"],
        "dataset-level comparison heatmap",
    )
    dataset_label_col = choose_column(
        dataset_summary,
        ["dataset_name", "dataset_slug"],
        "dataset labels",
    )
    calibrator_col = choose_column(
        dataset_summary,
        ["calibrator_type"],
        "dataset-level calibrator labels",
    )

    ds = dataset_summary.copy()
    ds["dataset_label"] = ds[dataset_label_col].map(clean_dataset_label)
    ds[delta_col] = maybe_numeric(ds[delta_col])

    sort_order = (
        ds.groupby("dataset_label", as_index=True)[delta_col]
        .mean()
        .sort_values()
        .index.tolist()
    )

    calibrator_order = [c for c in ["logistic", "isotonic"] if c in ds[calibrator_col].astype(str).unique()]
    if not calibrator_order:
        calibrator_order = sorted(ds[calibrator_col].dropna().astype(str).unique().tolist())

    heatmap = ds.pivot_table(
        index="dataset_label",
        columns=calibrator_col,
        values=delta_col,
        aggfunc="mean",
    )
    heatmap = heatmap.reindex(index=sort_order, columns=calibrator_order)

    fig, axes = plt.subplots(
        1,
        2,
        figsize=(13.0, 7.6),
        constrained_layout=True,
        gridspec_kw={"width_ratios": [0.95, 1.15]},
    )
    ax0, ax1 = axes

    values = heatmap.to_numpy(dtype=float) * 1e3
    finite = values[np.isfinite(values)]
    vmax = float(np.nanmax(np.abs(finite))) if finite.size else 1.0
    vmax = max(vmax, 0.1)

    im = ax0.imshow(
        values,
        cmap=build_diverging_cmap(),
        norm=TwoSlopeNorm(vcenter=0.0, vmin=-vmax, vmax=vmax),
        aspect="equal",
    )
    ax0.set_xticks(np.arange(len(heatmap.columns)))
    ax0.set_xticklabels([pretty_calibrator_name(c) for c in heatmap.columns])
    ax0.set_yticks(np.arange(len(heatmap.index)))
    ax0.set_yticklabels(heatmap.index)
    ax0.set_title("Dataset-level mean ΔAURC")
    ax0.set_xlabel("Calibration mapping")
    ax0.set_ylabel("Dataset")

    for i in range(values.shape[0]):
        for j in range(values.shape[1]):
            val = values[i, j]
            if np.isfinite(val):
                txt_color = "white" if abs(val) > 0.55 * vmax else "#1a1a1a"
                ax0.text(j, i, f"{val:+.2f}", ha="center", va="center", fontsize=8, color=txt_color)

    cbar = fig.colorbar(im, ax=ax0, fraction=0.046, pad=0.03)
    cbar.set_label(r"ΔAURC ($\times 10^{-3}$)")
    add_panel_label(ax0, "A")

    wr = win_rate.copy()
    required_wr = [
        choose_column(wr, ["calibrator_type"], "win-rate calibrator column"),
        choose_column(wr, ["model_family"], "win-rate model-family column"),
        choose_column(wr, ["candidate_win_rate"], "candidate win rate"),
        choose_column(wr, ["baseline_win_rate"], "baseline win rate"),
    ]
    tie_col = "tie_rate" if "tie_rate" in wr.columns else None
    delta_wr_col = "mean_delta_aurc" if "mean_delta_aurc" in wr.columns else None

    wr = wr[required_wr + ([tie_col] if tie_col else []) + ([delta_wr_col] if delta_wr_col else [])].copy()
    wr = wr.rename(
        columns={
            required_wr[0]: "calibrator_type",
            required_wr[1]: "model_family",
            required_wr[2]: "candidate_win_rate",
            required_wr[3]: "baseline_win_rate",
        }
    )
    if tie_col is None:
        wr["tie_rate"] = (1.0 - wr["candidate_win_rate"] - wr["baseline_win_rate"]).clip(lower=0.0)
    else:
        wr = wr.rename(columns={tie_col: "tie_rate"})
    if delta_wr_col is None:
        wr["mean_delta_aurc"] = np.nan
    else:
        wr = wr.rename(columns={delta_wr_col: "mean_delta_aurc"})

    wr["label"] = [
        f"{pretty_calibrator_name(c)} | {pretty_model_family(m)}"
        for c, m in zip(wr["calibrator_type"], wr["model_family"])
    ]
    desired_order = []
    for calib in calibrator_order:
        for mf in ["ft_transformer", "gbdt", "mlp"]:
            desired_order.append((calib, mf))
    available_order = [(c, m) for c, m in desired_order if ((wr["calibrator_type"] == c) & (wr["model_family"] == m)).any()]
    if not available_order:
        available_order = list(zip(wr["calibrator_type"], wr["model_family"]))

    label_lookup = {
        (row["calibrator_type"], row["model_family"]): row["label"] for _, row in wr.iterrows()
    }
    plot_rows = []
    for c, m in available_order:
        sub = wr[(wr["calibrator_type"] == c) & (wr["model_family"] == m)]
        if sub.empty:
            continue
        plot_rows.append(sub.iloc[0])
    wr_plot = pd.DataFrame(plot_rows).reset_index(drop=True)

    y = np.arange(len(wr_plot))
    colors = {
        "candidate": "#2f855a",
        "tie": "#7aa6d8",
        "baseline": "#dd8a3b",
    }

    ax1.barh(y, wr_plot["candidate_win_rate"], color=colors["candidate"], height=0.68, label=f"{candidate_label} wins")
    ax1.barh(
        y,
        wr_plot["tie_rate"],
        left=wr_plot["candidate_win_rate"],
        color=colors["tie"],
        height=0.68,
        label="Ties",
    )
    ax1.barh(
        y,
        wr_plot["baseline_win_rate"],
        left=wr_plot["candidate_win_rate"] + wr_plot["tie_rate"],
        color=colors["baseline"],
        height=0.68,
        label=f"{baseline_label} wins",
    )

    ax1.set_yticks(y)
    ax1.set_yticklabels(wr_plot["label"])
    ax1.invert_yaxis()
    ax1.set_xlim(0.0, 1.0)
    ax1.set_xlabel("Proportion of matched comparison cells")
    ax1.set_title("Win-loss profile by model family")
    ax1.grid(axis="x", alpha=0.25)

    for yi, delta in zip(y, wr_plot["mean_delta_aurc"]):
        if pd.notna(delta):
            ax1.text(
                0.995,
                yi,
                f"Δ={delta * 1e3:+.2f}",
                ha="right",
                va="center",
                fontsize=8,
                color="#1a1a1a",
            )

    ax1.legend(loc="lower right", frameon=False)
    add_panel_label(ax1, "B")

    fig.suptitle(
        f"Selective quality by task and model family\nNegative ΔAURC favors {candidate_label}",
        fontsize=13,
        y=1.02,
    )
    fig.savefig(figures_dir / "quality_by_task.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def generate_mechanism_diagnostics(
    figures_dir: Path,
    final_metrics: pd.DataFrame,
    risk_curves: pd.DataFrame,
    candidate_label: str,
    baseline_label: str,
):
    fig, axes = plt.subplots(2, 2, figsize=(13.8, 10.2), constrained_layout=True)
    ax_a, ax_b, ax_c, ax_d = axes.ravel()

    method_col = choose_column(risk_curves, ["method_id"], "risk-coverage method column")
    acceptance_col = choose_column(risk_curves, ["acceptance_type"], "risk-coverage acceptance column")
    coverage_col = choose_column(risk_curves, ["coverage"], "risk-coverage coverage column")
    risk_col = choose_column(risk_curves, ["risk"], "risk-coverage risk column")

    rc = risk_curves[[method_col, acceptance_col, coverage_col, risk_col]].copy()
    rc = rc.rename(
        columns={
            method_col: "method_id",
            acceptance_col: "acceptance_type",
            coverage_col: "coverage",
            risk_col: "risk",
        }
    )
    rc["coverage"] = maybe_numeric(rc["coverage"])
    rc["risk"] = maybe_numeric(rc["risk"])
    rc = rc.dropna(subset=["coverage", "risk"])

    available_methods = set(rc["method_id"].astype(str).unique())
    available_acceptance = set(rc["acceptance_type"].astype(str).unique())

    preferred_methods = ["raw_top2_margin", "temperature_scaled_max_softmax"]
    methods_to_plot = [m for m in preferred_methods if m in available_methods]
    if len(methods_to_plot) < 2:
        methods_to_plot = list(sorted(available_methods))[:2]

    preferred_acceptance = [a for a in ["logistic", "isotonic"] if a in available_acceptance]
    if not preferred_acceptance:
        preferred_acceptance = list(sorted(available_acceptance))

    rc_plot = rc[
        rc["method_id"].astype(str).isin(methods_to_plot)
        & rc["acceptance_type"].astype(str).isin(preferred_acceptance)
    ].copy()

    rc_agg = (
        rc_plot.groupby(["method_id", "acceptance_type", "coverage"], as_index=False)["risk"]
        .mean()
        .sort_values(["method_id", "acceptance_type", "coverage"])
    )

    method_colors = {
        methods_to_plot[0]: "#2b6cb0",
    }
    if len(methods_to_plot) > 1:
        method_colors[methods_to_plot[1]] = "#dd8a3b"
    linestyles = {"logistic": "-", "isotonic": "--", "uncalibrated": ":"}

    for method in methods_to_plot:
        for acceptance in preferred_acceptance:
            sub = rc_agg[(rc_agg["method_id"] == method) & (rc_agg["acceptance_type"] == acceptance)]
            if sub.empty:
                continue
            ax_a.plot(
                sub["coverage"],
                sub["risk"],
                color=method_colors.get(method, "#4a5568"),
                linestyle=linestyles.get(acceptance, "-."),
                label=f"{pretty_method_name(method)} / {pretty_calibrator_name(acceptance)}",
            )

    ax_a.set_title("Mean risk-coverage curves")
    ax_a.set_xlabel("Coverage")
    ax_a.set_ylabel("Risk")
    ax_a.set_xlim(0.05, 1.0)
    ax_a.grid(alpha=0.25)
    ax_a.legend(loc="upper left", frameon=False, ncol=1)
    add_panel_label(ax_a, "A")

    coverage_gain = extract_threshold_table(final_metrics, "delta_coverage_at_risk_")
    if not coverage_gain.empty and "calibrator_type" in coverage_gain.columns:
        cov_agg = (
            coverage_gain.groupby(["calibrator_type", "threshold"], as_index=False)["value"]
            .mean()
            .sort_values(["threshold", "calibrator_type"])
        )
        thresholds = sorted(cov_agg["threshold"].unique().tolist())
        calibrators = [c for c in ["logistic", "isotonic"] if c in cov_agg["calibrator_type"].astype(str).unique()]
        if not calibrators:
            calibrators = sorted(cov_agg["calibrator_type"].astype(str).unique().tolist())
        x = np.arange(len(thresholds))
        width = 0.36 if len(calibrators) > 1 else 0.5
        calib_colors = {"logistic": "#2b6cb0", "isotonic": "#2f855a"}
        for idx, calib in enumerate(calibrators):
            sub = cov_agg[cov_agg["calibrator_type"] == calib]
            vals = []
            for th in thresholds:
                s = sub.loc[sub["threshold"] == th, "value"]
                vals.append(float(s.iloc[0]) if not s.empty else np.nan)
            offset = (idx - (len(calibrators) - 1) / 2) * width
            ax_b.bar(
                x + offset,
                vals,
                width=width,
                color=calib_colors.get(calib, "#718096"),
                label=pretty_calibrator_name(calib),
            )
        ax_b.set_xticks(x)
        ax_b.set_xticklabels([f"{int(th * 100)}%" for th in thresholds])
    else:
        ax_b.text(0.5, 0.5, "Coverage-at-risk columns unavailable", ha="center", va="center", transform=ax_b.transAxes)

    ax_b.axhline(0.0, color="#444444", linewidth=0.9)
    ax_b.set_title("Coverage gain at fixed risk")
    ax_b.set_xlabel("Risk threshold")
    ax_b.set_ylabel(f"Mean coverage gain of {candidate_label}")
    ax_b.grid(axis="y", alpha=0.25)
    if ax_b.has_data():
        ax_b.legend(loc="upper left", frameon=False)
    add_panel_label(ax_b, "B")

    risk_delta = extract_threshold_table(final_metrics, "delta_risk_at_cov_")
    if not risk_delta.empty and "calibrator_type" in risk_delta.columns:
        risk_agg = (
            risk_delta.groupby(["calibrator_type", "threshold"], as_index=False)["value"]
            .mean()
            .sort_values(["calibrator_type", "threshold"])
        )
        calibrators = [c for c in ["logistic", "isotonic"] if c in risk_agg["calibrator_type"].astype(str).unique()]
        if not calibrators:
            calibrators = sorted(risk_agg["calibrator_type"].astype(str).unique().tolist())
        calib_colors = {"logistic": "#2b6cb0", "isotonic": "#2f855a"}
        for calib in calibrators:
            sub = risk_agg[risk_agg["calibrator_type"] == calib]
            ax_c.plot(
                sub["threshold"],
                sub["value"],
                marker="o",
                color=calib_colors.get(calib, "#718096"),
                label=pretty_calibrator_name(calib),
            )
        ax_c.set_xticks(sorted(risk_agg["threshold"].unique()))
        ax_c.set_xticklabels([f"{int(th * 100)}%" for th in sorted(risk_agg["threshold"].unique())])
    else:
        ax_c.text(0.5, 0.5, "Risk-at-coverage columns unavailable", ha="center", va="center", transform=ax_c.transAxes)

    ax_c.axhline(0.0, color="#444444", linewidth=0.9)
    ax_c.set_title("Risk delta at fixed coverage")
    ax_c.set_xlabel("Coverage target")
    ax_c.set_ylabel(f"Mean risk delta ({candidate_label} - {baseline_label})")
    ax_c.grid(alpha=0.25)
    if ax_c.has_data():
        ax_c.legend(loc="upper right", frameon=False)
    add_panel_label(ax_c, "C")

    val_frac_col = "validation_fraction" if "validation_fraction" in final_metrics.columns else None
    delta_col = "delta_aurc" if "delta_aurc" in final_metrics.columns else choose_column(
        final_metrics,
        ["delta_norm_aurc"],
        "validation-fraction sensitivity delta column",
    )

    diag_source = final_metrics.copy()
    if val_frac_col is not None:
        diag_source["validation_axis"] = maybe_numeric(diag_source[val_frac_col])
        diag_source = diag_source.dropna(subset=["validation_axis", delta_col])
        if "calibrator_type" in diag_source.columns:
            val_agg = (
                diag_source.groupby(["calibrator_type", "validation_axis"], as_index=False)[delta_col]
                .mean()
                .sort_values(["calibrator_type", "validation_axis"])
            )
            calibrators = [c for c in ["logistic", "isotonic"] if c in val_agg["calibrator_type"].astype(str).unique()]
            if not calibrators:
                calibrators = sorted(val_agg["calibrator_type"].astype(str).unique().tolist())
            calib_colors = {"logistic": "#2b6cb0", "isotonic": "#2f855a"}
            for calib in calibrators:
                sub = val_agg[val_agg["calibrator_type"] == calib]
                ax_d.plot(
                    sub["validation_axis"],
                    sub[delta_col] * 1e3,
                    marker="o",
                    color=calib_colors.get(calib, "#718096"),
                    label=pretty_calibrator_name(calib),
                )
            ax_d.set_xticks(sorted(val_agg["validation_axis"].unique()))
            ax_d.set_xticklabels([f"{x:.2f}" for x in sorted(val_agg["validation_axis"].unique())])
            ax_d.set_xlabel("Validation fraction used for calibration")
            ax_d.set_ylabel(r"Mean ΔAURC ($\times 10^{-3}$)")
            ax_d.set_title("Sensitivity to validation subset size")
            ax_d.grid(alpha=0.25)
            ax_d.axhline(0.0, color="#444444", linewidth=0.9)
            ax_d.legend(loc="upper right", frameon=False)
        else:
            val_frac_col = None

    if val_frac_col is None:
        fallback_group = "stability_status" if "stability_status" in diag_source.columns else "model_family"
        if fallback_group not in diag_source.columns:
            fallback_group = choose_column(diag_source, ["dataset_slug"], "diagnostic fallback grouping")
        fallback = (
            diag_source.groupby(fallback_group, as_index=False)[delta_col]
            .mean()
            .sort_values(delta_col)
        )
        ax_d.barh(
            fallback[fallback_group].astype(str),
            fallback[delta_col] * 1e3,
            color="#4c78a8",
        )
        ax_d.axvline(0.0, color="#444444", linewidth=0.9)
        ax_d.set_xlabel(r"Mean ΔAURC ($\times 10^{-3}$)")
        ax_d.set_ylabel(pretty_method_name(fallback_group))
        ax_d.set_title("Fallback diagnostic grouping")
        ax_d.grid(axis="x", alpha=0.25)

    add_panel_label(ax_d, "D")

    fig.suptitle(
        f"Mechanism diagnostics for {candidate_label} versus {baseline_label}",
        fontsize=13,
        y=1.01,
    )
    fig.savefig(figures_dir / "mechanism_diagnostics.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def main():
    apply_style()

    paper_dir = Path(__file__).resolve().parent
    project_root = Path(__file__).resolve().parents[2]
    figures_dir = paper_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    _project_results = load_json(project_root, PROJECT_RESULTS_REL)
    task06_results = load_json(project_root, TASK06_RESULTS_REL)
    dataset_summary = load_csv(project_root, DATASET_LEVEL_SUMMARY_REL)
    final_metrics = load_csv(project_root, FINAL_METRICS_REL)
    risk_curves = load_csv(project_root, RISK_COVERAGE_REL)
    win_rate = load_csv(project_root, WIN_RATE_REL)

    analysis_scope = task06_results.get("analysis_scope", {})
    candidate_label = pretty_method_name(analysis_scope.get("primary_candidate_method", "raw_top2_margin"))
    baseline_label = pretty_method_name(analysis_scope.get("primary_baseline_method", "temperature_scaled_max_softmax"))

    generate_quality_by_task(
        figures_dir=figures_dir,
        dataset_summary=dataset_summary,
        win_rate=win_rate,
        candidate_label=candidate_label,
        baseline_label=baseline_label,
    )
    generate_mechanism_diagnostics(
        figures_dir=figures_dir,
        final_metrics=final_metrics,
        risk_curves=risk_curves,
        candidate_label=candidate_label,
        baseline_label=baseline_label,
    )

    print(f"Saved {figures_dir / 'quality_by_task.png'}")
    print(f"Saved {figures_dir / 'mechanism_diagnostics.png'}")


if __name__ == "__main__":
    main()