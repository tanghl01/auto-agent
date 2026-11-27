#!/usr/bin/env python3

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
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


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


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value).strip()


def normalize_lower(value: Any) -> str:
    return normalize_text(value).lower()


def parse_bool(value: Any) -> Optional[bool]:
    if isinstance(value, bool):
        return value
    text = normalize_lower(value)
    if text in {"true", "1", "yes", "y"}:
        return True
    if text in {"false", "0", "no", "n"}:
        return False
    return None


def parse_json_maybe(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (dict, list)):
        return value
    text = normalize_text(value)
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def ensure_list(value: Any) -> List[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    parsed = parse_json_maybe(value)
    if isinstance(parsed, list):
        return parsed
    text = normalize_text(value)
    if not text:
        return []
    return [item.strip() for item in text.split("|") if item.strip()]


def split_blockers(value: Any) -> List[str]:
    text = normalize_text(value)
    if not text:
        return []
    return [part.strip() for part in text.split("|") if part.strip()]


def read_csv_rows(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def collect_log_index(log_payload: Dict[str, Any]) -> Dict[str, Any]:
    logs = log_payload.get("logs", [])
    by_slug: Dict[str, Dict[str, Any]] = {}
    for log in logs:
        slug = normalize_text(log.get("incident_slug_from_log"))
        if not slug:
            continue
        entry = by_slug.setdefault(
            slug,
            {
                "logs": [],
                "all_signatures": set(),
                "latest_run_directory": "",
                "latest_log": None,
            },
        )
        entry["logs"].append(log)
        for signature in log.get("signatures", []) or []:
            entry["all_signatures"].add(signature)
        run_directory = normalize_text(log.get("run_directory"))
        latest_run_directory = normalize_text(entry["latest_run_directory"])
        if run_directory >= latest_run_directory:
            entry["latest_run_directory"] = run_directory
            entry["latest_log"] = log
    for slug, entry in by_slug.items():
        entry["all_signatures"] = sorted(entry["all_signatures"])
        entry["log_count"] = len(entry["logs"])
    return by_slug


def add_field_evidence(evidence: List[Dict[str, Any]], row: Dict[str, Any], field: str, reason: str) -> None:
    if field not in row:
        return
    value = row.get(field)
    text = normalize_text(value)
    if text == "":
        return
    evidence.append(
        {
            "source_type": "normalized_cases.csv",
            "field": field,
            "value": value,
            "reason": reason,
        }
    )


def add_log_evidence(
    evidence: List[Dict[str, Any]],
    slug: str,
    log_index_entry: Optional[Dict[str, Any]],
    reason: str,
    matched_signatures: Optional[Sequence[str]] = None,
) -> None:
    if not log_index_entry:
        return
    latest_log = log_index_entry.get("latest_log") or {}
    if matched_signatures:
        evidence.append(
            {
                "source_type": "parsed_logs.json",
                "incident_slug": slug,
                "path": latest_log.get("path"),
                "run_directory": latest_log.get("run_directory"),
                "status": latest_log.get("status"),
                "matched_signatures": list(matched_signatures),
                "reason": reason,
            }
        )


def contains_any(texts: Sequence[str], patterns: Sequence[re.Pattern[str]]) -> List[str]:
    matched: List[str] = []
    for text in texts:
        for pattern in patterns:
            if pattern.search(text):
                matched.append(pattern.pattern)
    return sorted(set(matched))


def taxonomy_rules() -> List[Dict[str, Any]]:
    return [
        {
            "precedence": 1,
            "label": "verified_replay",
            "description": "Successful replay is the strongest outcome and overrides stale blocker metadata.",
            "match_if_any": [
                "verified == True",
                "current_replay_status == 'verified'",
                "latest_log_status == 'verified'",
                "latest_log_signatures contains 'verified_replay'",
            ],
        },
        {
            "precedence": 2,
            "label": "non_evm_or_harness_out_of_scope",
            "description": "Cases explicitly outside the EVM replay harness or requiring a non-EVM harness are separated from ordinary implementation gaps.",
            "match_if_any": [
                "needs_non_evm_harness == True",
                "replay_scope == 'non_evm_out_of_scope'",
                "chain in {'eos','sui','terra','solana','bitcoin'}",
            ],
        },
        {
            "precedence": 3,
            "label": "archive_state_failure",
            "description": "Archive-state availability issues apply when the active evidence points to missing historical state and there is no stronger current-run execution-revert signature.",
            "match_if_any": [
                "primary_blocker_label == 'archive_state_unavailable'",
                "needs_archive_rpc == True",
                "blocker_labels contains 'archive_state_unavailable'",
                "latest_log_signatures contains 'archive_state_unavailable'",
                "current log text matches archive-state regex",
                "AND latest evidence does not already show a post-fork execution revert",
            ],
        },
        {
            "precedence": 4,
            "label": "fork_backend_failure",
            "description": "Fork initialization and backend/RPC plumbing failures are distinguished from archive-state gaps and post-fork execution bugs.",
            "match_if_any": [
                "latest_log_signatures contains backend/fork signature such as 'fork_not_initialized'",
                "current log text matches fork/backend regex",
            ],
        },
        {
            "precedence": 5,
            "label": "post_fork_execution_revert",
            "description": "The fork was created and the replay reached contract execution, but execution reverted or overflowed.",
            "match_if_any": [
                "latest_log_signatures contains execution-revert signature",
                "latest log fail reasons match revert/overflow/panic regex",
            ],
        },
        {
            "precedence": 6,
            "label": "assertion_or_harness_gap",
            "description": "Residual implemented failures not explained by archive, backend, or execution revert are treated as harness/assertion gaps.",
            "match_if_any": [
                "primary_blocker_label == 'replay_assertion_or_execution_failure'",
                "implemented test exists and replay failed without a stronger rule",
                "metadata test failed or provenance indicates assertion/harness mismatch",
            ],
        },
        {
            "precedence": 7,
            "label": "replay_not_implemented",
            "description": "Replay coverage is missing because the test logic was not implemented yet.",
            "match_if_any": [
                "primary_blocker_label == 'replay_test_not_implemented'",
                "implementation_status == 'not_implemented'",
                "current_replay_status == 'no_test'",
                "needs_replay_logic == True",
                "has_replay_test == False",
            ],
        },
        {
            "precedence": 8,
            "label": "assertion_or_harness_gap",
            "description": "Fallback catch-all to guarantee a single label when the case is implemented but evidence is incomplete.",
            "match_if_any": [
                "fallback when no earlier rule matches",
            ],
        },
    ]


ARCHIVE_PATTERNS = [
    re.compile(r"historical state .* is not available", re.IGNORECASE),
    re.compile(r"archive state", re.IGNORECASE),
    re.compile(r"missing trie node", re.IGNORECASE),
]

FORK_BACKEND_PATTERNS = [
    re.compile(r"fork id not initialized", re.IGNORECASE),
    re.compile(r"createfork", re.IGNORECASE),
    re.compile(r"backend", re.IGNORECASE),
    re.compile(r"failed to send/recv", re.IGNORECASE),
]

EXECUTION_REVERT_PATTERNS = [
    re.compile(r"safemath", re.IGNORECASE),
    re.compile(r"overflow", re.IGNORECASE),
    re.compile(r"underflow", re.IGNORECASE),
    re.compile(r"\bpanic\b", re.IGNORECASE),
    re.compile(r"\brevert(ed)?\b", re.IGNORECASE),
    re.compile(r"assertion", re.IGNORECASE),
]

KNOWN_NON_EVM_CHAINS = {"eos", "sui", "terra", "solana", "bitcoin"}
EXECUTION_SIGNATURE_PATTERNS = ("assertion_or_execution_failure", "overflow", "revert", "panic")
FORK_BACKEND_SIGNATURES = {"fork_not_initialized", "backend_transport_failure", "rpc_transport_failure"}


def extract_latest_signatures(row: Dict[str, Any]) -> List[str]:
    values = ensure_list(row.get("latest_log_signatures"))
    return [normalize_text(item) for item in values if normalize_text(item)]


def extract_log_texts(log_index_entry: Optional[Dict[str, Any]]) -> List[str]:
    if not log_index_entry:
        return []
    latest_log = log_index_entry.get("latest_log") or {}
    texts: List[str] = []
    for field in ("error_lines", "fail_reasons", "signatures"):
        value = latest_log.get(field)
        if isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    texts.extend(normalize_text(v) for v in item.values())
                else:
                    texts.append(normalize_text(item))
    return [text for text in texts if text]


def classify_case(row: Dict[str, Any], log_index_entry: Optional[Dict[str, Any]]) -> Tuple[str, Dict[str, Any]]:
    slug = normalize_text(row.get("canonical_slug"))
    evidence: List[Dict[str, Any]] = []
    latest_signatures = extract_latest_signatures(row)
    all_log_signatures = list((log_index_entry or {}).get("all_signatures", []))
    latest_log_texts = extract_log_texts(log_index_entry)

    verified = parse_bool(row.get("verified")) is True
    if (
        verified
        or normalize_lower(row.get("current_replay_status")) == "verified"
        or normalize_lower(row.get("latest_log_status")) == "verified"
        or "verified_replay" in latest_signatures
    ):
        for field in ("verified", "current_replay_status", "latest_log_status", "latest_log_signatures"):
            add_field_evidence(evidence, row, field, "Verified replay rule matched.")
        add_log_evidence(evidence, slug, log_index_entry, "Verified replay signature observed in parsed logs.", ["verified_replay"])
        return "verified_replay", {"matched_rule_precedence": 1, "evidence": evidence}

    chain = normalize_lower(row.get("chain"))
    if (
        parse_bool(row.get("needs_non_evm_harness")) is True
        or normalize_lower(row.get("replay_scope")) == "non_evm_out_of_scope"
        or chain in KNOWN_NON_EVM_CHAINS
    ):
        for field in ("needs_non_evm_harness", "replay_scope", "chain"):
            add_field_evidence(evidence, row, field, "Out-of-scope harness rule matched.")
        return "non_evm_or_harness_out_of_scope", {"matched_rule_precedence": 2, "evidence": evidence}

    archive_regex_hits = contains_any(latest_log_texts, ARCHIVE_PATTERNS)
    execution_regex_hits = contains_any(latest_log_texts, EXECUTION_REVERT_PATTERNS)
    current_run_execution_override = (
        any(any(marker in signature for marker in EXECUTION_SIGNATURE_PATTERNS) for signature in latest_signatures)
        or bool(execution_regex_hits)
    )
    if (
        not current_run_execution_override
        and (
            normalize_lower(row.get("primary_blocker_label")) == "archive_state_unavailable"
            or parse_bool(row.get("needs_archive_rpc")) is True
            or "archive_state_unavailable" in split_blockers(row.get("blocker_labels"))
            or "archive_state_unavailable" in latest_signatures
            or archive_regex_hits
        )
    ):
        for field in ("primary_blocker_label", "needs_archive_rpc", "blocker_labels", "latest_log_signatures"):
            add_field_evidence(evidence, row, field, "Archive-state failure rule matched.")
        add_log_evidence(
            evidence,
            slug,
            log_index_entry,
            "Archive-state signatures or error text matched.",
            ["archive_state_unavailable"] if "archive_state_unavailable" in all_log_signatures or "archive_state_unavailable" in latest_signatures else archive_regex_hits,
        )
        return "archive_state_failure", {"matched_rule_precedence": 3, "evidence": evidence}

    fork_backend_regex_hits = contains_any(latest_log_texts, FORK_BACKEND_PATTERNS)
    if (
        any(signature in latest_signatures for signature in FORK_BACKEND_SIGNATURES)
        or fork_backend_regex_hits
    ):
        add_field_evidence(evidence, row, "latest_log_signatures", "Fork/backend failure rule matched.")
        add_log_evidence(
            evidence,
            slug,
            log_index_entry,
            "Fork initialization or backend transport signatures matched.",
            [sig for sig in latest_signatures if sig in FORK_BACKEND_SIGNATURES] or fork_backend_regex_hits,
        )
        return "fork_backend_failure", {"matched_rule_precedence": 4, "evidence": evidence}

    if (
        any(any(marker in signature for marker in EXECUTION_SIGNATURE_PATTERNS) for signature in latest_signatures)
        or execution_regex_hits
    ):
        add_field_evidence(evidence, row, "latest_log_signatures", "Post-fork execution revert rule matched.")
        add_field_evidence(evidence, row, "primary_blocker_label", "Current normalized blocker remains an execution failure.")
        add_log_evidence(
            evidence,
            slug,
            log_index_entry,
            "Execution revert/overflow signatures matched.",
            latest_signatures or execution_regex_hits,
        )
        return "post_fork_execution_revert", {"matched_rule_precedence": 5, "evidence": evidence}

    if (
        normalize_lower(row.get("primary_blocker_label")) == "replay_assertion_or_execution_failure"
        or (
            parse_bool(row.get("has_replay_test")) is True
            and normalize_lower(row.get("current_replay_status")) == "failed"
        )
        or (
            parse_bool(row.get("metadata_passed")) is False
            and parse_bool(row.get("has_replay_test")) is True
        )
    ):
        for field in ("primary_blocker_label", "has_replay_test", "current_replay_status", "metadata_passed"):
            add_field_evidence(evidence, row, field, "Assertion or harness gap rule matched.")
        return "assertion_or_harness_gap", {"matched_rule_precedence": 6, "evidence": evidence}

    if (
        normalize_lower(row.get("primary_blocker_label")) == "replay_test_not_implemented"
        or normalize_lower(row.get("implementation_status")) == "not_implemented"
        or normalize_lower(row.get("current_replay_status")) == "no_test"
        or parse_bool(row.get("needs_replay_logic")) is True
        or parse_bool(row.get("has_replay_test")) is False
    ):
        for field in ("primary_blocker_label", "implementation_status", "current_replay_status", "needs_replay_logic", "has_replay_test"):
            add_field_evidence(evidence, row, field, "Replay not implemented rule matched.")
        return "replay_not_implemented", {"matched_rule_precedence": 7, "evidence": evidence}

    for field in ("implementation_status", "current_replay_status", "primary_blocker_label", "blocker_labels"):
        add_field_evidence(evidence, row, field, "Fallback assertion/harness label applied.")
    return "assertion_or_harness_gap", {"matched_rule_precedence": 8, "evidence": evidence}


def build_research_seeds(label_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seeds: List[Dict[str, Any]] = []
    contradictory_verified = []
    for row in label_rows:
        if row["taxonomy_label"] == "verified_replay" and "archive_state_unavailable" in row["blocker_labels_list"]:
            contradictory_verified.append(row)
    if contradictory_verified:
        slugs = sorted(item["canonical_slug"] for item in contradictory_verified)
        seeds.append(
            {
                "title": "Verified replay can coexist with stale archive-state blocker metadata",
                "summary": "At least one incident was successfully verified in the latest replay while normalized blocker fields still retained an archive-state blocker from earlier attempts. This suggests blocker metadata can lag behind final replay outcomes and should be versioned by run recency.",
                "seed_type": "contradiction",
                "trigger": {
                    "taxonomy_label": "verified_replay",
                    "stale_blocker": "archive_state_unavailable",
                    "cases": slugs,
                },
                "follow_up_questions": [
                    "Should blocker labels be recomputed from the latest successful run instead of unioning prior failures?",
                    "How often do historical RPC failures disappear after retrying with a different endpoint or later run?",
                ],
                "tags": ["taxonomy", "replay-provenance", "blocker-drift", "blockchain-security"],
                "confidence": "medium",
                "evidence_paths": [
                    "taxonomy_labels.csv",
                    "taxonomy_evidence.json",
                    "../task_01/normalized_cases.csv",
                    "../task_01/parsed_logs.json",
                ],
            }
        )
    return seeds


def write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=False)
        handle.write("\n")


def write_csv(path: Path, rows: List[Dict[str, Any]], fieldnames: Sequence[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames))
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def main() -> int:
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    project_root = script_path.parents[3]
    normalized_csv_path = task_dir.parent / "task_01" / "normalized_cases.csv"
    parsed_logs_path = task_dir.parent / "task_01" / "parsed_logs.json"

    safe_print(f"[taxonomy] task_dir={task_dir}")
    safe_print(f"[taxonomy] normalized_csv={normalized_csv_path}")
    safe_print(f"[taxonomy] parsed_logs={parsed_logs_path}")

    if not normalized_csv_path.exists():
        raise FileNotFoundError(f"Missing input CSV: {normalized_csv_path}")
    if not parsed_logs_path.exists():
        raise FileNotFoundError(f"Missing input JSON: {parsed_logs_path}")

    rows = read_csv_rows(normalized_csv_path)
    log_payload = read_json(parsed_logs_path)
    log_index = collect_log_index(log_payload)
    safe_print(f"[taxonomy] loaded_cases={len(rows)} loaded_log_slugs={len(log_index)}")

    labeled_rows: List[Dict[str, Any]] = []
    evidence_rows: List[Dict[str, Any]] = []
    label_counts: Counter[str] = Counter()
    unlabeled_case_ids: List[str] = []
    multiple_label_case_ids: List[str] = []

    for row in rows:
        case_id = normalize_text(row.get("case_id"))
        slug = normalize_text(row.get("canonical_slug"))
        blocker_labels_list = split_blockers(row.get("blocker_labels"))
        label, trace = classify_case(row, log_index.get(slug))
        if not label:
            unlabeled_case_ids.append(case_id)
            continue
        labeled_rows.append(
            {
                "case_id": case_id,
                "canonical_name": normalize_text(row.get("canonical_name")),
                "canonical_slug": slug,
                "chain": normalize_text(row.get("chain")),
                "taxonomy_label": label,
                "matched_rule_precedence": trace["matched_rule_precedence"],
                "current_replay_status": normalize_text(row.get("current_replay_status")),
                "implementation_status": normalize_text(row.get("implementation_status")),
                "primary_blocker_label": normalize_text(row.get("primary_blocker_label")),
                "blocker_labels": normalize_text(row.get("blocker_labels")),
                "latest_log_signatures": json.dumps(extract_latest_signatures(row)),
                "blocker_labels_list": blocker_labels_list,
            }
        )
        evidence_rows.append(
            {
                "case_id": case_id,
                "canonical_slug": slug,
                "taxonomy_label": label,
                "matched_rule_precedence": trace["matched_rule_precedence"],
                "evidence": trace["evidence"],
                "all_log_signatures_for_slug": list((log_index.get(slug) or {}).get("all_signatures", [])),
                "latest_log_path": ((log_index.get(slug) or {}).get("latest_log") or {}).get("path"),
            }
        )
        label_counts[label] += 1
        safe_print(f"[taxonomy] classified slug={slug} label={label}")

    case_counts = Counter(row["case_id"] for row in labeled_rows)
    multiple_label_case_ids = sorted(case_id for case_id, count in case_counts.items() if count != 1)

    taxonomy_labels_csv_rows = []
    for row in labeled_rows:
        out_row = dict(row)
        out_row.pop("blocker_labels_list", None)
        taxonomy_labels_csv_rows.append(out_row)

    write_csv(
        task_dir / "taxonomy_labels.csv",
        taxonomy_labels_csv_rows,
        [
            "case_id",
            "canonical_name",
            "canonical_slug",
            "chain",
            "taxonomy_label",
            "matched_rule_precedence",
            "current_replay_status",
            "implementation_status",
            "primary_blocker_label",
            "blocker_labels",
            "latest_log_signatures",
        ],
    )

    write_json(
        task_dir / "taxonomy_evidence.json",
        {
            "generated_at": utc_now_iso(),
            "source_files": {
                "normalized_cases_csv": str(normalized_csv_path),
                "parsed_logs_json": str(parsed_logs_path),
            },
            "cases": evidence_rows,
        },
    )

    write_json(
        task_dir / "taxonomy_rules.json",
        {
            "generated_at": utc_now_iso(),
            "project_root": str(project_root),
            "task_dir": str(task_dir),
            "input_files": {
                "normalized_cases_csv": str(normalized_csv_path),
                "parsed_logs_json": str(parsed_logs_path),
            },
            "taxonomy_labels": [
                "verified_replay",
                "archive_state_failure",
                "fork_backend_failure",
                "post_fork_execution_revert",
                "assertion_or_harness_gap",
                "replay_not_implemented",
                "non_evm_or_harness_out_of_scope",
            ],
            "precedence_rules": taxonomy_rules(),
            "log_signature_notes": {
                "archive_signatures": ["archive_state_unavailable"],
                "fork_backend_signatures": sorted(FORK_BACKEND_SIGNATURES),
                "execution_revert_signatures": list(EXECUTION_SIGNATURE_PATTERNS),
            },
        },
    )

    research_seeds = build_research_seeds(labeled_rows)
    if research_seeds:
        seed_payload: Any = research_seeds[0] if len(research_seeds) == 1 else research_seeds
        seed_path = task_dir / ("research_seed.json" if len(research_seeds) == 1 else "research_seeds.json")
        write_json(seed_path, seed_payload)
        safe_print(f"[taxonomy] wrote_research_seed={seed_path.name}")

    results = {
        "generated_at": utc_now_iso(),
        "project_root": str(project_root),
        "task_dir": str(task_dir),
        "input_files": {
            "normalized_cases_csv": str(normalized_csv_path),
            "parsed_logs_json": str(parsed_logs_path),
        },
        "output_files": {
            "taxonomy_rules_json": "taxonomy_rules.json",
            "taxonomy_labels_csv": "taxonomy_labels.csv",
            "taxonomy_evidence_json": "taxonomy_evidence.json",
        },
        "case_count": len(rows),
        "labeled_case_count": len(labeled_rows),
        "unique_case_count_in_output": len(case_counts),
        "label_counts": dict(sorted(label_counts.items())),
        "unlabeled_case_ids": unlabeled_case_ids,
        "multiple_label_case_ids": multiple_label_case_ids,
        "all_cases_labeled_exactly_once": len(unlabeled_case_ids) == 0 and len(multiple_label_case_ids) == 0 and len(labeled_rows) == len(rows),
        "research_seeds": research_seeds,
    }
    write_json(task_dir / "results.json", results)

    if unlabeled_case_ids or multiple_label_case_ids:
        safe_print("[taxonomy] classification completeness check failed", file=sys.stderr)
        return 1

    safe_print("[taxonomy] completed successfully")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "generated_at": utc_now_iso(),
            "status": "error",
            "error_type": type(exc).__name__,
            "error_message": str(exc),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"[taxonomy] fatal_error={type(exc).__name__}: {exc}", file=sys.stderr)
        raise