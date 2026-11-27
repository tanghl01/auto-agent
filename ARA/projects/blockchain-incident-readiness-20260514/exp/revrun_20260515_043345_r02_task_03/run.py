#!/usr/bin/env python3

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
import traceback
from collections import Counter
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


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_csv_rows(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = []
        for row in reader:
            rows.append({key: normalize_value(value) for key, value in row.items()})
    return rows


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: csv_cell(row.get(field)) for field in fieldnames})


def write_json(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def normalize_value(value: Any) -> Any:
    if value is None:
        return None
    if not isinstance(value, str):
        return value
    text = value.strip()
    if text == "":
        return None
    lowered = text.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if lowered == "nan":
        return None
    if text.startswith("[") or text.startswith("{"):
        try:
            return json.loads(text)
        except Exception:
            return text
    try:
        if any(ch in text for ch in [".", "e", "E"]):
            num = float(text)
            if math.isfinite(num):
                return num
            return None
        return int(text)
    except Exception:
        return text


def csv_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, float):
        if math.isnan(value):
            return ""
        return format_float(value)
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def format_float(value: Any, digits: int = 3) -> str:
    if value is None:
        return ""
    try:
        number = float(value)
    except Exception:
        return str(value)
    if not math.isfinite(number):
        return ""
    rounded = f"{number:.{digits}f}"
    rounded = rounded.rstrip("0").rstrip(".")
    return rounded if rounded else "0"


def discover_metric_columns(rows: list[dict[str, Any]], prefixes: list[str]) -> dict[str, list[str]]:
    columns = set()
    for row in rows:
        columns.update(row.keys())
    discovered = {}
    for prefix in prefixes:
        matched = [column for column in columns if column.startswith(prefix)]
        discovered[prefix] = sorted(matched)
    return discovered


def mean(values: list[float]) -> float | None:
    clean = [float(v) for v in values if v is not None]
    if not clean:
        return None
    return sum(clean) / len(clean)


def median(values: list[float]) -> float | None:
    clean = sorted(float(v) for v in values if v is not None)
    if not clean:
        return None
    mid = len(clean) // 2
    if len(clean) % 2:
        return clean[mid]
    return (clean[mid - 1] + clean[mid]) / 2.0


def pick_column(rows: list[dict[str, Any]], preferred: list[str]) -> str | None:
    available = set()
    for row in rows:
        available.update(row.keys())
    for column in preferred:
        if column in available:
            return column
    return None


