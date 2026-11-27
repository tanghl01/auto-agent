from __future__ import annotations

import csv
import json
import math
import textwrap
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import rcParams
from matplotlib.colors import Normalize
from matplotlib.ticker import PercentFormatter


def configure_style() -> None:
    rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["DejaVu Serif", "Times New Roman", "Times", "STIXGeneral"],
            "mathtext.fontset": "stix",
            "axes.titlesize": 12,
            "axes.labelsize": 11,
            "xtick.labelsize": 10,
            "ytick.labelsize": 10,
            "legend.fontsize": 9,
            "axes.linewidth": 0.8,
            "lines.linewidth": 1.8,
            "patch.linewidth": 0.8,
            "grid.linewidth": 0.6,
            "grid.alpha": 0.22,
            "axes.grid": False,
            "savefig.dpi": 300,
            "figure.dpi": 120,
        }
    )


def load_json(path: Path):
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_csv_rows(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def first_present(columns: list[str], candidates: list[str]) -> str | None:
    for candidate in candidates:
        if candidate in columns:
            return candidate
    return None


def require_columns(rows: list[dict], required: list[str], name: str) -> None:
    if not rows:
        raise ValueError(f"{name} is empty")
    columns = list(rows[0].keys())
    missing = [column for column in required if column not in columns]
    if missing:
        raise ValueError(f"{name} is missing required columns: {missing}")


def safe_float(value, default: float = math.nan) -> float:
    if value is None:
        return default
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return default
    try:
        return float(text)
    except ValueError:
        return default


def safe_int(value, default: int = 0) -> int:
    parsed = safe_float(value, default=math.nan)
    if math.isnan(parsed):
        return default
    return int(round(parsed))


def nested_get(mapping: dict, path: list[str], default=None):
    current = mapping
    for key in path:
        if not isinstance(current, dict) or key not in current:
            return default
        current = current[key]
    return current


def wrap_label(text: str, width: int = 18) -> str:
    return textwrap.fill(str(text), width=width)


def titleize_token(text: str) -> str:
    return str(text).replace("_", " ").replace("-", " ").title()


def compact_rule_label(rule_id: str, family: str | None = None) -> str:
    rid = str(rule_id).replace("_", " ")
    if not family:
        return rid
    family_text = titleize_token(family)
    if len(family_text) > 32:
        family_text = wrap_label(family_text, width=18)
    return f"{rid}\n{family_text}"


def annotate_bars(ax, bars, formatter, pad_fraction: float = 0.02, fontsize: int = 9) -> None:
    y_top = ax.get_ylim()[1]
    pad = y_top * pad_fraction
    for bar in bars:
        height = bar.get_height()
        if height is None or (isinstance(height, float) and math.isnan(height)):
            continue
        ax.text(
            bar.get_x() + bar.get_width() / 2.0,
            height + pad,
            formatter(height),
            ha="center",
            va="bottom",
            fontsize=fontsize,
        )


def metric_lookup(table_rows: list[dict]) -> dict[str, dict]:
    lookup = {}
    for row in table_rows:
        metric = str(row.get("metric", "")).strip()
        if metric:
            lookup[metric] = row
    return lookup


def build_quality_figure(
    out_path: Path,
    results: dict,
    final_metrics: dict,
    table1_rows: list[dict],
) -> None:
    require_columns(table1_rows, ["metric", "rate", "value"], "exp/task_06/table_1_raw_vs_filtered.csv")

    primary = nested_get(results, ["primary_result"], {})
    alert_reduction = nested_get(final_metrics, ["alert_reduction"], {})
    sharpness = nested_get(final_metrics, ["sharpness"], {})
    table1 = metric_lookup(table1_rows)

    raw_alerts = safe_int(
        primary.get("raw_alert_count", alert_reduction.get("raw_alert_count", nested_get(table1, ["raw_alerts", "value"], 0)))
    )
    removed = safe_int(
        primary.get(
            "boundary_removed_count",
            alert_reduction.get("boundary_removed_count", nested_get(table1, ["boundary_removed", "value"], 0)),
        )
    )
    retained = safe_int(
        primary.get(
            "boundary_retained_count",
            alert_reduction.get("boundary_retained_count", nested_get(table1, ["boundary_retained", "value"], 0)),
        )
    )
    file_function_groups = safe_int(
        primary.get(
            "file_function_grouped_count",
            alert_reduction.get("file_function_grouped_count", nested_get(table1, ["file_function_groups", "value"], 0)),
        )
    )
    category_groups = safe_int(
        primary.get(
            "category_grouped_count",
            alert_reduction.get("category_grouped_count", nested_get(table1, ["category_groups", "value"], 0)),
        )
    )
    reduction_rate = safe_float(
        primary.get(
            "boundary_reduction_rate",
            alert_reduction.get("boundary_reduction_rate", nested_get(table1, ["boundary_removed", "rate"], math.nan)),
        )
    )

    control_rows = [
        ("Scanner-native", safe_float(sharpness.get("scanner_native_reduction_rate"))),
        ("File-function", safe_float(sharpness.get("file_function_reduction_rate"))),
        ("Boundary rules", safe_float(sharpness.get("boundary_filter_reduction_rate"))),
        ("Category-only", safe_float(sharpness.get("category_only_reduction_rate"))),
    ]
    control_rows = [(label, value) for label, value in control_rows if not math.isnan(value)]

    fig, axes = plt.subplots(
        1,
        3,
        figsize=(18.5, 7.4),
        constrained_layout=True,
        gridspec_kw={"width_ratios": [1.0, 1.05, 1.0]},
    )
    ax0, ax1, ax2 = axes

    palette = {
        "blue": "#4C78A8",
        "green": "#59A14F",
        "orange": "#F28E2B",
        "teal": "#76B7B2",
        "gold": "#E0AC2B",
    }

    x0 = [0, 1]
    ax0.bar([x0[0]], [raw_alerts], color=palette["blue"], edgecolor="black", linewidth=0.6, width=0.56, label="Raw alerts")
    ax0.bar([x0[1]], [removed], color=palette["orange"], edgecolor="black", linewidth=0.6, width=0.56, label="Removed")
    ax0.bar(
        [x0[1]],
        [retained],
        bottom=[removed],
        color=palette["green"],
        edgecolor="black",
        linewidth=0.6,
        width=0.56,
        label="Retained",
    )
    ax0.set_xticks(x0)
    ax0.set_xticklabels(["Raw inventory", "Boundary outcome"])
    ax0.set_ylabel("Alert count")
    ax0.set_title("Boundary triage outcome")
    ax0.grid(axis="y")
    ax0.set_ylim(0, max(raw_alerts, removed + retained, 1) * 1.18)
    ax0.text(x0[0], raw_alerts + raw_alerts * 0.03, f"{raw_alerts}", ha="center", va="bottom", fontsize=9)
    ax0.text(x0[1], removed * 0.5, f"removed\n{removed}", ha="center", va="center", fontsize=9)
    ax0.text(x0[1], removed + retained * 0.5, f"retained\n{retained}", ha="center", va="center", fontsize=9)
    if not math.isnan(reduction_rate):
        ax0.text(
            0.98,
            0.96,
            f"Reduction rate = {reduction_rate:.1%}",
            transform=ax0.transAxes,
            ha="right",
            va="top",
            fontsize=9,
            bbox={"boxstyle": "round,pad=0.28", "facecolor": "white", "edgecolor": "#C7C7C7"},
        )
    ax0.legend(frameon=False, loc="upper left")

    evidence_labels = ["Raw alerts", "Boundary retained", "File-function groups", "Category groups"]
    evidence_values = [raw_alerts, retained, file_function_groups, category_groups]
    evidence_colors = [palette["blue"], palette["green"], palette["teal"], palette["gold"]]
    x1 = list(range(len(evidence_labels)))
    bars1 = ax1.bar(x1, evidence_values, color=evidence_colors, edgecolor="black", linewidth=0.6, width=0.66)
    ax1.set_xticks(x1)
    ax1.set_xticklabels([wrap_label(label, width=14) for label in evidence_labels])
    ax1.set_ylabel("Count")
    ax1.set_title("Compression across evidence units")
    ax1.grid(axis="y")
    ax1.set_ylim(0, max(evidence_values + [1]) * 1.2)
    annotate_bars(ax1, bars1, formatter=lambda v: f"{int(v)}")
    for idx, value in enumerate(evidence_values):
        if raw_alerts > 0:
            ax1.text(idx, value + max(evidence_values) * 0.09, f"{value / raw_alerts:.1%}", ha="center", va="bottom", fontsize=8.5, color="#444444")

    if control_rows:
        control_labels = [label for label, _ in control_rows]
        control_values = [value for _, value in control_rows]
        control_colors = [palette["blue"], palette["teal"], palette["green"], palette["orange"]][: len(control_rows)]
        x2 = list(range(len(control_labels)))
        bars2 = ax2.bar(x2, control_values, color=control_colors, edgecolor="black", linewidth=0.6, width=0.66)
        ax2.set_xticks(x2)
        ax2.set_xticklabels([wrap_label(label, width=12) for label in control_labels])
        ax2.set_ylabel("Reduction rate")
        ax2.set_title("Reduction under alternative controls")
        ax2.yaxis.set_major_formatter(PercentFormatter(1.0))
        ax2.set_ylim(0, 1.08)
        ax2.grid(axis="y")
        annotate_bars(ax2, bars2, formatter=lambda v: f"{v:.1%}", pad_fraction=0.025)
    else:
        ax2.text(0.5, 0.5, "No reduction-control metrics available", transform=ax2.transAxes, ha="center", va="center", fontsize=10)
        ax2.set_axis_off()

    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def build_rule_removal_panel(ax, table2_rows: list[dict], ablation: dict) -> None:
    rows = []
    if table2_rows:
        columns = list(table2_rows[0].keys())
        rule_col = first_present(columns, ["rule_id"])
        family_col = first_present(columns, ["family"])
        count_col = first_present(columns, ["unique_removed_count", "matched_count"])
        share_col = first_present(columns, ["marginal_share_of_all_removed"])
        if rule_col and count_col:
            for row in table2_rows:
                rows.append(
                    {
                        "rule_id": row.get(rule_col, ""),
                        "family": row.get(family_col, ""),
                        "count": safe_int(row.get(count_col, 0)),
                        "share": safe_float(row.get(share_col, math.nan)),
                    }
                )

    if not rows:
        for row in ablation.get("per_rule", []):
            rows.append(
                {
                    "rule_id": row.get("rule_id", ""),
                    "family": row.get("family", ""),
                    "count": safe_int(row.get("unique_removed_count", row.get("matched_count", 0))),
                    "share": safe_float(row.get("marginal_share_of_all_removed", math.nan)),
                }
            )

    rows = [row for row in rows if row["rule_id"]]
    rows.sort(key=lambda row: row["count"], reverse=True)

    if not rows:
        ax.text(0.5, 0.5, "No rule-level removals available", transform=ax.transAxes, ha="center", va="center", fontsize=10)
        ax.set_axis_off()
        return

    labels = [compact_rule_label(row["rule_id"], row["family"]) for row in rows]
    values = [row["count"] for row in rows]
    y_positions = list(range(len(labels)))

    ax.barh(y_positions, values, color="#4C78A8", edgecolor="black", linewidth=0.6)
    ax.set_yticks(y_positions)
    ax.set_yticklabels([wrap_label(label, width=18) for label in labels])
    ax.invert_yaxis()
    ax.set_xlabel("Unique removed alerts")
    ax.set_title("Rule-level removal concentration")
    ax.grid(axis="x")
    ax.set_xlim(0, max(values + [1]) * 1.22)

    for idx, row in enumerate(rows):
        annotation = f"{row['count']}"
        if not math.isnan(row["share"]):
            annotation = f"{row['count']} ({row['share']:.1%})"
        ax.text(values[idx] + max(values) * 0.02, idx, annotation, va="center", fontsize=8.5)


def build_cumulative_panel(ax, ablation: dict) -> None:
    cumulative_rows = ablation.get("cumulative", [])
    if not cumulative_rows:
        ax.text(0.5, 0.5, "No cumulative ablation metrics available", transform=ax.transAxes, ha="center", va="center", fontsize=10)
        ax.set_axis_off()
        return

    cumulative_rows = sorted(cumulative_rows, key=lambda row: safe_int(row.get("step", 0)))
    steps = [safe_int(row.get("step", idx + 1)) for idx, row in enumerate(cumulative_rows)]
    rule_labels = [str(row.get("rule_id", f"step_{idx + 1}")) for idx, row in enumerate(cumulative_rows)]
    incremental = [safe_int(row.get("incremental_removed_count", 0)) for row in cumulative_rows]
    cumulative_rate = [safe_float(row.get("cumulative_reduction_rate", math.nan)) for row in cumulative_rows]

    bars = ax.bar(steps, incremental, color="#F28E2B", edgecolor="black", linewidth=0.6, width=0.65, label="Incremental removed")
    ax.set_xlabel("Rule precedence step")
    ax.set_ylabel("Incremental removed alerts")
    ax.set_title("Cumulative reduction by rule order")
    ax.set_xticks(steps)
    ax.set_xticklabels(rule_labels, rotation=28, ha="right")
    ax.grid(axis="y")
    ax.set_ylim(0, max(incremental + [1]) * 1.22)

    ax2 = ax.twinx()
    ax2.plot(steps, cumulative_rate, color="#59A14F", marker="o", markersize=5.5, linewidth=1.8, label="Cumulative reduction rate")
    ax2.set_ylabel("Cumulative reduction rate")
    ax2.yaxis.set_major_formatter(PercentFormatter(1.0))
    ax2.set_ylim(0, 1.0)

    for bar, rate in zip(bars, cumulative_rate):
        if not math.isnan(rate):
            ax2.text(
                bar.get_x() + bar.get_width() / 2.0,
                min(rate + 0.04, 0.98),
                f"{rate:.1%}",
                ha="center",
                va="bottom",
                fontsize=8.2,
                color="#2F5D34",
            )

    handles_left, labels_left = ax.get_legend_handles_labels()
    handles_right, labels_right = ax2.get_legend_handles_labels()
    ax.legend(handles_left + handles_right, labels_left + labels_right, frameon=False, loc="upper left")


def build_retention_panel(ax, table3_rows: list[dict], final_metrics: dict) -> None:
    rows = table3_rows[:]
    if rows:
        columns = list(rows[0].keys())
        scope_col = first_present(columns, ["scope"])
        anchor_col = first_present(columns, ["anchor_count"])
        matched_col = first_present(columns, ["matched_count_including_ambiguous", "confident_match_count"])
        retained_col = first_present(
            columns,
            ["retained_possible_count_including_ambiguous", "retained_confident_count"],
        )
        if not (scope_col and anchor_col and matched_col and retained_col):
            rows = []

    if not rows:
        retention = nested_get(final_metrics, ["retention"], {})
        synthesized = []
        for scope_name, scope_metrics in retention.items():
            if isinstance(scope_metrics, dict):
                synthesized.append(
                    {
                        "scope": scope_name,
                        "anchor_count": nested_get(scope_metrics, ["anchor_count"], 0),
                        "matched_count_including_ambiguous": nested_get(scope_metrics, ["matched_count_including_ambiguous"], 0),
                        "retained_possible_count_including_ambiguous": nested_get(scope_metrics, ["retained_possible_count_including_ambiguous"], 0),
                    }
                )
        rows = synthesized
        scope_col = "scope"
        anchor_col = "anchor_count"
        matched_col = "matched_count_including_ambiguous"
        retained_col = "retained_possible_count_including_ambiguous"

    if not rows:
        ax.text(0.5, 0.5, "No retention diagnostics available", transform=ax.transAxes, ha="center", va="center", fontsize=10)
        ax.set_axis_off()
        return

    rows = sorted(rows, key=lambda row: str(row.get(scope_col, "")))
    scopes = [titleize_token(row.get(scope_col, "")) for row in rows]
    anchors = [safe_int(row.get(anchor_col, 0)) for row in rows]
    matched = [safe_int(row.get(matched_col, 0)) for row in rows]
    retained = [safe_int(row.get(retained_col, 0)) for row in rows]

    width = 0.22
    x_positions = list(range(len(scopes)))
    bars1 = ax.bar([x - width for x in x_positions], anchors, width=width, color="#4C78A8", edgecolor="black", linewidth=0.6, label="Anchors")
    bars2 = ax.bar(x_positions, matched, width=width, color="#F28E2B", edgecolor="black", linewidth=0.6, label="Matched incl. ambiguous")
    bars3 = ax.bar([x + width for x in x_positions], retained, width=width, color="#59A14F", edgecolor="black", linewidth=0.6, label="Retained possible")

    ax.set_xticks(x_positions)
    ax.set_xticklabels([wrap_label(scope, width=14) for scope in scopes])
    ax.set_ylabel("Count")
    ax.set_title("Retention scope diagnostics")
    ax.grid(axis="y")
    ax.set_ylim(0, max(anchors + matched + retained + [1]) * 1.22)
    ax.legend(frameon=False, loc="upper right")

    annotate_bars(ax, bars1, formatter=lambda v: f"{int(v)}", fontsize=8)
    annotate_bars(ax, bars2, formatter=lambda v: f"{int(v)}", fontsize=8)
    annotate_bars(ax, bars3, formatter=lambda v: f"{int(v)}", fontsize=8)


def build_heatmap_panel(ax, anchor_rows: list[dict]) -> None:
    if not anchor_rows:
        ax.text(0.5, 0.5, "No anchor mapping review available", transform=ax.transAxes, ha="center", va="center", fontsize=10)
        ax.set_axis_off()
        return

    columns = list(anchor_rows[0].keys())
    row_col = first_present(columns, ["mapping_status", "category", "severity"])
    col_col = first_present(columns, ["source_type", "protocol"])
    if not (row_col and col_col):
        ax.text(0.5, 0.5, "No heatmap-ready diagnostic columns available", transform=ax.transAxes, ha="center", va="center", fontsize=10)
        ax.set_axis_off()
        return

    counts = defaultdict(int)
    row_keys_seen = []
    col_keys_seen = []
    row_seen = set()
    col_seen = set()

    for row in anchor_rows:
        row_key = str(row.get(row_col, "")).strip()
        col_key = str(row.get(col_col, "")).strip()
        if not row_key or not col_key:
            continue
        counts[(row_key, col_key)] += 1
        if row_key not in row_seen:
            row_seen.add(row_key)
            row_keys_seen.append(row_key)
        if col_key not in col_seen:
            col_seen.add(col_key)
            col_keys_seen.append(col_key)

    if not counts:
        ax.text(0.5, 0.5, "No non-empty heatmap counts available", transform=ax.transAxes, ha="center", va="center", fontsize=10)
        ax.set_axis_off()
        return

    preferred_row_order = ["unmatched", "ambiguous", "plausible", "exact"]
    preferred_col_order = ["claim_summary", "manual_report"]
    remaining_rows = [key for key in row_keys_seen if key not in preferred_row_order]
    remaining_cols = [key for key in col_keys_seen if key not in preferred_col_order]
    row_labels = [key for key in preferred_row_order if key in row_seen] + remaining_rows
    col_labels = [key for key in preferred_col_order if key in col_seen] + remaining_cols

    matrix = []
    for row_label in row_labels:
        matrix.append([counts.get((row_label, col_label), 0) for col_label in col_labels])

    vmax = max(max(row) for row in matrix) if matrix else 1
    image = ax.imshow(matrix, cmap="Blues", norm=Normalize(vmin=0, vmax=max(vmax, 1)), aspect="equal")

    ax.set_xticks(list(range(len(col_labels))))
    ax.set_xticklabels([wrap_label(titleize_token(label), width=12) for label in col_labels])
    ax.set_yticks(list(range(len(row_labels))))
    ax.set_yticklabels([wrap_label(titleize_token(label), width=14) for label in row_labels])
    ax.set_title("Anchor mapping status by source")
    ax.set_xlabel(titleize_token(col_col))
    ax.set_ylabel(titleize_token(row_col))

    threshold = vmax / 2.0 if vmax else 0.0
    for i, row in enumerate(matrix):
        for j, value in enumerate(row):
            text_color = "white" if value > threshold else "black"
            ax.text(j, i, str(value), ha="center", va="center", fontsize=9, color=text_color)

    cbar = plt.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
    cbar.set_label("Anchor count")


def build_diagnostics_figure(
    out_path: Path,
    final_metrics: dict,
    table2_rows: list[dict],
    table3_rows: list[dict],
    ablation: dict,
    anchor_rows: list[dict],
) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(13.8, 10.2), constrained_layout=True)
    ax00, ax01, ax10, ax11 = axes.flatten()

    build_rule_removal_panel(ax00, table2_rows, ablation)
    build_cumulative_panel(ax01, ablation)
    build_retention_panel(ax10, table3_rows, final_metrics)
    build_heatmap_panel(ax11, anchor_rows)

    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    configure_style()

    paper_dir = Path(__file__).resolve().parent
    project_root = Path(__file__).resolve().parents[2]
    figures_dir = paper_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    results_path = project_root / "exp/task_06/results.json"
    final_metrics_path = project_root / "exp/task_06/final_metrics.json"
    table1_path = project_root / "exp/task_06/table_1_raw_vs_filtered.csv"
    table2_path = project_root / "exp/task_06/table_2_rule_library.csv"
    table3_path = project_root / "exp/task_06/table_3_retention.csv"
    ablation_path = project_root / "exp/task_05/ablation_metrics.json"
    anchor_review_path = project_root / "exp/task_05/anchor_mapping_review.csv"

    results = load_json(results_path)
    final_metrics = load_json(final_metrics_path)
    table1_rows = load_csv_rows(table1_path)
    table2_rows = load_csv_rows(table2_path)
    table3_rows = load_csv_rows(table3_path)
    ablation = load_json(ablation_path)
    anchor_rows = load_csv_rows(anchor_review_path)

    build_quality_figure(
        figures_dir / "quality_by_task.png",
        results=results,
        final_metrics=final_metrics,
        table1_rows=table1_rows,
    )
    build_diagnostics_figure(
        figures_dir / "mechanism_diagnostics.png",
        final_metrics=final_metrics,
        table2_rows=table2_rows,
        table3_rows=table3_rows,
        ablation=ablation,
        anchor_rows=anchor_rows,
    )


if __name__ == "__main__":
    main()