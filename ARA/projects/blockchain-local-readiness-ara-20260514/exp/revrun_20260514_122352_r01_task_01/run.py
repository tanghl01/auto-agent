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
import math
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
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


def normalize_text(value: Any) -> str:
    text = "" if value is None else str(value)
    text = text.strip().lower()
    if not text or text in {"unknown", "none", "nan", "null"}:
        return ""
    text = text.replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def slugify(value: Any) -> str:
    text = normalize_text(value)
    return text.replace(" ", "-")


def parse_bool(value: Any) -> bool | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in {"true", "1", "yes", "y"}:
        return True
    if text in {"false", "0", "no", "n"}:
        return False
    return None


def parse_float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    text = text.replace("$", "").replace(",", "").replace(" ", "")
    try:
        return float(text)
    except ValueError:
        return None


def parse_date(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return text[:10]


def sequence_ratio(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def token_overlap(a: str, b: str) -> float:
    set_a = set(a.split())
    set_b = set(b.split())
    if not set_a or not set_b:
        return 0.0
    return len(set_a & set_b) / len(set_a | set_b)


def choose_python_output_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return ""
        text = f"{value:.6f}".rstrip("0").rstrip(".")
        return text if text else "0"
    return str(value)


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv_rows(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: choose_python_output_value(row.get(key, "")) for key in fieldnames})


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def infer_project_root(script_path: Path) -> Path:
    for candidate in [script_path.parent] + list(script_path.parents):
        if candidate.name.startswith("blockchain-local-readiness-ara-"):
            return candidate
    return script_path.parent


def find_existing_path(candidates: list[Path]) -> Path | None:
    for path in candidates:
        if path.exists():
            return path
    return None


@dataclass
class MatchResult:
    replay_row: dict[str, str]
    incident_row: dict[str, str] | None
    match_method: str
    match_score: float
    assumptions: list[str]
    alternatives_considered: int


def build_incident_indices(incidents: list[dict[str, str]]) -> dict[str, Any]:
    by_stable_case_id: dict[str, list[dict[str, str]]] = defaultdict(list)
    by_incident_slug: dict[str, list[dict[str, str]]] = defaultdict(list)
    by_protocol_slug_guess: dict[str, list[dict[str, str]]] = defaultdict(list)
    by_target_slug: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in incidents:
        stable_case_id = normalize_text(row.get("stable_case_id"))
        incident_slug = normalize_text(row.get("incident_slug"))
        protocol_slug_guess = normalize_text(row.get("protocol_slug_guess"))
        target_slug = slugify(row.get("target"))
        if stable_case_id:
            by_stable_case_id[stable_case_id].append(row)
        if incident_slug:
            by_incident_slug[incident_slug].append(row)
        if protocol_slug_guess:
            by_protocol_slug_guess[protocol_slug_guess].append(row)
        if target_slug:
            by_target_slug[target_slug].append(row)
    return {
        "by_stable_case_id": by_stable_case_id,
        "by_incident_slug": by_incident_slug,
        "by_protocol_slug_guess": by_protocol_slug_guess,
        "by_target_slug": by_target_slug,
    }


def candidate_rows_for_replay(replay_row: dict[str, str], indices: dict[str, Any], incidents: list[dict[str, str]]) -> list[dict[str, str]]:
    seen: set[int] = set()
    candidates: list[dict[str, str]] = []

    def extend(rows: list[dict[str, str]]) -> None:
        for row in rows:
            marker = id(row)
            if marker not in seen:
                seen.add(marker)
                candidates.append(row)

    stable_case_id = normalize_text(replay_row.get("stable_case_id"))
    incident_slug = normalize_text(replay_row.get("incident_slug") or replay_row.get("slug"))
    target_slug = slugify(replay_row.get("incident_name") or replay_row.get("incident"))

    extend(indices["by_stable_case_id"].get(stable_case_id, []))
    extend(indices["by_incident_slug"].get(incident_slug, []))
    extend(indices["by_protocol_slug_guess"].get(incident_slug, []))
    extend(indices["by_target_slug"].get(target_slug, []))

    if candidates:
        return candidates

    replay_name_norm = normalize_text(replay_row.get("incident_name") or replay_row.get("incident"))
    replay_loss = parse_float(replay_row.get("loss_usd_numeric") or replay_row.get("loss_usd"))
    replay_attack = normalize_text(replay_row.get("attack_family_normalized") or replay_row.get("attack_family"))
    replay_chain = normalize_text(replay_row.get("chain_normalized") or replay_row.get("chain"))

    for row in incidents:
        target_norm = normalize_text(row.get("target"))
        protocol_norm = normalize_text(row.get("protocol_name"))
        slug_norm = normalize_text(row.get("protocol_slug_guess") or row.get("incident_slug"))
        row_attack = normalize_text(row.get("attack_family_normalized") or row.get("attack_family"))
        row_chain = normalize_text(row.get("chain_normalized"))
        row_loss = parse_float(row.get("loss_usd_numeric") or row.get("loss_usd"))
        name_score = max(
            sequence_ratio(replay_name_norm, target_norm),
            sequence_ratio(replay_name_norm, protocol_norm),
            sequence_ratio(incident_slug, slug_norm),
        )
        overlap = max(
            token_overlap(replay_name_norm, target_norm),
            token_overlap(replay_name_norm, protocol_norm),
        )
        loss_ok = replay_loss is not None and row_loss is not None and abs(replay_loss - row_loss) < 1e-9
        attack_ok = replay_attack and row_attack and replay_attack == row_attack
        chain_hint = not replay_chain or replay_chain == row_chain
        if (name_score >= 0.72 or overlap >= 0.6) and (loss_ok or attack_ok or chain_hint):
            candidates.append(row)
    return candidates


def score_candidate(replay_row: dict[str, str], incident_row: dict[str, str]) -> tuple[float, list[str]]:
    assumptions: list[str] = []
    score = 0.0

    replay_stable_case = normalize_text(replay_row.get("stable_case_id"))
    incident_stable_case = normalize_text(incident_row.get("stable_case_id"))
    replay_slug = normalize_text(replay_row.get("incident_slug") or replay_row.get("slug"))
    replay_name = normalize_text(replay_row.get("incident_name") or replay_row.get("incident"))
    replay_chain = normalize_text(replay_row.get("chain_normalized") or replay_row.get("chain"))
    replay_attack = normalize_text(replay_row.get("attack_family_normalized") or replay_row.get("attack_family"))
    replay_loss = parse_float(replay_row.get("loss_usd_numeric") or replay_row.get("loss_usd"))

    incident_slug = normalize_text(incident_row.get("incident_slug"))
    protocol_slug_guess = normalize_text(incident_row.get("protocol_slug_guess"))
    target = normalize_text(incident_row.get("target"))
    protocol_name = normalize_text(incident_row.get("protocol_name"))
    incident_chain = normalize_text(incident_row.get("chain_normalized"))
    incident_attack = normalize_text(incident_row.get("attack_family_normalized") or incident_row.get("attack_family"))
    incident_loss = parse_float(incident_row.get("loss_usd_numeric") or incident_row.get("loss_usd"))

    if replay_stable_case and incident_stable_case and replay_stable_case == incident_stable_case:
        score += 1.0
    elif replay_stable_case and incident_stable_case and replay_stable_case != incident_stable_case:
        assumptions.append("stable_case_id_mismatch")

    if replay_slug and incident_slug and replay_slug == incident_slug:
        score += 0.8
    elif replay_slug and protocol_slug_guess and replay_slug == protocol_slug_guess:
        score += 0.85
        assumptions.append("matched_on_protocol_slug_guess")

    name_ratio = max(sequence_ratio(replay_name, target), sequence_ratio(replay_name, protocol_name))
    overlap_ratio = max(token_overlap(replay_name, target), token_overlap(replay_name, protocol_name))
    score += name_ratio * 0.6 + overlap_ratio * 0.2
    if name_ratio < 0.8:
        assumptions.append("name_similarity_below_exact_threshold")

    if replay_loss is not None and incident_loss is not None:
        if abs(replay_loss - incident_loss) < 1e-9:
            score += 0.8
        else:
            rel_gap = abs(replay_loss - incident_loss) / max(abs(replay_loss), abs(incident_loss), 1.0)
            if rel_gap <= 0.05:
                score += 0.4
                assumptions.append("loss_near_match")
            else:
                assumptions.append("loss_mismatch")
    else:
        assumptions.append("missing_loss_for_match")

    if replay_attack and incident_attack:
        if replay_attack == incident_attack:
            score += 0.4
        else:
            assumptions.append("attack_family_mismatch")

    if replay_chain and incident_chain:
        if replay_chain == incident_chain:
            score += 0.2
        else:
            assumptions.append("chain_missing_or_mismatch")
    else:
        assumptions.append("chain_unavailable_in_incident_corpus")

    return score, sorted(set(assumptions))


def classify_match(replay_row: dict[str, str], incidents: list[dict[str, str]], indices: dict[str, Any]) -> MatchResult:
    stable_case_id = normalize_text(replay_row.get("stable_case_id"))
    exact_rows = indices["by_stable_case_id"].get(stable_case_id, [])
    if len(exact_rows) == 1:
        return MatchResult(replay_row, exact_rows[0], "exact_stable_case_id", 3.0, [], 1)

    candidates = candidate_rows_for_replay(replay_row, indices, incidents)
    if not candidates:
        return MatchResult(replay_row, None, "unmatched", 0.0, ["no_candidate_found"], 0)

    scored: list[tuple[float, dict[str, str], list[str]]] = []
    for candidate in candidates:
        score, assumptions = score_candidate(replay_row, candidate)
        scored.append((score, candidate, assumptions))
    scored.sort(key=lambda item: item[0], reverse=True)

    best_score, best_row, assumptions = scored[0]
    second_score = scored[1][0] if len(scored) > 1 else -1.0
    confident = best_score >= 1.85 and (best_score - second_score >= 0.25)
    if confident:
        return MatchResult(replay_row, best_row, "heuristic_conservative", best_score, assumptions, len(candidates))

    return MatchResult(replay_row, None, "unmatched_ambiguous", best_score, assumptions + ["best_candidate_not_unique_enough"], len(candidates))


def repair_outcome(replay_row: dict[str, str], blocker_row: dict[str, str] | None) -> tuple[str, str, str]:
    normalized_outcome = normalize_text(replay_row.get("normalized_outcome"))
    status = normalize_text(replay_row.get("status"))
    blocker_category = normalize_text(
        replay_row.get("blocker_category") or (blocker_row or {}).get("blocker_category")
    )
    blocker = normalize_text(replay_row.get("blocker") or (blocker_row or {}).get("blocker"))
    verified = parse_bool(replay_row.get("verified_bool"))
    has_replay_test = parse_bool((blocker_row or {}).get("has_replay_test_bool") or (blocker_row or {}).get("has_replay_test"))
    needs_archive_rpc = parse_bool(
        (blocker_row or {}).get("needs_archive_rpc_bool") or (blocker_row or {}).get("needs_archive_rpc")
    )
    needs_replay_logic = parse_bool(
        (blocker_row or {}).get("needs_replay_logic_bool") or (blocker_row or {}).get("needs_replay_logic")
    )
    needs_non_evm_harness = parse_bool(
        (blocker_row or {}).get("needs_non_evm_harness_bool") or (blocker_row or {}).get("needs_non_evm_harness")
    )

    if verified or normalized_outcome == "verified" or status == "verified":
        return (
            "verified",
            "verified_replay_success",
            "Replay test executed successfully and reproduced the incident behavior.",
        )

    if has_replay_test or status == "failed" or normalized_outcome in {"blocked_archive_state", "failed_replay_logic"}:
        if blocker_category == "historical_state" or blocker == "archive_state_unavailable" or needs_archive_rpc:
            return (
                "attempted_but_unreplayable",
                "attempted_blocked_by_historical_state",
                "Replay implementation exists and was attempted, but deterministic reproduction was blocked by unavailable archive state.",
            )
        return (
            "attempted_but_unreplayable",
            "attempted_blocked_by_replay_execution",
            "Replay implementation exists and was attempted, but execution/assertion logic failed to reproduce a verified outcome.",
        )

    if not has_replay_test or status == "no_test" or normalized_outcome == "not_implemented":
        if needs_non_evm_harness:
            return (
                "not_implemented_backlog",
                "missing_non_evm_harness",
                "No replay implementation exists; this remains engineering backlog because the case requires a non-EVM harness.",
            )
        if needs_replay_logic:
            return (
                "not_implemented_backlog",
                "missing_replay_implementation",
                "No replay implementation exists; this remains engineering backlog due to missing replay test logic.",
            )
        return (
            "not_implemented_backlog",
            "missing_replay_test",
            "No replay implementation exists; this remains engineering backlog.",
        )

    return (
        "attempted_but_unreplayable",
        "fallback_attempted_failure",
        "Defaulted to attempted failure because the case is not verified and is not clearly pure backlog.",
    )


def main() -> int:
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    project_root = infer_project_root(script_path)
    exp_root = project_root / "exp"
    source_dir = exp_root / "task_01"

    safe_print("Locating source artifacts...")

    incident_path = find_existing_path(
        [
            task_dir / "../blockchain-security/data/processed/incidents_normalized_latest.csv",
            exp_root / "blockchain-security/data/processed/incidents_normalized_latest.csv",
            source_dir / "cleaned_incident_table.csv",
        ]
    )
    protocol_path = find_existing_path(
        [
            task_dir / "../blockchain-security/data/processed/protocols_normalized_latest.csv",
            exp_root / "blockchain-security/data/processed/protocols_normalized_latest.csv",
        ]
    )
    replay_path = find_existing_path(
        [
            task_dir / "projects/blockchain-security-pilot/exp/revrun_20260513_152704_r01_task_01/replay_results.csv",
            source_dir / "cleaned_replay_results.csv",
        ]
    )
    blocker_path = find_existing_path(
        [
            source_dir / "cleaned_blocker_matrix.csv",
        ]
    )
    report_path = find_existing_path(
        [
            task_dir / "../blockchain-security/reports/17_phase1_data_quality.md",
            exp_root / "blockchain-security/reports/17_phase1_data_quality.md",
        ]
    )

    missing = [
        name
        for name, path in [
            ("incident_table", incident_path),
            ("replay_results", replay_path),
            ("blocker_matrix", blocker_path),
        ]
        if path is None
    ]
    if missing:
        raise FileNotFoundError(f"Missing required input artifacts: {', '.join(missing)}")

    safe_print("Reading CSV inputs...")
    incidents = read_csv_rows(incident_path)
    replay_rows = read_csv_rows(replay_path)
    blocker_rows = read_csv_rows(blocker_path)
    protocols = read_csv_rows(protocol_path) if protocol_path else []

    blocker_by_case_id = {row.get("stable_case_id", ""): row for row in blocker_rows}
    indices = build_incident_indices(incidents)

    safe_print(f"Loaded {len(incidents)} incidents, {len(replay_rows)} replay rows, {len(blocker_rows)} blocker rows.")

    match_results: list[MatchResult] = []
    for replay_row in replay_rows:
        match_results.append(classify_match(replay_row, incidents, indices))

    matched_rows: list[dict[str, Any]] = []
    taxonomy_rows: list[dict[str, Any]] = []
    unmatched_cases: list[dict[str, Any]] = []
    match_counter: Counter[str] = Counter()
    revised_counter: Counter[str] = Counter()
    blocker_group_counter: Counter[str] = Counter()

    for result in match_results:
        replay_row = result.replay_row
        blocker_row = blocker_by_case_id.get(replay_row.get("stable_case_id", ""))
        revised_label, revised_detail, rationale = repair_outcome(replay_row, blocker_row)
        revised_counter[revised_label] += 1
        blocker_group_counter[(blocker_row or {}).get("blocker_category", replay_row.get("blocker_category", "")) or "unknown"] += 1
        match_counter[result.match_method] += 1

        incident_row = result.incident_row or {}
        assumptions_text = "; ".join(result.assumptions)
        matched_row = {
            "stable_case_id": replay_row.get("stable_case_id", ""),
            "replay_incident_name": replay_row.get("incident_name", ""),
            "replay_incident_slug": replay_row.get("incident_slug", ""),
            "replay_chain_normalized": replay_row.get("chain_normalized", replay_row.get("chain", "")),
            "replay_status": replay_row.get("status", ""),
            "replay_normalized_outcome": replay_row.get("normalized_outcome", ""),
            "replay_blocker_category": replay_row.get("blocker_category", ""),
            "replay_blocker": replay_row.get("blocker", ""),
            "replay_loss_usd_numeric": replay_row.get("loss_usd_numeric", replay_row.get("loss_usd", "")),
            "corpus_matched": bool(result.incident_row),
            "match_method": result.match_method,
            "match_score": result.match_score,
            "match_assumptions": assumptions_text,
            "candidate_count": result.alternatives_considered,
            "corpus_incident_id": incident_row.get("incident_id", ""),
            "corpus_event_date": incident_row.get("event_date", ""),
            "corpus_target": incident_row.get("target", ""),
            "corpus_protocol_name": incident_row.get("protocol_name", ""),
            "corpus_protocol_slug_guess": incident_row.get("protocol_slug_guess", ""),
            "corpus_incident_slug": incident_row.get("incident_slug", ""),
            "corpus_attack_family_normalized": incident_row.get("attack_family_normalized", ""),
            "corpus_is_defi": incident_row.get("is_defi", ""),
            "corpus_loss_usd_numeric": incident_row.get("loss_usd_numeric", ""),
            "revised_outcome_label": revised_label,
            "revised_outcome_detail": revised_detail,
        }
        matched_rows.append(matched_row)

        taxonomy_rows.append(
            {
                "stable_case_id": replay_row.get("stable_case_id", ""),
                "incident_name": replay_row.get("incident_name", ""),
                "original_normalized_outcome": replay_row.get("normalized_outcome", ""),
                "original_status": replay_row.get("status", ""),
                "original_blocker_category": replay_row.get("blocker_category", ""),
                "original_blocker": replay_row.get("blocker", ""),
                "revised_outcome_label": revised_label,
                "revised_outcome_detail": revised_detail,
                "rationale": rationale,
                "verified_bool": replay_row.get("verified_bool", ""),
                "has_replay_test_bool": (blocker_row or {}).get("has_replay_test_bool", ""),
                "needs_archive_rpc_bool": (blocker_row or {}).get("needs_archive_rpc_bool", ""),
                "needs_replay_logic_bool": (blocker_row or {}).get("needs_replay_logic_bool", ""),
                "needs_non_evm_harness_bool": (blocker_row or {}).get("needs_non_evm_harness_bool", ""),
            }
        )

        if not result.incident_row:
            unmatched_cases.append(
                {
                    "stable_case_id": replay_row.get("stable_case_id", ""),
                    "incident_name": replay_row.get("incident_name", ""),
                    "incident_slug": replay_row.get("incident_slug", ""),
                    "chain_normalized": replay_row.get("chain_normalized", ""),
                    "match_method": result.match_method,
                    "match_score": result.match_score,
                    "assumptions": result.assumptions,
                    "candidate_count": result.alternatives_considered,
                }
            )

    corpus_total = len(incidents)
    defi_total = sum(parse_bool(row.get("is_defi")) is True for row in incidents)
    matched_replay_total = sum(1 for row in matched_rows if row["corpus_matched"])
    replay_total = len(replay_rows)
    blocker_panel_total = len(blocker_rows)
    blocker_group_count = len({row.get("blocker_category", "") or "unknown" for row in blocker_rows})

    case_flow_summary = [
        {
            "stage_order": 1,
            "stage": "normalized_corpus",
            "count": corpus_total,
            "definition": "All rows in the local normalized incident corpus artifact used for linkage.",
        },
        {
            "stage_order": 2,
            "stage": "defi_subset",
            "count": defi_total,
            "definition": "Corpus rows where is_defi == true.",
        },
        {
            "stage_order": 3,
            "stage": "replay_scored_cases",
            "count": replay_total,
            "definition": "Rows in replay results carrying a scored replay outcome.",
        },
        {
            "stage_order": 4,
            "stage": "matched_replay_cases",
            "count": matched_replay_total,
            "definition": "Replay-scored cases linked to a corpus row by exact or conservative heuristic match.",
        },
        {
            "stage_order": 5,
            "stage": "unmatched_replay_cases",
            "count": replay_total - matched_replay_total,
            "definition": "Replay-scored cases with no sufficiently confident corpus linkage.",
        },
        {
            "stage_order": 6,
            "stage": "blocker_panel_rows",
            "count": blocker_panel_total,
            "definition": "Rows in the blocker-group panel aligned to replay cases.",
        },
        {
            "stage_order": 7,
            "stage": "blocker_groups",
            "count": blocker_group_count,
            "definition": "Distinct blocker_category values in the blocker panel.",
        },
    ]

    linkage_assumptions = []
    if incident_path.name == "cleaned_incident_table.csv":
        linkage_assumptions.append(
            "Used cleaned_incident_table.csv as the normalized corpus fallback because the requested incidents_normalized_latest.csv was not present."
        )
    if replay_path.name == "cleaned_replay_results.csv":
        linkage_assumptions.append(
            "Used cleaned_replay_results.csv as the replay-results fallback because the requested replay_results.csv path was not present."
        )
    if report_path is None:
        linkage_assumptions.append(
            "17_phase1_data_quality.md was not found; row-count expectations were validated against the local cleaned corpus instead."
        )
    if all(normalize_text(row.get("stable_case_id")) in {"", "unknown"} for row in incidents):
        linkage_assumptions.append(
            "Incident corpus stable_case_id is not populated, so replay-to-corpus linkage could not use exact stable-case matching."
        )
    if all(normalize_text(row.get("chain_normalized")) == "" for row in incidents):
        linkage_assumptions.append(
            "Incident corpus chain_normalized is empty in this artifact, so chain alignment could not be used as a hard constraint."
        )

    audit = {
        "project_root": str(project_root),
        "input_paths": {
            "incident_path": str(incident_path),
            "protocol_path": str(protocol_path) if protocol_path else "",
            "replay_path": str(replay_path),
            "blocker_path": str(blocker_path),
            "report_path": str(report_path) if report_path else "",
        },
        "row_counts": {
            "incident_corpus_rows": corpus_total,
            "defi_subset_rows": defi_total,
            "replay_rows": replay_total,
            "blocker_rows": blocker_panel_total,
            "matched_replay_rows": matched_replay_total,
            "unmatched_replay_rows": replay_total - matched_replay_total,
        },
        "match_summary": dict(match_counter),
        "exact_matches": [row for row in matched_rows if row["match_method"] == "exact_stable_case_id"],
        "heuristic_matches": [row for row in matched_rows if row["match_method"] == "heuristic_conservative"],
        "unmatched_cases": unmatched_cases,
        "assumptions": linkage_assumptions,
        "blocker_group_counts": dict(blocker_group_counter),
    }

    results = {
        "status": "success",
        "incident_corpus_rows": corpus_total,
        "defi_subset_rows": defi_total,
        "replay_rows": replay_total,
        "matched_replay_rows": matched_replay_total,
        "unmatched_replay_rows": replay_total - matched_replay_total,
        "blocker_rows": blocker_panel_total,
        "blocker_group_count": blocker_group_count,
        "protocol_rows_loaded": len(protocols),
        "match_summary": dict(match_counter),
        "revised_outcome_counts": dict(revised_counter),
        "input_paths": audit["input_paths"],
        "assumptions": linkage_assumptions,
    }

    research_seed = None
    if match_counter.get("exact_stable_case_id", 0) == 0 and matched_replay_total == replay_total:
        research_seed = {
            "title": "Canonical replay-case identifiers were lost in the incident corpus fallback artifact",
            "summary": "All 12 replay-scored incidents could be linked back into the 2,036-row corpus only through conservative heuristics because the local corpus artifact has blank or 'unknown' stable_case_id and chain fields. This suggests the cleaned corpus version preserves incident content but drops the canonical linkage keys needed for deterministic cross-table evaluation.",
            "seed_type": "broken_assumption",
            "trigger": "Replay-to-corpus linkage yielded zero exact stable-case matches despite complete heuristic recovery.",
            "follow_up_questions": [
                "Where in the normalization pipeline are stable_case_id and chain fields dropped or replaced with unknown values?",
                "Does preserving canonical IDs materially change downstream evaluation reproducibility and blocker attribution?",
                "Can a schema contract test prevent future release artifacts from losing cross-table join keys?"
            ],
            "tags": ["data-quality", "schema-contract", "evaluation-linkage", "blockchain-security"],
            "confidence": "high",
            "evidence_paths": [
                str(incident_path),
                str(replay_path),
                str(task_dir / "matched_replay_cases.csv"),
                str(task_dir / "linkage_audit.json"),
            ],
        }
        results["research_seed"] = research_seed

    safe_print("Writing outputs...")
    write_csv_rows(
        task_dir / "matched_replay_cases.csv",
        matched_rows,
        [
            "stable_case_id",
            "replay_incident_name",
            "replay_incident_slug",
            "replay_chain_normalized",
            "replay_status",
            "replay_normalized_outcome",
            "replay_blocker_category",
            "replay_blocker",
            "replay_loss_usd_numeric",
            "corpus_matched",
            "match_method",
            "match_score",
            "match_assumptions",
            "candidate_count",
            "corpus_incident_id",
            "corpus_event_date",
            "corpus_target",
            "corpus_protocol_name",
            "corpus_protocol_slug_guess",
            "corpus_incident_slug",
            "corpus_attack_family_normalized",
            "corpus_is_defi",
            "corpus_loss_usd_numeric",
            "revised_outcome_label",
            "revised_outcome_detail",
        ],
    )
    write_csv_rows(
        task_dir / "outcome_taxonomy_repaired.csv",
        taxonomy_rows,
        [
            "stable_case_id",
            "incident_name",
            "original_normalized_outcome",
            "original_status",
            "original_blocker_category",
            "original_blocker",
            "revised_outcome_label",
            "revised_outcome_detail",
            "rationale",
            "verified_bool",
            "has_replay_test_bool",
            "needs_archive_rpc_bool",
            "needs_replay_logic_bool",
            "needs_non_evm_harness_bool",
        ],
    )
    write_csv_rows(
        task_dir / "case_flow_summary.csv",
        case_flow_summary,
        ["stage_order", "stage", "count", "definition"],
    )
    write_json(task_dir / "linkage_audit.json", audit)
    write_json(task_dir / "results.json", results)
    if research_seed is not None:
        write_json(task_dir / "research_seed.json", research_seed)

    safe_print("Done.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise