from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "artifacts"
OUT.mkdir(parents=True, exist_ok=True)


def fit_oof(frame: pd.DataFrame, columns: list[str]) -> np.ndarray:
    groups = frame["dataset"].astype(str) + "|" + frame["example_id"].astype(str)
    out = np.zeros(len(frame), dtype=float)
    cv = GroupKFold(n_splits=5)
    for train_idx, test_idx in cv.split(frame, frame["event"], groups):
        categorical = [c for c in columns if c == "condition"]
        numeric = [c for c in columns if c != "condition"]
        transformers = []
        if categorical:
            transformers.append(("cat", OneHotEncoder(handle_unknown="ignore"), categorical))
        if numeric:
            transformers.append(("num", StandardScaler(), numeric))
        pre = ColumnTransformer(transformers)
        clf = make_pipeline(pre, LogisticRegression(max_iter=1000, class_weight="balanced"))
        clf.fit(frame.iloc[train_idx][columns], frame.iloc[train_idx]["event"])
        out[test_idx] = clf.predict_proba(frame.iloc[test_idx][columns])[:, 1]
    return out


context = pd.read_csv(ROOT / "exp/manual_visible_context_predictors_20260507/context_audit_all_controls.csv")
baseline = (
    context[context["control"].eq("no_compression")][["dataset", "example_id", "f1"]]
    .rename(columns={"f1": "baseline_f1"})
)
rows = context[context["control"].ne("no_compression")].merge(baseline, on=["dataset", "example_id"], how="left")
rows["event"] = (rows["f1"] < rows["baseline_f1"] - 1e-12).astype(int)
rows["condition"] = rows["dataset"].astype(str) + "|" + rows["control"].astype(str) + "|" + rows["nominal_ratio"].astype(str)

feature_sets = {
    "condition_only": ["condition"],
    "condition_plus_prewrap": ["condition", "prewrap_ratio"],
    "condition_plus_visible": ["condition", "visible_context_tokens"],
    "condition_plus_prewrap_visible": ["condition", "prewrap_ratio", "visible_context_tokens"],
}

prediction_frames = []
summary_rows = []
for name, columns in feature_sets.items():
    prob = fit_oof(rows, columns)
    y = rows["event"].to_numpy()
    summary_rows.append(
        {
            "feature_set": name,
            "n_rows": int(len(rows)),
            "n_examples": int(rows[["dataset", "example_id"]].drop_duplicates().shape[0]),
            "n_conditions": int(rows["condition"].nunique()),
            "event_rate": float(y.mean()),
            "auroc": float(roc_auc_score(y, prob)),
            "auprc": float(average_precision_score(y, prob)),
            "brier": float(brier_score_loss(y, prob)),
            "mean_probability": float(prob.mean()),
        }
    )
    tmp = rows[["dataset", "example_id", "control", "nominal_ratio", "condition", "event"]].copy()
    tmp["feature_set"] = name
    tmp["probability"] = prob
    prediction_frames.append(tmp)

condition_rows = []
for condition, group in rows.groupby("condition"):
    if group["event"].nunique() < 2:
        continue
    condition_rows.append(
        {
            "condition": condition,
            "n_rows": int(len(group)),
            "event_rate": float(group["event"].mean()),
            "visible_auroc": float(roc_auc_score(group["event"], group["visible_context_tokens"])),
            "visible_auprc": float(average_precision_score(group["event"], group["visible_context_tokens"])),
        }
    )

summary = pd.DataFrame(summary_rows)
predictions = pd.concat(prediction_frames, ignore_index=True)
condition_summary = pd.DataFrame(condition_rows).sort_values("condition")

summary.to_csv(OUT / "conditioned_visible_increment_summary.csv", index=False)
predictions.to_csv(OUT / "conditioned_visible_increment_predictions.csv", index=False)
condition_summary.to_csv(OUT / "within_condition_visible_screen.csv", index=False)

payload = {
    "rows": int(len(rows)),
    "examples": int(rows[["dataset", "example_id"]].drop_duplicates().shape[0]),
    "conditions": int(rows["condition"].nunique()),
    "event_rate": float(rows["event"].mean()),
    "summary": summary_rows,
}
(OUT / "summary.json").write_text(json.dumps(payload, indent=2, sort_keys=True))
print(summary.to_string(index=False))
