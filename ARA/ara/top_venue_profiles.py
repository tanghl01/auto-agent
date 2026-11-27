"""Top-tier venue profile schemas and deterministic defaults.

This module is intentionally data-only. ARA owns the cross-domain control
schema and manuscript/submission targeting shape, while domain labs remain
external evidence producers.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


CATALOG_SCHEMA_VERSION = "ara.top_venue.profile_catalog.v1"
DOMAIN_PROFILE_SCHEMA_VERSION = "ara.top_venue.domain_profile.v1"
VENUE_PROFILE_SCHEMA_VERSION = "ara.top_venue.venue_profile.v1"
CONTRIBUTION_TYPE_SCHEMA_VERSION = "ara.top_venue.contribution_type.v1"
DESK_REJECT_RISK_SCHEMA_VERSION = "ara.top_venue.desk_reject_risk.v1"
REQUIRED_SUBMISSION_ITEM_SCHEMA_VERSION = "ara.top_venue.required_submission_item.v1"

REQUIREMENT_LEVELS = {"required", "conditional", "recommended"}
RISK_SEVERITIES = {"low", "medium", "high", "blocking"}


@dataclass(frozen=True)
class ContributionType:
    """Schema record for a venue-facing contribution category."""

    contribution_type: str
    display_name: str
    description: str
    required_evidence: list[str]
    novelty_basis: list[str]
    common_desk_reject_risks: list[str] = field(default_factory=list)
    schema_version: str = CONTRIBUTION_TYPE_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ContributionType":
        return cls(
            contribution_type=str(payload.get("contribution_type") or "").strip(),
            display_name=str(payload.get("display_name") or "").strip(),
            description=str(payload.get("description") or "").strip(),
            required_evidence=_string_list(payload.get("required_evidence")),
            novelty_basis=_string_list(payload.get("novelty_basis")),
            common_desk_reject_risks=_string_list(payload.get("common_desk_reject_risks")),
            schema_version=str(payload.get("schema_version") or CONTRIBUTION_TYPE_SCHEMA_VERSION),
        )


@dataclass(frozen=True)
class DomainProfile:
    """Cross-domain research-quality profile consumed by ARA."""

    domain_id: str
    display_name: str
    handoff_lab: str
    evidence_types: list[str]
    claim_strength_rules: dict[str, list[str]]
    preferred_contribution_types: list[str]
    schema_version: str = DOMAIN_PROFILE_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "DomainProfile":
        rules = payload.get("claim_strength_rules")
        normalized_rules: dict[str, list[str]] = {}
        if isinstance(rules, dict):
            for key, value in rules.items():
                normalized_rules[str(key)] = _string_list(value)
        return cls(
            domain_id=str(payload.get("domain_id") or "").strip(),
            display_name=str(payload.get("display_name") or "").strip(),
            handoff_lab=str(payload.get("handoff_lab") or "").strip(),
            evidence_types=_string_list(payload.get("evidence_types")),
            claim_strength_rules=normalized_rules,
            preferred_contribution_types=_string_list(payload.get("preferred_contribution_types")),
            schema_version=str(payload.get("schema_version") or DOMAIN_PROFILE_SCHEMA_VERSION),
        )


@dataclass(frozen=True)
class DeskRejectRisk:
    """Editor-facing risk signal that can block or redirect formal submission."""

    risk_id: str
    category: str
    severity: str
    description: str
    triggers: list[str]
    mitigations: list[str]
    submission_blocker: bool = False
    schema_version: str = DESK_REJECT_RISK_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "DeskRejectRisk":
        return cls(
            risk_id=str(payload.get("risk_id") or "").strip(),
            category=str(payload.get("category") or "").strip(),
            severity=str(payload.get("severity") or "").strip(),
            description=str(payload.get("description") or "").strip(),
            triggers=_string_list(payload.get("triggers")),
            mitigations=_string_list(payload.get("mitigations")),
            submission_blocker=bool(payload.get("submission_blocker", False)),
            schema_version=str(payload.get("schema_version") or DESK_REJECT_RISK_SCHEMA_VERSION),
        )


@dataclass(frozen=True)
class RequiredSubmissionItem:
    """Submission checklist item that ARA can track without storing manuscripts."""

    item_id: str
    display_name: str
    requirement_level: str
    description: str
    applies_when: list[str] = field(default_factory=list)
    blocking_if_missing: bool = False
    evidence_source: str = "operator_or_private_plugin_handoff"
    schema_version: str = REQUIRED_SUBMISSION_ITEM_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "RequiredSubmissionItem":
        return cls(
            item_id=str(payload.get("item_id") or "").strip(),
            display_name=str(payload.get("display_name") or "").strip(),
            requirement_level=str(payload.get("requirement_level") or "").strip(),
            description=str(payload.get("description") or "").strip(),
            applies_when=_string_list(payload.get("applies_when")),
            blocking_if_missing=bool(payload.get("blocking_if_missing", False)),
            evidence_source=str(payload.get("evidence_source") or "operator_or_private_plugin_handoff"),
            schema_version=str(payload.get("schema_version") or REQUIRED_SUBMISSION_ITEM_SCHEMA_VERSION),
        )


@dataclass(frozen=True)
class VenueProfile:
    """Top-tier venue family profile used before manuscript targeting."""

    venue_id: str
    display_name: str
    field: str
    venue_family: str
    tier: str
    expects: list[str]
    reject_risks: list[str]
    required_checks: list[str]
    contribution_thresholds: dict[str, str]
    required_submission_items: list[str]
    schema_version: str = VENUE_PROFILE_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "VenueProfile":
        thresholds = payload.get("contribution_thresholds")
        normalized_thresholds = {
            str(key): str(value)
            for key, value in thresholds.items()
        } if isinstance(thresholds, dict) else {}
        return cls(
            venue_id=str(payload.get("venue_id") or "").strip(),
            display_name=str(payload.get("display_name") or "").strip(),
            field=str(payload.get("field") or "").strip(),
            venue_family=str(payload.get("venue_family") or "").strip(),
            tier=str(payload.get("tier") or "").strip(),
            expects=_string_list(payload.get("expects")),
            reject_risks=_string_list(payload.get("reject_risks")),
            required_checks=_string_list(payload.get("required_checks")),
            contribution_thresholds=normalized_thresholds,
            required_submission_items=_string_list(payload.get("required_submission_items")),
            schema_version=str(payload.get("schema_version") or VENUE_PROFILE_SCHEMA_VERSION),
        )


@dataclass(frozen=True)
class TopVenueValidationResult:
    schema_version: str
    valid: bool
    errors: list[str]
    warnings: list[str]
    counts: dict[str, int]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def default_contribution_types() -> list[ContributionType]:
    return [
        ContributionType(
            contribution_type="methodological",
            display_name="Methodological",
            description="A new method, algorithm, protocol, or workflow with evidence that it changes what can be done.",
            required_evidence=["prior_art_contrast", "mechanism_or_design_rationale", "comparative_evaluation"],
            novelty_basis=["new_mechanism", "prior_art_gap", "measurable_capability_gain"],
            common_desk_reject_risks=["narrow_empirical_increment", "unsupported_generalization"],
        ),
        ContributionType(
            contribution_type="theoretical",
            display_name="Theoretical",
            description="A formal result, model, guarantee, impossibility result, or conceptual framework.",
            required_evidence=["formal_statement", "proof_or_derivation", "relation_to_existing_theory"],
            novelty_basis=["new_theorem", "sharper_bound", "unifying_formalism"],
            common_desk_reject_risks=["insufficient_theory_or_mechanism", "weak_related_work"],
        ),
        ContributionType(
            contribution_type="empirical",
            display_name="Empirical",
            description="A systematic experimental finding, benchmark result, or measurable phenomenon.",
            required_evidence=["benchmark_or_study_design", "statistical_or_uncertainty_analysis", "error_analysis"],
            novelty_basis=["new_phenomenon", "scale_or_coverage", "contradicts_assumption"],
            common_desk_reject_risks=["narrow_empirical_increment", "unsupported_generalization"],
        ),
        ContributionType(
            contribution_type="systems",
            display_name="Systems",
            description="A system, architecture, runtime, protocol, or operational design with measured behavior.",
            required_evidence=["architecture_or_protocol", "workload_characterization", "systems_measurement"],
            novelty_basis=["new_architecture", "operational_insight", "scalable_or_reliable_design"],
            common_desk_reject_risks=["narrow_empirical_increment", "unsupported_generalization"],
        ),
        ContributionType(
            contribution_type="artifact",
            display_name="Artifact",
            description="A dataset, tool, benchmark, protocol, reproduction package, or reusable verified asset.",
            required_evidence=["artifact_manifest", "availability_or_access_plan", "validation_or_reproduction"],
            novelty_basis=["new_resource", "reusable_benchmark", "community_infrastructure"],
            common_desk_reject_risks=["missing_submission_required_forms", "weak_related_work"],
        ),
        ContributionType(
            contribution_type="application",
            display_name="Application",
            description="A domain application result whose value depends on real-world or field-specific impact.",
            required_evidence=["domain_task_definition", "baseline_or_current_practice", "field_relevance_evidence"],
            novelty_basis=["new_application_setting", "practical_impact", "domain_transfer"],
            common_desk_reject_risks=["unsupported_generalization", "weak_related_work"],
        ),
        ContributionType(
            contribution_type="formalization",
            display_name="Formalization",
            description="A verified definition, proof library component, specification, or mechanized model.",
            required_evidence=["formal_specification", "verification_artifact", "dependency_or_library_context"],
            novelty_basis=["verified_formal_object", "library_promotion", "machine_checked_result"],
            common_desk_reject_risks=["insufficient_theory_or_mechanism", "weak_related_work"],
        ),
        ContributionType(
            contribution_type="case_study",
            display_name="Case Study",
            description="A high-value case analysis, incident reconstruction, mechanism analysis, or field report.",
            required_evidence=["case_selection_rationale", "primary_or_trace_evidence", "cross_case_or_mechanism_analysis"],
            novelty_basis=["rare_case", "new_mechanism_explanation", "field_significance"],
            common_desk_reject_risks=["narrow_empirical_increment", "unsupported_generalization"],
        ),
        ContributionType(
            contribution_type="negative_result",
            display_name="Negative Result",
            description="A reproduced failure, boundary condition, falsification, or result that narrows a claim.",
            required_evidence=["failed_replication_or_boundary_test", "alternative_explanations", "scope_conditions"],
            novelty_basis=["falsification", "boundary_condition", "replication_gap"],
            common_desk_reject_risks=["narrow_empirical_increment", "weak_related_work"],
        ),
        ContributionType(
            contribution_type="survey_perspective",
            display_name="Survey / Perspective",
            description="A structured review, taxonomy, synthesis, or position with clear selection and contrast.",
            required_evidence=["corpus_selection", "taxonomy_or_synthesis", "positioning_against_existing_surveys"],
            novelty_basis=["new_taxonomy", "integrative_synthesis", "position_statement"],
            common_desk_reject_risks=["weak_related_work", "insufficient_theory_or_mechanism"],
        ),
    ]


def default_domain_profiles() -> list[DomainProfile]:
    return [
        DomainProfile(
            domain_id="ai_ml",
            display_name="Artificial Intelligence / Machine Learning",
            handoff_lab="aira",
            evidence_types=[
                "benchmark",
                "dataset_model_registry",
                "baseline_comparison",
                "ablation",
                "error_analysis",
                "statistical_test",
                "resource_license_provenance",
                "reproduction_bundle",
            ],
            claim_strength_rules={
                "main_claim_requires": [
                    "reproduced_or_confirmed_result",
                    "baseline_comparison",
                    "uncertainty_or_statistical_test",
                ],
                "top_tier_requires": ["clear_primary_contribution", "broad_or_deep_insight", "artifact_availability"],
            },
            preferred_contribution_types=["methodological", "empirical", "artifact", "negative_result"],
        ),
        DomainProfile(
            domain_id="computer_systems",
            display_name="Computer Systems",
            handoff_lab="systems_lab",
            evidence_types=[
                "architecture",
                "throughput",
                "latency",
                "scalability",
                "fault_tolerance",
                "cost",
                "deployment_trace",
                "artifact_evaluation",
            ],
            claim_strength_rules={
                "main_claim_requires": ["baseline_comparison", "workload_characterization", "reproducible_measurement"],
                "top_tier_requires": ["systems_insight", "scalability_or_operational_evidence"],
            },
            preferred_contribution_types=["systems", "methodological", "empirical", "artifact", "case_study"],
        ),
        DomainProfile(
            domain_id="mathematics",
            display_name="Mathematics / Formal Methods",
            handoff_lab="amra",
            evidence_types=[
                "theorem_statement",
                "proof_plan",
                "lemma_dependency",
                "formal_verification",
                "library_promotion_gate",
            ],
            claim_strength_rules={
                "main_claim_requires": ["precise_statement", "proof_or_formal_verification", "prior_result_contrast"],
                "top_tier_requires": ["conceptual_significance", "clean_generality_or_sharp_counterexample"],
            },
            preferred_contribution_types=["theoretical", "formalization", "negative_result", "survey_perspective"],
        ),
        DomainProfile(
            domain_id="blockchain_security",
            display_name="Blockchain Security",
            handoff_lab="abra",
            evidence_types=[
                "threat_model",
                "fork_replay",
                "exploit_trace",
                "incident_corpus",
                "invariant_test",
                "patch_evaluation",
                "responsible_disclosure",
            ],
            claim_strength_rules={
                "main_claim_requires": ["threat_model", "trace_or_replay_evidence", "false_positive_triage"],
                "top_tier_requires": ["incident_significance", "defense_or_mechanism_analysis"],
            },
            preferred_contribution_types=["case_study", "empirical", "artifact", "methodological"],
        ),
        DomainProfile(
            domain_id="economics",
            display_name="Economics",
            handoff_lab="economics_lab",
            evidence_types=[
                "identification_strategy",
                "econometric_model",
                "dataset_provenance",
                "robustness",
                "placebo_test",
                "falsification_test",
            ],
            claim_strength_rules={
                "main_claim_requires": ["identification_strategy", "robustness", "threats_to_identification"],
                "top_tier_requires": ["economic_significance", "credible_counterfactual"],
            },
            preferred_contribution_types=["empirical", "theoretical", "negative_result", "application"],
        ),
        DomainProfile(
            domain_id="materials",
            display_name="Materials Science",
            handoff_lab="materials_lab",
            evidence_types=[
                "simulation",
                "synthesis_route",
                "characterization",
                "property_measurement",
                "replicate",
                "protocol_evidence",
            ],
            claim_strength_rules={
                "main_claim_requires": ["protocol_evidence", "replicate_or_validation", "property_measurement"],
                "top_tier_requires": ["mechanism_or_materials_insight", "comparison_to_known_materials"],
            },
            preferred_contribution_types=["empirical", "application", "artifact", "methodological"],
        ),
        DomainProfile(
            domain_id="biochemistry",
            display_name="Biochemistry / Biomedical Assays",
            handoff_lab="biochem_lab",
            evidence_types=[
                "assay_design",
                "controls",
                "replicates",
                "mechanism_validation",
                "protocol",
                "ethics_compliance",
            ],
            claim_strength_rules={
                "main_claim_requires": ["assay_controls", "replicates", "mechanism_or_target_validation"],
                "top_tier_requires": ["biological_significance", "ethics_or_compliance_attestation"],
            },
            preferred_contribution_types=["empirical", "application", "methodological", "negative_result"],
        ),
    ]


def default_desk_reject_risks() -> list[DeskRejectRisk]:
    return [
        DeskRejectRisk(
            risk_id="narrow_empirical_increment",
            category="contribution_strength",
            severity="high",
            description="The work reads as a small empirical delta without a clear new mechanism, insight, or reusable artifact.",
            triggers=["only_one_dataset_or_case", "no_baseline_family", "effect_size_without_explanation"],
            mitigations=["sharpen_primary_contribution", "add_cross_setting_evidence", "state_generalizable_insight"],
        ),
        DeskRejectRisk(
            risk_id="insufficient_theory_or_mechanism",
            category="contribution_strength",
            severity="high",
            description="The claimed advance lacks a theory, mechanism, proof, or explanatory model expected by the venue.",
            triggers=["mechanism_absent", "formal_claim_unproved", "why_it_works_unanswered"],
            mitigations=["add_mechanism_analysis", "add_formal_statement_or_proof", "narrow_claim_scope"],
        ),
        DeskRejectRisk(
            risk_id="weak_related_work",
            category="prior_art",
            severity="high",
            description="Prior art coverage or positioning is too weak for an editor to see novelty quickly.",
            triggers=["missing_nearest_neighbors", "no_contrast_table", "outdated_or_local_references_only"],
            mitigations=["run_prior_art_gate", "add_nearest_neighbor_contrast", "verify_references"],
        ),
        DeskRejectRisk(
            risk_id="unsupported_generalization",
            category="evidence_sufficiency",
            severity="high",
            description="Claims generalize beyond the validated evidence surface.",
            triggers=["broad_language", "single_setting_evidence", "missing_external_validity_discussion"],
            mitigations=["add_validation_setting", "scope_claim_language", "move_weak_claim_to_limitations"],
        ),
        DeskRejectRisk(
            risk_id="missing_submission_required_forms",
            category="submission_compliance",
            severity="blocking",
            description="Required venue declarations, forms, or statements are absent or not represented in the handoff.",
            triggers=["missing_checklist_item", "artifact_statement_absent", "ethics_statement_unknown"],
            mitigations=["complete_required_submission_items", "attach_private_submission_checklist"],
            submission_blocker=True,
        ),
    ]


def default_required_submission_items() -> list[RequiredSubmissionItem]:
    return [
        RequiredSubmissionItem(
            item_id="contribution_information_or_equivalent",
            display_name="Contribution Information",
            requirement_level="required",
            description="A structured statement of primary contribution, novelty basis, authorship-sensitive declarations, or venue equivalent.",
            blocking_if_missing=True,
        ),
        RequiredSubmissionItem(
            item_id="ethics_or_artifact_statement_if_required",
            display_name="Ethics / Artifact Statement",
            requirement_level="conditional",
            description="Ethics, artifact, responsible-use, or human-subjects statement when required by field or venue.",
            applies_when=["human_subjects", "security", "biomedical", "artifact_evaluation", "venue_requires_ethics"],
            blocking_if_missing=True,
        ),
        RequiredSubmissionItem(
            item_id="reproducibility_or_data_availability_statement",
            display_name="Reproducibility / Data Availability Statement",
            requirement_level="required",
            description="Statement mapping claims to reproducible bundles, data access, code, proofs, or justified restrictions.",
            blocking_if_missing=True,
        ),
        RequiredSubmissionItem(
            item_id="conflict_of_interest_statement",
            display_name="Conflict of Interest Statement",
            requirement_level="required",
            description="Venue-required conflict, competing-interest, or funding declaration.",
            blocking_if_missing=True,
        ),
        RequiredSubmissionItem(
            item_id="supplementary_materials_or_appendix",
            display_name="Supplementary Materials / Appendix",
            requirement_level="recommended",
            description="Appendix, artifact supplement, proof supplement, benchmark logs, or review-facing evidence package.",
        ),
        RequiredSubmissionItem(
            item_id="responsible_disclosure_statement",
            display_name="Responsible Disclosure Statement",
            requirement_level="conditional",
            description="Disclosure and safety statement for security-sensitive findings.",
            applies_when=["blockchain_security", "computer_security", "live_vulnerability_risk"],
            blocking_if_missing=True,
        ),
    ]


def default_venue_profiles() -> list[VenueProfile]:
    common_items = [
        "contribution_information_or_equivalent",
        "ethics_or_artifact_statement_if_required",
        "reproducibility_or_data_availability_statement",
        "conflict_of_interest_statement",
    ]
    return [
        VenueProfile(
            venue_id="generic_top_tier",
            display_name="Generic Top-Tier Formal Paper Target",
            field="cross_domain",
            venue_family="top_tier_formal_paper",
            tier="top",
            expects=[
                "clear_primary_contribution",
                "strong_prior_art_positioning",
                "evidence_matching_claim_strength",
                "broad_or_deep_insight",
                "reviewer_objection_preemption",
            ],
            reject_risks=[
                "narrow_empirical_increment",
                "insufficient_theory_or_mechanism",
                "weak_related_work",
                "unsupported_generalization",
                "missing_submission_required_forms",
            ],
            required_checks=[
                "contribution_information_or_equivalent",
                "ethics_or_artifact_statement_if_required",
                "reproducibility_or_data_availability_statement",
            ],
            contribution_thresholds={
                "main_contribution": "sufficient",
                "supporting_contribution": "borderline",
                "appendix_or_limitation": "insufficient",
            },
            required_submission_items=common_items,
        ),
        VenueProfile(
            venue_id="top_ml_conference",
            display_name="Top AI/ML Conference",
            field="ai_ml",
            venue_family="top_ml_conference",
            tier="top",
            expects=[
                "clear_primary_contribution",
                "nearest_neighbor_prior_art",
                "baseline_comparison",
                "ablation_or_mechanism_analysis",
                "artifact_or_reproducibility_statement",
            ],
            reject_risks=[
                "narrow_empirical_increment",
                "weak_related_work",
                "unsupported_generalization",
                "missing_submission_required_forms",
            ],
            required_checks=[
                "contribution_information_or_equivalent",
                "reproducibility_or_data_availability_statement",
                "ethics_or_artifact_statement_if_required",
            ],
            contribution_thresholds={
                "main_contribution": "sufficient",
                "empirical_generalization": "sufficient",
                "systems_or_artifact_claim": "borderline",
            },
            required_submission_items=common_items + ["supplementary_materials_or_appendix"],
        ),
        VenueProfile(
            venue_id="top_security_conference",
            display_name="Top Security Conference",
            field="blockchain_security",
            venue_family="top_security_conference",
            tier="top",
            expects=[
                "threat_model",
                "evidence_matching_claim_strength",
                "responsible_disclosure_or_safety_position",
                "clear_security_impact",
                "artifact_or_reproducibility_statement",
            ],
            reject_risks=[
                "narrow_empirical_increment",
                "weak_related_work",
                "unsupported_generalization",
                "missing_submission_required_forms",
            ],
            required_checks=[
                "contribution_information_or_equivalent",
                "reproducibility_or_data_availability_statement",
                "responsible_disclosure_statement",
            ],
            contribution_thresholds={
                "main_contribution": "sufficient",
                "case_study": "sufficient",
                "scanner_or_alert_claim": "borderline",
            },
            required_submission_items=common_items + ["responsible_disclosure_statement"],
        ),
        VenueProfile(
            venue_id="top_systems_conference",
            display_name="Top Systems Conference",
            field="computer_systems",
            venue_family="top_systems_conference",
            tier="top",
            expects=[
                "clear_systems_insight",
                "architecture_or_protocol_detail",
                "workload_characterization",
                "baseline_comparison",
                "artifact_or_reproducibility_statement",
            ],
            reject_risks=[
                "narrow_empirical_increment",
                "weak_related_work",
                "unsupported_generalization",
                "missing_submission_required_forms",
            ],
            required_checks=[
                "contribution_information_or_equivalent",
                "reproducibility_or_data_availability_statement",
                "supplementary_materials_or_appendix",
            ],
            contribution_thresholds={
                "main_contribution": "sufficient",
                "systems_insight": "sufficient",
                "artifact_or_measurement_claim": "borderline",
            },
            required_submission_items=common_items + ["supplementary_materials_or_appendix"],
        ),
        VenueProfile(
            venue_id="top_math_journal",
            display_name="Top Mathematics / Formal Methods Journal",
            field="mathematics",
            venue_family="top_math_journal",
            tier="top",
            expects=[
                "precise_formal_statement",
                "proof_or_machine_checked_evidence",
                "relation_to_existing_theory",
                "conceptual_significance",
            ],
            reject_risks=["insufficient_theory_or_mechanism", "weak_related_work", "missing_submission_required_forms"],
            required_checks=["contribution_information_or_equivalent", "reproducibility_or_data_availability_statement"],
            contribution_thresholds={
                "main_contribution": "sufficient",
                "formalization": "sufficient",
                "survey_perspective": "borderline",
            },
            required_submission_items=[
                "contribution_information_or_equivalent",
                "reproducibility_or_data_availability_statement",
                "conflict_of_interest_statement",
                "supplementary_materials_or_appendix",
            ],
        ),
    ]


def top_venue_schemas() -> dict[str, dict[str, Any]]:
    """Return compact JSON-schema-like contracts for external consumers."""
    return {
        "domain_profile": {
            "$id": DOMAIN_PROFILE_SCHEMA_VERSION,
            "type": "object",
            "required": [
                "schema_version",
                "domain_id",
                "display_name",
                "handoff_lab",
                "evidence_types",
                "claim_strength_rules",
                "preferred_contribution_types",
            ],
        },
        "venue_profile": {
            "$id": VENUE_PROFILE_SCHEMA_VERSION,
            "type": "object",
            "required": [
                "schema_version",
                "venue_id",
                "field",
                "venue_family",
                "expects",
                "reject_risks",
                "required_checks",
                "contribution_thresholds",
                "required_submission_items",
            ],
        },
        "contribution_type": {
            "$id": CONTRIBUTION_TYPE_SCHEMA_VERSION,
            "type": "object",
            "required": [
                "schema_version",
                "contribution_type",
                "display_name",
                "description",
                "required_evidence",
                "novelty_basis",
            ],
        },
        "desk_reject_risk": {
            "$id": DESK_REJECT_RISK_SCHEMA_VERSION,
            "type": "object",
            "required": [
                "schema_version",
                "risk_id",
                "category",
                "severity",
                "description",
                "triggers",
                "mitigations",
                "submission_blocker",
            ],
            "properties": {"severity": {"enum": sorted(RISK_SEVERITIES)}},
        },
        "required_submission_item": {
            "$id": REQUIRED_SUBMISSION_ITEM_SCHEMA_VERSION,
            "type": "object",
            "required": [
                "schema_version",
                "item_id",
                "display_name",
                "requirement_level",
                "description",
                "blocking_if_missing",
            ],
            "properties": {"requirement_level": {"enum": sorted(REQUIREMENT_LEVELS)}},
        },
    }


def build_top_venue_profile_catalog() -> dict[str, Any]:
    """Build the deterministic built-in profile catalog."""
    return {
        "schema_version": CATALOG_SCHEMA_VERSION,
        "control_layer": "ara",
        "private_manuscript_imports": False,
        "domain_lab_internals_imported": False,
        "schemas": top_venue_schemas(),
        "domains": [profile.to_dict() for profile in default_domain_profiles()],
        "venues": [profile.to_dict() for profile in default_venue_profiles()],
        "contribution_types": [contribution.to_dict() for contribution in default_contribution_types()],
        "desk_reject_risks": [risk.to_dict() for risk in default_desk_reject_risks()],
        "required_submission_items": [item.to_dict() for item in default_required_submission_items()],
    }


def get_domain_profile(domain_id: str) -> DomainProfile:
    domain_key = str(domain_id or "").strip()
    for profile in default_domain_profiles():
        if profile.domain_id == domain_key:
            return profile
    raise KeyError(f"Unknown top-venue domain profile: {domain_key}")


def get_venue_profile(venue_id: str) -> VenueProfile:
    venue_key = str(venue_id or "").strip()
    for profile in default_venue_profiles():
        if profile.venue_id == venue_key:
            return profile
    raise KeyError(f"Unknown top-venue venue profile: {venue_key}")


def validate_top_venue_profile_catalog(catalog: dict[str, Any] | None = None) -> TopVenueValidationResult:
    payload = catalog or build_top_venue_profile_catalog()
    errors: list[str] = []
    warnings: list[str] = []

    domains = [DomainProfile.from_dict(item) for item in payload.get("domains", []) if isinstance(item, dict)]
    venues = [VenueProfile.from_dict(item) for item in payload.get("venues", []) if isinstance(item, dict)]
    contribution_types = [
        ContributionType.from_dict(item) for item in payload.get("contribution_types", []) if isinstance(item, dict)
    ]
    risks = [DeskRejectRisk.from_dict(item) for item in payload.get("desk_reject_risks", []) if isinstance(item, dict)]
    submission_items = [
        RequiredSubmissionItem.from_dict(item)
        for item in payload.get("required_submission_items", [])
        if isinstance(item, dict)
    ]

    contribution_ids = {item.contribution_type for item in contribution_types}
    risk_ids = {item.risk_id for item in risks}
    item_ids = {item.item_id for item in submission_items}
    domain_ids = {item.domain_id for item in domains}

    _require_unique("domain_id", [item.domain_id for item in domains], errors)
    _require_unique("venue_id", [item.venue_id for item in venues], errors)
    _require_unique("contribution_type", [item.contribution_type for item in contribution_types], errors)
    _require_unique("risk_id", [item.risk_id for item in risks], errors)
    _require_unique("item_id", [item.item_id for item in submission_items], errors)

    for domain in domains:
        _require_fields(f"domain {domain.domain_id}", domain.to_dict(), ["schema_version", "domain_id", "display_name", "handoff_lab"], errors)
        if not domain.evidence_types:
            errors.append(f"domain {domain.domain_id} must declare evidence_types")
        if not domain.claim_strength_rules.get("main_claim_requires"):
            errors.append(f"domain {domain.domain_id} must declare claim_strength_rules.main_claim_requires")
        unknown_contributions = sorted(set(domain.preferred_contribution_types) - contribution_ids)
        if unknown_contributions:
            errors.append(f"domain {domain.domain_id} references unknown contribution types: {unknown_contributions}")

    for contribution in contribution_types:
        _require_fields(
            f"contribution {contribution.contribution_type}",
            contribution.to_dict(),
            ["schema_version", "contribution_type", "display_name", "description"],
            errors,
        )
        if not contribution.required_evidence:
            errors.append(f"contribution {contribution.contribution_type} must declare required_evidence")
        unknown_risks = sorted(set(contribution.common_desk_reject_risks) - risk_ids)
        if unknown_risks:
            errors.append(f"contribution {contribution.contribution_type} references unknown desk risks: {unknown_risks}")

    for risk in risks:
        _require_fields(f"risk {risk.risk_id}", risk.to_dict(), ["schema_version", "risk_id", "category", "severity", "description"], errors)
        if risk.severity not in RISK_SEVERITIES:
            errors.append(f"risk {risk.risk_id} has invalid severity `{risk.severity}`")
        if risk.submission_blocker and risk.severity != "blocking":
            warnings.append(f"risk {risk.risk_id} is a submission blocker but severity is `{risk.severity}`")

    for item in submission_items:
        _require_fields(
            f"required item {item.item_id}",
            item.to_dict(),
            ["schema_version", "item_id", "display_name", "requirement_level", "description"],
            errors,
        )
        if item.requirement_level not in REQUIREMENT_LEVELS:
            errors.append(f"required item {item.item_id} has invalid requirement_level `{item.requirement_level}`")

    for venue in venues:
        _require_fields(f"venue {venue.venue_id}", venue.to_dict(), ["schema_version", "venue_id", "field", "venue_family"], errors)
        if venue.field != "cross_domain" and venue.field not in domain_ids:
            warnings.append(f"venue {venue.venue_id} field `{venue.field}` has no matching built-in domain profile")
        unknown_risks = sorted(set(venue.reject_risks) - risk_ids)
        if unknown_risks:
            errors.append(f"venue {venue.venue_id} references unknown desk risks: {unknown_risks}")
        unknown_checks = sorted(set(venue.required_checks) - item_ids)
        if unknown_checks:
            errors.append(f"venue {venue.venue_id} references unknown required checks: {unknown_checks}")
        unknown_items = sorted(set(venue.required_submission_items) - item_ids)
        if unknown_items:
            errors.append(f"venue {venue.venue_id} references unknown submission items: {unknown_items}")
        if venue.contribution_thresholds.get("main_contribution") not in {"sufficient", "strong"}:
            errors.append(f"venue {venue.venue_id} must require main_contribution sufficient or strong")

    counts = {
        "domains": len(domains),
        "venues": len(venues),
        "contribution_types": len(contribution_types),
        "desk_reject_risks": len(risks),
        "required_submission_items": len(submission_items),
    }
    return TopVenueValidationResult(
        schema_version="ara.top_venue.profile_validation.v1",
        valid=not errors,
        errors=errors,
        warnings=warnings,
        counts=counts,
    )


def export_top_venue_profiles(output_dir: str | Path, *, domain_id: str = "ai_ml", venue_id: str = "generic_top_tier") -> dict[str, Any]:
    """Write a profile handoff seed without generating or copying manuscripts."""
    out = Path(output_dir).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    domain = get_domain_profile(domain_id)
    venue = get_venue_profile(venue_id)
    catalog = build_top_venue_profile_catalog()
    selected_contributions = [
        item
        for item in catalog["contribution_types"]
        if item["contribution_type"] in set(domain.preferred_contribution_types)
    ]
    selected_risks = [
        item
        for item in catalog["desk_reject_risks"]
        if item["risk_id"] in set(venue.reject_risks)
    ]
    selected_items = [
        item
        for item in catalog["required_submission_items"]
        if item["item_id"] in set(venue.required_submission_items)
    ]

    files = {
        "domain_profile.json": domain.to_dict(),
        "venue_profile.json": venue.to_dict(),
        "contribution_types.json": {
            "schema_version": "ara.top_venue.contribution_type_set.v1",
            "contribution_types": selected_contributions,
        },
        "desk_reject_risks.json": {
            "schema_version": "ara.top_venue.desk_reject_risk_set.v1",
            "desk_reject_risks": selected_risks,
        },
        "required_submission_items.json": {
            "schema_version": "ara.top_venue.required_submission_item_set.v1",
            "required_submission_items": selected_items,
        },
    }
    output_files: dict[str, str] = {}
    for filename, payload in files.items():
        path = out / filename
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        output_files[filename] = str(path)

    return {
        "schema_version": "ara.top_venue.profile_export.v1",
        "domain_id": domain.domain_id,
        "venue_id": venue.venue_id,
        "private_manuscript_imports": False,
        "domain_lab_internals_imported": False,
        "output_dir": str(out),
        "output_files": output_files,
    }


def _require_unique(label: str, values: list[str], errors: list[str]) -> None:
    seen: set[str] = set()
    for value in values:
        if not value:
            errors.append(f"{label} must not be empty")
            continue
        if value in seen:
            errors.append(f"duplicate {label}: {value}")
        seen.add(value)


def _require_fields(context: str, payload: dict[str, Any], fields: list[str], errors: list[str]) -> None:
    for name in fields:
        value = payload.get(name)
        if value in (None, "", [], {}):
            errors.append(f"{context} missing required field `{name}`")
