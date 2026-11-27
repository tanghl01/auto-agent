from __future__ import annotations

import itertools
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, StandardScaler


LABELS = ["continue", "minimal_repair", "stop"]
FULL_FEATURES = [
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
FEATURE_SETS = {
    "score_only": ["overall"],
    "progress_only": ["prefix_review_index", "prefix_best_overall"],
    "score_progress": ["overall", "prefix_best_overall"],
    "non_progress": [feature for feature in FULL_FEATURES if feature not in {"boundary_5_6", "prefix_review_index", "prefix_best_overall"}],
    "full": FULL_FEATURES,
}
sns.set_theme(style="whitegrid")


def metric_rows(y_true, y_pred) -> dict[str, float]:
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


def lopo_predict(df: pd.DataFrame, labels: pd.Series, features: list[str]) -> pd.Series:
    encoder = LabelEncoder()
    y_encoded = encoder.fit_transform(labels)
    pred = pd.Series(index=df.index, dtype=object)
    for project in sorted(df["project"].unique()):
        train_mask = df["project"] != project
        test_mask = df["project"] == project
        model = make_logreg()
        model.fit(df.loc[train_mask, features], y_encoded[train_mask])
        pred.loc[test_mask] = encoder.inverse_transform(model.predict(df.loc[test_mask, features]))
    return pred


def exact_sign_flip_pvalue(diff: np.ndarray) -> float:
    values = []
    for signs in itertools.product([-1.0, 1.0], repeat=len(diff)):
        values.append(abs(np.mean(diff * np.array(signs))))
    observed = abs(float(np.mean(diff)))
    return float(sum(value >= observed - 1e-12 for value in values) / len(values))


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    task1_dir = out_dir.parent / "task_01"
    task5_dir = out_dir.parent / "task_05"
    df = pd.read_csv(task1_dir / "trace_dataset.csv")
    per_project = pd.read_csv(task5_dir / "per_project_policy_metrics.csv")

    figures_dir = out_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    labels = df["triage_label"].copy()
    ablation_rows = []
    prediction_rows = []
    for name, features in FEATURE_SETS.items():
        preds = lopo_predict(df, labels, features)
        ablation_rows.append({"feature_set": name, "feature_count": len(features), **metric_rows(labels, preds)})
        for project, review_path, gold, pred in zip(df["project"], df["review_path"], labels, preds):
            prediction_rows.append(
                {
                    "feature_set": name,
                    "project": project,
                    "review_path": review_path,
                    "gold": gold,
                    "pred": pred,
                }
            )
    ablation_df = pd.DataFrame(ablation_rows).sort_values("macro_f1", ascending=False)
    ablation_df.to_csv(out_dir / "progression_ablation_metrics.csv", index=False)
    pd.DataFrame(prediction_rows).to_csv(out_dir / "progression_ablation_predictions.csv", index=False)

    plt.figure(figsize=(7, 4))
    sns.barplot(data=ablation_df, x="feature_set", y="macro_f1", palette="Set2")
    plt.title("Nested Ablation of Prefix-Safe Logistic Feature Sets")
    plt.ylabel("Macro-F1")
    plt.xlabel("")
    plt.tight_layout()
    plt.savefig(figures_dir / "progression_ablation_macro_f1.png", dpi=400)
    plt.close()

    comparison_rows = []
    for baseline in ["score_threshold", "blocker_rule"]:
        pivot = (
            per_project[per_project["policy"].isin(["score_progress_logreg", baseline])]
            .pivot(index="project", columns="policy", values="macro_f1")
            .fillna(0.0)
        )
        diff = (pivot["score_progress_logreg"] - pivot[baseline]).to_numpy()
        comparison_rows.append(
            {
                "baseline": baseline,
                "mean_macro_f1_diff": float(diff.mean()),
                "wins": int((diff > 0).sum()),
                "losses": int((diff < 0).sum()),
                "ties": int((diff == 0).sum()),
                "exact_sign_flip_pvalue": exact_sign_flip_pvalue(diff),
            }
        )
    comparison_df = pd.DataFrame(comparison_rows)
    comparison_df.to_csv(out_dir / "paired_project_comparison.csv", index=False)

    results = {
        "feature_ablation": ablation_rows,
        "paired_project_comparison": comparison_rows,
        "key_findings": [
            (
                f"The logistic nested ablation peaks at the score_progress feature set with macro-F1 "
                f"{ablation_df.loc[ablation_df['feature_set'] == 'score_progress', 'macro_f1'].iloc[0]:.3f}, "
                f"while the non_progress feature set drops to "
                f"{ablation_df.loc[ablation_df['feature_set'] == 'non_progress', 'macro_f1'].iloc[0]:.3f}."
            ),
            (
                f"Against score_threshold, score_progress_logreg has a mean project-level macro-F1 advantage of "
                f"{comparison_df.loc[comparison_df['baseline'] == 'score_threshold', 'mean_macro_f1_diff'].iloc[0]:.3f} "
                f"with exact sign-flip p-value "
                f"{comparison_df.loc[comparison_df['baseline'] == 'score_threshold', 'exact_sign_flip_pvalue'].iloc[0]:.3f}."
            ),
            "The paired project-level comparison is suggestive rather than definitive, reinforcing the paper's case-study framing.",
        ],
        "artifacts": {
            "progression_ablation_metrics": "progression_ablation_metrics.csv",
            "progression_ablation_predictions": "progression_ablation_predictions.csv",
            "paired_project_comparison": "paired_project_comparison.csv",
            "progression_ablation_figure": "figures/progression_ablation_macro_f1.png",
        },
    }
    (out_dir / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
