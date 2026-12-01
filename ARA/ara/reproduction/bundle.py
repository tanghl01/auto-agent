"""Validation for independent reproduction bundles."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from ara.labs.claim_checker import validate_claims_payload
from ara.reproduction.domain_templates import validate_domain_template_specs
from ara.reproduction.metrics import METRICS


VALIDATION_SCHEMA_VERSION = "ara.reproduction_bundle.validation.v1"
PAPER_FILES = ["paper.pdf", "paper.tex"]
REQUIRED_REPRODUCTION_FILES = [
    "README_REPRODUCE.md",
    "artifact_manifest.json",
    "claims.json",
    "expected_results.json",
    "tolerance.json",
]
SUPPORTED_COMPARISONS = {"exact", "within_tolerance", "contains"}
SUPPORTED_TOLERANCE_TYPES = {"exact", "absolute", "relative"}


@dataclass(frozen=True)
class ReproductionBundleValidationResult:
    path: Path
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    files: dict[str, dict[str, Any]] = field(default_factory=dict)
    checks: list[dict[str, str]] = field(default_factory=list)
    schema_version: str = VALIDATION_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "path": str(self.path),
            "valid": self.valid,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "files": self.files,
            "checks": self.checks,
            "metadata": self.metadata,
        }


def _read_json(path: Path, errors: list[str]) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        errors.append(f"Could not read JSON file {path.name}: {exc}")
        return None


def _check(checks: list[dict[str, str]], check_id: str, status: str, message: str) -> None:
    checks.append({"id": check_id, "status": status, "message": message})


def _file_report(bundle_path: Path, relative: str, *, required: bool = True) -> dict[str, Any]:
    file_path = bundle_path / relative
    report: dict[str, Any] = {
        "required": required,
        "present": file_path.exists(),
        "is_file": file_path.is_file() if file_path.exists() else False,
    }
    if file_path.exists() and file_path.is_file():
        report["size_bytes"] = file_path.stat().st_size
    return report


def _safe_relative_path(value: str) -> bool:
    if not value.strip():
        return False
    path = PurePosixPath(value)
    return not path.is_absolute() and ".." not in path.parts


def _path_is_inside(base: Path, candidate: Path) -> bool:
    try:
        candidate.resolve().relative_to(base.resolve())
    except ValueError:
        return False
    return True


def _validate_bundle_file(path: Path, relative: str, errors: list[str]) -> None:
    file_path = path / relative
    if not file_path.exists():
        errors.append(f"Missing required reproduction file: {relative}")
        return
    if not file_path.is_file():
        errors.append(f"Required reproduction file is not a file: {relative}")
        return
    if file_path.is_symlink():
        errors.append(f"Required reproduction file must not be a symlink: {relative}")
        return
    if not _path_is_inside(path, file_path):
        errors.append(f"Required reproduction file escapes bundle root: {relative}")


def _artifact_token(item: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _validate_artifact_manifest(
    payload: dict[str, Any],
    *,
    bundle_path: Path,
    errors: list[str],
    warnings: list[str],
) -> tuple[set[str], list[dict[str, Any]], dict[str, dict[str, Any]]]:
    artifacts = payload.get("artifacts", [])
    if not isinstance(artifacts, list):
        errors.append("artifact_manifest.json field `artifacts` must be a list.")
        return set(), [], {}

    artifact_refs: set[str] = set()
    artifact_summaries: list[dict[str, Any]] = []
    artifact_details: dict[str, dict[str, Any]] = {}

    for index, item in enumerate(artifacts):
        prefix = f"artifact_manifest.json artifacts[{index}]"
        if isinstance(item, str):
            artifact_id = item.strip()
            path_value = item.strip()
            if not artifact_id:
                errors.append(f"{prefix} must be a non-empty artifact object or string.")
                continue
            warnings.append(f"{prefix} uses legacy string form; prefer an object with artifact_id and path.")
            item = {"artifact_id": artifact_id, "path": path_value, "legacy_string": True}
        elif not isinstance(item, dict):
            errors.append(f"{prefix} must be an object.")
            continue

        artifact_id = _artifact_token(item, "artifact_id", "id")
        path_value = _artifact_token(item, "path")
        if not artifact_id:
            errors.append(f"{prefix}.artifact_id is required and must be a non-empty string.")
        if not path_value:
            errors.append(f"{prefix}.path is required and must be a non-empty string.")

        if artifact_id:
            if artifact_id in artifact_refs:
                errors.append(f"{prefix}.artifact_id duplicates an earlier artifact id: {artifact_id}")
            artifact_refs.add(artifact_id)

        if path_value:
            if not _safe_relative_path(path_value):
                errors.append(f"{prefix}.path must be a safe relative path within the bundle.")
            else:
                artifact_path = bundle_path / path_value
                if artifact_path.exists() and not _path_is_inside(bundle_path, artifact_path):
                    errors.append(f"{prefix}.path escapes bundle root: {path_value}")
                elif not artifact_path.exists():
                    errors.append(f"{prefix}.path does not exist in bundle: {path_value}")
                elif artifact_path.is_symlink():
                    errors.append(f"{prefix}.path must not be a symlink: {path_value}")
                elif not artifact_path.is_file():
                    errors.append(f"{prefix}.path must point to a file: {path_value}")
            artifact_refs.add(path_value)

        for field_name in ("kind", "description"):
            if field_name in item and not isinstance(item[field_name], str):
                errors.append(f"{prefix}.{field_name} must be a string when present.")

        summary = {
            "artifact_id": artifact_id or None,
            "path": path_value or None,
            "kind": item.get("kind") if isinstance(item.get("kind"), str) else None,
            "description": item.get("description") if isinstance(item.get("description"), str) else None,
        }
        artifact_summaries.append(summary)
        for ref in (artifact_id, path_value):
            if ref:
                artifact_details[ref] = summary

    return artifact_refs, artifact_summaries, artifact_details


def _validate_expected_results(
    payload: dict[str, Any],
    *,
    artifact_refs: set[str],
    tolerance_ids: set[str],
    errors: list[str],
    warnings: list[str],
) -> list[dict[str, Any]]:
    results = payload.get("results")
    if results is None:
        if "claims" in payload:
            warnings.append("expected_results.json uses legacy shape without `results`; gate execution will fail.")
        return []
    if not isinstance(results, list):
        errors.append("expected_results.json field `results` must be a list.")
        return []

    summaries: list[dict[str, Any]] = []
    if not results:
        warnings.append("expected_results.json `results` is empty; gate execution will fail.")

    for index, item in enumerate(results):
        prefix = f"expected_results.json results[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{prefix} must be an object.")
            continue

        result_id = _artifact_token(item, "result_id", "id")
        artifact_id = _artifact_token(item, "artifact_id", "artifact")
        comparison = _artifact_token(item, "comparison") or "exact"
        tolerance_id = _artifact_token(item, "tolerance_id", "tolerance")
        has_value_path = isinstance(item.get("value_path"), list) or isinstance(item.get("json_path"), str)

        if not result_id:
            errors.append(f"{prefix}.result_id is required and must be a non-empty string.")
        if not artifact_id:
            errors.append(f"{prefix}.artifact_id is required and must be a non-empty string.")
        elif artifact_id not in artifact_refs:
            errors.append(f"{prefix}.artifact_id references an undeclared artifact: {artifact_id}")
        if "expected" not in item:
            errors.append(f"{prefix}.expected is required.")
        if not has_value_path:
            errors.append(f"{prefix} must include value_path or json_path.")
        if comparison not in SUPPORTED_COMPARISONS:
            errors.append(f"{prefix}.comparison must be one of {sorted(SUPPORTED_COMPARISONS)}.")
        if comparison == "within_tolerance" and not tolerance_id:
            errors.append(f"{prefix}.tolerance_id is required for within_tolerance comparisons.")
        if tolerance_id and tolerance_id not in tolerance_ids:
            errors.append(f"{prefix}.tolerance_id references an undeclared tolerance: {tolerance_id}")
        if "optional" in item and not isinstance(item["optional"], bool):
            errors.append(f"{prefix}.optional must be a boolean when present.")
        if "recompute" in item:
            recompute = item["recompute"]
            if not isinstance(recompute, dict):
                errors.append(f"{prefix}.recompute must be an object.")
            elif (
                _artifact_token(recompute, "metric") not in METRICS
                or _artifact_token(recompute, "artifact_id") not in artifact_refs
                or not re.fullmatch(r"[0-9a-f]{64}", _artifact_token(recompute, "sha256"))
                or type(item.get("expected")) not in {int, float}
                or comparison == "contains"
            ):
                errors.append(f"{prefix}.recompute requires a supported metric, declared evidence artifact_id, "
                              "SHA-256, and a numeric comparison.")

        summaries.append(
            {
                "result_id": result_id or None,
                "artifact_id": artifact_id or None,
                "comparison": comparison,
                "tolerance_id": tolerance_id or None,
                "optional": bool(item.get("optional", False)),
            }
        )
    return summaries


def _validate_tolerances(payload: dict[str, Any], errors: list[str]) -> tuple[set[str], dict[str, dict[str, Any]]]:
    raw_tolerances = payload.get("tolerances")
    if raw_tolerances is None:
        return set(), {}
    if not isinstance(raw_tolerances, dict):
        errors.append("tolerance.json field `tolerances` must be an object.")
        return set(), {}

    tolerance_ids: set[str] = set()
    tolerance_summary: dict[str, dict[str, Any]] = {}
    for tolerance_id, spec in raw_tolerances.items():
        prefix = f"tolerance.json tolerances[{tolerance_id!r}]"
        if not isinstance(tolerance_id, str) or not tolerance_id.strip():
            errors.append("tolerance.json tolerance ids must be non-empty strings.")
            continue
        if not isinstance(spec, dict):
            errors.append(f"{prefix} must be an object.")
            continue
        tolerance_type = spec.get("type", "exact")
        if tolerance_type not in SUPPORTED_TOLERANCE_TYPES:
            errors.append(f"{prefix}.type must be one of {sorted(SUPPORTED_TOLERANCE_TYPES)}.")
        if tolerance_type in {"absolute", "relative"}:
            value = spec.get("value")
            if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
                errors.append(f"{prefix}.value must be a non-negative number for {tolerance_type} tolerance.")
        tolerance_ids.add(tolerance_id.strip())
        tolerance_summary[tolerance_id.strip()] = dict(spec)
    return tolerance_ids, tolerance_summary


def validate_reproduction_bundle(bundle_path: str | Path) -> ReproductionBundleValidationResult:
    """Validate the input contract for the independent reproduction gate."""
    path = Path(bundle_path).expanduser().resolve()
    errors: list[str] = []
    warnings: list[str] = []
    metadata: dict[str, Any] = {}
    files: dict[str, dict[str, Any]] = {}
    checks: list[dict[str, str]] = []
    artifact_refs: set[str] = set()
    artifact_details: dict[str, dict[str, Any]] = {}
    tolerance_ids: set[str] = set()

    if not path.exists():
        _check(checks, "bundle_path", "fail", "Bundle path does not exist.")
        return ReproductionBundleValidationResult(
            path=path,
            valid=False,
            errors=[f"Bundle path does not exist: {path}"],
            checks=checks,
        )
    if not path.is_dir():
        _check(checks, "bundle_path", "fail", "Bundle path is not a directory.")
        return ReproductionBundleValidationResult(
            path=path,
            valid=False,
            errors=[f"Bundle path is not a directory: {path}"],
            checks=checks,
        )
    _check(checks, "bundle_path", "pass", "Bundle path exists and is a directory.")

    files = {relative: _file_report(path, relative) for relative in REQUIRED_REPRODUCTION_FILES}
    files.update({relative: _file_report(path, relative, required=False) for relative in PAPER_FILES})

    has_paper = False
    for relative in PAPER_FILES:
        paper_path = path / relative
        if paper_path.exists() and paper_path.is_file() and not paper_path.is_symlink() and _path_is_inside(path, paper_path):
            has_paper = True
    if not has_paper:
        errors.append("Missing paper.pdf or paper.tex.")

    for relative in REQUIRED_REPRODUCTION_FILES:
        _validate_bundle_file(path, relative, errors)
    _check(
        checks,
        "required_files",
        "fail"
        if not has_paper or any(not files[item]["present"] or not files[item]["is_file"] for item in REQUIRED_REPRODUCTION_FILES)
        else "pass",
        (
            "Required reproduction files and a paper source are present."
            if has_paper and all(files[item]["present"] and files[item]["is_file"] for item in REQUIRED_REPRODUCTION_FILES)
            else "One or more required reproduction files or paper sources are missing or not files."
        ),
    )

    tolerance_path = path / "tolerance.json"
    if tolerance_path.exists():
        before_errors = len(errors)
        tolerance_payload = _read_json(tolerance_path, errors)
        if isinstance(tolerance_payload, dict):
            tolerance_ids, tolerance_summary = _validate_tolerances(tolerance_payload, errors)
            metadata["tolerances"] = tolerance_summary
        elif tolerance_payload is not None:
            errors.append("tolerance.json must contain a JSON object.")
        _check(
            checks,
            "tolerance",
            "fail" if len(errors) > before_errors else "pass",
            (
                "tolerance.json declares valid tolerance specs."
                if len(errors) == before_errors
                else "tolerance.json failed schema checks."
            ),
        )

    artifact_manifest_path = path / "artifact_manifest.json"
    if artifact_manifest_path.exists():
        before_errors = len(errors)
        artifact_manifest = _read_json(artifact_manifest_path, errors)
        if isinstance(artifact_manifest, dict):
            artifact_refs, artifact_summaries, artifact_details = _validate_artifact_manifest(
                artifact_manifest,
                bundle_path=path,
                errors=errors,
                warnings=warnings,
            )
            metadata["artifact_count"] = len(artifact_summaries)
            metadata["artifact_ids"] = sorted(
                artifact["artifact_id"] for artifact in artifact_summaries if artifact.get("artifact_id")
            )
            metadata["artifacts"] = artifact_summaries
        elif artifact_manifest is not None:
            errors.append("artifact_manifest.json must contain a JSON object.")
        _check(
            checks,
            "artifact_manifest",
            "fail" if len(errors) > before_errors else "pass",
            (
                "artifact_manifest.json declares safe bundle-local artifacts."
                if len(errors) == before_errors
                else "artifact_manifest.json failed artifact checks."
            ),
        )

    expected_path = path / "expected_results.json"
    if expected_path.exists():
        before_errors = len(errors)
        expected_payload = _read_json(expected_path, errors)
        if isinstance(expected_payload, dict):
            expected_summaries = _validate_expected_results(
                expected_payload,
                artifact_refs=artifact_refs,
                tolerance_ids=tolerance_ids,
                errors=errors,
                warnings=warnings,
            )
            domain_template_summaries = validate_domain_template_specs(
                expected_payload,
                artifact_refs=artifact_refs,
                errors=errors,
            )
            metadata["expected_result_count"] = len(expected_summaries) + len(domain_template_summaries)
            metadata["generic_expected_result_count"] = len(expected_summaries)
            metadata["domain_template_count"] = len(domain_template_summaries)
            metadata["expected_results"] = expected_summaries
            metadata["domain_templates"] = domain_template_summaries
            metadata["gate_ready"] = bool(expected_summaries or domain_template_summaries)
        elif expected_payload is not None:
            errors.append("expected_results.json must contain a JSON object.")
        _check(
            checks,
            "expected_results",
            "fail" if len(errors) > before_errors else "pass",
            (
                "expected_results.json declares reproducible checks."
                if len(errors) == before_errors
                else "expected_results.json failed schema checks."
            ),
        )

    claims_path = path / "claims.json"
    if claims_path.exists():
        before_errors = len(errors)
        claims_payload = _read_json(claims_path, errors)
        claim_result = validate_claims_payload(claims_payload, artifact_ids=artifact_refs, artifact_details=artifact_details)
        errors.extend(claim_result.errors)
        warnings.extend(claim_result.warnings)
        if isinstance(claims_payload, dict):
            claims = claims_payload.get("claims", [])
            metadata["claim_count"] = len(claims) if isinstance(claims, list) else 0
            metadata["claims"] = claims_payload
        _check(
            checks,
            "claims",
            "fail" if len(errors) > before_errors else "pass",
            (
                "claims.json satisfies the shared claim contract."
                if len(errors) == before_errors
                else "claims.json failed claim checks."
            ),
        )

    readme_path = path / "README_REPRODUCE.md"
    if readme_path.exists() and not readme_path.read_text(encoding="utf-8").strip():
        errors.append("README_REPRODUCE.md must not be empty.")
        _check(checks, "readme", "fail", "README_REPRODUCE.md is empty.")
    elif readme_path.exists():
        _check(checks, "readme", "pass", "README_REPRODUCE.md is non-empty.")

    if not (path / "data").exists():
        warnings.append("No data/ directory found in reproduction bundle.")
    if not any((path / name).exists() for name in ["code", "scripts"]):
        warnings.append("No code/ or scripts/ directory found in reproduction bundle.")

    metadata.setdefault("gate_ready", False)
    metadata["required_files"] = list(REQUIRED_REPRODUCTION_FILES)
    metadata["paper_files"] = list(PAPER_FILES)
    metadata["supported_statuses"] = ["pass", "conditional_pass", "fail"]
    metadata["command_execution"] = "disabled"
    metadata["domain_template_execution"] = "static_local_artifact_checks"

    return ReproductionBundleValidationResult(
        path=path,
        valid=not errors,
        errors=errors,
        warnings=warnings,
        metadata=metadata,
        files=files,
        checks=checks,
    )
