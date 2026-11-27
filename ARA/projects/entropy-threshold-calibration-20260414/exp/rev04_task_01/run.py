#!/usr/bin/env python3
from __future__ import annotations

import json
import math
import os
import sys
import traceback
from pathlib import Path
from typing import Any, Dict, List, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.special import expit
from scipy.stats import beta as beta_dist
from scipy.stats import norm
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
from sklearn.model_selection import train_test_split


PRINT_ENABLED = True
FIXED_SPLIT_SEED = 20260416
TARGET_COVERAGE = 0.90
REPEATS = 1000
SUBSET_SIZES = [50, 100, 250, 500, 1000]
UNDERCOVERAGE_FLOOR = TARGET_COVERAGE - 0.05
OVERCOVERAGE_CEIL = TARGET_COVERAGE + 0.05
ONE_SIDED_DELTA = 0.20

TABULAR_SETTINGS = [
    {
        "setting_key": "adult_logistic_regression",
        "setting_label": "Adult / Logistic Regression",
        "dataset_slug": "adult_income",
        "dataset_label": "Adult Income",
        "model_family": "logistic_regression",
        "modality": "tabular",
    },
    {
        "setting_key": "adult_random_forest",
        "setting_label": "Adult / Random Forest",
        "dataset_slug": "adult_income",
        "dataset_label": "Adult Income",
        "model_family": "random_forest",
        "modality": "tabular",
    },
    {
        "setting_key": "adult_gradient_boosted_trees",
        "setting_label": "Adult / HistGradientBoosting",
        "dataset_slug": "adult_income",
        "dataset_label": "Adult Income",
        "model_family": "gradient_boosted_trees",
        "modality": "tabular",
    },
    {
        "setting_key": "default_credit_logistic_regression",
        "setting_label": "Default Credit / Logistic Regression",
        "dataset_slug": "default_credit_card_clients",
        "dataset_label": "Default Credit Card Clients",
        "model_family": "logistic_regression",
        "modality": "tabular",
    },
    {
        "setting_key": "default_credit_random_forest",
        "setting_label": "Default Credit / Random Forest",
        "dataset_slug": "default_credit_card_clients",
        "dataset_label": "Default Credit Card Clients",
        "model_family": "random_forest",
        "modality": "tabular",
    },
]

METHODS = [
    {
        "method_key": "naive_quantile",
        "method_label": "Naive",
    },
    {
        "method_key": "wilson_lcb_80",
        "method_label": "Wilson-LCB 80%",
    },
    {
        "method_key": "exact_cp_lcb_80",
        "method_label": "Exact CP-LCB 80%",
    },
    {
        "method_key": "dkw_lcb_80",
        "method_label": "DKW-LCB 80%",
    },
]


def safe_print(*args: Any, **kwargs: Any) -> None:
    global PRINT_ENABLED
    if not PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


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


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    ensure_dir(path.parent)
    path.write_text(json.dumps(to_native(payload), indent=2, sort_keys=True), encoding="utf-8")


def find_project_root(script_path: Path) -> Path:
    resolved = script_path.resolve()
    for parent in [resolved.parent] + list(resolved.parents):
        probe = parent / "exp" / "task_01" / "data" / "adult_income" / "base.npz"
        if probe.exists():
            return parent
    raise FileNotFoundError("Could not derive project root from the experiment path.")


def load_dataset(base_path: Path) -> Tuple[np.ndarray, np.ndarray]:
    payload = np.load(base_path)
    features = np.asarray(payload["X"], dtype=np.float32)
    labels = np.asarray(payload["y"], dtype=np.int64)
    if features.ndim != 2 or labels.ndim != 1 or features.shape[0] != labels.shape[0]:
        raise ValueError(f"Unexpected dataset schema in {base_path}")
    return features, labels


def build_fixed_splits(labels: np.ndarray, seed: int) -> Dict[str, np.ndarray]:
    all_idx = np.arange(len(labels), dtype=np.int64)
    train_idx, remainder_idx = train_test_split(
        all_idx,
        test_size=0.5,
        random_state=seed,
        stratify=labels,
    )
    calibration_idx, secondary_idx = train_test_split(
        remainder_idx,
        test_size=0.8,
        random_state=seed + 1,
        stratify=labels[remainder_idx],
    )
    selection_idx, test_idx = train_test_split(
        secondary_idx,
        test_size=0.5,
        random_state=seed + 2,
        stratify=labels[secondary_idx],
    )
    return {
        "train": np.asarray(train_idx, dtype=np.int64),
        "calibration": np.asarray(calibration_idx, dtype=np.int64),
        "selection_pool": np.asarray(selection_idx, dtype=np.int64),
        "test": np.asarray(test_idx, dtype=np.int64),
    }


