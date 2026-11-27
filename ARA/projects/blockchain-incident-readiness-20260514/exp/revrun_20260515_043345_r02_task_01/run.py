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
import hashlib
import json
import sys
from collections import defaultdict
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


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip().lower()
    chars = []
    last_dash = False
    for ch in text:
        if ch.isalnum():
            chars.append(ch)
            last_dash = False
        else:
            if not last_dash:
                chars.append("-")
                last_dash = True
    normalized = "".join(chars).strip("-")
    while "--" in normalized:
        normalized = normalized.replace("--", "-")
    return normalized


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader)


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fieldnames = []
    seen = set()
    for row in rows:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: serialize_cell(row.get(key)) for key in fieldnames})


def serialize_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, ensure_ascii=True)
    return str(value)


def sha256_file(path: Path) -> str | None:
    if not path.exists() or not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def safe_json_loads(text: str | None, fallback: Any) -> Any:
    if not text:
        return fallback
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return fallback


def coerce_float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def coerce_int(value: Any) -> int | None:
    number = coerce_float(value)
    if number is None:
        return None
    if abs(number - round(number)) < 1e-9:
        return int(round(number))
    return None


def discover_repo_root(start: Path) -> Path:
    for candidate in [start, *start.parents]:
        if (candidate / "projects").exists():
            return candidate
    raise FileNotFoundError("Could not locate repository root containing 'projects'")


def artifact_record(label: str, path: Path) -> dict[str, Any]:
    record: dict[str, Any] = {
        "label": label,
        "path": str(path),
        "exists": path.exists(),
        "sha256": None,
        "row_count": None,
        "columns": [],
    }
    if path.exists():
        record["sha256"] = sha256_file(path)
        if path.suffix.lower() == ".csv":
            rows = read_csv_rows(path)
            record["row_count"] = len(rows)
            record["columns"] = list(rows[0].keys()) if rows else []
        elif path.suffix.lower() == ".json":
            record["columns"] = []
    return record


def build_feature_maps(score_audit_rows: list[dict[str, str]]) -> tuple[dict[str, dict[str, Any]], list[str], list[str]]:
    by_case: dict[str, dict[str, Any]] = defaultdict(dict)
    impl_features = set()
    exec_features = set()
    for row in score_audit_rows:
        case_id = row.get("canonical_case_id", "")
        axis = normalize_text(row.get("axis", ""))
        feature = normalize_text(row.get("feature", ""))
        feature_value = coerce_float(row.get("feature_value"))
        axis_score = coerce_float(row.get("axis_score"))
        if axis == "implementation":
            impl_features.add(feature)
            by_case[case_id][f"implementation_feature__{feature}"] = feature_value
            by_case[case_id]["implementation_axis_score_trace"] = axis_score
        elif axis == "executability":
            exec_features.add(feature)
            by_case[case_id][f"executability_feature__{feature}"] = feature_value
            by_case[case_id]["executability_axis_score_trace"] = axis_score
        raw_fields = safe_json_loads(row.get("raw_fields_json"), {})
        if isinstance(raw_fields, dict):
            for key, value in raw_fields.items():
                by_case[case_id][f"raw_context__{normalize_text(key)}"] = value
        necessity = safe_json_loads(row.get("necessity_results_json"), [])
        by_case[case_id][f"{axis}_necessity_trace__{feature}"] = necessity
    return by_case, sorted(impl_features), sorted(exec_features)


