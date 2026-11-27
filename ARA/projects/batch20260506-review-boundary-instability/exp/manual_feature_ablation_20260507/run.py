from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent / "artifacts"
OUT.mkdir(parents=True, exist_ok=True)


def ece_score(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> float:
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for lo, hi in zip(bins[:-1], bins[1:]):
        mask = (y_prob >= lo) & (y_prob < hi if hi < 1.0 else y_prob <= hi)
        if not np.any(mask):
            continue
        ece += mask.mean() * abs(float(y_prob[mask].mean()) - float(y_true[mask].mean()))
    return float(ece)


def top_risk_summary(y_true: np.ndarray, y_prob: np.ndarray, frac: float) -> dict[str, float | int]:
    n = len(y_true)
    k = max(1, int(round(n * frac)))
    order = np.argsort(-y_prob)
    chosen = order[:k]
    positives = int(y_true.sum())
    captured = int(y_true[chosen].sum())
    precision = float(captured / k)
    prevalence = float(positives / n) if n else 0.0
    return {
        "top_fraction": frac,
        "top_rows": k,
        "captured_flips": captured,
        "capture_rate": float(captured / positives) if positives else 0.0,
        "precision": precision,
        "lift": float(precision / prevalence) if prevalence else 0.0,
    }


def build_frame() -> pd.DataFrame:
    replay = pd.read_csv(ROOT / "task_04" / "replay_results.csv")
    paper = pd.read_parquet(ROOT / "task_01" / "near_threshold_eval.parquet")
    paper = paper[paper["split"] == "test"].copy()
    aspect_cols = [c for c in paper.columns if c.startswith("aspect_")]
    keep_cols = ["paper_id", "normalized_overall_score", "signed_margin", "abs_margin", "review_count", "text_len"] + aspect_cols
    df = replay.merge(paper[keep_cols], on="paper_id", how="left", suffixes=("", "_paper"))
    df = df[df["perturbation_family"] != "canonical"].copy()
    df["flip"] = (df["flip_label"] == "flip").astype(int)
    df["canonical_margin_abs"] = df["canonical_margin"].abs()
    df["signed_margin_abs"] = df["signed_margin"].abs()
    return df


MODEL_SPECS: dict[str, dict[str, list[str]]] = {
    "margin_only": {
        "numeric": ["canonical_margin_abs"],
        "categorical": [],
    },
    "family_plus_margin": {
        "numeric": ["canonical_margin_abs"],
        "categorical": ["perturbation_family"],
    },
    "template_plus_margin": {
        "numeric": ["canonical_margin_abs"],
        "categorical": ["perturbation_id"],
    },
    "q_plus_margin": {
        "numeric": ["canonical_margin_abs", "perturbation_magnitude"],
        "categorical": [],
    },
    "aspect_plus_margin": {
        "numeric": [
            "canonical_margin_abs",
            "review_count",
            "text_len",
            "aspect_confidence",
            "aspect_correctness",
            "aspect_empirical_novelty_and_significance",
            "aspect_recommendation",
            "aspect_technical_novelty_and_significance",
        ],
        "categorical": [],
    },
    "boundary_q_aspect": {
        "numeric": [
            "canonical_margin_abs",
            "perturbation_magnitude",
            "review_count",
            "text_len",
            "aspect_confidence",
            "aspect_correctness",
            "aspect_empirical_novelty_and_significance",
            "aspect_recommendation",
            "aspect_technical_novelty_and_significance",
        ],
        "categorical": [],
    },
}


def make_pipeline(numeric_cols: list[str], categorical_cols: list[str]) -> Pipeline:
    transformers = []
    if numeric_cols:
        transformers.append(
            (
                "num",
                Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())]),
                numeric_cols,
            )
        )
    if categorical_cols:
        transformers.append(
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                categorical_cols,
            )
        )
    pre = ColumnTransformer(transformers=transformers, remainder="drop")
    clf = LogisticRegression(max_iter=1000, class_weight="balanced", solver="lbfgs")
    return Pipeline([("pre", pre), ("clf", clf)])


