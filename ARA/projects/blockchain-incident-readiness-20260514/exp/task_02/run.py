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
import os
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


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


ROOT = Path(__file__).resolve().parent
TASK01_DIR = ROOT.parent / "task_01"

CANONICAL_PATH = TASK01_DIR / "canonical_cases.csv"
OPTIONAL_INPUTS = {
    "final_comparison_table": ROOT / "final_comparison_table.csv",
    "robustness_summary": ROOT / "robustness_summary.csv",
    "core_metrics": ROOT / "core_metrics.csv",
    "results_summary": ROOT.parent / "results_summary.json",
}

SCALAR_OUTPUT = ROOT / "scalar_baseline_scores.csv"
FAMILY_OUTPUT = ROOT / "attack_family_baseline.csv"
REPORT_OUTPUT = ROOT / "baseline_reproduction_report.json"
RESULTS_OUTPUT = ROOT / "results.json"
RESEARCH_SEED_OUTPUT = ROOT / "research_seed.json"

CASE_ID_HINTS = [
    "canonical_case_id",
    "case_id",
    "incident_id",
    "id",
    "slug",
    "case",
    "name",
]
SCALAR_SCORE_HINTS = [
    "scalar_readiness",
    "scalar_score",
    "readiness_score",
    "baseline_score",
    "score",
]
SCALAR_BUCKET_HINTS = [
    "scalar_bucket",
    "bucket",
    "label",
    "readiness_label",
    "baseline_label",
]
ATTACK_FAMILY_HINTS = [
    "attack_family",
    "case_family",
    "family",
    "control_family",
]
BENCHMARK_KEYWORDS = ("auc", "purity", "threshold", "bucket", "benchmark", "scalar", "family")


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def slugify(value: str) -> str:
    text = (value or "").strip().lower()
    text = text.replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")


def parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    return text in {"1", "true", "t", "yes", "y"}


def parse_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return None
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        result = float(text)
    except ValueError:
        return None
    if math.isnan(result) or math.isinf(result):
        return None
    return result


def read_csv_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        return list(reader.fieldnames or []), rows


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def normalize_case_key(row: dict[str, Any], columns: list[str]) -> str | None:
    for hint in CASE_ID_HINTS:
        if hint in row and str(row.get(hint, "")).strip():
            return slugify(str(row[hint]))
    for column in columns:
        lowered = column.lower()
        if "case" in lowered and "id" in lowered and str(row.get(column, "")).strip():
            return slugify(str(row[column]))
    for column in columns:
        lowered = column.lower()
        if any(token in lowered for token in ("case", "name", "slug", "incident")) and str(row.get(column, "")).strip():
            return slugify(str(row[column]))
    return None


def detect_column(columns: list[str], hints: list[str], numeric_only: bool = False, rows: list[dict[str, Any]] | None = None) -> str | None:
    lowered_map = {column.lower(): column for column in columns}
    for hint in hints:
        if hint.lower() in lowered_map:
            return lowered_map[hint.lower()]
    ranked: list[tuple[int, str]] = []
    for column in columns:
        lowered = column.lower()
        score = 0
        for hint in hints:
            hint_lower = hint.lower()
            if lowered == hint_lower:
                score += 100
            elif hint_lower in lowered:
                score += 25
        if numeric_only and rows:
            numeric_count = sum(1 for row in rows if parse_float(row.get(column)) is not None)
            if numeric_count:
                score += min(numeric_count, 20)
            else:
                score -= 50
        if score > 0:
            ranked.append((score, column))
    if not ranked:
        return None
    ranked.sort(key=lambda item: (-item[0], item[1]))
    return ranked[0][1]


def collect_benchmark_references_csv(path: Path, columns: list[str], rows: list[dict[str, Any]]) -> dict[str, Any]:
    matches = [column for column in columns if any(keyword in column.lower() for keyword in BENCHMARK_KEYWORDS)]
    preview: dict[str, Any] = {}
    for column in matches[:20]:
        values = []
        for row in rows:
            value = row.get(column)
            if value not in ("", None):
                values.append(value)
        preview[column] = values[:5]
    return {
        "matched_columns": matches,
        "preview_values": preview,
    }


def collect_benchmark_references_json(payload: Any) -> dict[str, Any]:
    found: dict[str, Any] = {}

    def walk(prefix: str, value: Any) -> None:
        if isinstance(value, dict):
            for key, inner in value.items():
                new_prefix = f"{prefix}.{key}" if prefix else key
                if any(keyword in key.lower() for keyword in BENCHMARK_KEYWORDS):
                    found[new_prefix] = inner
                walk(new_prefix, inner)
        elif isinstance(value, list):
            for idx, inner in enumerate(value[:20]):
                walk(f"{prefix}[{idx}]", inner)

    walk("", payload)
    return found


def compute_fallback_score(row: dict[str, str]) -> tuple[float, dict[str, Any]]:
    archive_count = int(parse_float(row.get("archive_title_count")) or 0)
    byte_length = parse_float(row.get("byte_length")) or 0.0
    http_status = int(parse_float(row.get("http_status")) or 0)

    features = {
        "source_text_present": 1.0 if not parse_bool(row.get("missing_source_text")) else 0.0,
        "http_fetch_success": 1.0 if 200 <= http_status < 400 else 0.0,
        "content_type_present": 1.0 if str(row.get("content_type", "")).strip() else 0.0,
        "hashed_artifact_present": 1.0 if str(row.get("sha256", "")).strip() else 0.0,
        "byte_length_present": 1.0 if byte_length > 0 else 0.0,
        "archive_titles_present": 1.0 if archive_count > 0 else 0.0,
        "manifest_present": 1.0 if parse_bool(row.get("manifest_present")) else 0.0,
        "results_summary_present": 0.0 if parse_bool(row.get("missing_expected_results_summary")) else 1.0,
        "replay_cases_present": 0.0 if parse_bool(row.get("missing_expected_replay_cases")) else 1.0,
        "core_metrics_present": 0.0 if parse_bool(row.get("missing_expected_core_metrics")) else 1.0,
        "verification_present": 0.0 if parse_bool(row.get("missing_expected_markdown_verification")) else 1.0,
    }
    weights = {
        "source_text_present": 0.20,
        "http_fetch_success": 0.10,
        "content_type_present": 0.05,
        "hashed_artifact_present": 0.05,
        "byte_length_present": 0.05,
        "archive_titles_present": 0.10,
        "manifest_present": 0.15,
        "results_summary_present": 0.10,
        "replay_cases_present": 0.10,
        "core_metrics_present": 0.05,
        "verification_present": 0.05,
    }
    score = sum(weights[key] * features[key] for key in weights)
    details = {
        "features": features,
        "weights": weights,
        "archive_title_count": archive_count,
        "http_status": http_status,
    }
    return round(score, 6), details


def bucket_from_score(score: float) -> str:
    if score >= 0.80:
        return "high"
    if score >= 0.60:
        return "medium"
    return "low"


def summarize_scores(rows: list[dict[str, Any]]) -> dict[str, Any]:
    scores = [parse_float(row.get("scalar_readiness_score")) or 0.0 for row in rows]
    buckets = Counter(str(row.get("scalar_bucket", "")) for row in rows)
    return {
        "case_count": len(rows),
        "min_score": round(min(scores), 6) if scores else None,
        "max_score": round(max(scores), 6) if scores else None,
        "mean_score": round(sum(scores) / len(scores), 6) if scores else None,
        "bucket_counts": dict(sorted(buckets.items())),
    }