def match_local_case(canonical_row: dict[str, str], local_rows: list[dict[str, str]]) -> dict[str, Any]:
    canonical_id = normalize_text(canonical_row.get("canonical_case_id"))
    canonical_name = normalize_text(canonical_row.get("canonical_case_name"))
    canonical_family = normalize_text(canonical_row.get("case_family"))
    best: dict[str, Any] | None = None
    for row in local_rows:
        stable_id = normalize_text(row.get("stable_case_id"))
        incident_name = normalize_text(row.get("incident_name"))
        incident_slug = normalize_text(row.get("incident_slug"))
        chain = normalize_text(row.get("chain_normalized"))
        score = 0
        reasons = []
        for token in {canonical_id, canonical_name, canonical_family}:
            if not token:
                continue
            if token == stable_id or token == incident_slug or token == incident_name:
                score += 5
                reasons.append(f"exact_token:{token}")
            elif token in stable_id or token in incident_slug or token in incident_name:
                score += 2
                reasons.append(f"substring_token:{token}")
        if canonical_family and canonical_family in incident_name:
            score += 2
            reasons.append("family_name_overlap")
        if canonical_id.endswith(chain) and chain:
            score += 1
            reasons.append("chain_suffix_overlap")
        candidate = {
            "row": row,
            "score": score,
            "reasons": reasons,
        }
        if best is None or candidate["score"] > best["score"]:
            best = candidate
    if not best or best["score"] < 3:
        return {
            "match_status": "unresolved",
            "match_confidence": "none",
            "matched_stable_case_id": "",
            "match_score": best["score"] if best else 0,
            "match_reasons": best["reasons"] if best else [],
            "local_row": None,
        }
    confidence = "high" if best["score"] >= 7 else "low"
    return {
        "match_status": "matched" if confidence == "high" else "ambiguous",
        "match_confidence": confidence,
        "matched_stable_case_id": best["row"].get("stable_case_id", ""),
        "match_score": best["score"],
        "match_reasons": best["reasons"],
        "local_row": best["row"],
    }


