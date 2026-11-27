from __future__ import annotations

import csv
import json
import math
import warnings
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Patch


project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"

ARTIFACTS = {
    "results_json": "exp/revrun_20260514_233850_r01_task_03/results.json",
    "table_claim_discipline_csv": "exp/revrun_20260514_233850_r01_task_03/table_claim_discipline.csv",
    "table_full_corpus_csv": "exp/revrun_20260514_233850_r01_task_03/table_full_corpus.csv",
    "claim_scope_notes_json": "exp/revrun_20260514_233850_r01_task_02/exp/remediation_task_02/claim_scope_notes.json",
    "failure_signature_table_csv": "exp/revrun_20260514_233850_r01_task_02/exp/remediation_task_02/failure_signature_table.csv",
    "three_case_contrast_csv": "exp/revrun_20260514_233850_r01_task_02/exp/remediation_task_02/three_case_contrast.csv",
    "uncertainty_summary_json": "exp/revrun_20260514_233850_r01_task_02/exp/remediation_task_02/uncertainty_summary.json",
}

FIGURE_1_PATH = figures_dir / "quality_by_task.png"
FIGURE_2_PATH = figures_dir / "mechanism_diagnostics.png"

PALETTE = {
    "blue_dark": "#1F4E79",
    "blue": "#4C78A8",
    "blue_light": "#D9E6F2",
    "green_dark": "#2F6B4F",
    "green": "#59A14F",
    "green_light": "#DCEED8",
    "orange_dark": "#B96A16",
    "orange": "#F28E2B",
    "orange_light": "#FCE3C3",
    "gray_dark": "#3E3E3E",
    "gray": "#7A7A7A",
    "gray_light": "#E7E7E7",
    "black": "#202020",
    "white": "#FFFFFF",
}

EVIDENCE_LABELS = {
    "L1_narrative_only": "L1 narrative-only",
    "L2_executable_but_unverified": "L2 executable,\nunverified",
    "L3_replayed": "L3 replay-\nverified",
}
FAILURE_LOCUS_LABELS = {
    "missing_non_evm_harness": "Missing non-EVM harness",
    "missing_replay_harness": "Missing replay harness",
    "none_verified": "Verified, no blocker",
    "replay_logic_or_assertion": "Replay logic or assertion",
    "rpc_archive_state": "Archive-state unavailability",
}
CLAIM_SCOPE_LABELS = {
    "confirmatory": "Confirmatory",
    "descriptive_only_provider_sensitive": "Provider-sensitive,\ndescriptive",
    "descriptive_only_execution_divergence": "Execution-divergent,\ndescriptive",
}
CHAIN_LABELS = {
    "ethereum": "Ethereum",
    "polygon": "Polygon",
    "eos": "EOS",
    "sui": "Sui",
    "terra": "Terra",
    "multi_evm": "Multi-EVM",
}
RATE_LABELS = {
    "verified_success_rate": "Verified replay rate",
    "provider_side_unavailability_rate": "Archive-state failure rate",
    "execution_divergence_rate": "Execution-divergence rate",
    "provider_side_share_among_nonverified": "Provider-side share among nonverified",
    "execution_divergence_share_among_nonverified": "Divergence share among nonverified",
}


def apply_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["Times New Roman", "Times", "Nimbus Roman", "DejaVu Serif"],
            "mathtext.fontset": "dejavuserif",
            "axes.titlesize": 12,
            "axes.labelsize": 10.5,
            "xtick.labelsize": 9.2,
            "ytick.labelsize": 9.2,
            "legend.fontsize": 8.8,
            "axes.linewidth": 0.85,
            "xtick.major.width": 0.8,
            "ytick.major.width": 0.8,
            "grid.linewidth": 0.55,
            "grid.alpha": 0.35,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
            "text.color": PALETTE["black"],
            "axes.edgecolor": PALETTE["black"],
            "axes.labelcolor": PALETTE["black"],
            "xtick.color": PALETTE["black"],
            "ytick.color": PALETTE["black"],
        }
    )


def artifact_path(key: str) -> Path:
    path = project_root / ARTIFACTS[key]
    if not path.exists():
        raise FileNotFoundError(f"Required artifact not found: {path}")
    return path


