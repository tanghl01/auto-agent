import json

from ara import cli
from ara.agents.contribution_model import ContributionModelAgent
from ara.contribution_model import build_contribution_model, write_contribution_model_artifacts
from ara.shared_fs import ProjectFS


def test_contribution_model_aligns_valid_bundle_to_top_ml_venue():
    result = build_contribution_model(
        "tests/fixtures/bundles/aira_valid",
        topic="fixture benchmark reproducibility",
        venue_id="top_ml_conference",
    )
    payload = result.to_dict()

    assert payload["schema_version"] == "ara.contribution_model.v1"
    assert payload["formal_manuscript_generated"] is False
    assert payload["private_manuscript_imports"] is False
    assert payload["domain_profile"]["domain_id"] == "ai_ml"
    assert payload["venue_profile"]["venue_id"] == "top_ml_conference"
    assert payload["contribution_alignment"][0]["claim_id"] == "aira-c1"
    assert payload["contribution_alignment"][0]["contribution_type"] == "empirical"
    assert "local_bundle:artifacts/metrics_table.csv" in payload["contribution_alignment"][0]["current_evidence"]
    assert payload["evidence_gaps"]
    assert payload["desk_reject_risk_report"]["schema_version"] == "ara.desk_reject_risk_report.v1"
    assert any(item["item_id"] == "reproducibility_or_data_availability_statement" for item in payload["required_submission_items"])


def test_contribution_model_reports_invalid_bundle_as_blocking_risk():
    result = build_contribution_model(
        "tests/fixtures/bundles/aira_invalid_unreproduced",
        topic="unreproduced benchmark fixture",
        venue_id="top_ml_conference",
    )
    payload = result.to_dict()

    assert payload["contribution_alignment"] == []
    assert any(risk["risk_id"] == "validated_bundle_unavailable" for risk in payload["venue_mismatch_risks"])
    assert payload["desk_reject_risk_report"]["signals"]["venue_mismatch_risk_ids"] == ["validated_bundle_unavailable"]
    assert payload["formal_manuscript_generated"] is False


def test_contribution_model_detects_venue_field_mismatch():
    result = build_contribution_model(
        "tests/fixtures/bundles/abra_valid",
        topic="blockchain fork replay fixture",
        venue_id="top_ml_conference",
    )
    payload = result.to_dict()

    assert payload["domain_profile"]["domain_id"] == "blockchain_security"
    assert any(risk["risk_id"] == "venue_field_mismatch" for risk in payload["venue_mismatch_risks"])


def test_contribution_model_writes_public_handoff_artifacts(tmp_path):
    result = build_contribution_model(
        "tests/fixtures/bundles/abra_valid",
        topic="blockchain fork replay fixture",
        venue_id="top_security_conference",
    )
    written = write_contribution_model_artifacts(result, tmp_path)

    assert set(written.output_files) == {
        "contribution_model.json",
        "contribution_alignment.md",
        "evidence_gaps.md",
        "venue_mismatch_risks.md",
        "desk_reject_risk_report.json",
        "required_submission_items.md",
    }
    assert "Formal manuscript generated in public ARA: `false`" in (tmp_path / "contribution_alignment.md").read_text(encoding="utf-8")
    risk_payload = json.loads((tmp_path / "desk_reject_risk_report.json").read_text(encoding="utf-8"))
    assert risk_payload["formal_manuscript_generated"] is False


def test_cli_top_venue_contribution_model_writes_artifacts(tmp_path, capsys):
    exit_code = cli.main(
        [
            "top-venue",
            "contribution-model",
            "tests/fixtures/bundles/aira_valid",
            "--topic",
            "fixture benchmark reproducibility",
            "--venue",
            "top_ml_conference",
            "--out",
            str(tmp_path),
            "--json",
        ]
    )

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == "ara.contribution_model.v1"
    assert payload["output_files"]["contribution_alignment.md"] == str(tmp_path / "contribution_alignment.md")
    assert (tmp_path / "required_submission_items.md").exists()


def test_contribution_model_agent_writes_project_outputs(tmp_path):
    project = ProjectFS(str(tmp_path), "project")
    agent = ContributionModelAgent(
        None,
        project,
        {
            "topic": "fixture benchmark reproducibility",
            "venue_id": "top_ml_conference",
        },
    )

    status = agent.run(result_bundle="tests/fixtures/bundles/aira_valid")

    assert status["status"] == "completed"
    assert status["formal_manuscript_generated"] is False
    assert (project.root / "top_venue/contribution_model/contribution_model.json").exists()
    assert project.read_json("top_venue/contribution_model/status.json")["state"] == "completed"
