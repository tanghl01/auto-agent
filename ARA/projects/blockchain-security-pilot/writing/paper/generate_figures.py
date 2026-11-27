from __future__ import annotations

import csv
import json
import math
import textwrap
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import PercentFormatter


project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"

REL_RESULTS_JSON = "exp/revrun_20260515_010522_r01_task_03/results.json"
REL_REMEDIATION_JSON = "exp/revrun_20260515_010522_r01_task_03/remediation_summary.json"
REL_BINARY_GRADED_CSV = "exp/revrun_20260515_010522_r01_task_03/figure_binary_vs_graded.csv"
REL_NORMALIZATION_REPLAY_CSV = "exp/revrun_20260515_010522_r01_task_03/figure_normalization_vs_replay.csv"
REL_PAPER_TABLE_CSV = "exp/revrun_20260515_010522_r01_task_03/paper_table_incidents.csv"
REL_BASELINE_CSV = "exp/revrun_20260515_010522_r01_task_02/baseline_comparison.csv"

OUTCOME_ORDER = [
    "sparse",
    "documented_only",
    "rpc_blocked",
    "harness_divergent",
    "replay_verified",
]

OUTCOME_LABELS = {
    "sparse": "Sparse",
    "documented_only": "Documented only",
    "rpc_blocked": "RPC blocked",
    "harness_divergent": "Harness divergent",
    "replay_verified": "Replay verified",
    "success": "Success",
    "failure": "Failure",
    "aligned_success": "Aligned success",
    "binary_failure_collapses_documented_only": "Failure -> documented only",
    "binary_failure_collapses_harness_divergent": "Failure -> harness divergent",
    "binary_failure_collapses_rpc_blocked": "Failure -> RPC blocked",
    "binary_failure_collapses_sparse": "Failure -> sparse",
}

CHAIN_LABELS = {
    "ethereum": "Ethereum",
    "polygon": "Polygon",
    "eos": "EOS",
    "terra": "Terra",
    "sui": "Sui",
    "multi_evm": "Multi-EVM",
}

ATTACK_LABELS = {
    "flash_loan": "Flash loan",
    "reentrancy": "Reentrancy",
    "oracle_manipulation": "Oracle manipulation",
    "contract_bug": "Contract bug",
    "logic_bug": "Logic bug",
}

PALETTE = {
    "replay_verified": "#2C7A4B",
    "harness_divergent": "#3A78A1",
    "rpc_blocked": "#E28E2C",
    "documented_only": "#7EA9C9",
    "sparse": "#F1B86A",
    "success": "#2C7A4B",
    "failure": "#7EA9C9",
    "not_ready": "#B8C7D9",
    "ready": "#2C7A4B",
    "completeness": "#3A78A1",
    "support": "#E28E2C",
    "neutral": "#7A7A7A",
    "grid": "#D9D9D9",
    "text": "#222222",
}

EDGE_COLOR = "#2A2A2A"


def configure_style() -> None:
    mpl.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["Times New Roman", "Nimbus Roman", "DejaVu Serif"],
            "axes.titlesize": 12,
            "axes.labelsize": 11,
            "xtick.labelsize": 9.5,
            "ytick.labelsize": 9.5,
            "legend.fontsize": 9,
            "axes.linewidth": 0.8,
            "lines.linewidth": 1.6,
            "grid.linewidth": 0.6,
            "grid.color": PALETTE["grid"],
            "grid.alpha": 0.8,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
            "savefig.bbox": "tight",
        }
    )


