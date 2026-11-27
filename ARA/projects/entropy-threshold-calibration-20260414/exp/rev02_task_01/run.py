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
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
from sklearn.model_selection import train_test_split


PRINT_ENABLED = True
FIXED_SPLIT_SEED = 20260416
REPEATS = 500
TARGET_COVERAGE = 0.90
SUBSET_SIZES = [50, 100, 250, 500, 1000, 2000]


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
        raise ValueError("Unexpected Adult base dataset schema.")
    return x, y


def build_fixed_splits(y: np.ndarray, seed: int) -> Dict[str, np.ndarray]:
    all_idx = np.arange(len(y), dtype=np.int64)
    train_idx, remainder_idx = train_test_split(
        all_idx,
        test_size=0.5,
        random_state=seed,
        stratify=y,
    )
    calibration_idx, secondary_idx = train_test_split(
        remainder_idx,
        test_size=0.8,
        random_state=seed + 1,
        stratify=y[remainder_idx],
    )
    selection_idx, test_idx = train_test_split(
        secondary_idx,
        test_size=0.5,
        random_state=seed + 2,
        stratify=y[secondary_idx],
    )
    return {
        "train": np.asarray(train_idx, dtype=np.int64),
        "calibration": np.asarray(calibration_idx, dtype=np.int64),
        "selection_pool": np.asarray(selection_idx, dtype=np.int64),
        "test": np.asarray(test_idx, dtype=np.int64),
    }


def fit_temperature(logits: np.ndarray, labels: np.ndarray) -> Dict[str, float]:
    logits = np.asarray(logits, dtype=float)
    labels = np.asarray(labels, dtype=np.int64)

    def objective(temp: float) -> float:
        if temp <= 0.0:
            return 1e9
        probs = np.clip(expit(logits / float(temp)), 1e-6, 1.0 - 1e-6)
        return float(log_loss(labels, probs))

    result = minimize_scalar(objective, bounds=(0.05, 10.0), method="bounded")
    temperature = float(result.x)
    return {
        "temperature": temperature,
        "calibration_log_loss_raw": float(objective(1.0)),
        "calibration_log_loss_temperature": float(objective(temperature)),
    }


def entropy_from_logits(logits: np.ndarray, temperature: float) -> np.ndarray:
    probs = np.clip(expit(np.asarray(logits, dtype=float) / float(temperature)), 1e-12, 1.0 - 1e-12)
    return -(probs * np.log(probs) + (1.0 - probs) * np.log(1.0 - probs))


def choose_threshold_for_target_coverage(scores: np.ndarray, target_coverage: float) -> float:
    ordered = np.sort(np.asarray(scores, dtype=float))
    coverage = np.arange(1, len(ordered) + 1, dtype=float) / float(len(ordered))
    index = int(np.argmin(np.abs(coverage - float(target_coverage))))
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


def summarize_runs(run_df: pd.DataFrame, reference_threshold: float, reference_metrics: Dict[str, float]) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for subset_size, group in run_df.groupby("subset_size", sort=True):
        thresholds = pd.to_numeric(group["selected_threshold"], errors="coerce")
        coverage = pd.to_numeric(group["realized_coverage"], errors="coerce")
        risk = pd.to_numeric(group["selective_risk"], errors="coerce")
        cov_err = (coverage - TARGET_COVERAGE).abs()
        rows.append(
            {
                "subset_size": int(subset_size),
                "repeats": int(len(group)),
                "reference_threshold": float(reference_threshold),
                "reference_coverage": float(reference_metrics["realized_coverage"]),
                "reference_selective_risk": float(reference_metrics["selective_risk"]),
                "threshold_mean": float(thresholds.mean()),
                "threshold_std": float(thresholds.std(ddof=1)),
                "threshold_q025": float(thresholds.quantile(0.025)),
                "threshold_q975": float(thresholds.quantile(0.975)),
                "threshold_mean_abs_dev_from_reference": float((thresholds - reference_threshold).abs().mean()),
                "coverage_mean": float(coverage.mean()),
                "coverage_std": float(coverage.std(ddof=1)),
                "coverage_q025": float(coverage.quantile(0.025)),
                "coverage_q975": float(coverage.quantile(0.975)),
                "mean_abs_coverage_error": float(cov_err.mean()),
                "miss_rate_abs_gt_0p05": float((cov_err > 0.05).mean()),
                "miss_rate_abs_gt_0p10": float((cov_err > 0.10).mean()),
                "selective_risk_mean": float(risk.mean()),
                "selective_risk_std": float(risk.std(ddof=1)),
                "selective_risk_q025": float(risk.quantile(0.025)),
                "selective_risk_q975": float(risk.quantile(0.975)),
            }
        )
    return pd.DataFrame(rows).sort_values("subset_size").reset_index(drop=True)


