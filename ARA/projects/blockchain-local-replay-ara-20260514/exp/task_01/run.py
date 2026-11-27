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
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


SCRIPT_PATH = Path(__file__).resolve()
TASK_DIR = SCRIPT_PATH.parent

OUTPUT_NORMALIZED = TASK_DIR / "normalized_cases.csv"
OUTPUT_MANIFEST = TASK_DIR / "artifact_manifest.json"
OUTPUT_PROVENANCE = TASK_DIR / "provenance_notes.json"
OUTPUT_RESULTS = TASK_DIR / "results.json"

INPUT_SPECS = [
    {
        "key": "replay_results_csv",
        "relative_path": "projects/blockchain-security-pilot/exp/revrun_20260513_152704_r01_task_01/replay_results.csv",
    },
    {
        "key": "replay_blocker_matrix_csv",
        "relative_path": "projects/blockchain-security-pilot/exp/revrun_20260513_152704_r01_task_01/replay_blocker_matrix.csv",
    },
    {
        "key": "replay_verification_report_md",
        "relative_path": "../blockchain-security/reports/27_replay_verification_results.md",
    },
    {
        "key": "euler_replay_log",
        "relative_path": "../blockchain-security/reports/replay_runs/20260513_152704/euler-finance.replay.log",
    },
]

