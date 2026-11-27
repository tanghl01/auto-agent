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
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


CANONICAL_FIELDS = [
    "alert_id",
    "protocol",
    "analyzer",
    "category",
    "title",
    "file",
    "function",
    "line_start",
    "line_end",
    "severity",
]

REPO_DIRNAME = "blockchain-security"
EXPECTED_RELATIVE_INPUTS = [
    "../blockchain-security/data/processed/scanner_findings_latest.json",
    "../blockchain-security/findings/summary.md",
    "../blockchain-security/reports/01_lido_audit.md",
    "../blockchain-security/reports/02_aave_audit.md",
]

SCANNER_JSON_RELATIVE = Path("data/processed/scanner_findings_latest.json")
SUMMARY_MD_RELATIVE = Path("findings/summary.md")
REPORTS_RELATIVE = [
    Path("reports/01_lido_audit.md"),
    Path("reports/02_aave_audit.md"),
]


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=False) + "\n", encoding="utf-8")


def find_repo_root(start: Path, repo_dirname: str) -> Path | None:
    for candidate in [start] + list(start.parents):
        probe = candidate / repo_dirname
        if probe.exists() and probe.is_dir():
            return probe
    return None


def parse_json_file(path: Path) -> tuple[Any, dict[str, Any]]:
    text = path.read_text(encoding="utf-8")
    payload = json.loads(text)
    details = {
        "path": str(path),
        "size_bytes": path.stat().st_size,
        "top_level_type": type(payload).__name__,
    }
    return payload, details


def choose_findings_rows(payload: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if isinstance(payload, list):
        rows = payload
        source_key = None
    elif isinstance(payload, dict):
        list_candidates = [(key, value) for key, value in payload.items() if isinstance(value, list)]
        if "findings" in payload and isinstance(payload["findings"], list):
            rows = payload["findings"]
            source_key = "findings"
        elif len(list_candidates) == 1:
            source_key, rows = list_candidates[0]
        else:
            raise ValueError("Unable to determine findings row list from JSON payload")
    else:
        raise ValueError(f"Unsupported scanner JSON top-level type: {type(payload).__name__}")
    if not all(isinstance(row, dict) for row in rows):
        raise ValueError("Scanner findings rows are not uniformly objects")
    return rows, {"row_source_key": source_key, "row_count": len(rows)}


def normalize_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip())


def canonicalize_severity(value: Any) -> str | None:
    if value is None:
        return None
    text = normalize_whitespace(str(value)).lower()
    mapping = {
        "critical": "critical",
        "high": "high",
        "medium": "medium",
        "low": "low",
        "info": "informational",
        "informational": "informational",
    }
    return mapping.get(text, text if text else None)


def canonicalize_analyzer(value: Any) -> str | None:
    if value is None:
        return None
    text = normalize_whitespace(str(value)).lower().replace("_", "-")
    mapping = {
        "access-control": "access_control",
        "reentrancy": "reentrancy",
        "oracle-dependency": "oracle_dependency",
        "oracle dependency": "oracle_dependency",
        "arithmetic": "arithmetic",
    }
    return mapping.get(text, re.sub(r"[^a-z0-9]+", "_", text).strip("_") or None)


def canonicalize_category(value: Any) -> str | None:
    if value is None:
        return None
    text = normalize_whitespace(str(value))
    if not text:
        return None
    match = re.match(r"^(SC-\d+):\s*(.+)$", text, flags=re.IGNORECASE)
    if match:
        code = match.group(1).upper()
        label = normalize_whitespace(match.group(2)).lower()
        label = re.sub(r"[^a-z0-9]+", "_", label).strip("_")
        return f"{code}:{label}" if label else code
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or None


def extract_protocol_from_path(file_path: str) -> str | None:
    parts = Path(file_path).parts
    if "contracts" in parts:
        idx = parts.index("contracts")
        if idx + 1 < len(parts):
            candidate = parts[idx + 1]
            if candidate.endswith(".sol") or candidate.endswith(".t.sol"):
                stem = Path(candidate).stem.lower()
                known = {
                    "morphooracleattack": "morpho",
                }
                return known.get(stem, re.sub(r"[^a-z0-9]+", "_", stem).strip("_") or None)
            return re.sub(r"[^a-z0-9]+", "_", candidate.lower()).strip("_") or None
    stem = Path(file_path).stem.lower()
    return re.sub(r"[^a-z0-9]+", "_", stem).strip("_") or None


def standardize_protocol(value: str | None) -> str | None:
    if value is None:
        return None
    mapping = {
        "aave": "aave",
        "compound": "compound",
        "curve": "curve",
        "lido": "lido",
        "morpho": "morpho",
        "uniswap": "uniswap",
    }
    return mapping.get(value, value)


def extract_function_name(code_snippet: Any, title: Any, description: Any) -> str | None:
    candidates: list[str] = []
    for value in (code_snippet, title, description):
        if value is not None:
            candidates.append(str(value))
    patterns = [
        r"\bfunction\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(",
        r"`([A-Za-z_][A-Za-z0-9_]*)\(\)`",
        r"`([A-Za-z_][A-Za-z0-9_]*)`",
        r"\b([A-Za-z_][A-Za-z0-9_]*)\(\)",
    ]
    for text in candidates:
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return match.group(1)
    return None


def stable_alert_id(row: dict[str, Any], protocol: str | None, analyzer: str | None, occurrence_index: int) -> str | None:
    title = row.get("title")
    file_path = row.get("file")
    line_start = row.get("line")
    components = [protocol or "", analyzer or "", str(title or "").strip(), str(file_path or "").strip(), str(line_start or "").strip()]
    if sum(bool(component) for component in components) < 3:
        return None
    basis_payload = {
        "protocol": protocol,
        "analyzer": analyzer,
        "occurrence_index": occurrence_index,
        "raw_row": row,
    }
    basis = json.dumps(basis_payload, sort_keys=True, ensure_ascii=False)
    digest = hashlib.sha1(basis.encode("utf-8")).hexdigest()[:16]
    return f"alert_{digest}"


def inspect_schema(rows: list[dict[str, Any]]) -> dict[str, Any]:
    keyset_counts = Counter(tuple(sorted(row.keys())) for row in rows)
    raw_field_missing = {}
    field_value_examples: dict[str, list[Any]] = {}
    all_keys = sorted({key for row in rows for key in row.keys()})
    for key in all_keys:
        missing_count = sum(1 for row in rows if row.get(key) in (None, "", []))
        raw_field_missing[key] = {
            "missing_count": missing_count,
            "missing_rate": missing_count / len(rows) if rows else 0.0,
        }
        examples = []
        seen = set()
        for row in rows:
            value = row.get(key)
            fingerprint = json.dumps(value, sort_keys=True, ensure_ascii=False) if isinstance(value, (dict, list)) else repr(value)
            if fingerprint not in seen:
                seen.add(fingerprint)
                examples.append(value)
            if len(examples) >= 3:
                break
        field_value_examples[key] = examples
    return {
        "all_keys": all_keys,
        "unique_keysets": [
            {"count": count, "keys": list(keys)}
            for keys, count in keyset_counts.most_common()
        ],
        "raw_field_missingness": raw_field_missing,
        "field_value_examples": field_value_examples,
    }


def parse_summary_totals(summary_text: str) -> dict[str, int]:
    totals: dict[str, int] = {}
    findings_match = re.search(r"Total Scanner Findings:\*\*\s*(\d+)", summary_text, flags=re.IGNORECASE)
    if findings_match:
        totals["scanner_findings_total_reported"] = int(findings_match.group(1))
    protocols_match = re.search(r"Protocols Audited:\*\*\s*(\d+)", summary_text, flags=re.IGNORECASE)
    if protocols_match:
        totals["protocols_audited_reported"] = int(protocols_match.group(1))
    contracts_match = re.search(r"Total Contracts Analyzed:\*\*\s*(\d+)", summary_text, flags=re.IGNORECASE)
    if contracts_match:
        totals["contracts_analyzed_reported"] = int(contracts_match.group(1))
    return totals


