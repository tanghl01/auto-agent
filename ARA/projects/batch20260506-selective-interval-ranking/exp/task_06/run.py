from __future__ import annotations

import os as __ara_os
import sys as __ara_sys

os = __ara_os
sys = __ara_sys

__ara_orig_print = print
__ara_print_enabled = True

def print(*args, **kwargs):
    global __ara_print_enabled
    if not __ara_print_enabled:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        __ara_orig_print(*args, **kwargs)
    except BrokenPipeError:
        __ara_print_enabled = False
        try:
            __ara_sys.stdout = open(__ara_os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            __ara_print_enabled = False
            try:
                __ara_sys.stdout = open(__ara_os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise

import json
import math
import os
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


_PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def json_default(obj: Any) -> Any:
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return None if pd.isna(obj) else float(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, (pd.Timestamp, datetime)):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, default=json_default) + "\n", encoding="utf-8")


def safe_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        out = float(value)
    except Exception:
        return None
    if math.isnan(out) or math.isinf(out):
        return None
    return out


def coerce_numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def choose_first_column(df: pd.DataFrame, candidates: Sequence[str]) -> Optional[str]:
    for col in candidates:
        if col in df.columns:
            return col
    return None


def find_prefixed_columns(df: pd.DataFrame, prefixes: Sequence[str]) -> List[str]:
    cols: List[str] = []
    for col in df.columns:
        if any(col.startswith(prefix) for prefix in prefixes):
            cols.append(col)
    return sorted(cols)


