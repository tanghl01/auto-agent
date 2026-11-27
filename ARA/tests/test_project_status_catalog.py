import json
import shutil
from pathlib import Path

from ara import cli
from ara.catalog import build_project_status_catalog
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


def test_project_status_catalog_indexes_paths_and_statuses(tmp_path):
    projects_dir = tmp_path / "projects"
    _write_legacy_project(projects_dir / "demo-ai-project")
    shutil.copytree(RESULT_FIXTURE, tmp_path / "result_bundles" / "aira_valid")
    shutil.copytree(ABRA_FIXTURE, tmp_path / "result_bundles" / "abra_valid")
    shutil.copytree(AMRA_FIXTURE, tmp_path / "result_bundles" / "amra_valid")
    shutil.copytree(RELEASE_FIXTURE, tmp_path / "releases" / "demo_release")

    catalog = build_project_status_catalog(
        root=tmp_path,
        projects_dir=projects_dir,
        cfg={"pipeline": {"bundle_backed": {"enabled": True}}},
        lab_registry=_registry_with_ready_labs(tmp_path),
        generated_at="2026-05-18T00:00:00Z",
    )

    assert catalog["schema_version"] == "ara.project_status_catalog.v1"
    assert catalog["summary"]["legacy_project_count"] == 1
    assert catalog["summary"]["valid_result_bundle_count"] == 4
    assert catalog["summary"]["release_bundles_by_status"]["completed"] == 1
    assert catalog["lab_onboarding_state"]["summary"] == {"ready": 3, "missing": 0, "blocked": 0}
    assert catalog["smoke_state"]["status"] == "not_run"
    assert catalog["pipeline_readiness"]["bundle_backed_pipeline_enabled"] is True
    assert catalog["pipeline_readiness"]["status"] == "completed_release_available"
    assert catalog["projects"][0]["next_recommended_action"] == "export_sidecar"

    result_bundle = next(
        bundle for bundle in catalog["known_result_bundles"] if bundle["relative_path"] == "result_bundles/aira_valid"
    )
    assert result_bundle["status"] == "valid"
    assert result_bundle["bundle_type"] == "aira_result_bundle"
    assert "claims.json" in result_bundle["required_files"]
    assert "claims" in {check["id"] for check in result_bundle["checks"]}
    assert "metadata" not in result_bundle
    assert result_bundle["domain_run_status"]["kind"] == "experiment_benchmark"
    assert result_bundle["domain_run_status"]["status"] == "reproduced"

    domain_status = catalog["domain_run_status"]
    assert domain_status["schema_version"] == "ara.domain_run_status.v1"
    assert domain_status["summary"]["by_lab"]["amra"]["latest_status"] == "lean_verified"
    assert domain_status["summary"]["by_lab"]["abra"]["latest_status"] == "replayed"
    assert domain_status["summary"]["by_lab"]["aira"]["latest_health"] == "pass"
    assert {
        (run["lab_id"], run["kind"])
        for run in domain_status["runs"]
        if run["source_type"] == "result_bundle"
    } >= {
        ("amra", "proof"),
        ("abra", "evidence_replay"),
        ("aira", "experiment_benchmark"),
    }

    release_bundle = catalog["release_bundles"][0]
    assert release_bundle["status"] == "completed"
    assert release_bundle["member_paths"]["paper"].endswith("paper/paper.tex")
    assert release_bundle["reproduction_status"]["status"] == "pass"


def test_project_status_catalog_cli_writes_json_file(tmp_path, capsys):
    projects_dir = tmp_path / "projects"
    _write_legacy_project(projects_dir / "demo-blockchain-project", domain="blockchain_security")
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        f"""\
output:
  projects_dir: {projects_dir}
labs:
  abra:
    path_candidates:
      - missing-abra
  amra:
    path_candidates:
      - missing-amra
  aira:
    path_candidates:
      - missing-aira
""",
        encoding="utf-8",
    )
    out = tmp_path / "catalog.json"

    exit_code = cli.main(
        [
            "catalog",
            "--config",
            str(config_path),
            "build",
            "--root",
            str(tmp_path),
            "--json",
            "--out",
            str(out),
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    file_payload = json.loads(out.read_text(encoding="utf-8"))

    assert exit_code == 0
    assert payload["output_file"] == str(out.resolve())
    assert file_payload["output_file"] == str(out.resolve())
    assert payload["legacy_projects"][0]["canonical_lab_id"] == "abra"
    assert payload["legacy_projects"][0]["next_recommended_action"] == "export_sidecar"
    assert payload["pipeline_readiness"]["status"] == "needs_domain_lab"
