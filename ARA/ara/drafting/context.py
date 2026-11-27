"""Claim-backed drafting context for domain result bundles."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from ara.labs.bundle_ingest import BundleValidationResult, validate_result_bundle
from ara.labs.claim_checker import REPRODUCED_AIRA_STATUSES, VERIFIED_AMRA_STATUSES


CLAIM_DRAFTING_CONTEXT_SCHEMA_VERSION = "ara.claim_backed_drafting_context.v1"

ALLOWED_DIRECT_STATUSES = {"supported", "verified", "reproduced"}
BLOCKED_DIRECT_STATUSES = {
    "blocked",
    "failed",
    "partial",
    "partially_supported",
    "unknown",
    "unsupported",
}


@dataclass(frozen=True)
class ClaimBackedDraftingContext:
    """A conservative input layer for public draft scaffolds.

    ``allowed_claims`` is the only claim list a drafting agent may use for
    candidate manuscript drafts. ``blocked_claims`` remains visible for
    diagnostics and author-facing limitations, but it is not citable material.
    """

    path: Path
    valid: bool
    allowed_claims: list[dict[str, Any]] = field(default_factory=list)
    blocked_claims: list[dict[str, Any]] = field(default_factory=list)
    citation_map: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    artifact_dependencies: list[dict[str, Any]] = field(default_factory=list)
    limitations: dict[str, Any] = field(default_factory=dict)
    drafting_brief: str = ""
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    bundle_type: str | None = None
    validation: dict[str, Any] | None = None
    schema_version: str = CLAIM_DRAFTING_CONTEXT_SCHEMA_VERSION

    @property
    def citable_claims(self) -> list[dict[str, Any]]:
        """Backward-compatible alias used by the bundle-backed pipeline MVP."""

        return self.allowed_claims

    @property
    def reportable(self) -> bool:
        """Return whether the context can be emitted for diagnostics."""

        return bool(self.allowed_claims or self.blocked_claims)

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "schema_version": self.schema_version,
            "path": str(self.path),
            "bundle_type": self.bundle_type,
            "valid": self.valid,
            "claim_count": len(self.allowed_claims) + len(self.blocked_claims),
            "allowed_claim_count": len(self.allowed_claims),
            "blocked_claim_count": len(self.blocked_claims),
            "allowed_claims": list(self.allowed_claims),
            "blocked_claims": list(self.blocked_claims),
            "citation_map": self.citation_map,
            "artifact_dependencies": list(self.artifact_dependencies),
            "limitations": self.limitations,
            "drafting_brief": self.drafting_brief,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "allowed_statuses": [
                "confirmed-with-reproduction",
                "reproduced",
                "supported",
                "verified",
            ],
            "validation": self.validation,
        }
        payload["citable_claim_count"] = payload["allowed_claim_count"]
        payload["citable_claims"] = payload["allowed_claims"]
        return payload


def build_claim_backed_drafting_context(
    result_bundle: str | Path,
    *,
    validation: BundleValidationResult | None = None,
) -> ClaimBackedDraftingContext:
    """Build the safe drafting context for a domain result bundle.

    The builder validates the bundle first, then applies a claim-level allow
    list. Invalid bundles may still produce ``blocked_claims`` so operators can
    see why drafting is unsafe, but invalid bundle state prevents any claim from
    entering ``allowed_claims``.
    """

    bundle_path = Path(result_bundle).expanduser().resolve()
    result_validation = validation or validate_result_bundle(bundle_path)
    validation_payload = result_validation.to_dict()
    errors: list[str] = []
    warnings: list[str] = list(result_validation.warnings)
    allowed_claims: list[dict[str, Any]] = []
    blocked_claims: list[dict[str, Any]] = []

    if not result_validation.valid:
        errors.extend(f"Result bundle invalid: {error}" for error in result_validation.errors)

    drafting_brief = _read_optional_text(
        result_validation.path / "drafting_brief.md",
        warnings,
        fallback_path=result_validation.path / "writing_brief.md",
    )
    bundle_limitations = _read_optional_text(result_validation.path / "limitations.md", warnings)
    artifact_lookup = _artifact_lookup(result_validation)

    claims_payload = _read_json_file(result_validation.path / "claims.json", errors)
    raw_claims = claims_payload.get("claims") if isinstance(claims_payload, dict) else None
    if not isinstance(raw_claims, list):
        errors.append("claims.json must contain a `claims` list for drafting context.")
        return ClaimBackedDraftingContext(
            path=bundle_path,
            valid=False,
            errors=errors,
            warnings=warnings,
            drafting_brief=drafting_brief,
            limitations={"bundle": bundle_limitations, "claims": {}},
            bundle_type=result_validation.bundle_type,
            validation=validation_payload,
        )

    seen_claim_ids: set[str] = set()
    citation_map: dict[str, list[dict[str, Any]]] = {}
    dependency_map: dict[str, dict[str, Any]] = {}
    claim_limitations: dict[str, list[str]] = {}

    for index, claim in enumerate(raw_claims):
        if not isinstance(claim, Mapping):
            blocked_claims.append({"index": index, "reason": "claim is not an object"})
            continue

        normalized = _normalize_claim_for_drafting(index, claim)
        claim_id = normalized.get("claim_id")
        claim_key = claim_id if isinstance(claim_id, str) and claim_id else f"claim[{index}]"
        claim_reasons: list[str] = []

        if not normalized["claim_id"]:
            claim_reasons.append("claim_id is required")
        elif claim_key in seen_claim_ids:
            claim_reasons.append("claim_id duplicates an earlier claim")
        else:
            seen_claim_ids.add(claim_key)

        allowed_by_status, allowance_reason = _claim_allowance(claim)
        if not allowed_by_status:
            claim_reasons.append(allowance_reason)

        artifacts = _resolve_artifacts(normalized["supported_by"], artifact_lookup)
        missing_refs = [
            ref for ref in normalized["supported_by"] if ref not in artifact_lookup and isinstance(ref, str)
        ]
        if missing_refs:
            claim_reasons.append(f"claim references unknown artifacts: {missing_refs}")
        if not artifacts:
            claim_reasons.append("claim has no resolved artifact dependencies")

        if not result_validation.valid:
            claim_reasons.append("result bundle failed validation")

        if claim_reasons:
            blocked = dict(normalized)
            blocked["reason"] = "; ".join(claim_reasons)
            blocked["reasons"] = claim_reasons
            blocked_claims.append(blocked)
            continue

        allowed = dict(normalized)
        allowed["allowed_reason"] = allowance_reason
        allowed_claims.append(allowed)
        citation_map[claim_key] = artifacts
        claim_limitations[claim_key] = list(allowed["limitations"])
        for artifact in artifacts:
            artifact_id = artifact.get("artifact_id") or artifact.get("path")
            if not isinstance(artifact_id, str) or not artifact_id:
                continue
            dependency = dependency_map.setdefault(
                artifact_id,
                {
                    "artifact_id": artifact.get("artifact_id"),
                    "path": artifact.get("path"),
                    "kind": artifact.get("kind"),
                    "description": artifact.get("description"),
                    "claim_ids": [],
                },
            )
            dependency["claim_ids"].append(claim_key)

    if not allowed_claims:
        errors.append(
            "No supported, verified, reproduced, or confirmed-with-reproduction claims are available for drafting."
        )

    return ClaimBackedDraftingContext(
        path=bundle_path,
        valid=(
            result_validation.valid
            and bool(allowed_claims)
            and not any(_is_structural_context_error(error) for error in errors)
        ),
        allowed_claims=allowed_claims,
        blocked_claims=blocked_claims,
        citation_map=citation_map,
        artifact_dependencies=list(dependency_map.values()),
        limitations={"bundle": bundle_limitations, "claims": claim_limitations},
        drafting_brief=drafting_brief,
        errors=errors,
        warnings=warnings,
        bundle_type=result_validation.bundle_type,
        validation=validation_payload,
    )


def _read_json_file(path: Path, errors: list[str]) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        errors.append(f"Could not read JSON file {path.name}: {exc}")
        return None


def _read_optional_text(path: Path, warnings: list[str], *, fallback_path: Path | None = None) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        if fallback_path is not None and fallback_path.exists():
            try:
                return fallback_path.read_text(encoding="utf-8").strip()
            except Exception as exc:
                warnings.append(f"Could not read {fallback_path.name} for drafting context: {exc}")
                return ""
        warnings.append(f"{path.name} is not available for drafting context.")
    except Exception as exc:
        warnings.append(f"Could not read {path.name} for drafting context: {exc}")
    return ""


def _artifact_lookup(validation: BundleValidationResult) -> dict[str, dict[str, Any]]:
    lookup: dict[str, dict[str, Any]] = {}
    artifacts = validation.metadata.get("artifacts", [])
    if not isinstance(artifacts, list):
        return lookup
    for artifact in artifacts:
        if not isinstance(artifact, Mapping):
            continue
        normalized = {
            "artifact_id": artifact.get("artifact_id") if isinstance(artifact.get("artifact_id"), str) else None,
            "path": artifact.get("path") if isinstance(artifact.get("path"), str) else None,
            "kind": artifact.get("kind") if isinstance(artifact.get("kind"), str) else None,
            "description": artifact.get("description") if isinstance(artifact.get("description"), str) else None,
        }
        for key in (normalized["artifact_id"], normalized["path"]):
            if key:
                lookup[key] = normalized
    return lookup


def _resolve_artifacts(refs: list[str], artifact_lookup: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    resolved: list[dict[str, Any]] = []
    seen: set[tuple[str | None, str | None]] = set()
    for ref in refs:
        artifact = artifact_lookup.get(ref)
        if artifact is None:
            continue
        marker = (artifact.get("artifact_id"), artifact.get("path"))
        if marker in seen:
            continue
        seen.add(marker)
        resolved.append(dict(artifact))
    return resolved


def _normalize_claim_for_drafting(index: int, claim: Mapping[str, Any]) -> dict[str, Any]:
    claim_id = claim.get("claim_id", claim.get("id"))
    claim_text = claim.get("claim", claim.get("text"))
    supported_by = claim.get("supported_by", claim.get("supported_artifacts", claim.get("artifacts", [])))
    limitations = claim.get("limitations", [])
    return {
        "index": index,
        "claim_id": claim_id.strip() if isinstance(claim_id, str) and claim_id.strip() else None,
        "claim": claim_text.strip() if isinstance(claim_text, str) and claim_text.strip() else None,
        "status": claim.get("status") if isinstance(claim.get("status"), str) else None,
        "evidence_level": claim.get("evidence_level") if isinstance(claim.get("evidence_level"), str) else None,
        "verification_status": (
            claim.get("verification_status") if isinstance(claim.get("verification_status"), str) else None
        ),
        "reproduction_status": (
            claim.get("reproduction_status") if isinstance(claim.get("reproduction_status"), str) else None
        ),
        "supported_by": _string_list(supported_by),
        "limitations": _string_list(limitations),
    }


def _claim_allowance(claim: Mapping[str, Any]) -> tuple[bool, str]:
    status = _claim_string(claim.get("status"))
    verification_status = _claim_string(claim.get("verification_status"))
    reproduction_status = _claim_string(claim.get("reproduction_status"))

    if status in BLOCKED_DIRECT_STATUSES:
        return False, f"claim status {status!r} is not allowed for drafting"
    if status == "confirmed":
        if reproduction_status in REPRODUCED_AIRA_STATUSES:
            return True, "confirmed-with-reproduction"
        return False, "confirmed claims require reproduced reproduction_status"
    if status in ALLOWED_DIRECT_STATUSES:
        return True, status
    if verification_status in VERIFIED_AMRA_STATUSES:
        return True, "verified"
    if reproduction_status in REPRODUCED_AIRA_STATUSES and status == "reproduced":
        return True, "reproduced"
    return False, "claim status is not supported, verified, reproduced, or confirmed-with-reproduction"


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def _claim_string(value: Any) -> str:
    return value.strip().lower() if isinstance(value, str) else ""


def _is_structural_context_error(error: str) -> bool:
    return error.startswith("Could not read") or "must contain a `claims` list" in error
