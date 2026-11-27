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
    out = 0.0
    for lo, hi in zip(bins[:-1], bins[1:]):
        if hi == 1.0:
            mask = (y_prob >= lo) & (y_prob <= hi)
        else:
            mask = (y_prob >= lo) & (y_prob < hi)
        if mask.any():
            out += mask.mean() * abs(float(y_true[mask].mean()) - float(y_prob[mask].mean()))
    return float(out)


def top20(y_true: np.ndarray, score: np.ndarray) -> tuple[float, float]:
    k = int(np.ceil(0.20 * len(score)))
    idx = np.argsort(-score)[:k]
    capture = float(y_true[idx].sum() / y_true.sum())
    lift = float(y_true[idx].mean() / y_true.mean())
    return capture, lift


def threshold_crossing_prob(frame: pd.DataFrame, row: pd.Series, group_col: str) -> float:
    train = frame[(frame["fold"] != row["fold"]) & (frame[group_col] == row[group_col])]
    if train.empty:
        train = frame[frame["fold"] != row["fold"]]
    shifts = train["score_delta"].to_numpy()
    margin = float(row["canonical_margin"])
    if margin >= 0:
        count = int((shifts <= -margin).sum())
    else:
        count = int((shifts >= -margin).sum())
    return float((count + 0.5) / (len(shifts) + 1.0))


replay = pd.read_csv(ROOT / "exp/task_04/replay_results.csv")
folds = pd.read_csv(ROOT / "exp/task_05/cv_predictions.csv")
folds = folds[["paper_id", "template_id", "fold"]].drop_duplicates()
folds = folds.rename(columns={"template_id": "perturbation_id"})

data = replay.merge(folds, on=["paper_id", "perturbation_id"], how="left")
data = data[data["perturbation_family"].ne("canonical")].copy()
data["flip"] = data["flip_label"].eq("flip").astype(int)
if data["fold"].isna().any():
    raise RuntimeError("Missing fold assignments for replay rows")

pred_rows = []
summary_rows = []
for group_col, label in [
    ("perturbation_family", "family_shift_cdf"),
    ("perturbation_id", "template_shift_cdf"),
]:
    probs = np.array([threshold_crossing_prob(data, row, group_col) for _, row in data.iterrows()])
    y = data["flip"].to_numpy()
    capture, lift = top20(y, probs)
    summary_rows.append(
        {
            "model": label,
            "n_rows": int(len(data)),
            "n_papers": int(data["paper_id"].nunique()),
            "n_flips": int(y.sum()),
            "flip_rate": float(y.mean()),
            "auroc": float(roc_auc_score(y, probs)),
            "auprc": float(average_precision_score(y, probs)),
            "brier": float(brier_score_loss(y, probs)),
            "ece": ece_score(y, probs),
            "top20_capture": capture,
            "top20_lift": lift,
        }
    )
    tmp = data[["fold", "paper_id", "perturbation_id", "perturbation_family", "flip"]].copy()
    tmp["model"] = label
    tmp["predicted_probability"] = probs
    pred_rows.append(tmp)

predictions = pd.concat(pred_rows, ignore_index=True)
summary = pd.DataFrame(summary_rows)
predictions.to_csv(OUT / "threshold_crossing_predictions.csv", index=False)
summary.to_csv(OUT / "threshold_crossing_summary.csv", index=False)
(OUT / "summary.json").write_text(json.dumps(summary_rows, indent=2, sort_keys=True))
print(summary.to_string(index=False))