def load_json(key: str) -> dict:
    with artifact_path(key).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_csv_rows(key: str) -> list[dict]:
    with artifact_path(key).open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def parse_int(value, default: int = 0) -> int:
    if value is None:
        return default
    text = str(value).strip().replace(",", "")
    if not text:
        return default
    try:
        return int(text)
    except ValueError:
        try:
            return int(float(text))
        except ValueError:
            return default


def parse_float(value, default: float = 0.0) -> float:
    if value is None:
        return default
    text = str(value).strip().replace(",", "")
    if not text:
        return default
    try:
        return float(text)
    except ValueError:
        return default


def parse_bool(value) -> bool:
    return str(value).strip().lower() in {"true", "1", "yes", "y"}


def rows_have_columns(rows: list[dict], required: list[str]) -> bool:
    if not rows:
        return False
    available = set(rows[0].keys())
    return all(column in available for column in required)


def despine(ax) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def title_case_slug(text: str) -> str:
    cleaned = str(text).strip()
    if not cleaned:
        return "Missing"
    if cleaned in CHAIN_LABELS:
        return CHAIN_LABELS[cleaned]
    cleaned = cleaned.replace("_", " ").replace("-", " ")
    cleaned = " ".join(cleaned.split())
    titled = cleaned.title()
    titled = titled.replace("Evm", "EVM").replace("Dao", "DAO").replace("Rpc", "RPC")
    return titled


def compact_incident_name(text: str) -> str:
    cleaned = str(text).strip()
    replacements = {
        "BonqDAO & AllianceBlock": "BonqDAO &\nAllianceBlock",
        "Euler Finance": "Euler Finance",
        "Lendf.Me": "Lendf.Me",
    }
    return replacements.get(cleaned, cleaned)


def get_evidence_counts(full_corpus_rows: list[dict], results: dict) -> dict[str, int]:
    counts = {}
    if rows_have_columns(full_corpus_rows, ["final_evidence_level"]):
        counter = Counter(str(row.get("final_evidence_level", "")).strip() for row in full_corpus_rows)
        counts = {
            "L1_narrative_only": parse_int(counter.get("L1_narrative_only")),
            "L2_executable_but_unverified": parse_int(counter.get("L2_executable_but_unverified")),
            "L3_replayed": parse_int(counter.get("L3_replayed")),
        }
    if sum(counts.values()) == 0:
        levels = results.get("key_metrics", {}).get("evidence_levels", {})
        counts = {
            "L1_narrative_only": parse_int(levels.get("L1_narrative_only")),
            "L2_executable_but_unverified": parse_int(levels.get("L2_executable_but_unverified")),
            "L3_replayed": parse_int(levels.get("L3_replayed")),
        }
    return counts


def get_stage_counts(
    full_corpus_rows: list[dict],
    three_case_rows: list[dict],
    uncertainty_summary: dict,
    results: dict,
) -> dict[str, int]:
    total_n = len(full_corpus_rows) or parse_int(results.get("key_metrics", {}).get("incident_count"))
    implemented_n = 0
    verified_n = 0

    if rows_have_columns(full_corpus_rows, ["replay_harness_availability"]):
        implemented_n = sum(
            str(row.get("replay_harness_availability", "")).strip().lower() == "available"
            for row in full_corpus_rows
        )

    if not implemented_n and three_case_rows:
        implemented_n = len(three_case_rows)

    if not implemented_n:
        implemented_n = parse_int(uncertainty_summary.get("implemented_cases_n"))

    if rows_have_columns(full_corpus_rows, ["verified_flag"]):
        verified_n = sum(parse_bool(row.get("verified_flag")) for row in full_corpus_rows)

    if not verified_n and three_case_rows and rows_have_columns(three_case_rows, ["verified_flag"]):
        verified_n = sum(parse_bool(row.get("verified_flag")) for row in three_case_rows)

    if not verified_n:
        verified_n = parse_int(results.get("key_metrics", {}).get("verified_count"))

    return {"narrative": total_n, "executable": implemented_n, "replayed": verified_n}


