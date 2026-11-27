"""Completion status evaluation for ARA release bundles."""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from ara.release.bundle import DEFAULT_RELEASE_PATHS, ReleaseValidationResult, validate_release_bundle
from ara.reproduction.agent import PASSING_STATUSES, IsolatedReproductionAgent
from ara.labs.claim_checker import REPRODUCED_AIRA_STATUSES, SUPPORTIVE_STATUSES
from ara.drafting.context import build_claim_backed_drafting_context


RELEASE_COMPLETION_SCHEMA_VERSION = "ara.release_completion_status.v1"
PROJECT_COMPLETION_SCHEMA_VERSION = "ara.project_completion_status.v1"
COMPLETION_STATUSES = {"completed", "blocked", "failed", "needs_reproduction"}


@dataclass(frozen=True)
class ReleaseCompletionResult:
    """Project completion decision backed by a structural release bundle."""

    path: Path
    status: str
    release_bundle_valid: bool
    project_completion_allowed: bool = False
    reasons: list[dict[str, str]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    checks: list[dict[str, str]] = field(default_factory=list)
    release_validation: ReleaseValidationResult | None = None
    reproduction_status: dict[str, Any] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    schema_version: str = RELEASE_COMPLETION_SCHEMA_VERSION

    @property
    def completed(self) -> bool:
        return self.status == "completed"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "path": str(self.path),
            "status": self.status,
            "completed": self.completed,
            "project_completion_allowed": self.project_completion_allowed,
            "release_bundle_valid": self.release_bundle_valid,
            "reasons": list(self.reasons),
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "checks": list(self.checks),
            "reproduction_status": self.reproduction_status,
            "release_validation": self.release_validation.to_dict() if self.release_validation else None,
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class ProjectCompletionStatusResult:
    """Project completion decision backed by a release bundle."""

    release_bundle: Path
    status: str
    project_completion_allowed: bool
    release_completion: ReleaseCompletionResult
    reasons: list[dict[str, str]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    checks: list[dict[str, str]] = field(default_factory=list)
    reproduction_gate: dict[str, Any] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    schema_version: str = PROJECT_COMPLETION_SCHEMA_VERSION

    @property
    def completed(self) -> bool:
        return self.status == "completed" and self.project_completion_allowed

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "release_bundle": str(self.release_bundle),
            "status": self.status,
            "completed": self.completed,
            "project_completion_allowed": self.project_completion_allowed,
            "reasons": list(self.reasons),
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "checks": list(self.checks),
            "reproduction_gate": self.reproduction_gate,
            "release_completion": self.release_completion.to_dict(),
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class _ProductionReproductionGateResult:
    status: str
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    checks: list[dict[str, str]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return self.status == "pass"

    @property
    def stale(self) -> bool:
        return self.status == "stale"

    @property
    def inconsistent(self) -> bool:
        return self.status == "inconsistent"

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "passed": self.passed,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "checks": list(self.checks),
            "metadata": dict(self.metadata),
        }


def evaluate_release_completion_status(release_path: str | Path) -> ReleaseCompletionResult:
    """Evaluate whether a release bundle allows project completion."""

    path = Path(release_path).expanduser().resolve()
    validation = validate_release_bundle(path)
    status_payload, status_errors, status_path = _load_reproduction_status(path, validation)

    reasons: list[dict[str, str]] = []
    errors: list[str] = []
    warnings = list(validation.warnings)
    checks: list[dict[str, str]] = []
    metadata: dict[str, Any] = {
        "completion_statuses": sorted(COMPLETION_STATUSES),
        "passing_reproduction_statuses": sorted(PASSING_STATUSES),
        "reproduction_status_path": str(status_path) if status_path else None,
    }

    if validation.valid:
        _add_reason(
            reasons,
            checks,
            "release_bundle_valid",
            "pass",
            "Release bundle passed structural validation.",
        )
    else:
        message = "Release bundle failed structural validation."
        errors.extend(validation.errors)
        _add_reason(reasons, checks, "release_bundle_valid", "fail", message)

    if status_payload is None:
        errors.extend(status_errors)
        for message in status_errors:
            _add_reason(reasons, checks, "reproduction_status_available", "fail", message)
        status = "needs_reproduction" if _needs_reproduction(status_errors, validation.errors) else "blocked"
        if status == "needs_reproduction":
            _add_reason(
                reasons,
                checks,
                "independent_reproduction_required",
                "fail",
                "A project cannot complete until independent reproduction status is available.",
            )
        return ReleaseCompletionResult(
            path=path,
            status=status,
            release_bundle_valid=validation.valid,
            reasons=reasons,
            errors=_dedupe(errors),
            warnings=warnings,
            checks=checks,
            release_validation=validation,
            reproduction_status=None,
            metadata=metadata,
        )

    status_summary = _status_summary(status_payload)
    metadata["reproduction_status"] = dict(status_summary)
    decision_status, decision_errors = _decide_reproduction_status(status_payload)
    if decision_status == "needs_reproduction":
        errors.extend(decision_errors)
        _add_reason(
            reasons,
            checks,
            "independent_reproduction_required",
            "fail",
            "Independent reproduction status is incomplete and must be regenerated.",
        )
        return ReleaseCompletionResult(
            path=path,
            status="needs_reproduction",
            release_bundle_valid=validation.valid,
            reasons=reasons,
            errors=_dedupe(errors),
            warnings=warnings,
            checks=checks,
            release_validation=validation,
            reproduction_status=status_summary,
            metadata=metadata,
        )

    if not validation.valid:
        _add_reason(
            reasons,
            checks,
            "release_completion_blocked",
            "fail",
            "Project completion is blocked until the release bundle validates structurally.",
        )
        return ReleaseCompletionResult(
            path=path,
            status="blocked",
            release_bundle_valid=False,
            reasons=reasons,
            errors=_dedupe(errors),
            warnings=warnings,
            checks=checks,
            release_validation=validation,
            reproduction_status=status_summary,
            metadata=metadata,
        )

    errors.extend(decision_errors)
    production_gate: _ProductionReproductionGateResult | None = None
    if validation.valid:
        production_gate = _evaluate_production_reproduction_gate(
            release_root=path,
            validation=validation,
            status_payload=status_payload,
        )
        metadata["production_reproduction_gate"] = production_gate.to_dict()
        checks.extend(production_gate.checks)
        warnings.extend(production_gate.warnings)

    if decision_status == "completed" and production_gate is not None and not production_gate.passed:
        errors.extend(production_gate.errors)
        if production_gate.stale:
            _add_reason(
                reasons,
                checks,
                "independent_reproduction_stale",
                "fail",
                "Stored independent reproduction status is stale relative to the release bundle.",
            )
            status = "needs_reproduction"
        elif production_gate.inconsistent:
            _add_reason(
                reasons,
                checks,
                "supported_claims_inconsistent",
                "fail",
                "Supported claims are not consistently backed by current independent reproduction checks.",
            )
            status = "blocked"
        else:
            _add_reason(
                reasons,
                checks,
                "independent_reproduction_failed",
                "fail",
                "Current independent reproduction evaluation did not allow project completion.",
            )
            status = "failed"
        return ReleaseCompletionResult(
            path=path,
            status=status,
            release_bundle_valid=True,
            project_completion_allowed=False,
            reasons=reasons,
            errors=_dedupe(errors),
            warnings=warnings,
            checks=checks,
            release_validation=validation,
            reproduction_status=status_summary,
            metadata=metadata,
        )

    if decision_status == "completed":
        _add_reason(
            reasons,
            checks,
            "independent_reproduction_passed",
            "pass",
            "Independent reproduction passed and allows project completion.",
        )
    elif decision_status == "needs_reproduction":
        _add_reason(
            reasons,
            checks,
            "independent_reproduction_required",
            "fail",
            "Independent reproduction status is incomplete and must be regenerated.",
        )
    else:
        _add_reason(
            reasons,
            checks,
            "independent_reproduction_failed",
            "fail",
            "Independent reproduction did not allow project completion.",
        )

    return ReleaseCompletionResult(
        path=path,
        status=decision_status,
        release_bundle_valid=True,
        project_completion_allowed=decision_status == "completed",
        reasons=reasons,
        errors=_dedupe(errors),
        warnings=warnings,
        checks=checks,
        release_validation=validation,
        reproduction_status=status_summary,
        metadata=metadata,
    )


def evaluate_project_completion_status(release_bundle: str | Path) -> ProjectCompletionStatusResult:
    """Evaluate project completion through the release and reproduction gates."""

    release_completion = evaluate_release_completion_status(release_bundle)
    reproduction_gate = release_completion.metadata.get("production_reproduction_gate")
    return ProjectCompletionStatusResult(
        release_bundle=release_completion.path,
        status=release_completion.status,
        project_completion_allowed=release_completion.project_completion_allowed,
        reasons=list(release_completion.reasons),
        errors=list(release_completion.errors),
        warnings=list(release_completion.warnings),
        checks=list(release_completion.checks),
        reproduction_gate=reproduction_gate if isinstance(reproduction_gate, dict) else None,
        release_completion=release_completion,
        metadata={
            "completion_source": "release_bundle",
            "release_bundle_valid": release_completion.release_bundle_valid,
            "release_status_schema_version": release_completion.schema_version,
        },
    )


def _load_reproduction_status(
    release_root: Path,
    validation: ReleaseValidationResult,
) -> tuple[dict[str, Any] | None, list[str], Path | None]:
    release_paths = validation.metadata.get("release_paths")
    relative = DEFAULT_RELEASE_PATHS["reproduction_status"]
    if isinstance(release_paths, dict) and isinstance(release_paths.get("reproduction_status"), str):
        relative = release_paths["reproduction_status"]

    status_path = _member_path(release_root, relative)
    if status_path is None:
        return None, [f"reproduction_status path is not a safe release member: {relative}"], None
    if not status_path.exists():
        return None, [f"reproduction_status.json is missing: {relative}"], status_path
    if not status_path.is_file():
        return None, [f"reproduction_status.json is not a file: {relative}"], status_path
    try:
        payload = json.loads(status_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return None, [f"Could not read JSON file reproduction_status.json: {exc}"], status_path
    if not isinstance(payload, dict):
        return None, ["reproduction_status.json must contain a JSON object."], status_path
    return payload, [], status_path


def _decide_reproduction_status(payload: dict[str, Any]) -> tuple[str, list[str]]:
    errors: list[str] = []
    status = payload.get("status")
    completion_allowed = payload.get("project_completion_allowed")
    validation_valid = payload.get("validation_valid")

    if not isinstance(status, str) or not status.strip():
        errors.append("reproduction_status.json must include a non-empty string status.")
        return "needs_reproduction", errors
    if not isinstance(validation_valid, bool):
        errors.append("reproduction_status.json must include boolean validation_valid.")
        return "needs_reproduction", errors
    if not isinstance(completion_allowed, bool):
        errors.append("reproduction_status.json must include boolean project_completion_allowed.")
        return "needs_reproduction", errors

    if validation_valid is not True:
        errors.append("Independent reproduction validation did not pass.")
    if status not in PASSING_STATUSES:
        errors.append(f"Independent reproduction status {status!r} is not passing.")
    if completion_allowed is not True:
        errors.append("Independent reproduction does not allow project completion.")
    if errors:
        return "failed", errors
    return "completed", []


def _evaluate_production_reproduction_gate(
    *,
    release_root: Path,
    validation: ReleaseValidationResult,
    status_payload: dict[str, Any],
) -> _ProductionReproductionGateResult:
    errors: list[str] = []
    warnings: list[str] = []
    checks: list[dict[str, str]] = []
    metadata: dict[str, Any] = {}

    release_paths = validation.metadata.get("release_paths")
    if not isinstance(release_paths, dict):
        release_paths = dict(DEFAULT_RELEASE_PATHS)

    reproduction_relative = str(release_paths.get("reproduction_bundle") or DEFAULT_RELEASE_PATHS["reproduction_bundle"])
    domain_relative = str(release_paths.get("domain_result_bundle") or DEFAULT_RELEASE_PATHS["domain_result_bundle"])
    reproduction_path = _member_path(release_root, reproduction_relative)
    domain_path = _member_path(release_root, domain_relative)

    if reproduction_path is None or not reproduction_path.is_dir():
        errors.append(f"Embedded reproduction bundle is missing: {reproduction_relative}")
        _add_check(checks, "current_reproduction_bundle", "fail", "Embedded reproduction bundle is not available.")
        return _ProductionReproductionGateResult(status="stale", errors=errors, checks=checks, metadata=metadata)
    _add_check(checks, "current_reproduction_bundle", "pass", "Embedded reproduction bundle is available.")

    reproduction_validation = validation.reproduction_bundle_validation
    if reproduction_validation is None or not reproduction_validation.valid:
        errors.append("Embedded reproduction bundle does not validate.")
        if reproduction_validation is not None:
            errors.extend(reproduction_validation.errors)
        _add_check(checks, "current_reproduction_validation", "fail", "Current reproduction bundle is invalid.")
        return _ProductionReproductionGateResult(status="failed", errors=_dedupe(errors), checks=checks, metadata=metadata)
    _add_check(checks, "current_reproduction_validation", "pass", "Current reproduction bundle validates.")

    with tempfile.TemporaryDirectory(prefix="ara_reproduction_gate_") as temp_dir:
        current = IsolatedReproductionAgent(reproduction_validation, output_dir=temp_dir).run()

    current_summary = {
        "status": current.status,
        "project_completion_allowed": current.project_completion_allowed,
        "result_check_count": len(current.result_checks),
        "errors": list(current.errors),
        "warnings": list(current.warnings),
    }
    metadata["current_reproduction"] = current_summary
    metadata["stored_reproduction"] = _status_summary(status_payload)
    metadata["result_check_ids"] = sorted(
        check["id"] for check in current.result_checks if isinstance(check.get("id"), str)
    )

    freshness_errors = _reproduction_freshness_errors(status_payload, current)
    if freshness_errors:
        errors.extend(freshness_errors)
        _add_check(
            checks,
            "reproduction_status_fresh",
            "fail",
            "Stored reproduction_status.json does not match the current reproduction bundle.",
        )
        return _ProductionReproductionGateResult(
            status="stale",
            errors=_dedupe(errors),
            warnings=warnings,
            checks=checks,
            metadata=metadata,
        )
    _add_check(
        checks,
        "reproduction_status_fresh",
        "pass",
        "Stored reproduction_status.json matches current reproduction checks.",
    )

    if not current.project_completion_allowed:
        errors.append("Current reproduction bundle does not pass independent reproduction.")
        errors.extend(current.errors)
        _add_check(checks, "current_reproduction_run", "fail", "Current reproduction evaluation does not pass.")
        return _ProductionReproductionGateResult(
            status="failed",
            errors=_dedupe(errors),
            warnings=warnings,
            checks=checks,
            metadata=metadata,
        )
    _add_check(checks, "current_reproduction_run", "pass", "Current reproduction evaluation passes.")

    claim_errors, claim_metadata, claim_warnings = _supported_claim_consistency_errors(
        domain_path=domain_path,
        validation=validation,
        current_result_checks=current.result_checks,
    )
    warnings.extend(claim_warnings)
    metadata["supported_claims"] = claim_metadata
    if claim_errors:
        errors.extend(claim_errors)
        _add_check(
            checks,
            "supported_claims_consistent",
            "fail",
            "Supported claims are not consistently backed by independent reproduction.",
        )
        return _ProductionReproductionGateResult(
            status="inconsistent",
            errors=_dedupe(errors),
            warnings=warnings,
            checks=checks,
            metadata=metadata,
        )
    _add_check(
        checks,
        "supported_claims_consistent",
        "pass",
        "Supported claims are consistent with independent reproduction.",
    )

    return _ProductionReproductionGateResult(
        status="pass",
        warnings=warnings,
        checks=checks,
        metadata=metadata,
    )


def _reproduction_freshness_errors(
    status_payload: dict[str, Any],
    current: Any,
) -> list[str]:
    errors: list[str] = []
    stored_status = status_payload.get("status")
    stored_validation_valid = status_payload.get("validation_valid")
    stored_completion_allowed = status_payload.get("project_completion_allowed")

    if stored_status != current.status:
        errors.append("Stored reproduction_status.json status does not match current reproduction evaluation.")
    if stored_validation_valid is not True:
        errors.append("Stored reproduction_status.json validation_valid is not true.")
    if stored_completion_allowed != current.project_completion_allowed:
        errors.append(
            "Stored reproduction_status.json project_completion_allowed does not match current reproduction evaluation."
        )

    stored_checks = status_payload.get("result_checks")
    if not isinstance(stored_checks, list) or not stored_checks:
        errors.append("Stored reproduction_status.json has no result_checks for freshness validation.")
        return errors

    stored_by_id = {
        check.get("id"): check
        for check in stored_checks
        if isinstance(check, dict) and isinstance(check.get("id"), str) and check.get("id")
    }
    current_by_id = {
        check.get("id"): check
        for check in current.result_checks
        if isinstance(check, dict) and isinstance(check.get("id"), str) and check.get("id")
    }
    if set(stored_by_id) != set(current_by_id):
        errors.append("Stored reproduction_status.json result_checks do not match current expected-result ids.")
        return errors

    compared_fields = ("artifact_id", "comparison", "optional", "expected", "status", "actual", "tolerance_id")
    for check_id, current_check in current_by_id.items():
        stored_check = stored_by_id[check_id]
        for field_name in compared_fields:
            if stored_check.get(field_name) != current_check.get(field_name):
                errors.append(
                    f"Stored reproduction_status.json result check {check_id!r} field `{field_name}` is stale."
                )
                break
    return errors


def _supported_claim_consistency_errors(
    *,
    domain_path: Path | None,
    validation: ReleaseValidationResult,
    current_result_checks: list[dict[str, Any]],
) -> tuple[list[str], dict[str, Any], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    metadata: dict[str, Any] = {}
    passing_claim_ids = _passing_reproduction_claim_ids(current_result_checks)
    metadata["passing_reproduction_claim_ids"] = sorted(passing_claim_ids)

    reproduction_claims = _reproduction_claims(validation)
    metadata["reproduction_claim_count"] = len(reproduction_claims)
    checked_reproduction_claim_ids: list[str] = []
    for claim in reproduction_claims:
        claim_id = _string_token(claim, "claim_id", "id")
        status = _string_token(claim, "status")
        reproduction_status = _string_token(claim, "reproduction_status")
        if status not in SUPPORTIVE_STATUSES and reproduction_status not in REPRODUCED_AIRA_STATUSES:
            continue
        if not claim_id:
            errors.append("A supported reproduction claim is missing claim_id.")
            continue
        checked_reproduction_claim_ids.append(claim_id)
        if claim_id not in passing_claim_ids:
            errors.append(
                f"Supported reproduction claim {claim_id!r} has no passing expected-result check in the current gate."
            )
    metadata["checked_reproduction_claim_ids"] = sorted(checked_reproduction_claim_ids)

    if domain_path is None or not domain_path.is_dir():
        errors.append("Domain result bundle is missing; supported claims cannot be checked.")
        metadata["allowed_claim_count"] = 0
        return errors, metadata, warnings

    context = build_claim_backed_drafting_context(domain_path, validation=validation.domain_result_validation)
    metadata["allowed_claim_count"] = len(context.allowed_claims)
    metadata["blocked_claim_count"] = len(context.blocked_claims)
    metadata["allowed_claim_ids"] = [
        claim["claim_id"] for claim in context.allowed_claims if isinstance(claim.get("claim_id"), str)
    ]
    warnings.extend(context.warnings)
    if not context.valid:
        errors.extend(f"Claim-backed drafting context invalid: {error}" for error in context.errors)
    if not context.allowed_claims:
        errors.append("No supported claims are available for project completion.")

    reproduction_backed_claims = [
        claim
        for claim in context.allowed_claims
        if claim.get("allowed_reason") in {"confirmed-with-reproduction", "reproduced"}
        or claim.get("reproduction_status") in REPRODUCED_AIRA_STATUSES
    ]
    metadata["reproduction_backed_allowed_claim_count"] = len(reproduction_backed_claims)
    if reproduction_backed_claims and not passing_claim_ids:
        errors.append("Supported reproduction-backed claims exist but no reproduction checks passed.")
    return _dedupe(errors), metadata, warnings


def _passing_reproduction_claim_ids(result_checks: list[dict[str, Any]]) -> set[str]:
    claim_ids: set[str] = set()
    for check in result_checks:
        if not isinstance(check, dict) or check.get("status") != "pass":
            continue
        claim_id = check.get("claim_id")
        if isinstance(claim_id, str) and claim_id.strip():
            claim_ids.add(claim_id.strip())
    return claim_ids


def _reproduction_claims(validation: ReleaseValidationResult) -> list[dict[str, Any]]:
    reproduction_validation = validation.reproduction_bundle_validation
    if reproduction_validation is None:
        return []
    claims_payload = reproduction_validation.metadata.get("claims")
    claims = claims_payload.get("claims") if isinstance(claims_payload, dict) else []
    return [claim for claim in claims if isinstance(claim, dict)]


def _status_summary(payload: dict[str, Any]) -> dict[str, Any]:
    result_checks = payload.get("result_checks")
    errors = payload.get("errors")
    warnings = payload.get("warnings")
    return {
        "schema_version": payload.get("schema_version") if isinstance(payload.get("schema_version"), str) else None,
        "status": payload.get("status") if isinstance(payload.get("status"), str) else None,
        "validation_valid": payload.get("validation_valid") if isinstance(payload.get("validation_valid"), bool) else None,
        "project_completion_allowed": (
            payload.get("project_completion_allowed")
            if isinstance(payload.get("project_completion_allowed"), bool)
            else None
        ),
        "result_check_count": len(result_checks) if isinstance(result_checks, list) else 0,
        "errors": list(errors) if isinstance(errors, list) else [],
        "warnings": list(warnings) if isinstance(warnings, list) else [],
    }


def _add_reason(
    reasons: list[dict[str, str]],
    checks: list[dict[str, str]],
    code: str,
    status: str,
    message: str,
) -> None:
    reason = {"code": code, "status": status, "message": message}
    reasons.append(reason)
    checks.append({"id": code, "status": status, "message": message})


def _add_check(checks: list[dict[str, str]], check_id: str, status: str, message: str) -> None:
    checks.append({"id": check_id, "status": status, "message": message})


def _string_token(mapping: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = mapping.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _needs_reproduction(status_errors: list[str], validation_errors: list[str]) -> bool:
    messages = [*status_errors, *validation_errors]
    return any("reproduction_status.json" in message for message in messages)


def _member_path(root: Path, relative: str) -> Path | None:
    if not _safe_relative_path(relative):
        return None
    candidate = root / relative
    try:
        candidate.resolve().relative_to(root.resolve())
    except ValueError:
        return None
    return candidate


def _safe_relative_path(value: str) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    path = PurePosixPath(value)
    return not path.is_absolute() and ".." not in path.parts


def _dedupe(messages: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for message in messages:
        if message in seen:
            continue
        seen.add(message)
        unique.append(message)
    return unique
