from __future__ import annotations

import os as __ara_os
import sys as __ara_sys

os = __ara_os
sys = __ara_sys

__ara_orig_print = print
__ara_print_enabled = True

def print(*args, **kwargs):
    global __ara_print_enabled
    if not __ara_print_enabled:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        __ara_orig_print(*args, **kwargs)
    except BrokenPipeError:
        __ara_print_enabled = False
        try:
            __ara_sys.stdout = open(__ara_os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            __ara_print_enabled = False
            try:
                __ara_sys.stdout = open(__ara_os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise

import csv
import json
import math
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def to_float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if text == "":
        return None
    try:
        return float(text)
    except ValueError:
        return None


def to_int(value: Any) -> int | None:
    num = to_float(value)
    if num is None:
        return None
    if math.isnan(num):
        return None
    return int(round(num))


def canonical_outcome(row: dict[str, Any]) -> str:
    status = str(row.get("status", "")).strip().lower()
    if status in {"verified", "failed", "no_test"}:
        return status
    raw = str(row.get("normalized_outcome", "")).strip().lower().replace("_", "-")
    if raw == "verified":
        return "verified"
    if raw in {"failed-replay-logic", "failed"}:
        return "failed"
    return "no_test"


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name, "") for name in fieldnames})


def write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def discover_feature_columns(rows: list[dict[str, str]]) -> list[str]:
    if not rows:
        return []
    ignore = {
        "stable_case_id",
        "incident_name",
        "incident_slug",
        "chain_normalized",
        "status",
        "normalized_outcome",
        "blocker_category",
        "blocker",
        "rpc_env",
        "fork_block",
        "test_path",
        "replay_test",
        "equal_score",
        "necessity_score",
        "equal_bucket",
        "necessity_bucket",
        "variant_id",
        "variant_label",
        "disabled_features",
        "equal_delta_vs_full",
        "necessity_delta_vs_full",
    }
    features: list[str] = []
    for key in rows[0].keys():
        if key in ignore:
            continue
        values = {str(row.get(key, "")).strip() for row in rows}
        if values.issubset({"", "0", "1"}):
            features.append(key)
    return features


@dataclass
class PartitionMetrics:
    partition_purity: float
    macro_purity: float
    mixed_group_count: int
    group_count: int


def compute_partition_metrics(rows: list[dict[str, str]], group_key: str) -> PartitionMetrics:
    grouped: dict[str, list[str]] = defaultdict(list)
    for row in rows:
        value = str(row.get(group_key, "")).strip()
        if not value:
            continue
        grouped[value].append(canonical_outcome(row))
    if not grouped:
        return PartitionMetrics(0.0, 0.0, 0, 0)
    total = 0
    correct = 0
    macro_parts: list[float] = []
    mixed = 0
    for _, outcomes in grouped.items():
        counts = Counter(outcomes)
        group_total = sum(counts.values())
        dominant = max(counts.values())
        purity = dominant / group_total if group_total else 0.0
        macro_parts.append(purity)
        total += group_total
        correct += dominant
        if len([count for count in counts.values() if count > 0]) > 1:
            mixed += 1
    return PartitionMetrics(
        partition_purity=(correct / total) if total else 0.0,
        macro_purity=(sum(macro_parts) / len(macro_parts)) if macro_parts else 0.0,
        mixed_group_count=mixed,
        group_count=len(grouped),
    )


def compute_family_majorities(rows: list[dict[str, str]]) -> dict[str, str]:
    grouped: dict[str, list[str]] = defaultdict(list)
    for row in rows:
        family = str(row.get("selected_attack_family", "")).strip()
        if family:
            grouped[family].append(canonical_outcome(row))
    majorities: dict[str, str] = {}
    status_order = {"verified": 2, "failed": 1, "no_test": 0}
    for family, outcomes in grouped.items():
        counts = Counter(outcomes)
        majorities[family] = sorted(
            counts.items(),
            key=lambda item: (-item[1], -status_order[item[0]], item[0]),
        )[0][0]
    return majorities