def make_estimator(model_family: str) -> Any:
    if model_family == "logistic_regression":
        return LogisticRegression(max_iter=1000, solver="lbfgs")
    if model_family == "random_forest":
        return RandomForestClassifier(
            n_estimators=300,
            random_state=FIXED_SPLIT_SEED,
            n_jobs=1,
            min_samples_leaf=2,
        )
    if model_family == "gradient_boosted_trees":
        return HistGradientBoostingClassifier(
            max_depth=6,
            max_iter=300,
            learning_rate=0.05,
            random_state=FIXED_SPLIT_SEED,
        )
    raise ValueError(f"Unsupported model_family: {model_family}")


def raw_binary_score(model: Any, features: np.ndarray) -> np.ndarray:
    if hasattr(model, "decision_function"):
        return np.asarray(model.decision_function(features), dtype=float)
    probabilities = np.clip(np.asarray(model.predict_proba(features)[:, 1], dtype=float), 1e-6, 1.0 - 1e-6)
    return np.log(probabilities / (1.0 - probabilities))


def fit_temperature(raw_scores: np.ndarray, labels: np.ndarray) -> Dict[str, float]:
    raw_scores = np.asarray(raw_scores, dtype=float)
    labels = np.asarray(labels, dtype=np.int64)

    def objective(temp: float) -> float:
        probs = np.clip(expit(raw_scores / float(temp)), 1e-6, 1.0 - 1e-6)
        return float(log_loss(labels, probs))

    result = minimize_scalar(objective, bounds=(0.05, 10.0), method="bounded")
    temperature = float(result.x)
    return {
        "temperature": temperature,
        "calibration_log_loss_raw": float(objective(1.0)),
        "calibration_log_loss_temperature": float(objective(temperature)),
    }


def entropy_from_raw_scores(raw_scores: np.ndarray, temperature: float) -> np.ndarray:
    probs = np.clip(expit(np.asarray(raw_scores, dtype=float) / float(temperature)), 1e-12, 1.0 - 1e-12)
    return -(probs * np.log(probs) + (1.0 - probs) * np.log(1.0 - probs))


def load_tabular_setting(project_root: Path, setting: Dict[str, Any]) -> Dict[str, Any]:
    data_root = project_root / "exp" / "task_01" / "data"
    dataset_path = data_root / setting["dataset_slug"] / "base.npz"
    features, labels = load_dataset(dataset_path)
    splits = build_fixed_splits(labels, FIXED_SPLIT_SEED)

    model = make_estimator(setting["model_family"])
    model.fit(features[splits["train"]], labels[splits["train"]])

    calibration_raw = raw_binary_score(model, features[splits["calibration"]])
    calibration_info = fit_temperature(calibration_raw, labels[splits["calibration"]])
    temperature = float(calibration_info["temperature"])

    selection_raw = raw_binary_score(model, features[splits["selection_pool"]])
    selection_scores = entropy_from_raw_scores(selection_raw, temperature)
    selection_labels = labels[splits["selection_pool"]]

    test_raw = raw_binary_score(model, features[splits["test"]])
    test_probs = np.clip(expit(test_raw / temperature), 1e-12, 1.0 - 1e-12)
    test_scores = entropy_from_raw_scores(test_raw, temperature)
    test_labels = labels[splits["test"]]

    return {
        **setting,
        "temperature": temperature,
        "calibration_log_loss_raw": calibration_info["calibration_log_loss_raw"],
        "calibration_log_loss_temperature": calibration_info["calibration_log_loss_temperature"],
        "selection_scores": selection_scores,
        "selection_labels": selection_labels,
        "test_scores": test_scores,
        "test_probs": test_probs,
        "test_labels": test_labels,
        "selection_pool_size": int(len(selection_scores)),
        "selection_pool_prevalence": float(selection_labels.mean()),
        "test_size": int(len(test_scores)),
    }


