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

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


TASK_NAME = "Capture pinned Lean axiom audit"
TARGET_DECLARATIONS = (
    "wowii19_formal_conjectures_original_shape",
    "SimpleGraph.conjecture13",
)
PRUNED_SEARCH_DIRECTORIES = {
    ".git",
    ".lake",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tox",
    ".venv",
    "__pycache__",
    "formal_audit",
    "node_modules",
    "venv",
}


class AuditError(RuntimeError):
    pass


def safe_print(*args: object, **kwargs: object) -> None:
    try:
        print(*args, **kwargs, flush=True)
    except BrokenPipeError:
        try:
            replacement = open(os.devnull, "w", encoding="utf-8")
            if kwargs.get("file") is sys.stderr:
                sys.stderr = replacement
            else:
                sys.stdout = replacement
        except OSError:
            pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace(
        "+00:00", "Z"
    )


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hash_file(path: Path) -> dict[str, Any]:
    digest = hashlib.sha256()
    byte_count = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
            byte_count += len(chunk)
    return {
        "path": str(path),
        "sha256": digest.hexdigest(),
        "byte_count": byte_count,
    }


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, path)
        recorded = hash_file(path)
        if (
            recorded["byte_count"] != len(data)
            or recorded["sha256"] != sha256_bytes(data)
        ):
            raise OSError(f"verification failed after writing {path}")
    finally:
        try:
            temporary_path.unlink(missing_ok=True)
        except OSError:
            pass


def atomic_write_json(path: Path, value: Any) -> None:
    payload = (
        json.dumps(value, indent=2, ensure_ascii=False, sort_keys=False) + "\n"
    ).encode("utf-8")
    atomic_write_bytes(path, payload)


def relative_artifact_path(path: Path, base_dir: Path) -> str:
    try:
        return path.relative_to(base_dir).as_posix()
    except ValueError:
        return str(path)


def byte_artifact(path: Path, data: bytes, base_dir: Path) -> dict[str, Any]:
    return {
        "path": relative_artifact_path(path, base_dir),
        "sha256": sha256_bytes(data),
        "byte_count": len(data),
    }


def decode_utf8(data: bytes) -> tuple[str, bool]:
    try:
        return data.decode("utf-8"), True
    except UnicodeDecodeError:
        return data.decode("utf-8", errors="replace"), False


def is_real_git_marker(directory: Path) -> bool:
    marker = directory / ".git"
    return marker.is_file() or (marker.is_dir() and (marker / "HEAD").is_file())


def scan_for_audit_files(root: Path) -> tuple[list[Path], list[str]]:
    matches: list[Path] = []
    walk_errors: list[str] = []

    def onerror(error: OSError) -> None:
        walk_errors.append(f"{error.__class__.__name__}: {error}")

    for current, directories, filenames in os.walk(
        root, topdown=True, onerror=onerror, followlinks=False
    ):
        directories[:] = sorted(
            name
            for name in directories
            if name not in PRUNED_SEARCH_DIRECTORIES
        )
        if "AxiomAudit.lean" in filenames:
            matches.append(Path(current) / "AxiomAudit.lean")
    return sorted(matches, key=lambda path: str(path)), walk_errors


def locate_unique_audit(base_dir: Path) -> tuple[Path, Path]:
    home = Path.home().resolve()
    search_roots = (base_dir, *base_dir.parents)
    searched: list[str] = []

    for root in search_roots:
        if root == Path(root.anchor):
            break
        searched.append(str(root))
        matches, walk_errors = scan_for_audit_files(root)
        if matches:
            if walk_errors:
                detail = "; ".join(walk_errors[:5])
                raise AuditError(
                    f"cannot prove AxiomAudit.lean is unique under {root}: {detail}"
                )
            if len(matches) != 1:
                rendered = ", ".join(str(path) for path in matches)
                raise AuditError(
                    f"expected exactly one AxiomAudit.lean under {root}, "
                    f"found {len(matches)}: {rendered}"
                )
            audit_file = matches[0].resolve(strict=True)
            return root.resolve(strict=True), audit_file
        if walk_errors:
            detail = "; ".join(walk_errors[:5])
            raise AuditError(f"failed while searching {root}: {detail}")
        if is_real_git_marker(root) or root.resolve() == home:
            break

    raise AuditError(
        "found no AxiomAudit.lean while searching deterministic ancestors of "
        f"{base_dir}; searched: {', '.join(searched)}"
    )


def ancestor_chain(start: Path) -> tuple[Path, ...]:
    return (start, *start.parents)


def locate_lake_project(audit_file: Path) -> dict[str, Path]:
    lake_root: Path | None = None
    lakefile: Path | None = None

    for directory in ancestor_chain(audit_file.parent):
        candidates = [
            path
            for path in (directory / "lakefile.lean", directory / "lakefile.toml")
            if path.exists()
        ]
        if candidates:
            nonfiles = [path for path in candidates if not path.is_file()]
            if nonfiles:
                raise AuditError(
                    "Lake configuration path is not a regular file: "
                    + ", ".join(str(path) for path in nonfiles)
                )
            if len(candidates) != 1:
                raise AuditError(
                    f"ambiguous Lake configuration in {directory}: "
                    + ", ".join(path.name for path in candidates)
                )
            lake_root = directory.resolve(strict=True)
            lakefile = candidates[0].resolve(strict=True)
            break

    if lake_root is None or lakefile is None:
        raise AuditError(
            f"no enclosing lakefile.lean or lakefile.toml for {audit_file}"
        )

    manifest = lake_root / "lake-manifest.json"
    if not manifest.is_file():
        raise AuditError(f"missing Lake manifest at {manifest}")

    toolchain: Path | None = None
    for directory in ancestor_chain(lake_root):
        candidate = directory / "lean-toolchain"
        if candidate.exists():
            if not candidate.is_file():
                raise AuditError(
                    f"Lean toolchain path is not a regular file: {candidate}"
                )
            toolchain = candidate.resolve(strict=True)
            break
    if toolchain is None:
        raise AuditError(f"no lean-toolchain enclosing Lake root {lake_root}")

    try:
        audit_relative = audit_file.relative_to(lake_root)
    except ValueError as error:
        raise AuditError(
            f"{audit_file} is not repository-relative to Lake root {lake_root}"
        ) from error
    if audit_relative.is_absolute() or ".." in audit_relative.parts:
        raise AuditError(f"unsafe audit path relative to Lake root: {audit_relative}")

    return {
        "lake_root": lake_root,
        "lakefile": lakefile,
        "manifest": manifest.resolve(strict=True),
        "toolchain": toolchain,
        "audit_relative": audit_relative,
    }


