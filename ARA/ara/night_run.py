"""Unattended night-run controller for target-score paper improvement loops."""

from __future__ import annotations

import csv
import json
import logging
import os
import shutil
import time
import uuid
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

from ara.agents.revision import RevisionAgent
from ara.config import load_config
from ara.llm import LLMClient
from ara.shared_fs import ProjectFS


LOGGER = logging.getLogger("ara.night_run")

RUNNING_VALUES = {"running", "started", "pending"}
STALE_VALUE = "stale_recovered"


@dataclass
class StaleRecovery:
    path: str
    field: str
    previous_value: str
    age_seconds: float
    reason: str


@dataclass
class RevisionCacheArchive:
    original_path: str
    archived_path: str


def discover_writing_projects(projects_dir: Path) -> list[str]:
    """Return project names that have a paper draft ready for revision."""
    return sorted({path.parents[2].name for path in projects_dir.glob("*/writing/paper/main.tex")})


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row:
            if key not in seen:
                fieldnames.append(key)
                seen.add(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def coerce_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _review_score_from_history_entry(entry: dict[str, Any]) -> float | None:
    target_scores = entry.get("target_self_review_scores")
    if isinstance(target_scores, dict):
        score = coerce_float(target_scores.get("overall"))
        if score is not None:
            return score
    scores = entry.get("scores")
    if isinstance(scores, dict):
        return coerce_float(scores.get("overall"))
    return None


def parse_timestamp(value: Any) -> datetime | None:
    if not value:
        return None
    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def process_exists(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _status_timestamp(payload: dict[str, Any]) -> datetime | None:
    for key in ("updated_at", "step_started_at", "started_at", "run_started_at"):
        parsed = parse_timestamp(payload.get(key))
        if parsed is not None:
            return parsed
    return None


def _status_files(project: ProjectFS) -> list[Path]:
    root = project.root
    candidates = [
        root / "pipeline_status.json",
        root / "exp" / "status.json",
        root / "writing" / "status.json",
        root / "writing" / "revisions" / "status.json",
    ]
    if (root / "exp").exists():
        candidates.extend(sorted((root / "exp").glob("**/status.json")))
        candidates.extend(sorted((root / "exp").glob("**/.ara_codex_status.json")))
    unique: list[Path] = []
    seen: set[Path] = set()
    for candidate in candidates:
        if candidate in seen or not candidate.exists():
            continue
        seen.add(candidate)
        unique.append(candidate)
    return unique


def recover_stale_running_statuses(
    project: ProjectFS,
    *,
    stale_after_minutes: int = 120,
    now: datetime | None = None,
    process_exists_fn: Callable[[int], bool] = process_exists,
    mutate: bool = True,
) -> list[StaleRecovery]:
    """Mark old running status files as stale so a new unattended run can proceed.

    This does not delete artifacts. It only changes status metadata from a running
    value to ``stale_recovered`` when the timestamp is older than the configured
    threshold and the recorded PID, if present, is no longer alive.
    """
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    threshold_seconds = max(0, int(stale_after_minutes)) * 60
    recovered: list[StaleRecovery] = []

    for path in _status_files(project):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(payload, dict):
            continue

        running_field = ""
        running_value = ""
        for field in ("state", "status"):
            value = str(payload.get(field, "")).strip().lower()
            if value in RUNNING_VALUES:
                running_field = field
                running_value = value
                break
        if not running_field:
            continue

        timestamp = _status_timestamp(payload)
        if timestamp is None:
            continue
        age_seconds = (now_utc - timestamp).total_seconds()
        if age_seconds < threshold_seconds:
            continue

        pid_value = payload.get("pid")
        try:
            pid = int(pid_value)
        except (TypeError, ValueError):
            pid = 0
        if pid and process_exists_fn(pid):
            continue

        reason = f"Marked by unattended night-run preflight after {int(age_seconds)}s without a live pid"
        if mutate:
            updated = dict(payload)
            updated[f"previous_{running_field}"] = payload.get(running_field)
            updated[running_field] = STALE_VALUE
            updated["stale_recovered_at"] = now_utc.isoformat(timespec="seconds")
            updated["stale_reason"] = reason
            path.write_text(json.dumps(updated, ensure_ascii=False, indent=2), encoding="utf-8")

        recovered.append(
            StaleRecovery(
                path=str(path.relative_to(project.root)),
                field=running_field,
                previous_value=running_value,
                age_seconds=age_seconds,
                reason=reason,
            )
        )

    if recovered and mutate:
        project.write_json(
            "writing/revisions/night_run_stale_recovery.json",
            {
                "recovered_at": now_utc.isoformat(timespec="seconds"),
                "stale_after_minutes": stale_after_minutes,
                "items": [item.__dict__ for item in recovered],
            },
        )
    return recovered


def archive_revision_round_cache(
    project: ProjectFS,
    *,
    archive_label: str,
    mutate: bool = True,
) -> list[RevisionCacheArchive]:
    """Move old revision round directories aside before a fresh unattended run."""
    revisions_dir = project.writing_dir / "revisions"
    if not revisions_dir.exists():
        return []
    round_dirs = [
        path
        for path in sorted(revisions_dir.glob("round_*"))
        if path.is_dir()
    ]
    if not round_dirs:
        return []

    archive_root = revisions_dir / "night_run_archives" / archive_label
    archived: list[RevisionCacheArchive] = []
    for round_dir in round_dirs:
        target = archive_root / round_dir.name
        suffix = 1
        while mutate and target.exists():
            suffix += 1
            target = archive_root / f"{round_dir.name}_{suffix}"
        archived.append(
            RevisionCacheArchive(
                original_path=str(round_dir.relative_to(project.root)),
                archived_path=str(target.relative_to(project.root)),
            )
        )
        if mutate:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(round_dir), str(target))

    if archived and mutate:
        project.write_json(
            "writing/revisions/night_run_cache_archive.json",
            {
                "archive_label": archive_label,
                "archived_count": len(archived),
                "items": [item.__dict__ for item in archived],
            },
        )
    return archived


class NightRunController:
    """Outer controller for unattended target-score revision runs.

    RevisionAgent already owns the scientific repair and rewrite loop. This class
    adds the operational envelope needed for overnight use: stale status recovery,
    time-budget checks, per-project failure isolation, incremental summaries, and
    immutable snapshots of the latest/best paper artifacts.
    """

    def __init__(
        self,
        cfg: dict[str, Any],
        *,
        llm: Any | None = None,
        revision_agent_factory: type[RevisionAgent] = RevisionAgent,
        now_fn: Callable[[], datetime] | None = None,
    ) -> None:
        self.cfg = deepcopy(cfg)
        self.projects_dir = Path(str(self.cfg["output"]["projects_dir"])).resolve()
        self.llm = llm if llm is not None else LLMClient(self.cfg)
        self.revision_agent_factory = revision_agent_factory
        self.now_fn = now_fn or (lambda: datetime.now(timezone.utc))

    def run(
        self,
        *,
        project_names: list[str] | None = None,
        output_dir: Path | None = None,
        target_score: float = 7.0,
        max_rounds: int = 3,
        max_hours: float = 8.0,
        stale_after_minutes: int = 120,
        enable_scientific_repair: bool = True,
        scientific_repair_max_rounds: int | None = None,
        scientific_repair_max_tasks: int | None = None,
        scientific_repair_max_runtime_minutes: int | None = None,
        scientific_repair_max_compute: str | None = None,
        allow_training_tasks: bool = False,
        skip_scientific_repair_writing: bool = False,
        execution_timeout: int | None = None,
        execution_max_retries: int | None = None,
        fresh_revision: bool = True,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        started_at = self.now_fn().astimezone(timezone.utc)
        deadline = started_at + timedelta(hours=max(0.0, float(max_hours)))
        batch_id = started_at.strftime("night_%Y%m%d_%H%M%S")
        resolved_output_dir = (
            output_dir.resolve()
            if output_dir is not None
            else (self.projects_dir.parent / "reports" / "batches" / "night_runs" / batch_id).resolve()
        )
        resolved_output_dir.mkdir(parents=True, exist_ok=True)

        selected_projects = project_names or discover_writing_projects(self.projects_dir)
        cfg = self._build_run_config(
            target_score=target_score,
            max_rounds=max_rounds,
            enable_scientific_repair=enable_scientific_repair,
            scientific_repair_max_rounds=scientific_repair_max_rounds,
            scientific_repair_max_tasks=scientific_repair_max_tasks,
            scientific_repair_max_runtime_minutes=scientific_repair_max_runtime_minutes,
            scientific_repair_max_compute=scientific_repair_max_compute,
            allow_training_tasks=allow_training_tasks,
            skip_scientific_repair_writing=skip_scientific_repair_writing,
            execution_timeout=execution_timeout,
            execution_max_retries=execution_max_retries,
        )

        summary: dict[str, Any] = {
            "batch_id": batch_id,
            "state": "running",
            "started_at": started_at.isoformat(timespec="seconds"),
            "deadline": deadline.isoformat(timespec="seconds"),
            "target_score": target_score,
            "max_rounds": max_rounds,
            "dry_run": dry_run,
            "fresh_revision": fresh_revision,
            "output_dir": str(resolved_output_dir),
            "projects": [],
        }
        rows: list[dict[str, Any]] = []
        self._write_summary(resolved_output_dir, summary, rows)

        for index, project_name in enumerate(selected_projects, start=1):
            now = self.now_fn().astimezone(timezone.utc)
            if now >= deadline:
                row = self._deadline_row(project_name)
                rows.append(row)
                summary["projects"].append(row)
                self._append_event(resolved_output_dir, {"event": "project_skipped_deadline", **row})
                self._write_summary(resolved_output_dir, summary, rows)
                continue

            project = ProjectFS(str(self.projects_dir), project_name)
            row = self._run_one_project(
                project=project,
                cfg=cfg,
                output_dir=resolved_output_dir,
                index=index,
                total=len(selected_projects),
                stale_after_minutes=stale_after_minutes,
                archive_label=batch_id,
                fresh_revision=fresh_revision,
                dry_run=dry_run,
            )
            rows.append(row)
            summary["projects"].append(row)
            self._write_summary(resolved_output_dir, summary, rows)

        finished_at = self.now_fn().astimezone(timezone.utc)
        summary["finished_at"] = finished_at.isoformat(timespec="seconds")
        summary["state"] = "completed" if not any(row.get("error") for row in rows) else "completed_with_errors"
        summary["accepted_count"] = sum(1 for row in rows if row.get("accepted") is True)
        summary["error_count"] = sum(1 for row in rows if row.get("error"))
        self._write_summary(resolved_output_dir, summary, rows)
        return summary

    def _build_run_config(self, **kwargs: Any) -> dict[str, Any]:
        cfg = deepcopy(self.cfg)
        revision_cfg = cfg.setdefault("revision", {})
        revision_cfg["target_self_review_score"] = kwargs["target_score"]
        revision_cfg["max_rounds"] = kwargs["max_rounds"]
        revision_cfg["require_positive_recommendation_for_accept"] = True
        revision_cfg["acceptance_venue_type"] = "both"
        revision_cfg["review_after_final_revision"] = True
        revision_cfg["enable_scientific_repair"] = kwargs["enable_scientific_repair"]
        if kwargs["scientific_repair_max_rounds"] is not None:
            revision_cfg["scientific_repair_max_rounds"] = kwargs["scientific_repair_max_rounds"]
        if kwargs["scientific_repair_max_tasks"] is not None:
            revision_cfg["scientific_repair_max_tasks"] = kwargs["scientific_repair_max_tasks"]
        if kwargs["scientific_repair_max_runtime_minutes"] is not None:
            revision_cfg["scientific_repair_max_runtime_minutes"] = kwargs["scientific_repair_max_runtime_minutes"]
        if kwargs["scientific_repair_max_compute"]:
            revision_cfg["scientific_repair_max_compute"] = kwargs["scientific_repair_max_compute"]
        if kwargs["allow_training_tasks"]:
            revision_cfg["scientific_repair_allow_training_tasks"] = True
        if kwargs["skip_scientific_repair_writing"]:
            revision_cfg["scientific_repair_skip_writing"] = True

        execution_cfg = cfg.setdefault("execution", {})
        if kwargs["execution_timeout"] is not None:
            execution_cfg["timeout"] = kwargs["execution_timeout"]
        if kwargs["execution_max_retries"] is not None:
            execution_cfg["max_retries"] = kwargs["execution_max_retries"]
        return cfg

    def _run_one_project(
        self,
        *,
        project: ProjectFS,
        cfg: dict[str, Any],
        output_dir: Path,
        index: int,
        total: int,
        stale_after_minutes: int,
        archive_label: str,
        fresh_revision: bool,
        dry_run: bool,
    ) -> dict[str, Any]:
        project_name = project.root.name
        row: dict[str, Any] = {
            "project": project_name,
            "project_index": index,
            "project_count": total,
            "project_root": str(project.root),
            "accepted": False,
            "best_score": "",
            "rounds": "",
            "scientific_gap_count": "",
            "stale_recovered_count": 0,
            "pdf_snapshot": "",
            "promoted_pdf_snapshot": "",
            "initial_score": "",
            "score_delta": "",
            "evidence_gate": "",
            "evidence_gate_passed": False,
            "repair_completed_task_count": 0,
            "repair_failed_task_count": 0,
            "artifact_backed_completed_task_count": 0,
            "archived_revision_cache_count": 0,
            "error": "",
        }
        self._append_event(output_dir, {"event": "project_started", "project": project_name})

        if not (project.writing_dir / "paper" / "main.tex").exists():
            row["error"] = "missing writing/paper/main.tex"
            self._append_event(output_dir, {"event": "project_failed", **row})
            return row

        recovered = recover_stale_running_statuses(
            project,
            stale_after_minutes=stale_after_minutes,
            now=self.now_fn(),
            mutate=not dry_run,
        )
        row["stale_recovered_count"] = len(recovered)

        if fresh_revision:
            archived = archive_revision_round_cache(
                project,
                archive_label=archive_label,
                mutate=not dry_run,
            )
            row["archived_revision_cache_count"] = len(archived)

        if dry_run:
            row["accepted"] = None
            row["error"] = ""
            self._append_event(output_dir, {"event": "project_planned", **row})
            return row

        try:
            agent = self.revision_agent_factory(self.llm, project, cfg)
            result = agent.run()
            row["accepted"] = bool(result.get("accepted", False))
            row["best_score"] = result.get("best_score", "")
            row["rounds"] = result.get("rounds", "")
            row["scientific_gap_count"] = result.get("scientific_gap_count", "")
            row["pdf_snapshot"] = self._snapshot_project_outputs(project, output_dir)
            gate = self._evaluate_evidence_gate(project, result, target_score=cfg["revision"]["target_self_review_score"])
            row.update(self._evidence_gate_row_fields(gate))
            row["promoted_pdf_snapshot"] = self._promote_project_best_artifact(project, output_dir, gate)
            self._append_event(output_dir, {"event": "project_completed", **row})
        except Exception as exc:
            LOGGER.exception("Night-run failed for project %s", project_name)
            row["error"] = str(exc)
            row["pdf_snapshot"] = self._snapshot_project_outputs(project, output_dir)
            self._append_event(output_dir, {"event": "project_failed", **row})
        return row

    def _snapshot_project_outputs(self, project: ProjectFS, output_dir: Path) -> str:
        project_dir = output_dir / project.root.name
        project_dir.mkdir(parents=True, exist_ok=True)
        paper_dir = project.writing_dir / "paper"
        pdf_path = paper_dir / "main.pdf"
        snapshot_path: Path | None = None
        if pdf_path.exists():
            snapshot_path = project_dir / "main.pdf"
            shutil.copy2(pdf_path, snapshot_path)

        for rel_path in (
            "writing/revisions/history.json",
            "writing/revisions/scientific_gap_report.json",
            "writing/revisions/best_checkpoint.json",
        ):
            src = project.root / rel_path
            if src.exists():
                dst = project_dir / Path(rel_path).name
                shutil.copy2(src, dst)

        if snapshot_path is not None:
            return str(snapshot_path)
        return ""

    def _promote_project_best_artifact(self, project: ProjectFS, output_dir: Path, gate: dict[str, Any]) -> str:
        project_dir = output_dir / project.root.name
        project_dir.mkdir(parents=True, exist_ok=True)
        gate_path = project.root / "writing/revisions/night_run_evidence_gate.json"
        if gate_path.exists():
            shutil.copy2(gate_path, project_dir / "evidence_gate.json")
        if not gate.get("passed", False):
            return ""
        pdf_path = project.writing_dir / "paper" / "main.pdf"
        if not pdf_path.exists():
            return ""
        promoted_path = project_dir / "promoted_main.pdf"
        shutil.copy2(pdf_path, promoted_path)
        return str(promoted_path)

    def _evaluate_evidence_gate(
        self,
        project: ProjectFS,
        result: dict[str, Any],
        *,
        target_score: float,
    ) -> dict[str, Any]:
        history = result.get("revision_history")
        if not isinstance(history, list):
            history_payload = self._read_project_json_if_exists(project, "writing/revisions/history.json")
            history = history_payload.get("history", []) if isinstance(history_payload, dict) else []
        history_entries = [entry for entry in history if isinstance(entry, dict)]
        scores = [score for entry in history_entries if (score := _review_score_from_history_entry(entry)) is not None]
        initial_score = scores[0] if scores else None
        best_score = coerce_float(result.get("best_score"))
        if best_score is None:
            best_score = max(scores) if scores else None
        score_delta = (
            round(best_score - initial_score, 4)
            if best_score is not None and initial_score is not None
            else None
        )

        completed_tasks: list[str] = []
        failed_tasks: list[str] = []
        repair_rounds = 0
        for entry in history_entries:
            repair_result = entry.get("repair_result")
            if not isinstance(repair_result, dict) or not repair_result.get("performed"):
                continue
            repair_rounds += 1
            completed_tasks.extend(str(task) for task in repair_result.get("completed_tasks", []) if str(task).strip())
            failed_tasks.extend(str(task) for task in repair_result.get("failed_tasks", []) if str(task).strip())

        usable_repair_round_count = 0
        artifact_backed_completed_task_count = 0
        validation_paths: list[str] = []
        revisions_dir = project.writing_dir / "revisions"
        for validation_path in sorted(revisions_dir.glob("round_*/repair_validation.json")):
            try:
                payload = json.loads(validation_path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if not isinstance(payload, dict):
                continue
            validation_paths.append(str(validation_path.relative_to(project.root)))
            if payload.get("usable_for_rewrite", False):
                usable_repair_round_count += 1
            backed = payload.get("artifact_backed_completed_tasks")
            if isinstance(backed, list):
                artifact_backed_completed_task_count += len([item for item in backed if str(item).strip()])

        completed_unique = sorted(set(completed_tasks))
        failed_unique = sorted(set(failed_tasks))
        has_new_repair_evidence = bool(completed_unique or artifact_backed_completed_task_count or usable_repair_round_count)
        target_met = bool(best_score is not None and best_score >= float(target_score))
        improved = bool(score_delta is not None and score_delta > 0)
        accepted = bool(result.get("accepted", False))

        if target_met and has_new_repair_evidence:
            gate = "target_met_with_repair_evidence"
            passed = True
        elif target_met:
            gate = "target_met_without_new_repair_evidence"
            passed = True
        elif improved and has_new_repair_evidence:
            gate = "improved_with_repair_evidence"
            passed = True
        elif improved:
            gate = "improved_without_new_repair_evidence"
            passed = False
        elif has_new_repair_evidence:
            gate = "new_evidence_without_score_gain"
            passed = False
        else:
            gate = "no_progress"
            passed = False

        if accepted and gate == "no_progress":
            gate = "accepted_without_measured_delta"
            passed = True

        report = {
            "project": project.root.name,
            "target_score": target_score,
            "accepted": accepted,
            "initial_score": initial_score,
            "best_score": best_score,
            "score_delta": score_delta,
            "gate": gate,
            "passed": passed,
            "repair_round_count": repair_rounds,
            "repair_completed_tasks": completed_unique,
            "repair_failed_tasks": failed_unique,
            "repair_completed_task_count": len(completed_unique),
            "repair_failed_task_count": len(failed_unique),
            "usable_repair_round_count": usable_repair_round_count,
            "artifact_backed_completed_task_count": artifact_backed_completed_task_count,
            "repair_validation_paths": validation_paths,
            "scientific_gap_count": result.get("scientific_gap_count", 0),
        }
        project.write_json("writing/revisions/night_run_evidence_gate.json", report)
        return report

    @staticmethod
    def _evidence_gate_row_fields(gate: dict[str, Any]) -> dict[str, Any]:
        return {
            "initial_score": gate.get("initial_score", ""),
            "score_delta": gate.get("score_delta", ""),
            "evidence_gate": gate.get("gate", ""),
            "evidence_gate_passed": bool(gate.get("passed", False)),
            "repair_completed_task_count": gate.get("repair_completed_task_count", 0),
            "repair_failed_task_count": gate.get("repair_failed_task_count", 0),
            "artifact_backed_completed_task_count": gate.get("artifact_backed_completed_task_count", 0),
        }

    @staticmethod
    def _read_project_json_if_exists(project: ProjectFS, rel_path: str) -> dict[str, Any] | None:
        path = project.root / rel_path
        if not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
        return payload if isinstance(payload, dict) else None

    @staticmethod
    def _deadline_row(project_name: str) -> dict[str, Any]:
        return {
            "project": project_name,
            "accepted": False,
            "best_score": "",
            "rounds": "",
            "scientific_gap_count": "",
            "stale_recovered_count": 0,
            "pdf_snapshot": "",
            "promoted_pdf_snapshot": "",
            "initial_score": "",
            "score_delta": "",
            "evidence_gate": "",
            "evidence_gate_passed": False,
            "repair_completed_task_count": 0,
            "repair_failed_task_count": 0,
            "artifact_backed_completed_task_count": 0,
            "archived_revision_cache_count": 0,
            "error": "deadline reached before project start",
        }

    @staticmethod
    def _append_event(output_dir: Path, event: dict[str, Any]) -> None:
        payload = dict(event)
        payload.setdefault("timestamp", datetime.now(timezone.utc).isoformat(timespec="seconds"))
        with (output_dir / "events.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")

    @staticmethod
    def _write_summary(output_dir: Path, summary: dict[str, Any], rows: list[dict[str, Any]]) -> None:
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        write_csv(output_dir / "summary.csv", rows)


NIGHT_RUN_SCHEMA_VERSION = "ara.night_run.v1"
DEFAULT_EVIDENCE_FILES = (
    "pipeline_status.json",
    "pipeline_run.json",
    "pipeline_results.json",
    "pipeline_events.jsonl",
    "exp/task_plan.json",
    "exp/execution_report.json",
    "exp/results_summary.json",
    "exp/task_events.jsonl",
    "analysis_reports/index.json",
    "analysis_reports/status.json",
    "writing/PAPER_BLUEPRINT.md",
    "writing/paper/main.tex",
    "writing/paper/main.pdf",
    "writing/paper/main.zh.md",
    "writing/paper/main.zh.tex",
    "writing/revisions/history.json",
    "writing/revisions/best_checkpoint.json",
    "writing/revisions/scientific_gap_report.json",
    "writing/submission/venue_recommendations.json",
    "writing/submission/submission_recommendations.md",
    "drafts/draft_metadata.json",
)
INVENTORY_SUFFIXES = {".json", ".jsonl", ".md", ".txt", ".csv", ".tex", ".pdf"}


@dataclass(frozen=True)
class EvidenceNightRunRequest:
    """Configuration for a local-only evidence snapshot batch."""

    projects: tuple[str, ...]
    projects_dir: Path
    evidence_root: Path
    max_hours: float
    dry_run: bool = True
    run_id: str | None = None
    max_projects: int | None = None


def default_evidence_root(repo_root: str | Path | None = None) -> Path:
    root = Path(repo_root).resolve() if repo_root else Path(__file__).resolve().parents[1]
    return root / ".monitor" / "night_runs"


def new_run_id(now: datetime | None = None) -> str:
    current = now or datetime.now(timezone.utc)
    stamp = current.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"night_{stamp}_{uuid.uuid4().hex[:8]}"


def normalize_project_names(projects: Iterable[str]) -> tuple[str, ...]:
    names: list[str] = []
    seen: set[str] = set()
    for raw in projects:
        for part in str(raw).split(","):
            name = part.strip()
            if not name:
                continue
            if "/" in name or "\\" in name or name in {".", ".."} or ".." in Path(name).parts:
                raise ValueError(f"Unsafe project name: {name!r}")
            if name not in seen:
                names.append(name)
                seen.add(name)
    if not names:
        raise ValueError("At least one project is required for an unattended night run.")
    return tuple(names)


def build_request(
    projects: Iterable[str],
    *,
    config_path: str | Path | None = None,
    projects_dir: str | Path | None = None,
    evidence_root: str | Path | None = None,
    max_hours: float = 8.0,
    dry_run: bool = True,
    run_id: str | None = None,
    max_projects: int | None = None,
) -> EvidenceNightRunRequest:
    if max_hours < 0:
        raise ValueError("max_hours must be non-negative.")
    if max_projects is not None and max_projects <= 0:
        raise ValueError("max_projects must be positive when provided.")

    if projects_dir is None:
        cfg = load_config(str(config_path) if config_path else None)
        projects_dir = cfg["output"]["projects_dir"]

    root = Path(projects_dir).expanduser().resolve()
    evidence = Path(evidence_root).expanduser().resolve() if evidence_root else default_evidence_root()
    return EvidenceNightRunRequest(
        projects=normalize_project_names(projects),
        projects_dir=root,
        evidence_root=evidence,
        max_hours=float(max_hours),
        dry_run=bool(dry_run),
        run_id=run_id,
        max_projects=max_projects,
    )


def run_night_batch(
    projects: Iterable[str],
    *,
    config_path: str | Path | None = None,
    projects_dir: str | Path | None = None,
    evidence_root: str | Path | None = None,
    max_hours: float = 8.0,
    dry_run: bool = True,
    run_id: str | None = None,
    max_projects: int | None = None,
) -> dict[str, Any]:
    """Run the conservative local-only evidence snapshot controller.

    The formal target-score revision controller is exposed as
    :class:`NightRunController`. This compatibility entrypoint preserves the
    newer ARA platform behavior used by scripts and dashboards: it snapshots
    project evidence and never launches live project work unless a future
    operator-facing path explicitly implements that policy.
    """

    request = build_request(
        projects,
        config_path=config_path,
        projects_dir=projects_dir,
        evidence_root=evidence_root,
        max_hours=max_hours,
        dry_run=dry_run,
        run_id=run_id,
        max_projects=max_projects,
    )
    return EvidenceNightRunController(request).run()


class EvidenceNightRunController:
    """Bounded local evidence collector for unattended project batches."""

    def __init__(self, request: EvidenceNightRunRequest):
        self.request = request
        self.run_id = request.run_id or new_run_id()
        self.run_dir = request.evidence_root / self.run_id

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def run(self) -> dict[str, Any]:
        started_at = self._now_iso()
        started_monotonic = time.monotonic()
        budget_seconds = self.request.max_hours * 3600.0
        deadline = datetime.now(timezone.utc) + timedelta(seconds=budget_seconds)
        self.run_dir.mkdir(parents=True, exist_ok=True)

        if not self.request.dry_run:
            payload = self._blocked_non_dry_run(started_at, deadline)
            self._write_summary(payload)
            return payload

        requested_projects = list(self.request.projects)
        if self.request.max_projects is not None:
            requested_projects = requested_projects[: self.request.max_projects]

        project_results: list[dict[str, Any]] = []
        for project_name in requested_projects:
            elapsed = time.monotonic() - started_monotonic
            if elapsed > budget_seconds:
                project_results.append(
                    {
                        "project_name": project_name,
                        "state": "skipped_budget_exhausted",
                        "dry_run": True,
                        "message": "Night-run time budget was exhausted before project inspection.",
                    }
                )
                continue
            project_results.append(self._inspect_project(project_name))

        completed_at = self._now_iso()
        payload = {
            "schema_version": NIGHT_RUN_SCHEMA_VERSION,
            "run_id": self.run_id,
            "state": self._final_state(project_results),
            "dry_run": True,
            "local_only": True,
            "live_external_calls_allowed": False,
            "started_at": started_at,
            "completed_at": completed_at,
            "max_hours": self.request.max_hours,
            "deadline_at": deadline.isoformat(timespec="seconds"),
            "projects_dir": str(self.request.projects_dir),
            "evidence_root": str(self.request.evidence_root),
            "evidence_dir": str(self.run_dir),
            "projects_requested": list(self.request.projects),
            "projects_inspected": len([p for p in project_results if p.get("state") == "planned"]),
            "projects": project_results,
        }
        self._write_summary(payload)
        return payload

    def _blocked_non_dry_run(self, started_at: str, deadline: datetime) -> dict[str, Any]:
        return {
            "schema_version": NIGHT_RUN_SCHEMA_VERSION,
            "run_id": self.run_id,
            "state": "blocked",
            "dry_run": False,
            "local_only": True,
            "live_external_calls_allowed": False,
            "started_at": started_at,
            "completed_at": self._now_iso(),
            "max_hours": self.request.max_hours,
            "deadline_at": deadline.isoformat(timespec="seconds"),
            "projects_dir": str(self.request.projects_dir),
            "evidence_root": str(self.request.evidence_root),
            "evidence_dir": str(self.run_dir),
            "projects_requested": list(self.request.projects),
            "projects": [],
            "errors": [
                "Non-dry-run evidence snapshot execution is disabled because it may require live external calls."
            ],
        }

    def _inspect_project(self, project_name: str) -> dict[str, Any]:
        project_root = self.request.projects_dir / project_name
        project_evidence_dir = self.run_dir / project_name
        project_evidence_dir.mkdir(parents=True, exist_ok=True)

        if not project_root.is_dir():
            manifest = {
                "project_name": project_name,
                "state": "missing",
                "project_root": str(project_root),
                "captured_at": self._now_iso(),
                "files": {},
                "checks": [
                    {
                        "name": "project_exists",
                        "status": "failed",
                        "message": "Project directory was not found.",
                    }
                ],
            }
            manifest_path = project_evidence_dir / "evidence_manifest.json"
            _write_json(manifest_path, manifest)
            return {
                "project_name": project_name,
                "project_root": str(project_root),
                "state": "missing",
                "dry_run": True,
                "local_only": True,
                "live_external_calls_allowed": False,
                "evidence_dir": str(project_evidence_dir),
                "evidence_manifest_path": str(manifest_path),
                "message": "Project directory was not found.",
            }

        files = self._snapshot_files(project_root, project_evidence_dir)
        inventory = self._build_inventory(project_root)
        inventory_path = project_evidence_dir / "artifact_inventory.json"
        _write_json(inventory_path, inventory)
        files["artifact_inventory"] = _relative_to(inventory_path, self.run_dir)

        status_payload = _read_json_if_exists(project_root / "pipeline_status.json")
        results_payload = _read_json_if_exists(project_root / "pipeline_results.json")
        latest_state = status_payload.get("state") if isinstance(status_payload, dict) else None
        current_stage = status_payload.get("current_stage") if isinstance(status_payload, dict) else None

        manifest = {
            "schema_version": NIGHT_RUN_SCHEMA_VERSION,
            "project_name": project_name,
            "state": "planned",
            "dry_run": True,
            "local_only": True,
            "live_external_calls_allowed": False,
            "project_root": str(project_root),
            "captured_at": self._now_iso(),
            "files": files,
            "latest_pipeline_state": latest_state,
            "current_stage": current_stage,
            "pipeline_result_keys": sorted(results_payload) if isinstance(results_payload, dict) else [],
            "artifact_count": inventory["artifact_count"],
            "checks": [
                {
                    "name": "project_exists",
                    "status": "passed",
                    "message": "Project directory exists.",
                },
                {
                    "name": "dry_run_only",
                    "status": "passed",
                    "message": "Controller inspected evidence without launching project commands.",
                },
                {
                    "name": "live_external_calls",
                    "status": "passed",
                    "message": "No live external calls are allowed in the default night-run path.",
                },
            ],
        }
        manifest_path = project_evidence_dir / "evidence_manifest.json"
        _write_json(manifest_path, manifest)

        return {
            "project_name": project_name,
            "project_root": str(project_root),
            "state": "planned",
            "dry_run": True,
            "local_only": True,
            "live_external_calls_allowed": False,
            "action": "inspect_only",
            "latest_pipeline_state": latest_state,
            "current_stage": current_stage,
            "evidence_dir": str(project_evidence_dir),
            "evidence_manifest_path": str(manifest_path),
            "artifact_count": inventory["artifact_count"],
            "snapshot_count": len(files),
            "message": "Dry-run evidence snapshot captured; no project command was executed.",
        }

    def _snapshot_files(self, project_root: Path, evidence_dir: Path) -> dict[str, str]:
        files: dict[str, str] = {}
        for relative in DEFAULT_EVIDENCE_FILES:
            source = project_root / relative
            if not source.is_file():
                continue
            target = evidence_dir / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            files[relative] = _relative_to(target, self.run_dir)
        return files

    def _build_inventory(self, project_root: Path, limit: int = 500) -> dict[str, Any]:
        artifacts: list[dict[str, Any]] = []
        for path in project_root.rglob("*"):
            if len(artifacts) >= limit:
                break
            if not path.is_file() or path.suffix.lower() not in INVENTORY_SUFFIXES:
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            artifacts.append(
                {
                    "path": _relative_to(path, project_root),
                    "bytes": stat.st_size,
                    "mtime": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(timespec="seconds"),
                }
            )
        artifacts.sort(key=lambda item: item["path"])
        return {
            "schema_version": NIGHT_RUN_SCHEMA_VERSION,
            "project_root": str(project_root),
            "artifact_count": len(artifacts),
            "truncated": len(artifacts) >= limit,
            "artifacts": artifacts,
        }

    def _write_summary(self, payload: dict[str, Any]) -> None:
        _write_json(self.run_dir / "run_summary.json", payload)

    @staticmethod
    def _final_state(project_results: list[dict[str, Any]]) -> str:
        states = {str(result.get("state")) for result in project_results}
        if states <= {"planned"}:
            return "completed"
        if "planned" in states:
            return "completed_with_warnings"
        if states:
            return "failed"
        return "completed"


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _read_json_if_exists(path: Path) -> Any | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _relative_to(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)
