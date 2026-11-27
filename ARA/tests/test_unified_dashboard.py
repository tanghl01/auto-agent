import json
import shutil
from pathlib import Path

from ara import cli
from ara.dashboard import build_unified_dashboard, render_unified_dashboard_markdown
from ara.labs.registry import LabRegistry


ROOT = Path(__file__).parent
RESULT_FIXTURE = ROOT / "fixtures" / "bundles" / "aira_valid"
ABRA_FIXTURE = ROOT / "fixtures" / "bundles" / "abra_valid"
AMRA_FIXTURE = ROOT / "fixtures" / "bundles" / "amra_valid"
RELEASE_FIXTURE = ROOT / "fixtures" / "release_bundle"


def _write_legacy_project(path: Path, *, domain: str = "ai_ml") -> None:
    (path / "idea").mkdir(parents=True)
    (path / "exp").mkdir()
    (path / "analysis_reports" / "report_20260518_000000").mkdir(parents=True)
    (path / "writing" / "paper").mkdir(parents=True)
    (path / "idea" / "proposal.md").write_text("# Demo proposal\n", encoding="utf-8")
    (path / "idea" / "metadata.json").write_text(json.dumps({"research_domain": domain}), encoding="utf-8")
    (path / "exp" / "results_summary.json").write_text(json.dumps({"ok": True}), encoding="utf-8")
    (path / "exp" / "execution_report.json").write_text(json.dumps({"status": "completed"}), encoding="utf-8")
    (path / "analysis_reports" / "index.json").write_text(json.dumps({"reports": []}), encoding="utf-8")
    (path / "analysis_reports" / "report_20260518_000000" / "analysis_report.tex").write_text(
        "\\section{Demo}\n",
        encoding="utf-8",
    )
    (path / "pipeline_results.json").write_text(json.dumps({"state": "completed"}), encoding="utf-8")
    (path / "pipeline_status.json").write_text(json.dumps({"status": "completed"}), encoding="utf-8")
    (path / "writing" / "paper" / "main.tex").write_text("\\section{Demo}\n", encoding="utf-8")


def _write_lab_manifest(path: Path, lab_id: str, bundle_type: str) -> None:
    path.write_text(
        f"""\
lab_id: {lab_id}
system_name: {lab_id.upper()}
full_name: Test {lab_id.upper()} Lab
domain: test
entrypoints:
  agent_cli:
    - python3 -m {lab_id}
  direct_tools: []
commands:
  allow_prefixes:
    - python3 -m {lab_id}
  deny_patterns: []
artifacts:
  include:
    - runs/*/bundle_manifest.json
  exclude: []
bundles:
  produced:
    - {bundle_type}
safety:
  max_wall_time_minutes: 30
  network_policy: restricted
  destructive_commands: false
""",
        encoding="utf-8",
    )


def _registry_with_ready_labs(tmp_path: Path) -> LabRegistry:
    for lab_id, bundle_type in [
        ("abra", "abra_result_bundle"),
        ("amra", "amra_result_bundle"),
        ("aira", "aira_result_bundle"),
    ]:
        lab_dir = tmp_path / lab_id
        lab_dir.mkdir()
        _write_lab_manifest(lab_dir / "research_lab.yaml", lab_id, bundle_type)
    return LabRegistry(
        base_dir=tmp_path,
        labs={
            "abra": {"path_candidates": ["abra"], "manifest": "research_lab.yaml"},
            "amra": {"path_candidates": ["amra"], "manifest": "research_lab.yaml"},
            "aira": {"path_candidates": ["aira"], "manifest": "research_lab.yaml"},
        },
    )


