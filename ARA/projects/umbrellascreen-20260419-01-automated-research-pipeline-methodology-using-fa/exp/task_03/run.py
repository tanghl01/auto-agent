from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.multiclass import OneVsRestClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.svm import LinearSVC


FEATURES = [
    "overall",
    "clarity",
    "soundness",
    "significance",
    "novelty",
    "weakness_count",
    "required_change_count",
    "scientific_gap_count",
    "publishability_text_ready",
    "publishability_scientific_ready",
    "scope_flag",
    "baseline_flag",
    "novelty_flag",
    "method_flag",
    "data_flag",
    "stats_flag",
    "boundary_5_6",
    "prefix_review_index",
    "prefix_best_overall",
]
LABELS = ["continue", "minimal_repair", "stop"]
SCORE_ONLY_FEATURES = ["overall"]
SCORE_PROGRESS_FEATURES = ["overall", "prefix_best_overall"]


def macro_metrics(y_true, y_pred) -> dict[str, float]:
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, average="macro", labels=LABELS)),
        "continue_recall": float(((y_true == "continue") & (y_pred == "continue")).sum() / max((y_true == "continue").sum(), 1)),
        "stop_precision": float(((y_true == "stop") & (y_pred == "stop")).sum() / max((y_pred == "stop").sum(), 1)),
    }


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    task1_dir = out_dir.parent / "task_01"
    df = pd.read_csv(task1_dir / "trace_dataset.csv")

    x = df[FEATURES].copy()
    y = df["triage_label"].copy()
    groups = df["project"].copy()
    encoder = LabelEncoder()
    y_encoded = encoder.fit_transform(y)

    def make_logreg() -> Pipeline:
        return Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler()),
                ("clf", LogisticRegression(max_iter=2000, class_weight="balanced")),
            ]
        )

    def make_forest() -> Pipeline:
        return Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
                ("clf", RandomForestClassifier(n_estimators=300, random_state=0, class_weight="balanced")),
            ]
        )

    def make_linear_svm() -> Pipeline:
        return Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler()),
                ("clf", OneVsRestClassifier(LinearSVC(class_weight="balanced", random_state=0))),
            ]
        )

    models = {
        "score_only_logreg": {"model": make_logreg(), "features": SCORE_ONLY_FEATURES},
        "score_progress_logreg": {"model": make_logreg(), "features": SCORE_PROGRESS_FEATURES},
        "logreg": {"model": make_logreg(), "features": FEATURES},
        "linear_svm": {"model": make_linear_svm(), "features": FEATURES},
        "forest": {"model": make_forest(), "features": FEATURES},
    }

    prediction_rows = []
    metrics = {}
    for name, spec in models.items():
        model = spec["model"]
        feature_cols = spec["features"]
        pred_series = pd.Series(index=df.index, dtype=object)
        for project in sorted(groups.unique()):
            train_mask = groups != project
            test_mask = groups == project
            model.fit(df.loc[train_mask, feature_cols], y_encoded[train_mask])
            pred_codes = model.predict(df.loc[test_mask, feature_cols])
            pred_labels = encoder.inverse_transform(pred_codes)
            gold_labels = y.loc[test_mask].tolist()
            review_paths = df.loc[test_mask, "review_path"].tolist()
            pred_series.loc[test_mask] = pred_labels
            for review_path, gold, pred in zip(review_paths, gold_labels, pred_labels):
                prediction_rows.append(
                    {
                        "model": name,
                        "feature_set": ",".join(feature_cols),
                        "project": project,
                        "review_path": review_path,
                        "gold": gold,
                        "pred": pred,
                    }
                )
        metrics[name] = macro_metrics(y, pred_series)

    pred_df = pd.DataFrame(prediction_rows)
    pred_df.to_csv(out_dir / "model_predictions.csv", index=False)
    (out_dir / "model_metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")

    # Fit the full-feature forest once on all rows for feature importance.
    forest = make_forest()
    forest.fit(x, y_encoded)
    clf = forest.named_steps["clf"]
    feature_importance = pd.DataFrame(
        {
            "feature": FEATURES,
            "importance": clf.feature_importances_,
        }
    ).sort_values("importance", ascending=False)
    feature_importance.to_csv(out_dir / "feature_importance.csv", index=False)

    results = {
        "num_rows": int(len(df)),
        "metrics": metrics,
        "best_model_by_macro_f1": max(metrics.items(), key=lambda item: item[1]["macro_f1"])[0],
    }
    (out_dir / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
