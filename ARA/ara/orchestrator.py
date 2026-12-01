"""Main orchestrator — serial public pipeline ending in formal manuscript generation."""

from functools import wraps
import logging
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ara.agents.ideation import IdeationAgent
from ara.agents.planning import PlanningAgent
from ara.agents.experiment import ExperimentAgent
from ara.agents.analysis_report import AnalysisReportAgent
from ara.agents.drafting import DraftingAgent
from ara.agents.revision import RevisionAgent
from ara.agents.submission import SubmissionAgent
from ara.agents.writing import WritingAgent
from ara.api_providers import api_model_selection
from ara.config import load_config, resolve_execution_python
from ara.labs.bundle_ingest import materialize_result_bundle_handoff, validate_result_bundle
from ara.labs.dispatcher import dispatch_lab_bundle_command
from ara.labs.registry import LabRegistry
from ara.llm import LLMClient
from ara.math_manuscript_pipeline import (
    build_math_manuscript_from_result_bundle,
    is_formal_math_amra_context,
)
from ara.pipeline_contract import BUNDLE_BACKED_STAGES, evaluate_bundle_backed_pipeline_contract
from ara.checkpoint import reusable_receipts, run_path, save_stage_receipt, stage_receipt
from ara.file_lock import LockBusy, exclusive_lock
from ara.shared_fs import ProjectFS, file_digest
from ara.stage_limiter import acquire_stage_slot

logger = logging.getLogger("ara.orchestrator")
PIPELINE_STAGES = (
    "ideation",
    "planning",
    "experiment",
    "analysis_report",
    "writing",
    "revision",
    "submission",
)
BUNDLE_BACKED_ORCHESTRATOR_SCHEMA_VERSION = "ara.bundle_backed_orchestrator_run.v1"
BUNDLE_BACKED_DEFAULT_SMOKE_IDEA = (
    "AIRA fixture smoke execution adds a new manifest-backed production dispatch path for ARA. "
    "Unlike the prior dry-run contract baseline, this local benchmark produces a deterministic result bundle, "
    "compares the bundle to the shared ingestion contract, records artifact evidence, and validates the "
    "reproduction-backed claim path without network access or live model calls."
)


def slugify_project_name(topic: str, max_length: int = 60) -> str:
    slug = str(topic or "").strip().lower()[:max_length]
    for ch in " ,:;'\"!?/\\()[]{}":
        slug = slug.replace(ch, "-")
    slug = "-".join(part for part in slug.split("-") if part)
    return slug or "ara-project"


def resolve_project_name(topic: str, project_name: str | None = None) -> str:
    name = str(project_name or "").strip()
    name = name or slugify_project_name(topic)
    if name in {".", ".."} or name.startswith(".") or any(char in name for char in '/\\:<>"|?*'):
        raise ValueError("Project name must be a single directory name.")
    return name


def validate_stage_sequence(
    start_from: str,
    stop_after: str | None = None,
    *,
    stages: tuple[str, ...] | list[str] | None = None,
) -> None:
    stage_order = tuple(stages or PIPELINE_STAGES)
    if start_from not in stage_order:
        raise ValueError(f"Unknown start stage: {start_from}")
    if stop_after is None:
        return
    if stop_after not in stage_order:
        raise ValueError(f"Unknown stop stage: {stop_after}")
    if stage_order.index(stop_after) < stage_order.index(start_from):
        raise ValueError(
            f"stop_after={stop_after} must not come before start_from={start_from}"
        )


def validate_pipeline_request(
    cfg: dict[str, Any],
    topic: str,
    project_name: str | None = None,
    *,
    start_from: str = "ideation",
    stop_after: str | None = None,
    stages: tuple[str, ...] | list[str] | None = None,
) -> str:
    stage_order = tuple(stages or PIPELINE_STAGES)
    validate_stage_sequence(start_from, stop_after, stages=stage_order)
    topic_text = str(topic or "").strip()
    resolved_project_name = resolve_project_name(topic_text, project_name)
    if start_from == stage_order[0] and not topic_text:
        raise ValueError(f"A non-empty topic is required when starting from {stage_order[0]}.")
    if not topic_text and not str(project_name or "").strip():
        raise ValueError("Provide either a topic or an explicit project name.")
    projects_dir = Path(cfg["output"]["projects_dir"]).resolve()
    project_root = (projects_dir / resolved_project_name).resolve()
    if project_root.parent != projects_dir:
        raise ValueError("Project directory must be inside the configured projects directory.")
    if start_from != stage_order[0]:
        if not project_root.exists():
            raise FileNotFoundError(
                f"Cannot resume from stage {start_from}: project {resolved_project_name} does not exist "
                f"under {project_root.parent}."
            )
    return resolved_project_name


def project_writer(method):
    @wraps(method)
    def locked(self, *args, **kwargs):
        try:
            with exclusive_lock(self.project.root / ".ara-project.lock"):
                return method(self, *args, **kwargs)
        except LockBusy as exc:
            raise RuntimeError(f"Project {self.project_name} already has an active run.") from exc
    return locked


