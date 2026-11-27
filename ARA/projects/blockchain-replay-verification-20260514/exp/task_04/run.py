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
import traceback
from collections import Counter, defaultdict
from dataclasses import dataclass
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


@dataclass
class Paths:
    task_dir: Path
    project_root: Path
    task03_dir: Path
    taxonomy_labels_csv: Path
    taxonomy_evidence_json: Path
    replay_report_md: Path
    archive_report_md: Path
    repair_actions_csv: Path
    consistency_audit_csv: Path
    disputed_cases_json: Path
    results_json: Path
    research_seed_json: Path
    research_seeds_json: Path


REPAIR_ACTIONS = {
    "verified_replay": "document_verified_replay_with_negative_control",
    "archive_state_failure": "acquire_archive_rpc_and_rerun",
    "post_fork_execution_revert": "repair_replay_anchor_or_execution_logic",
    "replay_not_implemented": "implement_replay_test_harness",
    "non_evm_or_harness_out_of_scope": "constrain_scope_or_build_chain_specific_harness",
}

REPORT_SIGNAL_TO_LABELS = {
    "verified_replay": {"verified_replay"},
    "archive_state_failure": {"archive_state_failure"},
    "execution_failure": {"post_fork_execution_revert"},
    "not_implemented": {"replay_not_implemented"},
    "out_of_scope": {"non_evm_or_harness_out_of_scope"},
}

NAME_ALIASES = {
    "euler finance": "Euler Finance",
    "bonqdao & allianceblock": "BonqDAO & AllianceBlock",
    "bonqdao": "BonqDAO & AllianceBlock",
    "lendf.me": "Lendf.Me",
    "fei protocol & rari capital": "Fei Protocol & Rari Capital",
    "fei/rari": "Fei Protocol & Rari Capital",
    "beanstalk": "Beanstalk",
    "uwu lend": "UwU Lend",
    "cream finance": "Cream Finance",
    "xtoken": "xToken",
    "flash.sx": "flash.sx",
    "mirror protocol": "Mirror Protocol",
    "cetus": "Cetus",
    "balancer v2": "Balancer V2",
}

PHRASE_RULES = [
    ("verified_replay", re.compile(r"\bverified replay\b|\breplay-verified\b|\bprovides replay evidence\b", re.I)),
    ("archive_state_failure", re.compile(r"\barchive[- ]state\b|\bhistorical state unavailable\b|\barchive-capable rpc\b|\barchive validation\b", re.I)),
    ("execution_failure", re.compile(r"\brepair replay anchors\b|\brepair replay anchor\b|\breplay logic\b|\bassertion/execution\b|\bexecution failure\b|\bdoes not yet reproduce\b|\boverflow\b|\bstructurally runnable\b", re.I)),
    ("not_implemented", re.compile(r"\bmissing replay test implementation\b|\breplay tests are still missing\b|\bimplementation backlog\b|\bno_test\b|\bmissing replay test\b", re.I)),
    ("out_of_scope", re.compile(r"\bout of scope\b|\bnon-evm\b|\bchain-specific harness\b", re.I)),
]


