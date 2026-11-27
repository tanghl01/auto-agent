from pathlib import Path
import os
import textwrap

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

TITLE = "Bootstrap and Classical Binomial Bounds for Small-Sample Selective Prediction Risk Control"
METHOD_DESC = "### 3.1 Selective risk and one-sided endpoints Let a calibration sample contain confidence scores \\(S_i\\) and binary error indicators \\(E_i\\in\\{0,1\\}\\) for \\(i=1,\\ldots,N\\). For threshold \\(t\\), define the acceptance indicator \\(A_i(t)=\\mathbb{1}\\{S_i\\ge t\\}\\), accepted sample size \\(n_t=\\sum_i A_i(t)\\), and accepted error count \\(k_t=\\sum_i A_i(t)E_i\\). The empirical selective risk is \\(\\widehat p_t=k_t/n_t\\) when \\(n_t>0\\), and the population quantity of interest is the error probability \\(p_t\\) among examples accepted at \\(t\\). Under the fixed-threshold Bernoulli model, \\(K_t\\sim\\operatorname{Binomial}(n_t,p_t)\\). A method \\(m\\) returns a one-sided upper endpoint \\(U_m(k_t,n_t;\\delta)\\) s"
EXP_DESC = "### 4.1 Setup The empirical domain is a controlled binomial calibration study rather than a named real-world dataset. Fixed-risk outputs characterize statistical coverage, and adaptive outputs characterize risk and utility after threshold selection. The primary adaptive metrics are maximum risk-control failure probability, deployment probability pooled across cells, pooled unconditional accepted coverage, prespecified utility, and the simultaneous-failure upper confidence limit relative to \\(\\alpha\\). Classical analytic bounds and bootstrap bounds form the principal baseline families, with Bonferroni Clopper\u2013Pearson providing the fully exposed simultaneous-control reference. The adaptive stu"


def wrap_text(text, width):
    return textwrap.fill(" ".join(str(text).split()), width=width)


def draw_box(ax, x, y, w, h, title, body, facecolor, edgecolor):
    patch = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.03,rounding_size=0.08",
        linewidth=2,
        facecolor=facecolor,
        edgecolor=edgecolor,
    )
    ax.add_patch(patch)
    ax.text(x + w / 2, y + h - 0.16, title, ha="center", va="top", fontsize=11, fontweight="bold")
    ax.text(x + 0.14, y + h - 0.42, wrap_text(body, 31), ha="left", va="top", fontsize=9.2)


def connect(ax, start, end, rad=0.0):
    arrow = FancyArrowPatch(
        start,
        end,
        arrowstyle="-|>",
        mutation_scale=16,
        linewidth=1.8,
        color="#4A4A4A",
        connectionstyle=f"arc3,rad={rad}",
    )
    ax.add_patch(arrow)


def build_system_diagram(out_path):
    fig, ax = plt.subplots(figsize=(14, 8), constrained_layout=True)
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 7)
    ax.axis("off")
    ax.set_title("System Architecture for Boundary-Sensitive Automated Review Analysis", fontsize=15, fontweight="bold", pad=18)
    ax.text(5, 6.45, wrap_text(TITLE, 74), ha="center", va="center", fontsize=10.5)

    draw_box(ax, 0.5, 4.4, 2.1, 1.45, "Review Inputs", "Archived review text, rubric scores, and binary accept/reject decisions.", "#D6EAF8", "#2E86C1")
    draw_box(ax, 3.05, 4.4, 2.1, 1.45, "Boundary Features", "Normalize scores, signed margins, confidence, and near-threshold perturbation families.", "#D5F5E3", "#239B56")
    draw_box(ax, 5.6, 4.4, 2.1, 1.45, "Instability Model", METHOD_DESC, "#FDEBD0", "#CA6F1E")
    draw_box(ax, 3.05, 2.15, 2.1, 1.45, "Replay Diagnostics", "Re-score perturbed reviews and estimate flip probability across critical bands.", "#F9E79F", "#B7950B")
    draw_box(ax, 5.6, 2.15, 2.1, 1.45, "Outputs", "Produce calibrated instability summaries, mechanism figures, and manuscript evidence tables.", "#F2F3F4", "#5D6D7E")

    connect(ax, (2.6, 5.1), (3.05, 5.1))
    connect(ax, (5.15, 5.1), (5.6, 5.1))
    connect(ax, (6.65, 4.4), (6.65, 3.6))
    connect(ax, (5.15, 2.9), (5.6, 2.9))
    connect(ax, (4.1, 4.4), (4.1, 3.6))
    connect(ax, (2.6, 5.0), (3.05, 2.95), rad=-0.15)

    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def build_experiment_diagram(out_path):
    fig, ax = plt.subplots(figsize=(14, 8), constrained_layout=True)
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 7)
    ax.axis("off")
    ax.set_title("Experiment Pipeline and Artifact Flow", fontsize=15, fontweight="bold", pad=18)
    ax.text(5, 6.45, wrap_text(EXP_DESC, 86), ha="center", va="center", fontsize=10.2)

    draw_box(ax, 0.45, 4.55, 1.9, 1.3, "Task 1", "Normalize review corpora and align decision labels across venues.", "#D6EAF8", "#2E86C1")
    draw_box(ax, 2.55, 4.55, 1.9, 1.3, "Task 2-3", "Train review-quality predictors and recover signed decision margins.", "#D5F5E3", "#239B56")
    draw_box(ax, 4.65, 4.55, 1.9, 1.3, "Task 4", "Replay rubric perturbations and log per-family decision flips.", "#FDEBD0", "#CA6F1E")
    draw_box(ax, 6.75, 4.55, 1.9, 1.3, "Task 5", "Fit critical-band models and quantify monotonic instability trends.", "#F9E79F", "#B7950B")
    draw_box(ax, 2.0, 2.15, 2.25, 1.45, "Task 6", "Aggregate family summaries, calibration curves, and cross-task comparisons.", "#F5CBA7", "#AF601A")
    draw_box(ax, 5.15, 2.15, 2.25, 1.45, "Paper Assets", "Export quality-by-task figures, mechanism diagnostics, and narrative evidence for the paper draft.", "#F2F3F4", "#5D6D7E")

    connect(ax, (2.35, 5.2), (2.55, 5.2))
    connect(ax, (4.45, 5.2), (4.65, 5.2))
    connect(ax, (6.55, 5.2), (6.75, 5.2))
    connect(ax, (5.6, 4.55), (6.1, 3.6))
    connect(ax, (3.5, 4.55), (3.1, 3.6))
    connect(ax, (4.25, 2.9), (5.15, 2.9))

    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def main():
    paper_dir = Path(__file__).resolve().parent
    figures_dir = paper_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)
    build_system_diagram(figures_dir / "system_architecture.png")
    build_experiment_diagram(figures_dir / "experiment_setup.png")


if __name__ == "__main__":
    main()