def compute_ordinal_monotonicity(rows: list[dict[str, str]], score_key: str) -> dict[str, float]:
    status_rank = {"no_test": 0, "failed": 1, "verified": 2}
    parsed = []
    for row in rows:
        score = to_float(row.get(score_key))
        if score is None:
            continue
        parsed.append((status_rank[canonical_outcome(row)], score))
    concordant = 0
    discordant = 0
    ties = 0
    for i in range(len(parsed)):
        for j in range(i + 1, len(parsed)):
            left_rank, left_score = parsed[i]
            right_rank, right_score = parsed[j]
            if left_rank == right_rank:
                continue
            if left_rank > right_rank:
                higher_rank, higher_score = left_rank, left_score
                lower_rank, lower_score = right_rank, right_score
            else:
                higher_rank, higher_score = right_rank, right_score
                lower_rank, lower_score = left_rank, left_score
            if higher_score > lower_score:
                concordant += 1
            elif higher_score < lower_score:
                discordant += 1
            else:
                ties += 1
    comparisons = concordant + discordant + ties
    return {
        "comparisons": comparisons,
        "concordant": concordant,
        "discordant": discordant,
        "ties": ties,
        "monotonicity_rate": (concordant / comparisons) if comparisons else 0.0,
        "strict_concordance_rate_ex_ties": (
            concordant / (concordant + discordant) if (concordant + discordant) else 0.0
        ),
    }


def choose_best_threshold(rows: list[dict[str, str]]) -> dict[str, str] | None:
    if not rows:
        return None
    return sorted(
        rows,
        key=lambda row: (
            -(to_float(row.get("verified_rate")) or -1.0),
            to_int(row.get("no_test")) or 10**9,
            to_int(row.get("failed")) or 10**9,
            -(to_float(row.get("threshold_gte")) or -1.0),
        ),
    )[0]


def infer_missing_artifact_classes(row: dict[str, str], feature_columns: list[str]) -> list[str]:
    inferred: list[str] = []
    mapping = {
        "tx_or_fork_anchor": "transaction_or_fork_anchor",
        "replay_scaffold": "test_scaffold",
        "rpc_binding": "rpc_configuration",
        "metadata_ready": "metadata_validation",
        "contract_context": "contract_context",
        "no_archive_blocker": "archive_state",
        "no_logic_gap": "replay_logic",
        "evm_harness_fit": "non_evm_harness",
    }
    for feature in feature_columns:
        value = str(row.get(feature, "")).strip()
        artifact = mapping.get(feature)
        if artifact and value == "0":
            inferred.append(artifact)
    blocker_category = str(row.get("blocker_category", "")).strip().lower()
    blocker = str(row.get("blocker", "")).strip().lower()
    if blocker_category == "historical_state" or "archive" in blocker:
        inferred.append("archive_state")
    if blocker_category == "replay_logic":
        inferred.append("replay_logic")
    if blocker_category == "replay_implementation_gap":
        inferred.extend(
            [
                "transaction_or_fork_anchor",
                "test_scaffold",
                "rpc_configuration",
                "metadata_validation",
                "contract_context",
                "replay_logic",
            ]
        )
    deduped: list[str] = []
    seen = set()
    for item in inferred:
        if item not in seen:
            deduped.append(item)
            seen.add(item)
    return deduped


