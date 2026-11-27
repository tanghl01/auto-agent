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
import traceback
from collections import Counter, defaultdict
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


try:
    import pandas as pd  # type: ignore
except Exception:
    pd = None


PROJECT_RUN_PREFIX = "revrun_20260515_043345_r03"


def to_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    text = str(value).strip().lower()
    return text in {"1", "true", "yes", "y"}


def to_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if math.isnan(value) if isinstance(value, float) else False:
            return None
        return float(value)
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null"}:
        return None
    try:
        return float(text)
    except Exception:
        return None


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "null"}:
        return ""
    return text


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_table(path: Path) -> list[dict[str, Any]]:
    if pd is not None:
        df = pd.read_csv(path)
        df = df.where(df.notna(), None)
        return df.to_dict(orient="records")
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_table(path: Path, rows: list[dict[str, Any]], columns: list[str]) -> None:
    if pd is not None:
        df = pd.DataFrame(rows)
        for column in columns:
            if column not in df.columns:
                df[column] = None
        df = df.loc[:, columns]
        df.to_csv(path, index=False)
        return
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column) for column in columns})


def discover_metric_families(columns: list[str]) -> dict[str, list[str]]:
    families = {
        "risk_at_cov_": [],
        "coverage_": [],
        "threshold_": [],
        "delta_": [],
        "implementation_feature__": [],
        "executability_feature__": [],
    }
    for column in columns:
        for prefix in families:
            if column.startswith(prefix):
                families[prefix].append(column)
    for prefix in families:
        families[prefix] = sorted(families[prefix])
    return families


def case_label(case_id: str) -> str:
    base = normalize_text(case_id)
    if not base:
        return "Unknown case"
    return " ".join(part.capitalize() if not part.isupper() else part for part in base.replace("--", " - ").replace("-", " ").split())


def claim_status_from_gate(gate: dict[str, Any]) -> str:
    if to_bool(gate.get("confirmatory_claims_allowed")):
        return "confirmatory"
    if to_bool(gate.get("downgrade_to_descriptive")):
        return "descriptive"
    return "removed"


def validation_role_from_outcome(outcome: str) -> str:
    outcome_norm = normalize_text(outcome)
    if outcome_norm == "verified":
        return "positive_validation"
    if outcome_norm:
        return "descriptive_negative_validation"
    return "unknown_validation"


def failure_cell(implementation: float | None, executability: float | None, threshold: float = 0.5) -> str:
    impl_high = (implementation or 0.0) >= threshold
    exec_high = (executability or 0.0) >= threshold
    if impl_high and exec_high:
        return "high_implementation_high_executability"
    if impl_high and not exec_high:
        return "high_implementation_low_executability"
    if not impl_high and exec_high:
        return "low_implementation_high_executability"
    return "low_implementation_low_executability"


def summarize_counterfactual_status(case_row: dict[str, Any], gate: dict[str, Any]) -> str:
    if to_bool(case_row.get("counterfactual_case_level_available")):
        return "case_level_available"
    if to_bool(case_row.get("has_any_missing_staged_inputs")):
        return "missing_project_inputs"
    if not to_bool(gate.get("counterfactual_case_level_available", False)):
        return "aggregate_only_not_case_usable"
    return "not_available"


def linkage_status(case_row: dict[str, Any]) -> str:
    join_status = normalize_text(case_row.get("join_status"))
    assumptions = normalize_text(case_row.get("matched__match_assumptions"))
    if "fallback" in assumptions or "guess" in assumptions or join_status == "matched":
        return "linked_with_fallback_sources"
    if join_status:
        return f"linked_{join_status}"
    return "unlinked"


def match_status(case_row: dict[str, Any], consistency: dict[str, Any]) -> str:
    contradictions = normalize_text(case_row.get("contradiction_flags"))
    if contradictions:
        return "matched_with_contradictions"
    if to_bool(case_row.get("matched_case_present")) and to_bool(case_row.get("per_case_present")):
        reconcilable = consistency.get("local_and_project_corpora_reconcilable")
        if reconcilable is False:
            return "unresolved"
        return "matched"
    return "missing_match"


def json_compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True, sort_keys=True)


