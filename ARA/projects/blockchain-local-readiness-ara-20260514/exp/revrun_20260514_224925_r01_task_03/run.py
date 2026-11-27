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
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def read_csv_rows(path: Path) -> Tuple[List[Dict[str, str]], List[str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        return rows, list(reader.fieldnames or [])


def write_csv(path: Path, rows: Sequence[Dict[str, Any]], fieldnames: Sequence[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(fieldnames))
        writer.writeheader()
        for row in rows:
            writer.writerow({key: normalize_cell(row.get(key)) for key in fieldnames})


def normalize_cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return ""
        return f"{value:.6f}".rstrip("0").rstrip(".")
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=True, sort_keys=True)
    return value


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def to_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return None
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def to_int(value: Any) -> Optional[int]:
    number = to_float(value)
    if number is None:
        return None
    return int(round(number))


def pct(numerator: Optional[float], denominator: Optional[float]) -> Optional[float]:
    if numerator is None or denominator in (None, 0):
        return None
    return numerator / denominator


def format_pct(value: Optional[float], digits: int = 1) -> str:
    if value is None:
        return "NA"
    return f"{value * 100:.{digits}f}%"


def format_num(value: Optional[float], digits: int = 3) -> str:
    if value is None:
        return "NA"
    return f"{value:.{digits}f}"


def format_usd(value: Optional[float]) -> str:
    if value is None:
        return "NA"
    if abs(value) >= 1_000_000:
        return f"${value/1_000_000:.1f}M"
    return f"${value:,.0f}"


def preferred_metric(columns: Sequence[str], preferred: Sequence[str]) -> Optional[str]:
    for name in preferred:
        if name in columns:
            return name
    return None


def discover_prefixed(columns: Sequence[str], prefixes: Sequence[str]) -> List[str]:
    found: List[str] = []
    for col in columns:
        if any(col.startswith(prefix) for prefix in prefixes):
            found.append(col)
    return sorted(found)


def table_row(
    table_id: str,
    table_title: str,
    section: str,
    row_order: int,
    row_label: str,
    value_text: str,
    value_num: Optional[float] = None,
    claim_class: str = "",
    evidence_scope: str = "",
    framing_note: str = "",
) -> Dict[str, Any]:
    return {
        "table_id": table_id,
        "table_title": table_title,
        "section": section,
        "row_order": row_order,
        "row_label": row_label,
        "value_text": value_text,
        "value_num": value_num,
        "claim_class": claim_class,
        "evidence_scope": evidence_scope,
        "framing_note": framing_note,
    }


def choose_task_base(task_dir: Path) -> Path:
    parent = task_dir.parent
    sibling_task_01 = parent / task_dir.name.replace("_task_03", "_task_01")
    sibling_task_02 = parent / task_dir.name.replace("_task_03", "_task_02")
    if sibling_task_01.exists() and sibling_task_02.exists():
        return parent
    raise FileNotFoundError("Could not locate sibling task directories for task_01 and task_02.")


def load_inputs(task_dir: Path) -> Dict[str, Any]:
    exp_root = choose_task_base(task_dir)
    task_01 = exp_root / task_dir.name.replace("_task_03", "_task_01")
    task_02 = exp_root / task_dir.name.replace("_task_03", "_task_02")
    paths = {
        "linkage_manifest": task_01 / "linkage_manifest.csv",
        "linkage_audit": task_01 / "linkage_audit.json",
        "linkage_summary": task_01 / "linkage_summary.csv",
        "robustness_metrics": task_02 / "robustness_metrics.csv",
        "baseline_comparison": task_02 / "baseline_comparison.csv",
        "weight_threshold_sensitivity": task_02 / "weight_threshold_sensitivity.csv",
    }
    missing = [str(path) for path in paths.values() if not path.exists()]
    if missing:
        raise FileNotFoundError(f"Missing required inputs: {missing}")
    manifest_rows, manifest_cols = read_csv_rows(paths["linkage_manifest"])
    summary_rows, summary_cols = read_csv_rows(paths["linkage_summary"])
    robustness_rows, robustness_cols = read_csv_rows(paths["robustness_metrics"])
    baseline_rows, baseline_cols = read_csv_rows(paths["baseline_comparison"])
    sensitivity_rows, sensitivity_cols = read_csv_rows(paths["weight_threshold_sensitivity"])
    audit_json = read_json(paths["linkage_audit"])
    return {
        "paths": paths,
        "manifest_rows": manifest_rows,
        "manifest_cols": manifest_cols,
        "summary_rows": summary_rows,
        "summary_cols": summary_cols,
        "robustness_rows": robustness_rows,
        "robustness_cols": robustness_cols,
        "baseline_rows": baseline_rows,
        "baseline_cols": baseline_cols,
        "sensitivity_rows": sensitivity_rows,
        "sensitivity_cols": sensitivity_cols,
        "audit_json": audit_json,
    }


def summary_dict(summary_rows: Sequence[Dict[str, str]]) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for row in summary_rows:
        metric = str(row.get("metric", "")).strip()
        value = to_float(row.get("value"))
        if metric and value is not None:
            out[metric] = value
    return out


def build_evidence_table(data: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    manifest_rows = data["manifest_rows"]
    summary = summary_dict(data["summary_rows"])
    total = len(manifest_rows)
    replay_status_counts = Counter(row.get("replay_status", "") for row in manifest_rows)
    match_type_counts = Counter(row.get("match_type", "") for row in manifest_rows)
    verified_count = sum(1 for row in manifest_rows if str(row.get("verified", "")).strip().lower() == "true")
    failed_count = replay_status_counts.get("failed", 0)
    no_test_count = replay_status_counts.get("no_test", 0)
    manual_review_count = sum(1 for row in manifest_rows if str(row.get("manual_review_flag", "")).strip().lower() == "true")
    blocker_counts = Counter(row.get("blocker", "") or "none" for row in manifest_rows)
    matched_loss_total = sum(to_float(row.get("matched_loss_usd")) or 0.0 for row in manifest_rows)
    replay_loss_total = sum(to_float(row.get("replay_loss_usd")) or 0.0 for row in manifest_rows)

    rows = [
        table_row(
            "main_evidence",
            "Main Evidence Table",
            "coverage",
            1,
            "Linked replay incidents",
            f"{total}",
            float(total),
            "confirmatory",
            "sample accounting",
            "Denominator for all readiness evidence statements.",
        ),
        table_row(
            "main_evidence",
            "Main Evidence Table",
            "coverage",
            2,
            "Verified replay reproductions",
            f"{verified_count}/{total} ({format_pct(pct(verified_count, total))})",
            pct(verified_count, total),
            "confirmatory",
            "direct replay evidence",
            "This is the only directly confirmatory deployment-style evidence in the current sample.",
        ),
        table_row(
            "main_evidence",
            "Main Evidence Table",
            "coverage",
            3,
            "Failed replay attempts",
            f"{failed_count}/{total} ({format_pct(pct(failed_count, total))})",
            pct(failed_count, total),
            "descriptive",
            "attempted but non-confirmatory",
            "Execution failures show partial evidence collection, not successful reproduction.",
        ),
        table_row(
            "main_evidence",
            "Main Evidence Table",
            "coverage",
            4,
            "Incidents lacking replay tests",
            f"{no_test_count}/{total} ({format_pct(pct(no_test_count, total))})",
            pct(no_test_count, total),
            "scope_limited",
            "missing harnesses",
            "Most incidents remain unevaluable for replay-based deployment claims.",
        ),
        table_row(
            "main_evidence",
            "Main Evidence Table",
            "linkage",
            5,
            "Exact linkage matches",
            f"{int(summary.get('exact_matches', match_type_counts.get('exact', 0)))}",
            summary.get("exact_matches", float(match_type_counts.get("exact", 0))),
            "confirmatory",
            "record linkage",
            "Exact matches support provenance accounting.",
        ),
        table_row(
            "main_evidence",
            "Main Evidence Table",
            "linkage",
            6,
            "Heuristic linkage matches",
            f"{int(summary.get('heuristic_matches', match_type_counts.get('heuristic', 0)))}",
            summary.get("heuristic_matches", float(match_type_counts.get("heuristic", 0))),
            "descriptive",
            "record linkage",
            "Heuristic matches are usable for corpus alignment but weaker than exact linkage.",
        ),
        table_row(
            "main_evidence",
            "Main Evidence Table",
            "linkage",
            7,
            "Manual review flags",
            f"{manual_review_count}/{total} ({format_pct(pct(manual_review_count, total))})",
            pct(manual_review_count, total),
            "scope_limited",
            "provenance QA",
            "Flagged cases need caution when generalized beyond accounting.",
        ),
        table_row(
            "main_evidence",
            "Main Evidence Table",
            "loss",
            8,
            "Replay-side loss total",
            format_usd(replay_loss_total),
            replay_loss_total,
            "descriptive",
            "incident sample",
            "Economic magnitude is descriptive and does not strengthen causal claims.",
        ),
        table_row(
            "main_evidence",
            "Main Evidence Table",
            "loss",
            9,
            "Matched-corpus loss total",
            format_usd(matched_loss_total),
            matched_loss_total,
            "descriptive",
            "linked incident corpus",
            "Close agreement supports bookkeeping, not deployment efficacy.",
        ),
        table_row(
            "main_evidence",
            "Main Evidence Table",
            "blockers",
            10,
            "Dominant blocker",
            max(blocker_counts.items(), key=lambda kv: kv[1])[0],
            None,
            "scope_limited",
            "replay pipeline",
            "The dominant blocker should frame missingness rather than be overinterpreted as model weakness.",
        ),
    ]
    metrics = {
        "total_incidents": total,
        "verified_count": verified_count,
        "failed_count": failed_count,
        "no_test_count": no_test_count,
        "manual_review_count": manual_review_count,
        "replay_status_counts": dict(replay_status_counts),
        "match_type_counts": dict(match_type_counts),
        "blocker_counts": dict(blocker_counts),
        "replay_loss_total": replay_loss_total,
        "matched_loss_total": matched_loss_total,
    }
    return rows, metrics


def build_baseline_table(data: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    baseline_rows = data["baseline_rows"]
    robustness_rows = data["robustness_rows"]
    baseline_cols = data["baseline_cols"]
    preferred_model = "readiness_score"
    primary_metric = preferred_metric(baseline_cols, ["macro_f1", "balanced_accuracy", "ordinal_concordance", "verified_f1"])
    baseline_sorted = sorted(
        baseline_rows,
        key=lambda row: (
            -(to_float(row.get(primary_metric)) or float("-inf")) if primary_metric else 0.0,
            row.get("model", ""),
        ),
    )
    top_model = baseline_sorted[0] if baseline_sorted else {}
    readiness_row = next((row for row in baseline_rows if row.get("model") == preferred_model), top_model)
    robustness_row = next((row for row in robustness_rows if row.get("model") == preferred_model), None)

    rows: List[Dict[str, Any]] = []
    order = 1
    for row in baseline_sorted:
        model = row.get("model", "")
        macro_f1 = to_float(row.get("macro_f1"))
        balanced_accuracy = to_float(row.get("balanced_accuracy"))
        ordinal_concordance = to_float(row.get("ordinal_concordance"))
        mean_score = to_float(row.get("mean_score"))
        note = "Primary score" if model == preferred_model else "Benchmark comparator"
        rows.append(
            table_row(
                "baseline_comparison",
                "Baseline Comparison Table",
                "models",
                order,
                model,
                f"macro-F1 {format_num(macro_f1)} | bal-acc {format_num(balanced_accuracy)} | ord {format_num(ordinal_concordance)} | mean score {format_num(mean_score)}",
                macro_f1,
                "descriptive" if model != preferred_model else "scope_limited",
                "model comparison",
                note,
            )
        )
        order += 1

    top_macro = to_float(top_model.get("macro_f1"))
    readiness_macro = to_float(readiness_row.get("macro_f1"))
    delta_macro = None
    if top_macro is not None and readiness_macro is not None:
        delta_macro = readiness_macro - top_macro
    rows.extend(
        [
            table_row(
                "baseline_comparison",
                "Baseline Comparison Table",
                "summary",
                order,
                "Primary score tie/lead vs comparators",
                "Tied on macro-F1" if delta_macro == 0 else ("Leads" if (delta_macro or 0) > 0 else "Does not lead"),
                delta_macro,
                "scope_limited",
                "synthetic benchmark",
                "Benchmark results should be framed as internal ranking behavior, not deployment validation.",
            ),
            table_row(
                "baseline_comparison",
                "Baseline Comparison Table",
                "summary",
                order + 1,
                "Primary score verified-class F1",
                format_num(to_float(readiness_row.get("verified_f1"))),
                to_float(readiness_row.get("verified_f1")),
                "scope_limited",
                "synthetic benchmark",
                "Verified-class performance is constrained by one directly reproduced success case.",
            ),
        ]
    )
    metrics = {
        "primary_metric_used_for_sort": primary_metric,
        "top_model": top_model.get("model"),
        "readiness_row": readiness_row,
        "robustness_row": robustness_row,
        "baseline_model_count": len(baseline_rows),
        "delta_macro_vs_best": delta_macro,
    }
    return rows, metrics


def build_provenance_table(data: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    audit_json = data["audit_json"]
    manifest_rows = data["manifest_rows"]
    counts = audit_json.get("counts", {}) if isinstance(audit_json, dict) else {}
    stage_counts = audit_json.get("stage_counts", {}) if isinstance(audit_json, dict) else {}
    policy = audit_json.get("matching_policy", {}) if isinstance(audit_json, dict) else {}
    unresolved = counts.get("unresolved_cases")
    duplicate_candidates = counts.get("duplicate_candidate_incidents")
    exact_match_count = counts.get("exact_matches")
    heuristic_match_count = counts.get("heuristic_matches")
    rows = [
        table_row(
            "provenance",
            "Provenance And Accounting Table",
            "counts",
            1,
            "Corpus rows searched",
            str(to_int(counts.get("corpus_rows")) or ""),
            to_float(counts.get("corpus_rows")),
            "confirmatory",
            "provenance accounting",
            "Search universe for linkage audit.",
        ),
        table_row(
            "provenance",
            "Provenance And Accounting Table",
            "counts",
            2,
            "Unresolved linkage cases",
            str(to_int(unresolved) or 0),
            to_float(unresolved) or 0.0,
            "confirmatory",
            "provenance accounting",
            "No unresolved cases means every replay row was linked somewhere in the incident corpus.",
        ),
        table_row(
            "provenance",
            "Provenance And Accounting Table",
            "counts",
            3,
            "Duplicate-candidate incidents",
            str(to_int(duplicate_candidates) or 0),
            to_float(duplicate_candidates) or 0.0,
            "scope_limited",
            "provenance QA",
            "Duplicates indicate accounting ambiguity even when a final match was selected.",
        ),
        table_row(
            "provenance",
            "Provenance And Accounting Table",
            "stages",
            4,
            "Exact-stage matches",
            str(to_int(exact_match_count) or 0),
            to_float(exact_match_count) or 0.0,
            "confirmatory",
            "matching stages",
            "Exact slug matches are strongest for provenance.",
        ),
        table_row(
            "provenance",
            "Provenance And Accounting Table",
            "stages",
            5,
            "Heuristic-stage matches",
            str(to_int(heuristic_match_count) or 0),
            to_float(heuristic_match_count) or 0.0,
            "descriptive",
            "matching stages",
            "Heuristic linkage should be disclosed as assisted alignment.",
        ),
    ]
    order = 6
    for stage, count in sorted(stage_counts.items()):
        rows.append(
            table_row(
                "provenance",
                "Provenance And Accounting Table",
                "stage_breakdown",
                order,
                f"Stage: {stage}",
                str(count),
                to_float(count),
                "descriptive",
                "matching stages",
                "Breakdown of the stage at which a unique candidate was found.",
            )
        )
        order += 1
    manual_rules = policy.get("manual_review_rules", []) if isinstance(policy, dict) else []
    rows.append(
        table_row(
            "provenance",
            "Provenance And Accounting Table",
            "policy",
            order,
            "Manual review rules",
            "; ".join(str(x) for x in manual_rules),
            None,
            "scope_limited",
            "audit policy",
            "These rules explain why some links require extra caution in prose.",
        )
    )
    metrics = {
        "counts": counts,
        "stage_counts": stage_counts,
        "manual_review_rules": manual_rules,
        "manifest_rows": len(manifest_rows),
    }
    return rows, metrics


def build_claim_ledger(data: Dict[str, Any], evidence_metrics: Dict[str, Any], baseline_metrics: Dict[str, Any]) -> List[Dict[str, Any]]:
    total = evidence_metrics["total_incidents"]
    verified_count = evidence_metrics["verified_count"]
    no_test_count = evidence_metrics["no_test_count"]
    failed_count = evidence_metrics["failed_count"]
    exact_matches = evidence_metrics["match_type_counts"].get("exact", 0)
    heuristic_matches = evidence_metrics["match_type_counts"].get("heuristic", 0)
    readiness_row = baseline_metrics.get("readiness_row") or {}
    mean_score = to_float(readiness_row.get("mean_score"))
    macro_f1 = to_float(readiness_row.get("macro_f1"))
    verified_f1 = to_float(readiness_row.get("verified_f1"))
    self_review_scaled_10 = mean_score * 10.0 if mean_score is not None else None
    plausibly_lifts_to_5 = bool(self_review_scaled_10 is not None and self_review_scaled_10 >= 5.0 and verified_count >= 2)

    claims = [
        {
            "claim_id": "C1",
            "claim_text": "The linkage repair provides a complete accounting bridge from replay incidents to the normalized incident corpus.",
            "claim_class": "confirmatory",
            "support_level": "supported",
            "evidence_basis": f"{total} of {total} replay rows linked; {exact_matches} exact and {heuristic_matches} heuristic matches; 0 unresolved cases.",
            "scope_limits": "Completeness refers to accounting linkage, not replay success or causal validation.",
            "counterfactual_benchmark_framing": "Not applicable.",
        },
        {
            "claim_id": "C2",
            "claim_text": "The repaired evidence demonstrates deployment-ready replay validation across the sample.",
            "claim_class": "unsupported",
            "support_level": "not_supported",
            "evidence_basis": f"Only {verified_count}/{total} replays verified; {failed_count} failed; {no_test_count} lacked tests.",
            "scope_limits": "Deployment-readiness claims should be removed or sharply narrowed to a single verified historical reproduction.",
            "counterfactual_benchmark_framing": "Benchmark scores cannot substitute for missing or failed replay evidence.",
        },
        {
            "claim_id": "C3",
            "claim_text": "The readiness score outperforms simple baselines.",
            "claim_class": "descriptive",
            "support_level": "partially_supported",
            "evidence_basis": f"Primary score macro-F1={format_num(macro_f1)} and verified-F1={format_num(verified_f1)}; baseline comparison shows ties with multiple comparators on macro-F1.",
            "scope_limits": "Frame as internal benchmark parity or ranking behavior, not strong outperformance.",
            "counterfactual_benchmark_framing": "Treat the synthetic benchmark as a mechanism illustration for ranking sensitivity under the repaired label space.",
        },
        {
            "claim_id": "C4",
            "claim_text": "The synthetic counterfactual benchmark demonstrates how thresholding changes inferred readiness categories.",
            "claim_class": "scope_limited",
            "support_level": "supported_with_limits",
            "evidence_basis": "Threshold sensitivity shows metric variation under alternate low/high cutoffs without adding new replay evidence.",
            "scope_limits": "Use as mechanism illustration only; do not present threshold sweeps as external validation.",
            "counterfactual_benchmark_framing": "Explicitly label as synthetic or internal benchmark, useful for robustness visualization rather than deployment proof.",
        },
        {
            "claim_id": "C5",
            "claim_text": "The repaired evidence plausibly lifts the overall self-review to at least 5.0.",
            "claim_class": "unsupported",
            "support_level": "not_supported",
            "evidence_basis": f"Primary mean score={format_num(mean_score)} (scaled to {format_num(self_review_scaled_10)} on a 0-10 view); verified replay count remains {verified_count}.",
            "scope_limits": "Current evidence does not justify a >=5.0 overall self-review threshold.",
            "counterfactual_benchmark_framing": "Counterfactual scoring should be described as exploratory until more verified replays exist.",
            "plausibly_lifts_self_review_to_at_least_5_0": plausibly_lifts_to_5,
        },
    ]
    return claims


def build_claim_table_rows(claims: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    order = 1
    for claim in claims:
        rows.append(
            table_row(
                "claim_discipline",
                "Claim Discipline Summary",
                claim.get("claim_class", ""),
                order,
                claim.get("claim_text", ""),
                claim.get("support_level", ""),
                None,
                claim.get("claim_class", ""),
                "claim ledger",
                claim.get("scope_limits", ""),
            )
        )
        order += 1
    return rows


def build_score_vs_outcome_figure(data: Dict[str, Any], claim_map: Dict[str, str]) -> List[Dict[str, Any]]:
    baseline_rows = data["baseline_rows"]
    rows: List[Dict[str, Any]] = []
    score_metric = preferred_metric(data["baseline_cols"], ["mean_score"])
    outcome_metrics = [
        metric
        for metric in ["macro_f1", "balanced_accuracy", "ordinal_concordance", "verified_f1"]
        if metric in data["baseline_cols"]
    ]
    for baseline in baseline_rows:
        model = baseline.get("model", "")
        x = to_float(baseline.get(score_metric)) if score_metric else None
        for metric in outcome_metrics:
            y = to_float(baseline.get(metric))
            rows.append(
                {
                    "model": model,
                    "score_metric": score_metric or "",
                    "score_value": x,
                    "outcome_metric": metric,
                    "outcome_value": y,
                    "is_primary_score": str(model == "readiness_score").lower(),
                    "claim_role": claim_map.get("C3", "descriptive"),
                }
            )
    return rows


def build_sensitivity_figure(data: Dict[str, Any], claim_map: Dict[str, str]) -> Tuple[List[Dict[str, Any]], Dict[str, Any], Optional[Dict[str, Any]]]:
    sensitivity_rows = data["sensitivity_rows"]
    sensitivity_cols = data["sensitivity_cols"]
    threshold_cols = discover_prefixed(sensitivity_cols, ["low_threshold", "high_threshold", "threshold_"])
    metric_cols = [
        metric
        for metric in ["macro_f1", "balanced_accuracy", "ordinal_concordance", "verified_f1", "mean_score"]
        if metric in sensitivity_cols
    ]
    figure_rows: List[Dict[str, Any]] = []
    best_row: Optional[Dict[str, Any]] = None
    best_metric = None
    best_value = None
    for row in sensitivity_rows:
        model = row.get("model", "")
        threshold_signature = "|".join(f"{col}={row.get(col, '')}" for col in threshold_cols)
        for metric in metric_cols:
            value = to_float(row.get(metric))
            figure_rows.append(
                {
                    "model": model,
                    "threshold_signature": threshold_signature,
                    "metric": metric,
                    "metric_value": value,
                    "low_threshold": to_float(row.get("low_threshold")),
                    "high_threshold": to_float(row.get("high_threshold")),
                    "claim_role": claim_map.get("C4", "scope_limited"),
                }
            )
        macro_f1 = to_float(row.get("macro_f1"))
        if macro_f1 is not None and (best_value is None or macro_f1 > best_value):
            best_row = row
            best_metric = "macro_f1"
            best_value = macro_f1
    summary = {
        "threshold_columns": threshold_cols,
        "metric_columns": metric_cols,
        "best_metric": best_metric,
        "best_metric_value": best_value,
        "best_row": best_row,
    }

    research_seed = None
    if best_row is not None:
        primary_row = next((row for row in sensitivity_rows if row.get("model") == "readiness_score" and row.get("low_threshold") == "0.5" and row.get("high_threshold") == "0.85"), None)
        if primary_row is not None:
            primary_macro = to_float(primary_row.get("macro_f1"))
            if primary_macro is not None and best_value is not None and best_value - primary_macro >= 0.2:
                research_seed = {
                    "title": "Threshold sensitivity materially changes readiness benchmark conclusions",
                    "summary": "A modest threshold shift produces a large macro-F1 jump without new replay evidence, suggesting that category boundaries dominate benchmark conclusions more than underlying evidence volume.",
                    "seed_type": "threshold_instability",
                    "trigger": {
                        "primary_thresholds": {
                            "low_threshold": to_float(primary_row.get("low_threshold")),
                            "high_threshold": to_float(primary_row.get("high_threshold")),
                            "macro_f1": primary_macro,
                        },
                        "best_thresholds": {
                            "low_threshold": to_float(best_row.get("low_threshold")),
                            "high_threshold": to_float(best_row.get("high_threshold")),
                            "macro_f1": best_value,
                        },
                        "macro_f1_gain": best_value - primary_macro,
                    },
                    "follow_up_questions": [
                        "Are readiness labels too threshold-dependent to support stable comparative claims?",
                        "Would ordinal or pairwise formulations be more robust than hard category cutoffs?",
                        "Does threshold tuning invert conclusions in larger incident sets or alternate scoring schemes?",
                    ],
                    "tags": ["robustness", "thresholds", "benchmarking", "blockchain-security"],
                    "confidence": "medium",
                    "evidence_paths": [
                        "figure_data_sensitivity.csv",
                        "results.json",
                        "../revrun_20260514_224925_r01_task_02/weight_threshold_sensitivity.csv",
                    ],
                }
    return figure_rows, summary, research_seed


def build_linkage_audit_figure(data: Dict[str, Any], claim_map: Dict[str, str]) -> List[Dict[str, Any]]:
    manifest_rows = data["manifest_rows"]
    rows: List[Dict[str, Any]] = []
    for idx, row in enumerate(manifest_rows, start=1):
        manual_review = str(row.get("manual_review_flag", "")).strip().lower() == "true"
        match_type = row.get("match_type", "")
        if manual_review:
            claim_role = "scope_limited"
        elif match_type == "exact":
            claim_role = claim_map.get("C1", "confirmatory")
        else:
            claim_role = "descriptive"
        rows.append(
            {
                "incident_index": idx,
                "replay_incident": row.get("replay_incident", ""),
                "replay_status": row.get("replay_status", ""),
                "match_type": match_type,
                "match_stage": row.get("match_stage", ""),
                "manual_review_flag": row.get("manual_review_flag", ""),
                "ambiguous_stage_count": to_int(row.get("ambiguous_stage_count")),
                "candidate_count_final_stage": to_int(row.get("candidate_count_final_stage")),
                "verified": row.get("verified", ""),
                "blocker": row.get("blocker", ""),
                "replay_loss_usd": to_float(row.get("replay_loss_usd")),
                "matched_loss_usd": to_float(row.get("matched_loss_usd")),
                "claim_role": claim_role,
            }
        )
    return rows


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    results_path = task_dir / "results.json"
    safe_print("Loading input artifacts...")
    try:
        data = load_inputs(task_dir)
        safe_print("Inputs loaded.")

        evidence_rows, evidence_metrics = build_evidence_table(data)
        baseline_rows, baseline_metrics = build_baseline_table(data)
        provenance_rows, provenance_metrics = build_provenance_table(data)
        claims = build_claim_ledger(data, evidence_metrics, baseline_metrics)
        claim_rows = build_claim_table_rows(claims)
        claim_map = {claim["claim_id"]: claim["claim_class"] for claim in claims}

        safe_print("Building figure datasets...")
        score_vs_outcome_rows = build_score_vs_outcome_figure(data, claim_map)
        sensitivity_rows, sensitivity_summary, research_seed = build_sensitivity_figure(data, claim_map)
        linkage_audit_rows = build_linkage_audit_figure(data, claim_map)

        safe_print("Writing output files...")
        final_tables = evidence_rows + baseline_rows + provenance_rows + claim_rows
        write_csv(
            task_dir / "final_tables.csv",
            final_tables,
            [
                "table_id",
                "table_title",
                "section",
                "row_order",
                "row_label",
                "value_text",
                "value_num",
                "claim_class",
                "evidence_scope",
                "framing_note",
            ],
        )
        write_csv(
            task_dir / "figure_data_score_vs_outcome.csv",
            score_vs_outcome_rows,
            [
                "model",
                "score_metric",
                "score_value",
                "outcome_metric",
                "outcome_value",
                "is_primary_score",
                "claim_role",
            ],
        )
        write_csv(
            task_dir / "figure_data_sensitivity.csv",
            sensitivity_rows,
            [
                "model",
                "threshold_signature",
                "metric",
                "metric_value",
                "low_threshold",
                "high_threshold",
                "claim_role",
            ],
        )
        write_csv(
            task_dir / "figure_data_linkage_audit.csv",
            linkage_audit_rows,
            [
                "incident_index",
                "replay_incident",
                "replay_status",
                "match_type",
                "match_stage",
                "manual_review_flag",
                "ambiguous_stage_count",
                "candidate_count_final_stage",
                "verified",
                "blocker",
                "replay_loss_usd",
                "matched_loss_usd",
                "claim_role",
            ],
        )
        with (task_dir / "claim_ledger.json").open("w", encoding="utf-8") as f:
            json.dump(claims, f, indent=2, ensure_ascii=True)

        results: Dict[str, Any] = {
            "status": "ok",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "task_dir": str(task_dir),
            "inputs": {name: str(path) for name, path in data["paths"].items()},
            "schema_observed": {
                "linkage_manifest_columns": data["manifest_cols"],
                "linkage_summary_columns": data["summary_cols"],
                "robustness_metrics_columns": data["robustness_cols"],
                "baseline_comparison_columns": data["baseline_cols"],
                "weight_threshold_sensitivity_columns": data["sensitivity_cols"],
            },
            "output_files": {
                "final_tables": "final_tables.csv",
                "figure_data_score_vs_outcome": "figure_data_score_vs_outcome.csv",
                "figure_data_sensitivity": "figure_data_sensitivity.csv",
                "figure_data_linkage_audit": "figure_data_linkage_audit.csv",
                "claim_ledger": "claim_ledger.json",
            },
            "key_metrics": {
                "incidents_linked": evidence_metrics["total_incidents"],
                "verified_replays": evidence_metrics["verified_count"],
                "failed_replays": evidence_metrics["failed_count"],
                "missing_replay_tests": evidence_metrics["no_test_count"],
                "manual_review_flags": evidence_metrics["manual_review_count"],
                "primary_model": (baseline_metrics.get("readiness_row") or {}).get("model"),
                "primary_macro_f1": to_float((baseline_metrics.get("readiness_row") or {}).get("macro_f1")),
                "primary_balanced_accuracy": to_float((baseline_metrics.get("readiness_row") or {}).get("balanced_accuracy")),
                "primary_ordinal_concordance": to_float((baseline_metrics.get("readiness_row") or {}).get("ordinal_concordance")),
                "primary_mean_score": to_float((baseline_metrics.get("readiness_row") or {}).get("mean_score")),
                "self_review_scaled_10": (to_float((baseline_metrics.get("readiness_row") or {}).get("mean_score")) or 0.0) * 10.0,
                "plausibly_lifts_self_review_to_at_least_5_0": any(
                    claim.get("claim_id") == "C5" and claim.get("plausibly_lifts_self_review_to_at_least_5_0") is True
                    for claim in claims
                ),
                "best_sensitivity_macro_f1": sensitivity_summary.get("best_metric_value"),
            },
            "claim_ledger": claims,
            "provenance_metrics": provenance_metrics,
            "baseline_summary": {
                "primary_metric_used_for_sort": baseline_metrics.get("primary_metric_used_for_sort"),
                "top_model": baseline_metrics.get("top_model"),
                "delta_macro_vs_best": baseline_metrics.get("delta_macro_vs_best"),
            },
            "sensitivity_summary": sensitivity_summary,
        }

        if research_seed is not None:
            with (task_dir / "research_seed.json").open("w", encoding="utf-8") as f:
                json.dump(research_seed, f, indent=2, ensure_ascii=True)
            results["research_seed"] = research_seed
            results["output_files"]["research_seed"] = "research_seed.json"

        with results_path.open("w", encoding="utf-8") as f:
            json.dump(results, f, indent=2, ensure_ascii=True)
        safe_print("Done.")
        return 0
    except Exception as exc:
        error_payload = {
            "status": "error",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "task_dir": str(task_dir),
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            with results_path.open("w", encoding="utf-8") as f:
                json.dump(error_payload, f, indent=2, ensure_ascii=True)
        except Exception:
            pass
        safe_print(f"Error: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())