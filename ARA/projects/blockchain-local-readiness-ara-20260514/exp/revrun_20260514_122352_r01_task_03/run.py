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
import struct
import sys
import zlib
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)


def to_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    text = str(value).strip()
    if not text:
        return None
    lowered = text.lower()
    if lowered in {"nan", "none", "null"}:
        return None
    if lowered in {"inf", "+inf", "infinity", "+infinity"}:
        return float("inf")
    if lowered in {"-inf", "-infinity"}:
        return float("-inf")
    try:
        return float(text)
    except ValueError:
        return None


def to_int(value: Any) -> int | None:
    number = to_float(value)
    if number is None or math.isnan(number) or math.isinf(number):
        return None
    return int(round(number))


def boolish(value: Any) -> bool:
    text = str(value).strip().lower()
    return text in {"1", "true", "yes", "y"}


def fmt_num(value: Any, digits: int = 3) -> str:
    number = to_float(value)
    if number is None:
        return ""
    if math.isinf(number):
        return "inf" if number > 0 else "-inf"
    return f"{number:.{digits}f}"


def metric_label(metric_name: str) -> str:
    labels = {
        "readiness_score": "Proposed readiness metric",
        "artifact_completeness_score": "Artifact completeness baseline",
        "anchors_only_score": "Anchors-only baseline",
        "harness_scaffold_only_score": "Harness-scaffold baseline",
    }
    return labels.get(metric_name, metric_name.replace("_", " ").title())


def claim_classification(pvalue: float | None, effect_direction: str | None = None) -> str:
    if pvalue is None:
        return "descriptive"
    if pvalue < 0.05 and (effect_direction is None or effect_direction != "adverse"):
        return "confirmatory"
    return "descriptive"


def resolve_inputs(task_dir: Path) -> dict[str, Path]:
    candidates = {
        "case_flow_summary": [
            task_dir / "case_flow_summary.csv",
            task_dir.parent / "revrun_20260514_122352_r01_task_01" / "case_flow_summary.csv",
        ],
        "linkage_audit": [
            task_dir / "linkage_audit.json",
            task_dir.parent / "revrun_20260514_122352_r01_task_01" / "linkage_audit.json",
        ],
        "baseline_comparison": [
            task_dir / "baseline_comparison.csv",
            task_dir.parent / "revrun_20260514_122352_r01_task_02" / "baseline_comparison.csv",
        ],
        "robustness_summary": [
            task_dir / "robustness_summary.csv",
            task_dir.parent / "revrun_20260514_122352_r01_task_02" / "robustness_summary.csv",
        ],
        "metric_diagnostic_plots": [
            task_dir / "metric_diagnostic_plots.csv",
            task_dir.parent / "revrun_20260514_122352_r01_task_02" / "metric_diagnostic_plots.csv",
        ],
        "outcome_taxonomy_repaired": [
            task_dir.parent / "revrun_20260514_122352_r01_task_01" / "outcome_taxonomy_repaired.csv",
        ],
        "inferential_tests": [
            task_dir.parent / "revrun_20260514_122352_r01_task_02" / "inferential_tests.json",
        ],
    }
    resolved: dict[str, Path] = {}
    missing: list[str] = []
    for key, options in candidates.items():
        hit = next((path for path in options if path.exists()), None)
        if hit is None:
            missing.append(key)
        else:
            resolved[key] = hit
    if missing:
        raise FileNotFoundError(f"Missing required inputs: {', '.join(sorted(missing))}")
    return resolved


