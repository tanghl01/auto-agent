"""Audit ARA roadmap task status against engineering-harness reports."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Mapping

import yaml

from ara.domain_context import repo_root


HARNESS_STATUS_AUDIT_SCHEMA_VERSION = "ara.harness_status_reconciliation.v1"
_PASSED_STATUS = "passed"
_COMPLETED_STATUS = "completed"


def build_harness_status_audit(
    *,
    root: str | Path | None = None,
    roadmap_path: str | Path | None = None,
    reports_dir: str | Path | None = None,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Build a deterministic roadmap/report status audit.

    A non-dry-run engineering-harness report with status ``passed`` is treated
    as completion evidence for its task. The audit is intentionally read-only;
    use :func:`apply_harness_status_reconciliation` to update roadmap statuses.
    """

    workspace = Path(root).expanduser().resolve() if root else repo_root()
    roadmap = _resolve_path(workspace, roadmap_path or ".engineering/roadmap.yaml")
    report_root = _resolve_path(workspace, reports_dir or ".engineering/reports/tasks")

    roadmap_tasks = _load_roadmap_tasks(roadmap)
    report_groups = _load_report_groups(report_root)
    task_audits: list[dict[str, Any]] = []
    proposed_updates: list[dict[str, Any]] = []

    for task in roadmap_tasks:
        task_id = task["task_id"]
        reports = report_groups.get(task_id, [])
        latest_report = reports[-1] if reports else None
        passed_reports = [report for report in reports if report["status"] == _PASSED_STATUS and not report["dry_run"]]
        latest_passed_report = passed_reports[-1] if passed_reports else None
        needs_update = bool(latest_passed_report and task["roadmap_status"] != _COMPLETED_STATUS)
        duplicate_passed_reports = passed_reports[:-1]
        duplicate_rerun_risk = needs_update

        task_audit = {
            **task,
            "report_count": len(reports),
            "passed_report_count": len(passed_reports),
            "latest_report_status": latest_report["status"] if latest_report else None,
            "latest_report_path": latest_report["path"] if latest_report else None,
            "latest_report_finished_at": latest_report["finished_at"] if latest_report else None,
            "latest_report_dry_run": latest_report["dry_run"] if latest_report else None,
            "latest_passed_report_path": latest_passed_report["path"] if latest_passed_report else None,
            "latest_passed_report_finished_at": latest_passed_report["finished_at"] if latest_passed_report else None,
            "expected_roadmap_status": _COMPLETED_STATUS if latest_passed_report else task["roadmap_status"],
            "needs_update": needs_update,
            "duplicate_rerun_risk": duplicate_rerun_risk,
            "duplicate_passed_report_paths": [report["path"] for report in duplicate_passed_reports],
        }
        task_audits.append(task_audit)
        if needs_update and latest_passed_report:
            proposed_updates.append(
                {
                    "task_id": task_id,
                    "milestone_id": task["milestone_id"],
                    "from_status": task["roadmap_status"],
                    "to_status": _COMPLETED_STATUS,
                    "evidence_report_path": latest_passed_report["path"],
                    "evidence_finished_at": latest_passed_report["finished_at"],
                }
            )

    roadmap_task_ids = {task["task_id"] for task in roadmap_tasks}
    orphan_report_task_ids = sorted(task_id for task_id in report_groups if task_id not in roadmap_task_ids)
    completed_with_passed_report = [
        audit
        for audit in task_audits
        if audit["roadmap_status"] == _COMPLETED_STATUS and audit["passed_report_count"] > 0
    ]
    completed_without_passed_report = [
        audit
        for audit in task_audits
        if audit["roadmap_status"] == _COMPLETED_STATUS and audit["passed_report_count"] == 0
    ]
    duplicate_passed_report_tasks = [audit for audit in task_audits if audit["passed_report_count"] > 1]

    return {
        "schema_version": HARNESS_STATUS_AUDIT_SCHEMA_VERSION,
        "generated_at": generated_at or _utc_now(),
        "status": "needs_reconciliation" if proposed_updates else "ok",
        "root": str(workspace),
        "roadmap_path": str(roadmap),
        "reports_dir": str(report_root),
        "summary": {
            "roadmap_task_count": len(roadmap_tasks),
            "report_task_count": len(report_groups),
            "passed_report_task_count": sum(
                1
                for reports in report_groups.values()
                if any(report["status"] == _PASSED_STATUS and not report["dry_run"] for report in reports)
            ),
            "completed_with_passed_report_count": len(completed_with_passed_report),
            "completed_without_passed_report_count": len(completed_without_passed_report),
            "stale_roadmap_count": len(proposed_updates),
            "duplicate_rerun_risk_count": sum(1 for audit in task_audits if audit["duplicate_rerun_risk"]),
            "duplicate_passed_report_task_count": len(duplicate_passed_report_tasks),
            "orphan_report_task_count": len(orphan_report_task_ids),
        },
        "proposed_updates": proposed_updates,
        "orphan_report_task_ids": orphan_report_task_ids,
        "duplicate_passed_report_task_ids": [audit["task_id"] for audit in duplicate_passed_report_tasks],
        "task_audits": task_audits,
    }