def read_table(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix == ".parquet":
        try:
            return pd.read_parquet(path)
        except Exception as exc:
            alt = path.with_suffix(".csv")
            if alt.exists():
                safe_print(f"Parquet read failed for {path.name}; falling back to {alt.name}: {exc}")
                return pd.read_csv(alt)
            raise
    if suffix == ".csv":
        return pd.read_csv(path)
    raise ValueError(f"Unsupported table format: {path}")


def discover_artifacts(project_root: Path) -> Dict[str, Optional[Path]]:
    exp_root = project_root.parent
    candidates = {
        "synthetic": [
            exp_root / "task_03" / "synthetic_trial_results.parquet",
            exp_root / "task_03" / "synthetic_trial_results.csv",
            project_root / "synthetic_trial_results.parquet",
            project_root / "synthetic_trial_results.csv",
        ],
        "openml": [
            project_root / "openml_run_results.parquet",
            project_root / "openml_run_results.csv",
            exp_root / "task_04" / "openml_run_results.parquet",
            exp_root / "task_04" / "openml_run_results.csv",
        ],
        "text_model": [
            exp_root / "task_05" / "hf_selective_results.parquet",
            exp_root / "task_05" / "hf_selective_results.csv",
            project_root / "hf_selective_results.parquet",
            project_root / "hf_selective_results.csv",
        ],
        "manifest": [
            project_root / "experiment_manifest.json",
            exp_root / "task_04" / "datasets" / "manifest.json",
            exp_root / "task_01" / "datasets" / "manifest.json",
        ],
        "synthetic_results_json": [exp_root / "task_03" / "results.json"],
        "synthetic_seeds_json": [exp_root / "task_03" / "research_seeds.json"],
        "text_results_json": [exp_root / "task_05" / "results.json"],
        "openml_results_json": [exp_root / "task_04" / "results.json"],
    }
    out: Dict[str, Optional[Path]] = {}
    for key, options in candidates.items():
        out[key] = next((path for path in options if path.exists()), None)
    return out


def load_json_if_exists(path: Optional[Path]) -> Optional[Any]:
    if path is None or not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def column_or_default(df: pd.DataFrame, candidates: Sequence[str], default: Any) -> pd.Series:
    col = choose_first_column(df, candidates)
    if col is None:
        return pd.Series([default] * len(df), index=df.index)
    return df[col]


def derive_confidence(df: pd.DataFrame) -> pd.Series:
    conf_col = choose_first_column(df, ["confidence", "conf", "coverage_confidence"])
    if conf_col is not None:
        conf = coerce_numeric(df[conf_col]).clip(0.0, 0.999999)
        conf = conf.where(conf > 0, 0.9)
        return conf.fillna(0.9)
    alpha_col = choose_first_column(df, ["alpha", "nominal_alpha", "risk_level"])
    if alpha_col is not None:
        alpha = coerce_numeric(df[alpha_col]).clip(0.000001, 1.0)
        return (1.0 - alpha).fillna(0.9)
    return pd.Series([0.9] * len(df), index=df.index, dtype=float)


def derive_nominal_alpha(df: pd.DataFrame, confidence: pd.Series) -> pd.Series:
    alpha_col = choose_first_column(df, ["alpha", "nominal_alpha", "risk_level"])
    if alpha_col is not None:
        alpha = coerce_numeric(df[alpha_col]).clip(0.0, 1.0)
        return alpha.fillna(1.0 - confidence)
    risk_target_col = choose_first_column(df, ["target_risk", "risk_target", "epsilon"])
    if risk_target_col is not None:
        alpha = coerce_numeric(df[risk_target_col]).clip(0.0, 1.0)
        return alpha.fillna(1.0 - confidence)
    return (1.0 - confidence).clip(0.0, 1.0)


def derive_source_columns(df: pd.DataFrame, source_name: str) -> pd.DataFrame:
    out = df.copy()
    out.columns = [str(c) for c in out.columns]
    out["source"] = source_name

    if "method" not in out.columns:
        method_col = choose_first_column(out, ["interval_method", "bound_method", "family"])
        out["method"] = out[method_col].astype(str) if method_col is not None else "unknown"
    else:
        out["method"] = out["method"].astype(str)

    score_col = choose_first_column(out, ["score_name", "score_type", "score", "uncertainty_score"])
    out["score_type"] = out[score_col].astype(str) if score_col is not None else "default"

    model_col = choose_first_column(out, ["model_class", "model_name", "dataset_group", "source_model"])
    if source_name == "text_model":
        out["model_class"] = out[model_col].astype(str) if model_col is not None else "hf_text_model"
        out["dataset_group"] = "text"
    elif source_name == "openml":
        out["model_class"] = out[model_col].astype(str) if model_col is not None else "openml_tabular"
        out["dataset_group"] = "tabular"
    else:
        out["model_class"] = out[model_col].astype(str) if model_col is not None else "synthetic"
        out["dataset_group"] = "synthetic"

    dataset_col = choose_first_column(out, ["dataset_name", "dataset_slug", "dataset_id", "regime_name"])
    out["dataset_name_resolved"] = out[dataset_col].astype(str) if dataset_col is not None else source_name

    out["confidence"] = derive_confidence(out)
    out["nominal_alpha"] = derive_nominal_alpha(out, out["confidence"])

    n_accept_col = choose_first_column(
        out,
        [
            "test_accepted_count",
            "mean_test_accepted",
            "calib_accepted_count",
            "mean_calib_accepted",
            "n_accept_target",
            "accepted_count",
        ],
    )
    out["n_accept"] = coerce_numeric(out[n_accept_col]) if n_accept_col is not None else np.nan

    calib_error_col = choose_first_column(out, ["calib_error_count", "observed_error_count", "error_count"])
    out["observed_error_count"] = coerce_numeric(out[calib_error_col]) if calib_error_col is not None else np.nan

    test_error_col = choose_first_column(out, ["test_error_count", "mean_test_error_count"])
    out["test_error_count_resolved"] = coerce_numeric(out[test_error_col]) if test_error_col is not None else np.nan

    risk_col = choose_first_column(out, ["test_true_risk", "mean_test_true_risk", "true_error_rate", "empirical_risk"])
    out["true_risk"] = coerce_numeric(out[risk_col]) if risk_col is not None else np.nan

    bound_col = choose_first_column(out, ["upper_bound", "mean_upper_bound", "risk_upper_bound", "bound"])
    out["upper_bound_resolved"] = coerce_numeric(out[bound_col]) if bound_col is not None else np.nan

    slack_col = choose_first_column(out, ["mean_bound_slack", "bound_slack", "slack"])
    if slack_col is not None:
        out["bound_width"] = coerce_numeric(out[slack_col])
    else:
        out["bound_width"] = out["upper_bound_resolved"]
    out["bound_width"] = out["bound_width"].where(out["bound_width"].notna(), out["upper_bound_resolved"])

    total_col = choose_first_column(out, ["test_total_count", "test_pool_size", "test_size", "n_test"])
    if total_col is not None:
        total = coerce_numeric(out[total_col]).replace(0, np.nan)
        out["retained_coverage"] = (out["n_accept"] / total).clip(0.0, 1.0)
    else:
        coverage_col = choose_first_column(out, ["target_coverage", "retained_coverage", "coverage"])
        if coverage_col is not None:
            out["retained_coverage"] = coerce_numeric(out[coverage_col]).clip(0.0, 1.0)
        else:
            out["retained_coverage"] = np.nan

    if "n_accept_target" in out.columns:
        out["n_accept_target_resolved"] = coerce_numeric(out["n_accept_target"])
    else:
        out["n_accept_target_resolved"] = out["n_accept"]

    if "trial_id" in out.columns:
        out["trial_key"] = out["trial_id"].astype(str)
    else:
        out["trial_key"] = pd.Series(np.arange(len(out)), index=out.index).astype(str)
    if "replicate_id" in out.columns:
        out["seed_key"] = out["replicate_id"].astype(str)
    else:
        seed_col = choose_first_column(out, ["seed", "random_seed"])
        out["seed_key"] = out[seed_col].astype(str) if seed_col is not None else out["trial_key"]

    out["violation"] = (
        out["true_risk"].notna() & out["upper_bound_resolved"].notna() & (out["true_risk"] > out["upper_bound_resolved"])
    ).astype(float)
    out["excess_violation"] = np.where(
        out["violation"].notna() & out["nominal_alpha"].notna(),
        out["violation"] - out["nominal_alpha"],
        np.nan,
    )
    alpha_safe = out["nominal_alpha"].clip(lower=1e-9)
    penalty = np.maximum(out["true_risk"] - out["upper_bound_resolved"], 0.0)
    out["one_sided_interval_score"] = out["upper_bound_resolved"] + (2.0 / alpha_safe) * penalty

    boundary_mask = pd.Series(False, index=out.index)
    if out["observed_error_count"].notna().any():
        boundary_mask = boundary_mask | out["observed_error_count"].isin([0.0, 1.0])
        if out["n_accept"].notna().any():
            boundary_mask = boundary_mask | (
                (out["n_accept"] - out["observed_error_count"]).abs().isin([0.0, 1.0])
            )
    out["error_regime"] = np.where(boundary_mask, "boundary", "interior")

    out["n_accept_bin"] = out["n_accept"].apply(bin_n_accept)
    out["error_count_bin"] = out["observed_error_count"].apply(bin_error_count)

    prefix_families = {
        "risk_at_cov": find_prefixed_columns(out, ["risk_at_cov_"]),
        "coverage": find_prefixed_columns(out, ["coverage_", "target_coverage_"]),
        "threshold": find_prefixed_columns(out, ["threshold_", "tau_"]),
        "delta": find_prefixed_columns(out, ["delta_"]),
    }
    out.attrs["metric_families"] = prefix_families
    return out


def bin_n_accept(value: Any) -> str:
    x = safe_float(value)
    if x is None:
        return "unknown"
    if x <= 10:
        return "<=10"
    if x <= 25:
        return "11-25"
    if x <= 50:
        return "26-50"
    if x <= 100:
        return "51-100"
    if x <= 250:
        return "101-250"
    return ">250"


def bin_error_count(value: Any) -> str:
    x = safe_float(value)
    if x is None:
        return "unknown"
    if x <= 1:
        return "0-1"
    if x <= 3:
        return "2-3"
    if x <= 7:
        return "4-7"
    return "8+"


def build_slice_id(frame: pd.DataFrame) -> pd.Series:
    parts = [
        frame["source"].astype(str),
        frame["score_type"].astype(str),
        frame["model_class"].astype(str),
        frame["n_accept_bin"].astype(str),
        frame["error_regime"].astype(str),
        frame["error_count_bin"].astype(str),
    ]
    result = parts[0]
    for part in parts[1:]:
        result = result + "|" + part
    return result


def aggregate_metrics(df: pd.DataFrame) -> pd.DataFrame:
    group_cols = [
        "source",
        "dataset_group",
        "dataset_name_resolved",
        "model_class",
        "score_type",
        "method",
        "n_accept_bin",
        "error_regime",
        "error_count_bin",
        "slice_id",
    ]
    rows: List[Dict[str, Any]] = []
    for keys, grp in df.groupby(group_cols, dropna=False):
        grp = grp.copy()
        n_rows = int(len(grp))
        true_risk = coerce_numeric(grp["true_risk"])
        upper_bound = coerce_numeric(grp["upper_bound_resolved"])
        retained_coverage = coerce_numeric(grp["retained_coverage"])
        n_accept = coerce_numeric(grp["n_accept"])
        obs_err = coerce_numeric(grp["observed_error_count"])
        interval_score = coerce_numeric(grp["one_sided_interval_score"])
        violation = coerce_numeric(grp["violation"])
        excess_violation = coerce_numeric(grp["excess_violation"])
        bound_width = coerce_numeric(grp["bound_width"])

        by_seed = grp.groupby("seed_key", dropna=False).agg(
            upper_bound_mean=("upper_bound_resolved", "mean"),
            violation_rate=("violation", "mean"),
            retained_coverage_mean=("retained_coverage", "mean"),
        )
        seed_to_seed_std = safe_float(by_seed["upper_bound_mean"].std(ddof=0)) if not by_seed.empty else None
        seed_violation_std = safe_float(by_seed["violation_rate"].std(ddof=0)) if not by_seed.empty else None

        row = dict(zip(group_cols, keys))
        row.update(
            {
                "n_rows": n_rows,
                "n_seeds": int(grp["seed_key"].nunique(dropna=False)),
                "confidence_mean": safe_float(coerce_numeric(grp["confidence"]).mean()),
                "nominal_alpha_mean": safe_float(coerce_numeric(grp["nominal_alpha"]).mean()),
                "accepted_set_size_mean": safe_float(n_accept.mean()),
                "accepted_set_size_median": safe_float(n_accept.median()),
                "observed_error_count_mean": safe_float(obs_err.mean()),
                "empirical_violation_rate": safe_float(violation.mean()),
                "excess_violation_above_nominal": safe_float(excess_violation.mean()),
                "retained_coverage_mean": safe_float(retained_coverage.mean()),
                "retained_coverage_std": safe_float(retained_coverage.std(ddof=0)),
                "bound_width_mean": safe_float(bound_width.mean()),
                "true_risk_mean": safe_float(true_risk.mean()),
                "upper_bound_mean": safe_float(upper_bound.mean()),
                "one_sided_interval_score_mean": safe_float(interval_score.mean()),
                "seed_to_seed_upper_bound_std": seed_to_seed_std,
                "seed_to_seed_violation_std": seed_violation_std,
                "valid_trial_count": int((true_risk.notna() & upper_bound.notna()).sum()),
            }
        )
        rows.append(row)
    summary = pd.DataFrame(rows)
    if summary.empty:
        return summary
    summary["validity_margin"] = summary["nominal_alpha_mean"] - summary["empirical_violation_rate"]
    summary["is_bootstrap"] = summary["method"].str.contains("bootstrap", case=False, na=False)
    summary["recommendation_rank"] = summary.apply(validity_first_rank, axis=1)
    return summary.sort_values(
        ["source", "score_type", "n_accept_bin", "error_regime", "error_count_bin", "method"]
    ).reset_index(drop=True)


def validity_first_rank(row: pd.Series) -> float:
    violation = safe_float(row.get("empirical_violation_rate"))
    nominal_alpha = safe_float(row.get("nominal_alpha_mean"))
    retained = safe_float(row.get("retained_coverage_mean"))
    width = safe_float(row.get("bound_width_mean"))
    score = safe_float(row.get("one_sided_interval_score_mean"))
    variability = safe_float(row.get("seed_to_seed_upper_bound_std"))

    if violation is None:
        violation = 1.0
    if nominal_alpha is None:
        nominal_alpha = 0.1
    if retained is None:
        retained = -1.0
    if width is None:
        width = 1e6
    if score is None:
        score = 1e6
    if variability is None:
        variability = 1e6

    validity_penalty = max(violation - nominal_alpha, 0.0) * 1000.0
    conservative_penalty = max(nominal_alpha - violation, 0.0) * 5.0
    efficiency_penalty = (1.0 - retained) * 100.0 + width * 10.0 + score * 5.0 + variability * 20.0
    return validity_penalty + conservative_penalty + efficiency_penalty


def select_best_methods(summary: pd.DataFrame) -> pd.DataFrame:
    if summary.empty:
        return summary
    best_rows: List[pd.Series] = []
    group_cols = ["source", "score_type", "n_accept_bin", "error_regime", "error_count_bin"]
    for _, grp in summary.groupby(group_cols, dropna=False):
        grp = grp.copy()
        valid = grp[grp["empirical_violation_rate"] <= (grp["nominal_alpha_mean"] + 0.005)]
        candidate = valid if not valid.empty else grp
        candidate = candidate.sort_values(
            [
                "recommendation_rank",
                "empirical_violation_rate",
                "bound_width_mean",
                "one_sided_interval_score_mean",
                "seed_to_seed_upper_bound_std",
            ],
            na_position="last",
        )
        best_rows.append(candidate.iloc[0])
    best = pd.DataFrame(best_rows).reset_index(drop=True)
    best = best.rename(columns={"method": "best_method"})
    keep_cols = group_cols + [
        "best_method",
        "empirical_violation_rate",
        "nominal_alpha_mean",
        "retained_coverage_mean",
        "bound_width_mean",
        "one_sided_interval_score_mean",
        "seed_to_seed_upper_bound_std",
    ]
    return best[keep_cols]


def add_recommendations_to_summary(summary: pd.DataFrame, best: pd.DataFrame) -> pd.DataFrame:
    if summary.empty:
        return summary
    merged = summary.merge(
        best,
        on=["source", "score_type", "n_accept_bin", "error_regime", "error_count_bin"],
        how="left",
        suffixes=("", "_best_slice"),
    )
    merged["is_best_method_for_slice"] = merged["method"] == merged["best_method"]
    return merged


def make_regime_map(best: pd.DataFrame, output_path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(16, 6), constrained_layout=True)
    plot_regime_axis(best, axes[0], value_col="best_method", title="Best Method by Accepted Set and Error Count")
    plot_regime_axis(
        best,
        axes[1],
        value_col="empirical_violation_rate",
        title="Violation Rate of Recommended Method",
        numeric=True,
    )
    fig.savefig(output_path, dpi=200)
    plt.close(fig)


def plot_regime_axis(
    best: pd.DataFrame,
    ax: plt.Axes,
    value_col: str,
    title: str,
    numeric: bool = False,
) -> None:
    subset = best.copy()
    if subset.empty:
        ax.text(0.5, 0.5, "No data", ha="center", va="center")
        ax.set_axis_off()
        return
    subset["regime_cell"] = subset["n_accept_bin"].astype(str) + "\n" + subset["error_regime"].astype(str)
    pivot_cols = ["error_count_bin"]
    if "source" in subset.columns:
        subset["col_key"] = subset["source"].astype(str) + "\n" + subset["error_count_bin"].astype(str)
        pivot_cols = ["col_key"]
    table = subset.pivot_table(index="regime_cell", columns=pivot_cols, values=value_col, aggfunc="first")
    if table.empty:
        ax.text(0.5, 0.5, "No data", ha="center", va="center")
        ax.set_axis_off()
        return

    if numeric:
        numeric_table = table.apply(pd.to_numeric, errors="coerce")
        im = ax.imshow(numeric_table.values, aspect="auto", cmap="viridis")
        fig = ax.figure
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        for i in range(numeric_table.shape[0]):
            for j in range(numeric_table.shape[1]):
                value = numeric_table.iat[i, j]
                text = "NA" if pd.isna(value) else f"{value:.3f}"
                ax.text(j, i, text, ha="center", va="center", color="white", fontsize=8)
    else:
        methods = sorted({str(v) for v in table.stack().dropna().tolist()})
        mapping = {name: idx for idx, name in enumerate(methods)}
        encoded = table.applymap(lambda x: mapping.get(str(x), np.nan) if pd.notna(x) else np.nan)
        im = ax.imshow(encoded.values, aspect="auto", cmap="tab20")
        for i in range(table.shape[0]):
            for j in range(table.shape[1]):
                value = table.iat[i, j]
                text = "NA" if pd.isna(value) else str(value).replace("bootstrap_", "boot_")
                ax.text(j, i, text, ha="center", va="center", color="black", fontsize=7)
        cbar = ax.figure.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        cbar.set_ticks(list(mapping.values()))
        cbar.set_ticklabels(list(mapping.keys()))
    ax.set_xticks(range(table.shape[1]))
    ax.set_xticklabels([str(c) for c in table.columns], rotation=30, ha="right")
    ax.set_yticks(range(table.shape[0]))
    ax.set_yticklabels([str(i) for i in table.index])
    ax.set_title(title)


def make_violation_vs_coverage_plot(summary: pd.DataFrame, output_path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(15, 6), constrained_layout=True)
    plot_scatter(
        summary,
        axes[0],
        x_col="retained_coverage_mean",
        y_col="empirical_violation_rate",
        title="Violation vs Retained Coverage",
    )
    plot_scatter(
        summary,
        axes[1],
        x_col="accepted_set_size_mean",
        y_col="empirical_violation_rate",
        title="Violation vs Accepted Set Size",
        use_log_x=True,
    )
    fig.savefig(output_path, dpi=200)
    plt.close(fig)


def plot_scatter(
    summary: pd.DataFrame,
    ax: plt.Axes,
    x_col: str,
    y_col: str,
    title: str,
    use_log_x: bool = False,
) -> None:
    subset = summary.dropna(subset=[x_col, y_col]).copy()
    if subset.empty:
        ax.text(0.5, 0.5, "No data", ha="center", va="center")
        ax.set_axis_off()
        return
    sources = sorted(subset["source"].astype(str).unique())
    colors = {"synthetic": "#1f77b4", "openml": "#2ca02c", "text_model": "#d62728"}
    markers = {"synthetic": "o", "openml": "s", "text_model": "^"}
    for source in sources:
        grp = subset[subset["source"] == source]
        ax.scatter(
            grp[x_col],
            grp[y_col],
            s=np.clip(grp["bound_width_mean"].fillna(0.05) * 700.0, 20.0, 240.0),
            alpha=0.7,
            c=colors.get(source, "#444444"),
            marker=markers.get(source, "o"),
            label=source,
        )
    alpha_ref = subset["nominal_alpha_mean"].dropna()
    if not alpha_ref.empty:
        ax.axhline(alpha_ref.mean(), color="black", linestyle="--", linewidth=1.0, label="nominal alpha")
    if use_log_x:
        positive = subset[x_col] > 0
        if positive.any():
            ax.set_xscale("log")
    ax.set_xlabel(x_col.replace("_", " "))
    ax.set_ylabel(y_col.replace("_", " "))
    ax.set_title(title)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.25)


