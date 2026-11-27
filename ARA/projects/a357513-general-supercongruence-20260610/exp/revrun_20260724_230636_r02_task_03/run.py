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
import hashlib
import json
import math
import os
import re
import sys
import tempfile
import traceback
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


SCHEMA_VERSION = "a357513.task03.remediation_analysis.v1"
TASK_NAME = "Aggregate evidence and gate the revised claims"
METRIC_PREFIXES = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
STANDARD_TRUE = {"true", "1", "yes"}
STANDARD_FALSE = {"false", "0", "no"}


class EvidenceError(RuntimeError):
    pass


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs, flush=True)
    except BrokenPipeError:
        pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fingerprint(path: Path) -> dict[str, Any]:
    return {"bytes": path.stat().st_size, "sha256": sha256_file(path)}


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def write_json(path: Path, payload: Any) -> None:
    write_text(
        path,
        json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
    )


def write_csv(path: Path, rows: Sequence[Mapping[str, Any]], columns: Sequence[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(columns), extrasaction="raise")
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    column: (
                        ""
                        if row.get(column) is None
                        else str(row.get(column)).lower()
                        if isinstance(row.get(column), bool)
                        else row.get(column)
                    )
                    for column in columns
                }
            )
    temporary.replace(path)


def load_json(path: Path, label: str) -> Any:
    if not path.is_file():
        raise EvidenceError(f"Missing {label}: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise EvidenceError(f"Invalid JSON in {label} ({path}): {exc}") from exc


def load_text(path: Path, label: str) -> str:
    if not path.is_file():
        raise EvidenceError(f"Missing {label}: {path}")
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        raise EvidenceError(f"Empty {label}: {path}")
    return text


def inspect_json_schema(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return {
            "top_level_type": "object",
            "top_level_keys": sorted(str(key) for key in value),
            "top_level_value_types": {
                str(key): json_type_name(item) for key, item in sorted(value.items())
            },
        }
    if isinstance(value, list):
        return {
            "top_level_type": "array",
            "length": len(value),
            "item_types": sorted({json_type_name(item) for item in value}),
        }
    return {"top_level_type": json_type_name(value)}


def json_type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, dict):
        return "object"
    if isinstance(value, list):
        return "array"
    if isinstance(value, str):
        return "string"
    if isinstance(value, (int, float)):
        return "number"
    return type(value).__name__


def require_mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise EvidenceError(f"{label} must be a JSON object, found {type(value).__name__}")
    return value


def require_list(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise EvidenceError(f"{label} must be a JSON array, found {type(value).__name__}")
    return value


def require_keys(mapping: Mapping[str, Any], keys: Iterable[str], label: str) -> None:
    missing = sorted(set(keys) - set(mapping))
    if missing:
        raise EvidenceError(f"{label} is missing required keys: {missing}")


def read_csv_records(path: Path, label: str) -> tuple[list[str], list[dict[str, str]]]:
    if not path.is_file():
        raise EvidenceError(f"Missing {label}: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = list(reader.fieldnames or [])
        if not columns:
            raise EvidenceError(f"{label} has no header: {path}")
        if len(columns) != len(set(columns)):
            raise EvidenceError(f"{label} has duplicate column names")
        rows = list(reader)
    for index, row in enumerate(rows, start=2):
        if None in row:
            raise EvidenceError(f"{label} row {index} has more fields than its header")
    return columns, rows


def require_columns(columns: Sequence[str], required: Iterable[str], label: str) -> None:
    missing = sorted(set(required) - set(columns))
    if missing:
        raise EvidenceError(f"{label} is missing required columns: {missing}")


def discover_metric_families(columns: Sequence[str]) -> dict[str, list[str]]:
    return {
        prefix: sorted(column for column in columns if column.startswith(prefix))
        for prefix in METRIC_PREFIXES
    }


def parse_bool(value: Any, label: str, allow_blank: bool = False) -> bool | None:
    if isinstance(value, bool):
        return value
    if value is None or (isinstance(value, str) and not value.strip()):
        if allow_blank:
            return None
        raise EvidenceError(f"{label} is blank")
    normalized = str(value).strip().lower()
    if normalized in STANDARD_TRUE:
        return True
    if normalized in STANDARD_FALSE:
        return False
    raise EvidenceError(f"{label} is not Boolean: {value!r}")


def parse_int(value: Any, label: str, allow_blank: bool = False) -> int | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        if allow_blank:
            return None
        raise EvidenceError(f"{label} is blank")
    if isinstance(value, bool):
        raise EvidenceError(f"{label} must be an integer, found Boolean")
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise EvidenceError(f"{label} is not an integer: {value!r}") from exc
    return parsed


def parse_number(value: Any, label: str) -> float:
    if isinstance(value, bool):
        raise EvidenceError(f"{label} must be numeric, found Boolean")
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise EvidenceError(f"{label} is not numeric: {value!r}") from exc
    if not math.isfinite(parsed):
        raise EvidenceError(f"{label} must be finite: {value!r}")
    return parsed


def rate(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def relative_label(path: Path, project_root: Path, task_dir: Path) -> str:
    resolved = path.resolve()
    for root in (task_dir.resolve(), project_root.resolve()):
        try:
            return resolved.relative_to(root).as_posix()
        except ValueError:
            continue
    return resolved.as_posix()


def ensure_within(path: Path, root: Path, label: str) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(root.resolve())
    except ValueError as exc:
        raise EvidenceError(f"{label} escapes its task directory: {path}") from exc
    return resolved


class Reconciliation:
    def __init__(self) -> None:
        self.checks: dict[str, dict[str, Any]] = {}
        self.total_check_count = 0

    def _record(self, name: str, entry: dict[str, Any]) -> None:
        self.total_check_count += 1
        compact_groups = {
            "family_evaluations.": "family_evaluations.per_weight_checks",
            "control_comparison.": "control_comparison.per_weight_checks",
            "counterexample.": "counterexamples.per_weight_value_checks",
        }
        for prefix, group in compact_groups.items():
            if name.startswith(prefix):
                aggregate = self.checks.setdefault(
                    group, {"passed": True, "individual_check_count": 0}
                )
                aggregate["individual_check_count"] += 1
                return
        self.checks[name] = entry

    def equal(self, name: str, observed: Any, expected: Any) -> None:
        if observed != expected:
            raise EvidenceError(
                f"Reconciliation failed for {name}: observed={observed!r}, "
                f"expected={expected!r}"
            )
        self._record(
            name,
            {
                "passed": True,
                "observed": observed,
                "expected": expected,
            },
        )

    def true(self, name: str, condition: bool, detail: Any = None) -> None:
        if not condition:
            raise EvidenceError(f"Reconciliation failed for {name}: {detail!r}")
        entry: dict[str, Any] = {"passed": True}
        if detail is not None:
            entry["detail"] = detail
        self._record(name, entry)


def resolve_task_paths(script_path: Path) -> tuple[Path, Path, Path, Path]:
    task_dir = script_path.resolve().parent
    match = re.fullmatch(r"(.+)_task_03", task_dir.name)
    if match is None:
        raise EvidenceError(
            "The task directory name must end in '_task_03' so dependency paths "
            "can be derived deterministically"
        )
    if len(task_dir.parents) < 2:
        raise EvidenceError("Cannot derive the project root from the script path")
    project_root = task_dir.parents[1]
    prefix = match.group(1)
    task_01_dir = task_dir.parent / f"{prefix}_task_01"
    task_02_dir = task_dir.parent / f"{prefix}_task_02"
    for label, path in (("task_01", task_01_dir), ("task_02", task_02_dir)):
        if not path.is_dir():
            raise EvidenceError(f"Derived {label} directory does not exist: {path}")
    return task_dir, project_root, task_01_dir, task_02_dir


def validate_result_manifest(
    task_dir: Path,
    result: dict[str, Any],
    label: str,
    reconciliation: Reconciliation,
) -> tuple[dict[str, Path], dict[str, dict[str, Any]]]:
    require_keys(
        result,
        {"status", "artifacts", "artifact_hashes", "key_metrics", "success_criteria"},
        f"{label} results",
    )
    artifacts = require_mapping(result["artifacts"], f"{label}.artifacts")
    artifact_hashes = require_mapping(
        result["artifact_hashes"], f"{label}.artifact_hashes"
    )
    reconciliation.equal(f"{label}.status", result["status"], "success")
    reconciliation.equal(
        f"{label}.artifact_key_sets",
        sorted(artifacts),
        sorted(artifact_hashes),
    )

    paths: dict[str, Path] = {}
    verified: dict[str, dict[str, Any]] = {}
    for key in sorted(artifacts):
        relative = artifacts[key]
        if not isinstance(relative, str) or not relative:
            raise EvidenceError(f"{label}.artifacts.{key} must be a nonempty path")
        expected = require_mapping(
            artifact_hashes[key], f"{label}.artifact_hashes.{key}"
        )
        require_keys(expected, {"bytes", "sha256"}, f"{label}.artifact_hashes.{key}")
        path = ensure_within(task_dir / relative, task_dir, f"{label}.{key}")
        if not path.is_file():
            raise EvidenceError(f"Missing {label} artifact {key}: {path}")
        observed = fingerprint(path)
        reconciliation.equal(
            f"{label}.hash.{key}.bytes", observed["bytes"], expected["bytes"]
        )
        reconciliation.equal(
            f"{label}.hash.{key}.sha256", observed["sha256"], expected["sha256"]
        )
        paths[key] = path
        verified[key] = {
            "path": relative,
            "bytes": observed["bytes"],
            "sha256": observed["sha256"],
            "verified": True,
        }
    return paths, verified


def summarize_evaluation_rows(
    rows: Sequence[dict[str, str]],
    reconciliation: Reconciliation,
) -> tuple[
    dict[tuple[str, str], dict[str, Any]],
    dict[str, dict[str, Any]],
]:
    grouped: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        grouped[(row["category"], row["weight_id"])].append(row)

    weight_metrics: dict[tuple[str, str], dict[str, Any]] = {}
    for key, weight_rows in sorted(grouped.items()):
        category, weight_id = key
        ns = [parse_int(row["n"], f"{weight_id}.n") for row in weight_rows]
        integer_ns = [int(value) for value in ns if value is not None]
        reconciliation.equal(
            f"family_evaluations.{weight_id}.unique_n",
            len(integer_ns),
            len(set(integer_ns)),
        )
        n_min = min(integer_ns)
        n_max = max(integer_ns)
        reconciliation.equal(
            f"family_evaluations.{weight_id}.contiguous_n",
            sorted(integer_ns),
            list(range(n_min, n_max + 1)),
        )

        eligible_rows = [
            row
            for row in weight_rows
            if parse_bool(
                row["exact_check_eligible"],
                f"{weight_id}.exact_check_eligible",
            )
        ]
        pass_rows: list[dict[str, str]] = []
        failure_rows: list[dict[str, str]] = []
        for row in eligible_rows:
            passed = parse_bool(
                row["exact_check_pass"], f"{weight_id}.exact_check_pass"
            )
            (pass_rows if passed else failure_rows).append(row)

        evaluator_matches = [
            parse_bool(
                row["independent_evaluator_match"],
                f"{weight_id}.independent_evaluator_match",
            )
            for row in weight_rows
        ]
        reconciliation.true(
            f"family_evaluations.{weight_id}.independent_evaluator_match",
            all(value is True for value in evaluator_matches),
        )

        first_failure = (
            min(failure_rows, key=lambda row: int(row["n"])) if failure_rows else None
        )
        pass_ns = [int(row["n"]) for row in pass_rows]
        a_values = {
            parse_int(row["a"], f"{weight_id}.a", allow_blank=True)
            for row in weight_rows
        }
        b_values = {
            parse_int(row["b"], f"{weight_id}.b", allow_blank=True)
            for row in weight_rows
        }
        if len(a_values) != 1 or len(b_values) != 1:
            raise EvidenceError(f"Inconsistent parameters within weight {weight_id}")
        weight_metrics[key] = {
            "category": category,
            "weight_id": weight_id,
            "expression": weight_rows[0]["expression"],
            "a": next(iter(a_values)),
            "b": next(iter(b_values)),
            "value_count": len(weight_rows),
            "n_min": n_min,
            "n_max": n_max,
            "eligible_check_count": len(eligible_rows),
            "exact_pass_count": len(pass_rows),
            "exact_failure_count": len(failure_rows),
            "zero_exact_check_failures": not failure_rows,
            "maximal_passing_check_n": max(pass_ns) if pass_ns else None,
            "first_failure_n": int(first_failure["n"]) if first_failure else None,
            "first_failure_prime": (
                parse_int(
                    first_failure["prime"],
                    f"{weight_id}.first_failure_prime",
                )
                if first_failure
                else None
            ),
            "first_failure_numerator_mod_p4": (
                parse_int(
                    first_failure["numerator_mod_p4"],
                    f"{weight_id}.first_failure_numerator_mod_p4",
                )
                if first_failure
                else None
            ),
            "theorem_certificate_status": weight_rows[0][
                "theorem_certificate_status"
            ],
        }

    category_metrics: dict[str, dict[str, Any]] = {}
    categories = sorted({key[0] for key in weight_metrics})
    for category in categories:
        metrics = [
            item for (item_category, _), item in weight_metrics.items()
            if item_category == category
        ]
        zero_ids = sorted(
            item["weight_id"]
            for item in metrics
            if item["zero_exact_check_failures"]
        )
        pass_ns = [
            item["maximal_passing_check_n"]
            for item in metrics
            if item["maximal_passing_check_n"] is not None
        ]
        failure_ns = [
            item["first_failure_n"]
            for item in metrics
            if item["first_failure_n"] is not None
        ]
        category_metrics[category] = {
            "weight_count": len(metrics),
            "value_count": sum(item["value_count"] for item in metrics),
            "eligible_check_count": sum(
                item["eligible_check_count"] for item in metrics
            ),
            "exact_pass_count": sum(item["exact_pass_count"] for item in metrics),
            "exact_failure_count": sum(
                item["exact_failure_count"] for item in metrics
            ),
            "weights_with_zero_exact_check_failures": len(zero_ids),
            "zero_failure_weight_ids": zero_ids,
            "n_min": min(item["n_min"] for item in metrics),
            "n_max": max(item["n_max"] for item in metrics),
            "maximal_passing_check_n": max(pass_ns) if pass_ns else None,
            "first_failure_n": min(failure_ns) if failure_ns else None,
        }
    return weight_metrics, category_metrics


def reconcile_control_table(
    control_rows: Sequence[dict[str, str]],
    weight_metrics: Mapping[tuple[str, str], dict[str, Any]],
    reconciliation: Reconciliation,
) -> dict[tuple[str, str], dict[str, Any]]:
    controls: dict[tuple[str, str], dict[str, Any]] = {}
    for row in control_rows:
        key = (row["category"], row["weight_id"])
        if key in controls:
            raise EvidenceError(f"Duplicate control-comparison row for {key}")
        if key not in weight_metrics:
            raise EvidenceError(f"Control-comparison weight absent from evaluations: {key}")
        metrics = weight_metrics[key]
        for column in (
            "value_count",
            "eligible_check_count",
            "exact_pass_count",
            "exact_failure_count",
        ):
            reconciliation.equal(
                f"control_comparison.{row['weight_id']}.{column}",
                parse_int(row[column], f"{row['weight_id']}.{column}"),
                metrics[column],
            )
        zero_failures = parse_bool(
            row["zero_exact_check_failures"],
            f"{row['weight_id']}.zero_exact_check_failures",
        )
        reconciliation.equal(
            f"control_comparison.{row['weight_id']}.zero_failures",
            zero_failures,
            metrics["zero_exact_check_failures"],
        )
        first_failure_n = parse_int(
            row["first_failure_n"],
            f"{row['weight_id']}.first_failure_n",
            allow_blank=True,
        )
        first_failure_prime = parse_int(
            row["first_failure_prime"],
            f"{row['weight_id']}.first_failure_prime",
            allow_blank=True,
        )
        first_failure_mod = parse_int(
            row["first_failure_numerator_mod_p4"],
            f"{row['weight_id']}.first_failure_numerator_mod_p4",
            allow_blank=True,
        )
        reconciliation.equal(
            f"control_comparison.{row['weight_id']}.first_failure_n",
            first_failure_n,
            metrics["first_failure_n"],
        )
        reconciliation.equal(
            f"control_comparison.{row['weight_id']}.first_failure_prime",
            first_failure_prime,
            metrics["first_failure_prime"],
        )
        reconciliation.equal(
            f"control_comparison.{row['weight_id']}.first_failure_mod",
            first_failure_mod,
            metrics["first_failure_numerator_mod_p4"],
        )
        controls[key] = {
            **metrics,
            "family_role": row["family_role"],
            "term_ratio_identity_verified": parse_bool(
                row["term_ratio_identity_verified"],
                f"{row['weight_id']}.term_ratio_identity_verified",
            ),
            "theorem_bearing_certificate": parse_bool(
                row["theorem_bearing_certificate"],
                f"{row['weight_id']}.theorem_bearing_certificate",
            ),
            "theorem_certificate_status": row["theorem_certificate_status"],
        }
    reconciliation.equal(
        "control_comparison.weight_set",
        sorted(controls),
        sorted(weight_metrics),
    )
    return controls


def aggregate_weight_group(
    keys: Sequence[tuple[str, str]],
    metrics: Mapping[tuple[str, str], dict[str, Any]],
) -> dict[str, Any]:
    items = [metrics[key] for key in keys]
    if not items:
        return {
            "weights": 0,
            "value_count": 0,
            "exact_validation_count": 0,
            "exact_pass_count": 0,
            "exact_failure_count": 0,
            "failure_rate": None,
            "maximal_verified_n": None,
            "maximal_passing_check_n": None,
            "first_failure_n": None,
        }
    checks = sum(item["eligible_check_count"] for item in items)
    failures = sum(item["exact_failure_count"] for item in items)
    passing_ns = [
        item["maximal_passing_check_n"]
        for item in items
        if item["maximal_passing_check_n"] is not None
    ]
    failure_ns = [
        item["first_failure_n"]
        for item in items
        if item["first_failure_n"] is not None
    ]
    return {
        "weights": len(items),
        "value_count": sum(item["value_count"] for item in items),
        "exact_validation_count": checks,
        "exact_pass_count": sum(item["exact_pass_count"] for item in items),
        "exact_failure_count": failures,
        "failure_rate": rate(failures, checks),
        "maximal_verified_n": max(item["n_max"] for item in items),
        "maximal_passing_check_n": max(passing_ns) if passing_ns else None,
        "first_failure_n": min(failure_ns) if failure_ns else None,
    }


def discover_review(project_root: Path) -> tuple[Path, dict[str, Any], dict[str, Any]]:
    preferred = project_root / "writing" / "revisions" / "final_self_review.json"
    candidates = [preferred]
    revision_root = project_root / "writing" / "revisions"
    if revision_root.is_dir():
        candidates.extend(
            path
            for path in sorted(revision_root.rglob("*.json"))
            if path != preferred
            and (
                "review" in path.name.lower()
                or "score" in path.name.lower()
                or "rubric" in path.name.lower()
            )
        )
    inspected: list[dict[str, Any]] = []
    for path in candidates:
        if not path.is_file():
            continue
        try:
            payload = load_json(path, "self-review candidate")
        except EvidenceError:
            continue
        schema = inspect_json_schema(payload)
        inspected.append({"path": path.as_posix(), **schema})
        if isinstance(payload, dict) and isinstance(payload.get("scores"), dict):
            return path, payload, {"candidates_inspected": inspected}
    raise EvidenceError("No local self-review JSON with a scores object was found")


def extract_review_gate(
    review: dict[str, Any],
    reconciliation: Reconciliation,
) -> dict[str, Any]:
    require_keys(review, {"scores"}, "self-review")
    scores = require_mapping(review["scores"], "self-review.scores")
    numeric_scores = {
        key: parse_number(value, f"self-review.scores.{key}")
        for key, value in sorted(scores.items())
        if isinstance(value, (int, float)) and not isinstance(value, bool)
    }
    if "overall" not in numeric_scores:
        raise EvidenceError("self-review.scores does not contain a numeric overall score")

    quality_gate = review.get("quality_gate")
    declared_pass: bool | None = None
    if isinstance(quality_gate, dict) and isinstance(quality_gate.get("score"), dict):
        score_gate = require_mapping(quality_gate["score"], "self-review.quality_gate.score")
        require_keys(
            score_gate,
            {"value", "minimum", "passed"},
            "self-review.quality_gate.score",
        )
        current_score = parse_number(
            score_gate["value"], "self-review.quality_gate.score.value"
        )
        target_score = parse_number(
            score_gate["minimum"], "self-review.quality_gate.score.minimum"
        )
        declared_pass = parse_bool(
            score_gate["passed"], "self-review.quality_gate.score.passed"
        )
    else:
        current_score = numeric_scores["overall"]
        metadata = review.get("review_metadata")
        target_value: Any = 7.0
        if isinstance(metadata, dict) and "campaign_target_score" in metadata:
            target_value = metadata["campaign_target_score"]
        target_score = parse_number(target_value, "self-review target score")

    reconciliation.equal(
        "self_review.overall_matches_gate_value",
        current_score,
        numeric_scores["overall"],
    )
    computed_pass = current_score >= target_score
    if declared_pass is not None:
        reconciliation.equal(
            "self_review.declared_gate_matches_score",
            declared_pass,
            computed_pass,
        )
    return {
        "scores": numeric_scores,
        "resulting_score": current_score,
        "target_score": target_score,
        "target_reached": computed_pass,
        "declared_quality_gate_pass": declared_pass,
        "score_kind": (
            review.get("review_metadata", {}).get("score_kind")
            if isinstance(review.get("review_metadata"), dict)
            else None
        ),
        "required_change_count": (
            len(review["required_changes"])
            if isinstance(review.get("required_changes"), list)
            else None
        ),
        "change_request_count": (
            len(review["change_requests"])
            if isinstance(review.get("change_requests"), list)
            else None
        ),
        "score_recomputed_by_this_script": False,
    }


def latex_escape(value: Any) -> str:
    text = str(value)
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return "".join(replacements.get(char, char) for char in text)


def format_percent(value: float | None, digits: int = 2) -> str:
    return "--" if value is None else f"{100.0 * value:.{digits}f}\\%"


def make_scope_table_tex(rows: Sequence[Mapping[str, Any]]) -> str:
    body: list[str] = []
    for row in rows:
        coverage = (
            f"{row['weights_covered']}/{row['weight_denominator']} "
            f"({format_percent(float(row['weight_proportion']))})"
        )
        checks = str(row["exact_validation_count"])
        pass_fail = f"{row['exact_pass_count']}/{row['exact_failure_count']}"
        max_n = (
            "--"
            if row["maximal_verified_n"] is None
            else str(row["maximal_verified_n"])
        )
        body.append(
            " & ".join(
                [
                    latex_escape(row["scope_group"]),
                    latex_escape(row["evidence_role"]),
                    coverage,
                    latex_escape(row["symbolic_certificate_status"]),
                    checks,
                    pass_fail,
                    format_percent(row["failure_rate"]),
                    max_n,
                ]
            )
            + r" \\"
        )
    lines = [
        r"\begin{table}[t]",
        r"\centering",
        r"\small",
        r"\caption{Scope, symbolic status, and deterministic exact validation.}",
        r"\label{tab:reciprocal-scope}",
        r"\begin{tabular}{p{2.65cm} p{1.75cm} r p{3.35cm} r r r r}",
        r"\toprule",
        r"Evidence set & Role & Weights & Symbolic status & Checks & Pass/fail & Failure & Max.\ $n$ \\",
        r"\midrule",
        *body,
        r"\bottomrule",
        r"\end{tabular}",
        r"\parbox{0.98\linewidth}{\footnotesize \textit{Notes.} "
        r"``Checks'' are exact numerator congruence checks, not theorem proofs; "
        r"pass/fail lists exact passes followed by exact failures. "
        r"Every evaluated family or control weight was independently evaluated "
        r"with exact rational arithmetic for \(n=0,\ldots,40\), so Max.\ \(n\) "
        r"is the largest exactly evaluated index. Reciprocal-affine and control "
        r"checks use \(p=n+1\) prime with \(p>6\), namely "
        r"\(n\in\{6,10,12,16,18,22,28,30,36,40\}\); the published baseline "
        r"uses \(p>8\), omitting \(n=6\). A verified term-ratio normalization is "
        r"non-theorem-bearing unless explicitly identified as a theorem certificate.}",
        r"\end{table}",
        "",
    ]
    return "\n".join(lines)


def make_formalization_table_tex(
    declarations: Sequence[Mapping[str, Any]],
    standard_axioms: Sequence[str],
    outside_scope_placeholders: int,
    audit_gate: bool,
) -> str:
    body: list[str] = []
    for declaration in declarations:
        dynamic = require_mapping(
            declaration["dynamic_axiom_report"],
            f"{declaration['full_name']}.dynamic_axiom_report",
        )
        axiom_text = (
            f"{dynamic['standard_axiom_count']} standard only"
            if declaration["audit_pass"]
            else declaration["axiom_status"]
        )
        body.append(
            " & ".join(
                [
                    r"\texttt{" + latex_escape(declaration["full_name"]) + "}",
                    latex_escape(declaration["kind"]),
                    str(declaration["placeholder_total_in_local_closure"]),
                    latex_escape(axiom_text),
                    str(declaration["dynamic_custom_or_unrecognized_axiom_count"]),
                    str(declaration["unsafe_declaration_count_in_local_closure"]),
                    "pass" if declaration["audit_pass"] else "fail",
                ]
            )
            + r" \\"
        )
    gate_text = "passed" if audit_gate else "failed"
    allowlist = ", ".join(standard_axioms) if standard_axioms else "none recorded"
    lines = [
        r"\begin{table}[t]",
        r"\centering",
        r"\scriptsize",
        r"\caption{Declaration-level Lean placeholder and axiom audit.}",
        r"\label{tab:formalization-audit}",
        r"\begin{tabular}{p{6.7cm} l r p{2.2cm} r r l}",
        r"\toprule",
        r"Named declaration & Kind & Placeholders & Dynamic axioms & Custom & Unsafe & Audit \\",
        r"\midrule",
        *body,
        r"\bottomrule",
        r"\end{tabular}",
        r"\parbox{0.98\linewidth}{\footnotesize \textit{Notes.} "
        + latex_escape(
            f"The every-named-declaration audit gate {gate_text}. "
            f"The standard-axiom allowlist is: {allowlist}. "
            f"The audited union closure contains no accepted placeholders; "
            f"{outside_scope_placeholders} placeholder token(s) occur in a separate "
            "raw FormalConjectures source outside the assessed target import closure. "
            "The audit applies only to the checksummed declarations and does not "
            "turn finite numerical validation into a formal theorem."
        )
        + "}",
        r"\end{table}",
        "",
    ]
    return "\n".join(lines)


def generate_scope_heatmap(
    path: Path,
    a_values: Sequence[int],
    b_values: Sequence[int],
    cell_status: Mapping[tuple[int, int], str],
) -> dict[str, Any]:
    cache_dir = Path(tempfile.gettempdir()) / "a357513_task03_matplotlib_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("MPLCONFIGDIR", str(cache_dir))
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.colors import BoundaryNorm, ListedColormap
        from matplotlib.patches import Patch
    except Exception as exc:
        raise EvidenceError(f"Matplotlib is required for the scope figure: {exc}") from exc

    order = ["certified", "verified-only", "failed", "excluded"]
    codes = {status: index for index, status in enumerate(order)}
    symbols = {
        "certified": "C",
        "verified-only": "V",
        "failed": "F",
        "excluded": "X",
    }
    colors = ["#2A9D8F", "#457B9D", "#E76F51", "#C7C7C7"]
    matrix: list[list[int]] = []
    missing: list[tuple[int, int]] = []
    for a in a_values:
        row: list[int] = []
        for b in b_values:
            status = cell_status.get((a, b))
            if status not in codes:
                missing.append((a, b))
                row.append(-1)
            else:
                row.append(codes[status])
        matrix.append(row)
    if missing:
        raise EvidenceError(f"Scope heatmap has missing or invalid cells: {missing}")

    cmap = ListedColormap(colors)
    norm = BoundaryNorm([-0.5, 0.5, 1.5, 2.5, 3.5], cmap.N)
    fig, ax = plt.subplots(figsize=(7.4, 4.8))
    ax.imshow(matrix, cmap=cmap, norm=norm, aspect="equal", interpolation="nearest")
    ax.set_xticks(range(len(b_values)), labels=[str(value) for value in b_values])
    ax.set_yticks(range(len(a_values)), labels=[str(value) for value in a_values])
    ax.set_xlabel("Affine shift b")
    ax.set_ylabel("Affine slope a")
    ax.set_title("Reciprocal-affine scope: exact and symbolic status")
    ax.set_xticks([value - 0.5 for value in range(1, len(b_values))], minor=True)
    ax.set_yticks([value - 0.5 for value in range(1, len(a_values))], minor=True)
    ax.grid(which="minor", color="white", linewidth=1.2)
    ax.tick_params(which="minor", bottom=False, left=False)
    for row_index, a in enumerate(a_values):
        for column_index, b in enumerate(b_values):
            status = cell_status[(a, b)]
            text_color = "white" if status in {"certified", "verified-only", "failed"} else "#333333"
            ax.text(
                column_index,
                row_index,
                symbols[status],
                ha="center",
                va="center",
                color=text_color,
                fontsize=10,
                fontweight="bold",
            )
    legend = [
        Patch(facecolor=colors[codes[status]], label=status.replace("-", " ").title())
        for status in order
    ]
    ax.legend(
        handles=legend,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.14),
        ncol=4,
        frameon=False,
    )
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(
        path,
        dpi=220,
        bbox_inches="tight",
        metadata={"Software": "task_03_remediation_analysis.py"},
    )
    plt.close(fig)
    if path.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
        raise EvidenceError("Generated heatmap is not a valid PNG")
    return {
        "matplotlib_version": matplotlib.__version__,
        "shape": [len(a_values), len(b_values)],
        "cell_count": len(a_values) * len(b_values),
        "missing_cell_count": 0,
        "status_counts": dict(Counter(cell_status.values())),
    }


def main() -> int:
    started_at = utc_now()
    script_path = Path(__file__).resolve()
    task_dir, project_root, task_01_dir, task_02_dir = resolve_task_paths(script_path)
    output_dir = task_dir / "artifacts" / "task_03"
    output_dir.mkdir(parents=True, exist_ok=True)
    reconciliation = Reconciliation()
    safe_print("task_03: resolving and validating upstream manifests")

    task_01_results_path = task_01_dir / "results.json"
    task_02_results_path = task_02_dir / "results.json"
    task_01_results_raw = load_json(task_01_results_path, "task_01 results")
    task_02_results_raw = load_json(task_02_results_path, "task_02 results")
    task_01_results_schema = inspect_json_schema(task_01_results_raw)
    task_02_results_schema = inspect_json_schema(task_02_results_raw)
    task_01_results = require_mapping(task_01_results_raw, "task_01 results")
    task_02_results = require_mapping(task_02_results_raw, "task_02 results")

    task_01_artifacts, task_01_verified = validate_result_manifest(
        task_01_dir, task_01_results, "task_01", reconciliation
    )
    task_02_artifacts, task_02_verified = validate_result_manifest(
        task_02_dir, task_02_results, "task_02", reconciliation
    )
    require_keys(
        task_01_artifacts,
        {
            "artifact_manifest",
            "artifact_positioning",
            "baseline_reproduction",
            "lean_audit_json",
            "lean_audit_text",
        },
        "task_01 artifact manifest",
    )
    require_keys(
        task_02_artifacts,
        {
            "control_comparison",
            "counterexamples",
            "family_evaluations",
            "scope_summary",
            "symbolic_certificates",
        },
        "task_02 artifact manifest",
    )

    safe_print("task_03: inspecting JSON and CSV schemas")
    manifest_raw = load_json(task_01_artifacts["artifact_manifest"], "artifact manifest")
    baseline_raw = load_json(
        task_01_artifacts["baseline_reproduction"], "baseline reproduction"
    )
    lean_raw = load_json(task_01_artifacts["lean_audit_json"], "Lean audit")
    artifact_positioning_text = load_text(
        task_01_artifacts["artifact_positioning"], "artifact positioning"
    )
    lean_audit_text = load_text(task_01_artifacts["lean_audit_text"], "Lean audit text")
    scope_raw = load_json(task_02_artifacts["scope_summary"], "scope summary")
    certificates_raw = load_json(
        task_02_artifacts["symbolic_certificates"], "symbolic certificates"
    )
    counterexamples_raw = load_json(
        task_02_artifacts["counterexamples"], "counterexamples"
    )

    json_schemas = {
        "task_01_results": task_01_results_schema,
        "task_02_results": task_02_results_schema,
        "artifact_manifest": inspect_json_schema(manifest_raw),
        "baseline_reproduction": inspect_json_schema(baseline_raw),
        "lean_audit": inspect_json_schema(lean_raw),
        "scope_summary": inspect_json_schema(scope_raw),
        "symbolic_certificates": inspect_json_schema(certificates_raw),
        "counterexamples": inspect_json_schema(counterexamples_raw),
    }
    manifest = require_mapping(manifest_raw, "artifact manifest")
    baseline = require_mapping(baseline_raw, "baseline reproduction")
    lean = require_mapping(lean_raw, "Lean audit")
    scope = require_mapping(scope_raw, "scope summary")
    certificates = require_mapping(certificates_raw, "symbolic certificates")
    counterexamples = require_mapping(counterexamples_raw, "counterexamples")

    require_keys(
        manifest,
        {"artifacts", "counts", "generated_outputs", "schema_version"},
        "artifact manifest",
    )
    require_keys(
        baseline,
        {
            "computed_values",
            "counts",
            "mismatches",
            "ranges",
            "status",
            "success_criteria",
        },
        "baseline reproduction",
    )
    require_keys(
        lean,
        {
            "artifact_is_assumption_audited_within_stated_scope",
            "axiom_summary",
            "counts",
            "declarations",
            "dynamic_audit",
            "outcome",
            "positioning_text",
        },
        "Lean audit",
    )
    require_keys(
        scope,
        {
            "baseline_reproduction",
            "category_summaries",
            "claim_gate",
            "grid",
            "maximal_certified_subfamily",
            "n_range",
            "negative_controls",
            "positioning_decision",
        },
        "scope summary",
    )
    require_keys(
        certificates,
        {
            "certificate_gate",
            "positive_shift_negative_certificate",
            "summand_term_ratio_certificates",
            "universal_positive_affine_certificate",
            "zero_shift_positive_certificate",
        },
        "symbolic certificates",
    )
    require_keys(
        counterexamples,
        {
            "counts",
            "published_baseline_failures",
            "quadratic_denominator_controls",
            "reciprocal_affine",
            "repeated_pole_controls",
        },
        "counterexamples",
    )

    control_columns, control_rows = read_csv_records(
        task_02_artifacts["control_comparison"], "control comparison"
    )
    family_columns, family_rows = read_csv_records(
        task_02_artifacts["family_evaluations"], "family evaluations"
    )
    require_columns(
        control_columns,
        {
            "category",
            "family_role",
            "weight_id",
            "expression",
            "a",
            "b",
            "value_count",
            "eligible_check_count",
            "exact_pass_count",
            "exact_failure_count",
            "zero_exact_check_failures",
            "first_failure_n",
            "first_failure_prime",
            "first_failure_numerator_mod_p4",
            "term_ratio_identity_verified",
            "theorem_bearing_certificate",
            "theorem_certificate_status",
        },
        "control comparison",
    )
    require_columns(
        family_columns,
        {
            "category",
            "family_role",
            "weight_id",
            "expression",
            "a",
            "b",
            "n",
            "independent_evaluator_match",
            "exact_check_eligible",
            "exact_check_pass",
            "prime",
            "numerator_mod_p4",
            "theorem_certificate_status",
            "task01_exact_reference_available",
            "task01_exact_reference_match",
            "published_sequence_reference_available",
            "published_sequence_reference_match",
        },
        "family evaluations",
    )
    csv_schemas = {
        "control_comparison": {
            "columns": control_columns,
            "row_count": len(control_rows),
            "metric_family_columns": discover_metric_families(control_columns),
        },
        "family_evaluations": {
            "columns": family_columns,
            "row_count": len(family_rows),
            "metric_family_columns": discover_metric_families(family_columns),
        },
    }

    safe_print("task_03: reconciling baseline and exact family totals")
    weight_metrics, category_metrics = summarize_evaluation_rows(
        family_rows, reconciliation
    )
    controls = reconcile_control_table(control_rows, weight_metrics, reconciliation)

    task_02_key_metrics = require_mapping(
        task_02_results["key_metrics"], "task_02.key_metrics"
    )
    require_keys(
        task_02_key_metrics,
        {
            "admissible_affine_weights",
            "affine_eligible_checks",
            "affine_exact_failures",
            "affine_exact_values",
            "affine_weights_with_failure",
            "affine_weights_zero_failures",
            "broader_theorem_eligible",
            "quadratic_control_weights",
            "repeated_pole_control_weights",
            "total_evaluation_rows",
            "universal_positive_certificate",
        },
        "task_02.key_metrics",
    )
    reconciliation.equal(
        "family_evaluations.total_rows",
        len(family_rows),
        task_02_key_metrics["total_evaluation_rows"],
    )
    scope_categories = require_mapping(
        scope["category_summaries"], "scope.category_summaries"
    )
    reconciliation.equal(
        "scope.category_set", sorted(category_metrics), sorted(scope_categories)
    )
    summary_fields = (
        "weight_count",
        "value_count",
        "eligible_check_count",
        "exact_pass_count",
        "exact_failure_count",
        "weights_with_zero_exact_check_failures",
        "zero_failure_weight_ids",
    )
    for category, observed in category_metrics.items():
        expected = require_mapping(
            scope_categories[category], f"scope.category_summaries.{category}"
        )
        require_keys(expected, summary_fields, f"scope.category_summaries.{category}")
        for field in summary_fields:
            reconciliation.equal(
                f"scope.category_summaries.{category}.{field}",
                observed[field],
                expected[field],
            )

    affine = category_metrics["reciprocal_affine"]
    repeated = category_metrics["repeated_pole_control"]
    quadratic = category_metrics["quadratic_denominator_control"]
    published = category_metrics["published_baseline"]
    reconciliation.equal(
        "task_02.affine_weights",
        affine["weight_count"],
        task_02_key_metrics["admissible_affine_weights"],
    )
    reconciliation.equal(
        "task_02.affine_values",
        affine["value_count"],
        task_02_key_metrics["affine_exact_values"],
    )
    reconciliation.equal(
        "task_02.affine_checks",
        affine["eligible_check_count"],
        task_02_key_metrics["affine_eligible_checks"],
    )
    reconciliation.equal(
        "task_02.affine_failures",
        affine["exact_failure_count"],
        task_02_key_metrics["affine_exact_failures"],
    )
    reconciliation.equal(
        "task_02.affine_zero_failure_weights",
        affine["weights_with_zero_exact_check_failures"],
        task_02_key_metrics["affine_weights_zero_failures"],
    )
    reconciliation.equal(
        "task_02.affine_weights_with_failure",
        affine["weight_count"]
        - affine["weights_with_zero_exact_check_failures"],
        task_02_key_metrics["affine_weights_with_failure"],
    )
    reconciliation.equal(
        "task_02.repeated_control_weights",
        repeated["weight_count"],
        task_02_key_metrics["repeated_pole_control_weights"],
    )
    reconciliation.equal(
        "task_02.quadratic_control_weights",
        quadratic["weight_count"],
        task_02_key_metrics["quadratic_control_weights"],
    )

    scope_n_range = require_list(scope["n_range"], "scope.n_range")
    reconciliation.equal(
        "family_evaluations.n_range",
        [min(item["n_min"] for item in weight_metrics.values()),
         max(item["n_max"] for item in weight_metrics.values())],
        scope_n_range,
    )

    baseline_counts = require_mapping(baseline["counts"], "baseline.counts")
    baseline_ranges = require_mapping(baseline["ranges"], "baseline.ranges")
    baseline_mismatches = require_mapping(baseline["mismatches"], "baseline.mismatches")
    computed_values = require_list(
        baseline["computed_values"], "baseline.computed_values"
    )
    require_keys(
        baseline_counts,
        {
            "checked_n_values",
            "source_field_comparisons",
            "source_field_mismatches",
        },
        "baseline.counts",
    )
    require_keys(baseline_ranges, {"recomputed"}, "baseline.ranges")
    recomputed_range = require_mapping(
        baseline_ranges["recomputed"], "baseline.ranges.recomputed"
    )
    require_keys(
        recomputed_range, {"count", "n_min", "n_max"}, "baseline.ranges.recomputed"
    )
    reconciliation.equal("baseline.status", baseline["status"], "success")
    reconciliation.equal(
        "baseline.checked_value_count",
        len(computed_values),
        baseline_counts["checked_n_values"],
    )
    reconciliation.equal(
        "baseline.range_count", len(computed_values), recomputed_range["count"]
    )
    reconciliation.equal(
        "baseline.contiguous_indices",
        [item["n"] for item in computed_values],
        list(range(recomputed_range["n_min"], recomputed_range["n_max"] + 1)),
    )
    reconciliation.true(
        "baseline.all_computed_values_match",
        all(item.get("match") is True for item in computed_values),
    )
    mismatch_count = sum(
        len(value) for value in baseline_mismatches.values() if isinstance(value, list)
    )
    reconciliation.equal("baseline.mismatch_count", mismatch_count, 0)
    task_01_key_metrics = require_mapping(
        task_01_results["key_metrics"], "task_01.key_metrics"
    )
    require_keys(
        task_01_key_metrics,
        {
            "checked_values",
            "exact_mismatches",
            "published_values_checked",
            "published_values_matched",
        },
        "task_01.key_metrics",
    )
    reconciliation.equal(
        "task_01.checked_values",
        len(computed_values),
        task_01_key_metrics["checked_values"],
    )
    reconciliation.equal(
        "task_01.exact_mismatches",
        mismatch_count,
        task_01_key_metrics["exact_mismatches"],
    )
    reconciliation.equal(
        "task_01.published_values_match",
        task_01_key_metrics["published_values_checked"],
        task_01_key_metrics["published_values_matched"],
    )

    task01_reference_matches = sum(
        1
        for row in family_rows
        if row["category"] == "published_baseline"
        and parse_bool(
            row["task01_exact_reference_available"],
            "published_baseline.task01_exact_reference_available",
        )
        and parse_bool(
            row["task01_exact_reference_match"],
            "published_baseline.task01_exact_reference_match",
        )
    )
    published_reference_matches = sum(
        1
        for row in family_rows
        if row["category"] == "published_baseline"
        and parse_bool(
            row["published_sequence_reference_available"],
            "published_baseline.published_sequence_reference_available",
        )
        and parse_bool(
            row["published_sequence_reference_match"],
            "published_baseline.published_sequence_reference_match",
        )
    )
    scope_baseline = require_mapping(
        scope["baseline_reproduction"], "scope.baseline_reproduction"
    )
    require_keys(
        scope_baseline,
        {
            "exactly_recovered",
            "published_sequence_comparisons",
            "published_sequence_matches",
            "task01_exact_comparisons",
            "task01_exact_matches",
        },
        "scope.baseline_reproduction",
    )
    reconciliation.equal(
        "scope.baseline.task01_matches",
        task01_reference_matches,
        scope_baseline["task01_exact_matches"],
    )
    reconciliation.equal(
        "scope.baseline.task01_comparisons",
        published["value_count"],
        scope_baseline["task01_exact_comparisons"],
    )
    reconciliation.equal(
        "scope.baseline.published_matches",
        published_reference_matches,
        scope_baseline["published_sequence_matches"],
    )
    reconciliation.equal(
        "scope.baseline.exactly_recovered",
        scope_baseline["exactly_recovered"],
        True,
    )

    safe_print("task_03: reconciling counterexamples and symbolic certificates")
    counterexample_lists = {
        "published_baseline": require_list(
            counterexamples["published_baseline_failures"],
            "counterexamples.published_baseline_failures",
        ),
        "reciprocal_affine": require_list(
            counterexamples["reciprocal_affine"],
            "counterexamples.reciprocal_affine",
        ),
        "repeated_pole_control": require_list(
            counterexamples["repeated_pole_controls"],
            "counterexamples.repeated_pole_controls",
        ),
        "quadratic_denominator_control": require_list(
            counterexamples["quadratic_denominator_controls"],
            "counterexamples.quadratic_denominator_controls",
        ),
    }
    for category, examples in counterexample_lists.items():
        expected_failure_weights = (
            category_metrics[category]["weight_count"]
            - category_metrics[category]["weights_with_zero_exact_check_failures"]
        )
        reconciliation.equal(
            f"counterexamples.{category}.count",
            len(examples),
            expected_failure_weights,
        )
        example_by_weight = {item["weight_id"]: item for item in examples}
        reconciliation.equal(
            f"counterexamples.{category}.unique_weights",
            len(example_by_weight),
            len(examples),
        )
        for key, metrics in weight_metrics.items():
            if key[0] != category or metrics["first_failure_n"] is None:
                continue
            example = example_by_weight.get(metrics["weight_id"])
            if not isinstance(example, dict):
                raise EvidenceError(
                    f"Missing first counterexample for {metrics['weight_id']}"
                )
            require_keys(
                example,
                {"n", "prime", "numerator_mod_p4", "weight_id"},
                f"counterexample.{metrics['weight_id']}",
            )
            reconciliation.equal(
                f"counterexample.{metrics['weight_id']}.n",
                example["n"],
                metrics["first_failure_n"],
            )
            reconciliation.equal(
                f"counterexample.{metrics['weight_id']}.prime",
                example["prime"],
                metrics["first_failure_prime"],
            )
            reconciliation.equal(
                f"counterexample.{metrics['weight_id']}.numerator_mod_p4",
                int(example["numerator_mod_p4"]),
                metrics["first_failure_numerator_mod_p4"],
            )

    certificate_gate = require_mapping(
        certificates["certificate_gate"], "certificates.certificate_gate"
    )
    scope_claim_gate = require_mapping(scope["claim_gate"], "scope.claim_gate")
    require_keys(
        certificate_gate,
        {
            "at_least_20_non_equivalent_affine_weights_zero_failures",
            "broader_theorem_eligible",
            "parameter_universal_positive_identity_reduces_to_zero",
        },
        "certificates.certificate_gate",
    )
    require_keys(
        scope_claim_gate,
        {
            "affine_weights_required",
            "affine_weights_with_zero_exact_failures",
            "broader_theorem_eligible",
            "finite_checks_labeled_as_proof",
            "parameter_universal_symbolic_identity",
            "twenty_weight_finite_gate",
        },
        "scope.claim_gate",
    )
    required_affine_weights = int(scope_claim_gate["affine_weights_required"])
    computed_twenty_weight_gate = (
        affine["weights_with_zero_exact_check_failures"] >= required_affine_weights
    )
    universal_positive_identity = parse_bool(
        certificate_gate["parameter_universal_positive_identity_reduces_to_zero"],
        "certificates.certificate_gate.parameter_universal_positive_identity_reduces_to_zero",
    )
    broad_theorem_gate = bool(
        universal_positive_identity and computed_twenty_weight_gate
    )
    reconciliation.equal(
        "claim_gate.twenty_weight_finite_gate",
        computed_twenty_weight_gate,
        scope_claim_gate["twenty_weight_finite_gate"],
    )
    reconciliation.equal(
        "claim_gate.certificate_twenty_weight_gate",
        computed_twenty_weight_gate,
        certificate_gate[
            "at_least_20_non_equivalent_affine_weights_zero_failures"
        ],
    )
    reconciliation.equal(
        "claim_gate.universal_identity",
        universal_positive_identity,
        scope_claim_gate["parameter_universal_symbolic_identity"],
    )
    reconciliation.equal(
        "claim_gate.broad_theorem_eligible.scope",
        broad_theorem_gate,
        scope_claim_gate["broader_theorem_eligible"],
    )
    reconciliation.equal(
        "claim_gate.broad_theorem_eligible.certificates",
        broad_theorem_gate,
        certificate_gate["broader_theorem_eligible"],
    )
    reconciliation.equal(
        "claim_gate.broad_theorem_eligible.results",
        broad_theorem_gate,
        task_02_key_metrics["broader_theorem_eligible"],
    )
    reconciliation.equal(
        "claim_gate.universal_positive_certificate.results",
        universal_positive_identity,
        task_02_key_metrics["universal_positive_certificate"],
    )
    reconciliation.equal(
        "claim_gate.finite_checks_not_labeled_proof",
        scope_claim_gate["finite_checks_labeled_as_proof"],
        False,
    )

    positive_negative_certificate = require_mapping(
        certificates["positive_shift_negative_certificate"],
        "certificates.positive_shift_negative_certificate",
    )
    zero_shift_certificate = require_mapping(
        certificates["zero_shift_positive_certificate"],
        "certificates.zero_shift_positive_certificate",
    )
    universal_positive_certificate = require_mapping(
        certificates["universal_positive_affine_certificate"],
        "certificates.universal_positive_affine_certificate",
    )
    require_keys(
        positive_negative_certificate,
        {
            "all_positive_shift_finite_checks_fail",
            "all_witnesses_verified",
            "expected_witness_count",
            "theorem_bearing_negative_certificate",
            "witness_count",
        },
        "certificates.positive_shift_negative_certificate",
    )
    require_keys(
        zero_shift_certificate,
        {
            "coefficientwise_zero_residual",
            "finite_exact_checks",
            "finite_exact_failures",
            "theorem_bearing",
        },
        "certificates.zero_shift_positive_certificate",
    )
    require_keys(
        universal_positive_certificate,
        {
            "cleared_symbolic_identity_zero",
            "parameter_universal_theorem_identity",
            "status",
        },
        "certificates.universal_positive_affine_certificate",
    )

    affine_keys = sorted(
        key for key in controls if key[0] == "reciprocal_affine"
    )
    zero_shift_keys = [key for key in affine_keys if controls[key]["b"] == 0]
    positive_shift_keys = [key for key in affine_keys if controls[key]["b"] > 0]
    zero_shift_group = aggregate_weight_group(zero_shift_keys, controls)
    positive_shift_group = aggregate_weight_group(positive_shift_keys, controls)
    reconciliation.equal(
        "zero_shift_certificate.exact_checks",
        zero_shift_group["exact_validation_count"],
        zero_shift_certificate["finite_exact_checks"],
    )
    reconciliation.equal(
        "zero_shift_certificate.exact_failures",
        zero_shift_group["exact_failure_count"],
        zero_shift_certificate["finite_exact_failures"],
    )
    reconciliation.equal(
        "positive_shift_certificate.witness_count",
        positive_shift_group["exact_failure_count"],
        positive_negative_certificate["witness_count"],
    )
    reconciliation.equal(
        "positive_shift_certificate.expected_witness_count",
        positive_negative_certificate["witness_count"],
        positive_negative_certificate["expected_witness_count"],
    )
    reconciliation.true(
        "positive_shift_certificate.all_witnesses_verified",
        positive_negative_certificate["all_witnesses_verified"] is True,
    )
    reconciliation.true(
        "positive_shift_certificate.all_finite_checks_fail",
        positive_shift_group["exact_pass_count"] == 0
        and positive_negative_certificate["all_positive_shift_finite_checks_fail"]
        is True,
    )
    reconciliation.equal(
        "universal_positive_certificate.identity",
        universal_positive_certificate["parameter_universal_theorem_identity"],
        universal_positive_identity,
    )

    safe_print("task_03: building complete a-by-b scope matrix")
    grid = require_mapping(scope["grid"], "scope.grid")
    require_keys(
        grid,
        {
            "a_values",
            "admissible_pair_count",
            "admissible_pairs",
            "b_values",
            "candidate_pair_count",
            "integer_pole_exclusion_count",
            "integer_pole_exclusions",
            "noncoprime_exclusion_count",
            "noncoprime_exclusions",
        },
        "scope.grid",
    )
    a_values = [int(value) for value in require_list(grid["a_values"], "grid.a_values")]
    b_values = [int(value) for value in require_list(grid["b_values"], "grid.b_values")]
    candidate_pairs = {(a, b) for a in a_values for b in b_values}
    admissible_pairs = {
        (int(item["a"]), int(item["b"]))
        for item in require_list(grid["admissible_pairs"], "grid.admissible_pairs")
    }
    noncoprime_exclusions = {
        (int(item["a"]), int(item["b"]))
        for item in require_list(
            grid["noncoprime_exclusions"], "grid.noncoprime_exclusions"
        )
    }
    pole_exclusions = {
        (int(item["a"]), int(item["b"]))
        for item in require_list(
            grid["integer_pole_exclusions"], "grid.integer_pole_exclusions"
        )
    }
    excluded_pairs = noncoprime_exclusions | pole_exclusions
    actual_affine_pairs = {
        (int(controls[key]["a"]), int(controls[key]["b"])) for key in affine_keys
    }
    reconciliation.equal(
        "grid.candidate_pair_count",
        len(candidate_pairs),
        grid["candidate_pair_count"],
    )
    reconciliation.equal(
        "grid.admissible_pair_count",
        len(admissible_pairs),
        grid["admissible_pair_count"],
    )
    reconciliation.equal(
        "grid.noncoprime_exclusion_count",
        len(noncoprime_exclusions),
        grid["noncoprime_exclusion_count"],
    )
    reconciliation.equal(
        "grid.pole_exclusion_count",
        len(pole_exclusions),
        grid["integer_pole_exclusion_count"],
    )
    reconciliation.equal(
        "grid.actual_affine_pairs", sorted(actual_affine_pairs), sorted(admissible_pairs)
    )
    reconciliation.equal(
        "grid.complete_partition",
        sorted(admissible_pairs | excluded_pairs),
        sorted(candidate_pairs),
    )
    reconciliation.equal(
        "grid.disjoint_partition",
        sorted(admissible_pairs & excluded_pairs),
        [],
    )

    affine_control_by_pair = {
        (int(controls[key]["a"]), int(controls[key]["b"])): controls[key]
        for key in affine_keys
    }
    cell_status: dict[tuple[int, int], str] = {}
    for pair in sorted(candidate_pairs):
        if pair in excluded_pairs:
            status = "excluded"
        else:
            item = affine_control_by_pair[pair]
            if item["theorem_bearing_certificate"]:
                status = "certified"
            elif item["exact_failure_count"] > 0:
                status = "failed"
            elif item["zero_exact_check_failures"]:
                status = "verified-only"
            else:
                raise EvidenceError(f"Cannot classify scope cell {pair}")
        cell_status[pair] = status
    reconciliation.equal(
        "grid.heatmap_cell_count", len(cell_status), len(candidate_pairs)
    )
    reconciliation.equal(
        "grid.heatmap_missing_cells",
        sorted(candidate_pairs - set(cell_status)),
        [],
    )
    heatmap_counts = Counter(cell_status.values())

    maximal_subfamily = require_mapping(
        scope["maximal_certified_subfamily"], "scope.maximal_certified_subfamily"
    )
    require_keys(
        maximal_subfamily,
        {"description", "grid_member_count", "grid_members", "symbolic_status"},
        "scope.maximal_certified_subfamily",
    )
    certified_pair_count = heatmap_counts.get("certified", 0)
    reconciliation.equal(
        "maximal_subfamily.certified_pair_count",
        certified_pair_count,
        maximal_subfamily["grid_member_count"],
    )
    reconciliation.equal(
        "maximal_subfamily.grid_member_list_count",
        len(maximal_subfamily["grid_members"]),
        maximal_subfamily["grid_member_count"],
    )

    safe_print("task_03: applying declaration-level Lean audit gate")
    lean_counts = require_mapping(lean["counts"], "lean.counts")
    lean_dynamic = require_mapping(lean["dynamic_audit"], "lean.dynamic_audit")
    lean_axiom_summary = require_mapping(lean["axiom_summary"], "lean.axiom_summary")
    lean_declarations_raw = require_list(lean["declarations"], "lean.declarations")
    require_keys(
        lean_counts,
        {
            "custom_axiom_declarations_in_union_closure",
            "declarations_with_dynamic_axiom_report",
            "dynamic_custom_or_unrecognized_axioms",
            "manuscript_named_declarations",
            "placeholder_tokens_in_union_closure",
            "raw_formalconjectures_placeholder_tokens_outside_target_closure",
            "unresolved_manuscript_declarations",
            "unsafe_declarations_in_union_closure",
        },
        "lean.counts",
    )
    require_keys(lean_dynamic, {"attempted", "complete"}, "lean.dynamic_audit")
    require_keys(
        lean_axiom_summary,
        {
            "custom_or_unrecognized_axioms_observed",
            "standard_axioms_allowlist",
            "standard_axioms_observed",
        },
        "lean.axiom_summary",
    )
    lean_declarations: list[dict[str, Any]] = []
    for index, raw in enumerate(lean_declarations_raw):
        declaration = require_mapping(raw, f"lean.declarations[{index}]")
        require_keys(
            declaration,
            {
                "axiom_status",
                "custom_axiom_declaration_count_in_local_closure",
                "dynamic_axiom_report",
                "dynamic_custom_or_unrecognized_axiom_count",
                "full_name",
                "kind",
                "no_sorry_status",
                "placeholder_total_in_local_closure",
                "unsafe_declaration_count_in_local_closure",
            },
            f"lean.declarations[{index}]",
        )
        dynamic_report = require_mapping(
            declaration["dynamic_axiom_report"],
            f"{declaration['full_name']}.dynamic_axiom_report",
        )
        require_keys(
            dynamic_report,
            {
                "custom_or_unrecognized_axiom_count",
                "reported_axiom_count",
                "sorry_axiom_present",
                "standard_axiom_count",
                "status",
            },
            f"{declaration['full_name']}.dynamic_axiom_report",
        )
        declaration_pass = bool(
            declaration["no_sorry_status"] == "pass"
            and declaration["placeholder_total_in_local_closure"] == 0
            and declaration["custom_axiom_declaration_count_in_local_closure"] == 0
            and declaration["unsafe_declaration_count_in_local_closure"] == 0
            and declaration["axiom_status"] == "pass_standard_axioms_only"
            and declaration["dynamic_custom_or_unrecognized_axiom_count"] == 0
            and dynamic_report["custom_or_unrecognized_axiom_count"] == 0
            and dynamic_report["sorry_axiom_present"] is False
            and dynamic_report["status"] == "reported"
        )
        lean_declarations.append({**declaration, "audit_pass": declaration_pass})

    named_declaration_count = len(lean_declarations)
    named_declaration_pass_count = sum(
        declaration["audit_pass"] for declaration in lean_declarations
    )
    lean_audit_gate = bool(
        named_declaration_count > 0
        and named_declaration_pass_count == named_declaration_count
        and lean_dynamic["complete"] is True
        and lean_counts["unresolved_manuscript_declarations"] == 0
    )
    reconciliation.equal(
        "lean.named_declaration_count",
        named_declaration_count,
        lean_counts["manuscript_named_declarations"],
    )
    reconciliation.equal(
        "lean.dynamic_report_count",
        named_declaration_count,
        lean_counts["declarations_with_dynamic_axiom_report"],
    )
    reconciliation.equal(
        "lean.placeholder_count",
        sum(
            declaration["placeholder_total_in_local_closure"]
            for declaration in lean_declarations
        ),
        lean_counts["placeholder_tokens_in_union_closure"],
    )
    reconciliation.equal(
        "lean.audit_gate_matches_upstream",
        lean_audit_gate,
        lean["artifact_is_assumption_audited_within_stated_scope"],
    )
    expected_lean_outcome = (
        "audited_within_stated_scope"
        if lean_audit_gate
        else "unaudited_compilation_record"
    )
    reconciliation.equal("lean.outcome", lean["outcome"], expected_lean_outcome)
    reconciliation.true(
        "lean.supporting_texts_nonempty",
        bool(artifact_positioning_text.strip()) and bool(lean_audit_text.strip()),
    )

    if lean_audit_gate:
        artifact_positioning = "audited_within_stated_scope"
        artifact_language = (
            "Audited within the stated scope: every manuscript-named declaration "
            "passed the local placeholder, unsafe-declaration, and dynamic axiom "
            "checks; only the recorded standard Lean axioms were observed. This "
            "does not formalize claims outside the checksummed target."
        )
    else:
        artifact_positioning = "demoted_compilation_record"
        artifact_language = (
            "Compilation record only: at least one manuscript-named declaration "
            "did not pass the complete placeholder/axiom audit. Do not describe "
            "the artifact as audited or as formal verification of the full paper."
        )

    safe_print("task_03: loading the authoritative local self-review gate")
    review_path, review, review_discovery = discover_review(project_root)
    review_schema = inspect_json_schema(review)
    review_gate = extract_review_gate(review, reconciliation)

    if broad_theorem_gate:
        claim_outcome = "broad_theorem_gate_passed"
        claim_language = (
            "The preregistered broad-theorem gate passed: the parameter-universal "
            "positive symbolic identity reduced coefficientwise to zero and at "
            f"least {required_affine_weights} non-equivalent affine weights had "
            "zero exact-check failures. The symbolic certificate, rather than "
            "finite testing alone, is the theorem-bearing evidence."
        )
        manuscript_positioning = "broad_theorem_manuscript"
        result_evidence_class = "confirmatory_symbolic_certificate"
    else:
        claim_outcome = "broad_theorem_gate_failed"
        claim_language = (
            "The preregistered broad-theorem gate failed. Report only the strongest "
            "certified subfamily descriptively: "
            f"{maximal_subfamily['description']}. The finite sweep through n=40 "
            "is exploratory validation and is not a theorem. The positive-shift "
            "obstruction is separately supported by its universal negative "
            "certificate."
        )
        manuscript_positioning = "narrow_short_note"
        result_evidence_class = "descriptive_certified_subfamily"

    scope_positioning = require_mapping(
        scope["positioning_decision"], "scope.positioning_decision"
    )
    require_keys(
        scope_positioning,
        {"outcome", "unsupported_general_claim_made"},
        "scope.positioning_decision",
    )
    reconciliation.equal(
        "claim_gate.positioning",
        manuscript_positioning,
        scope_positioning["outcome"],
    )
    reconciliation.equal(
        "claim_gate.no_unsupported_general_claim",
        scope_positioning["unsupported_general_claim_made"],
        False,
    )

    all_affine_group = aggregate_weight_group(affine_keys, controls)
    repeated_keys = sorted(
        key for key in controls if key[0] == "repeated_pole_control"
    )
    quadratic_keys = sorted(
        key for key in controls if key[0] == "quadratic_denominator_control"
    )
    published_keys = sorted(
        key for key in controls if key[0] == "published_baseline"
    )
    repeated_group = aggregate_weight_group(repeated_keys, controls)
    quadratic_group = aggregate_weight_group(quadratic_keys, controls)
    published_group = aggregate_weight_group(published_keys, controls)
    all_control_keys = repeated_keys + quadratic_keys
    all_controls_group = aggregate_weight_group(all_control_keys, controls)
    all_control_weights_fail = all(
        controls[key]["exact_failure_count"] > 0 for key in all_control_keys
    )
    reconciliation.equal(
        "negative_controls.all_weights_have_failure",
        all_control_weights_fail,
        scope["negative_controls"]["all_control_weights_have_exact_failure"],
    )

    table_rows: list[dict[str, Any]] = []

    def add_scope_row(
        *,
        scope_group: str,
        evidence_role: str,
        weight_definition: str,
        group: Mapping[str, Any],
        denominator: int,
        proportion_basis: str,
        certificate_status: str,
        theorem_bearing: bool,
        finite_label: str,
        negative_control: bool,
        result_class: str,
        interpretation: str,
    ) -> None:
        weights = int(group["weights"])
        table_rows.append(
            {
                "row_order": len(table_rows) + 1,
                "scope_group": scope_group,
                "evidence_role": evidence_role,
                "weight_definition": weight_definition,
                "weights_covered": weights,
                "weight_denominator": denominator,
                "weight_proportion": rate(weights, denominator),
                "proportion_basis": proportion_basis,
                "symbolic_certificate_status": certificate_status,
                "theorem_bearing_symbolic_certificate": theorem_bearing,
                "finite_validation_label": finite_label,
                "exact_evaluation_rows": group["value_count"],
                "exact_validation_count": group["exact_validation_count"],
                "exact_pass_count": group["exact_pass_count"],
                "exact_failure_count": group["exact_failure_count"],
                "failure_rate": group["failure_rate"],
                "maximal_verified_n": group["maximal_verified_n"],
                "maximal_passing_check_n": group["maximal_passing_check_n"],
                "first_failure_n": group["first_failure_n"],
                "negative_control": negative_control,
                "result_class": result_class,
                "interpretation": interpretation,
            }
        )

    add_scope_row(
        scope_group="Published baseline",
        evidence_role="baseline",
        weight_definition="1/k^3",
        group=published_group,
        denominator=published_group["weights"],
        proportion_basis="published baseline weights",
        certificate_status="published theorem certificate",
        theorem_bearing=True,
        finite_label="exact rational n=0..40; checks at p=n+1 prime, p>8",
        negative_control=False,
        result_class="certified",
        interpretation="Baseline reproduced; finite agreement is corroboration only.",
    )
    add_scope_row(
        scope_group="All admissible reciprocal-affine",
        evidence_role="candidate aggregate",
        weight_definition="1/(a*k+b), gcd(a,b)=1",
        group=all_affine_group,
        denominator=len(candidate_pairs),
        proportion_basis="full 6 by 7 candidate grid",
        certificate_status="no universal positive certificate",
        theorem_bearing=False,
        finite_label="exact rational n=0..40; checks at p=n+1 prime, p>6",
        negative_control=False,
        result_class="descriptive aggregate",
        interpretation="Broad positive theorem gate fails.",
    )
    add_scope_row(
        scope_group="Zero shift b=0",
        evidence_role="certified subfamily",
        weight_definition="1/(a*k), normalized grid member (1,0)",
        group=zero_shift_group,
        denominator=len(affine_keys),
        proportion_basis="admissible reciprocal-affine weights",
        certificate_status="coefficientwise-zero positive certificate",
        theorem_bearing=True,
        finite_label="exact rational n=0..40; 10 eligible checks",
        negative_control=False,
        result_class="certified",
        interpretation="Strongest positive certified subfamily; report descriptively.",
    )
    add_scope_row(
        scope_group="Positive shifts b>0",
        evidence_role="refuted candidate",
        weight_definition="1/(a*k+b), b>0",
        group=positive_shift_group,
        denominator=len(affine_keys),
        proportion_basis="admissible reciprocal-affine weights",
        certificate_status="universal negative p-adic obstruction",
        theorem_bearing=True,
        finite_label="exact rational n=0..40; every eligible check fails",
        negative_control=False,
        result_class="failed",
        interpretation="Universal negative certificate explains the finite failures.",
    )
    excluded_group = {
        "weights": len(excluded_pairs),
        "value_count": 0,
        "exact_validation_count": 0,
        "exact_pass_count": 0,
        "exact_failure_count": 0,
        "failure_rate": None,
        "maximal_verified_n": None,
        "maximal_passing_check_n": None,
        "first_failure_n": None,
    }
    add_scope_row(
        scope_group="Excluded affine grid cells",
        evidence_role="excluded",
        weight_definition="noncoprime or support-pole pairs",
        group=excluded_group,
        denominator=len(candidate_pairs),
        proportion_basis="full 6 by 7 candidate grid",
        certificate_status="not evaluated by design",
        theorem_bearing=False,
        finite_label="none",
        negative_control=False,
        result_class="excluded",
        interpretation="Preregistered exclusions, not missing observations.",
    )
    add_scope_row(
        scope_group="Repeated-pole controls",
        evidence_role="negative control",
        weight_definition="1/(a*k+b)^2",
        group=repeated_group,
        denominator=repeated_group["weights"],
        proportion_basis="declared repeated-pole controls",
        certificate_status="term-ratio identity only; non-theorem-bearing",
        theorem_bearing=False,
        finite_label="exact rational n=0..40; checks at p=n+1 prime, p>6",
        negative_control=True,
        result_class="control failure",
        interpretation="Every control weight has at least one exact failure.",
    )
    add_scope_row(
        scope_group="Quadratic-denominator controls",
        evidence_role="negative control",
        weight_definition="1/(k^2+b)",
        group=quadratic_group,
        denominator=quadratic_group["weights"],
        proportion_basis="declared quadratic-denominator controls",
        certificate_status="term-ratio identity only; non-theorem-bearing",
        theorem_bearing=False,
        finite_label="exact rational n=0..40; checks at p=n+1 prime, p>6",
        negative_control=True,
        result_class="control failure",
        interpretation="Every control weight has at least one exact failure.",
    )

    scope_csv_columns = [
        "row_order",
        "scope_group",
        "evidence_role",
        "weight_definition",
        "weights_covered",
        "weight_denominator",
        "weight_proportion",
        "proportion_basis",
        "symbolic_certificate_status",
        "theorem_bearing_symbolic_certificate",
        "finite_validation_label",
        "exact_evaluation_rows",
        "exact_validation_count",
        "exact_pass_count",
        "exact_failure_count",
        "failure_rate",
        "maximal_verified_n",
        "maximal_passing_check_n",
        "first_failure_n",
        "negative_control",
        "result_class",
        "interpretation",
    ]

    output_paths = {
        "remediation_summary": output_dir / "remediation_summary.json",
        "reciprocal_scope_table_csv": output_dir / "reciprocal_scope_table.csv",
        "reciprocal_scope_table_tex": output_dir / "reciprocal_scope_table.tex",
        "formalization_audit_table_tex": output_dir
        / "formalization_audit_table.tex",
        "reciprocal_scope_heatmap": output_dir / "reciprocal_scope_heatmap.png",
        "claim_and_positioning_decision": output_dir
        / "claim_and_positioning_decision.txt",
        "self_review_evidence": output_dir / "self_review_evidence.json",
    }

    safe_print("task_03: writing paper-ready tables and scope figure")
    write_csv(
        output_paths["reciprocal_scope_table_csv"],
        table_rows,
        scope_csv_columns,
    )
    write_text(
        output_paths["reciprocal_scope_table_tex"],
        make_scope_table_tex(table_rows),
    )
    standard_axioms = require_list(
        lean_axiom_summary["standard_axioms_allowlist"],
        "lean.axiom_summary.standard_axioms_allowlist",
    )
    write_text(
        output_paths["formalization_audit_table_tex"],
        make_formalization_table_tex(
            lean_declarations,
            [str(value) for value in standard_axioms],
            int(
                lean_counts[
                    "raw_formalconjectures_placeholder_tokens_outside_target_closure"
                ]
            ),
            lean_audit_gate,
        ),
    )
    figure_info = generate_scope_heatmap(
        output_paths["reciprocal_scope_heatmap"],
        a_values,
        b_values,
        cell_status,
    )
    reconciliation.equal(
        "figure.cell_count", figure_info["cell_count"], len(candidate_pairs)
    )
    reconciliation.equal("figure.missing_cell_count", figure_info["missing_cell_count"], 0)

    target_status = "REACHED" if review_gate["target_reached"] else "NOT REACHED"
    decision_text = "\n".join(
        [
            "CLAIM AND POSITIONING DECISION",
            "",
            f"Broad theorem gate: {'PASS' if broad_theorem_gate else 'FAIL'}",
            (
                "Parameter-universal positive coefficientwise-zero certificate: "
                f"{'yes' if universal_positive_identity else 'no'}"
            ),
            (
                "Zero-failure affine weights: "
                f"{affine['weights_with_zero_exact_check_failures']}/"
                f"{affine['weight_count']} "
                f"(threshold: {required_affine_weights})"
            ),
            f"Decision: {claim_language}",
            f"Manuscript positioning: {manuscript_positioning}.",
            f"Evidence label: {result_evidence_class}.",
            "",
            f"Lean audit gate: {'PASS' if lean_audit_gate else 'FAIL'}",
            (
                "Named declarations passing: "
                f"{named_declaration_pass_count}/{named_declaration_count}"
            ),
            f"Artifact positioning: {artifact_positioning}.",
            f"Required artifact language: {artifact_language}",
            "",
            (
                "Local self-review target: "
                f"{review_gate['resulting_score']:.1f}/"
                f"{review_gate['target_score']:.1f} -- {target_status}"
            ),
            (
                "Recommendation: "
                + (
                    "retain the mechanically selected manuscript positioning."
                    if review_gate["target_reached"]
                    else "pursue a narrowly focused short note and do not inflate "
                    "the claim to compensate for the missed target."
                )
            ),
            "",
            "Finite exact validation is not used as a theorem certificate.",
            "",
        ]
    )
    write_text(output_paths["claim_and_positioning_decision"], decision_text)

    self_review_evidence = {
        "schema_version": f"{SCHEMA_VERSION}.self_review",
        "generated_at_utc": utc_now(),
        "review_source": {
            "path": relative_label(review_path, project_root, task_dir),
            **fingerprint(review_path),
            "schema": review_schema,
            **review_discovery,
        },
        "rubric_evidence": review_gate,
        "claim_gate_evidence": {
            "broad_theorem_gate_passed": broad_theorem_gate,
            "parameter_universal_positive_certificate": universal_positive_identity,
            "zero_failure_affine_weight_count": affine[
                "weights_with_zero_exact_check_failures"
            ],
            "required_zero_failure_affine_weight_count": required_affine_weights,
            "finite_results_label": result_evidence_class,
            "manuscript_positioning": manuscript_positioning,
        },
        "formalization_gate_evidence": {
            "every_named_declaration_passed": lean_audit_gate,
            "named_declaration_count": named_declaration_count,
            "named_declaration_pass_count": named_declaration_pass_count,
            "artifact_positioning": artifact_positioning,
        },
        "local_evidence_sheet": {
            "input_hashes_all_verified": True,
            "task_totals_reconciled": True,
            "symbolic_and_finite_evidence_separated": True,
            "negative_controls_separately_labeled": True,
            "finite_validation_not_used_as_proof": True,
            "scope_figure_missing_cells": 0,
            "target_7_0_reached": review_gate["target_reached"],
            "resulting_score": review_gate["resulting_score"],
            "target_score": review_gate["target_score"],
        },
        "recommendation": (
            "Retain the mechanically selected manuscript positioning."
            if review_gate["target_reached"]
            else "Retarget as a narrowly focused short note; do not inflate the "
            "claim to compensate for the missed 7.0 review target."
        ),
    }
    write_json(output_paths["self_review_evidence"], self_review_evidence)

    completed_at = utc_now()
    input_provenance = {
        "task_01_results": {
            "path": relative_label(task_01_results_path, project_root, task_dir),
            **fingerprint(task_01_results_path),
        },
        "task_02_results": {
            "path": relative_label(task_02_results_path, project_root, task_dir),
            **fingerprint(task_02_results_path),
        },
        "task_01_artifacts": task_01_verified,
        "task_02_artifacts": task_02_verified,
        "self_review": {
            "path": relative_label(review_path, project_root, task_dir),
            **fingerprint(review_path),
        },
    }

    upstream_seed: dict[str, Any] | None = None
    if task_02_results.get("research_seed_created") is True:
        require_keys(
            task_02_results,
            {"research_seed", "research_seed_path"},
            "task_02 results research seed",
        )
        seed_path = ensure_within(
            task_02_dir / str(task_02_results["research_seed_path"]),
            task_02_dir,
            "task_02 research seed",
        )
        seed_payload = load_json(seed_path, "task_02 research seed")
        reconciliation.equal(
            "task_02.research_seed_file_matches_results",
            seed_payload,
            task_02_results["research_seed"],
        )
        upstream_seed = {
            "source_task": "task_02",
            "path": relative_label(seed_path, project_root, task_dir),
            **fingerprint(seed_path),
            "title": (
                seed_payload.get("title")
                if isinstance(seed_payload, dict)
                else None
            ),
            "new_seed_created_by_task_03": False,
        }

    summary = {
        "schema_version": SCHEMA_VERSION,
        "task": TASK_NAME,
        "status": "success",
        "started_at_utc": started_at,
        "completed_at_utc": completed_at,
        "input_provenance": input_provenance,
        "schema_inspection": {
            "json": json_schemas,
            "csv": csv_schemas,
            "self_review": review_schema,
        },
        "baseline": {
            "exact_arithmetic": True,
            "checked_value_count": len(computed_values),
            "n_range": [recomputed_range["n_min"], recomputed_range["n_max"]],
            "exact_mismatch_count": mismatch_count,
            "published_value_count": task_01_key_metrics["published_values_checked"],
            "published_match_count": task_01_key_metrics["published_values_matched"],
            "task_02_baseline_evaluation_count": published["value_count"],
            "task_02_baseline_exact_validation_count": published[
                "eligible_check_count"
            ],
            "task_02_baseline_failure_rate": rate(
                published["exact_failure_count"], published["eligible_check_count"]
            ),
        },
        "reciprocal_affine_scope": {
            "candidate_grid_weight_count": len(candidate_pairs),
            "admissible_weight_count": len(affine_keys),
            "admissible_grid_coverage_proportion": rate(
                len(affine_keys), len(candidate_pairs)
            ),
            "evaluated_admissible_weight_count": len(affine_keys),
            "evaluated_admissible_weight_proportion": rate(
                len(affine_keys), len(admissible_pairs)
            ),
            "excluded_weight_count": len(excluded_pairs),
            "excluded_grid_proportion": rate(len(excluded_pairs), len(candidate_pairs)),
            "exact_evaluation_count": all_affine_group["value_count"],
            "exact_validation_count": all_affine_group["exact_validation_count"],
            "exact_pass_count": all_affine_group["exact_pass_count"],
            "exact_failure_count": all_affine_group["exact_failure_count"],
            "failure_rate": all_affine_group["failure_rate"],
            "maximal_verified_n": all_affine_group["maximal_verified_n"],
            "symbolically_positive_certified_weight_count": certified_pair_count,
            "symbolically_positive_certified_proportion_of_admissible": rate(
                certified_pair_count, len(affine_keys)
            ),
            "verified_only_weight_count": heatmap_counts.get("verified-only", 0),
            "failed_weight_count": heatmap_counts.get("failed", 0),
            "failed_proportion_of_admissible": rate(
                heatmap_counts.get("failed", 0), len(affine_keys)
            ),
            "universal_positive_certificate": universal_positive_identity,
            "positive_shift_universal_negative_certificate": positive_negative_certificate[
                "theorem_bearing_negative_certificate"
            ],
            "maximal_certified_subfamily": maximal_subfamily,
            "finite_evidence_label": result_evidence_class,
        },
        "negative_controls": {
            "combined_weight_count": all_controls_group["weights"],
            "weights_with_at_least_one_failure": sum(
                controls[key]["exact_failure_count"] > 0 for key in all_control_keys
            ),
            "all_control_weights_have_at_least_one_failure": all_control_weights_fail,
            "combined_exact_validation_count": all_controls_group[
                "exact_validation_count"
            ],
            "combined_exact_pass_count": all_controls_group["exact_pass_count"],
            "combined_exact_failure_count": all_controls_group[
                "exact_failure_count"
            ],
            "combined_failure_rate": all_controls_group["failure_rate"],
            "maximal_verified_n": all_controls_group["maximal_verified_n"],
            "first_failure_n_values": sorted(
                {
                    controls[key]["first_failure_n"]
                    for key in all_control_keys
                    if controls[key]["first_failure_n"] is not None
                }
            ),
            "repeated_pole": repeated_group,
            "quadratic_denominator": quadratic_group,
            "interpretation": (
                "The controls are discriminating: every one of the 31 control "
                "weights has an exact failure, although two isolated exact passes "
                "occur across 310 eligible checks. Term-ratio identities for the "
                "controls are normalization checks and are not theorem-bearing."
            ),
        },
        "claim_gate": {
            "rule": scope_claim_gate.get("rule"),
            "parameter_universal_positive_identity": universal_positive_identity,
            "required_zero_failure_weight_count": required_affine_weights,
            "observed_zero_failure_weight_count": affine[
                "weights_with_zero_exact_check_failures"
            ],
            "twenty_weight_finite_gate": computed_twenty_weight_gate,
            "broad_theorem_gate_passed": broad_theorem_gate,
            "decision": claim_outcome,
            "permitted_claim_language": claim_language,
            "finite_validation_used_as_theorem": False,
            "manuscript_positioning": manuscript_positioning,
        },
        "lean_audit": {
            "named_declaration_count": named_declaration_count,
            "named_declaration_pass_count": named_declaration_pass_count,
            "every_named_declaration_passed": lean_audit_gate,
            "dynamic_audit_complete": lean_dynamic["complete"],
            "placeholder_count_in_audited_union_closure": lean_counts[
                "placeholder_tokens_in_union_closure"
            ],
            "placeholder_count_outside_target_closure": lean_counts[
                "raw_formalconjectures_placeholder_tokens_outside_target_closure"
            ],
            "custom_axiom_count_in_audited_union_closure": lean_counts[
                "custom_axiom_declarations_in_union_closure"
            ],
            "dynamic_custom_or_unrecognized_axiom_count": lean_counts[
                "dynamic_custom_or_unrecognized_axioms"
            ],
            "unsafe_declaration_count": lean_counts[
                "unsafe_declarations_in_union_closure"
            ],
            "unresolved_declaration_count": lean_counts[
                "unresolved_manuscript_declarations"
            ],
            "standard_axioms_observed": lean_axiom_summary[
                "standard_axioms_observed"
            ],
            "artifact_positioning": artifact_positioning,
            "required_language": artifact_language,
        },
        "self_review": {
            **review_gate,
            "source_path": relative_label(review_path, project_root, task_dir),
            "recommendation": self_review_evidence["recommendation"],
        },
        "figure": figure_info,
        "reconciliation": {
            "all_checks_passed": True,
            "check_count": reconciliation.total_check_count,
            "compact_record_count": len(reconciliation.checks),
            "checks": reconciliation.checks,
        },
        "output_paths": {
            key: path.relative_to(task_dir).as_posix()
            for key, path in output_paths.items()
        },
        "research_seed_created": False,
        "research_seed_reason": (
            "No new research seed was created during aggregation; the genuinely "
            "surprising negative result was already recorded by task_02."
        ),
        "upstream_research_seed": upstream_seed,
    }
    write_json(output_paths["remediation_summary"], summary)

    expected_output_paths = list(output_paths.values())
    reconciliation.true(
        "outputs.all_expected_files_exist",
        all(path.is_file() and path.stat().st_size > 0 for path in expected_output_paths),
    )
    output_manifest = {
        path.relative_to(task_dir).as_posix(): fingerprint(path)
        for path in expected_output_paths
    }
    results = {
        "schema_version": f"{SCHEMA_VERSION}.results",
        "task": TASK_NAME,
        "status": "success",
        "started_at_utc": started_at,
        "completed_at_utc": utc_now(),
        "key_metrics": {
            "baseline_checked_values": len(computed_values),
            "baseline_exact_mismatches": mismatch_count,
            "candidate_affine_weights": len(candidate_pairs),
            "admissible_affine_weights": len(affine_keys),
            "affine_grid_coverage_proportion": rate(
                len(affine_keys), len(candidate_pairs)
            ),
            "affine_exact_validation_count": all_affine_group[
                "exact_validation_count"
            ],
            "affine_exact_failure_count": all_affine_group["exact_failure_count"],
            "affine_failure_rate": all_affine_group["failure_rate"],
            "maximal_verified_n": all_affine_group["maximal_verified_n"],
            "symbolically_certified_affine_weights": certified_pair_count,
            "symbolically_certified_affine_proportion": rate(
                certified_pair_count, len(affine_keys)
            ),
            "control_weight_count": all_controls_group["weights"],
            "control_exact_failure_count": all_controls_group[
                "exact_failure_count"
            ],
            "control_failure_rate": all_controls_group["failure_rate"],
            "broad_theorem_gate_passed": broad_theorem_gate,
            "named_lean_declarations": named_declaration_count,
            "named_lean_declarations_passing": named_declaration_pass_count,
            "lean_audit_gate_passed": lean_audit_gate,
            "lean_placeholder_count": lean_counts[
                "placeholder_tokens_in_union_closure"
            ],
            "lean_custom_axiom_count": lean_counts[
                "custom_axiom_declarations_in_union_closure"
            ],
            "self_review_resulting_score": review_gate["resulting_score"],
            "self_review_target_score": review_gate["target_score"],
            "self_review_target_reached": review_gate["target_reached"],
        },
        "claim_decision": {
            "outcome": claim_outcome,
            "manuscript_positioning": manuscript_positioning,
            "evidence_class": result_evidence_class,
            "finite_testing_used_as_theorem": False,
        },
        "artifact_positioning": {
            "outcome": artifact_positioning,
            "every_named_declaration_passed": lean_audit_gate,
        },
        "self_review": review_gate,
        "validation": {
            "all_input_hashes_verified": True,
            "all_task_totals_reconciled": True,
            "scope_table_distinguishes_evidence_classes": True,
            "negative_controls_separately_labeled": True,
            "heatmap_missing_cell_count": figure_info["missing_cell_count"],
            "claim_gate_mechanical": True,
            "finite_results_labeled_descriptive": not broad_theorem_gate,
            "finite_testing_not_used_as_theorem": True,
            "lean_gate_mechanical": True,
            "self_review_target_explicit": True,
            "required_outputs_written": True,
        },
        "inputs": input_provenance,
        "outputs": output_manifest,
        "research_seed_created": False,
        "upstream_research_seed": upstream_seed,
    }
    write_json(task_dir / "results.json", results)
    safe_print(
        "task_03: complete; "
        f"broad theorem gate={'PASS' if broad_theorem_gate else 'FAIL'}, "
        f"Lean gate={'PASS' if lean_audit_gate else 'FAIL'}, "
        f"7.0 target={target_status}"
    )
    return 0


def run() -> int:
    try:
        return main()
    except Exception as exc:
        script_path = Path(__file__).resolve()
        failure_payload = {
            "schema_version": f"{SCHEMA_VERSION}.results",
            "task": TASK_NAME,
            "status": "failed",
            "completed_at_utc": utc_now(),
            "error": {
                "type": type(exc).__name__,
                "message": str(exc),
                "traceback": traceback.format_exc(),
            },
        }
        try:
            write_json(script_path.parent / "results.json", failure_payload)
        except Exception:
            pass
        safe_print(f"task_03 failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(run())