def build_provenance_table(
    case_flow_rows: list[dict[str, str]],
    linkage_audit: dict[str, Any],
    taxonomy_rows: list[dict[str, str]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    display_order = 1
    for item in sorted(case_flow_rows, key=lambda row: to_int(row.get("stage_order")) or 0):
        rows.append(
            {
                "display_order": display_order,
                "section": "case_flow",
                "item": item.get("stage", ""),
                "count": to_int(item.get("count")) or 0,
                "definition": item.get("definition", ""),
                "source": "case_flow_summary.csv",
                "claim_discipline": "descriptive",
            }
        )
        display_order += 1

    row_counts = linkage_audit.get("row_counts", {})
    for key in sorted(row_counts):
        rows.append(
            {
                "display_order": display_order,
                "section": "linkage_audit",
                "item": key,
                "count": to_int(row_counts.get(key)) or 0,
                "definition": "Row count reported by linkage audit.",
                "source": "linkage_audit.json",
                "claim_discipline": "descriptive",
            }
        )
        display_order += 1

    blocker_counts = linkage_audit.get("blocker_group_counts", {})
    for key in sorted(blocker_counts):
        rows.append(
            {
                "display_order": display_order,
                "section": "blocker_groups",
                "item": key,
                "count": to_int(blocker_counts.get(key)) or 0,
                "definition": "Count of replay blockers after linkage repair.",
                "source": "linkage_audit.json",
                "claim_discipline": "descriptive",
            }
        )
        display_order += 1

    revised_counts = Counter(row.get("revised_outcome_label", "") for row in taxonomy_rows)
    for key in sorted(revised_counts):
        rows.append(
            {
                "display_order": display_order,
                "section": "revised_outcomes",
                "item": key,
                "count": revised_counts[key],
                "definition": "Case count under repaired outcome taxonomy.",
                "source": "outcome_taxonomy_repaired.csv",
                "claim_discipline": "descriptive",
            }
        )
        display_order += 1

    return rows


def build_main_results_table(
    inferential_tests: dict[str, Any],
    robustness_rows: list[dict[str, str]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    metric_performance = inferential_tests.get("metric_performance", {})
    paired_contrasts = inferential_tests.get("paired_contrasts", {})
    threshold_tests = inferential_tests.get("threshold_tests", {})

    threshold_rows = [
        row for row in robustness_rows if row.get("analysis_type") == "threshold_sweep"
    ]
    best_threshold_by_metric: dict[str, dict[str, str]] = {}
    for row in threshold_rows:
        metric_name = row.get("metric_name", "")
        current = best_threshold_by_metric.get(metric_name)
        current_score = to_float(current.get("mcc")) if current else None
        candidate_score = to_float(row.get("mcc"))
        if current is None or (candidate_score is not None and (current_score is None or candidate_score > current_score)):
            best_threshold_by_metric[metric_name] = row

    rows: list[dict[str, Any]] = []
    claim_summary_rows: list[dict[str, Any]] = []
    for metric_name in sorted(metric_performance):
        metric_info = metric_performance.get(metric_name, {})
        ci = metric_info.get("auc_bootstrap_ci", {})
        default_metrics = metric_info.get("default_threshold_metrics", {})
        threshold_info = threshold_tests.get(metric_name, {})
        fisher = threshold_info.get("fisher_exact", {})
        best_row = best_threshold_by_metric.get(metric_name, {})

        contrast_key = None
        if metric_name != "readiness_score":
            contrast_key = f"readiness_vs_{metric_name}"
        contrast = paired_contrasts.get(contrast_key or "", {})
        contrast_test = contrast.get("auc_permutation_test", {})

        fisher_p = to_float(fisher.get("two_sided_pvalue"))
        contrast_p = to_float(contrast_test.get("two_sided_pvalue"))
        threshold_claim = claim_classification(fisher_p)
        contrast_claim = claim_classification(
            contrast_p,
            "adverse" if to_float(contrast_test.get("observed_auc_difference")) and to_float(contrast_test.get("observed_auc_difference")) < 0 else None,
        )
        overall_claim = "confirmatory" if "confirmatory" in {threshold_claim, contrast_claim} else "descriptive"

        row = {
            "metric_name": metric_name,
            "method_label": metric_label(metric_name),
            "role": "proposed" if metric_name == "readiness_score" else "baseline",
            "default_threshold": fmt_num(threshold_info.get("threshold"), 2),
            "auc": fmt_num(ci.get("estimate")),
            "auc_ci_low": fmt_num(ci.get("ci_low")),
            "auc_ci_high": fmt_num(ci.get("ci_high")),
            "average_precision": fmt_num(default_metrics.get("average_precision")),
            "accuracy_at_default_threshold": fmt_num(default_metrics.get("accuracy")),
            "precision_at_default_threshold": fmt_num(default_metrics.get("precision")),
            "recall_at_default_threshold": fmt_num(default_metrics.get("recall")),
            "specificity_at_default_threshold": fmt_num(default_metrics.get("specificity")),
            "f1_at_default_threshold": fmt_num(default_metrics.get("f1")),
            "mcc_at_default_threshold": fmt_num(default_metrics.get("mcc")),
            "tp_at_default_threshold": to_int(default_metrics.get("tp")) or 0,
            "fp_at_default_threshold": to_int(default_metrics.get("fp")) or 0,
            "tn_at_default_threshold": to_int(default_metrics.get("tn")) or 0,
            "fn_at_default_threshold": to_int(default_metrics.get("fn")) or 0,
            "fisher_exact_pvalue": fmt_num(fisher_p, 4),
            "best_mcc_over_threshold_sweep": fmt_num(best_row.get("mcc")),
            "best_threshold_over_sweep": fmt_num(best_row.get("threshold"), 2),
            "readiness_auc_delta": fmt_num(contrast_test.get("observed_auc_difference")),
            "readiness_vs_this_auc_pvalue": fmt_num(contrast_p, 4),
            "claim_discipline": overall_claim,
            "claim_note": (
                "Confirmatory only if inferential support is present."
                if overall_claim == "confirmatory"
                else "Performance difference is descriptive because inferential support is weak or absent."
            ),
        }
        rows.append(row)

        claim_summary_rows.append(
            {
                "metric_name": metric_name,
                "method_label": metric_label(metric_name),
                "claim_discipline": overall_claim,
                "supports_metric_outcome_association": fisher_p is not None and fisher_p < 0.05,
                "supports_readiness_superiority_vs_metric": contrast_p is not None and contrast_p < 0.05 if metric_name != "readiness_score" else None,
                "fisher_exact_pvalue": fisher_p,
                "contrast_pvalue": contrast_p if metric_name != "readiness_score" else None,
                "summary": (
                    "Association survives inferential testing."
                    if overall_claim == "confirmatory"
                    else "Suitable for descriptive reporting only under current sample size."
                ),
            }
        )

    claim_summary = {
        "primary_claim": {
            "statement": "The proposed readiness metric outperforms the baseline scores under the revised taxonomy.",
            "discipline": "descriptive",
            "reason": "Observed AUC and threshold gains do not clear the available paired permutation tests at alpha=0.05.",
        },
        "secondary_claim": {
            "statement": "The revised taxonomy yields cleaner case accounting and isolates historical-state and replay-logic blockers.",
            "discipline": "descriptive",
            "reason": "This is a provenance and audit summary rather than a hypothesis test.",
        },
        "metric_claims": claim_summary_rows,
    }
    return rows, claim_summary


def build_robustness_table(
    robustness_rows: list[dict[str, str]],
    baseline_rows: list[dict[str, str]],
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    grouped: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for row in robustness_rows:
        grouped[(row.get("metric_name", ""), row.get("analysis_type", ""))].append(row)

    output_rows: list[dict[str, Any]] = []
    research_seed: dict[str, Any] | None = None
    reversal_trigger: dict[str, Any] | None = None

    for (metric_name, analysis_type), rows in sorted(grouped.items()):
        thresholds = sorted(
            {to_float(row.get("threshold")) for row in rows if to_float(row.get("threshold")) is not None}
        )
        weights = sorted(
            {to_float(row.get("necessity_weight")) for row in rows if to_float(row.get("necessity_weight")) is not None}
        )
        auc_values = [to_float(row.get("auc")) for row in rows if to_float(row.get("auc")) is not None]
        acc_values = [to_float(row.get("accuracy")) for row in rows if to_float(row.get("accuracy")) is not None]
        mcc_values = [to_float(row.get("mcc")) for row in rows if to_float(row.get("mcc")) is not None]
        fp_values = [to_int(row.get("fp")) for row in rows if to_int(row.get("fp")) is not None]

        max_auc = max(auc_values) if auc_values else None
        min_auc = min(auc_values) if auc_values else None
        max_acc = max(acc_values) if acc_values else None
        min_acc = min(acc_values) if acc_values else None
        max_mcc = max(mcc_values) if mcc_values else None
        min_mcc = min(mcc_values) if mcc_values else None

        confirmatory = False
        if analysis_type == "threshold_sweep":
            confirmatory = False

        output_rows.append(
            {
                "metric_name": metric_name,
                "method_label": metric_label(metric_name),
                "analysis_type": analysis_type,
                "n_rows": len(rows),
                "threshold_min": fmt_num(min(thresholds) if thresholds else None, 2),
                "threshold_max": fmt_num(max(thresholds) if thresholds else None, 2),
                "necessity_weight_min": fmt_num(min(weights) if weights else None, 2),
                "necessity_weight_max": fmt_num(max(weights) if weights else None, 2),
                "auc_min": fmt_num(min_auc),
                "auc_max": fmt_num(max_auc),
                "accuracy_min": fmt_num(min_acc),
                "accuracy_max": fmt_num(max_acc),
                "mcc_min": fmt_num(min_mcc),
                "mcc_max": fmt_num(max_mcc),
                "false_positive_min": min(fp_values) if fp_values else "",
                "false_positive_max": max(fp_values) if fp_values else "",
                "claim_discipline": "confirmatory" if confirmatory else "descriptive",
                "interpretation": (
                    "Exploratory sensitivity summary; use to qualify claims, not to upgrade them."
                ),
            }
        )

        if analysis_type == "leave_one_out":
            dropped_cases = [
                row.get("dropped_case_id", "")
                for row in rows
                if row.get("dropped_case_id") and (to_int(row.get("tp")) == 0 or to_float(row.get("precision")) == 0.0)
            ]
            if dropped_cases:
                reversal_trigger = {
                    "metric_name": metric_name,
                    "analysis_type": analysis_type,
                    "dropped_cases": dropped_cases,
                    "accuracy_range": [min_acc, max_acc],
                    "mcc_range": [min_mcc, max_mcc],
                }

    if reversal_trigger:
        case_lookup = {row.get("stable_case_id", ""): row for row in baseline_rows}
        dropped_case_details = []
        for case_id in reversal_trigger["dropped_cases"]:
            case_row = case_lookup.get(case_id, {})
            dropped_case_details.append(
                {
                    "stable_case_id": case_id,
                    "incident_name": case_row.get("incident_name", ""),
                    "revised_outcome_label": case_row.get("revised_outcome_label", ""),
                    "readiness_score": to_float(case_row.get("readiness_score")),
                }
            )
        research_seed = {
            "title": "Single verified case dominates confirmatory leverage in leave-one-out robustness",
            "summary": "When the lone verified replay case is dropped, the proposed metric loses all true positives and precision collapses to zero, indicating that current inferential leverage is concentrated in one anchor case.",
            "seed_type": "fragility",
            "trigger": reversal_trigger,
            "follow_up_questions": [
                "Can the verified set be expanded with additional deterministic replay confirmations?",
                "Do archive-state and replay-logic blockers create a ceiling that obscures score discrimination among attempted cases?",
                "Would a multinomial or ordinal endpoint be more stable than the current verified-vs-other reduction?",
            ],
            "tags": ["robustness", "sample-size", "blockchain-security", "replay-readiness"],
            "confidence": "high",
            "evidence_paths": [
                "robustness_summary.csv",
                "baseline_comparison.csv",
            ],
            "cases": dropped_case_details,
        }

    return output_rows, research_seed


def build_reviewer_blocker_mapping(
    linkage_audit: dict[str, Any],
    taxonomy_rows: list[dict[str, str]],
    baseline_rows: list[dict[str, str]],
    claim_summary: dict[str, Any],
) -> dict[str, Any]:
    revised_counts = Counter(row.get("revised_outcome_label", "") for row in taxonomy_rows)
    blocker_counts = linkage_audit.get("blocker_group_counts", {})
    attempted_high_score = [
        row for row in baseline_rows
        if row.get("revised_outcome_label") == "attempted_but_unreplayable" and (to_float(row.get("readiness_score")) or 0.0) >= 0.8
    ]
    return {
        "reviewer_blocker_mapping": [
            {
                "blocker": "Unclear provenance and case accounting after repair",
                "new_evidence": ["table_provenance_case_flow.csv", "linkage_audit.json"],
                "machine_summary": {
                    "matched_replay_rows": linkage_audit.get("row_counts", {}).get("matched_replay_rows"),
                    "unmatched_cases": len(linkage_audit.get("unmatched_cases", [])),
                    "revised_outcome_counts": dict(revised_counts),
                },
                "remaining_limitation": "Case accounting is descriptive and tied to the local normalized corpus snapshot.",
            },
            {
                "blocker": "Need direct comparison between proposed metric and baselines under revised taxonomy",
                "new_evidence": ["table_main_results.csv", "robustness_summary.csv"],
                "machine_summary": {
                    "primary_claim_discipline": claim_summary.get("primary_claim", {}).get("discipline"),
                    "readiness_high_score_attempted_cases": len(attempted_high_score),
                },
                "remaining_limitation": "Observed gains are descriptive because paired inferential tests remain underpowered.",
            },
            {
                "blocker": "Need robustness framing that narrows claims if evidence is fragile",
                "new_evidence": ["table_robustness_appendix.csv", "claim_discipline_summary.json"],
                "machine_summary": {
                    "historical_state_blockers": blocker_counts.get("historical_state"),
                    "replay_logic_blockers": blocker_counts.get("replay_logic"),
                    "confirmatory_findings": [
                        row for row in claim_summary.get("metric_claims", [])
                        if row.get("claim_discipline") == "confirmatory"
                    ],
                },
                "remaining_limitation": "Current verified-vs-other endpoint is dominated by a single verified case.",
            },
        ]
    }


def create_canvas(width: int, height: int, color: tuple[int, int, int] = (255, 255, 255)) -> list[list[list[int]]]:
    return [[[color[0], color[1], color[2]] for _ in range(width)] for _ in range(height)]


def set_pixel(canvas: list[list[list[int]]], x: int, y: int, color: tuple[int, int, int]) -> None:
    height = len(canvas)
    width = len(canvas[0]) if height else 0
    if 0 <= x < width and 0 <= y < height:
        canvas[y][x][0] = color[0]
        canvas[y][x][1] = color[1]
        canvas[y][x][2] = color[2]


def draw_rect(canvas: list[list[list[int]]], x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int], fill: bool = True) -> None:
    if fill:
        for y in range(max(0, y0), min(len(canvas), y1)):
            for x in range(max(0, x0), min(len(canvas[0]), x1)):
                set_pixel(canvas, x, y, color)
    else:
        for x in range(x0, x1):
            set_pixel(canvas, x, y0, color)
            set_pixel(canvas, x, y1 - 1, color)
        for y in range(y0, y1):
            set_pixel(canvas, x0, y, color)
            set_pixel(canvas, x1 - 1, y, color)


def draw_line(canvas: list[list[list[int]]], x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int], thickness: int = 1) -> None:
    dx = abs(x1 - x0)
    sx = 1 if x0 < x1 else -1
    dy = -abs(y1 - y0)
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    while True:
        half = thickness // 2
        for yy in range(y0 - half, y0 + half + 1):
            for xx in range(x0 - half, x0 + half + 1):
                set_pixel(canvas, xx, yy, color)
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def draw_circle(canvas: list[list[list[int]]], cx: int, cy: int, radius: int, color: tuple[int, int, int]) -> None:
    for y in range(cy - radius, cy + radius + 1):
        for x in range(cx - radius, cx + radius + 1):
            if (x - cx) ** 2 + (y - cy) ** 2 <= radius ** 2:
                set_pixel(canvas, x, y, color)


FONT = {
    "0": ["111", "101", "101", "101", "111"],
    "1": ["010", "110", "010", "010", "111"],
    "2": ["111", "001", "111", "100", "111"],
    "3": ["111", "001", "111", "001", "111"],
    "4": ["101", "101", "111", "001", "001"],
    "5": ["111", "100", "111", "001", "111"],
    "6": ["111", "100", "111", "101", "111"],
    "7": ["111", "001", "001", "001", "001"],
    "8": ["111", "101", "111", "101", "111"],
    "9": ["111", "101", "111", "001", "111"],
    ".": ["000", "000", "000", "000", "010"],
    "-": ["000", "000", "111", "000", "000"],
    "_": ["000", "000", "000", "000", "111"],
    "A": ["010", "101", "111", "101", "101"],
    "B": ["110", "101", "110", "101", "110"],
    "C": ["011", "100", "100", "100", "011"],
    "D": ["110", "101", "101", "101", "110"],
    "E": ["111", "100", "110", "100", "111"],
    "F": ["111", "100", "110", "100", "100"],
    "G": ["011", "100", "101", "101", "011"],
    "H": ["101", "101", "111", "101", "101"],
    "I": ["111", "010", "010", "010", "111"],
    "K": ["101", "101", "110", "101", "101"],
    "L": ["100", "100", "100", "100", "111"],
    "M": ["101", "111", "111", "101", "101"],
    "N": ["101", "111", "111", "111", "101"],
    "O": ["111", "101", "101", "101", "111"],
    "P": ["110", "101", "110", "100", "100"],
    "R": ["110", "101", "110", "101", "101"],
    "S": ["011", "100", "111", "001", "110"],
    "T": ["111", "010", "010", "010", "010"],
    "U": ["101", "101", "101", "101", "111"],
    "V": ["101", "101", "101", "101", "010"],
    "W": ["101", "101", "111", "111", "101"],
    "Y": ["101", "101", "010", "010", "010"],
    " ": ["000", "000", "000", "000", "000"],
}


def draw_text(canvas: list[list[list[int]]], x: int, y: int, text: str, color: tuple[int, int, int], scale: int = 2) -> None:
    cursor_x = x
    for ch in text.upper():
        pattern = FONT.get(ch, FONT[" "])
        for row_idx, row in enumerate(pattern):
            for col_idx, bit in enumerate(row):
                if bit == "1":
                    draw_rect(
                        canvas,
                        cursor_x + col_idx * scale,
                        y + row_idx * scale,
                        cursor_x + (col_idx + 1) * scale,
                        y + (row_idx + 1) * scale,
                        color,
                        fill=True,
                    )
        cursor_x += (len(pattern[0]) + 1) * scale


def save_png(path: Path, canvas: list[list[list[int]]]) -> None:
    height = len(canvas)
    width = len(canvas[0]) if height else 0
    raw = bytearray()
    for row in canvas:
        raw.append(0)
        for pixel in row:
            raw.extend(bytes(pixel))

    def chunk(chunk_type: bytes, data: bytes) -> bytes:
        return (
            struct.pack("!I", len(data))
            + chunk_type
            + data
            + struct.pack("!I", zlib.crc32(chunk_type + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b"")
    path.write_bytes(png)


def make_score_vs_outcome_figure(
    baseline_rows: list[dict[str, str]],
    output_path: Path,
) -> dict[str, Any]:
    width, height = 1200, 800
    canvas = create_canvas(width, height, (250, 251, 252))

    for y in range(height):
        shade = int(250 - 30 * (y / max(1, height - 1)))
        for x in range(width):
            canvas[y][x] = [shade, min(255, shade + 2), 255]

    margin_left = 120
    margin_right = 80
    margin_top = 110
    margin_bottom = 120
    plot_w = width - margin_left - margin_right
    plot_h = height - margin_top - margin_bottom

    categories = ["not_implemented_backlog", "attempted_but_unreplayable", "verified"]
    category_labels = {
        "not_implemented_backlog": "No Test",
        "attempted_but_unreplayable": "Attempted",
        "verified": "Verified",
    }
    category_order = {name: idx for idx, name in enumerate(categories)}
    point_colors = {
        "not_implemented_backlog": (110, 123, 139),
        "attempted_but_unreplayable": (208, 109, 46),
        "verified": (24, 130, 92),
    }

    groups: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in baseline_rows:
        label = row.get("revised_outcome_label", "")
        if label in category_order and to_float(row.get("readiness_score")) is not None:
            groups[label].append(row)

    draw_rect(canvas, margin_left, margin_top, margin_left + plot_w, margin_top + plot_h, (255, 255, 255), fill=True)
    draw_rect(canvas, margin_left, margin_top, margin_left + plot_w, margin_top + plot_h, (80, 88, 99), fill=False)

    for tick in range(6):
        score = tick / 5
        y = margin_top + plot_h - int(score * plot_h)
        draw_line(canvas, margin_left, y, margin_left + plot_w, y, (224, 229, 236), thickness=1)
        draw_text(canvas, 20, y - 8, fmt_num(score, 1), (60, 67, 74), scale=2)

    for idx, category in enumerate(categories):
        x = margin_left + int((idx + 0.5) * plot_w / len(categories))
        draw_line(canvas, x, margin_top, x, margin_top + plot_h, (235, 238, 242), thickness=1)
        draw_text(canvas, x - 45, margin_top + plot_h + 20, category_labels[category], (50, 58, 67), scale=2)

    threshold = 0.8
    thresh_y = margin_top + plot_h - int(threshold * plot_h)
    draw_line(canvas, margin_left, thresh_y, margin_left + plot_w, thresh_y, (179, 61, 61), thickness=2)
    draw_text(canvas, margin_left + plot_w - 145, thresh_y - 20, "T 0.8", (179, 61, 61), scale=2)

    summary_rows: list[dict[str, Any]] = []
    for idx, category in enumerate(categories):
        rows = sorted(groups.get(category, []), key=lambda row: (to_float(row.get("readiness_score")) or 0.0, row.get("stable_case_id", "")))
        n = len(rows)
        summary_rows.append(
            {
                "outcome_label": category,
                "count": n,
                "mean_score": round(sum((to_float(r.get("readiness_score")) or 0.0) for r in rows) / n, 6) if n else None,
                "median_score": round(sorted((to_float(r.get("readiness_score")) or 0.0) for r in rows)[n // 2], 6) if n else None,
            }
        )
        for point_idx, row in enumerate(rows):
            score = max(0.0, min(1.0, to_float(row.get("readiness_score")) or 0.0))
            base_x = margin_left + int((idx + 0.5) * plot_w / len(categories))
            jitter_span = 60
            if n <= 1:
                jitter = 0
            else:
                jitter = int((-0.5 + point_idx / (n - 1)) * jitter_span)
            x = base_x + jitter
            y = margin_top + plot_h - int(score * plot_h)
            radius = 8 if boolish(row.get("verified_bool", "")) else 7
            draw_circle(canvas, x, y, radius, point_colors[category])

    draw_text(canvas, 55, 30, "READINESS SCORE VS OUTCOME", (27, 36, 48), scale=3)
    draw_text(canvas, 55, 68, "REVISED TAXONOMY", (68, 76, 86), scale=2)
    draw_text(canvas, 25, margin_top - 32, "SCORE", (50, 58, 67), scale=2)

    legend_x = width - 360
    legend_y = 35
    for idx, category in enumerate(categories):
        cy = legend_y + idx * 30
        draw_circle(canvas, legend_x, cy, 8, point_colors[category])
        draw_text(canvas, legend_x + 18, cy - 7, category_labels[category], (50, 58, 67), scale=2)

    save_png(output_path, canvas)
    return {"path": str(output_path.name), "summary": summary_rows, "threshold": threshold}


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    try:
        safe_print("Resolving upstream artifacts...")
        inputs = resolve_inputs(task_dir)

        safe_print("Reading input files...")
        case_flow_rows = read_csv_rows(inputs["case_flow_summary"])
        linkage_audit = read_json(inputs["linkage_audit"])
        baseline_rows = read_csv_rows(inputs["baseline_comparison"])
        robustness_rows = read_csv_rows(inputs["robustness_summary"])
        taxonomy_rows = read_csv_rows(inputs["outcome_taxonomy_repaired"])
        inferential_tests = read_json(inputs["inferential_tests"])

        safe_print("Building provenance table...")
        provenance_rows = build_provenance_table(case_flow_rows, linkage_audit, taxonomy_rows)
        provenance_fields = [
            "display_order",
            "section",
            "item",
            "count",
            "definition",
            "source",
            "claim_discipline",
        ]
        write_csv(task_dir / "table_provenance_case_flow.csv", provenance_rows, provenance_fields)

        safe_print("Building main comparison table...")
        main_rows, claim_summary = build_main_results_table(inferential_tests, robustness_rows)
        main_fields = [
            "metric_name",
            "method_label",
            "role",
            "default_threshold",
            "auc",
            "auc_ci_low",
            "auc_ci_high",
            "average_precision",
            "accuracy_at_default_threshold",
            "precision_at_default_threshold",
            "recall_at_default_threshold",
            "specificity_at_default_threshold",
            "f1_at_default_threshold",
            "mcc_at_default_threshold",
            "tp_at_default_threshold",
            "fp_at_default_threshold",
            "tn_at_default_threshold",
            "fn_at_default_threshold",
            "fisher_exact_pvalue",
            "best_mcc_over_threshold_sweep",
            "best_threshold_over_sweep",
            "readiness_auc_delta",
            "readiness_vs_this_auc_pvalue",
            "claim_discipline",
            "claim_note",
        ]
        write_csv(task_dir / "table_main_results.csv", main_rows, main_fields)

        safe_print("Building robustness appendix table...")
        robustness_table_rows, research_seed = build_robustness_table(robustness_rows, baseline_rows)
        robustness_fields = [
            "metric_name",
            "method_label",
            "analysis_type",
            "n_rows",
            "threshold_min",
            "threshold_max",
            "necessity_weight_min",
            "necessity_weight_max",
            "auc_min",
            "auc_max",
            "accuracy_min",
            "accuracy_max",
            "mcc_min",
            "mcc_max",
            "false_positive_min",
            "false_positive_max",
            "claim_discipline",
            "interpretation",
        ]
        write_csv(task_dir / "table_robustness_appendix.csv", robustness_table_rows, robustness_fields)

        safe_print("Rendering figure...")
        figure_metadata = make_score_vs_outcome_figure(
            baseline_rows,
            task_dir / "figure_score_vs_outcome.png",
        )

        safe_print("Writing machine-readable summaries...")
        write_json(task_dir / "claim_discipline_summary.json", claim_summary)
        reviewer_mapping = build_reviewer_blocker_mapping(
            linkage_audit,
            taxonomy_rows,
            baseline_rows,
            claim_summary,
        )
        write_json(task_dir / "reviewer_blocker_mapping.json", reviewer_mapping)

        results = {
            "status": "ok",
            "inputs": {key: str(path) for key, path in inputs.items()},
            "outputs": {
                "table_main_results": "table_main_results.csv",
                "table_provenance_case_flow": "table_provenance_case_flow.csv",
                "table_robustness_appendix": "table_robustness_appendix.csv",
                "figure_score_vs_outcome": "figure_score_vs_outcome.png",
                "claim_discipline_summary": "claim_discipline_summary.json",
                "reviewer_blocker_mapping": "reviewer_blocker_mapping.json",
            },
            "n_case_flow_rows": len(case_flow_rows),
            "n_baseline_rows": len(baseline_rows),
            "n_robustness_rows": len(robustness_rows),
            "claim_discipline_counts": dict(Counter(row["claim_discipline"] for row in main_rows)),
            "main_results_preview": main_rows,
            "figure_metadata": figure_metadata,
            "research_seed": research_seed,
        }
        write_json(task_dir / "results.json", results)

        if research_seed:
            write_json(task_dir / "research_seed.json", research_seed)

        safe_print("Completed.")
        return 0
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
        write_json(task_dir / "results.json", error_payload)
        safe_print(f"ERROR: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())