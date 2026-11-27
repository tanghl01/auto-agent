"""Contribution modeling and venue-fit alignment for top-tier handoff.

This module stays in ARA's public control layer.  It reads only literature /
prior-art metadata, top-venue profiles, and validated result bundles, then emits
alignment and risk artifacts for the formal manuscript workflow.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from ara.drafting.context import ClaimBackedDraftingContext, build_claim_backed_drafting_context
from ara.literature.novelty import assess_idea_text
from ara.literature.prior_art import PaperMetadata, load_paper_metadata, tokenize
from ara.literature.scout import build_literature_report
from ara.top_venue_profiles import (
    ContributionType,
    DeskRejectRisk,
    DomainProfile,
    VenueProfile,
    default_contribution_types,
    default_desk_reject_risks,
    default_required_submission_items,
    get_domain_profile,
    get_venue_profile,
)


CONTRIBUTION_MODEL_SCHEMA_VERSION = "ara.contribution_model.v1"
CONTRIBUTION_ALIGNMENT_SCHEMA_VERSION = "ara.contribution_alignment.v1"
EVIDENCE_GAP_SCHEMA_VERSION = "ara.contribution_evidence_gap.v1"
VENUE_MISMATCH_RISK_SCHEMA_VERSION = "ara.venue_mismatch_risk.v1"
DESK_REJECT_RISK_REPORT_SCHEMA_VERSION = "ara.desk_reject_risk_report.v1"
SUBMISSION_ITEM_STATUS_SCHEMA_VERSION = "ara.required_submission_item_status.v1"

DOMAIN_ALIASES = {
    "formal_math": "mathematics",
    "formal_methods": "mathematics",
    "math": "mathematics",
    "machine_learning": "ai_ml",
    "ml": "ai_ml",
    "security": "blockchain_security",
}

SUFFICIENCY_RANK = {
    "insufficient": 0,
    "borderline": 1,
    "sufficient": 2,
    "strong": 3,
}


@dataclass(frozen=True)
class ContributionAlignment:
    claim_id: str
    claim: str
    role: str
    contribution_type: str
    field: str
    target_venue_family: str
    novelty_basis: list[str]
    required_evidence: list[str]
    current_evidence: list[str]
    satisfied_evidence: list[str]
    missing_evidence: list[str]
    prior_art_contrast: list[dict[str, Any]]
    gap_severity: str
    venue_sufficiency: str
    allowed_in_public_draft: bool
    allowed_in_private_manuscript: bool
    required_author_decisions: list[str]
    schema_version: str = CONTRIBUTION_ALIGNMENT_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class EvidenceGap:
    gap_id: str
    claim_id: str
    contribution_type: str
    missing_evidence: list[str]
    severity: str
    rationale: str
    suggested_followup: list[str]
    schema_version: str = EVIDENCE_GAP_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class VenueMismatchRisk:
    risk_id: str
    category: str
    severity: str
    description: str
    affected_claim_ids: list[str] = field(default_factory=list)
    recommended_actions: list[str] = field(default_factory=list)
    schema_version: str = VENUE_MISMATCH_RISK_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RequiredSubmissionItemStatus:
    item_id: str
    display_name: str
    requirement_level: str
    status: str
    blocking_if_missing: bool
    description: str
    applies_when: list[str]
    evidence_source: str
    schema_version: str = SUBMISSION_ITEM_STATUS_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ContributionModelResult:
    topic: str
    domain: DomainProfile
    venue: VenueProfile
    context: ClaimBackedDraftingContext
    contribution_alignment: list[ContributionAlignment]
    evidence_gaps: list[EvidenceGap]
    venue_mismatch_risks: list[VenueMismatchRisk]
    desk_reject_risk_report: dict[str, Any]
    required_submission_items: list[RequiredSubmissionItemStatus]
    literature: dict[str, Any]
    output_files: dict[str, str] = field(default_factory=dict)
    schema_version: str = CONTRIBUTION_MODEL_SCHEMA_VERSION

    @property
    def private_handoff_ready(self) -> bool:
        return bool(self.contribution_alignment) and not any(
            risk["submission_blocker"] and risk["active"]
            for risk in self.desk_reject_risk_report.get("risks", [])
            if isinstance(risk, dict)
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "topic": self.topic,
            "domain_profile": self.domain.to_dict(),
            "venue_profile": self.venue.to_dict(),
            "bundle_context": self.context.to_dict(),
            "contribution_alignment": [item.to_dict() for item in self.contribution_alignment],
            "evidence_gaps": [item.to_dict() for item in self.evidence_gaps],
            "venue_mismatch_risks": [item.to_dict() for item in self.venue_mismatch_risks],
            "desk_reject_risk_report": self.desk_reject_risk_report,
            "required_submission_items": [item.to_dict() for item in self.required_submission_items],
            "literature": dict(self.literature),
            "private_handoff_ready": self.private_handoff_ready,
            "formal_manuscript_generated": False,
            "public_ara_formal_manuscript_generated": False,
            "private_manuscript_imports": False,
            "output_files": dict(self.output_files),
        }


def build_contribution_model(
    result_bundle: str | Path,
    *,
    topic: str | None = None,
    domain_id: str | None = None,
    venue_id: str = "generic_top_tier",
    metadata_path: str | Path | None = None,
    memory_path: str | Path | None = None,
    papers: tuple[PaperMetadata, ...] | None = None,
) -> ContributionModelResult:
    """Build a deterministic contribution model from public ARA inputs."""

    context = build_claim_backed_drafting_context(result_bundle)
    resolved_domain_id = _resolve_domain_id(domain_id, context)
    domain = get_domain_profile(resolved_domain_id)
    venue = get_venue_profile(venue_id)
    resolved_topic = _resolve_topic(topic, context, domain, venue)
    literature_report = build_literature_report(
        resolved_topic,
        metadata_path=metadata_path,
        memory_path=memory_path,
        papers=papers,
    )
    idea_text = _idea_text(resolved_topic, context, domain, venue)
    novelty = assess_idea_text(
        idea_text,
        topic=resolved_topic,
        metadata_path=metadata_path,
        memory_path=memory_path,
        papers=papers,
    )
    contribution_types = {item.contribution_type: item for item in default_contribution_types()}

    alignments: list[ContributionAlignment] = []
    gaps: list[EvidenceGap] = []
    for index, claim in enumerate(context.allowed_claims):
        contribution_type = _infer_contribution_type(claim, context, domain, contribution_types)
        contribution = contribution_types[contribution_type]
        current_signals = _current_evidence_signals(claim, context, domain)
        required = _required_evidence(contribution, domain)
        satisfied = [item for item in required if _evidence_satisfied(item, current_signals)]
        missing = [item for item in required if item not in satisfied]
        sufficiency = _venue_sufficiency(missing, current_signals, context.valid)
        gap_severity = _gap_severity(missing, len(required), sufficiency)
        prior_art_contrast = _prior_art_contrast(claim, literature_report.to_dict().get("prior_art", []))
        alignment = ContributionAlignment(
            claim_id=str(claim.get("claim_id") or f"claim-{index + 1}"),
            claim=str(claim.get("claim") or ""),
            role="main_contribution" if index == 0 else "supporting_contribution",
            contribution_type=contribution_type,
            field=domain.domain_id,
            target_venue_family=venue.venue_family,
            novelty_basis=list(contribution.novelty_basis),
            required_evidence=required,
            current_evidence=sorted(current_signals),
            satisfied_evidence=satisfied,
            missing_evidence=missing,
            prior_art_contrast=prior_art_contrast,
            gap_severity=gap_severity,
            venue_sufficiency=sufficiency,
            allowed_in_public_draft=context.valid,
            allowed_in_private_manuscript=context.valid and _meets_threshold(sufficiency, venue, "main_contribution"),
            required_author_decisions=_author_decisions(missing, venue, context),
        )
        alignments.append(alignment)
        if missing:
            gaps.append(
                EvidenceGap(
                    gap_id=f"gap-{alignment.claim_id}",
                    claim_id=alignment.claim_id,
                    contribution_type=contribution_type,
                    missing_evidence=missing,
                    severity=gap_severity,
                    rationale=f"{venue.display_name} expects the main contribution to be at least sufficient.",
                    suggested_followup=[_followup_for_gap(item, domain) for item in missing],
                )
            )

    mismatch_risks = _venue_mismatch_risks(domain, venue, alignments, context)
    submission_items = _required_submission_item_statuses(venue, domain, context)
    desk_report = _desk_reject_risk_report(
        risks=default_desk_reject_risks(),
        venue=venue,
        alignments=alignments,
        evidence_gaps=gaps,
        mismatch_risks=mismatch_risks,
        submission_items=submission_items,
        novelty_payload=novelty.to_dict(),
        literature_payload=literature_report.to_dict(),
        context=context,
    )
    literature_payload = {
        "topic": literature_report.topic,
        "metadata_source": literature_report.metadata_source,
        "paper_count": len(literature_report.papers),
        "prior_art": literature_report.to_dict()["prior_art"],
        "novelty_assessment": novelty.to_dict(),
    }
    return ContributionModelResult(
        topic=resolved_topic,
        domain=domain,
        venue=venue,
        context=context,
        contribution_alignment=alignments,
        evidence_gaps=gaps,
        venue_mismatch_risks=mismatch_risks,
        desk_reject_risk_report=desk_report,
        required_submission_items=submission_items,
        literature=literature_payload,
    )


def write_contribution_model_artifacts(
    result: ContributionModelResult,
    output_dir: str | Path,
) -> ContributionModelResult:
    """Write public contribution-model artifacts without manuscript sources."""

    out = Path(output_dir).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    output_files = {
        filename: str(out / filename)
        for filename in [
            "contribution_model.json",
            "contribution_alignment.md",
            "evidence_gaps.md",
            "venue_mismatch_risks.md",
            "desk_reject_risk_report.json",
            "required_submission_items.md",
        ]
    }
    written_result = ContributionModelResult(
        topic=result.topic,
        domain=result.domain,
        venue=result.venue,
        context=result.context,
        contribution_alignment=result.contribution_alignment,
        evidence_gaps=result.evidence_gaps,
        venue_mismatch_risks=result.venue_mismatch_risks,
        desk_reject_risk_report=result.desk_reject_risk_report,
        required_submission_items=result.required_submission_items,
        literature=result.literature,
        output_files=output_files,
    )
    payload = written_result.to_dict()
    files = {
        "contribution_model.json": json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        "contribution_alignment.md": render_contribution_alignment(written_result),
        "evidence_gaps.md": render_evidence_gaps(written_result),
        "venue_mismatch_risks.md": render_venue_mismatch_risks(written_result),
        "desk_reject_risk_report.json": json.dumps(
            written_result.desk_reject_risk_report, indent=2, ensure_ascii=False, sort_keys=True
        )
        + "\n",
        "required_submission_items.md": render_required_submission_items(written_result),
    }
    for filename, content in files.items():
        path = out / filename
        path.write_text(content, encoding="utf-8")
    return written_result


def render_contribution_alignment(result: ContributionModelResult) -> str:
    lines = [
        f"# Contribution Alignment: {result.topic}",
        "",
        f"- Domain: `{result.domain.domain_id}`",
        f"- Venue: `{result.venue.venue_id}`",
        "- Formal manuscript generated in public ARA: `false`",
        "",
        "| Claim | Type | Sufficiency | Gap | Current Evidence | Missing Evidence |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for item in result.contribution_alignment:
        lines.append(
            "| "
            + " | ".join(
                [
                    item.claim_id,
                    item.contribution_type,
                    item.venue_sufficiency,
                    item.gap_severity,
                    _join_cell(item.current_evidence),
                    _join_cell(item.missing_evidence),
                ]
            )
            + " |"
        )
    if not result.contribution_alignment:
        lines.append("| none | none | insufficient | blocking | none | validated claim unavailable |")
    lines.append("")
    return "\n".join(lines)


def render_evidence_gaps(result: ContributionModelResult) -> str:
    lines = ["# Evidence Gaps", ""]
    if not result.evidence_gaps:
        lines.append("No evidence gaps detected by the deterministic contribution model.")
        lines.append("")
        return "\n".join(lines)
    for gap in result.evidence_gaps:
        lines.extend(
            [
                f"## {gap.gap_id}",
                "",
                f"- Claim: `{gap.claim_id}`",
                f"- Severity: `{gap.severity}`",
                f"- Missing evidence: {_join_cell(gap.missing_evidence)}",
                f"- Suggested follow-up: {_join_cell(gap.suggested_followup)}",
                "",
            ]
        )
    return "\n".join(lines)


def render_venue_mismatch_risks(result: ContributionModelResult) -> str:
    lines = ["# Venue Mismatch Risks", ""]
    if not result.venue_mismatch_risks:
        lines.append("No venue mismatch risks detected.")
        lines.append("")
        return "\n".join(lines)
    for risk in result.venue_mismatch_risks:
        lines.extend(
            [
                f"## {risk.risk_id}",
                "",
                f"- Severity: `{risk.severity}`",
                f"- Category: `{risk.category}`",
                f"- Description: {risk.description}",
                f"- Recommended actions: {_join_cell(risk.recommended_actions)}",
                "",
            ]
        )
    return "\n".join(lines)


def render_required_submission_items(result: ContributionModelResult) -> str:
    lines = [
        "# Required Submission Items",
        "",
        "These items are tracked for the formal manuscript and submission pipeline.",
        "",
        "| Item | Level | Status | Blocking |",
        "| --- | --- | --- | --- |",
    ]
    for item in result.required_submission_items:
        lines.append(
            f"| {item.display_name} | {item.requirement_level} | {item.status} | {str(item.blocking_if_missing).lower()} |"
        )
    lines.append("")
    return "\n".join(lines)


def _resolve_domain_id(domain_id: str | None, context: ClaimBackedDraftingContext) -> str:
    if domain_id:
        return DOMAIN_ALIASES.get(domain_id.strip(), domain_id.strip())
    validation = context.validation or {}
    metadata = validation.get("metadata") if isinstance(validation, dict) else {}
    domain = metadata.get("domain") if isinstance(metadata, dict) else None
    if isinstance(domain, str) and domain.strip():
        return DOMAIN_ALIASES.get(domain.strip(), domain.strip())
    bundle_type = context.bundle_type or ""
    if bundle_type.startswith("aira"):
        return "ai_ml"
    if bundle_type.startswith("abra"):
        return "blockchain_security"
    if bundle_type.startswith("amra"):
        return "mathematics"
    return "ai_ml"


def _resolve_topic(
    topic: str | None,
    context: ClaimBackedDraftingContext,
    domain: DomainProfile,
    venue: VenueProfile,
) -> str:
    if topic and topic.strip():
        return topic.strip()
    for claim in context.allowed_claims:
        text = str(claim.get("claim") or "").strip()
        if text:
            return text[:120]
    return f"{domain.display_name} result bundle for {venue.display_name}"


def _idea_text(topic: str, context: ClaimBackedDraftingContext, domain: DomainProfile, venue: VenueProfile) -> str:
    claims = "\n".join(f"- {claim.get('claim')}" for claim in context.allowed_claims if claim.get("claim"))
    return "\n".join(
        [
            f"# {topic}",
            "",
            "This novel contribution is positioned against prior art and validated through a result bundle.",
            f"The domain is {domain.display_name}, the target venue is {venue.display_name}, and the model evaluates",
            "baseline contrast, artifact evidence, reproducibility, and venue-fit gaps before formal manuscript writing.",
            "",
            "Claims:",
            claims or "- No validated citable claims are available.",
        ]
    )


def _infer_contribution_type(
    claim: dict[str, Any],
    context: ClaimBackedDraftingContext,
    domain: DomainProfile,
    contribution_types: dict[str, ContributionType],
) -> str:
    text = " ".join(
        [
            str(claim.get("claim") or ""),
            " ".join(str(item) for item in claim.get("supported_by", [])),
            " ".join(str(item.get("kind") or "") for item in context.citation_map.get(str(claim.get("claim_id")), [])),
        ]
    ).lower()
    candidates: list[str] = []
    if any(marker in text for marker in ["theorem", "proof", "lean", "formal", "verified"]):
        candidates.extend(["formalization", "theoretical"])
    if any(marker in text for marker in ["fork", "exploit", "incident", "case", "trace"]):
        candidates.append("case_study")
    if any(marker in text for marker in ["benchmark", "metric", "experiment", "reproduced", "confirmed"]):
        candidates.append("empirical")
    if any(marker in text for marker in ["artifact", "dataset", "tool", "bundle"]):
        candidates.append("artifact")
    if any(marker in text for marker in ["method", "algorithm", "protocol", "workflow"]):
        candidates.append("methodological")
    for preferred in domain.preferred_contribution_types:
        if preferred in candidates and preferred in contribution_types:
            return preferred
    for preferred in domain.preferred_contribution_types:
        if preferred in contribution_types:
            return preferred
    return "empirical"


def _current_evidence_signals(
    claim: dict[str, Any],
    context: ClaimBackedDraftingContext,
    domain: DomainProfile,
) -> set[str]:
    signals = set()
    status = str(claim.get("status") or "").lower()
    allowance = str(claim.get("allowed_reason") or "").lower()
    if allowance:
        signals.add(allowance.replace("-", "_"))
    if status:
        signals.add(status)
    evidence_level = str(claim.get("evidence_level") or "").lower().replace("-", "_")
    if evidence_level:
        signals.add(evidence_level)
        if "statistical" in evidence_level or "uncertainty" in evidence_level:
            signals.update({"statistical_test", "uncertainty_or_statistical_test"})
        if "baseline" in evidence_level:
            signals.add("baseline_comparison")
        if "error" in evidence_level:
            signals.add("error_analysis")
    if "reproduction" in allowance or claim.get("reproduction_status"):
        signals.update({"reproduced_or_confirmed_result", "validation_or_reproduction", "reproduction_bundle"})
    if claim.get("verification_status"):
        signals.update({"proof_or_derivation", "formal_verification", "verification_artifact"})
    for artifact in context.citation_map.get(str(claim.get("claim_id")), []):
        text = " ".join(str(artifact.get(key) or "") for key in ["artifact_id", "path", "kind", "description"]).lower()
        signals.add(f"local_bundle:{artifact.get('path')}")
        if any(marker in text for marker in ["metric", "benchmark", "table"]):
            signals.update({"benchmark", "benchmark_or_study_design", "baseline_comparison"})
        if any(marker in text for marker in ["statistical", "uncertainty", "confidence", "significance"]):
            signals.update({"statistical_test", "uncertainty_or_statistical_test"})
        if "error" in text:
            signals.add("error_analysis")
        if "ablation" in text:
            signals.add("ablation")
        if any(marker in text for marker in ["availability", "available", "open artifact"]):
            signals.add("artifact_availability")
        if "primary contribution" in text:
            signals.add("clear_primary_contribution")
        if any(marker in text for marker in ["broad insight", "deep insight", "mechanism insight"]):
            signals.add("broad_or_deep_insight")
        if any(marker in text for marker in ["prior art", "nearest neighbor", "related work"]):
            signals.update({"prior_art_contrast", "nearest_neighbor_prior_art", "strong_prior_art_positioning"})
        if "reproduction" in text:
            signals.update({"reproducible_measurement", "artifact_or_reproducibility_statement"})
        if any(marker in text for marker in ["fork", "replay", "trace"]):
            signals.update({"fork_replay", "trace_or_replay_evidence", "primary_or_trace_evidence"})
        if "threat model" in text:
            signals.add("threat_model")
        if "false positive" in text:
            signals.add("false_positive_triage")
        if "incident significance" in text:
            signals.add("incident_significance")
        if any(marker in text for marker in ["defense", "mechanism analysis"]):
            signals.add("defense_or_mechanism_analysis")
        if any(marker in text for marker in ["lean", "verification", "verified"]):
            signals.update({"proof_or_formal_verification", "machine_checked_result"})
        if any(marker in text for marker in ["source", "declaration", "statement"]):
            signals.update({"formal_statement", "formal_specification", "precise_statement"})
        if any(marker in text for marker in ["relation to existing theory", "prior result contrast"]):
            signals.update({"relation_to_existing_theory", "prior_result_contrast"})
        if "conceptual significance" in text:
            signals.add("conceptual_significance")
        if any(marker in text for marker in ["clean generality", "sharp counterexample"]):
            signals.add("clean_generality_or_sharp_counterexample")
        if any(marker in text for marker in ["artifact", "bundle"]):
            signals.add("artifact_manifest")
    signals.update(item for item in domain.evidence_types if item in signals)
    return signals


def _required_evidence(contribution: ContributionType, domain: DomainProfile) -> list[str]:
    required: list[str] = []
    required.extend(contribution.required_evidence)
    required.extend(domain.claim_strength_rules.get("main_claim_requires", []))
    required.extend(domain.claim_strength_rules.get("top_tier_requires", []))
    return list(dict.fromkeys(required))


def _evidence_satisfied(required: str, current_signals: set[str]) -> bool:
    if required in current_signals:
        return True
    req_tokens = set(tokenize(required.replace("_", " ")))
    for signal in current_signals:
        signal_tokens = set(tokenize(signal.replace("_", " ")))
        if req_tokens and (req_tokens <= signal_tokens or signal_tokens <= req_tokens):
            return True
    synonyms = {
        "prior_art_contrast": {"nearest_neighbor_prior_art", "strong_prior_art_positioning"},
        "comparative_evaluation": {"baseline_comparison", "benchmark", "benchmark_or_study_design"},
        "statistical_or_uncertainty_analysis": {"statistical_test", "uncertainty_or_statistical_test"},
        "validation_or_reproduction": {"reproduced_or_confirmed_result", "reproduction_bundle"},
        "availability_or_access_plan": {"artifact_availability", "artifact_or_reproducibility_statement"},
        "proof_or_derivation": {"proof_or_formal_verification", "formal_verification"},
        "formal_statement": {"precise_statement", "theorem_statement", "formal_specification"},
        "primary_or_trace_evidence": {"trace_or_replay_evidence", "fork_replay"},
    }
    return bool(synonyms.get(required, set()) & current_signals)


def _venue_sufficiency(missing: list[str], current_signals: set[str], context_valid: bool) -> str:
    if not context_valid:
        return "insufficient"
    if not missing:
        return "strong"
    if len(missing) <= 1 and len(current_signals) >= 4:
        return "sufficient"
    if len(missing) <= 3 and len(current_signals) >= 3:
        return "borderline"
    return "insufficient"


def _gap_severity(missing: list[str], required_count: int, sufficiency: str) -> str:
    if not missing:
        return "none"
    if sufficiency == "borderline":
        return "minor" if len(missing) <= 2 else "major"
    if required_count and len(missing) / required_count >= 0.5:
        return "major"
    return "moderate"


def _prior_art_contrast(claim: dict[str, Any], prior_art: object) -> list[dict[str, Any]]:
    if not isinstance(prior_art, list):
        return []
    claim_tokens = set(tokenize(str(claim.get("claim") or "")))
    contrasts: list[dict[str, Any]] = []
    for item in prior_art[:5]:
        if not isinstance(item, dict):
            continue
        prior_text = " ".join(
            [
                str(item.get("title") or ""),
                str(item.get("summary") or ""),
                " ".join(str(value) for value in item.get("key_claims", []) if isinstance(value, str)),
            ]
        )
        overlap = sorted(claim_tokens & set(tokenize(prior_text)))
        contrasts.append(
            {
                "paper_id": item.get("paper_id"),
                "title": item.get("title"),
                "relation": item.get("relation"),
                "overlap_terms": overlap[:8],
                "gap": item.get("gap"),
            }
        )
    return contrasts


def _meets_threshold(sufficiency: str, venue: VenueProfile, role: str) -> bool:
    threshold = venue.contribution_thresholds.get(role, "sufficient")
    return SUFFICIENCY_RANK.get(sufficiency, 0) >= SUFFICIENCY_RANK.get(threshold, 2)


def _author_decisions(missing: list[str], venue: VenueProfile, context: ClaimBackedDraftingContext) -> list[str]:
    decisions = ["confirm_target_venue", "confirm_primary_contribution_scope"]
    if missing:
        decisions.append("decide_whether_to_deepen_evidence_or_retarget")
    if context.warnings:
        decisions.append("review_bundle_warnings")
    if "ethics_or_artifact_statement_if_required" in venue.required_submission_items:
        decisions.append("confirm_ethics_artifact_or_responsible_use_statement")
    return decisions


def _followup_for_gap(gap: str, domain: DomainProfile) -> str:
    return f"{domain.handoff_lab}:add_{gap}"


def _venue_mismatch_risks(
    domain: DomainProfile,
    venue: VenueProfile,
    alignments: list[ContributionAlignment],
    context: ClaimBackedDraftingContext,
) -> list[VenueMismatchRisk]:
    risks: list[VenueMismatchRisk] = []
    if venue.field != "cross_domain" and venue.field != domain.domain_id:
        risks.append(
            VenueMismatchRisk(
                risk_id="venue_field_mismatch",
                category="target_venue",
                severity="high",
                description=f"Venue field `{venue.field}` does not match bundle domain `{domain.domain_id}`.",
                recommended_actions=["retarget_venue", "rerun_contribution_model_with_matching_domain"],
            )
        )
    weak_claims = [item.claim_id for item in alignments if not _meets_threshold(item.venue_sufficiency, venue, item.role)]
    if weak_claims:
        risks.append(
            VenueMismatchRisk(
                risk_id="main_contribution_below_threshold",
                category="contribution_strength",
                severity="high",
                description="At least one modeled contribution is below the venue threshold.",
                affected_claim_ids=weak_claims,
                recommended_actions=["run_research_deepening_plan", "narrow_claim_scope", "retarget_venue"],
            )
        )
    if not context.valid:
        risks.append(
            VenueMismatchRisk(
                risk_id="validated_bundle_unavailable",
                category="evidence_sufficiency",
                severity="blocking",
                description="The result bundle does not expose validated citable claims.",
                recommended_actions=["fix_result_bundle_validation", "rerun_domain_lab_handoff"],
            )
        )
    return risks


def _required_submission_item_statuses(
    venue: VenueProfile,
    domain: DomainProfile,
    context: ClaimBackedDraftingContext,
) -> list[RequiredSubmissionItemStatus]:
    all_items = {item.item_id: item for item in default_required_submission_items()}
    statuses: list[RequiredSubmissionItemStatus] = []
    for item_id in venue.required_submission_items:
        item = all_items[item_id]
        applies = not item.applies_when or any(value in {domain.domain_id, venue.field} for value in item.applies_when)
        status = "not_applicable" if not applies and item.requirement_level == "conditional" else "pending_private_or_author_handoff"
        if item.item_id == "reproducibility_or_data_availability_statement" and context.valid:
            status = "evidence_available_statement_pending"
        statuses.append(
            RequiredSubmissionItemStatus(
                item_id=item.item_id,
                display_name=item.display_name,
                requirement_level=item.requirement_level,
                status=status,
                blocking_if_missing=item.blocking_if_missing and status != "not_applicable",
                description=item.description,
                applies_when=list(item.applies_when),
                evidence_source=item.evidence_source,
            )
        )
    return statuses


def _desk_reject_risk_report(
    *,
    risks: list[DeskRejectRisk],
    venue: VenueProfile,
    alignments: list[ContributionAlignment],
    evidence_gaps: list[EvidenceGap],
    mismatch_risks: list[VenueMismatchRisk],
    submission_items: list[RequiredSubmissionItemStatus],
    novelty_payload: dict[str, Any],
    literature_payload: dict[str, Any],
    context: ClaimBackedDraftingContext,
) -> dict[str, Any]:
    weak_claim_ids = [item.claim_id for item in alignments if item.venue_sufficiency in {"insufficient", "borderline"}]
    missing_items = [item.item_id for item in submission_items if item.blocking_if_missing and "pending" in item.status]
    active_by_id = {
        "narrow_empirical_increment": bool(evidence_gaps or weak_claim_ids),
        "insufficient_theory_or_mechanism": any(
            item.contribution_type in {"theoretical", "formalization"} and item.missing_evidence
            for item in alignments
        ),
        "weak_related_work": novelty_payload.get("decision") != "accept"
        or int(literature_payload.get("paper_count") or 0) < 2,
        "unsupported_generalization": any(item.gap_severity in {"major", "moderate"} for item in alignments)
        or bool(context.blocked_claims),
        "missing_submission_required_forms": bool(missing_items),
    }
    risk_payloads: list[dict[str, Any]] = []
    for risk in risks:
        if risk.risk_id not in set(venue.reject_risks):
            continue
        active = active_by_id.get(risk.risk_id, False)
        payload = risk.to_dict()
        payload.update(
            {
                "active": active,
                "affected_claim_ids": weak_claim_ids if active and risk.category != "submission_compliance" else [],
                "missing_submission_items": missing_items if risk.risk_id == "missing_submission_required_forms" else [],
            }
        )
        risk_payloads.append(payload)
    blockers = [risk["risk_id"] for risk in risk_payloads if risk["active"] and risk["submission_blocker"]]
    return {
        "schema_version": DESK_REJECT_RISK_REPORT_SCHEMA_VERSION,
        "venue_id": venue.venue_id,
        "venue_mismatch": bool(mismatch_risks),
        "submission_blockers": blockers,
        "active_risk_count": sum(1 for risk in risk_payloads if risk["active"]),
        "risks": risk_payloads,
        "signals": {
            "weak_claim_ids": weak_claim_ids,
            "evidence_gap_count": len(evidence_gaps),
            "venue_mismatch_risk_ids": [risk.risk_id for risk in mismatch_risks],
            "missing_submission_items": missing_items,
            "novelty_decision": novelty_payload.get("decision"),
        },
        "formal_manuscript_generated": False,
    }


def _join_cell(values: list[str] | tuple[str, ...]) -> str:
    return "<br>".join(str(value) for value in values) if values else "none"


def load_contribution_model_papers(path: str | Path | None) -> tuple[PaperMetadata, ...] | None:
    """Convenience wrapper for callers that want explicit paper metadata loading."""

    return load_paper_metadata(path) if path else None
