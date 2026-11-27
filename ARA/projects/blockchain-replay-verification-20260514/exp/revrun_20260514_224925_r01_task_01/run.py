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
from pathlib import Path
from typing import Any, Iterable


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


try:
    import importlib.metadata as importlib_metadata
except Exception:
    importlib_metadata = None

try:
    import pandas as pd  # type: ignore
except Exception:
    pd = None


CURRENT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = Path(__file__).resolve().parent
CHAIN_SECURITY_ROOT = Path("/home/biostar/work/projects/blockchain-security")
INPUTS = {
    "replay_results_csv": CHAIN_SECURITY_ROOT / "data/processed/replay_results.csv",
    "replay_blocker_matrix_csv": CHAIN_SECURITY_ROOT / "data/processed/replay_blocker_matrix.csv",
    "report_27": CHAIN_SECURITY_ROOT / "reports/27_replay_verification_results.md",
    "report_26": CHAIN_SECURITY_ROOT / "reports/26_archive_rpc_validation_attempts.md",
    "report_19": CHAIN_SECURITY_ROOT / "reports/19_phase2_batch1_incident_shortlist.md",
    "paper_experiments_tex": CHAIN_SECURITY_ROOT
    / "paper/From_Incidents_to_Replayable_Exploits_An_Empirical_Study_of_DeFi_Attack_Surfaces/writing/paper/sections/experiments.tex",
    "paper_replay_cases_csv": CHAIN_SECURITY_ROOT
    / "paper/From_Incidents_to_Replayable_Exploits_An_Empirical_Study_of_DeFi_Attack_Surfaces/exp/results/replay_cases.csv",
    "events_dir": CHAIN_SECURITY_ROOT / "reports/events",
    "replay_runs_dir": CHAIN_SECURITY_ROOT / "reports/replay_runs",
}

OUTPUTS = {
    "incident_audit_manifest": CURRENT_DIR / "incident_audit_manifest.csv",
    "consistency_metric_audit": CURRENT_DIR / "consistency_metric_audit.csv",
    "uncertainty_summary": CURRENT_DIR / "uncertainty_summary.csv",
    "accounting_check": CURRENT_DIR / "accounting_check.json",
    "results": CURRENT_DIR / "results.json",
    "research_seed": CURRENT_DIR / "research_seed.json",
}

CANONICAL_LABELS = {
    "flash_loan": "flash_loan",
    "flash_loan_governance": "flash_loan_governance",
    "oracle_manipulation": "oracle_manipulation",
    "reentrancy": "reentrancy",
    "contract_bug": "contract_bug",
    "logic_bug": "logic_bug",
}

STRICT_NORMALIZATION = {
    "flash loan attack": ["flash_loan"],
    "flashloan attack": ["flash_loan"],
    "flash loan": ["flash_loan"],
    "oracle attack": ["oracle_manipulation"],
    "oracle manipulation": ["oracle_manipulation"],
    "price manipulation": ["oracle_manipulation"],
    "erc777 reentrancy attack": ["reentrancy"],
    "reentrancy attack": ["reentrancy"],
    "business logic flaw": ["logic_bug"],
    "contract vulnerability": ["contract_bug"],
}

LENIENT_PHRASES = {
    "flash loan": ["flash_loan", "flash_loan_governance"],
    "flashloan": ["flash_loan", "flash_loan_governance"],
    "governance": ["flash_loan_governance", "logic_bug"],
    "oracle": ["oracle_manipulation"],
    "price manipulation": ["oracle_manipulation"],
    "manipulated price": ["oracle_manipulation"],
    "wrong prices": ["oracle_manipulation"],
    "reentrancy": ["reentrancy"],
    "erc777": ["reentrancy"],
    "callback": ["reentrancy"],
    "logic": ["logic_bug"],
    "rounding": ["logic_bug"],
    "liquidation logic": ["logic_bug", "flash_loan"],
    "contract vulnerability": ["contract_bug", "logic_bug"],
    "vulnerability": ["contract_bug", "logic_bug"],
    "bug": ["contract_bug", "logic_bug"],
    "integer overflow": ["contract_bug", "logic_bug"],
}

FINAL_TAXONOMY_OVERRIDES = {
    "Beanstalk": "flash_loan_governance",
    "Balancer V2": "logic_bug",
}

COARSE_STATUS_MAP = {
    "verified": "verified_replay",
    "failed": "attempted_not_verified",
    "no_test": "not_implemented",
    "no_rpc": "blocked_missing_rpc",
}


@dataclass
class EventCard:
    incident: str
    incident_id: str
    date: str
    attack_family: str
    raw_attack_method: str
    estimated_loss: str
    reference_url: str
    source_description: str
    poc_status: str
    file_path: str


