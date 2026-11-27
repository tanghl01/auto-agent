from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score


ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "artifacts"
OUT.mkdir(parents=True, exist_ok=True)


def ece_score(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> float:
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    total = len(y_true)
    err = 0.0
    for lo, hi in zip(bins[:-1], bins[1:]):
        if hi == 1.0:
            mask = (y_prob >= lo) & (y_prob <= hi)
        else:
            mask = (y_prob >= lo) & (y_prob < hi)
        if not mask.any():
            continue
        err += mask.mean() * abs(float(y_true[mask].mean()) - float(y_prob[mask].mean()))
    return err if total else float("nan")


def safe_metric(fn, y_true: np.ndarray, y_score: np.ndarray) -> float:
    if len(np.unique(y_true)) < 2:
        return float("nan")
    return float(fn(y_true, y_score))


def top_capture(y_true: np.ndarray, y_score: np.ndarray, frac: float = 0.20) -> tuple[float, float, float, int]:
    order = np.argsort(-y_score)
    k = int(np.ceil(frac * len(order)))
    top = order[:k]
    positives = float(y_true.sum())
    capture = float(y_true[top].sum() / positives) if positives else float("nan")
    precision = float(y_true[top].mean()) if k else float("nan")
    base = float(y_true.mean()) if len(y_true) else float("nan")
    lift = precision / base if base else float("nan")
    return capture, precision, lift, k


def bootstrap_ci(y_true: np.ndarray, y_score: np.ndarray, metric: str, n_boot: int = 500) -> tuple[float, float]:
    rng = np.random.default_rng(20260507)
    values: list[float] = []
    n = len(y_true)
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        y = y_true[idx]
        s = y_score[idx]
        if metric == "auroc":
            val = safe_metric(roc_auc_score, y, s)
        elif metric == "auprc":
            val = safe_metric(average_precision_score, y, s)
        elif metric == "top20_capture":
            val = top_capture(y, s, 0.20)[0]
        else:
            raise ValueError(metric)
        if np.isfinite(val):
            values.append(val)
    return tuple(np.quantile(values, [0.025, 0.975])) if values else (float("nan"), float("nan"))


pred_path = ROOT / "exp/manual_feature_ablation_20260507/artifacts/feature_ablation_predictions.csv"
pred = pd.read_csv(pred_path)

paper_rows = []
for model, group in pred.groupby("model"):
    paper = (
        group.groupby("paper_id")
        .agg(
            any_flip=("flip", "max"),
            max_score=("predicted_probability", "max"),
            mean_score=("predicted_probability", "mean"),
        )
        .reset_index()
    )
    for score_col in ["max_score", "mean_score"]:
        y = paper["any_flip"].to_numpy()
        s = paper[score_col].to_numpy()
        capture, precision, lift, inspected = top_capture(y, s, 0.20)
        auroc = safe_metric(roc_auc_score, y, s)
        auprc = safe_metric(average_precision_score, y, s)
        brier = float(brier_score_loss(y, s))
        row = {
            "model": model,
            "paper_score": score_col,
            "n_papers": int(len(paper)),
            "papers_with_any_flip": int(y.sum()),
            "paper_flip_rate": float(y.mean()),
            "auroc": auroc,
            "auroc_ci_low": bootstrap_ci(y, s, "auroc")[0],
            "auroc_ci_high": bootstrap_ci(y, s, "auroc")[1],
            "auprc": auprc,
            "auprc_ci_low": bootstrap_ci(y, s, "auprc")[0],
            "auprc_ci_high": bootstrap_ci(y, s, "auprc")[1],
            "brier": brier,
            "ece": ece_score(y, s),
            "top20_inspected_papers": inspected,
            "top20_capture": capture,
            "top20_capture_ci_low": bootstrap_ci(y, s, "top20_capture")[0],
            "top20_capture_ci_high": bootstrap_ci(y, s, "top20_capture")[1],
            "top20_precision": precision,
            "top20_lift": lift,
        }
        paper_rows.append(row)

paper_summary = pd.DataFrame(paper_rows).sort_values(["paper_score", "auroc", "auprc"], ascending=[True, False, False])
paper_summary.to_csv(OUT / "paper_level_triage_summary.csv", index=False)

calib_path = ROOT / "exp/revrun_20260507_052900_r01_task_02/calibration_summary.csv"
calib = pd.read_csv(calib_path)
calib = calib[calib["condition"].eq("canonical_excluded")].copy()
same_post = calib[calib["method"].isin(["none", "platt", "isotonic"])].sort_values(["method", "model"])
same_post.to_csv(OUT / "same_postprocessing_calibration.csv", index=False)

threshold_path = ROOT / "exp/task_06/threshold_sensitivity.csv"
threshold = pd.read_csv(threshold_path)
threshold_focus = threshold[threshold["total_flips"] > 0].copy()
threshold_focus.to_csv(OUT / "threshold_sensitivity_nonzero.csv", index=False)

summary = {
    "paper_level": {
        "n_papers": int(paper_summary["n_papers"].iloc[0]),
        "papers_with_any_flip": int(paper_summary["papers_with_any_flip"].iloc[0]),
        "best_max_score_model": paper_summary[paper_summary["paper_score"].eq("max_score")].iloc[0].to_dict(),
        "boundary_max_score": paper_summary[
            paper_summary["model"].eq("boundary_q_aspect") & paper_summary["paper_score"].eq("max_score")
        ].iloc[0].to_dict(),
    },
    "threshold_sensitivity": {
        "nonzero_thresholds": int(len(threshold_focus)),
        "min_nonzero_threshold": float(threshold_focus["threshold"].min()),
        "max_nonzero_threshold": float(threshold_focus["threshold"].max()),
        "flip_rate_min": float(threshold_focus["flip_rate"].min()),
        "flip_rate_max": float(threshold_focus["flip_rate"].max()),
        "coverage_min": float(threshold_focus["critical_band_coverage"].min()),
        "coverage_max": float(threshold_focus["critical_band_coverage"].max()),
    },
}
(OUT / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True))
print(json.dumps(summary, indent=2, sort_keys=True))
