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
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
from sklearn.model_selection import train_test_split


PRINT_ENABLED = True
FIXED_SPLIT_SEED = 20260416
TARGET_COVERAGE = 0.90
REPEATS = 500
SUBSET_SIZES = [50, 100, 250, 500, 1000, 2000]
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
        "setting_key": "default_credit_logistic_regression",
        "setting_label": "Default Credit / Logistic Regression",
        "dataset_slug": "default_credit_card_clients",
        "dataset_label": "Default Credit Card Clients",
        "model_family": "logistic_regression",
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
    return np.asarray(payload["X"], dtype=np.float32), np.asarray(payload["y"], dtype=np.int64)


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
            n_estimators=200,
            random_state=FIXED_SPLIT_SEED,
            n_jobs=1,
            min_samples_leaf=2,
        )
    raise ValueError(f"Unsupported model_family: {model_family}")


def raw_binary_score(model: Any, features: np.ndarray) -> np.ndarray:
    if hasattr(model, "decision_function"):
        return np.asarray(model.decision_function(features), dtype=float)
    probs = np.clip(np.asarray(model.predict_proba(features)[:, 1], dtype=float), 1e-6, 1.0 - 1e-6)
    return np.log(probs / (1.0 - probs))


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


def choose_threshold_for_target_coverage(scores: np.ndarray) -> float:
    ordered = np.sort(np.asarray(scores, dtype=float))
    coverage = np.arange(1, len(ordered) + 1, dtype=float) / float(len(ordered))
    index = int(np.argmin(np.abs(coverage - TARGET_COVERAGE)))
    return float(ordered[index])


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
    chosen_pos = rng.choice(pos_idx, size=n_pos, replace=False)
    chosen_neg = rng.choice(neg_idx, size=n_neg, replace=False)
    subset = np.concatenate([chosen_pos, chosen_neg]).astype(np.int64)
    rng.shuffle(subset)
    return subset


def summarize_runs(run_df: pd.DataFrame, reference_df: pd.DataFrame) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for (setting_key, subset_size), group in run_df.groupby(["setting_key", "subset_size"], sort=True):
        reference_row = reference_df[reference_df["setting_key"] == setting_key].iloc[0]
        thresholds = pd.to_numeric(group["selected_threshold"], errors="coerce")
        coverage = pd.to_numeric(group["realized_coverage"], errors="coerce")
        risk = pd.to_numeric(group["selective_risk"], errors="coerce")
        cov_err = (coverage - TARGET_COVERAGE).abs()
        rows.append(
            {
                "setting_key": setting_key,
                "setting_label": reference_row["setting_label"],
                "dataset_label": reference_row["dataset_label"],
                "model_family": reference_row["model_family"],
                "subset_size": int(subset_size),
                "repeats": int(len(group)),
                "reference_threshold": float(reference_row["reference_threshold"]),
                "reference_coverage": float(reference_row["reference_coverage"]),
                "reference_selective_risk": float(reference_row["reference_selective_risk"]),
                "threshold_std": float(thresholds.std(ddof=1)),
                "coverage_q025": float(coverage.quantile(0.025)),
                "coverage_q975": float(coverage.quantile(0.975)),
                "coverage_mean": float(coverage.mean()),
                "coverage_std": float(coverage.std(ddof=1)),
                "mean_abs_coverage_error": float(cov_err.mean()),
                "miss_rate_abs_gt_0p05": float((cov_err > 0.05).mean()),
                "selective_risk_mean": float(risk.mean()),
                "selective_risk_std": float(risk.std(ddof=1)),
            }
        )
    return pd.DataFrame(rows).sort_values(["setting_label", "subset_size"]).reset_index(drop=True)


def build_latex_table(summary_df: pd.DataFrame) -> str:
    target_sizes = [50, 250]
    lines = [
        "\\begin{table}[t]",
        "\\centering",
        "\\caption{Cross-setting extension of the fixed-model nested threshold audit. In every setting, the model, temperature calibrator, and test set are fixed and only the threshold-selection subset is resampled at target coverage 0.90.}",
        "\\label{tab:rev02_extension}",
        "\\begin{adjustbox}{max width=\\linewidth}",
        "\\begin{tabular}{lcccc}",
        "\\hline",
        "Setting & Ref. risk & 95\\% cov. interval @ $n=50$ & $P(|\\hat{C}-0.90|>0.05)$ @ $n=50$ & $P(|\\hat{C}-0.90|>0.05)$ @ $n=250$ \\\\",
        "\\hline",
    ]
    for setting_label in summary_df["setting_label"].drop_duplicates().tolist():
        subset = summary_df[summary_df["setting_label"] == setting_label].copy()
        row_50 = subset[subset["subset_size"] == target_sizes[0]].iloc[0]
        row_250 = subset[subset["subset_size"] == target_sizes[1]].iloc[0]
        lines.append(
            f"{setting_label} & "
            f"{row_50['reference_selective_risk']:.3f} & "
            f"[{row_50['coverage_q025']:.3f}, {row_50['coverage_q975']:.3f}] & "
            f"{row_50['miss_rate_abs_gt_0p05']:.3f} & "
            f"{row_250['miss_rate_abs_gt_0p05']:.3f} \\\\"
        )
    lines.extend(
        [
            "\\hline",
            "\\end{tabular}",
            "\\end{adjustbox}",
            "\\end{table}",
        ]
    )
    return "\n".join(lines) + "\n"


