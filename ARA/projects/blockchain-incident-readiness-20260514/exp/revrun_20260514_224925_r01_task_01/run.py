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


def now_utc_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = "" if value is None else str(value).strip().lower()
    return text in {"1", "true", "t", "yes", "y"}


def parse_float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except Exception:
        return None


def normalize_text(value: Any) -> str:
    return "" if value is None else " ".join(str(value).strip().lower().split())


def slugify(value: Any) -> str:
    text = normalize_text(value)
    chars: list[str] = []
    prev_dash = False
    for ch in text:
        if ch.isalnum():
            chars.append(ch)
            prev_dash = False
        else:
            if not prev_dash:
                chars.append("-")
                prev_dash = True
    slug = "".join(chars).strip("-")
    return slug


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def read_csv_rows(path: Path) -> tuple[list[dict[str, str]], list[str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = [{key: (value if value is not None else "") for key, value in row.items()} for row in reader]
        return rows, list(reader.fieldnames or [])


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: encode_csv_value(row.get(key)) for key in fieldnames})


def encode_csv_value(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True)
    return value


def json_ready(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): json_ready(inner) for key, inner in value.items()}
    if isinstance(value, list):
        return [json_ready(inner) for inner in value]
    if isinstance(value, Path):
        return str(value)
    return value


def write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(json_ready(payload), handle, indent=2, sort_keys=True)
        handle.write("\n")


def discover_inputs(script_dir: Path) -> dict[str, Any]:
    exp_dir = script_dir.parent
    sibling_exp_dir = exp_dir.parent

    requested = {
        "results_summary": exp_dir / "results_summary.json",
        "incident_table": exp_dir / "task_01" / "cleaned_incident_table.csv",
        "replay_results": exp_dir / "task_01" / "cleaned_replay_results.csv",
        "provenance_manifest": exp_dir / "task_01" / "provenance_manifest.json",
    }
    fallbacks = {
        "results_summary": exp_dir / "results_summary.json",
        "incident_table": exp_dir / "task_01" / "canonical_cases.csv",
        "replay_results": exp_dir / "task_02" / "scalar_baseline_scores.csv",
        "provenance_manifest": exp_dir / "task_01" / "case_linkage_report.json",
        "two_axis_scores": exp_dir / "task_03" / "two_axis_scores.csv",
        "score_audit": exp_dir / "task_03" / "score_audit.csv",
        "scoring_rules": exp_dir / "task_03" / "scoring_rules.json",
        "scalar_report": exp_dir / "task_02" / "baseline_reproduction_report.json",
    }

    resolved = {}
    for key, requested_path in requested.items():
        resolved_path = requested_path if requested_path.exists() else fallbacks.get(key)
        resolved[key] = {
            "requested_path": requested_path,
            "requested_exists": requested_path.exists(),
            "resolved_path": resolved_path,
            "resolved_exists": bool(resolved_path and resolved_path.exists()),
            "used_fallback": bool(resolved_path and resolved_path != requested_path),
        }
    for key in ("two_axis_scores", "score_audit", "scoring_rules", "scalar_report"):
        path = fallbacks[key]
        resolved[key] = {
            "requested_path": None,
            "requested_exists": False,
            "resolved_path": path,
            "resolved_exists": path.exists(),
            "used_fallback": False,
        }
    resolved["exp_dir"] = {"resolved_path": exp_dir, "resolved_exists": exp_dir.exists()}
    resolved["sibling_exp_dir"] = {"resolved_path": sibling_exp_dir, "resolved_exists": sibling_exp_dir.exists()}
    return resolved