def apply_harness_status_reconciliation(
    *,
    root: str | Path | None = None,
    roadmap_path: str | Path | None = None,
    reports_dir: str | Path | None = None,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Apply status-only roadmap updates for tasks with passed reports."""

    workspace = Path(root).expanduser().resolve() if root else repo_root()
    roadmap = _resolve_path(workspace, roadmap_path or ".engineering/roadmap.yaml")
    audit = build_harness_status_audit(
        root=workspace,
        roadmap_path=roadmap,
        reports_dir=reports_dir,
        generated_at=generated_at,
    )
    updates = list(audit["proposed_updates"])
    if updates:
        text = roadmap.read_text(encoding="utf-8")
        for update in updates:
            text = _replace_task_status(
                text,
                task_id=str(update["task_id"]),
                from_status=str(update["from_status"]),
                to_status=str(update["to_status"]),
            )
        roadmap.write_text(text, encoding="utf-8")

    refreshed = build_harness_status_audit(
        root=workspace,
        roadmap_path=roadmap,
        reports_dir=reports_dir,
        generated_at=generated_at,
    )
    return {
        **refreshed,
        "status": "reconciled" if updates and not refreshed["proposed_updates"] else refreshed["status"],
        "applied_update_count": len(updates),
        "applied_updates": updates,
    }


def _load_roadmap_tasks(roadmap_path: Path) -> list[dict[str, Any]]:
    data = yaml.safe_load(roadmap_path.read_text(encoding="utf-8")) or {}
    milestones = data.get("milestones", []) if isinstance(data, dict) else []
    tasks: list[dict[str, Any]] = []
    for milestone in milestones:
        if not isinstance(milestone, Mapping):
            continue
        milestone_id = _string_or_none(milestone.get("id"))
        milestone_title = _string_or_none(milestone.get("title"))
        for task in milestone.get("tasks", []) if isinstance(milestone.get("tasks"), list) else []:
            if not isinstance(task, Mapping):
                continue
            task_id = _string_or_none(task.get("id"))
            if not task_id:
                continue
            tasks.append(
                {
                    "task_id": task_id,
                    "title": _string_or_none(task.get("title")),
                    "milestone_id": milestone_id,
                    "milestone_title": milestone_title,
                    "roadmap_status": _string_or_none(task.get("status")) or "unknown",
                }
            )
    return tasks


def _load_report_groups(reports_dir: Path) -> dict[str, list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    if not reports_dir.is_dir():
        return {}
    for path in sorted(reports_dir.glob("*.json")):
        if path.name == "manifest-index.json":
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        task_id = _report_task_id(data)
        if not task_id:
            continue
        status = _string_or_none(data.get("status")) or "unknown"
        groups[task_id].append(
            {
                "task_id": task_id,
                "path": str(path),
                "status": status,
                "finished_at": _string_or_none(data.get("finished_at")) or _string_or_none(data.get("started_at")) or "",
                "dry_run": bool(data.get("dry_run")) or status == "dry-run",
            }
        )
    for task_id, reports in groups.items():
        groups[task_id] = sorted(reports, key=lambda report: (report["finished_at"], report["path"]))
    return dict(groups)


def _report_task_id(data: Mapping[str, Any]) -> str | None:
    task_id = _string_or_none(data.get("task_id"))
    if task_id:
        return task_id
    task = data.get("task")
    if isinstance(task, Mapping):
        return _string_or_none(task.get("id")) or _string_or_none(task.get("task_id"))
    return None


def _replace_task_status(text: str, *, task_id: str, from_status: str, to_status: str) -> str:
    lines = text.splitlines(keepends=True)
    id_pattern = re.compile(
        rf"^(?P<indent>\s*)(?:-\s+)?(?P<quote>[\"']?)id(?P=quote)\s*:\s*"
        rf"(?P<value_quote>[\"']?){re.escape(task_id)}(?P=value_quote)\s*,?\s*$"
    )
    status_pattern = re.compile(
        r"^(?P<indent>\s*)(?P<quote>[\"']?)status(?P=quote)\s*:\s*"
        r"(?P<value_quote>[\"']?)(?P<status>[^\"',\s#]+)(?P=value_quote)(?P<comma>,?)\s*$"
    )

    for index, line in enumerate(lines):
        id_match = id_pattern.match(line.rstrip("\n"))
        if not id_match:
            continue
        task_indent = id_match.group("indent")
        for status_index in range(index + 1, min(index + 40, len(lines))):
            candidate = lines[status_index]
            match = status_pattern.match(candidate.rstrip("\n"))
            if not match or len(match.group("indent")) < len(task_indent):
                continue
            current_status = match.group("status")
            if current_status != from_status:
                raise ValueError(
                    f"roadmap status for {task_id} changed from expected {from_status!r} to {current_status!r}"
                )
            newline = "\n" if candidate.endswith("\n") else ""
            lines[status_index] = (
                f"{match.group('indent')}{match.group('quote')}status{match.group('quote')}: "
                f"{match.group('value_quote')}{to_status}{match.group('value_quote')}{match.group('comma')}{newline}"
            )
            return "".join(lines)
        raise ValueError(f"could not find roadmap status field for task {task_id}")
    raise ValueError(f"could not find roadmap task {task_id}")


def _resolve_path(root: Path, path: str | Path) -> Path:
    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        candidate = root / candidate
    return candidate.resolve()


def _string_or_none(value: Any) -> str | None:
    return value if isinstance(value, str) else None


def _utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
