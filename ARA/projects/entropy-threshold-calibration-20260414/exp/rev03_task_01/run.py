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
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
from sklearn.model_selection import train_test_split


PRINT_ENABLED = True
FIXED_SPLIT_SEED = 20260416
TARGET_COVERAGE = 0.90
REPEATS = 1000
SUBSET_SIZES = [50, 100, 250, 500, 1000, 2000]
UNDERCOVERAGE_FLOOR = TARGET_COVERAGE - 0.05
OVERCOVERAGE_CEIL = TARGET_COVERAGE + 0.05
BETA_LCB_DELTA = 0.20
SETTINGS = [
    {
        "setting_key": "adult_logistic_regression",
        "setting_label": "Adult / Logistic Regression",
        "dataset_slug": "adult_income",
        "dataset_label": "Adult Income",
        "model_family": "logistic_regression",
    },
    {
        "setting_key": "adult_random_forest",
        "setting_label": "Adult / Random Forest",
        "dataset_slug": "adult_income",
        "dataset_label": "Adult Income",
        "model_family": "random_forest",
    },
    {
        "setting_key": "adult_gradient_boosted_trees",
        "setting_label": "Adult / HistGradientBoosting",
        "dataset_slug": "adult_income",
        "dataset_label": "Adult Income",
        "model_family": "gradient_boosted_trees",
    },
    {
        "setting_key": "default_credit_logistic_regression",
        "setting_label": "Default Credit / Logistic Regression",
        "dataset_slug": "default_credit_card_clients",
        "dataset_label": "Default Credit Card Clients",
        "model_family": "logistic_regression",
    },
    {
        "setting_key": "default_credit_random_forest",
        "setting_label": "Default Credit / Random Forest",
        "dataset_slug": "default_credit_card_clients",
        "dataset_label": "Default Credit Card Clients",
        "model_family": "random_forest",
    },
]
METHODS = [
    {
        "method_key": "naive_quantile",
        "method_label": "Naive empirical quantile",
    },
    {
        "method_key": "beta_lcb_80",
        "method_label": "Beta-LCB conservative",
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
    x = np.asarray(payload["X"], dtype=np.float32)
    y = np.asarray(payload["y"], dtype=np.int64)
    if x.ndim != 2 or y.ndim != 1 or x.shape[0] != y.shape[0]:
        raise ValueError(f"Unexpected dataset schema in {base_path}")
    return x, y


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


def choose_rank_beta_lcb(subset_size: int, target_coverage: float, delta: float) -> int:
    for rank in range(1, subset_size + 1):
        lower_bound = float(beta_dist.ppf(delta, rank, subset_size + 1 - rank))
        if lower_bound >= float(target_coverage):
            return int(rank)
    return int(subset_size)


def choose_threshold(sorted_scores: np.ndarray, method_key: str) -> Tuple[float, int]:
    subset_size = int(len(sorted_scores))
    if method_key == "naive_quantile":
        rank = choose_rank_naive(subset_size, TARGET_COVERAGE)
    elif method_key == "beta_lcb_80":
        rank = choose_rank_beta_lcb(subset_size, TARGET_COVERAGE, delta=BETA_LCB_DELTA)
    else:
        raise ValueError(f"Unsupported method_key: {method_key}")
    return float(sorted_scores[rank - 1]), int(rank)


def theoretical_coverage_summary(rank: int, subset_size: int) -> Dict[str, float]:
    alpha = float(rank)
    beta_param = float(subset_size + 1 - rank)
    return {
        "theoretical_coverage_mean": float(alpha / float(subset_size + 1)),
        "theoretical_coverage_q025": float(beta_dist.ppf(0.025, alpha, beta_param)),
        "theoretical_coverage_q975": float(beta_dist.ppf(0.975, alpha, beta_param)),
        "theoretical_undercoverage_prob_lt_0p85": float(beta_dist.cdf(UNDERCOVERAGE_FLOOR, alpha, beta_param)),
        "theoretical_overcoverage_prob_gt_0p95": float(1.0 - beta_dist.cdf(OVERCOVERAGE_CEIL, alpha, beta_param)),
    }


def summarize_runs(run_df: pd.DataFrame, reference_df: pd.DataFrame) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for (setting_key, method_key, subset_size), group in run_df.groupby(
        ["setting_key", "method_key", "subset_size"], sort=True
    ):
        reference_row = reference_df[reference_df["setting_key"] == setting_key].iloc[0]
        first_row = group.iloc[0]
        coverage = pd.to_numeric(group["realized_coverage"], errors="coerce")
        risk = pd.to_numeric(group["selective_risk"], errors="coerce")
        thresholds = pd.to_numeric(group["selected_threshold"], errors="coerce")
        coverage_error = coverage - TARGET_COVERAGE
        undercoverage = coverage < UNDERCOVERAGE_FLOOR
        overcoverage = coverage > OVERCOVERAGE_CEIL
        theory = theoretical_coverage_summary(int(first_row["selected_rank"]), int(subset_size))
        rows.append(
            {
                "setting_key": setting_key,
                "setting_label": first_row["setting_label"],
                "dataset_label": first_row["dataset_label"],
                "model_family": first_row["model_family"],
                "method_key": method_key,
                "method_label": first_row["method_label"],
                "subset_size": int(subset_size),
                "repeats": int(len(group)),
                "selected_rank": int(first_row["selected_rank"]),
                "selected_rank_fraction": float(first_row["selected_rank"]) / float(subset_size),
                "reference_coverage": float(reference_row["reference_coverage"]),
                "reference_selective_risk": float(reference_row["reference_selective_risk"]),
                "threshold_std": float(thresholds.std(ddof=1)),
                "coverage_mean": float(coverage.mean()),
                "coverage_std": float(coverage.std(ddof=1)),
                "coverage_q025": float(coverage.quantile(0.025)),
                "coverage_q975": float(coverage.quantile(0.975)),
                "mean_abs_coverage_error": float(coverage_error.abs().mean()),
                "undercoverage_rate_lt_0p85": float(undercoverage.mean()),
                "overcoverage_rate_gt_0p95": float(overcoverage.mean()),
                "selective_risk_mean": float(risk.mean()),
                "selective_risk_std": float(risk.std(ddof=1)),
                "selective_risk_q025": float(risk.quantile(0.025)),
                "selective_risk_q975": float(risk.quantile(0.975)),
                **theory,
            }
        )
    return pd.DataFrame(rows).sort_values(["setting_label", "method_label", "subset_size"]).reset_index(drop=True)


def build_latex_table(summary_df: pd.DataFrame) -> str:
    lines = [
        "\\begin{table*}[t]",
        "\\centering",
        "\\caption{Cross-setting quantile-theory audit and conservative baseline at target coverage 0.90. The naive method uses the empirical target quantile; the beta-LCB baseline uses the smallest threshold whose one-sided 80\\% beta lower bound exceeds 0.90. Coverage intervals are reported on the fixed test set.}",
        "\\label{tab:rev03_quantile_baseline}",
        "\\begin{adjustbox}{max width=\\textwidth}",
        "\\begin{tabular}{lccccc}",
        "\\hline",
        "Setting & Naive 95\\% cov. interval @ $n=50$ (emp. / theory) & $P(\\hat{C}<0.85)$ naive @ $n=50$ & $P(\\hat{C}<0.85)$ beta-LCB @ $n=50$ & Mean $\\hat{C}$ beta-LCB @ $n=50$ & $P(\\hat{C}<0.85)$ naive / beta-LCB @ $n=250$ \\\\",
        "\\hline",
    ]
    for setting_label in summary_df["setting_label"].drop_duplicates().tolist():
        subset = summary_df[summary_df["setting_label"] == setting_label].copy()
        naive_50 = subset[(subset["method_key"] == "naive_quantile") & (subset["subset_size"] == 50)].iloc[0]
        beta_50 = subset[(subset["method_key"] == "beta_lcb_80") & (subset["subset_size"] == 50)].iloc[0]
        naive_250 = subset[(subset["method_key"] == "naive_quantile") & (subset["subset_size"] == 250)].iloc[0]
        beta_250 = subset[(subset["method_key"] == "beta_lcb_80") & (subset["subset_size"] == 250)].iloc[0]
        interval_text = (
            f"[{naive_50['coverage_q025']:.3f}, {naive_50['coverage_q975']:.3f}] / "
            f"[{naive_50['theoretical_coverage_q025']:.3f}, {naive_50['theoretical_coverage_q975']:.3f}]"
        )
        lines.append(
            f"{setting_label} & "
            f"{interval_text} & "
            f"{naive_50['undercoverage_rate_lt_0p85']:.3f} & "
            f"{beta_50['undercoverage_rate_lt_0p85']:.3f} & "
            f"{beta_50['coverage_mean']:.3f} & "
            f"{naive_250['undercoverage_rate_lt_0p85']:.3f} / {beta_250['undercoverage_rate_lt_0p85']:.3f} \\\\"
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
    focus = summary_df[summary_df["setting_key"] == "adult_logistic_regression"].copy()
    if focus.empty:
        raise ValueError("Missing adult_logistic_regression rows for figure generation.")

    focus_naive = focus[focus["method_key"] == "naive_quantile"].sort_values("subset_size")
    focus_beta = focus[focus["method_key"] == "beta_lcb_80"].sort_values("subset_size")
    x = focus_naive["subset_size"].to_numpy(dtype=float)

    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.2))

    axes[0].fill_between(
        x,
        focus_naive["theoretical_coverage_q025"].to_numpy(dtype=float),
        focus_naive["theoretical_coverage_q975"].to_numpy(dtype=float),
        color="#9ecae1",
        alpha=0.35,
        label="Beta theory 95% interval",
    )
    axes[0].errorbar(
        x,
        focus_naive["coverage_mean"].to_numpy(dtype=float),
        yerr=np.vstack(
            [
                focus_naive["coverage_mean"].to_numpy(dtype=float)
                - focus_naive["coverage_q025"].to_numpy(dtype=float),
                focus_naive["coverage_q975"].to_numpy(dtype=float)
                - focus_naive["coverage_mean"].to_numpy(dtype=float),
            ]
        ),
        fmt="o-",
        color="#08519c",
        ecolor="#3182bd",
        capsize=3,
        linewidth=2,
        markersize=5,
        label="Empirical fixed-test interval",
    )
    axes[0].axhline(TARGET_COVERAGE, color="#4d4d4d", linestyle="--", linewidth=1.4)
    axes[0].set_title("Naive Quantile: Empirical vs. Beta Theory")
    axes[0].set_xlabel("Threshold-selection subset size")
    axes[0].set_ylabel("Coverage")
    axes[0].set_xticks(x)
    axes[0].set_ylim(0.74, 0.995)
    axes[0].grid(alpha=0.25, linestyle=":")
    axes[0].legend(frameon=False, loc="lower right")

    axes[1].plot(
        x,
        focus_naive["undercoverage_rate_lt_0p85"].to_numpy(dtype=float),
        marker="o",
        linewidth=2,
        color="#8c2d04",
        label=r"Naive $P(\hat{C}<0.85)$",
    )
    axes[1].plot(
        x,
        focus_beta["undercoverage_rate_lt_0p85"].to_numpy(dtype=float),
        marker="o",
        linewidth=2,
        color="#238b45",
        label=r"Beta-LCB $P(\hat{C}<0.85)$",
    )
    axes[1].plot(
        x,
        focus_naive["overcoverage_rate_gt_0p95"].to_numpy(dtype=float),
        marker="s",
        linewidth=1.8,
        linestyle="--",
        color="#8c2d04",
        label=r"Naive $P(\hat{C}>0.95)$",
    )
    axes[1].plot(
        x,
        focus_beta["overcoverage_rate_gt_0p95"].to_numpy(dtype=float),
        marker="s",
        linewidth=1.8,
        linestyle="--",
        color="#238b45",
        label=r"Beta-LCB $P(\hat{C}>0.95)$",
    )
    axes[1].set_title("Conservative Baseline Trade-off")
    axes[1].set_xlabel("Threshold-selection subset size")
    axes[1].set_ylabel("Tail event rate")
    axes[1].set_xticks(x)
    axes[1].set_ylim(-0.01, 1.01)
    axes[1].grid(alpha=0.25, linestyle=":")
    axes[1].legend(frameon=False, loc="upper right")

    fig.tight_layout()
    fig.savefig(output_path, dpi=220, bbox_inches="tight")
    plt.close(fig)


def main() -> int:
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    project_root = find_project_root(script_path)
    data_root = project_root / "exp" / "task_01" / "data"

    outputs_dir = task_dir / "outputs"
    tables_dir = outputs_dir / "tables"
    figures_dir = outputs_dir / "figures"
    ensure_dir(tables_dir)
    ensure_dir(figures_dir)

    reference_rows: List[Dict[str, Any]] = []
    run_rows: List[Dict[str, Any]] = []

    for setting_index, setting in enumerate(SETTINGS):
        dataset_path = data_root / setting["dataset_slug"] / "base.npz"
        features, labels = load_dataset(dataset_path)
        splits = build_fixed_splits(labels, FIXED_SPLIT_SEED)
        model = make_estimator(setting["model_family"])
        safe_print(f"[rev03_task_01] fitting {setting['setting_key']}")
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

        reference_sorted_scores = np.sort(selection_scores)
        reference_threshold, reference_rank = choose_threshold(reference_sorted_scores, "naive_quantile")
        reference_metrics = evaluate_on_test(test_scores, test_probs, test_labels, reference_threshold)
        safe_print(
            "[rev03_task_01] "
            f"{setting['setting_key']} ref_coverage={reference_metrics['realized_coverage']:.3f} "
            f"ref_risk={reference_metrics['selective_risk']:.3f}"
        )

        reference_rows.append(
            {
                "setting_key": setting["setting_key"],
                "setting_label": setting["setting_label"],
                "dataset_label": setting["dataset_label"],
                "dataset_slug": setting["dataset_slug"],
                "model_family": setting["model_family"],
                "temperature": temperature,
                "calibration_log_loss_raw": calibration_info["calibration_log_loss_raw"],
                "calibration_log_loss_temperature": calibration_info["calibration_log_loss_temperature"],
                "selection_pool_size": int(len(selection_scores)),
                "selection_pool_prevalence": float(selection_labels.mean()),
                "reference_rank": int(reference_rank),
                "reference_threshold": float(reference_threshold),
                "reference_coverage": float(reference_metrics["realized_coverage"]),
                "reference_selective_risk": float(reference_metrics["selective_risk"]),
            }
        )

        for subset_size in SUBSET_SIZES:
            rng = np.random.default_rng(FIXED_SPLIT_SEED + 1000 * setting_index + subset_size)
            safe_print(f"[rev03_task_01] {setting['setting_key']} subset_size={subset_size}")
            for repeat in range(REPEATS):
                subset_rel = stratified_subset_indices(selection_labels, subset_size, rng)
                sorted_subset_scores = np.sort(selection_scores[subset_rel])
                for method in METHODS:
                    threshold, rank = choose_threshold(sorted_subset_scores, method["method_key"])
                    metrics = evaluate_on_test(test_scores, test_probs, test_labels, threshold)
                    run_rows.append(
                        {
                            "setting_key": setting["setting_key"],
                            "setting_label": setting["setting_label"],
                            "dataset_slug": setting["dataset_slug"],
                            "dataset_label": setting["dataset_label"],
                            "model_family": setting["model_family"],
                            "method_key": method["method_key"],
                            "method_label": method["method_label"],
                            "subset_size": int(subset_size),
                            "repeat_id": int(repeat),
                            "selected_rank": int(rank),
                            "selected_threshold": float(threshold),
                            "realized_coverage": float(metrics["realized_coverage"]),
                            "selective_risk": float(metrics["selective_risk"]),
                            "accepted_count": int(metrics["accepted_count"]),
                        }
                    )

    reference_df = pd.DataFrame(reference_rows).sort_values("setting_label").reset_index(drop=True)
    run_df = pd.DataFrame(run_rows).sort_values(
        ["setting_label", "method_label", "subset_size", "repeat_id"]
    ).reset_index(drop=True)
    summary_df = summarize_runs(run_df, reference_df)

    raw_csv_path = outputs_dir / "quantile_baseline_runs.csv"
    reference_csv_path = tables_dir / "quantile_baseline_reference.csv"
    summary_csv_path = tables_dir / "quantile_baseline_summary.csv"
    latex_table_path = tables_dir / "quantile_baseline_summary.tex"
    figure_path = figures_dir / "quantile_theory_and_baseline.png"

    run_df.to_csv(raw_csv_path, index=False)
    reference_df.to_csv(reference_csv_path, index=False)
    summary_df.to_csv(summary_csv_path, index=False)
    latex_table_path.write_text(build_latex_table(summary_df), encoding="utf-8")
    make_figure(summary_df, output_path=figure_path)

    results = {
        "status": "completed",
        "project_root": str(project_root),
        "inputs": {
            "fixed_split_seed": FIXED_SPLIT_SEED,
            "target_coverage": TARGET_COVERAGE,
            "repeats": REPEATS,
            "subset_sizes": SUBSET_SIZES,
            "settings": SETTINGS,
            "methods": METHODS,
            "undercoverage_floor": UNDERCOVERAGE_FLOOR,
            "overcoverage_ceil": OVERCOVERAGE_CEIL,
            "beta_lcb_delta": BETA_LCB_DELTA,
        },
        "outputs": {
            "raw_runs_csv": str(raw_csv_path),
            "reference_csv": str(reference_csv_path),
            "summary_csv": str(summary_csv_path),
            "latex_table": str(latex_table_path),
            "figure_png": str(figure_path),
        },
        "reference_rows": reference_df.to_dict(orient="records"),
        "summary_rows": summary_df.to_dict(orient="records"),
    }
    write_json(task_dir / "results.json", results)
    safe_print(f"[rev03_task_01] wrote {summary_csv_path}")
    safe_print(f"[rev03_task_01] wrote {figure_path}")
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
        safe_print(f"[rev03_task_01] failed: {exc}")
        raise