def load_rotten_tomatoes_setting(project_root: Path) -> Dict[str, Any]:
    arrays = np.load(project_root / "exp" / "task_03" / "prediction_arrays.npz")
    selection_probs = np.asarray(arrays["validation_probs_raw"], dtype=float)
    test_probs = np.asarray(arrays["test_probs_raw"], dtype=float)
    selection_labels = np.asarray(arrays["validation_labels"], dtype=np.int64)
    test_labels = np.asarray(arrays["test_labels"], dtype=np.int64)

    selection_prob_pos = np.clip(selection_probs[:, 1], 1e-12, 1.0 - 1e-12)
    test_prob_pos = np.clip(test_probs[:, 1], 1e-12, 1.0 - 1e-12)
    selection_scores = -(selection_prob_pos * np.log(selection_prob_pos) + (1.0 - selection_prob_pos) * np.log(1.0 - selection_prob_pos))
    test_scores = -(test_prob_pos * np.log(test_prob_pos) + (1.0 - test_prob_pos) * np.log(1.0 - test_prob_pos))

    return {
        "setting_key": "rotten_tomatoes_distilbert_raw",
        "setting_label": "Rotten Tomatoes / DistilBERT",
        "dataset_slug": "rotten_tomatoes",
        "dataset_label": "Rotten Tomatoes",
        "model_family": "distilbert_raw",
        "modality": "text",
        "temperature": None,
        "calibration_log_loss_raw": None,
        "calibration_log_loss_temperature": None,
        "selection_scores": selection_scores,
        "selection_labels": selection_labels,
        "test_scores": test_scores,
        "test_probs": test_prob_pos,
        "test_labels": test_labels,
        "selection_pool_size": int(len(selection_scores)),
        "selection_pool_prevalence": float(selection_labels.mean()),
        "test_size": int(len(test_scores)),
    }


def stratified_subset_indices(labels: np.ndarray, subset_size: int, rng: np.random.Generator) -> np.ndarray:
    labels = np.asarray(labels, dtype=np.int64)
    pos_idx = np.flatnonzero(labels == 1)
    neg_idx = np.flatnonzero(labels == 0)
    if len(pos_idx) == 0 or len(neg_idx) == 0:
        raise ValueError("Selection pool must contain both classes.")
    if subset_size >= len(labels):
        return np.arange(len(labels), dtype=np.int64)

    prevalence = float(labels.mean())
    n_pos = int(round(subset_size * prevalence))
    n_pos = max(1, min(subset_size - 1, n_pos))
    n_neg = subset_size - n_pos
    if n_pos > len(pos_idx):
        n_pos = len(pos_idx)
        n_neg = subset_size - n_pos
    if n_neg > len(neg_idx):
        n_neg = len(neg_idx)
        n_pos = subset_size - n_neg
    if n_pos <= 0 or n_neg <= 0:
        raise ValueError(f"Invalid subset composition for subset_size={subset_size}")

    chosen_pos = rng.choice(pos_idx, size=n_pos, replace=False)
    chosen_neg = rng.choice(neg_idx, size=n_neg, replace=False)
    subset = np.concatenate([chosen_pos, chosen_neg]).astype(np.int64)
    rng.shuffle(subset)
    return subset


def choose_rank_naive(subset_size: int, target_coverage: float) -> int:
    coverage = np.arange(1, subset_size + 1, dtype=float) / float(subset_size)
    return int(np.argmin(np.abs(coverage - float(target_coverage)))) + 1


def exact_binomial_lower_bound(rank: int, subset_size: int, delta: float) -> float:
    return float(beta_dist.ppf(delta, rank, subset_size + 1 - rank))


def wilson_lower_bound(rank: int, subset_size: int, delta: float) -> float:
    phat = float(rank) / float(subset_size)
    z = float(norm.ppf(1.0 - delta))
    denom = 1.0 + (z * z) / float(subset_size)
    center = phat + (z * z) / (2.0 * float(subset_size))
    radius = z * math.sqrt((phat * (1.0 - phat) / float(subset_size)) + ((z * z) / (4.0 * subset_size * subset_size)))
    return float((center - radius) / denom)


def choose_rank_lcb(subset_size: int, target_coverage: float, delta: float, bound_type: str) -> int:
    for rank in range(1, subset_size + 1):
        if bound_type == "exact":
            lower_bound = exact_binomial_lower_bound(rank, subset_size, delta)
        elif bound_type == "wilson":
            lower_bound = wilson_lower_bound(rank, subset_size, delta)
        else:
            raise ValueError(f"Unsupported bound_type: {bound_type}")
        if lower_bound >= float(target_coverage):
            return int(rank)
    return int(subset_size)


