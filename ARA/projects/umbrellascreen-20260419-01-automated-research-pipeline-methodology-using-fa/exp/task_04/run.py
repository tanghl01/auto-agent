from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns


sns.set_theme(style="whitegrid")


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def policy_effort_stats(gold: pd.Series, pred: pd.Series) -> dict[str, float]:
    effort_cost = {"continue": 2.0, "minimal_repair": 1.0, "stop": 0.0}
    saved = 0.0
    missed_continue = 0.0
    for g, p in zip(gold, pred):
        saved += max(effort_cost["continue"] - effort_cost[p], 0.0)
        if g == "continue" and p != "continue":
            missed_continue += 1.0
    return {
        "avg_effort_saved_vs_continue_all": float(saved / max(len(gold), 1)),
        "missed_continue_count": float(missed_continue),
        "missed_continue_rate": float(missed_continue / max((gold == "continue").sum(), 1)),
    }


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    task1_dir = out_dir.parent / "task_01"
    task2_dir = out_dir.parent / "task_02"
    task3_dir = out_dir.parent / "task_03"

    traces = pd.read_csv(task1_dir / "trace_dataset.csv")
    baseline_preds = pd.read_csv(task2_dir / "baseline_predictions.csv")
    with (task2_dir / "baseline_metrics.json").open("r", encoding="utf-8") as handle:
        baseline_metrics = json.load(handle)
    model_preds = pd.read_csv(task3_dir / "model_predictions.csv")
    with (task3_dir / "model_metrics.json").open("r", encoding="utf-8") as handle:
        model_metrics = json.load(handle)
    feature_importance = pd.read_csv(task3_dir / "feature_importance.csv")

    figures_dir = out_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    # Figure 1: label distribution
    plt.figure(figsize=(6, 4))
    order = ["continue", "minimal_repair", "stop"]
    sns.countplot(data=traces, x="triage_label", order=order, palette="deep")
    plt.title("Retrospective Triage Label Distribution")
    plt.xlabel("Label")
    plt.ylabel("Trace count")
    plt.tight_layout()
    plt.savefig(figures_dir / "label_distribution.png", dpi=400)
    plt.close()

    # Figure 2: policy comparison
    rows = []
    for name, metrics in baseline_metrics.items():
        rows.append({"policy": name, "macro_f1": metrics["macro_f1"], "accuracy": metrics["accuracy"], "family": "heuristic"})
    for name, metrics in model_metrics.items():
        rows.append({"policy": name, "macro_f1": metrics["macro_f1"], "accuracy": metrics["accuracy"], "family": "learned"})
    metric_df = pd.DataFrame(rows).sort_values(["family", "macro_f1"], ascending=[True, False])
    plt.figure(figsize=(8, 4))
    sns.barplot(data=metric_df, x="policy", y="macro_f1", hue="family", palette="Set2")
    plt.title("Triage Policy Comparison")
    plt.ylabel("Macro-F1")
    plt.xlabel("")
    plt.tight_layout()
    plt.savefig(figures_dir / "policy_macro_f1.png", dpi=400)
    plt.close()

    # Figure 3: top feature importances
    top_features = feature_importance.head(8).sort_values("importance")
    plt.figure(figsize=(7, 4))
    plt.barh(top_features["feature"], top_features["importance"], color="#4c78a8")
    plt.title("Top Failure-Aware Features")
    plt.xlabel("Random forest importance")
    plt.tight_layout()
    plt.savefig(figures_dir / "feature_importance.png", dpi=400)
    plt.close()

    # Prepare summary tables and effort stats.
    summary_rows = []
    gold = baseline_preds["triage_label"]
    for col in ["baseline_continue_all", "baseline_score_threshold", "baseline_blocker_rule"]:
        stats = policy_effort_stats(gold, baseline_preds[col])
        summary_rows.append({"policy": col, **baseline_metrics[col.replace("baseline_", "") if col.startswith("baseline_") else col], **stats})

    for model_name in sorted(model_metrics):
        model_frame = model_preds[model_preds["model"] == model_name].copy()
        model_stats = policy_effort_stats(model_frame["gold"], model_frame["pred"])
        summary_rows.append({"policy": model_name, **model_metrics[model_name], **model_stats})
    summary_table = pd.DataFrame(summary_rows).sort_values("macro_f1", ascending=False)
    summary_table.to_csv(out_dir / "triage_summary_table.csv", index=False)

    boundary_summary = (
        traces.groupby("boundary_5_6")["triage_label"]
        .value_counts(normalize=True)
        .rename("share")
        .reset_index()
    )
    boundary_summary.to_csv(out_dir / "boundary_band_summary.csv", index=False)

    heuristic_rows = summary_table[summary_table["policy"].str.startswith("baseline_")]
    best_heuristic = heuristic_rows.iloc[0]["policy"] if not heuristic_rows.empty else "n/a"
    learned_rows = summary_table[~summary_table["policy"].str.startswith("baseline_")]
    best_learned = learned_rows.iloc[0]["policy"] if not learned_rows.empty else "n/a"
    best_learned_macro_f1 = float(learned_rows.iloc[0]["macro_f1"]) if not learned_rows.empty else 0.0

    key_findings = [
        f"Trace corpus size: {len(traces)} review-derived states across {traces['project'].nunique()} projects.",
        f"Best heuristic by macro-F1: {best_heuristic}.",
        f"Best learned model: {best_learned} with macro-F1 {best_learned_macro_f1:.3f}.",
        f"Label distribution is balanced enough for a small retrospective case study: {traces['triage_label'].value_counts().to_dict()}.",
    ]

    results = {
        "trace_rows": int(len(traces)),
        "projects": int(traces["project"].nunique()),
        "best_policy": summary_table.iloc[0]["policy"],
        "best_policy_macro_f1": float(summary_table.iloc[0]["macro_f1"]),
        "best_policy_effort_saved": float(summary_table.iloc[0]["avg_effort_saved_vs_continue_all"]),
        "best_policy_missed_continue_rate": float(summary_table.iloc[0]["missed_continue_rate"]),
        "key_findings": key_findings,
        "artifacts": {
            "summary_table": "triage_summary_table.csv",
            "label_distribution_figure": "figures/label_distribution.png",
            "policy_comparison_figure": "figures/policy_macro_f1.png",
            "feature_importance_figure": "figures/feature_importance.png",
        },
    }
    (out_dir / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
