import json
from pathlib import Path

from ara import cli
from ara.private_manuscript_handoff import build_private_manuscript_handoff


def test_private_manuscript_handoff_writes_pointer_only_bundle(tmp_path):
    result = build_private_manuscript_handoff(
        "tests/fixtures/bundles/abra_valid",
        project="abra-fixture",
        output_dir=tmp_path,
        topic="fixture replay",
        venue_id="top_security_conference",
        private_workspace="../ara-manuscript-private/workspaces/abra-fixture",
    )
    payload = result.to_dict()

    assert payload["schema_version"] == "ara.private_manuscript_handoff.v1"
    assert payload["formal_manuscript_generated"] is False
    assert payload["export_policy"] == "pointer_only_by_default"
    pointer = payload["manuscript_pointer"]
    assert pointer["schema"] == "ara.private_manuscript_pointer.v1"
    assert pointer["private_workspace"] == "../ara-manuscript-private/workspaces/abra-fixture"
    assert pointer["manifest_path"].endswith("manuscript_manifest.json")
    assert pointer["paper_pdf_sha256"] is None
    assert pointer["paper_tex_sha256"] is None
    assert (tmp_path / "handoff_manifest.json").exists()
    assert (tmp_path / "claim_evidence_scores.json").exists()
    assert not (tmp_path / "main.tex").exists()
    assert not (tmp_path / "main.pdf").exists()


def test_private_handoff_manifest_lists_contract_members(tmp_path):
    result = build_private_manuscript_handoff(
        "tests/fixtures/bundles/aira_valid",
        project="aira-fixture",
        output_dir=tmp_path,
        topic="fixture benchmark reproducibility",
        venue_id="top_ml_conference",
    )
    manifest = json.loads((tmp_path / "handoff_manifest.json").read_text(encoding="utf-8"))

    assert manifest["bundle_type"] == "ara_private_manuscript_handoff"
    assert manifest["target_private_plugin"] == "ara-manuscript-private"
    assert manifest["members"]["manuscript_manifest_pointer"] == "manuscript_manifest_pointer.json"
    assert manifest["members"]["release_gate_requirements"] == "release_gate_requirements.json"
    assert manifest["formal_manuscript_generated"] is False
    assert result.manuscript_pointer["status"] == "blocked_by_evidence_scoring"


def test_private_handoff_release_requirements_are_pointer_safe(tmp_path):
    build_private_manuscript_handoff(
        "tests/fixtures/bundles/amra_valid",
        project="amra-fixture",
        output_dir=tmp_path,
        topic="fixture theorem",
        venue_id="top_math_journal",
    )

    release_requirements = json.loads((tmp_path / "release_gate_requirements.json").read_text(encoding="utf-8"))
    assert "explicit_release_export_command" in release_requirements["required_before_public_release"]
    assert release_requirements["public_ara_formal_manuscript_generated"] is False
    for path in tmp_path.rglob("*"):
        assert path.name not in {"main.tex", "main.pdf", "paper.tex", "paper.pdf"}


def test_cli_top_venue_private_handoff(tmp_path, capsys):
    exit_code = cli.main(
        [
            "top-venue",
            "private-handoff",
            "tests/fixtures/bundles/aira_valid",
            "--project",
            "cli-fixture",
            "--topic",
            "fixture benchmark reproducibility",
            "--venue",
            "top_ml_conference",
            "--out",
            str(tmp_path),
            "--json",
        ]
    )

    assert exit_code == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == "ara.private_manuscript_handoff.v1"
    assert payload["manuscript_pointer"]["project"] == "cli-fixture"
    assert Path(payload["output_files"]["manuscript_manifest_pointer.json"]).exists()
