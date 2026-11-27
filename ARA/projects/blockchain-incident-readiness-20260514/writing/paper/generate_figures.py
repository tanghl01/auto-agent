from __future__ import annotations

import csv
import json
import textwrap
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D


project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"

TASK3_DIR = project_root / "exp/revrun_20260515_062010_r03_task_03"
TASK2_DIR = project_root / "exp/revrun_20260515_062010_r03_task_02"
R01_TASK2_DIR = project_root / "exp/revrun_20260514_224925_r01_task_02"

ARTIFACT_PATHS = {
    "claim_boundary_summary": project_root / "exp/revrun_20260515_062010_r03_task_03/claim_boundary_summary.json",
    "final_figures_manifest": project_root / "exp/revrun_20260515_062010_r03_task_03/final_figures_manifest.json",
    "final_remediation_tables": project_root / "exp/revrun_20260515_062010_r03_task_03/final_remediation_tables.json",
    "paper_remediation_summary": project_root / "exp/revrun_20260515_062010_r03_task_03/paper_remediation_summary.csv",
    "results_task3": project_root / "exp/revrun_20260515_062010_r03_task_03/results.json",
    "results_task2": project_root / "exp/revrun_20260515_062010_r03_task_02/results.json",
    "uncertainty_summary": project_root / "exp/revrun_20260515_062010_r03_task_02/uncertainty_summary.json",
    "historical_vs_repaired": project_root / "exp/revrun_20260515_062010_r03_task_02/historical_vs_repaired_comparison.csv",
    "baseline_metrics": project_root / "exp/revrun_20260514_224925_r01_task_02/baseline_metrics.csv",
    "counterfactual_axis_separation": project_root / "exp/revrun_20260514_224925_r01_task_02/counterfactual_axis_separation.csv",
    "paired_case_differences": project_root / "exp/revrun_20260514_224925_r01_task_02/paired_case_differences.csv",
    "two_axis_vs_scalar_metrics": project_root / "exp/revrun_20260514_224925_r01_task_02/two_axis_vs_scalar_metrics.csv",
}

SCORE_LABELS = {
    "artifact_completeness": "Artifact completeness",
    "two_axis_readiness": "Two-axis readiness",
    "scalar_readiness": "Scalar readiness",
    "provenance_completeness": "Provenance completeness",
}

SCORE_ORDER = [
    "artifact_completeness",
    "two_axis_readiness",
    "scalar_readiness",
    "provenance_completeness",
]

COLORS = {
    "blue": "#2F6690",
    "light_blue": "#7FB3D5",
    "green": "#3A7D44",
    "light_green": "#8CC084",
    "orange": "#D17B0F",
    "light_orange": "#F1B35E",
    "gray": "#666666",
    "light_gray": "#D9D9D9",
    "dark": "#1F1F1F",
    "red": "#B23A48",
}


def configure_style() -> None:
    mpl.rcParams.update(
        {
            "figure.dpi": 150,
            "savefig.dpi": 300,
            "savefig.facecolor": "white",
            "font.family": "serif",
            "font.serif": ["Times New Roman", "Times", "DejaVu Serif", "Liberation Serif"],
            "axes.linewidth": 0.8,
            "axes.edgecolor": "#333333",
            "axes.labelsize": 10.5,
            "axes.titlesize": 11.5,
            "axes.titleweight": "semibold",
            "axes.titlepad": 8.0,
            "xtick.labelsize": 9.5,
            "ytick.labelsize": 9.5,
            "xtick.major.width": 0.8,
            "ytick.major.width": 0.8,
            "grid.linewidth": 0.6,
            "grid.color": "#D9D9D9",
            "legend.frameon": False,
            "legend.fontsize": 9.0,
            "lines.linewidth": 1.5,
            "lines.markersize": 6.0,
        }
    )


def load_json(path: Path):
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_csv_rows(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def choose_field(available: list[str], *candidates: str) -> str | None:
    for candidate in candidates:
        if candidate in available:
            return candidate
    return None


def parse_float(value, default: float | None = None) -> float | None:
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return default
    try:
        return float(text)
    except ValueError:
        return default


def parse_int(value, default: int | None = None) -> int | None:
    number = parse_float(value, None)
    if number is None:
        return default
    return int(round(number))


def parse_bool(value, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    text = str(value).strip().lower()
    if text in {"true", "1", "yes", "y"}:
        return True
    if text in {"false", "0", "no", "n"}:
        return False
    return default


def titleize_label(text: str) -> str:
    return text.replace("_", " ").replace("-", " ").strip().title()


def compact_label(text: str, width: int = 24) -> str:
    clean = text.replace("_", " ").replace("-", " ")
    wrapped = textwrap.wrap(clean, width=width)
    return "\n".join(wrapped) if wrapped else clean


def add_panel_label(ax, label: str) -> None:
    ax.text(
        0.01,
        0.99,
        label,
        transform=ax.transAxes,
        ha="left",
        va="top",
        fontsize=12.5,
        fontweight="bold",
        color=COLORS["dark"],
        bbox={
            "boxstyle": "round,pad=0.18",
            "facecolor": "white",
            "edgecolor": "none",
            "alpha": 0.92,
        },
        zorder=10,
    )


def finalize_figure(fig, output_path: Path) -> None:
    fig.set_constrained_layout_pads(w_pad=0.08, h_pad=0.08, wspace=0.06, hspace=0.08)
    fig.savefig(output_path, dpi=300, facecolor="white")
    plt.close(fig)


def safe_table_by_id(final_tables: dict, table_id: str):
    for table in final_tables.get("tables", []):
        if table.get("table_id") == table_id:
            return table
    return None


def build_baseline_summary_rows(final_tables: dict, uncertainty_summary: dict) -> list[dict]:
    baseline_table = safe_table_by_id(final_tables, "table_baseline_summary")
    if baseline_table and isinstance(baseline_table.get("rows"), list):
        return baseline_table["rows"]

    rows = []
    settings = uncertainty_summary.get("settings", {})
    for setting_name, setting_payload in settings.items():
        metrics = setting_payload.get("metrics", {})
        n_cases = setting_payload.get("n_cases")
        label_counts = setting_payload.get("label_counts", {})
        n_positive = label_counts.get("verified_replay", 0) + label_counts.get("verified", 0)
        n_negative = max((n_cases or 0) - n_positive, 0)
        for score_name, metric_payload in metrics.items():
            interval = metric_payload.get("auc_interval", {}).get("ci", [None, None])
            rows.append(
                {
                    "setting": setting_name,
                    "score_name": score_name,
                    "score_label": SCORE_LABELS.get(score_name, titleize_label(score_name)),
                    "n_cases": n_cases,
                    "n_positive": n_positive,
                    "n_negative": n_negative,
                    "descriptive_only": setting_payload.get("interpretation") == "descriptive_only",
                    "auc_effective": metric_payload.get("auc_effective"),
                    "auc_ci_low": interval[0],
                    "auc_ci_high": interval[1],
                    "rank_separation_probability": metric_payload.get("rank_separation_probability"),
                }
            )
    return rows


def build_historical_repaired_rows(final_tables: dict, historical_vs_repaired_rows: list[dict]) -> list[dict]:
    comparison_table = safe_table_by_id(final_tables, "table_historical_vs_repaired")
    if comparison_table and isinstance(comparison_table.get("rows"), list):
        return comparison_table["rows"]
    return historical_vs_repaired_rows


def summarize_case_rows(case_rows: list[dict]) -> dict:
    if not case_rows:
        return {
            "case_id_field": None,
            "missing_field": None,
            "label_field": None,
            "match_field": None,
        }
    available = list(case_rows[0].keys())
    return {
        "case_id_field": choose_field(available, "stable_case_id_display", "stable_case_key", "incident_name", "case_id"),
        "missing_field": choose_field(available, "missing_component_count", "n_missing_flags_present"),
        "label_field": choose_field(available, "repaired_label", "claim_support_status", "original_label"),
        "match_field": choose_field(available, "match_status", "join_status"),
        "join_failure_field": choose_field(available, "has_join_failure"),
        "contradiction_field": choose_field(available, "stable_id_mismatch_across_joins"),
        "flags_field": choose_field(available, "missing_flags_present"),
    }


def make_quality_figure(
    baseline_rows: list[dict],
    comparison_rows: list[dict],
    results_task3: dict,
    output_path: Path,
) -> None:
    fig, axes = plt.subplots(
        1,
        2,
        figsize=(14.4, 8.2),
        constrained_layout=True,
        gridspec_kw={"width_ratios": [1.55, 1.0]},
    )
    ax_auc, ax_delta = axes

    rows_by_score_setting = {}
    for row in baseline_rows:
        score_name = row.get("score_name")
        setting = row.get("setting")
        if score_name and setting:
            rows_by_score_setting[(score_name, setting)] = row

    y_positions = list(range(len(SCORE_ORDER)))
    offsets = {"historical": 0.15, "repaired": -0.15}
    setting_colors = {"historical": COLORS["blue"], "repaired": COLORS["green"]}

    ax_auc.axvline(0.5, color=COLORS["light_gray"], linestyle="--", linewidth=1.0, zorder=0)
    for idx, score_name in enumerate(SCORE_ORDER):
        base_y = y_positions[idx]
        for setting in ["historical", "repaired"]:
            row = rows_by_score_setting.get((score_name, setting))
            if not row:
                continue
            auc = parse_float(row.get("auc_effective"))
            ci_low = parse_float(row.get("auc_ci_low"), auc)
            ci_high = parse_float(row.get("auc_ci_high"), auc)
            if auc is None:
                continue
            lower_err = max(auc - (ci_low if ci_low is not None else auc), 0.0)
            upper_err = max((ci_high if ci_high is not None else auc) - auc, 0.0)
            y = base_y + offsets[setting]
            ax_auc.errorbar(
                auc,
                y,
                xerr=[[lower_err], [upper_err]],
                fmt="o",
                color=setting_colors[setting],
                ecolor=setting_colors[setting],
                elinewidth=1.3,
                capsize=3.0,
                markeredgecolor="white",
                markeredgewidth=0.8,
                zorder=3,
            )
            text_x = min(auc + 0.03, 0.97)
            text_ha = "left" if text_x < 0.97 else "right"
            ax_auc.text(
                text_x,
                y,
                f"{auc:.3f}",
                va="center",
                ha=text_ha,
                fontsize=8.4,
                color=setting_colors[setting],
            )

    ax_auc.set_xlim(0.0, 1.02)
    ax_auc.set_ylim(-0.6, len(SCORE_ORDER) - 0.4)
    ax_auc.set_yticks(y_positions)
    ax_auc.set_yticklabels([SCORE_LABELS.get(score, titleize_label(score)) for score in SCORE_ORDER])
    ax_auc.invert_yaxis()
    ax_auc.set_xlabel("Effective AUC")
    ax_auc.set_title("Benchmark ordering under historical and repaired labels")
    ax_auc.grid(axis="x", alpha=0.85)
    ax_auc.grid(axis="y", visible=False)
    ax_auc.margins(y=0.12)

    legend_handles = [
        Line2D([0], [0], marker="o", color=COLORS["blue"], label="Historical labels", linestyle="None"),
        Line2D([0], [0], marker="o", color=COLORS["green"], label="Repaired labels", linestyle="None"),
    ]
    ax_auc.legend(handles=legend_handles, loc="lower right")

    deltas = []
    for score_name in SCORE_ORDER:
        row = None
        for candidate in comparison_rows:
            if candidate.get("score_name") == score_name:
                row = candidate
                break
        if row:
            deltas.append(
                {
                    "score_name": score_name,
                    "delta": parse_float(row.get("delta_auc_repaired_minus_historical"), 0.0) or 0.0,
                }
            )

    ax_delta.axvline(0.0, color=COLORS["gray"], linewidth=1.0)
    delta_values = [entry["delta"] for entry in deltas]
    delta_labels = [SCORE_LABELS.get(entry["score_name"], titleize_label(entry["score_name"])) for entry in deltas]
    delta_y = list(range(len(deltas)))
    bars = ax_delta.barh(
        delta_y,
        delta_values,
        color=COLORS["orange"],
        edgecolor="white",
        linewidth=0.8,
        height=0.58,
    )
    ax_delta.set_yticks(delta_y)
    ax_delta.set_yticklabels([compact_label(label, width=22) for label in delta_labels])
    ax_delta.invert_yaxis()
    span = max([abs(v) for v in delta_values] + [0.03])
    ax_delta.set_xlim(-span * 1.25, span * 1.45)
    ax_delta.set_xlabel("Repaired minus historical AUC")
    ax_delta.set_title("AUC change after provenance repair")
    ax_delta.grid(axis="x", alpha=0.85)
    ax_delta.grid(axis="y", visible=False)
    ax_delta.margins(y=0.12)

    for bar, delta in zip(bars, delta_values):
        x = bar.get_width()
        ax_delta.text(
            x + (0.002 if x >= 0 else -0.002),
            bar.get_y() + bar.get_height() / 2.0,
            f"{delta:+.4f}",
            va="center",
            ha="left" if x >= 0 else "right",
            fontsize=8.5,
            color=COLORS["dark"],
        )

    key_metrics = results_task3.get("key_metrics", {})
    best_auc_rows = key_metrics.get("best_auc_rows", [])
    top_row = best_auc_rows[0] if best_auc_rows else {}
    top_score = SCORE_LABELS.get(top_row.get("score_name", ""), titleize_label(top_row.get("score_name", "")))
    top_auc = parse_float(top_row.get("auc_effective"), 0.0) or 0.0
    baseline_rows_n = parse_int(key_metrics.get("baseline_rows"), 0) or 0
    ax_delta.text(
        0.03,
        0.03,
        f"Best descriptive row: {top_score}, {top_row.get('setting', 'repaired')} labels, AUC {top_auc:.4f}. "
        f"All {baseline_rows_n} rows remain descriptive-only.",
        transform=ax_delta.transAxes,
        ha="left",
        va="bottom",
        fontsize=8.2,
        color=COLORS["gray"],
        bbox={
            "boxstyle": "round,pad=0.24",
            "facecolor": "white",
            "edgecolor": COLORS["light_gray"],
            "alpha": 0.94,
        },
    )

    add_panel_label(ax_auc, "A")
    add_panel_label(ax_delta, "B")
    finalize_figure(fig, output_path)


def make_mechanism_diagnostics_figure(
    final_tables: dict,
    case_rows: list[dict],
    claim_boundary: dict,
    baseline_metrics_rows: list[dict],
    counterfactual_rows: list[dict],
    paired_case_rows: list[dict],
    output_path: Path,
) -> None:
    fig, axes = plt.subplots(
        2,
        2,
        figsize=(14.6, 10.8),
        constrained_layout=True,
        gridspec_kw={"width_ratios": [1.25, 1.0], "height_ratios": [1.0, 1.0]},
    )
    ax_missing, ax_labels, ax_occupancy, ax_counterfactual = axes.flat

    case_schema = summarize_case_rows(case_rows)
    case_id_field = case_schema["case_id_field"]
    missing_field = case_schema["missing_field"]
    label_field = case_schema["label_field"]
    join_failure_field = case_schema["join_failure_field"]
    contradiction_field = case_schema["contradiction_field"]

    ranked_cases = []
    for row in case_rows:
        case_id = str(row.get(case_id_field, "")).strip() if case_id_field else ""
        missing_count = parse_int(row.get(missing_field), 0) if missing_field else 0
        ranked_cases.append(
            {
                "case_id": case_id or str(row.get("incident_name", "case")).strip(),
                "missing_count": missing_count or 0,
                "join_failure": parse_bool(row.get(join_failure_field), False) if join_failure_field else False,
                "contradiction": parse_bool(row.get(contradiction_field), False) if contradiction_field else False,
            }
        )
    ranked_cases.sort(key=lambda item: (-item["missing_count"], item["case_id"]))

    y_positions = list(range(len(ranked_cases)))
    labels = [compact_label(item["case_id"], width=24) for item in ranked_cases]
    counts = [item["missing_count"] for item in ranked_cases]
    ax_missing.barh(
        y_positions,
        counts,
        color=COLORS["blue"],
        alpha=0.88,
        edgecolor="white",
        linewidth=0.6,
    )
    for idx, item in enumerate(ranked_cases):
        x = item["missing_count"]
        if item["join_failure"]:
            ax_missing.scatter(x + 0.18, idx, marker="o", s=28, color=COLORS["orange"], zorder=4)
        if item["contradiction"]:
            ax_missing.scatter(x + 0.48, idx, marker="x", s=36, color=COLORS["red"], linewidths=1.2, zorder=4)
    ax_missing.set_yticks(y_positions)
    ax_missing.set_yticklabels(labels, fontsize=7.5)
    ax_missing.invert_yaxis()
    ax_missing.set_xlabel("Missing evidence components")
    ax_missing.set_title("Ranked residual missingness by repaired case")
    ax_missing.grid(axis="x", alpha=0.85)
    ax_missing.grid(axis="y", visible=False)
    ax_missing.margins(y=0.02)
    missing_handles = [
        Line2D([0], [0], marker="o", color=COLORS["orange"], linestyle="None", label="Join failure"),
        Line2D([0], [0], marker="x", color=COLORS["red"], linestyle="None", label="Contradictory match"),
    ]
    ax_missing.legend(handles=missing_handles, loc="lower right", fontsize=8.3)

    repaired_label_counts = None
    aggregate_table = safe_table_by_id(final_tables, "table_provenance_aggregate")
    if aggregate_table:
        repaired_label_counts = (
            aggregate_table.get("rows", {}).get("repaired_label_counts")
            if isinstance(aggregate_table.get("rows"), dict)
            else None
        )
    if not repaired_label_counts:
        repaired_label_counts = Counter(
            str(row.get(label_field, "")).strip()
            for row in case_rows
            if label_field and str(row.get(label_field, "")).strip()
        )

    label_items = sorted(
        repaired_label_counts.items(),
        key=lambda item: (-int(item[1]), str(item[0])),
    )
    label_names = [compact_label(titleize_label(name), width=22) for name, _ in label_items]
    label_counts = [int(count) for _, count in label_items]
    bars = ax_labels.barh(
        list(range(len(label_items))),
        label_counts,
        color=COLORS["green"],
        alpha=0.88,
        edgecolor="white",
        linewidth=0.6,
    )
    for bar, count in zip(bars, label_counts):
        ax_labels.text(
            bar.get_width() + 0.08,
            bar.get_y() + bar.get_height() / 2.0,
            str(count),
            va="center",
            ha="left",
            fontsize=8.4,
            color=COLORS["dark"],
        )
    ax_labels.set_yticks(list(range(len(label_items))))
    ax_labels.set_yticklabels(label_names, fontsize=8.0)
    ax_labels.invert_yaxis()
    ax_labels.set_xlabel("Case count")
    ax_labels.set_title("Repaired replay-state distribution")
    ax_labels.grid(axis="x", alpha=0.85)
    ax_labels.grid(axis="y", visible=False)
    ax_labels.margins(y=0.04)

    occupancy_available_fields = list(paired_case_rows[0].keys()) if paired_case_rows else []
    x_field = choose_field(occupancy_available_fields, "implementation_score", "scalar_score")
    y_field = choose_field(occupancy_available_fields, "executability_score", "two_axis_sum")
    x_label = "Implementation score" if x_field == "implementation_score" else titleize_label(x_field or "x")
    y_label = "Executability score" if y_field == "executability_score" else titleize_label(y_field or "y")

    occupancy_counts = defaultdict(int)
    for row in paired_case_rows:
        x_val = parse_float(row.get(x_field)) if x_field else None
        y_val = parse_float(row.get(y_field)) if y_field else None
        if x_val is None or y_val is None:
            continue
        occupancy_counts[(x_val, y_val)] += 1

    two_axis_metrics = {}
    for row in baseline_metrics_rows:
        representation = str(row.get("representation", "")).strip()
        two_axis_metrics[representation] = row
    two_axis_pair_metrics = two_axis_metrics.get("two_axis_pair", {})

    if occupancy_counts:
        xs = [key[0] for key in occupancy_counts]
        ys = [key[1] for key in occupancy_counts]
        sizes = [180 + 48 * occupancy_counts[key] for key in occupancy_counts]
        ax_occupancy.scatter(
            xs,
            ys,
            s=sizes,
            color=COLORS["light_blue"],
            edgecolor=COLORS["blue"],
            linewidth=1.2,
            alpha=0.9,
        )
        for (x_val, y_val), count in occupancy_counts.items():
            ax_occupancy.text(
                x_val,
                y_val,
                f"n={count}",
                ha="center",
                va="center",
                fontsize=8.6,
                color=COLORS["dark"],
                fontweight="semibold",
            )
    ax_occupancy.axvline(0.5, color=COLORS["light_gray"], linestyle="--", linewidth=1.0)
    ax_occupancy.axhline(0.5, color=COLORS["light_gray"], linestyle="--", linewidth=1.0)
    ax_occupancy.set_xlim(0.0, 1.05)
    ax_occupancy.set_ylim(0.0, 1.05)
    ax_occupancy.set_aspect("equal", adjustable="box")
    ax_occupancy.set_xlabel(x_label)
    ax_occupancy.set_ylabel(y_label)
    ax_occupancy.set_title("Benchmark occupancy in the two-axis space")
    ax_occupancy.grid(alpha=0.7)

    n_unique_values = parse_int(two_axis_pair_metrics.get("n_unique_values"), 0) or 0
    entropy_bits = parse_float(two_axis_pair_metrics.get("partition_entropy_bits"), 0.0) or 0.0
    most_common_count = parse_int(two_axis_pair_metrics.get("most_common_count"), 0) or 0
    n_cases = parse_int(two_axis_pair_metrics.get("n_cases"), len(paired_case_rows)) or len(paired_case_rows)
    occupancy_note = (
        f"Unique pairs: {n_unique_values}\n"
        f"Partition entropy: {entropy_bits:.2f} bits\n"
        f"Most common cell: {most_common_count}/{n_cases} cases"
    )
    ax_occupancy.text(
        0.03,
        0.97,
        occupancy_note,
        transform=ax_occupancy.transAxes,
        ha="left",
        va="top",
        fontsize=8.4,
        bbox={
            "boxstyle": "round,pad=0.25",
            "facecolor": "white",
            "edgecolor": COLORS["light_gray"],
            "alpha": 0.95,
        },
    )

    paired_counterfactual_rows = [
        row for row in counterfactual_rows if str(row.get("analysis_type", "")).strip() == "paired_counterfactual_delta"
    ]
    if paired_counterfactual_rows:
        names = [
            compact_label(titleize_label(str(row.get("manipulation", "scenario"))), width=16)
            for row in paired_counterfactual_rows
        ]
        impl_values = [parse_float(row.get("implementation_delta"), 0.0) or 0.0 for row in paired_counterfactual_rows]
        exec_values = [parse_float(row.get("executability_delta"), 0.0) or 0.0 for row in paired_counterfactual_rows]
        x_positions = list(range(len(paired_counterfactual_rows)))
        width = 0.34

        bars_impl = ax_counterfactual.bar(
            [x - width / 2 for x in x_positions],
            impl_values,
            width=width,
            color=COLORS["green"],
            edgecolor="white",
            linewidth=0.7,
            label="Implementation delta",
        )
        bars_exec = ax_counterfactual.bar(
            [x + width / 2 for x in x_positions],
            exec_values,
            width=width,
            color=COLORS["orange"],
            edgecolor="white",
            linewidth=0.7,
            label="Executability delta",
        )
        ax_counterfactual.axhline(0.0, color=COLORS["gray"], linewidth=1.0)
        ax_counterfactual.set_xticks(x_positions)
        ax_counterfactual.set_xticklabels(names)
        ax_counterfactual.set_ylabel("Counterfactual score change")
        ax_counterfactual.set_title("Counterfactual axis-separation checks")
        ax_counterfactual.grid(axis="y", alpha=0.85)
        ax_counterfactual.grid(axis="x", visible=False)
        ax_counterfactual.legend(loc="upper left")

        for row, x in zip(paired_counterfactual_rows, x_positions):
            direction_ok = parse_bool(row.get("passes_direction_test"), False)
            signal = str(row.get("independent_axis_signal", "")).strip()
            ymax = max(
                parse_float(row.get("implementation_delta"), 0.0) or 0.0,
                parse_float(row.get("executability_delta"), 0.0) or 0.0,
            )
            ax_counterfactual.text(
                x,
                ymax + 0.035,
                "pass" if direction_ok else "fail",
                ha="center",
                va="bottom",
                fontsize=8.2,
                color=COLORS["green"] if direction_ok else COLORS["red"],
                fontweight="semibold",
            )
            if signal:
                ax_counterfactual.text(
                    x,
                    -0.07,
                    compact_label(signal, width=14),
                    ha="center",
                    va="top",
                    fontsize=7.4,
                    color=COLORS["gray"],
                )
        max_abs = max([abs(v) for v in impl_values + exec_values] + [0.25])
        ax_counterfactual.set_ylim(-0.12, max_abs * 1.38)

        for bars_group in [bars_impl, bars_exec]:
            for bar in bars_group:
                val = bar.get_height()
                ax_counterfactual.text(
                    bar.get_x() + bar.get_width() / 2.0,
                    val + 0.01,
                    f"{val:.2f}",
                    ha="center",
                    va="bottom",
                    fontsize=7.8,
                    color=COLORS["dark"],
                )
    else:
        residual_rows = claim_boundary.get("residual_uncertainty", [])
        names = [compact_label(titleize_label(str(row.get("uncertainty_source", ""))), width=16) for row in residual_rows]
        counts = [parse_int(row.get("count"), 0) or 0 for row in residual_rows]
        bars = ax_counterfactual.bar(
            range(len(counts)),
            counts,
            color=COLORS["light_orange"],
            edgecolor="white",
            linewidth=0.7,
        )
        for bar, count in zip(bars, counts):
            ax_counterfactual.text(
                bar.get_x() + bar.get_width() / 2.0,
                bar.get_height() + 0.08,
                str(count),
                ha="center",
                va="bottom",
                fontsize=7.8,
                color=COLORS["dark"],
            )
        ax_counterfactual.set_xticks(range(len(counts)))
        ax_counterfactual.set_xticklabels(names)
        ax_counterfactual.set_ylabel("Count")
        ax_counterfactual.set_title("Residual uncertainty factors")
        ax_counterfactual.grid(axis="y", alpha=0.85)
        ax_counterfactual.grid(axis="x", visible=False)
        ax_counterfactual.margins(x=0.06)

    add_panel_label(ax_missing, "A")
    add_panel_label(ax_labels, "B")
    add_panel_label(ax_occupancy, "C")
    add_panel_label(ax_counterfactual, "D")
    finalize_figure(fig, output_path)


def main() -> None:
    configure_style()
    figures_dir.mkdir(parents=True, exist_ok=True)

    final_tables = load_json(ARTIFACT_PATHS["final_remediation_tables"])
    claim_boundary = load_json(ARTIFACT_PATHS["claim_boundary_summary"])
    results_task3 = load_json(ARTIFACT_PATHS["results_task3"])
    uncertainty_summary = load_json(ARTIFACT_PATHS["uncertainty_summary"])

    paper_rows = load_csv_rows(ARTIFACT_PATHS["paper_remediation_summary"])
    historical_vs_repaired_rows = load_csv_rows(ARTIFACT_PATHS["historical_vs_repaired"])
    baseline_metrics_rows = load_csv_rows(ARTIFACT_PATHS["baseline_metrics"])
    counterfactual_rows = load_csv_rows(ARTIFACT_PATHS["counterfactual_axis_separation"])
    paired_case_rows = load_csv_rows(ARTIFACT_PATHS["paired_case_differences"])

    case_rows = [row for row in paper_rows if str(row.get("record_type", "")).strip() == "case"]
    baseline_summary_rows = build_baseline_summary_rows(final_tables, uncertainty_summary)
    comparison_rows = build_historical_repaired_rows(final_tables, historical_vs_repaired_rows)

    make_quality_figure(
        baseline_rows=baseline_summary_rows,
        comparison_rows=comparison_rows,
        results_task3=results_task3,
        output_path=figures_dir / "quality_by_task.png",
    )

    make_mechanism_diagnostics_figure(
        final_tables=final_tables,
        case_rows=case_rows,
        claim_boundary=claim_boundary,
        baseline_metrics_rows=baseline_metrics_rows,
        counterfactual_rows=counterfactual_rows,
        paired_case_rows=paired_case_rows,
        output_path=figures_dir / "mechanism_diagnostics.png",
    )


if __name__ == "__main__":
    main()