def get_failure_locus_counts(
    full_corpus_rows: list[dict],
    failure_signature_rows: list[dict],
    results: dict,
) -> dict[str, int]:
    if rows_have_columns(full_corpus_rows, ["first_failure_locus"]):
        counter = Counter()
        for row in full_corpus_rows:
            key = str(row.get("first_failure_locus", "")).strip()
            if key:
                counter[key] += 1
        if counter:
            return dict(counter)

    loci = results.get("key_metrics", {}).get("failure_loci", {})
    if isinstance(loci, dict) and loci:
        return {str(k): parse_int(v) for k, v in loci.items()}

    if rows_have_columns(failure_signature_rows, ["status_group"]):
        counter = Counter(str(row.get("status_group", "")).strip() for row in failure_signature_rows)
        return {str(k): parse_int(v) for k, v in counter.items() if k}

    return {}


def get_claim_scope_counts(
    claim_discipline_rows: list[dict],
    full_corpus_rows: list[dict],
    three_case_rows: list[dict],
) -> dict[str, int]:
    counts = defaultdict(int)

    if rows_have_columns(full_corpus_rows, ["claim_scope"]):
        for row in full_corpus_rows:
            key = str(row.get("claim_scope", "")).strip()
            if key:
                counts[key] += 1
        if counts:
            return dict(counts)

    if rows_have_columns(three_case_rows, ["claim_scope"]):
        for row in three_case_rows:
            key = str(row.get("claim_scope", "")).strip()
            if key:
                counts[key] += 1
        if counts:
            return dict(counts)

    if rows_have_columns(claim_discipline_rows, ["claim_family", "supported_incident_count"]):
        family_map = {
            "Confirmatory findings": "confirmatory",
            "Descriptive findings: provider-sensitive": "descriptive_only_provider_sensitive",
            "Descriptive findings: execution-divergence": "descriptive_only_execution_divergence",
        }
        for row in claim_discipline_rows:
            family = str(row.get("claim_family", "")).strip()
            if family in family_map:
                counts[family_map[family]] += parse_int(row.get("supported_incident_count"))
        if counts:
            return dict(counts)

    return {}


def get_chain_evidence_matrix(
    full_corpus_rows: list[dict],
    evidence_counts: dict[str, int],
) -> tuple[list[str], list[str], list[list[int]]]:
    evidence_order = [
        "L1_narrative_only",
        "L2_executable_but_unverified",
        "L3_replayed",
    ]
    if not rows_have_columns(full_corpus_rows, ["chain", "final_evidence_level"]):
        rows = ["Corpus"]
        cols = evidence_order
        matrix = [[parse_int(evidence_counts.get(col)) for col in cols]]
        return rows, cols, matrix

    chains = []
    for row in full_corpus_rows:
        chain = str(row.get("chain", "")).strip()
        if chain and chain not in chains:
            chains.append(chain)

    chain_sort_key = {"ethereum": 0, "polygon": 1, "multi_evm": 2, "eos": 3, "sui": 4, "terra": 5}
    chains = sorted(chains, key=lambda value: (chain_sort_key.get(value, 99), value))

    counts = {(chain, level): 0 for chain in chains for level in evidence_order}
    for row in full_corpus_rows:
        chain = str(row.get("chain", "")).strip()
        level = str(row.get("final_evidence_level", "")).strip()
        if chain in chains and level in evidence_order:
            counts[(chain, level)] += 1

    matrix = []
    for chain in chains:
        matrix.append([counts[(chain, level)] for level in evidence_order])

    return chains, evidence_order, matrix


