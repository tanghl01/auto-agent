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
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


_PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


@dataclass
class Paths:
    task_dir: Path
    project_root: Path
    workspace_root: Path
    normalized_cases_csv: Path
    log_dir_hint: Path


@dataclass
class Rule:
    rule_id: str
    category: str
    outcome_class: str
    failure_locus: str
    evidentiary_ceiling: str
    pattern: re.Pattern[str]
    description: str


def derive_paths(script_path: Path) -> Paths:
    task_dir = script_path.resolve().parent
    project_root = next(
        (candidate for candidate in [task_dir] + list(task_dir.parents) if candidate.name.startswith("blockchain-local-replay-")),
        None,
    )
    if project_root is None:
        raise RuntimeError("Could not derive project root from __file__.")
    workspace_root = project_root.parents[2]
    normalized_cases_csv = task_dir.parent / "task_01" / "normalized_cases.csv"
    log_dir_hint = workspace_root / "blockchain-security" / "reports" / "replay_runs"
    return Paths(
        task_dir=task_dir,
        project_root=project_root,
        workspace_root=workspace_root,
        normalized_cases_csv=normalized_cases_csv,
        log_dir_hint=log_dir_hint,
    )


def require_file(path: Path, label: str) -> Path:
    if not path.exists():
        raise FileNotFoundError(f"Missing required {label}: {path}")
    return path