def test_unified_dashboard_indexes_operator_state_without_copying_artifacts(tmp_path):
    projects_dir = tmp_path / "projects"
    _write_legacy_project(projects_dir / "demo-ai-project")
    shutil.copytree(RESULT_FIXTURE, tmp_path / "result_bundles" / "aira_valid")
    shutil.copytree(ABRA_FIXTURE, tmp_path / "result_bundles" / "abra_valid")
    shutil.copytree(AMRA_FIXTURE, tmp_path / "result_bundles" / "amra_valid")
    shutil.copytree(RELEASE_FIXTURE, tmp_path / "releases" / "demo_release")

    dashboard = build_unified_dashboard(
        root=tmp_path,
        projects_dir=projects_dir,
        cfg={"pipeline": {"bundle_backed": {"enabled": True}}},
        lab_registry=_registry_with_ready_labs(tmp_path),
        generated_at="2026-05-18T00:00:00Z",
    )

    assert dashboard["schema_version"] == "ara.unified_dashboard.v1"
    assert dashboard["artifact_policy"]["copies_large_artifacts"] is False
    assert dashboard["artifact_policy"]["copied_artifacts"] == []
    assert dashboard["summary"]["legacy_project_count"] == 1
    assert dashboard["summary"]["valid_result_bundle_count"] == 4
    assert dashboard["summary"]["claim_count"] == 4
    assert dashboard["summary"]["citable_claim_count"] == 4
    assert dashboard["summary"]["domain_runs_by_lab"]["amra"]["latest_status"] == "lean_verified"
    assert dashboard["summary"]["domain_runs_by_lab"]["abra"]["latest_status"] == "replayed"
    assert dashboard["summary"]["domain_runs_by_lab"]["aira"]["latest_health"] == "pass"
    assert dashboard["ecosystem"]["lab_summary"] == {"ready": 3, "missing": 0, "blocked": 0}
    assert dashboard["legacy_artifacts"]["summary"]["indexed_artifact_count"] > 0
    assert dashboard["reproduction"]["summary"]["pass"] == 1

    bundle = next(
        item for item in dashboard["result_bundles"] if item["relative_path"] == "result_bundles/aira_valid"
    )
    assert bundle["claim_summary"]["total"] == 1
    assert bundle["claims"][0]["operator_status"] == "citable"
    assert bundle["next_recommended_action"] == "ready_for_release"
    assert bundle["domain_run_status"]["status"] == "reproduced"

    domain_runs = dashboard["domain_runs"]
    assert domain_runs["schema_version"] == "ara.domain_run_status.v1"
    assert {
        (run["lab_id"], run["kind"])
        for run in domain_runs["runs"]
        if run["source_type"] == "result_bundle"
    } >= {
        ("amra", "proof"),
        ("abra", "evidence_replay"),
        ("aira", "experiment_benchmark"),
    }

    release = dashboard["release_bundles"][0]
    assert release["status"] == "completed"
    assert release["reproduction_status_label"] == "pass"
    assert release["project_completion_allowed"] is True

    actions = {action["action"] for action in dashboard["operator"]["next_actions"]}
    assert {"run_domain_smoke", "export_sidecar", "build_release_bundle"} <= actions

    markdown = render_unified_dashboard_markdown(dashboard)
    assert "# ARA Unified Operator Dashboard" in markdown
    assert "## Domain Run Status" in markdown
    assert "AMRA proof status" in markdown
    assert "ABRA evidence/replay status" in markdown
    assert "AIRA experiment/benchmark status" in markdown
    assert "result_bundles/aira_valid" in markdown
    assert "aira-c1" in markdown
    assert "Copies large artifacts: `false`" in markdown


def test_unified_dashboard_cli_writes_markdown_and_prints_json(tmp_path, capsys):
    projects_dir = tmp_path / "projects"
    _write_legacy_project(projects_dir / "demo-blockchain-project", domain="blockchain_security")
    shutil.copytree(RESULT_FIXTURE, tmp_path / "result_bundles" / "aira_valid")
    out = tmp_path / "dashboard.md"

    exit_code = cli.main(
        [
            "dashboard",
            "build",
            "--root",
            str(tmp_path),
            "--projects-dir",
            str(projects_dir),
            "--json",
            "--out",
            str(out),
        ]
    )
    payload = json.loads(capsys.readouterr().out)

    assert exit_code == 0
    assert payload["schema_version"] == "ara.unified_dashboard.v1"
    assert payload["markdown_output_file"] == str(out.resolve())
    assert payload["summary"]["legacy_project_count"] == 1
    assert payload["summary"]["claim_count"] == 1
    assert out.read_text(encoding="utf-8").startswith("# ARA Unified Operator Dashboard")