def choose_rank_dkw(subset_size: int, target_coverage: float, delta: float) -> int:
    epsilon = math.sqrt(math.log(1.0 / float(delta)) / (2.0 * float(subset_size)))
    required_rank_fraction = float(target_coverage) + epsilon
    rank = int(math.ceil(required_rank_fraction * float(subset_size)))
    return max(1, min(int(subset_size), rank))


def choose_threshold(sorted_scores: np.ndarray, method_key: str) -> Tuple[float, int]:
    subset_size = int(len(sorted_scores))
    if method_key == "naive_quantile":
        rank = choose_rank_naive(subset_size, TARGET_COVERAGE)
    elif method_key == "wilson_lcb_80":
        rank = choose_rank_lcb(subset_size, TARGET_COVERAGE, delta=ONE_SIDED_DELTA, bound_type="wilson")
    elif method_key == "exact_cp_lcb_80":
        rank = choose_rank_lcb(subset_size, TARGET_COVERAGE, delta=ONE_SIDED_DELTA, bound_type="exact")
    elif method_key == "dkw_lcb_80":
        rank = choose_rank_dkw(subset_size, TARGET_COVERAGE, delta=ONE_SIDED_DELTA)
    else:
        raise ValueError(f"Unsupported method_key: {method_key}")
    return float(sorted_scores[rank - 1]), int(rank)


def theoretical_coverage_summary(rank: int, subset_size: int) -> Dict[str, float]:
    alpha = float(rank)
    beta_param = float(subset_size + 1 - rank)
    variance = (alpha * beta_param) / (((subset_size + 1) ** 2) * (subset_size + 2))
    return {
        "theoretical_coverage_mean": float(alpha / float(subset_size + 1)),
        "theoretical_coverage_sd": float(math.sqrt(variance)),
        "theoretical_coverage_q025": float(beta_dist.ppf(0.025, alpha, beta_param)),
        "theoretical_coverage_q975": float(beta_dist.ppf(0.975, alpha, beta_param)),
        "theoretical_undercoverage_prob_lt_0p85": float(beta_dist.cdf(UNDERCOVERAGE_FLOOR, alpha, beta_param)),
        "theoretical_overcoverage_prob_gt_0p95": float(1.0 - beta_dist.cdf(OVERCOVERAGE_CEIL, alpha, beta_param)),
    }


def evaluate_on_test(
    test_scores: np.ndarray,
    test_probs: np.ndarray,
    test_labels: np.ndarray,
    threshold: float,
) -> Dict[str, float]:
    retained = np.asarray(test_scores, dtype=float) <= float(threshold)
    coverage = float(retained.mean())
    if retained.any():
        predictions = (np.asarray(test_probs, dtype=float)[retained] >= 0.5).astype(np.int64)
        errors = predictions != np.asarray(test_labels, dtype=np.int64)[retained]
        selective_risk = float(errors.mean())
        accepted_count = int(retained.sum())
    else:
        selective_risk = 1.0
        accepted_count = 0
    return {
        "realized_coverage": coverage,
        "selective_risk": selective_risk,
        "accepted_count": accepted_count,
    }


def summarize_runs(run_df: pd.DataFrame) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for (setting_key, method_key, subset_size), group in run_df.groupby(
        ["setting_key", "method_key", "subset_size"], sort=True
    ):
        first_row = group.iloc[0]
        coverage = pd.to_numeric(group["realized_coverage"], errors="coerce")
        risk = pd.to_numeric(group["selective_risk"], errors="coerce")
        thresholds = pd.to_numeric(group["selected_threshold"], errors="coerce")
        approx_test_noise = pd.to_numeric(group["approx_test_noise_sd"], errors="coerce")
        subset_tie_inflation = pd.to_numeric(group["subset_tie_inflation"], errors="coerce")
        test_tie_mass = pd.to_numeric(group["test_tie_mass"], errors="coerce")
        theory = theoretical_coverage_summary(int(first_row["selected_rank"]), int(subset_size))
        rows.append(
            {
                "setting_key": setting_key,
                "setting_label": first_row["setting_label"],
                "dataset_label": first_row["dataset_label"],
                "model_family": first_row["model_family"],
                "modality": first_row["modality"],
                "method_key": method_key,
                "method_label": first_row["method_label"],
                "subset_size": int(subset_size),
                "repeats": int(len(group)),
                "selection_pool_size": int(first_row["selection_pool_size"]),
                "test_size": int(first_row["test_size"]),
                "selected_rank": int(first_row["selected_rank"]),
                "selected_rank_fraction": float(first_row["selected_rank"]) / float(subset_size),
                "threshold_std": float(thresholds.std(ddof=1)),
                "coverage_mean": float(coverage.mean()),
                "coverage_std": float(coverage.std(ddof=1)),
                "coverage_q025": float(coverage.quantile(0.025)),
                "coverage_q975": float(coverage.quantile(0.975)),
                "undercoverage_rate_lt_0p85": float((coverage < UNDERCOVERAGE_FLOOR).mean()),
                "overcoverage_rate_gt_0p95": float((coverage > OVERCOVERAGE_CEIL).mean()),
                "selective_risk_mean": float(risk.mean()),
                "selective_risk_std": float(risk.std(ddof=1)),
                "selective_risk_q025": float(risk.quantile(0.025)),
                "selective_risk_q975": float(risk.quantile(0.975)),
                "approx_test_noise_sd_mean": float(approx_test_noise.mean()),
                "subset_tie_inflation_mean": float(subset_tie_inflation.mean()),
                "subset_tie_inflation_q95": float(subset_tie_inflation.quantile(0.95)),
                "test_tie_mass_mean": float(test_tie_mass.mean()),
                **theory,
                "coverage_sd_minus_theory": float(coverage.std(ddof=1) - theory["theoretical_coverage_sd"]),
            }
        )
    return pd.DataFrame(rows).sort_values(["setting_label", "method_label", "subset_size"]).reset_index(drop=True)


def build_aggregate_method_summary(summary_df: pd.DataFrame) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for (method_key, subset_size), group in summary_df.groupby(["method_key", "subset_size"], sort=True):
        first_row = group.iloc[0]
        rows.append(
            {
                "method_key": method_key,
                "method_label": first_row["method_label"],
                "subset_size": int(subset_size),
                "num_settings": int(len(group)),
                "mean_undercoverage_rate_lt_0p85": float(group["undercoverage_rate_lt_0p85"].mean()),
                "mean_overcoverage_rate_gt_0p95": float(group["overcoverage_rate_gt_0p95"].mean()),
                "mean_coverage": float(group["coverage_mean"].mean()),
                "mean_selective_risk": float(group["selective_risk_mean"].mean()),
                "mean_selective_risk_sd": float(group["selective_risk_std"].mean()),
            }
        )
    return pd.DataFrame(rows).sort_values(["subset_size", "method_label"]).reset_index(drop=True)


def build_noise_summary(summary_df: pd.DataFrame) -> pd.DataFrame:
    focus = summary_df[
        (summary_df["method_key"] == "naive_quantile")
        & (summary_df["subset_size"] == 50)
    ].copy()
    return focus[
        [
            "setting_key",
            "setting_label",
            "modality",
            "theoretical_coverage_sd",
            "coverage_std",
            "approx_test_noise_sd_mean",
            "subset_tie_inflation_mean",
            "subset_tie_inflation_q95",
            "test_tie_mass_mean",
            "coverage_sd_minus_theory",
        ]
    ].sort_values("setting_label").reset_index(drop=True)