def svg_escape(text: Any) -> str:
    text = normalize_text(text)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def save_svg(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")


def build_failure_locus_svg(rows: list[dict[str, Any]], path: Path) -> dict[str, Any]:
    width = 900
    height = 640
    margin_left = 110
    margin_bottom = 90
    plot_x = margin_left
    plot_y = 50
    plot_w = 680
    plot_h = 470
    colors = {
        "verified": "#1b9e77",
        "attempted": "#d95f02",
        "not_implemented": "#7570b3",
        "unknown": "#666666",
    }
    grouped: dict[tuple[float, float], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        impl = round(float(row.get("implementation_score") or 0.0), 4)
        exe = round(float(row.get("executability_score") or 0.0), 4)
        grouped[(impl, exe)].append(row)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#fcfbf7"/>',
        '<text x="40" y="32" font-size="22" font-family="Helvetica,Arial,sans-serif" fill="#222">Implementation vs Executability by Case</text>',
        '<text x="40" y="54" font-size="12" font-family="Helvetica,Arial,sans-serif" fill="#555">Positions are derived from repaired case-level scores. Bubble size reflects stacked cases at identical coordinates.</text>',
        f'<rect x="{plot_x}" y="{plot_y}" width="{plot_w}" height="{plot_h}" fill="#fffef9" stroke="#d8d1c5"/>',
    ]
    for frac in [0.0, 0.25, 0.5, 0.75, 1.0]:
        x = plot_x + frac * plot_w
        y = plot_y + (1.0 - frac) * plot_h
        parts.append(f'<line x1="{x:.1f}" y1="{plot_y}" x2="{x:.1f}" y2="{plot_y + plot_h}" stroke="#ece6db" stroke-width="1"/>')
        parts.append(f'<line x1="{plot_x}" y1="{y:.1f}" x2="{plot_x + plot_w}" y2="{y:.1f}" stroke="#ece6db" stroke-width="1"/>')
        parts.append(f'<text x="{x:.1f}" y="{plot_y + plot_h + 24}" text-anchor="middle" font-size="11" font-family="Helvetica,Arial,sans-serif" fill="#555">{frac:.2f}</text>')
        parts.append(f'<text x="{plot_x - 16}" y="{y + 4:.1f}" text-anchor="end" font-size="11" font-family="Helvetica,Arial,sans-serif" fill="#555">{frac:.2f}</text>')
    parts.append(f'<line x1="{plot_x}" y1="{plot_y + plot_h / 2}" x2="{plot_x + plot_w}" y2="{plot_y + plot_h / 2}" stroke="#cdbfa3" stroke-dasharray="5,5"/>')
    parts.append(f'<line x1="{plot_x + plot_w / 2}" y1="{plot_y}" x2="{plot_x + plot_w / 2}" y2="{plot_y + plot_h}" stroke="#cdbfa3" stroke-dasharray="5,5"/>')
    parts.append(f'<text x="{plot_x + plot_w / 2}" y="{height - 20}" text-anchor="middle" font-size="14" font-family="Helvetica,Arial,sans-serif" fill="#333">Implementation score</text>')
    parts.append(f'<text x="24" y="{plot_y + plot_h / 2}" transform="rotate(-90 24 {plot_y + plot_h / 2})" text-anchor="middle" font-size="14" font-family="Helvetica,Arial,sans-serif" fill="#333">Executability score</text>')
    for (impl, exe), group in grouped.items():
        cx = plot_x + impl * plot_w
        cy = plot_y + (1.0 - exe) * plot_h
        radius = 10 + 3 * (len(group) - 1)
        status_key = normalize_text(group[0].get("outcome_family")) or "unknown"
        fill = colors.get(status_key, colors["unknown"])
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius}" fill="{fill}" fill-opacity="0.82" stroke="#2b2b2b" stroke-width="1.2"/>')
        parts.append(f'<text x="{cx:.1f}" y="{cy + 4:.1f}" text-anchor="middle" font-size="11" font-family="Helvetica,Arial,sans-serif" fill="#ffffff">{len(group)}</text>')
        name_lines = ", ".join(normalize_text(item.get("incident_name") or item.get("case_name") or item.get("audit_case_key")) for item in group[:3])
        if len(group) > 3:
            name_lines += ", ..."
        parts.append(f'<text x="{cx + 16:.1f}" y="{cy - 8:.1f}" font-size="11" font-family="Helvetica,Arial,sans-serif" fill="#333">{svg_escape(name_lines)}</text>')
    legend_x = 815
    legend_y = 110
    parts.append(f'<text x="{legend_x}" y="{legend_y - 18}" font-size="13" font-family="Helvetica,Arial,sans-serif" fill="#333">Outcome family</text>')
    for index, key in enumerate(["verified", "attempted", "not_implemented", "unknown"]):
        y = legend_y + index * 24
        parts.append(f'<circle cx="{legend_x}" cy="{y}" r="7" fill="{colors[key]}" stroke="#2b2b2b" stroke-width="1"/>')
        parts.append(f'<text x="{legend_x + 16}" y="{y + 4}" font-size="11" font-family="Helvetica,Arial,sans-serif" fill="#333">{svg_escape(key.replace("_", " "))}</text>')
    parts.append("</svg>")
    save_svg(path, "\n".join(parts))
    position_counts = [
        {"implementation": impl, "executability": exe, "count": len(group)}
        for (impl, exe), group in sorted(grouped.items())
    ]
    return {"distinct_positions": len(grouped), "position_counts": position_counts}