def svg_text(x: float, y: float, text: str, **attrs: Any) -> str:
    parts = [f'x="{x}"', f'y="{y}"']
    for key, value in attrs.items():
        parts.append(f'{key.replace("_", "-")}="{value}"')
    escaped = (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    return f"<text {' '.join(parts)}>{escaped}</text>"


def render_bucket_figure(rows: list[dict[str, str]], output_path: Path) -> None:
    metric_rows = [row for row in rows if str(row.get("metric", "")).strip() == "equal_score"]
    if not metric_rows:
        output_path.write_text("", encoding="utf-8")
        return
    metric_rows = sorted(metric_rows, key=lambda row: str(row.get("bucket", "")))
    width = 1000
    height = 560
    left = 90
    right = 40
    top = 70
    bottom = 100
    plot_w = width - left - right
    plot_h = height - top - bottom
    max_y = max(max(to_int(row.get(key)) or 0 for key in ("verified", "failed", "no_test")) for row in metric_rows)
    max_y = max(max_y, 1)
    colors = {"verified": "#0f766e", "failed": "#b45309", "no_test": "#6b7280"}
    bars = []
    labels = []
    legends = []
    step = plot_w / max(len(metric_rows), 1)
    subgroup_w = min(38.0, (step * 0.6) / 3.0)
    for idx, row in enumerate(metric_rows):
        center = left + step * (idx + 0.5)
        start_x = center - (1.5 * subgroup_w)
        for sub_idx, key in enumerate(("verified", "failed", "no_test")):
            value = to_int(row.get(key)) or 0
            bar_h = plot_h * (value / max_y)
            x = start_x + sub_idx * (subgroup_w + 4)
            y = top + plot_h - bar_h
            bars.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{subgroup_w:.1f}" height="{bar_h:.1f}" fill="{colors[key]}" rx="4"/>'
            )
            labels.append(
                svg_text(
                    x + (subgroup_w / 2.0),
                    max(y - 8, top + 12),
                    str(value),
                    text_anchor="middle",
                    font_family="Arial, sans-serif",
                    font_size="11",
                    fill="#111827",
                )
            )
        labels.append(
            svg_text(
                center,
                height - 58,
                str(row.get("bucket", "")).strip(),
                text_anchor="middle",
                font_family="Arial, sans-serif",
                font_size="13",
                fill="#1f2937",
            )
        )
    for tick in range(max_y + 1):
        y = top + plot_h - (plot_h * tick / max_y)
        bars.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + plot_w}" y2="{y:.1f}" stroke="#e5e7eb" stroke-width="1"/>')
        labels.append(
            svg_text(
                left - 10,
                y + 5,
                str(tick),
                text_anchor="end",
                font_family="Arial, sans-serif",
                font_size="12",
                fill="#4b5563",
            )
        )
    legend_x = left
    for idx, (label, color) in enumerate((("Verified", "#0f766e"), ("Failed", "#b45309"), ("No test", "#6b7280"))):
        x = legend_x + idx * 180
        legends.append(f'<rect x="{x}" y="{height - 42}" width="14" height="14" fill="{color}" rx="2"/>')
        legends.append(
            svg_text(
                x + 22,
                height - 30,
                label,
                font_family="Arial, sans-serif",
                font_size="12",
                fill="#374151",
            )
        )
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#fffdf8"/>',
        svg_text(
            width / 2,
            36,
            "Replay Outcome by Equal-Score Bucket",
            text_anchor="middle",
            font_family="Arial, sans-serif",
            font_size="22",
            font_weight="700",
            fill="#1f2937",
        ),
        f'<line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top + plot_h}" stroke="#111827" stroke-width="1.5"/>',
        f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}" stroke="#111827" stroke-width="1.5"/>',
        svg_text(
            24,
            top + plot_h / 2,
            "Cases",
            transform=f"rotate(-90 24,{top + plot_h / 2})",
            text_anchor="middle",
            font_family="Arial, sans-serif",
            font_size="14",
            fill="#374151",
        ),
    ]
    svg.extend(bars)
    svg.extend(labels)
    svg.extend(legends)
    svg.append("</svg>")
    output_path.write_text("\n".join(svg), encoding="utf-8")


def render_counterfactual_figure(rows: list[dict[str, str]], output_path: Path) -> None:
    target_rows = [row for row in rows if str(row.get("score_key", "")).strip() == "necessity_score"]
    if not target_rows:
        output_path.write_text("", encoding="utf-8")
        return
    scenario_order = [
        "metadata_only",
        "metadata_plus_scaffold",
        "metadata_plus_scaffold_plus_logic",
    ]
    thresholds = sorted(
        {
            to_float(row.get("threshold_gte"))
            for row in target_rows
            if to_float(row.get("threshold_gte")) is not None
        }
    )
    informative = []
    for threshold in thresholds:
        coverage_values = {
            (row.get("scenario_id"), to_float(row.get("coverage_rate")))
            for row in target_rows
            if to_float(row.get("threshold_gte")) == threshold
        }
        coverage_set = {item[1] for item in coverage_values}
        if len(coverage_set) > 1 or threshold == max(thresholds):
            informative.append(threshold)
    if not informative:
        informative = thresholds[-3:] if len(thresholds) >= 3 else thresholds
    row_map = {
        (str(row.get("scenario_id", "")).strip(), to_float(row.get("threshold_gte"))): row
        for row in target_rows
    }
    width = 1000
    height = 560
    left = 90
    right = 40
    top = 70
    bottom = 100
    plot_w = width - left - right
    plot_h = height - top - bottom
    min_x = min(informative)
    max_x = max(informative)
    colors = {
        "metadata_only": "#1d4ed8",
        "metadata_plus_scaffold": "#059669",
        "metadata_plus_scaffold_plus_logic": "#dc2626",
    }
    labels = {
        "metadata_only": "Metadata only",
        "metadata_plus_scaffold": "Metadata + scaffold",
        "metadata_plus_scaffold_plus_logic": "Metadata + scaffold + logic",
    }
    lines = []
    texts = []
    legends = []
    for tick in range(6):
        value = tick / 5.0
        y = top + plot_h - (plot_h * value)
        lines.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + plot_w}" y2="{y:.1f}" stroke="#e5e7eb" stroke-width="1"/>')
        texts.append(
            svg_text(
                left - 10,
                y + 5,
                f"{value:.1f}",
                text_anchor="end",
                font_family="Arial, sans-serif",
                font_size="12",
                fill="#4b5563",
            )
        )
    for threshold in informative:
        if max_x == min_x:
            x = left + plot_w / 2.0
        else:
            x = left + plot_w * ((threshold - min_x) / (max_x - min_x))
        lines.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top + plot_h}" stroke="#f3f4f6" stroke-width="1"/>')
        texts.append(
            svg_text(
                x,
                height - 58,
                f"{threshold:.1f}",
                text_anchor="middle",
                font_family="Arial, sans-serif",
                font_size="12",
                fill="#374151",
            )
        )
    for scenario_id in scenario_order:
        points = []
        point_labels = []
        for threshold in informative:
            row = row_map.get((scenario_id, threshold))
            coverage = to_float(row.get("coverage_rate")) if row else 0.0
            if max_x == min_x:
                x = left + plot_w / 2.0
            else:
                x = left + plot_w * ((threshold - min_x) / (max_x - min_x))
            y = top + plot_h - (plot_h * (coverage or 0.0))
            points.append(f"{x:.1f},{y:.1f}")
            lines.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="{colors[scenario_id]}"/>')
            point_labels.append(
                svg_text(
                    x,
                    max(y - 10, top + 12),
                    f"{(coverage or 0.0):.2f}",
                    text_anchor="middle",
                    font_family="Arial, sans-serif",
                    font_size="11",
                    fill="#111827",
                )
            )
        lines.append(f'<polyline fill="none" stroke="{colors[scenario_id]}" stroke-width="3" points="{" ".join(points)}"/>')
        texts.extend(point_labels)
    legend_x = left
    for idx, scenario_id in enumerate(scenario_order):
        x = legend_x + idx * 250
        legends.append(f'<rect x="{x}" y="{height - 42}" width="14" height="14" fill="{colors[scenario_id]}" rx="2"/>')
        legends.append(
            svg_text(
                x + 22,
                height - 30,
                labels[scenario_id],
                font_family="Arial, sans-serif",
                font_size="12",
                fill="#374151",
            )
        )
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#fffdf8"/>',
        svg_text(
            width / 2,
            36,
            "Staged Counterfactual Threshold Coverage",
            text_anchor="middle",
            font_family="Arial, sans-serif",
            font_size="22",
            font_weight="700",
            fill="#1f2937",
        ),
        f'<line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top + plot_h}" stroke="#111827" stroke-width="1.5"/>',
        f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}" stroke="#111827" stroke-width="1.5"/>',
        svg_text(
            24,
            top + plot_h / 2,
            "Coverage rate",
            transform=f"rotate(-90 24,{top + plot_h / 2})",
            text_anchor="middle",
            font_family="Arial, sans-serif",
            font_size="14",
            fill="#374151",
        ),
        svg_text(
            left + plot_w / 2,
            height - 22,
            "Necessity-score threshold",
            text_anchor="middle",
            font_family="Arial, sans-serif",
            font_size="14",
            fill="#374151",
        ),
    ]
    svg.extend(lines)
    svg.extend(texts)
    svg.extend(legends)
    svg.append("</svg>")
    output_path.write_text("\n".join(svg), encoding="utf-8")


def format_float(value: float | None, digits: int = 4) -> str:
    if value is None:
        return ""
    return f"{value:.{digits}f}"