def get_uncertainty_points(
    uncertainty_summary: dict,
    three_case_rows: list[dict],
) -> list[dict]:
    metrics = uncertainty_summary.get("metrics", {})
    points = []

    for key in [
        "verified_success_rate",
        "provider_side_unavailability_rate",
        "execution_divergence_rate",
        "provider_side_share_among_nonverified",
        "execution_divergence_share_among_nonverified",
    ]:
        payload = metrics.get(key)
        if not isinstance(payload, dict):
            continue
        proportion = parse_float(payload.get("proportion"))
        lower = parse_float(payload.get("lower", payload.get("wilson_lower", proportion)))
        upper = parse_float(payload.get("upper", payload.get("wilson_upper", proportion)))
        points.append(
            {
                "label": RATE_LABELS.get(key, title_case_slug(key)),
                "proportion": proportion,
                "lower": lower,
                "upper": upper,
                "k": parse_int(payload.get("k")),
                "n": parse_int(payload.get("n")),
            }
        )

    if points:
        return points

    if rows_have_columns(three_case_rows, ["verified_flag", "provider_sensitive", "execution_divergence"]):
        implemented_n = len(three_case_rows)
        verified_k = sum(parse_bool(row.get("verified_flag")) for row in three_case_rows)
        provider_k = sum(parse_bool(row.get("provider_sensitive")) for row in three_case_rows)
        divergence_k = sum(parse_bool(row.get("execution_divergence")) for row in three_case_rows)
        fallback = [
            ("Verified replay rate", verified_k, implemented_n),
            ("Archive-state failure rate", provider_k, implemented_n),
            ("Execution-divergence rate", divergence_k, implemented_n),
        ]
        for label, k_value, n_value in fallback:
            proportion = (k_value / n_value) if n_value else 0.0
            se = math.sqrt((proportion * (1.0 - proportion)) / n_value) if n_value else 0.0
            lower = max(0.0, proportion - 1.96 * se)
            upper = min(1.0, proportion + 1.96 * se)
            points.append(
                {
                    "label": label,
                    "proportion": proportion,
                    "lower": lower,
                    "upper": upper,
                    "k": k_value,
                    "n": n_value,
                }
            )
    return points


def save_figure(fig: plt.Figure, path: Path) -> None:
    fig.savefig(path, dpi=300, bbox_inches="tight", pad_inches=0.16)
    plt.close(fig)


def annotate_bar_values(ax, bars, values: list[int], vertical: bool = True) -> None:
    for bar, value in zip(bars, values):
        if vertical:
            x = bar.get_x() + bar.get_width() / 2.0
            y = bar.get_height()
            ax.text(
                x,
                y + 0.16,
                f"{value}",
                ha="center",
                va="bottom",
                fontsize=9,
                fontweight="semibold",
            )
        else:
            x = bar.get_width()
            y = bar.get_y() + bar.get_height() / 2.0
            ax.text(
                x + 0.08,
                y,
                f"{value}",
                ha="left",
                va="center",
                fontsize=9,
                fontweight="semibold",
            )


