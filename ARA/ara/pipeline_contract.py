"""Feature-flagged bundle-backed pipeline contract.

This module is intentionally a contract evaluator, not a replacement
orchestrator. It wires together the ARA-owned interfaces for literature
scouting, novelty checks, lab dispatch planning, result bundle ingest,
claim-backed drafting, release bundles, and independent reproduction gates.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from ara.labs.bundle_ingest import BundleValidationResult, validate_result_bundle
from ara.labs.dispatcher import DispatchRequest, build_agent_command
from ara.labs.registry import LabRegistry
from ara.literature.novelty import NoveltyAssessment, assess_idea_text, extract_idea_topic
from ara.literature.scout import LiteratureScoutingResult, build_literature_report
from ara.release.bundle import ReleaseBuildResult, build_release_bundle
from ara.release.status import ReleaseCompletionResult, evaluate_release_completion_status
from ara.drafting.context import ClaimBackedDraftingContext, build_claim_backed_drafting_context


PIPELINE_CONTRACT_SCHEMA_VERSION = "ara.bundle_backed_pipeline_contract.v1"
LEGACY_PIPELINE_STAGES = (
    "ideation",
    "planning",
    "experiment",
    "analysis_report",
    "writing",
    "revision",
    "submission",
)

BUNDLE_BACKED_STAGES = (
    "literature_scout",
    "novelty_gate",
    "lab_dispatch",
    "result_bundle_ingest",
    "claim_backed_drafting",
    "independent_reproduction",
    "release_bundle",
)

TRUE_FLAG_VALUES = {"1", "true", "yes", "on", "enabled", "enable"}
FALSE_FLAG_VALUES = {"0", "false", "no", "off", "disabled", "disable"}


@dataclass(frozen=True)
class PipelineStageResult:
    """Machine-readable status for one contract stage."""

    stage: str
    status: str
    message: str
    blocked_by: str | None = None
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "stage": self.stage,
            "status": self.status,
            "message": self.message,
            "data": self.data,
        }
        if self.blocked_by:
            payload["blocked_by"] = self.blocked_by
        return payload


@dataclass(frozen=True)
class PipelineGateResult:
    """A blocking or passing gate in the bundle-backed contract."""

    gate: str
    status: str
    message: str
    blocks: list[str] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)

    @property
    def blocking(self) -> bool:
        return self.status == "block"

    def to_dict(self) -> dict[str, Any]:
        return {
            "gate": self.gate,
            "status": self.status,
            "blocking": self.blocking,
            "message": self.message,
            "blocks": list(self.blocks),
            "data": self.data,
        }


@dataclass(frozen=True)
class PipelineContractResult:
    """Bundle-backed pipeline contract evaluation result."""

    enabled: bool
    final_state: str
    stages: list[PipelineStageResult]
    gates: list[PipelineGateResult]
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    mode: str = "bundle_backed"
    literature: LiteratureScoutingResult | None = None
    novelty: NoveltyAssessment | None = None
    result_bundle_validation: BundleValidationResult | None = None
    drafting_context: ClaimBackedDraftingContext | None = None
    release_build: ReleaseBuildResult | None = None
    release_completion: ReleaseCompletionResult | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    schema_version: str = PIPELINE_CONTRACT_SCHEMA_VERSION

    def stage(self, stage_id: str) -> PipelineStageResult | None:
        return next((stage for stage in self.stages if stage.stage == stage_id), None)

    def gate(self, gate_id: str) -> PipelineGateResult | None:
        return next((gate for gate in self.gates if gate.gate == gate_id), None)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "mode": self.mode,
            "enabled": self.enabled,
            "feature_flag": {
                "name": "bundle_backed_pipeline",
                "enabled": self.enabled,
                "legacy_pipeline_preserved": True,
            },
            "final_state": self.final_state,
            "legacy_stages": list(LEGACY_PIPELINE_STAGES),
            "bundle_backed_stages": list(BUNDLE_BACKED_STAGES),
            "stages": [stage.to_dict() for stage in self.stages],
            "gates": [gate.to_dict() for gate in self.gates],
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "literature": self.literature.to_dict() if self.literature else None,
            "novelty": self.novelty.to_dict() if self.novelty else None,
            "result_bundle_validation": (
                self.result_bundle_validation.to_dict() if self.result_bundle_validation else None
            ),
            "drafting_context": self.drafting_context.to_dict() if self.drafting_context else None,
            "release_build": self.release_build.to_dict() if self.release_build else None,
            "release_completion": self.release_completion.to_dict() if self.release_completion else None,
            "metadata": dict(self.metadata),
        }


def bundle_backed_pipeline_enabled(
    cfg: Mapping[str, Any] | None = None,
    *,
    explicit: bool | None = None,
    env: Mapping[str, str] | None = None,
) -> bool:
    """Return whether the bundle-backed contract path is enabled.

    The default is deliberately false so the existing serial pipeline remains
    the default execution path. The flag can be enabled explicitly, through
    config, or through ``ARA_BUNDLE_BACKED_PIPELINE``.
    """

    if explicit is not None:
        return bool(explicit)

    environ = os.environ if env is None else env
    env_value = environ.get("ARA_BUNDLE_BACKED_PIPELINE")
    parsed_env = _parse_flag(env_value)
    if parsed_env is not None:
        return parsed_env

    if not isinstance(cfg, Mapping):
        return False

    candidates = [
        cfg.get("bundle_backed_pipeline"),
        _nested_get(cfg, "pipeline", "bundle_backed"),
        _nested_get(cfg, "pipeline", "bundle_backed_pipeline"),
        _nested_get(cfg, "orchestrator", "bundle_backed_pipeline"),
    ]
    for candidate in candidates:
        if isinstance(candidate, Mapping):
            parsed = _parse_flag(candidate.get("enabled"))
        else:
            parsed = _parse_flag(candidate)
        if parsed is not None:
            return parsed
    return False


def legacy_pipeline_contract(topic: str = "") -> PipelineContractResult:
    """Return the unchanged legacy pipeline contract when the feature is off."""

    stages = [
        PipelineStageResult(
            stage=stage,
            status="legacy",
            message="Existing serial ARA stage remains the default path.",
        )
        for stage in LEGACY_PIPELINE_STAGES
    ]
    return PipelineContractResult(
        enabled=False,
        mode="legacy",
        final_state="legacy",
        stages=stages,
        gates=[],
        metadata={
            "topic": topic,
            "stage_order": list(LEGACY_PIPELINE_STAGES),
            "bundle_backed_stage_order": list(BUNDLE_BACKED_STAGES),
        },
    )


def evaluate_bundle_backed_pipeline_contract(
    *,
    topic: str,
    cfg: Mapping[str, Any] | None = None,
    enabled: bool | None = None,
    idea_text: str | None = None,
    idea_path: str | Path | None = None,
    papers: str | Path | None = None,
    lab_id: str | None = None,
    lab_registry: LabRegistry | None = None,
    dispatch_goal: str | None = None,
    dispatch_mode: str | None = "smoke",
    result_bundle: str | Path | None = None,
    paper: str | Path | None = None,
    reproduction_bundle: str | Path | None = None,
    release_output: str | Path | None = None,
    release_bundle: str | Path | None = None,
) -> PipelineContractResult:
    """Evaluate the feature-flagged bundle-backed pipeline contract.

    The evaluator never imports domain lab internals and never runs a lab
    command. Lab dispatch is represented by a manifest-derived command only.
    Release building delegates to ARA's release layer, which runs the isolated
    reproduction gate against the provided reproduction bundle. Existing release
    bundles can be evaluated directly through the release completion status
    layer.
    """

    feature_enabled = bundle_backed_pipeline_enabled(cfg, explicit=enabled)
    if not feature_enabled:
        return legacy_pipeline_contract(topic)

    topic_text = _clean(topic)
    idea_body = _load_idea_text(idea_text=idea_text, idea_path=idea_path, fallback=topic_text)
    if not topic_text:
        topic_text = extract_idea_topic(idea_body) or "Untitled bundle-backed pipeline"

    stages: list[PipelineStageResult] = []
    gates: list[PipelineGateResult] = []
    errors: list[str] = []
    warnings: list[str] = []
    metadata: dict[str, Any] = {
        "topic": topic_text,
        "stage_order": list(BUNDLE_BACKED_STAGES),
        "legacy_stage_order": list(LEGACY_PIPELINE_STAGES),
    }

    literature = build_literature_report(topic_text, metadata_path=papers)
    stages.append(
        PipelineStageResult(
            stage="literature_scout",
            status="completed",
            message="Literature scout produced query seeds and prior-art context.",
            data={
                "paper_count": len(literature.papers),
                "prior_art_count": len(literature.prior_art),
                "search_queries": list(literature.seed.search_queries),
            },
        )
    )

    novelty = assess_idea_text(idea_body, topic=topic_text, metadata_path=papers)
    stages.append(
        PipelineStageResult(
            stage="novelty_gate",
            status="completed" if novelty.decision == "accept" else "blocked",
            message=f"Novelty gate decision: {novelty.decision}.",
            data=novelty.to_dict(),
        )
    )
    if novelty.decision != "accept":
        gates.append(
            PipelineGateResult(
                gate="novelty_gate",
                status="block",
                message="Novelty gate did not accept the idea; lab dispatch is blocked.",
                blocks=[
                    "lab_dispatch",
                    "result_bundle_ingest",
                    "claim_backed_drafting",
                    "independent_reproduction",
                    "release_bundle",
                ],
                data={"decision": novelty.decision, "reasons": list(novelty.reasons)},
            )
        )
        stages.extend(
            _blocked_stages(
                (
                    "lab_dispatch",
                    "result_bundle_ingest",
                    "claim_backed_drafting",
                    "independent_reproduction",
                    "release_bundle",
                ),
                blocked_by="novelty_gate",
                message="Blocked until the novelty gate accepts the idea.",
            )
        )
        return PipelineContractResult(
            enabled=True,
            final_state="blocked",
            stages=stages,
            gates=gates,
            warnings=warnings,
            mode="bundle_backed",
            literature=literature,
            novelty=novelty,
            metadata=metadata,
        )
    gates.append(
        PipelineGateResult(
            gate="novelty_gate",
            status="pass",
            message="Novelty gate accepted the idea for study planning and lab dispatch.",
            data={"decision": novelty.decision},
        )
    )

    dispatch_command: list[str] | None = None
    if lab_id:
        registry = lab_registry or LabRegistry.from_config(dict(cfg or {}))
        entry = registry.inspect(lab_id)
        if entry.valid:
            try:
                dispatch_command = build_agent_command(
                    entry,
                    DispatchRequest(
                        lab_id=entry.lab_id,
                        goal=dispatch_goal or topic_text,
                        mode=dispatch_mode,
                    ),
                )
            except Exception as exc:
                errors.append(f"Could not build lab dispatch command: {exc}")
        else:
            errors.extend(entry.errors)
        stages.append(
            PipelineStageResult(
                stage="lab_dispatch",
                status="completed" if dispatch_command else "failed",
                message=(
                    "Lab dispatch command was planned from the lab manifest."
                    if dispatch_command
                    else "Lab dispatch could not be planned."
                ),
                data={"lab_id": lab_id, "command": dispatch_command, "lab": entry.to_dict()},
            )
        )
        gates.append(
            PipelineGateResult(
                gate="lab_dispatch",
                status="pass" if dispatch_command else "block",
                message=(
                    "Lab dispatch is manifest-backed and ready."
                    if dispatch_command
                    else "Lab dispatch is blocked by an invalid or missing lab manifest."
                ),
                blocks=[] if dispatch_command else ["result_bundle_ingest", "claim_backed_drafting", "release_bundle"],
                data={"lab_id": lab_id, "command": dispatch_command},
            )
        )
        if not dispatch_command:
            stages.extend(
                _blocked_stages(
                    ("result_bundle_ingest", "claim_backed_drafting", "independent_reproduction", "release_bundle"),
                    blocked_by="lab_dispatch",
                    message="Blocked until lab dispatch can be planned from a valid manifest.",
                )
            )
            return PipelineContractResult(
                enabled=True,
                final_state="failed",
                stages=stages,
                gates=gates,
                errors=errors,
                warnings=warnings,
                literature=literature,
                novelty=novelty,
                metadata=metadata,
            )
    else:
        if release_bundle:
            stages.append(
                PipelineStageResult(
                    stage="lab_dispatch",
                    status="completed",
                    message="Existing release bundle supplied; lab dispatch provenance is bundle-backed.",
                    data={"release_bundle": str(Path(release_bundle).expanduser())},
                )
            )
        else:
            warnings.append("No lab_id supplied; lab dispatch remains a pending contract stage.")
            stages.append(
                PipelineStageResult(
                    stage="lab_dispatch",
                    status="pending",
                    message="No lab id was supplied; dispatch is not planned yet.",
                )
            )
    result_validation: BundleValidationResult | None = None
    drafting_context: ClaimBackedDraftingContext | None = None
    if result_bundle:
        result_validation = validate_result_bundle(result_bundle)
        stages.append(
            PipelineStageResult(
                stage="result_bundle_ingest",
                status="completed" if result_validation.valid else "failed",
                message=(
                    "Result bundle passed ingest validation."
                    if result_validation.valid
                    else "Result bundle failed ingest validation."
                ),
                data={
                    "path": str(result_validation.path),
                    "valid": result_validation.valid,
                    "bundle_type": result_validation.bundle_type,
                    "errors": list(result_validation.errors),
                },
            )
        )
        if not result_validation.valid:
            errors.extend(result_validation.errors)
            gates.append(
                PipelineGateResult(
                    gate="result_bundle_ingest",
                    status="block",
                    message="Invalid result bundle blocks claim-backed drafting.",
                    blocks=["claim_backed_drafting", "independent_reproduction", "release_bundle"],
                    data={"errors": list(result_validation.errors)},
                )
            )
            stages.extend(
                _blocked_stages(
                    ("claim_backed_drafting", "independent_reproduction", "release_bundle"),
                    blocked_by="result_bundle_ingest",
                    message="Blocked until the result bundle validates.",
                )
            )
            return PipelineContractResult(
                enabled=True,
                final_state="failed",
                stages=stages,
                gates=gates,
                errors=errors,
                warnings=warnings,
                literature=literature,
                novelty=novelty,
                result_bundle_validation=result_validation,
                metadata=metadata,
            )
        gates.append(
            PipelineGateResult(
                gate="result_bundle_ingest",
                status="pass",
                message="Result bundle is valid for claim-backed drafting.",
                data={"bundle_type": result_validation.bundle_type},
            )
        )

        drafting_context = build_claim_backed_drafting_context(result_bundle, validation=result_validation)
        stages.append(
            PipelineStageResult(
                stage="claim_backed_drafting",
                status="completed" if drafting_context.valid else "blocked",
                message=(
                    "Drafting context contains allowed supported, verified, reproduced, or confirmed-with-reproduction claims."
                    if drafting_context.valid
                    else "Drafting context has no allowed claims."
                ),
                data=drafting_context.to_dict(),
            )
        )
        if not drafting_context.valid:
            errors.extend(drafting_context.errors)
            gates.append(
                PipelineGateResult(
                    gate="claim_backed_drafting",
                    status="block",
                    message=(
                        "Drafting is blocked because no supported, verified, reproduced, "
                        "or confirmed-with-reproduction claims are available."
                    ),
                    blocks=["independent_reproduction", "release_bundle"],
                    data={"errors": list(drafting_context.errors)},
                )
            )
            stages.extend(
                _blocked_stages(
                    ("independent_reproduction", "release_bundle"),
                    blocked_by="claim_backed_drafting",
                    message="Blocked until at least one allowed claim is available.",
                )
            )
            return PipelineContractResult(
                enabled=True,
                final_state="failed",
                stages=stages,
                gates=gates,
                errors=errors,
                warnings=warnings,
                literature=literature,
                novelty=novelty,
                result_bundle_validation=result_validation,
                drafting_context=drafting_context,
                metadata=metadata,
            )
        gates.append(
            PipelineGateResult(
                gate="claim_backed_drafting",
                status="pass",
                message="Drafting may cite only allowed bundle claims.",
                data={"allowed_claim_count": len(drafting_context.allowed_claims)},
            )
        )
    else:
        warnings.append("No result_bundle supplied; ingest and drafting remain pending.")
        stages.extend(
            [
                PipelineStageResult(
                    stage="result_bundle_ingest",
                    status="pending",
                    message="Waiting for a domain result bundle.",
                ),
                PipelineStageResult(
                    stage="claim_backed_drafting",
                    status="blocked",
                    blocked_by="result_bundle_ingest",
                    message="Claim-backed drafting waits for a valid result bundle.",
                ),
            ]
        )

    release_build: ReleaseBuildResult | None = None
    release_completion: ReleaseCompletionResult | None = None
    release_inputs_present = bool(paper and result_bundle and reproduction_bundle and release_output)
    if release_bundle:
        release_completion = evaluate_release_completion_status(release_bundle)
        metadata["release_completion"] = _release_completion_summary(release_completion)
        _append_release_completion_stages(stages, gates, release_completion)
        if not release_completion.completed:
            errors.extend(release_completion.errors)
        return PipelineContractResult(
            enabled=True,
            final_state=release_completion.status,
            stages=stages,
            gates=gates,
            errors=_dedupe(errors),
            warnings=[*warnings, *release_completion.warnings],
            literature=literature,
            novelty=novelty,
            result_bundle_validation=result_validation,
            drafting_context=drafting_context,
            release_completion=release_completion,
            metadata=metadata,
        )

    if release_inputs_present:
        release_build = build_release_bundle(
            paper=paper,
            result_bundle=result_bundle,
            reproduction_bundle=reproduction_bundle,
            out=release_output,
        )
        release_completion = evaluate_release_completion_status(release_build.path)
        metadata["release_completion"] = _release_completion_summary(release_completion)
        reproduction_run = release_build.reproduction_run
        if reproduction_run is not None:
            reproduction_passed = reproduction_run.project_completion_allowed
            stages.append(
                PipelineStageResult(
                    stage="independent_reproduction",
                    status="completed" if reproduction_passed else "failed",
                    message=(
                        "Independent reproduction allows project completion."
                        if reproduction_passed
                        else "Independent reproduction failed and blocks release completion."
                    ),
                    data=reproduction_run.to_dict(),
                )
            )
            gates.append(
                PipelineGateResult(
                    gate="independent_reproduction",
                    status="pass" if reproduction_passed else "block",
                    message=(
                        "Independent reproduction passed."
                        if reproduction_passed
                        else "Failed reproduction blocks release completion."
                    ),
                    blocks=[] if reproduction_passed else ["release_bundle"],
                    data={
                        "status": reproduction_run.status,
                        "project_completion_allowed": reproduction_run.project_completion_allowed,
                    },
                )
            )
        else:
            stages.append(
                PipelineStageResult(
                    stage="independent_reproduction",
                    status="failed",
                    message="Independent reproduction could not run from the supplied release inputs.",
                    data={"errors": list(release_build.errors)},
                )
            )
            gates.append(
                PipelineGateResult(
                    gate="independent_reproduction",
                    status="block",
                    message="Release inputs did not reach the independent reproduction gate.",
                    blocks=["release_bundle"],
                    data={"errors": list(release_build.errors)},
                )
            )

        release_completion_allowed = release_completion.completed
        stages.append(
            PipelineStageResult(
                stage="release_bundle",
                status="completed" if release_completion_allowed else "blocked",
                message=(
                    "Release bundle validates and may complete."
                    if release_completion_allowed
                    else "Release completion status blocks project completion."
                ),
                blocked_by=None if release_completion_allowed else "independent_reproduction",
                data={
                    "path": str(release_build.path),
                    "valid": release_build.valid,
                    "completion_status": release_completion.status,
                    "project_completion_allowed": release_completion.project_completion_allowed,
                    "reasons": list(release_completion.reasons),
                    "errors": list(release_build.errors),
                },
            )
        )
        gates.append(
            PipelineGateResult(
                gate="release_bundle",
                status="pass" if release_completion_allowed else "block",
                message=(
                    "Release bundle completed."
                    if release_completion_allowed
                    else "Release completion is blocked by release status evaluation."
                ),
                data={
                    "valid": release_build.valid,
                    "completion_status": release_completion.status,
                    "project_completion_allowed": release_completion.project_completion_allowed,
                    "reasons": list(release_completion.reasons),
                    "errors": list(release_completion.errors),
                },
            )
        )
        if not release_completion_allowed:
            errors.extend(release_completion.errors or release_build.errors)
            return PipelineContractResult(
                enabled=True,
                final_state=release_completion.status,
                stages=stages,
                gates=gates,
                errors=_dedupe(errors),
                warnings=[*warnings, *release_build.warnings, *release_completion.warnings],
                literature=literature,
                novelty=novelty,
                result_bundle_validation=result_validation,
                drafting_context=drafting_context,
                release_build=release_build,
                release_completion=release_completion,
                metadata=metadata,
            )
    else:
        missing_release_inputs = [
            name
            for name, value in (
                ("paper", paper),
                ("result_bundle", result_bundle),
                ("reproduction_bundle", reproduction_bundle),
                ("release_output", release_output),
            )
            if not value
        ]
        warnings.append(
            "Release bundle stage is pending; provide --release-bundle or missing build inputs: "
            + ", ".join(missing_release_inputs)
            + "."
        )
        stages.extend(
            [
                PipelineStageResult(
                    stage="independent_reproduction",
                    status="pending",
                    message="Waiting for paper, result bundle, reproduction bundle, and release output inputs.",
                    data={"missing_inputs": missing_release_inputs},
                ),
                PipelineStageResult(
                    stage="release_bundle",
                    status="pending",
                    message="Waiting for the independent reproduction gate and release inputs.",
                    data={"missing_inputs": missing_release_inputs},
                ),
            ]
        )

    final_state = "completed" if release_inputs_present else "pending"
    return PipelineContractResult(
        enabled=True,
        final_state=final_state,
        stages=stages,
        gates=gates,
        errors=errors,
        warnings=warnings,
        literature=literature,
        novelty=novelty,
        result_bundle_validation=result_validation,
        drafting_context=drafting_context,
        release_build=release_build,
        release_completion=release_completion,
        metadata=metadata,
    )


def _append_release_completion_stages(
    stages: list[PipelineStageResult],
    gates: list[PipelineGateResult],
    release_completion: ReleaseCompletionResult,
) -> None:
    status = release_completion.status
    reproduction = release_completion.reproduction_status or {}
    reason_data = {
        "completion_status": status,
        "project_completion_allowed": release_completion.project_completion_allowed,
        "reasons": list(release_completion.reasons),
        "errors": list(release_completion.errors),
    }

    if status == "completed":
        reproduction_stage_status = "completed"
        reproduction_message = "Independent reproduction status allows project completion."
        release_stage_status = "completed"
        release_message = "Release bundle status allows project completion."
        blocked_by = None
    elif status == "failed":
        reproduction_stage_status = "failed"
        reproduction_message = "Independent reproduction status blocks project completion."
        release_stage_status = "blocked"
        release_message = "Release completion is blocked by failed independent reproduction."
        blocked_by = "independent_reproduction"
    elif status == "needs_reproduction":
        reproduction_stage_status = "needs_reproduction"
        reproduction_message = "Independent reproduction status is missing or incomplete."
        release_stage_status = "blocked"
        release_message = "Release completion needs independent reproduction."
        blocked_by = "independent_reproduction"
    else:
        reproduction_stage_status = "blocked"
        reproduction_message = "Release bundle structure blocks independent reproduction status acceptance."
        release_stage_status = "blocked"
        release_message = "Release completion is blocked by structural release issues."
        blocked_by = "release_bundle"

    stages.append(
        PipelineStageResult(
            stage="independent_reproduction",
            status=reproduction_stage_status,
            message=reproduction_message,
            data={**reason_data, "reproduction_status": reproduction},
        )
    )
    gates.append(
        PipelineGateResult(
            gate="independent_reproduction",
            status="pass" if status == "completed" else "block",
            message=reproduction_message,
            blocks=[] if status == "completed" else ["release_bundle"],
            data={**reason_data, "reproduction_status": reproduction},
        )
    )
    stages.append(
        PipelineStageResult(
            stage="release_bundle",
            status=release_stage_status,
            message=release_message,
            blocked_by=blocked_by,
            data={
                **reason_data,
                "path": str(release_completion.path),
                "release_bundle_valid": release_completion.release_bundle_valid,
            },
        )
    )
    gates.append(
        PipelineGateResult(
            gate="release_bundle",
            status="pass" if status == "completed" else "block",
            message=release_message,
            blocks=[],
            data={
                **reason_data,
                "path": str(release_completion.path),
                "release_bundle_valid": release_completion.release_bundle_valid,
            },
        )
    )


def _release_completion_summary(release_completion: ReleaseCompletionResult) -> dict[str, Any]:
    return {
        "path": str(release_completion.path),
        "status": release_completion.status,
        "completed": release_completion.completed,
        "project_completion_allowed": release_completion.project_completion_allowed,
        "release_bundle_valid": release_completion.release_bundle_valid,
        "reason_count": len(release_completion.reasons),
        "reasons": list(release_completion.reasons),
    }


def _dedupe(messages: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for message in messages:
        if message in seen:
            continue
        seen.add(message)
        unique.append(message)
    return unique


def _nested_get(mapping: Mapping[str, Any], first: str, second: str) -> Any:
    value = mapping.get(first)
    if not isinstance(value, Mapping):
        return None
    return value.get(second)


def _parse_flag(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in TRUE_FLAG_VALUES:
            return True
        if lowered in FALSE_FLAG_VALUES:
            return False
    return None


def _clean(value: Any) -> str:
    return str(value or "").strip()


def _load_idea_text(*, idea_text: str | None, idea_path: str | Path | None, fallback: str) -> str:
    if idea_text is not None:
        return str(idea_text)
    if idea_path is not None:
        return Path(idea_path).expanduser().read_text(encoding="utf-8")
    return fallback


def _blocked_stages(
    stage_ids: tuple[str, ...],
    *,
    blocked_by: str,
    message: str,
) -> list[PipelineStageResult]:
    return [
        PipelineStageResult(
            stage=stage_id,
            status="blocked",
            blocked_by=blocked_by,
            message=message,
        )
        for stage_id in stage_ids
    ]