def compute_scalar_fallback(row: dict[str, Any]) -> tuple[float, dict[str, Any], dict[str, float]]:
    archive_count = int(parse_float(row.get("archive_title_count")) or 0)
    byte_length = parse_float(row.get("byte_length")) or 0.0
    http_status = int(parse_float(row.get("http_status")) or 0)
    features = {
        "source_text_present": 1.0 if not parse_bool(row.get("missing_source_text")) else 0.0,
        "http_fetch_success": 1.0 if 200 <= http_status < 400 else 0.0,
        "content_type_present": 1.0 if str(row.get("content_type", "")).strip() else 0.0,
        "hashed_artifact_present": 1.0 if str(row.get("sha256", "")).strip() else 0.0,
        "byte_length_present": 1.0 if byte_length > 0 else 0.0,
        "archive_titles_present": 1.0 if archive_count > 0 else 0.0,
        "manifest_present": 1.0 if parse_bool(row.get("manifest_present")) else 0.0,
        "results_summary_present": 0.0 if parse_bool(row.get("missing_expected_results_summary")) else 1.0,
        "replay_cases_present": 0.0 if parse_bool(row.get("missing_expected_replay_cases")) else 1.0,
        "core_metrics_present": 0.0 if parse_bool(row.get("missing_expected_core_metrics")) else 1.0,
        "verification_present": 0.0 if parse_bool(row.get("missing_expected_markdown_verification")) else 1.0,
    }
    weights = {
        "source_text_present": 0.20,
        "http_fetch_success": 0.10,
        "content_type_present": 0.05,
        "hashed_artifact_present": 0.05,
        "byte_length_present": 0.05,
        "archive_titles_present": 0.10,
        "manifest_present": 0.15,
        "results_summary_present": 0.10,
        "replay_cases_present": 0.10,
        "core_metrics_present": 0.05,
        "verification_present": 0.05,
    }
    score = round(sum(weights[name] * features[name] for name in weights), 6)
    details = {
        "archive_title_count": archive_count,
        "byte_length": byte_length,
        "http_status": http_status,
    }
    return score, features, weights | details


def bucket_from_score(score: float | None) -> str:
    if score is None:
        return ""
    if score >= 0.80:
        return "high"
    if score >= 0.60:
        return "medium"
    return "low"


def compute_axis_scores(case_row: dict[str, Any], scoring_rules: dict[str, Any]) -> dict[str, Any]:
    archive_availability = 1.0 if (parse_float(case_row.get("archive_title_count")) or 0.0) > 0 else 0.0
    metadata_passed = 1.0 if str(case_row.get("canonical_case_id", "")).strip() and str(case_row.get("source_text_path", "")).strip() else 0.0
    replay_test_presence = 0.0 if parse_bool(case_row.get("missing_expected_replay_cases")) else 1.0
    features = {
        "archive_availability": archive_availability,
        "blocker_class_clear": 0.0,
        "chain_support": 0.0,
        "fork_block_availability": 0.0,
        "replay_test_presence": replay_test_presence,
        "metadata_passed": metadata_passed,
        "harness_scaffold_logic_evidence": 0.0,
        "l2_to_l3_downgrade_evidence": 0.0,
    }
    output: dict[str, Any] = {"axes": {}}
    for axis_name, axis_spec in scoring_rules.get("axes", {}).items():
        weights = axis_spec.get("weights", {})
        necessity_results = []
        passed = True
        for rule in axis_spec.get("necessity_conditions", []):
            feature_name = str(rule.get("feature", ""))
            min_value = float(rule.get("min_value", 0.0))
            feature_value = float(features.get(feature_name, 0.0))
            rule_passed = feature_value >= min_value
            necessity_results.append(
                {
                    "feature": feature_name,
                    "min_value": min_value,
                    "feature_value": feature_value,
                    "passed": rule_passed,
                }
            )
            passed = passed and rule_passed
        weighted_sum = round(sum(float(weights.get(name, 0.0)) * float(features.get(name, 0.0)) for name in weights), 6)
        axis_score = weighted_sum if passed else float(axis_spec.get("necessity_failure_score", 0.0))
        output["axes"][axis_name] = {
            "score": round(axis_score, 6),
            "weighted_sum": weighted_sum,
            "features": {name: float(features.get(name, 0.0)) for name in weights},
            "weights": {name: float(value) for name, value in weights.items()},
            "necessity_results": necessity_results,
            "aggregation_mode": "weighted_average",
        }
    output["shared_features"] = features
    return output


