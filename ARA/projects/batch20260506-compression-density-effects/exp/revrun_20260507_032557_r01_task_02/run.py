#!/usr/bin/env python3
from __future__ import annotations

import json
import math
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


import importlib.metadata as md
import inspect
import traceback
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import average_precision_score, mean_absolute_error, mean_squared_error, roc_auc_score
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.preprocessing import OneHotEncoder


SEED = 42
BOOTSTRAP_REPS = 2000
PERMUTATION_REPS = 5000
CALIBRATION_BINS = 10


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def discover_versions() -> dict[str, Any]:
    result: dict[str, Any] = {}
    for pkg in ["numpy", "pandas", "scikit-learn", "matplotlib"]:
        try:
            result[pkg] = md.version(pkg)
        except md.PackageNotFoundError:
            result[pkg] = "missing"
    try:
        result["LogisticRegression.__init__"] = str(inspect.signature(LogisticRegression.__init__))
    except Exception:
        result["LogisticRegression.__init__"] = "unavailable"
    return result


def derive_paths() -> dict[str, Path]:
    task_dir = Path(__file__).resolve().parent
    exp_dir = task_dir.parent
    return {
        "task_dir": task_dir,
        "exp_dir": exp_dir,
        "task01_dir": exp_dir / "revrun_20260507_032557_r01_task_01",
        "task02_dir": exp_dir / "task_02",
        "task04_dir": exp_dir / "task_04",
        "task05_dir": exp_dir / "task_05",
        "prior_task02_dir": exp_dir / "revrun_20260507_014007_r01_task_02",
        "prior_task03_dir": exp_dir / "revrun_20260507_014007_r01_task_03",
    }


def choose_existing(paths: list[Path]) -> Path | None:
    for path in paths:
        if path.exists():
            return path
    return None