def build_method_table(aggregate_df: pd.DataFrame) -> str:
    lines = [
        "\\begin{table*}[t]",
        "\\centering",
        "\\caption{Comparison of stronger finite-sample thresholding baselines in the six-setting clean audit (five tabular settings plus one frozen text setting). Wilson and exact CP use one-sided 80\\% lower confidence bounds on coverage; DKW uses a one-sided 80\\% uniform empirical-CDF bound. Reported values average over settings.}",
        "\\label{tab:rev04_method_comparison}",
        "\\begin{adjustbox}{max width=\\textwidth}",
        "\\begin{tabular}{lcccccc}",
        "\\hline",
        "Method & Mean $P(\\hat{C}<0.85)$ @ $n=50$ & Mean $P(\\hat{C}>0.95)$ @ $n=50$ & Mean risk @ $n=50$ & Mean $P(\\hat{C}<0.85)$ @ $n=250$ & Mean $P(\\hat{C}>0.95)$ @ $n=250$ & Mean risk @ $n=250$ \\\\",
        "\\hline",
    ]
    order = ["naive_quantile", "wilson_lcb_80", "exact_cp_lcb_80", "dkw_lcb_80"]
    for method_key in order:
        n50 = aggregate_df[(aggregate_df["method_key"] == method_key) & (aggregate_df["subset_size"] == 50)].iloc[0]
        n250 = aggregate_df[(aggregate_df["method_key"] == method_key) & (aggregate_df["subset_size"] == 250)].iloc[0]
        method_label = str(n50["method_label"]).replace("%", "\\%")
        lines.append(
            f"{method_label} & "
            f"{n50['mean_undercoverage_rate_lt_0p85']:.3f} & "
            f"{n50['mean_overcoverage_rate_gt_0p95']:.3f} & "
            f"{n50['mean_selective_risk']:.3f} & "
            f"{n250['mean_undercoverage_rate_lt_0p85']:.3f} & "
            f"{n250['mean_overcoverage_rate_gt_0p95']:.3f} & "
            f"{n250['mean_selective_risk']:.3f} \\\\"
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


def build_noise_table(noise_df: pd.DataFrame) -> str:
    lines = [
        "\\begin{table*}[t]",
        "\\centering",
        "\\caption{Naive-rule noise decomposition at subset size $n=50$. The Beta standard deviation is the continuous-score order-statistic prediction for the selected rank. The fixed-test standard deviation is the observed across-repeat coverage spread on the held-out test set. The approximate test-noise term is the mean Bernoulli sampling standard deviation $\\sqrt{\\hat{C}(1-\\hat{C})/m_{\\mathrm{test}}}$, and tie inflation measures how often discrete scores move the retained fraction above the nominal selected rank on the threshold-selection subset.}",
        "\\label{tab:rev04_noise_decomposition}",
        "\\begin{adjustbox}{max width=\\textwidth}",
        "\\begin{tabular}{lccccc}",
        "\\hline",
        "Setting & Beta s.d. & Fixed-test s.d. & Approx. test-noise s.d. & Mean tie inflation & Mean test tie mass \\\\",
        "\\hline",
    ]
    for _, row in noise_df.iterrows():
        lines.append(
            f"{row['setting_label']} & "
            f"{row['theoretical_coverage_sd']:.3f} & "
            f"{row['coverage_std']:.3f} & "
            f"{row['approx_test_noise_sd_mean']:.3f} & "
            f"{row['subset_tie_inflation_mean']:.3f} & "
            f"{row['test_tie_mass_mean']:.3f} \\\\"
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


def make_figure(summary_df: pd.DataFrame, output_path: Path) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(10.8, 6.6), sharex=True)
    palette = {
        "Naive": "#8c2d04",
        "Wilson-LCB 80%": "#2171b5",
        "Exact CP-LCB 80%": "#238b45",
        "DKW-LCB 80%": "#6a3d9a",
    }
    settings = [
        ("adult_logistic_regression", "Adult / Logistic Regression"),
        ("rotten_tomatoes_distilbert_raw", "Rotten Tomatoes / DistilBERT"),
    ]
    for row_idx, (setting_key, title) in enumerate(settings):
        subset = summary_df[summary_df["setting_key"] == setting_key].copy()
        for method_label, group in subset.groupby("method_label", sort=False):
            group = group.sort_values("subset_size")
            x = group["subset_size"].to_numpy(dtype=float)
            color = palette.get(method_label, "#4d4d4d")
            axes[row_idx, 0].plot(
                x,
                group["undercoverage_rate_lt_0p85"].to_numpy(dtype=float),
                marker="o",
                linewidth=2,
                color=color,
                label=method_label,
            )
            axes[row_idx, 1].plot(
                x,
                group["coverage_mean"].to_numpy(dtype=float),
                marker="o",
                linewidth=2,
                color=color,
                label=method_label,
            )

        axes[row_idx, 0].set_title(f"{title}: severe undercoverage")
        axes[row_idx, 0].set_ylabel(r"$P(\hat{C}<0.85)$")
        axes[row_idx, 0].set_xticks(SUBSET_SIZES)
        axes[row_idx, 0].set_ylim(-0.01, 1.01)
        axes[row_idx, 0].grid(alpha=0.25, linestyle=":")

        axes[row_idx, 1].set_title(f"{title}: mean coverage")
        axes[row_idx, 1].set_ylabel(r"Mean $\hat{C}$")
        axes[row_idx, 1].axhline(TARGET_COVERAGE, color="#4d4d4d", linestyle="--", linewidth=1.2)
        axes[row_idx, 1].set_xticks(SUBSET_SIZES)
        axes[row_idx, 1].set_ylim(0.84, 1.01)
        axes[row_idx, 1].grid(alpha=0.25, linestyle=":")

    for col in range(2):
        axes[1, col].set_xlabel("Threshold-selection subset size")
    axes[0, 1].legend(frameon=False, loc="lower right")
    fig.tight_layout()
    fig.savefig(output_path, dpi=220, bbox_inches="tight")
    plt.close(fig)


def main() -> int:
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    project_root = find_project_root(script_path)

    outputs_dir = task_dir / "outputs"
    tables_dir = outputs_dir / "tables"
    figures_dir = outputs_dir / "figures"
    ensure_dir(tables_dir)
    ensure_dir(figures_dir)

    settings: List[Dict[str, Any]] = []
    for setting in TABULAR_SETTINGS:
        safe_print(f"[rev04_task_01] loading {setting['setting_key']}")
        settings.append(load_tabular_setting(project_root, setting))
    safe_print("[rev04_task_01] loading rotten_tomatoes_distilbert_raw")
    settings.append(load_rotten_tomatoes_setting(project_root))

    run_rows: List[Dict[str, Any]] = []
    reference_rows: List[Dict[str, Any]] = []

    for setting_index, setting in enumerate(settings):
        naive_reference_scores = np.sort(np.asarray(setting["selection_scores"], dtype=float))
        reference_threshold, reference_rank = choose_threshold(naive_reference_scores, "naive_quantile")
        reference_metrics = evaluate_on_test(
            setting["test_scores"],
            setting["test_probs"],
            setting["test_labels"],
            reference_threshold,
        )
        reference_rows.append(
            {
                "setting_key": setting["setting_key"],
                "setting_label": setting["setting_label"],
                "dataset_label": setting["dataset_label"],
                "model_family": setting["model_family"],
                "modality": setting["modality"],
                "selection_pool_size": int(setting["selection_pool_size"]),
                "selection_pool_prevalence": float(setting["selection_pool_prevalence"]),
                "test_size": int(setting["test_size"]),
                "reference_rank": int(reference_rank),
                "reference_threshold": float(reference_threshold),
                "reference_coverage": float(reference_metrics["realized_coverage"]),
                "reference_selective_risk": float(reference_metrics["selective_risk"]),
            }
        )

        for subset_size in SUBSET_SIZES:
            if subset_size >= int(setting["selection_pool_size"]):
                raise ValueError(
                    f"subset_size={subset_size} is not smaller than selection pool "
                    f"for {setting['setting_key']}"
                )
            rng = np.random.default_rng(FIXED_SPLIT_SEED + 1000 * setting_index + subset_size)
            safe_print(f"[rev04_task_01] {setting['setting_key']} subset_size={subset_size}")
            for repeat in range(REPEATS):
                subset_rel = stratified_subset_indices(setting["selection_labels"], subset_size, rng)
                subset_scores = np.asarray(setting["selection_scores"][subset_rel], dtype=float)
                sorted_subset_scores = np.sort(subset_scores)
                for method in METHODS:
                    threshold, rank = choose_threshold(sorted_subset_scores, method["method_key"])
                    subset_empirical_coverage = float((subset_scores <= threshold).mean())
                    test_tie_mass = float((np.asarray(setting["test_scores"], dtype=float) == threshold).mean())
                    metrics = evaluate_on_test(
                        setting["test_scores"],
                        setting["test_probs"],
                        setting["test_labels"],
                        threshold,
                    )
                    coverage = float(metrics["realized_coverage"])
                    test_size = int(setting["test_size"])
                    approx_test_noise_sd = math.sqrt(max(coverage * (1.0 - coverage), 0.0) / float(test_size))
                    run_rows.append(
                        {
                            "setting_key": setting["setting_key"],
                            "setting_label": setting["setting_label"],
                            "dataset_label": setting["dataset_label"],
                            "model_family": setting["model_family"],
                            "modality": setting["modality"],
                            "method_key": method["method_key"],
                            "method_label": method["method_label"],
                            "subset_size": int(subset_size),
                            "repeat_id": int(repeat),
                            "selection_pool_size": int(setting["selection_pool_size"]),
                            "test_size": test_size,
                            "selected_rank": int(rank),
                            "selected_threshold": float(threshold),
                            "selected_rank_fraction": float(rank) / float(subset_size),
                            "subset_empirical_coverage": subset_empirical_coverage,
                            "subset_tie_inflation": subset_empirical_coverage - (float(rank) / float(subset_size)),
                            "test_tie_mass": test_tie_mass,
                            "realized_coverage": coverage,
                            "selective_risk": float(metrics["selective_risk"]),
                            "accepted_count": int(metrics["accepted_count"]),
                            "approx_test_noise_sd": float(approx_test_noise_sd),
                        }
                    )

    reference_df = pd.DataFrame(reference_rows).sort_values("setting_label").reset_index(drop=True)
    run_df = pd.DataFrame(run_rows).sort_values(
        ["setting_label", "method_label", "subset_size", "repeat_id"]
    ).reset_index(drop=True)
    summary_df = summarize_runs(run_df)
    aggregate_df = build_aggregate_method_summary(summary_df)
    noise_df = build_noise_summary(summary_df)

    raw_csv_path = outputs_dir / "baseline_runs.csv"
    reference_csv_path = tables_dir / "reference_summary.csv"
    summary_csv_path = tables_dir / "baseline_summary.csv"
    aggregate_csv_path = tables_dir / "baseline_aggregate_summary.csv"
    noise_csv_path = tables_dir / "noise_decomposition_summary.csv"
    method_table_path = tables_dir / "method_comparison_table.tex"
    noise_table_path = tables_dir / "noise_decomposition_table.tex"
    figure_path = figures_dir / "baseline_comparison.png"

    run_df.to_csv(raw_csv_path, index=False)
    reference_df.to_csv(reference_csv_path, index=False)
    summary_df.to_csv(summary_csv_path, index=False)
    aggregate_df.to_csv(aggregate_csv_path, index=False)
    noise_df.to_csv(noise_csv_path, index=False)
    method_table_path.write_text(build_method_table(aggregate_df), encoding="utf-8")
    noise_table_path.write_text(build_noise_table(noise_df), encoding="utf-8")
    make_figure(summary_df, figure_path)

    settings_metadata = [
        {
            "setting_key": setting["setting_key"],
            "setting_label": setting["setting_label"],
            "dataset_label": setting["dataset_label"],
            "dataset_slug": setting["dataset_slug"],
            "model_family": setting["model_family"],
            "modality": setting["modality"],
            "selection_pool_size": int(setting["selection_pool_size"]),
            "selection_pool_prevalence": float(setting["selection_pool_prevalence"]),
            "test_size": int(setting["test_size"]),
        }
        for setting in settings
    ]

    results = {
        "status": "completed",
        "project_root": str(project_root),
        "inputs": {
            "fixed_split_seed": FIXED_SPLIT_SEED,
            "target_coverage": TARGET_COVERAGE,
            "repeats": REPEATS,
            "subset_sizes": SUBSET_SIZES,
            "undercoverage_floor": UNDERCOVERAGE_FLOOR,
            "overcoverage_ceil": OVERCOVERAGE_CEIL,
            "one_sided_delta": ONE_SIDED_DELTA,
            "settings": settings_metadata,
            "methods": METHODS,
        },
        "outputs": {
            "raw_runs_csv": str(raw_csv_path),
            "reference_csv": str(reference_csv_path),
            "summary_csv": str(summary_csv_path),
            "aggregate_csv": str(aggregate_csv_path),
            "noise_csv": str(noise_csv_path),
            "method_table": str(method_table_path),
            "noise_table": str(noise_table_path),
            "figure_png": str(figure_path),
        },
        "reference_rows": reference_df.to_dict(orient="records"),
        "summary_rows": summary_df.to_dict(orient="records"),
        "aggregate_rows": aggregate_df.to_dict(orient="records"),
        "noise_rows": noise_df.to_dict(orient="records"),
    }
    write_json(task_dir / "results.json", results)
    safe_print(f"[rev04_task_01] wrote {summary_csv_path}")
    safe_print(f"[rev04_task_01] wrote {figure_path}")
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
        write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        safe_print(f"[rev04_task_01] failed: {exc}")
        raise