CANONICAL_COLUMNS = [
    "case_id",
    "incident_name",
    "slug",
    "chain",
    "attack_family",
    "loss_usd",
    "fork_block",
    "replay_test",
    "test_path",
    "status",
    "metadata_status",
    "blocker",
    "verified",
    "rpc_env",
    "command",
    "returncode",
    "duration_seconds",
    "log_path",
    "has_replay_test",
    "rpc_configured",
    "metadata_passed",
    "needs_archive_rpc",
    "needs_replay_logic",
    "needs_non_evm_harness",
    "report_incident",
    "report_chain",
    "report_family",
    "report_fork_block",
    "report_test",
    "report_status",
    "report_blocker",
    "report_matches_csv",
    "log_found",
    "log_pass_count",
    "log_fail_count",
    "log_suite_ok",
    "log_contains_replay_test",
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def text_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize_incident_name(value: str) -> str:
    value = (value or "").strip()
    value = value.replace("&", " and ")
    value = re.sub(r"[^a-zA-Z0-9]+", "-", value.lower()).strip("-")
    value = re.sub(r"-+", "-", value)
    return value


def parse_bool(value: Any) -> bool | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in {"true", "1", "yes", "y"}:
        return True
    if text in {"false", "0", "no", "n"}:
        return False
    if text == "":
        return None
    return None


def parse_int(value: Any) -> int | None:
    text = "" if value is None else str(value).strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        return None


def parse_float(value: Any) -> float | None:
    text = "" if value is None else str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def format_scalar(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "True" if value else "False"
    return str(value)


def discover_candidate_roots() -> list[Path]:
    roots: list[Path] = []
    seen: set[Path] = set()
    for parent in [TASK_DIR, *TASK_DIR.parents]:
        if parent not in seen:
            roots.append(parent)
            seen.add(parent)

    explicit_candidates = [
        TASK_DIR.parents[3] if len(TASK_DIR.parents) >= 4 else None,
        TASK_DIR.parents[5] if len(TASK_DIR.parents) >= 6 else None,
    ]
    for item in explicit_candidates:
        if item is not None and item not in seen:
            roots.append(item)
            seen.add(item)
    return roots


def resolve_input(spec: dict[str, str]) -> dict[str, Any]:
    rel_path = spec["relative_path"]
    candidate_roots = discover_candidate_roots()
    candidate_paths = []
    resolved_path = None

    for root in candidate_roots:
        candidate = (root / rel_path).resolve()
        candidate_paths.append(str(candidate))
        if candidate.is_file():
            resolved_path = candidate
            break

    entry: dict[str, Any] = {
        "key": spec["key"],
        "relative_path": rel_path,
        "candidate_roots": [str(root) for root in candidate_roots],
        "candidate_paths": candidate_paths,
        "resolved_path": str(resolved_path) if resolved_path else None,
        "present": bool(resolved_path and resolved_path.is_file()),
    }

    if resolved_path and resolved_path.is_file():
        entry["size_bytes"] = resolved_path.stat().st_size
        entry["sha256"] = sha256_file(resolved_path)
        try:
            entry["relative_to_task_dir"] = str(resolved_path.relative_to(TASK_DIR))
        except ValueError:
            entry["relative_to_task_dir"] = str(Path("..") / resolved_path.name)
    return entry


def read_csv_rows(path: Path) -> tuple[list[dict[str, str]], list[str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        return rows, list(reader.fieldnames or [])


def parse_case_matrix(markdown_text: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    lines = markdown_text.splitlines()
    start_index = None
    for idx, line in enumerate(lines):
        if line.strip() == "## Case Matrix":
            start_index = idx + 1
            break
    if start_index is None:
        raise ValueError("Could not locate the markdown case matrix table.")

    table_block: list[str] = []
    for line in lines[start_index:]:
        stripped = line.strip()
        if not stripped and table_block:
            break
        if stripped.startswith("## ") and table_block:
            break
        if stripped.startswith("|"):
            table_block.append(stripped)

    if len(table_block) < 3:
        raise ValueError("Markdown case matrix is malformed.")

    headers = [item.strip() for item in table_block[0].strip("|").split("|")]
    rows: list[dict[str, Any]] = []
    for line in table_block[2:]:
        if not line.strip().startswith("|"):
            continue
        cells = [item.strip() for item in line.strip("|").split("|")]
        if len(cells) != len(headers):
            continue
        row = dict(zip(headers, cells))
        rows.append(
            {
                "incident": row.get("Incident", ""),
                "chain": row.get("Chain", ""),
                "family": row.get("Family", ""),
                "fork_block": parse_int(row.get("Fork block", "").strip("` ")),
                "test": row.get("Test", "").strip("` "),
                "status": row.get("Status", "").strip("` "),
                "blocker": row.get("Blocker", "").strip("` "),
            }
        )

    summary_counts = {
        key.lower().replace(" ", "_").replace("-", "_"): parse_int(value)
        for key, value in re.findall(r"-\s+([^:]+):\s+([^\n]+)", markdown_text)
    }
    return rows, summary_counts


def parse_log_metrics(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8", errors="replace")
    pass_count = len(re.findall(r"\[PASS\]", text))
    fail_count = len(re.findall(r"\[FAIL\]", text))
    suite_ok = bool(re.search(r"Suite result:\s*ok\.", text))
    total_tests = parse_int(next(iter(re.findall(r"\((\d+)\s+total tests\)", text)), ""))
    return {
        "path": str(path),
        "sha256": sha256_file(path),
        "pass_count": pass_count,
        "fail_count": fail_count,
        "suite_ok": suite_ok,
        "total_tests": total_tests,
        "contains_test_names": sorted(set(re.findall(r"test_[A-Za-z0-9_]+", text))),
        "text_excerpt_hash": text_digest(text[:2000]),
    }


def build_case_id(slug: str, chain: str) -> str:
    return f"{slug}__{chain}"


def canonicalize_report_rows(report_rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for row in report_rows:
        slug = normalize_incident_name(row["incident"])
        out[slug] = row
    return out


def normalize_cases(
    replay_rows: list[dict[str, str]],
    blocker_rows: list[dict[str, str]],
    report_rows: list[dict[str, Any]],
    log_metrics: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any], list[dict[str, Any]]]:
    blocker_by_slug = {row.get("slug", "").strip(): row for row in blocker_rows}
    report_by_slug = canonicalize_report_rows(report_rows)
    normalized_rows: list[dict[str, Any]] = []
    anomalies: list[dict[str, Any]] = []
    provenance_notes: dict[str, Any] = {
        "canonical_schema": CANONICAL_COLUMNS,
        "field_mappings": {},
        "sources": {},
    }

    replay_columns = sorted({key for row in replay_rows for key in row.keys()})
    blocker_columns = sorted({key for row in blocker_rows for key in row.keys()})
    provenance_notes["sources"]["replay_results_csv"] = replay_columns
    provenance_notes["sources"]["replay_blocker_matrix_csv"] = blocker_columns
    provenance_notes["sources"]["markdown_case_matrix_columns"] = [
        "incident",
        "chain",
        "family",
        "fork_block",
        "test",
        "status",
        "blocker",
    ]
    provenance_notes["sources"]["log_metrics"] = sorted(log_metrics.keys())

    field_mappings = {
        "incident_name": ["replay_results_csv.incident", "markdown_case_matrix.incident"],
        "slug": ["replay_results_csv.slug"],
        "chain": ["replay_results_csv.chain", "replay_blocker_matrix_csv.chain", "markdown_case_matrix.chain"],
        "attack_family": ["replay_results_csv.attack_family", "markdown_case_matrix.family"],
        "loss_usd": ["replay_results_csv.loss_usd"],
        "fork_block": ["replay_results_csv.fork_block", "markdown_case_matrix.fork_block"],
        "replay_test": ["replay_results_csv.replay_test", "markdown_case_matrix.test"],
        "test_path": ["replay_results_csv.test_path"],
        "status": ["replay_results_csv.status", "replay_blocker_matrix_csv.status", "markdown_case_matrix.status"],
        "metadata_status": ["replay_results_csv.metadata_status"],
        "blocker": ["replay_results_csv.blocker", "replay_blocker_matrix_csv.blocker", "markdown_case_matrix.blocker"],
        "verified": ["replay_results_csv.verified", "replay_blocker_matrix_csv.verified"],
        "rpc_env": ["replay_results_csv.rpc_env"],
        "command": ["replay_results_csv.command"],
        "returncode": ["replay_results_csv.returncode"],
        "duration_seconds": ["replay_results_csv.duration_seconds"],
        "log_path": ["replay_results_csv.log_path"],
        "has_replay_test": ["replay_blocker_matrix_csv.has_replay_test"],
        "rpc_configured": ["replay_blocker_matrix_csv.rpc_configured"],
        "metadata_passed": ["replay_blocker_matrix_csv.metadata_passed"],
        "needs_archive_rpc": ["replay_blocker_matrix_csv.needs_archive_rpc"],
        "needs_replay_logic": ["replay_blocker_matrix_csv.needs_replay_logic"],
        "needs_non_evm_harness": ["replay_blocker_matrix_csv.needs_non_evm_harness"],
        "report_incident": ["markdown_case_matrix.incident"],
        "report_chain": ["markdown_case_matrix.chain"],
        "report_family": ["markdown_case_matrix.family"],
        "report_fork_block": ["markdown_case_matrix.fork_block"],
        "report_test": ["markdown_case_matrix.test"],
        "report_status": ["markdown_case_matrix.status"],
        "report_blocker": ["markdown_case_matrix.blocker"],
        "report_matches_csv": ["derived.compare(replay_results_csv, markdown_case_matrix)"],
        "log_found": ["derived.file_exists(log_path)"],
        "log_pass_count": ["euler_replay_log.pass_count when matched"],
        "log_fail_count": ["euler_replay_log.fail_count when matched"],
        "log_suite_ok": ["euler_replay_log.suite_ok when matched"],
        "log_contains_replay_test": ["derived.test_name_found_in_log when matched"],
    }
    provenance_notes["field_mappings"] = field_mappings

    for replay_row in replay_rows:
        slug = (replay_row.get("slug") or "").strip()
        incident_name = (replay_row.get("incident") or "").strip()
        chain = (replay_row.get("chain") or "").strip()
        blocker_row = blocker_by_slug.get(slug, {})
        report_row = report_by_slug.get(slug, {})

        report_matches = bool(report_row) and (
            (report_row.get("incident") or "").strip() == incident_name
            and (report_row.get("chain") or "").strip() == chain
            and (report_row.get("status") or "").strip() == (replay_row.get("status") or "").strip()
        )
        if not report_row:
            anomalies.append({"slug": slug, "type": "missing_report_row", "message": "Incident missing from markdown case matrix."})
        elif not report_matches:
            anomalies.append(
                {
                    "slug": slug,
                    "type": "report_csv_mismatch",
                    "message": "CSV and markdown row disagree on core identifying fields.",
                    "csv_incident": incident_name,
                    "report_incident": report_row.get("incident"),
                    "csv_status": replay_row.get("status"),
                    "report_status": report_row.get("status"),
                }
            )

        normalized: dict[str, Any] = {
            "case_id": build_case_id(slug, chain),
            "incident_name": incident_name,
            "slug": slug,
            "chain": chain,
            "attack_family": (replay_row.get("attack_family") or "").strip(),
            "loss_usd": parse_int(replay_row.get("loss_usd")),
            "fork_block": parse_int(replay_row.get("fork_block")),
            "replay_test": (replay_row.get("replay_test") or "").strip() or None,
            "test_path": (replay_row.get("test_path") or "").strip() or None,
            "status": (replay_row.get("status") or "").strip(),
            "metadata_status": (replay_row.get("metadata_status") or "").strip() or None,
            "blocker": (replay_row.get("blocker") or "").strip() or None,
            "verified": parse_bool(replay_row.get("verified")),
            "rpc_env": (replay_row.get("rpc_env") or "").strip() or None,
            "command": (replay_row.get("command") or "").strip() or None,
            "returncode": parse_int(replay_row.get("returncode")),
            "duration_seconds": parse_float(replay_row.get("duration_seconds")),
            "log_path": (replay_row.get("log_path") or "").strip() or None,
            "has_replay_test": parse_bool(blocker_row.get("has_replay_test")),
            "rpc_configured": parse_bool(blocker_row.get("rpc_configured")),
            "metadata_passed": parse_bool(blocker_row.get("metadata_passed")),
            "needs_archive_rpc": parse_bool(blocker_row.get("needs_archive_rpc")),
            "needs_replay_logic": parse_bool(blocker_row.get("needs_replay_logic")),
            "needs_non_evm_harness": parse_bool(blocker_row.get("needs_non_evm_harness")),
            "report_incident": report_row.get("incident") or None,
            "report_chain": report_row.get("chain") or None,
            "report_family": report_row.get("family") or None,
            "report_fork_block": report_row.get("fork_block"),
            "report_test": report_row.get("test") or None,
            "report_status": report_row.get("status") or None,
            "report_blocker": report_row.get("blocker") or None,
            "report_matches_csv": report_matches,
            "log_found": False,
            "log_pass_count": None,
            "log_fail_count": None,
            "log_suite_ok": None,
            "log_contains_replay_test": None,
        }

        if slug == "euler-finance" and normalized["log_path"]:
            normalized["log_found"] = True
            normalized["log_pass_count"] = log_metrics.get("pass_count")
            normalized["log_fail_count"] = log_metrics.get("fail_count")
            normalized["log_suite_ok"] = log_metrics.get("suite_ok")
            replay_test_name = normalized["replay_test"] or ""
            normalized["log_contains_replay_test"] = replay_test_name in set(log_metrics.get("contains_test_names", []))

        if blocker_row and blocker_row.get("status") and blocker_row.get("status").strip() != normalized["status"]:
            anomalies.append(
                {
                    "slug": slug,
                    "type": "blocker_status_mismatch",
                    "message": "Replay results CSV and blocker matrix disagree on status.",
                    "replay_status": normalized["status"],
                    "blocker_status": blocker_row.get("status"),
                }
            )

        normalized_rows.append(normalized)

    normalized_rows.sort(key=lambda row: (row["slug"], row["chain"]))
    summary = {
        "tracked_incident_count": len(normalized_rows),
        "unique_case_ids": len({row["case_id"] for row in normalized_rows}),
        "status_counts": dict(sorted(Counter(row["status"] for row in normalized_rows).items())),
        "blocker_counts": dict(
            sorted(Counter((row["blocker"] or "none") for row in normalized_rows).items())
        ),
        "verified_count": sum(1 for row in normalized_rows if row["verified"] is True),
        "markdown_report_match_count": sum(1 for row in normalized_rows if row["report_matches_csv"]),
        "anomaly_count": len(anomalies),
    }
    return normalized_rows, summary, anomalies, provenance_notes


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({name: format_scalar(row.get(name)) for name in fieldnames})


def main() -> int:
    safe_print("Starting artifact validation and normalization...")
    manifest_entries = [resolve_input(spec) for spec in INPUT_SPECS]
    manifest_by_key = {entry["key"]: entry for entry in manifest_entries}

    missing = [entry for entry in manifest_entries if not entry["present"]]
    if missing:
        error_payload = {
            "success": False,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "error": "Missing required artifacts.",
            "missing_artifacts": [
                {
                    "key": entry["key"],
                    "relative_path": entry["relative_path"],
                    "candidate_paths": entry["candidate_paths"],
                }
                for entry in missing
            ],
        }
        OUTPUT_MANIFEST.write_text(json.dumps({"inputs": manifest_entries}, indent=2), encoding="utf-8")
        OUTPUT_RESULTS.write_text(json.dumps(error_payload, indent=2), encoding="utf-8")
        safe_print("Missing required artifacts; wrote manifest and results.")
        return 1

    replay_results_path = Path(manifest_by_key["replay_results_csv"]["resolved_path"])
    blocker_matrix_path = Path(manifest_by_key["replay_blocker_matrix_csv"]["resolved_path"])
    markdown_report_path = Path(manifest_by_key["replay_verification_report_md"]["resolved_path"])
    euler_log_path = Path(manifest_by_key["euler_replay_log"]["resolved_path"])

    safe_print("Reading CSV artifacts...")
    replay_rows, replay_columns = read_csv_rows(replay_results_path)
    blocker_rows, blocker_columns = read_csv_rows(blocker_matrix_path)
    safe_print(f"Loaded replay_results.csv rows={len(replay_rows)} cols={len(replay_columns)}")
    safe_print(f"Loaded replay_blocker_matrix.csv rows={len(blocker_rows)} cols={len(blocker_columns)}")

    safe_print("Parsing markdown report and replay log...")
    report_text = markdown_report_path.read_text(encoding="utf-8")
    report_rows, report_summary = parse_case_matrix(report_text)
    log_metrics = parse_log_metrics(euler_log_path)

    normalized_rows, summary, anomalies, provenance_notes = normalize_cases(
        replay_rows=replay_rows,
        blocker_rows=blocker_rows,
        report_rows=report_rows,
        log_metrics=log_metrics,
    )

    if len(normalized_rows) != 12:
        anomalies.append(
            {
                "type": "unexpected_case_count",
                "message": "Normalized case count differs from the expected 12 tracked incidents.",
                "observed": len(normalized_rows),
                "expected": 12,
            }
        )
    if len({row["case_id"] for row in normalized_rows}) != len(normalized_rows):
        anomalies.append(
            {
                "type": "duplicate_case_ids",
                "message": "Canonical case IDs are not unique.",
            }
        )

    safe_print("Writing normalized outputs...")
    write_csv(OUTPUT_NORMALIZED, normalized_rows, CANONICAL_COLUMNS)

    manifest_payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "task_dir": str(TASK_DIR),
        "inputs": manifest_entries,
        "outputs": [],
        "derived_from": {
            "replay_results_csv": replay_results_path.name,
            "replay_blocker_matrix_csv": blocker_matrix_path.name,
            "replay_verification_report_md": markdown_report_path.name,
            "euler_replay_log": euler_log_path.name,
        },
    }

    for key, path in [
        ("normalized_cases_csv", OUTPUT_NORMALIZED),
        ("artifact_manifest_json", OUTPUT_MANIFEST),
        ("provenance_notes_json", OUTPUT_PROVENANCE),
        ("results_json", OUTPUT_RESULTS),
    ]:
        manifest_payload["outputs"].append(
            {
                "key": key,
                "path": str(path),
                "relative_to_task_dir": path.name,
                "present": path.exists(),
                "sha256": sha256_file(path) if path.exists() else None,
                "size_bytes": path.stat().st_size if path.exists() else None,
            }
        )

    provenance_notes["report_summary_counts"] = report_summary
    provenance_notes["row_level_provenance"] = {
        row["case_id"]: {
            "sources": {
                "replay_results_csv.slug": row["slug"],
                "replay_blocker_matrix_csv.slug": row["slug"],
                "markdown_case_matrix.incident": row["report_incident"],
                "euler_replay_log.applied": row["slug"] == "euler-finance",
            },
            "derived_checks": {
                "report_matches_csv": row["report_matches_csv"],
                "log_found": row["log_found"],
            },
        }
        for row in normalized_rows
    }
    provenance_notes["anomalies"] = anomalies

    OUTPUT_PROVENANCE.write_text(json.dumps(provenance_notes, indent=2), encoding="utf-8")
    OUTPUT_MANIFEST.write_text(json.dumps(manifest_payload, indent=2), encoding="utf-8")

    for output_entry in manifest_payload["outputs"]:
        path = TASK_DIR / output_entry["relative_to_task_dir"]
        output_entry["present"] = path.exists()
        output_entry["sha256"] = sha256_file(path) if path.exists() else None
        output_entry["size_bytes"] = path.stat().st_size if path.exists() else None

    summary["anomaly_count"] = len(anomalies)
    summary["artifact_count"] = len(manifest_entries)
    summary["artifacts_present"] = sum(1 for entry in manifest_entries if entry["present"])
    summary["success"] = (
        summary["tracked_incident_count"] == 12
        and summary["unique_case_ids"] == 12
        and summary["artifacts_present"] == len(manifest_entries)
    )
    results_payload = {
        **summary,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "outputs": {
            "normalized_cases_csv": OUTPUT_NORMALIZED.name,
            "artifact_manifest_json": OUTPUT_MANIFEST.name,
            "provenance_notes_json": OUTPUT_PROVENANCE.name,
        },
        "anomalies": anomalies,
    }
    OUTPUT_RESULTS.write_text(json.dumps(results_payload, indent=2), encoding="utf-8")

    safe_print(
        "Completed normalization:",
        f"cases={summary['tracked_incident_count']}",
        f"verified={summary['verified_count']}",
        f"anomalies={summary['anomaly_count']}",
    )
    return 0 if results_payload["success"] else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "success": False,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
        try:
            OUTPUT_RESULTS.write_text(json.dumps(error_payload, indent=2), encoding="utf-8")
        except Exception:
            pass
        safe_print(f"Fatal error: {type(exc).__name__}: {exc}")
        raise