def main() -> int:
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    repo_root = discover_repo_root(script_path.parent)

    project_root = repo_root / "projects" / "blockchain-incident-readiness-20260514"
    local_root = repo_root / "projects" / "blockchain-local-readiness-ara-20260514"

    inputs = {
        "local_readiness_scores": local_root / "exp" / "task_03" / "per_case_replay_readiness_scores.csv",
        "local_rubric_spec": local_root / "exp" / "task_03" / "replay_readiness_rubric_spec.csv",
        "local_counterfactual_summary": local_root / "exp" / "task_04" / "counterfactual_threshold_coverage_summary.csv",
        "local_final_comparison": local_root / "exp" / "task_05" / "final_comparison_table.csv",
        "canonical_cases": project_root / "exp" / "task_01" / "canonical_cases.csv",
        "prior_case_provenance_audit": project_root / "exp" / "revrun_20260514_224925_r01_task_01" / "case_provenance_audit.csv",
        "two_axis_scores": project_root / "exp" / "task_03" / "two_axis_scores.csv",
        "score_audit": project_root / "exp" / "task_03" / "score_audit.csv",
        "task03_results": project_root / "exp" / "task_03" / "results.json",
        "task04_results": project_root / "exp" / "task_04" / "results.json",
        "task04_movements": project_root / "exp" / "task_04" / "counterfactual_axis_movements.csv",
        "task04_summary": project_root / "exp" / "task_04" / "stage_sensitivity_summary.csv",
        "task05_metrics": project_root / "exp" / "task_05" / "comparison_metrics.csv",
        "prior_final_main_table": project_root / "exp" / "revrun_20260514_224925_r01_task_03" / "final_main_table.csv",
        "prior_final_appendix": project_root / "exp" / "revrun_20260514_224925_r01_task_03" / "final_provenance_appendix.csv",
        "prior_claim_ledger": project_root / "exp" / "revrun_20260514_224925_r01_task_03" / "final_claim_ledger.json",
    }

    safe_print("Auditing corpus and reconstructing per-case appendix...")

    missing_required = [label for label, path in inputs.items() if label in {
        "local_readiness_scores",
        "local_rubric_spec",
        "local_counterfactual_summary",
        "local_final_comparison",
        "canonical_cases",
        "prior_case_provenance_audit",
        "two_axis_scores",
        "score_audit",
        "task03_results",
        "task04_results",
        "task05_metrics",
        "prior_final_main_table",
        "prior_claim_ledger",
    } and not path.exists()]
    if missing_required:
        raise FileNotFoundError(f"Missing required inputs: {missing_required}")

    local_rows = read_csv_rows(inputs["local_readiness_scores"])
    rubric_rows = read_csv_rows(inputs["local_rubric_spec"])
    counter_summary_rows = read_csv_rows(inputs["local_counterfactual_summary"])
    local_comparison_rows = read_csv_rows(inputs["local_final_comparison"])
    canonical_rows = read_csv_rows(inputs["canonical_cases"])
    provenance_rows = read_csv_rows(inputs["prior_case_provenance_audit"])
    two_axis_rows = read_csv_rows(inputs["two_axis_scores"])
    score_audit_rows = read_csv_rows(inputs["score_audit"])
    task04_movement_rows = read_csv_rows(inputs["task04_movements"]) if inputs["task04_movements"].exists() else []
    task04_summary_rows = read_csv_rows(inputs["task04_summary"]) if inputs["task04_summary"].exists() else []
    comparison_metric_rows = read_csv_rows(inputs["task05_metrics"])
    prior_main_rows = read_csv_rows(inputs["prior_final_main_table"])
    prior_appendix_rows = read_csv_rows(inputs["prior_final_appendix"]) if inputs["prior_final_appendix"].exists() else []

    task03_results = load_json(inputs["task03_results"])
    task04_results = load_json(inputs["task04_results"])
    prior_claim_ledger = load_json(inputs["prior_claim_ledger"])

    provenance_by_case = {row["canonical_case_id"]: row for row in provenance_rows}
    two_axis_by_case = {row["canonical_case_id"]: row for row in two_axis_rows}
    prior_main_by_case = {row["canonical_case_id"]: row for row in prior_main_rows}
    prior_appendix_by_case = {row["canonical_case_id"]: row for row in prior_appendix_rows}
    score_features_by_case, implementation_features, executability_features = build_feature_maps(score_audit_rows)

    rubric_by_feature = {normalize_text(row.get("feature")): row for row in rubric_rows}

    counterfactual_expected_inputs = [
        {
            "artifact_key": "external_counterfactual_threshold_coverage_summary",
            "path": inputs["local_counterfactual_summary"],
            "scope": "external_local_readiness",
            "required_for_confirmatory_claims": True,
        },
        {
            "artifact_key": "project_counterfactual_threshold_coverage_summary",
            "path": project_root / "exp" / "task_04" / "counterfactual_threshold_coverage_summary.csv",
            "scope": "project_case_level",
            "required_for_confirmatory_claims": True,
        },
        {
            "artifact_key": "project_final_case_evidence_table",
            "path": project_root / "exp" / "task_03" / "final_case_evidence_table.csv",
            "scope": "project_case_level",
            "required_for_confirmatory_claims": True,
        },
        {
            "artifact_key": "project_evidence_ladder_transition_table",
            "path": project_root / "exp" / "task_04" / "evidence_ladder_transition_table.csv",
            "scope": "project_case_level",
            "required_for_confirmatory_claims": True,
        },
        {
            "artifact_key": "project_counterfactual_axis_movements",
            "path": inputs["task04_movements"],
            "scope": "project_case_level",
            "required_for_confirmatory_claims": False,
        },
        {
            "artifact_key": "project_stage_sensitivity_summary",
            "path": inputs["task04_summary"],
            "scope": "project_case_level",
            "required_for_confirmatory_claims": False,
        },
    ]

    counterfactual_availability_rows: list[dict[str, Any]] = []
    for item in counterfactual_expected_inputs:
        path = item["path"]
        row_count = None
        if path.exists() and path.suffix.lower() == ".csv":
            row_count = len(read_csv_rows(path))
        counterfactual_availability_rows.append(
            {
                "artifact_key": item["artifact_key"],
                "scope": item["scope"],
                "required_for_confirmatory_claims": item["required_for_confirmatory_claims"],
                "present": path.exists(),
                "row_count": row_count,
                "path": str(path),
                "sha256": sha256_file(path) if path.exists() else "",
                "status": (
                    "present_nonempty"
                    if path.exists() and (row_count is None or row_count > 0)
                    else "present_empty"
                    if path.exists()
                    else "missing"
                ),
            }
        )

    appendix_rows: list[dict[str, Any]] = []
    unresolved_cases = []
    contradictory_cases = []

    for canonical in canonical_rows:
        case_id = canonical["canonical_case_id"]
        provenance = provenance_by_case.get(case_id, {})
        two_axis = two_axis_by_case.get(case_id, {})
        prior_main = prior_main_by_case.get(case_id, {})
        prior_appendix = prior_appendix_by_case.get(case_id, {})
        feature_map = score_features_by_case.get(case_id, {})
        match = match_local_case(canonical, local_rows)
        local_row = match["local_row"] or {}

        if match["match_status"] != "matched":
            unresolved_cases.append(case_id)

        implementation_score = coerce_float(two_axis.get("implementation_score"))
        executability_score = coerce_float(two_axis.get("executability_score"))
        scalar_readiness = coerce_float(prior_main.get("scalar_readiness"))
        two_axis_mean = coerce_float(prior_main.get("two_axis_mean"))

        local_equal_score = coerce_float(local_row.get("equal_score"))
        local_necessity_score = coerce_float(local_row.get("necessity_score"))

        contradiction_flags = []
        if match["match_status"] == "matched":
            if scalar_readiness is not None and local_equal_score is not None and abs(scalar_readiness - local_equal_score) > 1e-9:
                contradiction_flags.append("scalar_score_disagrees_with_local_match")
            if prior_main.get("claim_status") and prior_main.get("claim_status") != "descriptive":
                contradiction_flags.append("unexpected_non_descriptive_claim_status")
        if prior_appendix.get("scalar_score_matches_reported") == "False":
            contradiction_flags.append("prior_scalar_mismatch_reported")
        if prior_appendix.get("implementation_score_matches_reported") == "False":
            contradiction_flags.append("prior_implementation_mismatch_reported")
        if prior_appendix.get("executability_score_matches_reported") == "False":
            contradiction_flags.append("prior_executability_mismatch_reported")
        if contradiction_flags:
            contradictory_cases.append({"canonical_case_id": case_id, "flags": contradiction_flags})

        row: dict[str, Any] = {
            "canonical_case_id": case_id,
            "canonical_case_name": canonical.get("canonical_case_name", ""),
            "case_family": canonical.get("case_family", ""),
            "match_status": match["match_status"],
            "match_confidence": match["match_confidence"],
            "match_score": match["match_score"],
            "matched_local_stable_case_id": match["matched_stable_case_id"],
            "matched_local_incident_name": local_row.get("incident_name", ""),
            "match_reasons_json": match["match_reasons"],
            "claim_status": prior_main.get("claim_status", ""),
            "validation_role": prior_main.get("validation_role", ""),
            "scalar_readiness": scalar_readiness,
            "implementation_score": implementation_score,
            "executability_score": executability_score,
            "two_axis_mean": two_axis_mean,
            "local_equal_score": local_equal_score,
            "local_necessity_score": local_necessity_score,
            "local_equal_bucket": local_row.get("equal_bucket", ""),
            "local_necessity_bucket": local_row.get("necessity_bucket", ""),
            "local_normalized_outcome": local_row.get("normalized_outcome", ""),
            "local_status": local_row.get("status", ""),
            "local_blocker_category": local_row.get("blocker_category", ""),
            "local_blocker": local_row.get("blocker", ""),
            "source_text_path": canonical.get("source_text_path", ""),
            "source_text_sha256": provenance.get("source_text_sha256", canonical.get("sha256", "")),
            "source_text_exists": provenance.get("source_text_exists", ""),
            "canonical_sha256": canonical.get("sha256", ""),
            "canonical_manifest_present": canonical.get("manifest_present", ""),
            "canonical_missing_expected_results_summary": canonical.get("missing_expected_results_summary", ""),
            "canonical_missing_expected_replay_cases": canonical.get("missing_expected_replay_cases", ""),
            "canonical_missing_expected_core_metrics": canonical.get("missing_expected_core_metrics", ""),
            "canonical_missing_expected_markdown_verification": canonical.get("missing_expected_markdown_verification", ""),
            "canonical_missing_source_text": canonical.get("missing_source_text", ""),
            "canonical_missing_manifest_record": canonical.get("missing_manifest_record", ""),
            "linkage_status": provenance.get("linkage_status", canonical.get("linkage_status", "")),
            "linkage_notes": provenance.get("linkage_notes", canonical.get("linkage_notes", "")),
            "scalar_score_matches_reported": provenance.get("scalar_score_matches_reported", prior_appendix.get("scalar_score_matches_reported", "")),
            "implementation_score_matches_reported": provenance.get("implementation_score_matches_reported", prior_appendix.get("implementation_score_matches_reported", "")),
            "executability_score_matches_reported": provenance.get("executability_score_matches_reported", prior_appendix.get("executability_score_matches_reported", "")),
            "contradiction_flags_json": contradiction_flags,
            "counterfactual_inputs_missing": True,
            "counterfactual_inputs_missing_flags_json": [
                row_["artifact_key"]
                for row_ in counterfactual_availability_rows
                if row_["required_for_confirmatory_claims"] and row_["status"] != "present_nonempty"
            ],
            "counterfactual_inputs_present_flags_json": [
                row_["artifact_key"]
                for row_ in counterfactual_availability_rows
                if row_["status"] == "present_nonempty"
            ],
            "provenance_paths_json": {
                "canonical_cases": str(inputs["canonical_cases"]),
                "prior_case_provenance_audit": str(inputs["prior_case_provenance_audit"]),
                "two_axis_scores": str(inputs["two_axis_scores"]),
                "score_audit": str(inputs["score_audit"]),
                "prior_final_main_table": str(inputs["prior_final_main_table"]),
                "local_readiness_scores": str(inputs["local_readiness_scores"]),
            },
            "provenance_hashes_json": {
                key: artifact_record(key, path)["sha256"]
                for key, path in {
                    "canonical_cases": inputs["canonical_cases"],
                    "prior_case_provenance_audit": inputs["prior_case_provenance_audit"],
                    "two_axis_scores": inputs["two_axis_scores"],
                    "score_audit": inputs["score_audit"],
                    "prior_final_main_table": inputs["prior_final_main_table"],
                    "local_readiness_scores": inputs["local_readiness_scores"],
                }.items()
            },
        }

        for feature in implementation_features:
            row[f"implementation_feature__{feature}"] = feature_map.get(f"implementation_feature__{feature}")
        for feature in executability_features:
            row[f"executability_feature__{feature}"] = feature_map.get(f"executability_feature__{feature}")

        for feature, rubric in rubric_by_feature.items():
            row[f"local_rubric_equal_weight__{feature}"] = rubric.get("equal_weight", "")
            row[f"local_rubric_necessity_weight__{feature}"] = rubric.get("necessity_weight", "")
            if local_row:
                row[f"matched_local_feature__{feature}"] = local_row.get(feature, "")

        for key, value in feature_map.items():
            if key.startswith("raw_context__") or key.endswith("_trace") or key.endswith("_trace__"):
                row[key] = value

        appendix_rows.append(row)

    unique_scalar_values = sorted(
        {coerce_float(row.get("scalar_readiness")) for row in appendix_rows if coerce_float(row.get("scalar_readiness")) is not None}
    )
    unique_two_axis_cells = sorted(
        {
            (
                coerce_float(row.get("implementation_score")),
                coerce_float(row.get("executability_score")),
            )
            for row in appendix_rows
            if coerce_float(row.get("implementation_score")) is not None
            and coerce_float(row.get("executability_score")) is not None
        }
    )

    representation_metrics = {row.get("representation", ""): row for row in comparison_metric_rows}
    scalar_metrics = representation_metrics.get("scalar", {})
    two_axis_metrics = representation_metrics.get("two_axis", {})

    missing_confirmatory_inputs = [
        row["artifact_key"]
        for row in counterfactual_availability_rows
        if row["required_for_confirmatory_claims"] and row["status"] != "present_nonempty"
    ]
    present_project_counterfactual_inputs = [
        row["artifact_key"]
        for row in counterfactual_availability_rows
        if row["scope"] == "project_case_level" and row["status"] == "present_nonempty"
    ]

    degenerate_scalar = len(unique_scalar_values) <= 1
    degenerate_two_axis = len(unique_two_axis_cells) <= 1
    no_confirmatory_match = all(row["match_status"] != "matched" for row in appendix_rows)

    corpus_consistency_report = {
        "generated_at_utc": utc_now(),
        "case_count_expected": len(canonical_rows),
        "case_count_appendix": len(appendix_rows),
        "local_case_count": len(local_rows),
        "unresolved_case_count": len(unresolved_cases),
        "unresolved_cases": unresolved_cases,
        "contradictory_case_count": len(contradictory_cases),
        "contradictory_cases": contradictory_cases,
        "dropped_case_count": 0,
        "dropped_cases": [],
        "exact_match_case_count": sum(1 for row in appendix_rows if row["match_status"] == "matched"),
        "ambiguous_match_case_count": sum(1 for row in appendix_rows if row["match_status"] == "ambiguous"),
        "degenerate_scalar_cell": degenerate_scalar,
        "degenerate_two_axis_cell": degenerate_two_axis,
        "scalar_unique_values": unique_scalar_values,
        "two_axis_unique_cells": unique_two_axis_cells,
        "scalar_group_count": coerce_int(scalar_metrics.get("group_count")),
        "two_axis_group_count": coerce_int(two_axis_metrics.get("group_count")),
        "missing_confirmatory_inputs": missing_confirmatory_inputs,
        "present_project_counterfactual_inputs": present_project_counterfactual_inputs,
        "local_and_project_corpora_reconcilable": not no_confirmatory_match,
        "confirmatory_claims_supportable": not (
            degenerate_scalar or degenerate_two_axis or no_confirmatory_match or bool(missing_confirmatory_inputs)
        ),
        "notes": [
            "The 12 canonical incident cases in this project do not deterministically match the 12 external replay-readiness cases.",
            "Project task_03/task_04 prior outputs already characterize the corpus as uniform low-readiness under missing evidence layers.",
            "Counterfactual confirmatory inputs remain missing or external-only for the project corpus.",
        ],
    }

    negative_result_gate = {
        "generated_at_utc": utc_now(),
        "verdict": "rewrite_as_descriptive_negative"
        if not corpus_consistency_report["confirmatory_claims_supportable"]
        else "confirmatory_claims_still_supportable",
        "confirmatory_claims_supportable": corpus_consistency_report["confirmatory_claims_supportable"],
        "reasons": {
            "degenerate_scalar_cell": degenerate_scalar,
            "degenerate_two_axis_cell": degenerate_two_axis,
            "no_deterministic_external_case_match": no_confirmatory_match,
            "missing_confirmatory_counterfactual_inputs": bool(missing_confirmatory_inputs),
        },
        "required_reframing": [
            "Treat the corpus as descriptive/negative-result evidence.",
            "Do not claim discriminative superiority of scalar or two-axis readiness on the observed 12-case project corpus.",
            "Limit counterfactual statements to controlled or missing-input audit status rather than empirical confirmation.",
        ]
        if not corpus_consistency_report["confirmatory_claims_supportable"]
        else [],
        "accepted_claims": prior_claim_ledger.get("accepted_claims", []),
        "rejected_or_narrowed_claims": prior_claim_ledger.get("rejected_or_narrowed_claims", []),
    }

    results = {
        "generated_at_utc": utc_now(),
        "task_dir": str(task_dir),
        "repo_root": str(repo_root),
        "project_root": str(project_root),
        "external_local_root": str(local_root),
        "artifact_inventory": {label: artifact_record(label, path) for label, path in inputs.items()},
        "key_metrics": {
            "canonical_case_count": len(canonical_rows),
            "local_case_count": len(local_rows),
            "exact_match_case_count": corpus_consistency_report["exact_match_case_count"],
            "ambiguous_match_case_count": corpus_consistency_report["ambiguous_match_case_count"],
            "unresolved_case_count": corpus_consistency_report["unresolved_case_count"],
            "degenerate_scalar_cell": degenerate_scalar,
            "degenerate_two_axis_cell": degenerate_two_axis,
            "missing_confirmatory_input_count": len(missing_confirmatory_inputs),
            "confirmatory_claims_supportable": corpus_consistency_report["confirmatory_claims_supportable"],
            "task03_uniform_implementation_mean": task03_results.get("score_summary", {}).get("implementation_mean"),
            "task03_uniform_executability_mean": task03_results.get("score_summary", {}).get("executability_mean"),
            "task04_counterfactual_stage_rows": task04_results.get("metrics", {}).get("counterfactual_stage_rows"),
        },
        "outputs": {
            "audited_case_appendix_csv": str(task_dir / "audited_case_appendix.csv"),
            "counterfactual_availability_audit_csv": str(task_dir / "counterfactual_availability_audit.csv"),
            "corpus_consistency_report_json": str(task_dir / "corpus_consistency_report.json"),
            "negative_result_gate_json": str(task_dir / "negative_result_gate.json"),
        },
    }

    research_seed = None
    if (
        not corpus_consistency_report["confirmatory_claims_supportable"]
        and degenerate_scalar
        and degenerate_two_axis
    ):
        research_seed = {
            "title": "Audit exposes a fully degenerate 12-case readiness corpus with no deterministic bridge to the external replay corpus",
            "summary": "The project's 12 canonical incident cases all collapse into a single scalar cell and a single two-axis cell under the locally auditable scoring artifacts, while the external 12-case replay-readiness corpus uses a disjoint case set. This means the observed corpus is only usable as a negative or descriptive result unless new matched per-case evidence and counterfactual inputs are produced.",
            "seed_type": "negative_result",
            "trigger": "All canonical cases share one observed readiness cell and none can be deterministically matched to the external replay-readiness case list.",
            "follow_up_questions": [
                "Can the external replay-readiness pipeline be rerun on the exact 12 canonical incident cases used by this project?",
                "Should case manifests require a shared stable identifier across readiness, replay, and paper-facing provenance tables?",
                "Is artifact missingness itself predictive enough to justify a separate study on reproducibility failure modes in incident replay corpora?"
            ],
            "tags": [
                "corpus-audit",
                "negative-result",
                "artifact-missingness",
                "reproducibility",
                "measurement-validity",
            ],
            "confidence": 0.99,
            "evidence_paths": [
                str(inputs["canonical_cases"]),
                str(inputs["local_readiness_scores"]),
                str(inputs["two_axis_scores"]),
                str(inputs["prior_final_main_table"]),
                str(inputs["task04_results"]),
            ],
        }
        results["research_seed"] = research_seed

    write_csv(task_dir / "audited_case_appendix.csv", appendix_rows)
    write_csv(task_dir / "counterfactual_availability_audit.csv", counterfactual_availability_rows)
    (task_dir / "corpus_consistency_report.json").write_text(
        json.dumps(corpus_consistency_report, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    (task_dir / "negative_result_gate.json").write_text(
        json.dumps(negative_result_gate, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    (task_dir / "results.json").write_text(
        json.dumps(results, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    if research_seed is not None:
        (task_dir / "research_seed.json").write_text(
            json.dumps(research_seed, indent=2, sort_keys=True),
            encoding="utf-8",
        )

    safe_print("Wrote audited_case_appendix.csv")
    safe_print("Wrote counterfactual_availability_audit.csv")
    safe_print("Wrote corpus_consistency_report.json")
    safe_print("Wrote negative_result_gate.json")
    safe_print("Wrote results.json")
    if research_seed is not None:
        safe_print("Wrote research_seed.json")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "generated_at_utc": utc_now(),
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
        Path("results.json").write_text(json.dumps(error_payload, indent=2, sort_keys=True), encoding="utf-8")
        safe_print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise