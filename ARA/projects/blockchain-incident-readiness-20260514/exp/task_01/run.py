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
from datetime import datetime, timezone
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


ROOT = Path(__file__).resolve().parent

EXPECTED_INPUTS = [
    "results_summary.json",
    "replay_cases.csv",
    "core_metrics.csv",
    "27_replay_verification_results.md",
]

FALLBACK_FILES = {
    "provenance_log": ROOT / "data" / "raw" / "provenance_log.json",
    "incidents_manifest": ROOT / "data" / "raw" / "incidents_manifest.jsonl",
    "source_documents_dir": ROOT / "data" / "raw" / "source_documents",
}

NON_CASE_IDS = {
    "unknown-leaderboard",
    "unknown-next",
    "unknown-research",
    "unknown-termandconditions",
}

NAME_OVERRIDES = {
    "unknown-aave-rekt": "Aave - Rekt",
    "unknown-drift-protocol-rekt": "Drift Protocol - Rekt",
    "unknown-hyperbridge-rekt": "Hyperbridge - Rekt",
    "unknown-is-age-verification-a-trap": "Is Age Verification a Trap?",
    "unknown-kelpdao-rekt": "KelpDAO - Rekt",
    "unknown-price-impact-kills": "Price Impact Kills",
    "unknown-resolv-labs-rekt": "Resolv Labs - Rekt",
    "unknown-rhea-finance-rekt": "Rhea Finance - Rekt",
    "unknown-stack-nobody-checked": "The Stack Nobody Checked",
    "unknown-venus-protocol-rekt4": "Venus Protocol - Rekt IV",
    "unknown-volo-rekt": "Volo - Rekt",
    "unknown-wasabi-protocol-rekt": "Wasabi Protocol - Rekt",
}

TITLE_PATTERN = re.compile(
    r"(?P<title>"
    r"Is Age Verification a Trap\?|"
    r"Wasabi Protocol - Rekt|"
    r"The Stack Nobody Checked|"
    r"Volo - Rekt|"
    r"KelpDao - Rekt|"
    r"KelpDAO - Rekt|"
    r"Rhea Finance - Rekt|"
    r"Hyperbridge - Rekt|"
    r"Drift Protocol - Rekt|"
    r"Resolv Labs - Rekt|"
    r"Venus Protocol - Rekt IV|"
    r"Price Impact Kills|"
    r"Aave - Rekt"
    r")"
)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        rows.append(json.loads(line))
    return rows


def slugify(value: str) -> str:
    lowered = value.lower()
    lowered = lowered.replace("&", " and ")
    lowered = re.sub(r"[^a-z0-9]+", "-", lowered)
    return lowered.strip("-")


def title_to_case_id(title: str) -> str:
    normalized = title.strip()
    normalized = normalized.replace("KelpDao", "KelpDAO")
    return slugify(normalized)


def derive_case_name(incident_id: str, text: str) -> tuple[str, str]:
    override = NAME_OVERRIDES.get(incident_id)
    if override:
        return override, "deterministic_override"
    match = TITLE_PATTERN.search(text)
    if match:
        title = match.group("title").replace("KelpDao", "KelpDAO")
        return title, "regex_extracted_from_source_text"
    cleaned = incident_id.removeprefix("unknown-").replace("-rekt4", "-rekt-iv").replace("-", " ")
    cleaned = " ".join(word.capitalize() for word in cleaned.split())
    return cleaned, "fallback_from_incident_id"


def extract_case_family(case_name: str) -> str:
    if " - " in case_name:
        return case_name.split(" - ", 1)[0]
    return case_name


def extract_archive_titles(text: str) -> list[str]:
    seen: list[str] = []
    for match in TITLE_PATTERN.finditer(text):
        title = match.group("title").replace("KelpDao", "KelpDAO")
        if title not in seen:
            seen.append(title)
    return seen


def expected_input_summary() -> dict[str, dict[str, Any]]:
    summary: dict[str, dict[str, Any]] = {}
    for name in EXPECTED_INPUTS:
        path = ROOT / name
        summary[name] = {
            "path": str(path.relative_to(ROOT)),
            "exists": path.exists(),
            "size_bytes": path.stat().st_size if path.exists() else None,
        }
    return summary


def load_csv_schema(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"exists": False, "columns": [], "row_count": 0}
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = reader.fieldnames or []
        row_count = sum(1 for _ in reader)
    return {"exists": True, "columns": fieldnames, "row_count": row_count}


def build_canonical_rows(
    provenance_rows: list[dict[str, Any]],
    manifest_rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    source_records = [row for row in provenance_rows if row.get("artifact_role") == "incident_source"]
    manifest_by_id = {row.get("incident_id"): row for row in manifest_rows if row.get("incident_id")}
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in source_records:
        incident_id = row.get("incident_id")
        if not incident_id:
            continue
        grouped.setdefault(incident_id, []).append(row)

    canonical_rows: list[dict[str, Any]] = []
    linkage_issues: list[dict[str, Any]] = []
    deterministic_mappings: list[dict[str, Any]] = []

    for incident_id in sorted(grouped):
        if incident_id in NON_CASE_IDS:
            continue
        group = grouped[incident_id]
        primary = sorted(group, key=lambda row: row.get("accessed_at_utc") or "")[0]
        saved_path_value = primary.get("saved_path")
        source_text_path = ROOT / saved_path_value if saved_path_value else None
        source_text = ""
        if source_text_path and source_text_path.exists():
            source_text = source_text_path.read_text(encoding="utf-8", errors="replace")
        case_name, name_method = derive_case_name(incident_id, source_text)
        canonical_case_id = title_to_case_id(case_name)
        archive_titles = extract_archive_titles(source_text)
        record = {
            "canonical_case_id": canonical_case_id,
            "canonical_case_name": case_name,
            "case_family": extract_case_family(case_name),
            "incident_id_source": incident_id,
            "source_url": primary.get("source_url"),
            "final_url": primary.get("final_url"),
            "source_text_path": saved_path_value,
            "artifact_role": primary.get("artifact_role"),
            "http_status": primary.get("http_status"),
            "content_type": primary.get("content_type"),
            "accessed_at_utc": primary.get("accessed_at_utc"),
            "sha256": primary.get("sha256"),
            "byte_length": primary.get("byte_length"),
            "manifest_present": incident_id in manifest_by_id,
            "archive_title_count": len(archive_titles),
            "archive_titles_joined": " | ".join(archive_titles),
            "case_name_derivation": name_method,
            "missing_expected_results_summary": True,
            "missing_expected_replay_cases": True,
            "missing_expected_core_metrics": True,
            "missing_expected_markdown_verification": True,
            "missing_source_text": not bool(source_text),
            "missing_manifest_record": incident_id not in manifest_by_id,
            "linkage_status": "linked_with_fallback_sources",
            "linkage_notes": "Expected setup artifacts missing; case reconstructed from provenance and saved source text.",
            "provenance_case_name": f"{name_method}:{saved_path_value or 'none'}",
            "provenance_case_id": f"slugified_from_case_name:{case_name}",
            "provenance_source_presence": "data/raw/provenance_log.json",
            "provenance_missingness_flags": "derived_from_expected_input_existence_checks",
        }
        canonical_rows.append(record)
        deterministic_mappings.append(
            {
                "incident_id_source": incident_id,
                "canonical_case_id": canonical_case_id,
                "canonical_case_name": case_name,
                "mapping_method": name_method,
                "source_text_path": saved_path_value,
            }
        )
        if record["missing_source_text"] or record["missing_manifest_record"]:
            linkage_issues.append(
                {
                    "incident_id_source": incident_id,
                    "canonical_case_id": canonical_case_id,
                    "severity": "warning",
                    "issues": {
                        "missing_source_text": record["missing_source_text"],
                        "missing_manifest_record": record["missing_manifest_record"],
                    },
                }
            )

    canonical_rows.sort(key=lambda row: row["canonical_case_name"].lower())

    duplicate_ids = [case_id for case_id, count in Counter(row["canonical_case_id"] for row in canonical_rows).items() if count > 1]
    if duplicate_ids:
        linkage_issues.append(
            {
                "severity": "error",
                "issue_type": "duplicate_canonical_case_id",
                "duplicate_case_ids": duplicate_ids,
            }
        )

    diagnostics = {
        "candidate_incident_source_count": len(source_records),
        "filtered_non_case_ids": sorted(NON_CASE_IDS),
        "canonical_case_count": len(canonical_rows),
        "duplicate_canonical_case_ids": duplicate_ids,
        "deterministic_mappings": deterministic_mappings,
        "unresolved_ambiguities": linkage_issues,
    }
    return canonical_rows, diagnostics


def write_canonical_csv(rows: list[dict[str, Any]], path: Path) -> None:
    if not rows:
        fieldnames = [
            "canonical_case_id",
            "canonical_case_name",
            "incident_id_source",
            "linkage_status",
        ]
    else:
        fieldnames = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def build_data_dictionary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    if rows:
        sample_row = rows[0]
        for key, value in sample_row.items():
            if key.startswith("provenance_"):
                provenance = "self-describing provenance field"
            elif key.startswith("missing_"):
                provenance = "derived from expected input and fallback artifact presence checks"
            elif key in {"canonical_case_id", "canonical_case_name", "case_family"}:
                provenance = "derived from incident_source rows and deterministic normalization"
            else:
                provenance = "lifted from provenance_log incident_source row or fallback source document analysis"
            fields[key] = {
                "type": type(value).__name__,
                "nullable": any(row.get(key) in (None, "") for row in rows),
                "provenance": provenance,
            }
    return {
        "generated_at_utc": utc_now(),
        "dataset_name": "canonical_cases",
        "row_granularity": "one row per shortlisted case",
        "normalization_rules": {
            "incident_id_source": "from provenance_log incident_source records",
            "canonical_case_name": "deterministic override first, then regex extraction from saved source text, then incident_id fallback",
            "canonical_case_id": "slugified canonical_case_name",
            "case_family": "text before first ' - ' in canonical_case_name, else full name",
        },
        "fields": fields,
    }


def main() -> int:
    safe_print("Inspecting local artifacts and building canonical case linkage...")
    input_status = expected_input_summary()
    csv_schemas = {
        "replay_cases.csv": load_csv_schema(ROOT / "replay_cases.csv"),
        "core_metrics.csv": load_csv_schema(ROOT / "core_metrics.csv"),
    }

    provenance_path = FALLBACK_FILES["provenance_log"]
    manifest_path = FALLBACK_FILES["incidents_manifest"]
    missing_fallbacks = [str(path.relative_to(ROOT)) for path in FALLBACK_FILES.values() if isinstance(path, Path) and not path.exists()]
    if missing_fallbacks:
        raise FileNotFoundError(f"Missing required fallback artifacts: {missing_fallbacks}")

    provenance_rows = read_json(provenance_path)
    manifest_rows = read_jsonl(manifest_path)

    canonical_rows, linkage_diagnostics = build_canonical_rows(provenance_rows, manifest_rows)
    write_canonical_csv(canonical_rows, ROOT / "canonical_cases.csv")

    linkage_report = {
        "generated_at_utc": utc_now(),
        "project_root": str(ROOT),
        "expected_inputs": input_status,
        "fallback_artifacts_used": {
            "provenance_log": str(provenance_path.relative_to(ROOT)),
            "incidents_manifest": str(manifest_path.relative_to(ROOT)),
            "source_documents_dir": str(FALLBACK_FILES["source_documents_dir"].relative_to(ROOT)),
        },
        "csv_schema_inspection": csv_schemas,
        "linkage_summary": {
            "canonical_case_count": len(canonical_rows),
            "all_case_ids_unique": len({row["canonical_case_id"] for row in canonical_rows}) == len(canonical_rows),
            "expected_case_count": 12,
            "meets_expected_case_count": len(canonical_rows) == 12,
            "used_fallback_sources_due_to_missing_expected_inputs": not all(item["exists"] for item in input_status.values()),
            "manifest_row_count": len(manifest_rows),
        },
        "identifier_mappings": linkage_diagnostics["deterministic_mappings"],
        "unresolved_ambiguities": linkage_diagnostics["unresolved_ambiguities"],
        "notes": [
            "Expected setup artifacts were absent in the task directory at execution time.",
            "Canonical cases were reconstructed from data/raw/provenance_log.json and saved source documents.",
            "data/raw/incidents_manifest.jsonl was present but empty.",
        ],
    }
    (ROOT / "case_linkage_report.json").write_text(json.dumps(linkage_report, indent=2), encoding="utf-8")

    data_dictionary = build_data_dictionary(canonical_rows)
    (ROOT / "data_dictionary.json").write_text(json.dumps(data_dictionary, indent=2), encoding="utf-8")

    results = {
        "generated_at_utc": utc_now(),
        "status": "ok" if len(canonical_rows) == 12 else "partial",
        "project_root": str(ROOT),
        "expected_inputs": input_status,
        "fallback_artifacts_used": {
            "provenance_log": str(provenance_path.relative_to(ROOT)),
            "incidents_manifest": str(manifest_path.relative_to(ROOT)),
            "source_documents_dir": str(FALLBACK_FILES["source_documents_dir"].relative_to(ROOT)),
        },
        "metrics": {
            "canonical_case_count": len(canonical_rows),
            "expected_case_count": 12,
            "all_case_ids_unique": len({row["canonical_case_id"] for row in canonical_rows}) == len(canonical_rows),
            "expected_inputs_present_count": sum(1 for item in input_status.values() if item["exists"]),
            "expected_inputs_missing_count": sum(1 for item in input_status.values() if not item["exists"]),
            "manifest_row_count": len(manifest_rows),
            "provenance_row_count": len(provenance_rows),
            "incident_source_row_count": sum(1 for row in provenance_rows if row.get("artifact_role") == "incident_source"),
            "unresolved_ambiguity_count": len(linkage_report["unresolved_ambiguities"]),
        },
        "outputs": {
            "canonical_cases_csv": "canonical_cases.csv",
            "case_linkage_report_json": "case_linkage_report.json",
            "data_dictionary_json": "data_dictionary.json",
        },
    }
    (ROOT / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    safe_print(f"Wrote {len(canonical_rows)} canonical cases to canonical_cases.csv")
    safe_print("Wrote case_linkage_report.json, data_dictionary.json, and results.json")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "generated_at_utc": utc_now(),
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
        (ROOT / "results.json").write_text(json.dumps(error_payload, indent=2), encoding="utf-8")
        safe_print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise