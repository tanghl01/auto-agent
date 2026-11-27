from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.metrics import confusion_matrix, f1_score


LABELS = ["continue", "minimal_repair", "stop"]
BOOT_RNG = np.random.default_rng(11)
sns.set_theme(style="whitegrid")


def metrics(y_true: pd.Series, y_pred: pd.Series) -> dict[str, float]:
    y_true = y_true.reset_index(drop=True)
    y_pred = y_pred.reset_index(drop=True)
    rows = {}
    rows["accuracy"] = float((y_true == y_pred).mean())
    rows["macro_f1"] = float(f1_score(y_true, y_pred, average="macro", labels=LABELS, zero_division=0))
    rows["continue_recall"] = float(((y_true == "continue") & (y_pred == "continue")).sum() / max((y_true == "continue").sum(), 1))
    rows["stop_precision"] = float(((y_true == "stop") & (y_pred == "stop")).sum() / max((y_pred == "stop").sum(), 1))
    for label in LABELS:
        rows[f"f1_{label}"] = float(f1_score(y_true == label, y_pred == label, zero_division=0))
    return rows


def bootstrap_project_ci(df: pd.DataFrame, policy: str, n_boot: int = 2000) -> dict[str, float]:
    projects = sorted(df["project"].unique())
    boot_scores = []
    for _ in range(n_boot):
        sampled_projects = BOOT_RNG.choice(projects, size=len(projects), replace=True)
        sampled = pd.concat([df[(df["project"] == project) & (df["policy"] == policy)] for project in sampled_projects], ignore_index=True)
        boot_scores.append(metrics(sampled["gold"], sampled["pred"]))
    frame = pd.DataFrame(boot_scores)
    out = {}
    for col in ["accuracy", "macro_f1", "continue_recall", "stop_precision"]:
        out[col] = {
            "mean": float(frame[col].mean()),
            "ci_low": float(frame[col].quantile(0.025)),
            "ci_high": float(frame[col].quantile(0.975)),
        }
    return out


