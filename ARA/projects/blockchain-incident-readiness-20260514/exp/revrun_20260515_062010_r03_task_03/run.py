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
from pathlib import Path
from statistics import mean


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def read_json(path: Path):
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def parse_bool(value):
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    text = str(value).strip().lower()
    return text in {"true", "1", "yes", "y"}


def parse_int(value):
    if value is None:
        return None
    text = str(value).strip()
    if text == "":
        return None
    try:
        return int(float(text))
    except Exception:
        return None


def parse_float(value):
    if value is None:
        return None
    text = str(value).strip()
    if text == "":
        return None
    try:
        result = float(text)
    except Exception:
        return None
    if math.isnan(result) or math.isinf(result):
        return None
    return result


def read_csv_rows(path: Path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = [dict(row) for row in reader]
        return rows, list(reader.fieldnames or [])


def json_default(value):
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def write_json(path: Path, data):
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=False, ensure_ascii=True, default=json_default)
        handle.write("\n")


def write_csv(path: Path, rows, fieldnames):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def normalize_case_rows(rows):
    normalized = []
    for row in rows:
        new_row = dict(row)
        for key, value in list(new_row.items()):
            if key == "missing_component_count":
                new_row[key] = parse_int(value)
            elif key.startswith("missing_") or key in {
                "has_label_change",
                "stable_id_mismatch_across_joins",
                "has_join_failure",
            }:
                new_row[key] = parse_bool(value)
        normalized.append(new_row)
    return normalized


def normalize_baseline_rows(rows):
    normalized = []
    for row in rows:
        new_row = dict(row)
        for key, value in list(new_row.items()):
            if key in {"metric_defined", "descriptive_only"}:
                new_row[key] = parse_bool(value)
            elif key.startswith(("auc_", "rank_separation_probability", "mean_score_", "median_score_")):
                new_row[key] = parse_float(value)
            elif key.startswith(("n_", "count_")):
                new_row[key] = parse_int(value)
        normalized.append(new_row)
    return normalized


def normalize_comparison_rows(rows):
    normalized = []
    for row in rows:
        new_row = dict(row)
        for key, value in list(new_row.items()):
            if key.startswith("descriptive_only__"):
                new_row[key] = parse_bool(value)
            elif key.startswith(("auc_", "mean_score_", "rank_separation_probability", "delta_")):
                new_row[key] = parse_float(value)
        normalized.append(new_row)
    return normalized


def choose_display_case(row):
    for key in ("stable_case_id_display", "incident_name", "stable_case_key", "case_id"):
        value = str(row.get(key, "")).strip()
        if value:
            return value
    return "unknown_case"


def ratio(count, total):
    if not total:
        return None
    return count / total


def round_or_none(value, digits=4):
    if value is None:
        return None
    return round(value, digits)


def summarize_reconciliation_data(label_summary_data, case_rows):
    output = {
        "source_present": label_summary_data is not None,
        "source_path": None,
        "summary": {},
    }
    if label_summary_data is not None:
        output["summary"] = label_summary_data
        return output

    changed = sum(1 for row in case_rows if row.get("has_label_change"))
    repaired_counts = Counter(str(row.get("repaired_label", "")).strip() for row in case_rows)
    original_counts = Counter(str(row.get("original_label", "")).strip() for row in case_rows)
    output["summary"] = {
        "note": "label_reconciliation_summary.json was not found; summary derived from case audit tables",
        "n_cases": len(case_rows),
        "n_label_changes": changed,
        "share_label_changes": round_or_none(ratio(changed, len(case_rows))),
        "original_label_counts": dict(sorted(original_counts.items())),
        "repaired_label_counts": dict(sorted(repaired_counts.items())),
    }
    return output


