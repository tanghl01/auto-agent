"""Common claim validation helpers for domain result bundles."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


SUPPORTED_CLAIM_STATUSES = {
    "supported",
    "partial",
    "partially_supported",
    "unsupported",
    "blocked",
    "unknown",
    "verified",
    "confirmed",
    "reproduced",
    "passed",
    "pass",
    "failed",
}
SUPPORTIVE_STATUSES = {
    "supported",
    "partial",
    "partially_supported",
    "verified",
    "confirmed",
    "reproduced",
    "passed",
    "pass",
}
SUPPORTED_EVIDENCE_LEVELS = {"L0", "L1", "L2", "L3", "L4", "L5", "L6"}
VERIFIED_AMRA_STATUSES = {"lean_verified", "formal_verified", "verified", "formalized"}
REPRODUCED_AIRA_STATUSES = {"reproduced", "confirmed", "passed", "pass"}


@dataclass(frozen=True)
class ClaimValidationResult:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def validate_claims_payload(
    payload: Any,
    *,
    bundle_type: str | None = None,
    artifact_ids: set[str] | None = None,
    artifact_details: dict[str, dict[str, Any]] | None = None,
) -> ClaimValidationResult:
    """Validate the shared claims.json shape.

    This is intentionally schema-light. Domain labs may add richer fields, but
    ARA needs a stable minimum before it can quote claims in a paper.
    """
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(payload, dict):
        return ClaimValidationResult(valid=False, errors=["claims.json must contain a JSON object."])

    claims = payload.get("claims")
    if not isinstance(claims, list):
        return ClaimValidationResult(valid=False, errors=["claims.json must contain a `claims` list."])
    if not claims:
        warnings.append("`claims` is empty; ARA has no supported claims to write from this bundle.")

    for index, claim in enumerate(claims):
        prefix = f"claims[{index}]"
        if not isinstance(claim, dict):
            errors.append(f"{prefix} must be an object.")
            continue

        claim_id = _first_present(claim, ["claim_id", "id"])
        claim_text = _first_present(claim, ["claim", "text"])
        status_value = claim.get("status")
        status = status_value.strip() if isinstance(status_value, str) else ""
        artifacts = _first_present(claim, ["supported_by", "supported_artifacts", "artifacts"])
        evidence_level = _optional_string_field(claim, "evidence_level", prefix, errors)
        verification_status = _optional_string_field(claim, "verification_status", prefix, errors)
        reproduction_status = _optional_string_field(claim, "reproduction_status", prefix, errors)

        if not isinstance(claim_id, str) or not claim_id.strip():
            errors.append(f"{prefix}.claim_id is required and must be a non-empty string.")
        if not isinstance(claim_text, str) or not claim_text.strip():
            errors.append(f"{prefix}.claim is required and must be a non-empty string.")
        if not isinstance(status_value, str) or not status:
            errors.append(f"{prefix}.status is required and must be a non-empty string.")
        elif status not in SUPPORTED_CLAIM_STATUSES:
            errors.append(
                f"{prefix}.status must be one of {sorted(SUPPORTED_CLAIM_STATUSES)}, got {status!r}."
            )

        artifact_refs = _validate_artifact_refs(artifacts, prefix, errors)
        if status in SUPPORTIVE_STATUSES and not artifact_refs:
            errors.append(
                f"{prefix}.supported_by must contain at least one supporting artifact for status {status!r}."
            )
        if artifact_ids is not None and artifact_refs:
            missing = sorted(ref for ref in artifact_refs if ref not in artifact_ids)
            if missing:
                errors.append(
                    f"{prefix}.supported_by references artifacts not declared in artifact_manifest.json: {missing}."
                )

        if "limitations" not in claim:
            errors.append(f"{prefix}.limitations is required.")
        elif not isinstance(claim["limitations"], list):
            errors.append(f"{prefix}.limitations must be a list.")
        else:
            for limitation_index, limitation in enumerate(claim["limitations"]):
                if not isinstance(limitation, str) or not limitation.strip():
                    errors.append(f"{prefix}.limitations[{limitation_index}] must be a non-empty string.")
            if not claim["limitations"]:
                warnings.append(f"{prefix}.limitations is empty.")

        if not any([evidence_level, verification_status, reproduction_status]):
            errors.append(
                f"{prefix} must include evidence_level, verification_status, or reproduction_status."
            )

        _validate_domain_claim(
            prefix=prefix,
            bundle_type=str(bundle_type or ""),
            claim_text=str(claim_text or ""),
            status=status,
            artifact_refs=artifact_refs,
            artifact_details=artifact_details or {},
            evidence_level=evidence_level,
            verification_status=verification_status,
            reproduction_status=reproduction_status,
            errors=errors,
        )

    return ClaimValidationResult(valid=not errors, errors=errors, warnings=warnings)


def _first_present(mapping: dict[str, Any], keys: list[str]) -> Any:
    for key in keys:
        if key in mapping:
            return mapping[key]
    return None


def _optional_string_field(mapping: dict[str, Any], key: str, prefix: str, errors: list[str]) -> str:
    value = mapping.get(key)
    if value is None:
        return ""
    if not isinstance(value, str):
        errors.append(f"{prefix}.{key} must be a string when present.")
        return ""
    return value.strip()


def _validate_artifact_refs(value: Any, prefix: str, errors: list[str]) -> list[str]:
    if value is None:
        errors.append(f"{prefix}.supported_by is required.")
        return []
    if not isinstance(value, list):
        errors.append(f"{prefix}.supported_by must be a list.")
        return []
    refs: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            errors.append(f"{prefix}.supported_by[{index}] must be a non-empty string.")
            continue
        refs.append(item.strip())
    return refs


def _validate_domain_claim(
    *,
    prefix: str,
    bundle_type: str,
    claim_text: str,
    status: str,
    artifact_refs: list[str],
    artifact_details: dict[str, dict[str, Any]],
    evidence_level: str,
    verification_status: str,
    reproduction_status: str,
    errors: list[str],
) -> None:
    if bundle_type == "abra_result_bundle":
        if evidence_level and evidence_level not in SUPPORTED_EVIDENCE_LEVELS:
            errors.append(f"{prefix}.evidence_level must be one of {sorted(SUPPORTED_EVIDENCE_LEVELS)}.")
        if status in SUPPORTIVE_STATUSES and _claims_fork_replay(claim_text) and _evidence_rank(evidence_level) < 4:
            errors.append(f"{prefix} claims fork replay reproduction but evidence_level is below L4.")
        if status in SUPPORTIVE_STATUSES and _claims_fork_replay(claim_text) and not _has_replay_artifact(
            artifact_refs, artifact_details
        ):
            errors.append(f"{prefix} claims fork replay reproduction without a replay trace artifact.")

    if bundle_type == "amra_result_bundle":
        if _claims_formal_verification(claim_text) and verification_status not in VERIFIED_AMRA_STATUSES:
            errors.append(f"{prefix} claims Lean/formal verification without a verified verification_status.")
        if verification_status in VERIFIED_AMRA_STATUSES and _claims_natural_language_proof_sketch(claim_text):
            errors.append(f"{prefix} marks a natural-language proof sketch as formally verified.")
        if verification_status in VERIFIED_AMRA_STATUSES and not _has_verified_artifact_ref(artifact_refs):
            errors.append(f"{prefix} marks a formal claim verified without a verified declaration artifact reference.")
        if verification_status in VERIFIED_AMRA_STATUSES and not _has_formal_source_artifact(
            artifact_refs, artifact_details
        ):
            errors.append(f"{prefix} marks a formal claim verified without a Lean/source declaration artifact.")

    if bundle_type == "aira_result_bundle":
        confirmed_statuses = {"confirmed", "verified", "reproduced", "passed", "pass"}
        if status in confirmed_statuses and reproduction_status not in REPRODUCED_AIRA_STATUSES:
            errors.append(f"{prefix} marks an AIRA claim confirmed without a reproduced reproduction_status.")
        elif status in confirmed_statuses and not _has_reproduction_artifact(artifact_refs, artifact_details):
            errors.append(f"{prefix} marks an AIRA claim confirmed without a reproduction status artifact.")
        elif status in SUPPORTIVE_STATUSES and reproduction_status and reproduction_status not in REPRODUCED_AIRA_STATUSES:
            errors.append(
                f"{prefix} marks an AIRA claim supported with reproduction_status={reproduction_status!r}."
            )


def _evidence_rank(evidence_level: str) -> int:
    if evidence_level.startswith("L") and evidence_level[1:].isdigit():
        return int(evidence_level[1:])
    return -1


def _claims_fork_replay(claim_text: str) -> bool:
    text = claim_text.lower()
    return "fork replay" in text or "fork-replay" in text or "fork replayed" in text


def _claims_formal_verification(claim_text: str) -> bool:
    text = claim_text.lower()
    return "lean verified" in text or "formally verified" in text or "formal verification" in text


def _claims_natural_language_proof_sketch(claim_text: str) -> bool:
    text = claim_text.lower()
    return "proof sketch" in text or "informal proof" in text or "natural language proof" in text


def _has_verified_artifact_ref(artifact_refs: list[str]) -> bool:
    return any("verified" in ref.lower() or "lean_build" in ref.lower() for ref in artifact_refs)


def _artifact_tokens(refs: list[str], artifact_details: dict[str, dict[str, Any]]) -> list[str]:
    tokens: list[str] = []
    for ref in refs:
        tokens.append(ref)
        details = artifact_details.get(ref, {})
        for key in ("artifact_id", "path", "kind", "description"):
            value = details.get(key)
            if isinstance(value, str):
                tokens.append(value)
    return [token.lower() for token in tokens]


def _has_replay_artifact(refs: list[str], artifact_details: dict[str, dict[str, Any]]) -> bool:
    tokens = _artifact_tokens(refs, artifact_details)
    return any("replay_trace" in token or "fork_replay" in token or "fork replay" in token for token in tokens)


def _has_formal_source_artifact(refs: list[str], artifact_details: dict[str, dict[str, Any]]) -> bool:
    tokens = _artifact_tokens(refs, artifact_details)
    return any(
        token.endswith(".lean")
        or "theorem_declaration" in token
        or token in {"source", "lean_source", "formal_source"}
        for token in tokens
    )


def _has_reproduction_artifact(refs: list[str], artifact_details: dict[str, dict[str, Any]]) -> bool:
    tokens = _artifact_tokens(refs, artifact_details)
    return any("reproduction_status" in token or "reproduced" in token for token in tokens)
