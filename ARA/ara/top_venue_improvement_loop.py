"""Closed-loop top-venue evidence improvement controller.

The loop scores a result bundle, plans missing evidence work, dispatches
approved domain-lab bundle producers, scores the follow-up bundle, and emits a
pointer-only manuscript handoff when the evidence gates are ready.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from ara.claim_evidence_scoring import score_claim_evidence, write_claim_evidence_score_artifacts
from ara.labs.bundle_ingest import validate_result_bundle
from ara.labs.dispatcher import DEFAULT_BUNDLE_EXECUTION_TIMEOUT_SECONDS, dispatch_lab_bundle_command
from ara.labs.registry import LabRegistry
from ara.private_manuscript_handoff import build_private_manuscript_handoff
from ara.research_deepening import build_research_deepening_plan, write_research_deepening_plan_artifacts


TOP_VENUE_IMPROVEMENT_LOOP_SCHEMA_VERSION = "ara.top_venue_improvement_loop.v1"
EVIDENCE_GOALS = {"private_handoff", "release_ready", "gap_closure", "evidence_progress"}
CORE_GATE_NAMES = ("venue_fit_gate", "contribution_strength_gate", "evidence_sufficiency_gate", "prior_art_gate")


@dataclass(frozen=True)
class TopVenueImprovementLoopResult:
    project: str
    initial_bundle: Path
    final_bundle: Path
    output_dir: Path
    status: str
    execute_deepening: bool
    max_iterations: int
    max_dispatches_per_iteration: int
    max_total_dispatches: int | None
    evidence_goal: str
    max_stagnant_iterations: int | None
    iterations: list[dict[str, Any]]
    final_private_handoff: dict[str, Any]
    dispatch_count: int = 0
    final_evidence_signal: dict[str, Any] = field(default_factory=dict)
    output_files: dict[str, str] = field(default_factory=dict)
    schema_version: str = TOP_VENUE_IMPROVEMENT_LOOP_SCHEMA_VERSION

    @property
    def private_handoff_ready(self) -> bool:
        return bool(self.final_private_handoff.get("private_handoff_ready"))

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["initial_bundle"] = str(self.initial_bundle)
        payload["final_bundle"] = str(self.final_bundle)
        payload["output_dir"] = str(self.output_dir)
        payload["private_handoff_ready"] = self.private_handoff_ready
        payload["formal_manuscript_generated"] = False
        payload["public_ara_formal_manuscript_generated"] = False
        payload["closed_loop_enabled"] = True
        goal_statuses = {
            "private_handoff": "ready",
            "release_ready": "release_ready",
            "gap_closure": "gap_closure",
            "evidence_progress": "evidence_progress",
        }
        payload["evidence_goal_met"] = self.status == goal_statuses.get(self.evidence_goal)
        return payload


def run_top_venue_improvement_loop(
    result_bundle: str | Path,
    *,
    project: str,
    output_dir: str | Path,
    topic: str | None = None,
    domain_id: str | None = None,
    venue_id: str = "generic_top_tier",
    metadata_path: str | Path | None = None,
    memory_path: str | Path | None = None,
    reference_audit_path: str | Path | None = None,
    release_bundle: str | Path | None = None,
    private_workspace: str | Path | None = None,
    lab_registry: LabRegistry | None = None,
    max_iterations: int = 3,
    max_dispatches_per_iteration: int = 1,
    max_total_dispatches: int | None = None,
    evidence_goal: str = "private_handoff",
    max_stagnant_iterations: int | None = 2,
    time_budget_seconds: float | None = None,
    dispatch_timeout_seconds: float = DEFAULT_BUNDLE_EXECUTION_TIMEOUT_SECONDS,
    execute_deepening: bool = True,
) -> TopVenueImprovementLoopResult:
    """Run evidence scoring and approved lab deepening until handoff is ready or budget stops."""

    out = Path(output_dir).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    registry = lab_registry or LabRegistry()
    initial_bundle = Path(result_bundle).expanduser()
    current_bundle = initial_bundle
    max_iterations = max(1, int(max_iterations))
    max_dispatches_per_iteration = max(0, int(max_dispatches_per_iteration))
    if max_total_dispatches is not None:
        max_total_dispatches = max(0, int(max_total_dispatches))
    evidence_goal = str(evidence_goal or "private_handoff").strip().lower().replace("-", "_")
    if evidence_goal not in EVIDENCE_GOALS:
        raise ValueError(f"Unknown evidence goal `{evidence_goal}`. Expected one of: {', '.join(sorted(EVIDENCE_GOALS))}.")
    if max_stagnant_iterations is not None:
        max_stagnant_iterations = max(0, int(max_stagnant_iterations))
    start = time.monotonic()

    iterations: list[dict[str, Any]] = []
    dispatch_count = 0
    status = "max_iterations_reached"
    initial_signal: dict[str, Any] | None = None
    previous_signal: dict[str, Any] | None = None
    final_signal: dict[str, Any] = {}
    stagnant_iterations = 0

    for index in range(1, max_iterations + 1):
        if _time_budget_exhausted(start, time_budget_seconds):
            status = "time_budget_exhausted"
            break

        iteration_dir = out / f"iteration_{index:02d}"
        iteration_dir.mkdir(parents=True, exist_ok=True)
        score = score_claim_evidence(
            current_bundle,
            topic=topic,
            domain_id=domain_id,
            venue_id=venue_id,
            metadata_path=metadata_path,
            memory_path=memory_path,
            reference_audit_path=reference_audit_path,
            release_bundle=release_bundle,
        )
        score = write_claim_evidence_score_artifacts(score, iteration_dir / "evidence_score")
        signal = _evidence_signal(score)
        final_signal = signal
        if initial_signal is None:
            initial_signal = signal
        progress = _evidence_progress(
            previous=previous_signal,
            current=signal,
            initial=initial_signal,
        )
        if previous_signal is not None:
            stagnant_iterations = 0 if progress["improved_since_previous"] else stagnant_iterations + 1
        plan = build_research_deepening_plan(
            current_bundle,
            topic=topic,
            domain_id=domain_id,
            venue_id=venue_id,
            metadata_path=metadata_path,
            memory_path=memory_path,
            lab_registry=registry,
            task_output_root=iteration_dir / "deepening_tasks",
        )
        plan = write_research_deepening_plan_artifacts(plan, iteration_dir / "deepening_plan")
        ready_tasks = [task.to_dict() for task in plan.task_packages if task.executable]
        iteration: dict[str, Any] = {
            "index": index,
            "input_bundle": str(current_bundle),
            "status": "scored",
            "score_summary": dict(score.summary),
            "evidence_signal": signal,
            "evidence_progress": progress,
            "stagnant_iterations": stagnant_iterations,
            "writing_gate": plan.writing_gate.to_dict(),
            "ready_task_count": len(ready_tasks),
            "selected_task_ids": [task["task_id"] for task in ready_tasks[:max_dispatches_per_iteration]],
            "output_dir": str(iteration_dir),
            "output_files": {
                "claim_evidence_scores": score.output_files,
                "research_deepening_plan": plan.output_files,
            },
            "dispatches": [],
        }

        if _evidence_goal_met(evidence_goal, score=score, signal=signal, progress=progress):
            iteration["status"] = "ready" if evidence_goal == "private_handoff" else evidence_goal
            iteration["stop_reason"] = f"evidence_goal_{evidence_goal}_met"
            iterations.append(iteration)
            status = iteration["status"]
            break
        if (
            previous_signal is not None
            and max_stagnant_iterations is not None
            and max_stagnant_iterations > 0
            and stagnant_iterations >= max_stagnant_iterations
        ):
            iteration["status"] = "blocked"
            iteration["stop_reason"] = "no_evidence_progress"
            iterations.append(iteration)
            status = "no_evidence_progress"
            break

        if not execute_deepening:
            iteration["status"] = "blocked"
            iteration["stop_reason"] = "deepening_execution_disabled"
            iterations.append(iteration)
            status = "blocked"
            break

        if not ready_tasks:
            iteration["status"] = "blocked"
            iteration["stop_reason"] = "no_executable_deepening_task"
            iterations.append(iteration)
            status = "blocked"
            break

        selected_tasks = ready_tasks[:max_dispatches_per_iteration]
        if not selected_tasks:
            iteration["status"] = "blocked"
            iteration["stop_reason"] = "per_iteration_dispatch_budget_exhausted"
            iterations.append(iteration)
            status = "resource_budget_exhausted"
            break

        advanced = False
        for task in selected_tasks:
            if max_total_dispatches is not None and dispatch_count >= max_total_dispatches:
                iteration["status"] = "blocked"
                iteration["stop_reason"] = "total_dispatch_budget_exhausted"
                status = "resource_budget_exhausted"
                break
            if _time_budget_exhausted(start, time_budget_seconds):
                iteration["status"] = "blocked"
                iteration["stop_reason"] = "time_budget_exhausted"
                status = "time_budget_exhausted"
                break

            task_output_dir = _task_output_dir(iteration_dir, task)
            task_package_path = task_output_dir.parent / "task_package.json"
            _write_json(task_package_path, task)
            resolved_task_package_path = task_package_path.expanduser().resolve()
            resolved_source_bundle_path = current_bundle.expanduser().resolve()
            dispatch_payload = dispatch_lab_bundle_command(
                registry.inspect(str(task["lab_id"])),
                mode=str(task["dispatch_mode"]),
                output_dir=task_output_dir,
                task_package_path=resolved_task_package_path,
                source_bundle_path=resolved_source_bundle_path,
                dry_run=False,
                timeout_seconds=dispatch_timeout_seconds,
            )
            dispatch_count += 1
            dispatch_dir = iteration_dir / "dispatch"
            dispatch_dir.mkdir(parents=True, exist_ok=True)
            dispatch_file = dispatch_dir / f"{task['task_id']}.json"
            _write_json(dispatch_file, dispatch_payload)
            dispatch_record: dict[str, Any] = {
                "task_id": task["task_id"],
                "lab_id": task["lab_id"],
                "dispatch_mode": task["dispatch_mode"],
                "status": dispatch_payload.get("status"),
                "dispatch_file": str(dispatch_file),
                "expected_bundle_path": dispatch_payload.get("expected_bundle_path"),
                "task_package_path": str(resolved_task_package_path),
            }
            expected_bundle = Path(str(dispatch_payload.get("expected_bundle_path") or task_output_dir)).expanduser()
            if dispatch_payload.get("status") == "passed":
                validation = validate_result_bundle(expected_bundle)
                validation_file = dispatch_dir / f"{task['task_id']}.validation.json"
                _write_json(validation_file, validation.to_dict())
                dispatch_record["validation_file"] = str(validation_file)
                dispatch_record["bundle_valid"] = validation.valid
                dispatch_record["validation_errors"] = list(validation.errors)
                if validation.valid:
                    current_bundle = expected_bundle
                    dispatch_record["next_bundle"] = str(current_bundle)
                    advanced = True
            iteration["dispatches"].append(dispatch_record)
            if advanced:
                break

        if advanced:
            iteration["status"] = "advanced"
            iteration["next_bundle"] = str(current_bundle)
            iterations.append(iteration)
            previous_signal = signal
            continue

        if status in {"time_budget_exhausted", "resource_budget_exhausted"}:
            iterations.append(iteration)
            break
        iteration["status"] = "dispatch_failed"
        iteration["stop_reason"] = "no_valid_follow_up_bundle"
        iterations.append(iteration)
        status = "dispatch_failed"
        break

    if iterations and previous_signal is None:
        previous_signal = iterations[-1].get("evidence_signal")

    final_handoff = build_private_manuscript_handoff(
        current_bundle,
        project=project,
        output_dir=out / "final_private_handoff",
        private_workspace=private_workspace,
        topic=topic,
        domain_id=domain_id,
        venue_id=venue_id,
        metadata_path=metadata_path,
        memory_path=memory_path,
        reference_audit_path=reference_audit_path,
        release_bundle=release_bundle,
    )
    if evidence_goal == "private_handoff" and final_handoff.private_handoff_ready:
        status = "ready"

    output_files = {
        "top_venue_improvement_loop.json": str(out / "top_venue_improvement_loop.json"),
        "top_venue_improvement_loop.md": str(out / "top_venue_improvement_loop.md"),
        "final_private_handoff": str(out / "final_private_handoff"),
    }
    result = TopVenueImprovementLoopResult(
        project=project,
        initial_bundle=initial_bundle,
        final_bundle=current_bundle,
        output_dir=out,
        status=status,
        execute_deepening=execute_deepening,
        max_iterations=max_iterations,
        max_dispatches_per_iteration=max_dispatches_per_iteration,
        max_total_dispatches=max_total_dispatches,
        evidence_goal=evidence_goal,
        max_stagnant_iterations=max_stagnant_iterations,
        iterations=iterations,
        final_private_handoff=final_handoff.to_dict(),
        dispatch_count=dispatch_count,
        final_evidence_signal=final_signal,
        output_files=output_files,
    )
    _write_json(out / "top_venue_improvement_loop.json", result.to_dict())
    (out / "top_venue_improvement_loop.md").write_text(render_top_venue_improvement_loop(result), encoding="utf-8")
    return result


def render_top_venue_improvement_loop(result: TopVenueImprovementLoopResult) -> str:
    lines = [
        f"# Top-Venue Improvement Loop: {result.project}",
        "",
        f"- Status: `{result.status}`",
        f"- Private handoff ready: `{str(result.private_handoff_ready).lower()}`",
        f"- Execute deepening: `{str(result.execute_deepening).lower()}`",
        f"- Evidence goal: `{result.evidence_goal}`",
        f"- Dispatch count: `{result.dispatch_count}`",
        f"- Final evidence score: `{result.final_evidence_signal.get('evidence_score', 0)}`",
        f"- Initial bundle: `{result.initial_bundle}`",
        f"- Final bundle: `{result.final_bundle}`",
        "",
        "| Iteration | Status | Evidence Score | Missing Evidence | Stagnant | Ready Tasks | Stop Reason | Next Bundle |",
        "| --- | --- | ---: | ---: | ---: | ---: | --- | --- |",
    ]
    for iteration in result.iterations:
        lines.append(
            "| {index} | {status} | {evidence_score} | {missing} | {stagnant} | {ready} | {reason} | {bundle} |".format(
                index=iteration.get("index"),
                status=iteration.get("status"),
                evidence_score=iteration.get("evidence_signal", {}).get("evidence_score", 0),
                missing=iteration.get("evidence_signal", {}).get("missing_evidence_count", 0),
                stagnant=iteration.get("stagnant_iterations", 0),
                ready=iteration.get("ready_task_count", 0),
                reason=iteration.get("stop_reason", ""),
                bundle=iteration.get("next_bundle", ""),
            )
        )
    if not result.iterations:
        lines.append("| none | not_started | 0 | 0 | 0 | 0 | no_iteration_recorded | |")
    lines.append("")
    lines.append("Public ARA did not generate a formal manuscript; it generated a pointer-only private handoff.")
    lines.append("")
    return "\n".join(lines)


def _task_output_dir(iteration_dir: Path, task: dict[str, Any]) -> Path:
    return iteration_dir / "deepening_tasks" / str(task["task_id"]) / str(task["expected_bundle_type"])


def _time_budget_exhausted(start: float, time_budget_seconds: float | None) -> bool:
    if time_budget_seconds is None:
        return False
    if time_budget_seconds <= 0:
        return False
    return (time.monotonic() - start) >= time_budget_seconds


def _evidence_signal(score: Any) -> dict[str, Any]:
    gates = score.gates if isinstance(score.gates, dict) else {}
    gate_statuses = {name: str(gate.get("status") or "unknown") for name, gate in gates.items() if isinstance(gate, dict)}
    failed_core_gates = [name for name in CORE_GATE_NAMES if gate_statuses.get(name) not in {"pass", "passed"}]
    warning_gates = [name for name, status in gate_statuses.items() if status == "warning"]
    passed_gates = [name for name, status in gate_statuses.items() if status in {"pass", "passed"}]
    missing_by_claim: dict[str, list[str]] = {}
    blockers_by_claim: dict[str, list[str]] = {}
    for claim_score in score.claim_scores:
        missing_by_claim[claim_score.claim_id] = list(claim_score.missing_evidence)
        blockers_by_claim[claim_score.claim_id] = list(claim_score.blockers)
    missing_evidence_count = sum(len(items) for items in missing_by_claim.values())
    signal = {
        "private_handoff_ready": bool(score.private_handoff_ready),
        "release_ready": bool(score.release_ready),
        "claim_count": int(score.summary.get("claim_count", len(score.claim_scores))),
        "main_claim_count": int(score.summary.get("main_claim_count", 0)),
        "private_manuscript_allowed_claim_count": int(score.summary.get("private_manuscript_allowed_claim_count", 0)),
        "public_draft_allowed_claim_count": int(score.summary.get("public_draft_allowed_claim_count", 0)),
        "blocked_claim_count": int(score.summary.get("blocked_claim_count", 0)),
        "missing_evidence_count": missing_evidence_count,
        "failed_core_gate_count": len(failed_core_gates),
        "warning_gate_count": len(warning_gates),
        "passed_gate_count": len(passed_gates),
        "failed_core_gates": failed_core_gates,
        "warning_gates": warning_gates,
        "gate_statuses": gate_statuses,
        "missing_evidence_by_claim": missing_by_claim,
        "blockers_by_claim": blockers_by_claim,
    }
    signal["evidence_score"] = _evidence_score(signal)
    return signal


def _evidence_score(signal: dict[str, Any]) -> int:
    return int(
        (1000 if signal.get("private_handoff_ready") else 0)
        + (500 if signal.get("release_ready") else 0)
        + 120 * int(signal.get("private_manuscript_allowed_claim_count") or 0)
        + 8 * int(signal.get("public_draft_allowed_claim_count") or 0)
        + 15 * int(signal.get("passed_gate_count") or 0)
        - 80 * int(signal.get("failed_core_gate_count") or 0)
        - 12 * int(signal.get("warning_gate_count") or 0)
        - 20 * int(signal.get("blocked_claim_count") or 0)
        - 10 * int(signal.get("missing_evidence_count") or 0)
    )


def _evidence_progress(
    *,
    previous: dict[str, Any] | None,
    current: dict[str, Any],
    initial: dict[str, Any],
) -> dict[str, Any]:
    previous = previous or current
    current_score = int(current.get("evidence_score") or 0)
    previous_score = int(previous.get("evidence_score") or 0)
    initial_score = int(initial.get("evidence_score") or 0)
    closed_missing_previous = max(
        0,
        int(previous.get("missing_evidence_count") or 0) - int(current.get("missing_evidence_count") or 0),
    )
    closed_missing_initial = max(
        0,
        int(initial.get("missing_evidence_count") or 0) - int(current.get("missing_evidence_count") or 0),
    )
    new_private_previous = max(
        0,
        int(current.get("private_manuscript_allowed_claim_count") or 0)
        - int(previous.get("private_manuscript_allowed_claim_count") or 0),
    )
    new_private_initial = max(
        0,
        int(current.get("private_manuscript_allowed_claim_count") or 0)
        - int(initial.get("private_manuscript_allowed_claim_count") or 0),
    )
    resolved_core_previous = max(
        0,
        int(previous.get("failed_core_gate_count") or 0) - int(current.get("failed_core_gate_count") or 0),
    )
    resolved_core_initial = max(
        0,
        int(initial.get("failed_core_gate_count") or 0) - int(current.get("failed_core_gate_count") or 0),
    )
    improved_previous = (
        current_score > previous_score
        or closed_missing_previous > 0
        or new_private_previous > 0
        or resolved_core_previous > 0
        or (bool(current.get("private_handoff_ready")) and not bool(previous.get("private_handoff_ready")))
    )
    improved_initial = (
        current_score > initial_score
        or closed_missing_initial > 0
        or new_private_initial > 0
        or resolved_core_initial > 0
        or (bool(current.get("private_handoff_ready")) and not bool(initial.get("private_handoff_ready")))
    )
    return {
        "score_delta_previous": current_score - previous_score,
        "score_delta_initial": current_score - initial_score,
        "closed_missing_evidence_previous": closed_missing_previous,
        "closed_missing_evidence_initial": closed_missing_initial,
        "new_private_manuscript_claims_previous": new_private_previous,
        "new_private_manuscript_claims_initial": new_private_initial,
        "resolved_core_gates_previous": resolved_core_previous,
        "resolved_core_gates_initial": resolved_core_initial,
        "improved_since_previous": improved_previous,
        "improved_since_initial": improved_initial,
    }


def _evidence_goal_met(
    evidence_goal: str,
    *,
    score: Any,
    signal: dict[str, Any],
    progress: dict[str, Any],
) -> bool:
    if evidence_goal == "private_handoff":
        return bool(score.private_handoff_ready)
    if evidence_goal == "release_ready":
        return bool(score.release_ready)
    if evidence_goal == "gap_closure":
        return (
            int(signal.get("missing_evidence_count") or 0) == 0
            and int(signal.get("failed_core_gate_count") or 0) == 0
        )
    if evidence_goal == "evidence_progress":
        return bool(progress.get("improved_since_initial"))
    return False


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
