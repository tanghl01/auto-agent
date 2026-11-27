"""Claim/evidence scoring for top-venue manuscript readiness.

This module scores claims from validated result bundles and emits
machine-readable gates for formal manuscript writing and submission readiness.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Mapping

from ara.contribution_model import (
    ContributionAlignment,
    ContributionModelResult,
    SUFFICIENCY_RANK,
    build_contribution_model,
)
from ara.release.status import evaluate_release_completion_status
from ara.top_venue_profiles import DomainProfile, VenueProfile


CLAIM_EVIDENCE_SCORE_SCHEMA_VERSION = "ara.claim_evidence_score.v1"
CLAIM_EVIDENCE_SCORING_SCHEMA_VERSION = "ara.claim_evidence_scoring.v1"
REFERENCE_AUDIT_STATUS_SCHEMA_VERSION = "ara.reference_audit_status.v1"
RELEASE_READINESS_SCHEMA_VERSION = "ara.release_reproduction_readiness.v1"

PASSING_REFERENCE_STATUSES = {"pass", "passed", "valid", "verified", "complete", "completed"}
PASSING_RELEASE_STATUSES = {"completed", "pass", "passed", "ready_for_release"}


@dataclass(frozen=True)
class ClaimEvidenceScore:
    claim_id: str
    claim_text: str
    role: str
    domain: str
    target_venue: str
    contribution_type: str
    evidence_refs: list[str]
    field_specific_evidence: list[str]
    required_evidence: list[str]
    satisfied_evidence: list[str]
    missing_evidence: list[str]
    evidence_level: str
    venue_sufficiency: str
    prior_art_risk: str
    reference_audit_status: str
    release_reproduction_status: str
    allowed_in_public_draft: bool
    allowed_in_private_manuscript: bool
    manuscript_destination: str
    blockers: list[str] = field(default_factory=list)
    reviewer_risks: list[str] = field(default_factory=list)
    required_author_decisions: list[str] = field(default_factory=list)
    schema_version: str = CLAIM_EVIDENCE_SCORE_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ClaimEvidenceScoringResult:
    topic: str
    domain: DomainProfile
    venue: VenueProfile
    contribution_model: ContributionModelResult
    claim_scores: list[ClaimEvidenceScore]
    gates: dict[str, Any]
    reference_audit: dict[str, Any]
    release_reproduction_readiness: dict[str, Any]
    summary: dict[str, Any]
    output_files: dict[str, str] = field(default_factory=dict)
    schema_version: str = CLAIM_EVIDENCE_SCORING_SCHEMA_VERSION

    @property
    def private_handoff_ready(self) -> bool:
        return bool(self.summary.get("private_handoff_ready"))

    @property
    def release_ready(self) -> bool:
        return bool(self.summary.get("release_ready"))

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "topic": self.topic,
            "domain_profile": self.domain.to_dict(),
            "venue_profile": self.venue.to_dict(),
            "claim_scores": [score.to_dict() for score in self.claim_scores],
            "gates": self.gates,
            "reference_audit": self.reference_audit,
            "release_reproduction_readiness": self.release_reproduction_readiness,
            "summary": self.summary,
            "private_handoff_ready": self.private_handoff_ready,
            "release_ready": self.release_ready,
            "formal_manuscript_generated": False,
            "public_ara_formal_manuscript_generated": False,
            "private_manuscript_imports": False,
            "output_files": dict(self.output_files),
            "contribution_model": self.contribution_model.to_dict(),
        }


def score_claim_evidence(
    result_bundle: str | Path,
    *,
    topic: str | None = None,
    domain_id: str | None = None,
    venue_id: str = "generic_top_tier",
    metadata_path: str | Path | None = None,
    memory_path: str | Path | None = None,
    reference_audit_path: str | Path | None = None,
    reference_audit: Mapping[str, Any] | None = None,
    release_bundle: str | Path | None = None,
) -> ClaimEvidenceScoringResult:
    """Score citable claims against venue, evidence, reference, and release gates."""

    contribution = build_contribution_model(
        result_bundle,
        topic=topic,
        domain_id=domain_id,
        venue_id=venue_id,
        metadata_path=metadata_path,
        memory_path=memory_path,
    )
    ref_status = normalize_reference_audit(reference_audit_path=reference_audit_path, reference_audit=reference_audit)
    release_status = evaluate_release_reproduction_readiness(release_bundle)

    scores = [
        _score_alignment(
            alignment,
            contribution=contribution,
            reference_audit=ref_status,
            release_readiness=release_status,
        )
        for alignment in contribution.contribution_alignment
    ]
    gates = _quality_gates(contribution, scores, ref_status, release_status)
    summary = _summary(contribution, scores, gates, ref_status, release_status)
    return ClaimEvidenceScoringResult(
        topic=contribution.topic,
        domain=contribution.domain,
        venue=contribution.venue,
        contribution_model=contribution,
        claim_scores=scores,
        gates=gates,
        reference_audit=ref_status,
        release_reproduction_readiness=release_status,
        summary=summary,
    )


def build_claim_evidence_scores(
    result_bundle: str | Path,
    **kwargs: Any,
) -> ClaimEvidenceScoringResult:
    """Compatibility alias for callers that use the artifact name."""

    return score_claim_evidence(result_bundle, **kwargs)


def write_claim_evidence_score_artifacts(
    result: ClaimEvidenceScoringResult,
    output_dir: str | Path,
) -> ClaimEvidenceScoringResult:
    """Write public evidence-scoring artifacts for private handoff."""

    out = Path(output_dir).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    output_files = {
        "claim_evidence_scores.json": str(out / "claim_evidence_scores.json"),
        "evidence_score_summary.json": str(out / "evidence_score_summary.json"),
        "claim_evidence_scores.md": str(out / "claim_evidence_scores.md"),
    }
    written = ClaimEvidenceScoringResult(
        topic=result.topic,
        domain=result.domain,
        venue=result.venue,
        contribution_model=result.contribution_model,
        claim_scores=result.claim_scores,
        gates=result.gates,
        reference_audit=result.reference_audit,
        release_reproduction_readiness=result.release_reproduction_readiness,
        summary=result.summary,
        output_files=output_files,
    )
    (out / "claim_evidence_scores.json").write_text(
        json.dumps(written.to_dict(), indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (out / "evidence_score_summary.json").write_text(
        json.dumps(written.summary, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (out / "claim_evidence_scores.md").write_text(render_claim_evidence_scores(written), encoding="utf-8")
    return written


def normalize_reference_audit(
    *,
    reference_audit_path: str | Path | None = None,
    reference_audit: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Normalize optional reference-audit input to a small gate payload."""

    errors: list[str] = []
    payload: Mapping[str, Any] | None = reference_audit
    source = "inline" if reference_audit is not None else "not_provided"
    if reference_audit_path is not None:
        path = Path(reference_audit_path).expanduser()
        source = str(path)
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, Mapping):
                payload = loaded
            else:
                errors.append("Reference audit JSON root must be an object.")
        except Exception as exc:
            errors.append(f"Could not read reference audit: {exc}")

    if payload is None:
        return {
            "schema_version": REFERENCE_AUDIT_STATUS_SCHEMA_VERSION,
            "status": "pending",
            "passed": False,
            "source": source,
            "declared_reference_count": 0,
            "cited_reference_count": 0,
            "live_verification_required": True,
            "errors": errors,
            "warnings": ["reference_audit_not_provided"],
        }

    status = str(payload.get("status") or payload.get("decision") or "").strip().lower()
    summary = payload.get("summary") if isinstance(payload.get("summary"), Mapping) else {}
    declared = _int(summary.get("declared_reference_count", payload.get("declared_reference_count")))
    cited = _int(summary.get("cited_reference_count", payload.get("cited_reference_count")))
    require_live = bool(
        summary.get("require_live_verification", payload.get("require_live_verification", False))
        or summary.get("needs_live_verification", payload.get("needs_live_verification", False))
    )
    missing = _string_list(payload.get("missing_references"))
    unused = _string_list(payload.get("unused_references"))
    passed = status in PASSING_REFERENCE_STATUSES and not require_live and not missing and not errors
    normalized_status = "pass" if passed else (status or "pending")
    warnings = list(_string_list(payload.get("warnings")))
    if require_live:
        warnings.append("reference_live_verification_required")
    if unused:
        warnings.append("unused_candidate_references")
    return {
        "schema_version": REFERENCE_AUDIT_STATUS_SCHEMA_VERSION,
        "status": normalized_status,
        "passed": passed,
        "source": source,
        "declared_reference_count": declared,
        "cited_reference_count": cited,
        "live_verification_required": require_live,
        "missing_references": missing,
        "unused_references": unused,
        "errors": errors + _string_list(payload.get("errors")),
        "warnings": _dedupe(warnings),
    }


def evaluate_release_reproduction_readiness(release_bundle: str | Path | None = None) -> dict[str, Any]:
    if release_bundle is None:
        return {
            "schema_version": RELEASE_READINESS_SCHEMA_VERSION,
            "status": "missing_release_bundle",
            "passed": False,
            "release_bundle": None,
            "project_completion_allowed": False,
            "errors": ["release_bundle_not_provided"],
            "warnings": [],
        }
    path = Path(release_bundle).expanduser()
    try:
        result = evaluate_release_completion_status(path)
        payload = result.to_dict()
        status = str(payload.get("status") or "")
        passed = bool(payload.get("project_completion_allowed")) and status in PASSING_RELEASE_STATUSES
        return {
            "schema_version": RELEASE_READINESS_SCHEMA_VERSION,
            "status": status,
            "passed": passed,
            "release_bundle": str(path),
            "project_completion_allowed": bool(payload.get("project_completion_allowed")),
            "errors": list(payload.get("errors") or []),
            "warnings": list(payload.get("warnings") or []),
            "checks": list(payload.get("checks") or []),
            "metadata": dict(payload.get("metadata") or {}),
        }
    except Exception as exc:
        return {
            "schema_version": RELEASE_READINESS_SCHEMA_VERSION,
            "status": "error",
            "passed": False,
            "release_bundle": str(path),
            "project_completion_allowed": False,
            "errors": [str(exc)],
            "warnings": [],
        }


def render_claim_evidence_scores(result: ClaimEvidenceScoringResult) -> str:
    lines = [
        f"# Claim Evidence Scores: {result.topic}",
        "",
        f"- Domain: `{result.domain.domain_id}`",
        f"- Venue: `{result.venue.venue_id}`",
        f"- Private handoff ready: `{str(result.private_handoff_ready).lower()}`",
        f"- Release ready: `{str(result.release_ready).lower()}`",
        "- Formal manuscript generated in public ARA: `false`",
        "",
        "| Claim | Role | Evidence Level | Venue Sufficiency | Private Manuscript | Blockers |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for score in result.claim_scores:
        lines.append(
            "| "
            + " | ".join(
                [
                    score.claim_id,
                    score.role,
                    score.evidence_level,
                    score.venue_sufficiency,
                    str(score.allowed_in_private_manuscript).lower(),
                    _join_cell(score.blockers),
                ]
            )
            + " |"
        )
    if not result.claim_scores:
        lines.append("| none | main_contribution | insufficient | insufficient | false | validated claim unavailable |")
    lines.append("")
    return "\n".join(lines)


def _score_alignment(
    alignment: ContributionAlignment,
    *,
    contribution: ContributionModelResult,
    reference_audit: dict[str, Any],
    release_readiness: dict[str, Any],
) -> ClaimEvidenceScore:
    evidence_level = _evidence_level(alignment, contribution)
    prior_art_risk = _prior_art_risk(alignment, contribution)
    evidence_refs = _evidence_refs(alignment, contribution)
    blockers: list[str] = []
    threshold = contribution.venue.contribution_thresholds.get(alignment.role, "sufficient")
    if SUFFICIENCY_RANK.get(alignment.venue_sufficiency, 0) < SUFFICIENCY_RANK.get(threshold, 2):
        blockers.append("venue_sufficiency_below_threshold")
    if evidence_level == "insufficient":
        blockers.append("field_evidence_insufficient")
    if prior_art_risk == "high":
        blockers.append("prior_art_risk_high")
    if not reference_audit.get("passed"):
        blockers.append("reference_audit_pending_or_failed")
    if not release_readiness.get("passed"):
        blockers.append("release_reproduction_not_ready")

    allowed = (
        alignment.allowed_in_private_manuscript
        and "venue_sufficiency_below_threshold" not in blockers
        and "field_evidence_insufficient" not in blockers
        and "prior_art_risk_high" not in blockers
    )
    destination = "private_main_text" if allowed else "limitations_or_deepening_queue"
    reviewer_risks = _reviewer_risks(alignment, prior_art_risk, reference_audit, release_readiness)
    return ClaimEvidenceScore(
        claim_id=alignment.claim_id,
        claim_text=alignment.claim,
        role=alignment.role,
        domain=contribution.domain.domain_id,
        target_venue=contribution.venue.venue_id,
        contribution_type=alignment.contribution_type,
        evidence_refs=evidence_refs,
        field_specific_evidence=[
            item for item in alignment.current_evidence if item in set(contribution.domain.evidence_types)
        ],
        required_evidence=list(alignment.required_evidence),
        satisfied_evidence=list(alignment.satisfied_evidence),
        missing_evidence=list(alignment.missing_evidence),
        evidence_level=evidence_level,
        venue_sufficiency=alignment.venue_sufficiency,
        prior_art_risk=prior_art_risk,
        reference_audit_status=str(reference_audit.get("status") or "pending"),
        release_reproduction_status=str(release_readiness.get("status") or "missing_release_bundle"),
        allowed_in_public_draft=alignment.allowed_in_public_draft,
        allowed_in_private_manuscript=allowed,
        manuscript_destination=destination,
        blockers=blockers,
        reviewer_risks=reviewer_risks,
        required_author_decisions=list(alignment.required_author_decisions),
    )


def _quality_gates(
    contribution: ContributionModelResult,
    scores: list[ClaimEvidenceScore],
    reference_audit: dict[str, Any],
    release_readiness: dict[str, Any],
) -> dict[str, Any]:
    main_scores = [score for score in scores if score.role == "main_contribution"]
    venue_fit_passed = not any(risk.risk_id == "venue_field_mismatch" for risk in contribution.venue_mismatch_risks)
    contribution_passed = bool(main_scores) and all(
        score.allowed_in_private_manuscript for score in main_scores
    )
    evidence_passed = bool(main_scores) and all(
        score.evidence_level != "insufficient" and score.venue_sufficiency in {"sufficient", "strong"}
        for score in main_scores
    )
    prior_art_passed = all(score.prior_art_risk != "high" for score in main_scores)
    submission_items = contribution.required_submission_items
    submission_blockers = [
        item.item_id for item in submission_items if item.blocking_if_missing and "pending" in item.status
    ]
    return {
        "venue_fit_gate": _gate("pass" if venue_fit_passed else "fail", "Target venue field matches the bundle domain."),
        "contribution_strength_gate": _gate(
            "pass" if contribution_passed else "fail",
            "Main contribution claims meet the modeled venue threshold.",
        ),
        "evidence_sufficiency_gate": _gate(
            "pass" if evidence_passed else "fail",
            "Main claims have sufficient field-specific evidence.",
        ),
        "prior_art_gate": _gate(
            "pass" if prior_art_passed else "warning",
            "Prior-art risk is recorded and below the high-risk threshold.",
        ),
        "reference_integrity_gate": _gate(
            "pass" if reference_audit.get("passed") else "warning",
            "Reference audit has passed or remains pending for the private workspace.",
        ),
        "reproduction_release_gate": _gate(
            "pass" if release_readiness.get("passed") else "warning",
            "Release/reproduction readiness is available before public release.",
        ),
        "submission_checklist_gate": _gate(
            "pass" if not submission_blockers else "warning",
            "Submission checklist items are tracked for private or author completion.",
            blockers=submission_blockers,
        ),
    }


def _summary(
    contribution: ContributionModelResult,
    scores: list[ClaimEvidenceScore],
    gates: dict[str, Any],
    reference_audit: dict[str, Any],
    release_readiness: dict[str, Any],
) -> dict[str, Any]:
    allowed_private = [score for score in scores if score.allowed_in_private_manuscript]
    main_claims = [score for score in scores if score.role == "main_contribution"]
    release_ready = bool(reference_audit.get("passed")) and bool(release_readiness.get("passed"))
    private_handoff_ready = bool(allowed_private) and all(
        gates[name]["status"] == "pass"
        for name in ["venue_fit_gate", "contribution_strength_gate", "evidence_sufficiency_gate"]
    )
    return {
        "topic": contribution.topic,
        "domain_id": contribution.domain.domain_id,
        "venue_id": contribution.venue.venue_id,
        "claim_count": len(scores),
        "main_claim_count": len(main_claims),
        "private_manuscript_allowed_claim_count": len(allowed_private),
        "public_draft_allowed_claim_count": sum(1 for score in scores if score.allowed_in_public_draft),
        "blocked_claim_count": len(scores) - len(allowed_private),
        "private_handoff_ready": private_handoff_ready,
        "release_ready": release_ready and private_handoff_ready,
        "formal_manuscript_generated": False,
        "pointer_only_private_handoff": True,
        "blocking_claim_ids": [score.claim_id for score in scores if not score.allowed_in_private_manuscript],
        "release_blockers": [] if release_ready else ["reference_audit_or_release_reproduction_not_ready"],
    }


def _evidence_level(alignment: ContributionAlignment, contribution: ContributionModelResult) -> str:
    signals = set(alignment.current_evidence)
    claim = _claim_by_id(contribution, alignment.claim_id)
    reproduction_status = str(claim.get("reproduction_status") or "").lower()
    status = str(claim.get("status") or "").lower()
    declared_level = str(claim.get("evidence_level") or "").lower().replace("-", "_")
    if declared_level in {
        "confirmed_with_reproduction",
        "machine_verified",
        "supported_by_bundle",
        "artifact_supported",
    }:
        return declared_level
    if (
        "reproduced_or_confirmed_result" in signals
        or reproduction_status in {"reproduced", "confirmed", "confirmed-with-reproduction"}
    ):
        return "confirmed_with_reproduction"
    if (
        "formal_verification" in signals
        or "machine_checked_result" in signals
        or str(claim.get("verification_status") or "").lower() in {"verified", "checked", "lean_verified"}
    ):
        return "machine_verified"
    if status in {"supported", "confirmed", "verified", "reproduced"} and alignment.satisfied_evidence:
        return "supported_by_bundle"
    if alignment.satisfied_evidence:
        return "artifact_supported"
    return "insufficient"


def _prior_art_risk(alignment: ContributionAlignment, contribution: ContributionModelResult) -> str:
    novelty = contribution.literature.get("novelty_assessment")
    decision = novelty.get("decision") if isinstance(novelty, Mapping) else None
    paper_count = _int(contribution.literature.get("paper_count"))
    if decision == "reject":
        return "high"
    if decision == "revise" or paper_count < 2:
        return "medium"
    if not alignment.prior_art_contrast:
        return "medium"
    return "low"


def _evidence_refs(alignment: ContributionAlignment, contribution: ContributionModelResult) -> list[str]:
    refs: list[str] = []
    for artifact in contribution.context.citation_map.get(alignment.claim_id, []):
        path = artifact.get("path")
        if path:
            refs.append(f"result_bundle:{path}")
    return refs


def _claim_by_id(contribution: ContributionModelResult, claim_id: str) -> dict[str, Any]:
    for claim in contribution.context.allowed_claims:
        if str(claim.get("claim_id") or "") == claim_id:
            return claim
    return {}


def _reviewer_risks(
    alignment: ContributionAlignment,
    prior_art_risk: str,
    reference_audit: dict[str, Any],
    release_readiness: dict[str, Any],
) -> list[str]:
    risks: list[str] = []
    if alignment.missing_evidence:
        risks.append("missing_or_partial_field_evidence")
    if prior_art_risk != "low":
        risks.append(f"prior_art_risk_{prior_art_risk}")
    if not reference_audit.get("passed"):
        risks.append("reference_integrity_unresolved")
    if not release_readiness.get("passed"):
        risks.append("release_reproduction_unresolved")
    return risks


def _gate(status: str, message: str, *, blockers: list[str] | None = None) -> dict[str, Any]:
    return {
        "status": status,
        "passed": status == "pass",
        "message": message,
        "blockers": list(blockers or []),
    }


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _dedupe(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


def _join_cell(values: list[str]) -> str:
    return "<br>".join(str(value) for value in values) if values else "none"