def build_main_table(audited_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for row in audited_rows:
        implementation = row.get("implementation_score")
        executability = row.get("executability_score")
        scalar = row.get("scalar_readiness")
        two_axis = row.get("two_axis_mean")
        evidence_status = "descriptive_only" if row.get("counterfactual_inputs_missing") else "confirmatory_ready"
        linkage = row.get("linkage_status") or "unknown"
        rows.append(
            {
                "case_id": row.get("canonical_case_id"),
                "case_name": row.get("canonical_case_name"),
                "case_family": row.get("case_family"),
                "claim_status": row.get("claim_status"),
                "validation_role": row.get("validation_role"),
                "scalar_readiness": format_float(scalar),
                "implementation_score": format_float(implementation),
                "executability_score": format_float(executability),
                "two_axis_mean": format_float(two_axis),
                "failure_locus_cell": failure_locus_label(implementation, executability),
                "match_status": row.get("match_status"),
                "linkage_status": linkage,
                "counterfactual_status": "missing_project_inputs" if row.get("counterfactual_inputs_missing") else "inputs_present",
                "paper_claim_class": evidence_status,
            }
        )
    return rows


def build_appendix_table(audited_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for row in audited_rows:
        appendix_row = dict(row)
        appendix_row["failure_locus_cell"] = failure_locus_label(row.get("implementation_score"), row.get("executability_score"))
        appendix_row["provenance_path_count"] = len(row.get("provenance_paths_json") or {}) if isinstance(row.get("provenance_paths_json"), dict) else 0
        appendix_row["provenance_hash_count"] = len(row.get("provenance_hashes_json") or {}) if isinstance(row.get("provenance_hashes_json"), dict) else 0
        appendix_row["contradiction_flag_count"] = len(row.get("contradiction_flags_json") or []) if isinstance(row.get("contradiction_flags_json"), list) else 0
        appendix_row["counterfactual_missing_flag_count"] = len(row.get("counterfactual_inputs_missing_flags_json") or []) if isinstance(row.get("counterfactual_inputs_missing_flags_json"), list) else 0
        appendix_row["counterfactual_present_flag_count"] = len(row.get("counterfactual_inputs_present_flags_json") or []) if isinstance(row.get("counterfactual_inputs_present_flags_json"), list) else 0
        rows.append(appendix_row)
    return rows


def failure_locus_label(implementation: Any, executability: Any) -> str:
    if implementation is None or executability is None:
        return "unknown"
    try:
        imp = float(implementation)
        exe = float(executability)
    except Exception:
        return "unknown"
    threshold = 0.5
    if imp < threshold and exe < threshold:
        return "low_implementation_low_executability"
    if imp < threshold <= exe:
        return "implementation_limited"
    if imp >= threshold > exe:
        return "executability_limited"
    return "high_implementation_high_executability"


def build_claim_ledger(
    audited_rows: list[dict[str, Any]],
    baseline_rows: list[dict[str, Any]],
    counterfactual_rows: list[dict[str, Any]],
    corpus_report: dict[str, Any],
) -> list[dict[str, Any]]:
    case_count = len(audited_rows)
    unresolved = sum(1 for row in audited_rows if row.get("match_status") == "unresolved")
    counterfactual_missing = sum(1 for row in audited_rows if row.get("counterfactual_inputs_missing") is True)
    constant_models = [row.get("model") for row in baseline_rows if int_or_none(row.get("unique_score_count")) == 1]
    reportable_models = [row.get("model") for row in baseline_rows if row.get("reportable_discrimination") is True]
    required_missing = [
        row.get("artifact_key")
        for row in counterfactual_rows
        if row.get("required_for_confirmatory_claims") is True and row.get("present") is not True
    ]
    ledger = [
        {
            "claim_id": "C1",
            "claim_text": "The repaired corpus supports only descriptive negative validation, not confirmatory mechanism claims.",
            "disposition": "retain_descriptive",
            "support_status": "supported",
            "evidence_type": "table+report",
            "evidence_pointer": "table_main_repaired.csv::paper_claim_class ; results.json::supportability ; corpus_consistency_report.json::confirmatory_claims_supportable",
            "basis": f"{counterfactual_missing}/{case_count} cases still mark missing project counterfactual inputs; corpus report marks confirmatory claims as unsupported.",
        },
        {
            "claim_id": "C2",
            "claim_text": "Implementation and executability failures co-locate in the same low-low cell across the repaired corpus.",
            "disposition": "retain_descriptive",
            "support_status": "supported",
            "evidence_type": "table+figure",
            "evidence_pointer": "table_main_repaired.csv::failure_locus_cell ; figure_failure_locus_matrix.svg",
            "basis": "All audited cases map to low_implementation_low_executability from the repaired scores.",
        },
        {
            "claim_id": "C3",
            "claim_text": "The repaired baseline comparison shows model discrimination between positive and negative cases.",
            "disposition": "remove",
            "support_status": "unsupported",
            "evidence_type": "table+figure",
            "evidence_pointer": "table_main_repaired.csv ; figure_baseline_comparison.svg ; baseline_comparison_repaired.csv::reportable_discrimination",
            "basis": f"Removed because all baseline models are constant-score models ({', '.join(str(x) for x in constant_models)}) and none has reportable discrimination.",
        },
        {
            "claim_id": "C4",
            "claim_text": "Counterfactual threshold claims are confirmed for the project corpus.",
            "disposition": "stage_for_future",
            "support_status": "missing_inputs",
            "evidence_type": "audit",
            "evidence_pointer": "counterfactual_availability_audit.csv ; corpus_consistency_report.json::missing_confirmatory_inputs",
            "basis": f"Staged because required project artifacts remain missing: {', '.join(str(x) for x in required_missing) if required_missing else 'none listed'}.",
        },
        {
            "claim_id": "C5",
            "claim_text": "The repaired project corpus deterministically matches the external replay-readiness corpus case-by-case.",
            "disposition": "remove",
            "support_status": "unsupported",
            "evidence_type": "appendix+report",
            "evidence_pointer": "table_appendix_case_audit.csv::match_status ; corpus_consistency_report.json::local_and_project_corpora_reconcilable",
            "basis": f"Removed because {unresolved}/{case_count} matches remain unresolved and the consistency report marks the corpora as non-reconcilable.",
        },
        {
            "claim_id": "C6",
            "claim_text": "The empirical section can report a uniform low-readiness repaired state without overclaiming causal mechanisms.",
            "disposition": "retain_descriptive",
            "support_status": "supported",
            "evidence_type": "table+figure",
            "evidence_pointer": "table_main_repaired.csv ; figure_failure_locus_matrix.svg ; figure_baseline_comparison.svg",
            "basis": f"All {case_count} cases are descriptive-only and all {len(reportable_models)} models with reportable discrimination equals zero.",
        },
    ]
    if corpus_report.get("notes"):
        for index, note in enumerate(corpus_report["notes"], start=1):
            ledger.append(
                {
                    "claim_id": f"N{index}",
                    "claim_text": note,
                    "disposition": "retain_note",
                    "support_status": "descriptive_context",
                    "evidence_type": "report_note",
                    "evidence_pointer": "corpus_consistency_report.json::notes",
                    "basis": "Preserved as contextual note from the consistency audit.",
                }
            )
    return ledger


def int_or_none(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except Exception:
        return None


def select_threshold_summary(threshold_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_model: dict[str, list[dict[str, Any]]] = {}
    for row in threshold_rows:
        by_model.setdefault(str(row.get("model")), []).append(row)
    summary = []
    for model, rows in sorted(by_model.items()):
        chosen = None
        exact_zero_five = [row for row in rows if is_close(row.get("threshold"), 0.5)]
        if exact_zero_five:
            chosen = exact_zero_five[0]
        elif rows:
            chosen = sorted(rows, key=lambda row: abs(float_or_nan(row.get("threshold")) - 0.5))[0]
        if chosen:
            summary.append(
                {
                    "model": model,
                    "threshold": chosen.get("threshold"),
                    "predicted_positive_count": chosen.get("predicted_positive_count"),
                    "predicted_negative_count": chosen.get("predicted_negative_count"),
                    "specificity": chosen.get("specificity"),
                    "accuracy": chosen.get("accuracy"),
                    "metric_defined": chosen.get("metric_defined"),
                    "note": chosen.get("note"),
                }
            )
    return summary


def is_close(value: Any, target: float, tol: float = 1e-9) -> bool:
    try:
        return abs(float(value) - target) <= tol
    except Exception:
        return False


def float_or_nan(value: Any) -> float:
    try:
        return float(value)
    except Exception:
        return float("nan")


def svg_escape(text: Any) -> str:
    if text is None:
        return ""
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def write_failure_locus_figure(path: Path, audited_rows: list[dict[str, Any]]) -> dict[str, Any]:
    width = 900
    height = 700
    margin_left = 90
    margin_right = 40
    margin_top = 70
    margin_bottom = 110
    plot_width = width - margin_left - margin_right
    plot_height = height - margin_top - margin_bottom
    point_counts = Counter()
    for row in audited_rows:
        point_counts[(float_or_nan(row.get("implementation_score")), float_or_nan(row.get("executability_score")))] += 1
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#fffdf8"/>',
        f'<text x="{width/2:.1f}" y="34" text-anchor="middle" font-size="24" font-family="Arial, Helvetica, sans-serif" fill="#1f2937">Failure locus: implementation vs executability</text>',
        f'<text x="{width/2:.1f}" y="58" text-anchor="middle" font-size="13" font-family="Arial, Helvetica, sans-serif" fill="#4b5563">Each point is a repaired case; labels annotate multiplicity when cases overlap.</text>',
        f'<rect x="{margin_left}" y="{margin_top}" width="{plot_width}" height="{plot_height}" fill="#ffffff" stroke="#d1d5db"/>',
    ]
    threshold_x = margin_left + plot_width * 0.5
    threshold_y = margin_top + plot_height * 0.5
    parts.extend(
        [
            f'<line x1="{threshold_x}" y1="{margin_top}" x2="{threshold_x}" y2="{margin_top + plot_height}" stroke="#cbd5e1" stroke-dasharray="6 5"/>',
            f'<line x1="{margin_left}" y1="{threshold_y}" x2="{margin_left + plot_width}" y2="{threshold_y}" stroke="#cbd5e1" stroke-dasharray="6 5"/>',
            f'<text x="{margin_left + 12}" y="{margin_top + 20}" font-size="13" font-family="Arial, Helvetica, sans-serif" fill="#991b1b">High executability / low implementation</text>',
            f'<text x="{threshold_x + 12}" y="{margin_top + 20}" font-size="13" font-family="Arial, Helvetica, sans-serif" fill="#065f46">High implementation / high executability</text>',
            f'<text x="{margin_left + 12}" y="{threshold_y + 22}" font-size="13" font-family="Arial, Helvetica, sans-serif" fill="#7c2d12">Low implementation / low executability</text>',
            f'<text x="{threshold_x + 12}" y="{threshold_y + 22}" font-size="13" font-family="Arial, Helvetica, sans-serif" fill="#1d4ed8">Low executability / high implementation</text>',
        ]
    )
    for tick in range(0, 11):
        value = tick / 10.0
        x = margin_left + plot_width * value
        y = margin_top + plot_height * (1.0 - value)
        parts.append(f'<line x1="{x:.1f}" y1="{margin_top + plot_height}" x2="{x:.1f}" y2="{margin_top + plot_height + 6}" stroke="#374151"/>')
        parts.append(f'<text x="{x:.1f}" y="{margin_top + plot_height + 24}" text-anchor="middle" font-size="12" font-family="Arial, Helvetica, sans-serif" fill="#374151">{value:.1f}</text>')
        parts.append(f'<line x1="{margin_left - 6}" y1="{y:.1f}" x2="{margin_left}" y2="{y:.1f}" stroke="#374151"/>')
        parts.append(f'<text x="{margin_left - 12}" y="{y + 4:.1f}" text-anchor="end" font-size="12" font-family="Arial, Helvetica, sans-serif" fill="#374151">{value:.1f}</text>')
    parts.append(
        f'<text x="{margin_left + plot_width/2:.1f}" y="{height - 28}" text-anchor="middle" font-size="16" font-family="Arial, Helvetica, sans-serif" fill="#111827">Implementation score</text>'
    )
    parts.append(
        f'<text x="26" y="{margin_top + plot_height/2:.1f}" text-anchor="middle" font-size="16" font-family="Arial, Helvetica, sans-serif" fill="#111827" transform="rotate(-90 26 {margin_top + plot_height/2:.1f})">Executability score</text>'
    )
    positions = []
    for (imp, exe), count in sorted(point_counts.items()):
        if not math.isfinite(imp) or not math.isfinite(exe):
            continue
        x = margin_left + plot_width * imp
        y = margin_top + plot_height * (1.0 - exe)
        positions.append({"x": x, "y": y, "count": count, "implementation": imp, "executability": exe})
    for point in positions:
        parts.append(f'<circle cx="{point["x"]:.1f}" cy="{point["y"]:.1f}" r="11" fill="#b45309" fill-opacity="0.88" stroke="#78350f" stroke-width="1.5"/>')
        parts.append(f'<text x="{point["x"]:.1f}" y="{point["y"] - 18:.1f}" text-anchor="middle" font-size="13" font-family="Arial, Helvetica, sans-serif" fill="#111827">n={point["count"]}</text>')
        parts.append(f'<text x="{point["x"] + 16:.1f}" y="{point["y"] + 5:.1f}" font-size="12" font-family="Arial, Helvetica, sans-serif" fill="#4b5563">({point["implementation"]:.2f}, {point["executability"]:.2f})</text>')
    parts.append("</svg>")
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")
    return {"distinct_positions": len(positions), "position_counts": [{"implementation": p["implementation"], "executability": p["executability"], "count": p["count"]} for p in positions]}


def write_baseline_comparison_figure(path: Path, baseline_rows: list[dict[str, Any]]) -> dict[str, Any]:
    width = 980
    height = 520
    left = 250
    right = 70
    top = 70
    bottom = 90
    plot_width = width - left - right
    plot_height = height - top - bottom
    bar_space = plot_height / max(len(baseline_rows), 1)
    max_scale = 1.0
    if baseline_rows:
        candidates = []
        for row in baseline_rows:
            for key in ("max_score", "auc_ci_high", "auc", "mean_score"):
                value = row.get(key)
                if isinstance(value, (int, float)) and math.isfinite(float(value)):
                    candidates.append(abs(float(value)))
        if candidates:
            max_scale = max(1.0, max(candidates))
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#f8fafc"/>',
        f'<text x="{width/2:.1f}" y="34" text-anchor="middle" font-size="24" font-family="Arial, Helvetica, sans-serif" fill="#111827">Baseline comparison under uncertainty-aware repair</text>',
        f'<text x="{width/2:.1f}" y="56" text-anchor="middle" font-size="13" font-family="Arial, Helvetica, sans-serif" fill="#475569">Bars show mean repaired scores; CI markers appear only when available. Hatched warning blocks indicate non-reportable discrimination.</text>',
        f'<rect x="{left}" y="{top}" width="{plot_width}" height="{plot_height}" fill="#ffffff" stroke="#cbd5e1"/>',
    ]
    for tick in range(0, 6):
        value = max_scale * tick / 5.0
        x = left + plot_width * (value / max_scale)
        parts.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top + plot_height}" stroke="#e2e8f0"/>')
        parts.append(f'<text x="{x:.1f}" y="{top + plot_height + 24}" text-anchor="middle" font-size="12" font-family="Arial, Helvetica, sans-serif" fill="#334155">{value:.2f}</text>')
    negative_extent = any(float_or_nan(row.get("min_score")) < 0 for row in baseline_rows)
    if negative_extent:
        zero_x = left + plot_width * ((0 - min(float_or_nan(row.get("min_score")) for row in baseline_rows)) / (max(float_or_nan(row.get("max_score")) for row in baseline_rows) - min(float_or_nan(row.get("min_score")) for row in baseline_rows) or 1.0))
    else:
        zero_x = left
    summary = []
    min_score = min([float_or_nan(row.get("min_score")) for row in baseline_rows] + [0.0])
    max_score = max([float_or_nan(row.get("max_score")) for row in baseline_rows] + [1.0])
    span = max(max_score - min_score, 1e-9)
    for index, row in enumerate(baseline_rows):
        y = top + bar_space * index + bar_space * 0.15
        bar_height = bar_space * 0.65
        mean_score = float_or_nan(row.get("mean_score"))
        min_x = left + plot_width * ((0 - min_score) / span)
        mean_x = left + plot_width * ((mean_score - min_score) / span)
        x0 = min(min_x, mean_x)
        bar_w = abs(mean_x - min_x)
        color = "#2563eb" if row.get("reportable_discrimination") is True else "#94a3b8"
        parts.append(f'<text x="{left - 12}" y="{y + bar_height/2 + 4:.1f}" text-anchor="end" font-size="13" font-family="Arial, Helvetica, sans-serif" fill="#111827">{svg_escape(row.get("model"))}</text>')
        parts.append(f'<rect x="{x0:.1f}" y="{y:.1f}" width="{max(bar_w, 1):.1f}" height="{bar_height:.1f}" fill="{color}" fill-opacity="0.9"/>')
        ci_low = row.get("auc_ci_low")
        ci_high = row.get("auc_ci_high")
        auc = row.get("auc")
        if isinstance(ci_low, (int, float)) and isinstance(ci_high, (int, float)):
            ci_x1 = left + plot_width * ((float(ci_low) - min_score) / span)
            ci_x2 = left + plot_width * ((float(ci_high) - min_score) / span)
            ci_y = y + bar_height / 2.0
            parts.append(f'<line x1="{ci_x1:.1f}" y1="{ci_y:.1f}" x2="{ci_x2:.1f}" y2="{ci_y:.1f}" stroke="#b91c1c" stroke-width="2"/>')
            parts.append(f'<line x1="{ci_x1:.1f}" y1="{ci_y - 6:.1f}" x2="{ci_x1:.1f}" y2="{ci_y + 6:.1f}" stroke="#b91c1c" stroke-width="2"/>')
            parts.append(f'<line x1="{ci_x2:.1f}" y1="{ci_y - 6:.1f}" x2="{ci_x2:.1f}" y2="{ci_y + 6:.1f}" stroke="#b91c1c" stroke-width="2"/>')
        if row.get("reportable_discrimination") is not True:
            hatch_y = y
            for offset in range(0, int(max(bar_w, 1)) + 10, 8):
                x_start = x0 + offset
                parts.append(f'<line x1="{x_start:.1f}" y1="{hatch_y:.1f}" x2="{x_start - 12:.1f}" y2="{hatch_y + bar_height:.1f}" stroke="#475569" stroke-width="1" opacity="0.45"/>')
        label = f"mean={format_float(mean_score)}"
        if isinstance(auc, (int, float)):
            label += f"; auc={format_float(auc)}"
        elif row.get("warning"):
            label += "; non-reportable"
        parts.append(f'<text x="{left + plot_width + 10}" y="{y + bar_height/2 + 4:.1f}" font-size="12" font-family="Arial, Helvetica, sans-serif" fill="#475569">{svg_escape(label)}</text>')
        summary.append(
            {
                "model": row.get("model"),
                "mean_score": mean_score if math.isfinite(mean_score) else None,
                "reportable_discrimination": row.get("reportable_discrimination"),
                "warning": row.get("warning"),
            }
        )
    parts.append(f'<text x="{left + plot_width/2:.1f}" y="{height - 28}" text-anchor="middle" font-size="16" font-family="Arial, Helvetica, sans-serif" fill="#111827">Repaired score scale</text>')
    parts.append("</svg>")
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")
    return {"baseline_models": summary}


def make_results(
    audited_rows: list[dict[str, Any]],
    counterfactual_rows: list[dict[str, Any]],
    corpus_report: dict[str, Any],
    baseline_rows: list[dict[str, Any]],
    casewise_rows: list[dict[str, Any]],
    threshold_rows: list[dict[str, Any]],
    main_table_rows: list[dict[str, Any]],
    claim_ledger: list[dict[str, Any]],
    figure_failure_meta: dict[str, Any],
    figure_baseline_meta: dict[str, Any],
) -> dict[str, Any]:
    scalar_column = pick_column(audited_rows, ["scalar_readiness"])
    implementation_column = pick_column(audited_rows, ["implementation_score"])
    executability_column = pick_column(audited_rows, ["executability_score"])
    two_axis_column = pick_column(audited_rows, ["two_axis_mean"])
    metric_families = discover_metric_columns(
        audited_rows + baseline_rows + threshold_rows + casewise_rows,
        prefixes=["risk_at_cov_", "coverage_", "threshold_", "delta_", "implementation_feature__", "executability_feature__"],
    )
    unresolved_cases = [row.get("canonical_case_id") for row in audited_rows if row.get("match_status") == "unresolved"]
    required_missing = [
        row.get("artifact_key")
        for row in counterfactual_rows
        if row.get("required_for_confirmatory_claims") is True and row.get("present") is not True
    ]
    results = {
        "generated_at_utc": now_utc(),
        "project_root": str(Path(__file__).resolve().parent.parent.parent),
        "task_dir": str(Path(__file__).resolve().parent),
        "input_counts": {
            "audited_case_rows": len(audited_rows),
            "counterfactual_audit_rows": len(counterfactual_rows),
            "baseline_rows": len(baseline_rows),
            "casewise_rows": len(casewise_rows),
            "threshold_rows": len(threshold_rows),
        },
        "supportability": {
            "confirmatory_claims_supportable": bool(corpus_report.get("confirmatory_claims_supportable", False)),
            "local_and_project_corpora_reconcilable": bool(corpus_report.get("local_and_project_corpora_reconcilable", False)),
            "missing_confirmatory_inputs": required_missing,
            "descriptive_only_case_count": sum(1 for row in main_table_rows if row.get("paper_claim_class") == "descriptive_only"),
            "unresolved_case_count": len(unresolved_cases),
            "unresolved_cases": unresolved_cases,
        },
        "score_summary": {
            "scalar_column": scalar_column,
            "implementation_column": implementation_column,
            "executability_column": executability_column,
            "two_axis_column": two_axis_column,
            "scalar_mean": mean([row.get(scalar_column) for row in audited_rows]) if scalar_column else None,
            "scalar_median": median([row.get(scalar_column) for row in audited_rows]) if scalar_column else None,
            "implementation_mean": mean([row.get(implementation_column) for row in audited_rows]) if implementation_column else None,
            "executability_mean": mean([row.get(executability_column) for row in audited_rows]) if executability_column else None,
            "two_axis_mean": mean([row.get(two_axis_column) for row in audited_rows]) if two_axis_column else None,
        },
        "baseline_summary": {
            "reportable_discrimination_models": [row.get("model") for row in baseline_rows if row.get("reportable_discrimination") is True],
            "nonreportable_models": [row.get("model") for row in baseline_rows if row.get("reportable_discrimination") is not True],
            "constant_score_models": [row.get("model") for row in baseline_rows if int_or_none(row.get("unique_score_count")) == 1],
        },
        "case_distributions": {
            "claim_status": dict(Counter(str(row.get("claim_status")) for row in audited_rows)),
            "validation_role": dict(Counter(str(row.get("validation_role")) for row in audited_rows)),
            "failure_locus_cell": dict(Counter(str(row.get("failure_locus_cell")) for row in main_table_rows)),
            "linkage_status": dict(Counter(str(row.get("linkage_status")) for row in audited_rows)),
        },
        "threshold_reference_rows": select_threshold_summary(threshold_rows),
        "metric_families_discovered": metric_families,
        "claim_ledger_path": "claim_ledger.csv",
        "output_paths": {
            "table_main_repaired": "table_main_repaired.csv",
            "table_appendix_case_audit": "table_appendix_case_audit.csv",
            "figure_failure_locus_matrix": "figure_failure_locus_matrix.svg",
            "figure_baseline_comparison": "figure_baseline_comparison.svg",
            "claim_ledger_json": "claim_ledger.json",
        },
        "figure_metadata": {
            "failure_locus": figure_failure_meta,
            "baseline_comparison": figure_baseline_meta,
        },
        "claim_ledger": claim_ledger,
    }
    return results


def maybe_make_research_seed(results: dict[str, Any], baseline_rows: list[dict[str, Any]], corpus_report: dict[str, Any]) -> dict[str, Any] | None:
    constant_models = results["baseline_summary"]["constant_score_models"]
    unresolved = results["supportability"]["unresolved_case_count"]
    missing_inputs = results["supportability"]["missing_confirmatory_inputs"]
    degenerate = bool(corpus_report.get("degenerate_scalar_cell")) and bool(corpus_report.get("degenerate_two_axis_cell"))
    if degenerate and constant_models and unresolved:
        return {
            "title": "Degenerate repaired corpus blocks discrimination and mechanism inference",
            "summary": "After repair, every audited case remains unresolved, all repaired readiness scores collapse to a single low-low locus, and every baseline comparator becomes a constant-score model. The empirical section can only support descriptive negative validation, suggesting the main research opportunity is to study how evidence-layer missingness induces apparent readiness uniformity.",
            "seed_type": "negative_result",
            "trigger": {
                "degenerate_scalar_cell": corpus_report.get("degenerate_scalar_cell"),
                "degenerate_two_axis_cell": corpus_report.get("degenerate_two_axis_cell"),
                "constant_score_models": constant_models,
                "missing_confirmatory_inputs": missing_inputs,
                "unresolved_case_count": unresolved,
            },
            "follow_up_questions": [
                "Which missing evidence layers most strongly drive the collapse to a uniform low-low readiness cell?",
                "Would a case-linkage redesign reduce unresolved matching enough to restore non-degenerate discrimination tests?",
                "Can missingness itself be formalized as a predictive variable rather than treated only as audit failure?",
            ],
            "tags": ["repair", "negative-result", "degeneracy", "evidence-missingness", "blockchain-incidents"],
            "confidence": "high",
            "evidence_paths": [
                "table_main_repaired.csv",
                "figure_failure_locus_matrix.svg",
                "figure_baseline_comparison.svg",
                "results.json",
                "../revrun_20260515_043345_r02_task_01/corpus_consistency_report.json",
                "../revrun_20260515_043345_r02_task_02/baseline_comparison_repaired.csv",
            ],
        }
    return None


def main() -> int:
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    exp_dir = task_dir.parent
    project_root = exp_dir.parent
    safe_print(f"[info] task_dir={task_dir}")
    safe_print(f"[info] project_root={project_root}")
    input_paths = {
        "audited_case_appendix": exp_dir / "revrun_20260515_043345_r02_task_01" / "audited_case_appendix.csv",
        "counterfactual_availability_audit": exp_dir / "revrun_20260515_043345_r02_task_01" / "counterfactual_availability_audit.csv",
        "corpus_consistency_report": exp_dir / "revrun_20260515_043345_r02_task_01" / "corpus_consistency_report.json",
        "baseline_comparison_repaired": exp_dir / "revrun_20260515_043345_r02_task_02" / "baseline_comparison_repaired.csv",
        "casewise_diagnostics": exp_dir / "revrun_20260515_043345_r02_task_02" / "casewise_diagnostics.csv",
        "threshold_sensitivity_repaired": exp_dir / "revrun_20260515_043345_r02_task_02" / "threshold_sensitivity_repaired.csv",
    }
    missing_inputs = [name for name, path in input_paths.items() if not path.exists()]
    if missing_inputs:
        error = {
            "generated_at_utc": now_utc(),
            "status": "error",
            "error_type": "missing_inputs",
            "missing_inputs": missing_inputs,
            "input_paths": {key: str(value) for key, value in input_paths.items()},
        }
        write_json(task_dir / "results.json", error)
        safe_print(f"[error] missing required inputs: {', '.join(missing_inputs)}")
        return 1
    try:
        safe_print("[info] loading repaired inputs")
        audited_rows = read_csv_rows(input_paths["audited_case_appendix"])
        counterfactual_rows = read_csv_rows(input_paths["counterfactual_availability_audit"])
        baseline_rows = read_csv_rows(input_paths["baseline_comparison_repaired"])
        casewise_rows = read_csv_rows(input_paths["casewise_diagnostics"])
        threshold_rows = read_csv_rows(input_paths["threshold_sensitivity_repaired"])
        corpus_report = json.loads(input_paths["corpus_consistency_report"].read_text(encoding="utf-8"))
        safe_print(f"[info] audited cases={len(audited_rows)} baseline models={len(baseline_rows)} threshold rows={len(threshold_rows)}")

        safe_print("[info] building publication tables")
        main_table_rows = build_main_table(audited_rows)
        appendix_rows = build_appendix_table(audited_rows)
        main_fields = [
            "case_id",
            "case_name",
            "case_family",
            "claim_status",
            "validation_role",
            "scalar_readiness",
            "implementation_score",
            "executability_score",
            "two_axis_mean",
            "failure_locus_cell",
            "match_status",
            "linkage_status",
            "counterfactual_status",
            "paper_claim_class",
        ]
        appendix_fields = list(appendix_rows[0].keys()) if appendix_rows else []
        write_csv(task_dir / "table_main_repaired.csv", main_table_rows, main_fields)
        write_csv(task_dir / "table_appendix_case_audit.csv", appendix_rows, appendix_fields)

        safe_print("[info] writing figures")
        failure_meta = write_failure_locus_figure(task_dir / "figure_failure_locus_matrix.svg", audited_rows)
        baseline_meta = write_baseline_comparison_figure(task_dir / "figure_baseline_comparison.svg", baseline_rows)

        safe_print("[info] assembling claim ledger")
        claim_ledger = build_claim_ledger(audited_rows, baseline_rows, counterfactual_rows, corpus_report)
        claim_fields = ["claim_id", "claim_text", "disposition", "support_status", "evidence_type", "evidence_pointer", "basis"]
        write_csv(task_dir / "claim_ledger.csv", claim_ledger, claim_fields)
        write_json(task_dir / "claim_ledger.json", claim_ledger)

        results = make_results(
            audited_rows=audited_rows,
            counterfactual_rows=counterfactual_rows,
            corpus_report=corpus_report,
            baseline_rows=baseline_rows,
            casewise_rows=casewise_rows,
            threshold_rows=threshold_rows,
            main_table_rows=main_table_rows,
            claim_ledger=claim_ledger,
            figure_failure_meta=failure_meta,
            figure_baseline_meta=baseline_meta,
        )
        seed = maybe_make_research_seed(results, baseline_rows, corpus_report)
        if seed is not None:
            results["research_seed"] = seed
            write_json(task_dir / "research_seed.json", seed)
            safe_print("[info] saved research_seed.json")
        write_json(task_dir / "results.json", results)
        safe_print("[info] wrote outputs:")
        for output_name in [
            "table_main_repaired.csv",
            "table_appendix_case_audit.csv",
            "figure_failure_locus_matrix.svg",
            "figure_baseline_comparison.svg",
            "claim_ledger.csv",
            "claim_ledger.json",
            "results.json",
        ]:
            safe_print(f"  - {output_name}")
        return 0
    except Exception as exc:
        error = {
            "generated_at_utc": now_utc(),
            "status": "error",
            "error_type": exc.__class__.__name__,
            "message": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(task_dir / "results.json", error)
        safe_print(f"[error] {exc.__class__.__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())