def build_latex_table(summary_df: pd.DataFrame) -> str:
    lines = [
        "\\begin{table}[t]",
        "\\centering",
        "\\caption{Fixed-model nested threshold audit on Adult Income. A logistic-regression model is trained once, temperature scaling is fit once on a disjoint calibration split, and only the threshold-selection subset is resampled. Metrics are evaluated on one fixed test set at native prevalence with target coverage 0.90.}",
        "\\label{tab:rev02_fixed_model}",
        "\\begin{adjustbox}{max width=\\linewidth}",
        "\\begin{tabular}{rcccccc}",
        "\\hline",
        "$n$ & Threshold s.d. & Mean $|\\hat{\\tau}-\\tau_{\\mathrm{ref}}|$ & Coverage mean $\\pm$ s.d. & 95\\% cov. interval & Mean $|\\hat{C}-0.90|$ & $P(|\\hat{C}-0.90|>0.05)$ \\\\",
        "\\hline",
    ]
    for _, row in summary_df.iterrows():
        lines.append(
            f"{int(row['subset_size'])} & "
            f"{row['threshold_std']:.3f} & "
            f"{row['threshold_mean_abs_dev_from_reference']:.3f} & "
            f"{row['coverage_mean']:.3f} $\\pm$ {row['coverage_std']:.3f} & "
            f"[{row['coverage_q025']:.3f}, {row['coverage_q975']:.3f}] & "
            f"{row['mean_abs_coverage_error']:.3f} & "
            f"{row['miss_rate_abs_gt_0p05']:.3f} \\\\"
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


def make_figure(summary_df: pd.DataFrame, output_path: Path, reference_threshold: float, reference_coverage: float) -> None:
    x = summary_df["subset_size"].to_numpy(dtype=float)

    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.0))

    axes[0].errorbar(
        x,
        summary_df["threshold_mean"].to_numpy(dtype=float),
        yerr=np.vstack(
            [
                summary_df["threshold_mean"].to_numpy(dtype=float) - summary_df["threshold_q025"].to_numpy(dtype=float),
                summary_df["threshold_q975"].to_numpy(dtype=float) - summary_df["threshold_mean"].to_numpy(dtype=float),
            ]
        ),
        fmt="o-",
        color="#8c2d04",
        ecolor="#fd8d3c",
        capsize=3,
        linewidth=2,
        markersize=5,
    )
    axes[0].axhline(reference_threshold, color="#4d4d4d", linestyle="--", linewidth=1.5)
    axes[0].set_title("Threshold Distribution")
    axes[0].set_xlabel("Threshold-selection subset size")
    axes[0].set_ylabel("Entropy threshold")
    axes[0].set_xticks(x)
    axes[0].grid(alpha=0.25, linestyle=":")

    axes[1].errorbar(
        x,
        summary_df["coverage_mean"].to_numpy(dtype=float),
        yerr=np.vstack(
            [
                summary_df["coverage_mean"].to_numpy(dtype=float) - summary_df["coverage_q025"].to_numpy(dtype=float),
                summary_df["coverage_q975"].to_numpy(dtype=float) - summary_df["coverage_mean"].to_numpy(dtype=float),
            ]
        ),
        fmt="o-",
        color="#08519c",
        ecolor="#6baed6",
        capsize=3,
        linewidth=2,
        markersize=5,
    )
    axes[1].axhline(TARGET_COVERAGE, color="#4d4d4d", linestyle="--", linewidth=1.5)
    axes[1].axhline(reference_coverage, color="#9e9ac8", linestyle=":", linewidth=1.5)
    axes[1].set_title("Fixed-Test Coverage Drift")
    axes[1].set_xlabel("Threshold-selection subset size")
    axes[1].set_ylabel("Coverage on fixed test set")
    axes[1].set_xticks(x)
    axes[1].set_ylim(0.75, 0.97)
    axes[1].grid(alpha=0.25, linestyle=":")

    fig.tight_layout()
    fig.savefig(output_path, dpi=220, bbox_inches="tight")
    plt.close(fig)


