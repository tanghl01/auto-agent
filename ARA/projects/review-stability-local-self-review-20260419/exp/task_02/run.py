from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd


RNG = np.random.default_rng(0)


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    task1_dir = out_dir.parent / "task_01"
    corpus = pd.read_csv(task1_dir / "review_corpus.csv")
    manifest = pd.read_csv(task1_dir / "project_version_manifest.csv")

    # Project-level instability.
    project_rows = []
    for project, frame in corpus.groupby("project"):
        overall = frame["overall"].to_numpy()
        median_score = float(np.median(overall))
        project_rows.append(
            {
                "project": project,
                "n_reviews": int(len(frame)),
                "mean_overall": float(np.mean(overall)),
                "median_overall": median_score,
                "std_overall": float(np.std(overall)),
                "score_range": float(np.max(overall) - np.min(overall)),
                "decision_flip_rate_ge6": float(np.mean((overall >= 6.0) != (median_score >= 6.0))),
                "boundary_project": int(5.0 <= median_score <= 6.0),
            }
        )
    project_instability = pd.DataFrame(project_rows).sort_values("std_overall", ascending=False)
    project_instability.to_csv(out_dir / "project_instability.csv", index=False)

    # Same-batch repeated subset, if any.
    same_batch = manifest[manifest["same_batch_repeated"] == 1].copy()

    # Aggregation simulation relative to each project's median decision.
    sim_rows = []
    for project, frame in corpus.groupby("project"):
        scores = frame["overall"].to_numpy()
        threshold_votes = (scores >= 6.0).astype(int)
        consensus_score = float(np.median(scores))
        consensus_decision = int(consensus_score >= 6.0)
        max_k = min(len(scores), 5)
        for k in [1, 3, 5]:
            if k > max_k:
                continue
            trials = 1000 if len(scores) >= k else 0
            single_flips = 0
            median_flips = 0
            majority_flips = 0
            for _ in range(trials):
                draw_idx = RNG.choice(len(scores), size=k, replace=True)
                draw_scores = scores[draw_idx]
                draw_votes = threshold_votes[draw_idx]
                single_decision = int(draw_scores[0] >= 6.0)
                median_decision = int(np.median(draw_scores) >= 6.0)
                majority_decision = int(draw_votes.mean() >= 0.5)
                single_flips += int(single_decision != consensus_decision)
                median_flips += int(median_decision != consensus_decision)
                majority_flips += int(majority_decision != consensus_decision)
            sim_rows.append(
                {
                    "project": project,
                    "k": k,
                    "consensus_score": consensus_score,
                    "consensus_decision_ge6": consensus_decision,
                    "single_flip_rate": single_flips / max(trials, 1),
                    "median_flip_rate": median_flips / max(trials, 1),
                    "majority_flip_rate": majority_flips / max(trials, 1),
                    "boundary_project": int(5.0 <= consensus_score <= 6.0),
                }
            )
    aggregation = pd.DataFrame(sim_rows)
    aggregation.to_csv(out_dir / "aggregation_simulation.csv", index=False)

    boundary_summary = (
        aggregation.groupby(["boundary_project", "k"])[["single_flip_rate", "median_flip_rate", "majority_flip_rate"]]
        .mean()
        .reset_index()
    )
    boundary_summary.to_csv(out_dir / "boundary_band_summary.csv", index=False)

    results = {
        "projects": int(project_instability["project"].nunique()),
        "mean_project_std_overall": float(project_instability["std_overall"].mean()),
        "median_project_std_overall": float(project_instability["std_overall"].median()),
        "boundary_projects": int(project_instability["boundary_project"].sum()),
        "same_batch_repeated_groups": int(len(same_batch)),
        "mean_single_flip_rate_k1": float(aggregation.loc[aggregation["k"] == 1, "single_flip_rate"].mean()),
        "mean_median_flip_rate_k3": float(aggregation.loc[aggregation["k"] == 3, "median_flip_rate"].mean() if (aggregation["k"] == 3).any() else 0.0),
        "mean_majority_flip_rate_k3": float(aggregation.loc[aggregation["k"] == 3, "majority_flip_rate"].mean() if (aggregation["k"] == 3).any() else 0.0),
    }
    (out_dir / "instability_metrics.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