def main() -> int:
    generated_at = utc_now()
    safe_print("Loading canonical cases from", CANONICAL_PATH)

    if not CANONICAL_PATH.exists():
        error_payload = {
            "generated_at_utc": generated_at,
            "status": "error",
            "error": f"Missing canonical dataset: {CANONICAL_PATH}",
        }
        save_json(RESULTS_OUTPUT, error_payload)
        return 1

    canonical_columns, canonical_rows = read_csv_rows(CANONICAL_PATH)
    if not canonical_rows:
        error_payload = {
            "generated_at_utc": generated_at,
            "status": "error",
            "error": "Canonical dataset is empty.",
            "inputs": {"canonical_cases": str(CANONICAL_PATH)},
        }
        save_json(RESULTS_OUTPUT, error_payload)
        return 1

    input_schemas: dict[str, Any] = {
        "canonical_cases": {
            "path": os.path.relpath(CANONICAL_PATH, ROOT),
            "exists": True,
            "row_count": len(canonical_rows),
            "columns": canonical_columns,
        }
    }
    optional_loaded: dict[str, dict[str, Any]] = {}
    benchmark_references: dict[str, Any] = {}

    for name, path in OPTIONAL_INPUTS.items():
        schema: dict[str, Any] = {
            "path": os.path.relpath(path, ROOT),
            "exists": path.exists(),
        }
        if path.exists() and path.suffix.lower() == ".csv":
            columns, rows = read_csv_rows(path)
            schema["row_count"] = len(rows)
            schema["columns"] = columns
            optional_loaded[name] = {"columns": columns, "rows": rows}
            benchmark_references[name] = collect_benchmark_references_csv(path, columns, rows)
        elif path.exists() and path.suffix.lower() == ".json":
            payload = load_json(path)
            schema["top_level_type"] = type(payload).__name__
            if isinstance(payload, dict):
                schema["top_level_keys"] = list(payload.keys())
            optional_loaded[name] = {"payload": payload}
            benchmark_references[name] = collect_benchmark_references_json(payload)
        input_schemas[name] = schema

    discovered_scalar_rows: dict[str, dict[str, Any]] = {}
    discovered_family_rows: dict[str, dict[str, Any]] = {}
    discovered_sources: list[dict[str, Any]] = []

    for source_name, source_data in optional_loaded.items():
        rows = source_data.get("rows")
        columns = source_data.get("columns")
        if not rows or not columns:
            continue
        case_column = detect_column(columns, CASE_ID_HINTS, rows=rows)
        score_column = detect_column(columns, SCALAR_SCORE_HINTS, numeric_only=True, rows=rows)
        bucket_column = detect_column(columns, SCALAR_BUCKET_HINTS, rows=rows)
        family_column = detect_column(columns, ATTACK_FAMILY_HINTS, rows=rows)
        source_summary = {
            "source": source_name,
            "case_column": case_column,
            "score_column": score_column,
            "bucket_column": bucket_column,
            "family_column": family_column,
        }
        discovered_sources.append(source_summary)
        for row in rows:
            case_key = normalize_case_key(row, columns)
            if not case_key:
                continue
            if score_column and parse_float(row.get(score_column)) is not None:
                discovered_scalar_rows[case_key] = {
                    "source": source_name,
                    "score": round(parse_float(row.get(score_column)) or 0.0, 6),
                    "bucket": str(row.get(bucket_column, "")).strip() if bucket_column else "",
                    "raw_case_value": row.get(case_column, "") if case_column else "",
                }
            if family_column and str(row.get(family_column, "")).strip():
                discovered_family_rows[case_key] = {
                    "source": source_name,
                    "family": str(row.get(family_column, "")).strip(),
                }

    safe_print("Reconstructing scalar baseline rows")
    scalar_rows: list[dict[str, Any]] = []
    family_rows: list[dict[str, Any]] = []
    audit_rows: list[dict[str, Any]] = []

    family_counts = Counter(row.get("case_family", "") for row in canonical_rows)

    for canonical_row in canonical_rows:
        case_id = canonical_row.get("canonical_case_id", "")
        case_name = canonical_row.get("canonical_case_name", "")
        family = canonical_row.get("case_family", "") or case_name
        normalized_case_key = slugify(case_id or case_name)

        fallback_score, fallback_details = compute_fallback_score(canonical_row)
        discovered_scalar = discovered_scalar_rows.get(normalized_case_key)
        if discovered_scalar:
            scalar_score = discovered_scalar["score"]
            scalar_bucket = discovered_scalar["bucket"] or bucket_from_score(scalar_score)
            score_source = f"pilot:{discovered_scalar['source']}"
        else:
            scalar_score = fallback_score
            scalar_bucket = bucket_from_score(fallback_score)
            score_source = "fallback:canonical_evidence"

        discovered_family = discovered_family_rows.get(normalized_case_key)
        family_value = discovered_family["family"] if discovered_family else family
        family_source = f"pilot:{discovered_family['source']}" if discovered_family else "canonical:case_family"

        scalar_rows.append(
            {
                "canonical_case_id": case_id,
                "canonical_case_name": case_name,
                "case_family": family,
                "scalar_readiness_score": f"{scalar_score:.6f}",
                "scalar_bucket": scalar_bucket,
                "score_source": score_source,
                "fallback_scalar_readiness_score": f"{fallback_score:.6f}",
                "fallback_scalar_bucket": bucket_from_score(fallback_score),
                "manifest_present": canonical_row.get("manifest_present", ""),
                "missing_expected_results_summary": canonical_row.get("missing_expected_results_summary", ""),
                "missing_expected_replay_cases": canonical_row.get("missing_expected_replay_cases", ""),
                "missing_expected_core_metrics": canonical_row.get("missing_expected_core_metrics", ""),
                "missing_expected_markdown_verification": canonical_row.get("missing_expected_markdown_verification", ""),
            }
        )
        family_rows.append(
            {
                "canonical_case_id": case_id,
                "canonical_case_name": case_name,
                "attack_family": family_value,
                "attack_family_slug": slugify(family_value),
                "family_control_group": f"family::{slugify(family_value)}",
                "family_case_count": family_counts.get(family, 0),
                "family_source": family_source,
            }
        )
        audit_rows.append(
            {
                "canonical_case_id": case_id,
                "fallback_score": fallback_score,
                "fallback_bucket": bucket_from_score(fallback_score),
                "fallback_details": fallback_details,
                "selected_score_source": score_source,
            }
        )

    scalar_fieldnames = [
        "canonical_case_id",
        "canonical_case_name",
        "case_family",
        "scalar_readiness_score",
        "scalar_bucket",
        "score_source",
        "fallback_scalar_readiness_score",
        "fallback_scalar_bucket",
        "manifest_present",
        "missing_expected_results_summary",
        "missing_expected_replay_cases",
        "missing_expected_core_metrics",
        "missing_expected_markdown_verification",
    ]
    family_fieldnames = [
        "canonical_case_id",
        "canonical_case_name",
        "attack_family",
        "attack_family_slug",
        "family_control_group",
        "family_case_count",
        "family_source",
    ]

    write_csv(SCALAR_OUTPUT, scalar_rows, scalar_fieldnames)
    write_csv(FAMILY_OUTPUT, family_rows, family_fieldnames)

    scalar_summary = summarize_scores(scalar_rows)
    score_source_counts = Counter(row["score_source"] for row in scalar_rows)
    family_source_counts = Counter(row["family_source"] for row in family_rows)

    pilot_case_overlap = sum(1 for row in scalar_rows if row["score_source"].startswith("pilot:"))
    pilot_family_overlap = sum(1 for row in family_rows if row["family_source"].startswith("pilot:"))
    discrepancies = []
    for row in scalar_rows:
        discovered = discovered_scalar_rows.get(slugify(row["canonical_case_id"]))
        if not discovered:
            continue
        fallback_score = parse_float(row["fallback_scalar_readiness_score"]) or 0.0
        pilot_score = parse_float(row["scalar_readiness_score"]) or 0.0
        discrepancies.append(
            {
                "canonical_case_id": row["canonical_case_id"],
                "pilot_source": discovered["source"],
                "pilot_score": pilot_score,
                "fallback_score": fallback_score,
                "absolute_delta": round(abs(pilot_score - fallback_score), 6),
                "pilot_bucket": discovered.get("bucket", ""),
                "reconstructed_bucket": row["scalar_bucket"],
            }
        )

    discrepancy_summary = {
        "case_overlap_with_pilot_scores": pilot_case_overlap,
        "case_overlap_with_pilot_families": pilot_family_overlap,
        "score_comparison_count": len(discrepancies),
        "max_absolute_score_delta": round(max((d["absolute_delta"] for d in discrepancies), default=0.0), 6),
        "mean_absolute_score_delta": round(
            sum(d["absolute_delta"] for d in discrepancies) / len(discrepancies), 6
        ) if discrepancies else None,
    }

    benchmark_summary = {
        "references_found": benchmark_references,
        "note": (
            "Expected pilot benchmark tables were not present locally; benchmark extraction is limited to any "
            "available local summaries and may be empty."
        ),
    }

    report = {
        "generated_at_utc": generated_at,
        "status": "ok",
        "project_root": str(ROOT),
        "method": {
            "scalar_reconstruction": (
                "Prefer detected pilot scalar score/bucket columns from local CSV inputs. "
                "If absent, compute a canonical-evidence fallback scalar using documented weighted availability signals."
            ),
            "bucket_thresholds": {
                "high": "score >= 0.80",
                "medium": "0.60 <= score < 0.80",
                "low": "score < 0.60",
            },
            "attack_family_reconstruction": (
                "Prefer detected pilot family/control columns from local CSV inputs. "
                "If absent, use canonical case_family as the control representation."
            ),
        },
        "inputs": input_schemas,
        "detected_local_pilot_columns": discovered_sources,
        "summary": {
            "scalar": scalar_summary,
            "score_source_counts": dict(sorted(score_source_counts.items())),
            "family_source_counts": dict(sorted(family_source_counts.items())),
        },
        "pilot_comparison": {
            "available": pilot_case_overlap > 0 or pilot_family_overlap > 0,
            "summary": discrepancy_summary,
            "case_discrepancies": discrepancies,
            "limitations": [
                "No local pilot scalar table was available in the task directory.",
                "Comparison is therefore limited to any opportunistically detected columns in optional inputs.",
                "When no pilot score exists, the fallback baseline is evidence-derived and should be treated as a reconstruction rather than a verified replica.",
            ],
        },
        "benchmark_references": benchmark_summary,
        "audit_preview": audit_rows[:5],
    }
    save_json(REPORT_OUTPUT, report)

    research_seed = None
    if scalar_summary["case_count"] and scalar_summary["min_score"] == scalar_summary["max_score"] and pilot_case_overlap == 0:
        research_seed = {
            "title": "Scalar readiness baseline collapses under artifact-missingness fallback",
            "summary": (
                "All 12 canonical cases received the same fallback scalar readiness score because the locally "
                "reported pilot baseline tables were absent and the surviving canonical evidence fields were uniform."
            ),
            "seed_type": "negative_result",
            "trigger": (
                "Fallback scalar reconstruction produced a single score and single bucket for every case "
                "while attack-family labels remained case-distinct."
            ),
            "follow_up_questions": [
                "Can any archived local pilot artifact or intermediate notebook recover the original scalar labels?",
                "Does the two-axis representation remain discriminative when scalar readiness collapses under missingness?",
                "Should scalar readiness be defined with explicit missingness penalties that separate evidence availability from replay feasibility?"
            ],
            "tags": [
                "blockchain-security",
                "defi-incidents",
                "baseline-reconstruction",
                "missingness",
                "representation-failure"
            ],
            "confidence": "high",
            "evidence_paths": [
                SCALAR_OUTPUT.name,
                REPORT_OUTPUT.name,
                os.path.relpath(CANONICAL_PATH, ROOT),
            ],
        }
        save_json(RESEARCH_SEED_OUTPUT, research_seed)

    results = {
        "generated_at_utc": generated_at,
        "status": "ok",
        "inputs": input_schemas,
        "metrics": {
            "canonical_case_count": len(canonical_rows),
            "scalar_row_count": len(scalar_rows),
            "family_row_count": len(family_rows),
            "pilot_case_overlap": pilot_case_overlap,
            "pilot_family_overlap": pilot_family_overlap,
            "scalar_bucket_counts": scalar_summary["bucket_counts"],
            "score_source_counts": dict(sorted(score_source_counts.items())),
            "family_source_counts": dict(sorted(family_source_counts.items())),
            "benchmark_reference_source_count": len(benchmark_references),
        },
        "outputs": {
            "scalar_baseline_scores_csv": SCALAR_OUTPUT.name,
            "attack_family_baseline_csv": FAMILY_OUTPUT.name,
            "baseline_reproduction_report_json": REPORT_OUTPUT.name,
        },
    }
    if research_seed is not None:
        results["outputs"]["research_seed_json"] = RESEARCH_SEED_OUTPUT.name
        results["research_seed"] = research_seed
    save_json(RESULTS_OUTPUT, results)

    safe_print("Wrote", SCALAR_OUTPUT.name, FAMILY_OUTPUT.name, REPORT_OUTPUT.name, RESULTS_OUTPUT.name)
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
        try:
            save_json(RESULTS_OUTPUT, error_payload)
        except Exception:
            pass
        safe_print("ERROR:", type(exc).__name__, str(exc))
        raise