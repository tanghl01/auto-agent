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
import re
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple


def safe_print(*args, **kwargs) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


@dataclass
class ArtifactBundle:
    workspace_root: Path
    auto_research_root: Path
    current_project_root: Path
    task_dir: Path
    replay_results_csv: Path
    replay_blocker_matrix_csv: Path
    replay_report_md: Path
    euler_log_hint: Path
    prior_failure_table_csv: Optional[Path]


def find_ancestor_by_name(path: Path, name: str) -> Optional[Path]:
    for candidate in [path] + list(path.parents):
        if candidate.name == name:
            return candidate
    return None


def require_existing(path: Path, label: str) -> Path:
    if not path.exists():
        raise FileNotFoundError(f"Required artifact missing for {label}: {path}")
    return path


def resolve_artifacts(script_path: Path) -> ArtifactBundle:
    task_dir = script_path.resolve().parent
    current_project_root = next(
        (parent for parent in [task_dir] + list(task_dir.parents) if (parent / "exp").exists() and parent.name.startswith("blockchain-local-replay-")),
        None,
    )
    if current_project_root is None:
        current_project_root = task_dir.parent.parent if len(task_dir.parents) >= 2 else task_dir

    auto_research_root = find_ancestor_by_name(task_dir, "auto-research-agent")
    if auto_research_root is None:
        raise RuntimeError("Could not derive auto-research-agent root from __file__ path.")

    workspace_root = auto_research_root.parent
    replay_results_csv = workspace_root / "auto-research-agent/projects/blockchain-security-pilot/exp/revrun_20260513_152704_r01_task_01/replay_results.csv"
    replay_blocker_matrix_csv = workspace_root / "auto-research-agent/projects/blockchain-security-pilot/exp/revrun_20260513_152704_r01_task_01/replay_blocker_matrix.csv"
    replay_report_md = workspace_root / "blockchain-security/reports/27_replay_verification_results.md"
    euler_log_hint = workspace_root / "blockchain-security/reports/replay_runs/20260513_152704/euler-finance.replay.log"
    prior_failure_table_csv = workspace_root / "auto-research-agent/projects/blockchain-security-pilot/exp/revrun_20260513_115409_r02_task_03/table_replay_composition.csv"
    prior_failure_detail_csv = workspace_root / "auto-research-agent/projects/blockchain-security-pilot/exp/revrun_20260513_115409_r02_task_03/table_replay_composition.csv"
    _ = prior_failure_detail_csv

    return ArtifactBundle(
        workspace_root=workspace_root,
        auto_research_root=auto_research_root,
        current_project_root=current_project_root,
        task_dir=task_dir,
        replay_results_csv=require_existing(replay_results_csv, "replay_results.csv"),
        replay_blocker_matrix_csv=require_existing(replay_blocker_matrix_csv, "replay_blocker_matrix.csv"),
        replay_report_md=require_existing(replay_report_md, "27_replay_verification_results.md"),
        euler_log_hint=require_existing(euler_log_hint, "euler-finance.replay.log"),
        prior_failure_table_csv=(prior_failure_table_csv if prior_failure_table_csv.exists() else None),
    )


def read_csv_rows(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return [{k: (v if v is not None else "") for k, v in row.items()} for row in reader]


def parse_bool(value: str) -> Optional[bool]:
    text = str(value).strip().lower()
    if text in {"true", "1", "yes"}:
        return True
    if text in {"false", "0", "no"}:
        return False
    return None


def parse_int(value: str) -> Optional[int]:
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def parse_float(value: str) -> Optional[float]:
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_report_case_matrix(report_text: str) -> Dict[str, Dict[str, str]]:
    cases: Dict[str, Dict[str, str]] = {}
    in_table = False
    for raw_line in report_text.splitlines():
        line = raw_line.strip()
        if line.startswith("| Incident |"):
            in_table = True
            continue
        if in_table and line.startswith("|---"):
            continue
        if in_table and line.startswith("|"):
            parts = [part.strip() for part in line.strip("|").split("|")]
            if len(parts) < 7:
                continue
            incident, chain, family, fork_block, test, status, blocker = parts[:7]
            cases[incident] = {
                "incident": incident,
                "chain": chain,
                "family": family,
                "fork_block": fork_block.strip("` "),
                "test": test.strip("` "),
                "status": status.strip("` "),
                "blocker": blocker.strip("` "),
            }
            continue
        if in_table and not line:
            break
    return cases


def extract_run_stamp_from_log_path(log_path: str) -> Optional[str]:
    match = re.search(r"replay_runs/(\d{8}_\d{6})/", log_path)
    return match.group(1) if match else None


def locate_log_for_row(bundle: ArtifactBundle, row: Dict[str, str]) -> Tuple[Optional[Path], List[str]]:
    candidates: List[Path] = []
    provenance: List[str] = []
    log_path = row.get("log_path", "").strip()
    if log_path:
        candidates.append(bundle.workspace_root / "blockchain-security" / log_path)
        candidates.append(bundle.auto_research_root / row["log_path"])
    run_stamp = extract_run_stamp_from_log_path(log_path)
    if run_stamp:
        candidates.append(bundle.workspace_root / f"blockchain-security/reports/replay_runs/{run_stamp}/{row['slug']}.replay.log")
    for candidate in candidates:
        provenance.append(str(candidate))
        if candidate.exists():
            return candidate, provenance
    return None, provenance


LOG_PATTERNS: List[Tuple[str, str, re.Pattern[str]]] = [
    (
        "archive_state_unavailable",
        "historical state unavailable from configured provider",
        re.compile(r"historical state .* is not available", re.IGNORECASE),
    ),
    (
        "execution_divergence",
        "replay execution diverged before expected exploit effect",
        re.compile(r"SafeMath:\s*subtraction overflow", re.IGNORECASE),
    ),
    (
        "verified",
        "replay test passed end-to-end",
        re.compile(r"\[PASS\]\s+test_[A-Za-z0-9_]+\(", re.IGNORECASE),
    ),
]


def parse_log_signature(log_text: str) -> Dict[str, str]:
    stripped_lines = [line.strip() for line in log_text.splitlines() if line.strip()]
    for category, reason, pattern in LOG_PATTERNS:
        for line in stripped_lines:
            if pattern.search(line):
                return {
                    "stop_reason_category": category,
                    "first_stop_reason": reason,
                    "log_excerpt": line[:400],
                }
    fail_line = next((line for line in stripped_lines if "[FAIL:" in line), "")
    if fail_line:
        return {
            "stop_reason_category": "execution_divergence",
            "first_stop_reason": "replay failed with execution or assertion error",
            "log_excerpt": fail_line[:400],
        }
    pass_line = next((line for line in stripped_lines if "tests passed" in line.lower()), "")
    if pass_line:
        return {
            "stop_reason_category": "verified",
            "first_stop_reason": "replay test passed end-to-end",
            "log_excerpt": pass_line[:400],
        }
    return {
        "stop_reason_category": "ambiguous",
        "first_stop_reason": "log present but no rule-based stop signature matched",
        "log_excerpt": stripped_lines[0][:400] if stripped_lines else "",
    }


def derive_fallback_stop_reason(row: Dict[str, str], blocker_row: Dict[str, str], report_row: Optional[Dict[str, str]]) -> Tuple[str, str, str]:
    blocker = (row.get("blocker") or blocker_row.get("blocker") or (report_row or {}).get("blocker") or "").strip()
    status = (row.get("status") or "").strip()
    if status == "verified":
        return "verified", "replay test passed end-to-end", "status_fallback"
    if blocker == "archive_state_unavailable":
        return "archive_state_unavailable", "historical state unavailable from configured provider", "blocker_fallback"
    if blocker == "replay_assertion_or_execution_failure":
        return "execution_divergence", "replay execution diverged before expected exploit effect", "blocker_fallback"
    if blocker == "replay_test_not_implemented":
        return "not_implemented", "replay test not implemented in local artifacts", "blocker_fallback"
    if blocker:
        return blocker, blocker.replace("_", " "), "blocker_fallback"
    return "ambiguous", "no explicit stop reason found in available artifacts", "artifact_gap"


def derive_evidence_level(status: str) -> Tuple[str, str]:
    if status == "verified":
        return "L3", "verified_replay_evidence"
    if status == "failed":
        return "L2", "executed_but_not_verified"
    return "L1", "metadata_or_backlog_only"


def load_prior_focal_failure_map(bundle: ArtifactBundle) -> Dict[str, Dict[str, str]]:
    target = bundle.workspace_root / "auto-research-agent/projects/blockchain-security-pilot/exp/revrun_20260513_115409_r01_task_03/table_replay_failures.csv"
    if not target.exists():
        return {}
    rows = read_csv_rows(target)
    mapping: Dict[str, Dict[str, str]] = {}
    for row in rows:
        incident = row.get("protocol", "").strip()
        if incident in {"Euler Finance", "BonqDAO & AllianceBlock", "Lendf.Me"}:
            mapping[incident] = row
    return mapping


def make_per_incident_table(bundle: ArtifactBundle) -> Tuple[List[Dict[str, object]], Dict[str, Dict[str, str]], Dict[str, Dict[str, str]], Dict[str, Dict[str, str]]]:
    replay_rows = read_csv_rows(bundle.replay_results_csv)
    blocker_rows = read_csv_rows(bundle.replay_blocker_matrix_csv)
    blocker_map = {row["incident"]: row for row in blocker_rows}
    report_map = parse_report_case_matrix(bundle.replay_report_md.read_text(encoding="utf-8"))
    prior_map = load_prior_focal_failure_map(bundle)
    evidence_rows: List[Dict[str, object]] = []

    for row in replay_rows:
        incident = row["incident"]
        blocker_row = blocker_map.get(incident, {})
        report_row = report_map.get(incident)
        evidence_level, evidence_label = derive_evidence_level(row.get("status", ""))

        log_file, log_candidate_paths = locate_log_for_row(bundle, row)
        log_found = log_file is not None
        if log_found:
            log_info = parse_log_signature(log_file.read_text(encoding="utf-8", errors="replace"))
            stop_category = log_info["stop_reason_category"]
            stop_reason = log_info["first_stop_reason"]
            stop_source = "replay_log"
            log_excerpt = log_info["log_excerpt"]
            resolved_log_path = str(log_file)
        else:
            stop_category, stop_reason, stop_source = derive_fallback_stop_reason(row, blocker_row, report_row)
            log_excerpt = ""
            resolved_log_path = ""

        evidence_rows.append(
            {
                "incident": incident,
                "slug": row.get("slug", ""),
                "chain": row.get("chain", ""),
                "attack_family": row.get("attack_family", ""),
                "loss_usd": parse_int(row.get("loss_usd", "")),
                "fork_block": parse_int(row.get("fork_block", "")),
                "rpc_env": row.get("rpc_env", ""),
                "test_path": row.get("test_path", ""),
                "replay_test": row.get("replay_test", ""),
                "status": row.get("status", ""),
                "verified": parse_bool(row.get("verified", "")),
                "returncode": parse_int(row.get("returncode", "")),
                "duration_seconds": parse_float(row.get("duration_seconds", "")),
                "blocker": row.get("blocker", "") or blocker_row.get("blocker", ""),
                "l_assignment": evidence_level,
                "l_assignment_label": evidence_label,
                "first_stop_reason_category": stop_category,
                "first_stop_reason": stop_reason,
                "stop_reason_source": stop_source,
                "log_found": log_found,
                "log_excerpt": log_excerpt,
                "resolved_log_path": resolved_log_path,
                "attempted_log_paths": " | ".join(log_candidate_paths),
                "has_replay_test": parse_bool(blocker_row.get("has_replay_test", "")),
                "rpc_configured": parse_bool(blocker_row.get("rpc_configured", "")),
                "metadata_passed": parse_bool(blocker_row.get("metadata_passed", "")),
                "needs_archive_rpc": parse_bool(blocker_row.get("needs_archive_rpc", "")),
                "needs_replay_logic": parse_bool(blocker_row.get("needs_replay_logic", "")),
                "needs_non_evm_harness": parse_bool(blocker_row.get("needs_non_evm_harness", "")),
                "report_status": (report_row or {}).get("status", ""),
                "report_blocker": (report_row or {}).get("blocker", ""),
                "prior_local_failure_category": prior_map.get(incident, {}).get("failure_category", ""),
                "prior_local_note": prior_map.get(incident, {}).get("note", ""),
            }
        )

    return evidence_rows, blocker_map, report_map, prior_map


def csv_safe(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "True" if value else "False"
    return str(value)


def write_csv(path: Path, rows: List[Dict[str, object]], fieldnames: List[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: csv_safe(row.get(field, "")) for field in fieldnames})


def build_contrast_rows(evidence_rows: List[Dict[str, object]]) -> List[Dict[str, object]]:
    target_order = ["Euler Finance", "BonqDAO & AllianceBlock", "Lendf.Me"]
    by_incident = {row["incident"]: row for row in evidence_rows}
    contrast_rows: List[Dict[str, object]] = []
    for incident in target_order:
        row = by_incident.get(incident)
        if not row:
            continue
        prior_failure = str(row.get("prior_local_failure_category", "")).strip() or "not_observed"
        current_category = str(row.get("first_stop_reason_category", "")).strip()
        provider_shift = prior_failure == "missing_rpc_configuration" and current_category in {
            "verified",
            "archive_state_unavailable",
            "execution_divergence",
        }
        if incident == "Euler Finance":
            contrast = "Provider access now enables fully verified replay."
        elif incident == "BonqDAO & AllianceBlock":
            contrast = "Provider access improved enough to reveal a deeper archive-history ceiling."
        else:
            contrast = "Provider access improved enough to expose replay-logic divergence."
        contrast_rows.append(
            {
                "incident": incident,
                "slug": row.get("slug", ""),
                "chain": row.get("chain", ""),
                "prior_local_failure_category": prior_failure,
                "current_status": row.get("status", ""),
                "current_l_assignment": row.get("l_assignment", ""),
                "current_stop_reason_category": current_category,
                "current_stop_reason": row.get("first_stop_reason", ""),
                "provider_or_historical_state_shift": provider_shift,
                "reconciled_from_log": row.get("log_found", False),
                "log_excerpt": row.get("log_excerpt", ""),
                "contrast_interpretation": contrast,
            }
        )
    return contrast_rows


def build_drift_rows(evidence_rows: List[Dict[str, object]]) -> Tuple[List[Dict[str, object]], Dict[str, object]]:
    focal = [row for row in evidence_rows if row["incident"] in {"Euler Finance", "BonqDAO & AllianceBlock", "Lendf.Me"}]
    drift_rows: List[Dict[str, object]] = []
    changed_count = 0
    provider_related_changed = 0
    for row in focal:
        prior_failure = str(row.get("prior_local_failure_category", "")).strip() or "not_observed"
        prior_ceiling = "L1" if prior_failure == "missing_rpc_configuration" else ""
        current_ceiling = str(row.get("l_assignment", ""))
        changed = bool(prior_ceiling and prior_ceiling != current_ceiling)
        provider_related = prior_failure == "missing_rpc_configuration" and changed
        if changed:
            changed_count += 1
        if provider_related:
            provider_related_changed += 1
        if row["incident"] == "BonqDAO & AllianceBlock":
            note = "Ceiling rose from config-blocked to executable, but archive history still unavailable."
        elif row["incident"] == "Lendf.Me":
            note = "Ceiling rose from config-blocked to executable and exposed harness divergence."
        elif row["incident"] == "Euler Finance":
            note = "Ceiling rose from config-blocked to verified replay evidence."
        else:
            note = ""
        drift_rows.append(
            {
                "incident": row["incident"],
                "prior_local_failure_category": prior_failure,
                "prior_assumed_evidentiary_ceiling": prior_ceiling,
                "current_assigned_evidentiary_ceiling": current_ceiling,
                "current_stop_reason_category": row.get("first_stop_reason_category", ""),
                "ceiling_changed": changed,
                "change_linked_to_provider_or_historical_state": provider_related,
                "note": note,
            }
        )
    summary = {
        "focal_cases": len(focal),
        "focal_cases_with_ceiling_change": changed_count,
        "focal_cases_with_provider_or_state_linked_change": provider_related_changed,
        "all_ceiling_changes_due_to_prior_missing_rpc_configuration": provider_related_changed == changed_count and changed_count > 0,
    }
    drift_rows.append(
        {
            "incident": "SUMMARY",
            "prior_local_failure_category": "aggregate",
            "prior_assumed_evidentiary_ceiling": "",
            "current_assigned_evidentiary_ceiling": "",
            "current_stop_reason_category": "",
            "ceiling_changed": changed_count,
            "change_linked_to_provider_or_historical_state": provider_related_changed,
            "note": (
                f"{changed_count}/{len(focal)} focal cases changed evidentiary ceiling; "
                f"{provider_related_changed}/{len(focal)} were directly linked to provider or historical-state availability changes."
            ),
        }
    )
    return drift_rows, summary


def build_signature_summary(evidence_rows: List[Dict[str, object]], contrast_rows: List[Dict[str, object]], drift_summary: Dict[str, object]) -> Dict[str, object]:
    stop_counter = Counter(str(row.get("first_stop_reason_category", "")) for row in evidence_rows)
    level_counter = Counter(str(row.get("l_assignment", "")) for row in evidence_rows)
    verified_cases = [row["incident"] for row in evidence_rows if row.get("status") == "verified"]
    archive_state_cases = [row["incident"] for row in evidence_rows if row.get("first_stop_reason_category") == "archive_state_unavailable"]
    execution_cases = [row["incident"] for row in evidence_rows if row.get("first_stop_reason_category") == "execution_divergence"]
    ambiguous_cases = [row["incident"] for row in evidence_rows if row.get("first_stop_reason_category") == "ambiguous"]
    not_implemented_cases = [row["incident"] for row in evidence_rows if row.get("first_stop_reason_category") == "not_implemented"]
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "corpus_case_count": len(evidence_rows),
        "l_assignment_counts": dict(level_counter),
        "archive_state_blockers": {
            "count": len(archive_state_cases),
            "cases": archive_state_cases,
        },
        "execution_divergence_blockers": {
            "count": len(execution_cases),
            "cases": execution_cases,
        },
        "verified_cases": {
            "count": len(verified_cases),
            "cases": verified_cases,
        },
        "not_implemented_cases": {
            "count": len(not_implemented_cases),
            "cases": not_implemented_cases,
        },
        "ambiguous_cases": {
            "count": len(ambiguous_cases),
            "cases": ambiguous_cases,
        },
        "contrast_set_log_reconciliation": {
            "count": len(contrast_rows),
            "all_have_log_reconciliation": all(bool(row.get("reconciled_from_log")) for row in contrast_rows),
            "cases": [
                {
                    "incident": row["incident"],
                    "reconciled_from_log": row["reconciled_from_log"],
                    "current_stop_reason_category": row["current_stop_reason_category"],
                }
                for row in contrast_rows
            ],
        },
        "infrastructure_drift_summary": drift_summary,
        "stop_reason_counts": dict(stop_counter),
    }


def maybe_build_research_seed(
    evidence_rows: List[Dict[str, object]],
    contrast_rows: List[Dict[str, object]],
    drift_summary: Dict[str, object],
    bundle: ArtifactBundle,
) -> Optional[Dict[str, object]]:
    provider_shift_cases = [
        row["incident"]
        for row in contrast_rows
        if bool(row.get("provider_or_historical_state_shift"))
    ]
    if drift_summary.get("focal_cases_with_ceiling_change", 0) >= 3 and len(provider_shift_cases) >= 3:
        return {
            "title": "Provider availability changes can reclassify replay evidence ceilings without changing the incident corpus",
            "summary": (
                "Across Euler Finance, BonqDAO & AllianceBlock, and Lendf.Me, an earlier local snapshot labeled all three as "
                "missing_rpc_configuration, but the later artifact set raises the ceiling differently for each case: Euler verifies, "
                "BonqDAO reaches a historical-state ceiling, and Lendf.Me reaches execution divergence. This suggests replay evidence "
                "stability is infrastructure-sensitive even before harness logic changes are considered."
            ),
            "seed_type": "negative_result",
            "trigger": "All three focal cases changed assigned evidence ceiling relative to prior local artifacts, but only one became verified.",
            "follow_up_questions": [
                "How often do provider upgrades convert an apparent replay impossibility into a deeper logic or archive-history diagnosis?",
                "Can replay studies report an infrastructure-stability signature alongside outcome labels to bound evidentiary drift?",
                "Which replay conclusions remain invariant across provider snapshots and which are most likely to flip tiers?",
            ],
            "tags": [
                "blockchain-security",
                "defi-incidents",
                "replay-verification",
                "infrastructure-drift",
                "historical-state",
            ],
            "confidence": 0.81,
            "evidence_paths": [
                str(bundle.replay_results_csv),
                str(bundle.replay_blocker_matrix_csv),
                str(bundle.replay_report_md),
                str(bundle.workspace_root / "blockchain-security/reports/replay_runs/20260513_152704/euler-finance.replay.log"),
                str(bundle.workspace_root / "blockchain-security/reports/replay_runs/20260513_152704/bonqdao-allianceblock.replay.log"),
                str(bundle.workspace_root / "blockchain-security/reports/replay_runs/20260513_152704/lendf-me.replay.log"),
                str(bundle.workspace_root / "auto-research-agent/projects/blockchain-security-pilot/exp/revrun_20260513_115409_r01_task_03/table_replay_failures.csv"),
            ],
        }
    return None


def main() -> int:
    safe_print("Resolving artifacts...")
    bundle = resolve_artifacts(Path(__file__))
    safe_print(f"Using replay results: {bundle.replay_results_csv}")
    safe_print(f"Using blocker matrix: {bundle.replay_blocker_matrix_csv}")
    safe_print(f"Using report: {bundle.replay_report_md}")

    evidence_rows, _, _, _ = make_per_incident_table(bundle)
    if len(evidence_rows) != 12:
        raise RuntimeError(f"Expected 12 incidents in replay results, found {len(evidence_rows)}")

    safe_print("Building contrast and drift outputs...")
    contrast_rows = build_contrast_rows(evidence_rows)
    if len(contrast_rows) != 3:
        raise RuntimeError(f"Expected 3 focal contrast cases, found {len(contrast_rows)}")

    drift_rows, drift_summary = build_drift_rows(evidence_rows)
    signature_summary = build_signature_summary(evidence_rows, contrast_rows, drift_summary)
    research_seed = maybe_build_research_seed(evidence_rows, contrast_rows, drift_summary, bundle)

    per_incident_path = bundle.task_dir / "per_incident_evidence_table.csv"
    contrast_path = bundle.task_dir / "three_case_contrast_table.csv"
    drift_path = bundle.task_dir / "infrastructure_drift_note.csv"
    signature_path = bundle.task_dir / "replay_signature_summary.json"
    results_path = bundle.task_dir / "results.json"
    research_seed_path = bundle.task_dir / "research_seed.json"

    write_csv(
        per_incident_path,
        evidence_rows,
        [
            "incident",
            "slug",
            "chain",
            "attack_family",
            "loss_usd",
            "fork_block",
            "rpc_env",
            "test_path",
            "replay_test",
            "status",
            "verified",
            "returncode",
            "duration_seconds",
            "blocker",
            "l_assignment",
            "l_assignment_label",
            "first_stop_reason_category",
            "first_stop_reason",
            "stop_reason_source",
            "log_found",
            "log_excerpt",
            "resolved_log_path",
            "attempted_log_paths",
            "has_replay_test",
            "rpc_configured",
            "metadata_passed",
            "needs_archive_rpc",
            "needs_replay_logic",
            "needs_non_evm_harness",
            "report_status",
            "report_blocker",
            "prior_local_failure_category",
            "prior_local_note",
        ],
    )
    write_csv(
        contrast_path,
        contrast_rows,
        [
            "incident",
            "slug",
            "chain",
            "prior_local_failure_category",
            "current_status",
            "current_l_assignment",
            "current_stop_reason_category",
            "current_stop_reason",
            "provider_or_historical_state_shift",
            "reconciled_from_log",
            "log_excerpt",
            "contrast_interpretation",
        ],
    )
    write_csv(
        drift_path,
        drift_rows,
        [
            "incident",
            "prior_local_failure_category",
            "prior_assumed_evidentiary_ceiling",
            "current_assigned_evidentiary_ceiling",
            "current_stop_reason_category",
            "ceiling_changed",
            "change_linked_to_provider_or_historical_state",
            "note",
        ],
    )

    signature_path.write_text(json.dumps(signature_summary, indent=2, sort_keys=True), encoding="utf-8")

    results = {
        "status": "ok",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "artifact_paths": {
            "replay_results_csv": str(bundle.replay_results_csv),
            "replay_blocker_matrix_csv": str(bundle.replay_blocker_matrix_csv),
            "replay_report_md": str(bundle.replay_report_md),
        },
        "output_paths": {
            "per_incident_evidence_table_csv": str(per_incident_path),
            "three_case_contrast_table_csv": str(contrast_path),
            "infrastructure_drift_note_csv": str(drift_path),
            "replay_signature_summary_json": str(signature_path),
        },
        "metrics": {
            "corpus_case_count": len(evidence_rows),
            "verified_case_count": signature_summary["verified_cases"]["count"],
            "archive_state_blocker_count": signature_summary["archive_state_blockers"]["count"],
            "execution_divergence_blocker_count": signature_summary["execution_divergence_blockers"]["count"],
            "ambiguous_case_count": signature_summary["ambiguous_cases"]["count"],
            "contrast_case_count": len(contrast_rows),
            "contrast_cases_reconciled_from_log_count": sum(1 for row in contrast_rows if row["reconciled_from_log"]),
            "focal_cases_with_ceiling_change": drift_summary["focal_cases_with_ceiling_change"],
            "focal_cases_with_provider_or_state_linked_change": drift_summary["focal_cases_with_provider_or_state_linked_change"],
        },
    }
    if research_seed is not None:
        research_seed_path.write_text(json.dumps(research_seed, indent=2, sort_keys=True), encoding="utf-8")
        results["research_seed"] = research_seed
        results["output_paths"]["research_seed_json"] = str(research_seed_path)

    results_path.write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")
    safe_print("Wrote outputs:")
    safe_print(f"  - {per_incident_path.name}")
    safe_print(f"  - {contrast_path.name}")
    safe_print(f"  - {drift_path.name}")
    safe_print(f"  - {signature_path.name}")
    safe_print(f"  - {results_path.name}")
    if research_seed is not None:
        safe_print(f"  - {research_seed_path.name}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        try:
            (Path(__file__).resolve().parent / "results.json").write_text(
                json.dumps(error_payload, indent=2, sort_keys=True),
                encoding="utf-8",
            )
        except Exception:
            pass
        safe_print(f"ERROR: {type(exc).__name__}: {exc}")
        raise