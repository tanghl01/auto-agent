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
METHODS = [
    {"method_key": "naive_quantile", "method_label": "Naive", "delta": None},
    {"method_key": "beta_lcb_70", "method_label": "Beta-LCB 70%", "delta": 0.30},
    {"method_key": "beta_lcb_80", "method_label": "Beta-LCB 80%", "delta": 0.20},
    {"method_key": "beta_lcb_90", "method_label": "Beta-LCB 90%", "delta": 0.10},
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


def load_adult_setting(project_root: Path) -> Dict[str, Any]:
    payload = np.load(project_root / "exp" / "task_01" / "data" / "adult_income" / "base.npz")
    features = np.asarray(payload["X"], dtype=np.float32)
    labels = np.asarray(payload["y"], dtype=np.int64)
    splits = build_fixed_splits(labels, FIXED_SPLIT_SEED)

    model = LogisticRegression(max_iter=1000, solver="lbfgs")
    model.fit(features[splits["train"]], labels[splits["train"]])

    calibration_raw = np.asarray(model.decision_function(features[splits["calibration"]]), dtype=float)

    def objective(temp: float) -> float:
        probs = np.clip(expit(calibration_raw / float(temp)), 1e-6, 1.0 - 1e-6)
        return float(log_loss(labels[splits["calibration"]], probs))

    temperature = float(minimize_scalar(objective, bounds=(0.05, 10.0), method="bounded").x)
    selection_raw = np.asarray(model.decision_function(features[splits["selection_pool"]]), dtype=float)
    test_raw = np.asarray(model.decision_function(features[splits["test"]]), dtype=float)
    selection_probs = np.clip(expit(selection_raw / temperature), 1e-12, 1.0 - 1e-12)
    test_probs = np.clip(expit(test_raw / temperature), 1e-12, 1.0 - 1e-12)
    selection_scores = -(selection_probs * np.log(selection_probs) + (1.0 - selection_probs) * np.log(1.0 - selection_probs))
    test_scores = -(test_probs * np.log(test_probs) + (1.0 - test_probs) * np.log(1.0 - test_probs))
    return {
        "setting_key": "adult_logistic_regression",
        "setting_label": "Adult / Logistic Regression",
        "selection_scores": selection_scores,
        "selection_labels": labels[splits["selection_pool"]],
        "test_scores": test_scores,
        "test_probs": test_probs,
        "test_labels": labels[splits["test"]],
        "selection_pool_size": int(len(selection_scores)),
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
        "selection_scores": selection_scores,
        "selection_labels": selection_labels,
        "test_scores": test_scores,
        "test_probs": test_prob_pos,
        "test_labels": test_labels,
        "selection_pool_size": int(len(selection_scores)),
    }


def stratified_subset_indices(labels: np.ndarray, subset_size: int, rng: np.random.Generator) -> np.ndarray:
    labels = np.asarray(labels, dtype=np.int64)
    pos_idx = np.flatnonzero(labels == 1)
    neg_idx = np.flatnonzero(labels == 0)
    prevalence = float(labels.mean())
    n_pos = int(round(subset_size * prevalence))
    n_pos = max(1, min(subset_size - 1, n_pos))
    n_neg = subset_size - n_pos
    chosen_pos = rng.choice(pos_idx, size=n_pos, replace=False)
    chosen_neg = rng.choice(neg_idx, size=n_neg, replace=False)
    subset = np.concatenate([chosen_pos, chosen_neg]).astype(np.int64)
    rng.shuffle(subset)
    return subset


def choose_rank(subset_size: int, method_key: str, delta: float | None) -> int:
    if method_key == "naive_quantile":
        coverage = np.arange(1, subset_size + 1, dtype=float) / float(subset_size)
        return int(np.argmin(np.abs(coverage - TARGET_COVERAGE))) + 1
    assert delta is not None
    for rank in range(1, subset_size + 1):
        lower_bound = float(beta_dist.ppf(delta, rank, subset_size + 1 - rank))
        if lower_bound >= TARGET_COVERAGE:
            return int(rank)
    return int(subset_size)


def evaluate_on_test(test_scores: np.ndarray, test_probs: np.ndarray, test_labels: np.ndarray, threshold: float) -> Dict[str, float]:
    retained = np.asarray(test_scores, dtype=float) <= float(threshold)
    coverage = float(retained.mean())
    if retained.any():
        predictions = (np.asarray(test_probs, dtype=float)[retained] >= 0.5).astype(np.int64)
        errors = predictions != np.asarray(test_labels, dtype=np.int64)[retained]
        selective_risk = float(errors.mean())
    else:
        selective_risk = 1.0
    return {"realized_coverage": coverage, "selective_risk": selective_risk}


def summarize_runs(run_df: pd.DataFrame) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for (setting_key, method_key, subset_size), group in run_df.groupby(["setting_key", "method_key", "subset_size"], sort=True):
        first = group.iloc[0]
        coverage = pd.to_numeric(group["realized_coverage"], errors="coerce")
        risk = pd.to_numeric(group["selective_risk"], errors="coerce")
        rows.append(
            {
                "setting_key": setting_key,
                "setting_label": first["setting_label"],
                "method_key": method_key,
                "method_label": first["method_label"],
                "subset_size": int(subset_size),
                "selected_rank_fraction": float(first["selected_rank"]) / float(subset_size),
                "coverage_mean": float(coverage.mean()),
                "coverage_q025": float(coverage.quantile(0.025)),
                "coverage_q975": float(coverage.quantile(0.975)),
                "undercoverage_rate_lt_0p85": float((coverage < UNDERCOVERAGE_FLOOR).mean()),
                "overcoverage_rate_gt_0p95": float((coverage > OVERCOVERAGE_CEIL).mean()),
                "selective_risk_mean": float(risk.mean()),
            }
        )
    return pd.DataFrame(rows).sort_values(["setting_label", "method_label", "subset_size"]).reset_index(drop=True)


def build_latex_table(summary_df: pd.DataFrame) -> str:
    lines = [
        "\\begin{table}[t]",
        "\\centering",
        "\\caption{Sensitivity of the beta-LCB baseline to the chosen one-sided confidence level at target coverage 0.90. Results are shown for one tabular setting and one text setting at subset size $n=50$.}",
        "\\label{tab:rev03_sensitivity}",
        "\\begin{adjustbox}{max width=\\linewidth}",
        "\\begin{tabular}{lcccc}",
        "\\hline",
        "Method & Adult $P(\\hat{C}<0.85)$ & Adult mean $\\hat{C}$ & Rotten Tomatoes $P(\\hat{C}<0.85)$ & Rotten Tomatoes mean $\\hat{C}$ \\\\",
        "\\hline",
    ]
    target = summary_df[summary_df["subset_size"] == 50]
    order = ["naive_quantile", "beta_lcb_70", "beta_lcb_80", "beta_lcb_90"]
    for method_key in order:
        adult = target[(target["setting_key"] == "adult_logistic_regression") & (target["method_key"] == method_key)].iloc[0]
        text = target[(target["setting_key"] == "rotten_tomatoes_distilbert_raw") & (target["method_key"] == method_key)].iloc[0]
        method_label = str(adult["method_label"]).replace("%", "\\%")
        lines.append(
            f"{method_label} & "
            f"{adult['undercoverage_rate_lt_0p85']:.3f} & "
            f"{adult['coverage_mean']:.3f} & "
            f"{text['undercoverage_rate_lt_0p85']:.3f} & "
            f"{text['coverage_mean']:.3f} \\\\"
        )
    lines.extend(["\\hline", "\\end{tabular}", "\\end{adjustbox}", "\\end{table}"])
    return "\n".join(lines) + "\n"


def make_figure(summary_df: pd.DataFrame, output_path: Path) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(10.5, 6.5), sharex=True)
    palette = {
        "Naive": "#8c2d04",
        "Beta-LCB 70%": "#2171b5",
        "Beta-LCB 80%": "#238b45",
        "Beta-LCB 90%": "#6a3d9a",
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
        axes[row_idx, 0].grid(alpha=0.25, linestyle=":")
        axes[row_idx, 1].set_title(f"{title}: mean coverage")
        axes[row_idx, 1].set_ylabel(r"Mean $\hat{C}$")
        axes[row_idx, 1].axhline(TARGET_COVERAGE, color="#4d4d4d", linestyle="--", linewidth=1.2)
        axes[row_idx, 1].set_xticks(SUBSET_SIZES)
        axes[row_idx, 1].grid(alpha=0.25, linestyle=":")

    for col in range(2):
        axes[1, col].set_xlabel("Threshold-selection subset size")
    axes[0, 1].legend(frameon=False, loc="upper right")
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

    settings = [load_adult_setting(project_root), load_rotten_tomatoes_setting(project_root)]

    run_rows: List[Dict[str, Any]] = []
    for setting_index, setting in enumerate(settings):
        safe_print(f"[rev03_task_02] {setting['setting_key']}")
        for subset_size in SUBSET_SIZES:
            rng = np.random.default_rng(FIXED_SPLIT_SEED + 1000 * setting_index + subset_size)
            for repeat in range(REPEATS):
                subset_rel = stratified_subset_indices(setting["selection_labels"], subset_size, rng)
                sorted_subset_scores = np.sort(setting["selection_scores"][subset_rel])
                for method in METHODS:
                    rank = choose_rank(subset_size, method["method_key"], method["delta"])
                    threshold = float(sorted_subset_scores[rank - 1])
                    metrics = evaluate_on_test(
                        setting["test_scores"],
                        setting["test_probs"],
                        setting["test_labels"],
                        threshold,
                    )
                    run_rows.append(
                        {
                            "setting_key": setting["setting_key"],
                            "setting_label": setting["setting_label"],
                            "method_key": method["method_key"],
                            "method_label": method["method_label"],
                            "subset_size": int(subset_size),
                            "repeat_id": int(repeat),
                            "selected_rank": int(rank),
                            "realized_coverage": float(metrics["realized_coverage"]),
                            "selective_risk": float(metrics["selective_risk"]),
                        }
                    )

    run_df = pd.DataFrame(run_rows).sort_values(["setting_label", "method_label", "subset_size", "repeat_id"]).reset_index(drop=True)
    summary_df = summarize_runs(run_df)

    raw_csv_path = outputs_dir / "sensitivity_runs.csv"
    summary_csv_path = tables_dir / "sensitivity_summary.csv"
    latex_table_path = tables_dir / "sensitivity_summary.tex"
    figure_path = figures_dir / "sensitivity_tradeoff.png"

    run_df.to_csv(raw_csv_path, index=False)
    summary_df.to_csv(summary_csv_path, index=False)
    latex_table_path.write_text(build_latex_table(summary_df), encoding="utf-8")
    make_figure(summary_df, figure_path)

    results = {
        "status": "completed",
        "project_root": str(project_root),
        "inputs": {
            "target_coverage": TARGET_COVERAGE,
            "repeats": REPEATS,
            "subset_sizes": SUBSET_SIZES,
            "methods": METHODS,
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
    safe_print(f"[rev03_task_02] wrote {summary_csv_path}")
    safe_print(f"[rev03_task_02] wrote {figure_path}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        error_payload = {"status": "failed", "error": str(exc), "traceback": traceback.format_exc()}
        write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        safe_print(f"[rev03_task_02] failed: {exc}")
        raise
