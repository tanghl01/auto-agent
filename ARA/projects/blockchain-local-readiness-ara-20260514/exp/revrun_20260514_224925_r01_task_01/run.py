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
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip().lower()
    if not text:
        return ""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_slug(value: Any) -> str:
    text = normalize_text(value)
    if not text:
        return ""
    return re.sub(r"\s+", "-", text)


def normalize_chain(value: Any) -> str:
    text = normalize_text(value)
    mapping = {
        "eth": "ethereum",
        "bsc": "binance",
        "binance smart chain": "binance",
        "multi evm": "multi-evm",
    }
    return mapping.get(text, text.replace(" ", "-"))


def parse_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null", "-"}:
        return None
    text = text.replace(",", "").replace("$", "").replace(" ", "")
    try:
        return float(text)
    except ValueError:
        return None


def floats_equal(a: Optional[float], b: Optional[float], tol: float = 1e-6) -> bool:
    if a is None or b is None:
        return False
    return math.isclose(a, b, rel_tol=0.0, abs_tol=tol)


def parse_date(value: Any) -> Optional[str]:
    text = str(value).strip() if value is not None else ""
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def days_between(date_a: Optional[str], date_b: Optional[str]) -> Optional[int]:
    if not date_a or not date_b:
        return None
    try:
        a = datetime.strptime(date_a, "%Y-%m-%d")
        b = datetime.strptime(date_b, "%Y-%m-%d")
    except ValueError:
        return None
    return abs((a - b).days)


def token_set(value: Any) -> set[str]:
    tokens = set(normalize_text(value).split())
    stop = {
        "and",
        "the",
        "protocol",
        "finance",
        "capital",
        "dao",
        "v2",
        "official",
    }
    return {token for token in tokens if len(token) >= 3 and token not in stop}


def jaccard_score(a: Iterable[str], b: Iterable[str]) -> float:
    set_a = set(a)
    set_b = set(b)
    if not set_a or not set_b:
        return 0.0
    return len(set_a & set_b) / len(set_a | set_b)


def read_csv_rows(path: Path) -> List[Dict[str, Any]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = [dict(row) for row in reader]
    return rows


def write_csv(path: Path, rows: List[Dict[str, Any]], fieldnames: Sequence[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames))
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def resolve_workspace_root(script_path: Path) -> Path:
    for parent in script_path.parents:
        if parent.name == "auto-research-agent":
            return parent.parent
    return script_path.parents[-1]


def resolve_input_path(script_dir: Path, raw_path: str) -> Path:
    workspace_root = resolve_workspace_root(script_dir.resolve())
    cleaned = raw_path.replace("\\", "/")
    variants = []
    variants.append(cleaned)
    variants.append(cleaned.lstrip("./"))
    variants.append(re.sub(r"^\.\./", "", cleaned))
    variants.append(re.sub(r"^projects/", "", cleaned))
    variants.append(re.sub(r"^\.\./", "", re.sub(r"^projects/", "", cleaned)))

    candidate_roots = [script_dir.resolve()]
    candidate_roots.extend(parent.resolve() for parent in script_dir.resolve().parents)
    candidate_roots.append(workspace_root)
    candidate_roots.append(workspace_root / "auto-research-agent")
    candidate_roots.append(workspace_root / "auto-research-agent" / "projects")

    seen = set()
    for root in candidate_roots:
        for variant in variants:
            candidate = (root / variant).resolve()
            if candidate in seen:
                continue
            seen.add(candidate)
            if candidate.exists():
                return candidate
    raise FileNotFoundError(f"Unable to resolve input path: {raw_path}")


@dataclass
class ProtocolRecord:
    row: Dict[str, Any]
    protocol_id: str
    name_norm: str
    slug_norm: str


@dataclass
class IncidentRecord:
    row: Dict[str, Any]
    incident_id: str
    event_date: Optional[str]
    target_norm: str
    slug_norm: str
    attack_family_norm: str
    loss_usd: Optional[float]
    token_set: set[str]


def enrich_protocol_rows(rows: List[Dict[str, Any]]) -> List[ProtocolRecord]:
    enriched = []
    for row in rows:
        enriched.append(
            ProtocolRecord(
                row=row,
                protocol_id=str(row.get("protocol_id", "")).strip(),
                name_norm=normalize_text(row.get("name", "")),
                slug_norm=normalize_slug(row.get("slug", "")),
            )
        )
    return enriched


def enrich_incident_rows(rows: List[Dict[str, Any]]) -> List[IncidentRecord]:
    enriched = []
    for row in rows:
        enriched.append(
            IncidentRecord(
                row=row,
                incident_id=str(row.get("incident_id", "")).strip(),
                event_date=parse_date(row.get("event_date")),
                target_norm=normalize_text(row.get("target")),
                slug_norm=normalize_slug(row.get("protocol_slug_guess")),
                attack_family_norm=normalize_slug(row.get("attack_family")),
                loss_usd=parse_float(row.get("loss_usd")),
                token_set=token_set(row.get("target")),
            )
        )
    return enriched


def derive_replay_event_date(row: Dict[str, Any], blocker_lookup: Dict[Tuple[str, str, str], Dict[str, Any]]) -> Optional[str]:
    for key in ("event_date", "date"):
        value = parse_date(row.get(key))
        if value:
            return value
    lookup_key = (
        normalize_text(row.get("incident")),
        normalize_slug(row.get("slug")),
        normalize_chain(row.get("chain")),
    )
    blocker_row = blocker_lookup.get(lookup_key, {})
    for key in ("event_date", "date"):
        value = parse_date(blocker_row.get(key))
        if value:
            return value
    return None


def build_protocol_index(protocols: List[ProtocolRecord]) -> Dict[str, ProtocolRecord]:
    index: Dict[str, ProtocolRecord] = {}
    for protocol in protocols:
        if protocol.slug_norm and protocol.slug_norm not in index:
            index[protocol.slug_norm] = protocol
    return index


def recover_protocol(
    replay_row: Dict[str, Any],
    matched_incident: Optional[IncidentRecord],
    protocol_by_slug: Dict[str, ProtocolRecord],
    protocols: List[ProtocolRecord],
) -> Tuple[Optional[ProtocolRecord], List[str]]:
    reasons: List[str] = []
    candidate_keys = []
    replay_slug = normalize_slug(replay_row.get("slug"))
    replay_name = normalize_text(replay_row.get("incident"))
    if matched_incident:
        if matched_incident.slug_norm:
            candidate_keys.append(matched_incident.slug_norm)
        candidate_keys.append(matched_incident.target_norm)
    if replay_slug:
        candidate_keys.append(replay_slug)
    if replay_name:
        candidate_keys.append(replay_name)

    for key in candidate_keys:
        if key in protocol_by_slug:
            reasons.append(f"protocol_slug:{key}")
            return protocol_by_slug[key], reasons

    for protocol in protocols:
        if protocol.name_norm in candidate_keys:
            reasons.append(f"protocol_name:{protocol.name_norm}")
            return protocol, reasons

    return None, reasons


def candidate_metrics(
    replay: Dict[str, Any],
    candidate: IncidentRecord,
    replay_tokens: set[str],
    replay_loss: Optional[float],
    replay_attack: str,
    replay_date: Optional[str],
) -> Dict[str, Any]:
    loss_match = floats_equal(replay_loss, candidate.loss_usd)
    attack_match = replay_attack == candidate.attack_family_norm
    date_gap = days_between(replay_date, candidate.event_date)
    target_match = normalize_text(replay.get("incident")) == candidate.target_norm
    slug_match = normalize_slug(replay.get("slug")) == candidate.slug_norm and candidate.slug_norm != ""
    overlap = sorted(replay_tokens & candidate.token_set)
    return {
        "incident_id": candidate.incident_id,
        "slug_match": slug_match,
        "target_match": target_match,
        "attack_match": attack_match,
        "loss_match": loss_match,
        "date_gap_days": date_gap,
        "token_overlap": overlap,
        "token_jaccard": round(jaccard_score(replay_tokens, candidate.token_set), 6),
        "candidate_target": candidate.row.get("target", ""),
        "candidate_slug": candidate.row.get("protocol_slug_guess", ""),
        "candidate_attack_family": candidate.row.get("attack_family", ""),
        "candidate_loss_usd": candidate.row.get("loss_usd", ""),
        "candidate_event_date": candidate.row.get("event_date", ""),
    }


def find_matches(
    replay_row: Dict[str, Any],
    incidents: List[IncidentRecord],
) -> Dict[str, Any]:
    replay_name_norm = normalize_text(replay_row.get("incident"))
    replay_slug_norm = normalize_slug(replay_row.get("slug"))
    replay_attack = normalize_slug(replay_row.get("attack_family"))
    replay_loss = parse_float(replay_row.get("loss_usd"))
    replay_date = parse_date(replay_row.get("event_date"))
    replay_tokens = token_set(replay_row.get("incident"))

    stages = []
    manual_flags: List[str] = []
    ambiguous_stage_count = 0

    def stage(name: str, candidates: List[IncidentRecord], fields: List[str], kind: str) -> None:
        nonlocal ambiguous_stage_count
        if len(candidates) > 1:
            ambiguous_stage_count += 1
        stages.append(
            {
                "stage": name,
                "kind": kind,
                "fields": fields,
                "candidate_count": len(candidates),
                "candidate_ids": [c.incident_id for c in candidates],
            }
        )

    slug_candidates = [row for row in incidents if replay_slug_norm and row.slug_norm == replay_slug_norm]
    stage("exact_slug", slug_candidates, ["slug"], "exact")
    if len(slug_candidates) == 1:
        chosen = slug_candidates[0]
        return {
            "matched": chosen,
            "match_type": "exact",
            "match_stage": "exact_slug",
            "stages": stages,
            "manual_flags": manual_flags,
            "ambiguous_stage_count": ambiguous_stage_count,
        }

    slug_plus_loss = [row for row in slug_candidates if floats_equal(replay_loss, row.loss_usd)]
    stage("slug_plus_loss", slug_plus_loss, ["slug", "loss_usd"], "disambiguation")
    if len(slug_plus_loss) == 1:
        chosen = slug_plus_loss[0]
        if replay_attack and chosen.attack_family_norm != replay_attack:
            manual_flags.append("taxonomy_mismatch_attack_family")
        return {
            "matched": chosen,
            "match_type": "heuristic",
            "match_stage": "slug_plus_loss",
            "stages": stages,
            "manual_flags": manual_flags,
            "ambiguous_stage_count": ambiguous_stage_count,
        }

    slug_plus_attack_loss = [
        row
        for row in slug_candidates
        if floats_equal(replay_loss, row.loss_usd) and replay_attack and row.attack_family_norm == replay_attack
    ]
    stage("slug_plus_attack_loss", slug_plus_attack_loss, ["slug", "attack_family", "loss_usd"], "disambiguation")
    if len(slug_plus_attack_loss) == 1:
        return {
            "matched": slug_plus_attack_loss[0],
            "match_type": "heuristic",
            "match_stage": "slug_plus_attack_loss",
            "stages": stages,
            "manual_flags": manual_flags,
            "ambiguous_stage_count": ambiguous_stage_count,
        }

    target_candidates = [row for row in incidents if replay_name_norm and row.target_norm == replay_name_norm]
    stage("exact_target", target_candidates, ["target"], "heuristic")
    if len(target_candidates) == 1:
        chosen = target_candidates[0]
        if replay_slug_norm and chosen.slug_norm and chosen.slug_norm != replay_slug_norm:
            manual_flags.append("alias_or_slug_divergence")
        if replay_attack and chosen.attack_family_norm != replay_attack:
            manual_flags.append("taxonomy_mismatch_attack_family")
        return {
            "matched": chosen,
            "match_type": "heuristic",
            "match_stage": "exact_target",
            "stages": stages,
            "manual_flags": manual_flags,
            "ambiguous_stage_count": ambiguous_stage_count,
        }

    target_plus_attack_loss = [
        row
        for row in target_candidates
        if (not replay_attack or row.attack_family_norm == replay_attack) and floats_equal(replay_loss, row.loss_usd)
    ]
    stage(
        "target_plus_attack_loss",
        target_plus_attack_loss,
        ["target", "attack_family", "loss_usd"],
        "heuristic",
    )
    if len(target_plus_attack_loss) == 1:
        chosen = target_plus_attack_loss[0]
        if replay_slug_norm and chosen.slug_norm and chosen.slug_norm != replay_slug_norm:
            manual_flags.append("alias_or_slug_divergence")
        return {
            "matched": chosen,
            "match_type": "heuristic",
            "match_stage": "target_plus_attack_loss",
            "stages": stages,
            "manual_flags": manual_flags,
            "ambiguous_stage_count": ambiguous_stage_count,
        }

    fingerprint_candidates = []
    for row in incidents:
        overlap = replay_tokens & row.token_set
        if not overlap:
            continue
        if replay_attack and row.attack_family_norm != replay_attack:
            continue
        if replay_loss is not None and not floats_equal(replay_loss, row.loss_usd):
            continue
        fingerprint_candidates.append(row)
    stage(
        "token_attack_loss_fingerprint",
        fingerprint_candidates,
        ["incident_tokens", "attack_family", "loss_usd"],
        "heuristic",
    )
    if len(fingerprint_candidates) == 1:
        chosen = fingerprint_candidates[0]
        manual_flags.append("token_fingerprint_match")
        return {
            "matched": chosen,
            "match_type": "heuristic",
            "match_stage": "token_attack_loss_fingerprint",
            "stages": stages,
            "manual_flags": manual_flags,
            "ambiguous_stage_count": ambiguous_stage_count,
        }

    top_ranked = []
    for row in incidents:
        metrics = candidate_metrics(replay_row, row, replay_tokens, replay_loss, replay_attack, replay_date)
        score = (
            (100 if metrics["target_match"] else 0)
            + (80 if metrics["slug_match"] else 0)
            + (40 if metrics["attack_match"] else 0)
            + (40 if metrics["loss_match"] else 0)
            + int(metrics["token_jaccard"] * 20)
            + (10 if metrics["date_gap_days"] == 0 else 0)
        )
        if score > 0:
            top_ranked.append((score, row, metrics))
    top_ranked.sort(key=lambda item: (-item[0], item[1].incident_id))
    ranked_preview = [item[2] for item in top_ranked[:5]]

    return {
        "matched": None,
        "match_type": "unresolved",
        "match_stage": "unresolved",
        "stages": stages,
        "manual_flags": manual_flags,
        "ambiguous_stage_count": ambiguous_stage_count,
        "ranked_candidates": ranked_preview,
        "replay_metrics": {
            "replay_name_normalized": replay_name_norm,
            "replay_slug_normalized": replay_slug_norm,
            "replay_attack_family_normalized": replay_attack,
            "replay_loss_usd": replay_loss,
            "replay_event_date": replay_date,
            "replay_tokens": sorted(replay_tokens),
        },
    }


def main() -> int:
    script_dir = Path(__file__).resolve().parent
    inputs = {
        "incidents": "../blockchain-security/data/processed/incidents_normalized_latest.csv",
        "protocols": "../blockchain-security/data/processed/protocols_normalized_latest.csv",
        "replay_results": "projects/blockchain-security-pilot/exp/revrun_20260513_152704_r01_task_01/replay_results.csv",
        "replay_blockers": "projects/blockchain-security-pilot/exp/revrun_20260513_152704_r01_task_01/replay_blocker_matrix.csv",
    }

    safe_print("Resolving input paths...")
    resolved_inputs = {name: resolve_input_path(script_dir, raw) for name, raw in inputs.items()}

    safe_print("Loading CSV inputs...")
    incident_rows = read_csv_rows(resolved_inputs["incidents"])
    protocol_rows = read_csv_rows(resolved_inputs["protocols"])
    replay_rows = read_csv_rows(resolved_inputs["replay_results"])
    blocker_rows = read_csv_rows(resolved_inputs["replay_blockers"])

    incident_records = enrich_incident_rows(incident_rows)
    protocol_records = enrich_protocol_rows(protocol_rows)
    protocol_by_slug = build_protocol_index(protocol_records)

    blocker_lookup: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    for row in blocker_rows:
        key = (
            normalize_text(row.get("incident")),
            normalize_slug(row.get("slug")),
            normalize_chain(row.get("chain")),
        )
        blocker_lookup[key] = row

    safe_print(f"Loaded {len(replay_rows)} replay rows and {len(incident_records)} normalized incidents.")

    manifest_rows: List[Dict[str, Any]] = []
    audit_records: List[Dict[str, Any]] = []
    summary_counter = Counter()
    stage_counter = Counter()
    unresolved_rows: List[Dict[str, Any]] = []
    duplicate_candidate_incidents = 0
    manual_review_count = 0

    for replay_row in replay_rows:
        lookup_key = (
            normalize_text(replay_row.get("incident")),
            normalize_slug(replay_row.get("slug")),
            normalize_chain(replay_row.get("chain")),
        )
        replay_event_date = derive_replay_event_date(replay_row, blocker_lookup)
        replay_row = dict(replay_row)
        replay_row["event_date"] = replay_event_date or ""
        blocker_row = blocker_lookup.get(lookup_key, {})
        match_result = find_matches(replay_row, incident_records)
        matched = match_result["matched"]
        stages = match_result["stages"]
        stage_counter[match_result["match_stage"]] += 1

        if match_result["ambiguous_stage_count"] > 0:
            duplicate_candidate_incidents += 1

        protocol_match, protocol_reasons = recover_protocol(replay_row, matched, protocol_by_slug, protocol_records)

        manual_flags = list(match_result["manual_flags"])
        if not matched:
            manual_flags.append("unresolved")
        if manual_flags:
            manual_review_count += 1

        matched_row = matched.row if matched else {}
        candidate_snapshot = []
        replay_tokens = token_set(replay_row.get("incident"))
        replay_loss = parse_float(replay_row.get("loss_usd"))
        replay_attack = normalize_slug(replay_row.get("attack_family"))
        for stage_entry in stages:
            for incident_id in stage_entry["candidate_ids"][:5]:
                candidate = next((row for row in incident_records if row.incident_id == incident_id), None)
                if candidate is None:
                    continue
                candidate_snapshot.append(
                    {
                        "stage": stage_entry["stage"],
                        **candidate_metrics(
                            replay_row,
                            candidate,
                            replay_tokens,
                            replay_loss,
                            replay_attack,
                            replay_event_date,
                        ),
                    }
                )

        if matched:
            summary_counter[f"matched_{match_result['match_type']}"] += 1
        else:
            summary_counter["unresolved"] += 1
            unresolved_rows.append(replay_row)

        manifest_rows.append(
            {
                "replay_incident": replay_row.get("incident", ""),
                "replay_slug": replay_row.get("slug", ""),
                "replay_chain": replay_row.get("chain", ""),
                "replay_attack_family": replay_row.get("attack_family", ""),
                "replay_loss_usd": replay_row.get("loss_usd", ""),
                "replay_status": replay_row.get("status", ""),
                "match_status": "matched" if matched else "unresolved",
                "match_type": match_result["match_type"],
                "match_stage": match_result["match_stage"],
                "matched_incident_id": matched_row.get("incident_id", ""),
                "matched_event_date": matched_row.get("event_date", ""),
                "matched_target": matched_row.get("target", ""),
                "matched_protocol_slug_guess": matched_row.get("protocol_slug_guess", ""),
                "matched_attack_family": matched_row.get("attack_family", ""),
                "matched_loss_usd": matched_row.get("loss_usd", ""),
                "canonical_protocol_id": protocol_match.row.get("protocol_id", "") if protocol_match else "",
                "canonical_protocol_name": protocol_match.row.get("name", "") if protocol_match else "",
                "canonical_protocol_slug": protocol_match.row.get("slug", "") if protocol_match else "",
                "candidate_count_final_stage": stages[-1]["candidate_count"] if stages else 0,
                "ambiguous_stage_count": match_result["ambiguous_stage_count"],
                "manual_review_flag": str(bool(manual_flags)),
                "manual_review_reasons": "|".join(sorted(set(manual_flags))),
                "protocol_recovery_reasons": "|".join(protocol_reasons),
                "blocker": blocker_row.get("blocker", replay_row.get("blocker", "")),
                "verified": replay_row.get("verified", ""),
            }
        )

        audit_records.append(
            {
                "replay_incident": replay_row.get("incident", ""),
                "replay_slug": replay_row.get("slug", ""),
                "replay_chain": replay_row.get("chain", ""),
                "replay_attack_family": replay_row.get("attack_family", ""),
                "replay_loss_usd": replay_loss,
                "replay_event_date": replay_event_date,
                "match_status": "matched" if matched else "unresolved",
                "match_type": match_result["match_type"],
                "match_stage": match_result["match_stage"],
                "matched_incident_id": matched_row.get("incident_id", ""),
                "matched_row_snapshot": {
                    "event_date": matched_row.get("event_date", ""),
                    "target": matched_row.get("target", ""),
                    "protocol_slug_guess": matched_row.get("protocol_slug_guess", ""),
                    "attack_family": matched_row.get("attack_family", ""),
                    "loss_usd": matched_row.get("loss_usd", ""),
                    "description": matched_row.get("description", ""),
                },
                "matching_stages": stages,
                "candidate_metrics_preview": candidate_snapshot[:15],
                "ambiguous_stage_count": match_result["ambiguous_stage_count"],
                "manual_review_flags": sorted(set(manual_flags)),
                "protocol_recovery": {
                    "canonical_protocol_id": protocol_match.row.get("protocol_id", "") if protocol_match else "",
                    "canonical_protocol_name": protocol_match.row.get("name", "") if protocol_match else "",
                    "canonical_protocol_slug": protocol_match.row.get("slug", "") if protocol_match else "",
                    "reasons": protocol_reasons,
                },
                "ranked_candidates_if_unresolved": match_result.get("ranked_candidates", []),
            }
        )

    manifest_path = script_dir / "linkage_manifest.csv"
    audit_path = script_dir / "linkage_audit.json"
    summary_path = script_dir / "linkage_summary.csv"
    results_path = script_dir / "results.json"

    manifest_fields = [
        "replay_incident",
        "replay_slug",
        "replay_chain",
        "replay_attack_family",
        "replay_loss_usd",
        "replay_status",
        "match_status",
        "match_type",
        "match_stage",
        "matched_incident_id",
        "matched_event_date",
        "matched_target",
        "matched_protocol_slug_guess",
        "matched_attack_family",
        "matched_loss_usd",
        "canonical_protocol_id",
        "canonical_protocol_name",
        "canonical_protocol_slug",
        "candidate_count_final_stage",
        "ambiguous_stage_count",
        "manual_review_flag",
        "manual_review_reasons",
        "protocol_recovery_reasons",
        "blocker",
        "verified",
    ]
    write_csv(manifest_path, manifest_rows, manifest_fields)

    summary_rows = [
        {"metric": "replay_rows", "value": len(replay_rows)},
        {"metric": "corpus_rows", "value": len(incident_records)},
        {"metric": "exact_matches", "value": summary_counter.get("matched_exact", 0)},
        {"metric": "heuristic_matches", "value": summary_counter.get("matched_heuristic", 0)},
        {"metric": "unresolved_cases", "value": summary_counter.get("unresolved", 0)},
        {"metric": "duplicate_candidate_incidents", "value": duplicate_candidate_incidents},
        {"metric": "manual_review_flagged", "value": manual_review_count},
    ]
    for stage_name, count in sorted(stage_counter.items()):
        summary_rows.append({"metric": f"stage_{stage_name}", "value": count})
    write_csv(summary_path, summary_rows, ["metric", "value"])

    audit_payload = {
        "generated_at": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "inputs": {name: str(path) for name, path in resolved_inputs.items()},
        "schema": {
            "incidents_columns": list(incident_rows[0].keys()) if incident_rows else [],
            "protocols_columns": list(protocol_rows[0].keys()) if protocol_rows else [],
            "replay_results_columns": list(replay_rows[0].keys()) if replay_rows else [],
            "replay_blockers_columns": list(blocker_rows[0].keys()) if blocker_rows else [],
        },
        "matching_policy": {
            "exact_stages": ["exact_slug"],
            "heuristic_stages": [
                "slug_plus_loss",
                "slug_plus_attack_loss",
                "exact_target",
                "target_plus_attack_loss",
                "token_attack_loss_fingerprint",
            ],
            "ambiguity_rule": "Any stage producing more than one candidate increments ambiguous_stage_count.",
            "manual_review_rules": [
                "alias_or_slug_divergence",
                "taxonomy_mismatch_attack_family",
                "token_fingerprint_match",
                "unresolved",
            ],
        },
        "counts": {
            "replay_rows": len(replay_rows),
            "corpus_rows": len(incident_records),
            "exact_matches": summary_counter.get("matched_exact", 0),
            "heuristic_matches": summary_counter.get("matched_heuristic", 0),
            "unresolved_cases": summary_counter.get("unresolved", 0),
            "duplicate_candidate_incidents": duplicate_candidate_incidents,
            "manual_review_flagged": manual_review_count,
        },
        "stage_counts": dict(stage_counter),
        "records": audit_records,
    }
    with audit_path.open("w", encoding="utf-8") as handle:
        json.dump(audit_payload, handle, indent=2, ensure_ascii=False)

    results_payload = {
        "status": "success" if not unresolved_rows else "partial_success",
        "metrics": {
            "replay_rows": len(replay_rows),
            "corpus_rows": len(incident_records),
            "exact_matches": summary_counter.get("matched_exact", 0),
            "heuristic_matches": summary_counter.get("matched_heuristic", 0),
            "unresolved_cases": summary_counter.get("unresolved", 0),
            "duplicate_candidate_incidents": duplicate_candidate_incidents,
            "manual_review_flagged": manual_review_count,
        },
        "artifacts": {
            "linkage_manifest_csv": str(manifest_path.name),
            "linkage_audit_json": str(audit_path.name),
            "linkage_summary_csv": str(summary_path.name),
        },
        "resolved_inputs": {name: str(path) for name, path in resolved_inputs.items()},
        "notes": [],
    }
    if unresolved_rows:
        results_payload["notes"].append("Some replay incidents remain unresolved; see linkage_audit.json.")
    with results_path.open("w", encoding="utf-8") as handle:
        json.dump(results_payload, handle, indent=2, ensure_ascii=False)

    safe_print("Wrote linkage_manifest.csv, linkage_audit.json, linkage_summary.csv, and results.json")
    if unresolved_rows:
        safe_print(f"Unresolved incidents: {len(unresolved_rows)}")
    else:
        safe_print("All replay incidents linked to a unique corpus row.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "failure",
            "error": f"{type(exc).__name__}: {exc}",
        }
        try:
            with (Path(__file__).resolve().parent / "results.json").open("w", encoding="utf-8") as handle:
                json.dump(error_payload, handle, indent=2, ensure_ascii=False)
        except Exception:
            pass
        safe_print(error_payload["error"], file=sys.stderr)
        raise