def make_figure(summary_df: pd.DataFrame, output_path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.0))
    palette = {
        "Adult / Logistic Regression": "#8c2d04",
        "Adult / Random Forest": "#08519c",
        "Default Credit / Logistic Regression": "#238b45",
    }

    for setting_label, group in summary_df.groupby("setting_label", sort=False):
        group = group.sort_values("subset_size")
        x = group["subset_size"].to_numpy(dtype=float)
        color = palette.get(setting_label, "#4d4d4d")
        axes[0].plot(
            x,
            group["miss_rate_abs_gt_0p05"].to_numpy(dtype=float),
            marker="o",
            linewidth=2,
            color=color,
            label=setting_label,
        )
        axes[1].plot(
            x,
            group["threshold_std"].to_numpy(dtype=float),
            marker="o",
            linewidth=2,
            color=color,
            label=setting_label,
        )

    axes[0].set_title("Target-Miss Rate")
    axes[0].set_xlabel("Threshold-selection subset size")
    axes[0].set_ylabel(r"$P(|\hat{C}-0.90|>0.05)$")
    axes[0].set_xticks(SUBSET_SIZES)
    axes[0].set_ylim(-0.01, 0.32)
    axes[0].grid(alpha=0.25, linestyle=":")
    axes[0].legend(frameon=False, loc="upper right")

    axes[1].set_title("Threshold Standard Deviation")
    axes[1].set_xlabel("Threshold-selection subset size")
    axes[1].set_ylabel("Entropy threshold s.d.")
    axes[1].set_xticks(SUBSET_SIZES)
    axes[1].grid(alpha=0.25, linestyle=":")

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

    for setting in SETTINGS:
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

        reference_threshold = choose_threshold_for_target_coverage(selection_scores)
        reference_metrics = evaluate_on_test(test_scores, test_probs, test_labels, reference_threshold)
        safe_print(
            "[rev02_task_02] "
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
                "reference_threshold": float(reference_threshold),
                "reference_coverage": float(reference_metrics["realized_coverage"]),
                "reference_selective_risk": float(reference_metrics["selective_risk"]),
                "selection_pool_prevalence": float(selection_labels.mean()),
            }
        )

        for subset_size in SUBSET_SIZES:
            rng = np.random.default_rng(FIXED_SPLIT_SEED + subset_size)
            for repeat in range(REPEATS):
                subset_rel = stratified_subset_indices(selection_labels, subset_size, rng)
                threshold = choose_threshold_for_target_coverage(selection_scores[subset_rel])
                metrics = evaluate_on_test(test_scores, test_probs, test_labels, threshold)
                run_rows.append(
                    {
                        "setting_key": setting["setting_key"],
                        "setting_label": setting["setting_label"],
                        "dataset_slug": setting["dataset_slug"],
                        "dataset_label": setting["dataset_label"],
                        "model_family": setting["model_family"],
                        "subset_size": int(subset_size),
                        "repeat_id": int(repeat),
                        "selected_threshold": float(threshold),
                        "realized_coverage": float(metrics["realized_coverage"]),
                        "selective_risk": float(metrics["selective_risk"]),
                    }
                )

    reference_df = pd.DataFrame(reference_rows).sort_values("setting_label").reset_index(drop=True)
    run_df = pd.DataFrame(run_rows).sort_values(["setting_label", "subset_size", "repeat_id"]).reset_index(drop=True)
    summary_df = summarize_runs(run_df, reference_df)

    raw_csv_path = outputs_dir / "cross_setting_runs.csv"
    reference_csv_path = tables_dir / "cross_setting_reference.csv"
    summary_csv_path = tables_dir / "cross_setting_summary.csv"
    latex_table_path = tables_dir / "cross_setting_summary.tex"
    figure_path = figures_dir / "cross_setting_extension.png"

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
    safe_print(f"[rev02_task_02] wrote {summary_csv_path}")
    safe_print(f"[rev02_task_02] wrote {figure_path}")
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
        safe_print(f"[rev02_task_02] failed: {exc}")
        raise