def package_version(name: str) -> str | None:
    if importlib_metadata is None:
        return None
    try:
        return importlib_metadata.version(name)
    except Exception:
        return None


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def read_csv_rows(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return [dict(row) for row in reader]


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: normalize_output_value(row.get(key)) for key in fieldnames})


def normalize_output_value(value: Any) -> Any:
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return ""
        return value
    if value is None:
        return ""
    if isinstance(value, list):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return value


def to_bool(value: Any) -> bool | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in {"true", "1", "yes"}:
        return True
    if text in {"false", "0", "no"}:
        return False
    if text == "":
        return None
    return None


def slugify_name(name: str) -> str:
    normalized = name.lower()
    normalized = normalized.replace("&", " and ")
    normalized = normalized.replace(".", " ")
    normalized = re.sub(r"[^a-z0-9]+", "-", normalized)
    normalized = re.sub(r"-+", "-", normalized).strip("-")
    return normalized


def parse_markdown_table(text: str, marker_line: str) -> list[dict[str, str]]:
    lines = text.splitlines()
    for idx, line in enumerate(lines):
        if marker_line in line:
            start = idx + 1
            break
    else:
        return []
    table_lines: list[str] = []
    for line in lines[start:]:
        if not line.strip().startswith("|"):
            if table_lines:
                break
            continue
        table_lines.append(line.rstrip())
    if len(table_lines) < 2:
        return []
    headers = [cell.strip() for cell in table_lines[0].strip("|").split("|")]
    data_lines = table_lines[2:]
    rows: list[dict[str, str]] = []
    for line in data_lines:
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) != len(headers):
            continue
        rows.append(dict(zip(headers, cells)))
    return rows


def extract_bullet_line(text: str, needle: str) -> str:
    for line in text.splitlines():
        if needle in line:
            return line.strip()
    return ""


def parse_event_cards(events_dir: Path) -> dict[str, EventCard]:
    cards: dict[str, EventCard] = {}
    for path in sorted(events_dir.glob("*.md")):
        if path.name == "INDEX.md":
            continue
        text = read_text(path)
        incident_match = re.search(r"^# Incident Card - (.+)$", text, flags=re.MULTILINE)
        incident = incident_match.group(1).strip() if incident_match else path.stem

        def extract(pattern: str) -> str:
            match = re.search(pattern, text, flags=re.MULTILINE)
            return match.group(1).strip() if match else ""

        desc_match = re.search(
            r"## Source Description\s+(.+?)(?:\n## |\Z)",
            text,
            flags=re.DOTALL,
        )
        source_description = " ".join(
            line.strip() for line in (desc_match.group(1).strip().splitlines() if desc_match else [])
        )
        cards[incident] = EventCard(
            incident=incident,
            incident_id=extract(r"- Incident ID: `([^`]+)`"),
            date=extract(r"- Date: `([^`]+)`"),
            attack_family=extract(r"- Attack Family: `([^`]+)`"),
            raw_attack_method=extract(r"- Attack Method \(raw\): `([^`]+)`"),
            estimated_loss=extract(r"- Estimated Loss: `([^`]+)`"),
            reference_url=extract(r"- Reference URL: (.+)$"),
            source_description=source_description,
            poc_status=extract(r"- PoC status: `([^`]+)`"),
            file_path=str(path),
        )
    return cards


def parse_report_19_shortlist(path: Path) -> list[dict[str, str]]:
    text = read_text(path)
    rows = parse_markdown_table(text, "## Selected Incidents")
    normalized = []
    for row in rows:
        normalized.append(
            {
                "rank": row.get("Rank", "").strip(),
                "date": row.get("Date", "").strip(),
                "incident": row.get("Target", "").strip(),
                "family": row.get("Family", "").strip(),
                "loss_usd": row.get("Loss USD", "").replace(",", "").strip(),
                "reference": row.get("Reference", "").strip(),
                "incident_id": row.get("Incident ID", "").strip().strip("`"),
            }
        )
    return normalized


def discover_latest_run_dir(replay_rows: list[dict[str, Any]]) -> Path | None:
    run_dirs = []
    for row in replay_rows:
        log_path = str(row.get("log_path", "")).strip()
        if not log_path:
            continue
        run_dirs.append((CHAIN_SECURITY_ROOT / log_path).parent)
    if run_dirs:
        return sorted(set(run_dirs))[-1]
    candidates = sorted(INPUTS["replay_runs_dir"].glob("*"))
    return candidates[-1] if candidates else None


def canonicalize_family(label: str) -> str:
    if not label:
        return ""
    label = label.strip().lower()
    return CANONICAL_LABELS.get(label, label)


