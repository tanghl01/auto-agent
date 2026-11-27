#!/usr/bin/env python3
from __future__ import annotations

import json
import math
import os
import sys
import traceback
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.special import expit
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
from sklearn.model_selection import train_test_split


PRINT_ENABLED = True
FIXED_SPLIT_SEED = 20260416
TARGET_COVERAGE = 0.90
REPEATS = 500
SUBSET_SIZES = [50, 250, 1000]
SETTINGS = [
    {
        "setting_key": "adult_logistic_regression",
        "setting_label": "Adult / Logistic Regression",
        "dataset_slug": "adult_income",
        "model_family": "logistic_regression",
    },
    {
        "setting_key": "adult_random_forest",
        "setting_label": "Adult / Random Forest",
        "dataset_slug": "adult_income",
        "model_family": "random_forest",
    },
    {
        "setting_key": "adult_gradient_boosted_trees",
        "setting_label": "Adult / HistGradientBoosting",
        "dataset_slug": "adult_income",
        "model_family": "gradient_boosted_trees",
    },
    {
        "setting_key": "default_credit_logistic_regression",
        "setting_label": "Default Credit / Logistic Regression",
        "dataset_slug": "default_credit_card_clients",
        "model_family": "logistic_regression",
    },
    {
        "setting_key": "default_credit_random_forest",
        "setting_label": "Default Credit / Random Forest",
        "dataset_slug": "default_credit_card_clients",
        "model_family": "random_forest",
    },
]
SCORE_METHODS = [
    {"score_key": "entropy", "score_label": "Entropy", "higher_better": False},
    {"score_key": "max_probability", "score_label": "Max Probability", "higher_better": True},
    {"score_key": "margin", "score_label": "Margin", "higher_better": True},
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


def fit_temperature(raw_scores: np.ndarray, labels: np.ndarray) -> float:
    raw_scores = np.asarray(raw_scores, dtype=float)
    labels = np.asarray(labels, dtype=np.int64)

    def objective(temp: float) -> float:
        probs = np.clip(expit(raw_scores / float(temp)), 1e-6, 1.0 - 1e-6)
        return float(log_loss(labels, probs))

    return float(minimize_scalar(objective, bounds=(0.05, 10.0), method="bounded").x)


def load_tabular_setting(project_root: Path, setting: Dict[str, Any]) -> Dict[str, Any]:
    features, labels = load_dataset(project_root / "exp" / "task_01" / "data" / setting["dataset_slug"] / "base.npz")
    splits = build_fixed_splits(labels, FIXED_SPLIT_SEED)

    model = make_estimator(setting["model_family"])
    model.fit(features[splits["train"]], labels[splits["train"]])

    calibration_raw = raw_binary_score(model, features[splits["calibration"]])
    temperature = fit_temperature(calibration_raw, labels[splits["calibration"]])
    selection_raw = raw_binary_score(model, features[splits["selection_pool"]])
    test_raw = raw_binary_score(model, features[splits["test"]])
    selection_prob = np.clip(expit(selection_raw / temperature), 1e-12, 1.0 - 1e-12)
    test_prob = np.clip(expit(test_raw / temperature), 1e-12, 1.0 - 1e-12)

    return {
        **setting,
        "selection_prob": selection_prob,
        "selection_labels": labels[splits["selection_pool"]],
        "test_prob": test_prob,
        "test_labels": labels[splits["test"]],
    }


def load_rotten_tomatoes_setting(project_root: Path) -> Dict[str, Any]:
    arrays = np.load(project_root / "exp" / "task_03" / "prediction_arrays.npz")
    validation_probs = np.asarray(arrays["validation_probs_raw"], dtype=float)
    test_probs = np.asarray(arrays["test_probs_raw"], dtype=float)
    selection_prob = np.clip(validation_probs[:, 1], 1e-12, 1.0 - 1e-12)
    test_prob = np.clip(test_probs[:, 1], 1e-12, 1.0 - 1e-12)
    return {
        "setting_key": "rotten_tomatoes_distilbert_raw",
        "setting_label": "Rotten Tomatoes / DistilBERT",
        "dataset_slug": "rotten_tomatoes",
        "model_family": "distilbert_raw",
        "selection_prob": selection_prob,
        "selection_labels": np.asarray(arrays["validation_labels"], dtype=np.int64),
        "test_prob": test_prob,
        "test_labels": np.asarray(arrays["test_labels"], dtype=np.int64),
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


def compute_scores(prob_pos: np.ndarray, score_key: str) -> np.ndarray:
    prob_pos = np.clip(np.asarray(prob_pos, dtype=float), 1e-12, 1.0 - 1e-12)
    if score_key == "entropy":
        return -(prob_pos * np.log(prob_pos) + (1.0 - prob_pos) * np.log(1.0 - prob_pos))
    if score_key == "max_probability":
        return np.maximum(prob_pos, 1.0 - prob_pos)
    if score_key == "margin":
        return np.abs(2.0 * prob_pos - 1.0)
    raise ValueError(f"Unsupported score_key: {score_key}")


def target_rank(subset_size: int) -> int:
    coverage = np.arange(1, subset_size + 1, dtype=float) / float(subset_size)
    return int(np.argmin(np.abs(coverage - TARGET_COVERAGE))) + 1


def evaluate_mask(mask: np.ndarray, labels: np.ndarray, prob_pos: np.ndarray) -> Dict[str, float]:
    mask = np.asarray(mask, dtype=bool)
    coverage = float(mask.mean())
    if mask.any():
        preds = (np.asarray(prob_pos, dtype=float)[mask] >= 0.5).astype(np.int64)
        risk = float((preds != np.asarray(labels, dtype=np.int64)[mask]).mean())
    else:
        risk = 1.0
    return {"coverage": coverage, "selective_risk": risk}


def summarize(pair_df: pd.DataFrame) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for (pair_label, subset_size), group in pair_df.groupby(["pair_label", "subset_size"], sort=True):
        rows.append(
            {
                "pair_label": pair_label,
                "subset_size": int(subset_size),
                "mean_disagreement_rate": float(group["disagreement_rate"].mean()),
                "max_disagreement_rate": float(group["disagreement_rate"].max()),
                "mean_abs_coverage_diff": float(group["abs_coverage_diff"].mean()),
                "max_abs_coverage_diff": float(group["abs_coverage_diff"].max()),
                "mean_abs_risk_diff": float(group["abs_risk_diff"].mean()),
                "max_abs_risk_diff": float(group["abs_risk_diff"].max()),
            }
        )
    return pd.DataFrame(rows).sort_values(["subset_size", "pair_label"]).reset_index(drop=True)


def build_latex_table(summary_df: pd.DataFrame) -> str:
    lines = [
        "\\begin{table}[t]",
        "\\centering",
        "\\caption{Binary-score equivalence audit for naive target-coverage thresholding. Across six clean settings and repeated threshold-selection subsets, entropy, max-probability, and margin induce identical retained sets up to numerical precision.}",
        "\\label{tab:rev04_score_equivalence}",
        "\\begin{adjustbox}{max width=\\linewidth}",
        "\\begin{tabular}{lccc}",
        "\\hline",
        "Score pair & Mean disagreement @ $n=50$ & Mean disagreement @ $n=250$ & Mean disagreement @ $n=1000$ \\\\",
        "\\hline",
    ]
    for pair_label in summary_df["pair_label"].drop_duplicates().tolist():
        row_50 = summary_df[(summary_df["pair_label"] == pair_label) & (summary_df["subset_size"] == 50)].iloc[0]
        row_250 = summary_df[(summary_df["pair_label"] == pair_label) & (summary_df["subset_size"] == 250)].iloc[0]
        row_1000 = summary_df[(summary_df["pair_label"] == pair_label) & (summary_df["subset_size"] == 1000)].iloc[0]
        lines.append(
            f"{pair_label} & "
            f"{row_50['mean_disagreement_rate']:.3f} & "
            f"{row_250['mean_disagreement_rate']:.3f} & "
            f"{row_1000['mean_disagreement_rate']:.3f} \\\\"
        )
    lines.extend(["\\hline", "\\end{tabular}", "\\end{adjustbox}", "\\end{table}"])
    return "\n".join(lines) + "\n"


def main() -> int:
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    project_root = find_project_root(script_path)
    outputs_dir = task_dir / "outputs"
    tables_dir = outputs_dir / "tables"
    ensure_dir(tables_dir)

    settings: List[Dict[str, Any]] = []
    for setting in SETTINGS:
        settings.append(load_tabular_setting(project_root, setting))
    settings.append(load_rotten_tomatoes_setting(project_root))

    pair_rows: List[Dict[str, Any]] = []
    pairs = [("Entropy", "Max Probability"), ("Entropy", "Margin"), ("Max Probability", "Margin")]

    for setting_index, setting in enumerate(settings):
        safe_print(f"[rev04_task_03] {setting['setting_key']}")
        selection_scores_map = {
            method["score_label"]: compute_scores(setting["selection_prob"], method["score_key"])
            for method in SCORE_METHODS
        }
        test_scores_map = {
            method["score_label"]: compute_scores(setting["test_prob"], method["score_key"])
            for method in SCORE_METHODS
        }
        higher_better_map = {method["score_label"]: bool(method["higher_better"]) for method in SCORE_METHODS}

        for subset_size in SUBSET_SIZES:
            rank = target_rank(subset_size)
            rng = np.random.default_rng(FIXED_SPLIT_SEED + 1000 * setting_index + subset_size)
            for repeat in range(REPEATS):
                subset_rel = stratified_subset_indices(setting["selection_labels"], subset_size, rng)
                retained_masks: Dict[str, np.ndarray] = {}
                metrics: Dict[str, Dict[str, float]] = {}
                for score_label in selection_scores_map:
                    subset_scores = selection_scores_map[score_label][subset_rel]
                    retained_masks[score_label] = retained_mask_for_subset(
                        subset_scores,
                        test_scores_map[score_label],
                        rank=rank,
                        higher_better=higher_better_map[score_label],
                    )
                    metrics[score_label] = evaluate_mask(
                        retained_masks[score_label],
                        setting["test_labels"],
                        setting["test_prob"],
                    )
                for left, right in pairs:
                    disagreement = np.mean(retained_masks[left] != retained_masks[right])
                    pair_rows.append(
                        {
                            "setting_key": setting["setting_key"],
                            "setting_label": setting["setting_label"],
                            "subset_size": int(subset_size),
                            "repeat_id": int(repeat),
                            "pair_label": f"{left} vs {right}",
                            "disagreement_rate": float(disagreement),
                            "abs_coverage_diff": float(abs(metrics[left]["coverage"] - metrics[right]["coverage"])),
                            "abs_risk_diff": float(abs(metrics[left]["selective_risk"] - metrics[right]["selective_risk"])),
                        }
                    )

    pair_df = pd.DataFrame(pair_rows).sort_values(["pair_label", "subset_size", "repeat_id"]).reset_index(drop=True)
    summary_df = summarize(pair_df)

    raw_csv_path = outputs_dir / "score_equivalence_runs.csv"
    summary_csv_path = tables_dir / "score_equivalence_summary.csv"
    latex_table_path = tables_dir / "score_equivalence_table.tex"
    pair_df.to_csv(raw_csv_path, index=False)
    summary_df.to_csv(summary_csv_path, index=False)
    latex_table_path.write_text(build_latex_table(summary_df), encoding="utf-8")

    results = {
        "status": "completed",
        "project_root": str(project_root),
        "inputs": {
            "target_coverage": TARGET_COVERAGE,
            "repeats": REPEATS,
            "subset_sizes": SUBSET_SIZES,
            "score_methods": SCORE_METHODS,
        },
        "outputs": {
            "raw_runs_csv": str(raw_csv_path),
            "summary_csv": str(summary_csv_path),
            "latex_table": str(latex_table_path),
        },
        "summary_rows": summary_df.to_dict(orient="records"),
    }
    write_json(task_dir / "results.json", results)
    safe_print(f"[rev04_task_03] wrote {summary_csv_path}")
    return 0


def retained_mask_for_subset(
    subset_scores: np.ndarray,
    test_scores: np.ndarray,
    rank: int,
    higher_better: bool,
) -> np.ndarray:
    subset_scores = np.asarray(subset_scores, dtype=float)
    test_scores = np.asarray(test_scores, dtype=float)
    if higher_better:
        threshold = float(np.sort(subset_scores)[-rank])
        return test_scores >= threshold
    threshold = float(np.sort(subset_scores)[rank - 1])
    return test_scores <= threshold


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        error_payload = {"status": "failed", "error": str(exc), "traceback": traceback.format_exc()}
        write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        safe_print(f"[rev04_task_03] failed: {exc}")
        raise