def read_csv_rows(path: Path) -> Tuple[List[Dict[str, str]], List[str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        rows = [{k: (v if v is not None else "") for k, v in row.items()} for row in reader]
    return rows, fieldnames


def write_csv(path: Path, rows: Sequence[Dict[str, Any]], fieldnames: Sequence[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames))
        writer.writeheader()
        for row in rows:
            writer.writerow({key: stringify_csv(row.get(key, "")) for key in fieldnames})


def stringify_csv(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "True" if value else "False"
    return str(value)


def parse_bool(value: Any) -> Optional[bool]:
    text = str(value).strip().lower()
    if text in {"true", "1", "yes"}:
        return True
    if text in {"false", "0", "no"}:
        return False
    return None


def parse_int(value: Any) -> Optional[int]:
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def parse_float(value: Any) -> Optional[float]:
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def compact_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def get_first_present(row: Dict[str, str], candidates: Iterable[str]) -> str:
    for key in candidates:
        if key in row:
            return row.get(key, "")
    return ""


def normalize_incident_name(row: Dict[str, str]) -> str:
    return get_first_present(row, ["incident_name", "incident", "report_incident"]).strip()


def is_implemented_case(row: Dict[str, str]) -> bool:
    has_replay_test = parse_bool(row.get("has_replay_test", ""))
    if has_replay_test is True:
        return True
    status = row.get("status", "").strip().lower()
    return status in {"verified", "failed"}


def extract_run_stamp(log_path: str) -> Optional[str]:
    match = re.search(r"replay_runs/(\d{8}_\d{6})/", log_path)
    return match.group(1) if match else None


def candidate_log_paths(paths: Paths, row: Dict[str, str]) -> List[Path]:
    candidates: List[Path] = []
    raw_log_path = row.get("log_path", "").strip()
    slug = row.get("slug", "").strip()
    if raw_log_path:
        candidates.append(paths.workspace_root / "blockchain-security" / raw_log_path)
        candidates.append(paths.project_root / raw_log_path)
    run_stamp = extract_run_stamp(raw_log_path)
    if run_stamp and slug:
        candidates.append(paths.log_dir_hint / run_stamp / f"{slug}.replay.log")
    deduped: List[Path] = []
    seen: set[str] = set()
    for path in candidates:
        key = str(path)
        if key not in seen:
            deduped.append(path)
            seen.add(key)
    return deduped


RULES: List[Rule] = [
    Rule(
        rule_id="archive_historical_state_unavailable",
        category="archive_state_blocker",
        outcome_class="archive_state_unavailable",
        failure_locus="historical_state_provider",
        evidentiary_ceiling="L2",
        pattern=re.compile(r"historical state .* is not available", re.IGNORECASE),
        description="RPC provider cannot serve the required historical state.",
    ),
    Rule(
        rule_id="archive_database_error_get_account",
        category="archive_state_blocker",
        outcome_class="archive_state_unavailable",
        failure_locus="historical_state_provider",
        evidentiary_ceiling="L2",
        pattern=re.compile(r"database error: failed to get account .* historical state", re.IGNORECASE),
        description="Replay failed while reading historical account state.",
    ),
    Rule(
        rule_id="execution_safemath_overflow",
        category="execution_divergence",
        outcome_class="execution_divergence",
        failure_locus="replay_logic_or_state_semantics",
        evidentiary_ceiling="L2",
        pattern=re.compile(r"SafeMath:\s*subtraction overflow", re.IGNORECASE),
        description="Replay reached execution and reverted in contract logic.",
    ),
    Rule(
        rule_id="execution_generic_fail",
        category="execution_divergence",
        outcome_class="execution_divergence",
        failure_locus="replay_logic_or_execution",
        evidentiary_ceiling="L2",
        pattern=re.compile(r"^\[FAIL:(?!.*historical state).*", re.IGNORECASE | re.MULTILINE),
        description="Replay executed and failed without an archive-state signature.",
    ),
    Rule(
        rule_id="success_pass_signature",
        category="success",
        outcome_class="verified",
        failure_locus="none",
        evidentiary_ceiling="L3",
        pattern=re.compile(r"^\[PASS\]\s+test_[A-Za-z0-9_]+\(", re.IGNORECASE | re.MULTILINE),
        description="Replay test passed.",
    ),
]


def match_rule(log_text: str) -> Dict[str, Any]:
    lines = [line.rstrip() for line in log_text.splitlines() if line.strip()]
    for rule in RULES:
        match = rule.pattern.search(log_text)
        if match:
            snippet = extract_snippet(lines, match.group(0))
            return {
                "rule_id": rule.rule_id,
                "category": rule.category,
                "outcome_class": rule.outcome_class,
                "failure_locus": rule.failure_locus,
                "evidentiary_ceiling": rule.evidentiary_ceiling,
                "description": rule.description,
                "evidence_snippet": snippet,
            }
    fallback_fail = next((line for line in lines if "[FAIL:" in line), "")
    if fallback_fail:
        return {
            "rule_id": "fallback_fail_line",
            "category": "execution_divergence",
            "outcome_class": "execution_divergence",
            "failure_locus": "replay_logic_or_execution",
            "evidentiary_ceiling": "L2",
            "description": "Generic fail-line fallback.",
            "evidence_snippet": fallback_fail[:500],
        }
    fallback_pass = next((line for line in lines if "tests passed" in line.lower() or line.startswith("[PASS]")), "")
    if fallback_pass:
        return {
            "rule_id": "fallback_pass_line",
            "category": "success",
            "outcome_class": "verified",
            "failure_locus": "none",
            "evidentiary_ceiling": "L3",
            "description": "Generic pass-line fallback.",
            "evidence_snippet": fallback_pass[:500],
        }
    return {
        "rule_id": "no_match",
        "category": "unclassified",
        "outcome_class": "unclassified",
        "failure_locus": "unknown",
        "evidentiary_ceiling": "L2",
        "description": "Log present but no deterministic rule matched.",
        "evidence_snippet": lines[0][:500] if lines else "",
    }


def extract_snippet(lines: Sequence[str], matched_text: str, window: int = 1) -> str:
    target = compact_whitespace(matched_text)
    for idx, line in enumerate(lines):
        if target and target in compact_whitespace(line):
            start = max(0, idx - window)
            end = min(len(lines), idx + window + 1)
            return "\n".join(lines[start:end])[:1000]
    return matched_text[:1000]


def classify_without_log(row: Dict[str, str]) -> Dict[str, Any]:
    status = row.get("status", "").strip().lower()
    blocker = row.get("blocker", "").strip().lower()
    if status == "verified":
        return {
            "rule_id": "status_verified_fallback",
            "category": "success",
            "outcome_class": "verified",
            "failure_locus": "none",
            "evidentiary_ceiling": "L3",
            "description": "Used normalized status fallback because no log was found.",
            "evidence_snippet": "status=verified",
        }
    if blocker == "archive_state_unavailable":
        return {
            "rule_id": "blocker_archive_fallback",
            "category": "archive_state_blocker",
            "outcome_class": "archive_state_unavailable",
            "failure_locus": "historical_state_provider",
            "evidentiary_ceiling": "L2",
            "description": "Used normalized blocker fallback because no log was found.",
            "evidence_snippet": f"blocker={blocker}",
        }
    if blocker in {"replay_assertion_or_execution_failure", "execution_divergence"} or status == "failed":
        return {
            "rule_id": "blocker_execution_fallback",
            "category": "execution_divergence",
            "outcome_class": "execution_divergence",
            "failure_locus": "replay_logic_or_execution",
            "evidentiary_ceiling": "L2",
            "description": "Used normalized failure fallback because no log was found.",
            "evidence_snippet": f"status={status}; blocker={blocker}",
        }
    return {
        "rule_id": "fallback_unclassified",
        "category": "unclassified",
        "outcome_class": "unclassified",
        "failure_locus": "unknown",
        "evidentiary_ceiling": "L2",
        "description": "No log or deterministic fallback signature.",
        "evidence_snippet": "",
    }


def load_log_text(paths: Paths, row: Dict[str, str]) -> Tuple[Optional[Path], str, List[str]]:
    attempted = [str(path) for path in candidate_log_paths(paths, row)]
    for path_str in attempted:
        path = Path(path_str)
        if path.exists():
            return path, path.read_text(encoding="utf-8", errors="replace"), attempted
    return None, "", attempted


def build_case_record(paths: Paths, row: Dict[str, str]) -> Dict[str, Any]:
    incident_name = normalize_incident_name(row)
    log_path, log_text, attempted = load_log_text(paths, row)
    harness_present = parse_bool(row.get("has_replay_test", ""))
    archive_backed_replay = parse_bool(row.get("needs_archive_rpc", ""))
    classification = match_rule(log_text) if log_path else classify_without_log(row)
    if harness_present is None:
        harness_present = is_implemented_case(row)
    archive_backed_replay = bool(log_path) or archive_backed_replay is True or row.get("blocker", "").strip() == "archive_state_unavailable"
    case_status = row.get("status", "").strip()
    evidence_level = classification["evidentiary_ceiling"]
    return {
        "case_id": row.get("case_id", ""),
        "incident_name": incident_name,
        "slug": row.get("slug", ""),
        "chain": row.get("chain", ""),
        "attack_family": row.get("attack_family", ""),
        "fork_block": parse_int(row.get("fork_block", "")),
        "replay_test": row.get("replay_test", ""),
        "test_path": row.get("test_path", ""),
        "status": case_status,
        "blocker": row.get("blocker", ""),
        "verified": parse_bool(row.get("verified", "")),
        "returncode": parse_int(row.get("returncode", "")),
        "duration_seconds": parse_float(row.get("duration_seconds", "")),
        "log_path": row.get("log_path", ""),
        "resolved_log_path": str(log_path) if log_path else "",
        "log_found": bool(log_path),
        "attempted_log_paths": attempted,
        "harness_present": harness_present,
        "archive_backed_replay": archive_backed_replay,
        "category": classification["category"],
        "outcome_class": classification["outcome_class"],
        "first_failure_locus": classification["failure_locus"],
        "evidentiary_ceiling": evidence_level,
        "l2_l3_label": evidence_level,
        "rule_id": classification["rule_id"],
        "rule_description": classification["description"],
        "evidence_snippet": classification["evidence_snippet"],
    }


def build_implemented_case_evidence(records: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for record in records:
        rows.append(
            {
                "case_id": record["case_id"],
                "incident_name": record["incident_name"],
                "slug": record["slug"],
                "chain": record["chain"],
                "attack_family": record["attack_family"],
                "status": record["status"],
                "blocker": record["blocker"],
                "harness_present": record["harness_present"],
                "archive_backed_replay": record["archive_backed_replay"],
                "outcome_class": record["outcome_class"],
                "first_failure_locus": record["first_failure_locus"],
                "evidentiary_ceiling": record["evidentiary_ceiling"],
                "l2_l3_label": record["l2_l3_label"],
                "rule_id": record["rule_id"],
                "resolved_log_path": record["resolved_log_path"],
                "evidence_snippet": record["evidence_snippet"],
            }
        )
    return rows


def build_log_signature_classification(records: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for record in records:
        rows.append(
            {
                "incident_name": record["incident_name"],
                "slug": record["slug"],
                "status": record["status"],
                "log_found": record["log_found"],
                "category": record["category"],
                "outcome_class": record["outcome_class"],
                "rule_id": record["rule_id"],
                "first_failure_locus": record["first_failure_locus"],
                "evidentiary_ceiling": record["evidentiary_ceiling"],
                "resolved_log_path": record["resolved_log_path"],
                "evidence_snippet": record["evidence_snippet"],
            }
        )
    return rows


def build_three_case_contrast(records: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    focal = ["Euler Finance", "BonqDAO & AllianceBlock", "Lendf.Me"]
    mapping = {record["incident_name"]: record for record in records}
    rows: List[Dict[str, Any]] = []
    for incident_name in focal:
        record = mapping.get(incident_name)
        if not record:
            continue
        if record["category"] == "success":
            pattern = "verified"
        elif record["category"] == "archive_state_blocker":
            pattern = "infrastructure-blocked"
        elif record["category"] == "execution_divergence":
            pattern = "logic-blocked"
        else:
            pattern = "unclassified"
        rows.append(
            {
                "incident_name": incident_name,
                "slug": record["slug"],
                "chain": record["chain"],
                "status": record["status"],
                "harness_present": record["harness_present"],
                "archive_backed_replay": record["archive_backed_replay"],
                "pattern_bucket": pattern,
                "outcome_class": record["outcome_class"],
                "first_failure_locus": record["first_failure_locus"],
                "evidentiary_ceiling": record["evidentiary_ceiling"],
                "rule_id": record["rule_id"],
                "evidence_snippet": record["evidence_snippet"],
            }
        )
    return rows


def build_failure_semantics(records: Sequence[Dict[str, Any]], schema_columns: Sequence[str], paths: Paths) -> Dict[str, Any]:
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_schema": {
            "normalized_cases_columns": list(schema_columns),
        },
        "rule_catalog": [
            {
                "rule_id": rule.rule_id,
                "category": rule.category,
                "outcome_class": rule.outcome_class,
                "failure_locus": rule.failure_locus,
                "evidentiary_ceiling": rule.evidentiary_ceiling,
                "description": rule.description,
            }
            for rule in RULES
        ],
        "implemented_cases": [
            {
                "case_id": record["case_id"],
                "incident_name": record["incident_name"],
                "slug": record["slug"],
                "status": record["status"],
                "rule_id": record["rule_id"],
                "category": record["category"],
                "outcome_class": record["outcome_class"],
                "first_failure_locus": record["first_failure_locus"],
                "evidentiary_ceiling": record["evidentiary_ceiling"],
                "harness_present": record["harness_present"],
                "archive_backed_replay": record["archive_backed_replay"],
                "log_found": record["log_found"],
                "resolved_log_path": record["resolved_log_path"],
                "attempted_log_paths": record["attempted_log_paths"],
                "evidence_snippet": record["evidence_snippet"],
            }
            for record in records
        ],
        "artifact_resolution": {
            "normalized_cases_csv": str(paths.normalized_cases_csv),
            "log_dir_hint": str(paths.log_dir_hint),
        },
    }


def maybe_build_research_seed(contrast_rows: Sequence[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    buckets = {row["incident_name"]: row["pattern_bucket"] for row in contrast_rows}
    expected = {
        "Euler Finance": "verified",
        "BonqDAO & AllianceBlock": "infrastructure-blocked",
        "Lendf.Me": "logic-blocked",
    }
    if buckets != expected:
        return {
            "title": "Three-case replay contrast deviated from expected blocker stratification",
            "summary": "The focal cases did not reproduce the expected verified/infrastructure-blocked/logic-blocked split.",
            "seed_type": "broken_assumption",
            "trigger": {
                "expected": expected,
                "observed": buckets,
            },
            "follow_up_questions": [
                "Did the underlying replay harnesses or RPC backend change between runs?",
                "Is the current rule set too narrow for newer replay failure signatures?",
            ],
            "tags": ["blockchain-security", "replay", "evidence-classification", "failure-semantics"],
            "confidence": "medium",
            "evidence_paths": ["three_case_contrast_table.csv", "failure_semantics.json"],
        }
    return None


def write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)


def main() -> int:
    try:
        paths = derive_paths(Path(__file__))
        require_file(paths.normalized_cases_csv, "normalized cases CSV")
        safe_print(f"Loading normalized cases from {paths.normalized_cases_csv}")
        rows, schema_columns = read_csv_rows(paths.normalized_cases_csv)

        implemented_rows = [row for row in rows if is_implemented_case(row)]
        safe_print(f"Discovered {len(rows)} total cases and {len(implemented_rows)} implemented cases")

        records = [build_case_record(paths, row) for row in implemented_rows]

        implemented_case_evidence = build_implemented_case_evidence(records)
        log_signature_classification = build_log_signature_classification(records)
        three_case_contrast = build_three_case_contrast(records)
        failure_semantics = build_failure_semantics(records, schema_columns, paths)

        write_csv(
            paths.task_dir / "implemented_case_evidence.csv",
            implemented_case_evidence,
            [
                "case_id",
                "incident_name",
                "slug",
                "chain",
                "attack_family",
                "status",
                "blocker",
                "harness_present",
                "archive_backed_replay",
                "outcome_class",
                "first_failure_locus",
                "evidentiary_ceiling",
                "l2_l3_label",
                "rule_id",
                "resolved_log_path",
                "evidence_snippet",
            ],
        )
        write_csv(
            paths.task_dir / "log_signature_classification.csv",
            log_signature_classification,
            [
                "incident_name",
                "slug",
                "status",
                "log_found",
                "category",
                "outcome_class",
                "rule_id",
                "first_failure_locus",
                "evidentiary_ceiling",
                "resolved_log_path",
                "evidence_snippet",
            ],
        )
        write_csv(
            paths.task_dir / "three_case_contrast_table.csv",
            three_case_contrast,
            [
                "incident_name",
                "slug",
                "chain",
                "status",
                "harness_present",
                "archive_backed_replay",
                "pattern_bucket",
                "outcome_class",
                "first_failure_locus",
                "evidentiary_ceiling",
                "rule_id",
                "evidence_snippet",
            ],
        )
        write_json(paths.task_dir / "failure_semantics.json", failure_semantics)

        l_counts = Counter(record["l2_l3_label"] for record in records)
        cat_counts = Counter(record["category"] for record in records)
        contrast_pattern = {row["incident_name"]: row["pattern_bucket"] for row in three_case_contrast}
        expected_pattern = {
            "Euler Finance": "verified",
            "BonqDAO & AllianceBlock": "infrastructure-blocked",
            "Lendf.Me": "logic-blocked",
        }
        results: Dict[str, Any] = {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "inputs": {
                "normalized_cases_csv": str(paths.normalized_cases_csv),
                "log_dir_hint": str(paths.log_dir_hint),
            },
            "metrics": {
                "total_cases": len(rows),
                "implemented_cases": len(implemented_rows),
                "implemented_cases_with_logs_found": sum(1 for record in records if record["log_found"]),
                "l2_case_count": l_counts.get("L2", 0),
                "l3_case_count": l_counts.get("L3", 0),
                "success_count": cat_counts.get("success", 0),
                "archive_state_blocker_count": cat_counts.get("archive_state_blocker", 0),
                "execution_divergence_count": cat_counts.get("execution_divergence", 0),
                "unclassified_count": cat_counts.get("unclassified", 0),
            },
            "three_case_contrast": contrast_pattern,
            "expected_three_case_pattern_reproduced": contrast_pattern == expected_pattern,
            "outputs": {
                "implemented_case_evidence_csv": "implemented_case_evidence.csv",
                "log_signature_classification_csv": "log_signature_classification.csv",
                "three_case_contrast_table_csv": "three_case_contrast_table.csv",
                "failure_semantics_json": "failure_semantics.json",
            },
        }

        research_seed = maybe_build_research_seed(three_case_contrast)
        if research_seed is not None:
            results["research_seed"] = research_seed
            write_json(paths.task_dir / "research_seed.json", research_seed)

        write_json(paths.task_dir / "results.json", results)
        safe_print("Wrote outputs: implemented_case_evidence.csv, log_signature_classification.csv, three_case_contrast_table.csv, failure_semantics.json, results.json")
        return 0
    except Exception as exc:
        error_payload = {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "status": "error",
            "error_type": type(exc).__name__,
            "error_message": str(exc),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())