def load_json(rel_path: str) -> dict:
    path = project_root / rel_path
    if not path.exists():
        raise FileNotFoundError(f"Required artifact not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_csv_rows(rel_path: str) -> list[dict]:
    path = project_root / rel_path
    if not path.exists():
        raise FileNotFoundError(f"Required artifact not found: {path}")
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def first_present(row: dict, candidates: list[str], default: str = "") -> str:
    for key in candidates:
        if key in row and str(row[key]).strip() != "":
            return str(row[key]).strip()
    return default


def to_float(value, default: float = math.nan) -> float:
    if value is None:
        return default
    text = str(value).strip()
    if text == "":
        return default
    try:
        return float(text)
    except ValueError:
        return default


def to_int(value, default: int = 0) -> int:
    num = to_float(value, default=math.nan)
    if math.isnan(num):
        return default
    return int(round(num))


def to_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    return text in {"1", "true", "yes", "y", "verified", "passed"}


def pretty_label(text: str) -> str:
    if text in OUTCOME_LABELS:
        return OUTCOME_LABELS[text]
    if text in CHAIN_LABELS:
        return CHAIN_LABELS[text]
    if text in ATTACK_LABELS:
        return ATTACK_LABELS[text]
    return str(text).replace("_", " ").title()


def short_label(text: str, width: int = 24) -> str:
    return textwrap.fill(str(text), width=width, break_long_words=False)


def build_incident_rows(
    point_rows: list[dict],
    paper_rows: list[dict],
    baseline_rows: list[dict],
) -> list[dict]:
    incidents = []
    if point_rows:
        for row in point_rows:
            panel = first_present(row, ["panel"], default="incident_point")
            if panel != "incident_point":
                continue
            incidents.append(
                {
                    "incident": first_present(row, ["incident", "slug", "incident_id"]),
                    "chain": first_present(row, ["chain"]),
                    "attack_family": first_present(row, ["attack_family"]),
                    "graded_outcome": first_present(row, ["graded_outcome"], default="documented_only"),
                    "graded_outcome_score": to_float(first_present(row, ["graded_outcome_score"]), default=math.nan),
                    "normalization_quality_score": to_float(
                        first_present(
                            row,
                            [
                                "normalization_quality_score",
                                "normalization_completeness_ratio",
                                "replay_support_ratio",
                            ],
                        ),
                        default=math.nan,
                    ),
                    "normalization_completeness_ratio": to_float(
                        first_present(
                            row,
                            ["normalization_completeness_ratio", "normalization_quality_score"],
                        ),
                        default=math.nan,
                    ),
                    "replay_support_ratio": to_float(
                        first_present(
                            row,
                            ["replay_support_ratio", "normalization_completeness_ratio"],
                        ),
                        default=math.nan,
                    ),
                    "replay_readiness_binary": to_bool(first_present(row, ["replay_readiness_binary"], default="0")),
                    "binary_replay_success": to_bool(first_present(row, ["binary_replay_success"], default="0")),
                }
            )

    if incidents:
        return incidents

    baseline_lookup = {}
    for row in baseline_rows:
        incident_name = first_present(row, ["incident", "slug", "incident_id"])
        baseline_lookup[incident_name] = row

    for row in paper_rows:
        incident_name = first_present(row, ["incident", "slug", "incident_id"])
        base = baseline_lookup.get(incident_name, {})
        incidents.append(
            {
                "incident": incident_name,
                "chain": first_present(row, ["chain"]),
                "attack_family": first_present(row, ["attack_family"]),
                "graded_outcome": first_present(
                    row,
                    ["graded_outcome", "evidence_grade"],
                    default=first_present(base, ["graded_outcome"], default="documented_only"),
                ),
                "graded_outcome_score": to_float(
                    first_present(row, ["graded_outcome_score"], default=first_present(base, ["graded_outcome_score"]))
                ),
                "normalization_quality_score": to_float(
                    first_present(
                        row,
                        [
                            "normalization_quality_score",
                            "normalization_completeness_ratio",
                            "replay_support_ratio",
                        ],
                    ),
                    default=math.nan,
                ),
                "normalization_completeness_ratio": to_float(
                    first_present(row, ["normalization_completeness_ratio", "normalization_quality_score"]),
                    default=math.nan,
                ),
                "replay_support_ratio": to_float(
                    first_present(row, ["replay_support_ratio", "normalization_completeness_ratio"]),
                    default=math.nan,
                ),
                "replay_readiness_binary": to_bool(
                    first_present(row, ["replay_readiness_binary"], default=first_present(base, ["replay_readiness_binary"], default="0"))
                ),
                "binary_replay_success": to_bool(
                    first_present(row, ["binary_replay_success"], default=first_present(base, ["binary_replay_success"], default="0"))
                ),
            }
        )
    return incidents


def compute_binary_and_graded_counts(binary_rows: list[dict], paper_rows: list[dict]) -> tuple[Counter, Counter]:
    binary_counts = Counter()
    graded_counts = Counter()

    for row in binary_rows:
        panel = first_present(row, ["panel"])
        if panel == "binary_outcome":
            category = first_present(row, ["category"])
            binary_counts[category] += to_int(first_present(row, ["count"], default="0"))
        elif panel == "graded_outcome":
            category = first_present(row, ["category"])
            graded_counts[category] += to_int(first_present(row, ["count"], default="0"))

    if binary_counts and graded_counts:
        return binary_counts, graded_counts

    for row in paper_rows:
        success = first_present(row, ["binary_replay_success"], default="0")
        binary_counts["success" if to_bool(success) else "failure"] += 1
        graded_outcome = first_present(row, ["graded_outcome"], default="documented_only")
        graded_counts[graded_outcome] += 1

    return binary_counts, graded_counts


def sort_incidents(rows: list[dict]) -> list[dict]:
    return sorted(
        rows,
        key=lambda r: (
            -(to_float(r.get("normalization_quality_score"), default=-1.0)),
            -(to_float(r.get("replay_support_ratio"), default=-1.0)),
            -(to_float(r.get("normalization_completeness_ratio"), default=-1.0)),
            pretty_label(r.get("incident", "")),
        ),
    )


def plot_quality_by_task(incidents: list[dict], results_json: dict, output_path: Path) -> None:
    rows = sort_incidents(incidents)
    labels = [short_label(row["incident"], width=22) for row in rows]
    y_positions = list(range(len(rows)))

    fig, (ax_quality, ax_support) = plt.subplots(
        1,
        2,
        figsize=(14.0, 8.2),
        constrained_layout=True,
        sharey=True,
        gridspec_kw={"width_ratios": [1.35, 1.0]},
    )

    for i, row in enumerate(rows):
        quality = to_float(row.get("normalization_quality_score"), default=0.0)
        color = PALETTE.get(row.get("graded_outcome", "documented_only"), PALETTE["documented_only"])
        marker = "^" if row.get("binary_replay_success") else ("o" if row.get("replay_readiness_binary") else "s")

        ax_quality.hlines(i, 0.0, quality, color=color, linewidth=2.4, zorder=1)
        ax_quality.scatter(
            [quality],
            [i],
            s=82 if row.get("binary_replay_success") else 60,
            marker=marker,
            color=color,
            edgecolor=EDGE_COLOR,
            linewidth=0.65,
            zorder=3,
        )
        ax_quality.text(
            min(quality + 0.02, 0.985),
            i,
            f"{quality:.2f}",
            va="center",
            ha="left",
            fontsize=8.6,
            color=PALETTE["text"],
        )

        completeness = to_float(row.get("normalization_completeness_ratio"), default=0.0)
        support = to_float(row.get("replay_support_ratio"), default=0.0)
        ax_support.hlines(i, min(completeness, support), max(completeness, support), color="#A7A7A7", linewidth=1.2, zorder=1)
        ax_support.scatter(
            [completeness],
            [i],
            s=46,
            marker="o",
            color=PALETTE["completeness"],
            edgecolor="white",
            linewidth=0.5,
            zorder=3,
        )
        ax_support.scatter(
            [support],
            [i],
            s=54,
            marker="D",
            color=PALETTE["support"],
            edgecolor="white",
            linewidth=0.5,
            zorder=3,
        )
        if row.get("replay_readiness_binary"):
            ax_support.scatter(
                [support],
                [i],
                s=90,
                marker="o",
                facecolors="none",
                edgecolors=PALETTE["ready"],
                linewidth=1.1,
                zorder=4,
            )

    ax_quality.set_yticks(y_positions)
    ax_quality.set_yticklabels(labels)
    ax_quality.invert_yaxis()
    ax_quality.set_xlim(0.0, 1.02)
    ax_quality.set_xlabel("Normalization quality score")
    ax_quality.set_title("A. Incident-level evidence quality ordering", pad=10)
    ax_quality.xaxis.set_major_formatter(PercentFormatter(xmax=1.0, decimals=0))
    ax_quality.grid(axis="x")
    ax_quality.set_axisbelow(True)

    ax_support.set_xlim(0.0, 1.02)
    ax_support.set_xlabel("Evidence ratio")
    ax_support.set_title("B. Completeness and replay support", pad=10)
    ax_support.xaxis.set_major_formatter(PercentFormatter(xmax=1.0, decimals=0))
    ax_support.grid(axis="x")
    ax_support.tick_params(axis="y", left=False, labelleft=False)
    ax_support.set_axisbelow(True)

    outcome_handles = [
        Patch(facecolor=PALETTE[key], edgecolor="none", label=pretty_label(key))
        for key in OUTCOME_ORDER
        if any(row.get("graded_outcome") == key for row in rows)
    ]
    readiness_handles = [
        Line2D([0], [0], marker="s", linestyle="none", color="none", markerfacecolor="#909090", markeredgecolor=EDGE_COLOR, markersize=7, label="Not replay-ready"),
        Line2D([0], [0], marker="o", linestyle="none", color="none", markerfacecolor="#909090", markeredgecolor=EDGE_COLOR, markersize=7, label="Replay-ready"),
        Line2D([0], [0], marker="^", linestyle="none", color="none", markerfacecolor="#909090", markeredgecolor=EDGE_COLOR, markersize=7, label="Replay verified"),
    ]
    metric_handles = [
        Line2D([0], [0], marker="o", linestyle="none", color=PALETTE["completeness"], markersize=6.5, label="Completeness ratio"),
        Line2D([0], [0], marker="D", linestyle="none", color=PALETTE["support"], markersize=6.5, label="Replay support ratio"),
        Line2D([0], [0], marker="o", linestyle="none", markerfacecolor="none", markeredgecolor=PALETTE["ready"], markersize=7.5, label="Replay-ready case"),
    ]

    leg1 = ax_quality.legend(
        handles=outcome_handles,
        title="Graded outcome",
        frameon=False,
        loc="lower right",
        ncol=1,
    )
    ax_quality.add_artist(leg1)
    ax_quality.legend(
        handles=readiness_handles,
        title="Execution status",
        frameon=False,
        loc="upper left",
    )
    ax_support.legend(
        handles=metric_handles,
        frameon=False,
        loc="lower right",
    )

    metrics = results_json.get("key_metrics", {})
    rho_quality = to_float(metrics.get("quality_vs_readiness_spearman"), default=math.nan)
    rho_completeness = to_float(metrics.get("completeness_vs_readiness_spearman"), default=math.nan)
    annotation_parts = []
    if not math.isnan(rho_quality):
        annotation_parts.append(r"$\rho$(quality, readiness) = " + f"{rho_quality:.3f}")
    if not math.isnan(rho_completeness):
        annotation_parts.append(r"$\rho$(completeness, readiness) = " + f"{rho_completeness:.3f}")
    if annotation_parts:
        ax_support.text(
            0.02,
            0.02,
            "\n".join(annotation_parts),
            transform=ax_support.transAxes,
            ha="left",
            va="bottom",
            fontsize=8.7,
            color=PALETTE["text"],
            bbox={"boxstyle": "round,pad=0.25", "facecolor": "white", "edgecolor": "#D0D0D0", "alpha": 0.95},
        )

    fig.savefig(output_path, dpi=300)
    plt.close(fig)


def aggregate_attack_outcome_matrix(paper_rows: list[dict]) -> tuple[list[str], list[str], list[list[int]]]:
    attack_order = []
    attack_counter = Counter()
    for row in paper_rows:
        attack = first_present(row, ["attack_family"], default="unknown")
        attack_counter[attack] += 1
    for attack, _ in sorted(attack_counter.items(), key=lambda kv: (-kv[1], pretty_label(kv[0]))):
        attack_order.append(attack)

    outcome_order = [outcome for outcome in OUTCOME_ORDER if any(first_present(r, ["graded_outcome"], default="") == outcome for r in paper_rows)]
    matrix = []
    for attack in attack_order:
        row_counts = []
        for outcome in outcome_order:
            count = sum(
                1
                for row in paper_rows
                if first_present(row, ["attack_family"], default="") == attack
                and first_present(row, ["graded_outcome"], default="documented_only") == outcome
            )
            row_counts.append(count)
        matrix.append(row_counts)
    return attack_order, outcome_order, matrix


def aggregate_chain_readiness(paper_rows: list[dict]) -> tuple[list[str], list[int], list[int]]:
    chains = Counter(first_present(row, ["chain"], default="unknown") for row in paper_rows)
    chain_order = [chain for chain, _ in sorted(chains.items(), key=lambda kv: (-kv[1], pretty_label(kv[0])))]
    ready_counts = []
    not_ready_counts = []
    for chain in chain_order:
        ready = 0
        not_ready = 0
        for row in paper_rows:
            if first_present(row, ["chain"], default="") != chain:
                continue
            if to_bool(first_present(row, ["replay_readiness_binary"], default="0")):
                ready += 1
            else:
                not_ready += 1
        ready_counts.append(ready)
        not_ready_counts.append(not_ready)
    return chain_order, ready_counts, not_ready_counts


def plot_binary_vs_graded_panel(ax, binary_counts: Counter, graded_counts: Counter) -> None:
    total = max(sum(binary_counts.values()), sum(graded_counts.values()), 1)

    binary_order = ["failure", "success"]
    graded_order = [key for key in OUTCOME_ORDER if graded_counts.get(key, 0) > 0]

    left = 0
    for key in binary_order:
        value = binary_counts.get(key, 0)
        if value <= 0:
            continue
        ax.barh(
            [1],
            [value],
            left=[left],
            height=0.48,
            color=PALETTE.get(key, PALETTE["neutral"]),
            edgecolor="white",
            linewidth=0.8,
        )
        if value >= 1:
            ax.text(left + value / 2, 1, f"{value}", ha="center", va="center", fontsize=9, color=PALETTE["text"])
        left += value

    left = 0
    for key in graded_order:
        value = graded_counts.get(key, 0)
        if value <= 0:
            continue
        ax.barh(
            [0],
            [value],
            left=[left],
            height=0.48,
            color=PALETTE.get(key, PALETTE["neutral"]),
            edgecolor="white",
            linewidth=0.8,
        )
        if value >= 1:
            ax.text(left + value / 2, 0, f"{value}", ha="center", va="center", fontsize=9, color=PALETTE["text"])
        left += value

    ax.set_xlim(0, total)
    ax.set_yticks([1, 0])
    ax.set_yticklabels(["Binary baseline", "Graded taxonomy"])
    ax.set_xlabel("Incident count")
    ax.set_title("A. Coarse failure labels versus graded resolution", pad=10)
    ax.grid(axis="x")
    ax.set_axisbelow(True)

    handles = [Patch(facecolor=PALETTE["success"], edgecolor="none", label="Success")]
    handles.extend(Patch(facecolor=PALETTE[key], edgecolor="none", label=pretty_label(key)) for key in ["failure"] + graded_order if key != "success")
    ax.legend(handles=handles, frameon=False, loc="lower right", ncol=1)


def plot_attack_outcome_heatmap(ax, paper_rows: list[dict]) -> None:
    attacks, outcomes, matrix = aggregate_attack_outcome_matrix(paper_rows)
    if not attacks or not outcomes:
        ax.text(0.5, 0.5, "No attack-family diagnostics available", ha="center", va="center")
        ax.set_axis_off()
        return

    vmax = max(max(row) for row in matrix) if matrix else 1
    im = ax.imshow(matrix, cmap="Blues", vmin=0, vmax=max(1, vmax), aspect="equal")

    ax.set_xticks(range(len(outcomes)))
    ax.set_xticklabels([pretty_label(outcome) for outcome in outcomes], rotation=28, ha="right")
    ax.set_yticks(range(len(attacks)))
    ax.set_yticklabels([pretty_label(attack) for attack in attacks])
    ax.set_title("B. Attack-family concentration by graded outcome", pad=10)

    for i, row in enumerate(matrix):
        for j, value in enumerate(row):
            ax.text(
                j,
                i,
                str(value),
                ha="center",
                va="center",
                fontsize=9,
                color="white" if value >= max(1, vmax) * 0.55 else PALETTE["text"],
            )

    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_xticks([x - 0.5 for x in range(1, len(outcomes))], minor=True)
    ax.set_yticks([y - 0.5 for y in range(1, len(attacks))], minor=True)
    ax.grid(which="minor", color="white", linestyle="-", linewidth=1.0)
    ax.tick_params(which="minor", bottom=False, left=False)

    cb = plt.colorbar(im, ax=ax, fraction=0.046, pad=0.03)
    cb.set_label("Incident count")


def plot_chain_readiness(ax, paper_rows: list[dict]) -> None:
    chains, ready_counts, not_ready_counts = aggregate_chain_readiness(paper_rows)
    if not chains:
        ax.text(0.5, 0.5, "No chain-level diagnostics available", ha="center", va="center")
        ax.set_axis_off()
        return

    x = list(range(len(chains)))
    ax.bar(
        x,
        not_ready_counts,
        color=PALETTE["not_ready"],
        edgecolor="white",
        linewidth=0.7,
        label="Not replay-ready",
    )
    ax.bar(
        x,
        ready_counts,
        bottom=not_ready_counts,
        color=PALETTE["ready"],
        edgecolor="white",
        linewidth=0.7,
        label="Replay-ready",
    )

    totals = [a + b for a, b in zip(not_ready_counts, ready_counts)]
    for xpos, total in zip(x, totals):
        ax.text(xpos, total + 0.08, str(total), ha="center", va="bottom", fontsize=8.8, color=PALETTE["text"])

    ax.set_xticks(x)
    ax.set_xticklabels([pretty_label(chain) for chain in chains], rotation=20, ha="right")
    ax.set_ylabel("Incident count")
    ax.set_title("C. Replay readiness across execution environments", pad=10)
    ax.grid(axis="y")
    ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="upper right")