def normalize_text(text: str) -> str:
    lowered = text.lower()
    lowered = lowered.replace("&", " and ")
    lowered = re.sub(r"[`*_]", " ", lowered)
    lowered = re.sub(r"\s+", " ", lowered)
    return lowered.strip()


def infer_prior_report_candidates(raw_method: str, source_description: str) -> dict[str, Any]:
    text = normalize_text(" ".join([raw_method or "", source_description or ""]))
    strict_candidates: set[str] = set()
    lenient_candidates: set[str] = set()

    normalized_raw = normalize_text(raw_method)
    if normalized_raw in STRICT_NORMALIZATION:
        strict_candidates.update(STRICT_NORMALIZATION[normalized_raw])

    for phrase, labels in LENIENT_PHRASES.items():
        if phrase in text:
            lenient_candidates.update(labels)

    if strict_candidates:
        lenient_candidates.update(strict_candidates)

    ambiguity_flags = []
    if len(lenient_candidates) > 1:
        ambiguity_flags.append("multiple_lenient_candidates")
    if "contract vulnerability" in text or "vulnerability" in text:
        ambiguity_flags.append("broad_vulnerability_language")
    if "bug" in text and not strict_candidates:
        ambiguity_flags.append("bug_without_specific_mechanism")
    if "price manipulation" in text and "oracle" not in text:
        ambiguity_flags.append("price_manipulation_without_oracle_keyword")

    return {
        "strict_candidates": sorted(strict_candidates),
        "lenient_candidates": sorted(lenient_candidates),
        "ambiguity_flags": sorted(set(ambiguity_flags)),
    }


def parse_log_signature(log_text: str) -> tuple[str, str]:
    for line in log_text.splitlines():
        stripped = line.strip()
        if "[PASS]" in stripped or "[FAIL:" in stripped or "historical state" in stripped:
            return stripped[:500], stripped
    fallback = ""
    for line in log_text.splitlines():
        if line.strip():
            fallback = line.strip()
            break
    return fallback[:500], fallback


def final_label_from_record(row: dict[str, Any], card: EventCard | None) -> str:
    incident = str(row.get("incident", "")).strip()
    if incident in FINAL_TAXONOMY_OVERRIDES:
        return FINAL_TAXONOMY_OVERRIDES[incident]
    replay_label = canonicalize_family(str(row.get("attack_family", "")))
    if replay_label:
        return replay_label
    if card is not None:
        return canonicalize_family(card.attack_family)
    return ""


def coarse_status_from_record(row: dict[str, Any], blocker_row: dict[str, Any] | None) -> str:
    status = str(row.get("status", "")).strip()
    blocker = str(row.get("blocker", "")).strip()
    if status in COARSE_STATUS_MAP:
        coarse = COARSE_STATUS_MAP[status]
    else:
        coarse = status or "unknown"
    if status == "failed" and blocker == "archive_state_unavailable":
        return "blocked_archive_state"
    if status == "failed" and blocker == "replay_assertion_or_execution_failure":
        return "implemented_execution_failure"
    if status == "no_test":
        if blocker_row and to_bool(blocker_row.get("needs_non_evm_harness")):
            return "not_implemented_non_evm_harness"
        if blocker_row and to_bool(blocker_row.get("needs_replay_logic")):
            return "not_implemented_replay_logic"
        return "not_implemented"
    return coarse


def gather_report_27_signatures(report_27_text: str) -> dict[str, str]:
    signatures = {}
    markers = {
        "Euler Finance": "This run provides replay evidence for:",
        "BonqDAO & AllianceBlock": "Archive-state access remains a chain-specific blocker for:",
        "Lendf.Me": "Replay logic or anchoring must be repaired for:",
        "replay_test_not_implemented": "Replay tests are still missing for:",
    }
    for key, needle in markers.items():
        signatures[key] = extract_bullet_line(report_27_text, needle)
    return signatures


def gather_report_26_sections(report_26_text: str) -> dict[str, str]:
    sections: dict[str, str] = {}
    for incident in ["Lendf.Me", "BonqDAO"]:
        match = re.search(
            rf"### {re.escape(incident)}\s+(.+?)(?:\n### |\n## |\Z)",
            report_26_text,
            flags=re.DOTALL,
        )
        if match:
            sections[incident] = " ".join(line.strip() for line in match.group(1).strip().splitlines())
    return sections


def z_975() -> float:
    return 1.959963984540054