def build_baseline_svg(rows: list[dict[str, Any]], path: Path) -> list[dict[str, Any]]:
    width = 980
    height = 580
    left = 170
    top = 70
    plot_w = 720
    bar_h = 28
    gap = 18
    max_score = max([to_float(row.get("balanced_accuracy")) or 0.0 for row in rows] + [1.0])
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#fbfaf5"/>',
        '<text x="40" y="34" font-size="22" font-family="Helvetica,Arial,sans-serif" fill="#222">Uncertainty-Aware Baseline Comparison</text>',
        '<text x="40" y="56" font-size="12" font-family="Helvetica,Arial,sans-serif" fill="#555">Filled bars show balanced accuracy. Hatched overlays flag models that are non-reportable because the binary task is degenerate or effectively constant-score.</text>',
    ]
    for frac in [0.0, 0.25, 0.5, 0.75, 1.0]:
        x = left + frac * plot_w
        parts.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top + len(rows) * (bar_h + gap)}" stroke="#ece6db" stroke-width="1"/>')
        parts.append(f'<text x="{x:.1f}" y="{top + len(rows) * (bar_h + gap) + 24}" text-anchor="middle" font-size="11" font-family="Helvetica,Arial,sans-serif" fill="#555">{frac:.2f}</text>')
    parts.append(f'<text x="{left + plot_w / 2}" y="{height - 20}" text-anchor="middle" font-size="14" font-family="Helvetica,Arial,sans-serif" fill="#333">Balanced accuracy</text>')
    legend_y = top + len(rows) * (bar_h + gap) + 45
    parts.append('<defs><pattern id="diagHatch" patternUnits="userSpaceOnUse" width="8" height="8" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="8" stroke="#5f5a50" stroke-width="2"/></pattern></defs>')
    metadata: list[dict[str, Any]] = []
    for idx, row in enumerate(rows):
        y = top + idx * (bar_h + gap)
        label = normalize_text(row.get("model"))
        ba = to_float(row.get("balanced_accuracy")) or 0.0
        auc = to_float(row.get("auc"))
        ap = to_float(row.get("average_precision"))
        predicted = to_float(row.get("predicted_verified_count"))
        n_verified = to_float(row.get("n_verified"))
        mean_score = to_float(row.get("mean_score"))
        nonreportable = False
        reasons = []
        if auc is None or ap is None:
            nonreportable = True
            reasons.append("missing discrimination metrics")
        if predicted is not None and n_verified is not None and (predicted == 0 or predicted == n_verified or n_verified <= 1):
            nonreportable = True
            reasons.append("degenerate positive class")
        if mean_score is not None and (mean_score <= 0.0 or mean_score >= 1.0):
            reasons.append("extreme mean score")
        fill = "#3b7ea1" if not nonreportable else "#b3c7d6"
        bar_w = (ba / max_score) * plot_w if max_score > 0 else 0
        parts.append(f'<text x="{left - 12}" y="{y + bar_h - 8}" text-anchor="end" font-size="12" font-family="Helvetica,Arial,sans-serif" fill="#333">{svg_escape(label)}</text>')
        parts.append(f'<rect x="{left}" y="{y}" width="{plot_w}" height="{bar_h}" fill="#f0ece3" rx="4"/>')
        parts.append(f'<rect x="{left}" y="{y}" width="{bar_w:.1f}" height="{bar_h}" fill="{fill}" rx="4"/>')
        if nonreportable:
            parts.append(f'<rect x="{left}" y="{y}" width="{bar_w:.1f}" height="{bar_h}" fill="url(#diagHatch)" fill-opacity="0.35" rx="4"/>')
        value_text = f"BA={ba:.3f}"
        if auc is not None:
            value_text += f" | AUC={auc:.3f}"
        if ap is not None:
            value_text += f" | AP={ap:.3f}"
        if nonreportable:
            value_text += " | non-reportable"
        parts.append(f'<text x="{left + min(bar_w + 8, plot_w - 8) + 6:.1f}" y="{y + bar_h - 8}" font-size="11" font-family="Helvetica,Arial,sans-serif" fill="#333">{svg_escape(value_text)}</text>')
        metadata.append(
            {
                "model": label,
                "balanced_accuracy": ba,
                "auc": auc,
                "average_precision": ap,
                "mean_score": mean_score,
                "reportable_discrimination": not nonreportable,
                "warning": "; ".join(reasons) if reasons else "",
            }
        )
    parts.append(f'<rect x="{left}" y="{legend_y - 12}" width="18" height="12" fill="#3b7ea1"/><text x="{left + 24}" y="{legend_y - 2}" font-size="11" font-family="Helvetica,Arial,sans-serif" fill="#333">reportable</text>')
    parts.append(f'<rect x="{left + 120}" y="{legend_y - 12}" width="18" height="12" fill="#b3c7d6"/><rect x="{left + 120}" y="{legend_y - 12}" width="18" height="12" fill="url(#diagHatch)" fill-opacity="0.35"/><text x="{left + 144}" y="{legend_y - 2}" font-size="11" font-family="Helvetica,Arial,sans-serif" fill="#333">uncertainty-blocked / non-reportable</text>')
    parts.append("</svg>")
    save_svg(path, "\n".join(parts))
    return metadata


