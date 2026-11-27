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
import sys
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


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    text = str(value).strip().lower()
    return text in {"1", "true", "yes", "y"}


def is_blank(value: Any) -> bool:
    return value is None or str(value).strip() == ""


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def load_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return [{k: v if v is not None else "" for k, v in row.items()} for row in reader]


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def require_file(path: Path, label: str) -> None:
    if not path.exists():
        raise FileNotFoundError(f"Missing {label}: {path}")


def build_input_paths(script_path: Path) -> dict[str, Path]:
    task_dir = script_path.resolve().parent
    project_root = task_dir.parent
    task01_dir = project_root / "task_01"
    return {
        "task_dir": task_dir,
        "project_root": project_root,
        "normalized_cases_csv": task01_dir / "normalized_cases.csv",
        "provenance_notes_json": task01_dir / "provenance_notes.json",
    }


def derive_metadata_complete(row: dict[str, str], available_columns: set[str]) -> tuple[bool, list[str]]:
    reasons: list[str] = []

    metadata_status = normalize_text(row.get("metadata_status"))
    has_replay_test = parse_bool(row.get("has_replay_test"))

    if metadata_status == "passed":
        required_fields = [
            "case_id",
            "incident_name",
            "chain",
            "attack_family",
            "status",
            "metadata_status",
            "has_replay_test",
            "metadata_passed",
            "rpc_env",
        ]
        if has_replay_test:
            required_fields.extend(["replay_test", "test_path"])

        for field in required_fields:
            if field in available_columns and is_blank(row.get(field)):
                reasons.append(f"missing_{field}")

        if not parse_bool(row.get("metadata_passed")):
            reasons.append("metadata_passed_false")
        if has_replay_test and is_blank(row.get("fork_block")):
            reasons.append("missing_fork_block")

        return len(reasons) == 0, reasons

    if metadata_status == "not_applicable":
        return False, ["metadata_not_applicable"]

    if metadata_status:
        reasons.append(f"metadata_status_{metadata_status}")
    else:
        reasons.append("missing_metadata_status")
    return False, reasons


def classify_l1_state(
    row: dict[str, str],
    metadata_complete: bool,
    available_columns: set[str],
) -> str:
    metadata_status = normalize_text(row.get("metadata_status"))
    has_replay_test = parse_bool(row.get("has_replay_test"))

    if metadata_status == "passed" and metadata_complete:
        return "L1_metadata_complete"
    if metadata_status == "passed" and has_replay_test:
        return "L1_metadata_partial"
    if metadata_status == "not_applicable" or not has_replay_test:
        return "L1_unimplemented_metadata_only"
    return "L1_metadata_incomplete"


def csv_bool(value: bool) -> str:
    return "True" if value else "False"


def sort_case_ids(case_ids: list[str]) -> list[str]:
    return sorted(case_ids)


def build_evidence_ladder_rows() -> list[dict[str, str]]:
    return [
        {
            "level": "L1",
            "label": "metadata_only",
            "acceptance_rule": "Metadata complete and internally consistent in normalized artifacts; replay results ignored.",
            "applies_to": "all tracked cases",
            "primary_fields": "metadata_status|metadata_passed|report_matches_csv|incident_name|chain|attack_family|fork_block|replay_test|test_path|rpc_env",
        },
        {
            "level": "L2",
            "label": "harness_present",
            "acceptance_rule": "Replay harness/test exists and can be targeted, but archive-backed replay success is not yet required.",
            "applies_to": "implemented cases",
            "primary_fields": "has_replay_test|replay_test|test_path|rpc_env|fork_block",
        },
        {
            "level": "L3",
            "label": "archive_backed_replay_verified",
            "acceptance_rule": "Historical exploit replay succeeds against archive-backed state with deterministic supporting logs.",
            "applies_to": "implemented cases",
            "primary_fields": "status|verified|returncode|log_found|log_suite_ok|log_contains_replay_test",
        },
    ]


def summarize_subset(rows: list[dict[str, Any]]) -> dict[str, Any]:
    case_ids = sort_case_ids([str(row["case_id"]) for row in rows])
    metadata_pass_case_ids = sort_case_ids([str(row["case_id"]) for row in rows if row["metadata_pass"] == "True"])
    metadata_fail_case_ids = sort_case_ids([str(row["case_id"]) for row in rows if row["metadata_pass"] != "True"])
    l1_state_counts = dict(sorted(Counter(str(row["l1_evidence_state"]) for row in rows).items()))
    blocker_counts = dict(
        sorted(
            Counter(
                normalize_text(row.get("blocker"))
                for row in rows
                if normalize_text(row.get("blocker"))
            ).items()
        )
    )
    n_cases = len(rows)
    metadata_pass_count = len(metadata_pass_case_ids)
    metadata_pass_rate = (metadata_pass_count / n_cases) if n_cases else 0.0

    return {
        "n_cases": n_cases,
        "case_ids": case_ids,
        "metadata_pass_case_ids": metadata_pass_case_ids,
        "metadata_fail_case_ids": metadata_fail_case_ids,
        "metadata_pass_count": metadata_pass_count,
        "metadata_pass_rate": metadata_pass_rate,
        "l1_state_counts": l1_state_counts,
        "blocker_counts": blocker_counts,
    }


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> int:
    script_path = Path(__file__).resolve()
    paths = build_input_paths(script_path)
    task_dir = paths["task_dir"]
    normalized_cases_csv = paths["normalized_cases_csv"]
    provenance_notes_json = paths["provenance_notes_json"]

    require_file(normalized_cases_csv, "normalized cases CSV")
    require_file(provenance_notes_json, "provenance notes JSON")

    safe_print(f"Loading normalized cases from {normalized_cases_csv}")
    rows = load_csv_rows(normalized_cases_csv)
    if not rows:
        raise ValueError("normalized_cases.csv is empty")

    available_columns = set(rows[0].keys())
    safe_print(f"Loaded {len(rows)} normalized cases with {len(available_columns)} columns")

    safe_print(f"Loading provenance notes from {provenance_notes_json}")
    provenance = load_json(provenance_notes_json)
    if not isinstance(provenance, dict):
        raise ValueError("provenance_notes.json must contain a JSON object")

    summary_counts = provenance.get("report_summary_counts", {})
    if summary_counts is None:
        summary_counts = {}
    if not isinstance(summary_counts, dict):
        raise ValueError("provenance report_summary_counts must be a JSON object when present")

    processed_rows: list[dict[str, Any]] = []
    for row in rows:
        metadata_complete, reason_codes = derive_metadata_complete(row, available_columns)
        has_replay_test = parse_bool(row.get("has_replay_test"))
        implemented = has_replay_test
        tracked = True
        metadata_status = normalize_text(row.get("metadata_status"))
        metadata_pass = metadata_status == "passed" and metadata_complete
        l1_evidence_state = classify_l1_state(row, metadata_complete, available_columns)
        implemented_metadata_determined = implemented

        output_row: dict[str, Any] = {
            "case_id": normalize_text(row.get("case_id")),
            "incident_name": normalize_text(row.get("incident_name")),
            "chain": normalize_text(row.get("chain")),
            "attack_family": normalize_text(row.get("attack_family")),
            "status": normalize_text(row.get("status")),
            "metadata_status": metadata_status,
            "implemented": csv_bool(implemented),
            "tracked": csv_bool(tracked),
            "non_implemented": csv_bool(not implemented),
            "has_replay_test": csv_bool(has_replay_test),
            "metadata_complete": csv_bool(metadata_complete),
            "metadata_pass": csv_bool(metadata_pass),
            "implemented_metadata_determined": csv_bool(implemented_metadata_determined),
            "l1_evidence_state": l1_evidence_state,
            "credible_under_metadata_only": csv_bool(metadata_pass),
            "blocker": normalize_text(row.get("blocker")),
            "metadata_reason_codes": "|".join(reason_codes),
        }

        for optional_field in ["metadata_passed", "report_matches_csv", "log_found"]:
            if optional_field in available_columns:
                output_row[f"source_{optional_field}"] = csv_bool(parse_bool(row.get(optional_field)))

        processed_rows.append(output_row)

    processed_rows.sort(key=lambda item: str(item["case_id"]))

    tracked_rows = processed_rows
    implemented_rows = [row for row in processed_rows if row["implemented"] == "True"]
    non_implemented_rows = [row for row in processed_rows if row["implemented"] == "False"]

    derived_metadata_pass_count_implemented = sum(1 for row in implemented_rows if row["metadata_pass"] == "True")
    expected_metadata_pass_count_implemented = int(
        summary_counts.get(
            "implemented_foundry_replay_tests",
            len(implemented_rows),
        )
    )
    implemented_cases_with_metadata_determination = sum(
        1 for row in implemented_rows if row["implemented_metadata_determined"] == "True"
    )

    validation = {
        "derived_metadata_pass_count_implemented": derived_metadata_pass_count_implemented,
        "expected_source_metadata_pass_count_implemented": expected_metadata_pass_count_implemented,
        "implemented_cases_with_metadata_determination": implemented_cases_with_metadata_determination,
        "matches_expected": derived_metadata_pass_count_implemented == expected_metadata_pass_count_implemented,
    }

    evidence_baseline = {
        "definition": "L1 is metadata-only evidence based on normalized internal consistency and required metadata completeness, without using replay outcome as evidence.",
        "credible_rule": "Case is credible under metadata-only baseline when metadata_status is 'passed' and required normalized metadata fields are present and internally consistent.",
    }

    summary_payload = {
        "generated_at": utc_now_iso(),
        "input_paths": {
            "normalized_cases_csv": str(normalized_cases_csv.resolve()),
            "provenance_notes_json": str(provenance_notes_json.resolve()),
        },
        "evidence_baseline": evidence_baseline,
        "tracked_cases": summarize_subset(tracked_rows),
        "implemented_cases": summarize_subset(implemented_rows),
        "non_implemented_cases": summarize_subset(non_implemented_rows),
        "implemented_metadata_pass_check": validation,
        "source_report_summary_counts": summary_counts,
    }

    table_path = task_dir / "baseline_metadata_table.csv"
    summary_path = task_dir / "baseline_metadata_summary.json"
    ladder_path = task_dir / "table_evidence_ladder.csv"
    results_path = task_dir / "results.json"

    safe_print(f"Writing {table_path.name}")
    write_csv(
        table_path,
        processed_rows,
        fieldnames=list(processed_rows[0].keys()),
    )

    safe_print(f"Writing {summary_path.name}")
    write_json(summary_path, summary_payload)

    safe_print(f"Writing {ladder_path.name}")
    ladder_rows = build_evidence_ladder_rows()
    write_csv(ladder_path, ladder_rows, fieldnames=["level", "label", "acceptance_rule", "applies_to", "primary_fields"])

    results_payload = {
        "generated_at": utc_now_iso(),
        "task": "metadata_only_baseline",
        "status": "ok",
        "inputs": {
            "normalized_cases_csv": str(normalized_cases_csv.resolve()),
            "provenance_notes_json": str(provenance_notes_json.resolve()),
        },
        "outputs": {
            "baseline_metadata_table_csv": str(table_path.resolve()),
            "baseline_metadata_summary_json": str(summary_path.resolve()),
            "table_evidence_ladder_csv": str(ladder_path.resolve()),
        },
        "metrics": {
            "tracked_case_count": len(tracked_rows),
            "tracked_metadata_pass_count": sum(1 for row in tracked_rows if row["metadata_pass"] == "True"),
            "tracked_metadata_pass_rate": (sum(1 for row in tracked_rows if row["metadata_pass"] == "True") / len(tracked_rows)) if tracked_rows else 0.0,
            "implemented_case_count": len(implemented_rows),
            "implemented_metadata_pass_count": derived_metadata_pass_count_implemented,
            "implemented_metadata_pass_rate": (derived_metadata_pass_count_implemented / len(implemented_rows)) if implemented_rows else 0.0,
            "non_implemented_case_count": len(non_implemented_rows),
            "non_implemented_metadata_pass_count": sum(1 for row in non_implemented_rows if row["metadata_pass"] == "True"),
            "expected_source_metadata_pass_count_implemented": expected_metadata_pass_count_implemented,
            "implemented_metadata_pass_matches_expected": validation["matches_expected"],
        },
        "validation": validation,
    }

    safe_print(f"Writing {results_path.name}")
    write_json(results_path, results_payload)
    safe_print("Completed metadata-only baseline construction")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "generated_at": utc_now_iso(),
            "status": "error",
            "task": "metadata_only_baseline",
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)