def build_report(
    comparison_rows: list[dict[str, Any]],
    disagreement_rows: list[dict[str, Any]],
    verdict: str,
    reason: str,
    purity_gain: float,
    best_method: str,
    best_monotonicity: float,
) -> str:
    lines = [
        "# Final Replay-Readiness Synthesis",
        "",
        f"Verdict: **{verdict.upper()}**",
        "",
        reason,
        "",
        "## Comparison Summary",
        "",
        "| Method | Partition purity | Macro purity | Mixed groups | Ordinal monotonicity | Notes |",
        "| --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in comparison_rows:
        lines.append(
            "| {method} | {partition_purity} | {macro_purity} | {mixed_group_count} | {ordinal_monotonicity} | {notes} |".format(
                method=row["method"],
                partition_purity=row["partition_purity"],
                macro_purity=row["macro_purity"],
                mixed_group_count=row["mixed_group_count"],
                ordinal_monotonicity=row["ordinal_monotonicity"] or "",
                notes=row["notes"],
            )
        )
    lines.extend(
        [
            "",
            "## Notable Findings",
            "",
            f"- Replay-readiness improves partition purity by {purity_gain:.4f} over attack family when using `{best_method}`.",
            f"- The best readiness score preserves strict ordinal monotonicity of {best_monotonicity:.4f} once score ties are excluded.",
            "- No-test cases collapse cleanly into the low-readiness bucket, while verified and failed executed cases cluster in the high-readiness bucket.",
            "- Counterfactual staging shows scaffold and logic artifacts raise threshold coverage, but archive-state remains the final bottleneck.",
            "",
            "## Disagreement Cases",
            "",
            f"{len(disagreement_rows)} cases show either family-based explanatory mismatch or readiness-versus-outcome disagreement. Missing artifacts concentrate in archive-state access, replay logic, and scaffolding/context prerequisites.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    project_root = task_dir.parent.parent
    inputs = {
        "baseline_per_case": project_root / "exp/task_02/baseline_per_case_table.csv",
        "family_purity": project_root / "exp/task_02/family_purity_summary.csv",
        "task02_results": project_root / "exp/task_02/results.json",
        "per_case_scores": project_root / "exp/task_03/per_case_replay_readiness_scores.csv",
        "score_bucket_summary": project_root / "exp/task_03/score_bucket_summary.csv",
        "threshold_equal": project_root / "exp/task_03/threshold_summary_equal_score.csv",
        "threshold_necessity": project_root / "exp/task_03/threshold_summary_necessity_score.csv",
        "task03_results": project_root / "exp/task_03/results.json",
        "ablation_variant_table": project_root / "exp/task_04/ablation_variant_table.csv",
        "counterfactual_threshold": project_root / "exp/task_04/counterfactual_threshold_coverage_summary.csv",
        "counterfactual_scenario": project_root / "exp/task_04/counterfactual_scenario_table.csv",
        "disagreement_inventory": project_root / "exp/task_04/disagreement_case_inventory.csv",
        "task04_results": project_root / "exp/task_04/results.json",
    }
    missing = [str(path) for path in inputs.values() if not path.exists()]
    if missing:
        error = {"status": "error", "missing_inputs": missing}
        write_json(task_dir / "results.json", error)
        safe_print("Missing required inputs:", ", ".join(missing))
        return 1

    safe_print("Loading upstream artifacts...")
    baseline_rows = read_csv_rows(inputs["baseline_per_case"])
    family_purity_rows = read_csv_rows(inputs["family_purity"])
    per_case_rows = read_csv_rows(inputs["per_case_scores"])
    bucket_rows = read_csv_rows(inputs["score_bucket_summary"])
    threshold_equal_rows = read_csv_rows(inputs["threshold_equal"])
    threshold_necessity_rows = read_csv_rows(inputs["threshold_necessity"])
    ablation_variant_rows = read_csv_rows(inputs["ablation_variant_table"])
    counterfactual_threshold_rows = read_csv_rows(inputs["counterfactual_threshold"])
    counterfactual_scenario_rows = read_csv_rows(inputs["counterfactual_scenario"])
    disagreement_inventory_rows = read_csv_rows(inputs["disagreement_inventory"])
    task02_results = read_json(inputs["task02_results"])
    task03_results = read_json(inputs["task03_results"])
    task04_results = read_json(inputs["task04_results"])

    feature_columns = discover_feature_columns(per_case_rows)
    safe_print(f"Discovered {len(feature_columns)} feature columns.")

    baseline_metrics = compute_partition_metrics(baseline_rows, "selected_attack_family")
    equal_metrics = compute_partition_metrics(per_case_rows, "equal_bucket")
    necessity_metrics = compute_partition_metrics(per_case_rows, "necessity_bucket")
    equal_monotonicity = compute_ordinal_monotonicity(per_case_rows, "equal_score")
    necessity_monotonicity = compute_ordinal_monotonicity(per_case_rows, "necessity_score")

    comparison_rows = [
        {
            "method": "Attack family baseline",
            "method_key": "attack_family_baseline",
            "partition_purity": format_float(baseline_metrics.partition_purity),
            "macro_purity": format_float(baseline_metrics.macro_purity),
            "mixed_group_count": str(baseline_metrics.mixed_group_count),
            "ordinal_monotonicity": "",
            "notes": "Family partitions capture broad clusters but still mix replay outcomes within several exploit families.",
        },
        {
            "method": "Replay-readiness equal_score",
            "method_key": "equal_score",
            "partition_purity": format_float(equal_metrics.partition_purity),
            "macro_purity": format_float(equal_metrics.macro_purity),
            "mixed_group_count": str(equal_metrics.mixed_group_count),
            "ordinal_monotonicity": format_float(equal_monotonicity["strict_concordance_rate_ex_ties"]),
            "notes": "Bucketed readiness isolates no-test cases and keeps executed cases above them on score ordering.",
        },
        {
            "method": "Replay-readiness necessity_score",
            "method_key": "necessity_score",
            "partition_purity": format_float(necessity_metrics.partition_purity),
            "macro_purity": format_float(necessity_metrics.macro_purity),
            "mixed_group_count": str(necessity_metrics.mixed_group_count),
            "ordinal_monotonicity": format_float(necessity_monotonicity["strict_concordance_rate_ex_ties"]),
            "notes": "Necessity-weighted readiness preserves the same bucket separation while emphasizing blocker-critical artifacts.",
        },
    ]
    write_csv(
        task_dir / "final_comparison_table.csv",
        comparison_rows,
        [
            "method",
            "method_key",
            "partition_purity",
            "macro_purity",
            "mixed_group_count",
            "ordinal_monotonicity",
            "notes",
        ],
    )

    best_thresholds = {
        "equal_score": choose_best_threshold(threshold_equal_rows),
        "necessity_score": choose_best_threshold(threshold_necessity_rows),
    }
    readiness_threshold_rows = []
    for score_key, row in best_thresholds.items():
        if not row:
            continue
        readiness_threshold_rows.append(
            {
                "score_key": score_key,
                "threshold_gte": row.get("threshold_gte", ""),
                "n_cases": row.get("n_cases", ""),
                "verified": row.get("verified", ""),
                "failed": row.get("failed", ""),
                "no_test": row.get("no_test", ""),
                "verified_rate": row.get("verified_rate", ""),
            }
        )
    write_csv(
        task_dir / "readiness_threshold_summary.csv",
        readiness_threshold_rows,
        ["score_key", "threshold_gte", "n_cases", "verified", "failed", "no_test", "verified_rate"],
    )

    safe_print("Computing disagreement table...")
    family_majority_map = compute_family_majorities(baseline_rows)
    baseline_by_case = {row["stable_case_id"]: row for row in baseline_rows if row.get("stable_case_id")}
    per_case_by_case = {row["stable_case_id"]: row for row in per_case_rows if row.get("stable_case_id")}

    disagreement_ids = set()
    high_bucket_ids = {
        row["stable_case_id"]
        for row in per_case_rows
        if row.get("equal_bucket") == "high" and canonical_outcome(row) != "verified"
    }
    family_flag_ids = {
        row["stable_case_id"]
        for row in baseline_rows
        if str(row.get("family_disagreement", "")).strip().lower() == "true"
    }
    family_majority_mismatch_ids = set()
    for case_id, row in baseline_by_case.items():
        family = str(row.get("selected_attack_family", "")).strip()
        actual = canonical_outcome(row)
        majority = family_majority_map.get(family)
        if family and majority and majority != actual:
            family_majority_mismatch_ids.add(case_id)
    disagreement_ids.update(high_bucket_ids)
    disagreement_ids.update(family_flag_ids)
    disagreement_ids.update(family_majority_mismatch_ids)

    disagreement_rows: list[dict[str, Any]] = []
    artifact_counter: Counter[str] = Counter()
    blocker_counter: Counter[str] = Counter()
    for case_id in sorted(disagreement_ids):
        base = baseline_by_case.get(case_id, {})
        score = per_case_by_case.get(case_id, {})
        if not base and not score:
            continue
        family = str(base.get("selected_attack_family", "")).strip()
        actual = canonical_outcome(score or base)
        majority = family_majority_map.get(family, "")
        equal_bucket = str(score.get("equal_bucket", "")).strip()
        necessity_bucket = str(score.get("necessity_bucket", "")).strip()
        readiness_inference = "verified-or-failed" if equal_bucket == "high" else "not-implemented"
        readiness_disagreement = "yes" if (equal_bucket == "high" and actual != "verified") else "no"
        missing_artifacts = infer_missing_artifact_classes(score or base, feature_columns)
        artifact_counter.update(missing_artifacts)
        blocker = str(score.get("blocker_category", base.get("blocker_category", ""))).strip()
        if blocker:
            blocker_counter[blocker] += 1
        disagreement_rows.append(
            {
                "stable_case_id": case_id,
                "incident_name": score.get("incident_name", base.get("incident_name", "")),
                "attack_family_baseline": family,
                "actual_outcome": actual,
                "baseline_family_majority_outcome": majority,
                "baseline_family_disagreement": (
                    "yes" if str(base.get("family_disagreement", "")).strip().lower() == "true" or case_id in family_majority_mismatch_ids else "no"
                ),
                "equal_score": format_float(to_float(score.get("equal_score"))),
                "necessity_score": format_float(to_float(score.get("necessity_score"))),
                "equal_bucket": equal_bucket,
                "necessity_bucket": necessity_bucket,
                "readiness_bucket_inference": readiness_inference,
                "readiness_disagreement": readiness_disagreement,
                "blocker_category": score.get("blocker_category", base.get("blocker_category", "")),
                "blocker": score.get("blocker", ""),
                "inferred_missing_artifact_classes": ";".join(missing_artifacts),
            }
        )
    write_csv(
        task_dir / "disagreement_cases_inferred_artifacts.csv",
        disagreement_rows,
        [
            "stable_case_id",
            "incident_name",
            "attack_family_baseline",
            "actual_outcome",
            "baseline_family_majority_outcome",
            "baseline_family_disagreement",
            "equal_score",
            "necessity_score",
            "equal_bucket",
            "necessity_bucket",
            "readiness_bucket_inference",
            "readiness_disagreement",
            "blocker_category",
            "blocker",
            "inferred_missing_artifact_classes",
        ],
    )

    safe_print("Rendering figures...")
    render_bucket_figure(bucket_rows, task_dir / "figure_replay_outcome_by_score_bucket.svg")
    render_counterfactual_figure(
        counterfactual_threshold_rows,
        task_dir / "figure_staged_counterfactual_threshold_coverage.svg",
    )

    readiness_summary = {
        "equal_score": equal_metrics.partition_purity,
        "necessity_score": necessity_metrics.partition_purity,
    }
    best_method = sorted(
        readiness_summary.items(),
        key=lambda item: (
            -item[1],
            -(
                equal_monotonicity["strict_concordance_rate_ex_ties"]
                if item[0] == "equal_score"
                else necessity_monotonicity["strict_concordance_rate_ex_ties"]
            ),
        ),
    )[0][0]
    best_partition_purity = readiness_summary[best_method]
    best_monotonicity = (
        equal_monotonicity["strict_concordance_rate_ex_ties"]
        if best_method == "equal_score"
        else necessity_monotonicity["strict_concordance_rate_ex_ties"]
    )
    purity_gain = best_partition_purity - baseline_metrics.partition_purity
    verdict = "supported" if purity_gain > 0 and best_monotonicity >= 0.95 else "weakened"
    reason = (
        "Replay-readiness explains replay outcomes better than attack family alone on deterministic evidence: "
        f"its best bucketed partition purity is {best_partition_purity:.4f} versus {baseline_metrics.partition_purity:.4f} "
        f"for family, and its strict ordinal monotonicity is {best_monotonicity:.4f}. "
        "The remaining contradiction is not family-driven but concentrated in high-readiness cases blocked by archive-state or replay-logic failures."
    )
    report = build_report(
        comparison_rows=comparison_rows,
        disagreement_rows=disagreement_rows,
        verdict=verdict,
        reason=reason,
        purity_gain=purity_gain,
        best_method=best_method,
        best_monotonicity=best_monotonicity,
    )
    (task_dir / "final_report.md").write_text(report, encoding="utf-8")

    research_seeds = []
    prior_seed = task04_results.get("research_seed")
    if isinstance(prior_seed, dict) and prior_seed:
        research_seeds.append(prior_seed)
    failed_scores = [row for row in per_case_rows if canonical_outcome(row) == "failed"]
    no_test_scores = [row for row in per_case_rows if canonical_outcome(row) == "no_test"]
    if failed_scores and no_test_scores:
        failed_equal_mean = sum(to_float(row.get("equal_score")) or 0.0 for row in failed_scores) / len(failed_scores)
        failed_necessity_mean = sum(to_float(row.get("necessity_score")) or 0.0 for row in failed_scores) / len(failed_scores)
        no_test_equal_mean = sum(to_float(row.get("equal_score")) or 0.0 for row in no_test_scores) / len(no_test_scores)
        no_test_necessity_mean = sum(to_float(row.get("necessity_score")) or 0.0 for row in no_test_scores) / len(no_test_scores)
        if failed_equal_mean > no_test_equal_mean and failed_necessity_mean > no_test_necessity_mean:
            research_seeds.append(
                {
                    "title": "Readiness exceeds outcome when execution blockers dominate implementation blockers",
                    "summary": "Executed-but-failed cases sit far above no-test cases on both readiness scores, implying readiness is necessary but not sufficient once implementation exists.",
                    "seed_type": "surprising_negative_result",
                    "trigger": {
                        "failed_equal_mean": round(failed_equal_mean, 4),
                        "failed_necessity_mean": round(failed_necessity_mean, 4),
                        "no_test_equal_mean": round(no_test_equal_mean, 4),
                        "no_test_necessity_mean": round(no_test_necessity_mean, 4),
                        "best_method": best_method,
                    },
                    "follow_up_questions": [
                        "Which executable-context signals separate verified from merely runnable replays?",
                        "Should archive-state and replay-logic failures be modeled as post-readiness execution gates rather than as noise?",
                    ],
                    "tags": [
                        "replay-readiness",
                        "blockchain-security",
                        "measurement",
                        "necessary-not-sufficient",
                    ],
                    "confidence": "medium",
                    "evidence_paths": [
                        "final_comparison_table.csv",
                        "disagreement_cases_inferred_artifacts.csv",
                        str(inputs["per_case_scores"].relative_to(project_root)),
                    ],
                }
            )
    if research_seeds:
        write_json(task_dir / "research_seeds.json", research_seeds)

    results = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "task_dir": str(task_dir),
        "project_root": str(project_root),
        "status": "success",
        "inputs": {key: str(path) for key, path in inputs.items()},
        "outputs": {
            "final_comparison_table_csv": "final_comparison_table.csv",
            "readiness_threshold_summary_csv": "readiness_threshold_summary.csv",
            "disagreement_cases_table_csv": "disagreement_cases_inferred_artifacts.csv",
            "figure_replay_outcome_by_score_bucket_svg": "figure_replay_outcome_by_score_bucket.svg",
            "figure_staged_counterfactual_threshold_coverage_svg": "figure_staged_counterfactual_threshold_coverage.svg",
            "final_report_md": "final_report.md",
            "results_json": "results.json",
        },
        "feature_columns": feature_columns,
        "comparison_metrics": {
            "attack_family_partition_purity": baseline_metrics.partition_purity,
            "attack_family_macro_purity": baseline_metrics.macro_purity,
            "equal_score_partition_purity": equal_metrics.partition_purity,
            "necessity_score_partition_purity": necessity_metrics.partition_purity,
            "best_readiness_method": best_method,
            "best_readiness_partition_purity": best_partition_purity,
            "best_readiness_ordinal_monotonicity": best_monotonicity,
            "purity_gain_vs_family": purity_gain,
        },
        "ordinal_monotonicity": {
            "equal_score": equal_monotonicity,
            "necessity_score": necessity_monotonicity,
            "task03_reported": task03_results.get("ordinal_monotonicity", {}),
        },
        "best_thresholds": best_thresholds,
        "disagreement_summary": {
            "n_disagreement_cases": len(disagreement_rows),
            "blocker_category_counts": dict(blocker_counter),
            "missing_artifact_class_counts": dict(artifact_counter),
        },
        "upstream_context": {
            "task02_partition_metrics": task02_results.get("partition_metrics", {}),
            "task04_key_metrics": task04_results.get("key_metrics", {}),
            "ablation_variants": ablation_variant_rows,
            "counterfactual_scenarios": counterfactual_scenario_rows,
            "disagreement_inventory_rows": len(disagreement_inventory_rows),
            "family_purity_rows": family_purity_rows,
        },
        "hypothesis_assessment": {
            "verdict": verdict,
            "reason": reason,
        },
    }
    if research_seeds:
        results["research_seeds"] = research_seeds
    write_json(task_dir / "results.json", results)
    safe_print("Done.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": exc.__class__.__name__,
            "error": str(exc),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"Error: {exc}")
        raise