def build_claim_ledger(
    main_rows: list[dict[str, Any]],
    appendix_rows: list[dict[str, Any]],
    baseline_metadata: list[dict[str, Any]],
    consistency: dict[str, Any],
    counterfactual_rows: list[dict[str, Any]],
    gate: dict[str, Any],
) -> list[dict[str, Any]]:
    total_cases = len(main_rows)
    descriptive_cases = sum(1 for row in main_rows if normalize_text(row.get("paper_claim_class")) == "descriptive_only")
    low_low_cases = sum(1 for row in main_rows if normalize_text(row.get("failure_locus_cell")) == "low_implementation_low_executability")
    reportable_models = [row["model"] for row in baseline_metadata if row.get("reportable_discrimination")]
    unresolved_matches = sum(1 for row in appendix_rows if normalize_text(row.get("match_status")) != "matched")
    missing_counterfactual = sum(1 for row in counterfactual_rows if not to_bool(row.get("is_case_usable")))
    missing_inputs = consistency.get("missing_confirmatory_inputs") or []
    ledger = [
        {
            "claim_id": "C1",
            "claim_text": "The repaired corpus supports descriptive negative validation only; confirmatory positive claims are not supportable from the available project evidence.",
            "disposition": "retain_descriptive" if descriptive_cases == total_cases else "downgrade_to_descriptive",
            "support_status": "supported",
            "evidence_type": "table+report",
            "basis": f"{descriptive_cases}/{total_cases} cases are descriptive_only and negative_result_gate disallows confirmatory claims.",
            "evidence_pointer": "table_main_repaired.csv::paper_claim_class ; negative_result_gate.json::confirmatory_claims_allowed ; corpus_consistency_report.json",
        },
        {
            "claim_id": "C2",
            "claim_text": "Implementation and executability failures co-locate in the same low-low cell for the repaired corpus.",
            "disposition": "retain_descriptive" if low_low_cases == total_cases else "retain_descriptive_with_exceptions",
            "support_status": "supported",
            "evidence_type": "table+figure",
            "basis": f"{low_low_cases}/{total_cases} cases occupy the low_implementation_low_executability cell.",
            "evidence_pointer": "table_main_repaired.csv::failure_locus_cell ; figure_failure_locus_matrix.svg",
        },
        {
            "claim_id": "C3",
            "claim_text": "Baseline comparisons provide confirmatory discrimination between successful and unsuccessful replay outcomes.",
            "disposition": "remove" if not reportable_models else "retain_descriptive",
            "support_status": "unsupported" if not reportable_models else "supported",
            "evidence_type": "table+figure",
            "basis": "No baseline model remains reportable under the repaired uncertainty gate." if not reportable_models else f"Reportable models: {', '.join(reportable_models)}",
            "evidence_pointer": "table_main_repaired.csv ; figure_baseline_comparison.svg ; baseline_summary_repaired.csv",
        },
        {
            "claim_id": "C4",
            "claim_text": "Project-level counterfactual threshold claims are confirmed at case level.",
            "disposition": "stage_for_future" if missing_counterfactual else "retain_descriptive",
            "support_status": "missing_inputs" if missing_counterfactual else "supported",
            "evidence_type": "audit",
            "basis": f"{missing_counterfactual}/{len(counterfactual_rows)} counterfactual audit rows are not case-usable; missing inputs: {', '.join(missing_inputs) if missing_inputs else 'n/a'}.",
            "evidence_pointer": "counterfactual_availability_audit.csv ; corpus_consistency_report.json::missing_confirmatory_inputs",
        },
        {
            "claim_id": "C5",
            "claim_text": "The project corpus deterministically reconciles with the external replay-readiness corpus case by case.",
            "disposition": "remove" if unresolved_matches else "retain_descriptive",
            "support_status": "unsupported" if unresolved_matches else "supported",
            "evidence_type": "appendix+report",
            "basis": f"{unresolved_matches}/{len(appendix_rows)} appendix rows remain unresolved or contradictory.",
            "evidence_pointer": "table_appendix_case_audit.csv::match_status ; corpus_consistency_report.json",
        },
        {
            "claim_id": "C6",
            "claim_text": "The empirical section can report a repaired low-readiness pattern without causal overclaiming.",
            "disposition": "retain_descriptive",
            "support_status": "supported",
            "evidence_type": "table+figure",
            "basis": "The claim ledger retains only descriptive negatives and explicitly stages or removes unsupported positives.",
            "evidence_pointer": "table_main_repaired.csv ; claim_ledger.json ; figure_failure_locus_matrix.svg ; figure_baseline_comparison.svg",
        },
    ]
    notes = consistency.get("notes") or []
    for idx, note in enumerate(notes[:3], start=1):
        ledger.append(
            {
                "claim_id": f"N{idx}",
                "claim_text": normalize_text(note) or f"Context note {idx}",
                "disposition": "retain_note",
                "support_status": "descriptive_context",
                "evidence_type": "report_note",
                "basis": "Preserved as contextual note from the consistency audit.",
                "evidence_pointer": "corpus_consistency_report.json::notes",
            }
        )
    return ledger


