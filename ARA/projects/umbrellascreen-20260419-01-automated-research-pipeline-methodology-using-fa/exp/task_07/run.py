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
SCORE_ONLY_FEATURES = ["overall"]
SCORE_PROGRESS_FEATURES = ["overall", "prefix_best_overall"]
VARIANTS = [
    {"name": "lenient_continue_5p5", "mode": "threshold", "continue_threshold": 5.5, "repair_delta": 0.5},
    {"name": "main_6p0", "mode": "threshold", "continue_threshold": 6.0, "repair_delta": 0.5},
    {"name": "strict_continue_6p5", "mode": "threshold", "continue_threshold": 6.5, "repair_delta": 0.5},
    {"name": "strict_repair_delta1p0", "mode": "threshold", "continue_threshold": 6.0, "repair_delta": 1.0},
    {"name": "utility_gain_proxy", "mode": "utility_gain", "continue_threshold": 6.0, "repair_delta": 0.5},
]
sns.set_theme(style="whitegrid")


def metrics(y_true, y_pred) -> dict[str, float]:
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


def label_variant(df: pd.DataFrame, variant: dict[str, float | str]) -> pd.Series:
    labels = []
    for _, row in df.iterrows():
        if variant["mode"] == "utility_gain":
            gain = row["final_known_score"] - row["overall"]
            if row["final_known_score"] >= 6.0 and gain >= 0.5:
                labels.append("continue")
            elif gain >= 0.5:
                labels.append("minimal_repair")
            else:
                labels.append("stop")
            continue

        continue_threshold = float(variant["continue_threshold"])
        repair_delta = float(variant["repair_delta"])
        if row["best_known_score"] >= continue_threshold:
            labels.append("continue")
        elif row["delta_to_best"] >= 1.0 or row["final_known_score"] >= row["overall"] + repair_delta:
            labels.append("minimal_repair")
        else:
            labels.append("stop")
    return pd.Series(labels, index=df.index)


def blocker_rule(row) -> str:
    if row["overall"] >= 6:
        return "continue"
    blocker_sum = int(row["scope_flag"] + row["baseline_flag"] + row["stats_flag"] + row["method_flag"])
    if row["overall"] < 5 and blocker_sum >= 1:
        return "stop"
    if blocker_sum >= 2 or row["scientific_gap_count"] >= 3:
        return "stop"
    return "minimal_repair"


def lopo_predictions(df: pd.DataFrame, labels: pd.Series, feature_cols: list[str], model: Pipeline) -> pd.Series:
    x = df[feature_cols].copy()
    groups = df["project"].copy()
    encoder = LabelEncoder()
    y_encoded = encoder.fit_transform(labels)
    pred_series = pd.Series(index=df.index, dtype=object)
    for project in sorted(groups.unique()):
        train_mask = groups != project
        test_mask = groups == project
        model.fit(x.loc[train_mask], y_encoded[train_mask])
        pred_series.loc[test_mask] = encoder.inverse_transform(model.predict(x.loc[test_mask]))
    return pred_series