def inspect_lake_manifest(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise AuditError(f"{path} is not valid UTF-8") from error
    try:
        value = json.loads(text)
    except json.JSONDecodeError as error:
        raise AuditError(f"{path} is not valid JSON: {error}") from error

    schema: dict[str, Any] = {"top_level_type": type(value).__name__}
    if isinstance(value, dict):
        schema["top_level_keys"] = sorted(value.keys())
        for key in ("name", "version", "lakeDir", "packagesDir"):
            if key in value and isinstance(value[key], (str, int, float, bool, type(None))):
                schema[key] = value[key]
        packages = value.get("packages")
        schema["packages_type"] = type(packages).__name__
        if isinstance(packages, list):
            schema["package_count"] = len(packages)
    return schema


def validate_audit_queries(audit_file: Path) -> dict[str, int]:
    try:
        source = audit_file.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise AuditError(f"{audit_file} is not valid UTF-8") from error

    counts: dict[str, int] = {}
    for declaration in TARGET_DECLARATIONS:
        pattern = re.compile(
            r"(?m)^[ \t]*#print[ \t]+axioms[ \t]+"
            + re.escape(declaration)
            + r"(?=[ \t\r\n;]|$)"
        )
        counts[declaration] = len(pattern.findall(source))
        if counts[declaration] != 1:
            raise AuditError(
                f"{audit_file} must contain exactly one #print axioms query for "
                f"{declaration}; found {counts[declaration]}"
            )
    return counts


def run_captured(argv: list[str], cwd: Path) -> dict[str, Any]:
    started_at = utc_now()
    started_ns = time.perf_counter_ns()
    try:
        completed = subprocess.run(
            argv,
            cwd=str(cwd),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        finished_ns = time.perf_counter_ns()
        return {
            "argv": list(argv),
            "working_directory": str(cwd),
            "shell": False,
            "launched": False,
            "started_at_utc": started_at,
            "finished_at_utc": utc_now(),
            "elapsed_nanoseconds": finished_ns - started_ns,
            "elapsed_seconds": (finished_ns - started_ns) / 1_000_000_000,
            "exit_code": None,
            "stdout_bytes": b"",
            "stderr_bytes": b"",
            "launch_error": f"{error.__class__.__name__}: {error}",
        }

    finished_ns = time.perf_counter_ns()
    stdout = completed.stdout if isinstance(completed.stdout, bytes) else b""
    stderr = completed.stderr if isinstance(completed.stderr, bytes) else b""
    return {
        "argv": list(argv),
        "working_directory": str(cwd),
        "shell": False,
        "launched": True,
        "started_at_utc": started_at,
        "finished_at_utc": utc_now(),
        "elapsed_nanoseconds": finished_ns - started_ns,
        "elapsed_seconds": (finished_ns - started_ns) / 1_000_000_000,
        "exit_code": int(completed.returncode),
        "stdout_bytes": stdout,
        "stderr_bytes": stderr,
        "launch_error": None,
    }


def name_occurrence_positions(text: str, name: str) -> list[int]:
    positions: list[int] = []
    cursor = 0
    while True:
        position = text.find(name, cursor)
        if position < 0:
            break
        before = text[position - 1] if position else ""
        after_position = position + len(name)
        after = text[after_position] if after_position < len(text) else ""
        before_is_identifier = bool(before) and (
            before.isalnum() or before in "_."
        )
        after_is_identifier = bool(after) and (after.isalnum() or after in "_.")
        if not before_is_identifier and not after_is_identifier:
            positions.append(position)
        cursor = position + len(name)
    return positions


def find_closing_bracket(text: str, opening: int) -> int | None:
    depth = 0
    quote: str | None = None
    escaped = False
    guillemet_depth = 0

    for index in range(opening, len(text)):
        character = text[index]
        if quote is not None:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == quote:
                quote = None
            continue
        if character in {'"', "`"}:
            quote = character
        elif character == "«":
            guillemet_depth += 1
        elif character == "»" and guillemet_depth:
            guillemet_depth -= 1
        elif guillemet_depth == 0:
            if character == "[":
                depth += 1
            elif character == "]":
                depth -= 1
                if depth == 0:
                    return index
                if depth < 0:
                    return None
    return None


def split_axiom_list(content: str) -> list[str]:
    if not content.strip():
        return []

    items: list[str] = []
    start = 0
    nested = 0
    guillemet_depth = 0
    quote: str | None = None
    escaped = False

    for index, character in enumerate(content):
        if quote is not None:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == quote:
                quote = None
            continue
        if character in {'"', "`"}:
            quote = character
        elif character == "«":
            guillemet_depth += 1
        elif character == "»":
            guillemet_depth -= 1
            if guillemet_depth < 0:
                raise AuditError("unbalanced guillemets in axiom list")
        elif guillemet_depth == 0 and character in "([{":
            nested += 1
        elif guillemet_depth == 0 and character in ")]}":
            nested -= 1
            if nested < 0:
                raise AuditError("unbalanced delimiters in axiom list")
        elif character == "," and nested == 0 and guillemet_depth == 0:
            item = content[start:index].strip()
            if not item:
                raise AuditError("empty entry in axiom list")
            items.append(item)
            start = index + 1

    if quote is not None or nested != 0 or guillemet_depth != 0:
        raise AuditError("unterminated syntax in axiom list")
    final_item = content[start:].strip()
    if not final_item:
        raise AuditError("empty final entry in axiom list")
    items.append(final_item)
    return items


def extract_report_candidates(
    text: str, declaration: str, stream_name: str
) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    no_axioms_marker = "does not depend on any axioms"
    axioms_marker = "depends on axioms:"

    for position in name_occurrence_positions(text, declaration):
        cursor = position + len(declaration)
        if cursor < len(text) and text[cursor] in "'\"`":
            cursor += 1
        while cursor < len(text) and text[cursor].isspace():
            cursor += 1

        kind: str | None = None
        marker_end: int | None = None
        if text.startswith(no_axioms_marker, cursor):
            kind = "none"
            marker_end = cursor + len(no_axioms_marker)
        elif text.startswith(axioms_marker, cursor):
            kind = "list"
            marker_end = cursor + len(axioms_marker)
        if kind is None or marker_end is None:
            continue

        report_start = position
        if position > 0 and text[position - 1] in "'\"`":
            report_start -= 1

        candidate: dict[str, Any] = {
            "stream": stream_name,
            "raw_report": None,
            "axiom_list_raw": None,
            "axioms": None,
            "parse_error": None,
        }
        if kind == "none":
            report_end = marker_end
            if report_end < len(text) and text[report_end] == ".":
                report_end += 1
            raw_report = text[report_start:report_end]
            candidate["raw_report"] = raw_report
            candidate["axiom_list_raw"] = "[]"
            candidate["axioms"] = []
            if "\ufffd" in raw_report:
                candidate["parse_error"] = (
                    "report contains invalid UTF-8 replacement characters"
                )
            candidates.append(candidate)
            continue

        list_start = marker_end
        while list_start < len(text) and text[list_start].isspace():
            list_start += 1
        if list_start >= len(text) or text[list_start] != "[":
            candidate["raw_report"] = text[report_start:marker_end]
            candidate["parse_error"] = "axiom report has no opening '['"
            candidates.append(candidate)
            continue

        list_end = find_closing_bracket(text, list_start)
        if list_end is None:
            candidate["raw_report"] = text[report_start:]
            candidate["axiom_list_raw"] = text[list_start:]
            candidate["parse_error"] = "axiom report has no matching closing ']'"
            candidates.append(candidate)
            continue

        raw_report = text[report_start : list_end + 1]
        raw_list = text[list_start : list_end + 1]
        candidate["raw_report"] = raw_report
        candidate["axiom_list_raw"] = raw_list
        try:
            candidate["axioms"] = split_axiom_list(text[list_start + 1 : list_end])
        except AuditError as error:
            candidate["parse_error"] = str(error)
        if "\ufffd" in raw_report:
            candidate["parse_error"] = (
                "report contains invalid UTF-8 replacement characters"
            )
        candidates.append(candidate)

    return candidates


def is_sorry_axiom(axiom: str) -> bool:
    normalized = axiom.strip().strip("`")
    return normalized == "sorryAx" or normalized.endswith(".sorryAx")


def parse_declaration_report(
    declaration: str,
    stdout_text: str,
    stderr_text: str,
    audit_exit_code: int | None,
) -> dict[str, Any]:
    stdout_occurrences = name_occurrence_positions(stdout_text, declaration)
    stderr_occurrences = name_occurrence_positions(stderr_text, declaration)
    candidates = extract_report_candidates(stdout_text, declaration, "stdout")
    candidates.extend(extract_report_candidates(stderr_text, declaration, "stderr"))

    record: dict[str, Any] = {
        "declaration": declaration,
        "fully_qualified_name": declaration,
        "name_found_in_output": bool(stdout_occurrences or stderr_occurrences),
        "output_occurrence_count": len(stdout_occurrences) + len(stderr_occurrences),
        "structured_report_candidate_count": len(candidates),
        "reported": bool(candidates),
        "parse_success": False,
        "report_stream": None,
        "raw_report": None,
        "report_sha256": None,
        "axiom_list_raw": None,
        "axioms": None,
        "axiom_count": None,
        "axiom_free": None,
        "contains_sorryAx": None,
        "sorryAx_present": None,
        "sorryAx_count": None,
        "audit_process_exit_code": audit_exit_code,
        "parse_error": None,
    }

    if len(candidates) != 1:
        record["parse_error"] = (
            "expected exactly one structured #print axioms report, "
            f"found {len(candidates)}"
        )
        return record

    candidate = candidates[0]
    record["report_stream"] = candidate["stream"]
    record["raw_report"] = candidate["raw_report"]
    if isinstance(candidate["raw_report"], str):
        record["report_sha256"] = sha256_bytes(
            candidate["raw_report"].encode("utf-8")
        )
    record["axiom_list_raw"] = candidate["axiom_list_raw"]
    record["axioms"] = candidate["axioms"]
    if candidate["parse_error"] is not None:
        record["parse_error"] = candidate["parse_error"]
        return record
    if not isinstance(candidate["axioms"], list):
        record["parse_error"] = "parsed axiom list is not a list"
        return record

    axioms = candidate["axioms"]
    sorry_count = sum(1 for axiom in axioms if is_sorry_axiom(axiom))
    record["parse_success"] = True
    record["axiom_count"] = len(axioms)
    record["axiom_free"] = len(axioms) == 0
    record["contains_sorryAx"] = sorry_count > 0
    record["sorryAx_present"] = sorry_count > 0
    record["sorryAx_count"] = sorry_count
    return record


def add_error(
    errors: list[dict[str, str]], phase: str, error_type: str, message: str
) -> None:
    errors.append({"phase": phase, "type": error_type, "message": message})


def default_declaration_records(exit_code: int | None) -> list[dict[str, Any]]:
    return [
        parse_declaration_report(declaration, "", "", exit_code)
        for declaration in TARGET_DECLARATIONS
    ]


def write_final_documents(
    base_dir: Path,
    output_dir: Path,
    manifest: dict[str, Any],
    results: dict[str, Any],
) -> bool:
    manifest_path = output_dir / "formal_audit_manifest.json"
    results_path = base_dir / "results.json"
    try:
        atomic_write_json(manifest_path, manifest)
    except Exception as error:
        safe_print(f"Could not write {manifest_path}: {error}", file=sys.stderr)
        try:
            results["status"] = "failed"
            results["wrapper_exit_code"] = 1
            results["required_evidence_recorded"] = False
            results.setdefault("errors", []).append(
                {
                    "phase": "manifest_recording",
                    "type": error.__class__.__name__,
                    "message": str(error),
                }
            )
            atomic_write_json(results_path, results)
        except Exception as results_error:
            safe_print(
                f"Could not write {results_path}: {results_error}", file=sys.stderr
            )
        return False
    try:
        atomic_write_json(results_path, results)
    except Exception as error:
        safe_print(f"Could not write {results_path}: {error}", file=sys.stderr)
        return False
    return True


def failure_documents(
    base_dir: Path,
    output_dir: Path,
    wrapper_started_at: str,
    errors: list[dict[str, str]],
    project: dict[str, Any] | None = None,
    toolchain: dict[str, Any] | None = None,
    audit_process: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    exit_code = None if audit_process is None else audit_process.get("exit_code")
    declarations = default_declaration_records(exit_code)
    finished_at = utc_now()
    manifest = {
        "schema_version": "1.0",
        "task": TASK_NAME,
        "generated_at_utc": finished_at,
        "wrapper_started_at_utc": wrapper_started_at,
        "wrapper_finished_at_utc": finished_at,
        "wrapper_exit_code": 1,
        "audit_launched": bool(audit_process and audit_process.get("launched")),
        "raw_process_evidence_recorded": False,
        "evidence_capture_success": False,
        "required_evidence_recorded": False,
        "audit_pass": False,
        "target_declarations": list(TARGET_DECLARATIONS),
        "project": project,
        "toolchain": toolchain,
        "input_hashes": {},
        "inputs_stable_during_audit": None,
        "audit_process": audit_process,
        "declarations": declarations,
        "criteria": {
            "lean_exit_status_is_zero": exit_code == 0,
            "both_declaration_names_found": False,
            "both_declarations_reported": False,
            "all_reports_parsed": False,
            "neither_dependency_list_contains_sorryAx": False,
            "audit_pass_definition": (
                "Lean exit status is 0, both target declarations have exactly "
                "one parsed #print axioms report, and neither axiom list "
                "contains sorryAx"
            ),
            "audit_pass": False,
        },
        "artifacts": {
            "stdout": "formal_audit/AxiomAudit.stdout.txt",
            "stderr": "formal_audit/AxiomAudit.stderr.txt",
            "exitcode": "formal_audit/AxiomAudit.exitcode",
            "manifest": "formal_audit/formal_audit_manifest.json",
            "results": "results.json",
        },
        "errors": errors,
    }
    results = {
        "task": TASK_NAME,
        "status": "failed",
        "wrapper_exit_code": 1,
        "evidence_capture_success": False,
        "required_evidence_recorded": False,
        "audit_pass": False,
        "audit_launched": manifest["audit_launched"],
        "audit_exit_code": exit_code,
        "toolchain_version": None if toolchain is None else toolchain.get("version"),
        "declaration_coverage_count": 0,
        "required_declaration_count": len(TARGET_DECLARATIONS),
        "axiom_counts": {name: None for name in TARGET_DECLARATIONS},
        "sorryAx_indicators": {name: None for name in TARGET_DECLARATIONS},
        "sorryAx_counts": {name: None for name in TARGET_DECLARATIONS},
        "formal_audit_manifest": "formal_audit/formal_audit_manifest.json",
        "errors": errors,
    }
    return manifest, results


def main() -> int:
    base_dir = Path(__file__).resolve().parent
    output_dir = base_dir / "formal_audit"
    wrapper_started_at = utc_now()
    errors: list[dict[str, str]] = []

    stdout_path = output_dir / "AxiomAudit.stdout.txt"
    stderr_path = output_dir / "AxiomAudit.stderr.txt"
    exitcode_path = output_dir / "AxiomAudit.exitcode"
    version_stdout_path = output_dir / "LeanVersion.stdout.txt"
    version_stderr_path = output_dir / "LeanVersion.stderr.txt"

    try:
        output_dir.mkdir(parents=True, exist_ok=True)
        for path in (
            stdout_path,
            stderr_path,
            exitcode_path,
            version_stdout_path,
            version_stderr_path,
        ):
            atomic_write_bytes(path, b"")
    except Exception as error:
        add_error(
            errors, "output_initialization", error.__class__.__name__, str(error)
        )
        manifest, results = failure_documents(
            base_dir, output_dir, wrapper_started_at, errors
        )
        write_final_documents(base_dir, output_dir, manifest, results)
        return 1

    safe_print("Locating the unique AxiomAudit.lean and pinned Lake project...")
    project_record: dict[str, Any] | None = None
    try:
        discovery_root, audit_file = locate_unique_audit(base_dir)
        lake = locate_lake_project(audit_file)
        project_audits, project_walk_errors = scan_for_audit_files(
            lake["lake_root"]
        )
        if project_walk_errors:
            raise AuditError(
                "cannot prove AxiomAudit.lean is unique in the Lake project: "
                + "; ".join(project_walk_errors[:5])
            )
        resolved_project_audits = [
            path.resolve(strict=True) for path in project_audits
        ]
        if resolved_project_audits != [audit_file]:
            raise AuditError(
                f"expected exactly one AxiomAudit.lean in Lake project "
                f"{lake['lake_root']}, found {len(resolved_project_audits)}: "
                + ", ".join(str(path) for path in resolved_project_audits)
            )
        manifest_schema = inspect_lake_manifest(lake["manifest"])
        query_counts = validate_audit_queries(audit_file)
        toolchain_pin = lake["toolchain"].read_text(encoding="utf-8").strip()
        if not toolchain_pin:
            raise AuditError(f"empty Lean toolchain pin in {lake['toolchain']}")
        repository_relative = audit_file.relative_to(lake["lake_root"])
        audit_argument = lake["audit_relative"].as_posix()
        project_record = {
            "discovery_root": str(discovery_root),
            "repository_root": str(lake["lake_root"]),
            "lake_project_root": str(lake["lake_root"]),
            "working_directory": str(lake["lake_root"]),
            "audit_file": str(audit_file),
            "audit_repository_relative_path": repository_relative.as_posix(),
            "audit_path_argument": audit_argument,
            "lakefile": str(lake["lakefile"]),
            "lean_toolchain_file": str(lake["toolchain"]),
            "lake_manifest_file": str(lake["manifest"]),
            "toolchain_pin": toolchain_pin,
            "audit_axiom_query_counts": query_counts,
            "lake_manifest_schema": manifest_schema,
        }
    except Exception as error:
        add_error(errors, "project_discovery", error.__class__.__name__, str(error))
        manifest, results = failure_documents(
            base_dir,
            output_dir,
            wrapper_started_at,
            errors,
            project=project_record,
        )
        write_final_documents(base_dir, output_dir, manifest, results)
        safe_print(f"Project discovery failed: {error}", file=sys.stderr)
        return 1

    required_input_paths = {
        "AxiomAudit.lean": audit_file,
        "lean-toolchain": lake["toolchain"],
        "lake-manifest.json": lake["manifest"],
        lake["lakefile"].name: lake["lakefile"],
    }
    try:
        hashes_before = {
            name: hash_file(path) for name, path in required_input_paths.items()
        }
    except Exception as error:
        add_error(errors, "input_hashing", error.__class__.__name__, str(error))
        manifest, results = failure_documents(
            base_dir,
            output_dir,
            wrapper_started_at,
            errors,
            project=project_record,
        )
        write_final_documents(base_dir, output_dir, manifest, results)
        safe_print(f"Input hashing failed: {error}", file=sys.stderr)
        return 1

    safe_print("Recording the pinned Lean toolchain version...")
    version_argv = ["lake", "env", "lean", "--version"]
    version_process = run_captured(version_argv, lake["lake_root"])
    version_stdout = version_process.pop("stdout_bytes")
    version_stderr = version_process.pop("stderr_bytes")
    version_recorded = True
    try:
        atomic_write_bytes(version_stdout_path, version_stdout)
        atomic_write_bytes(version_stderr_path, version_stderr)
    except Exception as error:
        version_recorded = False
        add_error(
            errors, "version_recording", error.__class__.__name__, str(error)
        )

    version_stdout_text, version_stdout_valid = decode_utf8(version_stdout)
    version_stderr_text, version_stderr_valid = decode_utf8(version_stderr)
    version_lines = [
        line.strip()
        for line in (version_stdout_text + "\n" + version_stderr_text).splitlines()
        if line.strip()
    ]
    lean_version = next(
        (line for line in version_lines if line.startswith("Lean (version ")),
        version_lines[0] if version_lines else None,
    )
    toolchain_record = {
        "version": lean_version,
        "version_argv": version_process["argv"],
        "version_working_directory": version_process["working_directory"],
        "version_started_at_utc": version_process["started_at_utc"],
        "version_finished_at_utc": version_process["finished_at_utc"],
        "version_elapsed_nanoseconds": version_process["elapsed_nanoseconds"],
        "version_elapsed_seconds": version_process["elapsed_seconds"],
        "version_exit_code": version_process["exit_code"],
        "version_launched": version_process["launched"],
        "version_launch_error": version_process["launch_error"],
        "version_stdout_utf8": version_stdout_text,
        "version_stderr_utf8": version_stderr_text,
        "version_stdout_valid_utf8": version_stdout_valid,
        "version_stderr_valid_utf8": version_stderr_valid,
        "version_stdout": byte_artifact(
            version_stdout_path, version_stdout, base_dir
        ),
        "version_stderr": byte_artifact(
            version_stderr_path, version_stderr, base_dir
        ),
        "lake_executable_resolved": shutil.which("lake"),
        "lean_toolchain_pin": project_record["toolchain_pin"],
    }
    if not version_process["launched"]:
        add_error(
            errors,
            "toolchain_version",
            "CommandLaunchError",
            version_process["launch_error"] or "version command could not be launched",
        )
        manifest, results = failure_documents(
            base_dir,
            output_dir,
            wrapper_started_at,
            errors,
            project=project_record,
            toolchain=toolchain_record,
        )
        write_final_documents(base_dir, output_dir, manifest, results)
        safe_print("The pinned Lean version command could not be launched.", file=sys.stderr)
        return 1

    safe_print("Running AxiomAudit.lean exactly once...")
    audit_argv = ["lake", "env", "lean", project_record["audit_path_argument"]]
    audit_process = run_captured(audit_argv, lake["lake_root"])
    audit_stdout = audit_process.pop("stdout_bytes")
    audit_stderr = audit_process.pop("stderr_bytes")

    if not audit_process["launched"]:
        add_error(
            errors,
            "audit_process",
            "CommandLaunchError",
            audit_process["launch_error"] or "audit command could not be launched",
        )
        manifest, results = failure_documents(
            base_dir,
            output_dir,
            wrapper_started_at,
            errors,
            project=project_record,
            toolchain=toolchain_record,
            audit_process=audit_process,
        )
        write_final_documents(base_dir, output_dir, manifest, results)
        safe_print("The Lean audit command could not be launched.", file=sys.stderr)
        return 1

    raw_process_evidence_recorded = True
    exitcode_bytes = f"{audit_process['exit_code']}\n".encode("ascii")
    try:
        atomic_write_bytes(stdout_path, audit_stdout)
        atomic_write_bytes(stderr_path, audit_stderr)
        atomic_write_bytes(exitcode_path, exitcode_bytes)
    except Exception as error:
        raw_process_evidence_recorded = False
        add_error(
            errors, "audit_evidence_recording", error.__class__.__name__, str(error)
        )

    try:
        hashes_after = {
            name: hash_file(path) for name, path in required_input_paths.items()
        }
    except Exception as error:
        hashes_after = {}
        add_error(errors, "post_audit_hashing", error.__class__.__name__, str(error))

    input_hashes: dict[str, Any] = {}
    inputs_stable = bool(hashes_after)
    for name, before in hashes_before.items():
        after = hashes_after.get(name)
        stable = bool(
            after
            and before["sha256"] == after["sha256"]
            and before["byte_count"] == after["byte_count"]
        )
        evidence = dict(before)
        evidence["sha256_after_audit"] = None if after is None else after["sha256"]
        evidence["byte_count_after_audit"] = (
            None if after is None else after["byte_count"]
        )
        evidence["stable_during_audit"] = stable
        input_hashes[name] = evidence
        inputs_stable = inputs_stable and stable
    if not inputs_stable:
        add_error(
            errors,
            "provenance",
            "InputChanged",
            "one or more trust-boundary inputs changed or could not be re-hashed "
            "during the audit",
        )

    stdout_text, stdout_valid_utf8 = decode_utf8(audit_stdout)
    stderr_text, stderr_valid_utf8 = decode_utf8(audit_stderr)
    declarations = [
        parse_declaration_report(
            declaration,
            stdout_text,
            stderr_text,
            audit_process["exit_code"],
        )
        for declaration in TARGET_DECLARATIONS
    ]
    for record in declarations:
        if not record["parse_success"]:
            add_error(
                errors,
                "output_parsing",
                "AuditEvidenceError",
                f"{record['declaration']}: {record['parse_error']}",
            )

    audit_process_record = dict(audit_process)
    audit_process_record.update(
        {
            "terminated_by_signal": (
                -audit_process["exit_code"]
                if isinstance(audit_process["exit_code"], int)
                and audit_process["exit_code"] < 0
                else None
            ),
            "stdout": byte_artifact(stdout_path, audit_stdout, base_dir),
            "stderr": byte_artifact(stderr_path, audit_stderr, base_dir),
            "exitcode_file": relative_artifact_path(exitcode_path, base_dir),
            "exitcode_artifact": byte_artifact(
                exitcode_path, exitcode_bytes, base_dir
            ),
            "stdout_valid_utf8": stdout_valid_utf8,
            "stderr_valid_utf8": stderr_valid_utf8,
        }
    )

    names_found = all(record["name_found_in_output"] for record in declarations)
    reports_found = all(record["reported"] for record in declarations)
    reports_parsed = all(record["parse_success"] for record in declarations)
    no_sorry = reports_parsed and all(
        record["contains_sorryAx"] is False for record in declarations
    )
    version_ok = bool(
        version_process["exit_code"] == 0
        and lean_version
        and version_recorded
        and version_stdout_valid
        and version_stderr_valid
    )
    if not version_ok:
        add_error(
            errors,
            "toolchain_version",
            "VersionEvidenceError",
            "the pinned Lean version command did not produce complete, valid "
            "version evidence with exit code 0",
        )

    required_evidence_recorded = bool(
        raw_process_evidence_recorded
        and inputs_stable
        and version_ok
        and names_found
        and reports_parsed
    )
    audit_pass = bool(
        audit_process["exit_code"] == 0 and reports_parsed and no_sorry
    )
    wrapper_exit_code = 0 if required_evidence_recorded else 1
    wrapper_finished_at = utc_now()

    criteria = {
        "lean_exit_status_is_zero": audit_process["exit_code"] == 0,
        "both_declaration_names_found": names_found,
        "both_declarations_reported": reports_found,
        "all_reports_parsed": reports_parsed,
        "neither_dependency_list_contains_sorryAx": no_sorry,
        "audit_pass_definition": (
            "Lean exit status is 0, both target declarations have exactly one "
            "parsed #print axioms report, and neither axiom list contains sorryAx"
        ),
        "audit_pass": audit_pass,
    }
    manifest = {
        "schema_version": "1.0",
        "task": TASK_NAME,
        "generated_at_utc": wrapper_finished_at,
        "wrapper_started_at_utc": wrapper_started_at,
        "wrapper_finished_at_utc": wrapper_finished_at,
        "wrapper_exit_code": wrapper_exit_code,
        "audit_launched": True,
        "raw_process_evidence_recorded": raw_process_evidence_recorded,
        "evidence_capture_success": raw_process_evidence_recorded,
        "required_evidence_recorded": required_evidence_recorded,
        "audit_pass": audit_pass,
        "target_declarations": list(TARGET_DECLARATIONS),
        "project": project_record,
        "toolchain": toolchain_record,
        "input_hashes": input_hashes,
        "inputs_stable_during_audit": inputs_stable,
        "audit_process": audit_process_record,
        "declarations": declarations,
        "criteria": criteria,
        "artifacts": {
            "stdout": "formal_audit/AxiomAudit.stdout.txt",
            "stderr": "formal_audit/AxiomAudit.stderr.txt",
            "exitcode": "formal_audit/AxiomAudit.exitcode",
            "version_stdout": "formal_audit/LeanVersion.stdout.txt",
            "version_stderr": "formal_audit/LeanVersion.stderr.txt",
            "manifest": "formal_audit/formal_audit_manifest.json",
            "results": "results.json",
        },
        "errors": errors,
    }
    results = {
        "task": TASK_NAME,
        "status": "completed" if wrapper_exit_code == 0 else "failed",
        "wrapper_exit_code": wrapper_exit_code,
        "evidence_capture_success": raw_process_evidence_recorded,
        "required_evidence_recorded": required_evidence_recorded,
        "audit_pass": audit_pass,
        "audit_launched": True,
        "audit_exit_code": audit_process["exit_code"],
        "audit_elapsed_seconds": audit_process["elapsed_seconds"],
        "toolchain_version": lean_version,
        "command_argv": audit_argv,
        "working_directory": str(lake["lake_root"]),
        "declaration_coverage_count": sum(
            1 for record in declarations if record["parse_success"]
        ),
        "required_declaration_count": len(TARGET_DECLARATIONS),
        "axiom_counts": {
            record["declaration"]: record["axiom_count"] for record in declarations
        },
        "sorryAx_indicators": {
            record["declaration"]: record["contains_sorryAx"]
            for record in declarations
        },
        "sorryAx_counts": {
            record["declaration"]: record["sorryAx_count"]
            for record in declarations
        },
        "formal_audit_manifest": "formal_audit/formal_audit_manifest.json",
        "errors": errors,
    }

    documents_written = write_final_documents(
        base_dir, output_dir, manifest, results
    )
    if not documents_written:
        return 1
    safe_print(
        f"Recorded complete audit streams and exit code "
        f"{audit_process['exit_code']}; audit_pass={audit_pass}."
    )
    if wrapper_exit_code:
        safe_print(
            "Required evidence is incomplete; see "
            "formal_audit/formal_audit_manifest.json.",
            file=sys.stderr,
        )
    return wrapper_exit_code


if __name__ == "__main__":
    raise SystemExit(main())