import json
from pathlib import Path

from ara.night_run import normalize_project_names, run_night_batch
from scripts import run_unattended_night


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def test_night_run_dry_run_preserves_project_evidence(tmp_path):
    project = tmp_path / "projects" / "demo-project"
    _write_json(project / "pipeline_status.json", {"state": "error", "current_stage": "analysis_report"})
    _write_json(project / "pipeline_run.json", {"run_id": "run-demo"})
    _write_json(project / "pipeline_results.json", {"experiment": {"status": "completed"}})
    _write_json(project / "exp" / "execution_report.json", {"completed_tasks": ["task_01"]})
    (project / "pipeline_events.jsonl").write_text('{"event": "pipeline_started"}\n', encoding="utf-8")

    payload = run_night_batch(
        ["demo-project"],
        projects_dir=tmp_path / "projects",
        evidence_root=tmp_path / "evidence",
        max_hours=0.1,
        dry_run=True,
        run_id="night_test",
    )

    assert payload["state"] == "completed"
    assert payload["dry_run"] is True
    assert payload["live_external_calls_allowed"] is False
    assert payload["projects_inspected"] == 1

    result = payload["projects"][0]
    assert result["state"] == "planned"
    assert result["action"] == "inspect_only"
    assert result["latest_pipeline_state"] == "error"
    assert result["current_stage"] == "analysis_report"

    evidence_dir = Path(result["evidence_dir"])
    assert (evidence_dir / "pipeline_status.json").is_file()
    assert (evidence_dir / "pipeline_results.json").is_file()
    assert (evidence_dir / "exp" / "execution_report.json").is_file()
    manifest = json.loads((evidence_dir / "evidence_manifest.json").read_text(encoding="utf-8"))
    assert manifest["checks"][1]["name"] == "dry_run_only"
    assert manifest["artifact_count"] >= 4
    assert (tmp_path / "evidence" / "night_test" / "run_summary.json").is_file()


def test_night_run_reports_missing_project_without_external_execution(tmp_path):
    payload = run_night_batch(
        ["missing-project"],
        projects_dir=tmp_path / "projects",
        evidence_root=tmp_path / "evidence",
        max_hours=0.1,
        dry_run=True,
        run_id="night_missing",
    )

    assert payload["state"] == "failed"
    assert payload["projects"][0]["state"] == "missing"
    assert payload["projects"][0]["live_external_calls_allowed"] is False
    assert Path(payload["projects"][0]["evidence_manifest_path"]).is_file()


def test_night_run_blocks_non_dry_run_by_default(tmp_path):
    payload = run_night_batch(
        ["demo-project"],
        projects_dir=tmp_path / "projects",
        evidence_root=tmp_path / "evidence",
        max_hours=0.1,
        dry_run=False,
        run_id="night_blocked",
    )

    assert payload["state"] == "blocked"
    assert payload["live_external_calls_allowed"] is False
    assert "live external calls" in payload["errors"][0]


def test_normalize_project_names_accepts_repeated_and_comma_separated_inputs():
    assert normalize_project_names(["alpha,beta", "alpha", " gamma "]) == ("alpha", "beta", "gamma")


def test_normalize_project_names_rejects_path_traversal():
    try:
        normalize_project_names(["../outside"])
    except ValueError as exc:
        assert "Unsafe project name" in str(exc)
    else:
        raise AssertionError("Expected unsafe project name to be rejected")


def test_unattended_night_cli_prints_json(tmp_path, capsys):
    project = tmp_path / "projects" / "demo-project"
    _write_json(project / "pipeline_status.json", {"state": "completed", "current_stage": "drafting"})

    rc = run_unattended_night.main(
        [
            "--projects",
            "demo-project",
            "--projects-dir",
            str(tmp_path / "projects"),
            "--evidence-dir",
            str(tmp_path / "evidence"),
            "--max-hours",
            "0.1",
            "--json",
        ]
    )

    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "completed"
    assert payload["projects"][0]["project_name"] == "demo-project"
    assert payload["projects"][0]["current_stage"] == "drafting"
