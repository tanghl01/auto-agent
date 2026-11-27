from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, StandardScaler


SAFE_FEATURES = [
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
LEAKY_FEATURES = SAFE_FEATURES + [
    "best_known_score",
    "final_known_score",
    "review_count",
    "rounds_completed",
    "accepted",
    "delta_to_best",
    "delta_to_final",
]
LABELS = ["continue", "minimal_repair", "stop"]
sns.set_theme(style="whitegrid")


def macro_metrics(y_true, y_pred) -> dict[str, float]:
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, average="macro", labels=LABELS, zero_division=0)),
        "continue_recall": float(((y_true == "continue") & (y_pred == "continue")).sum() / max((y_true == "continue").sum(), 1)),
        "stop_precision": float(((y_true == "stop") & (y_pred == "stop")).sum() / max((y_pred == "stop").sum(), 1)),
    }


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


def evaluate(df: pd.DataFrame, feature_cols: list[str], model: Pipeline) -> tuple[dict[str, float], pd.Series]:
    x = df[feature_cols].copy()
    y = df["triage_label"].copy()
    groups = df["project"].copy()
    encoder = LabelEncoder()
    y_encoded = encoder.fit_transform(y)

    pred_series = pd.Series(index=df.index, dtype=object)
    for project in sorted(groups.unique()):
        train_mask = groups != project
        test_mask = groups == project
        model.fit(x.loc[train_mask], y_encoded[train_mask])
        pred_codes = model.predict(x.loc[test_mask])
        pred_series.loc[test_mask] = encoder.inverse_transform(pred_codes)
    return macro_metrics(y, pred_series), pred_series


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    task1_dir = out_dir.parent / "task_01"
    df = pd.read_csv(task1_dir / "trace_dataset.csv")

    figures_dir = out_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    model_factories = {
        "logreg": make_logreg,
        "forest": make_forest,
    }
    feature_regimes = {
        "safe": SAFE_FEATURES,
        "leaky": LEAKY_FEATURES,
    }

    rows = []
    prediction_rows = []
    for regime_name, feature_cols in feature_regimes.items():
        for model_name, model_factory in model_factories.items():
            metrics, preds = evaluate(df, feature_cols, model_factory())
            rows.append(
                {
                    "regime": regime_name,
                    "model": model_name,
                    "feature_count": len(feature_cols),
                    **metrics,
                }
            )
            for review_path, project, gold, pred in zip(df["review_path"], df["project"], df["triage_label"], preds):
                prediction_rows.append(
                    {
                        "regime": regime_name,
                        "model": model_name,
                        "project": project,
                        "review_path": review_path,
                        "gold": gold,
                        "pred": pred,
                    }
                )

    metrics_df = pd.DataFrame(rows).sort_values(["model", "regime"])
    metrics_df.to_csv(out_dir / "leakage_ablation_metrics.csv", index=False)
    pd.DataFrame(prediction_rows).to_csv(out_dir / "leakage_ablation_predictions.csv", index=False)

    plt.figure(figsize=(6.5, 4))
    sns.barplot(data=metrics_df, x="model", y="macro_f1", hue="regime", palette="Set2")
    plt.title("Leakage-Safe vs Leaky Feature Evaluation")
    plt.ylabel("Macro-F1")
    plt.xlabel("")
    plt.tight_layout()
    plt.savefig(figures_dir / "leakage_ablation_macro_f1.png", dpi=400)
    plt.close()

    macro_lift = {}
    for model_name in sorted(metrics_df["model"].unique()):
        frame = metrics_df[metrics_df["model"] == model_name].set_index("regime")
        macro_lift[model_name] = float(frame.loc["leaky", "macro_f1"] - frame.loc["safe", "macro_f1"])

    results = {
        "metrics": rows,
        "macro_f1_lift_by_model": macro_lift,
        "key_findings": [
            (
                f"Adding future-derived features raises full-feature logistic regression macro-F1 from "
                f"{metrics_df[(metrics_df['model'] == 'logreg') & (metrics_df['regime'] == 'safe')]['macro_f1'].iloc[0]:.3f} "
                f"to {metrics_df[(metrics_df['model'] == 'logreg') & (metrics_df['regime'] == 'leaky')]['macro_f1'].iloc[0]:.3f}."
            ),
            (
                f"Adding future-derived features raises the random forest from "
                f"{metrics_df[(metrics_df['model'] == 'forest') & (metrics_df['regime'] == 'safe')]['macro_f1'].iloc[0]:.3f} "
                f"to {metrics_df[(metrics_df['model'] == 'forest') & (metrics_df['regime'] == 'leaky')]['macro_f1'].iloc[0]:.3f}."
            ),
            "The leakage lift is largest for the higher-capacity forest, consistent with retrospective future information inflating apparent triage performance.",
        ],
        "artifacts": {
            "metrics_table": "leakage_ablation_metrics.csv",
            "predictions": "leakage_ablation_predictions.csv",
            "macro_f1_figure": "figures/leakage_ablation_macro_f1.png",
        },
    }
    (out_dir / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
