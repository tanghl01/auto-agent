import json
from pathlib import Path

from ara import cli
from ara.labs.legacy_projects import (
    infer_legacy_domain,
    inspect_legacy_project,
    legacy_project_summary,
    list_legacy_projects,
)


def _write_legacy_project(path: Path, *, domain: str = "ai_ml", final_paper: bool = True) -> None:
    (path / "idea").mkdir(parents=True)
    (path / "exp").mkdir()
    (path / "analysis_reports" / "report_20260518_000000").mkdir(parents=True)
    (path / "writing" / "paper").mkdir(parents=True)
    (path / "idea" / "proposal.md").write_text("# Demo proposal\n", encoding="utf-8")
    (path / "idea" / "metadata.json").write_text(json.dumps({"research_domain": domain}), encoding="utf-8")
    (path / "exp" / "results_summary.json").write_text(json.dumps({"ok": True}), encoding="utf-8")
    (path / "exp" / "execution_report.json").write_text(json.dumps({"status": "completed"}), encoding="utf-8")
    (path / "analysis_reports" / "index.json").write_text(json.dumps({"reports": []}), encoding="utf-8")
    (path / "analysis_reports" / "report_20260518_000000" / "analysis_report.pdf").write_bytes(b"%PDF-1.4\n")
    (path / "pipeline_results.json").write_text(json.dumps({"state": "completed"}), encoding="utf-8")
    (path / "pipeline_status.json").write_text(json.dumps({"status": "completed"}), encoding="utf-8")
    if final_paper:
        (path / "writing" / "paper" / "main.pdf").write_bytes(b"%PDF-1.4\n")
        (path / "writing" / "paper" / "main.tex").write_text("\\section{Demo}\n", encoding="utf-8")


def test_inspect_legacy_project_preserves_old_artifact_contract(tmp_path):
    project = tmp_path / "blockchain-static-alert-grouping-20260514"
    _write_legacy_project(project, domain="blockchain_security")

    snapshot = inspect_legacy_project(project)
    payload = snapshot.to_dict()

    assert snapshot.compatible
    assert payload["schema_version"] == "ara.legacy_project_catalog.v1"
    assert payload["legacy_domain"] == "blockchain_security"
    assert payload["canonical_lab_id"] == "abra"
    assert payload["compatibility_status"] == "read_only_compatible"
    assert payload["migration_action"] == "preserve_in_place"
    assert payload["metadata"]["is_new_result_bundle"] is False
    assert "writing/paper/main.pdf" in payload["artifact_paths"]["paper_pdf"]


def test_list_legacy_projects_summarizes_domains_and_partial_projects(tmp_path):
    projects_dir = tmp_path / "projects"
    _write_legacy_project(projects_dir / "batch20260506-calibration-size-sensitivity")
    _write_legacy_project(projects_dir / "imo-proof-search-20260518", domain="math", final_paper=False)
    (projects_dir / "not-a-project").mkdir()

    snapshots = list_legacy_projects(projects_dir)
    summary = legacy_project_summary(snapshots)

    assert [snapshot.name for snapshot in snapshots] == [
        "batch20260506-calibration-size-sensitivity",
        "imo-proof-search-20260518",
    ]
    assert summary["project_count"] == 2
    assert summary["by_canonical_lab_id"]["aira"] == 1
    assert summary["by_canonical_lab_id"]["amra"] == 1
    assert summary["with_paper_pdf"] == 1
    assert summary["migration_action"] == "preserve_in_place"


def test_cli_legacy_list_and_inspect_emit_json(tmp_path, capsys):
    projects_dir = tmp_path / "projects"
    project = projects_dir / "blockchain-incident-readiness-20260514"
    _write_legacy_project(project, domain="blockchain_security")

    exit_code = cli.main(["legacy", "--projects-dir", str(projects_dir), "list", "--json"])
    list_payload = json.loads(capsys.readouterr().out)

    assert exit_code == 0
    assert list_payload["summary"]["project_count"] == 1
    assert list_payload["projects"][0]["canonical_lab_id"] == "abra"

    exit_code = cli.main(["legacy", "--projects-dir", str(projects_dir), "inspect", project.name, "--json"])
    inspect_payload = json.loads(capsys.readouterr().out)

    assert exit_code == 0
    assert inspect_payload["name"] == project.name
    assert inspect_payload["metadata"]["source_contract"] == "legacy_ara_project_workspace"


def test_legacy_domain_inference_keeps_llm_projects_in_aira():
    assert infer_legacy_domain(
        "llm-self-consistency-detection",
        [{"topic": "Self-Consistency Probing for LLM Hallucination Detection"}],
    ) == "ai_ml"
