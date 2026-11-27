from pathlib import Path
import os
import textwrap

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

TITLE = "Incident-Normalized Audit Evidence for DeFi Security Analysis on a Local Blockchain Corpus"
METHOD_DESC = "### 3.1 Evidence Model and Normalization The workflow models each finding as a structured tuple \\(f_i = (a_i, s_i, c_i, \\ell_i)\\), where \\(a_i\\) denotes the analyzer, \\(s_i\\) the severity label, \\(c_i\\) the category, and \\(\\ell_i\\) the source location. This representation is deliberately minimal because the available pilot record provides analyzer counts, severity counts, sample findings, and artifact outputs, but no replay traces. Findings are then normalized against externalized artifacts through an evidence tier \\(E(f_i)\\), where \\(E=1\\) denotes scanner-only evidence, \\(E=2\\) denotes scanner evidence linked to an audit or incident artifact, and \\(E=3\\) denotes replay- or trace-supported c"
EXP_DESC = "The experimental setup centers on a local blockchain-security corpus and a Lido-focused contract slice in an external repository. The completed analysis task scanned 3 files with 5 analyzers and wrote downstream outputs after a six-step pipeline consisting of artifact discovery, finding parsing, deduplication summary construction, representative validation sampling, audit-output writing, and completion. The record reports 5 artifacts overall and explicitly names three of them: a findings summary, a Lido audit report, and a processed incidents CSV. Evaluation is descriptive rather than comparative because no baseline detector, replay engine, or patch-evaluation system completed within the vis"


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