def make_bootstrap_stability_plot(summary: pd.DataFrame, output_path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(15, 6), constrained_layout=True)
    bootstrap = summary[summary["is_bootstrap"]].copy()
    classical = summary[~summary["is_bootstrap"]].copy()
    plot_method_box(
        bootstrap,
        axes[0],
        value_col="seed_to_seed_upper_bound_std",
        title="Bootstrap Seed-to-Seed Upper-Bound Variability",
    )
    comp = pd.concat(
        [
            bootstrap.assign(family="bootstrap"),
            classical.assign(family="classical"),
        ],
        ignore_index=True,
    )
    plot_family_scatter(
        comp,
        axes[1],
        x_col="bound_width_mean",
        y_col="seed_to_seed_upper_bound_std",
        title="Stability vs Width: Bootstrap vs Classical",
    )
    fig.savefig(output_path, dpi=200)
    plt.close(fig)


def plot_method_box(summary: pd.DataFrame, ax: plt.Axes, value_col: str, title: str) -> None:
    subset = summary.dropna(subset=[value_col]).copy()
    if subset.empty:
        ax.text(0.5, 0.5, "No bootstrap data", ha="center", va="center")
        ax.set_axis_off()
        return
    methods = sorted(subset["method"].astype(str).unique())
    values = [subset.loc[subset["method"] == method, value_col].tolist() for method in methods]
    ax.boxplot(values, labels=methods, vert=True)
    ax.set_title(title)
    ax.set_ylabel(value_col.replace("_", " "))
    ax.tick_params(axis="x", rotation=30)
    ax.grid(alpha=0.25)