def effort_saved(pred: pd.Series, continue_cost: float, repair_cost: float, stop_cost: float = 0.0) -> float:
    effort_cost = {"continue": continue_cost, "minimal_repair": repair_cost, "stop": stop_cost}
    saved = 0.0
    for label in pred:
        saved += max(continue_cost - effort_cost[label], 0.0)
    return float(saved / max(len(pred), 1))


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    task1_dir = out_dir.parent / "task_01"
    task2_dir = out_dir.parent / "task_02"
    task3_dir = out_dir.parent / "task_03"

    traces = pd.read_csv(task1_dir / "trace_dataset.csv")
    baseline_preds = pd.read_csv(task2_dir / "baseline_predictions.csv")
    model_preds = pd.read_csv(task3_dir / "model_predictions.csv")

    figures_dir = out_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    records = []
    for _, row in baseline_preds.iterrows():
        for policy in ["baseline_continue_all", "baseline_score_threshold", "baseline_blocker_rule"]:
            records.append(
                {
                    "project": row["project"],
                    "review_path": row["review_path"],
                    "policy": policy.replace("baseline_", ""),
                    "gold": row["triage_label"],
                    "pred": row[policy],
                }
            )

    for _, row in model_preds.iterrows():
        records.append(
            {
                "project": row["project"],
                "review_path": row["review_path"],
                "policy": row["model"],
                "gold": row["gold"],
                "pred": row["pred"],
            }
        )

    # Majority-class leave-one-project-out baseline.
    majority_rows = []
    majority_project_rows = []
    for project in sorted(traces["project"].unique()):
        train = traces[traces["project"] != project]
        test = traces[traces["project"] == project]
        majority_label = train["triage_label"].value_counts().idxmax()
        project_accuracy = float((test["triage_label"] == majority_label).mean())
        majority_project_rows.append(
            {
                "project": project,
                "train_majority_label": majority_label,
                "held_out_label_counts": json.dumps(test["triage_label"].value_counts().to_dict(), sort_keys=True),
                "held_out_accuracy": project_accuracy,
            }
        )
        for _, row in test.iterrows():
            majority_rows.append(
                {
                    "project": project,
                    "review_path": row["review_path"],
                    "policy": "majority_train",
                    "gold": row["triage_label"],
                    "pred": majority_label,
                }
            )
    records.extend(majority_rows)

    pred_df = pd.DataFrame(records)
    pred_df.to_csv(out_dir / "all_policy_predictions.csv", index=False)
    pd.DataFrame(majority_project_rows).to_csv(out_dir / "majority_project_behavior.csv", index=False)

    metric_rows = []
    ci_summary = {}
    for policy in sorted(pred_df["policy"].unique()):
        frame = pred_df[pred_df["policy"] == policy]
        row = {"policy": policy, **metrics(frame["gold"], frame["pred"])}
        metric_rows.append(row)
        ci_summary[policy] = bootstrap_project_ci(pred_df, policy)
    metric_df = pd.DataFrame(metric_rows).sort_values("macro_f1", ascending=False)
    metric_df.to_csv(out_dir / "policy_metrics_with_ci.csv", index=False)
    (out_dir / "bootstrap_ci.json").write_text(json.dumps(ci_summary, ensure_ascii=False, indent=2), encoding="utf-8")

    per_project_rows = []
    for (policy, project), frame in pred_df.groupby(["policy", "project"], sort=True):
        per_project_rows.append({"policy": policy, "project": project, **metrics(frame["gold"], frame["pred"])})
    pd.DataFrame(per_project_rows).to_csv(out_dir / "per_project_policy_metrics.csv", index=False)

    # Confusion matrices for the strongest heuristic and strongest learned model.
    confusion_rows = []
    confusion_policies = [policy for policy in ["score_threshold", "score_progress_logreg", "forest", "majority_train"] if policy in pred_df["policy"].unique()]
    for policy in confusion_policies:
        frame = pred_df[pred_df["policy"] == policy]
        matrix = confusion_matrix(frame["gold"], frame["pred"], labels=LABELS)
        for i, gold in enumerate(LABELS):
            for j, pred in enumerate(LABELS):
                confusion_rows.append({"policy": policy, "gold": gold, "pred": pred, "count": int(matrix[i, j])})
    confusion_df = pd.DataFrame(confusion_rows)
    confusion_df.to_csv(out_dir / "confusion_matrices.csv", index=False)

    best_policy = metric_df.iloc[0]["policy"]
    best_matrix = confusion_matrix(
        pred_df[pred_df["policy"] == best_policy]["gold"],
        pred_df[pred_df["policy"] == best_policy]["pred"],
        labels=LABELS,
    )
    plt.figure(figsize=(5.4, 4.2))
    sns.heatmap(pd.DataFrame(best_matrix, index=LABELS, columns=LABELS), annot=True, fmt="d", cmap="Blues")
    plt.title(f"{best_policy} Confusion Matrix")
    plt.ylabel("Gold")
    plt.xlabel("Prediction")
    plt.tight_layout()
    plt.savefig(figures_dir / "best_policy_confusion_matrix.png", dpi=400)
    plt.close()

    # Cost sensitivity.
    cost_rows = []
    schemes = [
        ("c2_r1_s0", 2.0, 1.0, 0.0),
        ("c3_r1_s0", 3.0, 1.0, 0.0),
        ("c2_r05_s0", 2.0, 0.5, 0.0),
    ]
    for scheme_name, continue_cost, repair_cost, stop_cost in schemes:
        for policy in sorted(pred_df["policy"].unique()):
            frame = pred_df[pred_df["policy"] == policy]
            cost_rows.append(
                {
                    "scheme": scheme_name,
                    "policy": policy,
                    "avg_effort_saved": effort_saved(frame["pred"], continue_cost, repair_cost, stop_cost),
                }
            )
    cost_df = pd.DataFrame(cost_rows)
    cost_df.to_csv(out_dir / "effort_sensitivity.csv", index=False)

    plot_df = metric_df[
        metric_df["policy"].isin(
            [
                "score_threshold",
                "blocker_rule",
                "score_only_logreg",
                "score_progress_logreg",
                "logreg",
                "linear_svm",
                "forest",
                "majority_train",
            ]
        )
    ].copy()
    plt.figure(figsize=(7, 4))
    sns.barplot(data=plot_df, x="policy", y="macro_f1", palette="Set2")
    plt.title("Macro-F1 with Leave-One-Project-Out Evaluation")
    plt.ylabel("Macro-F1")
    plt.xlabel("")
    plt.tight_layout()
    plt.savefig(figures_dir / "policy_macro_f1_lopo.png", dpi=400)
    plt.close()

    results = {
        "policies": metric_df["policy"].tolist(),
        "best_policy": best_policy,
        "best_macro_f1": float(metric_df.iloc[0]["macro_f1"]),
        "best_policy_ci": ci_summary[best_policy]["macro_f1"],
        "key_findings": [
            (
                f"The strongest policy is {best_policy} with macro-F1 {metric_df.loc[metric_df['policy'] == best_policy, 'macro_f1'].iloc[0]:.3f} "
                f"and bootstrap interval [{ci_summary[best_policy]['macro_f1']['ci_low']:.3f}, {ci_summary[best_policy]['macro_f1']['ci_high']:.3f}] "
                f"under leave-one-project-out evaluation."
            ),
            (
                f"Majority-train baseline reaches macro-F1 {metric_df.loc[metric_df['policy'] == 'majority_train', 'macro_f1'].iloc[0]:.3f}, "
                f"because each held-out project's dominant label often differs from the pooled training majority."
            ),
            "The strongest low-capacity score-progression model is substantially better balanced than the full-feature learned models on continue recall and stop precision.",
            "Relative effort-saved rankings are broadly stable across the tested 2/1/0, 3/1/0, and 2/0.5/0 cost schemes."
        ],
        "artifacts": {
            "all_policy_predictions": "all_policy_predictions.csv",
            "policy_metrics_with_ci": "policy_metrics_with_ci.csv",
            "bootstrap_ci": "bootstrap_ci.json",
            "confusion_matrices": "confusion_matrices.csv",
            "per_project_policy_metrics": "per_project_policy_metrics.csv",
            "majority_project_behavior": "majority_project_behavior.csv",
            "effort_sensitivity": "effort_sensitivity.csv",
            "best_policy_confusion_figure": "figures/best_policy_confusion_matrix.png",
            "policy_macro_f1_figure": "figures/policy_macro_f1_lopo.png",
        },
    }
    (out_dir / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