def main() -> int:
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    project_root = find_project_root(script_path)
    base_path = project_root / "exp" / "task_01" / "data" / "adult_income" / "base.npz"

    outputs_dir = task_dir / "outputs"
    tables_dir = outputs_dir / "tables"
    figures_dir = outputs_dir / "figures"
    ensure_dir(tables_dir)
    ensure_dir(figures_dir)

    x, y = load_dataset(base_path)
    splits = build_fixed_splits(y, FIXED_SPLIT_SEED)
    split_summary = {
        name: {
            "n": int(len(idx)),
            "positive_prevalence": float(y[idx].mean()),
        }
        for name, idx in splits.items()
    }
    safe_print(f"[rev02_task_01] split summary: {split_summary}")

    model = LogisticRegression(max_iter=1000, solver="lbfgs")
    model.fit(x[splits["train"]], y[splits["train"]])

    calibration_logits = model.decision_function(x[splits["calibration"]])
    calibration_info = fit_temperature(calibration_logits, y[splits["calibration"]])
    temperature = float(calibration_info["temperature"])
    safe_print(f"[rev02_task_01] fitted temperature={temperature:.6f}")

    selection_logits = model.decision_function(x[splits["selection_pool"]])
    selection_scores = entropy_from_logits(selection_logits, temperature)
    selection_labels = y[splits["selection_pool"]]

    test_logits = model.decision_function(x[splits["test"]])
    test_probs = np.clip(expit(test_logits / temperature), 1e-12, 1.0 - 1e-12)
    test_scores = entropy_from_logits(test_logits, temperature)
    test_labels = y[splits["test"]]

    reference_threshold = choose_threshold_for_target_coverage(selection_scores, TARGET_COVERAGE)
    reference_metrics = evaluate_on_test(test_scores, test_probs, test_labels, reference_threshold)

    safe_print(
        "[rev02_task_01] reference threshold="
        f"{reference_threshold:.6f}, coverage={reference_metrics['realized_coverage']:.6f}, "
        f"risk={reference_metrics['selective_risk']:.6f}"
    )

    run_rows: List[Dict[str, Any]] = []
    for subset_size in SUBSET_SIZES:
        safe_print(f"[rev02_task_01] subset_size={subset_size}")
        rng = np.random.default_rng(FIXED_SPLIT_SEED + subset_size)
        for repeat in range(REPEATS):
            subset_rel = stratified_subset_indices(selection_labels, subset_size, rng)
            threshold = choose_threshold_for_target_coverage(selection_scores[subset_rel], TARGET_COVERAGE)
            metrics = evaluate_on_test(test_scores, test_probs, test_labels, threshold)
            run_rows.append(
                {
                    "subset_size": int(subset_size),
                    "repeat_id": int(repeat),
                    "selected_threshold": float(threshold),
                    "threshold_abs_dev_from_reference": float(abs(threshold - reference_threshold)),
                    "realized_coverage": float(metrics["realized_coverage"]),
                    "coverage_error": float(metrics["realized_coverage"] - TARGET_COVERAGE),
                    "abs_coverage_error": float(abs(metrics["realized_coverage"] - TARGET_COVERAGE)),
                    "selective_risk": float(metrics["selective_risk"]),
                    "accepted_count": int(metrics["accepted_count"]),
                }
            )

    run_df = pd.DataFrame(run_rows).sort_values(["subset_size", "repeat_id"]).reset_index(drop=True)
    summary_df = summarize_runs(run_df, reference_threshold=reference_threshold, reference_metrics=reference_metrics)

    raw_csv_path = outputs_dir / "fixed_model_runs.csv"
    summary_csv_path = tables_dir / "fixed_model_summary.csv"
    latex_table_path = tables_dir / "fixed_model_summary.tex"
    figure_path = figures_dir / "fixed_model_audit.png"

    run_df.to_csv(raw_csv_path, index=False)
    summary_df.to_csv(summary_csv_path, index=False)
    latex_table_path.write_text(build_latex_table(summary_df), encoding="utf-8")
    make_figure(
        summary_df,
        output_path=figure_path,
        reference_threshold=reference_threshold,
        reference_coverage=float(reference_metrics["realized_coverage"]),
    )

    results = {
        "status": "completed",
        "project_root": str(project_root),
        "inputs": {
            "adult_base_dataset": str(base_path),
            "fixed_split_seed": FIXED_SPLIT_SEED,
            "subset_sizes": SUBSET_SIZES,
            "repeats": REPEATS,
            "target_coverage": TARGET_COVERAGE,
        },
        "split_summary": split_summary,
        "calibration": calibration_info,
        "reference_policy": {
            "selection_pool_size": int(len(selection_scores)),
            "threshold": float(reference_threshold),
            "realized_coverage": float(reference_metrics["realized_coverage"]),
            "selective_risk": float(reference_metrics["selective_risk"]),
        },
        "outputs": {
            "raw_runs_csv": str(raw_csv_path),
            "summary_csv": str(summary_csv_path),
            "latex_table": str(latex_table_path),
            "figure_png": str(figure_path),
        },
        "summary_rows": summary_df.to_dict(orient="records"),
    }
    write_json(task_dir / "results.json", results)
    safe_print(f"[rev02_task_01] wrote {summary_csv_path}")
    safe_print(f"[rev02_task_01] wrote {figure_path}")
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
        safe_print(f"[rev02_task_01] failed: {exc}")
        raise
