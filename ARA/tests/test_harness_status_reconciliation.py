import json
from pathlib import Path

import yaml

from ara import cli
from ara.catalog import apply_harness_status_reconciliation, build_harness_status_audit


REPO_ROOT = Path(__file__).resolve().parents[1]
CONTINUATION_TASKS = [
    "ara-claim-backed-writing-mvp",
    "ara-release-completion-enforcement",
    "ara-legacy-sidecar-bundle-export",
    "ara-domain-smoke-contract-runner",
    "ara-project-status-catalog",
]


def _write_roadmap(path: Path, *, stale_status: str = "pending") -> None:
    path.parent.mkdir(parents=True)
    path.write_text(
        f"""\
milestones:
  - id: ara-ecosystem-refactor
    title: ARA Ecosystem Refactor
    tasks:
      - id: ara-claim-backed-writing-mvp
        title: Add claim-backed writing context MVP
        status: completed
      - id: ara-release-completion-enforcement
        title: Enforce release completion through reproduction-backed status
        status: completed
      - id: ara-legacy-sidecar-bundle-export
        title: Export read-only legacy projects as sidecar result bundles
        status: completed
      - id: ara-domain-smoke-contract-runner
        title: Add ARA domain smoke contract runner
        status: completed
      - id: ara-project-status-catalog
        title: Build a machine-readable ARA project status catalog
        status: completed
  - id: ara-initial-spec-completion
    title: ARA Initial Spec Completion
    tasks:
      - id: ara-bundle-backed-orchestrator-path
        title: Wire bundle-backed pipeline into an orchestrator dry-run path
        status: {stale_status}
      - id: ara-roadmap-state-reconciliation
        title: Reconcile harness report state with roadmap status
        status: pending
""",
        encoding="utf-8",
    )


def _write_report(reports_dir: Path, task_id: str, status: str, timestamp: str, *, dry_run: bool = False) -> Path:
    reports_dir.mkdir(parents=True, exist_ok=True)
    path = reports_dir / f"{timestamp.replace(':', '').replace('-', '')}-{task_id}.json"
    path.write_text(
        json.dumps(
            {
                "kind": "engineering-harness.task-run-manifest",
                "schema_version": 1,
                "task_id": task_id,
                "status": status,
                "dry_run": dry_run,
                "finished_at": timestamp,
                "message": "All required acceptance commands passed." if status == "passed" else "failed",
            }
        ),
        encoding="utf-8",
    )
    return path


def _roadmap_task_statuses(path: Path) -> dict[str, str]:
    roadmap = yaml.safe_load(path.read_text(encoding="utf-8"))
    statuses = {}
    for milestone in roadmap["milestones"]:
        for task in milestone["tasks"]:
            statuses[task["id"]] = task["status"]
    return statuses


def test_audit_detects_passed_report_for_pending_roadmap_task(tmp_path):
    roadmap = tmp_path / ".engineering" / "roadmap.yaml"
    reports_dir = tmp_path / ".engineering" / "reports" / "tasks"
    _write_roadmap(roadmap)
    report = _write_report(
        reports_dir,
        "ara-bundle-backed-orchestrator-path",
        "passed",
        "2026-05-18T14:00:00Z",
    )
    _write_report(
        reports_dir,
        "ara-roadmap-state-reconciliation",
        "dry-run",
        "2026-05-18T14:05:00Z",
        dry_run=True,
    )

    audit = build_harness_status_audit(root=tmp_path, generated_at="2026-05-18T14:10:00Z")

    assert audit["schema_version"] == "ara.harness_status_reconciliation.v1"
    assert audit["status"] == "needs_reconciliation"
    assert audit["summary"]["stale_roadmap_count"] == 1
    assert audit["summary"]["duplicate_rerun_risk_count"] == 1
    assert audit["proposed_updates"] == [
        {
            "task_id": "ara-bundle-backed-orchestrator-path",
            "milestone_id": "ara-initial-spec-completion",
            "from_status": "pending",
            "to_status": "completed",
            "evidence_report_path": str(report),
            "evidence_finished_at": "2026-05-18T14:00:00Z",
        }
    ]


def test_apply_reconciles_status_only_and_preserves_completed_continuation_tasks(tmp_path):
    roadmap = tmp_path / ".engineering" / "roadmap.yaml"
    reports_dir = tmp_path / ".engineering" / "reports" / "tasks"
    _write_roadmap(roadmap)
    _write_report(
        reports_dir,
        "ara-bundle-backed-orchestrator-path",
        "passed",
        "2026-05-18T14:00:00Z",
    )
    original_text = roadmap.read_text(encoding="utf-8")

    result = apply_harness_status_reconciliation(root=tmp_path, generated_at="2026-05-18T14:10:00Z")
    statuses = _roadmap_task_statuses(roadmap)

    assert result["status"] == "reconciled"
    assert result["applied_update_count"] == 1
    assert statuses["ara-bundle-backed-orchestrator-path"] == "completed"
    for task_id in CONTINUATION_TASKS:
        assert statuses[task_id] == "completed"
    assert "ara-claim-backed-writing-mvp" in original_text
    assert "ara-claim-backed-writing-mvp" in roadmap.read_text(encoding="utf-8")


def test_harness_status_cli_returns_nonzero_for_unreconciled_passed_reports(tmp_path, capsys):
    roadmap = tmp_path / ".engineering" / "roadmap.yaml"
    reports_dir = tmp_path / ".engineering" / "reports" / "tasks"
    _write_roadmap(roadmap)
    _write_report(
        reports_dir,
        "ara-bundle-backed-orchestrator-path",
        "passed",
        "2026-05-18T14:00:00Z",
    )

    exit_code = cli.main(["catalog", "harness-status", "--root", str(tmp_path), "--json"])
    payload = json.loads(capsys.readouterr().out)

    assert exit_code == 1
    assert payload["status"] == "needs_reconciliation"
    assert payload["proposed_updates"][0]["task_id"] == "ara-bundle-backed-orchestrator-path"


def test_repo_continuation_tasks_remain_completed_and_reports_are_aligned():
    statuses = _roadmap_task_statuses(REPO_ROOT / ".engineering" / "roadmap.yaml")
    for task_id in CONTINUATION_TASKS:
        assert statuses[task_id] == "completed"

    audit = build_harness_status_audit(root=REPO_ROOT, generated_at="2026-05-18T14:10:00Z")
    by_id = {task["task_id"]: task for task in audit["task_audits"]}

    for task_id in CONTINUATION_TASKS:
        assert by_id[task_id]["roadmap_status"] == "completed"
        assert by_id[task_id]["passed_report_count"] >= 1
        assert by_id[task_id]["needs_update"] is False
    assert audit["summary"]["stale_roadmap_count"] == 0
