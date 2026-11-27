"""Validation for result bundles exported by domain labs."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

from ara.labs.claim_checker import validate_claims_payload


VALIDATION_SCHEMA_VERSION = "ara.result_bundle.validation.v1"

REQUIRED_BUNDLE_FILES = [
    "bundle_manifest.json",
    "artifact_manifest.json",
    "drafting_brief.md",
    "limitations.md",
    "claims.json",
]

LEGACY_BUNDLE_FILE_ALIASES = {
    "drafting_brief.md": "writing_brief.md",
}

SUPPORTED_BUNDLE_TYPES = {"amra_result_bundle", "abra_result_bundle", "aira_result_bundle"}


@dataclass(frozen=True)
class BundleValidationResult:
    path: Path
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    bundle_type: str | None = None
    files: dict[str, dict[str, Any]] = field(default_factory=dict)
    checks: list[dict[str, str]] = field(default_factory=list)
    schema_version: str = VALIDATION_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "path": str(self.path),
            "valid": self.valid,
            "bundle_type": self.bundle_type,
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


def materialize_result_bundle_handoff(bundle_path: str | Path, *, lab_id: str | None = None) -> dict[str, Any]:
    """Materialize ARA ingestion files for known external bundle shapes.

    AMRA's production known-problem smoke exports its native result bundle
    without importing ARA internals. This adapter keeps the ownership boundary
    in ARA by reading only files in the result directory and writing the shared
    ``bundle_manifest.json``/``claims.json``/``drafting_brief.md`` handoff
    files that ARA validates downstream.
    """

    path = Path(bundle_path).expanduser().resolve()
    payload: dict[str, Any] = {
        "schema_version": "ara.result_bundle_handoff.v1",
        "path": str(path),
        "lab_id": lab_id,
        "status": "not_applicable",
        "adapter": None,
        "files_written": [],
        "errors": [],
    }
    if not path.exists():
        payload["status"] = "pending"
        payload["errors"] = [f"Bundle path does not exist yet: {path}"]
        return payload
    if not path.is_dir():
        payload["status"] = "failed"
        payload["errors"] = [f"Bundle path is not a directory: {path}"]
        return payload
    if (path / "bundle_manifest.json").exists() and (path / "claims.json").exists():
        payload["status"] = "already_compatible"
        return payload
    if str(lab_id or "").lower() != "amra" and not _looks_like_native_amra_bundle(path):
        return payload
    return _materialize_amra_handoff(path, payload)


def _looks_like_native_amra_bundle(path: Path) -> bool:
    return (
        (path / "artifact_manifest.json").exists()
        and (path / "verified_declarations.json").exists()
        and (path / "lean_build_report.json").exists()
    )


def _materialize_amra_handoff(path: Path, payload: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    artifact_manifest = _read_json(path / "artifact_manifest.json", errors)
    verified_payload = _read_json(path / "verified_declarations.json", errors)
    lean_payload = _read_json(path / "lean_build_report.json", errors)
    problem_payload = _read_json(path / "problem_metadata.json", errors) if (path / "problem_metadata.json").exists() else {}
    smoke_payload = (
        _read_json(path / "known_problem_smoke_report.json", errors)
        if (path / "known_problem_smoke_report.json").exists()
        else {}
    )
    if errors:
        payload["status"] = "failed"
        payload["adapter"] = "amra_native_result_bundle"
        payload["errors"] = errors
        return payload
    if not isinstance(verified_payload, dict) or not isinstance(lean_payload, dict):
        payload["status"] = "failed"
        payload["adapter"] = "amra_native_result_bundle"
        payload["errors"] = ["AMRA handoff requires verified_declarations.json and lean_build_report.json objects."]
        return payload

    files_written: list[str] = []
    native_manifest_path = path / "artifact_manifest.amra.json"
    if not native_manifest_path.exists() and isinstance(artifact_manifest, dict):
        native_manifest_path.write_text(json.dumps(artifact_manifest, indent=2, sort_keys=True), encoding="utf-8")
        files_written.append("artifact_manifest.amra.json")

    if not (path / "drafting_brief.md").exists() and (path / "writing_brief.md").exists():
        (path / "drafting_brief.md").write_text((path / "writing_brief.md").read_text(encoding="utf-8"), encoding="utf-8")
        files_written.append("drafting_brief.md")

    created_at = _first_string(
        smoke_payload if isinstance(smoke_payload, dict) else {},
        ["finished_at", "started_at"],
    ) or _first_string(lean_payload, ["generated_at"]) or datetime.now(timezone.utc).isoformat(timespec="seconds")
    problem_id = _first_string(verified_payload, ["problem_id"]) or _first_string(
        problem_payload if isinstance(problem_payload, dict) else {},
        ["problem_id"],
    ) or "amra_known_problem"
    declarations = verified_payload.get("declarations", [])
    if not isinstance(declarations, list):
        declarations = []
    verified_declarations = [
        item
        for item in declarations
        if isinstance(item, dict)
        and item.get("lean_verified") is True
        and str(item.get("status") or "") in {"lean_verified", "verified", "formal_verified"}
    ]

    bundle_manifest = {
        "schema_version": "ara.result_bundle.v1",
        "bundle_type": "amra_result_bundle",
        "domain": "formal_math",
        "created_at": created_at,
        "producer": "amra",
        "source_schema_version": _first_string(
            artifact_manifest if isinstance(artifact_manifest, dict) else {},
            ["bundle_schema_version"],
        ) or "amra.result_bundle.v1",
        "handoff_adapter": "ara.amra_native_result_bundle",
        "problem_id": problem_id,
    }
    (path / "bundle_manifest.json").write_text(json.dumps(bundle_manifest, indent=2, sort_keys=True), encoding="utf-8")
    files_written.append("bundle_manifest.json")

    artifact_entries = _amra_artifact_entries(path, include_native_manifest=native_manifest_path.exists())
    (path / "artifact_manifest.json").write_text(
        json.dumps({"artifacts": artifact_entries}, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    files_written.append("artifact_manifest.json")

    claims = [_amra_verified_declaration_claim(problem_id, declaration) for declaration in verified_declarations]
    (path / "claims.json").write_text(json.dumps({"claims": claims}, indent=2, sort_keys=True), encoding="utf-8")
    files_written.append("claims.json")

    payload.update(
        {
            "status": "materialized",
            "adapter": "amra_native_result_bundle",
            "problem_id": problem_id,
            "verified_declaration_count": len(verified_declarations),
            "files_written": files_written,
            "errors": [],
        }
    )
    return payload


def _amra_artifact_entries(path: Path, *, include_native_manifest: bool) -> list[dict[str, Any]]:
    candidates = [
        ("verified_declarations", "verified_declarations.json", "formal_source", "AMRA Lean verified declarations."),
        ("lean_build_report", "lean_build_report.json", "verification_log", "AMRA Lean build report."),
        ("theorem_statement", "theorem_statement.md", "theorem_statement", "Known-problem theorem statement."),
        ("proof_summary", "proof_summary.md", "proof_summary", "AMRA proof summary."),
        (
            "natural_language_proof_sketches",
            "natural_language_proof_sketches.json",
            "natural_language_proof_sketches",
            "Non-verified natural-language proof sketches.",
        ),
        ("problem_metadata", "problem_metadata.json", "problem_metadata", "Known-problem metadata."),
        ("known_problem_smoke_report", "known_problem_smoke_report.json", "run_report", "AMRA smoke run report."),
        ("drafting_brief", "drafting_brief.md", "drafting_brief", "Public drafting handoff brief."),
        ("limitations", "limitations.md", "limitations", "AMRA bundle limitations."),
    ]
    entries = [
        {"artifact_id": artifact_id, "path": relative, "kind": kind, "description": description}
        for artifact_id, relative, kind, description in candidates
        if (path / relative).is_file()
    ]
    if include_native_manifest:
        entries.append(
            {
                "artifact_id": "amra_native_artifact_manifest",
                "path": "artifact_manifest.amra.json",
                "kind": "native_artifact_manifest",
                "description": "Original AMRA artifact manifest before ARA handoff materialization.",
            }
        )
    return entries


def _amra_verified_declaration_claim(problem_id: str, declaration: dict[str, Any]) -> dict[str, Any]:
    full_name = _first_string(declaration, ["full_name", "lean_name", "name"]) or "AMRA verified declaration"
    statement = _first_string(declaration, ["statement"]) or full_name
    return {
        "claim_id": f"amra-{_claim_id_token(full_name)}",
        "claim": f"AMRA Lean verified declaration `{full_name}` for known problem `{problem_id}`.",
        "status": "verified",
        "verification_status": "lean_verified",
        "supported_by": ["verified_declarations", "lean_build_report"],
        "limitations": [
            "This ARA claim is limited to declarations reported as Lean verified by AMRA.",
            f"Verified statement: {statement}",
        ],
    }


def _first_string(mapping: dict[str, Any], keys: list[str]) -> str:
    for key in keys:
        value = mapping.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _claim_id_token(value: str) -> str:
    token = "".join(ch.lower() if ch.isalnum() else "-" for ch in value)
    token = "-".join(part for part in token.split("-") if part)
    return token[:80] or "verified-declaration"


def _file_report(bundle_path: Path, relative: str) -> dict[str, Any]:
    file_path = bundle_path / relative
    report: dict[str, Any] = {
        "required": relative in REQUIRED_BUNDLE_FILES,
        "present": file_path.exists(),
        "is_file": file_path.is_file() if file_path.exists() else False,
    }
    if file_path.exists() and file_path.is_file():
        report["size_bytes"] = file_path.stat().st_size
    return report


def _check(checks: list[dict[str, str]], check_id: str, status: str, message: str) -> None:
    checks.append({"id": check_id, "status": status, "message": message})


def _required_string(mapping: dict[str, Any], key: str, source: str, errors: list[str]) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{source} field `{key}` is required and must be a non-empty string.")
        return ""
    return value.strip()


def _safe_relative_path(value: str) -> bool:
    if not value.strip():
        return False
    path = PurePosixPath(value)
    return not path.is_absolute() and ".." not in path.parts


def _validate_artifact_manifest(
    payload: dict[str, Any],
    *,
    bundle_path: Path,
    strict: bool,
    errors: list[str],
    warnings: list[str],
) -> tuple[set[str], set[str], list[dict[str, Any]], dict[str, dict[str, Any]]]:
    artifacts = payload.get("artifacts", [])
    if not isinstance(artifacts, list):
        errors.append("artifact_manifest.json field `artifacts` must be a list.")
        return set(), set(), [], {}

    artifact_ids: set[str] = set()
    artifact_refs: set[str] = set()
    summaries: list[dict[str, Any]] = []
    artifact_details: dict[str, dict[str, Any]] = {}

    for index, item in enumerate(artifacts):
        prefix = f"artifact_manifest.json artifacts[{index}]"
        if isinstance(item, str):
            if not item.strip():
                errors.append(f"{prefix} must be a non-empty artifact object or string.")
                continue
            if strict:
                errors.append(f"{prefix} must be an object with artifact_id and path for ecosystem bundles.")
                continue
            warnings.append(f"{prefix} uses legacy string form; prefer an object with artifact_id and path.")
            artifact_ids.add(item.strip())
            artifact_refs.add(item.strip())
            summary = {"artifact_id": item.strip(), "path": item.strip(), "legacy_string": True}
            summaries.append(summary)
            artifact_details[item.strip()] = summary
            continue

        if not isinstance(item, dict):
            errors.append(f"{prefix} must be an object.")
            continue

        artifact_id = item.get("artifact_id", item.get("id"))
        path_value = item.get("path")
        if not isinstance(artifact_id, str) or not artifact_id.strip():
            errors.append(f"{prefix}.artifact_id is required and must be a non-empty string.")
            artifact_id = ""
        else:
            artifact_id = artifact_id.strip()

        if not isinstance(path_value, str) or not path_value.strip():
            errors.append(f"{prefix}.path is required and must be a non-empty string.")
            path_value = ""
        else:
            path_value = path_value.strip()
            if not _safe_relative_path(path_value):
                errors.append(f"{prefix}.path must be a safe relative path within the bundle.")
            else:
                artifact_path = bundle_path / path_value
                if not artifact_path.exists():
                    message = f"{prefix}.path does not exist in bundle: {path_value}"
                    if strict:
                        errors.append(message)
                    else:
                        warnings.append(message)
                elif not artifact_path.is_file():
                    errors.append(f"{prefix}.path must point to a file: {path_value}")

        if artifact_id:
            if artifact_id in artifact_ids:
                errors.append(f"{prefix}.artifact_id duplicates an earlier artifact id: {artifact_id}")
            artifact_ids.add(artifact_id)
            artifact_refs.add(artifact_id)
        if path_value:
            artifact_refs.add(path_value)

        if "kind" in item and not isinstance(item["kind"], str):
            errors.append(f"{prefix}.kind must be a string when present.")
        if "description" in item and not isinstance(item["description"], str):
            errors.append(f"{prefix}.description must be a string when present.")

        summary = {
            "artifact_id": artifact_id or None,
            "path": path_value or None,
            "kind": item.get("kind") if isinstance(item.get("kind"), str) else None,
            "description": item.get("description") if isinstance(item.get("description"), str) else None,
        }
        summaries.append(summary)
        for ref in (artifact_id, path_value):
            if ref:
                artifact_details[ref] = summary

    return artifact_ids, artifact_refs, summaries, artifact_details


def _validate_aira_production_handoff(
    *,
    bundle_path: Path,
    bundle_type: str,
    bundle_manifest: dict[str, Any],
    metadata: dict[str, Any],
    checks: list[dict[str, str]],
    errors: list[str],
) -> None:
    """Validate AIRA's manifest-only production handoff metadata when present."""

    if bundle_type != "aira_result_bundle":
        return
    handoff_ref = bundle_manifest.get("ara_handoff")
    if not isinstance(handoff_ref, dict) or handoff_ref.get("validation_profile") != "ara-production":
        return

    before_errors = len(errors)
    handoff_artifact = str(handoff_ref.get("artifact") or "artifacts/ara_handoff.json").strip()
    handoff_payload: dict[str, Any] = {}
    missing_inputs: list[str] = []

    if not _safe_relative_path(handoff_artifact):
        errors.append("bundle_manifest.json ara_handoff.artifact must be a safe relative path.")
    else:
        handoff_path = bundle_path / handoff_artifact
        if not handoff_path.is_file():
            errors.append(f"ARA production handoff artifact is missing: {handoff_artifact}")
        else:
            handoff_obj = _read_json(handoff_path, errors)
            if isinstance(handoff_obj, dict):
                handoff_payload = handoff_obj
            elif handoff_obj is not None:
                errors.append("ARA production handoff artifact must contain a JSON object.")

    dispatch = handoff_payload.get("dispatch") if handoff_payload else None
    if isinstance(dispatch, dict):
        for key, expected in {
            "lab_id": "aira",
            "profile": "production-local",
            "bundle_type": "aira_result_bundle",
            "validation_profile": "ara-production",
        }.items():
            if dispatch.get(key) != expected:
                errors.append(f"ara_handoff.dispatch.{key} must be `{expected}` for AIRA production handoff.")
        allowed_interfaces = dispatch.get("allowed_interfaces")
        declared_interfaces = {str(item) for item in allowed_interfaces} if isinstance(allowed_interfaces, list) else set()
        if not {"research_lab.yaml", "aira_result_bundle"}.issubset(declared_interfaces):
            errors.append(
                "ara_handoff.dispatch.allowed_interfaces must include research_lab.yaml and aira_result_bundle."
            )
    elif handoff_payload:
        errors.append("ara_handoff.dispatch must be an object for AIRA production handoff.")

    required_inputs = handoff_payload.get("required_gate_inputs") if handoff_payload else None
    if isinstance(required_inputs, dict):
        for key, relative in required_inputs.items():
            input_key = str(key)
            if not isinstance(relative, str) or not _safe_relative_path(relative):
                errors.append(f"ara_handoff.required_gate_inputs.{input_key} must be a safe relative path.")
                missing_inputs.append(input_key)
                continue
            if not (bundle_path / relative).is_file():
                errors.append(f"ARA production handoff required gate input is missing: {input_key} -> {relative}")
                missing_inputs.append(input_key)
    elif handoff_payload:
        errors.append("ara_handoff.required_gate_inputs must be an object for AIRA production handoff.")

    metadata["aira_production_handoff"] = {
        "validation_profile": "ara-production",
        "gate_profile": handoff_payload.get("gate_profile") if handoff_payload else None,
        "handoff_artifact": handoff_artifact,
        "required_gate_input_count": len(required_inputs) if isinstance(required_inputs, dict) else 0,
        "required_gate_inputs_present": not missing_inputs,
        "missing_required_gate_inputs": missing_inputs,
    }
    _check(
        checks,
        "aira_production_handoff",
        "fail" if len(errors) > before_errors else "pass",
        (
            "AIRA production handoff declares manifest dispatch and reproduction gate inputs."
            if len(errors) == before_errors
            else "AIRA production handoff failed manifest or gate input checks."
        ),
    )


def validate_result_bundle(bundle_path: str | Path) -> BundleValidationResult:
    """Validate the minimum ARA result bundle contract."""
    path = Path(bundle_path).expanduser().resolve()
    errors: list[str] = []
    warnings: list[str] = []
    metadata: dict[str, Any] = {}
    files: dict[str, dict[str, Any]] = {}
    checks: list[dict[str, str]] = []
    bundle_type = ""
    strict_ecosystem_bundle = False
    bundle_manifest_payload: dict[str, Any] = {}
    declared_artifact_ids: set[str] = set()
    declared_artifact_refs: set[str] | None = None
    artifact_details: dict[str, dict[str, Any]] = {}

    if not path.exists():
        _check(checks, "bundle_path", "fail", "Bundle path does not exist.")
        return BundleValidationResult(
            path=path,
            valid=False,
            errors=[f"Bundle path does not exist: {path}"],
            checks=checks,
        )
    if not path.is_dir():
        _check(checks, "bundle_path", "fail", "Bundle path is not a directory.")
        return BundleValidationResult(
            path=path,
            valid=False,
            errors=[f"Bundle path is not a directory: {path}"],
            checks=checks,
        )

    _check(checks, "bundle_path", "pass", "Bundle path exists and is a directory.")
    files = {relative: _file_report(path, relative) for relative in REQUIRED_BUNDLE_FILES}
    for legacy_relative in LEGACY_BUNDLE_FILE_ALIASES.values():
        files[legacy_relative] = _file_report(path, legacy_relative)

    missing_required: list[str] = []
    for relative in REQUIRED_BUNDLE_FILES:
        file_path = path / relative
        legacy_relative = LEGACY_BUNDLE_FILE_ALIASES.get(relative)
        legacy_path = path / legacy_relative if legacy_relative else None
        if not file_path.exists():
            if legacy_path is not None and legacy_path.is_file():
                warnings.append(f"{legacy_relative} is accepted as a legacy alias; prefer {relative}.")
                continue
            errors.append(f"Missing required bundle file: {relative}")
            missing_required.append(relative)
        elif not file_path.is_file():
            errors.append(f"Required bundle file is not a file: {relative}")
            missing_required.append(relative)
    _check(
        checks,
        "required_files",
        "fail" if missing_required else "pass",
        (
            "Required bundle files are present."
            if not missing_required
            else "One or more required bundle files are missing or not files."
        ),
    )

    manifest_path = path / "bundle_manifest.json"
    if manifest_path.exists():
        before_errors = len(errors)
        manifest = _read_json(manifest_path, errors)
        if isinstance(manifest, dict):
            bundle_manifest_payload = manifest
            metadata["bundle_manifest"] = manifest
            bundle_type = _required_string(manifest, "bundle_type", "bundle_manifest.json", errors)
            domain = _required_string(manifest, "domain", "bundle_manifest.json", errors)
            created_at = _required_string(manifest, "created_at", "bundle_manifest.json", errors)
            metadata["domain"] = domain or None
            metadata["created_at"] = created_at or None
            if "schema_version" in manifest and not isinstance(manifest["schema_version"], str):
                errors.append("bundle_manifest.json field `schema_version` must be a string when present.")
            if bundle_type and bundle_type not in SUPPORTED_BUNDLE_TYPES:
                warnings.append(
                    f"bundle_manifest.json declares non-standard bundle_type `{bundle_type}`; "
                    f"expected one of {sorted(SUPPORTED_BUNDLE_TYPES)} for ecosystem labs."
                )
            strict_ecosystem_bundle = bundle_type in SUPPORTED_BUNDLE_TYPES
        elif manifest is not None:
            errors.append("bundle_manifest.json must contain a JSON object.")
        _check(
            checks,
            "bundle_manifest",
            "fail" if len(errors) > before_errors else "pass",
            (
                "bundle_manifest.json has required manifest fields."
                if len(errors) == before_errors
                else "bundle_manifest.json failed schema checks."
            ),
        )

    artifact_manifest_path = path / "artifact_manifest.json"
    if artifact_manifest_path.exists():
        before_errors = len(errors)
        artifact_manifest = _read_json(artifact_manifest_path, errors)
        if isinstance(artifact_manifest, dict):
            declared_artifact_ids, declared_artifact_refs, artifact_summaries, artifact_details = _validate_artifact_manifest(
                artifact_manifest,
                bundle_path=path,
                strict=strict_ecosystem_bundle,
                errors=errors,
                warnings=warnings,
            )
            metadata["artifact_count"] = len(artifact_summaries)
            metadata["artifact_ids"] = sorted(declared_artifact_ids)
            metadata["artifacts"] = artifact_summaries
        elif artifact_manifest is not None:
            errors.append("artifact_manifest.json must contain a JSON object.")
        _check(
            checks,
            "artifact_manifest",
            "fail" if len(errors) > before_errors else "pass",
            (
                "artifact_manifest.json declares resolvable artifacts."
                if len(errors) == before_errors
                else "artifact_manifest.json failed artifact checks."
            ),
        )

    claims_path = path / "claims.json"
    if claims_path.exists():
        before_errors = len(errors)
        claims_payload = _read_json(claims_path, errors)
        claim_result = validate_claims_payload(
            claims_payload,
            bundle_type=bundle_type or None,
            artifact_ids=declared_artifact_refs,
            artifact_details=artifact_details,
        )
        errors.extend(claim_result.errors)
        warnings.extend(claim_result.warnings)
        if isinstance(claims_payload, dict):
            claims = claims_payload.get("claims", [])
            metadata["claim_count"] = len(claims) if isinstance(claims, list) else 0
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

    _validate_aira_production_handoff(
        bundle_path=path,
        bundle_type=bundle_type,
        bundle_manifest=bundle_manifest_payload,
        metadata=metadata,
        checks=checks,
        errors=errors,
    )

    drafting_brief_path = path / "drafting_brief.md"
    legacy_writing_brief_path = path / "writing_brief.md"
    active_brief_path = drafting_brief_path if drafting_brief_path.exists() else legacy_writing_brief_path
    active_brief_name = active_brief_path.name
    if drafting_brief_path.exists() and legacy_writing_brief_path.exists():
        warnings.append("writing_brief.md is ignored because canonical drafting_brief.md is present.")
    if active_brief_path.exists() and not active_brief_path.read_text(encoding="utf-8").strip():
        warnings.append(f"{active_brief_name} is empty.")
        _check(checks, "drafting_brief", "warn", f"{active_brief_name} is empty.")
    elif active_brief_path.exists():
        _check(checks, "drafting_brief", "pass", f"{active_brief_name} is non-empty.")

    limitations_path = path / "limitations.md"
    if limitations_path.exists() and not limitations_path.read_text(encoding="utf-8").strip():
        warnings.append("limitations.md is empty; downstream drafting must still state bundle limitations.")
        _check(checks, "limitations", "warn", "limitations.md is empty.")
    elif limitations_path.exists():
        _check(checks, "limitations", "pass", "limitations.md is non-empty.")

    metadata["bundle_type"] = bundle_type or None
    metadata["validation_profile"] = "ecosystem" if strict_ecosystem_bundle else "legacy-compatible"
    metadata["required_files"] = list(REQUIRED_BUNDLE_FILES)
    metadata["canonical_brief_file"] = "drafting_brief.md"
    metadata["legacy_file_aliases"] = dict(LEGACY_BUNDLE_FILE_ALIASES)
    metadata["supported_bundle_types"] = sorted(SUPPORTED_BUNDLE_TYPES)

    return BundleValidationResult(
        path=path,
        valid=not errors,
        errors=errors,
        warnings=warnings,
        metadata=metadata,
        bundle_type=bundle_type or None,
        files=files,
        checks=checks,
    )