def main():
    project_root = Path(__file__).resolve().parent
    task01_dir = project_root.parent / "revrun_20260515_062010_r03_task_01"
    task02_dir = project_root.parent / "revrun_20260515_062010_r03_task_02"

    input_paths = {
        "case_provenance_audit": task01_dir / "case_provenance_audit.csv",
        "case_missingness_matrix": task01_dir / "case_missingness_matrix.csv",
        "label_reconciliation_summary": task01_dir / "label_reconciliation_summary.json",
        "baseline_comparison_results": task02_dir / "baseline_comparison_results.csv",
        "historical_vs_repaired_comparison": task02_dir / "historical_vs_repaired_comparison.csv",
    }

    safe_print("Loading inputs...")

    missing_required = [
        name
        for name in ("case_provenance_audit", "case_missingness_matrix", "baseline_comparison_results")
        if not input_paths[name].exists()
    ]
    if missing_required:
        raise FileNotFoundError(f"Missing required inputs: {missing_required}")

    provenance_rows_raw, provenance_columns = read_csv_rows(input_paths["case_provenance_audit"])
    missingness_rows_raw, missingness_columns = read_csv_rows(input_paths["case_missingness_matrix"])
    baseline_rows_raw, baseline_columns = read_csv_rows(input_paths["baseline_comparison_results"])

    comparison_rows_raw = []
    comparison_columns = []
    if input_paths["historical_vs_repaired_comparison"].exists():
        comparison_rows_raw, comparison_columns = read_csv_rows(input_paths["historical_vs_repaired_comparison"])

    label_summary_data = None
    if input_paths["label_reconciliation_summary"].exists():
        label_summary_data = read_json(input_paths["label_reconciliation_summary"])

    provenance_rows = normalize_case_rows(provenance_rows_raw)
    missingness_rows = normalize_case_rows(missingness_rows_raw)
    baseline_rows = normalize_baseline_rows(baseline_rows_raw)
    comparison_rows = normalize_comparison_rows(comparison_rows_raw)

    safe_print(f"Loaded {len(provenance_rows)} provenance rows, {len(missingness_rows)} missingness rows, {len(baseline_rows)} baseline rows.")

    missingness_by_key = {str(row.get("stable_case_key", "")).strip(): row for row in missingness_rows}

    case_summary_rows = []
    missing_flag_columns = sorted(col for col in missingness_columns if col.startswith("missing_"))
    total_cases = len(provenance_rows)
    contradiction_count = 0
    join_failure_count = 0
    label_change_count = 0
    missing_component_values = []
    repaired_label_counts = Counter()
    transformation_reason_counts = Counter()
    missing_flag_totals = Counter()

    for row in provenance_rows:
        stable_case_key = str(row.get("stable_case_key", "")).strip()
        missing_row = missingness_by_key.get(stable_case_key, {})
        merged = dict(row)
        for col in missing_flag_columns:
            if col in missing_row:
                merged[col] = missing_row[col]

        incident_name = str(merged.get("incident_name", "")).strip()
        if merged.get("match_status") == "matched_with_contradictions":
            contradiction_count += 1
        if merged.get("has_join_failure"):
            join_failure_count += 1
        if merged.get("has_label_change"):
            label_change_count += 1
        missing_component = parse_int(merged.get("missing_component_count"))
        if missing_component is not None:
            missing_component_values.append(missing_component)
        repaired_label = str(merged.get("repaired_label", "")).strip()
        repaired_label_counts[repaired_label] += 1
        transformation_reason = str(merged.get("transformation_reason", "")).strip()
        if transformation_reason:
            transformation_reason_counts[transformation_reason] += 1

        present_missing_flags = []
        for col in missing_flag_columns:
            if parse_bool(merged.get(col)):
                present_missing_flags.append(col)
                missing_flag_totals[col] += 1

        case_summary_rows.append(
            {
                "stable_case_key": stable_case_key,
                "stable_case_id_display": str(merged.get("stable_case_id_display", "")).strip(),
                "case_id": str(merged.get("case_id", "")).strip(),
                "incident_name": incident_name,
                "canonical_slug": str(merged.get("canonical_slug", "")).strip(),
                "chain": str(merged.get("chain", "")).strip(),
                "original_label": str(merged.get("original_label", "")).strip(),
                "repaired_label": repaired_label,
                "has_label_change": bool(merged.get("has_label_change")),
                "join_status": str(merged.get("join_status", "")).strip(),
                "match_status": str(merged.get("match_status", "")).strip(),
                "has_join_failure": bool(merged.get("has_join_failure")),
                "stable_id_mismatch_across_joins": bool(merged.get("stable_id_mismatch_across_joins")),
                "missing_component_count": missing_component,
                "repair_detail": str(merged.get("repair_detail", "")).strip(),
                "transformation_reason": transformation_reason,
                "missing_flags_present": ";".join(present_missing_flags),
                "n_missing_flags_present": len(present_missing_flags),
                "claim_support_status": (
                    "confirmatory_candidate"
                    if repaired_label in {"verified", "verified_replay"} and not present_missing_flags
                    else "descriptive_or_uncertain"
                ),
            }
        )

    case_summary_rows.sort(
        key=lambda row: (
            -(row.get("missing_component_count") or -1),
            row.get("incident_name", ""),
            row.get("stable_case_key", ""),
        )
    )

    safe_print("Synthesizing baseline evidence...")

    score_names = sorted({str(row.get("score_name", "")).strip() for row in baseline_rows if str(row.get("score_name", "")).strip()})
    settings = sorted({str(row.get("setting", "")).strip() for row in baseline_rows if str(row.get("setting", "")).strip()})
    target_columns = sorted({str(row.get("target_label_column", "")).strip() for row in baseline_rows if str(row.get("target_label_column", "")).strip()})

    baseline_by_setting_score = {}
    all_descriptive_only = True
    metric_defined_count = 0
    confirmatory_candidates = []
    baseline_table_rows = []
    ci_widths = []

    for row in baseline_rows:
        setting = str(row.get("setting", "")).strip()
        score_name = str(row.get("score_name", "")).strip()
        baseline_by_setting_score[(setting, score_name)] = row
        metric_defined = bool(row.get("metric_defined"))
        descriptive_only = bool(row.get("descriptive_only"))
        auc_effective = parse_float(row.get("auc_effective"))
        auc_ci_low = parse_float(row.get("auc_ci_low"))
        auc_ci_high = parse_float(row.get("auc_ci_high"))
        mean_pos = parse_float(row.get("mean_score_positive"))
        mean_neg = parse_float(row.get("mean_score_negative"))
        effect_direction = None
        if mean_pos is not None and mean_neg is not None:
            effect_direction = round_or_none(mean_pos - mean_neg)
        if metric_defined:
            metric_defined_count += 1
        if not descriptive_only:
            all_descriptive_only = False
        if (
            metric_defined
            and not descriptive_only
            and auc_effective is not None
            and auc_ci_low is not None
            and auc_ci_low > 0.5
        ):
            confirmatory_candidates.append(
                {
                    "setting": setting,
                    "score_name": score_name,
                    "auc_effective": auc_effective,
                    "auc_ci_low": auc_ci_low,
                    "auc_ci_high": auc_ci_high,
                }
            )
        if auc_ci_low is not None and auc_ci_high is not None:
            ci_widths.append(auc_ci_high - auc_ci_low)
        baseline_table_rows.append(
            {
                "setting": setting,
                "target_label_column": str(row.get("target_label_column", "")).strip(),
                "score_name": score_name,
                "score_label": str(row.get("score_label", "")).strip(),
                "n_cases": parse_int(row.get("n_cases")),
                "n_positive": parse_int(row.get("n_positive")),
                "n_negative": parse_int(row.get("n_negative")),
                "metric_defined": metric_defined,
                "descriptive_only": descriptive_only,
                "orientation": str(row.get("orientation", "")).strip(),
                "auc_effective": round_or_none(auc_effective),
                "auc_ci_low": round_or_none(auc_ci_low),
                "auc_ci_high": round_or_none(auc_ci_high),
                "rank_separation_probability": round_or_none(parse_float(row.get("rank_separation_probability"))),
                "mean_score_positive": round_or_none(mean_pos),
                "mean_score_negative": round_or_none(mean_neg),
                "mean_score_gap_positive_minus_negative": effect_direction,
            }
        )

    comparison_table_rows = []
    largest_positive_delta = None
    largest_negative_delta = None
    for row in comparison_rows:
        delta = parse_float(row.get("delta_auc_repaired_minus_historical"))
        result = {
            "score_name": str(row.get("score_name", "")).strip(),
            "auc_effective__historical": round_or_none(parse_float(row.get("auc_effective__historical"))),
            "auc_effective__repaired": round_or_none(parse_float(row.get("auc_effective__repaired"))),
            "delta_auc_repaired_minus_historical": round_or_none(delta),
            "descriptive_only__historical": bool(row.get("descriptive_only__historical")),
            "descriptive_only__repaired": bool(row.get("descriptive_only__repaired")),
            "rank_separation_probability__historical": round_or_none(parse_float(row.get("rank_separation_probability__historical"))),
            "rank_separation_probability__repaired": round_or_none(parse_float(row.get("rank_separation_probability__repaired"))),
        }
        comparison_table_rows.append(result)
        if delta is not None:
            if largest_positive_delta is None or delta > largest_positive_delta["delta_auc_repaired_minus_historical"]:
                largest_positive_delta = dict(result)
            if delta < 0 and (
                largest_negative_delta is None or delta < largest_negative_delta["delta_auc_repaired_minus_historical"]
            ):
                largest_negative_delta = dict(result)

    aggregate_case_summary = {
        "n_cases": total_cases,
        "n_label_changes": label_change_count,
        "share_label_changes": round_or_none(ratio(label_change_count, total_cases)),
        "n_join_failures": join_failure_count,
        "share_join_failures": round_or_none(ratio(join_failure_count, total_cases)),
        "n_contradictory_matches": contradiction_count,
        "share_contradictory_matches": round_or_none(ratio(contradiction_count, total_cases)),
        "mean_missing_component_count": round_or_none(mean(missing_component_values) if missing_component_values else None),
        "max_missing_component_count": max(missing_component_values) if missing_component_values else None,
        "repaired_label_counts": dict(sorted(repaired_label_counts.items())),
        "top_transformation_reasons": [
            {"transformation_reason": reason, "n_cases": count}
            for reason, count in transformation_reason_counts.most_common(5)
        ],
        "missing_flag_totals": dict(sorted(missing_flag_totals.items())),
    }

    baseline_aggregate_summary = {
        "n_rows": len(baseline_rows),
        "settings": settings,
        "target_label_columns": target_columns,
        "score_names": score_names,
        "metric_defined_rows": metric_defined_count,
        "all_rows_descriptive_only": all_descriptive_only,
        "n_confirmatory_candidates": len(confirmatory_candidates),
        "mean_auc_ci_width": round_or_none(mean(ci_widths) if ci_widths else None),
        "best_auc_rows": sorted(
            [
                {
                    "setting": row["setting"],
                    "score_name": row["score_name"],
                    "auc_effective": row["auc_effective"],
                    "auc_ci_low": row["auc_ci_low"],
                    "auc_ci_high": row["auc_ci_high"],
                    "descriptive_only": row["descriptive_only"],
                }
                for row in baseline_table_rows
                if row["auc_effective"] is not None
            ],
            key=lambda item: (item["auc_effective"], item["auc_ci_low"] if item["auc_ci_low"] is not None else -1),
            reverse=True,
        )[:3],
    }

    if comparison_table_rows:
        baseline_aggregate_summary["largest_positive_repaired_delta"] = largest_positive_delta
        baseline_aggregate_summary["largest_negative_repaired_delta"] = largest_negative_delta

    reconciliation_summary = summarize_reconciliation_data(label_summary_data, provenance_rows)
    reconciliation_summary["source_path"] = str(input_paths["label_reconciliation_summary"].relative_to(project_root)) if input_paths["label_reconciliation_summary"].exists() else None

    safe_print("Writing paper summary CSV...")

    summary_csv_rows = []
    for row in case_summary_rows:
        out_row = dict(row)
        out_row["record_type"] = "case"
        summary_csv_rows.append(out_row)

    aggregate_rows = [
        ("n_cases", aggregate_case_summary["n_cases"]),
        ("n_label_changes", aggregate_case_summary["n_label_changes"]),
        ("share_label_changes", aggregate_case_summary["share_label_changes"]),
        ("n_join_failures", aggregate_case_summary["n_join_failures"]),
        ("share_join_failures", aggregate_case_summary["share_join_failures"]),
        ("n_contradictory_matches", aggregate_case_summary["n_contradictory_matches"]),
        ("share_contradictory_matches", aggregate_case_summary["share_contradictory_matches"]),
        ("mean_missing_component_count", aggregate_case_summary["mean_missing_component_count"]),
        ("max_missing_component_count", aggregate_case_summary["max_missing_component_count"]),
        ("baseline_rows", baseline_aggregate_summary["n_rows"]),
        ("baseline_all_descriptive_only", baseline_aggregate_summary["all_rows_descriptive_only"]),
        ("baseline_confirmatory_candidates", baseline_aggregate_summary["n_confirmatory_candidates"]),
        ("baseline_mean_auc_ci_width", baseline_aggregate_summary["mean_auc_ci_width"]),
    ]
    for metric_name, metric_value in aggregate_rows:
        summary_csv_rows.append(
            {
                "record_type": "aggregate",
                "stable_case_key": "",
                "stable_case_id_display": "",
                "case_id": "",
                "incident_name": "",
                "canonical_slug": "",
                "chain": "",
                "original_label": "",
                "repaired_label": "",
                "has_label_change": "",
                "join_status": "",
                "match_status": metric_name,
                "has_join_failure": "",
                "stable_id_mismatch_across_joins": "",
                "missing_component_count": "",
                "repair_detail": "",
                "transformation_reason": "",
                "missing_flags_present": "",
                "n_missing_flags_present": "",
                "claim_support_status": metric_value,
            }
        )

    summary_fieldnames = [
        "record_type",
        "stable_case_key",
        "stable_case_id_display",
        "case_id",
        "incident_name",
        "canonical_slug",
        "chain",
        "original_label",
        "repaired_label",
        "has_label_change",
        "join_status",
        "match_status",
        "has_join_failure",
        "stable_id_mismatch_across_joins",
        "missing_component_count",
        "repair_detail",
        "transformation_reason",
        "missing_flags_present",
        "n_missing_flags_present",
        "claim_support_status",
    ]
    write_csv(project_root / "paper_remediation_summary.csv", summary_csv_rows, summary_fieldnames)

    case_audit_table = []
    for row in case_summary_rows[: min(15, len(case_summary_rows))]:
        case_audit_table.append(
            {
                "stable_case_id_display": row["stable_case_id_display"],
                "incident_name": row["incident_name"],
                "chain": row["chain"],
                "original_label": row["original_label"],
                "repaired_label": row["repaired_label"],
                "missing_component_count": row["missing_component_count"],
                "match_status": row["match_status"],
                "has_join_failure": row["has_join_failure"],
                "has_label_change": row["has_label_change"],
                "claim_support_status": row["claim_support_status"],
            }
        )

    uncertainty_table = [
        {
            "uncertainty_source": "contradictory_case_matches",
            "count": contradiction_count,
            "share_of_cases": round_or_none(ratio(contradiction_count, total_cases)),
            "interpretation": "Case provenance still includes contradictions after repair.",
        },
        {
            "uncertainty_source": "join_failures",
            "count": join_failure_count,
            "share_of_cases": round_or_none(ratio(join_failure_count, total_cases)),
            "interpretation": "Some cases remain partially unmatched across sources.",
        },
        {
            "uncertainty_source": "label_reconciliation_summary_missing",
            "count": 0 if label_summary_data is not None else 1,
            "share_of_cases": None,
            "interpretation": "Structured reconciliation JSON was unavailable and had to be reconstructed from case-level CSV outputs.",
        },
        {
            "uncertainty_source": "descriptive_only_baseline_rows",
            "count": sum(1 for row in baseline_rows if row.get("descriptive_only")),
            "share_of_cases": round_or_none(ratio(sum(1 for row in baseline_rows if row.get("descriptive_only")), len(baseline_rows))),
            "interpretation": "Benchmark rows are marked descriptive-only and therefore do not support strong confirmatory performance claims.",
        },
    ]

    final_remediation_tables = {
        "metadata": {
            "generated_by": "run.py",
            "project_root": str(project_root),
            "inputs": {name: str(path) for name, path in input_paths.items()},
            "available_input_columns": {
                "case_provenance_audit": provenance_columns,
                "case_missingness_matrix": missingness_columns,
                "baseline_comparison_results": baseline_columns,
                "historical_vs_repaired_comparison": comparison_columns,
            },
        },
        "tables": [
            {
                "table_id": "table_case_audit",
                "title": "Case-level remediation audit after provenance repair",
                "caption": "Highest-missingness cases shown first; labels, contradictions, and residual missing components summarize whether each case can support confirmatory use.",
                "columns": list(case_audit_table[0].keys()) if case_audit_table else [],
                "rows": case_audit_table,
            },
            {
                "table_id": "table_provenance_aggregate",
                "title": "Aggregate provenance reconciliation and missingness summary",
                "caption": "Counts and shares describe how much case-level repair was needed and how much uncertainty remains after reconciliation.",
                "rows": aggregate_case_summary,
            },
            {
                "table_id": "table_baseline_summary",
                "title": "Baseline benchmark summary under historical and repaired labels",
                "caption": "All rows retain the source-provided descriptive-only flag; AUC values are therefore suitable for conditional descriptive reporting rather than broad confirmatory efficacy claims.",
                "columns": list(baseline_table_rows[0].keys()) if baseline_table_rows else [],
                "rows": baseline_table_rows,
            },
            {
                "table_id": "table_historical_vs_repaired",
                "title": "Historical versus repaired label comparison",
                "caption": "Delta AUC values show whether label repair changes score ordering, while preserving the descriptive-only status carried by the source benchmark output.",
                "columns": list(comparison_table_rows[0].keys()) if comparison_table_rows else [],
                "rows": comparison_table_rows,
            },
            {
                "table_id": "table_uncertainty_summary",
                "title": "Residual uncertainty summary",
                "caption": "Residual uncertainty is reported explicitly to keep the revised manuscript claims bounded by remaining provenance and validation gaps.",
                "columns": list(uncertainty_table[0].keys()) if uncertainty_table else [],
                "rows": uncertainty_table,
            },
        ],
        "reconciliation_summary": reconciliation_summary,
    }
    write_json(project_root / "final_remediation_tables.json", final_remediation_tables)

    best_auc_text = None
    if baseline_aggregate_summary["best_auc_rows"]:
        best = baseline_aggregate_summary["best_auc_rows"][0]
        best_auc_text = (
            f"Best observed AUC was {best['auc_effective']} for {best['score_name']} under "
            f"{best['setting']} labels, but the row remains descriptive-only."
        )

    figures_manifest = {
        "figures": [
            {
                "figure_id": "fig_case_missingness_ranked",
                "source_artifact": "paper_remediation_summary.csv",
                "figure_type": "bar_chart",
                "paper_usable": True,
                "title": "Residual case-level missingness after provenance repair",
                "caption": "Ranked missing-component counts show which incidents remain the main uncertainty drivers after reconciliation, with contradictory matches and join failures available for annotation.",
                "x": "stable_case_id_display",
                "y": "missing_component_count",
            },
            {
                "figure_id": "fig_baseline_auc_historical_vs_repaired",
                "source_artifact": "final_remediation_tables.json",
                "figure_type": "paired_point_plot",
                "paper_usable": True,
                "title": "Benchmark AUC under historical versus repaired labels",
                "caption": "Paired AUC points summarize how provenance repair changes score ordering across benchmarks. The figure should be labeled descriptive-only in the manuscript because every source row carries that restriction.",
                "x": "score_name",
                "y_series": ["auc_effective__historical", "auc_effective__repaired"],
            },
            {
                "figure_id": "fig_uncertainty_waterfall",
                "source_artifact": "final_remediation_tables.json",
                "figure_type": "waterfall_or_stacked_bar",
                "paper_usable": True,
                "title": "Residual uncertainty factors bounding the revised claim set",
                "caption": "Counts of contradictions, join failures, and descriptive-only benchmark rows provide a compact visual rationale for narrowing the paper claim to benchmark-conditional descriptive findings.",
                "x": "uncertainty_source",
                "y": "count",
            },
        ],
        "notes": {
            "best_auc_context": best_auc_text,
            "label_reconciliation_summary_missing": label_summary_data is None,
        },
    }
    write_json(project_root / "final_figures_manifest.json", figures_manifest)

    supported_confirmatory_claims = []
    unsupported_confirmatory_claims = []
    descriptive_only_claims = []

    if confirmatory_candidates:
        supported_confirmatory_claims.append(
            {
                "claim": "Some benchmark metrics remain confirmatory after repair.",
                "support": confirmatory_candidates,
                "conditions": [
                    "Only rows with descriptive_only=False and confidence intervals above chance are included."
                ],
            }
        )
    else:
        unsupported_confirmatory_claims.append(
            {
                "claim": "The repaired benchmark results support a broad confirmatory performance claim.",
                "reason": "No baseline row satisfied a confirmatory criterion; all available rows are marked descriptive-only by the source output.",
                "evidence": {
                    "all_rows_descriptive_only": all_descriptive_only,
                    "n_baseline_rows": len(baseline_rows),
                    "n_confirmatory_candidates": len(confirmatory_candidates),
                },
            }
        )

    descriptive_only_claims.append(
        {
            "claim": "After provenance repair, benchmark ordering can be described conditionally for the evaluated case set, but should not be generalized as confirmatory validation.",
            "evidence": baseline_aggregate_summary["best_auc_rows"],
            "conditions": [
                "Use descriptive-only wording.",
                "State the repaired label setting explicitly when citing values.",
                "Report uncertainty from provenance contradictions and join failures alongside benchmark values.",
            ],
        }
    )
    descriptive_only_claims.append(
        {
            "claim": "Provenance reconciliation materially changed case labels and therefore changes the benchmark context that the revised manuscript should describe.",
            "evidence": {
                "n_label_changes": aggregate_case_summary["n_label_changes"],
                "share_label_changes": aggregate_case_summary["share_label_changes"],
                "largest_positive_repaired_delta": baseline_aggregate_summary.get("largest_positive_repaired_delta"),
            },
            "conditions": [
                "Describe this as dataset repair and benchmark-context revision, not as proof of model robustness."
            ],
        }
    )

    claim_boundary_summary = {
        "claim_boundary": "narrow_benchmark_conditional",
        "supported_confirmatory_claims": supported_confirmatory_claims,
        "unsupported_confirmatory_claims": unsupported_confirmatory_claims,
        "descriptive_only_claims": descriptive_only_claims,
        "residual_uncertainty": uncertainty_table,
        "recommended_manuscript_language": {
            "allowed": [
                "Following provenance repair, the benchmark results provide descriptive, benchmark-conditional evidence about score ordering on the repaired case set.",
                "Label reconciliation changes the evaluation context and modestly shifts some AUC values, so repaired-label summaries should replace unreconciled baseline summaries."
            ],
            "avoid": [
                "Do not claim broad empirical validation or strong confirmatory superiority from the current benchmark outputs.",
                "Do not imply that repaired benchmark values establish generalizable predictive performance beyond the repaired case set."
            ],
        },
    }
    write_json(project_root / "claim_boundary_summary.json", claim_boundary_summary)

    research_seed = None
    if all_descriptive_only and comparison_table_rows:
        research_seed = {
            "title": "Provenance repair changes benchmark AUCs, but every benchmark row remains descriptive-only",
            "summary": "Label repair measurably shifts several score AUCs, yet no evaluated baseline row exits descriptive-only status. This creates a tension between improved provenance fidelity and the inability to convert the benchmark into confirmatory evidence.",
            "seed_type": "negative_result",
            "trigger": {
                "all_rows_descriptive_only": True,
                "largest_positive_repaired_delta": baseline_aggregate_summary.get("largest_positive_repaired_delta"),
                "n_label_changes": aggregate_case_summary["n_label_changes"],
            },
            "follow_up_questions": [
                "Which missing provenance components most strongly determine whether a repaired case can support confirmatory evaluation?",
                "Would expanding the positive class or redefining the benchmark endpoint reduce descriptive-only status without compromising validity?",
                "Are the AUC shifts after label repair concentrated in specific readiness metrics or incident subgroups?"
            ],
            "tags": [
                "benchmark-validity",
                "provenance-repair",
                "descriptive-only",
                "negative-result"
            ],
            "confidence": "medium",
            "evidence_paths": [
                "paper_remediation_summary.csv",
                "final_remediation_tables.json",
                "claim_boundary_summary.json",
                str(input_paths["baseline_comparison_results"]),
                str(input_paths["historical_vs_repaired_comparison"]),
            ],
        }
        write_json(project_root / "research_seed.json", research_seed)

    results = {
        "status": "ok",
        "project_root": str(project_root),
        "inputs_found": {name: path.exists() for name, path in input_paths.items()},
        "key_metrics": {
            "n_cases": total_cases,
            "n_label_changes": aggregate_case_summary["n_label_changes"],
            "share_label_changes": aggregate_case_summary["share_label_changes"],
            "n_join_failures": aggregate_case_summary["n_join_failures"],
            "n_contradictory_matches": aggregate_case_summary["n_contradictory_matches"],
            "mean_missing_component_count": aggregate_case_summary["mean_missing_component_count"],
            "baseline_rows": baseline_aggregate_summary["n_rows"],
            "baseline_all_descriptive_only": baseline_aggregate_summary["all_rows_descriptive_only"],
            "baseline_confirmatory_candidates": baseline_aggregate_summary["n_confirmatory_candidates"],
            "best_auc_rows": baseline_aggregate_summary["best_auc_rows"],
            "largest_positive_repaired_delta": baseline_aggregate_summary.get("largest_positive_repaired_delta"),
            "largest_negative_repaired_delta": baseline_aggregate_summary.get("largest_negative_repaired_delta"),
        },
        "outputs": {
            "paper_remediation_summary_csv": "paper_remediation_summary.csv",
            "final_remediation_tables_json": "final_remediation_tables.json",
            "final_figures_manifest_json": "final_figures_manifest.json",
            "claim_boundary_summary_json": "claim_boundary_summary.json",
        },
        "research_seed": research_seed,
        "notes": [
            "label_reconciliation_summary.json was not present and was replaced with a derived summary from case-level artifacts." if label_summary_data is None else "Used provided label reconciliation summary JSON.",
            "Baseline evidence remains descriptive-only unless a source row explicitly indicates otherwise.",
        ],
    }
    write_json(project_root / "results.json", results)

    safe_print("Done.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {exc}")
        sys.exit(1)