def plot_family_scatter(summary: pd.DataFrame, ax: plt.Axes, x_col: str, y_col: str, title: str) -> None:
    subset = summary.dropna(subset=[x_col, y_col]).copy()
    if subset.empty:
        ax.text(0.5, 0.5, "No comparison data", ha="center", va="center")
        ax.set_axis_off()
        return
    for family, color in [("bootstrap", "#ff7f0e"), ("classical", "#1f77b4")]:
        grp = subset[subset["family"] == family]
        if grp.empty:
            continue
        ax.scatter(grp[x_col], grp[y_col], c=color, alpha=0.7, label=family)
    ax.set_xlabel(x_col.replace("_", " "))
    ax.set_ylabel(y_col.replace("_", " "))
    ax.set_title(title)
    ax.legend()
    ax.grid(alpha=0.25)


def compute_method_comparison(summary: pd.DataFrame) -> Dict[str, Any]:
    bootstrap = summary[summary["is_bootstrap"]].copy()
    classical = summary[~summary["is_bootstrap"]].copy()
    result: Dict[str, Any] = {
        "bootstrap_present": not bootstrap.empty,
        "classical_present": not classical.empty,
    }
    if bootstrap.empty or classical.empty:
        result["statement"] = "Insufficient data to compare bootstrap and classical methods."
        return result

    result["bootstrap_violation_mean"] = safe_float(bootstrap["empirical_violation_rate"].mean())
    result["classical_violation_mean"] = safe_float(classical["empirical_violation_rate"].mean())
    result["bootstrap_excess_violation_mean"] = safe_float(bootstrap["excess_violation_above_nominal"].mean())
    result["classical_excess_violation_mean"] = safe_float(classical["excess_violation_above_nominal"].mean())
    result["bootstrap_variability_mean"] = safe_float(bootstrap["seed_to_seed_upper_bound_std"].mean())
    result["classical_variability_mean"] = safe_float(classical["seed_to_seed_upper_bound_std"].mean())

    boot_violation = result["bootstrap_violation_mean"] or 0.0
    classical_violation = result["classical_violation_mean"] or 0.0
    boot_var = result["bootstrap_variability_mean"] or 0.0
    classical_var = result["classical_variability_mean"] or 0.0
    classical_var_safe = classical_var if classical_var > 1e-12 else 1e-12

    violates = boot_violation > classical_violation + 0.01
    unstable = boot_var > classical_var_safe * 1.5 and boot_var > 1e-4
    if violates and unstable:
        statement = "Bootstrap methods show higher empirical violation and higher seed-to-seed instability than classical bounds."
    elif violates:
        statement = "Bootstrap methods show higher empirical violation than classical bounds."
    elif unstable:
        statement = "Bootstrap methods are not clearly less valid, but they are more seed-sensitive than classical bounds."
    else:
        statement = "Bootstrap methods do not clearly violate nominal control or exhibit instability relative to classical bounds in the available artifacts."
    result["statement"] = statement
    result["bootstrap_violates_nominal_or_classical"] = violates
    result["bootstrap_more_unstable"] = unstable
    return result


def maybe_build_research_seed(
    summary: pd.DataFrame,
    method_comparison: Dict[str, Any],
    artifacts: Dict[str, Optional[Path]],
) -> Optional[List[Dict[str, Any]]]:
    if summary.empty:
        return None
    seeds: List[Dict[str, Any]] = []

    bootstrap = summary[summary["is_bootstrap"]].copy()
    classical = summary[~summary["is_bootstrap"]].copy()
    if not bootstrap.empty and not classical.empty:
        stress = summary[
            summary["error_regime"].eq("boundary") & summary["n_accept_bin"].isin(["<=10", "11-25"])
        ].copy()
        if not stress.empty:
            b = stress[stress["is_bootstrap"]]
            c = stress[~stress["is_bootstrap"]]
            if not b.empty and not c.empty:
                gap = safe_float(b["empirical_violation_rate"].mean() - c["empirical_violation_rate"].mean())
                if gap is not None and gap > 0.05:
                    seeds.append(
                        {
                            "title": "Bootstrap undercoverage concentrates in low-acceptance boundary slices",
                            "summary": "Bootstrap interval families have materially higher violation rates than classical bounds when accepted sets are tiny and observed errors are on the boundary.",
                            "seed_type": "negative_result",
                            "trigger": {
                                "slice_filter": {
                                    "error_regime": "boundary",
                                    "n_accept_bin": ["<=10", "11-25"],
                                },
                                "bootstrap_minus_classical_violation_gap": gap,
                            },
                            "follow_up_questions": [
                                "Does smoothing or randomized thresholding remove the gap in tiny accepted sets?",
                                "Is the gap explained by specific score types or by boundary conditioning itself?",
                                "How does the gap change as accepted-set size grows past 25?",
                            ],
                            "tags": ["bootstrap", "undercoverage", "small_n", "boundary_case", "selective_prediction"],
                            "confidence": 0.72,
                            "evidence_paths": [
                                p.name for p in [artifacts.get("synthetic"), artifacts.get("synthetic_seeds_json")] if p
                            ],
                        }
                    )

    if method_comparison.get("bootstrap_more_unstable"):
        ratio = None
        boot_var = safe_float(method_comparison.get("bootstrap_variability_mean"))
        classical_var = safe_float(method_comparison.get("classical_variability_mean"))
        if boot_var is not None and classical_var is not None:
            ratio = boot_var / max(classical_var, 1e-12)
        seeds.append(
            {
                "title": "Bootstrap recommendations are more seed-sensitive than classical bounds",
                "summary": "Across the available analysis slices, bootstrap upper bounds vary more across seeds than classical intervals, suggesting unstable method rankings in some regimes.",
                "seed_type": "broken_assumption",
                "trigger": {
                    "bootstrap_variability_mean": boot_var,
                    "classical_variability_mean": classical_var,
                    "variability_ratio": ratio,
                },
                "follow_up_questions": [
                    "Which bootstrap variant drives the instability most strongly?",
                    "Does instability persist after conditioning on score type and dataset family?",
                    "Should method selection rules explicitly penalize seed sensitivity?",
                ],
                "tags": ["bootstrap", "instability", "seed_variability", "method_selection"],
                "confidence": 0.68,
                "evidence_paths": [p.name for p in [artifacts.get("synthetic"), artifacts.get("text_model")] if p],
            }
        )

    return seeds or None


def save_research_seeds(project_root: Path, seeds: Optional[List[Dict[str, Any]]]) -> Optional[str]:
    if not seeds:
        return None
    path = project_root / ("research_seed.json" if len(seeds) == 1 else "research_seeds.json")
    payload: Any = seeds[0] if len(seeds) == 1 else seeds
    write_json(path, payload)
    return path.name


def main() -> None:
    project_root = Path(__file__).resolve().parent
    os.chdir(project_root)

    results: Dict[str, Any] = {
        "status": "started",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "task_root": str(project_root),
    }
    try:
        safe_print("Resolving input artifacts")
        artifacts = discover_artifacts(project_root)
        manifest = load_json_if_exists(artifacts.get("manifest"))
        results["artifacts"] = {k: (str(v) if v else None) for k, v in artifacts.items()}
        results["manifest_exists"] = artifacts.get("manifest") is not None

        frames: List[pd.DataFrame] = []
        schema_report: Dict[str, Any] = {}
        for source_name in ["synthetic", "openml", "text_model"]:
            path = artifacts.get(source_name)
            if path is None:
                safe_print(f"Input missing for {source_name}; skipping")
                schema_report[source_name] = {"path": None, "loaded": False, "reason": "missing"}
                continue
            safe_print(f"Loading {source_name} from {path}")
            raw = read_table(path)
            schema_report[source_name] = {
                "path": str(path),
                "loaded": True,
                "shape": list(raw.shape),
                "columns": list(raw.columns),
                "metric_family_columns": {
                    "risk_at_cov": find_prefixed_columns(raw, ["risk_at_cov_"]),
                    "coverage": find_prefixed_columns(raw, ["coverage_", "target_coverage_"]),
                    "threshold": find_prefixed_columns(raw, ["threshold_", "tau_"]),
                    "delta": find_prefixed_columns(raw, ["delta_"]),
                },
            }
            if raw.empty:
                safe_print(f"{source_name} artifact is empty; skipping")
                continue
            frames.append(derive_source_columns(raw, source_name))

        if not frames:
            raise FileNotFoundError("No loadable analysis inputs were found.")

        full_df = pd.concat(frames, ignore_index=True, sort=False)
        full_df["slice_id"] = build_slice_id(full_df)
        safe_print(f"Loaded {len(full_df)} total rows across {full_df['source'].nunique()} sources")

        summary = aggregate_metrics(full_df)
        if summary.empty:
            raise ValueError("No aggregatable rows were produced after schema normalization.")

        best = select_best_methods(summary)
        final_summary = add_recommendations_to_summary(summary, best)
        final_summary.to_csv(project_root / "final_metrics_summary.csv", index=False)

        safe_print("Rendering figures")
        make_regime_map(best, project_root / "regime_map_best_method.png")
        make_violation_vs_coverage_plot(summary, project_root / "violation_vs_coverage_plots.png")
        make_bootstrap_stability_plot(summary, project_root / "bootstrap_stability_plots.png")

        method_comparison = compute_method_comparison(summary)
        seeds = maybe_build_research_seed(summary, method_comparison, artifacts)
        seed_file = save_research_seeds(project_root, seeds)

        inherited_seeds = load_json_if_exists(artifacts.get("synthetic_seeds_json"))
        results.update(
            {
                "status": "ok",
                "summary_rows": int(len(final_summary)),
                "best_method_rows": int(len(best)),
                "sources_loaded": sorted(full_df["source"].astype(str).unique().tolist()),
                "methods": sorted(full_df["method"].astype(str).unique().tolist()),
                "score_types": sorted(full_df["score_type"].astype(str).unique().tolist()),
                "schema_report": schema_report,
                "method_comparison": method_comparison,
                "output_files": [
                    "final_metrics_summary.csv",
                    "regime_map_best_method.png",
                    "violation_vs_coverage_plots.png",
                    "bootstrap_stability_plots.png",
                ],
                "manifest_summary": {
                    "type": type(manifest).__name__ if manifest is not None else None,
                    "top_level_keys": list(manifest.keys())[:20] if isinstance(manifest, dict) else None,
                },
                "recommendation_preview": best.head(12).to_dict(orient="records"),
                "bootstrap_statement": method_comparison.get("statement"),
                "research_seed_file": seed_file,
                "research_seeds": seeds,
                "inherited_prior_research_seeds": inherited_seeds,
            }
        )
        write_json(project_root / "results.json", results)
        safe_print("Completed successfully")
    except Exception as exc:
        results.update(
            {
                "status": "error",
                "error_type": type(exc).__name__,
                "error": str(exc),
                "traceback": traceback.format_exc(),
            }
        )
        write_json(project_root / "results.json", results)
        safe_print(f"Failed: {type(exc).__name__}: {exc}")
        raise


if __name__ == "__main__":
    main()