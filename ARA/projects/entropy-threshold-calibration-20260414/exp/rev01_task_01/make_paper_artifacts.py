#!/usr/bin/env python3
"""Generate paper-ready artifacts from the rev01_task_01 repeated-split benchmark."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


def project_paths() -> dict[str, Path]:
    task_dir = Path(__file__).resolve().parent
    project_root = task_dir.parent.parent
    benchmark_dir = task_dir / "benchmark_outputs"
    paper_dir = project_root / "writing" / "paper"
    return {
        "task_dir": task_dir,
        "project_root": project_root,
        "benchmark_dir": benchmark_dir,
        "paper_dir": paper_dir,
        "paper_figures": paper_dir / "figures",
        "paper_sections": paper_dir / "sections",
    }


def build_summary(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, dict[str, float]]]:
    df = df.copy()
    df["abs_cov_error"] = (df["realized_coverage"] - df["target_coverage"]).abs()

    entropy = (
        df[df["method"] == "entropy"]
        .groupby(["dataset_slug", "dataset_name"], as_index=False)
        .agg(
            repeats=("split_id", "nunique"),
            n_rows=("n_train", lambda s: int(s.iloc[0]) + 2 * int(df.loc[s.index[0], "n_validation"])),
            mean_cov=("realized_coverage", "mean"),
            std_cov=("realized_coverage", "std"),
            mean_abs_cov_error=("abs_cov_error", "mean"),
            mean_risk=("selective_risk", "mean"),
            std_risk=("selective_risk", "std"),
            std_threshold=("selected_threshold", "std"),
        )
    )

    spread = (
        df.groupby(["dataset_slug", "split_id"], as_index=False)
        .agg(
            cov_spread=("realized_coverage", lambda s: float(s.max() - s.min())),
            risk_spread=("selective_risk", lambda s: float(s.max() - s.min())),
        )
        .groupby("dataset_slug", as_index=False)
        .agg(
            max_cov_spread=("cov_spread", "max"),
            max_risk_spread=("risk_spread", "max"),
        )
    )

    summary = entropy.merge(spread, on="dataset_slug", how="left")
    order = ["adult", "breast_cancer", "credit_g"]
    summary["dataset_slug"] = pd.Categorical(summary["dataset_slug"], categories=order, ordered=True)
    summary = summary.sort_values("dataset_slug").reset_index(drop=True)

    method_equivalence = {
        row["dataset_slug"]: {
            "max_coverage_spread": float(row["max_cov_spread"]),
            "max_selective_risk_spread": float(row["max_risk_spread"]),
        }
        for row in summary.to_dict("records")
    }
    return summary, method_equivalence


def write_summary_files(summary: pd.DataFrame, method_equivalence: dict[str, dict[str, float]], paths: dict[str, Path]) -> None:
    benchmark_dir = paths["benchmark_dir"]
    benchmark_dir.mkdir(parents=True, exist_ok=True)

    summary_path = benchmark_dir / "paper_dataset_summary.csv"
    summary.to_csv(summary_path, index=False)

    eq_path = benchmark_dir / "paper_method_equivalence.json"
    eq_path.write_text(json.dumps(method_equivalence, indent=2), encoding="utf-8")


def pm(mean: float, std: float) -> str:
    return f"${mean:.3f} \\pm {std:.3f}$"


def write_latex_table(summary: pd.DataFrame, paths: dict[str, Path]) -> None:
    rows = []
    for row in summary.to_dict("records"):
        rows.append(
            "        "
            + " & ".join(
                [
                    str(row["dataset_name"]),
                    str(int(row["repeats"])),
                    pm(float(row["mean_cov"]), float(row["std_cov"])),
                    f"{float(row['mean_abs_cov_error']):.3f}",
                    pm(float(row["mean_risk"]), float(row["std_risk"])),
                    f"{float(row['std_threshold']):.3f}",
                    f"{float(row['max_risk_spread']):.3f}",
                ]
            )
            + r" \\"
        )

    table = "\n".join(
        [
            r"\begin{table}[t]",
            r"\centering",
            r"\caption{Auxiliary multi-dataset repeated-split benchmark using logistic regression with temperature scaling and a matched target coverage of 0.90. Reported coverage and selective risk values are means and standard deviations across 30 repeated splits. The threshold-dispersion column reports the standard deviation of the entropy threshold. The final column reports the maximum within-split selective-risk spread across entropy, margin, max-probability, and split-conformal max-probability; zeros indicate identical retained sets under the quantile-selection protocol.}",
            r"\label{tab:rev01_multidataset}",
            r"\begin{adjustbox}{max width=\linewidth}",
            r"\begin{tabular}{lcccccc}",
            r"\hline",
            r"Dataset & Repeats & Coverage & Mean $|C-0.9|$ & Selective risk & Entropy thr. s.d. & Max method spread \\",
            r"\hline",
            *rows,
            r"\hline",
            r"\end{tabular}",
            r"\end{adjustbox}",
            r"\end{table}",
            "",
        ]
    )
    out_path = paths["paper_sections"] / "rev01_multidataset_table.tex"
    out_path.write_text(table, encoding="utf-8")


def write_figure(df: pd.DataFrame, paths: dict[str, Path]) -> None:
    entropy = df[df["method"] == "entropy"].copy()
    entropy["dataset_slug"] = pd.Categorical(
        entropy["dataset_slug"],
        categories=["adult", "breast_cancer", "credit_g"],
        ordered=True,
    )
    entropy = entropy.sort_values(["dataset_slug", "split_id"])
    labels = {
        "adult": "Adult",
        "breast_cancer": "Breast Cancer",
        "credit_g": "German Credit",
    }
    groups = [entropy.loc[entropy["dataset_slug"] == slug] for slug in labels]
    xlabels = [labels[slug] for slug in labels]
    colors = ["#355070", "#6d597a", "#b56576"]

    fig, axes = plt.subplots(1, 3, figsize=(12.5, 3.8))
    metrics = [
        ("selected_threshold", "Entropy Threshold", None),
        ("realized_coverage", "Realized Coverage", 0.9),
        ("selective_risk", "Selective Risk", None),
    ]

    for ax, (column, title, ref_line) in zip(axes, metrics):
        values = [group[column].to_numpy() for group in groups]
        box = ax.boxplot(values, patch_artist=True, widths=0.6, showfliers=False)
        for patch, color in zip(box["boxes"], colors):
            patch.set_facecolor(color)
            patch.set_alpha(0.75)
        for median in box["medians"]:
            median.set_color("black")
            median.set_linewidth(1.5)
        ax.set_title(title)
        ax.set_xticks(range(1, len(xlabels) + 1))
        ax.set_xticklabels(xlabels, rotation=12, ha="right")
        ax.grid(axis="y", alpha=0.25, linewidth=0.6)
        if ref_line is not None:
            ax.axhline(ref_line, color="#c1121f", linestyle="--", linewidth=1.1)

    fig.suptitle("Auxiliary repeated-split benchmark on entropy thresholds (30 repeats per dataset)", y=1.03, fontsize=11)
    fig.tight_layout()
    out_path = paths["paper_figures"] / "rev01_multidataset_stability.png"
    fig.savefig(out_path, dpi=220, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    paths = project_paths()
    all_runs_path = paths["benchmark_dir"] / "all_runs.csv"
    df = pd.read_csv(all_runs_path)
    summary, method_equivalence = build_summary(df)
    write_summary_files(summary, method_equivalence, paths)
    write_latex_table(summary, paths)
    write_figure(df, paths)


if __name__ == "__main__":
    main()