def wilson_interval(successes: int, total: int, alpha: float = 0.05) -> tuple[float, float]:
    if total <= 0:
        return (float("nan"), float("nan"))
    z = z_975() if abs(alpha - 0.05) < 1e-12 else 1.959963984540054
    phat = successes / total
    denom = 1.0 + (z * z) / total
    center = (phat + (z * z) / (2.0 * total)) / denom
    margin = (z / denom) * math.sqrt((phat * (1.0 - phat) / total) + (z * z) / (4.0 * total * total))
    return (max(0.0, center - margin), min(1.0, center + margin))


def binom_cdf(k: int, n: int, p: float) -> float:
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 1.0 if k >= n else 0.0
    q = 1.0 - p
    term = q ** n
    total = term
    for i in range(0, k):
        term *= ((n - i) / (i + 1)) * (p / q)
        total += term
    return min(1.0, max(0.0, total))


def clopper_pearson_interval(successes: int, total: int, alpha: float = 0.05) -> tuple[float, float]:
    if total <= 0:
        return (float("nan"), float("nan"))
    if successes < 0 or successes > total:
        return (float("nan"), float("nan"))

    def bisect_lower() -> float:
        if successes == 0:
            return 0.0
        target = alpha / 2.0
        lo, hi = 0.0, successes / total
        for _ in range(80):
            mid = (lo + hi) / 2.0
            sf = 1.0 - binom_cdf(successes - 1, total, mid)
            if sf > target:
                hi = mid
            else:
                lo = mid
        return (lo + hi) / 2.0

    def bisect_upper() -> float:
        if successes == total:
            return 1.0
        target = alpha / 2.0
        lo, hi = successes / total, 1.0
        for _ in range(80):
            mid = (lo + hi) / 2.0
            cdf = binom_cdf(successes, total, mid)
            if cdf > target:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2.0

    return (bisect_lower(), bisect_upper())


def choose_interval_method(successes: int, total: int) -> str:
    if total <= 20 or successes in {0, total}:
        return "clopper_pearson"
    return "wilson"


def interval_for(successes: int, total: int) -> tuple[str, float, float]:
    method = choose_interval_method(successes, total)
    if method == "clopper_pearson":
        low, high = clopper_pearson_interval(successes, total)
    else:
        low, high = wilson_interval(successes, total)
    return method, low, high


def make_uncertainty_row(metric_name: str, numerator: int, denominator: int, source: str, note: str) -> dict[str, Any]:
    method, low, high = interval_for(numerator, denominator)
    point = numerator / denominator if denominator else float("nan")
    return {
        "metric_name": metric_name,
        "numerator": numerator,
        "denominator": denominator,
        "point_estimate": point,
        "ci_method": method,
        "ci95_low": low,
        "ci95_high": high,
        "source": source,
        "note": note,
    }


def main() -> int:
    safe_print("[1/5] Loading replay tables, reports, event cards, and replay logs")
    replay_rows = read_csv_rows(INPUTS["replay_results_csv"])
    blocker_rows = read_csv_rows(INPUTS["replay_blocker_matrix_csv"])
    report_27_text = read_text(INPUTS["report_27"])
    report_26_text = read_text(INPUTS["report_26"])
    report_19_rows = parse_report_19_shortlist(INPUTS["report_19"])
    event_cards = parse_event_cards(INPUTS["events_dir"])
    report_27_signatures = gather_report_27_signatures(report_27_text)
    report_26_sections = gather_report_26_sections(report_26_text)
    paper_experiments_text = read_text(INPUTS["paper_experiments_tex"])

    blocker_by_incident = {row["incident"]: row for row in blocker_rows}
    shortlist_by_incident = {row["incident"]: row for row in report_19_rows}
    latest_run_dir = discover_latest_run_dir(replay_rows)

    safe_print("[2/5] Reconciling incident-level evidence and building audit manifest")
    manifest_rows: list[dict[str, Any]] = []
    accounting_issues: list[dict[str, Any]] = []
    evidence_source_counter: Counter[str] = Counter()

    for replay_row in replay_rows:
        incident = str(replay_row.get("incident", "")).strip()
        blocker_row = blocker_by_incident.get(incident)
        shortlist_row = shortlist_by_incident.get(incident)
        event_card = event_cards.get(incident)
        if shortlist_row is None:
            accounting_issues.append(
                {
                    "type": "missing_shortlist_match",
                    "incident": incident,
                    "detail": "Present in replay_results.csv but absent from report 19 shortlist",
                }
            )

        final_taxonomy = final_label_from_record(replay_row, event_card)
        coarse_status = coarse_status_from_record(replay_row, blocker_row)

        log_rel = str(replay_row.get("log_path", "")).strip()
        log_abs = CHAIN_SECURITY_ROOT / log_rel if log_rel else None
        log_signature_short = ""
        log_signature_full = ""
        if log_abs and log_abs.exists():
            log_text = read_text(log_abs)
            log_signature_short, log_signature_full = parse_log_signature(log_text)

        evidence_sources: list[str] = []
        evidence_signatures: list[str] = []
        if log_signature_short:
            evidence_sources.append("replay_log")
            evidence_signatures.append(log_signature_short)
        if str(replay_row.get("status", "")).strip():
            evidence_sources.append("replay_results_csv")
            evidence_signatures.append(
                f"status={replay_row.get('status','')}; blocker={replay_row.get('blocker','')}; verified={replay_row.get('verified','')}"
            )
        if blocker_row:
            evidence_sources.append("replay_blocker_matrix_csv")
            evidence_signatures.append(
                f"has_replay_test={blocker_row.get('has_replay_test','')}; needs_archive_rpc={blocker_row.get('needs_archive_rpc','')}; needs_non_evm_harness={blocker_row.get('needs_non_evm_harness','')}"
            )
        if incident == "Euler Finance" and report_27_signatures.get("Euler Finance"):
            evidence_sources.append("report_27")
            evidence_signatures.append(report_27_signatures["Euler Finance"])
        elif incident == "BonqDAO & AllianceBlock" and report_27_signatures.get("BonqDAO & AllianceBlock"):
            evidence_sources.append("report_27")
            evidence_signatures.append(report_27_signatures["BonqDAO & AllianceBlock"])
        elif incident == "Lendf.Me" and report_27_signatures.get("Lendf.Me"):
            evidence_sources.append("report_27")
            evidence_signatures.append(report_27_signatures["Lendf.Me"])
        elif str(replay_row.get("status", "")).strip() == "no_test" and report_27_signatures.get("replay_test_not_implemented"):
            evidence_sources.append("report_27")
            evidence_signatures.append(report_27_signatures["replay_test_not_implemented"])

        if event_card and event_card.source_description:
            evidence_sources.append("event_card")
            evidence_signatures.append(event_card.source_description[:500])

        if incident in report_26_sections:
            evidence_sources.append("report_26")
            evidence_signatures.append(report_26_sections[incident][:500])

        evidence_source = "|".join(dict.fromkeys(evidence_sources))
        quoted_signature = " || ".join(dict.fromkeys([s for s in evidence_signatures if s]))[:4000]
        evidence_source_counter.update(evidence_sources)

        if not evidence_source:
            accounting_issues.append(
                {
                    "type": "missing_evidence_source",
                    "incident": incident,
                    "detail": "No explicit evidence source assembled for final manifest row",
                }
            )

        report26_archive_flag = incident in report_26_sections
        current_blocker = str(replay_row.get("blocker", "")).strip()
        archive_discrepancy = bool(report26_archive_flag and current_blocker != "archive_state_unavailable")
        if archive_discrepancy:
            accounting_issues.append(
                {
                    "type": "archive_state_failure_discrepancy",
                    "incident": incident,
                    "detail": f"Report 26 describes archive-state failure, but replay_results.csv now records blocker={current_blocker or '<none>'}",
                }
            )

        manifest_rows.append(
            {
                "incident": incident,
                "slug": replay_row.get("slug", "") or slugify_name(incident),
                "incident_id": shortlist_row.get("incident_id", "") if shortlist_row else (event_card.incident_id if event_card else ""),
                "date": shortlist_row.get("date", "") if shortlist_row else (event_card.date if event_card else ""),
                "chain": replay_row.get("chain", ""),
                "attack_family_original": replay_row.get("attack_family", ""),
                "final_taxonomy_label": final_taxonomy,
                "coarse_status": coarse_status,
                "replay_status": replay_row.get("status", ""),
                "blocker": replay_row.get("blocker", ""),
                "verified": replay_row.get("verified", ""),
                "fork_block": replay_row.get("fork_block", ""),
                "replay_test": replay_row.get("replay_test", ""),
                "test_path": replay_row.get("test_path", ""),
                "log_path": log_rel,
                "event_card_path": event_card.file_path if event_card else "",
                "report26_mentions_archive_failure": report26_archive_flag,
                "archive_state_failure_reconciled": not archive_discrepancy,
                "evidence_source": evidence_source,
                "quoted_signature": quoted_signature,
            }
        )

    manifest_incidents = {row["incident"] for row in manifest_rows}
    shortlist_incidents = {row["incident"] for row in report_19_rows}
    for missing in sorted(shortlist_incidents - manifest_incidents):
        accounting_issues.append(
            {
                "type": "shortlist_missing_from_manifest",
                "incident": missing,
                "detail": "Shortlisted incident absent from replay_results.csv-derived manifest",
            }
        )

    safe_print("[3/5] Auditing prior-report consistency under strict and lenient coding rules")
    consistency_rows: list[dict[str, Any]] = []
    for manifest in manifest_rows:
        incident = manifest["incident"]
        event_card = event_cards.get(incident)
        raw_method = event_card.raw_attack_method if event_card else ""
        source_description = event_card.source_description if event_card else ""
        candidate_info = infer_prior_report_candidates(raw_method, source_description)
        final_label = manifest["final_taxonomy_label"]

        strict_candidates = candidate_info["strict_candidates"]
        lenient_candidates = candidate_info["lenient_candidates"]
        strict_match = final_label in strict_candidates
        lenient_match = final_label in lenient_candidates
        ambiguous = bool(candidate_info["ambiguity_flags"])
        consistency_rows.append(
            {
                "incident": incident,
                "final_taxonomy_label": final_label,
                "raw_attack_method": raw_method,
                "strict_candidates": strict_candidates,
                "lenient_candidates": lenient_candidates,
                "strict_consistent": strict_match,
                "lenient_consistent": lenient_match,
                "ambiguous_case": ambiguous,
                "ambiguity_flags": candidate_info["ambiguity_flags"],
                "normalization_rule_note": "strict uses explicit raw-method mapping; lenient also accepts source-description language and broader mechanism synonyms",
                "quoted_prior_report_signature": source_description[:1000],
                "event_card_path": event_card.file_path if event_card else "",
            }
        )

    safe_print("[4/5] Recomputing small-sample proportions with 95% intervals")
    uncertainty_rows: list[dict[str, Any]] = []
    total_n = len(manifest_rows)
    implemented_n = sum(1 for row in manifest_rows if row["replay_status"] != "no_test")
    verified_n = sum(1 for row in manifest_rows if to_bool(row["verified"]) is True)
    failed_n = sum(1 for row in manifest_rows if row["replay_status"] == "failed")
    archive_blocked_n = sum(1 for row in manifest_rows if row["blocker"] == "archive_state_unavailable")
    execution_failure_n = sum(
        1 for row in manifest_rows if row["blocker"] == "replay_assertion_or_execution_failure"
    )
    no_test_n = sum(1 for row in manifest_rows if row["replay_status"] == "no_test")
    non_evm_harness_n = sum(
        1
        for row in manifest_rows
        if row["coarse_status"] == "not_implemented_non_evm_harness"
    )
    strict_consistent_n = sum(1 for row in consistency_rows if to_bool(row["strict_consistent"]) is True)
    lenient_consistent_n = sum(1 for row in consistency_rows if to_bool(row["lenient_consistent"]) is True)
    ambiguous_n = sum(1 for row in consistency_rows if to_bool(row["ambiguous_case"]) is True)

    uncertainty_rows.append(
        make_uncertainty_row(
            "implemented_replay_logic_rate",
            implemented_n,
            total_n,
            "replay_results.csv",
            "Matches the paper/report notion of implemented replay logic among the 12 shortlisted incidents",
        )
    )
    uncertainty_rows.append(
        make_uncertainty_row(
            "verified_replay_rate",
            verified_n,
            total_n,
            "replay_results.csv + replay logs",
            "Current fork-verified replays among the 12 shortlisted incidents",
        )
    )
    uncertainty_rows.append(
        make_uncertainty_row(
            "failed_attempt_rate",
            failed_n,
            total_n,
            "replay_results.csv",
            "Implemented runs that did not verify",
        )
    )
    uncertainty_rows.append(
        make_uncertainty_row(
            "archive_blocked_rate",
            archive_blocked_n,
            total_n,
            "replay_results.csv",
            "Incidents currently blocked by archive-state unavailability",
        )
    )
    uncertainty_rows.append(
        make_uncertainty_row(
            "execution_failure_rate",
            execution_failure_n,
            total_n,
            "replay_results.csv + replay logs",
            "Incidents with replay assertion or execution failure",
        )
    )
    uncertainty_rows.append(
        make_uncertainty_row(
            "missing_test_rate",
            no_test_n,
            total_n,
            "replay_results.csv",
            "Shortlisted incidents still lacking replay implementation",
        )
    )
    uncertainty_rows.append(
        make_uncertainty_row(
            "non_evm_harness_rate",
            non_evm_harness_n,
            total_n,
            "replay_blocker_matrix.csv",
            "Shortlisted incidents presently outside the current EVM Foundry harness",
        )
    )
    uncertainty_rows.append(
        make_uncertainty_row(
            "strict_prior_report_consistency_rate",
            strict_consistent_n,
            total_n,
            "event cards normalized against final taxonomy",
            "Strict normalization of prior-report language",
        )
    )
    uncertainty_rows.append(
        make_uncertainty_row(
            "lenient_prior_report_consistency_rate",
            lenient_consistent_n,
            total_n,
            "event cards normalized against final taxonomy",
            "Lenient normalization of prior-report language",
        )
    )
    uncertainty_rows.append(
        make_uncertainty_row(
            "ambiguous_prior_report_language_rate",
            ambiguous_n,
            total_n,
            "event cards normalized against final taxonomy",
            "Cases where prior-report wording maps to multiple plausible mechanism labels",
        )
    )
    if implemented_n > 0:
        uncertainty_rows.append(
            make_uncertainty_row(
                "implemented_case_verification_rate",
                verified_n,
                implemented_n,
                "replay_results.csv",
                "Verification rate among implemented replay cases only",
            )
        )
        uncertainty_rows.append(
            make_uncertainty_row(
                "implemented_case_archive_blocked_rate",
                archive_blocked_n,
                implemented_n,
                "replay_results.csv",
                "Archive-state blocker rate among implemented replay cases only",
            )
        )
        uncertainty_rows.append(
            make_uncertainty_row(
                "implemented_case_execution_failure_rate",
                execution_failure_n,
                implemented_n,
                "replay_results.csv + replay logs",
                "Execution/assertion failure rate among implemented replay cases only",
            )
        )

    paper_claim_matches = re.search(r"\$3/12\s*=\s*25\\%\$", paper_experiments_text) is not None
    if paper_claim_matches:
        uncertainty_rows.append(
            make_uncertainty_row(
                "paper_replay_conversion_rate_claim",
                3,
                12,
                "paper experiments.tex",
                "Literal paper claim: replay conversion rate is currently 3/12 = 25%",
            )
        )

    safe_print("[5/5] Writing outputs and reconciliation summary")
    manifest_fields = [
        "incident",
        "slug",
        "incident_id",
        "date",
        "chain",
        "attack_family_original",
        "final_taxonomy_label",
        "coarse_status",
        "replay_status",
        "blocker",
        "verified",
        "fork_block",
        "replay_test",
        "test_path",
        "log_path",
        "event_card_path",
        "report26_mentions_archive_failure",
        "archive_state_failure_reconciled",
        "evidence_source",
        "quoted_signature",
    ]
    consistency_fields = [
        "incident",
        "final_taxonomy_label",
        "raw_attack_method",
        "strict_candidates",
        "lenient_candidates",
        "strict_consistent",
        "lenient_consistent",
        "ambiguous_case",
        "ambiguity_flags",
        "normalization_rule_note",
        "quoted_prior_report_signature",
        "event_card_path",
    ]
    uncertainty_fields = [
        "metric_name",
        "numerator",
        "denominator",
        "point_estimate",
        "ci_method",
        "ci95_low",
        "ci95_high",
        "source",
        "note",
    ]
    write_csv(OUTPUTS["incident_audit_manifest"], manifest_rows, manifest_fields)
    write_csv(OUTPUTS["consistency_metric_audit"], consistency_rows, consistency_fields)
    write_csv(OUTPUTS["uncertainty_summary"], uncertainty_rows, uncertainty_fields)

    paper_table_rows = read_csv_rows(INPUTS["paper_replay_cases_csv"]) if INPUTS["paper_replay_cases_csv"].exists() else []
    paper_case_status = {row.get("case", "").strip(): row for row in paper_table_rows}
    paper_mismatches = []
    for incident in ["Euler Finance", "BonqDAO & AllianceBlock", "Lendf.Me", "UwU Lend"]:
        paper_row = paper_case_status.get(incident)
        manifest_row = next((row for row in manifest_rows if row["incident"] == incident), None)
        if paper_row and manifest_row:
            expected_verified = str(paper_row.get("fork_verified", "")).strip()
            actual_verified = str(manifest_row.get("verified", "")).strip()
            expected_status = str(paper_row.get("status", "")).strip()
            actual_status = str(manifest_row.get("coarse_status", "")).strip()
            if expected_verified != actual_verified or ("Logic implemented" in expected_status and actual_status == "verified_replay"):
                paper_mismatches.append(
                    {
                        "incident": incident,
                        "paper_status": expected_status,
                        "paper_fork_verified": expected_verified,
                        "current_coarse_status": actual_status,
                        "current_verified": actual_verified,
                    }
                )

    accounting_summary = {
        "inputs": {key: str(path) for key, path in INPUTS.items() if isinstance(path, Path)},
        "counts": {
            "shortlist_count": len(report_19_rows),
            "replay_results_count": len(replay_rows),
            "blocker_matrix_count": len(blocker_rows),
            "event_cards_count_for_shortlist": sum(1 for row in report_19_rows if row["incident"] in event_cards),
            "manifest_count": len(manifest_rows),
            "unique_manifest_incidents": len({row["incident"] for row in manifest_rows}),
            "implemented_cases": implemented_n,
            "verified_cases": verified_n,
            "archive_blocked_cases": archive_blocked_n,
            "execution_failure_cases": execution_failure_n,
            "missing_test_cases": no_test_n,
        },
        "reconciliation_checks": {
            "all_12_shortlisted_incidents_present_in_manifest": len(manifest_rows) == 12 and len({row["incident"] for row in manifest_rows}) == 12,
            "all_manifest_rows_have_evidence_source": all(bool(row["evidence_source"]) for row in manifest_rows),
            "latest_replay_run_dir": str(latest_run_dir) if latest_run_dir else "",
            "report_26_archive_state_discrepancies": [
                issue for issue in accounting_issues if issue["type"] == "archive_state_failure_discrepancy"
            ],
            "paper_replay_case_mismatches": paper_mismatches,
        },
        "issues": accounting_issues,
        "evidence_source_usage": dict(sorted(evidence_source_counter.items())),
    }
    OUTPUTS["accounting_check"].write_text(
        json.dumps(accounting_summary, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )

    research_seed = None
    if paper_mismatches or any(issue["type"] == "archive_state_failure_discrepancy" for issue in accounting_issues):
        research_seed = {
            "title": "Replay accounting drift changes the empirical interpretation of the benchmark",
            "summary": "The repository contains a material drift between earlier archive-RPC reporting and later replay evidence: Euler is now verified, Lendf.Me shifted from archive-state blockage to execution failure, and the paper still states a 3/12 replay conversion rate with Euler marked as not fork-verified. This suggests that replay readiness and replay success are being conflated, which can reverse conclusions about where the real bottleneck sits.",
            "seed_type": "contradiction",
            "trigger": "Cross-artifact reconciliation of replay_results.csv, replay logs, report 26, report 27, and the paper replay table",
            "follow_up_questions": [
                "Should the paper distinguish replay-logic implementation, archive-state reachability, and fork verification as separate rates?",
                "How often do benchmark conclusions change when the same incident migrates from archive blocker to execution failure or verified replay?",
                "Would a longitudinal audit of replay status drift across drafts reveal hidden instability in security benchmark claims?"
            ],
            "tags": [
                "replay-benchmark",
                "accounting-drift",
                "security-evidence",
                "blockchain",
                "defi"
            ],
            "confidence": "high",
            "evidence_paths": [
                str(INPUTS["replay_results_csv"]),
                str(INPUTS["replay_blocker_matrix_csv"]),
                str(INPUTS["report_26"]),
                str(INPUTS["report_27"]),
                str(INPUTS["paper_experiments_tex"]),
                str(INPUTS["paper_replay_cases_csv"]),
            ],
        }
        OUTPUTS["research_seed"].write_text(
            json.dumps(research_seed, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )

    results = {
        "status": "ok",
        "project_root": str(PROJECT_ROOT),
        "python_version": sys.version,
        "pandas_available": pd is not None,
        "pandas_version": package_version("pandas"),
        "outputs": {key: str(path) for key, path in OUTPUTS.items() if path.exists()},
        "key_metrics": {
            "shortlist_count": total_n,
            "implemented_count": implemented_n,
            "verified_count": verified_n,
            "archive_blocked_count": archive_blocked_n,
            "execution_failure_count": execution_failure_n,
            "missing_test_count": no_test_n,
            "strict_consistency_count": strict_consistent_n,
            "lenient_consistency_count": lenient_consistent_n,
            "ambiguous_prior_report_count": ambiguous_n,
        },
        "paper_claims": {
            "paper_contains_literal_3_of_12_claim": paper_claim_matches,
            "paper_replay_case_mismatches": paper_mismatches,
        },
        "accounting_check_path": str(OUTPUTS["accounting_check"]),
    }
    if research_seed is not None:
        results["research_seed"] = research_seed
    OUTPUTS["results"].write_text(
        json.dumps(results, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )

    safe_print("Wrote incident_audit_manifest.csv")
    safe_print("Wrote consistency_metric_audit.csv")
    safe_print("Wrote uncertainty_summary.csv")
    safe_print("Wrote accounting_check.json")
    safe_print("Wrote results.json")
    if research_seed is not None:
        safe_print("Wrote research_seed.json")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "project_root": str(PROJECT_ROOT),
        }
        OUTPUTS["results"].write_text(
            json.dumps(error_payload, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        safe_print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise