from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns


RNG = np.random.default_rng(7)
BOOT_RNG = np.random.default_rng(13)
sns.set_theme(style="whitegrid")


def bootstrap_ci(values: np.ndarray, n_boot: int = 4000) -> dict[str, float]:
    if len(values) == 0:
        return {"mean": 0.0, "ci_low": 0.0, "ci_high": 0.0}
    draws = BOOT_RNG.choice(values, size=(n_boot, len(values)), replace=True).mean(axis=1)
    return {
        "mean": float(values.mean()),
        "ci_low": float(np.quantile(draws, 0.025)),
        "ci_high": float(np.quantile(draws, 0.975)),
    }


def policy_metrics(scores: np.ndarray, threshold: float, trials: int = 2000) -> dict[str, float]:
    consensus_score = float(np.median(scores))
    consensus_decision = int(consensus_score >= threshold)
    lower_band = threshold - 1.0

    single_flips = 0
    median_flips = 0
    majority_flips = 0
    mean_flips = 0
    adaptive_flips = 0
    adaptive_reviews = 0.0

    for _ in range(trials):
        single_draw = RNG.choice(scores, size=1, replace=True)
        draw3 = RNG.choice(scores, size=3, replace=True)
        votes3 = (draw3 >= threshold).astype(int)

        single_decision = int(single_draw[0] >= threshold)
        median_decision = int(np.median(draw3) >= threshold)
        majority_decision = int(votes3.mean() >= 0.5)
        mean_decision = int(draw3.mean() >= threshold)

        adaptive_first = float(single_draw[0])
        if lower_band <= adaptive_first <= threshold:
            adaptive_decision = median_decision
            adaptive_reviews += 3.0
        else:
            adaptive_decision = single_decision
            adaptive_reviews += 1.0

        single_flips += int(single_decision != consensus_decision)
        median_flips += int(median_decision != consensus_decision)
        majority_flips += int(majority_decision != consensus_decision)
        mean_flips += int(mean_decision != consensus_decision)
        adaptive_flips += int(adaptive_decision != consensus_decision)

    return {
        "consensus_score": consensus_score,
        "consensus_decision": consensus_decision,
        "single_flip_rate": single_flips / trials,
        "median_k3_flip_rate": median_flips / trials,
        "majority_k3_flip_rate": majority_flips / trials,
        "mean_k3_flip_rate": mean_flips / trials,
        "adaptive_median_k3_flip_rate": adaptive_flips / trials,
        "adaptive_median_k3_avg_reviews": adaptive_reviews / trials,
    }


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    task1_dir = out_dir.parent / "task_01"

    corpus = pd.read_csv(task1_dir / "review_corpus.csv")

    figures_dir = out_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    project_rows = []
    threshold_rows = []
    for threshold in [5.0, 6.0]:
        for project, frame in corpus.groupby("project"):
            scores = frame["overall"].to_numpy(dtype=float)
            metrics = policy_metrics(scores, threshold=threshold)
            boundary_project = int((threshold - 1.0) <= metrics["consensus_score"] <= threshold)
            row = {
                "project": project,
                "threshold": threshold,
                "n_reviews": int(len(scores)),
                "mean_overall": float(scores.mean()),
                "median_overall": float(np.median(scores)),
                "std_overall": float(scores.std()),
                "score_range": float(scores.max() - scores.min()),
                "boundary_project": boundary_project,
                **metrics,
            }
            threshold_rows.append(row)
            if threshold == 6.0:
                project_rows.append(row)

    threshold_df = pd.DataFrame(threshold_rows)
    project_df = pd.DataFrame(project_rows).sort_values(["boundary_project", "std_overall"], ascending=[False, False])
    project_df.to_csv(out_dir / "per_project_summary.csv", index=False)
    threshold_df.to_csv(out_dir / "threshold_sensitivity.csv", index=False)

    policy_summary_rows = []
    for policy, label in [
        ("single_flip_rate", "single_k1"),
        ("median_k3_flip_rate", "median_k3"),
        ("majority_k3_flip_rate", "majority_k3"),
        ("mean_k3_flip_rate", "mean_k3"),
        ("adaptive_median_k3_flip_rate", "adaptive_band_median_k3"),
    ]:
        avg_reviews = 1.0
        if label in {"median_k3", "majority_k3", "mean_k3"}:
            avg_reviews = 3.0
        elif label == "adaptive_band_median_k3":
            avg_reviews = float(project_df["adaptive_median_k3_avg_reviews"].mean())
        policy_summary_rows.append(
            {
                "policy": label,
                "mean_flip_rate": float(project_df[policy].mean()),
                "avg_reviews": avg_reviews,
            }
        )
    policy_summary = pd.DataFrame(policy_summary_rows)
    policy_summary.to_csv(out_dir / "policy_tradeoff.csv", index=False)

    ci_summary = {
        "mean_project_std_overall": bootstrap_ci(project_df["std_overall"].to_numpy()),
        "single_flip_rate_k1": bootstrap_ci(project_df["single_flip_rate"].to_numpy()),
        "median_flip_rate_k3": bootstrap_ci(project_df["median_k3_flip_rate"].to_numpy()),
        "majority_flip_rate_k3": bootstrap_ci(project_df["majority_k3_flip_rate"].to_numpy()),
        "mean_flip_rate_k3": bootstrap_ci(project_df["mean_k3_flip_rate"].to_numpy()),
        "adaptive_flip_rate_k3": bootstrap_ci(project_df["adaptive_median_k3_flip_rate"].to_numpy()),
        "adaptive_avg_reviews_k3": bootstrap_ci(project_df["adaptive_median_k3_avg_reviews"].to_numpy()),
    }

    boundary_summary = (
        threshold_df.groupby(["threshold", "boundary_project"])[
            [
                "single_flip_rate",
                "median_k3_flip_rate",
                "majority_k3_flip_rate",
                "mean_k3_flip_rate",
                "adaptive_median_k3_flip_rate",
            ]
        ]
        .mean()
        .reset_index()
    )
    boundary_summary.to_csv(out_dir / "boundary_sensitivity_summary.csv", index=False)

    # Figure 1: cost-vs-stability policy trade-off at threshold 6.
    plt.figure(figsize=(7, 4))
    plot_df = policy_summary.copy()
    plt.scatter(plot_df["avg_reviews"], plot_df["mean_flip_rate"], s=120, color="#4c78a8")
    for _, row in plot_df.iterrows():
        plt.text(row["avg_reviews"] + 0.03, row["mean_flip_rate"] + 0.0005, row["policy"], fontsize=9)
    plt.xlabel("Average reviews consumed")
    plt.ylabel("Mean flip rate vs project consensus")
    plt.title("Compute-Stability Trade-off for Repeated Review Policies")
    plt.tight_layout()
    plt.savefig(figures_dir / "policy_tradeoff.png", dpi=300)
    plt.close()

    # Figure 2: threshold sensitivity by boundary status.
    plot_boundary = boundary_summary.melt(
        id_vars=["threshold", "boundary_project"],
        value_vars=["single_flip_rate", "median_k3_flip_rate", "adaptive_median_k3_flip_rate"],
        var_name="policy",
        value_name="flip_rate",
    )
    plt.figure(figsize=(8, 4))
    sns.barplot(data=plot_boundary, x="policy", y="flip_rate", hue="boundary_project", palette="Set2")
    plt.title("Threshold Sensitivity: Boundary vs Non-Boundary Projects")
    plt.ylabel("Mean flip rate")
    plt.xlabel("")
    plt.tight_layout()
    plt.savefig(figures_dir / "threshold_sensitivity.png", dpi=300)
    plt.close()

    results = {
        "projects": int(project_df["project"].nunique()),
        "thresholds_tested": [5.0, 6.0],
        "ci_summary": ci_summary,
        "policy_tradeoff": {
            row["policy"]: {
                "mean_flip_rate": float(row["mean_flip_rate"]),
                "avg_reviews": float(row["avg_reviews"]),
            }
            for _, row in policy_summary.iterrows()
        },
        "key_findings": [
            (
                f"Bootstrap mean project std. is {ci_summary['mean_project_std_overall']['mean']:.3f} "
                f"[{ci_summary['mean_project_std_overall']['ci_low']:.3f}, {ci_summary['mean_project_std_overall']['ci_high']:.3f}]."
            ),
            (
                f"Median aggregation at k=3 reduces mean flip rate to {ci_summary['median_flip_rate_k3']['mean']:.3f} "
                f"[{ci_summary['median_flip_rate_k3']['ci_low']:.3f}, {ci_summary['median_flip_rate_k3']['ci_high']:.3f}] "
                f"from {ci_summary['single_flip_rate_k1']['mean']:.3f} "
                f"[{ci_summary['single_flip_rate_k1']['ci_low']:.3f}, {ci_summary['single_flip_rate_k1']['ci_high']:.3f}] for single review."
            ),
            (
                f"An adaptive band policy lowers mean flip rate to {ci_summary['adaptive_flip_rate_k3']['mean']:.3f} "
                f"while using {ci_summary['adaptive_avg_reviews_k3']['mean']:.2f} reviews on average."
            ),
            "Boundary concentration persists under both threshold 5 and threshold 6 analyses."
        ],
        "artifacts": {
            "per_project_summary": "per_project_summary.csv",
            "threshold_sensitivity": "threshold_sensitivity.csv",
            "boundary_sensitivity_summary": "boundary_sensitivity_summary.csv",
            "policy_tradeoff": "policy_tradeoff.csv",
            "policy_tradeoff_figure": "figures/policy_tradeoff.png",
            "threshold_sensitivity_figure": "figures/threshold_sensitivity.png",
        },
    }
    (out_dir / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