class Orchestrator:
    """Runs the ARA pipeline sequentially."""

    STAGES = list(PIPELINE_STAGES)

    def __init__(self, cfg: dict[str, Any], project_name: str, *, config_path: str | None = None):
        self.cfg = cfg
        self.project_name = project_name
        self.llm = LLMClient(cfg)
        self.api_model = api_model_selection(cfg.get("llm", {}))
        self.project = ProjectFS(cfg["output"]["projects_dir"], project_name)
        self.pause = cfg.get("orchestrator", {}).get("pause_between_agents", False)
        self.expected_python = resolve_execution_python(cfg)
        self.config_path = str(Path(config_path).resolve()) if config_path else None
        self.config_digest = file_digest(Path(self.config_path)) if self.config_path and Path(self.config_path).is_file() else None
        self.active_run_id: str | None = None
        self.run_started_at: str | None = None
        self.run_topic: str | None = None
        self.run_start_from: str | None = None
        self.run_stop_after: str | None = None
        self.resume_from_run: str | None = None
        self.requested_start: str | None = None

        self.agents = {
            "ideation": IdeationAgent(self.llm, self.project, cfg),
            "planning": PlanningAgent(self.llm, self.project, cfg),
            "experiment": ExperimentAgent(self.llm, self.project, cfg),
            "analysis_report": AnalysisReportAgent(self.llm, self.project, cfg),
            "writing": WritingAgent(self.llm, self.project, cfg),
            "revision": RevisionAgent(self.llm, self.project, cfg),
            "submission": SubmissionAgent(self.llm, self.project, cfg),
        }

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def _new_run_id(self) -> str:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        return f"run_{stamp}_{uuid.uuid4().hex[:8]}"

    def _write_pipeline_run(
        self,
        state: str,
        current_stage: str | None,
        message: str,
        *,
        completed_at: str | None = None,
        error: str | None = None,
    ) -> dict[str, Any]:
        payload = {
            "run_id": self.active_run_id,
            "project_name": self.project_name,
            "topic": self.run_topic,
            "state": state,
            "current_stage": current_stage,
            "message": message,
            "started_at": self.run_started_at,
            "updated_at": self._now_iso(),
            "completed_at": completed_at,
            "start_from": self.run_start_from,
            "requested_start": self.requested_start or self.run_start_from,
            "resumed_from": self.resume_from_run,
            "stop_after": self.run_stop_after,
            "config_path": self.config_path,
            "config_digest": self.config_digest,
            "api_model": self.api_model,
            "python_executable": sys.executable,
            "expected_execution_python": self.expected_python,
            "interpreter_aligned": sys.executable == self.expected_python,
            "events_path": "pipeline_events.jsonl",
            "status_path": "pipeline_status.json",
            "results_path": "pipeline_results.json",
        }
        if error:
            payload["error"] = error
        self.project.write_json("pipeline_run.json", payload)
        if self.active_run_id:
            self.project.write_json(run_path(self.active_run_id, "pipeline_run.json"), payload)
        return payload

    def _append_pipeline_event(
        self,
        event_type: str,
        *,
        stage: str | None = None,
        state: str | None = None,
        message: str | None = None,
        **details: Any,
    ) -> dict[str, Any]:
        payload = {
            "run_id": self.active_run_id,
            "project_name": self.project_name,
            "timestamp": self._now_iso(),
            "event": event_type,
        }
        if stage is not None:
            payload["stage"] = stage
        if state is not None:
            payload["state"] = state
        if message:
            payload["message"] = message
        for key, value in details.items():
            if value is not None:
                payload[key] = value
        self.project.append_jsonl("pipeline_events.jsonl", payload)
        if self.active_run_id:
            self.project.append_jsonl(run_path(self.active_run_id, "pipeline_events.jsonl"), payload)
        return payload

    def _write_pipeline_status(
        self,
        state: str,
        current_stage: str | None,
        message: str,
        *,
        stage_update: dict[str, Any] | None = None,
        completed_at: str | None = None,
        error: str | None = None,
    ) -> dict[str, Any]:
        existing: dict[str, Any] = {}
        status_path = run_path(self.active_run_id, "pipeline_status.json") if self.active_run_id else "pipeline_status.json"
        if self.project.exists(status_path):
            try:
                loaded = self.project.read_json(status_path)
                if isinstance(loaded, dict):
                    existing = loaded
            except Exception:
                existing = {}

        stages = existing.get("stages", {}) if isinstance(existing.get("stages", {}), dict) else {}
        if stage_update:
            stage_name = stage_update.get("stage")
            if stage_name:
                previous_stage = stages.get(stage_name, {}) if isinstance(stages.get(stage_name), dict) else {}
                merged_stage = dict(previous_stage)
                merged_stage.update({k: v for k, v in stage_update.items() if k != "stage"})
                stages[stage_name] = merged_stage

        payload = {
            "project_name": self.project_name,
            "state": state,
            "current_stage": current_stage,
            "message": message,
            "updated_at": self._now_iso(),
            "completed_at": completed_at,
            "python_executable": sys.executable,
            "expected_execution_python": self.expected_python,
            "interpreter_aligned": sys.executable == self.expected_python,
            "run_id": self.active_run_id,
            "run_started_at": self.run_started_at,
            "topic": self.run_topic,
            "start_from": self.run_start_from,
            "stop_after": self.run_stop_after,
            "config_path": self.config_path,
            "events_path": "pipeline_events.jsonl",
            "stages": stages,
        }
        if error:
            payload["error"] = error
        if not payload["interpreter_aligned"]:
            payload["interpreter_warning"] = (
                f"Current interpreter {sys.executable} does not match configured execution.python_path "
                f"{self.expected_python}."
            )
        self.project.write_json(status_path, payload)
        if status_path != "pipeline_status.json":
            self.project.write_json("pipeline_status.json", payload)
        self._write_pipeline_run(
            state,
            current_stage,
            message,
            completed_at=completed_at,
            error=error,
        )
        return payload

    @project_writer
    def run(
        self,
        topic: str,
        start_from: str = "ideation",
        stop_after: str | None = None,
        *,
        run_id: str | None = None,
        resume_from_run: str | None = None,
    ) -> dict[str, Any]:
        """Run or resume the serial pipeline with one writer per project."""
        validate_stage_sequence(start_from, stop_after, stages=self.STAGES)
        topic_text = str(topic or "").strip()
        results: dict[str, Any] = {}
        self.active_run_id = run_id or self._new_run_id()
        if self.project.exists(run_path(self.active_run_id, "pipeline_run.json")):
            raise ValueError("Run ID already exists.")
        self.run_started_at = self._now_iso()
        self.run_topic = topic_text
        self.resume_from_run = resume_from_run
        self.requested_start = start_from
        stage_range = self.STAGES[self.STAGES.index(start_from):]
        if stop_after:
            stage_range = stage_range[:stage_range.index(stop_after) + 1]
        if resume_from_run:
            parent = self.project.read_json(run_path(resume_from_run, "pipeline_run.json"))
            if parent.get("topic") != topic_text or parent.get("requested_start") != start_from:
                raise ValueError("Resume must use the original topic and starting stage.")
            if (
                parent.get("stop_after") != stop_after or parent.get("config_path") != self.config_path
                or parent.get("config_digest") != self.config_digest
            ):
                raise ValueError("Resume must use the original end stage and configuration. Start a new run after editing it.")
            if "api_model" in parent and parent["api_model"] != self.api_model:
                raise ValueError("Resume must use the original API provider and model. Start a new run to change models.")
            execution = self.cfg.get("execution", {})
            expected_image = (
                execution.get("docker_image", "ara-experiment:local") if execution.get("backend") == "docker" else None
            )
            receipts = reusable_receipts(
                self.project, resume_from_run, stage_range, expected_docker_image=expected_image,
            )
            for stage, receipt in receipts.items():
                results[stage] = receipt["result"]
                save_stage_receipt(self.project, self.active_run_id, stage, receipt)
            stage_range = stage_range[len(receipts):]
        elif start_from != self.STAGES[0] and self.project.exists("pipeline_results.json"):
            try:
                existing = self.project.read_json("pipeline_results.json")
                if isinstance(existing, dict):
                    earlier = self.STAGES[:self.STAGES.index(start_from)]
                    results.update((stage, existing[stage]) for stage in earlier if stage in existing)
            except (OSError, ValueError):
                logger.warning("Failed to load existing pipeline_results.json for resume", exc_info=True)
        self.run_start_from = stage_range[0] if stage_range else stop_after or self.STAGES[-1]
        self.run_stop_after = stop_after
        self._append_pipeline_event(
            "pipeline_started",
            stage=self.run_start_from,
            state="running",
            message=f"Pipeline running from stage {self.run_start_from}",
            topic=topic_text,
            start_from=self.run_start_from,
            stop_after=stop_after,
            resumed_from=resume_from_run,
        )
        for stage in results:
            if resume_from_run:
                self._append_pipeline_event("stage_reused", stage=stage, state="completed")
                self._write_pipeline_status(
                    "running", self.run_start_from, f"Reused {stage}",
                    stage_update={"stage": stage, "state": "completed"},
                )
        self._write_pipeline_status(
            "running",
            self.run_start_from,
            f"Pipeline running from stage {self.run_start_from}",
        )

        for stage in stage_range:

            logger.info("=" * 60)
            logger.info("STAGE: %s", stage.upper())
            logger.info("=" * 60)

            t0 = time.time()
            agent = self.agents[stage]
            stage_started_at = self._now_iso()
            self._append_pipeline_event(
                "stage_started",
                stage=stage,
                state="running",
                message=f"Running stage {stage}",
                started_at=stage_started_at,
            )
            self._write_pipeline_status(
                "running",
                stage,
                f"Running stage {stage}",
                stage_update={
                    "stage": stage,
                    "state": "running",
                    "started_at": stage_started_at,
                    "updated_at": stage_started_at,
                },
            )

            try:
                requires_stage_slot = getattr(agent, "requires_stage_slot", None)
                should_acquire_slot = True
                if callable(requires_stage_slot):
                    should_acquire_slot = bool(requires_stage_slot())

                if should_acquire_slot:
                    with acquire_stage_slot(self.cfg, stage, self.project_name) as slot:
                        if slot is not None and slot.waited_seconds > 0:
                            logger.info(
                                "Stage %s for %s waited %.1fs for slot %d",
                                stage,
                                self.project_name,
                                slot.waited_seconds,
                                slot.slot_index,
                            )
                            self._append_pipeline_event(
                                "stage_slot_acquired",
                                stage=stage,
                                state="running",
                                message=f"Stage {stage} acquired queue slot",
                                slot_index=slot.slot_index,
                                waited_seconds=round(slot.waited_seconds, 1),
                            )
                        if stage == "ideation":
                            result = agent.run(topic=topic_text)
                        else:
                            result = agent.run()
                        if slot is not None:
                            result["stage_slot_index"] = slot.slot_index
                            result["queued_seconds"] = round(slot.waited_seconds, 1)
                else:
                    logger.info(
                        "Skipping stage slot acquisition for %s in %s; resume preflight found no pending work",
                        stage,
                        self.project_name,
                    )
                    if stage == "ideation":
                        result = agent.run(topic=topic_text)
                    else:
                        result = agent.run()
                result["elapsed_seconds"] = round(time.time() - t0, 1)
                if result.get("status") != "error":
                    receipt = stage_receipt(self.project, stage, result)
                    save_stage_receipt(self.project, self.active_run_id, stage, receipt)
                results[stage] = result
                self._save_pipeline_results(results)
            except Exception as exc:
                logger.exception("Stage %s failed", stage)
                completed_at = self._now_iso()
                results[stage] = {"status": "error", "error": str(exc)[:500]}
                self._save_pipeline_results(results)
                self._append_pipeline_event(
                    "stage_failed",
                    stage=stage,
                    state="error",
                    message=f"Stage {stage} failed",
                    error=str(exc)[:500],
                    error_type=exc.__class__.__name__,
                )
                self._write_pipeline_status(
                    "error",
                    stage,
                    f"Stage {stage} failed",
                    stage_update={
                        "stage": stage,
                        "state": "error",
                        "completed_at": completed_at,
                        "updated_at": completed_at,
                        "error": str(exc)[:500],
                    },
                    completed_at=completed_at,
                    error=str(exc)[:500],
                )
                break

            elapsed = result["elapsed_seconds"]
            logger.info("Stage %s completed in %.1fs", stage, elapsed)
            completed_at = self._now_iso()
            self._append_pipeline_event(
                "stage_completed",
                stage=stage,
                state=str(result.get("status", "completed")),
                message=f"Stage {stage} completed",
                elapsed_seconds=round(elapsed, 1),
            )
            self._write_pipeline_status(
                "running",
                stage,
                f"Stage {stage} completed",
                stage_update={
                    "stage": stage,
                    "state": result.get("status", "completed"),
                    "completed_at": completed_at,
                    "updated_at": completed_at,
                    "elapsed_seconds": round(elapsed, 1),
                },
            )

            if result.get("status") == "error":
                logger.error("Stage %s reported status=error; stopping pipeline", stage)
                self._append_pipeline_event(
                    "stage_reported_error",
                    stage=stage,
                    state="error",
                    message=f"Stage {stage} reported status=error",
                    elapsed_seconds=round(elapsed, 1),
                )
                self._write_pipeline_status(
                    "error",
                    stage,
                    f"Stage {stage} reported status=error",
                    stage_update={
                        "stage": stage,
                        "state": "error",
                        "completed_at": completed_at,
                        "updated_at": completed_at,
                        "elapsed_seconds": round(elapsed, 1),
                    },
                    completed_at=completed_at,
                )
                break

            if stage == stop_after:
                logger.info("Stopping after stage: %s", stage)
                self._append_pipeline_event(
                    "pipeline_stop_requested",
                    stage=stage,
                    state="running",
                    message=f"Stopping after stage {stage}",
                )
                break

            if self.pause and stage != self.STAGES[-1]:
                input(f"\n[ARA] Stage '{stage}' complete. Press Enter to continue...")

        self._save_pipeline_results(results)
        final_stage = next((stage for stage in reversed(self.STAGES) if stage in results), start_from)
        final_state = "completed"
        if any(isinstance(result, dict) and result.get("status") == "error" for result in results.values()):
            final_state = "error"
        completed_at = self._now_iso()
        final_message = "Pipeline finished" if final_state == "completed" else "Pipeline finished with errors"
        self._append_pipeline_event(
            "pipeline_finished",
            stage=final_stage,
            state=final_state,
            message=final_message,
            completed_at=completed_at,
        )
        self._write_pipeline_status(
            final_state,
            final_stage,
            final_message,
            completed_at=completed_at,
        )
        logger.info("Pipeline results saved to %s", self.project.root / "pipeline_results.json")

        return results

    def _save_pipeline_results(self, results: dict[str, Any]) -> None:
        self.project.write_json(run_path(self.active_run_id, "pipeline_results.json"), results)
        self.project.write_json("pipeline_results.json", results)

    @project_writer
    def run_bundle_backed_dry_run(
        self,
        *,
        topic: str = "",
        enabled: bool | None = True,
        idea_text: str | None = None,
        idea_path: str | Path | None = None,
        papers: str | Path | None = None,
        lab_id: str | None = None,
        lab_registry: Any | None = None,
        dispatch_goal: str | None = None,
        dispatch_mode: str | None = "smoke",
        result_bundle: str | Path | None = None,
        paper: str | Path | None = None,
        reproduction_bundle: str | Path | None = None,
        release_output: str | Path | None = None,
        release_bundle: str | Path | None = None,
    ) -> dict[str, Any]:
        """Run the bundle-backed pipeline as an orchestrator-managed dry-run.

        This path evaluates ARA-owned contract stages and records them through
        the same project status, event, and results files used by the legacy
        orchestrator. Domain lab execution remains dry-run only: lab dispatch is
        a manifest-derived command plan, while result, drafting, reproduction,
        and release stages consume local bundles or fixtures.
        """

        contract = evaluate_bundle_backed_pipeline_contract(
            topic=topic,
            cfg=self.cfg,
            enabled=enabled,
            idea_text=idea_text,
            idea_path=idea_path,
            papers=papers,
            lab_id=lab_id,
            lab_registry=lab_registry,
            dispatch_goal=dispatch_goal,
            dispatch_mode=dispatch_mode,
            result_bundle=result_bundle,
            paper=paper,
            reproduction_bundle=reproduction_bundle,
            release_output=release_output,
            release_bundle=release_bundle,
        )
        if not contract.enabled:
            raise ValueError("Bundle-backed pipeline is not enabled; pass --bundle-backed or enable it in config.")

        contract_payload = contract.to_dict()
        topic_text = str(contract_payload.get("metadata", {}).get("topic") or topic or "").strip()
        self.active_run_id = self._new_run_id()
        self.run_started_at = self._now_iso()
        self.run_topic = topic_text
        self.run_start_from = BUNDLE_BACKED_STAGES[0]
        self.run_stop_after = BUNDLE_BACKED_STAGES[-1]

        self._append_pipeline_event(
            "pipeline_started",
            stage=BUNDLE_BACKED_STAGES[0],
            state="running",
            message="Bundle-backed pipeline dry-run started",
            topic=topic_text,
            mode="bundle_backed",
            dry_run=True,
            start_from=self.run_start_from,
            stop_after=self.run_stop_after,
        )
        self._write_pipeline_status(
            "running",
            BUNDLE_BACKED_STAGES[0],
            "Bundle-backed pipeline dry-run running",
        )
        draft_artifacts = self._emit_claim_backed_draft_package(
            contract.drafting_context,
            topic=topic_text,
            result_bundle=result_bundle,
            dry_run=True,
            contract_metadata=contract_payload.get("metadata", {}),
        )
        if draft_artifacts is not None:
            self._attach_claim_backed_draft_artifacts(contract_payload, draft_artifacts)

        stage_results: dict[str, dict[str, Any]] = {}
        final_stage = BUNDLE_BACKED_STAGES[-1]
        for stage in contract.stages:
            stage_payload = stage.to_dict()
            self._attach_claim_backed_draft_artifacts(stage_payload, draft_artifacts)
            stage_state = str(stage_payload["status"])
            stage_payload["dry_run"] = True
            stage_payload["mode"] = "bundle_backed"
            stage_results[stage.stage] = stage_payload
            final_stage = stage.stage

            stage_started_at = self._now_iso()
            self._append_pipeline_event(
                "stage_started",
                stage=stage.stage,
                state="running",
                message=f"Bundle-backed dry-run stage {stage.stage} started",
                mode="bundle_backed",
                dry_run=True,
                started_at=stage_started_at,
            )
            completed_at = self._now_iso()
            self._append_pipeline_event(
                "stage_completed" if stage_state == "completed" else "stage_recorded",
                stage=stage.stage,
                state=stage_state,
                message=stage.message,
                mode="bundle_backed",
                dry_run=True,
                blocked_by=stage.blocked_by,
                completed_at=completed_at,
            )
            self._write_pipeline_status(
                "running",
                stage.stage,
                stage.message,
                stage_update={
                    "stage": stage.stage,
                    "state": stage_state,
                    "status": stage_state,
                    "message": stage.message,
                    "blocked_by": stage.blocked_by,
                    "data": stage.data,
                    "dry_run": True,
                    "mode": "bundle_backed",
                    "started_at": stage_started_at,
                    "completed_at": completed_at,
                    "updated_at": completed_at,
                },
            )

        final_state = contract.final_state
        completed_at = self._now_iso()
        final_message = f"Bundle-backed pipeline dry-run finished with state {final_state}"
        payload = {
            "schema_version": BUNDLE_BACKED_ORCHESTRATOR_SCHEMA_VERSION,
            "run_id": self.active_run_id,
            "mode": "bundle_backed",
            "dry_run": True,
            "project_name": self.project_name,
            "project_root": str(self.project.root),
            "topic": topic_text,
            "state": final_state,
            "stage_order": list(BUNDLE_BACKED_STAGES),
            "stages": stage_results,
            "gates": contract_payload["gates"],
            "errors": contract_payload["errors"],
            "warnings": contract_payload["warnings"],
            "contract": contract_payload,
            "artifacts": {
                "pipeline_run": str(self.project.root / "pipeline_run.json"),
                "pipeline_status": str(self.project.root / "pipeline_status.json"),
                "pipeline_events": str(self.project.root / "pipeline_events.jsonl"),
                "pipeline_results": str(self.project.root / "pipeline_results.json"),
            },
        }
        self.project.write_json("pipeline_results.json", payload)
        self._append_pipeline_event(
            "pipeline_finished",
            stage=final_stage,
            state=final_state,
            message=final_message,
            mode="bundle_backed",
            dry_run=True,
            completed_at=completed_at,
        )
        status = self._write_pipeline_status(
            final_state,
            final_stage,
            final_message,
            completed_at=completed_at,
        )
        status.update(
            {
                "schema_version": BUNDLE_BACKED_ORCHESTRATOR_SCHEMA_VERSION,
                "mode": "bundle_backed",
                "dry_run": True,
                "stage_order": list(BUNDLE_BACKED_STAGES),
                "gates": contract_payload["gates"],
                "contract_state": final_state,
                "errors": contract_payload["errors"],
                "warnings": contract_payload["warnings"],
            }
        )
        self.project.write_json("pipeline_status.json", status)
        run_payload = self.project.read_json("pipeline_run.json")
        if isinstance(run_payload, dict):
            run_payload.update(
                {
                    "schema_version": BUNDLE_BACKED_ORCHESTRATOR_SCHEMA_VERSION,
                    "mode": "bundle_backed",
                    "dry_run": True,
                    "stage_order": list(BUNDLE_BACKED_STAGES),
                    "contract_state": final_state,
                }
            )
            self.project.write_json("pipeline_run.json", run_payload)
        return payload

    @project_writer
    def run_bundle_backed_execution(
        self,
        *,
        topic: str = "",
        enabled: bool | None = True,
        idea_text: str | None = None,
        idea_path: str | Path | None = None,
        papers: str | Path | None = None,
        lab_id: str,
        lab_registry: Any | None = None,
        dispatch_goal: str | None = None,
        dispatch_mode: str | None = "smoke",
        paper: str | Path | None = None,
        reproduction_bundle: str | Path | None = None,
        release_output: str | Path | None = None,
        release_bundle: str | Path | None = None,
        timeout_seconds: float = 60.0,
    ) -> dict[str, Any]:
        """Run the bundle-backed pipeline by executing a local lab bundle producer."""

        if not lab_id:
            raise ValueError("Bundle-backed execution requires a lab id.")
        effective_idea_text = idea_text
        if not effective_idea_text and not idea_path and not str(topic or "").strip():
            effective_idea_text = BUNDLE_BACKED_DEFAULT_SMOKE_IDEA
        effective_topic = str(topic or "").strip() or "AIRA fixture smoke execution"
        registry = lab_registry or LabRegistry.from_config(self.cfg)

        pre_contract = evaluate_bundle_backed_pipeline_contract(
            topic=effective_topic,
            cfg=self.cfg,
            enabled=enabled,
            idea_text=effective_idea_text,
            idea_path=idea_path,
            papers=papers,
            lab_id=lab_id,
            lab_registry=registry,
            dispatch_goal=dispatch_goal,
            dispatch_mode=dispatch_mode,
        )
        if not pre_contract.enabled:
            raise ValueError("Bundle-backed pipeline is not enabled; pass --bundle-backed or enable it in config.")

        self.active_run_id = self._new_run_id()
        self.run_started_at = self._now_iso()
        self.run_topic = str(pre_contract.metadata.get("topic") or effective_topic)
        self.run_start_from = BUNDLE_BACKED_STAGES[0]
        self.run_stop_after = BUNDLE_BACKED_STAGES[-1]

        self._append_pipeline_event(
            "pipeline_started",
            stage=BUNDLE_BACKED_STAGES[0],
            state="running",
            message="Bundle-backed pipeline execution started",
            topic=self.run_topic,
            mode="bundle_backed",
            dry_run=False,
            lab_id=lab_id,
            dispatch_mode=dispatch_mode,
            start_from=self.run_start_from,
            stop_after=self.run_stop_after,
        )
        self._write_pipeline_status(
            "running",
            BUNDLE_BACKED_STAGES[0],
            "Bundle-backed pipeline execution running",
        )

        stage_results: dict[str, dict[str, Any]] = {}
        for stage in pre_contract.stages:
            if stage.stage not in {"literature_scout", "novelty_gate"}:
                continue
            self._record_bundle_stage(stage_results, stage.to_dict(), dry_run=False)

        if pre_contract.final_state == "blocked":
            return self._finish_bundle_backed_run(
                stage_results=stage_results,
                contract_payload=pre_contract.to_dict(),
                final_state="blocked",
                final_stage=next((stage.stage for stage in reversed(pre_contract.stages)), "novelty_gate"),
                dry_run=False,
                message="Bundle-backed pipeline execution blocked before lab dispatch",
                extra_payload={"dispatch": None, "result_bundle": None},
            )

        bundle_output = self.project.root / "lab_runs" / str(self.active_run_id) / str(lab_id) / "result_bundle"
        entry = registry.inspect(lab_id)
        dispatch_started_at = self._now_iso()
        self._append_pipeline_event(
            "stage_started",
            stage="lab_dispatch",
            state="running",
            message="Bundle-backed lab dispatch started",
            mode="bundle_backed",
            dry_run=False,
            lab_id=lab_id,
            dispatch_mode=dispatch_mode,
            expected_bundle_path=str(bundle_output),
            started_at=dispatch_started_at,
        )
        self._write_pipeline_status(
            "running",
            "lab_dispatch",
            "Bundle-backed lab dispatch running",
            stage_update={
                "stage": "lab_dispatch",
                "state": "running",
                "status": "running",
                "dry_run": False,
                "mode": "bundle_backed",
                "lab_id": lab_id,
                "dispatch_mode": dispatch_mode,
                "expected_bundle_path": str(bundle_output),
                "started_at": dispatch_started_at,
                "updated_at": dispatch_started_at,
            },
        )
        dispatch_payload = dispatch_lab_bundle_command(
            entry,
            mode=dispatch_mode,
            output_dir=bundle_output,
            dry_run=False,
            timeout_seconds=timeout_seconds,
        )
        dispatch_completed_at = self._now_iso()
        dispatch_status = "completed" if dispatch_payload["status"] == "passed" else "failed"
        lab_stage = {
            "stage": "lab_dispatch",
            "status": dispatch_status,
            "message": dispatch_payload["message"],
            "data": {
                "lab_id": lab_id,
                "dispatch_mode": dispatch_mode,
                "dispatch": dispatch_payload,
                "expected_bundle_path": str(bundle_output),
            },
            "dry_run": False,
            "mode": "bundle_backed",
        }
        stage_results["lab_dispatch"] = lab_stage
        self._append_pipeline_event(
            "stage_completed" if dispatch_status == "completed" else "stage_failed",
            stage="lab_dispatch",
            state=dispatch_status,
            message=dispatch_payload["message"],
            mode="bundle_backed",
            dry_run=False,
            lab_id=lab_id,
            dispatch_mode=dispatch_mode,
            expected_bundle_path=str(bundle_output),
            completed_at=dispatch_completed_at,
        )
        self._write_pipeline_status(
            "running" if dispatch_status == "completed" else "failed",
            "lab_dispatch",
            dispatch_payload["message"],
            stage_update={
                "stage": "lab_dispatch",
                "state": dispatch_status,
                "status": dispatch_status,
                "message": dispatch_payload["message"],
                "data": lab_stage["data"],
                "dry_run": False,
                "mode": "bundle_backed",
                "started_at": dispatch_started_at,
                "completed_at": dispatch_completed_at,
                "updated_at": dispatch_completed_at,
            },
        )
        if dispatch_status != "completed":
            failed_contract = pre_contract.to_dict()
            failed_contract["final_state"] = "failed"
            failed_contract["errors"] = [*failed_contract.get("errors", []), *dispatch_payload.get("errors", [])]
            return self._finish_bundle_backed_run(
                stage_results=stage_results,
                contract_payload=failed_contract,
                final_state="failed",
                final_stage="lab_dispatch",
                dry_run=False,
                message="Bundle-backed pipeline execution failed during lab dispatch",
                extra_payload={"dispatch": dispatch_payload, "result_bundle": None},
            )

        handoff_payload = materialize_result_bundle_handoff(bundle_output, lab_id=lab_id)
        if handoff_payload.get("status") in {"materialized", "failed"}:
            lab_stage["data"]["result_bundle_handoff"] = handoff_payload
            stage_results["lab_dispatch"] = lab_stage
        wait_result = self._wait_for_result_bundle(bundle_output, timeout_seconds=timeout_seconds)
        final_contract = evaluate_bundle_backed_pipeline_contract(
            topic=effective_topic,
            cfg=self.cfg,
            enabled=enabled,
            idea_text=effective_idea_text,
            idea_path=idea_path,
            papers=papers,
            lab_id=lab_id,
            lab_registry=registry,
            dispatch_goal=dispatch_goal,
            dispatch_mode=dispatch_mode,
            result_bundle=bundle_output,
            paper=paper,
            reproduction_bundle=reproduction_bundle,
            release_output=release_output,
            release_bundle=release_bundle,
        )
        contract_payload = final_contract.to_dict()
        contract_payload["metadata"] = {
            **contract_payload.get("metadata", {}),
            "executed_lab_id": lab_id,
            "dispatch_mode": dispatch_mode or "smoke",
            "result_bundle_path": str(bundle_output),
            "result_bundle_handoff": handoff_payload,
            "bundle_wait": wait_result,
        }
        draft_artifacts = self._emit_claim_backed_draft_package(
            final_contract.drafting_context,
            topic=self.run_topic,
            result_bundle=bundle_output,
            dry_run=False,
            contract_metadata=contract_payload.get("metadata", {}),
        )
        if draft_artifacts is not None:
            self._attach_claim_backed_draft_artifacts(contract_payload, draft_artifacts)
        for stage in final_contract.stages:
            if stage.stage in stage_results:
                continue
            stage_payload = stage.to_dict()
            self._attach_claim_backed_draft_artifacts(stage_payload, draft_artifacts)
            self._record_bundle_stage(stage_results, stage_payload, dry_run=False)
        final_state = final_contract.final_state
        if not wait_result["valid"]:
            final_state = "failed"
            contract_payload["final_state"] = "failed"
            contract_payload["errors"] = [*contract_payload.get("errors", []), *wait_result["errors"]]
        final_stage = next((stage.stage for stage in reversed(final_contract.stages)), "lab_dispatch")
        return self._finish_bundle_backed_run(
            stage_results=stage_results,
            contract_payload=contract_payload,
            final_state=final_state,
            final_stage=final_stage,
            dry_run=False,
            message=f"Bundle-backed pipeline execution finished with state {final_state}",
            extra_payload={
                "dispatch": dispatch_payload,
                "result_bundle": {
                    "path": str(bundle_output),
                    "validation": wait_result.get("validation"),
                    "handoff": handoff_payload,
                    "wait": wait_result,
                },
            },
        )

    def _record_bundle_stage(
        self,
        stage_results: dict[str, dict[str, Any]],
        stage_payload: dict[str, Any],
        *,
        dry_run: bool,
    ) -> None:
        stage_name = str(stage_payload["stage"])
        stage_state = str(stage_payload["status"])
        stage_payload["dry_run"] = dry_run
        stage_payload["mode"] = "bundle_backed"
        stage_results[stage_name] = stage_payload
        stage_started_at = self._now_iso()
        self._append_pipeline_event(
            "stage_started",
            stage=stage_name,
            state="running",
            message=f"Bundle-backed stage {stage_name} started",
            mode="bundle_backed",
            dry_run=dry_run,
            started_at=stage_started_at,
        )
        completed_at = self._now_iso()
        self._append_pipeline_event(
            "stage_completed" if stage_state == "completed" else "stage_recorded",
            stage=stage_name,
            state=stage_state,
            message=str(stage_payload.get("message") or ""),
            mode="bundle_backed",
            dry_run=dry_run,
            blocked_by=stage_payload.get("blocked_by"),
            completed_at=completed_at,
        )
        self._write_pipeline_status(
            "running",
            stage_name,
            str(stage_payload.get("message") or ""),
            stage_update={
                "stage": stage_name,
                "state": stage_state,
                "status": stage_state,
                "message": stage_payload.get("message"),
                "blocked_by": stage_payload.get("blocked_by"),
                "data": stage_payload.get("data"),
                "dry_run": dry_run,
                "mode": "bundle_backed",
                "started_at": stage_started_at,
                "completed_at": completed_at,
                "updated_at": completed_at,
            },
        )

    def _emit_claim_backed_draft_package(
        self,
        drafting_context: Any | None,
        *,
        topic: str,
        result_bundle: str | Path | None,
        dry_run: bool,
        contract_metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        if drafting_context is None or not getattr(drafting_context, "valid", False):
            return None

        if result_bundle is not None and is_formal_math_amra_context(drafting_context):
            artifacts = build_math_manuscript_from_result_bundle(
                result_bundle,
                project_root=self.project.root,
                project_name=self.project_name,
                topic=topic,
                validation=None,
                drafting_context=drafting_context,
            )
            self._append_pipeline_event(
                "math_manuscript_artifacts_written",
                stage="claim_backed_drafting",
                state="completed" if artifacts.get("status") == "completed" else "blocked",
                message="Formal math manuscript package written",
                mode="bundle_backed",
                dry_run=dry_run,
                output_dir=artifacts.get("output_dir"),
                entrypoint=artifacts.get("entrypoint"),
            )
            return artifacts

        drafting_agent = self.agents.get("drafting")
        writer = getattr(drafting_agent, "write_claim_backed_draft_package", None)
        if not callable(writer):
            drafting_agent = DraftingAgent(self.llm, self.project, self.cfg)
            writer = drafting_agent.write_claim_backed_draft_package

        artifacts = writer(
            drafting_context,
            topic=topic,
            result_bundle=result_bundle,
            pipeline_run_id=self.active_run_id,
            dry_run=dry_run,
            contract_metadata=contract_metadata,
        )
        self._append_pipeline_event(
            "draft_artifacts_written",
            stage="claim_backed_drafting",
            state="completed",
            message="Claim-backed draft package written",
            mode="bundle_backed",
            dry_run=dry_run,
            output_dir=artifacts.get("output_dir"),
            entrypoint=artifacts.get("entrypoint"),
        )
        return artifacts

    @staticmethod
    def _attach_claim_backed_draft_artifacts(
        payload: dict[str, Any],
        draft_artifacts: dict[str, Any] | None,
    ) -> None:
        if not draft_artifacts:
            return
        if payload.get("stage") == "claim_backed_drafting":
            data = payload.get("data")
            if not isinstance(data, dict):
                data = {}
            data["draft_artifacts"] = draft_artifacts
            payload["data"] = data
            return
        stages = payload.get("stages")
        if isinstance(stages, list):
            for stage in stages:
                if isinstance(stage, dict):
                    Orchestrator._attach_claim_backed_draft_artifacts(stage, draft_artifacts)
            payload["draft_artifacts"] = draft_artifacts

    def _wait_for_result_bundle(self, bundle_path: Path, *, timeout_seconds: float) -> dict[str, Any]:
        deadline = time.monotonic() + max(0.0, timeout_seconds)
        attempts = 0
        last_validation: dict[str, Any] | None = None
        errors: list[str] = []
        while True:
            attempts += 1
            validation = validate_result_bundle(bundle_path)
            last_validation = validation.to_dict()
            if validation.valid:
                return {
                    "status": "passed",
                    "valid": True,
                    "path": str(bundle_path),
                    "attempts": attempts,
                    "validation": last_validation,
                    "errors": [],
                }
            errors = list(validation.errors)
            if time.monotonic() >= deadline:
                break
            time.sleep(0.25)
        return {
            "status": "failed",
            "valid": False,
            "path": str(bundle_path),
            "attempts": attempts,
            "validation": last_validation,
            "errors": errors or [f"Result bundle did not validate before timeout: {bundle_path}"],
        }

    def _finish_bundle_backed_run(
        self,
        *,
        stage_results: dict[str, dict[str, Any]],
        contract_payload: dict[str, Any],
        final_state: str,
        final_stage: str,
        dry_run: bool,
        message: str,
        extra_payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        completed_at = self._now_iso()
        payload = {
            "schema_version": BUNDLE_BACKED_ORCHESTRATOR_SCHEMA_VERSION,
            "run_id": self.active_run_id,
            "mode": "bundle_backed",
            "dry_run": dry_run,
            "project_name": self.project_name,
            "project_root": str(self.project.root),
            "topic": self.run_topic,
            "state": final_state,
            "stage_order": list(BUNDLE_BACKED_STAGES),
            "stages": stage_results,
            "gates": contract_payload["gates"],
            "errors": contract_payload["errors"],
            "warnings": contract_payload["warnings"],
            "contract": contract_payload,
            "artifacts": {
                "pipeline_run": str(self.project.root / "pipeline_run.json"),
                "pipeline_status": str(self.project.root / "pipeline_status.json"),
                "pipeline_events": str(self.project.root / "pipeline_events.jsonl"),
                "pipeline_results": str(self.project.root / "pipeline_results.json"),
            },
        }
        if extra_payload:
            payload.update(extra_payload)
        self.project.write_json("pipeline_results.json", payload)
        self._append_pipeline_event(
            "pipeline_finished",
            stage=final_stage,
            state=final_state,
            message=message,
            mode="bundle_backed",
            dry_run=dry_run,
            completed_at=completed_at,
        )
        status = self._write_pipeline_status(
            final_state,
            final_stage,
            message,
            completed_at=completed_at,
        )
        status.update(
            {
                "schema_version": BUNDLE_BACKED_ORCHESTRATOR_SCHEMA_VERSION,
                "mode": "bundle_backed",
                "dry_run": dry_run,
                "stage_order": list(BUNDLE_BACKED_STAGES),
                "gates": contract_payload["gates"],
                "contract_state": final_state,
                "errors": contract_payload["errors"],
                "warnings": contract_payload["warnings"],
            }
        )
        self.project.write_json("pipeline_status.json", status)
        run_payload = self.project.read_json("pipeline_run.json")
        if isinstance(run_payload, dict):
            run_payload.update(
                {
                    "schema_version": BUNDLE_BACKED_ORCHESTRATOR_SCHEMA_VERSION,
                    "mode": "bundle_backed",
                    "dry_run": dry_run,
                    "stage_order": list(BUNDLE_BACKED_STAGES),
                    "contract_state": final_state,
                }
            )
            self.project.write_json("pipeline_run.json", run_payload)
        return payload


def run_pipeline(
    topic: str,
    project_name: str | None = None,
    config_path: str | None = None,
    start_from: str = "ideation",
    stop_after: str | None = None,
) -> dict[str, Any]:
    """Convenience function to run the full ARA pipeline.

    Args:
        topic: research topic or question.
        project_name: name for the project directory (auto-generated if None).
        config_path: path to config.yaml (defaults to project root).
        start_from: stage to start from.
        stop_after: stage to stop after.
    """
    cfg = load_config(config_path)
    resolved_project_name = validate_pipeline_request(
        cfg,
        topic,
        project_name,
        start_from=start_from,
        stop_after=stop_after,
    )
    orch = Orchestrator(cfg, resolved_project_name, config_path=config_path)
    return orch.run(topic, start_from=start_from, stop_after=stop_after)
