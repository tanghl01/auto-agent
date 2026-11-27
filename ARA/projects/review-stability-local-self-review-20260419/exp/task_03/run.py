from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns


sns.set_theme(style="whitegrid")


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    task1_dir = out_dir.parent / "task_01"
    task2_dir = out_dir.parent / "task_02"

    corpus = pd.read_csv(task1_dir / "review_corpus.csv")
    manifest = pd.read_csv(task1_dir / "project_version_manifest.csv")
    project_instability = pd.read_csv(task2_dir / "project_instability.csv")
    aggregation = pd.read_csv(task2_dir / "aggregation_simulation.csv")
    boundary_summary = pd.read_csv(task2_dir / "boundary_band_summary.csv")
    with (task2_dir / "instability_metrics.json").open("r", encoding="utf-8") as handle:
        metrics = json.load(handle)

    figures_dir = out_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    # Figure 1: project-level variability.
    plt.figure(figsize=(8, 4))
    plot_df = project_instability.sort_values("std_overall", ascending=False)
    colors = ["#e15759" if x == 1 else "#4c78a8" for x in plot_df["boundary_project"]]
    plt.bar(plot_df["project"], plot_df["std_overall"], color=colors)
    plt.xticks(rotation=70, ha="right")
    plt.ylabel("Std. dev. of overall score")
    plt.title("Project-Level Local Review Instability")
    plt.tight_layout()
    plt.savefig(figures_dir / "project_instability.png", dpi=300)
    plt.close()

    # Figure 2: aggregation by boundary band.
    plot_cols = ["single_flip_rate", "median_flip_rate", "majority_flip_rate"]
    plot_boundary = boundary_summary.melt(
        id_vars=["boundary_project", "k"],
        value_vars=plot_cols,
        var_name="policy",
        value_name="flip_rate",
    )
    policy_labels = {
        "single_flip_rate": "single flip rate",
        "median_flip_rate": "median flip rate",
        "majority_flip_rate": "majority flip rate",
    }
    plot_boundary["policy"] = plot_boundary["policy"].map(policy_labels).fillna(plot_boundary["policy"])
    plt.figure(figsize=(8, 4))
    sns.barplot(data=plot_boundary[plot_boundary["k"] == 3], x="policy", y="flip_rate", hue="boundary_project", palette="Set2")
    plt.title("Flip Rate at k=3: Boundary vs Non-Boundary Projects")
    plt.ylabel("Mean flip rate vs project consensus")
    plt.xlabel("")
    plt.tight_layout()
    plt.savefig(figures_dir / "boundary_flip_rates_k3.png", dpi=300)
    plt.close()

    # Figure 3: same-batch repeated case study if available.
    repeated = manifest[manifest["same_batch_repeated"] == 1]
    case_rows = []
    for _, row in repeated.iterrows():
        frame = corpus[(corpus["project"] == row["project"]) & (corpus["batch"] == row["batch"])].copy()
        for _, item in frame.iterrows():
            case_rows.append(
                {
                    "project": row["project"],
                    "batch": row["batch"],
                    "sample": item["sample"],
                    "overall": item["overall"],
                    "decision_ge6": item["decision_ge6"],
                }
            )
    case_df = pd.DataFrame(case_rows)
    if not case_df.empty:
        plt.figure(figsize=(7, 4))
        sns.pointplot(data=case_df, x="sample", y="overall", hue="project", dodge=False)
        plt.axhline(6.0, color="black", linestyle="--", linewidth=1)
        plt.title("Same-Batch Repeated Review Case Study")
        plt.ylabel("Overall score")
        plt.xlabel("Repeated local review sample")
        plt.tight_layout()
        plt.savefig(figures_dir / "same_batch_case_study.png", dpi=300)
        plt.close()

    summary_rows = []
    for _, row in aggregation.iterrows():
        summary_rows.append(
            {
                "project": row["project"],
                "k": int(row["k"]),
                "boundary_project": int(row["boundary_project"]),
                "single_flip_rate": float(row["single_flip_rate"]),
                "median_flip_rate": float(row["median_flip_rate"]),
                "majority_flip_rate": float(row["majority_flip_rate"]),
            }
        )
    summary_table = pd.DataFrame(summary_rows)
    summary_table.to_csv(out_dir / "summary_tables.csv", index=False)

    k3 = aggregation[aggregation["k"] == 3]
    boundary_k3 = k3[k3["boundary_project"] == 1]
    non_boundary_k3 = k3[k3["boundary_project"] == 0]

    key_findings = [
        f"Mean project-level standard deviation of overall score is {metrics['mean_project_std_overall']:.3f}.",
        f"There are {metrics['boundary_projects']} boundary projects with median overall score in [5, 6].",
        f"Across all projects, mean single-review flip rate is {metrics['mean_single_flip_rate_k1']:.3f}, while median aggregation at k=3 lowers it to {metrics['mean_median_flip_rate_k3']:.3f}.",
        f"Boundary projects have materially higher k=3 median flip rate ({boundary_k3['median_flip_rate'].mean():.3f}) than non-boundary projects ({non_boundary_k3['median_flip_rate'].mean():.3f}).",
    ]

    results = {
        "projects": int(project_instability["project"].nunique()),
        "same_batch_repeated_groups": int(len(repeated)),
        "key_findings": key_findings,
        "artifacts": {
            "project_instability_figure": "figures/project_instability.png",
            "boundary_flip_figure": "figures/boundary_flip_rates_k3.png",
            "same_batch_case_study_figure": "figures/same_batch_case_study.png" if not case_df.empty else "",
            "summary_table": "summary_tables.csv",
        },
    }
    (out_dir / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