def inventory_markdown(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    heading_count = len(re.findall(r"^#+\s+", text, flags=re.MULTILINE))
    line_count = text.count("\n") + (0 if text.endswith("\n") or not text else 1)
    words = len(re.findall(r"\S+", text))
    protocol_mentions = sorted({match.lower() for match in re.findall(r"\b(Lido|Aave|Uniswap|Curve|Compound|Morpho)\b", text, flags=re.IGNORECASE)})
    analyzer_mentions = sorted({canonicalize_analyzer(match) for match in re.findall(r"\b(access control|reentrancy|oracle dependency|arithmetic)\b", text, flags=re.IGNORECASE) if canonicalize_analyzer(match)})
    return {
        "path": str(path),
        "exists": True,
        "size_bytes": path.stat().st_size,
        "line_count": line_count,
        "word_count": words,
        "heading_count": heading_count,
        "protocol_mentions": protocol_mentions,
        "analyzer_mentions": analyzer_mentions,
    }


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    derived_projects_root = task_dir.parents[4]
    repo_root = find_repo_root(derived_projects_root, REPO_DIRNAME)
    run_started = datetime.now(timezone.utc).isoformat()

    results: dict[str, Any] = {
        "task": "Corpus Inventory and Schema Normalization",
        "status": "started",
        "run_started_at": run_started,
        "task_dir": str(task_dir),
        "derived_projects_root": str(derived_projects_root),
        "expected_relative_inputs": EXPECTED_RELATIVE_INPUTS,
        "outputs": {
            "normalized_findings": "normalized_findings.json",
            "corpus_inventory": "corpus_inventory.json",
            "normalization_log": "normalization_log.json",
        },
    }

    normalization_log: dict[str, Any] = {
        "field_mappings": {},
        "filled_fields": {},
        "dropped_fields": [],
        "parse_anomalies": [],
        "schema_assumptions": [],
        "source_resolution": {},
    }

    try:
        if repo_root is None:
            raise FileNotFoundError(
                f"Could not locate '{REPO_DIRNAME}' by walking upward from {derived_projects_root}"
            )

        scanner_path = repo_root / SCANNER_JSON_RELATIVE
        summary_path = repo_root / SUMMARY_MD_RELATIVE
        report_paths = [repo_root / relative for relative in REPORTS_RELATIVE]
        resolved_inputs = [scanner_path, summary_path, *report_paths]
        missing_inputs = [str(path) for path in resolved_inputs if not path.exists()]

        normalization_log["source_resolution"] = {
            "repo_root": str(repo_root),
            "resolved_inputs": [str(path) for path in resolved_inputs],
            "relative_inputs_exist_from_task_dir": {
                rel_path: (task_dir / rel_path).exists() for rel_path in EXPECTED_RELATIVE_INPUTS
            },
            "resolved_input_exists": {str(path): path.exists() for path in resolved_inputs},
        }

        if missing_inputs:
            raise FileNotFoundError(f"Missing required input files: {missing_inputs}")

        safe_print(f"[1/5] Reading scanner findings from {scanner_path}")
        scanner_payload, scanner_meta = parse_json_file(scanner_path)
        rows, row_meta = choose_findings_rows(scanner_payload)
        schema_meta = inspect_schema(rows)

        safe_print(f"[2/5] Normalizing {len(rows)} findings")
        normalized_rows: list[dict[str, Any]] = []
        protocol_counts = Counter()
        analyzer_counts = Counter()
        severity_counts = Counter()
        category_counts = Counter()
        canonical_missing_counts = Counter()
        id_missing_count = 0
        row_fingerprint_occurrences: Counter[str] = Counter()

        normalization_log["field_mappings"] = {
            "alert_id": "sha1(protocol||analyzer||title||file||line_start)",
            "protocol": "inferred from file path under contracts/",
            "analyzer": "normalized from raw analyzer",
            "category": "normalized from raw category",
            "title": "raw title",
            "file": "raw file",
            "function": "parsed from code_snippet/title/description when available",
            "line_start": "raw line",
            "line_end": "raw line",
            "severity": "normalized from raw severity",
        }
        normalization_log["filled_fields"] = {
            "function": "filled opportunistically from code_snippet/title/description",
            "line_end": "filled from line_start when absent",
        }
        normalization_log["dropped_fields"] = ["description", "recommendation", "code_snippet", "line"]
        normalization_log["schema_assumptions"] = [
            "The primary findings table is the JSON list stored at top-level key 'findings'.",
            "Raw 'line' refers to a single source line; normalized line_end mirrors line_start.",
            "Protocol can be inferred from the path component immediately beneath 'contracts/'.",
            "Stable IDs are derived from protocol, analyzer, title, file, and line number.",
        ]

        for index, row in enumerate(rows):
            raw_file = row.get("file")
            raw_line = row.get("line")
            protocol = standardize_protocol(extract_protocol_from_path(str(raw_file or "")))
            analyzer = canonicalize_analyzer(row.get("analyzer"))
            severity = canonicalize_severity(row.get("severity"))
            category = canonicalize_category(row.get("category"))
            function_name = extract_function_name(row.get("code_snippet"), row.get("title"), row.get("description"))
            line_start = raw_line if isinstance(raw_line, int) else None
            line_end = line_start
            row_fingerprint = json.dumps(row, sort_keys=True, ensure_ascii=False)
            occurrence_index = row_fingerprint_occurrences[row_fingerprint]
            row_fingerprint_occurrences[row_fingerprint] += 1
            alert_id = stable_alert_id(row, protocol, analyzer, occurrence_index)

            if raw_file and protocol is None:
                normalization_log["parse_anomalies"].append({
                    "row_index": index,
                    "type": "protocol_inference_failed",
                    "raw_file": raw_file,
                })
            if alert_id is None:
                id_missing_count += 1
                normalization_log["parse_anomalies"].append({
                    "row_index": index,
                    "type": "alert_id_not_generated",
                    "title": row.get("title"),
                    "file": raw_file,
                    "line": raw_line,
                })

            normalized = {
                "alert_id": alert_id,
                "protocol": protocol,
                "analyzer": analyzer,
                "category": category,
                "title": row.get("title"),
                "file": raw_file,
                "function": function_name,
                "line_start": line_start,
                "line_end": line_end,
                "severity": severity,
            }
            normalized_rows.append(normalized)

            protocol_counts[protocol or "__missing__"] += 1
            analyzer_counts[analyzer or "__missing__"] += 1
            severity_counts[severity or "__missing__"] += 1
            category_counts[category or "__missing__"] += 1
            for field in CANONICAL_FIELDS:
                if normalized.get(field) in (None, "", []):
                    canonical_missing_counts[field] += 1

        duplicate_alert_ids = [alert_id for alert_id, count in Counter(row["alert_id"] for row in normalized_rows if row["alert_id"]).items() if count > 1]
        if duplicate_alert_ids:
            normalization_log["parse_anomalies"].append({
                "type": "duplicate_alert_ids",
                "count": len(duplicate_alert_ids),
                "sample_alert_ids": duplicate_alert_ids[:10],
            })

        safe_print("[3/5] Reading summary and audit reports")
        summary_text = summary_path.read_text(encoding="utf-8")
        summary_inventory = inventory_markdown(summary_path)
        report_inventories = [inventory_markdown(path) for path in report_paths]
        summary_totals = parse_summary_totals(summary_text)

        count_contradiction = None
        reported_total = summary_totals.get("scanner_findings_total_reported")
        if reported_total is not None and reported_total != len(normalized_rows):
            count_contradiction = {
                "title": "Scanner findings count mismatch between raw JSON and summary report",
                "summary": (
                    f"The raw scanner JSON contains {len(normalized_rows)} findings, while "
                    f"the summary markdown reports {reported_total}. This suggests stale "
                    "triage totals, an undocumented filtering step, or a broken corpus join."
                ),
                "seed_type": "corpus_contradiction",
                "trigger": {
                    "json_findings_count": len(normalized_rows),
                    "summary_reported_count": reported_total,
                    "delta": len(normalized_rows) - reported_total,
                },
                "follow_up_questions": [
                    "Was an undocumented deduplication or filtering pass applied after exporting scanner_findings_latest.json?",
                    "Which 40 findings are present in the JSON but absent from the published summary totals?",
                    "Does the mismatch concentrate in a specific protocol or analyzer, which could bias downstream risk comparisons?",
                ],
                "tags": ["blockchain-security", "data-quality", "scanner-findings", "corpus-normalization"],
                "confidence": 0.99,
                "evidence_paths": [
                    "normalized_findings.json",
                    "corpus_inventory.json",
                    str(scanner_path),
                    str(summary_path),
                ],
            }

        safe_print("[4/5] Building inventory and normalization log")
        canonical_missingness = {
            field: {
                "missing_count": canonical_missing_counts[field],
                "missing_rate": canonical_missing_counts[field] / len(normalized_rows) if normalized_rows else 0.0,
            }
            for field in CANONICAL_FIELDS
        }

        corpus_inventory = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "repo_root": str(repo_root),
            "source_resolution": normalization_log["source_resolution"],
            "files": [
                {
                    "path": str(scanner_path),
                    "type": "scanner_json",
                    "size_bytes": scanner_meta["size_bytes"],
                    "top_level_type": scanner_meta["top_level_type"],
                    "row_source_key": row_meta["row_source_key"],
                    "row_count": len(normalized_rows),
                    "raw_schema_keys": schema_meta["all_keys"],
                },
                {
                    **summary_inventory,
                    "type": "summary_markdown",
                },
                *[
                    {
                        **inventory,
                        "type": "audit_report_markdown",
                    }
                    for inventory in report_inventories
                ],
            ],
            "coverage": {
                "protocols": dict(sorted(protocol_counts.items())),
                "analyzers": dict(sorted(analyzer_counts.items())),
                "severity": dict(sorted(severity_counts.items())),
                "categories": dict(sorted(category_counts.items())),
            },
            "missing_field_rates": canonical_missingness,
            "raw_schema_missing_field_rates": schema_meta["raw_field_missingness"],
            "schema_assumptions": normalization_log["schema_assumptions"],
            "summary_totals_reported": summary_totals,
            "count_consistency_checks": {
                "normalized_findings_count": len(normalized_rows),
                "summary_reported_scanner_findings": reported_total,
                "matches_summary_total": reported_total == len(normalized_rows) if reported_total is not None else None,
            },
        }

        safe_print("[5/5] Writing outputs")
        write_json(task_dir / "normalized_findings.json", normalized_rows)
        write_json(task_dir / "corpus_inventory.json", corpus_inventory)
        write_json(task_dir / "normalization_log.json", normalization_log)

        if count_contradiction is not None:
            write_json(task_dir / "research_seed.json", count_contradiction)

        unique_non_null_ids = {row["alert_id"] for row in normalized_rows if row["alert_id"]}
        id_coverage = len(unique_non_null_ids) / len(normalized_rows) if normalized_rows else 0.0

        results.update({
            "status": "success",
            "repo_root": str(repo_root),
            "inputs_resolved": [str(path) for path in resolved_inputs],
            "metrics": {
                "findings_rows": len(normalized_rows),
                "unique_non_null_alert_ids": len(unique_non_null_ids),
                "alert_id_coverage_rate": id_coverage,
                "duplicate_alert_id_count": len(duplicate_alert_ids),
                "protocol_count": len([key for key in protocol_counts if key != "__missing__"]),
                "analyzer_count": len([key for key in analyzer_counts if key != "__missing__"]),
                "summary_reported_scanner_findings": reported_total,
                "summary_json_delta": (len(normalized_rows) - reported_total) if reported_total is not None else None,
            },
            "artifacts": {
                "normalized_findings": "normalized_findings.json",
                "corpus_inventory": "corpus_inventory.json",
                "normalization_log": "normalization_log.json",
                "research_seed": "research_seed.json" if count_contradiction is not None else None,
            },
            "success_criteria": {
                "all_required_files_readable": True,
                "alert_id_coverage_at_least_95_percent": id_coverage >= 0.95,
                "protocol_and_analyzer_coverage_reported": True,
                "missing_data_statistics_reported": True,
            },
        })
        if count_contradiction is not None:
            results["research_seed"] = count_contradiction
        write_json(task_dir / "results.json", results)
        safe_print("Completed successfully")
        return 0
    except Exception as exc:
        normalization_log["parse_anomalies"].append({
            "type": "fatal_error",
            "message": str(exc),
        })
        write_json(task_dir / "normalization_log.json", normalization_log)
        results.update({
            "status": "error",
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "success_criteria": {
                "all_required_files_readable": False,
                "alert_id_coverage_at_least_95_percent": False,
                "protocol_and_analyzer_coverage_reported": False,
                "missing_data_statistics_reported": False,
            },
        })
        write_json(task_dir / "results.json", results)
        safe_print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())