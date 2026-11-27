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


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def read_csv_rows(path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        rows = [dict(row) for row in reader]
    return fieldnames, rows


def write_csv(path, fieldnames, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: normalize_scalar(row.get(key)) for key in fieldnames})


def write_json(path, payload):
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def normalize_scalar(value):
    if value is None:
        return ""
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return ""
    return value


def parse_bool(value):
    if isinstance(value, bool):
        return value
    text = str(value or "").strip().lower()
    if text in {"true", "1", "yes", "y"}:
        return True
    if text in {"false", "0", "no", "n", ""}:
        return False
    return False


def parse_rate(numerator, denominator):
    if not denominator:
        return None
    return numerator / denominator


def first_present(row, keys, default=""):
    for key in keys:
        if key in row and str(row[key]).strip() != "":
            return row[key]
    return default


def discover_input_paths(script_dir):
    candidates = {
        "baseline_csv": [
            script_dir / "artifacts/task_02/baseline_metadata_table.csv",
            script_dir.parent / "task_02/baseline_metadata_table.csv",
        ],
        "baseline_summary_json": [
            script_dir / "artifacts/task_02/baseline_metadata_summary.json",
            script_dir.parent / "task_02/baseline_metadata_summary.json",
        ],
        "implemented_evidence_csv": [
            script_dir / "artifacts/task_03/implemented_case_evidence.csv",
            script_dir.parent / "task_03/implemented_case_evidence.csv",
        ],
        "log_classification_csv": [
            script_dir / "artifacts/task_03/log_signature_classification.csv",
            script_dir.parent / "task_03/log_signature_classification.csv",
        ],
    }
    resolved = {}
    missing = {}
    for name, options in candidates.items():
        found = next((path for path in options if path.exists()), None)
        if found is None:
            missing[name] = [str(path) for path in options]
        else:
            resolved[name] = found
    return resolved, missing


def build_baseline_index(rows):
    by_case_id = {}
    by_slug = {}
    for row in rows:
        case_id = str(row.get("case_id", "")).strip()
        if case_id:
            by_case_id[case_id] = row
            slug = case_id.split("__", 1)[0]
            if slug:
                by_slug[slug] = row
    return by_case_id, by_slug


def classify_l1(row):
    credible = parse_bool(first_present(row, ["credible_under_metadata_only", "metadata_pass"]))
    if credible:
        return "credible"
    return "not_credible"


def classify_l2(merged_row):
    harness_present = parse_bool(merged_row.get("harness_present"))
    if harness_present:
        return "credible"
    return "not_credible"


def classify_l3(merged_row):
    ceiling = str(merged_row.get("evidentiary_ceiling", "")).strip().upper()
    outcome_class = str(merged_row.get("outcome_class", "")).strip().lower()
    if ceiling == "L3" or outcome_class == "verified":
        return "credible"
    return "not_credible"


def ladder_acceptance(merged_row):
    l1 = classify_l1(merged_row)
    l2 = classify_l2(merged_row)
    l3 = classify_l3(merged_row)
    return {
        "L1": l1 == "credible",
        "L2": l2 == "credible",
        "L3": l3 == "credible",
        "L1_label": l1,
        "L2_label": l2,
        "L3_label": l3,
    }


def main():
    script_path = Path(__file__).resolve()
    script_dir = script_path.parent
    project_root = script_dir.parent.parent

    safe_print(f"[{datetime.now(timezone.utc).isoformat()}] starting incremental evidentiary comparison")
    resolved_paths, missing = discover_input_paths(script_dir)
    if missing:
        raise FileNotFoundError(f"Missing required inputs: {json.dumps(missing, indent=2)}")

    safe_print("Resolved inputs:")
    for key, path in resolved_paths.items():
        safe_print(f"  - {key}: {path}")

    baseline_fields, baseline_rows = read_csv_rows(resolved_paths["baseline_csv"])
    implemented_fields, implemented_rows = read_csv_rows(resolved_paths["implemented_evidence_csv"])
    log_fields, log_rows = read_csv_rows(resolved_paths["log_classification_csv"])
    baseline_summary = json.loads(resolved_paths["baseline_summary_json"].read_text(encoding="utf-8"))

    safe_print(f"Loaded baseline metadata rows: {len(baseline_rows)}")
    safe_print(f"Loaded implemented evidence rows: {len(implemented_rows)}")
    safe_print(f"Loaded log classifications rows: {len(log_rows)}")

    baseline_by_case_id, baseline_by_slug = build_baseline_index(baseline_rows)
    logs_by_slug = {str(row.get("slug", "")).strip(): row for row in log_rows if str(row.get("slug", "")).strip()}

    merged_rows = []
    interpretation_changes = []

    for implemented_row in implemented_rows:
        case_id = str(implemented_row.get("case_id", "")).strip()
        slug = str(implemented_row.get("slug", "")).strip()
        baseline_row = baseline_by_case_id.get(case_id) or baseline_by_slug.get(slug)
        log_row = logs_by_slug.get(slug, {})
        merged = {}
        if baseline_row:
            for key, value in baseline_row.items():
                merged[f"baseline_{key}"] = value
                merged[key] = value
        for key, value in implemented_row.items():
            merged[f"implemented_{key}"] = value
            merged[key] = value
        for key, value in log_row.items():
            merged[f"log_{key}"] = value
            if key not in merged or str(merged.get(key, "")).strip() == "":
                merged[key] = value

        acceptance = ladder_acceptance(merged)
        merged.update(acceptance)
        merged_rows.append(merged)

        changed = acceptance["L1_label"] != acceptance["L3_label"]
        interpretation_changes.append(
            {
                "case_id": case_id,
                "incident_name": first_present(merged, ["incident_name", "baseline_incident_name", "implemented_incident_name"]),
                "chain": first_present(merged, ["chain"]),
                "attack_family": first_present(merged, ["attack_family"]),
                "baseline_l1_state": first_present(merged, ["l1_evidence_state", "baseline_l1_evidence_state"]),
                "metadata_status": first_present(merged, ["metadata_status", "baseline_metadata_status"]),
                "harness_present": parse_bool(merged.get("harness_present")),
                "archive_backed_replay": parse_bool(merged.get("archive_backed_replay")),
                "evidentiary_ceiling": first_present(merged, ["evidentiary_ceiling"]),
                "outcome_class": first_present(merged, ["outcome_class"]),
                "l1_interpretation": acceptance["L1_label"],
                "l2_interpretation": acceptance["L2_label"],
                "l3_interpretation": acceptance["L3_label"],
                "interpretation_changed_l1_to_l3": changed,
                "blocker": first_present(merged, ["blocker"]),
                "first_failure_locus": first_present(merged, ["first_failure_locus"]),
                "rule_id": first_present(merged, ["rule_id"]),
            }
        )

    implemented_count = len(merged_rows)
    l1_count = sum(1 for row in merged_rows if row["L1"])
    l2_count = sum(1 for row in merged_rows if row["L2"])
    l3_count = sum(1 for row in merged_rows if row["L3"])
    interpretation_change_count = sum(1 for row in interpretation_changes if row["interpretation_changed_l1_to_l3"])

    safe_print(f"Computed evidence ladder for {implemented_count} implemented cases")

    evidence_transition_rows = [
        {
            "evidence_level": "L1",
            "interpretation_rule": "metadata_only",
            "accepted_case_count": l1_count,
            "accepted_case_rate_among_implemented": parse_rate(l1_count, implemented_count),
            "accepted_case_ids": "|".join(sorted(row["case_id"] for row in merged_rows if row["L1"])),
            "rejected_case_count": implemented_count - l1_count,
            "rejected_case_ids": "|".join(sorted(row["case_id"] for row in merged_rows if not row["L1"])),
        },
        {
            "evidence_level": "L2",
            "interpretation_rule": "metadata_plus_harness_present",
            "accepted_case_count": l2_count,
            "accepted_case_rate_among_implemented": parse_rate(l2_count, implemented_count),
            "accepted_case_ids": "|".join(sorted(row["case_id"] for row in merged_rows if row["L2"])),
            "rejected_case_count": implemented_count - l2_count,
            "rejected_case_ids": "|".join(sorted(row["case_id"] for row in merged_rows if not row["L2"])),
        },
        {
            "evidence_level": "L3",
            "interpretation_rule": "replay_verified_only",
            "accepted_case_count": l3_count,
            "accepted_case_rate_among_implemented": parse_rate(l3_count, implemented_count),
            "accepted_case_ids": "|".join(sorted(row["case_id"] for row in merged_rows if row["L3"])),
            "rejected_case_count": implemented_count - l3_count,
            "rejected_case_ids": "|".join(sorted(row["case_id"] for row in merged_rows if not row["L3"])),
        },
    ]

    blocker_counter = Counter()
    blocker_case_counter = Counter()
    for row in merged_rows:
        blocker = str(first_present(row, ["blocker"])).strip() or "none"
        blocker_counter[blocker] += 1
        if not row["L3"]:
            blocker_case_counter[blocker] += 1

    blocker_rows = []
    for blocker in sorted(blocker_counter):
        frequency = blocker_counter[blocker]
        l3_blocked = blocker_case_counter.get(blocker, 0)
        blocker_rows.append(
            {
                "blocker": blocker,
                "implemented_case_count": frequency,
                "implemented_case_rate": parse_rate(frequency, implemented_count),
                "l3_noncredible_case_count": l3_blocked,
                "l3_noncredible_case_rate": parse_rate(l3_blocked, implemented_count),
            }
        )

    baseline_summary_impl = baseline_summary.get("implemented_cases", {})
    metrics = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "script_path": str(script_path),
        "script_dir": str(script_dir),
        "project_root": str(project_root),
        "input_paths": {key: str(path) for key, path in resolved_paths.items()},
        "input_schema": {
            "baseline_csv_columns": baseline_fields,
            "implemented_case_evidence_columns": implemented_fields,
            "log_signature_classification_columns": log_fields,
            "baseline_summary_keys": sorted(baseline_summary.keys()) if isinstance(baseline_summary, dict) else [],
        },
        "implemented_case_count": implemented_count,
        "metadata_pass_count_among_implemented": l1_count,
        "metadata_pass_rate_among_implemented": parse_rate(l1_count, implemented_count),
        "harness_present_count_among_implemented": l2_count,
        "harness_present_rate_among_implemented": parse_rate(l2_count, implemented_count),
        "replay_verified_count_among_implemented": l3_count,
        "replay_verified_rate_among_implemented": parse_rate(l3_count, implemented_count),
        "l1_to_l3_drop_count": l1_count - l3_count,
        "l1_to_l3_drop_rate": (parse_rate(l1_count - l3_count, l1_count) if l1_count else None),
        "interpretation_change_count_l1_to_l3": interpretation_change_count,
        "interpretation_change_rate_l1_to_l3": parse_rate(interpretation_change_count, implemented_count),
        "blocker_class_frequencies": dict(sorted(blocker_counter.items())),
        "l3_noncredible_blocker_frequencies": dict(sorted(blocker_case_counter.items())),
        "baseline_summary_implemented_metadata_pass_rate": baseline_summary_impl.get("metadata_pass_rate"),
        "baseline_summary_implemented_metadata_pass_count": baseline_summary_impl.get("metadata_pass_count"),
        "evidence_ladder_counts": {"L1": l1_count, "L2": l2_count, "L3": l3_count},
        "evidence_ladder_rates": {
            "L1": parse_rate(l1_count, implemented_count),
            "L2": parse_rate(l2_count, implemented_count),
            "L3": parse_rate(l3_count, implemented_count),
        },
    }

    research_seeds = []
    if implemented_count and l1_count == implemented_count and l3_count < implemented_count:
        research_seeds.append(
            {
                "title": "Metadata-complete incidents collapse under replay verification",
                "summary": (
                    f"All {implemented_count} implemented incidents are credible under metadata-only evidence, "
                    f"but only {l3_count} remain credible under replay verification."
                ),
                "seed_type": "negative_result",
                "trigger": {
                    "metadata_pass_count_among_implemented": l1_count,
                    "replay_verified_count_among_implemented": l3_count,
                    "l1_to_l3_drop_count": l1_count - l3_count,
                    "interpretation_change_count_l1_to_l3": interpretation_change_count,
                },
                "follow_up_questions": [
                    "How often do archive-state gaps versus harness-state divergences drive L2-to-L3 failures across a larger incident set?",
                    "Can a replay-readiness score derived from metadata predict which incidents survive L3 verification?",
                    "Do certain attack families systematically fail replay verification despite metadata completeness?",
                ],
                "tags": ["blockchain-security", "evidence-ladder", "replay-verification", "negative-result"],
                "confidence": "medium",
                "evidence_paths": [
                    str(script_dir / "incremental_value_metrics.json"),
                    str(script_dir / "evidence_transition_table.csv"),
                    str(script_dir / "case_interpretation_changes.csv"),
                ],
            }
        )

    if research_seeds:
        metrics["research_seeds"] = research_seeds

    incremental_metrics_payload = {
        "summary_metrics": metrics,
        "evidence_transition_table_path": str(script_dir / "evidence_transition_table.csv"),
        "blocker_frequency_table_path": str(script_dir / "blocker_frequency_table.csv"),
        "case_interpretation_changes_path": str(script_dir / "case_interpretation_changes.csv"),
    }

    write_csv(
        script_dir / "evidence_transition_table.csv",
        [
            "evidence_level",
            "interpretation_rule",
            "accepted_case_count",
            "accepted_case_rate_among_implemented",
            "accepted_case_ids",
            "rejected_case_count",
            "rejected_case_ids",
        ],
        evidence_transition_rows,
    )
    write_csv(
        script_dir / "blocker_frequency_table.csv",
        [
            "blocker",
            "implemented_case_count",
            "implemented_case_rate",
            "l3_noncredible_case_count",
            "l3_noncredible_case_rate",
        ],
        blocker_rows,
    )
    write_csv(
        script_dir / "case_interpretation_changes.csv",
        [
            "case_id",
            "incident_name",
            "chain",
            "attack_family",
            "baseline_l1_state",
            "metadata_status",
            "harness_present",
            "archive_backed_replay",
            "evidentiary_ceiling",
            "outcome_class",
            "l1_interpretation",
            "l2_interpretation",
            "l3_interpretation",
            "interpretation_changed_l1_to_l3",
            "blocker",
            "first_failure_locus",
            "rule_id",
        ],
        interpretation_changes,
    )
    write_json(script_dir / "incremental_value_metrics.json", incremental_metrics_payload)
    write_json(script_dir / "results.json", metrics)

    if research_seeds:
        write_json(script_dir / "research_seeds.json", research_seeds)
        safe_print(f"Saved {len(research_seeds)} research seed(s)")

    safe_print("Wrote outputs:")
    safe_print(f"  - {script_dir / 'incremental_value_metrics.json'}")
    safe_print(f"  - {script_dir / 'evidence_transition_table.csv'}")
    safe_print(f"  - {script_dir / 'blocker_frequency_table.csv'}")
    safe_print(f"  - {script_dir / 'case_interpretation_changes.csv'}")
    safe_print(f"  - {script_dir / 'results.json'}")
    safe_print("Completed successfully")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {exc}", file=sys.stderr)
        safe_print(traceback.format_exc(), file=sys.stderr)
        sys.exit(1)