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
import difflib
import hashlib
import io
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import traceback
from collections import Counter
from datetime import date, datetime, time, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Iterable, Mapping
from urllib.parse import urlparse


SCRIPT_DIR = Path(__file__).resolve().parent
SUMMARY_DIR = SCRIPT_DIR / "remediation_summary"
RESULTS_PATH = SCRIPT_DIR / "results.json"
EXPECTED_ENTRIES = (140, 141)
EXPECTED_FIELDS = ("number", "hypothesis", "formula")
SELF_REVIEW_TARGET = 7.0


class InputValidationError(RuntimeError):
    pass


_PRINT_ENABLED = True


def safe_print(*values: object, **kwargs: object) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*values, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except OSError:
            pass
    except OSError as exc:
        if exc.errno != 32:
            raise
        _PRINT_ENABLED = False


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_bytes(data)
    os.replace(temporary, path)


def atomic_write_text(path: Path, text: str) -> None:
    atomic_write_bytes(path, text.encode("utf-8"))


def atomic_write_json(path: Path, value: Any) -> None:
    payload = json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    atomic_write_text(path, payload)


def read_json(path: Path, label: str) -> Any:
    if not path.is_file():
        raise InputValidationError(f"missing {label}: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError as exc:
        raise InputValidationError(f"{label} is not UTF-8: {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise InputValidationError(f"{label} is invalid JSON: {path}: {exc}") from exc


def require_mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputValidationError(f"{label} must be a JSON object")
    return value


def require_list(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise InputValidationError(f"{label} must be a JSON array")
    return value


def require_keys(value: Mapping[str, Any], keys: Iterable[str], label: str) -> None:
    missing = sorted(set(keys) - set(value))
    if missing:
        raise InputValidationError(f"{label} is missing keys: {', '.join(missing)}")


def require_schema(value: Mapping[str, Any], expected: str, label: str) -> None:
    actual = value.get("schema_version")
    if actual != expected:
        raise InputValidationError(
            f"{label} schema_version is {actual!r}; expected {expected!r}"
        )


def require_int(value: Mapping[str, Any], key: str, label: str) -> int:
    if key not in value:
        raise InputValidationError(f"{label} is missing integer metric {key!r}")
    result = value[key]
    if isinstance(result, bool) or not isinstance(result, int):
        raise InputValidationError(f"{label}.{key} must be an integer")
    return result


def parse_csv_bool(value: str, label: str) -> bool:
    normalized = value.strip().lower()
    if normalized in {"true", "1", "yes"}:
        return True
    if normalized in {"false", "0", "no"}:
        return False
    raise InputValidationError(f"{label} has invalid Boolean value {value!r}")


def normalize_scalar(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def safe_relative_path(raw: str, label: str) -> PurePosixPath:
    path = PurePosixPath(raw)
    if not raw or path.is_absolute() or ".." in path.parts:
        raise InputValidationError(f"unsafe path in {label}: {raw!r}")
    return path


def derive_project_root(script_path: Path) -> Path:
    for candidate in script_path.parents:
        if (
            (candidate / "writing" / "paper" / "main.tex").is_file()
            and (candidate / "writing" / "lean").is_dir()
            and (candidate / "exp").is_dir()
        ):
            return candidate.resolve()
    raise InputValidationError(
        "could not derive the project root from Path(__file__).resolve()"
    )


def derive_dependency_dirs(script_dir: Path) -> tuple[Path, Path]:
    match = re.fullmatch(r"(?P<prefix>.+)_task_03", script_dir.name)
    if not match:
        raise InputValidationError(
            "task directory name must end in '_task_03' to resolve dependencies"
        )
    prefix = match.group("prefix")
    task_1 = script_dir.parent / f"{prefix}_task_01"
    task_2 = script_dir.parent / f"{prefix}_task_02"
    if not task_1.is_dir() or not task_2.is_dir():
        raise InputValidationError(
            f"dependency directories are missing: {task_1.name}, {task_2.name}"
        )
    return task_1.resolve(), task_2.resolve()


def compare_metric(
    errors: list[str],
    left: Any,
    right: Any,
    description: str,
) -> None:
    if left != right:
        errors.append(f"{description}: {left!r} != {right!r}")


def summarize_assertions(assertions: list[dict[str, Any]]) -> dict[str, Any]:
    formal = [
        item for item in assertions if item.get("status_scope") == "formalization"
    ]
    status_counts = Counter(
        str(item.get("normalized_status", "")) for item in formal
    )
    return {
        "assertion_count": len(assertions),
        "formalization_status_assertion_count": len(formal),
        "formalization_status_conflicts": sum(
            item.get("conflicts_with_control") is True for item in formal
        ),
        "unsupported_verified_claims": sum(
            item.get("unsupported_verified_claim") is True for item in formal
        ),
        "ambiguous_match_count": sum(
            item.get("ambiguous") is True for item in assertions
        ),
        "normalized_formalization_status_counts": dict(sorted(status_counts.items())),
        "provenance_bearing_documents": len(
            {str(item.get("file", "")) for item in assertions}
        ),
    }


def load_provenance_inputs(
    task_dir: Path,
    project_root: Path,
) -> dict[str, Any]:
    audit_dir = task_dir / "provenance_audit"
    before_path = audit_dir / "provenance_before.json"
    before_csv_path = audit_dir / "provenance_before.csv"
    after_path = audit_dir / "provenance_after.json"
    patch_path = audit_dir / "formalization_remediation.patch"
    staged_dir = audit_dir / "remediated_source"
    results_path = task_dir / "results.json"

    before = require_mapping(read_json(before_path, "Task 1 before report"), "Task 1 before report")
    after = require_mapping(read_json(after_path, "Task 1 after report"), "Task 1 after report")
    results = require_mapping(read_json(results_path, "Task 1 results"), "Task 1 results")
    require_schema(before, "formalization_provenance_audit.v1", "Task 1 before report")
    require_schema(after, "formalization_provenance_comparison.v1", "Task 1 after report")
    if results.get("task") != "audit_and_normalize_formalization_provenance":
        raise InputValidationError("Task 1 results identify an unexpected task")
    if results.get("success") is not True or results.get("status") != "success":
        raise InputValidationError("Task 1 did not report a successful provenance audit")
    if not patch_path.is_file() or patch_path.stat().st_size == 0:
        raise InputValidationError("Task 1 remediation patch is missing or empty")
    if not staged_dir.is_dir():
        raise InputValidationError("Task 1 staged source directory is missing")

    require_keys(
        before,
        ("assertions", "audit_scope", "summary", "manuscript_control", "scan_errors"),
        "Task 1 before report",
    )
    require_keys(
        after,
        (
            "assertions_after",
            "before",
            "after",
            "validation",
            "scan_errors",
        ),
        "Task 1 after report",
    )
    before_assertions_raw = require_list(before["assertions"], "Task 1 before assertions")
    after_assertions_raw = require_list(after["assertions_after"], "Task 1 after assertions")
    before_assertions = [
        require_mapping(item, f"Task 1 before assertion {index}")
        for index, item in enumerate(before_assertions_raw)
    ]
    after_assertions = [
        require_mapping(item, f"Task 1 after assertion {index}")
        for index, item in enumerate(after_assertions_raw)
    ]
    required_assertion_keys = (
        "assertion_id",
        "file",
        "status_scope",
        "normalized_status",
        "conflicts_with_control",
        "unsupported_verified_claim",
        "ambiguous",
    )
    for index, assertion in enumerate(before_assertions):
        require_keys(assertion, required_assertion_keys, f"Task 1 before assertion {index}")
        for key in (
            "conflicts_with_control",
            "unsupported_verified_claim",
            "ambiguous",
        ):
            if not isinstance(assertion[key], bool):
                raise InputValidationError(
                    f"Task 1 before assertion {index}.{key} must be Boolean"
                )
    for index, assertion in enumerate(after_assertions):
        require_keys(assertion, required_assertion_keys, f"Task 1 after assertion {index}")
        for key in (
            "conflicts_with_control",
            "unsupported_verified_claim",
            "ambiguous",
        ):
            if not isinstance(assertion[key], bool):
                raise InputValidationError(
                    f"Task 1 after assertion {index}.{key} must be Boolean"
                )

    before_summary = require_mapping(before["summary"], "Task 1 before summary")
    reported_before = require_mapping(after["before"], "Task 1 repeated before summary")
    reported_after = require_mapping(after["after"], "Task 1 after summary")
    validation = require_mapping(after["validation"], "Task 1 validation")
    audit_scope = require_mapping(before["audit_scope"], "Task 1 audit scope")
    require_keys(
        validation,
        ("source_sha256", "staged_sha256"),
        "Task 1 validation",
    )
    source_hashes = require_mapping(validation["source_sha256"], "Task 1 source hashes")
    staged_hashes = require_mapping(validation["staged_sha256"], "Task 1 staged hashes")
    if set(source_hashes) != set(staged_hashes):
        raise InputValidationError("Task 1 source and staged hash path sets differ")

    derived_before = summarize_assertions(before_assertions)
    derived_after = summarize_assertions(after_assertions)
    consistency_errors: list[str] = []
    summary_metric_keys = (
        "assertion_count",
        "formalization_status_assertion_count",
        "formalization_status_conflicts",
        "unsupported_verified_claims",
        "ambiguous_match_count",
        "provenance_bearing_documents",
    )
    for key in summary_metric_keys:
        compare_metric(
            consistency_errors,
            before_summary.get(key),
            derived_before[key],
            f"Task 1 before summary {key}",
        )
        compare_metric(
            consistency_errors,
            reported_before.get(key),
            before_summary.get(key),
            f"Task 1 repeated before summary {key}",
        )
        compare_metric(
            consistency_errors,
            reported_after.get(key),
            derived_after[key],
            f"Task 1 after summary {key}",
        )
    compare_metric(
        consistency_errors,
        before_summary.get("normalized_formalization_status_counts"),
        derived_before["normalized_formalization_status_counts"],
        "Task 1 before normalized status counts",
    )
    compare_metric(
        consistency_errors,
        reported_after.get("normalized_formalization_status_counts"),
        derived_after["normalized_formalization_status_counts"],
        "Task 1 after normalized status counts",
    )

    if not before_csv_path.is_file():
        raise InputValidationError("Task 1 provenance CSV is missing")
    with before_csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = list(reader.fieldnames or [])
        required_columns = {
            "assertion_id",
            "file",
            "status_scope",
            "normalized_status",
            "conflicts_with_control",
            "unsupported_verified_claim",
            "ambiguous",
        }
        missing_columns = sorted(required_columns - set(columns))
        if missing_columns:
            raise InputValidationError(
                "Task 1 provenance CSV is missing columns: "
                + ", ".join(missing_columns)
            )
        csv_rows = list(reader)
    compare_metric(
        consistency_errors,
        len(csv_rows),
        len(before_assertions),
        "Task 1 CSV/JSON assertion row count",
    )
    json_by_id = {
        str(item["assertion_id"]): item for item in before_assertions
    }
    if len(json_by_id) != len(before_assertions):
        consistency_errors.append("Task 1 before assertion IDs are not unique")
    for index, row in enumerate(csv_rows, start=2):
        assertion_id = row["assertion_id"]
        item = json_by_id.get(assertion_id)
        if item is None:
            consistency_errors.append(
                f"Task 1 CSV row {index} has unknown assertion ID {assertion_id!r}"
            )
            continue
        for field in ("file", "status_scope", "normalized_status"):
            compare_metric(
                consistency_errors,
                row[field],
                normalize_scalar(item.get(field)),
                f"Task 1 CSV row {index} field {field}",
            )
        for field in (
            "conflicts_with_control",
            "unsupported_verified_claim",
            "ambiguous",
        ):
            try:
                csv_value = parse_csv_bool(row[field], f"Task 1 CSV row {index}.{field}")
            except InputValidationError as exc:
                consistency_errors.append(str(exc))
                continue
            compare_metric(
                consistency_errors,
                csv_value,
                item.get(field),
                f"Task 1 CSV row {index} field {field}",
            )

    source_paths: list[str] = []
    for relative, expected_hash in sorted(source_hashes.items()):
        safe_relative_path(relative, "Task 1 source hashes")
        if not isinstance(expected_hash, str) or not re.fullmatch(
            r"[0-9a-f]{64}", expected_hash
        ):
            raise InputValidationError(f"invalid Task 1 source hash for {relative}")
        source = project_root / relative
        staged = staged_dir / relative
        if not source.is_file():
            raise InputValidationError(f"Task 1 source file is missing: {relative}")
        if not staged.is_file():
            raise InputValidationError(f"Task 1 staged file is missing: {relative}")
        actual_source_hash = sha256_file(source)
        actual_staged_hash = sha256_file(staged)
        if actual_source_hash != expected_hash:
            raise InputValidationError(
                f"Task 1 source hash mismatch for {relative}: "
                f"{actual_source_hash} != {expected_hash}"
            )
        expected_staged_hash = staged_hashes.get(relative)
        if actual_staged_hash != expected_staged_hash:
            raise InputValidationError(
                f"Task 1 staged hash mismatch for {relative}: "
                f"{actual_staged_hash} != {expected_staged_hash}"
            )
        source_paths.append(relative)

    manuscript_graph_raw = audit_scope.get("manuscript_dependency_graph", [])
    manuscript_graph = {
        str(item)
        for item in require_list(
            manuscript_graph_raw, "Task 1 manuscript dependency graph"
        )
    }
    if before.get("scan_errors") or after.get("scan_errors"):
        consistency_errors.append("Task 1 reports scan errors")

    flat_mapping = {
        "documents_before": before_summary.get("documents_scanned"),
        "documents_after": reported_after.get("documents_scanned"),
        "assertions_before": before_summary.get("assertion_count"),
        "assertions_after": reported_after.get("assertion_count"),
        "formalization_status_assertions_before": before_summary.get(
            "formalization_status_assertion_count"
        ),
        "formalization_status_assertions_after": reported_after.get(
            "formalization_status_assertion_count"
        ),
        "formalization_status_conflicts_before": before_summary.get(
            "formalization_status_conflicts"
        ),
        "formalization_status_conflicts_after": reported_after.get(
            "formalization_status_conflicts"
        ),
        "unsupported_verified_claims_before": before_summary.get(
            "unsupported_verified_claims"
        ),
        "unsupported_verified_claims_after": reported_after.get(
            "unsupported_verified_claims"
        ),
    }
    for key, expected in flat_mapping.items():
        compare_metric(
            consistency_errors,
            results.get(key),
            expected,
            f"Task 1 results metric {key}",
        )

    return {
        "task_dir": task_dir,
        "audit_dir": audit_dir,
        "before_path": before_path,
        "before_csv_path": before_csv_path,
        "after_path": after_path,
        "results_path": results_path,
        "patch_path": patch_path,
        "staged_dir": staged_dir,
        "before": before,
        "after": after,
        "results": results,
        "reported_before": before_summary,
        "reported_after": reported_after,
        "derived_before": derived_before,
        "derived_after": derived_after,
        "source_hashes": dict(source_hashes),
        "staged_hashes": dict(staged_hashes),
        "source_paths": source_paths,
        "manuscript_graph": manuscript_graph,
        "consistency_errors": consistency_errors,
    }


def canonical_validation_row(row: Mapping[str, Any]) -> dict[str, Any]:
    if (
        isinstance(row["entry"], bool)
        or not isinstance(row["entry"], int)
        or not isinstance(row["field"], str)
    ):
        raise InputValidationError(
            "Task 2 JSON check entry must be an integer and field must be a string"
        )
    for key in ("field_match", "qualifying_dated_archive", "passed"):
        if not isinstance(row[key], bool):
            raise InputValidationError(f"Task 2 JSON check {key} must be Boolean")
    return {
        "entry": row["entry"],
        "field": row["field"],
        "manuscript_value": normalize_scalar(row.get("manuscript_value")),
        "archive_value": normalize_scalar(row.get("archive_value")),
        "normalized_manuscript": normalize_scalar(row.get("normalized_manuscript")),
        "normalized_archive": normalize_scalar(row.get("normalized_archive")),
        "field_match": bool(row.get("field_match")),
        "qualifying_dated_archive": bool(row.get("qualifying_dated_archive")),
        "passed": bool(row.get("passed")),
        "reason": normalize_scalar(row.get("reason")),
        "archive_provider": normalize_scalar(row.get("archive_provider")),
        "capture_timestamp": normalize_scalar(row.get("capture_timestamp")),
        "stable_locator": normalize_scalar(row.get("stable_locator")),
        "sha256": normalize_scalar(row.get("sha256")),
    }


def canonical_csv_validation_row(
    row: Mapping[str, str],
    row_number: int,
) -> dict[str, Any]:
    try:
        entry = int(row["entry"])
    except (TypeError, ValueError) as exc:
        raise InputValidationError(
            f"Task 2 CSV row {row_number} has invalid entry"
        ) from exc
    return {
        "entry": entry,
        "field": row["field"],
        "manuscript_value": row["manuscript_value"],
        "archive_value": row["archive_value"],
        "normalized_manuscript": row["normalized_manuscript"],
        "normalized_archive": row["normalized_archive"],
        "field_match": parse_csv_bool(
            row["field_match"], f"Task 2 CSV row {row_number}.field_match"
        ),
        "qualifying_dated_archive": parse_csv_bool(
            row["qualifying_dated_archive"],
            f"Task 2 CSV row {row_number}.qualifying_dated_archive",
        ),
        "passed": parse_csv_bool(
            row["passed"], f"Task 2 CSV row {row_number}.passed"
        ),
        "reason": row["reason"],
        "archive_provider": row["archive_provider"],
        "capture_timestamp": row["capture_timestamp"],
        "stable_locator": row["stable_locator"],
        "sha256": row["sha256"],
    }


def load_wowii_inputs(task_dir: Path) -> dict[str, Any]:
    archive_dir = task_dir / "wowii_archive"
    metadata_path = archive_dir / "archive_metadata.json"
    validation_path = archive_dir / "entry_validation.json"
    csv_path = archive_dir / "entry_validation.csv"
    citation_bib_path = archive_dir / "stable_citation.bib"
    citation_txt_path = archive_dir / "stable_citation.txt"
    citation_patch_path = archive_dir / "wowii_citation.patch"
    removal_patch_path = archive_dir / "claim_removal.patch"
    results_path = task_dir / "results.json"

    metadata = require_mapping(read_json(metadata_path, "Task 2 archive metadata"), "Task 2 archive metadata")
    validation = require_mapping(read_json(validation_path, "Task 2 validation"), "Task 2 validation")
    results = require_mapping(read_json(results_path, "Task 2 results"), "Task 2 results")
    require_schema(metadata, "wowii.archive_metadata.v1", "Task 2 archive metadata")
    require_schema(validation, "wowii.entry_validation.v1", "Task 2 validation")
    require_schema(results, "wowii.archive_task_results.v1", "Task 2 results")
    require_keys(
        validation,
        ("checks", "checks_passed", "checks_total", "all_passed", "status"),
        "Task 2 validation",
    )
    checks_raw = require_list(validation["checks"], "Task 2 validation checks")
    checks: list[dict[str, Any]] = []
    required_check_keys = {
        "entry",
        "field",
        "manuscript_value",
        "archive_value",
        "normalized_manuscript",
        "normalized_archive",
        "field_match",
        "qualifying_dated_archive",
        "passed",
        "reason",
        "archive_provider",
        "capture_timestamp",
        "stable_locator",
        "sha256",
    }
    for index, raw in enumerate(checks_raw):
        item = require_mapping(raw, f"Task 2 check {index}")
        require_keys(item, required_check_keys, f"Task 2 check {index}")
        checks.append(canonical_validation_row(item))

    expected_pairs = {
        (entry, field) for entry in EXPECTED_ENTRIES for field in EXPECTED_FIELDS
    }
    observed_pairs = {(item["entry"], item["field"]) for item in checks}
    if observed_pairs != expected_pairs or len(checks) != len(expected_pairs):
        raise InputValidationError(
            "Task 2 validation must contain exactly number, hypothesis, and "
            "formula for Entries 140 and 141"
        )

    if not csv_path.is_file():
        raise InputValidationError("Task 2 validation CSV is missing")
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = list(reader.fieldnames or [])
        missing_columns = sorted(required_check_keys - set(columns))
        if missing_columns:
            raise InputValidationError(
                "Task 2 validation CSV is missing columns: "
                + ", ".join(missing_columns)
            )
        csv_rows = [
            canonical_csv_validation_row(row, index)
            for index, row in enumerate(reader, start=2)
        ]

    consistency_errors: list[str] = []
    compare_metric(
        consistency_errors,
        len(csv_rows),
        len(checks),
        "Task 2 CSV/JSON validation row count",
    )
    json_by_pair = {(row["entry"], row["field"]): row for row in checks}
    for row in csv_rows:
        pair = (row["entry"], row["field"])
        compare_metric(
            consistency_errors,
            row,
            json_by_pair.get(pair),
            f"Task 2 CSV/JSON row {pair}",
        )

    checks_passed = sum(row["passed"] for row in checks)
    checks_total = len(checks)
    compare_metric(
        consistency_errors,
        validation.get("checks_passed"),
        checks_passed,
        "Task 2 validation checks_passed",
    )
    compare_metric(
        consistency_errors,
        validation.get("checks_total"),
        checks_total,
        "Task 2 validation checks_total",
    )
    compare_metric(
        consistency_errors,
        validation.get("all_passed"),
        checks_passed == checks_total,
        "Task 2 validation all_passed",
    )
    compare_metric(
        consistency_errors,
        results.get("checks_passed"),
        checks_passed,
        "Task 2 results checks_passed",
    )
    compare_metric(
        consistency_errors,
        results.get("checks_total"),
        checks_total,
        "Task 2 results checks_total",
    )
    expected_success = checks_passed == checks_total == 6
    compare_metric(
        consistency_errors,
        validation.get("status"),
        "success" if expected_success else "failed",
        "Task 2 validation status",
    )
    compare_metric(
        consistency_errors,
        results.get("success"),
        expected_success,
        "Task 2 results success",
    )
    compare_metric(
        consistency_errors,
        results.get("status"),
        "success" if expected_success else "failed",
        "Task 2 results status",
    )
    if results.get("no_live_page_used") is not True:
        consistency_errors.append("Task 2 results do not prohibit live-page evidence")
    if metadata.get("no_live_page_used") is not True:
        consistency_errors.append("Task 2 metadata do not prohibit live-page evidence")

    required_files = (
        citation_bib_path,
        citation_txt_path,
        citation_patch_path,
        removal_patch_path,
    )
    for path in required_files:
        if not path.is_file():
            raise InputValidationError(f"Task 2 artifact is missing: {path.name}")

    checks.sort(
        key=lambda row: (
            EXPECTED_ENTRIES.index(row["entry"]),
            EXPECTED_FIELDS.index(row["field"]),
        )
    )
    return {
        "task_dir": task_dir,
        "archive_dir": archive_dir,
        "metadata_path": metadata_path,
        "validation_path": validation_path,
        "csv_path": csv_path,
        "citation_bib_path": citation_bib_path,
        "citation_txt_path": citation_txt_path,
        "citation_patch_path": citation_patch_path,
        "removal_patch_path": removal_patch_path,
        "results_path": results_path,
        "metadata": metadata,
        "validation": validation,
        "results": results,
        "checks": checks,
        "checks_passed": checks_passed,
        "checks_total": checks_total,
        "citation_bib": citation_bib_path.read_text(encoding="utf-8"),
        "citation_txt": citation_txt_path.read_text(encoding="utf-8"),
        "citation_patch": citation_patch_path.read_text(encoding="utf-8"),
        "removal_patch": removal_patch_path.read_text(encoding="utf-8"),
        "consistency_errors": consistency_errors,
    }


STATUS_TOKEN = (
    r"formally[ _-]+verified|kernel[ _-]+checked|"
    r"not[ _-]+independently[ _-]+verified|not[ _-]+verified|"
    r"not[ _-]+audited|unaudited|unverified|unchecked|verified|"
    r"audited|certified|validated|pending|unknown"
)
STATUS_KEY = (
    r"formalization[_ -]?status|formalisation[_ -]?status|"
    r"verification[_ -]?status|formal[_ -]?proof[_ -]?status|"
    r"proof[_ -]?verification[_ -]?status|audit[_ -]?status"
)


def normalize_status(raw: str) -> str:
    value = re.sub(r"[_-]+", " ", raw.strip().lower())
    value = re.sub(r"\s+", " ", value)
    if value in {
        "unaudited",
        "unverified",
        "unchecked",
        "not verified",
        "not audited",
        "not independently verified",
        "pending",
        "unknown",
    }:
        return "unaudited"
    if value in {
        "verified",
        "audited",
        "certified",
        "validated",
        "formally verified",
        "kernel checked",
    }:
        return "verified"
    return "ambiguous"


def line_number(text: str, offset: int) -> int:
    return text.count("\n", 0, max(0, offset)) + 1


def status_scan(
    root: Path,
    source_paths: list[str],
    manuscript_graph: set[str],
    support_sufficient: bool,
) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    patterns = [
        (
            "narrative_status",
            re.compile(
                rf"(?is)\blocal[ \t]+verification[ \t]+status[^\n:]{{0,120}}:"
                rf"[ \t]*(?:\r?\n[ \t]*)?(?P<quote>[`\"']?)"
                rf"(?P<status>{STATUS_TOKEN})(?P=quote)"
            ),
            "status",
            None,
        ),
        (
            "explicit_status_field",
            re.compile(
                rf"(?im)(?P<keyquote>[\"']?)(?:{STATUS_KEY})(?P=keyquote)"
                rf"[ \t]*[:=][ \t]*(?P<quote>[`\"']?)"
                rf"(?P<status>{STATUS_TOKEN})(?P=quote)"
            ),
            "status",
            None,
        ),
        (
            "explicit_status_line",
            re.compile(
                rf"(?im)^[ \t]*[-*][ \t]+(?:formalization[ \t]+|"
                rf"verification[ \t]+)?status[ \t]*:[ \t]*"
                rf"(?P<quote>[`\"']?)(?P<status>{STATUS_TOKEN})"
                rf"(?P=quote)[ \t]*[,.;]?[ \t]*$"
            ),
            "status",
            None,
        ),
        (
            "verified_declaration_label",
            re.compile(
                r"(?im)^[ \t]*(?:#{1,6}[ \t]+)?"
                r"(?P<status>verified)(?:[ \t]+lean)?[ \t]+declarations"
                r"[ \t]*:?[ \t]*$"
            ),
            "status",
            None,
        ),
        (
            "reported_declaration_label",
            re.compile(
                r"(?im)^[ \t]*(?:#{1,6}[ \t]+)?"
                r"reported(?:[ \t]+lean)?[ \t]+declarations[ \t]*"
                r"\([ \t]*(?P<status>unaudited)[ \t]*\)[ \t]*:?[ \t]*$"
            ),
            "status",
            None,
        ),
        (
            "formal_evidence_label",
            re.compile(r"(?i)\bprimary[ \t]+formal[ \t]+evidence\b"),
            None,
            "verified",
        ),
        (
            "unaudited_source_record",
            re.compile(
                r"(?i)\bprimary[ \t]+(?P<status>unaudited)[ \t]+"
                r"supplementary[ \t]+source[ \t]+record\b"
            ),
            "status",
            None,
        ),
        (
            "prose_status",
            re.compile(
                r"(?i)\b(?:companion[ \t]+lean[ \t]+sources?|"
                r"lean[ \t]+(?:sources?|material|artifact|package)|"
                r"formalization|formalisation|formal[ \t]+"
                r"(?:proof|artifact|package))[^\n.!?]{0,140}?"
                r"\b(?P<status>unaudited)\b"
            ),
            "status",
            None,
        ),
        (
            "negated_verification_claim",
            re.compile(
                r"(?is)\bdoes[ \t\r\n]+not[ \t\r\n]+claim[ \t\r\n]+"
                r"(?:an?[ \t\r\n]+)?(?:reproducible[ \t\r\n]+)?"
                r"(?:kernel[ -]?check|formal[ \t\r\n]+verification)"
                r"(?:[ \t\r\n]+or[ \t\r\n]+formal[ \t\r\n]+verification)?"
            ),
            None,
            "unaudited",
        ),
    ]
    for relative in source_paths:
        path = root / relative
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise InputValidationError(f"cannot scan {relative}: {exc}") from exc
        occupied: list[tuple[int, int]] = []
        for assertion_type, pattern, status_group, fixed_status in patterns:
            for match in pattern.finditer(text):
                start, end = match.span()
                if any(start < used_end and end > used_start for used_start, used_end in occupied):
                    continue
                raw_status = (
                    match.group(status_group) if status_group is not None else fixed_status
                )
                if raw_status is None:
                    continue
                normalized = normalize_status(raw_status)
                records.append(
                    {
                        "file": relative,
                        "line": line_number(text, start),
                        "assertion_type": assertion_type,
                        "raw_status": raw_status,
                        "normalized_status": normalized,
                        "is_manuscript_control": relative in manuscript_graph,
                        "excerpt": re.sub(r"\s+", " ", match.group(0)).strip()[:240],
                    }
                )
                occupied.append((start, end))

    control = [
        item
        for item in records
        if item["is_manuscript_control"]
        and item["normalized_status"] in {"verified", "unaudited"}
    ]
    control_statuses = sorted({item["normalized_status"] for item in control})
    control_is_unaudited = bool(control) and control_statuses == ["unaudited"]
    status_counts = Counter(item["normalized_status"] for item in records)
    conflicts = (
        sum(item["normalized_status"] == "verified" for item in records)
        if control_is_unaudited
        else len(records)
    )
    unsupported = sum(
        item["normalized_status"] == "verified" and not support_sufficient
        for item in records
    )
    surviving = sorted(
        {
            item["normalized_status"]
            for item in records
            if item["normalized_status"] in {"verified", "unaudited"}
        }
    )
    supplementary_status = (
        "unaudited"
        if surviving == ["unaudited"] and control_is_unaudited
        else "conflicting_or_unknown"
    )
    return {
        "formalization_status_assertion_count": len(records),
        "formalization_status_conflicts": conflicts,
        "unsupported_verified_claims": unsupported,
        "normalized_status_counts": dict(sorted(status_counts.items())),
        "manuscript_control_is_unaudited": control_is_unaudited,
        "every_surviving_status_is_unaudited": surviving == ["unaudited"],
        "supplementary_status": supplementary_status,
        "records": records,
    }


def copy_source_files(
    source_root: Path,
    destination_root: Path,
    source_paths: Iterable[str],
) -> None:
    for relative in source_paths:
        source = source_root / relative
        destination = destination_root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)


def patch_targets_source(patch_text: str, allowed_paths: set[str]) -> bool:
    targets = re.findall(r"(?m)^\+\+\+\s+(?:b/)?([^\t\n ]+)", patch_text)
    for raw in targets:
        if raw == "/dev/null":
            continue
        candidate = raw[2:] if raw.startswith("b/") else raw
        if candidate in allowed_paths:
            return True
    return False


def apply_patch(
    root: Path,
    patch_path: Path,
    label: str,
) -> None:
    patch_binary = shutil.which("patch")
    if patch_binary is None:
        raise InputValidationError("the standard 'patch' executable is unavailable")
    completed = subprocess.run(
        [
            patch_binary,
            "--batch",
            "--forward",
            "--fuzz=0",
            "--strip=1",
            "--input",
            str(patch_path),
        ],
        cwd=str(root),
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    if completed.returncode != 0:
        detail = (completed.stderr.strip() or completed.stdout.strip())[-4000:]
        raise InputValidationError(f"{label} failed to apply: {detail}")


def verify_hash_map(
    root: Path,
    expected: Mapping[str, str],
    label: str,
) -> None:
    for relative, expected_hash in expected.items():
        path = root / relative
        if not path.is_file():
            raise InputValidationError(f"{label} is missing {relative}")
        actual = sha256_file(path)
        if actual != expected_hash:
            raise InputValidationError(
                f"{label} hash mismatch for {relative}: {actual} != {expected_hash}"
            )


def bib_entry_span(text: str, key: str) -> tuple[int, int] | None:
    match = re.search(rf"@\w+\s*\{{\s*{re.escape(key)}\s*,", text, re.I)
    if not match:
        return None
    opening = text.find("{", match.start())
    depth = 0
    in_quote = False
    escaped = False
    for position in range(opening, len(text)):
        character = text[position]
        if escaped:
            escaped = False
            continue
        if character == "\\":
            escaped = True
            continue
        if character == '"':
            in_quote = not in_quote
            continue
        if in_quote:
            continue
        if character == "{":
            depth += 1
        elif character == "}":
            depth -= 1
            if depth == 0:
                end = position + 1
                while end < len(text) and text[end] in "\r\n":
                    end += 1
                return match.start(), end
    return None


def conservative_history_text(relative: str, text: str) -> str:
    updated = text
    if relative == "writing/lean/natural_language_proof.md":
        updated = updated.replace(
            "## Corollary: WOWII Conjecture 141",
            "## Corollary: half-girth form",
        )
        updated = updated.replace(
            "which is exactly the cyclic-domain ceiling form of Written on the Wall II\n"
            "Conjecture 141.",
            "which is the cyclic-domain ceiling form of the half-girth inequality.",
        )
    elif relative == "writing/paper/contribution_information.md":
        updated = re.sub(
            r"(?m)^Merged status:.*WOWII.*$",
            (
                "Merged status: the previous standalone half-girth manuscript has "
                "been absorbed into this stronger local-girth manuscript. Its "
                "retained contributions are the half-girth formulation, the "
                "ceiling-form explanation, the cyclic-domain versus Lean-convention "
                "distinction, and the small-girth/large-cycle examples. The "
                "standalone half-girth paper should not be submitted separately."
            ),
            updated,
            count=1,
        )
    elif relative == "writing/paper/main.tex":
        updated = re.sub(
            r"As consequences, the theorem implies the local-star and half-girth "
            r"inequalities listed as Written on the Wall II Conjectures 140 and 141 "
            r"on the dated version of that online catalog cited here\.",
            (
                "As consequences, the theorem implies the local-star and "
                "half-girth inequalities stated below."
            ),
            updated,
            count=1,
        )
    elif relative == "writing/paper/references.bib":
        span = bib_entry_span(updated, "delavina2018wowii")
        if span is not None:
            updated = updated[: span[0]] + updated[span[1] :]
    elif relative == "writing/paper/reproducibility_statement.md":
        updated = re.sub(
            r"(?m)^The earlier standalone WOWII 141 artifact.*$",
            (
                "The earlier standalone half-girth artifact is retained only as "
                "internal development history. The submission should cite the "
                "local-girth package above as the primary unaudited supplementary "
                "source record, because its main theorem directly implies the "
                "half-girth corollary."
            ),
            updated,
            count=1,
        )
    elif relative == "writing/paper/sections/corollaries.tex":
        updated = updated.replace(
            r"\section{Consequences for Written on the Wall II}",
            r"\section{Local-Star and Half-Girth Consequences}",
        )
        updated = re.sub(
            r"The labels in this section refer to Entries 140 and 141.*?"
            r"mutable site\.\s*\n\s*\n",
            (
                "The conclusions in this section are retained as mathematical "
                "consequences without numbered historical attribution because no "
                "qualifying dated archive was available.\n\n"
            ),
            updated,
            count=1,
            flags=re.I | re.S,
        )
        updated = re.sub(
            r"\[Star form;\s*WOWII Conjecture 140\]",
            "[Star form]",
            updated,
            count=1,
            flags=re.I,
        )
        updated = re.sub(
            r"\[Ceiling girth form;\s*WOWII Conjecture 141\]",
            "[Ceiling girth form]",
            updated,
            count=1,
            flags=re.I,
        )
        updated = re.sub(
            r"\\begin\{remark\}\[Original wording and domain\].*?"
            r"\\end\{remark\}\s*",
            "",
            updated,
            count=1,
            flags=re.I | re.S,
        )
        updated = re.sub(
            r"Nor do we\s+associate it with a separately numbered WOWII statement:.*?"
            r"list used here\.",
            (
                "No external numbered attribution is assigned to this forest "
                "inequality."
            ),
            updated,
            count=1,
            flags=re.I | re.S,
        )
    elif relative == "writing/paper/sections/formalization.tex":
        updated = re.sub(
            r"This convention-dependent all-connected\s+extension is supplementary "
            r"and is not part of the historical transcription of\s+WOWII 141\. "
            r"The described package scope also excludes the related-work\s+"
            r"comparisons, \\cref\{prop:optimality\}, and claims about the source "
            r"or status of\s+the WOWII entries\.",
            lambda _match: (
                "This convention-dependent all-connected\n"
                "extension is supplementary and is not part of the external "
                "historical interpretation of the half-girth inequality. The "
                "described package scope also excludes the related-work\n"
                "comparisons, \\cref{prop:optimality}, and claims about external "
                "historical sources."
            ),
            updated,
            count=1,
            flags=re.I,
        )
    elif relative == "writing/paper/sections/introduction.tex":
        updated = re.sub(
            r"work relates this invariant to order, density, radius, independence, "
            r"and\s+forbidden cliques "
            r"\\citep\{erdosSaksSos1986,foxLohSudakov2008\}\. Written on the\s+"
            r"Wall II, a catalog of conjectures generated by Graffiti\.pc, records "
            r"further\s+proposed relations involving local independence and girth\s+"
            r"\\citep\{delavina2005graffiti,delavina2018wowii\}\.",
            lambda _match: (
                "work relates this invariant to order, density, radius, "
                "independence, and\nforbidden cliques "
                "\\citep{erdosSaksSos1986,foxLohSudakov2008}. The "
                "local-independence and girth parameters considered below lead "
                "to two immediate mathematical consequences of the main bound."
            ),
            updated,
            count=1,
            flags=re.I,
        )
        updated = re.sub(
            r"The historical source used here is the version of the online "
            r"Written on the\s+Wall II list.*?broader historical antecedent "
            r"remains\s+possible\.",
            (
                "The star and half-girth inequalities below are treated only as "
                "mathematical corollaries. No numbered historical attribution is "
                "made because no qualifying dated archive was available to verify "
                "an external catalog transcription."
            ),
            updated,
            count=1,
            flags=re.I | re.S,
        )
    elif relative == "writing/paper/sections/related_work.tex":
        updated = re.sub(
            r"At the level of the dated transcriptions, the relation to the "
            r"Written on the\s+Wall II entries is precise\..*?"
            r"one local\s+WOWII-style template\.",
            lambda _match: (
                "The star consequence is the induced-star part of the theorem, "
                "and the half-girth consequence is weaker than the main bound by "
                "the elementary inequality "
                "\\(\\max\\{1,g-3\\}\\ge \\lceil g/2\\rceil-1\\). These "
                "mathematical comparisons do not require a numbered historical "
                "attribution."
            ),
            updated,
            count=1,
            flags=re.I | re.S,
        )
        updated = re.sub(
            r"\\hline\s+dated WOWII Entry 140.*?"
            r"connected cyclic graphs\s+\\\\\s*",
            "",
            updated,
            count=1,
            flags=re.I | re.S,
        )
    elif relative == "writing/paper/sections/sharpness.tex":
        updated = re.sub(
            r"They also clarify the difference between the present theorem and "
            r"the weaker\s+WOWII 141 corollary\..*?"
            r"half-girth statement leaves unused\.",
            (
                "They also clarify the difference between the present theorem "
                "and the weaker half-girth corollary. On complete graphs and "
                "complete bipartite graphs the two bounds are tight for the same "
                "star obstruction, while cycles show that the stronger "
                "local-girth theorem captures an additive obstruction left "
                "unused by the half-girth statement."
            ),
            updated,
            count=1,
            flags=re.I | re.S,
        )
        updated = updated.replace(
            "the other parameters appearing in nearby Written on the Wall II conjectures.",
            "the other parameters appearing in related local graph conjectures.",
        )

    updated = updated.replace(
        r"\citep{delavina2005graffiti,delavina2018wowii}",
        r"\citep{delavina2005graffiti}",
    )
    updated = updated.replace(r"\citep{delavina2018wowii}", "")
    updated = updated.replace(r"\cite{delavina2018wowii}", "")
    return updated


def apply_conservative_history_edits(
    root: Path,
    source_paths: list[str],
) -> list[str]:
    changed: list[str] = []
    for relative in source_paths:
        if not (
            relative.startswith("writing/paper/")
            or relative == "writing/lean/natural_language_proof.md"
        ):
            continue
        path = root / relative
        try:
            original = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        updated = conservative_history_text(relative, original)
        if updated != original:
            path.write_text(updated, encoding="utf-8", newline="")
            changed.append(relative)
    return sorted(changed)


def source_patch(
    original_root: Path,
    final_root: Path,
    source_paths: Iterable[str],
) -> tuple[str, list[str]]:
    chunks: list[str] = []
    changed: list[str] = []
    for relative in sorted(source_paths):
        original_path = original_root / relative
        final_path = final_root / relative
        original = original_path.read_text(encoding="utf-8")
        final = final_path.read_text(encoding="utf-8")
        if original == final:
            continue
        changed.append(relative)
        chunks.extend(
            difflib.unified_diff(
                original.splitlines(keepends=True),
                final.splitlines(keepends=True),
                fromfile=f"a/{relative}",
                tofile=f"b/{relative}",
                n=3,
            )
        )
    return "".join(chunks), changed


def roots_equal(
    left: Path,
    right: Path,
    source_paths: Iterable[str],
) -> bool:
    return all(
        (left / relative).read_bytes() == (right / relative).read_bytes()
        for relative in source_paths
    )


def parse_timestamp(value: str) -> datetime:
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def stable_archive_locator(locator: str, provider: str) -> bool:
    try:
        parsed = urlparse(locator)
    except ValueError:
        return False
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False
    host = (parsed.hostname or "").lower()
    if provider == "Internet Archive":
        return host == "web.archive.org" and "/web/" in parsed.path
    if provider == "Common Crawl":
        return host == "data.commoncrawl.org"
    return False


def validate_archive_integrity(wowii: Mapping[str, Any]) -> dict[str, Any]:
    metadata = require_mapping(wowii["metadata"], "Task 2 archive metadata")
    archive_dir = Path(wowii["archive_dir"])
    result = {
        "no_live_page_used": metadata.get("no_live_page_used") is True,
        "verified_capture_count": 0,
        "verified_capture_sha256": [],
        "entry_integrity": {str(entry): False for entry in EXPECTED_ENTRIES},
        "entries_with_integrity": [],
        "errors": [],
    }
    errors: list[str] = result["errors"]
    if metadata.get("status") != "success":
        errors.append(
            f"archive metadata status is {metadata.get('status')!r}, not 'success'"
        )
        return result
    if metadata.get("no_live_page_used") is not True:
        errors.append("archive metadata permits live-page evidence")

    captures_raw = metadata.get("captures")
    if not isinstance(captures_raw, list) or not captures_raw:
        errors.append("archive metadata contains no preserved captures")
        return result
    cited_access = metadata.get("cited_access_date")
    try:
        access_date = date.fromisoformat(str(cited_access))
        cutoff = datetime.combine(access_date, time.max, tzinfo=timezone.utc)
    except ValueError:
        errors.append(f"invalid cited access date: {cited_access!r}")
        cutoff = None

    verified: dict[str, dict[str, Any]] = {}
    for index, raw_capture in enumerate(captures_raw):
        if not isinstance(raw_capture, dict):
            errors.append(f"capture {index} is not an object")
            continue
        required = (
            "local_snapshot_path",
            "sha256",
            "stable_locator",
            "archive_provider",
            "capture_timestamp",
            "supports_entries",
        )
        missing = [key for key in required if key not in raw_capture]
        if missing:
            errors.append(f"capture {index} is missing {', '.join(missing)}")
            continue
        relative = safe_relative_path(
            str(raw_capture["local_snapshot_path"]),
            f"Task 2 capture {index}",
        )
        path = archive_dir / relative.as_posix()
        expected_hash = str(raw_capture["sha256"])
        if not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
            errors.append(f"capture {index} has an invalid SHA-256")
            continue
        if not path.is_file():
            errors.append(f"capture {index} snapshot is missing: {relative}")
            continue
        actual_hash = sha256_file(path)
        if actual_hash != expected_hash:
            errors.append(
                f"capture {index} SHA-256 mismatch: {actual_hash} != {expected_hash}"
            )
            continue
        provider = str(raw_capture["archive_provider"])
        locator = str(raw_capture["stable_locator"])
        if not stable_archive_locator(locator, provider):
            errors.append(f"capture {index} has a non-archival stable locator")
            continue
        try:
            captured_at = parse_timestamp(str(raw_capture["capture_timestamp"]))
        except (TypeError, ValueError) as exc:
            errors.append(f"capture {index} has an invalid timestamp: {exc}")
            continue
        if cutoff is not None and captured_at > cutoff:
            errors.append(f"capture {index} is later than the cited access date")
            continue
        verified[expected_hash] = raw_capture

    result["verified_capture_count"] = len(verified)
    result["verified_capture_sha256"] = sorted(verified)
    entry_sources = metadata.get("entry_sources", {})
    if not isinstance(entry_sources, dict):
        errors.append("archive metadata entry_sources is not an object")
        entry_sources = {}
    checks = wowii["checks"]
    for entry in EXPECTED_ENTRIES:
        source = entry_sources.get(str(entry))
        source_hash = source.get("sha256") if isinstance(source, dict) else None
        entry_checks = [row for row in checks if row["entry"] == entry]
        check_hashes = {row["sha256"] for row in entry_checks if row["sha256"]}
        integrity = (
            isinstance(source_hash, str)
            and source_hash in verified
            and check_hashes == {source_hash}
            and all(row["qualifying_dated_archive"] for row in entry_checks)
        )
        result["entry_integrity"][str(entry)] = integrity
        if integrity:
            result["entries_with_integrity"].append(entry)
    return result


def combined_source_text(root: Path, source_paths: Iterable[str]) -> str:
    parts: list[str] = []
    for relative in source_paths:
        path = root / relative
        try:
            parts.append(path.read_text(encoding="utf-8"))
        except UnicodeDecodeError:
            continue
    return "\n".join(parts)


def citation_coverage(
    wowii: Mapping[str, Any],
    archive_integrity: Mapping[str, Any],
    final_source_text: str,
) -> dict[str, Any]:
    citation_text = str(wowii["citation_bib"]) + "\n" + str(wowii["citation_txt"])
    placeholder = bool(
        re.search(
            r"(?i)no archival citation generated|no qualifying dated archive",
            citation_text,
        )
    )
    details: dict[str, Any] = {}
    covered_entries: list[int] = []
    for entry in EXPECTED_ENTRIES:
        rows = [row for row in wowii["checks"] if row["entry"] == entry]
        locators = sorted({row["stable_locator"] for row in rows if row["stable_locator"]})
        hashes = sorted({row["sha256"] for row in rows if row["sha256"]})
        checks_passed = len(rows) == 3 and all(row["passed"] for row in rows)
        citation_has = (
            not placeholder
            and bool(locators)
            and bool(hashes)
            and all(locator in citation_text for locator in locators)
            and all(digest in citation_text for digest in hashes)
        )
        final_has = (
            bool(locators)
            and bool(hashes)
            and all(locator in final_source_text for locator in locators)
            and all(digest in final_source_text for digest in hashes)
        )
        integrity = bool(archive_integrity["entry_integrity"].get(str(entry)))
        covered = checks_passed and integrity and citation_has and final_has
        details[str(entry)] = {
            "checks_passed": checks_passed,
            "archive_integrity": integrity,
            "citation_files_contain_locator_and_digest": citation_has,
            "isolated_source_contains_locator_and_digest": final_has,
            "covered": covered,
        }
        if covered:
            covered_entries.append(entry)
    return {
        "entries_total": len(EXPECTED_ENTRIES),
        "entries_covered": covered_entries,
        "coverage": len(covered_entries) / len(EXPECTED_ENTRIES),
        "placeholder_citation_detected": placeholder,
        "details": details,
    }


def historical_claim_findings(
    root: Path,
    source_paths: Iterable[str],
) -> dict[str, list[dict[str, Any]]]:
    references: list[dict[str, Any]] = []
    resolutions: list[dict[str, Any]] = []
    historical_pattern = re.compile(
        r"\bWritten\s+on\s+the\s+Wall\s+II\b|\bWOWII\b|"
        r"\bdelavina2018wowii\b"
    )
    resolution_pattern = re.compile(
        r"(?i)\b(?:resolved|resolution|settled|proved by|disproved)\b"
    )
    for relative in source_paths:
        if not (
            relative.startswith("writing/paper/")
            or relative == "writing/lean/natural_language_proof.md"
        ):
            continue
        path = root / relative
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for match in historical_pattern.finditer(text):
            line_start = text.rfind("\n", 0, match.start()) + 1
            line_end = text.find("\n", match.end())
            if line_end < 0:
                line_end = len(text)
            excerpt = text[line_start:line_end].strip()
            if excerpt.lower().startswith("project:"):
                continue
            record = {
                "file": relative,
                "line": line_number(text, match.start()),
                "excerpt": excerpt[:300],
            }
            references.append(record)
            context_start = max(0, match.start() - 180)
            context_end = min(len(text), match.end() + 180)
            context = re.sub(r"\s+", " ", text[context_start:context_end])
            if resolution_pattern.search(context) and not re.search(
                r"(?i)\b(?:no claim|make no claim|do not assert|not claim)\b",
                context,
            ):
                resolutions.append(record)
    return {
        "precise_historical_references": references,
        "resolution_claims": resolutions,
    }


def latex_escape(value: Any) -> str:
    mapping = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return "".join(mapping.get(character, character) for character in str(value))


def write_csv(path: Path, fieldnames: list[str], rows: list[Mapping[str, Any]]) -> None:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    atomic_write_text(path, output.getvalue())


def provenance_rows(
    before: Mapping[str, Any],
    after: Mapping[str, Any],
) -> list[dict[str, Any]]:
    definitions = [
        ("Documents scanned", "documents_scanned"),
        ("Provenance-bearing documents", "provenance_bearing_documents"),
        ("Audited assertions", "assertion_count"),
        ("Formalization-status assertions", "formalization_status_assertion_count"),
        ("Status conflicts", "formalization_status_conflicts"),
        ("Unsupported verified claims", "unsupported_verified_claims"),
        ("Ambiguous matches", "ambiguous_match_count"),
    ]
    rows: list[dict[str, Any]] = []
    for label, key in definitions:
        before_value = require_int(before, key, "Task 1 before summary")
        after_value = require_int(after, key, "Task 1 after summary")
        rows.append(
            {
                "metric": label,
                "evidence_class": "Audited repository metadata",
                "before": before_value,
                "after": after_value,
                "change": after_value - before_value,
                "machine_source": "Task 1 provenance reports",
            }
        )
    return rows


def render_provenance_tex(rows: list[Mapping[str, Any]]) -> str:
    body = []
    for row in rows:
        change = int(row["change"])
        body.append(
            f"{latex_escape(row['metric'])} & "
            f"{latex_escape(row['evidence_class'])} & "
            f"{row['before']} & {row['after']} & {change:+d} \\\\\n"
        )
    return (
        "\\begin{table}[tb]\n"
        "\\centering\n"
        "\\caption{Formalization-provenance audit before and after remediation.}\n"
        "\\label{tab:provenance-remediation}\n"
        "\\small\n"
        "\\begin{tabular}{llrrr}\n"
        "\\toprule\n"
        "Measure & Evidence class & Before & After & Change \\\\\n"
        "\\midrule\n"
        + "".join(body)
        + "\\bottomrule\n"
        "\\end{tabular}\n"
        "\\end{table}\n"
    )


def wowii_rows(
    checks: list[Mapping[str, Any]],
    checks_passed: int,
    checks_total: int,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for check in checks:
        row = dict(check)
        row["evidence_class"] = "Externally archived historical evidence"
        row["validation_checks_passed"] = checks_passed
        row["validation_checks_total"] = checks_total
        rows.append(row)
    return rows


def render_wowii_tex(
    rows: list[Mapping[str, Any]],
    checks_passed: int,
    checks_total: int,
) -> str:
    body = []
    for row in rows:
        body.append(
            f"{row['entry']} & {latex_escape(str(row['field']).title())} & "
            f"{'yes' if row['field_match'] else 'no'} & "
            f"{'yes' if row['qualifying_dated_archive'] else 'no'} & "
            f"{'pass' if row['passed'] else 'fail'} \\\\\n"
        )
    return (
        "\\begin{table}[tb]\n"
        "\\centering\n"
        f"\\caption{{Field-level validation against externally archived "
        f"historical evidence ({checks_passed} of {checks_total} checks passed).}}\n"
        "\\label{tab:wowii-archive-validation}\n"
        "\\small\n"
        "\\begin{tabular}{rllll}\n"
        "\\toprule\n"
        "Entry & Field & Field match & Dated archive & Result \\\\\n"
        "\\midrule\n"
        + "".join(body)
        + "\\bottomrule\n"
        "\\end{tabular}\n"
        "\\end{table}\n"
    )


def self_review_candidates(project_root: Path) -> list[Path]:
    candidates = [
        SCRIPT_DIR / "post_remediation_self_review.json",
        SCRIPT_DIR / "ara_post_remediation_self_review.json",
        SUMMARY_DIR / "post_remediation_self_review.json",
        project_root / "writing" / "revisions" / "post_remediation_self_review.json",
        project_root / "writing" / "revisions" / "remediation_self_review.json",
    ]
    return [path for path in candidates if path.is_file()]


def numeric_score_candidates(value: Any, path: tuple[str, ...] = ()) -> list[tuple[tuple[str, ...], float]]:
    found: list[tuple[tuple[str, ...], float]] = []
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = (*path, str(key))
            normalized = re.sub(r"[^a-z0-9]+", "_", str(key).lower()).strip("_")
            if (
                normalized in {"overall", "overall_score", "overall_rating"}
                and isinstance(child, (int, float))
                and not isinstance(child, bool)
            ):
                found.append((child_path, float(child)))
            found.extend(numeric_score_candidates(child, child_path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(numeric_score_candidates(child, (*path, str(index))))
    return found


def load_self_review(project_root: Path) -> dict[str, Any]:
    candidates = self_review_candidates(project_root)
    if not candidates:
        return {
            "schema_version": "remediation.self_review_gate.v1",
            "status": "pending",
            "review_supplied": False,
            "source": None,
            "post_remediation_score": None,
            "target_score": SELF_REVIEW_TARGET,
            "passed": None,
            "blocking": False,
            "note": (
                "No post-remediation ARA self-review was supplied; the score is "
                "pending and was not invented."
            ),
        }
    if len(candidates) > 1:
        names = ", ".join(str(path) for path in candidates)
        raise InputValidationError(
            f"multiple post-remediation self-review files were supplied: {names}"
        )
    path = candidates[0]
    review = read_json(path, "post-remediation self-review")
    top_level_keys = sorted(review) if isinstance(review, dict) else []
    scores = numeric_score_candidates(review)
    unique_scores = sorted({score for _, score in scores})
    if not scores:
        raise InputValidationError(
            "post-remediation self-review contains no numeric overall score"
        )
    if len(unique_scores) != 1:
        details = ", ".join(
            f"{'.'.join(score_path)}={score}" for score_path, score in scores
        )
        raise InputValidationError(
            f"post-remediation self-review has conflicting overall scores: {details}"
        )
    score_path, score = scores[0]
    passed = score >= SELF_REVIEW_TARGET
    try:
        source = path.relative_to(project_root).as_posix()
    except ValueError:
        source = os.path.relpath(path, SCRIPT_DIR)
    return {
        "schema_version": "remediation.self_review_gate.v1",
        "status": "passed" if passed else "failed",
        "review_supplied": True,
        "source": source,
        "inspected_top_level_keys": top_level_keys,
        "score_json_path": ".".join(score_path),
        "available_overall_metric_paths": [
            ".".join(candidate_path) for candidate_path, _ in scores
        ],
        "post_remediation_score": score,
        "target_score": SELF_REVIEW_TARGET,
        "passed": passed,
        "blocking": not passed,
        "note": (
            f"Post-remediation overall score {score:g}; target "
            f"{SELF_REVIEW_TARGET:g}."
        ),
    }


def make_claim_text(archive_gate_closed: bool) -> str:
    formalization = (
        "Formalization status: The companion Lean sources are unaudited "
        "supplementary material. Local build metadata may be reported as "
        "author-generated metadata, but it is not independent formal-verification "
        "evidence and is not used to support the mathematical or historical claims."
    )
    if archive_gate_closed:
        historical = (
            "Historical-source status: A qualifying dated archived source validates "
            "the numbering, hypotheses, and formulas attributed to WOWII Entries "
            "140 and 141. Those field-level historical statements are retained only "
            "with the stable archived locator and preserved-response SHA-256 digest; "
            "no broader priority or resolution-status claim is inferred."
        )
    else:
        historical = (
            "Historical-source status: No qualifying dated archived source validates "
            "the numbering, hypotheses, and formulas attributed to WOWII Entries "
            "140 and 141. Precise entry numbers, transcribed wording, formulas, and "
            "resolution claims must not be retained as historical facts. The star "
            "and half-girth inequalities may be stated only as source-unattributed "
            "mathematical corollaries until archival validation is supplied."
        )
    return formalization + "\n\n" + historical + "\n"


def potential_research_seed(
    checks: list[Mapping[str, Any]],
) -> dict[str, Any] | None:
    mismatches = [
        row
        for row in checks
        if row["qualifying_dated_archive"]
        and row["field"] in {"hypothesis", "formula"}
        and not row["field_match"]
    ]
    if not mismatches:
        return None
    trigger = "; ".join(
        f"Entry {row['entry']} {row['field']}: {row['reason']}"
        for row in mismatches
    )
    return {
        "schema_version": "remediation.research_seed.v1",
        "title": "Dated WOWII evidence contradicts the manuscript transcription",
        "summary": (
            "At least one qualifying dated archival record disagrees with a "
            "substantive manuscript field."
        ),
        "seed_type": "source_contradiction",
        "trigger": trigger,
        "follow_up_questions": [
            "Did the entry change between archived captures?",
            "Can an independent capture resolve the discrepancy?",
            "Should the paper quote the archived wording instead of an equivalent reformulation?",
        ],
        "tags": [
            "WOWII",
            "historical-source",
            "provenance",
            "graph-theory",
            "contradiction",
        ],
        "confidence": "high",
        "evidence_paths": [],
    }


def artifact_hashes(paths: Iterable[Path]) -> dict[str, str]:
    result: dict[str, str] = {}
    for path in paths:
        if path.is_file():
            result[os.path.relpath(path, SCRIPT_DIR)] = sha256_file(path)
    return dict(sorted(result.items()))


def gate_check(identifier: str, passed: bool, detail: str) -> dict[str, Any]:
    return {"id": identifier, "passed": bool(passed), "detail": detail}


def output_paths() -> dict[str, str]:
    return {
        "remediation_metrics": "remediation_summary/remediation_metrics.json",
        "provenance_table_csv": "remediation_summary/provenance_table.csv",
        "provenance_table_tex": "remediation_summary/provenance_table.tex",
        "wowii_validation_table_csv": "remediation_summary/wowii_validation_table.csv",
        "wowii_validation_table_tex": "remediation_summary/wowii_validation_table.tex",
        "paper_remediation_patch": "remediation_summary/paper_remediation.patch",
        "self_review_gate": "remediation_summary/self_review_gate.json",
        "claim_discipline": "remediation_summary/claim_discipline.txt",
    }


def main() -> int:
    started_at = utc_now()
    SUMMARY_DIR.mkdir(parents=True, exist_ok=True)
    safe_print("[1/5] Loading and validating Task 1 and Task 2 artifacts")
    project_root = derive_project_root(Path(__file__).resolve())
    task_1_dir, task_2_dir = derive_dependency_dirs(SCRIPT_DIR)
    provenance = load_provenance_inputs(task_1_dir, project_root)
    wowii = load_wowii_inputs(task_2_dir)
    consistency_errors = [
        *provenance["consistency_errors"],
        *wowii["consistency_errors"],
    ]

    evidence_before = require_mapping(
        provenance["before"].get("evidence_assessment", {}),
        "Task 1 evidence assessment",
    )
    support_sufficient = evidence_before.get("verified_claim_support_sufficient") is True
    independent_before = status_scan(
        project_root,
        provenance["source_paths"],
        provenance["manuscript_graph"],
        support_sufficient,
    )
    independent_after_task_1 = status_scan(
        provenance["staged_dir"],
        provenance["source_paths"],
        provenance["manuscript_graph"],
        support_sufficient,
    )
    scan_expected = {
        "before": (
            independent_before,
            provenance["reported_before"],
        ),
        "after": (
            independent_after_task_1,
            provenance["reported_after"],
        ),
    }
    scan_errors: list[str] = []
    for phase, (scan, reported) in scan_expected.items():
        for key in (
            "formalization_status_assertion_count",
            "formalization_status_conflicts",
            "unsupported_verified_claims",
        ):
            if scan[key] != reported.get(key):
                scan_errors.append(
                    f"independent {phase} scan {key}: "
                    f"{scan[key]} != {reported.get(key)}"
                )

    safe_print("[2/5] Applying publication patches in an isolated source mirror")
    with tempfile.TemporaryDirectory(prefix="remediation-aggregate-") as temporary:
        temporary_root = Path(temporary)
        original_root = temporary_root / "original"
        final_root = temporary_root / "final"
        reproduction_root = temporary_root / "reproduction"
        original_root.mkdir()
        final_root.mkdir()
        reproduction_root.mkdir()
        copy_source_files(project_root, original_root, provenance["source_paths"])
        copy_source_files(project_root, final_root, provenance["source_paths"])
        apply_patch(final_root, provenance["patch_path"], "Task 1 remediation patch")
        verify_hash_map(
            final_root,
            provenance["staged_hashes"],
            "Task 1 patched isolated source",
        )

        all_source_paths = set(provenance["source_paths"])
        validation_complete = (
            wowii["checks_total"] == 6
            and wowii["checks_passed"] == 6
            and all(
                row["field_match"]
                and row["qualifying_dated_archive"]
                and row["passed"]
                for row in wowii["checks"]
            )
        )
        task_2_patch_path: Path | None = None
        task_2_patch_kind = "missing"
        if validation_complete:
            candidate_text = wowii["citation_patch"]
            candidate_path = wowii["citation_patch_path"]
            candidate_kind = "citation"
        else:
            candidate_text = wowii["removal_patch"]
            candidate_path = wowii["removal_patch_path"]
            candidate_kind = "claim_removal"
            if not candidate_text.strip() and wowii["citation_patch"].strip():
                candidate_text = wowii["citation_patch"]
                candidate_path = wowii["citation_patch_path"]
        if candidate_text.strip() and patch_targets_source(
            candidate_text, all_source_paths
        ):
            task_2_patch_path = candidate_path
            task_2_patch_kind = candidate_kind
            apply_patch(final_root, candidate_path, "Task 2 publication patch")

        conservative_files: list[str] = []
        if not validation_complete:
            conservative_files = apply_conservative_history_edits(
                final_root, provenance["source_paths"]
            )

        independent_final = status_scan(
            final_root,
            provenance["source_paths"],
            provenance["manuscript_graph"],
            support_sufficient,
        )
        archive_integrity = validate_archive_integrity(wowii)
        final_text = combined_source_text(final_root, provenance["source_paths"])
        coverage = citation_coverage(wowii, archive_integrity, final_text)
        archive_gate_closed = (
            validation_complete
            and archive_integrity["entries_with_integrity"] == [140, 141]
            and coverage["entries_covered"] == [140, 141]
        )
        findings = historical_claim_findings(final_root, provenance["source_paths"])
        historical_disciplined = (
            not findings["resolution_claims"]
            and (
                archive_gate_closed
                or not findings["precise_historical_references"]
            )
        )

        patch_text, combined_changed_files = source_patch(
            original_root, final_root, provenance["source_paths"]
        )
        patch_output_path = SUMMARY_DIR / "paper_remediation.patch"
        atomic_write_text(patch_output_path, patch_text)
        combined_patch_verified = False
        if patch_text.strip():
            copy_source_files(
                project_root, reproduction_root, provenance["source_paths"]
            )
            apply_patch(
                reproduction_root,
                patch_output_path,
                "combined remediation patch",
            )
            combined_patch_verified = roots_equal(
                final_root, reproduction_root, provenance["source_paths"]
            )

        safe_print("[3/5] Recomputing evidence coverage and closure metrics")
        source_coverage = (
            statistics.fmean(bool(row["passed"]) for row in wowii["checks"])
            if wowii["checks"]
            else 0.0
        )
        self_review = load_self_review(project_root)
        machine_inputs_consistent = not consistency_errors
        independent_scanner_reproduces = not scan_errors
        task_1_patch_applied = all(
            (final_root / relative).is_file()
            for relative in provenance["source_paths"]
        )
        task_2_patch_applied = task_2_patch_path is not None
        final_conflicts_zero = (
            independent_final["formalization_status_conflicts"] == 0
        )
        final_unsupported_zero = (
            independent_final["unsupported_verified_claims"] == 0
        )
        supplementary_unaudited = (
            independent_final["supplementary_status"] == "unaudited"
            and independent_final["manuscript_control_is_unaudited"]
        )
        archive_integrity_passed = (
            archive_integrity["entries_with_integrity"] == [140, 141]
            and not archive_integrity["errors"]
        )
        stable_coverage_passed = coverage["entries_covered"] == [140, 141]

        checks = [
            gate_check(
                "machine_input_consistency",
                machine_inputs_consistent,
                (
                    "Task schemas, CSV/JSON counts, and declared file hashes agree."
                    if machine_inputs_consistent
                    else "; ".join(consistency_errors)
                ),
            ),
            gate_check(
                "independent_scanner_reproduces_task1",
                independent_scanner_reproduces,
                (
                    "Independent before/after status scans reproduce Task 1 counts."
                    if independent_scanner_reproduces
                    else "; ".join(scan_errors)
                ),
            ),
            gate_check(
                "formalization_patch_applied",
                task_1_patch_applied,
                "Task 1 patch exactly reproduces declared staged hashes.",
            ),
            gate_check(
                "final_formalization_status_conflicts_zero",
                final_conflicts_zero,
                f"Recomputed conflicts: {independent_final['formalization_status_conflicts']}.",
            ),
            gate_check(
                "final_unsupported_verified_claims_zero",
                final_unsupported_zero,
                (
                    "Recomputed unsupported verified claims: "
                    f"{independent_final['unsupported_verified_claims']}."
                ),
            ),
            gate_check(
                "supplementary_status_unaudited",
                supplementary_unaudited,
                (
                    f"Supplementary status={independent_final['supplementary_status']}; "
                    "manuscript control unaudited="
                    f"{independent_final['manuscript_control_is_unaudited']}."
                ),
            ),
            gate_check(
                "wowii_field_validation_6_of_6",
                validation_complete,
                f"{wowii['checks_passed']} of {wowii['checks_total']} checks pass.",
            ),
            gate_check(
                "archive_snapshot_integrity",
                archive_integrity_passed,
                (
                    "Entries with verified archived bytes: "
                    f"{archive_integrity['entries_with_integrity']}; "
                    f"errors: {archive_integrity['errors']}."
                ),
            ),
            gate_check(
                "stable_citation_coverage_2_of_2",
                stable_coverage_passed,
                (
                    f"Stable citation coverage: {len(coverage['entries_covered'])} "
                    f"of {coverage['entries_total']} entries."
                ),
            ),
            gate_check(
                "task2_publication_patch_applied",
                task_2_patch_applied,
                (
                    f"Applied Task 2 {task_2_patch_kind} patch."
                    if task_2_patch_applied
                    else "Task 2 emitted no nonempty publication patch."
                ),
            ),
            gate_check(
                "historical_claim_discipline",
                historical_disciplined,
                "Historical claims are bounded by available archived evidence.",
            ),
            gate_check(
                "combined_patch_reproducible",
                combined_patch_verified,
                "Combined patch exactly reproduces the isolated final source.",
            ),
        ]
        if self_review["review_supplied"]:
            checks.append(
                gate_check(
                    "post_remediation_self_review_score_at_least_7",
                    self_review["passed"] is True,
                    self_review["note"],
                )
            )
        unresolved = [check for check in checks if not check["passed"]]
        closure_gate_passed = not unresolved

        safe_print("[4/5] Writing paper-ready tables, patch, and machine metrics")
        provenance_table_rows = provenance_rows(
            provenance["reported_before"], provenance["reported_after"]
        )
        provenance_csv_path = SUMMARY_DIR / "provenance_table.csv"
        provenance_tex_path = SUMMARY_DIR / "provenance_table.tex"
        write_csv(
            provenance_csv_path,
            [
                "metric",
                "evidence_class",
                "before",
                "after",
                "change",
                "machine_source",
            ],
            provenance_table_rows,
        )
        atomic_write_text(
            provenance_tex_path,
            render_provenance_tex(provenance_table_rows),
        )

        validation_table_rows = wowii_rows(
            wowii["checks"], wowii["checks_passed"], wowii["checks_total"]
        )
        wowii_csv_path = SUMMARY_DIR / "wowii_validation_table.csv"
        wowii_tex_path = SUMMARY_DIR / "wowii_validation_table.tex"
        wowii_fields = [
            "entry",
            "field",
            "evidence_class",
            "manuscript_value",
            "archive_value",
            "field_match",
            "qualifying_dated_archive",
            "passed",
            "archive_provider",
            "capture_timestamp",
            "stable_locator",
            "sha256",
            "reason",
            "validation_checks_passed",
            "validation_checks_total",
        ]
        write_csv(wowii_csv_path, wowii_fields, validation_table_rows)
        atomic_write_text(
            wowii_tex_path,
            render_wowii_tex(
                validation_table_rows,
                wowii["checks_passed"],
                wowii["checks_total"],
            ),
        )

        claim_text = make_claim_text(archive_gate_closed)
        claim_path = SUMMARY_DIR / "claim_discipline.txt"
        self_review_path = SUMMARY_DIR / "self_review_gate.json"
        atomic_write_text(claim_path, claim_text)
        atomic_write_json(self_review_path, self_review)

        input_paths = [
            provenance["results_path"],
            provenance["before_path"],
            provenance["before_csv_path"],
            provenance["after_path"],
            provenance["patch_path"],
            wowii["results_path"],
            wowii["metadata_path"],
            wowii["validation_path"],
            wowii["csv_path"],
            wowii["citation_bib_path"],
            wowii["citation_txt_path"],
            wowii["citation_patch_path"],
            wowii["removal_patch_path"],
        ]
        verified_before = provenance["derived_before"][
            "normalized_formalization_status_counts"
        ].get("verified", 0)
        verified_after = provenance["derived_after"][
            "normalized_formalization_status_counts"
        ].get("verified", 0)
        metrics = {
            "schema_version": "remediation.aggregate_metrics.v1",
            "generated_at": utc_now(),
            "status": "closed" if closure_gate_passed else "blocked",
            "closure_gate_passed": closure_gate_passed,
            "formalization_status_assertions_before": provenance["reported_before"][
                "formalization_status_assertion_count"
            ],
            "formalization_status_assertions_after": provenance["reported_after"][
                "formalization_status_assertion_count"
            ],
            "formalization_status_conflicts_before": provenance["reported_before"][
                "formalization_status_conflicts"
            ],
            "formalization_status_conflicts_after": independent_final[
                "formalization_status_conflicts"
            ],
            "unsupported_verified_claims_before": provenance["reported_before"][
                "unsupported_verified_claims"
            ],
            "unsupported_verified_claims_after": independent_final[
                "unsupported_verified_claims"
            ],
            "verified_claim_count_before": verified_before,
            "verified_claim_count_after": verified_after,
            "supplementary_status": independent_final["supplementary_status"],
            "source_validation_checks_passed": wowii["checks_passed"],
            "source_validation_checks_total": wowii["checks_total"],
            "source_validation_coverage": source_coverage,
            "archive_snapshot_hashes_verified": archive_integrity[
                "verified_capture_count"
            ],
            "stable_citation_entries_covered": len(coverage["entries_covered"]),
            "stable_citation_entries_total": coverage["entries_total"],
            "stable_citation_coverage": coverage["coverage"],
            "validated_archival_citations_for_entries": coverage["entries_covered"],
            "unresolved_blockers": unresolved,
            "unresolved_blocker_count": len(unresolved),
            "gate_checks": checks,
            "input_artifact_sha256": artifact_hashes(input_paths),
            "provenance": {
                "reported_before": provenance["reported_before"],
                "reported_after": provenance["reported_after"],
                "independent_before": independent_before,
                "independent_after_task_1": independent_after_task_1,
                "independent_final": independent_final,
                "table_row_count": len(provenance_table_rows),
            },
            "wowii_validation": {
                "checks": wowii["checks"],
                "table_row_count": len(validation_table_rows),
                "archive_integrity": archive_integrity,
                "citation_coverage": coverage,
            },
            "patch_application": {
                "formalization_patch_applied": task_1_patch_applied,
                "task_2_patch_applied": task_2_patch_applied,
                "task_2_patch_kind": task_2_patch_kind,
                "conservative_history_edit_files": conservative_files,
                "combined_patch_changed_files": combined_changed_files,
                "combined_patch_verified": combined_patch_verified,
            },
            "claim_discipline": {
                "archive_gate_closed": archive_gate_closed,
                "historical_claims_disciplined": historical_disciplined,
                "findings_in_isolated_final_source": findings,
            },
            "self_review": self_review,
        }
        metrics_path = SUMMARY_DIR / "remediation_metrics.json"
        atomic_write_json(metrics_path, metrics)

        research_seed = potential_research_seed(wowii["checks"])
        research_seed_path = SCRIPT_DIR / "research_seed.json"
        if research_seed is not None:
            research_seed["evidence_paths"] = [
                os.path.relpath(wowii["metadata_path"], SCRIPT_DIR),
                os.path.relpath(wowii["validation_path"], SCRIPT_DIR),
            ]
            atomic_write_json(research_seed_path, research_seed)
        elif research_seed_path.is_file():
            try:
                stale = json.loads(research_seed_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                stale = None
            if (
                isinstance(stale, dict)
                and stale.get("schema_version") == "remediation.research_seed.v1"
            ):
                research_seed_path.unlink()

        results = {
            "schema_version": "remediation.aggregate_results.v1",
            "task": "aggregate_remediation_evidence_and_paper_tables",
            "started_at": started_at,
            "completed_at": utc_now(),
            "status": "success" if closure_gate_passed else "blocked",
            "success": closure_gate_passed,
            "closure_gate_passed": closure_gate_passed,
            "exit_code": 0 if closure_gate_passed else 2,
            "formalization_status_conflicts_before": metrics[
                "formalization_status_conflicts_before"
            ],
            "formalization_status_conflicts_after": metrics[
                "formalization_status_conflicts_after"
            ],
            "unsupported_verified_claims_before": metrics[
                "unsupported_verified_claims_before"
            ],
            "unsupported_verified_claims_after": metrics[
                "unsupported_verified_claims_after"
            ],
            "verified_claim_count_before": metrics["verified_claim_count_before"],
            "verified_claim_count_after": metrics["verified_claim_count_after"],
            "supplementary_status": metrics["supplementary_status"],
            "source_validation_checks_passed": wowii["checks_passed"],
            "source_validation_checks_total": wowii["checks_total"],
            "source_validation_coverage": source_coverage,
            "archive_snapshot_hashes_verified": archive_integrity[
                "verified_capture_count"
            ],
            "stable_citation_entries_covered": len(coverage["entries_covered"]),
            "stable_citation_entries_total": coverage["entries_total"],
            "stable_citation_coverage": coverage["coverage"],
            "unresolved_blocker_count": len(unresolved),
            "unresolved_blockers": unresolved,
            "post_remediation_self_review_status": self_review["status"],
            "outputs": output_paths(),
            "research_seed_created": research_seed is not None,
            "errors": [],
        }
        if research_seed is not None:
            results["research_seed"] = research_seed
            results["outputs"]["research_seed"] = "research_seed.json"
        atomic_write_json(RESULTS_PATH, results)

    safe_print(
        "[5/5] "
        + (
            "Closure gate passed with zero unresolved blockers"
            if closure_gate_passed
            else f"Closure gate blocked with {len(unresolved)} unresolved blocker(s)"
        )
    )
    return 0 if closure_gate_passed else 2


def write_fatal_results(error: BaseException) -> None:
    payload = {
        "schema_version": "remediation.aggregate_results.v1",
        "task": "aggregate_remediation_evidence_and_paper_tables",
        "completed_at": utc_now(),
        "status": "failed",
        "success": False,
        "closure_gate_passed": False,
        "exit_code": 1,
        "fatal_error": {
            "type": type(error).__name__,
            "message": str(error),
        },
        "traceback": traceback.format_exc(),
        "outputs": output_paths(),
        "research_seed_created": False,
    }
    try:
        atomic_write_json(RESULTS_PATH, payload)
    except OSError:
        pass
    safe_print(
        f"Aggregation failed: {type(error).__name__}: {error}",
        file=sys.stderr,
    )


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except BaseException as exc:
        write_fatal_results(exc)
        raise SystemExit(1)