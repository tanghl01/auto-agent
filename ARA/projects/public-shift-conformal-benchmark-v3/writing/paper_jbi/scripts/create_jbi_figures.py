#!/usr/bin/env python3
"""Create non-generative schematic figures for the JBI submission package."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle


ROOT = Path(__file__).resolve().parents[1]
FIG_DIR = ROOT / "figures"

BLUE = "#0072B2"
ORANGE = "#D55E00"
GREEN = "#009E73"
GRAY = "#4A4A4A"
LIGHT_BLUE = "#E8F2FB"
LIGHT_ORANGE = "#FCEDE3"
LIGHT_GREEN = "#E7F5EF"


def add_box(ax, xy, width, height, text, facecolor, edgecolor=GRAY, fontsize=11):
    box = FancyBboxPatch(
        xy,
        width,
        height,
        boxstyle="round,pad=0.015,rounding_size=0.02",
        facecolor=facecolor,
        edgecolor=edgecolor,
        linewidth=1.2,
    )
    ax.add_patch(box)
    ax.text(
        xy[0] + width / 2,
        xy[1] + height / 2,
        text,
        ha="center",
        va="center",
        fontsize=fontsize,
        color="#222222",
        wrap=True,
    )
    return box


def arrow(ax, start, end, color=GRAY, rad=0.0):
    patch = FancyArrowPatch(
        start,
        end,
        arrowstyle="-|>",
        mutation_scale=14,
        linewidth=1.3,
        color=color,
        connectionstyle=f"arc3,rad={rad}",
        shrinkA=6,
        shrinkB=6,
    )
    ax.add_patch(patch)


def save(fig, name):
    for suffix in ("png", "pdf"):
        fig.savefig(FIG_DIR / f"{name}.{suffix}", dpi=300, bbox_inches="tight")
    plt.close(fig)


def graphical_abstract():
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(10.5, 4.3))
    ax.set_axis_off()
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)

    ax.text(
        0.5,
        0.94,
        "Target-domain recalibration repairs conformal coverage under public-health deployment shift",
        ha="center",
        va="center",
        fontsize=15,
        fontweight="bold",
        color="#222222",
    )

    add_box(
        ax,
        (0.04, 0.58),
        0.19,
        0.20,
        "Public tabular health data\nBRFSS, NHANES, UCI\n528,458 records",
        LIGHT_BLUE,
        BLUE,
    )
    add_box(
        ax,
        (0.29, 0.58),
        0.19,
        0.20,
        "12 source-target shifts\nTime, geography,\ndemographics, care setting",
        "#F1F1F1",
        GRAY,
    )
    add_box(
        ax,
        (0.54, 0.58),
        0.19,
        0.20,
        "Source-calibrated\nsplit conformal\ncoverage drops",
        LIGHT_ORANGE,
        ORANGE,
    )
    add_box(
        ax,
        (0.77, 0.58),
        0.19,
        0.20,
        "Labeled target sample\nre-estimates threshold\nnear 0.90 coverage",
        LIGHT_GREEN,
        GREEN,
    )

    arrow(ax, (0.23, 0.68), (0.29, 0.68))
    arrow(ax, (0.48, 0.68), (0.54, 0.68))
    arrow(ax, (0.72, 0.80), (0.78, 0.80))

    ax.text(0.145, 0.41, "Exchangeable\ncontrols", ha="center", va="center", fontsize=10, color=BLUE)
    ax.text(0.395, 0.41, "Deployment-style\nmismatch", ha="center", va="center", fontsize=10, color=GRAY)
    ax.text(
        0.635,
        0.41,
        "Median source coverage\n0.8620 under shift\n0.9009 control",
        ha="center",
        va="center",
        fontsize=9.5,
        color=ORANGE,
    )
    ax.text(
        0.865,
        0.41,
        "Target10 coverage\n0.9011\nMondrian gap 0.0100",
        ha="center",
        va="center",
        fontsize=9.5,
        color=GREEN,
    )

    for x in [0.145, 0.395, 0.635, 0.865]:
        ax.plot([x, x], [0.50, 0.35], color="#B0B0B0", linewidth=0.9)

    ax.add_patch(Rectangle((0.05, 0.10), 0.90, 0.10, facecolor="#F7F7F7", edgecolor="#D0D0D0"))
    ax.text(
        0.5,
        0.15,
        "Benchmark contribution: reusable public data recipes, source-target split definitions, scripts, run outputs, tables, and figures",
        ha="center",
        va="center",
        fontsize=11,
        color="#222222",
    )
    save(fig, "graphical_abstract")


def experimental_pipeline():
    fig, ax = plt.subplots(figsize=(9.0, 4.9))
    ax.set_axis_off()
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)

    ax.text(0.5, 0.94, "Benchmark evaluation protocol", ha="center", va="center", fontsize=15, fontweight="bold")

    add_box(ax, (0.05, 0.66), 0.20, 0.15, "Source domain\nproper training", LIGHT_BLUE, BLUE)
    add_box(ax, (0.31, 0.66), 0.20, 0.15, "Source calibration\nsplit conformal qhat", LIGHT_BLUE, BLUE)
    add_box(ax, (0.57, 0.66), 0.18, 0.15, "Shifted target\nor random control", "#F1F1F1", GRAY)
    add_box(ax, (0.80, 0.66), 0.15, 0.15, "Target test\nevaluation", "#F1F1F1", GRAY)

    arrow(ax, (0.25, 0.735), (0.31, 0.735))
    arrow(ax, (0.51, 0.735), (0.57, 0.735))
    arrow(ax, (0.75, 0.735), (0.80, 0.735))

    add_box(ax, (0.31, 0.31), 0.20, 0.15, "Labeled target\ncalibration budget\n0.5%-20%", LIGHT_GREEN, GREEN)
    add_box(ax, (0.57, 0.31), 0.18, 0.15, "Target-domain\nrecalibrated qhat", LIGHT_GREEN, GREEN)
    add_box(ax, (0.80, 0.31), 0.15, 0.15, "Coverage,\nshortfall,\nclass gap", LIGHT_GREEN, GREEN)

    arrow(ax, (0.41, 0.66), (0.41, 0.46), GREEN)
    arrow(ax, (0.51, 0.385), (0.57, 0.385), GREEN)
    arrow(ax, (0.75, 0.385), (0.80, 0.385), GREEN)
    arrow(ax, (0.875, 0.66), (0.875, 0.46), GRAY)

    ax.text(0.05, 0.12, "Fixed predictor: SGD logistic classifier", ha="left", fontsize=10)
    ax.text(0.05, 0.07, "Comparators: source split, clipped source weighting, target split, Mondrian target split", ha="left", fontsize=10)
    ax.text(0.05, 0.02, "Inference: 12 deployment shifts as primary units; 60 seed-level runs as repeated-split sensitivity analyses", ha="left", fontsize=10)
    save(fig, "jbi_experimental_pipeline")


if __name__ == "__main__":
    graphical_abstract()
    experimental_pipeline()