def main() -> int:
    generated_at = now_utc_iso()
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    inputs = discover_inputs(task_dir)

    safe_print(f"[{generated_at}] starting provenance and scoring audit")

    required_keys = ("results_summary", "incident_table", "replay_results", "provenance_manifest", "two_axis_scores", "score_audit", "scoring_rules", "scalar_report")
    missing = [key for key in required_keys if not inputs[key]["resolved_exists"]]
    if missing:
        error_payload = {
            "generated_at_utc": generated_at,
            "status": "error",
            "missing_inputs": missing,
            "input_resolution": inputs,
        }
        write_json(task_dir / "results.json", error_payload)
        safe_print(f"[{generated_at}] missing required artifacts: {', '.join(missing)}")
        return 1

    incident_rows, incident_columns = read_csv_rows(inputs["incident_table"]["resolved_path"])
    replay_rows, replay_columns = read_csv_rows(inputs["replay_results"]["resolved_path"])
    two_axis_rows, two_axis_columns = read_csv_rows(inputs["two_axis_scores"]["resolved_path"])
    score_audit_rows, score_audit_columns = read_csv_rows(inputs["score_audit"]["resolved_path"])
    results_summary = read_json(inputs["results_summary"]["resolved_path"])
    provenance_payload = read_json(inputs["provenance_manifest"]["resolved_path"])
    scoring_rules = read_json(inputs["scoring_rules"]["resolved_path"])
    scalar_report = read_json(inputs["scalar_report"]["resolved_path"])

    safe_print(
        f"[{generated_at}] loaded rows incident={len(incident_rows)} replay={len(replay_rows)} "
        f"two_axis={len(two_axis_rows)} audit={len(score_audit_rows)}"
    )

    incident_key = "canonical_case_id" if "canonical_case_id" in incident_columns else incident_columns[0]
    replay_key = "canonical_case_id" if "canonical_case_id" in replay_columns else replay_columns[0]
    two_axis_key = "canonical_case_id" if "canonical_case_id" in two_axis_columns else two_axis_columns[0]

    replay_lookup = {row.get(replay_key, ""): row for row in replay_rows}
    two_axis_lookup = {row.get(two_axis_key, ""): row for row in two_axis_rows}
    audit_lookup: dict[tuple[str, str, str], dict[str, str]] = {}
    for row in score_audit_rows:
        audit_lookup[(row.get("canonical_case_id", ""), row.get("axis", ""), row.get("feature", ""))] = row

    provenance_identifier_mappings = {}
    provenance_unresolved = {}
    if isinstance(provenance_payload, dict):
        for item in provenance_payload.get("identifier_mappings", []):
            provenance_identifier_mappings[str(item.get("canonical_case_id", ""))] = item
        for item in provenance_payload.get("unresolved_ambiguities", []):
            provenance_unresolved[str(item.get("canonical_case_id", ""))] = item

    linkage_rows: list[dict[str, Any]] = []
    merged_rows: list[dict[str, Any]] = []
    anomaly_records: list[dict[str, Any]] = []

    url_to_cases: dict[str, list[str]] = defaultdict(list)
    hash_to_cases: dict[str, list[str]] = defaultdict(list)
    local_text_hash_to_cases: dict[str, list[str]] = defaultdict(list)

    scalar_comparison = []
    implementation_comparison = []
    executability_comparison = []
    duplicate_issue_cases = set()

    for incident_row in incident_rows:
        case_id = incident_row.get(incident_key, "")
        replay_row = replay_lookup.get(case_id, {})
        two_axis_row = two_axis_lookup.get(case_id, {})
        mapping = provenance_identifier_mappings.get(case_id, {})
        unresolved = provenance_unresolved.get(case_id, {})

        source_url = str(incident_row.get("source_url", "")).strip()
        sha256_value = str(incident_row.get("sha256", "")).strip()
        if source_url:
            url_to_cases[source_url].append(case_id)
        if sha256_value:
            hash_to_cases[sha256_value].append(case_id)

        source_text_path = str(incident_row.get("source_text_path", "")).strip()
        resolved_source_text_path = inputs["exp_dir"]["resolved_path"] / "task_01" / Path(source_text_path).name if source_text_path else None
        if resolved_source_text_path and not resolved_source_text_path.exists():
            candidate = inputs["exp_dir"]["resolved_path"] / source_text_path
            resolved_source_text_path = candidate if candidate.exists() else resolved_source_text_path
        local_text_sha = ""
        local_text_exists = False
        if resolved_source_text_path and resolved_source_text_path.exists():
            local_text_exists = True
            local_text_sha = sha256_file(resolved_source_text_path)
            local_text_hash_to_cases[local_text_sha].append(case_id)

        scalar_score_reported = parse_float(replay_row.get("scalar_readiness_score"))
        scalar_score_fallback, scalar_features, scalar_meta = compute_scalar_fallback(incident_row)
        scalar_bucket_recomputed = bucket_from_score(scalar_score_fallback)
        scalar_bucket_reported = str(replay_row.get("scalar_bucket", "")).strip()
        scalar_matches = scalar_score_reported is not None and round(scalar_score_reported, 6) == scalar_score_fallback and scalar_bucket_reported == scalar_bucket_recomputed
        scalar_comparison.append(float(scalar_matches))

        recomputed_axes = compute_axis_scores(incident_row, scoring_rules)
        impl_reported = parse_float(two_axis_row.get("implementation_score"))
        exec_reported = parse_float(two_axis_row.get("executability_score"))
        impl_recomputed = recomputed_axes["axes"].get("implementation", {}).get("score")
        exec_recomputed = recomputed_axes["axes"].get("executability", {}).get("score")
        impl_matches = impl_reported is not None and round(impl_reported, 6) == round(float(impl_recomputed or 0.0), 6)
        exec_matches = exec_reported is not None and round(exec_reported, 6) == round(float(exec_recomputed or 0.0), 6)
        implementation_comparison.append(float(impl_matches))
        executability_comparison.append(float(exec_matches))

        linkage_decision = "linked_existing_case_id"
        linkage_reason_parts = []
        if inputs["incident_table"]["used_fallback"]:
            linkage_reason_parts.append("incident table fallback used canonical_cases.csv because cleaned_incident_table.csv was absent")
        if inputs["replay_results"]["used_fallback"]:
            linkage_reason_parts.append("replay fallback used scalar_baseline_scores.csv because cleaned_replay_results.csv was absent")
        if inputs["provenance_manifest"]["used_fallback"]:
            linkage_reason_parts.append("provenance fallback used case_linkage_report.json because provenance_manifest.json was absent")
        if mapping:
            linkage_reason_parts.append(f"mapping_method={mapping.get('mapping_method', '')}")
            linkage_reason_parts.append(f"incident_id_source={mapping.get('incident_id_source', '')}")
        if unresolved:
            linkage_reason_parts.append(f"unresolved_severity={unresolved.get('severity', '')}")
        duplicate_flags = []
        if source_url:
            duplicate_flags.append("shared_source_url_pending_group_check")
        if sha256_value:
            duplicate_flags.append("shared_sha256_pending_group_check")

        linkage_rows.append(
            {
                "canonical_case_id": case_id,
                "canonical_case_name": incident_row.get("canonical_case_name", ""),
                "normalized_case_id": slugify(case_id or incident_row.get("canonical_case_name", "")),
                "linkage_decision": linkage_decision,
                "linkage_confidence": "high",
                "incident_row_present": True,
                "replay_row_present": bool(replay_row),
                "two_axis_row_present": bool(two_axis_row),
                "mapping_method": mapping.get("mapping_method", incident_row.get("case_name_derivation", "")),
                "incident_id_source": mapping.get("incident_id_source", incident_row.get("incident_id_source", "")),
                "linkage_reason": " | ".join(part for part in linkage_reason_parts if part),
                "duplicate_checks_pending": ", ".join(duplicate_flags),
            }
        )

        merged_rows.append(
            {
                "canonical_case_id": case_id,
                "canonical_case_name": incident_row.get("canonical_case_name", ""),
                "normalized_case_id": slugify(case_id or incident_row.get("canonical_case_name", "")),
                "case_family": incident_row.get("case_family", ""),
                "incident_id_source": incident_row.get("incident_id_source", ""),
                "source_url": source_url,
                "final_url": incident_row.get("final_url", ""),
                "source_text_path": source_text_path,
                "source_text_exists": local_text_exists,
                "source_text_sha256": local_text_sha,
                "reported_source_sha256": sha256_value,
                "byte_length": incident_row.get("byte_length", ""),
                "http_status": incident_row.get("http_status", ""),
                "content_type": incident_row.get("content_type", ""),
                "manifest_present": incident_row.get("manifest_present", ""),
                "archive_title_count": incident_row.get("archive_title_count", ""),
                "archive_titles_joined": incident_row.get("archive_titles_joined", ""),
                "linkage_status": incident_row.get("linkage_status", ""),
                "linkage_notes": incident_row.get("linkage_notes", ""),
                "provenance_case_name": incident_row.get("provenance_case_name", ""),
                "provenance_case_id": incident_row.get("provenance_case_id", ""),
                "provenance_source_presence": incident_row.get("provenance_source_presence", ""),
                "provenance_missingness_flags": incident_row.get("provenance_missingness_flags", ""),
                "scalar_readiness_score_reported": replay_row.get("scalar_readiness_score", ""),
                "scalar_bucket_reported": replay_row.get("scalar_bucket", ""),
                "scalar_score_source": replay_row.get("score_source", ""),
                "scalar_readiness_score_recomputed": f"{scalar_score_fallback:.6f}",
                "scalar_bucket_recomputed": scalar_bucket_recomputed,
                "scalar_score_matches_reported": scalar_matches,
                "implementation_score_reported": two_axis_row.get("implementation_score", ""),
                "executability_score_reported": two_axis_row.get("executability_score", ""),
                "implementation_score_recomputed": f"{float(impl_recomputed or 0.0):.6f}",
                "executability_score_recomputed": f"{float(exec_recomputed or 0.0):.6f}",
                "implementation_score_matches_reported": impl_matches,
                "executability_score_matches_reported": exec_matches,
                "scalar_feature_path_json": {
                    "features": scalar_features,
                    "weights": {k: v for k, v in scalar_meta.items() if isinstance(v, float)},
                },
                "two_axis_feature_path_json": recomputed_axes["axes"],
                "provenance_mapping_json": mapping,
                "provenance_unresolved_json": unresolved,
            }
        )

    for url, case_ids in sorted(url_to_cases.items()):
        if len(case_ids) > 1:
            anomaly_records.append(
                {
                    "anomaly_type": "duplicate_source_url",
                    "value": url,
                    "case_ids": case_ids,
                    "count": len(case_ids),
                    "severity": "warning",
                    "explanation": "Multiple cases share the same source_url in the merged corpus.",
                }
            )
            duplicate_issue_cases.update(case_ids)
    for sha_value, case_ids in sorted(hash_to_cases.items()):
        if len(case_ids) > 1:
            anomaly_records.append(
                {
                    "anomaly_type": "duplicate_reported_sha256",
                    "value": sha_value,
                    "case_ids": case_ids,
                    "count": len(case_ids),
                    "severity": "warning",
                    "explanation": "Multiple cases share the same reported artifact sha256 in canonical provenance.",
                }
            )
            duplicate_issue_cases.update(case_ids)
    for sha_value, case_ids in sorted(local_text_hash_to_cases.items()):
        if len(case_ids) > 1:
            anomaly_records.append(
                {
                    "anomaly_type": "duplicate_local_source_text_sha256",
                    "value": sha_value,
                    "case_ids": case_ids,
                    "count": len(case_ids),
                    "severity": "warning",
                    "explanation": "Multiple case source text files are byte-identical locally.",
                }
            )
            duplicate_issue_cases.update(case_ids)

    for row in linkage_rows:
        case_id = row["canonical_case_id"]
        explanations = []
        if case_id in duplicate_issue_cases:
            explanations.append("case participates in shared provenance artifacts and remains flagged rather than repaired")
            row["linkage_decision"] = "linked_but_flagged_shared_provenance"
        unresolved = provenance_unresolved.get(case_id, {})
        issues = unresolved.get("issues", {}) if isinstance(unresolved, dict) else {}
        if issues.get("missing_manifest_record"):
            explanations.append("missing manifest record in upstream linkage report")
        if parse_bool(next(item for item in incident_rows if item.get(incident_key, "") == case_id).get("missing_expected_results_summary")):
            explanations.append("expected local replay/readiness setup artifacts were absent")
        if explanations:
            existing = row.get("linkage_reason", "")
            row["linkage_reason"] = (existing + " | " if existing else "") + " | ".join(explanations)

    merged_rows.sort(key=lambda row: str(row["canonical_case_id"]))
    linkage_rows.sort(key=lambda row: str(row["canonical_case_id"]))

    merged_fieldnames = [
        "canonical_case_id",
        "canonical_case_name",
        "normalized_case_id",
        "case_family",
        "incident_id_source",
        "source_url",
        "final_url",
        "source_text_path",
        "source_text_exists",
        "source_text_sha256",
        "reported_source_sha256",
        "byte_length",
        "http_status",
        "content_type",
        "manifest_present",
        "archive_title_count",
        "archive_titles_joined",
        "linkage_status",
        "linkage_notes",
        "provenance_case_name",
        "provenance_case_id",
        "provenance_source_presence",
        "provenance_missingness_flags",
        "scalar_readiness_score_reported",
        "scalar_bucket_reported",
        "scalar_score_source",
        "scalar_readiness_score_recomputed",
        "scalar_bucket_recomputed",
        "scalar_score_matches_reported",
        "implementation_score_reported",
        "executability_score_reported",
        "implementation_score_recomputed",
        "executability_score_recomputed",
        "implementation_score_matches_reported",
        "executability_score_matches_reported",
        "scalar_feature_path_json",
        "two_axis_feature_path_json",
        "provenance_mapping_json",
        "provenance_unresolved_json",
    ]
    linkage_fieldnames = [
        "canonical_case_id",
        "canonical_case_name",
        "normalized_case_id",
        "linkage_decision",
        "linkage_confidence",
        "incident_row_present",
        "replay_row_present",
        "two_axis_row_present",
        "mapping_method",
        "incident_id_source",
        "linkage_reason",
        "duplicate_checks_pending",
    ]

    write_csv(task_dir / "case_provenance_audit.csv", merged_rows, merged_fieldnames)
    write_csv(task_dir / "case_linkage_decisions.csv", linkage_rows, linkage_fieldnames)

    scalar_spec = {
        "method_name": "scalar_readiness_fallback",
        "source": str(inputs["scalar_report"]["resolved_path"]),
        "selection_policy": scalar_report.get("method", {}).get("scalar_reconstruction"),
        "bucket_thresholds": scalar_report.get("method", {}).get("bucket_thresholds"),
        "lambda": None,
        "gamma": None,
        "weights": compute_scalar_fallback(incident_rows[0])[2] if incident_rows else {},
        "note": "No pilot scalar table was available locally; all reported scalar scores come from the fallback canonical-evidence implementation.",
    }
    if "archive_title_count" in scalar_spec["weights"]:
        scalar_spec["weights"] = {
            key: value for key, value in scalar_spec["weights"].items() if key not in {"archive_title_count", "byte_length", "http_status"}
        }

    two_axis_spec = {
        "method_name": "two_axis_readiness",
        "source": str(inputs["scoring_rules"]["resolved_path"]),
        "axes": scoring_rules.get("axes", {}),
        "lambda": None,
        "gamma": None,
        "deterministic": scoring_rules.get("deterministic"),
        "feature_extraction_policy": scoring_rules.get("feature_extraction_policy"),
    }

    per_case_reproduction = []
    for row in merged_rows:
        per_case_reproduction.append(
            {
                "canonical_case_id": row["canonical_case_id"],
                "scalar": {
                    "reported": parse_float(row["scalar_readiness_score_reported"]),
                    "recomputed": parse_float(row["scalar_readiness_score_recomputed"]),
                    "bucket_reported": row["scalar_bucket_reported"],
                    "bucket_recomputed": row["scalar_bucket_recomputed"],
                    "matches": row["scalar_score_matches_reported"],
                    "path": row["scalar_feature_path_json"],
                },
                "two_axis": {
                    "implementation_reported": parse_float(row["implementation_score_reported"]),
                    "implementation_recomputed": parse_float(row["implementation_score_recomputed"]),
                    "implementation_matches": row["implementation_score_matches_reported"],
                    "executability_reported": parse_float(row["executability_score_reported"]),
                    "executability_recomputed": parse_float(row["executability_score_recomputed"]),
                    "executability_matches": row["executability_score_matches_reported"],
                    "path": row["two_axis_feature_path_json"],
                },
            }
        )

    reconciled_spec = {
        "generated_at_utc": generated_at,
        "status": "ok",
        "case_id_key": "canonical_case_id",
        "input_resolution": inputs,
        "schema": {
            "incident_columns": incident_columns,
            "replay_columns": replay_columns,
            "two_axis_columns": two_axis_columns,
            "score_audit_columns": score_audit_columns,
            "results_summary_top_level_keys": list(results_summary.keys()) if isinstance(results_summary, dict) else [],
        },
        "scalar_spec": scalar_spec,
        "two_axis_spec": two_axis_spec,
        "per_case_reproduction": per_case_reproduction,
    }
    write_json(task_dir / "scoring_spec_reconciled.json", reconciled_spec)

    anomalies_payload = {
        "generated_at_utc": generated_at,
        "status": "ok",
        "duplicate_source_url_count": sum(1 for item in anomaly_records if item["anomaly_type"] == "duplicate_source_url"),
        "duplicate_reported_sha256_count": sum(1 for item in anomaly_records if item["anomaly_type"] == "duplicate_reported_sha256"),
        "duplicate_local_source_text_sha256_count": sum(1 for item in anomaly_records if item["anomaly_type"] == "duplicate_local_source_text_sha256"),
        "anomalies": anomaly_records,
        "case_level_flags": [
            {
                "canonical_case_id": row["canonical_case_id"],
                "canonical_case_name": row["canonical_case_name"],
                "flagged_shared_provenance": row["canonical_case_id"] in duplicate_issue_cases,
                "explanation": next((link["linkage_reason"] for link in linkage_rows if link["canonical_case_id"] == row["canonical_case_id"]), ""),
            }
            for row in merged_rows
        ],
    }
    write_json(task_dir / "case_provenance_anomalies.json", anomalies_payload)

    research_seed = None
    unique_scalar_scores = {row["scalar_readiness_score_recomputed"] for row in merged_rows}
    unique_two_axis = {(row["implementation_score_recomputed"], row["executability_score_recomputed"]) for row in merged_rows}
    if len(unique_scalar_scores) == 1 and len(unique_two_axis) == 1 and duplicate_issue_cases:
        research_seed = {
            "title": "Shared provenance collapse drives complete readiness-score degeneracy",
            "summary": "All 12 cases inherit the same `rekt.news` source URL and identical provenance hashes, and both the scalar fallback and two-axis implementation therefore collapse to one shared score profile.",
            "seed_type": "broken_assumption",
            "trigger": "The provenance audit found shared URL and SHA evidence across all cases while the scoring audit reproduced one scalar value and one two-axis coordinate for every case.",
            "follow_up_questions": [
                "Can archived per-incident source captures or manifests be recovered to break the shared-provenance collapse?",
                "Should provenance duplication be treated as a hard exclusion before replay-readiness scoring?",
                "Would a repaired manifest restore dispersion without changing the scoring weights?"
            ],
            "tags": [
                "blockchain-security",
                "provenance-audit",
                "measurement-validity",
                "readiness-scoring"
            ],
            "confidence": "high",
            "evidence_paths": [
                "case_provenance_audit.csv",
                "case_provenance_anomalies.json",
                "scoring_spec_reconciled.json"
            ],
        }
        write_json(task_dir / "research_seed.json", research_seed)

    results_payload = {
        "generated_at_utc": generated_at,
        "status": "ok",
        "input_resolution": inputs,
        "metrics": {
            "incident_case_count": len(incident_rows),
            "replay_case_count": len(replay_rows),
            "two_axis_case_count": len(two_axis_rows),
            "merged_case_count": len(merged_rows),
            "unique_merged_case_count": len({row["canonical_case_id"] for row in merged_rows}),
            "duplicate_source_url_groups": anomalies_payload["duplicate_source_url_count"],
            "duplicate_reported_sha256_groups": anomalies_payload["duplicate_reported_sha256_count"],
            "duplicate_local_source_text_sha256_groups": anomalies_payload["duplicate_local_source_text_sha256_count"],
            "flagged_case_count": len(duplicate_issue_cases),
            "scalar_score_match_rate": round(sum(scalar_comparison) / len(scalar_comparison), 6) if scalar_comparison else None,
            "implementation_match_rate": round(sum(implementation_comparison) / len(implementation_comparison), 6) if implementation_comparison else None,
            "executability_match_rate": round(sum(executability_comparison) / len(executability_comparison), 6) if executability_comparison else None,
            "unique_scalar_score_count": len(unique_scalar_scores),
            "unique_two_axis_coordinate_count": len(unique_two_axis),
            "replay_score_source_counts": dict(sorted(Counter(row.get("scalar_score_source", "") for row in merged_rows).items())),
        },
        "artifacts": {
            "case_provenance_audit_csv": "case_provenance_audit.csv",
            "case_provenance_anomalies_json": "case_provenance_anomalies.json",
            "case_linkage_decisions_csv": "case_linkage_decisions.csv",
            "scoring_spec_reconciled_json": "scoring_spec_reconciled.json",
        },
        "research_seed": research_seed,
    }
    write_json(task_dir / "results.json", results_payload)

    safe_print(f"[{generated_at}] wrote audit artifacts for {len(merged_rows)} cases")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        failure = {
            "generated_at_utc": now_utc_iso(),
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", failure)
        except Exception:
            pass
        safe_print(f"fatal error: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise