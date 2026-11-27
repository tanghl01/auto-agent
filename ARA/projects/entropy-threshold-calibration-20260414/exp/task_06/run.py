
import os as __ara_os
import sys as __ara_sys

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


#!/usr/bin/env python3
import json
import math
import os
import sys
import traceback
from pathlib import Path

import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


PRINT_OK = True


def safe_print(*args, **kwargs):
    global PRINT_OK
    if not PRINT_OK:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        PRINT_OK = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            PRINT_OK = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def json_default(value):
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        if not np.isfinite(value):
            return None
        return float(value)
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (np.ndarray,)):
        return value.tolist()
    if pd.isna(value):
        return None
    raise TypeError(f"Unsupported JSON value type: {type(value).__name__}")


def write_json(path, payload):
    path = Path(path)
    path.write_text(json.dumps(payload, indent=2, default=json_default), encoding="utf-8")


def ensure_dir(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def relpath_str(path, start):
    try:
        return str(Path(path).relative_to(start))
    except Exception:
        return str(path)


def load_json(path, required=True, default=None):
    path = Path(path)
    if not path.exists():
        if required:
            raise FileNotFoundError(f"Missing required JSON: {path}")
        return {} if default is None else default
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_csv(path, required=True):
    path = Path(path)
    if not path.exists():
        if required:
            raise FileNotFoundError(f"Missing required CSV: {path}")
        return pd.DataFrame()
    return pd.read_csv(path)


def mean_or_nan(series):
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        return np.nan
    return float(values.mean())


def std_or_nan(series):
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.shape[0] <= 1:
        return np.nan
    return float(values.std(ddof=1))


def ci95(series):
    values = pd.to_numeric(series, errors="coerce").dropna()
    n = int(values.shape[0])
    if n <= 1:
        return np.nan
    return float(1.96 * values.std(ddof=1) / math.sqrt(n))


def rmse(series):
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        return np.nan
    return float(np.sqrt(np.mean(np.square(values))))


def safe_minmax(series):
    values = pd.to_numeric(series, errors="coerce")
    finite = values[np.isfinite(values)]
    if finite.empty:
        return pd.Series(np.zeros(len(series), dtype=float), index=series.index)
    lo = float(finite.min())
    hi = float(finite.max())
    if hi <= lo:
        return pd.Series(np.zeros(len(series), dtype=float), index=series.index)
    out = (values - lo) / (hi - lo)
    return out.fillna(0.0)


def ensure_column(df, column, default_value=np.nan):
    df = df.copy()
    if column not in df.columns:
        df[column] = default_value
    return df


def fillna_from_mask(series, mask, true_value, false_value):
    fallback = pd.Series(
        np.where(np.asarray(mask, dtype=bool), true_value, false_value),
        index=series.index,
        dtype=object,
    )
    return series.where(series.notna(), fallback)


def split_model_column(df):
    df = df.copy()
    if "model" in df.columns:
        parts = df["model"].astype(str).str.split("__", n=1, expand=True)
        if "model_family" not in df.columns:
            df["model_family"] = parts[0]
        if "calibration_method" not in df.columns:
            if parts.shape[1] > 1:
                df["calibration_method"] = parts[1].fillna("unknown")
            else:
                df["calibration_method"] = "unknown"
    return df


def normalize_calibration_name(series):
    mapping = {
        "raw": "none",
        "none": "none",
        "temperature": "temperature",
        "platt": "platt",
        "isotonic": "isotonic",
    }
    return series.astype(str).map(lambda x: mapping.get(x, x))


def determine_paths():
    task_dir = Path(__file__).resolve().parent
    exp_dir = task_dir.parent
    project_dir = exp_dir.parent
    task02_dir = exp_dir / "task_02"
    task03_dir = exp_dir / "task_03"
    task04_dir = exp_dir / "task_04"
    task05_dir = exp_dir / "task_05"
    missing = [str(p) for p in [task02_dir, task03_dir, task04_dir, task05_dir] if not p.exists()]
    if missing:
        raise FileNotFoundError(f"Could not locate expected upstream task directories: {missing}")
    out_dir = task_dir
    tables_dir = ensure_dir(out_dir / "tables")
    figures_dir = ensure_dir(out_dir / "figures")
    return {
        "task_dir": task_dir,
        "exp_dir": exp_dir,
        "project_dir": project_dir,
        "task02_dir": task02_dir,
        "task03_dir": task03_dir,
        "task04_dir": task04_dir,
        "task05_dir": task05_dir,
        "out_dir": out_dir,
        "tables_dir": tables_dir,
        "figures_dir": figures_dir,
    }


def setup_plot_style():
    plt.style.use("seaborn-v0_8-whitegrid")
    plt.rcParams.update(
        {
            "figure.dpi": 150,
            "savefig.dpi": 200,
            "font.size": 10,
            "axes.titlesize": 11,
            "axes.labelsize": 10,
            "xtick.labelsize": 9,
            "ytick.labelsize": 9,
            "legend.fontsize": 8,
        }
    )


def estimator_palette(estimators):
    fixed = {
        "naive": "#4C78A8",
        "isotonic": "#F58518",
        "bootstrap_isotonic": "#54A24B",
        "bootstrap_smoothed": "#54A24B",
        "bayes_beta": "#E45756",
        "bayesian_smoothed": "#E45756",
        "curve_smoothed": "#72B7B2",
    }
    fallback = plt.cm.tab10(np.linspace(0, 1, max(len(estimators), 1)))
    palette = {}
    for idx, name in enumerate(sorted(estimators)):
        palette[name] = fixed.get(name, matplotlib.colors.to_hex(fallback[idx % len(fallback)]))
    return palette


def save_csv(df, path):
    path = Path(path)
    df.to_csv(path, index=False)
    return path


def load_inputs(paths):
    safe_print("Loading upstream artifacts...")
    return {
        "task02_results": load_json(paths["task02_dir"] / "results.json"),
        "task03_results": load_json(paths["task03_dir"] / "results.json"),
        "task04_results": load_json(paths["task04_dir"] / "results.json"),
        "task05_results": load_json(paths["task05_dir"] / "results.json"),
        "task02_metrics": load_csv(paths["task02_dir"] / "outputs" / "metrics" / "metrics.csv"),
        "split_manifest": load_csv(paths["task02_dir"] / "outputs" / "metrics" / "split_manifest.csv"),
        "threshold_benchmark": load_csv(paths["task04_dir"] / "threshold_benchmark.csv"),
        "oracle_thresholds": load_csv(paths["task04_dir"] / "oracle_thresholds.csv"),
        "multi_run": load_csv(paths["task05_dir"] / "aggregated_multi_run_results.csv"),
        "violation": load_csv(paths["task05_dir"] / "constraint_violation_frequencies.csv"),
        "interaction": load_csv(paths["task05_dir"] / "interaction_summary.csv", required=False),
        "raw_val_preds": load_csv(paths["task03_dir"] / "raw_validation_predictions.csv.gz", required=False),
    }


def build_text_manifest(task03_results, raw_val_preds):
    columns = [
        "dataset",
        "dataset_kind",
        "split_id",
        "seed",
        "requested_prevalence",
        "realized_prevalence_subset",
        "validation_size",
    ]
    if raw_val_preds.empty:
        return pd.DataFrame(columns=columns)

    for col in ["dataset", "dataset_kind", "split_id"]:
        if col not in raw_val_preds.columns:
            return pd.DataFrame(columns=columns)

    dataset_info = task03_results.get("dataset", {})
    metrics = task03_results.get("metrics", {})
    validation_metrics = metrics.get("validation_raw", {})
    validation_size = dataset_info.get("sizes", {}).get("validation")
    if validation_size is None:
        if "row_index" in raw_val_preds.columns:
            validation_size = int(raw_val_preds["row_index"].nunique())
        else:
            validation_size = int(len(raw_val_preds))

    prevalence = validation_metrics.get("positive_rate", np.nan)
    text_manifest = (
        raw_val_preds[["dataset", "dataset_kind", "split_id"]]
        .drop_duplicates()
        .assign(
            seed=42,
            requested_prevalence=prevalence,
            realized_prevalence_subset=prevalence,
            validation_size=validation_size,
        )
    )
    return text_manifest[columns]


def build_calibration_summary(task02_metrics, task03_results):
    df = task02_metrics.copy()
    if not df.empty:
        df = ensure_column(df, "dataset_kind", "unknown")
        df["dataset_kind"] = df["dataset_kind"].fillna("unknown")
        df["calibration_method"] = normalize_calibration_name(df["calibration_method"])
        summary = (
            df.groupby(
                [
                    "dataset",
                    "dataset_kind",
                    "model_family",
                    "calibration_method",
                    "eval_split",
                    "validation_size",
                    "requested_prevalence",
                ],
                dropna=False,
            )
            .agg(
                runs=("split_id", "nunique"),
                accuracy_mean=("accuracy", "mean"),
                accuracy_ci95=("accuracy", ci95),
                brier_mean=("brier_score", "mean"),
                brier_ci95=("brier_score", ci95),
                log_loss_mean=("log_loss", "mean"),
                ece_mean=("ece_15", "mean"),
                entropy_mean=("mean_entropy_bits", "mean"),
                roc_auc_mean=("roc_auc", "mean"),
            )
            .reset_index()
            .sort_values(
                [
                    "dataset",
                    "model_family",
                    "calibration_method",
                    "eval_split",
                    "validation_size",
                    "requested_prevalence",
                ]
            )
        )
    else:
        summary = pd.DataFrame()

    text_rows = []
    dataset_info = task03_results.get("dataset", {})
    for metric_name, metric_values in task03_results.get("metrics", {}).items():
        split_name = "validation" if "validation" in metric_name else "test"
        calibration_method = "temperature" if "temperature" in metric_name else "none"
        text_rows.append(
            {
                "dataset": dataset_info.get("name", "rotten_tomatoes"),
                "dataset_kind": dataset_info.get("kind", "text_public"),
                "model_family": "distilbert",
                "calibration_method": calibration_method,
                "eval_split": split_name,
                "validation_size": dataset_info.get("sizes", {}).get("validation", np.nan),
                "requested_prevalence": metric_values.get("positive_rate", np.nan),
                "runs": 1,
                "accuracy_mean": metric_values.get("accuracy", np.nan),
                "accuracy_ci95": np.nan,
                "brier_mean": metric_values.get("brier_score", np.nan),
                "brier_ci95": np.nan,
                "log_loss_mean": metric_values.get("log_loss", np.nan),
                "ece_mean": metric_values.get("ece_15", np.nan),
                "entropy_mean": metric_values.get("mean_entropy_bits", np.nan),
                "roc_auc_mean": metric_values.get("roc_auc", np.nan),
            }
        )
    if text_rows:
        text_df = pd.DataFrame(text_rows)
        summary = pd.concat([summary, text_df], ignore_index=True, sort=False)
    return summary


def build_threshold_analysis(threshold_benchmark, oracle_thresholds, split_manifest, text_manifest):
    threshold_df = split_model_column(threshold_benchmark)
    oracle_df = split_model_column(oracle_thresholds)

    split_manifest = split_manifest.copy()
    split_manifest = ensure_column(split_manifest, "dataset_kind", "unknown")
    split_manifest = ensure_column(split_manifest, "seed", np.nan)
    split_manifest = ensure_column(split_manifest, "requested_prevalence", np.nan)
    split_manifest = ensure_column(split_manifest, "realized_prevalence_subset", np.nan)
    split_manifest = ensure_column(split_manifest, "validation_size", np.nan)
    split_manifest["dataset_kind"] = split_manifest["dataset_kind"].fillna("unknown")

    combined_manifest = pd.concat(
        [
            split_manifest[
                [
                    "dataset",
                    "dataset_kind",
                    "split_id",
                    "seed",
                    "requested_prevalence",
                    "realized_prevalence_subset",
                    "validation_size",
                ]
            ],
            text_manifest,
        ],
        ignore_index=True,
        sort=False,
    ).drop_duplicates(["dataset", "split_id"])

    threshold_df = ensure_column(threshold_df, "dataset_kind", np.nan)
    threshold_df = threshold_df.merge(combined_manifest, on=["dataset", "split_id"], how="left", suffixes=("", "_manifest"))
    if "dataset_kind_manifest" in threshold_df.columns:
        threshold_df["dataset_kind"] = threshold_df["dataset_kind"].combine_first(threshold_df["dataset_kind_manifest"])
        threshold_df = threshold_df.drop(columns=["dataset_kind_manifest"])

    synthetic_mask = threshold_df["dataset"].astype(str).str.startswith("synthetic_")
    threshold_df["dataset_kind"] = fillna_from_mask(threshold_df["dataset_kind"], synthetic_mask, "synthetic", "unknown")

    for col in ["requested_prevalence", "realized_prevalence_subset", "validation_size", "seed"]:
        threshold_df = ensure_column(threshold_df, col, np.nan)

    oracle_df = oracle_df.rename(
        columns={
            "threshold": "oracle_threshold",
            "test_selective_risk": "oracle_test_selective_risk",
            "test_utility": "oracle_test_utility",
            "test_coverage": "oracle_test_coverage",
            "test_oracle_risk": "oracle_test_oracle_risk",
            "oracle_estimator": "oracle_label",
        }
    )

    join_cols = ["dataset", "split_id", "model", "target_type", "target_value"]
    oracle_keep = join_cols + [
        c
        for c in [
            "oracle_threshold",
            "oracle_test_selective_risk",
            "oracle_test_utility",
            "oracle_test_coverage",
            "oracle_test_oracle_risk",
            "oracle_label",
        ]
        if c in oracle_df.columns
    ]
    merged = threshold_df.merge(oracle_df[oracle_keep], on=join_cols, how="left")

    merged["has_oracle"] = merged["oracle_threshold"].notna()
    merged["threshold_bias"] = pd.to_numeric(merged["threshold"], errors="coerce") - pd.to_numeric(
        merged["oracle_threshold"], errors="coerce"
    )
    merged["threshold_abs_bias"] = merged["threshold_bias"].abs()
    merged["threshold_sq_error"] = merged["threshold_bias"] ** 2

    merged = ensure_column(merged, "test_oracle_risk", np.nan)
    merged["oracle_risk_reference"] = merged["oracle_test_oracle_risk"].combine_first(merged["test_oracle_risk"])
    merged["oracle_gap_risk"] = pd.to_numeric(merged["test_selective_risk"], errors="coerce") - pd.to_numeric(
        merged["oracle_risk_reference"], errors="coerce"
    )
    merged["oracle_gap_coverage"] = pd.to_numeric(merged["test_coverage"], errors="coerce") - pd.to_numeric(
        merged["oracle_test_coverage"], errors="coerce"
    )
    merged["oracle_gap_utility"] = pd.to_numeric(merged["test_utility"], errors="coerce") - pd.to_numeric(
        merged["oracle_test_utility"], errors="coerce"
    )

    oracle_only = merged[merged["has_oracle"]].copy()

    group_cols = [
        "dataset",
        "dataset_kind",
        "model_family",
        "calibration_method",
        "estimator",
        "target_type",
        "target_value",
        "validation_size",
        "requested_prevalence",
    ]
    if oracle_only.empty:
        oracle_summary = pd.DataFrame(
            columns=group_cols
            + [
                "runs",
                "threshold_bias_mean",
                "threshold_bias_ci95",
                "threshold_abs_bias_mean",
                "threshold_rmse",
                "oracle_gap_risk_mean",
                "oracle_gap_risk_ci95",
                "oracle_gap_coverage_mean",
                "oracle_gap_utility_mean",
                "test_coverage_mean",
                "test_selective_risk_mean",
                "test_utility_mean",
            ]
        )
    else:
        oracle_summary = (
            oracle_only.groupby(group_cols, dropna=False)
            .agg(
                runs=("split_id", "nunique"),
                threshold_bias_mean=("threshold_bias", "mean"),
                threshold_bias_ci95=("threshold_bias", ci95),
                threshold_abs_bias_mean=("threshold_abs_bias", "mean"),
                threshold_rmse=("threshold_bias", rmse),
                oracle_gap_risk_mean=("oracle_gap_risk", "mean"),
                oracle_gap_risk_ci95=("oracle_gap_risk", ci95),
                oracle_gap_coverage_mean=("oracle_gap_coverage", "mean"),
                oracle_gap_utility_mean=("oracle_gap_utility", "mean"),
                test_coverage_mean=("test_coverage", "mean"),
                test_selective_risk_mean=("test_selective_risk", "mean"),
                test_utility_mean=("test_utility", "mean"),
            )
            .reset_index()
            .sort_values(group_cols)
        )
    return merged, oracle_summary


def build_robustness_tables(multi_run):
    df = multi_run.copy()
    if df.empty:
        empty = pd.DataFrame()
        return empty, empty, empty, empty

    df["size_regime"] = pd.cut(
        pd.to_numeric(df["val_size"], errors="coerce"),
        bins=[-np.inf, 100, 500, np.inf],
        labels=["small", "medium", "large"],
    ).astype(str)

    df["imbalance_regime"] = pd.cut(
        pd.to_numeric(df["requested_prevalence"], errors="coerce"),
        bins=[-np.inf, 0.1, 0.2, np.inf],
        labels=["severe_imbalance", "moderate_imbalance", "balanced_or_near"],
    ).astype(str)

    for col in [
        "violation_rate",
        "degenerate_rate",
        "threshold_std",
        "selective_risk_std",
        "coverage_std",
        "coverage_mean",
        "selective_risk_mean",
        "selective_accuracy_mean",
        "runs",
    ]:
        df = ensure_column(df, col, np.nan)

    df["norm_violation"] = safe_minmax(df["violation_rate"])
    df["norm_degenerate"] = safe_minmax(df["degenerate_rate"])
    df["norm_threshold_std"] = safe_minmax(df["threshold_std"])
    df["norm_risk_std"] = safe_minmax(df["selective_risk_std"])
    df["norm_coverage_std"] = safe_minmax(df["coverage_std"])
    df["robustness_score"] = (
        0.35 * df["norm_violation"]
        + 0.20 * df["norm_degenerate"]
        + 0.20 * df["norm_threshold_std"]
        + 0.15 * df["norm_risk_std"]
        + 0.10 * df["norm_coverage_std"]
    )

    robustness_summary = (
        df.groupby(
            [
                "dataset",
                "dataset_kind",
                "model_family",
                "calibration_method",
                "estimator",
                "val_size",
                "requested_prevalence",
            ],
            dropna=False,
        )
        .agg(
            runs=("runs", "sum"),
            violation_rate_mean=("violation_rate", "mean"),
            degenerate_rate_mean=("degenerate_rate", "mean"),
            threshold_std_mean=("threshold_std", "mean"),
            selective_risk_std_mean=("selective_risk_std", "mean"),
            coverage_std_mean=("coverage_std", "mean"),
            robustness_score_mean=("robustness_score", "mean"),
            coverage_mean=("coverage_mean", "mean"),
            selective_risk_mean=("selective_risk_mean", "mean"),
            selective_accuracy_mean=("selective_accuracy_mean", "mean"),
        )
        .reset_index()
        .sort_values(
            ["dataset", "model_family", "val_size", "requested_prevalence", "robustness_score_mean", "estimator"]
        )
    )

    recommendation_table = (
        df.groupby(["size_regime", "imbalance_regime", "calibration_method", "estimator"], dropna=False)
        .agg(
            conditions=("dataset", "size"),
            runs=("runs", "sum"),
            violation_rate_mean=("violation_rate", "mean"),
            degenerate_rate_mean=("degenerate_rate", "mean"),
            threshold_std_mean=("threshold_std", "mean"),
            selective_risk_std_mean=("selective_risk_std", "mean"),
            coverage_std_mean=("coverage_std", "mean"),
            coverage_mean=("coverage_mean", "mean"),
            selective_risk_mean=("selective_risk_mean", "mean"),
            selective_accuracy_mean=("selective_accuracy_mean", "mean"),
            robustness_score_mean=("robustness_score", "mean"),
        )
        .reset_index()
    )

    recommendation_table["rank_within_regime"] = (
        recommendation_table.groupby(["size_regime", "imbalance_regime", "calibration_method"], dropna=False)[
            "robustness_score_mean"
        ]
        .rank(method="dense", ascending=True)
    )

    recommendations = (
        recommendation_table.sort_values(
            ["size_regime", "imbalance_regime", "calibration_method", "rank_within_regime", "robustness_score_mean"]
        )
        .groupby(["size_regime", "imbalance_regime", "calibration_method"], as_index=False)
        .first()
        .sort_values(["size_regime", "imbalance_regime", "calibration_method"])
    )

    overall = (
        recommendation_table.groupby("estimator", dropna=False)
        .agg(
            conditions=("conditions", "sum"),
            runs=("runs", "sum"),
            robustness_score_mean=("robustness_score_mean", "mean"),
            violation_rate_mean=("violation_rate_mean", "mean"),
            degenerate_rate_mean=("degenerate_rate_mean", "mean"),
            threshold_std_mean=("threshold_std_mean", "mean"),
            selective_risk_std_mean=("selective_risk_std_mean", "mean"),
        )
        .reset_index()
        .sort_values(["robustness_score_mean", "violation_rate_mean", "threshold_std_mean", "estimator"])
    )

    return df, robustness_summary, recommendations, overall


def build_real_data_sanity(task03_results, threshold_with_meta):
    rows = []
    dataset_name = task03_results.get("dataset", {}).get("name", "rotten_tomatoes")
    for metric_name, metric_values in task03_results.get("metrics", {}).items():
        rows.append(
            {
                "dataset": dataset_name,
                "split_name": metric_name,
                "accuracy": metric_values.get("accuracy", np.nan),
                "brier_score": metric_values.get("brier_score", np.nan),
                "log_loss": metric_values.get("log_loss", np.nan),
                "ece_15": metric_values.get("ece_15", np.nan),
                "mean_entropy_bits": metric_values.get("mean_entropy_bits", np.nan),
                "roc_auc": metric_values.get("roc_auc", np.nan),
            }
        )
    metrics_df = pd.DataFrame(rows)

    if threshold_with_meta.empty or "dataset" not in threshold_with_meta.columns:
        return metrics_df, pd.DataFrame()

    text_threshold = threshold_with_meta[threshold_with_meta["dataset"] == dataset_name].copy()
    if text_threshold.empty:
        return metrics_df, pd.DataFrame()

    threshold_summary = (
        text_threshold.groupby(
            ["model_family", "calibration_method", "estimator", "target_type", "target_value"],
            dropna=False,
        )
        .agg(
            threshold_mean=("threshold", "mean"),
            test_coverage_mean=("test_coverage", "mean"),
            test_selective_risk_mean=("test_selective_risk", "mean"),
            test_utility_mean=("test_utility", "mean"),
        )
        .reset_index()
        .sort_values(["calibration_method", "estimator", "target_type", "target_value"])
    )
    return metrics_df, threshold_summary


def plot_threshold_bias_rmse(oracle_summary, figures_dir):
    if oracle_summary.empty:
        return None

    plot_df = (
        oracle_summary.groupby(["validation_size", "estimator", "target_type"], dropna=False)
        .agg(
            threshold_bias_mean=("threshold_bias_mean", "mean"),
            threshold_rmse=("threshold_rmse", "mean"),
        )
        .reset_index()
    )
    plot_df = plot_df.dropna(subset=["validation_size"])
    if plot_df.empty:
        return None

    estimators = sorted(plot_df["estimator"].dropna().astype(str).unique().tolist())
    target_types = sorted(plot_df["target_type"].dropna().astype(str).unique().tolist())
    palette = estimator_palette(estimators)

    fig, axes = plt.subplots(2, max(1, len(target_types)), figsize=(5 * max(1, len(target_types)), 8), sharex=True)
    axes = np.asarray(axes)
    if axes.ndim == 1:
        axes = axes.reshape(2, 1)

    for col_idx, target_type in enumerate(target_types):
        subset = plot_df[plot_df["target_type"] == target_type]
        for estimator in estimators:
            s = subset[subset["estimator"] == estimator].sort_values("validation_size")
            if s.empty:
                continue
            x = pd.to_numeric(s["validation_size"], errors="coerce").to_numpy(dtype=float)
            axes[0, col_idx].plot(x, s["threshold_bias_mean"], marker="o", label=estimator, color=palette[estimator])
            axes[1, col_idx].plot(x, s["threshold_rmse"], marker="o", label=estimator, color=palette[estimator])
        axes[0, col_idx].axhline(0.0, color="black", linewidth=0.8, alpha=0.5)
        axes[0, col_idx].set_title(f"{target_type.capitalize()} target")
        axes[0, col_idx].set_ylabel("Threshold bias")
        axes[1, col_idx].set_ylabel("Threshold RMSE")
        axes[1, col_idx].set_xlabel("Validation size")

    handles, labels = axes[0, 0].get_legend_handles_labels()
    if handles:
        fig.legend(handles, labels, loc="upper center", ncol=min(4, len(labels)), frameon=False)
    fig.suptitle("Threshold Bias and RMSE vs Validation Size", y=0.98)
    fig.tight_layout(rect=[0, 0, 1, 0.95])
    path = figures_dir / "threshold_bias_rmse_vs_validation_size.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_risk_coverage_tradeoff(threshold_with_meta, figures_dir):
    if threshold_with_meta.empty:
        return None

    plot_df = (
        threshold_with_meta.groupby(["estimator", "target_type", "target_value"], dropna=False)
        .agg(
            coverage_mean=("test_coverage", "mean"),
            risk_mean=("test_selective_risk", "mean"),
        )
        .reset_index()
    )
    plot_df = plot_df[plot_df["target_type"] == "risk"].copy()
    if plot_df.empty:
        return None

    estimators = sorted(plot_df["estimator"].dropna().astype(str).unique().tolist())
    palette = estimator_palette(estimators)

    fig, ax = plt.subplots(figsize=(8, 6))
    for estimator in estimators:
        s = plot_df[plot_df["estimator"] == estimator].sort_values("target_value")
        if s.empty:
            continue
        ax.plot(s["coverage_mean"], s["risk_mean"], marker="o", label=estimator, color=palette[estimator])
        for _, row in s.iterrows():
            tv = pd.to_numeric(row["target_value"], errors="coerce")
            if np.isfinite(tv):
                ax.annotate(f"{tv:.2f}", (row["coverage_mean"], row["risk_mean"]), fontsize=7, alpha=0.75)

    ax.set_xlabel("Test coverage")
    ax.set_ylabel("Selective risk")
    ax.set_title("Risk-Coverage Tradeoff")
    ax.legend(frameon=False, ncol=2)
    fig.tight_layout()
    path = figures_dir / "risk_coverage_tradeoff.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_utility_vs_validation_size(threshold_with_meta, figures_dir):
    if threshold_with_meta.empty:
        return None
    if "validation_size" not in threshold_with_meta.columns:
        return None

    plot_df = (
        threshold_with_meta.groupby(["validation_size", "estimator", "target_type"], dropna=False)
        .agg(test_utility_mean=("test_utility", "mean"))
        .reset_index()
    )
    plot_df = plot_df[(plot_df["target_type"] == "risk") & plot_df["validation_size"].notna()].copy()
    if plot_df.empty:
        return None

    estimators = sorted(plot_df["estimator"].dropna().astype(str).unique().tolist())
    palette = estimator_palette(estimators)

    fig, ax = plt.subplots(figsize=(8, 6))
    for estimator in estimators:
        s = plot_df[plot_df["estimator"] == estimator].sort_values("validation_size")
        if s.empty:
            continue
        x = pd.to_numeric(s["validation_size"], errors="coerce").to_numpy(dtype=float)
        ax.plot(x, s["test_utility_mean"], marker="o", label=estimator, color=palette[estimator])

    ax.set_xlabel("Validation size")
    ax.set_ylabel("Mean test utility")
    ax.set_title("Utility vs Validation Size for Risk Targets")
    ax.legend(frameon=False, ncol=2)
    fig.tight_layout()
    path = figures_dir / "utility_vs_validation_size.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_violation_heatmaps(violation_df, figures_dir):
    if violation_df.empty:
        return None

    plot_df = (
        violation_df.groupby(["estimator", "val_size", "requested_prevalence"], dropna=False)
        .agg(violation_rate=("violation_rate", "mean"))
        .reset_index()
    )
    if plot_df.empty:
        return None

    estimators = sorted(plot_df["estimator"].dropna().astype(str).unique().tolist())
    ncols = 2
    nrows = int(math.ceil(max(1, len(estimators)) / ncols))

    fig, axes = plt.subplots(nrows, ncols, figsize=(10, 4 * nrows), squeeze=False)
    all_values = pd.to_numeric(plot_df["violation_rate"], errors="coerce").to_numpy(dtype=float)
    finite = all_values[np.isfinite(all_values)]
    vmin = float(finite.min()) if finite.size else 0.0
    vmax = float(finite.max()) if finite.size else 1.0
    image = None

    for ax in axes.ravel():
        ax.axis("off")

    for idx, estimator in enumerate(estimators):
        ax = axes[idx // ncols, idx % ncols]
        ax.axis("on")
        pivot = (
            plot_df[plot_df["estimator"] == estimator]
            .pivot_table(index="requested_prevalence", columns="val_size", values="violation_rate", aggfunc="mean")
            .sort_index(ascending=False)
        )
        if pivot.empty:
            ax.set_title(estimator)
            continue
        image = ax.imshow(pivot.values, aspect="auto", cmap="magma", vmin=vmin, vmax=vmax)
        ax.set_title(estimator)
        ax.set_xlabel("Validation size")
        ax.set_ylabel("Requested prevalence")
        ax.set_xticks(range(len(pivot.columns)))
        ax.set_xticklabels([str(int(x)) if pd.notna(x) else "NA" for x in pivot.columns])
        ax.set_yticks(range(len(pivot.index)))
        ax.set_yticklabels([f"{float(x):.2f}" if pd.notna(x) else "NA" for x in pivot.index])
        for i in range(pivot.shape[0]):
            for j in range(pivot.shape[1]):
                val = pivot.values[i, j]
                label = "" if not np.isfinite(val) else f"{val:.2f}"
                ax.text(j, i, label, ha="center", va="center", color="white", fontsize=7)

    if image is not None:
        fig.colorbar(image, ax=axes.ravel().tolist(), shrink=0.9, label="Violation rate")
    fig.suptitle("Constraint-Violation Heatmaps", y=0.98)
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    path = figures_dir / "constraint_violation_heatmaps.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_sampling_distribution_summary(multi_run, figures_dir):
    if multi_run.empty:
        return None

    plot_df = (
        multi_run.groupby(["val_size", "estimator"], dropna=False)
        .agg(
            threshold_mean=("threshold_mean", "mean"),
            threshold_std=("threshold_std", "mean"),
        )
        .reset_index()
    )
    plot_df = plot_df.dropna(subset=["val_size"])
    if plot_df.empty:
        return None

    estimators = sorted(plot_df["estimator"].dropna().astype(str).unique().tolist())
    palette = estimator_palette(estimators)

    fig, ax = plt.subplots(figsize=(8, 6))
    for estimator in estimators:
        s = plot_df[plot_df["estimator"] == estimator].sort_values("val_size")
        if s.empty:
            continue
        x = pd.to_numeric(s["val_size"], errors="coerce").to_numpy(dtype=float)
        y = pd.to_numeric(s["threshold_mean"], errors="coerce").to_numpy(dtype=float)
        band = pd.to_numeric(s["threshold_std"], errors="coerce").fillna(0.0).to_numpy(dtype=float)
        ax.plot(x, y, marker="o", label=estimator, color=palette[estimator])
        ax.fill_between(x, y - band, y + band, color=palette[estimator], alpha=0.18)

    ax.set_xlabel("Validation size")
    ax.set_ylabel("Threshold mean ± 1 SD")
    ax.set_title("Sampling-Distribution Summary of Threshold Estimates")
    ax.legend(frameon=False, ncol=2)
    fig.tight_layout()
    path = figures_dir / "sampling_distribution_summary.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_real_data_sanity(real_threshold_summary, figures_dir):
    if real_threshold_summary.empty:
        return None

    plot_df = real_threshold_summary[real_threshold_summary["target_type"] == "risk"].copy()
    if plot_df.empty:
        return None

    estimators = sorted(plot_df["estimator"].dropna().astype(str).unique().tolist())
    palette = estimator_palette(estimators)

    fig, ax = plt.subplots(figsize=(8, 6))
    for estimator in estimators:
        s = plot_df[plot_df["estimator"] == estimator].sort_values("target_value")
        if s.empty:
            continue
        ax.plot(s["target_value"], s["test_selective_risk_mean"], marker="o", label=estimator, color=palette[estimator])

    ideal_x = np.sort(pd.to_numeric(plot_df["target_value"], errors="coerce").dropna().unique())
    if ideal_x.size:
        ax.plot(ideal_x, ideal_x, linestyle="--", color="black", linewidth=1.0, alpha=0.7, label="ideal y=x")

    ax.set_xlabel("Target risk")
    ax.set_ylabel("Achieved test selective risk")
    ax.set_title("Real-Data Sanity Check")
    ax.legend(frameon=False, ncol=2)
    fig.tight_layout()
    path = figures_dir / "real_data_sanity_check.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def summarize_findings(recommendations, overall_robustness, oracle_summary):
    finding_rows = []

    if not overall_robustness.empty:
        best = overall_robustness.iloc[0].to_dict()
        finding_rows.append(
            {
                "finding_type": "overall_best_estimator",
                "estimator": best.get("estimator"),
                "detail": "Lowest mean robustness score across task-05 regimes",
                "robustness_score_mean": best.get("robustness_score_mean"),
                "violation_rate_mean": best.get("violation_rate_mean"),
                "threshold_std_mean": best.get("threshold_std_mean"),
            }
        )

    if not recommendations.empty:
        for _, row in recommendations.iterrows():
            finding_rows.append(
                {
                    "finding_type": "regime_recommendation",
                    "estimator": row.get("estimator"),
                    "detail": f"{row.get('size_regime')} validation / {row.get('imbalance_regime')} / calibration={row.get('calibration_method')}",
                    "robustness_score_mean": row.get("robustness_score_mean"),
                    "violation_rate_mean": row.get("violation_rate_mean"),
                    "threshold_std_mean": row.get("threshold_std_mean"),
                }
            )

    if not oracle_summary.empty:
        oracle_best = (
            oracle_summary.groupby("estimator", dropna=False)
            .agg(
                threshold_rmse_mean=("threshold_rmse", "mean"),
                oracle_gap_risk_abs_mean=(
                    "oracle_gap_risk_mean",
                    lambda s: float(np.nanmean(np.abs(pd.to_numeric(s, errors="coerce")))),
                ),
            )
            .reset_index()
            .sort_values(["threshold_rmse_mean", "oracle_gap_risk_abs_mean", "estimator"])
        )
        if not oracle_best.empty:
            row = oracle_best.iloc[0].to_dict()
            finding_rows.append(
                {
                    "finding_type": "oracle_gap_best_estimator",
                    "estimator": row.get("estimator"),
                    "detail": "Lowest average synthetic threshold RMSE",
                    "threshold_rmse_mean": row.get("threshold_rmse_mean"),
                    "oracle_gap_risk_abs_mean": row.get("oracle_gap_risk_abs_mean"),
                }
            )

    return pd.DataFrame(finding_rows)


def main():
    setup_plot_style()
    paths = determine_paths()
    results_path = paths["out_dir"] / "results.json"

    try:
        safe_print(f"Task directory: {paths['task_dir']}")
        safe_print("Starting final aggregation and figure generation...")
        inputs = load_inputs(paths)

        safe_print("Building summary tables...")
        calibration_summary = build_calibration_summary(inputs["task02_metrics"], inputs["task03_results"])
        text_manifest = build_text_manifest(inputs["task03_results"], inputs["raw_val_preds"])
        threshold_with_meta, oracle_summary = build_threshold_analysis(
            inputs["threshold_benchmark"],
            inputs["oracle_thresholds"],
            inputs["split_manifest"],
            text_manifest,
        )
        multi_run_scored, robustness_summary, recommendations, overall_robustness = build_robustness_tables(
            inputs["multi_run"]
        )
        real_metrics, real_threshold_summary = build_real_data_sanity(inputs["task03_results"], threshold_with_meta)
        findings = summarize_findings(recommendations, overall_robustness, oracle_summary)

        table_paths = {
            "calibration_summary_csv": save_csv(calibration_summary, paths["tables_dir"] / "calibration_summary.csv"),
            "threshold_analysis_full_csv": save_csv(threshold_with_meta, paths["tables_dir"] / "threshold_analysis_full.csv"),
            "synthetic_oracle_summary_csv": save_csv(oracle_summary, paths["tables_dir"] / "synthetic_oracle_summary.csv"),
            "multi_run_scored_csv": save_csv(multi_run_scored, paths["tables_dir"] / "multi_run_scored.csv"),
            "robustness_summary_csv": save_csv(robustness_summary, paths["tables_dir"] / "robustness_summary.csv"),
            "practical_recommendations_csv": save_csv(recommendations, paths["tables_dir"] / "practical_recommendations.csv"),
            "overall_robustness_ranking_csv": save_csv(
                overall_robustness, paths["tables_dir"] / "overall_robustness_ranking.csv"
            ),
            "real_data_metrics_csv": save_csv(real_metrics, paths["tables_dir"] / "real_data_metrics.csv"),
            "real_data_threshold_summary_csv": save_csv(
                real_threshold_summary, paths["tables_dir"] / "real_data_threshold_summary.csv"
            ),
            "key_findings_csv": save_csv(findings, paths["tables_dir"] / "key_findings.csv"),
        }

        safe_print("Generating figures...")
        figure_paths = {
            "threshold_bias_rmse_vs_validation_size_png": plot_threshold_bias_rmse(oracle_summary, paths["figures_dir"]),
            "risk_coverage_tradeoff_png": plot_risk_coverage_tradeoff(threshold_with_meta, paths["figures_dir"]),
            "utility_vs_validation_size_png": plot_utility_vs_validation_size(threshold_with_meta, paths["figures_dir"]),
            "constraint_violation_heatmaps_png": plot_violation_heatmaps(inputs["violation"], paths["figures_dir"]),
            "sampling_distribution_summary_png": plot_sampling_distribution_summary(inputs["multi_run"], paths["figures_dir"]),
            "real_data_sanity_check_png": plot_real_data_sanity(real_threshold_summary, paths["figures_dir"]),
        }
        figure_paths = {k: v for k, v in figure_paths.items() if v is not None}

        safe_print("Preparing machine-readable summary...")
        top_recommendations = recommendations.head(12).to_dict(orient="records") if not recommendations.empty else []
        top_overall = overall_robustness.head(8).to_dict(orient="records") if not overall_robustness.empty else []
        top_oracle = (
            oracle_summary.sort_values(["threshold_rmse", "threshold_abs_bias_mean", "estimator"])
            .head(12)
            .to_dict(orient="records")
            if not oracle_summary.empty
            else []
        )

        summary = {
            "datasets_in_threshold_benchmark": sorted(
                threshold_with_meta["dataset"].dropna().astype(str).unique().tolist()
            )
            if "dataset" in threshold_with_meta.columns
            else [],
            "datasets_in_multi_run": sorted(inputs["multi_run"]["dataset"].dropna().astype(str).unique().tolist())
            if not inputs["multi_run"].empty and "dataset" in inputs["multi_run"].columns
            else [],
            "estimators": sorted(threshold_with_meta["estimator"].dropna().astype(str).unique().tolist())
            if "estimator" in threshold_with_meta.columns
            else [],
            "model_families": sorted(threshold_with_meta["model_family"].dropna().astype(str).unique().tolist())
            if "model_family" in threshold_with_meta.columns
            else [],
            "calibration_methods": sorted(
                threshold_with_meta["calibration_method"].dropna().astype(str).unique().tolist()
            )
            if "calibration_method" in threshold_with_meta.columns
            else [],
            "n_threshold_rows": int(threshold_with_meta.shape[0]),
            "n_oracle_summary_rows": int(oracle_summary.shape[0]),
            "n_multi_run_rows": int(inputs["multi_run"].shape[0]),
            "best_overall_estimators": top_overall,
            "regime_recommendations": top_recommendations,
            "best_synthetic_oracle_rows": top_oracle,
            "task03_temperature": inputs["task03_results"].get("temperature_scaling", {}).get("temperature"),
            "task03_runtime_seconds": inputs["task03_results"].get("runtime", {}).get("elapsed_seconds"),
        }

        result_payload = {
            "success": True,
            "task_dir": str(paths["task_dir"]),
            "project_root": str(paths["project_dir"]),
            "artifacts": {
                "tables_dir": relpath_str(paths["tables_dir"], paths["out_dir"]),
                "figures_dir": relpath_str(paths["figures_dir"], paths["out_dir"]),
                "results_json": relpath_str(results_path, paths["out_dir"]),
                "tables": {k: relpath_str(v, paths["out_dir"]) for k, v in table_paths.items()},
                "figures": {k: relpath_str(v, paths["out_dir"]) for k, v in figure_paths.items()},
            },
            "summary": summary,
        }
        write_json(results_path, result_payload)

        safe_print(f"Wrote results to {results_path.name}")
        safe_print(f"Generated {len(table_paths)} tables and {len(figure_paths)} figures.")
    except Exception as exc:
        error_payload = {
            "success": False,
            "error": str(exc),
            "error_type": type(exc).__name__,
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(results_path, error_payload)
        except Exception:
            pass
        safe_print(f"Failed: {type(exc).__name__}: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()