def maybe_build_research_seed(
    main_rows: list[dict[str, Any]],
    baseline_metadata: list[dict[str, Any]],
    counterfactual_rows: list[dict[str, Any]],
    consistency: dict[str, Any],
) -> dict[str, Any] | None:
    total_cases = len(main_rows)
    low_low_cases = sum(1 for row in main_rows if normalize_text(row.get("failure_locus_cell")) == "low_implementation_low_executability")
    reportable_count = sum(1 for row in baseline_metadata if row.get("reportable_discrimination"))
    case_usable_count = sum(1 for row in counterfactual_rows if to_bool(row.get("is_case_usable")))
    if total_cases and low_low_cases == total_cases and reportable_count == 0 and case_usable_count == 0:
        return {
            "title": "Uniform low-low repaired corpus under missing counterfactual layers",
            "summary": "Every repaired case falls in the low-implementation/low-executability cell while no baseline remains reportable and no counterfactual artifact is case-usable, suggesting evidence-layer collapse rather than model separation.",
            "seed_type": "negative_result",
            "trigger": "All repaired cases cluster in a single failure locus and counterfactual case-level inputs are unavailable.",
            "follow_up_questions": [
                "Which missing evidence layer most strongly drives migration out of the low-low cell?",
                "Would a corpus with case-level counterfactual joins restore any reportable baseline discrimination?",
                "Are non-EVM and archive-state blockers structurally separable from implementation gaps in a larger sample?",
            ],
            "tags": ["blockchain", "readiness", "negative-result", "counterfactuals", "evidence-collapse"],
            "confidence": "high",
            "evidence_paths": [
                "table_main_repaired.csv",
                "table_appendix_case_audit.csv",
                "figure_failure_locus_matrix.svg",
                "figure_baseline_comparison.svg",
                "results.json",
                "../revrun_20260515_043345_r03_task_01/corpus_consistency_report.json",
                "../revrun_20260515_043345_r03_task_01/counterfactual_availability_audit.csv",
            ],
        }
    return None


def main() -> int:
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    project_root = script_path.parents[2]
    exp_root = project_root / "exp"
    task01_dir = exp_root / f"{PROJECT_RUN_PREFIX}_task_01"
    task02_dir = exp_root / f"{PROJECT_RUN_PREFIX}_task_02"
    safe_print(f"[info] task_dir={task_dir}")
    safe_print(f"[info] project_root={project_root}")

    audited_case_path = task01_dir / "audited_case_appendix.csv"
    consistency_path = task01_dir / "corpus_consistency_report.json"
    counterfactual_path = task01_dir / "counterfactual_availability_audit.csv"
    negative_gate_path = task01_dir / "negative_result_gate.json"
    baseline_comparison_path = task02_dir / "baseline_comparison_repaired.csv"
    baseline_summary_path = task02_dir / "baseline_summary_repaired.csv"
    casewise_diag_path = task02_dir / "casewise_diagnostics.csv"
    threshold_path = task02_dir / "threshold_sensitivity_repaired.csv"

    required = [
        audited_case_path,
        consistency_path,
        counterfactual_path,
        negative_gate_path,
        baseline_comparison_path,
        baseline_summary_path,
        casewise_diag_path,
        threshold_path,
    ]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise FileNotFoundError(f"Missing required inputs: {missing}")

    audited_rows = load_table(audited_case_path)
    consistency = load_json(consistency_path)
    counterfactual_rows = load_table(counterfactual_path)
    negative_gate = load_json(negative_gate_path)
    baseline_rows = load_table(baseline_comparison_path)
    baseline_summary_rows = load_table(baseline_summary_path)
    casewise_rows = load_table(casewise_diag_path)
    threshold_rows = load_table(threshold_path)
    safe_print(f"[info] loaded audited cases={len(audited_rows)} baseline rows={len(baseline_rows)}")

    audited_columns = list(audited_rows[0].keys()) if audited_rows else []
    baseline_columns = list(baseline_rows[0].keys()) if baseline_rows else []
    casewise_columns = list(casewise_rows[0].keys()) if casewise_rows else []
    threshold_columns = list(threshold_rows[0].keys()) if threshold_rows else []

    metric_families = discover_metric_families(sorted(set(audited_columns + baseline_columns + casewise_columns + threshold_columns)))
    case_claim_status = claim_status_from_gate(negative_gate)

    main_rows: list[dict[str, Any]] = []
    appendix_rows: list[dict[str, Any]] = []
    for row in audited_rows:
        case_id = normalize_text(row.get("audit_case_key") or row.get("matched_stable_case_id") or row.get("per_case_stable_case_id"))
        outcome_family = normalize_text(row.get("readiness_outcome_family") or row.get("matched_outcome_family"))
        outcome_label = normalize_text(row.get("matched__revised_outcome_label") or row.get("readiness__status") or outcome_family)
        implementation_score = to_float(row.get("implementation_only_axis"))
        executability_score = to_float(row.get("executability_only_axis"))
        scalar_score = to_float(row.get("scalar_readiness_necessity"))
        two_axis_mean = to_float(row.get("two_axis_mean_score"))
        match_state = match_status(row, consistency)
        link_state = linkage_status(row)
        cf_status = summarize_counterfactual_status(row, negative_gate)
        paper_claim_class = "descriptive_only" if case_claim_status != "confirmatory" else "confirmatory"
        failure_locus = failure_cell(implementation_score, executability_score)
        main_rows.append(
            {
                "case_id": case_id,
                "case_name": normalize_text(row.get("readiness__incident_name") or row.get("matched__replay_incident_name") or case_label(case_id)),
                "case_family": normalize_text(row.get("matched__corpus_protocol_name") or row.get("readiness__incident_slug") or case_label(case_id)),
                "claim_status": case_claim_status,
                "validation_role": validation_role_from_outcome(outcome_family or outcome_label),
                "scalar_readiness": scalar_score,
                "implementation_score": implementation_score,
                "executability_score": executability_score,
                "two_axis_mean": two_axis_mean,
                "failure_locus_cell": failure_locus,
                "match_status": match_state,
                "linkage_status": link_state,
                "counterfactual_status": cf_status,
                "paper_claim_class": paper_claim_class,
            }
        )
        appendix_rows.append(
            {
                "audit_case_key": case_id,
                "incident_name": normalize_text(row.get("readiness__incident_name") or row.get("matched__replay_incident_name")),
                "chain": normalize_text(row.get("readiness__chain_normalized") or row.get("matched__replay_chain_normalized")),
                "match_status": match_state,
                "join_status": normalize_text(row.get("join_status")),
                "matched_stable_case_id": normalize_text(row.get("matched_stable_case_id")),
                "per_case_stable_case_id": normalize_text(row.get("per_case_stable_case_id")),
                "contradiction_count": to_float(row.get("contradiction_count")) or 0,
                "contradiction_flags": normalize_text(row.get("contradiction_flags")),
                "counterfactual_case_level_available": to_bool(row.get("counterfactual_case_level_available")),
                "counterfactual_case_level_reason": normalize_text(row.get("counterfactual_case_level_reason")),
                "missing_staged_input_count": to_float(row.get("missing_staged_input_count")) or 0,
                "missing_staged_inputs": normalize_text(row.get("missing_staged_inputs")),
                "executability_limited_by_harness": to_bool(row.get("executability_limited_by_harness")),
                "readiness_status": normalize_text(row.get("readiness__status")),
                "readiness_blocker_category": normalize_text(row.get("readiness__blocker_category")),
                "readiness_blocker": normalize_text(row.get("readiness__blocker")),
                "readiness_equal_bucket": normalize_text(row.get("readiness__equal_bucket")),
                "readiness_necessity_bucket": normalize_text(row.get("readiness__necessity_bucket")),
                "readiness_equal_score": to_float(row.get("readiness__equal_score")),
                "readiness_necessity_score": to_float(row.get("readiness__necessity_score")),
                "implementation_only_axis": implementation_score,
                "executability_only_axis": executability_score,
                "two_axis_mean_score": two_axis_mean,
                "feature_chain_specificity": to_float(row.get("feature__chain_specificity")),
                "feature_protocol_linkage": to_float(row.get("feature__protocol_linkage")),
                "feature_tx_or_fork_anchor": to_float(row.get("feature__tx_or_fork_anchor")),
                "feature_replay_scaffold": to_float(row.get("feature__replay_scaffold")),
                "feature_rpc_binding": to_float(row.get("feature__rpc_binding")),
                "feature_metadata_ready": to_float(row.get("feature__metadata_ready")),
                "feature_contract_context": to_float(row.get("feature__contract_context")),
                "feature_no_archive_blocker": to_float(row.get("feature__no_archive_blocker")),
                "feature_no_logic_gap": to_float(row.get("feature__no_logic_gap")),
                "feature_evm_harness_fit": to_float(row.get("feature__evm_harness_fit")),
                "provenance_counterfactual_summary_path": normalize_text(row.get("provenance__counterfactual_summary_path")),
                "provenance_counterfactual_summary_sha256": normalize_text(row.get("provenance__counterfactual_summary_sha256")),
                "provenance_matched_path": normalize_text(row.get("provenance__matched_path")),
                "provenance_matched_sha256": normalize_text(row.get("provenance__matched_sha256")),
                "provenance_per_case_path": normalize_text(row.get("provenance__per_case_path")),
                "provenance_per_case_sha256": normalize_text(row.get("provenance__per_case_sha256")),
                "provenance_rubric_path": normalize_text(row.get("provenance__rubric_path")),
                "provenance_rubric_sha256": normalize_text(row.get("provenance__rubric_sha256")),
            }
        )

    main_rows.sort(key=lambda item: normalize_text(item["case_id"]))
    appendix_rows.sort(key=lambda item: normalize_text(item["audit_case_key"]))

    baseline_summary_by_model = {normalize_text(row.get("model")): row for row in baseline_summary_rows}
    ordered_models = []
    preferred_order = [
        "scalar_readiness_necessity",
        "scalar_readiness_equal",
        "implementation_only_axis",
        "executability_only_axis",
        "artifact_completeness_baseline",
        "provenance_completeness_baseline",
        "two_axis_mean_score",
        "two_axis_min_score",
        "two_axis_geometric_score",
        "legacy_readiness_score",
    ]
    for model in preferred_order:
        if model in baseline_summary_by_model:
            ordered_models.append(model)
    for model in sorted(baseline_summary_by_model):
        if model not in ordered_models:
            ordered_models.append(model)
    baseline_plot_rows = [baseline_summary_by_model[model] for model in ordered_models]

    safe_print("[info] generating figure_failure_locus_matrix.svg")
    failure_meta = build_failure_locus_svg(main_rows, task_dir / "figure_failure_locus_matrix.svg")
    safe_print("[info] generating figure_baseline_comparison.svg")
    baseline_metadata = build_baseline_svg(baseline_plot_rows, task_dir / "figure_baseline_comparison.svg")

    claim_ledger = build_claim_ledger(main_rows, appendix_rows, baseline_metadata, consistency, counterfactual_rows, negative_gate)
    claim_ledger_columns = [
        "claim_id",
        "claim_text",
        "disposition",
        "support_status",
        "evidence_type",
        "basis",
        "evidence_pointer",
    ]
    safe_print("[info] writing table outputs")
    write_table(
        task_dir / "table_main_repaired.csv",
        main_rows,
        [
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
        ],
    )
    write_table(
        task_dir / "table_appendix_case_audit.csv",
        appendix_rows,
        [
            "audit_case_key",
            "incident_name",
            "chain",
            "match_status",
            "join_status",
            "matched_stable_case_id",
            "per_case_stable_case_id",
            "contradiction_count",
            "contradiction_flags",
            "counterfactual_case_level_available",
            "counterfactual_case_level_reason",
            "missing_staged_input_count",
            "missing_staged_inputs",
            "executability_limited_by_harness",
            "readiness_status",
            "readiness_blocker_category",
            "readiness_blocker",
            "readiness_equal_bucket",
            "readiness_necessity_bucket",
            "readiness_equal_score",
            "readiness_necessity_score",
            "implementation_only_axis",
            "executability_only_axis",
            "two_axis_mean_score",
            "feature_chain_specificity",
            "feature_protocol_linkage",
            "feature_tx_or_fork_anchor",
            "feature_replay_scaffold",
            "feature_rpc_binding",
            "feature_metadata_ready",
            "feature_contract_context",
            "feature_no_archive_blocker",
            "feature_no_logic_gap",
            "feature_evm_harness_fit",
            "provenance_counterfactual_summary_path",
            "provenance_counterfactual_summary_sha256",
            "provenance_matched_path",
            "provenance_matched_sha256",
            "provenance_per_case_path",
            "provenance_per_case_sha256",
            "provenance_rubric_path",
            "provenance_rubric_sha256",
        ],
    )
    write_table(task_dir / "claim_ledger.csv", claim_ledger, claim_ledger_columns)
    (task_dir / "claim_ledger.json").write_text(json.dumps(claim_ledger, indent=2, ensure_ascii=True), encoding="utf-8")

    baseline_summary = {
        "constant_score_models": [row["model"] for row in baseline_metadata if normalize_text(row.get("warning")).find("degenerate") >= 0 or normalize_text(row.get("warning")).find("extreme") >= 0],
        "nonreportable_models": [row["model"] for row in baseline_metadata if not row.get("reportable_discrimination")],
        "reportable_discrimination_models": [row["model"] for row in baseline_metadata if row.get("reportable_discrimination")],
    }
    case_distributions = {
        "claim_status": dict(Counter(normalize_text(row.get("claim_status")) for row in main_rows)),
        "failure_locus_cell": dict(Counter(normalize_text(row.get("failure_locus_cell")) for row in main_rows)),
        "linkage_status": dict(Counter(normalize_text(row.get("linkage_status")) for row in main_rows)),
        "validation_role": dict(Counter(normalize_text(row.get("validation_role")) for row in main_rows)),
    }
    threshold_family_cols = {prefix: values for prefix, values in metric_families.items()}
    supportability = {
        "confirmatory_claims_allowed": to_bool(negative_gate.get("confirmatory_claims_allowed")),
        "downgrade_to_descriptive": to_bool(negative_gate.get("downgrade_to_descriptive")),
        "counterfactual_case_level_available": to_bool(negative_gate.get("counterfactual_case_level_available")),
        "deterministic_verdict": normalize_text(negative_gate.get("deterministic_verdict")),
    }
    results = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "project_root": str(project_root),
        "input_counts": {
            "audited_case_rows": len(audited_rows),
            "baseline_rows": len(baseline_rows),
            "baseline_summary_rows": len(baseline_summary_rows),
            "casewise_rows": len(casewise_rows),
            "counterfactual_audit_rows": len(counterfactual_rows),
            "threshold_rows": len(threshold_rows),
        },
        "supportability": supportability,
        "metric_families_discovered": threshold_family_cols,
        "baseline_summary": baseline_summary,
        "case_distributions": case_distributions,
        "claim_ledger": claim_ledger,
        "claim_ledger_path": "claim_ledger.csv",
        "figure_metadata": {
            "failure_locus": failure_meta,
            "baseline_comparison": {"baseline_models": baseline_metadata},
        },
        "output_paths": {
            "table_main_repaired": "table_main_repaired.csv",
            "table_appendix_case_audit": "table_appendix_case_audit.csv",
            "figure_failure_locus_matrix": "figure_failure_locus_matrix.svg",
            "figure_baseline_comparison": "figure_baseline_comparison.svg",
            "claim_ledger_csv": "claim_ledger.csv",
            "claim_ledger_json": "claim_ledger.json",
        },
    }
    research_seed = maybe_build_research_seed(main_rows, baseline_metadata, counterfactual_rows, consistency)
    if research_seed is not None:
        results["research_seed"] = research_seed
        (task_dir / "research_seed.json").write_text(json.dumps(research_seed, indent=2, ensure_ascii=True), encoding="utf-8")
    (task_dir / "results.json").write_text(json.dumps(results, indent=2, ensure_ascii=True), encoding="utf-8")
    safe_print("[info] wrote results.json and manuscript-ready outputs")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "error": str(exc),
            "traceback": traceback.format_exc(),
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        Path("results.json").write_text(json.dumps(error_payload, indent=2, ensure_ascii=True), encoding="utf-8")
        safe_print(f"[error] {exc}", file=sys.stderr)
        safe_print(traceback.format_exc(), file=sys.stderr)
        raise SystemExit(1)