def evaluate(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    groups = df["paper_id"].to_numpy()
    y = df["flip"].to_numpy()
    gkf = GroupKFold(n_splits=5)
    pred_frames = []
    for model_name, spec in MODEL_SPECS.items():
        probs = np.zeros(len(df), dtype=float)
        folds = np.zeros(len(df), dtype=int)
        columns = spec["numeric"] + spec["categorical"]
        for fold, (train_idx, test_idx) in enumerate(gkf.split(df[columns], y, groups)):
            pipe = make_pipeline(spec["numeric"], spec["categorical"])
            pipe.fit(df.iloc[train_idx][columns], y[train_idx])
            probs[test_idx] = pipe.predict_proba(df.iloc[test_idx][columns])[:, 1]
            folds[test_idx] = fold
        pred_frames.append(
            pd.DataFrame(
                {
                    "model": model_name,
                    "fold": folds,
                    "paper_id": df["paper_id"].to_numpy(),
                    "perturbation_id": df["perturbation_id"].to_numpy(),
                    "perturbation_family": df["perturbation_family"].to_numpy(),
                    "flip": y,
                    "predicted_probability": probs,
                }
            )
        )
    pred = pd.concat(pred_frames, ignore_index=True)
    rows = []
    for model, g in pred.groupby("model"):
        yy = g["flip"].to_numpy()
        pp = g["predicted_probability"].to_numpy()
        top20 = top_risk_summary(yy, pp, 0.20)
        rows.append(
            {
                "model": model,
                "n_rows": int(len(g)),
                "n_papers": int(g["paper_id"].nunique()),
                "n_flips": int(yy.sum()),
                "flip_rate": float(yy.mean()),
                "auroc": float(roc_auc_score(yy, pp)),
                "auprc": float(average_precision_score(yy, pp)),
                "brier": float(brier_score_loss(yy, pp)),
                "ece": ece_score(yy, pp),
                "top20_capture": top20["capture_rate"],
                "top20_lift": top20["lift"],
            }
        )
    return pd.DataFrame(rows).sort_values("auroc", ascending=False), pred


def bootstrap_deltas(pred: pd.DataFrame, reference: str, comparator: str, reps: int = 1000) -> dict[str, float | str]:
    rng = np.random.default_rng(20260507)
    wide = pred[pred["model"].isin([reference, comparator])].pivot_table(
        index=["paper_id", "perturbation_id"],
        columns="model",
        values=["flip", "predicted_probability"],
        aggfunc="first",
    )
    paper_ids = np.array(sorted({idx[0] for idx in wide.index}))
    paper_to_idx = {
        pid: np.flatnonzero(np.array([idx[0] for idx in wide.index]) == pid)
        for pid in paper_ids
    }
    y_all = wide[("flip", reference)].to_numpy()
    pr_all = wide[("predicted_probability", reference)].to_numpy()
    pc_all = wide[("predicted_probability", comparator)].to_numpy()
    obs = []
    for _ in range(reps):
        sampled = rng.choice(paper_ids, size=len(paper_ids), replace=True)
        idx = np.concatenate([paper_to_idx[pid] for pid in sampled])
        y = y_all[idx]
        if len(np.unique(y)) < 2:
            continue
        pr = pr_all[idx]
        pc = pc_all[idx]
        obs.append(float(roc_auc_score(y, pr) - roc_auc_score(y, pc)))
    arr = np.array(obs)
    return {
        "reference": reference,
        "comparator": comparator,
        "metric": "auroc_delta",
        "delta_mean": float(arr.mean()),
        "ci_low": float(np.quantile(arr, 0.025)),
        "ci_high": float(np.quantile(arr, 0.975)),
        "n_bootstrap": int(len(arr)),
    }


def main() -> None:
    df = build_frame()
    summary, pred = evaluate(df)
    summary.to_csv(OUT / "feature_ablation_summary.csv", index=False)
    pred.to_csv(OUT / "feature_ablation_predictions.csv", index=False)
    deltas = [
        bootstrap_deltas(pred, "boundary_q_aspect", "margin_only"),
        bootstrap_deltas(pred, "boundary_q_aspect", "family_plus_margin"),
        bootstrap_deltas(pred, "boundary_q_aspect", "template_plus_margin"),
        bootstrap_deltas(pred, "boundary_q_aspect", "q_plus_margin"),
        bootstrap_deltas(pred, "boundary_q_aspect", "aspect_plus_margin"),
    ]
    with (OUT / "feature_ablation_deltas.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(deltas[0].keys()))
        writer.writeheader()
        writer.writerows(deltas)
    result = {
        "n_rows": int(len(df)),
        "n_papers": int(df["paper_id"].nunique()),
        "n_flips": int(df["flip"].sum()),
        "outputs": [
            "feature_ablation_summary.csv",
            "feature_ablation_predictions.csv",
            "feature_ablation_deltas.csv",
        ],
    }
    (OUT / "summary.json").write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