def plot_quality_by_task(
    stage_counts: dict[str, int],
    evidence_counts: dict[str, int],
    results: dict,
    claim_scope_notes: dict,
    output_path: Path,
) -> None:
    total_n = parse_int(stage_counts.get("narrative"))
    executable_n = parse_int(stage_counts.get("executable"))
    replayed_n = parse_int(stage_counts.get("replayed"))
    failed_n = parse_int(results.get("key_metrics", {}).get("failed_count"), max(0, executable_n - replayed_n))
    reclassification_rate = (failed_n / executable_n) if executable_n else 0.0

    fig = plt.figure(figsize=(12.4, 6.7), constrained_layout=True)
    gs = fig.add_gridspec(1, 2, width_ratios=[1.15, 1.0])

    ax_left = fig.add_subplot(gs[0, 0])
    ax_right = fig.add_subplot(gs[0, 1])

    stage_labels = ["Narrative or\ninventory support", "Executable\nharness support", "Archive-backed\nreplay verification"]
    stage_values = [total_n, executable_n, replayed_n]
    stage_colors = [PALETTE["blue"], PALETTE["green"], PALETTE["orange"]]

    bars = ax_left.bar(
        range(len(stage_values)),
        stage_values,
        width=0.62,
        color=stage_colors,
        edgecolor=PALETTE["black"],
        linewidth=0.8,
        zorder=3,
    )
    annotate_bar_values(ax_left, bars, stage_values, vertical=True)
    ax_left.plot(
        range(len(stage_values)),
        stage_values,
        color=PALETTE["blue_dark"],
        linewidth=1.6,
        marker="o",
        markersize=5.2,
        zorder=4,
    )
    ax_left.set_xticks(range(len(stage_values)))
    ax_left.set_xticklabels(stage_labels)
    ax_left.set_ylabel("Incidents")
    ax_left.set_xlabel("Verification task")
    ax_left.set_ylim(0, max(stage_values) + 2.1)
    ax_left.set_title("A. Evidentiary attrition across verification tasks", pad=10)
    ax_left.yaxis.grid(True, zorder=0)
    ax_left.set_axisbelow(True)
    despine(ax_left)

    if executable_n:
        ax_left.annotate(
            rf"$\rho = {failed_n}/{executable_n} = {reclassification_rate:.3f}$" + "\n" + rf"$\Delta = {failed_n}$ replay-stage drops",
            xy=(2, replayed_n),
            xytext=(1.15, max(replayed_n + 1.0, executable_n - 0.2)),
            ha="left",
            va="bottom",
            fontsize=9,
            color=PALETTE["orange_dark"],
            arrowprops={
                "arrowstyle": "->",
                "lw": 1.05,
                "color": PALETTE["orange_dark"],
                "shrinkA": 2,
                "shrinkB": 4,
            },
        )

    level_order = ["L1_narrative_only", "L2_executable_but_unverified", "L3_replayed"]
    level_colors = [PALETTE["blue"], PALETTE["orange"], PALETTE["green"]]
    left_edge = 0.0
    for level, color in zip(level_order, level_colors):
        value = parse_int(evidence_counts.get(level))
        ax_right.barh(
            [0],
            [value],
            left=left_edge,
            height=0.42,
            color=color,
            edgecolor=PALETTE["black"],
            linewidth=0.8,
        )
        if value > 0:
            center = left_edge + value / 2.0
            share = 100.0 * value / total_n if total_n else 0.0
            ax_right.text(
                center,
                0,
                f"{value}\n({share:.0f}%)",
                ha="center",
                va="center",
                fontsize=9,
                color=PALETTE["black"],
            )
        left_edge += value

    ax_right.set_xlim(0, max(total_n, sum(parse_int(evidence_counts.get(k)) for k in level_order)))
    ax_right.set_yticks([0])
    ax_right.set_yticklabels(["12-incident\ncorpus"])
    ax_right.set_xlabel("Incidents")
    ax_right.set_title("B. Final corpus evidence composition", pad=10)
    ax_right.xaxis.grid(True)
    ax_right.set_axisbelow(True)
    despine(ax_right)

    legend_handles = [
        Patch(facecolor=PALETTE["blue"], edgecolor=PALETTE["black"], label=EVIDENCE_LABELS["L1_narrative_only"]),
        Patch(facecolor=PALETTE["orange"], edgecolor=PALETTE["black"], label=EVIDENCE_LABELS["L2_executable_but_unverified"]),
        Patch(facecolor=PALETTE["green"], edgecolor=PALETTE["black"], label=EVIDENCE_LABELS["L3_replayed"]),
    ]
    ax_right.legend(handles=legend_handles, loc="upper center", bbox_to_anchor=(0.5, 1.02), ncol=3)

    topline = str(claim_scope_notes.get("recommended_topline", "")).strip()
    if topline:
        ax_right.text(
            0,
            -0.52,
            topline,
            ha="left",
            va="top",
            fontsize=8.7,
            color=PALETTE["gray_dark"],
            transform=ax_right.transData,
        )

    save_figure(fig, output_path)


def plot_failure_locus_panel(ax, failure_locus_counts: dict[str, int]) -> None:
    items = [(key, value) for key, value in failure_locus_counts.items() if parse_int(value) > 0]
    if not items:
        ax.text(0.5, 0.5, "No failure-locus data available", ha="center", va="center")
        ax.set_axis_off()
        return

    items.sort(key=lambda item: (-item[1], item[0]))
    labels = [FAILURE_LOCUS_LABELS.get(key, title_case_slug(key)) for key, _ in items]
    values = [parse_int(value) for _, value in items]

    bars = ax.barh(
        range(len(values)),
        values,
        color=[PALETTE["blue"] if "missing" in key or key == "none_verified" else PALETTE["orange"] for key, _ in items],
        edgecolor=PALETTE["black"],
        linewidth=0.8,
    )
    annotate_bar_values(ax, bars, values, vertical=False)
    ax.set_yticks(range(len(labels)))
    ax.set_yticklabels(labels)
    ax.invert_yaxis()
    ax.set_xlabel("Incidents")
    ax.set_title("A. Corpus failure-locus breakdown", pad=10)
    ax.xaxis.grid(True)
    ax.set_axisbelow(True)
    despine(ax)