def derive_paths() -> Paths:
    task_dir = Path(__file__).resolve().parent
    project_root = task_dir.parents[2]
    task03_dir = task_dir.parent / "task_03"
    return Paths(
        task_dir=task_dir,
        project_root=project_root,
        task03_dir=task03_dir,
        taxonomy_labels_csv=task03_dir / "taxonomy_labels.csv",
        taxonomy_evidence_json=task03_dir / "taxonomy_evidence.json",
        replay_report_md=Path("/home/biostar/work/projects/blockchain-security/reports/27_replay_verification_results.md"),
        archive_report_md=Path("/home/biostar/work/projects/blockchain-security/reports/26_archive_rpc_validation_attempts.md"),
        repair_actions_csv=task_dir / "repair_actions.csv",
        consistency_audit_csv=task_dir / "consistency_audit.csv",
        disputed_cases_json=task_dir / "disputed_cases.json",
        results_json=task_dir / "results.json",
        research_seed_json=task_dir / "research_seed.json",
        research_seeds_json=task_dir / "research_seeds.json",
    )


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def load_labels(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = [{str(k): "" if v is None else str(v) for k, v in row.items()} for row in reader]
    if not rows:
        raise ValueError("taxonomy_labels.csv is empty")
    required = {"case_id", "canonical_name", "canonical_slug", "taxonomy_label"}
    missing = required - set(rows[0].keys())
    if missing:
        raise ValueError(f"taxonomy_labels.csv missing required columns: {sorted(missing)}")
    return rows


def load_evidence(path: Path) -> dict[str, Any]:
    payload = json.loads(read_text(path))
    if not isinstance(payload, dict) or "cases" not in payload or not isinstance(payload["cases"], list):
        raise ValueError("taxonomy_evidence.json missing top-level 'cases' list")
    return payload


def normalize_name(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower())


def find_case_mentions(text: str, canonical_names: list[str]) -> dict[str, list[str]]:
    raw_paragraphs = [chunk.strip() for chunk in re.split(r"\n\s*\n", text) if chunk.strip()]
    paragraphs = []
    for chunk in raw_paragraphs:
        lines = [line.strip() for line in chunk.splitlines() if line.strip()]
        if not lines:
            continue
        if all(line.startswith("|") for line in lines):
            continue
        if any(re.match(r"^#{1,6}\s", line) for line in lines):
            continue
        paragraphs.append(chunk)
    mentions: dict[str, list[str]] = {name: [] for name in canonical_names}
    alias_to_name = dict(NAME_ALIASES)
    for name in canonical_names:
        alias_to_name.setdefault(normalize_name(name), name)
    for paragraph in paragraphs:
        lower_para = normalize_name(paragraph)
        matched_names = set()
        for alias, canonical in alias_to_name.items():
            if alias and alias in lower_para:
                matched_names.add(canonical)
        if not matched_names:
            continue
        for canonical in matched_names:
            mentions.setdefault(canonical, []).append(paragraph)
    return mentions


def split_case_list(value: str) -> list[str]:
    cleaned = re.sub(r"[.`]", "", value.strip())
    if not cleaned:
        return []
    parts = [part.strip() for part in cleaned.split(",")]
    out: list[str] = []
    for part in parts:
        if not part:
            continue
        out.append(part)
    return out


def extract_report_27_claims(text: str, canonical_names: list[str]) -> dict[str, list[str]]:
    claims: dict[str, list[str]] = defaultdict(list)
    alias_lookup = {normalize_name(name): name for name in canonical_names}
    alias_lookup.update({alias: canonical for alias, canonical in NAME_ALIASES.items() if canonical in canonical_names})

    patterns = [
        ("verified_replay", re.compile(r"This run provides replay evidence for:\s*(.+?)\.", re.I | re.S)),
        ("archive_state_failure", re.compile(r"Archive-state access remains .*? for:\s*(.+?)\.", re.I | re.S)),
        ("execution_failure", re.compile(r"Replay logic or anchoring must be repaired for:\s*(.+?)\.", re.I | re.S)),
        ("not_implemented", re.compile(r"Replay tests are still missing for:\s*(.+?)\.", re.I | re.S)),
    ]
    for signal, pattern in patterns:
        match = pattern.search(text)
        if not match:
            continue
        for raw_name in split_case_list(match.group(1)):
            canonical = alias_lookup.get(normalize_name(raw_name))
            if canonical:
                claims[canonical].append(signal)
    return claims


def extract_report_26_claims(text: str, canonical_names: list[str]) -> dict[str, list[str]]:
    claims: dict[str, list[str]] = defaultdict(list)
    sections = re.split(r"\n###\s+", text)
    alias_lookup = {normalize_name(name): name for name in canonical_names}
    alias_lookup.update({alias: canonical for alias, canonical in NAME_ALIASES.items() if canonical in canonical_names})
    for section in sections[1:]:
        heading, _, body = section.partition("\n")
        canonical = alias_lookup.get(normalize_name(heading))
        if not canonical:
            continue
        lower_body = body.lower()
        if "structurally runnable" in lower_body:
            claims[canonical].append("execution_failure")
        if "historical state unavailable" in lower_body or "archive" in lower_body:
            claims[canonical].append("archive_state_failure")
    return claims


def extract_signals(paragraphs: list[str]) -> dict[str, list[str]]:
    hits: dict[str, list[str]] = defaultdict(list)
    for paragraph in paragraphs:
        for signal, pattern in PHRASE_RULES:
            if pattern.search(paragraph):
                hits[signal].append(paragraph)
    return dict(hits)


def signal_labels(signal_hits: dict[str, list[str]]) -> set[str]:
    labels: set[str] = set()
    for signal in signal_hits:
        labels.update(REPORT_SIGNAL_TO_LABELS.get(signal, set()))
    return labels


def summarize_evidence(case_payload: dict[str, Any]) -> dict[str, Any]:
    evidence_items = case_payload.get("evidence", [])
    source_types = sorted(
        {
            str(item.get("source_type"))
            for item in evidence_items
            if isinstance(item, dict) and item.get("source_type") is not None
        }
    )
    reasons = [
        str(item.get("reason")).strip()
        for item in evidence_items
        if isinstance(item, dict) and item.get("reason")
    ]
    return {
        "source_types": source_types,
        "reason_count": len(reasons),
        "reason_excerpt": " | ".join(reasons[:3]),
        "all_log_signatures_for_slug": case_payload.get("all_log_signatures_for_slug", []),
        "latest_log_path": case_payload.get("latest_log_path"),
    }


def classify_consistency(taxonomy_label: str, matched_labels: set[str], signal_hits: dict[str, list[str]]) -> tuple[str, str]:
    if not matched_labels:
        return "weakly_supported", "No incident-specific prior report claim was found."
    if taxonomy_label in matched_labels:
        if len(matched_labels) == 1:
            return "consistent", "Prior report language aligns directly with the assigned taxonomy label."
        return "weakly_supported", "Prior report language includes the assigned label but also mixed signals."
    if taxonomy_label == "post_fork_execution_revert" and "archive_state_failure" in matched_labels:
        return "weakly_supported", "Prior reports conflict between archive-state blockage and execution failure."
    if taxonomy_label == "archive_state_failure" and "post_fork_execution_revert" in matched_labels:
        return "weakly_supported", "Prior reports mention execution-repair language in addition to archive-state blockage."
    if taxonomy_label == "non_evm_or_harness_out_of_scope" and "replay_not_implemented" in matched_labels:
        return "weakly_supported", "Prior report only states missing implementation, not an explicit scope constraint."
    return "inconsistent", "Prior report language points toward a different taxonomy category."


def build_repair_actions(label_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for row in label_rows:
        out.append(
            {
                "case_id": row.get("case_id", ""),
                "canonical_name": row.get("canonical_name", ""),
                "canonical_slug": row.get("canonical_slug", ""),
                "chain": row.get("chain", ""),
                "taxonomy_label": row.get("taxonomy_label", ""),
                "next_step_label": REPAIR_ACTIONS.get(row.get("taxonomy_label", ""), "manual_review_required"),
            }
        )
    return out


def build_consistency_audit(
    label_rows: list[dict[str, str]],
    evidence_payload: dict[str, Any],
    report_texts: dict[str, str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    case_payload_by_id = {
        str(case.get("case_id")): case
        for case in evidence_payload.get("cases", [])
        if isinstance(case, dict) and case.get("case_id") is not None
    }
    canonical_names = [row.get("canonical_name", "") for row in label_rows if row.get("canonical_name", "")]
    report_27_claims = extract_report_27_claims(
        report_texts.get("report_27_replay_verification_results", ""),
        canonical_names,
    )
    report_26_claims = extract_report_26_claims(
        report_texts.get("report_26_archive_rpc_validation_attempts", ""),
        canonical_names,
    )

    audit_rows: list[dict[str, Any]] = []
    disputed_cases: list[dict[str, Any]] = []
    research_seeds: list[dict[str, Any]] = []

    for row in label_rows:
        case_id = str(row["case_id"])
        canonical_name = str(row["canonical_name"])
        taxonomy_label = str(row["taxonomy_label"])
        case_payload = case_payload_by_id.get(case_id, {})
        evidence_summary = summarize_evidence(case_payload)

        supporting_reports: list[str] = []
        report_signals: dict[str, list[str]] = defaultdict(list)
        if canonical_name in report_27_claims:
            supporting_reports.append("report_27_replay_verification_results")
            for signal in report_27_claims[canonical_name]:
                report_signals[signal].append("report_27_interpretation")
        if canonical_name in report_26_claims:
            supporting_reports.append("report_26_archive_rpc_validation_attempts")
            for signal in report_26_claims[canonical_name]:
                report_signals[signal].append("report_26_case_section")

        prior_labels = sorted(signal_labels(report_signals))
        consistency_status, rationale = classify_consistency(taxonomy_label, set(prior_labels), report_signals)
        disputed = (
            taxonomy_label in {"post_fork_execution_revert", "archive_state_failure"}
            and {"archive_state_failure", "post_fork_execution_revert"}.issubset(set(prior_labels))
        )

        wording_constraint = ""
        if disputed:
            wording_constraint = (
                "Use cautious wording: current evidence does not cleanly separate archive-state blockage "
                "from replay-logic/assertion failure."
            )
        elif consistency_status == "weakly_supported":
            wording_constraint = "Avoid overclaiming; tie the label to observed artifacts and note scope limits."
        elif consistency_status == "inconsistent":
            wording_constraint = "Revise paper wording or relabel after manual review."

        audit_rows.append(
            {
                "case_id": case_id,
                "canonical_name": canonical_name,
                "canonical_slug": row.get("canonical_slug", ""),
                "taxonomy_label": taxonomy_label,
                "consistency_status": consistency_status,
                "prior_report_labels": "|".join(prior_labels),
                "supporting_reports": "|".join(supporting_reports),
                "matched_signal_types": "|".join(sorted(report_signals)),
                "report_excerpt_count": sum(len(v) for v in report_signals.values()),
                "evidence_source_types": "|".join(evidence_summary["source_types"]),
                "evidence_reason_count": evidence_summary["reason_count"],
                "latest_log_path": evidence_summary["latest_log_path"] or "",
                "wording_constraint": wording_constraint,
                "rationale": rationale,
            }
        )

        if disputed:
            disputed_cases.append(
                {
                    "case_id": case_id,
                    "canonical_name": canonical_name,
                    "canonical_slug": row.get("canonical_slug", ""),
                    "taxonomy_label": taxonomy_label,
                    "prior_report_labels": prior_labels,
                    "signal_hits": report_signals,
                    "taxonomy_evidence_reason_excerpt": evidence_summary["reason_excerpt"],
                    "all_log_signatures_for_slug": evidence_summary["all_log_signatures_for_slug"],
                    "latest_log_path": evidence_summary["latest_log_path"],
                    "wording_constraint": wording_constraint,
                }
            )

        if consistency_status == "inconsistent" or disputed:
            research_seeds.append(
                {
                    "title": f"Taxonomy/report disagreement for {canonical_name}",
                    "summary": (
                        f"{canonical_name} has taxonomy label '{taxonomy_label}' but prior local report language "
                        f"maps to {prior_labels or ['no explicit prior claim']}, indicating unstable methodological "
                        "boundaries between replay infrastructure failure and exploit-logic failure."
                    ),
                    "seed_type": "contradiction",
                    "trigger": rationale,
                    "follow_up_questions": [
                        "Which artifact should dominate taxonomy assignment when reports and later logs disagree?",
                        "Should archive-state failures outrank later execution reverts if both occur across runs?",
                        "What wording standard prevents overclaiming causal diagnosis from partial replay evidence?",
                    ],
                    "tags": ["taxonomy", "methodology", "replay-validation", "blockchain-security"],
                    "confidence": "medium" if disputed else "low",
                    "evidence_paths": [
                        str(report_texts_path)
                        for report_texts_path in [
                            paths.replay_report_md,
                            paths.archive_report_md,
                            paths.taxonomy_labels_csv,
                            paths.taxonomy_evidence_json,
                        ]
                    ],
                }
            )

    return audit_rows, disputed_cases, research_seeds


def write_csv(rows: list[dict[str, Any]], path: Path) -> None:
    if not rows:
        raise ValueError(f"No rows available for CSV output: {path.name}")
    fieldnames = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, quoting=csv.QUOTE_MINIMAL)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def write_json(obj: Any, path: Path) -> None:
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def remove_if_exists(path: Path) -> None:
    if path.exists():
        path.unlink()


def main() -> int:
    safe_print("Starting repair mapping and consistency audit...")
    label_rows = load_labels(paths.taxonomy_labels_csv)
    evidence_payload = load_evidence(paths.taxonomy_evidence_json)
    safe_print(f"Loaded {len(label_rows)} taxonomy rows.")

    report_texts = {
        "report_27_replay_verification_results": read_text(paths.replay_report_md),
        "report_26_archive_rpc_validation_attempts": read_text(paths.archive_report_md),
    }
    safe_print(f"Loaded {len(report_texts)} report artifacts.")

    repair_actions_rows = build_repair_actions(label_rows)
    audit_rows, disputed_cases, research_seeds = build_consistency_audit(label_rows, evidence_payload, report_texts)

    safe_print("Writing outputs...")
    write_csv(repair_actions_rows, paths.repair_actions_csv)
    write_csv(audit_rows, paths.consistency_audit_csv)
    write_json(disputed_cases, paths.disputed_cases_json)

    consistency_counts = Counter(str(row.get("consistency_status", "")) for row in audit_rows)
    disputed_case_names = [item["canonical_name"] for item in disputed_cases]
    taxonomy_columns = list(label_rows[0].keys()) if label_rows else []
    unique_taxonomy_labels = sorted({row.get("taxonomy_label", "") for row in label_rows if row.get("taxonomy_label", "")})
    repair_action_count = len({row.get("next_step_label", "") for row in repair_actions_rows if row.get("next_step_label", "")})

    results = {
        "status": "ok",
        "generated_outputs": {
            "repair_actions_csv": str(paths.repair_actions_csv.relative_to(paths.task_dir)),
            "consistency_audit_csv": str(paths.consistency_audit_csv.relative_to(paths.task_dir)),
            "disputed_cases_json": str(paths.disputed_cases_json.relative_to(paths.task_dir)),
        },
        "input_summary": {
            "taxonomy_rows": int(len(label_rows)),
            "taxonomy_columns": taxonomy_columns,
            "taxonomy_evidence_case_count": int(len(evidence_payload.get("cases", []))),
            "reports": {
                "replay_report_md": str(paths.replay_report_md),
                "archive_report_md": str(paths.archive_report_md),
            },
        },
        "metrics": {
            "incident_count": int(len(label_rows)),
            "unique_taxonomy_labels": unique_taxonomy_labels,
            "repair_action_count": int(repair_action_count),
            "consistency_status_counts": dict(consistency_counts),
            "disputed_case_count": int(len(disputed_cases)),
            "disputed_case_names": disputed_case_names,
        },
    }

    if research_seeds:
        write_json(research_seeds, paths.research_seeds_json)
        remove_if_exists(paths.research_seed_json)
        results["generated_outputs"]["research_seeds_json"] = str(paths.research_seeds_json.relative_to(paths.task_dir))
        results["research_seeds"] = research_seeds
    else:
        remove_if_exists(paths.research_seed_json)
        remove_if_exists(paths.research_seeds_json)

    write_json(results, paths.results_json)
    safe_print("Completed.")
    safe_print(f"Consistency counts: {dict(consistency_counts)}")
    safe_print(f"Disputed cases: {len(disputed_cases)}")
    return 0


if __name__ == "__main__":
    paths = derive_paths()
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(error_payload, paths.results_json)
        except Exception:
            pass
        safe_print(f"ERROR: {exc}", file=sys.stderr)
        raise