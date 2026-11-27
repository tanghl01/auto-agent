"""Research deepening planner for weak contribution and evidence signals.

The planner sits on the public ARA side of the boundary. It consumes the
contribution model and emits domain-lab task packages instead of letting weak
main claims be promoted by a writing layer.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from ara.contribution_model import (
    ContributionAlignment,
    ContributionModelResult,
    EvidenceGap,
    SUFFICIENCY_RANK,
    build_contribution_model,
)
from ara.labs.dispatcher import resolve_bundle_execution_command
from ara.labs.registry import LabRegistry
from ara.top_venue_profiles import DomainProfile, VenueProfile


DEEPENING_PLAN_SCHEMA_VERSION = "ara.research_deepening_plan.v1"
DEEPENING_TASK_SCHEMA_VERSION = "ara.research_deepening_task_package.v1"
WRITING_GATE_SCHEMA_VERSION = "ara.research_deepening_writing_gate.v1"

KNOWN_DOMAIN_LABS = {"aira", "amra", "abra"}
LAB_BUNDLE_TYPES = {
    "aira": "aira_result_bundle",
    "amra": "amra_result_bundle",
    "abra": "abra_result_bundle",
}


@dataclass(frozen=True)
class WritingGate:
    status: str
    formal_writing_allowed: bool
    retarget_recommended: bool
    blocked_claim_ids: list[str]
    reason: str
    permitted_output: str = "public_diagnostic_or_draft_only"
    schema_version: str = WRITING_GATE_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DeepeningTaskPackage:
    task_id: str
    claim_id: str
    claim_text: str
    lab_id: str
    lab_kind: str
    domain_id: str
    contribution_type: str
    expected_bundle_type: str
    dispatch_mode: str
    command_name: str
    executable: bool
    dispatch_status: str
    goal: str
    missing_evidence: list[str]
    acceptance: list[str]
    writing_instruction: str
    dispatch: dict[str, Any] | None = None
    schema_version: str = DEEPENING_TASK_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        if self.dispatch is None:
            payload["dispatch"] = None
        return payload


@dataclass(frozen=True)
class ResearchDeepeningPlan:
    topic: str
    domain: DomainProfile
    venue: VenueProfile
    writing_gate: WritingGate
    task_packages: list[DeepeningTaskPackage]
    contribution_alignment: list[ContributionAlignment]
    evidence_gaps: list[EvidenceGap]
    warnings: list[str] = field(default_factory=list)
    output_files: dict[str, str] = field(default_factory=dict)
    schema_version: str = DEEPENING_PLAN_SCHEMA_VERSION

    @property
    def formal_manuscript_generated(self) -> bool:
        return False

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "topic": self.topic,
            "domain_profile": self.domain.to_dict(),
            "venue_profile": self.venue.to_dict(),
            "writing_gate": self.writing_gate.to_dict(),
            "task_packages": [item.to_dict() for item in self.task_packages],
            "contribution_alignment": [item.to_dict() for item in self.contribution_alignment],
            "evidence_gaps": [item.to_dict() for item in self.evidence_gaps],
            "warnings": list(self.warnings),
            "formal_manuscript_generated": False,
            "public_ara_formal_manuscript_generated": False,
            "output_files": dict(self.output_files),
        }


class ResearchDeepeningPlanner:
    """State-light planner facade for contribution deepening tasks."""

    def __init__(
        self,
        *,
        lab_registry: LabRegistry | None = None,
        task_output_root: str | Path | None = None,
    ) -> None:
        self.lab_registry = lab_registry
        self.task_output_root = task_output_root

    def plan_from_bundle(
        self,
        result_bundle: str | Path,
        *,
        topic: str | None = None,
        domain_id: str | None = None,
        venue_id: str = "generic_top_tier",
        metadata_path: str | Path | None = None,
        memory_path: str | Path | None = None,
    ) -> ResearchDeepeningPlan:
        return build_research_deepening_plan(
            result_bundle,
            topic=topic,
            domain_id=domain_id,
            venue_id=venue_id,
            metadata_path=metadata_path,
            memory_path=memory_path,
            lab_registry=self.lab_registry,
            task_output_root=self.task_output_root,
        )

    def plan_from_model(self, contribution: ContributionModelResult) -> ResearchDeepeningPlan:
        return build_research_deepening_plan_from_model(
            contribution,
            lab_registry=self.lab_registry,
            task_output_root=self.task_output_root,
        )


def build_research_deepening_plan(
    result_bundle: str | Path,
    *,
    topic: str | None = None,
    domain_id: str | None = None,
    venue_id: str = "generic_top_tier",
    metadata_path: str | Path | None = None,
    memory_path: str | Path | None = None,
    lab_registry: LabRegistry | None = None,
    task_output_root: str | Path | None = None,
) -> ResearchDeepeningPlan:
    """Build a deepening plan directly from a result bundle."""

    contribution = build_contribution_model(
        result_bundle,
        topic=topic,
        domain_id=domain_id,
        venue_id=venue_id,
        metadata_path=metadata_path,
        memory_path=memory_path,
    )
    return build_research_deepening_plan_from_model(
        contribution,
        lab_registry=lab_registry,
        task_output_root=task_output_root,
    )


def build_research_deepening_plan_from_model(
    contribution: ContributionModelResult,
    *,
    lab_registry: LabRegistry | None = None,
    task_output_root: str | Path | None = None,
) -> ResearchDeepeningPlan:
    """Convert contribution gaps into domain-lab task packages."""

    weak_main_claims = _weak_main_claims(contribution)
    gap_by_claim = {gap.claim_id: gap for gap in contribution.evidence_gaps}
    tasks: list[DeepeningTaskPackage] = []
    warnings: list[str] = []

    if contribution.contribution_alignment:
        for alignment in contribution.contribution_alignment:
            gap = gap_by_claim.get(alignment.claim_id)
            if not gap and alignment.allowed_in_private_manuscript:
                continue
            missing = list(gap.missing_evidence if gap else alignment.missing_evidence)
            if not missing:
                missing = ["stronger_prior_art_contrast_or_claim_scope_decision"]
            tasks.append(
                _task_for_alignment(
                    contribution.domain,
                    contribution.venue,
                    alignment,
                    missing,
                    lab_registry=lab_registry,
                    task_output_root=task_output_root,
                )
            )
    else:
        missing = _validated_claim_missing_evidence(contribution)
        tasks.append(
            _task_for_missing_validated_claim(
                contribution.domain,
                contribution.venue,
                missing,
                lab_registry=lab_registry,
                task_output_root=task_output_root,
            )
        )

    future_tasks = [task for task in tasks if task.lab_kind == "future_lab"]
    if future_tasks:
        warnings.append("Some evidence gaps require a future lab manifest before ARA can dispatch them.")

    gate = _writing_gate(contribution, weak_main_claims, tasks)
    return ResearchDeepeningPlan(
        topic=contribution.topic,
        domain=contribution.domain,
        venue=contribution.venue,
        writing_gate=gate,
        task_packages=tasks,
        contribution_alignment=contribution.contribution_alignment,
        evidence_gaps=contribution.evidence_gaps,
        warnings=warnings,
    )


def write_research_deepening_plan_artifacts(
    plan: ResearchDeepeningPlan,
    output_dir: str | Path,
) -> ResearchDeepeningPlan:
    out = Path(output_dir).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    output_files = {
        "research_deepening_plan.json": str(out / "research_deepening_plan.json"),
        "research_deepening_tasks.md": str(out / "research_deepening_tasks.md"),
    }
    written = ResearchDeepeningPlan(
        topic=plan.topic,
        domain=plan.domain,
        venue=plan.venue,
        writing_gate=plan.writing_gate,
        task_packages=plan.task_packages,
        contribution_alignment=plan.contribution_alignment,
        evidence_gaps=plan.evidence_gaps,
        warnings=plan.warnings,
        output_files=output_files,
    )
    (out / "research_deepening_plan.json").write_text(
        json.dumps(written.to_dict(), indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (out / "research_deepening_tasks.md").write_text(render_research_deepening_tasks(written), encoding="utf-8")
    return written


def render_research_deepening_tasks(plan: ResearchDeepeningPlan) -> str:
    lines = [
        f"# Research Deepening Plan: {plan.topic}",
        "",
        f"- Domain: `{plan.domain.domain_id}`",
        f"- Venue: `{plan.venue.venue_id}`",
        f"- Writing gate: `{plan.writing_gate.status}`",
        f"- Formal manuscript generated in public ARA: `{str(plan.formal_manuscript_generated).lower()}`",
        "",
        "| Task | Lab | Dispatch Mode | Executable | Missing Evidence |",
        "| --- | --- | --- | --- | --- |",
    ]
    for task in plan.task_packages:
        lines.append(
            f"| {task.task_id} | {task.lab_id} | {task.dispatch_mode} | "
            f"{str(task.executable).lower()} | {_join_cell(task.missing_evidence)} |"
        )
    if not plan.task_packages:
        lines.append("| none | none | none | false | none |")
    lines.append("")
    lines.append("## Writing Gate")
    lines.append("")
    lines.append(plan.writing_gate.reason)
    lines.append("")
    return "\n".join(lines)


def _weak_main_claims(contribution: ContributionModelResult) -> list[ContributionAlignment]:
    weak: list[ContributionAlignment] = []
    for alignment in contribution.contribution_alignment:
        if alignment.role != "main_contribution":
            continue
        threshold = contribution.venue.contribution_thresholds.get("main_contribution", "sufficient")
        if not alignment.allowed_in_private_manuscript:
            weak.append(alignment)
            continue
        if SUFFICIENCY_RANK.get(alignment.venue_sufficiency, 0) < SUFFICIENCY_RANK.get(threshold, 2):
            weak.append(alignment)
    return weak


def _writing_gate(
    contribution: ContributionModelResult,
    weak_main_claims: list[ContributionAlignment],
    tasks: list[DeepeningTaskPackage],
) -> WritingGate:
    if not contribution.contribution_alignment:
        return WritingGate(
            status="blocked",
            formal_writing_allowed=False,
            retarget_recommended=False,
            blocked_claim_ids=["validated-claim-unavailable"],
            reason="Formal writing is blocked because no validated citable claim is available.",
        )
    if weak_main_claims:
        executable_known_tasks = [task for task in tasks if task.executable and task.lab_kind == "domain_lab"]
        if executable_known_tasks:
            return WritingGate(
                status="blocked",
                formal_writing_allowed=False,
                retarget_recommended=False,
                blocked_claim_ids=[item.claim_id for item in weak_main_claims],
                reason="Formal writing is blocked until domain lab deepening produces stronger evidence for the main claim.",
            )
        return WritingGate(
            status="retarget",
            formal_writing_allowed=False,
            retarget_recommended=True,
            blocked_claim_ids=[item.claim_id for item in weak_main_claims],
            reason="The main claim is too weak for the target venue and no executable current lab package is available.",
        )
    return WritingGate(
        status="allowed",
        formal_writing_allowed=True,
        retarget_recommended=False,
        blocked_claim_ids=[],
        reason="No weak main contribution claim was detected by the deepening planner.",
        permitted_output="private_formal_writing_pointer_allowed",
    )


def _task_for_alignment(
    domain: DomainProfile,
    venue: VenueProfile,
    alignment: ContributionAlignment,
    missing: list[str],
    *,
    lab_registry: LabRegistry | None,
    task_output_root: str | Path | None,
) -> DeepeningTaskPackage:
    lab_id = _lab_id_for_domain(domain)
    return _build_task(
        task_id=f"deepen-{alignment.claim_id}",
        claim_id=alignment.claim_id,
        lab_id=lab_id,
        domain=domain,
        venue=venue,
        contribution_type=alignment.contribution_type,
        missing=missing,
        claim_text=alignment.claim,
        lab_registry=lab_registry,
        task_output_root=task_output_root,
    )


def _task_for_missing_validated_claim(
    domain: DomainProfile,
    venue: VenueProfile,
    missing: list[str],
    *,
    lab_registry: LabRegistry | None,
    task_output_root: str | Path | None,
) -> DeepeningTaskPackage:
    lab_id = _lab_id_for_domain(domain)
    return _build_task(
        task_id="deepen-validated-claim-unavailable",
        claim_id="validated-claim-unavailable",
        lab_id=lab_id,
        domain=domain,
        venue=venue,
        contribution_type="claim_repair",
        missing=missing,
        claim_text="Produce at least one validated, evidence-backed main claim.",
        lab_registry=lab_registry,
        task_output_root=task_output_root,
    )


def _build_task(
    *,
    task_id: str,
    claim_id: str,
    lab_id: str,
    domain: DomainProfile,
    venue: VenueProfile,
    contribution_type: str,
    missing: list[str],
    claim_text: str,
    lab_registry: LabRegistry | None,
    task_output_root: str | Path | None,
) -> DeepeningTaskPackage:
    lab_kind = "domain_lab" if lab_id in KNOWN_DOMAIN_LABS else "future_lab"
    expected_bundle_type = LAB_BUNDLE_TYPES.get(lab_id, f"{lab_id}_result_bundle")
    dispatch_mode = _dispatch_mode(lab_id, missing)
    command_name = "bundle-execution" if lab_kind == "domain_lab" else "future-lab-manifest-required"
    dispatch: dict[str, Any] | None = None
    dispatch_status = "not_checked"
    executable = lab_kind == "domain_lab"

    if lab_registry and lab_kind == "domain_lab":
        output_dir = _task_output_dir(task_output_root, task_id, expected_bundle_type)
        task_package_path = Path(output_dir).parent / "task_package.json"
        resolution = resolve_bundle_execution_command(
            lab_registry.inspect(lab_id),
            mode=dispatch_mode,
            output_dir=output_dir,
            task_package_path=task_package_path,
        )
        dispatch = {
            "allowed": resolution.allowed,
            "command": resolution.command.to_dict() if resolution.command else None,
            "checks": list(resolution.checks),
            "errors": list(resolution.errors),
            "blocked_reasons": list(resolution.blocked_reasons),
            "task_package_path": str(task_package_path),
        }
        dispatch_status = "ready" if resolution.allowed else "blocked"
        executable = resolution.allowed
    elif lab_kind == "future_lab":
        executable = False
        dispatch_status = "future_lab_required"

    return DeepeningTaskPackage(
        task_id=task_id,
        claim_id=claim_id,
        claim_text=claim_text,
        lab_id=lab_id,
        lab_kind=lab_kind,
        domain_id=domain.domain_id,
        contribution_type=contribution_type,
        expected_bundle_type=expected_bundle_type,
        dispatch_mode=dispatch_mode,
        command_name=command_name,
        executable=executable,
        dispatch_status=dispatch_status,
        goal=_goal_text(domain, venue, claim_text, missing),
        missing_evidence=list(dict.fromkeys(missing)),
        acceptance=_acceptance(domain, expected_bundle_type, missing),
        writing_instruction="Do not promote this claim in formal writing until a validated follow-up bundle closes the gap.",
        dispatch=dispatch,
    )


def _validated_claim_missing_evidence(contribution: ContributionModelResult) -> list[str]:
    missing = ["validated_result_bundle", "supported_or_verified_claim", "resolved_artifact_dependencies"]
    context = contribution.context
    for error in context.errors[:3]:
        missing.append(f"context_error:{error}")
    return missing


def _lab_id_for_domain(domain: DomainProfile) -> str:
    lab = str(domain.handoff_lab or "").strip()
    if lab:
        return lab
    return f"{domain.domain_id}_lab"


def _dispatch_mode(lab_id: str, missing: list[str]) -> str:
    text = " ".join(missing).lower()
    if lab_id == "amra":
        return "known-problem-smoke"
    if lab_id == "abra":
        return "replay-feasibility"
    if lab_id == "aira":
        local_repair_markers = {
            "validated_result_bundle",
            "supported_or_verified_claim",
            "resolved_artifact_dependencies",
            "context_error:",
        }
        if any(marker in text for marker in local_repair_markers):
            return "production-local"
        return "production-open"
    return "manifest-required"


def _task_output_dir(root: str | Path | None, task_id: str, bundle_type: str) -> Path:
    base = Path(root).expanduser() if root else Path("deepening_runs")
    return base / task_id / bundle_type


def _goal_text(
    domain: DomainProfile,
    venue: VenueProfile,
    claim_text: str,
    missing: list[str],
) -> str:
    missing_text = ", ".join(missing)
    return (
        f"Deepen `{domain.display_name}` evidence for `{venue.display_name}`. "
        f"Target claim: {claim_text or 'validated main claim unavailable'}. "
        f"Close evidence gaps: {missing_text}."
    )


def _acceptance(domain: DomainProfile, expected_bundle_type: str, missing: list[str]) -> list[str]:
    items = [
        f"Produce a validated `{expected_bundle_type}` result bundle.",
        "Every new or strengthened claim must cite declared artifacts.",
        "Limitations must preserve any still-open evidence gap.",
    ]
    if domain.domain_id == "ai_ml":
        items.append("Include benchmark, baseline/error analysis, reproduction, or uncertainty artifacts as applicable.")
    elif domain.domain_id == "mathematics":
        items.append("Include formal statement, proof/dependency, and Lean verification metadata as applicable.")
    elif domain.domain_id == "blockchain_security":
        items.append("Include threat model, replay/trace evidence, and false-positive triage artifacts as applicable.")
    elif missing:
        items.append("Expose a research_lab.yaml manifest before ARA dispatch if this is a future lab.")
    return items


def _join_cell(items: list[str]) -> str:
    return "<br>".join(str(item) for item in items) if items else "none"