def plot_chain_heatmap_panel(ax, chains: list[str], levels: list[str], matrix: list[list[int]]) -> None:
    if not matrix or not levels:
        ax.text(0.5, 0.5, "No chain-by-evidence data available", ha="center", va="center")
        ax.set_axis_off()
        return

    cmap = LinearSegmentedColormap.from_list(
        "paper_blues",
        [PALETTE["blue_light"], PALETTE["blue"], PALETTE["blue_dark"]],
        N=256,
    )
    im = ax.imshow(matrix, cmap=cmap, interpolation="nearest", aspect="equal")
    row_count = len(matrix)
    col_count = len(levels)
    ax.set_box_aspect(row_count / max(col_count, 1))

    x_labels = [EVIDENCE_LABELS.get(level, level.replace("_", " ")) for level in levels]
    y_labels = [CHAIN_LABELS.get(chain, title_case_slug(chain)) for chain in chains]

    ax.set_xticks(range(col_count))
    ax.set_xticklabels(x_labels)
    ax.set_yticks(range(row_count))
    ax.set_yticklabels(y_labels)
    ax.set_xlabel("Observed evidence level")
    ax.set_ylabel("Chain")
    ax.set_title("B. Chain-by-evidence matrix", pad=10)

    vmax = max(max(row) for row in matrix) if matrix else 0
    threshold = vmax / 2.0 if vmax else 0.0
    for i, row in enumerate(matrix):
        for j, value in enumerate(row):
            ax.text(
                j,
                i,
                str(value),
                ha="center",
                va="center",
                fontsize=9,
                color=PALETTE["white"] if value > threshold else PALETTE["black"],
            )

    cbar = plt.colorbar(im, ax=ax, fraction=0.045, pad=0.035)
    cbar.ax.tick_params(labelsize=8.2)
    cbar.outline.set_linewidth(0.6)


def plot_claim_scope_panel(ax, claim_scope_counts: dict[str, int]) -> None:
    preferred_order = [
        "confirmatory",
        "descriptive_only_provider_sensitive",
        "descriptive_only_execution_divergence",
    ]
    labels = []
    values = []
    colors = []

    for key in preferred_order:
        value = parse_int(claim_scope_counts.get(key))
        if value > 0:
            labels.append(CLAIM_SCOPE_LABELS.get(key, title_case_slug(key)))
            values.append(value)
            if key == "confirmatory":
                colors.append(PALETTE["green"])
            elif "provider" in key:
                colors.append(PALETTE["orange"])
            else:
                colors.append(PALETTE["blue"])

    if not values:
        ax.text(0.5, 0.5, "No claim-scope data available", ha="center", va="center")
        ax.set_axis_off()
        return

    bars = ax.bar(
        range(len(values)),
        values,
        color=colors,
        edgecolor=PALETTE["black"],
        linewidth=0.8,
        width=0.62,
        zorder=3,
    )
    annotate_bar_values(ax, bars, values, vertical=True)
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels)
    ax.set_ylabel("Implemented incidents")
    ax.set_xlabel("Claim scope")
    ax.set_ylim(0, max(values) + 1.15)
    ax.set_title("C. Claim-scope partition among implemented cases", pad=10)
    ax.yaxis.grid(True, zorder=0)
    ax.set_axisbelow(True)
    despine(ax)