def plot_completeness_support_scatter(ax, incidents: list[dict], results_json: dict) -> None:
    ax.plot([0, 1], [0, 1], linestyle="--", color="#B0B0B0", linewidth=1.0, zorder=1)

    for row in incidents:
        completeness = to_float(row.get("normalization_completeness_ratio"), default=math.nan)
        support = to_float(row.get("replay_support_ratio"), default=math.nan)
        quality = to_float(row.get("normalization_quality_score"), default=0.0)
        if math.isnan(completeness) or math.isnan(support):
            continue

        outcome = row.get("graded_outcome", "documented_only")
        color = PALETTE.get(outcome, PALETTE["documented_only"])
        marker = "o" if row.get("replay_readiness_binary") else "s"
        size = 45 + 95 * max(0.0, quality)

        ax.scatter(
            completeness,
            support,
            s=size,
            marker=marker,
            color=color,
            edgecolor=EDGE_COLOR,
            linewidth=0.6,
            alpha=0.95,
            zorder=3,
        )

        if outcome in {"replay_verified", "rpc_blocked", "harness_divergent", "sparse"}:
            ax.annotate(
                row["incident"],
                (completeness, support),
                xytext=(5, 5),
                textcoords="offset points",
                fontsize=8.2,
                color=PALETTE["text"],
            )

    ax.set_xlim(0.0, 1.02)
    ax.set_ylim(0.0, 1.02)
    ax.set_xlabel("Normalization completeness ratio")
    ax.set_ylabel("Replay support ratio")
    ax.xaxis.set_major_formatter(PercentFormatter(xmax=1.0, decimals=0))
    ax.yaxis.set_major_formatter(PercentFormatter(xmax=1.0, decimals=0))
    ax.set_title("D. Completeness-to-support transition by incident", pad=10)
    ax.grid(True)
    ax.set_axisbelow(True)

    metrics = results_json.get("key_metrics", {})
    quality_rho = to_float(metrics.get("quality_vs_readiness_spearman"), default=math.nan)
    completeness_rho = to_float(metrics.get("completeness_vs_readiness_spearman"), default=math.nan)
    summary = []
    if not math.isnan(quality_rho):
        summary.append(r"$\rho$(quality, readiness) = " + f"{quality_rho:.3f}")
    if not math.isnan(completeness_rho):
        summary.append(r"$\rho$(completeness, readiness) = " + f"{completeness_rho:.3f}")
    if summary:
        ax.text(
            0.02,
            0.98,
            "\n".join(summary),
            transform=ax.transAxes,
            ha="left",
            va="top",
            fontsize=8.5,
            bbox={"boxstyle": "round,pad=0.25", "facecolor": "white", "edgecolor": "#D0D0D0", "alpha": 0.95},
        )

    handles = [
        Patch(facecolor=PALETTE[key], edgecolor="none", label=pretty_label(key))
        for key in OUTCOME_ORDER
        if any(row.get("graded_outcome") == key for row in incidents)
    ]
    handles.extend(
        [
            Line2D([0], [0], marker="s", linestyle="none", color="none", markerfacecolor="#8F8F8F", markeredgecolor=EDGE_COLOR, markersize=6.5, label="Not replay-ready"),
            Line2D([0], [0], marker="o", linestyle="none", color="none", markerfacecolor="#8F8F8F", markeredgecolor=EDGE_COLOR, markersize=6.5, label="Replay-ready"),
        ]
    )
    ax.legend(handles=handles, frameon=False, loc="lower right")


def plot_mechanism_diagnostics(
    incidents: list[dict],
    paper_rows: list[dict],
    binary_rows: list[dict],
    results_json: dict,
    output_path: Path,
) -> None:
    binary_counts, graded_counts = compute_binary_and_graded_counts(binary_rows, paper_rows)

    fig, axes = plt.subplots(2, 2, figsize=(14.2, 10.8), constrained_layout=True)
    ax_a, ax_b, ax_c, ax_d = axes.ravel()

    plot_binary_vs_graded_panel(ax_a, binary_counts, graded_counts)
    plot_attack_outcome_heatmap(ax_b, paper_rows)
    plot_chain_readiness(ax_c, paper_rows)
    plot_completeness_support_scatter(ax_d, incidents, results_json)

    fig.savefig(output_path, dpi=300)
    plt.close(fig)


def validate_columns(rows: list[dict], required_any: dict[str, list[str]], dataset_name: str) -> None:
    if not rows:
        raise ValueError(f"{dataset_name} is empty.")
    columns = set(rows[0].keys())
    missing = []
    for logical_name, candidates in required_any.items():
        if not any(candidate in columns for candidate in candidates):
            missing.append(f"{logical_name}: one of {candidates}")
    if missing:
        raise ValueError(f"{dataset_name} is missing required columns: {', '.join(missing)}")


