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
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

try:
    import pandas as pd  # type: ignore
except Exception:
    pd = None


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def find_projects_root(start: Path) -> Path:
    for candidate in [start, *start.parents]:
        if candidate.name == "projects":
            return candidate
    raise RuntimeError("Could not derive the shared 'projects' root from __file__.")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_rows(path: Path):
    if not path.exists():
        raise FileNotFoundError(f"Missing required input: {path}")
    if pd is not None:
        df = pd.read_csv(path)
        rows = df.where(df.notna(), None).to_dict(orient="records")
        columns = [str(col) for col in df.columns]
        return rows, columns
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = []
        for row in reader:
            rows.append({key: (value if value != "" else None) for key, value in row.items()})
        return rows, list(reader.fieldnames or [])


def write_csv(path: Path, rows, fieldnames):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: normalize_cell(row.get(key)) for key in fieldnames})


def write_json(path: Path, payload):
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")


def normalize_cell(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        if math.isnan(value):
            return ""
        return value
    return value


def normalize_text(value) -> str:
    if value is None:
        return ""
    text = str(value).strip().lower()
    return " ".join(text.split())


def normalize_slug(value) -> str:
    text = normalize_text(value)
    if not text:
        return ""
    cleaned = []
    prev_dash = False
    for ch in text:
        if ch.isalnum():
            cleaned.append(ch)
            prev_dash = False
        else:
            if not prev_dash:
                cleaned.append("-")
                prev_dash = True
    return "".join(cleaned).strip("-")


def normalize_chain(value) -> str:
    slug = normalize_slug(value).replace("_", "-")
    return slug.replace("--", "-")


def normalize_case_id(value) -> str:
    if value is None:
        return ""
    text = normalize_text(value).replace("_", "-")
    parts = [part.strip("-") for part in text.split("--", 1)]
    if len(parts) == 2:
        return f"{normalize_slug(parts[0])}--{normalize_chain(parts[1])}"
    return normalize_slug(text)


def to_float(value):
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def to_int_flag(value):
    number = to_float(value)
    if number is None:
        return None
    return int(round(number))


def to_bool(value):
    text = normalize_text(value)
    if text in {"true", "1", "yes"}:
        return True
    if text in {"false", "0", "no"}:
        return False
    return None


def status_family(status, outcome, blocker_category):
    status_t = normalize_text(status)
    outcome_t = normalize_text(outcome)
    blocker_t = normalize_text(blocker_category)
    if status_t == "verified" or outcome_t == "verified":
        return "verified"
    if blocker_t == "historical_state" or "archive" in outcome_t:
        return "blocked_archive_state"
    if blocker_t == "replay_logic" or "failed_replay_logic" in outcome_t:
        return "failed_replay_logic"
    if status_t == "no_test" or "not_implemented" in outcome_t or blocker_t == "replay_implementation_gap":
        return "not_implemented"
    if not status_t and not outcome_t and not blocker_t:
        return "unknown"
    return "other"


def stable_hash(*parts) -> str:
    digest = hashlib.sha256()
    for part in parts:
        digest.update(str(part).encode("utf-8"))
        digest.update(b"\x1f")
    return digest.hexdigest()


def main():
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    projects_root = find_projects_root(script_path.parent)

    input_paths = {
        "per_case_readiness": projects_root / "blockchain-local-readiness-ara-20260514/exp/task_03/per_case_replay_readiness_scores.csv",
        "rubric_spec": projects_root / "blockchain-local-readiness-ara-20260514/exp/task_03/replay_readiness_rubric_spec.csv",
        "counterfactual_summary": projects_root / "blockchain-local-readiness-ara-20260514/exp/task_04/counterfactual_threshold_coverage_summary.csv",
        "matched_replay_cases": projects_root / "blockchain-local-readiness-ara-20260514/exp/revrun_20260514_122352_r01_task_01/matched_replay_cases.csv",
    }

    safe_print("Loading input artifacts...")
    loaded = {}
    artifact_meta = {}
    for artifact_name, artifact_path in input_paths.items():
        rows, columns = load_rows(artifact_path)
        loaded[artifact_name] = {"rows": rows, "columns": columns, "path": artifact_path}
        artifact_meta[artifact_name] = {
            "path": str(artifact_path),
            "sha256": sha256_file(artifact_path),
            "row_count": len(rows),
            "columns": columns,
        }

    per_case_rows = loaded["per_case_readiness"]["rows"]
    rubric_rows = loaded["rubric_spec"]["rows"]
    coverage_rows = loaded["counterfactual_summary"]["rows"]
    matched_rows = loaded["matched_replay_cases"]["rows"]

    safe_print("Inspecting schemas and normalizing keys...")
    rubric_by_feature = {}
    rubric_features = []
    for row in rubric_rows:
        feature = row.get("feature")
        if feature:
            rubric_by_feature[feature] = row
            rubric_features.append(feature)

    per_case_by_norm = {}
    per_case_raw_id_counts = Counter()
    for row in per_case_rows:
        raw_id = row.get("stable_case_id")
        norm_id = normalize_case_id(raw_id)
        row["_normalized_case_id"] = norm_id
        row["_normalized_chain"] = normalize_chain(row.get("chain_normalized"))
        per_case_by_norm[norm_id] = row
        per_case_raw_id_counts[raw_id] += 1

    matched_by_norm = {}
    matched_raw_id_counts = Counter()
    for row in matched_rows:
        raw_id = row.get("stable_case_id")
        norm_id = normalize_case_id(raw_id)
        row["_normalized_case_id"] = norm_id
        row["_normalized_chain"] = normalize_chain(row.get("replay_chain_normalized"))
        matched_by_norm[norm_id] = row
        matched_raw_id_counts[raw_id] += 1

    all_norm_ids = sorted(set(per_case_by_norm) | set(matched_by_norm))
    safe_print(f"Building audited appendix for {len(all_norm_ids)} normalized cases...")

    appendix_rows = []
    unresolved_joins = []
    contradictory_labels = []
    contradiction_counter = Counter()

    feature_presence_counts = Counter()
    missing_feature_counts = Counter()
    degenerate_feature_cells = []

    coverage_columns = loaded["counterfactual_summary"]["columns"]
    coverage_metric_families = {
        "coverage_columns": sorted([col for col in coverage_columns if col.startswith("coverage")]),
        "threshold_columns": sorted([col for col in coverage_columns if col.startswith("threshold")]),
        "score_columns": sorted([col for col in coverage_columns if col.startswith("score")]),
        "delta_columns": sorted([col for col in coverage_columns if col.startswith("delta")]),
        "risk_columns": sorted([col for col in coverage_columns if col.startswith("risk_at_cov_")]),
    }
    usable_coverage_columns = [
        col
        for col in coverage_columns
        if any(row.get(col) not in (None, "") for row in coverage_rows)
    ]

    scenario_groups = defaultdict(list)
    for row in coverage_rows:
        scenario_groups[(row.get("scenario_id"), row.get("score_key"))].append(row)

    coverage_audit_rows = []
    for (scenario_id, score_key), rows in sorted(scenario_groups.items()):
        threshold_values = sorted({to_float(row.get("threshold_gte")) for row in rows if to_float(row.get("threshold_gte")) is not None})
        coverage_rates = [to_float(row.get("coverage_rate")) for row in rows if to_float(row.get("coverage_rate")) is not None]
        nonzero_coverage = [value for value in coverage_rates if value and value > 0]
        coverage_audit_rows.append(
            {
                "scenario_id": scenario_id,
                "score_key": score_key,
                "row_count": len(rows),
                "available_columns": "|".join(usable_coverage_columns),
                "threshold_count": len(threshold_values),
                "threshold_min": threshold_values[0] if threshold_values else None,
                "threshold_max": threshold_values[-1] if threshold_values else None,
                "has_case_level_id": "false",
                "has_stable_case_id": "false",
                "has_case_linkage_fields": "false",
                "has_threshold_values": "true" if threshold_values else "false",
                "has_nonzero_coverage": "true" if nonzero_coverage else "false",
                "is_case_usable": "false",
                "reason_not_case_usable": "aggregate_summary_only_no_case_level_join_keys",
            }
        )

    for norm_id in all_norm_ids:
        per_case = per_case_by_norm.get(norm_id)
        matched = matched_by_norm.get(norm_id)
        row = {
            "audit_case_key": norm_id,
            "join_key_normalized": norm_id,
            "join_key_hash": stable_hash(norm_id),
            "per_case_present": per_case is not None,
            "matched_case_present": matched is not None,
            "join_status": "matched" if per_case is not None and matched is not None else "unresolved",
        }

        per_case_raw_id = per_case.get("stable_case_id") if per_case else None
        matched_raw_id = matched.get("stable_case_id") if matched else None
        row["per_case_stable_case_id"] = per_case_raw_id
        row["matched_stable_case_id"] = matched_raw_id
        row["stable_case_id_raw_mismatch"] = (
            per_case is not None
            and matched is not None
            and normalize_text(per_case_raw_id) != normalize_text(matched_raw_id)
        )
        row["stable_case_id_normalization_required"] = (
            row["stable_case_id_raw_mismatch"] and normalize_case_id(per_case_raw_id) == normalize_case_id(matched_raw_id)
        )

        if per_case is not None:
            for key, value in per_case.items():
                if not key.startswith("_"):
                    row[f"readiness__{key}"] = value
        if matched is not None:
            for key, value in matched.items():
                if not key.startswith("_"):
                    row[f"matched__{key}"] = value

        replay_family = status_family(
            per_case.get("status") if per_case else None,
            per_case.get("normalized_outcome") if per_case else None,
            per_case.get("blocker_category") if per_case else None,
        )
        revised_family = status_family(
            matched.get("replay_status") if matched else None,
            matched.get("revised_outcome_label") if matched else None,
            matched.get("replay_blocker_category") if matched else None,
        )
        row["readiness_outcome_family"] = replay_family
        row["matched_outcome_family"] = revised_family
        row["outcome_family_contradiction"] = (
            per_case is not None and matched is not None and replay_family != "unknown" and revised_family != "unknown" and replay_family != revised_family
        )
        row["label_granularity_shift_only"] = (
            row["outcome_family_contradiction"]
            and replay_family == "not_implemented"
            and revised_family == "not_implemented"
        )

        contradiction_reasons = []
        if row["stable_case_id_raw_mismatch"]:
            contradiction_reasons.append("stable_case_id_raw_mismatch")
        if row["outcome_family_contradiction"]:
            contradiction_reasons.append("outcome_family_contradiction")
        if per_case is not None and matched is not None:
            if normalize_text(per_case.get("incident_slug")) != normalize_text(matched.get("replay_incident_slug")):
                contradiction_reasons.append("incident_slug_mismatch")
            if normalize_chain(per_case.get("chain_normalized")) != normalize_chain(matched.get("replay_chain_normalized")):
                contradiction_reasons.append("chain_mismatch")
            if normalize_text(per_case.get("status")) != normalize_text(matched.get("replay_status")):
                contradiction_reasons.append("status_mismatch")
            if normalize_text(per_case.get("normalized_outcome")) != normalize_text(matched.get("replay_normalized_outcome")):
                contradiction_reasons.append("normalized_outcome_mismatch")
            if normalize_text(per_case.get("blocker_category")) != normalize_text(matched.get("replay_blocker_category")):
                contradiction_reasons.append("blocker_category_mismatch")
            if normalize_text(per_case.get("blocker")) != normalize_text(matched.get("replay_blocker")):
                contradiction_reasons.append("blocker_mismatch")
        row["contradiction_flags"] = "|".join(contradiction_reasons)
        row["contradiction_count"] = len(contradiction_reasons)

        if per_case is None or matched is None:
            unresolved_joins.append(
                {
                    "audit_case_key": norm_id,
                    "per_case_present": per_case is not None,
                    "matched_case_present": matched is not None,
                    "per_case_stable_case_id": per_case_raw_id,
                    "matched_stable_case_id": matched_raw_id,
                }
            )

        if contradiction_reasons:
            contradictory_labels.append(
                {
                    "audit_case_key": norm_id,
                    "reasons": contradiction_reasons,
                    "per_case_stable_case_id": per_case_raw_id,
                    "matched_stable_case_id": matched_raw_id,
                }
            )
            contradiction_counter.update(contradiction_reasons)

        missing_staged_inputs = []
        if per_case is not None:
            for feature in rubric_features:
                flag = to_int_flag(per_case.get(feature))
                if flag == 1:
                    feature_presence_counts[feature] += 1
                else:
                    missing_feature_counts[feature] += 1
                    degenerate_feature_cells.append(
                        {"audit_case_key": norm_id, "feature": feature, "value": per_case.get(feature)}
                    )
                    missing_staged_inputs.append(feature)
                rubric = rubric_by_feature.get(feature, {})
                row[f"feature__{feature}"] = flag
                row[f"feature__{feature}__description"] = rubric.get("description")
                row[f"feature__{feature}__source_fields"] = rubric.get("source_fields")
                row[f"feature__{feature}__derivation"] = rubric.get("derivation")
                row[f"feature__{feature}__equal_weight"] = rubric.get("equal_weight")
                row[f"feature__{feature}__necessity_weight"] = rubric.get("necessity_weight")
        else:
            missing_staged_inputs.extend(rubric_features)

        row["missing_staged_inputs"] = "|".join(missing_staged_inputs)
        row["missing_staged_input_count"] = len(missing_staged_inputs)
        row["has_any_missing_staged_inputs"] = bool(missing_staged_inputs)
        row["is_non_evm_case"] = (
            normalize_chain((per_case or matched or {}).get("chain_normalized") or (matched or {}).get("replay_chain_normalized"))
            not in {"ethereum", "polygon", "arbitrum", "optimism", "base", "bsc", "avalanche", "fantom", "multi-evm", ""}
        )
        row["executability_limited_by_harness"] = (
            per_case is not None and to_int_flag(per_case.get("evm_harness_fit")) == 0
        )
        row["counterfactual_case_level_available"] = False
        row["counterfactual_case_level_reason"] = "aggregate_summary_only_no_case_level_join_keys"

        row["provenance__per_case_path"] = artifact_meta["per_case_readiness"]["path"]
        row["provenance__per_case_sha256"] = artifact_meta["per_case_readiness"]["sha256"]
        row["provenance__rubric_path"] = artifact_meta["rubric_spec"]["path"]
        row["provenance__rubric_sha256"] = artifact_meta["rubric_spec"]["sha256"]
        row["provenance__matched_path"] = artifact_meta["matched_replay_cases"]["path"]
        row["provenance__matched_sha256"] = artifact_meta["matched_replay_cases"]["sha256"]
        row["provenance__counterfactual_summary_path"] = artifact_meta["counterfactual_summary"]["path"]
        row["provenance__counterfactual_summary_sha256"] = artifact_meta["counterfactual_summary"]["sha256"]

        appendix_rows.append(row)

    safe_print("Computing consistency reports and gate decision...")
    per_case_case_count = len(per_case_rows)
    matched_case_count = len(matched_rows)
    joined_case_count = sum(1 for row in appendix_rows if row["join_status"] == "matched")
    normalization_required_count = sum(1 for row in appendix_rows if row["stable_case_id_normalization_required"])
    cases_with_missing_inputs = sum(1 for row in appendix_rows if row["has_any_missing_staged_inputs"])
    non_evm_cases = sum(1 for row in appendix_rows if row["is_non_evm_case"])
    harness_limited_cases = sum(1 for row in appendix_rows if row["executability_limited_by_harness"])

    contradictory_case_count = len(contradictory_labels)
    raw_only_identifier_issues = sum(
        1
        for item in contradictory_labels
        if item["reasons"] == ["stable_case_id_raw_mismatch"]
    )
    material_contradictions = contradictory_case_count - raw_only_identifier_issues

    confirmatory_downgrade = any(
        [
            joined_case_count != 12,
            material_contradictions > 0,
            cases_with_missing_inputs > 0,
            not coverage_audit_rows,
            any(row["is_case_usable"] == "false" for row in coverage_audit_rows),
        ]
    )
    downgrade_reasons = []
    if joined_case_count != 12:
        downgrade_reasons.append("not_all_12_cases_join_cleanly")
    if material_contradictions > 0:
        downgrade_reasons.append("material_contradictions_present")
    if cases_with_missing_inputs > 0:
        downgrade_reasons.append("missing_staged_inputs_present")
    if any(row["is_case_usable"] == "false" for row in coverage_audit_rows):
        downgrade_reasons.append("counterfactual_artifact_not_case_level_usable")

    consistency_report = {
        "summary": {
            "expected_case_count": 12,
            "per_case_readiness_rows": per_case_case_count,
            "matched_replay_rows": matched_case_count,
            "normalized_union_case_count": len(all_norm_ids),
            "joined_case_count": joined_case_count,
            "unresolved_join_count": len(unresolved_joins),
            "contradictory_case_count": contradictory_case_count,
            "material_contradiction_count": material_contradictions,
            "raw_identifier_mismatch_count": normalization_required_count,
            "cases_with_missing_staged_inputs": cases_with_missing_inputs,
            "non_evm_case_count": non_evm_cases,
            "harness_limited_case_count": harness_limited_cases,
        },
        "artifact_meta": artifact_meta,
        "unresolved_joins": unresolved_joins,
        "contradictory_labels": contradictory_labels,
        "contradiction_type_counts": dict(contradiction_counter),
        "degenerate_cells": {
            "rubric_features_all_zero_cases": [
                feature for feature in rubric_features if feature_presence_counts.get(feature, 0) == 0
            ],
            "rubric_features_all_one_cases": [
                feature for feature in rubric_features if missing_feature_counts.get(feature, 0) == 0
            ],
            "rubric_feature_presence_counts": {feature: feature_presence_counts.get(feature, 0) for feature in rubric_features},
            "rubric_feature_missing_counts": {feature: missing_feature_counts.get(feature, 0) for feature in rubric_features},
            "case_level_missing_feature_cells": degenerate_feature_cells,
        },
        "counterfactual_summary_schema": {
            "columns": coverage_columns,
            "metric_families": coverage_metric_families,
        },
    }

    gate = {
        "negative_result_gate_version": "1.0",
        "confirmatory_claims_allowed": not confirmatory_downgrade,
        "downgrade_to_descriptive": confirmatory_downgrade,
        "reasons": downgrade_reasons,
        "joined_case_count": joined_case_count,
        "expected_case_count": 12,
        "material_contradiction_count": material_contradictions,
        "raw_identifier_mismatch_count": normalization_required_count,
        "cases_with_missing_staged_inputs": cases_with_missing_inputs,
        "counterfactual_case_level_available": False,
        "counterfactual_case_level_reason": "aggregate_summary_only_no_case_level_join_keys",
        "deterministic_verdict": (
            "downgrade_confirmatory_claims_to_descriptive"
            if confirmatory_downgrade
            else "confirmatory_claims_permitted"
        ),
    }

    results = {
        "status": "ok",
        "script_path": str(script_path),
        "task_dir": str(task_dir),
        "projects_root": str(projects_root),
        "metrics": {
            "expected_case_count": 12,
            "per_case_readiness_rows": per_case_case_count,
            "matched_replay_rows": matched_case_count,
            "normalized_union_case_count": len(all_norm_ids),
            "joined_case_count": joined_case_count,
            "unresolved_join_count": len(unresolved_joins),
            "contradictory_case_count": contradictory_case_count,
            "material_contradiction_count": material_contradictions,
            "raw_identifier_mismatch_count": normalization_required_count,
            "cases_with_missing_staged_inputs": cases_with_missing_inputs,
            "counterfactual_audit_rows": len(coverage_audit_rows),
            "confirmatory_claims_allowed": not confirmatory_downgrade,
        },
        "outputs": {
            "audited_case_appendix_csv": "audited_case_appendix.csv",
            "corpus_consistency_report_json": "corpus_consistency_report.json",
            "counterfactual_availability_audit_csv": "counterfactual_availability_audit.csv",
            "negative_result_gate_json": "negative_result_gate.json",
        },
        "negative_result_gate": gate,
    }

    safe_print("Writing outputs...")
    appendix_columns = sorted({column for row in appendix_rows for column in row.keys()})
    coverage_audit_columns = sorted({column for row in coverage_audit_rows for column in row.keys()})
    write_csv(task_dir / "audited_case_appendix.csv", appendix_rows, appendix_columns)
    write_json(task_dir / "corpus_consistency_report.json", consistency_report)
    write_csv(task_dir / "counterfactual_availability_audit.csv", coverage_audit_rows, coverage_audit_columns)
    write_json(task_dir / "negative_result_gate.json", gate)
    write_json(task_dir / "results.json", results)

    safe_print("Audit complete.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": exc.__class__.__name__,
            "error": str(exc),
        }
        safe_print(f"ERROR: {exc.__class__.__name__}: {exc}")
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        raise