def plot_uncertainty_panel(ax, uncertainty_points: list[dict]) -> None:
    if not uncertainty_points:
        ax.text(0.5, 0.5, "No uncertainty metrics available", ha="center", va="center")
        ax.set_axis_off()
        return

    labels = [point["label"] for point in uncertainty_points]
    y_positions = list(range(len(uncertainty_points)))[::-1]

    x = [100.0 * point["proportion"] for point in uncertainty_points]
    xerr_left = [100.0 * max(0.0, point["proportion"] - point["lower"]) for point in uncertainty_points]
    xerr_right = [100.0 * max(0.0, point["upper"] - point["proportion"]) for point in uncertainty_points]

    ax.errorbar(
        x,
        y_positions,
        xerr=[xerr_left, xerr_right],
        fmt="o",
        color=PALETTE["blue_dark"],
        ecolor=PALETTE["gray"],
        elinewidth=1.2,
        capsize=3.0,
        markersize=5.5,
    )
    ax.set_yticks(y_positions)
    ax.set_yticklabels(labels)
    ax.set_xlim(0, 100)
    ax.set_xlabel("Rate (%)")
    ax.set_title("D. Exact interval estimates for replay diagnostics", pad=10)
    ax.xaxis.grid(True)
    ax.set_axisbelow(True)
    despine(ax)

    for xpos, ypos, point in zip(x, y_positions, uncertainty_points):
        ax.text(
            min(xpos + 3.0, 97.0),
            ypos,
            f"{point['k']}/{point['n']}",
            va="center",
            ha="left",
            fontsize=8.6,
            color=PALETTE["gray_dark"],
        )


def plot_mechanism_diagnostics(
    failure_locus_counts: dict[str, int],
    chains: list[str],
    levels: list[str],
    matrix: list[list[int]],
    claim_scope_counts: dict[str, int],
    uncertainty_points: list[dict],
    output_path: Path,
) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(13.8, 10.2), constrained_layout=True)

    plot_failure_locus_panel(axes[0, 0], failure_locus_counts)
    plot_chain_heatmap_panel(axes[0, 1], chains, levels, matrix)
    plot_claim_scope_panel(axes[1, 0], claim_scope_counts)
    plot_uncertainty_panel(axes[1, 1], uncertainty_points)

    save_figure(fig, output_path)


def main() -> None:
    apply_style()
    figures_dir.mkdir(parents=True, exist_ok=True)

    results = load_json("results_json")
    claim_scope_notes = load_json("claim_scope_notes_json")
    uncertainty_summary = load_json("uncertainty_summary_json")

    full_corpus_rows = load_csv_rows("table_full_corpus_csv")
    claim_discipline_rows = load_csv_rows("table_claim_discipline_csv")
    failure_signature_rows = load_csv_rows("failure_signature_table_csv")
    three_case_rows = load_csv_rows("three_case_contrast_csv")

    if not full_corpus_rows:
        raise ValueError("table_full_corpus.csv is empty.")
    if not claim_discipline_rows:
        warnings.warn("table_claim_discipline.csv is empty; claim-scope plotting will use fallbacks.", RuntimeWarning)
    if not three_case_rows:
        warnings.warn("three_case_contrast.csv is empty; implemented-case fallbacks may be degraded.", RuntimeWarning)

    evidence_counts = get_evidence_counts(full_corpus_rows, results)
    stage_counts = get_stage_counts(full_corpus_rows, three_case_rows, uncertainty_summary, results)
    failure_locus_counts = get_failure_locus_counts(full_corpus_rows, failure_signature_rows, results)
    claim_scope_counts = get_claim_scope_counts(claim_discipline_rows, full_corpus_rows, three_case_rows)
    chains, levels, matrix = get_chain_evidence_matrix(full_corpus_rows, evidence_counts)
    uncertainty_points = get_uncertainty_points(uncertainty_summary, three_case_rows)

    plot_quality_by_task(
        stage_counts=stage_counts,
        evidence_counts=evidence_counts,
        results=results,
        claim_scope_notes=claim_scope_notes,
        output_path=FIGURE_1_PATH,
    )

    plot_mechanism_diagnostics(
        failure_locus_counts=failure_locus_counts,
        chains=chains,
        levels=levels,
        matrix=matrix,
        claim_scope_counts=claim_scope_counts,
        uncertainty_points=uncertainty_points,
        output_path=FIGURE_2_PATH,
    )


if __name__ == "__main__":
    main()