def main() -> None:
    figures_dir.mkdir(parents=True, exist_ok=True)
    configure_style()

    results_json = load_json(REL_RESULTS_JSON)
    _ = load_json(REL_REMEDIATION_JSON)

    binary_rows = load_csv_rows(REL_BINARY_GRADED_CSV)
    normalization_rows = load_csv_rows(REL_NORMALIZATION_REPLAY_CSV)
    paper_rows = load_csv_rows(REL_PAPER_TABLE_CSV)

    baseline_rows = []
    baseline_path = project_root / REL_BASELINE_CSV
    if baseline_path.exists():
        baseline_rows = load_csv_rows(REL_BASELINE_CSV)

    validate_columns(
        normalization_rows,
        {
            "incident identifier": ["incident", "slug", "incident_id"],
            "graded outcome": ["graded_outcome", "graded_outcome_score"],
            "quality": ["normalization_quality_score", "normalization_completeness_ratio", "replay_support_ratio"],
        },
        "figure_normalization_vs_replay.csv",
    )
    validate_columns(
        paper_rows,
        {
            "incident identifier": ["incident", "slug", "incident_id"],
            "chain": ["chain"],
            "attack family": ["attack_family"],
            "graded outcome": ["graded_outcome"],
        },
        "paper_table_incidents.csv",
    )

    incidents = build_incident_rows(normalization_rows, paper_rows, baseline_rows)
    if not incidents:
        raise RuntimeError("No incident-level rows could be assembled from the listed artifacts.")

    quality_output = figures_dir / "quality_by_task.png"
    diagnostics_output = figures_dir / "mechanism_diagnostics.png"

    plot_quality_by_task(incidents, results_json, quality_output)
    plot_mechanism_diagnostics(incidents, paper_rows, binary_rows, results_json, diagnostics_output)


if __name__ == "__main__":
    main()