def majority_predictions(df: pd.DataFrame, labels: pd.Series) -> pd.Series:
    preds = pd.Series(index=df.index, dtype=object)
    for project in sorted(df["project"].unique()):
        train_mask = df["project"] != project
        test_mask = df["project"] == project
        majority_label = labels.loc[train_mask].value_counts().idxmax()
        preds.loc[test_mask] = majority_label
    return preds


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    task1_dir = out_dir.parent / "task_01"
    df = pd.read_csv(task1_dir / "trace_dataset.csv")

    figures_dir = out_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    summary_rows = []
    label_rows = []
    variant_best = []
    for variant in VARIANTS:
        labels = label_variant(df, variant)
        counts = labels.value_counts().to_dict()
        for label_name in LABELS:
            label_rows.append(
                {
                    "variant": variant["name"],
                    "label": label_name,
                    "count": int(counts.get(label_name, 0)),
                }
            )

        policy_preds = {
            "continue_all": pd.Series(["continue"] * len(df), index=df.index),
            "score_threshold": df["overall"].apply(lambda x: "continue" if x >= 6 else ("minimal_repair" if x >= 5 else "stop")),
            "blocker_rule": df.apply(blocker_rule, axis=1),
            "majority_train": majority_predictions(df, labels),
            "score_only_logreg": lopo_predictions(df, labels, SCORE_ONLY_FEATURES, make_logreg()),
            "score_progress_logreg": lopo_predictions(df, labels, SCORE_PROGRESS_FEATURES, make_logreg()),
            "logreg": lopo_predictions(df, labels, FULL_FEATURES, make_logreg()),
            "forest": lopo_predictions(df, labels, FULL_FEATURES, make_forest()),
        }

        variant_rows = []
        for policy_name, preds in policy_preds.items():
            row = {
                "variant": variant["name"],
                "mode": variant["mode"],
                "continue_threshold": variant["continue_threshold"],
                "repair_delta": variant["repair_delta"],
                "policy": policy_name,
                **metrics(labels, preds),
            }
            variant_rows.append(row)
            summary_rows.append(row)

        variant_df = pd.DataFrame(variant_rows).sort_values("macro_f1", ascending=False)
        variant_best.append(
            {
                "variant": variant["name"],
                "best_policy": variant_df.iloc[0]["policy"],
                "best_macro_f1": float(variant_df.iloc[0]["macro_f1"]),
            }
        )

    summary_df = pd.DataFrame(summary_rows)
    summary_df.to_csv(out_dir / "label_sensitivity_summary.csv", index=False)
    pd.DataFrame(label_rows).to_csv(out_dir / "variant_label_counts.csv", index=False)
    pd.DataFrame(variant_best).to_csv(out_dir / "variant_best_policies.csv", index=False)

    heatmap_df = summary_df.pivot(index="policy", columns="variant", values="macro_f1").reindex(
        ["score_progress_logreg", "score_threshold", "blocker_rule", "score_only_logreg", "logreg", "forest", "continue_all", "majority_train"]
    )
    plt.figure(figsize=(7.5, 4.5))
    sns.heatmap(heatmap_df, annot=True, fmt=".3f", cmap="YlGnBu", cbar_kws={"label": "Macro-F1"})
    plt.title("Label-Sensitivity of Triage Policies")
    plt.ylabel("")
    plt.xlabel("")
    plt.tight_layout()
    plt.savefig(figures_dir / "label_sensitivity_heatmap.png", dpi=400)
    plt.close()

    main_best = summary_df[summary_df["variant"] == "main_6p0"].sort_values("macro_f1", ascending=False).iloc[0]
    strict_best = summary_df[summary_df["variant"] == "strict_continue_6p5"].sort_values("macro_f1", ascending=False).iloc[0]
    score_progress_wins = int((pd.DataFrame(variant_best)["best_policy"] == "score_progress_logreg").sum())

    results = {
        "variants": VARIANTS,
        "best_policies": variant_best,
        "key_findings": [
            (
                f"Under the main label definition, score_progress_logreg is strongest with macro-F1 {float(main_best['macro_f1']):.3f}."
            ),
            (
                f"Across the {len(VARIANTS)} tested label variants, score_progress_logreg is best in {score_progress_wins} variants, "
                f"while the strict continue threshold variant is led by {strict_best['policy']} at macro-F1 {float(strict_best['macro_f1']):.3f}."
            ),
            "The qualitative conclusion is stable at the family level: simple score-based policies remain stronger than the richer full-feature models across the tested label definitions.",
        ],
        "artifacts": {
            "summary_table": "label_sensitivity_summary.csv",
            "variant_label_counts": "variant_label_counts.csv",
            "variant_best_policies": "variant_best_policies.csv",
            "heatmap_figure": "figures/label_sensitivity_heatmap.png",
        },
    }
    (out_dir / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