def load_csv(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    safe_print(f"[load] {path}: rows={len(df)} cols={list(df.columns)}")
    return df


def load_jsonl(path: Path) -> pd.DataFrame:
    rows = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    df = pd.DataFrame(rows)
    safe_print(f"[load] {path}: rows={len(df)} cols={list(df.columns)}")
    return df


def find_prefixed_columns(columns: list[str], prefixes: tuple[str, ...]) -> list[str]:
    return sorted([col for col in columns if col.startswith(prefixes)])


def normalize_method_name(value: Any) -> str:
    text = str(value).strip().lower()
    aliases = {
        "nominal_only": "nominal_only",
        "nominal_ratio": "nominal_only",
        "realized_only": "realized_only",
        "realized_retention": "realized_only",
    }
    return aliases.get(text, text)


def identify_numeric_column(df: pd.DataFrame, candidates: list[str]) -> str | None:
    for col in candidates:
        if col in df.columns:
            return col
    return None


def bootstrap_ci(values: np.ndarray, alpha: float = 0.05) -> tuple[float, float]:
    return float(np.quantile(values, alpha / 2.0)), float(np.quantile(values, 1.0 - alpha / 2.0))


def safe_auc(y_true: np.ndarray, y_score: np.ndarray) -> float | None:
    if y_true.size == 0 or np.unique(y_true).size < 2:
        return None
    try:
        return float(roc_auc_score(y_true, y_score))
    except Exception:
        return None


def safe_auprc(y_true: np.ndarray, y_score: np.ndarray) -> float | None:
    if y_true.size == 0 or np.unique(y_true).size < 2:
        return None
    try:
        return float(average_precision_score(y_true, y_score))
    except Exception:
        return None


def rmse_value(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    return float(math.sqrt(mean_squared_error(y_true, y_pred)))


def build_feature_frame(
    df: pd.DataFrame,
    base_feature: str,
    covariate_cols: list[str],
    encoder: OneHotEncoder | None = None,
    fit_encoder: bool = False,
) -> tuple[np.ndarray, OneHotEncoder | None, list[str]]:
    numeric = df[[base_feature]].astype(float).to_numpy()
    if not covariate_cols:
        return numeric, encoder, [base_feature]
    cat_df = df[covariate_cols].fillna("missing").astype(str)
    if fit_encoder:
        try:
            encoder = OneHotEncoder(sparse_output=False, handle_unknown="ignore")
        except TypeError:
            encoder = OneHotEncoder(sparse=False, handle_unknown="ignore")
        encoded = encoder.fit_transform(cat_df)
    else:
        if encoder is None:
            raise ValueError("encoder is required when fit_encoder=False")
        encoded = encoder.transform(cat_df)
    feature_names = [base_feature]
    try:
        feature_names.extend(list(encoder.get_feature_names_out(covariate_cols)))
    except Exception:
        feature_names.extend([f"covariate_{i}" for i in range(encoded.shape[1])])
    return np.concatenate([numeric, encoded], axis=1), encoder, feature_names


def cross_validated_predictions(
    df: pd.DataFrame,
    feature_col: str,
    covariate_cols: list[str],
    group_col: str,
    y_reg_col: str,
    y_cls_col: str,
    random_state: int,
) -> pd.DataFrame:
    logo = LeaveOneGroupOut()
    groups = df[group_col].astype(str).to_numpy()
    y_reg = df[y_reg_col].astype(float).to_numpy()
    y_cls = df[y_cls_col].astype(int).to_numpy()
    reg_preds = np.full(len(df), np.nan, dtype=float)
    cls_preds = np.full(len(df), np.nan, dtype=float)
    feature_names: list[str] = []
    for train_idx, test_idx in logo.split(df, groups=groups):
        train_df = df.iloc[train_idx].copy()
        test_df = df.iloc[test_idx].copy()
        x_train, encoder, feature_names = build_feature_frame(train_df, feature_col, covariate_cols, fit_encoder=True)
        x_test, _, _ = build_feature_frame(test_df, feature_col, covariate_cols, encoder=encoder, fit_encoder=False)
        reg = LinearRegression()
        reg.fit(x_train, y_reg[train_idx])
        reg_preds[test_idx] = reg.predict(x_test)
        if np.unique(y_cls[train_idx]).size >= 2:
            clf = LogisticRegression(
                random_state=random_state,
                max_iter=1000,
                solver="lbfgs",
                class_weight="balanced",
            )
            clf.fit(x_train, y_cls[train_idx])
            cls_preds[test_idx] = clf.predict_proba(x_test)[:, 1]
        else:
            cls_preds[test_idx] = float(np.mean(y_cls[train_idx]))
    out = df.copy()
    out["pred_reg"] = reg_preds
    out["pred_cls"] = cls_preds
    out.attrs["feature_names"] = feature_names
    return out


def metric_point_estimates(df: pd.DataFrame, cls_col: str, reg_col: str) -> dict[str, float | None]:
    y_cls = df[cls_col].astype(int).to_numpy()
    y_reg = df[reg_col].astype(float).to_numpy()
    pred_cls = df["pred_cls"].astype(float).to_numpy()
    pred_reg = df["pred_reg"].astype(float).to_numpy()
    return {
        "auroc": safe_auc(y_cls, pred_cls),
        "auprc": safe_auprc(y_cls, pred_cls),
        "mae": float(mean_absolute_error(y_reg, pred_reg)),
        "rmse": rmse_value(y_reg, pred_reg),
    }


def paired_bootstrap_and_tests(
    left_df: pd.DataFrame,
    right_df: pd.DataFrame,
    cls_col: str,
    reg_col: str,
    rng: np.random.Generator,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    merged = left_df.merge(
        right_df,
        on=["dataset", "example_id", "nominal_ratio"],
        suffixes=("_nominal", "_realized"),
        how="inner",
    )
    if merged.empty:
        raise ValueError("No overlapping rows between nominal-only and realized-only predictions")
    y_cls = merged[f"{cls_col}_nominal"].astype(int).to_numpy()
    y_reg = merged[f"{reg_col}_nominal"].astype(float).to_numpy()
    nominal_cls = merged["pred_cls_nominal"].astype(float).to_numpy()
    realized_cls = merged["pred_cls_realized"].astype(float).to_numpy()
    nominal_reg = merged["pred_reg_nominal"].astype(float).to_numpy()
    realized_reg = merged["pred_reg_realized"].astype(float).to_numpy()
    n = len(merged)
    idx = np.arange(n)

    observed = {
        "auroc": (safe_auc(y_cls, nominal_cls), safe_auc(y_cls, realized_cls)),
        "auprc": (safe_auprc(y_cls, nominal_cls), safe_auprc(y_cls, realized_cls)),
        "mae": (
            float(mean_absolute_error(y_reg, nominal_reg)),
            float(mean_absolute_error(y_reg, realized_reg)),
        ),
        "rmse": (rmse_value(y_reg, nominal_reg), rmse_value(y_reg, realized_reg)),
    }

    boot_diffs: dict[str, list[float]] = {k: [] for k in observed}
    for _ in range(BOOTSTRAP_REPS):
        sample_idx = rng.choice(idx, size=n, replace=True)
        ys_cls = y_cls[sample_idx]
        ys_reg = y_reg[sample_idx]
        n_cls = nominal_cls[sample_idx]
        r_cls = realized_cls[sample_idx]
        n_reg = nominal_reg[sample_idx]
        r_reg = realized_reg[sample_idx]
        auc_n = safe_auc(ys_cls, n_cls)
        auc_r = safe_auc(ys_cls, r_cls)
        ap_n = safe_auprc(ys_cls, n_cls)
        ap_r = safe_auprc(ys_cls, r_cls)
        if auc_n is not None and auc_r is not None:
            boot_diffs["auroc"].append(auc_r - auc_n)
        if ap_n is not None and ap_r is not None:
            boot_diffs["auprc"].append(ap_r - ap_n)
        boot_diffs["mae"].append(float(mean_absolute_error(ys_reg, r_reg) - mean_absolute_error(ys_reg, n_reg)))
        boot_diffs["rmse"].append(float(rmse_value(ys_reg, r_reg) - rmse_value(ys_reg, n_reg)))

    rows = []
    summary: dict[str, Any] = {"n_paired_rows": n, "metrics": {}}
    better_direction = {"auroc": "higher", "auprc": "higher", "mae": "lower", "rmse": "lower"}
    for metric_name, (nominal_value, realized_value) in observed.items():
        diff = None if nominal_value is None or realized_value is None else float(realized_value - nominal_value)
        boot_arr = np.asarray(boot_diffs[metric_name], dtype=float)
        ci_low = None
        ci_high = None
        if boot_arr.size:
            ci_low, ci_high = bootstrap_ci(boot_arr)
        if metric_name in {"auroc", "auprc"}:
            perm_diffs = []
            for _ in range(PERMUTATION_REPS):
                swap = rng.random(n) < 0.5
                a = nominal_cls.copy()
                b = realized_cls.copy()
                temp = a[swap].copy()
                a[swap] = b[swap]
                b[swap] = temp
                metric_a = safe_auc(y_cls, a) if metric_name == "auroc" else safe_auprc(y_cls, a)
                metric_b = safe_auc(y_cls, b) if metric_name == "auroc" else safe_auprc(y_cls, b)
                if metric_a is not None and metric_b is not None:
                    perm_diffs.append(metric_b - metric_a)
        else:
            signed = realized_reg - nominal_reg
            perm_diffs = []
            for _ in range(PERMUTATION_REPS):
                signs = rng.choice([-1.0, 1.0], size=n)
                pseudo_realized = nominal_reg + signs * signed
                if metric_name == "mae":
                    perm_diffs.append(float(mean_absolute_error(y_reg, pseudo_realized) - mean_absolute_error(y_reg, nominal_reg)))
                else:
                    perm_diffs.append(float(rmse_value(y_reg, pseudo_realized) - rmse_value(y_reg, nominal_reg)))
        perm_arr = np.asarray(perm_diffs, dtype=float)
        p_value = None
        if diff is not None and perm_arr.size:
            p_value = float((np.sum(np.abs(perm_arr) >= abs(diff)) + 1.0) / (perm_arr.size + 1.0))
        rows.append(
            {
                "metric": metric_name,
                "better_direction": better_direction[metric_name],
                "nominal_only_point_estimate": nominal_value,
                "realized_only_point_estimate": realized_value,
                "realized_minus_nominal": diff,
                "paired_bootstrap_ci_low": ci_low,
                "paired_bootstrap_ci_high": ci_high,
                "paired_permutation_pvalue": p_value,
                "n_bootstrap_valid": int(boot_arr.size),
                "n_permutation_valid": int(perm_arr.size),
            }
        )
        summary["metrics"][metric_name] = rows[-1]
    return pd.DataFrame(rows), summary


def compute_calibration(df: pd.DataFrame, cls_col: str) -> tuple[dict[str, Any], plt.Figure]:
    y_true = df[cls_col].astype(int).to_numpy()
    y_prob = np.clip(df["pred_cls"].astype(float).to_numpy(), 1e-6, 1 - 1e-6)
    brier = float(np.mean((y_true - y_prob) ** 2))
    prevalence = float(np.mean(y_true))
    uncertainty = prevalence * (1.0 - prevalence)
    resolution = float(np.var(y_prob))
    ece_df = pd.DataFrame({"y_true": y_true, "y_prob": y_prob})
    ece_df["bin"] = pd.qcut(ece_df["y_prob"], q=min(CALIBRATION_BINS, len(ece_df)), duplicates="drop")
    grouped = ece_df.groupby("bin", observed=False)
    bin_rows = []
    ece = 0.0
    mce = 0.0
    for bin_key, group in grouped:
        if group.empty:
            continue
        mean_prob = float(group["y_prob"].mean())
        frac_pos = float(group["y_true"].mean())
        weight = float(len(group) / len(ece_df))
        gap = abs(mean_prob - frac_pos)
        ece += weight * gap
        mce = max(mce, gap)
        bin_rows.append(
            {
                "bin": str(bin_key),
                "n": int(len(group)),
                "mean_predicted_probability": mean_prob,
                "observed_event_rate": frac_pos,
                "abs_gap": gap,
            }
        )
    try:
        curve_true, curve_pred = calibration_curve(y_true, y_prob, n_bins=min(CALIBRATION_BINS, len(np.unique(y_prob))), strategy="quantile")
    except Exception:
        curve_true = np.asarray([])
        curve_pred = np.asarray([])
    order = np.argsort(y_prob)
    iso = IsotonicRegression(out_of_bounds="clip")
    iso_fit = iso.fit(y_prob[order], y_true[order])
    iso_pred = np.clip(iso_fit.predict(y_prob), 0.0, 1.0)
    calibrated_brier = float(np.mean((y_true - iso_pred) ** 2))
    summary = {
        "n_rows": int(len(df)),
        "prevalence": prevalence,
        "brier_score": brier,
        "isotonic_brier_score": calibrated_brier,
        "ece": float(ece),
        "mce": float(mce),
        "uncertainty": float(uncertainty),
        "resolution_proxy_variance": resolution,
        "bin_summary": bin_rows,
    }

    fig, ax = plt.subplots(1, 1, figsize=(6.5, 5.5))
    ax.plot([0, 1], [0, 1], linestyle="--", color="gray", linewidth=1.0, label="Perfect calibration")
    if curve_pred.size and curve_true.size:
        ax.plot(curve_pred, curve_true, marker="o", color="#1f77b4", linewidth=1.8, label="Observed")
    ax.scatter(y_prob, y_true + np.random.default_rng(SEED).normal(0.0, 0.01, size=len(y_true)), s=8, alpha=0.08, color="#7f7f7f")
    ax.set_xlabel("Predicted event probability")
    ax.set_ylabel("Observed event rate")
    ax.set_title("Reliability plot for realized-retention event model")
    ax.legend(frameon=False)
    ax.set_xlim(0, 1)
    ax.set_ylim(-0.02, 1.02)
    fig.tight_layout()
    return summary, fig


def controlled_analysis(
    df: pd.DataFrame,
    group_col: str,
    cls_col: str,
    reg_col: str,
    nominal_feature: str,
    realized_feature: str,
    covariate_cols: list[str],
) -> pd.DataFrame:
    rows = []
    specs = [
        ("regression_event", "logistic", nominal_feature, []),
        ("regression_event", "logistic", realized_feature, []),
        ("regression_event", "logistic", nominal_feature, covariate_cols),
        ("regression_event", "logistic", realized_feature, covariate_cols),
        ("qa_drop_f1", "linear", nominal_feature, []),
        ("qa_drop_f1", "linear", realized_feature, []),
        ("qa_drop_f1", "linear", nominal_feature, covariate_cols),
        ("qa_drop_f1", "linear", realized_feature, covariate_cols),
    ]
    groups = df[group_col].astype(str).to_numpy()
    for outcome_name, model_family, feature_col, covars in specs:
        pred_df = cross_validated_predictions(
            df=df,
            feature_col=feature_col,
            covariate_cols=covars,
            group_col=group_col,
            y_reg_col=reg_col,
            y_cls_col=cls_col,
            random_state=SEED,
        )
        point_metrics = metric_point_estimates(pred_df, cls_col=cls_col, reg_col=reg_col)
        x_all, encoder, feature_names = build_feature_frame(df, feature_col, covars, fit_encoder=True)
        feature_names = feature_names or [feature_col]
        base_idx = 0
        if model_family == "logistic":
            y = df[cls_col].astype(int).to_numpy()
            model = LogisticRegression(
                random_state=SEED,
                max_iter=1000,
                solver="lbfgs",
                class_weight="balanced",
            )
            model.fit(x_all, y)
            coef = float(model.coef_[0][base_idx])
            intercept = float(model.intercept_[0])
        else:
            y = df[reg_col].astype(float).to_numpy()
            model = LinearRegression()
            model.fit(x_all, y)
            coef = float(model.coef_[base_idx])
            intercept = float(model.intercept_)
        boot = []
        rng = np.random.default_rng(SEED + len(rows) + 100)
        for _ in range(1000):
            sample_idx = rng.choice(np.arange(len(df)), size=len(df), replace=True)
            sample_df = df.iloc[sample_idx].copy()
            if model_family == "logistic" and sample_df[cls_col].nunique() < 2:
                continue
            try:
                x_sample, _, _ = build_feature_frame(sample_df, feature_col, covars, fit_encoder=True)
                if model_family == "logistic":
                    sample_model = LogisticRegression(
                        random_state=SEED,
                        max_iter=1000,
                        solver="lbfgs",
                        class_weight="balanced",
                    )
                    sample_model.fit(x_sample, sample_df[cls_col].astype(int).to_numpy())
                    boot.append(float(sample_model.coef_[0][0]))
                else:
                    sample_model = LinearRegression()
                    sample_model.fit(x_sample, sample_df[reg_col].astype(float).to_numpy())
                    boot.append(float(sample_model.coef_[0]))
            except Exception:
                continue
        ci_low = None
        ci_high = None
        if boot:
            ci_low, ci_high = bootstrap_ci(np.asarray(boot, dtype=float))
        rows.append(
            {
                "outcome": outcome_name,
                "model_family": model_family,
                "predictor": feature_col,
                "covariates": "|".join(covars) if covars else "none",
                "n_rows": int(len(df)),
                "n_groups": int(pd.Series(groups).nunique()),
                "intercept": intercept,
                "predictor_coefficient": coef,
                "predictor_bootstrap_ci_low": ci_low,
                "predictor_bootstrap_ci_high": ci_high,
                "event_auroc": point_metrics["auroc"],
                "event_auprc": point_metrics["auprc"],
                "qa_mae": point_metrics["mae"],
                "qa_rmse": point_metrics["rmse"],
                "feature_count": int(x_all.shape[1]),
                "feature_names": "|".join(feature_names),
            }
        )
    return pd.DataFrame(rows)


def detect_extra_condition(paths: dict[str, Path]) -> dict[str, Any]:
    experiment_path = paths["task04_dir"] / "experiment_table.csv"
    result = {
        "available": False,
        "included": False,
        "condition_name": None,
        "claim_scope": "confirmatory claims remain limited to the baseline paired comparison because no extra locally labeled condition with per-example outcomes was found.",
        "evidence_path": str(experiment_path),
    }
    if not experiment_path.exists():
        return result
    experiment_df = load_csv(experiment_path)
    if "method" not in experiment_df.columns:
        return result
    methods = sorted(set(experiment_df["method"].dropna().astype(str)))
    extras = [m for m in methods if "abstractive" in m.lower() or "task03" in m.lower()]
    if extras:
        result["available"] = True
        result["condition_name"] = extras[0]
        result["claim_scope"] = (
            "A compact extra local condition exists in aggregate form, but no per-example labels/predictions were found for the current predictive repair, "
            "so the extension is treated descriptively rather than folded into the confirmatory paired tests."
        )
    return result


def plot_metric_differences(stats_df: pd.DataFrame) -> plt.Figure:
    fig, ax = plt.subplots(1, 1, figsize=(8.0, 4.8))
    order = ["auroc", "auprc", "mae", "rmse"]
    plot_df = stats_df.set_index("metric").reindex(order).reset_index()
    x = np.arange(len(plot_df))
    y = plot_df["realized_minus_nominal"].astype(float).to_numpy()
    low = plot_df["paired_bootstrap_ci_low"].astype(float).to_numpy()
    high = plot_df["paired_bootstrap_ci_high"].astype(float).to_numpy()
    err = np.vstack([y - low, high - y])
    colors = ["#2a7f62" if val >= 0 else "#b24c3d" for val in y]
    ax.bar(x, y, color=colors, alpha=0.85)
    ax.errorbar(x, y, yerr=err, fmt="none", ecolor="black", capsize=4, linewidth=1.2)
    ax.axhline(0.0, color="gray", linewidth=1.0)
    ax.set_xticks(x)
    ax.set_xticklabels(plot_df["metric"].tolist())
    ax.set_ylabel("Realized minus nominal")
    ax.set_title("Paired metric differences with bootstrap CIs")
    fig.tight_layout()
    return fig


def plot_controlled_coefficients(control_df: pd.DataFrame) -> plt.Figure:
    keep = control_df[
        control_df["predictor"].isin(["nominal_ratio", "realized_retention"])
        & control_df["covariates"].isin(["none", "dataset|compressor_family"])
        & control_df["outcome"].isin(["regression_event", "qa_drop_f1"])
    ].copy()
    keep["label"] = keep["outcome"] + " | " + keep["predictor"] + " | " + keep["covariates"]
    fig, ax = plt.subplots(1, 1, figsize=(9.5, 5.8))
    y = np.arange(len(keep))
    coef = keep["predictor_coefficient"].astype(float).to_numpy()
    low = keep["predictor_bootstrap_ci_low"].astype(float).to_numpy()
    high = keep["predictor_bootstrap_ci_high"].astype(float).to_numpy()
    err = np.vstack([coef - low, high - coef])
    ax.errorbar(coef, y, xerr=err, fmt="o", color="#1f77b4", ecolor="black", capsize=3)
    ax.axvline(0.0, color="gray", linewidth=1.0)
    ax.set_yticks(y)
    ax.set_yticklabels(keep["label"].tolist())
    ax.set_xlabel("Predictor coefficient")
    ax.set_title("Controlled predictor effects")
    fig.tight_layout()
    return fig


def save_figure(fig: plt.Figure, path: Path) -> None:
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def maybe_make_research_seed(stats_df: pd.DataFrame, control_df: pd.DataFrame) -> list[dict[str, Any]]:
    seeds = []
    metric_map = {row["metric"]: row for row in stats_df.to_dict(orient="records")}
    auroc_row = metric_map.get("auroc")
    rmse_row = metric_map.get("rmse")
    if auroc_row and rmse_row:
        auroc_gain = auroc_row.get("realized_minus_nominal")
        rmse_gain = rmse_row.get("realized_minus_nominal")
        if auroc_gain is not None and rmse_gain is not None and auroc_gain > 0 and rmse_gain >= 0:
            seeds.append(
                {
                    "title": "Ranking improves while magnitude error does not",
                    "summary": "Realized retention appears to improve event ranking relative to nominal ratio without matching improvement in continuous error, suggesting signal that is mostly ordinal rather than well-calibrated in magnitude.",
                    "seed_type": "metric_tension",
                    "trigger": {
                        "auroc_realized_minus_nominal": auroc_gain,
                        "rmse_realized_minus_nominal": rmse_gain,
                    },
                    "follow_up_questions": [
                        "Does the realized-retention signal mainly encode ordering across methods rather than calibrated effect size?",
                        "Would monotonic recalibration or nonlinear transforms close the RMSE gap while preserving AUROC gains?",
                    ],
                    "tags": ["retention", "calibration", "ordinal-signal", "qa-regression"],
                    "confidence": "medium",
                    "evidence_paths": [
                        "paired_stats_summary.csv",
                        "controlled_model_results.csv",
                        "calibration_summary.json",
                    ],
                }
            )
    realized_control = control_df[
        (control_df["predictor"] == "realized_retention")
        & (control_df["covariates"] == "dataset|compressor_family")
        & (control_df["outcome"] == "regression_event")
    ]
    nominal_control = control_df[
        (control_df["predictor"] == "nominal_ratio")
        & (control_df["covariates"] == "dataset|compressor_family")
        & (control_df["outcome"] == "regression_event")
    ]
    if not realized_control.empty and not nominal_control.empty:
        r_coef = float(realized_control.iloc[0]["predictor_coefficient"])
        n_coef = float(nominal_control.iloc[0]["predictor_coefficient"])
        if abs(r_coef) > abs(n_coef) * 1.25:
            seeds.append(
                {
                    "title": "Realized retention survives simple confounds better than nominal budget",
                    "summary": "After adjusting for dataset and compressor family, the realized-retention coefficient remains materially larger than the nominal-budget coefficient for the event outcome.",
                    "seed_type": "controlled_signal",
                    "trigger": {
                        "realized_controlled_coef": r_coef,
                        "nominal_controlled_coef": n_coef,
                    },
                    "follow_up_questions": [
                        "Is the retained signal causal or still a proxy for latent method behavior within family?",
                        "Does the same pattern hold under stricter leave-one-method-out evaluation?",
                    ],
                    "tags": ["controlled-analysis", "retention", "confounding", "event-prediction"],
                    "confidence": "medium",
                    "evidence_paths": [
                        "controlled_model_results.csv",
                        "final_revision_figures/controlled_effects.png",
                    ],
                }
            )
    return seeds


def main() -> None:
    rng = np.random.default_rng(SEED)
    paths = derive_paths()
    ensure_dir(paths["task_dir"] / "final_revision_figures")
    results: dict[str, Any] = {
        "seed": SEED,
        "paths": {k: str(v) for k, v in paths.items()},
        "environment": discover_versions(),
    }

    cleaned_eval_path = paths["task01_dir"] / "cleaned_baseline_eval_table.csv"
    if not cleaned_eval_path.exists():
        raise FileNotFoundError(f"Missing reconciled baseline table: {cleaned_eval_path}")
    cleaned_eval_df = load_csv(cleaned_eval_path)
    results["cleaned_baseline_eval_columns"] = list(cleaned_eval_df.columns)
    results["discovered_metric_prefix_columns"] = {
        "risk_at_cov": find_prefixed_columns(list(cleaned_eval_df.columns), ("risk_at_cov_",)),
        "coverage": find_prefixed_columns(list(cleaned_eval_df.columns), ("coverage_",)),
        "threshold": find_prefixed_columns(list(cleaned_eval_df.columns), ("threshold_",)),
        "delta": find_prefixed_columns(list(cleaned_eval_df.columns), ("delta_",)),
    }

    analysis_table_path = choose_existing(
        [
            paths["task05_dir"] / "analysis_table.csv",
            paths["prior_task03_dir"] / "analysis_table.csv",
        ]
    )
    if analysis_table_path is None:
        raise FileNotFoundError("Unable to find analysis_table.csv from prior artifacts")
    analysis_df = load_csv(analysis_table_path)

    required_cols = ["dataset", "example_id", "nominal_ratio", "realized_retention", "qa_drop_f1", "regression_event"]
    missing_cols = [col for col in required_cols if col not in analysis_df.columns]
    if missing_cols:
        raise ValueError(f"analysis_table is missing required columns: {missing_cols}")

    analysis_df = analysis_df.copy()
    analysis_df["dataset"] = analysis_df["dataset"].astype(str)
    analysis_df["example_id"] = analysis_df["example_id"].astype(str)
    analysis_df["nominal_ratio"] = pd.to_numeric(analysis_df["nominal_ratio"], errors="coerce")
    analysis_df["realized_retention"] = pd.to_numeric(analysis_df["realized_retention"], errors="coerce")
    analysis_df["qa_drop_f1"] = pd.to_numeric(analysis_df["qa_drop_f1"], errors="coerce")
    analysis_df["regression_event"] = pd.to_numeric(analysis_df["regression_event"], errors="coerce").fillna(0).astype(int)
    analysis_df = analysis_df.dropna(subset=["nominal_ratio", "realized_retention", "qa_drop_f1"]).reset_index(drop=True)

    per_example_path = choose_existing(
        [
            paths["prior_task02_dir"] / "baseline_per_example_results.jsonl",
            paths["task02_dir"] / "per_example_predictions.jsonl",
        ]
    )
    method_df = load_jsonl(per_example_path) if per_example_path is not None else pd.DataFrame()
    results["per_example_artifact_used"] = str(per_example_path) if per_example_path is not None else None
    results["per_example_columns"] = list(method_df.columns) if not method_df.empty else []

    method_col = identify_numeric_column(method_df, ["method", "control", "model"])
    requested_ratio_col = identify_numeric_column(method_df, ["requested_budget_ratio", "nominal_ratio"])
    realized_ratio_col = identify_numeric_column(method_df, ["achieved_reader_visible_length_ratio", "realized_ratio", "realized_retention"])

    compressor_family_map: dict[tuple[str, str, float], str] = {}
    if not method_df.empty and method_col and requested_ratio_col and realized_ratio_col and "dataset" in method_df.columns and "example_id" in method_df.columns:
        method_work = method_df.copy()
        method_work["dataset"] = method_work["dataset"].astype(str)
        method_work["example_id"] = method_work["example_id"].astype(str)
        method_work["requested_ratio_key"] = pd.to_numeric(method_work[requested_ratio_col], errors="coerce").round(6)
        method_work["realized_ratio_key"] = pd.to_numeric(method_work[realized_ratio_col], errors="coerce").round(6)
        method_work["method_name"] = method_work[method_col].astype(str)
        for row in method_work.itertuples(index=False):
            family = "other"
            name = getattr(row, "method_name")
            if "bm25" in name:
                family = "bm25_extractive"
            elif "mmr" in name:
                family = "mmr_extractive"
            elif "head" in name:
                family = "head_truncation"
            elif "abstractive" in name:
                family = "abstractive"
            key = (str(row.dataset), str(row.example_id), float(row.requested_ratio_key))
            compressor_family_map[key] = family

    analysis_df["compressor_family"] = [
        compressor_family_map.get((row.dataset, row.example_id, round(float(row.nominal_ratio), 6)), "unknown")
        for row in analysis_df.itertuples(index=False)
    ]
    analysis_df["dataset_identity"] = analysis_df["dataset"]

    nominal_pred_df = cross_validated_predictions(
        df=analysis_df,
        feature_col="nominal_ratio",
        covariate_cols=[],
        group_col="dataset",
        y_reg_col="qa_drop_f1",
        y_cls_col="regression_event",
        random_state=SEED,
    )
    realized_pred_df = cross_validated_predictions(
        df=analysis_df,
        feature_col="realized_retention",
        covariate_cols=[],
        group_col="dataset",
        y_reg_col="qa_drop_f1",
        y_cls_col="regression_event",
        random_state=SEED,
    )

    paired_stats_df, paired_summary = paired_bootstrap_and_tests(
        left_df=nominal_pred_df,
        right_df=realized_pred_df,
        cls_col="regression_event",
        reg_col="qa_drop_f1",
        rng=rng,
    )
    paired_stats_df.to_csv(paths["task_dir"] / "paired_stats_summary.csv", index=False)

    calibration_summary, reliability_fig = compute_calibration(realized_pred_df, cls_col="regression_event")
    write_json(paths["task_dir"] / "calibration_summary.json", calibration_summary)
    save_figure(reliability_fig, paths["task_dir"] / "reliability_plot.png")

    control_df = controlled_analysis(
        df=analysis_df,
        group_col="dataset",
        cls_col="regression_event",
        reg_col="qa_drop_f1",
        nominal_feature="nominal_ratio",
        realized_feature="realized_retention",
        covariate_cols=["dataset_identity", "compressor_family"],
    )
    control_df["covariates"] = control_df["covariates"].replace({"dataset_identity|compressor_family": "dataset|compressor_family"})
    control_df.to_csv(paths["task_dir"] / "controlled_model_results.csv", index=False)

    fig_dir = paths["task_dir"] / "final_revision_figures"
    save_figure(plot_metric_differences(paired_stats_df), fig_dir / "paired_metric_differences.png")
    save_figure(plot_controlled_coefficients(control_df), fig_dir / "controlled_effects.png")

    extra_condition = detect_extra_condition(paths)

    nominal_points = metric_point_estimates(nominal_pred_df, cls_col="regression_event", reg_col="qa_drop_f1")
    realized_points = metric_point_estimates(realized_pred_df, cls_col="regression_event", reg_col="qa_drop_f1")

    comparison_table = pd.DataFrame(
        [
            {"model": "nominal_only", **nominal_points},
            {"model": "realized_only", **realized_points},
        ]
    )
    comparison_table.to_csv(fig_dir / "core_model_point_estimates.csv", index=False)

    confirmatory_claims = []
    descriptive_claims = [extra_condition["claim_scope"]]
    for row in paired_stats_df.to_dict(orient="records"):
        metric = row["metric"]
        diff = row["realized_minus_nominal"]
        pval = row["paired_permutation_pvalue"]
        ci_low = row["paired_bootstrap_ci_low"]
        ci_high = row["paired_bootstrap_ci_high"]
        if diff is None:
            continue
        improves = (metric in {"auroc", "auprc"} and diff > 0) or (metric in {"mae", "rmse"} and diff < 0)
        excludes_zero = ci_low is not None and ci_high is not None and ((ci_low > 0 and ci_high > 0) or (ci_low < 0 and ci_high < 0))
        if improves and excludes_zero and pval is not None and pval < 0.05:
            confirmatory_claims.append(
                f"Realized retention outperforms nominal ratio on {metric} in the paired comparison (difference={diff:.4f}, p={pval:.4g})."
            )
        else:
            descriptive_claims.append(
                f"On {metric}, the realized-minus-nominal difference is {diff:.4f} with CI [{ci_low:.4f}, {ci_high:.4f}] and p={pval:.4g}."
                if ci_low is not None and ci_high is not None and pval is not None
                else f"On {metric}, evidence was insufficient for a clean confirmatory gain."
            )

    results["paired_summary"] = paired_summary
    results["point_estimates"] = {
        "nominal_only": nominal_points,
        "realized_only": realized_points,
    }
    results["calibration_summary"] = calibration_summary
    results["controlled_analysis_rows"] = int(len(control_df))
    results["extra_condition"] = extra_condition
    results["confirmatory_claims"] = confirmatory_claims
    results["descriptive_claims"] = descriptive_claims
    results["outputs"] = {
        "paired_stats_summary_csv": "paired_stats_summary.csv",
        "calibration_summary_json": "calibration_summary.json",
        "reliability_plot_png": "reliability_plot.png",
        "controlled_model_results_csv": "controlled_model_results.csv",
        "final_revision_figures_dir": "final_revision_figures",
    }

    research_seeds = maybe_make_research_seed(paired_stats_df, control_df)
    if research_seeds:
        if len(research_seeds) == 1:
            write_json(paths["task_dir"] / "research_seed.json", research_seeds[0])
            results["research_seed"] = research_seeds[0]
        else:
            write_json(paths["task_dir"] / "research_seeds.json", research_seeds)
            results["research_seeds"] = research_seeds

    write_json(paths["task_dir"] / "results.json", results)
    safe_print("[done] wrote paired_stats_summary.csv")
    safe_print("[done] wrote calibration_summary.json and reliability_plot.png")
    safe_print("[done] wrote controlled_model_results.csv")
    safe_print("[done] wrote results.json")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        safe_print(traceback.format_exc())
        raise