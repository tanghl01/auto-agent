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
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
from sklearn.model_selection import train_test_split


PRINT_ENABLED = True
FIXED_SPLIT_SEED = 20260416
TARGET_COVERAGE = 0.90
REPEATS = 1000
SUBSET_SIZES = [50, 100, 250, 500, 1000]
TARGET_PREVALENCES = [0.50, 0.20, 0.10, 0.05]
UNDERCOVERAGE_FLOOR = TARGET_COVERAGE - 0.05
MATCHED_TEST_SIZE = 2500
SETTINGS = [
    {
        "setting_key": "adult_logistic_regression",
        "setting_label": "Adult / Logistic Regression",
        "dataset_slug": "adult_income",
        "dataset_label": "Adult Income",
    },
    {
        "setting_key": "default_credit_logistic_regression",
        "setting_label": "Default Credit / Logistic Regression",
        "dataset_slug": "default_credit_card_clients",
        "dataset_label": "Default Credit Card Clients",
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
    if isinstance(value, (np.ndarray,)):
        return value.tolist()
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


def load_setting(project_root: Path, dataset_slug: str) -> Tuple[np.ndarray, np.ndarray]:
    payload = np.load(project_root / "exp" / "task_01" / "data" / dataset_slug / "base.npz")
    return np.asarray(payload["X"], dtype=np.float32), np.asarray(payload["y"], dtype=np.int64)


def fit_fixed_pipeline(features: np.ndarray, labels: np.ndarray) -> Dict[str, Any]:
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
    selection_prob = np.clip(expit(selection_raw / temperature), 1e-12, 1.0 - 1e-12)
    test_prob = np.clip(expit(test_raw / temperature), 1e-12, 1.0 - 1e-12)
    selection_scores = -(selection_prob * np.log(selection_prob) + (1.0 - selection_prob) * np.log(1.0 - selection_prob))
    test_scores = -(test_prob * np.log(test_prob) + (1.0 - test_prob) * np.log(1.0 - test_prob))
    return {
        "selection_scores": selection_scores,
        "selection_labels": labels[splits["selection_pool"]],
        "test_scores": test_scores,
        "test_probs": test_prob,
        "test_labels": labels[splits["test"]],
    }


def stratified_prevalence_subset(
    labels: np.ndarray,
    subset_size: int,
    target_prevalence: float,
    rng: np.random.Generator,
) -> np.ndarray:
    labels = np.asarray(labels, dtype=np.int64)
    pos_idx = np.flatnonzero(labels == 1)
    neg_idx = np.flatnonzero(labels == 0)
    n_pos = int(round(subset_size * float(target_prevalence)))
    n_pos = max(1, min(subset_size - 1, n_pos))
    n_neg = subset_size - n_pos
    if n_pos > len(pos_idx) or n_neg > len(neg_idx):
        raise ValueError(
            f"Cannot sample subset_size={subset_size} at target_prevalence={target_prevalence:.2f} "
            f"from pool with {len(pos_idx)} positives and {len(neg_idx)} negatives."
        )
    chosen_pos = rng.choice(pos_idx, size=n_pos, replace=False)
    chosen_neg = rng.choice(neg_idx, size=n_neg, replace=False)
    subset = np.concatenate([chosen_pos, chosen_neg]).astype(np.int64)
    rng.shuffle(subset)
    return subset


def build_matched_test_pools(test_labels: np.ndarray, base_seed: int) -> Dict[float, np.ndarray]:
    pools: Dict[float, np.ndarray] = {}
    for prevalence_index, target_prevalence in enumerate(TARGET_PREVALENCES):
        rng = np.random.default_rng(base_seed + 100 * prevalence_index)
        pools[target_prevalence] = stratified_prevalence_subset(
            test_labels,
            MATCHED_TEST_SIZE,
            target_prevalence,
            rng,
        )
    return pools


def choose_threshold(sorted_scores: np.ndarray) -> float:
    subset_size = int(len(sorted_scores))
    coverage = np.arange(1, subset_size + 1, dtype=float) / float(subset_size)
    rank = int(np.argmin(np.abs(coverage - TARGET_COVERAGE))) + 1
    return float(sorted_scores[rank - 1])


def evaluate_on_subset(
    scores: np.ndarray,
    probs: np.ndarray,
    labels: np.ndarray,
    threshold: float,
) -> Dict[str, float]:
    retained = np.asarray(scores, dtype=float) <= float(threshold)
    coverage = float(retained.mean())
    if retained.any():
        predictions = (np.asarray(probs, dtype=float)[retained] >= 0.5).astype(np.int64)
        selective_risk = float((predictions != np.asarray(labels, dtype=np.int64)[retained]).mean())
    else:
        selective_risk = 1.0
    return {
        "realized_coverage": coverage,
        "selective_risk": selective_risk,
    }


def summarize_runs(run_df: pd.DataFrame) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for (setting_key, subset_size, target_prevalence, eval_regime), group in run_df.groupby(
        ["setting_key", "subset_size", "target_prevalence", "eval_regime"], sort=True
    ):
        first = group.iloc[0]
        coverage = pd.to_numeric(group["realized_coverage"], errors="coerce")
        risk = pd.to_numeric(group["selective_risk"], errors="coerce")
        rows.append(
            {
                "setting_key": setting_key,
                "setting_label": first["setting_label"],
                "subset_size": int(subset_size),
                "target_prevalence": float(target_prevalence),
                "eval_regime": eval_regime,
                "eval_regime_label": first["eval_regime_label"],
                "coverage_mean": float(coverage.mean()),
                "coverage_q025": float(coverage.quantile(0.025)),
                "coverage_q975": float(coverage.quantile(0.975)),
                "undercoverage_rate_lt_0p85": float((coverage < UNDERCOVERAGE_FLOOR).mean()),
                "selective_risk_mean": float(risk.mean()),
            }
        )
    return pd.DataFrame(rows).sort_values(
        ["setting_label", "target_prevalence", "subset_size", "eval_regime"]
    ).reset_index(drop=True)


def build_latex_table(summary_df: pd.DataFrame) -> str:
    lines = [
        "\\begin{table*}[t]",
        "\\centering",
        "\\caption{Matched-prevalence prevalence audit. The threshold-selection subset is prevalence-controlled as in the original audit, but results are evaluated both on the native fixed test set and on a fixed matched-prevalence test pool of size 2{,}500. Reported values are severe undercoverage rates $P(\\hat{C}<0.85)$ for subset sizes $n=50$ and $n=250$.}",
        "\\label{tab:rev04_matched_prevalence_audit}",
        "\\begin{adjustbox}{max width=\\textwidth}",
        "\\begin{tabular}{lcccc}",
        "\\hline",
        "Setting / target prevalence & Native @ $n=50$ & Matched @ $n=50$ & Native @ $n=250$ & Matched @ $n=250$ \\\\",
        "\\hline",
    ]
    for setting_label in summary_df["setting_label"].drop_duplicates().tolist():
        subset = summary_df[summary_df["setting_label"] == setting_label]
        for target_prevalence in TARGET_PREVALENCES:
            native_50 = subset[
                (subset["target_prevalence"] == target_prevalence)
                & (subset["subset_size"] == 50)
                & (subset["eval_regime"] == "native_test")
            ].iloc[0]
            matched_50 = subset[
                (subset["target_prevalence"] == target_prevalence)
                & (subset["subset_size"] == 50)
                & (subset["eval_regime"] == "matched_test")
            ].iloc[0]
            native_250 = subset[
                (subset["target_prevalence"] == target_prevalence)
                & (subset["subset_size"] == 250)
                & (subset["eval_regime"] == "native_test")
            ].iloc[0]
            matched_250 = subset[
                (subset["target_prevalence"] == target_prevalence)
                & (subset["subset_size"] == 250)
                & (subset["eval_regime"] == "matched_test")
            ].iloc[0]
            lines.append(
                f"{setting_label}, $\\pi={target_prevalence:.2f}$ & "
                f"{native_50['undercoverage_rate_lt_0p85']:.3f} & "
                f"{matched_50['undercoverage_rate_lt_0p85']:.3f} & "
                f"{native_250['undercoverage_rate_lt_0p85']:.3f} & "
                f"{matched_250['undercoverage_rate_lt_0p85']:.3f} \\\\"
            )
        lines.append("\\hline")
    lines.extend(["\\end{tabular}", "\\end{adjustbox}", "\\end{table*}"])
    return "\n".join(lines) + "\n"


def main() -> int:
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    project_root = find_project_root(script_path)
    outputs_dir = task_dir / "outputs"
    tables_dir = outputs_dir / "tables"
    ensure_dir(tables_dir)

    run_rows: List[Dict[str, Any]] = []
    settings_metadata: List[Dict[str, Any]] = []

    for setting_index, setting in enumerate(SETTINGS):
        safe_print(f"[rev04_task_02] {setting['setting_key']}")
        features, labels = load_setting(project_root, setting["dataset_slug"])
        fixed = fit_fixed_pipeline(features, labels)
        matched_test_pools = build_matched_test_pools(
            fixed["test_labels"],
            base_seed=FIXED_SPLIT_SEED + 1000 * setting_index,
        )
        settings_metadata.append(
            {
                **setting,
                "selection_pool_size": int(len(fixed["selection_labels"])),
                "selection_pool_prevalence": float(np.mean(fixed["selection_labels"])),
                "test_size": int(len(fixed["test_labels"])),
                "test_prevalence": float(np.mean(fixed["test_labels"])),
                "matched_test_size": MATCHED_TEST_SIZE,
            }
        )
        for subset_size in SUBSET_SIZES:
            for prevalence_index, target_prevalence in enumerate(TARGET_PREVALENCES):
                rng = np.random.default_rng(
                    FIXED_SPLIT_SEED + 1000 * setting_index + 100 * prevalence_index + subset_size
                )
                matched_idx = matched_test_pools[target_prevalence]
                for repeat in range(REPEATS):
                    subset_rel = stratified_prevalence_subset(
                        fixed["selection_labels"],
                        subset_size,
                        target_prevalence,
                        rng,
                    )
                    threshold = choose_threshold(np.sort(fixed["selection_scores"][subset_rel]))
                    for eval_regime, eval_regime_label, eval_idx in [
                        ("native_test", "Native fixed test", None),
                        ("matched_test", "Matched-prevalence fixed test", matched_idx),
                    ]:
                        if eval_idx is None:
                            metrics = evaluate_on_subset(
                                fixed["test_scores"],
                                fixed["test_probs"],
                                fixed["test_labels"],
                                threshold,
                            )
                        else:
                            metrics = evaluate_on_subset(
                                fixed["test_scores"][eval_idx],
                                fixed["test_probs"][eval_idx],
                                fixed["test_labels"][eval_idx],
                                threshold,
                            )
                        run_rows.append(
                            {
                                "setting_key": setting["setting_key"],
                                "setting_label": setting["setting_label"],
                                "subset_size": int(subset_size),
                                "target_prevalence": float(target_prevalence),
                                "repeat_id": int(repeat),
                                "eval_regime": eval_regime,
                                "eval_regime_label": eval_regime_label,
                                "realized_coverage": float(metrics["realized_coverage"]),
                                "selective_risk": float(metrics["selective_risk"]),
                            }
                        )

    run_df = pd.DataFrame(run_rows).sort_values(
        ["setting_label", "target_prevalence", "subset_size", "eval_regime", "repeat_id"]
    ).reset_index(drop=True)
    summary_df = summarize_runs(run_df)

    raw_csv_path = outputs_dir / "matched_prevalence_runs.csv"
    summary_csv_path = tables_dir / "matched_prevalence_summary.csv"
    latex_table_path = tables_dir / "matched_prevalence_table.tex"

    run_df.to_csv(raw_csv_path, index=False)
    summary_df.to_csv(summary_csv_path, index=False)
    latex_table_path.write_text(build_latex_table(summary_df), encoding="utf-8")

    results = {
        "status": "completed",
        "project_root": str(project_root),
        "inputs": {
            "target_coverage": TARGET_COVERAGE,
            "repeats": REPEATS,
            "subset_sizes": SUBSET_SIZES,
            "target_prevalences": TARGET_PREVALENCES,
            "matched_test_size": MATCHED_TEST_SIZE,
            "settings": settings_metadata,
        },
        "outputs": {
            "raw_runs_csv": str(raw_csv_path),
            "summary_csv": str(summary_csv_path),
            "latex_table": str(latex_table_path),
        },
        "summary_rows": summary_df.to_dict(orient="records"),
    }
    write_json(task_dir / "results.json", results)
    safe_print(f"[rev04_task_02] wrote {summary_csv_path}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        error_payload = {"status": "failed", "error": str(exc), "traceback": traceback.format_exc()}
        write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        safe_print(f"[rev04_task_02] failed: {exc}")
        raise
