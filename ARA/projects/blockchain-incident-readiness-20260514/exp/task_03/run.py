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
import sys
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def now_utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def slugify(value: Any) -> str:
    text = "" if value is None else str(value).strip().lower()
    pieces = []
    last_dash = False
    for ch in text:
        if ch.isalnum():
            pieces.append(ch)
            last_dash = False
        else:
            if not last_dash:
                pieces.append("-")
                last_dash = True
    return "".join(pieces).strip("-")


def is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    if isinstance(value, str) and value.strip() == "":
        return True
    return False


def as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if is_missing(value):
        return False
    text = str(value).strip().lower()
    return text in {"1", "true", "yes", "y", "t"}


def parse_int(value: Any, default: int = 0) -> int:
    if is_missing(value):
        return default
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        try:
            return int(float(str(value).strip()))
        except (TypeError, ValueError):
            return default


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def read_markdown(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def read_csv_rows(path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = [dict(row) for row in reader]
        return rows, list(reader.fieldnames or [])


def write_csv_rows(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def normalize_case_id_from_row(row: dict[str, Any]) -> str:
    for key in ("canonical_case_id", "case_id", "incident_id", "id"):
        if key in row and not is_missing(row[key]):
            return slugify(row[key])
    for key in ("canonical_case_name", "case_name", "name"):
        if key in row and not is_missing(row[key]):
            return slugify(row[key])
    return ""


@dataclass
class ArtifactInfo:
    label: str
    path: Path
    exists: bool
    kind: str


def collect_artifacts(base_dir: Path) -> dict[str, ArtifactInfo]:
    exp_dir = base_dir.parent
    candidates = {
        "canonical_cases": ("csv", exp_dir / "task_01" / "canonical_cases.csv"),
        "linkage_audit": ("json", base_dir / "linkage_audit.json"),
        "final_case_evidence_table": ("csv", base_dir / "final_case_evidence_table.csv"),
        "replay_verification_results": ("markdown", base_dir / "27_replay_verification_results.md"),
    }
    artifacts: dict[str, ArtifactInfo] = {}
    for label, (kind, path) in candidates.items():
        artifacts[label] = ArtifactInfo(label=label, path=path, exists=path.exists(), kind=kind)
    return artifacts


def infer_case_id_column(columns: list[str], preferred: list[str]) -> str | None:
    lowered = {str(col).lower(): col for col in columns}
    for name in preferred:
        if name.lower() in lowered:
            return lowered[name.lower()]
    for col in columns:
        col_l = str(col).lower()
        if "case" in col_l and "id" in col_l:
            return col
    for col in columns:
        col_l = str(col).lower()
        if col_l in {"id", "name", "case"} or ("case" in col_l and "name" in col_l):
            return col
    return None


def build_lookup_from_rows(rows: list[dict[str, Any]], columns: list[str], preferred_case_cols: list[str]) -> tuple[dict[str, dict[str, Any]], str | None]:
    case_col = infer_case_id_column(columns, preferred_case_cols)
    if case_col is None:
        return {}, None
    lookup: dict[str, dict[str, Any]] = {}
    for row in rows:
        case_id = slugify(row.get(case_col))
        if case_id:
            lookup[case_id] = row
    return lookup, case_col


def parse_replay_markdown(markdown_text: str) -> dict[str, dict[str, Any]]:
    results: dict[str, dict[str, Any]] = {}
    current_case: str | None = None
    for raw_line in markdown_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#"):
            heading = line.lstrip("#").strip()
            current_case = slugify(heading)
            if current_case and current_case not in results:
                results[current_case] = {"header": heading, "matched_lines": [], "status_text": ""}
            continue
        candidate_case = None
        if "|" in line:
            parts = [part.strip() for part in line.split("|") if part.strip()]
            for part in parts:
                part_slug = slugify(part)
                if part_slug and len(part_slug) > 4 and ("rekt" in part_slug or "-" in part_slug):
                    candidate_case = part_slug
                    break
        if candidate_case:
            current_case = candidate_case
            if current_case not in results:
                results[current_case] = {"header": candidate_case, "matched_lines": [], "status_text": ""}
        if current_case is not None:
            results.setdefault(current_case, {"header": current_case, "matched_lines": [], "status_text": ""})
            results[current_case]["matched_lines"].append(line)
            lowered = line.lower()
            if any(token in lowered for token in ("pass", "success", "verified", "replay")):
                results[current_case]["status_text"] += " " + line
    return results


def extract_local_features(
    row: dict[str, Any],
    artifacts: dict[str, ArtifactInfo],
    linkage_row: dict[str, Any] | None,
    evidence_row: dict[str, Any] | None,
    replay_row: dict[str, Any] | None,
) -> dict[str, Any]:
    notes = " ".join(
        str(value)
        for value in [
            row.get("linkage_notes"),
            row.get("missing_expected_results_summary"),
            row.get("case_name_derivation"),
            (linkage_row or {}).get("notes"),
            (evidence_row or {}).get("notes"),
            (replay_row or {}).get("status_text"),
        ]
        if not is_missing(value)
    ).lower()

    provenance_present = ("provenance_source_presence" in row) and (not is_missing(row.get("provenance_source_presence")))

    implementation = {
        "metadata_passed": float(provenance_present and not as_bool(row.get("missing_source_text"))),
        "replay_test_presence": float(artifacts["replay_verification_results"].exists and replay_row is not None),
        "harness_scaffold_logic_evidence": float(artifacts["final_case_evidence_table"].exists and evidence_row is not None),
        "chain_support": float(
            artifacts["final_case_evidence_table"].exists
            and evidence_row is not None
            and any(token in notes for token in ("ethereum", "bsc", "arbitrum", "optimism", "base", "polygon", "mainnet", "chain"))
        ),
        "l2_to_l3_downgrade_evidence": float("l2" in notes and "l3" in notes and "downgrade" in notes),
    }

    executability = {
        "archive_availability": float(as_bool(row.get("manifest_present")) or parse_int(row.get("archive_title_count"), 0) > 0),
        "fork_block_availability": float(
            artifacts["final_case_evidence_table"].exists
            and evidence_row is not None
            and any(token in notes for token in ("fork block", "fork_block", "block number", "block_height"))
        ),
        "replay_test_presence": implementation["replay_test_presence"],
        "chain_support": implementation["chain_support"],
        "blocker_class_clear": 0.0,
    }

    blocker_negative_tokens = (
        "missing",
        "blocked",
        "unavailable",
        "not found",
        "skip",
        "skipped",
        "hard failure",
        "failure",
    )
    blocker_positive_tokens = ("linked", "verified", "passed", "reconstructed")
    if any(token in notes for token in blocker_negative_tokens):
        executability["blocker_class_clear"] = 0.0
    elif any(token in notes for token in blocker_positive_tokens):
        executability["blocker_class_clear"] = 1.0

    return {
        "implementation": implementation,
        "executability": executability,
        "raw_context_notes": notes,
    }


def compute_axis_score(feature_values: dict[str, float], rule: dict[str, Any]) -> tuple[float, dict[str, Any]]:
    necessities = rule.get("necessity_conditions", [])
    necessity_results = []
    for item in necessities:
        feature_name = item["feature"]
        passed = float(feature_values.get(feature_name, 0.0)) >= float(item.get("min_value", 1.0))
        necessity_results.append({"feature": feature_name, "passed": passed, "min_value": item.get("min_value", 1.0)})
    if any(not entry["passed"] for entry in necessity_results):
        return float(rule.get("necessity_failure_score", 0.0)), {"necessity_results": necessity_results, "aggregation_mode": "necessity_failure"}

    total_weight = 0.0
    weighted_sum = 0.0
    for feature_name, weight in rule["weights"].items():
        total_weight += float(weight)
        weighted_sum += float(weight) * float(feature_values.get(feature_name, 0.0))
    score = 0.0 if total_weight == 0 else weighted_sum / total_weight
    score = max(0.0, min(1.0, round(score, 6)))
    return score, {"necessity_results": necessity_results, "aggregation_mode": "weighted_average"}


def mean_or_none(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 6) if values else None


def main() -> int:
    base_dir = Path(__file__).resolve().parent
    artifacts = collect_artifacts(base_dir)
    results: dict[str, Any] = {
        "generated_at_utc": now_utc_iso(),
        "base_dir": str(base_dir),
        "artifacts": {
            name: {"path": str(info.path), "exists": info.exists, "kind": info.kind}
            for name, info in artifacts.items()
        },
        "status": "running",
    }

    try:
        canonical_info = artifacts["canonical_cases"]
        if not canonical_info.exists:
            raise FileNotFoundError(f"Required input not found: {canonical_info.path}")

        safe_print(f"Loading canonical cases from {canonical_info.path}")
        canonical_rows, canonical_columns = read_csv_rows(canonical_info.path)
        results["canonical_columns"] = canonical_columns
        results["canonical_case_count"] = len(canonical_rows)

        linkage_lookup: dict[str, dict[str, Any]] = {}
        evidence_lookup: dict[str, dict[str, Any]] = {}
        replay_lookup: dict[str, dict[str, Any]] = {}
        optional_inputs_summary: dict[str, Any] = {}

        if artifacts["linkage_audit"].exists:
            safe_print(f"Loading linkage audit from {artifacts['linkage_audit'].path}")
            linkage_payload = load_json(artifacts["linkage_audit"].path)
            if isinstance(linkage_payload, list):
                linkage_columns = sorted({key for row in linkage_payload if isinstance(row, dict) for key in row.keys()})
                linkage_rows = [row for row in linkage_payload if isinstance(row, dict)]
                linkage_lookup, linkage_case_col = build_lookup_from_rows(linkage_rows, linkage_columns, ["canonical_case_id", "case_id", "incident_id"])
                optional_inputs_summary["linkage_audit"] = {"rows": len(linkage_rows), "case_column": linkage_case_col, "columns": linkage_columns}
            elif isinstance(linkage_payload, dict):
                linkage_lookup = {slugify(key): value for key, value in linkage_payload.items() if slugify(key) and isinstance(value, dict)}
                optional_inputs_summary["linkage_audit"] = {"mapping_keys": len(linkage_lookup), "case_column": None, "columns": []}
            else:
                optional_inputs_summary["linkage_audit"] = {"rows": 0, "case_column": None, "columns": []}
        else:
            optional_inputs_summary["linkage_audit"] = {"missing": True}

        if artifacts["final_case_evidence_table"].exists:
            safe_print(f"Loading case evidence from {artifacts['final_case_evidence_table'].path}")
            evidence_rows, evidence_columns = read_csv_rows(artifacts["final_case_evidence_table"].path)
            evidence_lookup, evidence_case_col = build_lookup_from_rows(evidence_rows, evidence_columns, ["canonical_case_id", "case_id", "incident_id"])
            optional_inputs_summary["final_case_evidence_table"] = {"rows": len(evidence_rows), "case_column": evidence_case_col, "columns": evidence_columns}
        else:
            optional_inputs_summary["final_case_evidence_table"] = {"missing": True}

        if artifacts["replay_verification_results"].exists:
            safe_print(f"Loading replay verification results from {artifacts['replay_verification_results'].path}")
            replay_lookup = parse_replay_markdown(read_markdown(artifacts["replay_verification_results"].path))
            optional_inputs_summary["replay_verification_results"] = {"matched_cases": len(replay_lookup), "parsing_strategy": "markdown headings and row text heuristics"}
        else:
            optional_inputs_summary["replay_verification_results"] = {"missing": True}

        results["optional_inputs_summary"] = optional_inputs_summary

        scoring_rules = {
            "version": "1.0",
            "deterministic": True,
            "local_artifact_only": True,
            "case_id_key": "canonical_case_id",
            "feature_extraction_policy": {
                "missing_optional_artifact_behavior": "Feature values dependent on absent optional artifacts are set to 0.0 and recorded in score_audit.csv.",
                "schema_policy": "Columns and JSON keys are inspected dynamically before use; absent fields do not raise if they are optional.",
                "normalization": "Case IDs are slug-normalized from available case identifier columns or names.",
            },
            "axes": {
                "implementation": {
                    "description": "Implementation completeness from locally documented metadata, replay presence, harness/scaffold evidence, chain support, and downgrade evidence.",
                    "weights": {
                        "metadata_passed": 0.2,
                        "replay_test_presence": 0.2,
                        "harness_scaffold_logic_evidence": 0.2,
                        "chain_support": 0.2,
                        "l2_to_l3_downgrade_evidence": 0.2,
                    },
                    "necessity_conditions": [{"feature": "metadata_passed", "min_value": 1.0}],
                    "necessity_failure_score": 0.0,
                },
                "executability": {
                    "description": "Environment executability from archive availability, fork-block evidence, replay presence, chain support, and blocker clarity.",
                    "weights": {
                        "archive_availability": 0.2,
                        "fork_block_availability": 0.2,
                        "replay_test_presence": 0.2,
                        "chain_support": 0.2,
                        "blocker_class_clear": 0.2,
                    },
                    "necessity_conditions": [{"feature": "archive_availability", "min_value": 1.0}],
                    "necessity_failure_score": 0.0,
                },
            },
        }

        score_rows: list[dict[str, Any]] = []
        audit_rows: list[dict[str, Any]] = []
        implementation_scores: list[float] = []
        executability_scores: list[float] = []

        safe_print(f"Scoring {len(canonical_rows)} cases")
        for row in canonical_rows:
            case_id = normalize_case_id_from_row(row)
            linkage_row = linkage_lookup.get(case_id)
            evidence_row = evidence_lookup.get(case_id)
            replay_row = replay_lookup.get(case_id)
            features = extract_local_features(row, artifacts, linkage_row, evidence_row, replay_row)

            implementation_score, implementation_meta = compute_axis_score(features["implementation"], scoring_rules["axes"]["implementation"])
            executability_score, executability_meta = compute_axis_score(features["executability"], scoring_rules["axes"]["executability"])

            implementation_scores.append(implementation_score)
            executability_scores.append(executability_score)

            case_name = row.get("canonical_case_name") or row.get("case_name") or case_id
            score_rows.append(
                {
                    "canonical_case_id": case_id,
                    "canonical_case_name": case_name,
                    "implementation_score": f"{implementation_score:.6f}",
                    "executability_score": f"{executability_score:.6f}",
                }
            )

            raw_field_map = {
                "canonical_manifest_present": row.get("manifest_present"),
                "canonical_archive_title_count": row.get("archive_title_count"),
                "canonical_provenance_source_presence": row.get("provenance_source_presence"),
                "canonical_missing_source_text": row.get("missing_source_text"),
                "canonical_linkage_status": row.get("linkage_status"),
                "canonical_linkage_notes": row.get("linkage_notes"),
                "canonical_missing_expected_results_summary": row.get("missing_expected_results_summary"),
                "linkage_artifact_exists": artifacts["linkage_audit"].exists,
                "evidence_artifact_exists": artifacts["final_case_evidence_table"].exists,
                "replay_artifact_exists": artifacts["replay_verification_results"].exists,
                "linkage_row_present": linkage_row is not None,
                "evidence_row_present": evidence_row is not None,
                "replay_row_present": replay_row is not None,
                "raw_context_notes": features["raw_context_notes"],
            }

            for axis_name, axis_features in (("implementation", features["implementation"]), ("executability", features["executability"])):
                meta = implementation_meta if axis_name == "implementation" else executability_meta
                axis_score = implementation_score if axis_name == "implementation" else executability_score
                for feature_name, feature_value in axis_features.items():
                    audit_rows.append(
                        {
                            "canonical_case_id": case_id,
                            "canonical_case_name": case_name,
                            "axis": axis_name,
                            "feature": feature_name,
                            "feature_value": f"{float(feature_value):.6f}",
                            "axis_score": f"{axis_score:.6f}",
                            "aggregation_mode": meta["aggregation_mode"],
                            "necessity_results_json": json.dumps(meta["necessity_results"], sort_keys=True),
                            "raw_fields_json": json.dumps(raw_field_map, sort_keys=True, default=str),
                        }
                    )

        score_rows.sort(key=lambda item: item["canonical_case_id"])
        audit_rows.sort(key=lambda item: (item["canonical_case_id"], item["axis"], item["feature"]))

        write_csv_rows(
            base_dir / "two_axis_scores.csv",
            score_rows,
            ["canonical_case_id", "canonical_case_name", "implementation_score", "executability_score"],
        )
        with (base_dir / "scoring_rules.json").open("w", encoding="utf-8") as handle:
            json.dump(scoring_rules, handle, indent=2, sort_keys=True)
        write_csv_rows(
            base_dir / "score_audit.csv",
            audit_rows,
            [
                "canonical_case_id",
                "canonical_case_name",
                "axis",
                "feature",
                "feature_value",
                "axis_score",
                "aggregation_mode",
                "necessity_results_json",
                "raw_fields_json",
            ],
        )

        surprising_seed = None
        if implementation_scores and executability_scores:
            if len(set(implementation_scores)) == 1 and len(set(executability_scores)) == 1:
                impl_score = implementation_scores[0]
                exec_score = executability_scores[0]
                if impl_score < 0.5 and exec_score < 0.5:
                    surprising_seed = {
                        "title": "Uniform low readiness caused by missing downstream evidence artifacts",
                        "summary": "All cases received the same low implementation and executability scores because only canonical provenance metadata was present locally while linkage, replay, and case-evidence artifacts were absent.",
                        "seed_type": "broken_assumption",
                        "trigger": "The preregistered measurement model expected multiple local artifact layers for case-level differentiation, but the observed workspace only contained canonical_cases.csv.",
                        "follow_up_questions": [
                            "Were linkage_audit.json, final_case_evidence_table.csv, and 27_replay_verification_results.md generated in another directory or skipped upstream?",
                            "Should readiness scoring treat systematic artifact missingness as a study-level exclusion rather than a low per-case score?"
                        ],
                        "tags": ["artifact-missingness", "measurement-validity", "pipeline-assumption"],
                        "confidence": 0.99,
                        "evidence_paths": [
                            str(canonical_info.path),
                            str(base_dir / "two_axis_scores.csv"),
                            str(base_dir / "score_audit.csv"),
                        ],
                    }
                    with (base_dir / "research_seed.json").open("w", encoding="utf-8") as handle:
                        json.dump(surprising_seed, handle, indent=2, sort_keys=True)

        results.update(
            {
                "status": "ok",
                "output_files": ["two_axis_scores.csv", "scoring_rules.json", "score_audit.csv", "results.json"],
                "score_summary": {
                    "case_count": len(score_rows),
                    "implementation_min": min(implementation_scores) if implementation_scores else None,
                    "implementation_max": max(implementation_scores) if implementation_scores else None,
                    "implementation_mean": mean_or_none(implementation_scores),
                    "executability_min": min(executability_scores) if executability_scores else None,
                    "executability_max": max(executability_scores) if executability_scores else None,
                    "executability_mean": mean_or_none(executability_scores),
                },
                "research_seed": surprising_seed,
            }
        )
        with (base_dir / "results.json").open("w", encoding="utf-8") as handle:
            json.dump(results, handle, indent=2, sort_keys=True)

        safe_print("Wrote two_axis_scores.csv, scoring_rules.json, score_audit.csv, results.json")
        return 0
    except Exception as exc:
        results.update(
            {
                "status": "error",
                "error_type": type(exc).__name__,
                "error_message": str(exc),
                "traceback": traceback.format_exc(),
            }
        )
        with (base_dir / "results.json").open("w", encoding="utf-8") as handle:
            json.dump(results, handle, indent=2, sort_keys=True)
        safe_print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())