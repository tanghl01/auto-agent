import json

from ara import cli


class DummyOrchestrator:
    STAGES = ["ideation", "planning", "experiment", "analysis_report", "writing", "revision", "submission"]

    def __init__(self, cfg, project_name, *, config_path=None):
        self.cfg = cfg
        self.project_name = project_name
        self.config_path = config_path

    def run(self, topic, start_from="ideation", stop_after=None):
        return {
            start_from: {
                "status": "completed",
                "topic": topic,
                "stop_after": stop_after,
            }
        }


def test_cli_main_emits_json_summary(monkeypatch, capsys):
    cfg = {
        "output": {"projects_dir": "/tmp/ara-projects"},
        "execution": {"python_path": "/usr/bin/python3"},
        "llm": {"backend": "codex-cli", "codex_cli": {}},
    }
    monkeypatch.setattr(cli, "load_config", lambda config_path=None: cfg)
    monkeypatch.setattr(cli, "validate_pipeline_request", lambda *args, **kwargs: "demo-project")
    monkeypatch.setattr(cli, "Orchestrator", DummyOrchestrator)

    exit_code = cli.main(["--topic", "demo topic", "--json"])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["project_name"] == "demo-project"
    assert payload["project_root"] == "/tmp/ara-projects/demo-project"
    assert payload["state"] == "completed"


def test_cli_applies_domain_and_external_repo_overrides(monkeypatch):
    cfg = {
        "output": {"projects_dir": "/tmp/ara-projects"},
        "execution": {"python_path": "/usr/bin/python3"},
        "llm": {"backend": "codex-cli", "codex_cli": {}},
    }
    captured = {}
    monkeypatch.setattr(cli, "load_config", lambda config_path=None: cfg)
    monkeypatch.setattr(cli, "validate_pipeline_request", lambda *args, **kwargs: "demo-project")

    class CapturingOrchestrator(DummyOrchestrator):
        def __init__(self, cfg, project_name, *, config_path=None):
            captured["cfg"] = cfg
            super().__init__(cfg, project_name, config_path=config_path)

    monkeypatch.setattr(cli, "Orchestrator", CapturingOrchestrator)

    exit_code = cli.main(
        [
            "--topic",
            "defi replay benchmark",
            "--domain",
            "blockchain_security",
            "--external-repo",
            "abra=/tmp/security",
        ]
    )

    assert exit_code == 0
    assert captured["cfg"]["research_domain"] == "blockchain_security"
    assert captured["cfg"]["external_repositories"]["abra"]["path"] == "/tmp/security"


def test_cli_isolates_operator_projects_and_requires_docker(tmp_path, monkeypatch, capsys):
    cfg = {"output": {"projects_dir": "projects"}, "execution": {"backend": "trusted_host"}}
    monkeypatch.setattr(cli, "load_config", lambda config_path=None: cfg)
    monkeypatch.setattr(cli, "validate_pipeline_request", lambda *args, **kwargs: "demo")
    monkeypatch.setattr(cli, "Orchestrator", DummyOrchestrator)
    args = ["--topic", "demo", "--output-dir", str(tmp_path), "--require-docker", "--json"]

    assert cli.main(args) == 1
    assert "requires execution.backend: docker" in json.loads(capsys.readouterr().out)["error"]
    cfg["execution"]["backend"] = "docker"
    assert cli.main(args) == 0
    assert json.loads(capsys.readouterr().out)["project_root"] == (tmp_path / "demo").as_posix()


def test_cli_reports_partial_when_requested_report_is_skipped(tmp_path):
    cfg = {"output": {"projects_dir": str(tmp_path)}}
    results = {"planning": {"status": "completed"}, "analysis_report": {"status": "skipped"}}
    assert cli._build_summary(cfg, "demo", "topic", results, "ideation", "analysis_report")["state"] == "partial"


def test_cli_rejects_conflicting_topic_inputs():
    try:
        cli.main(["topic-a", "--topic", "topic-b"])
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("expected argparse failure for conflicting topic inputs")


def test_cli_literature_scout_emits_machine_readable_payload(tmp_path, capsys):
    memory_path = tmp_path / "literature_memory.json"
    exit_code = cli.main(
        [
            "literature",
            "scout",
            "--topic",
            "DeFi replay reproducibility",
            "--memory",
            str(memory_path),
            "--json",
        ]
    )

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == "ara.literature_scout.v1"
    assert payload["paper_count"] >= 3
    assert payload["prior_art"]
    assert payload["idea_seed_bank"]["seeds"]
    assert payload["literature_memory"]["persisted"] is True
    assert memory_path.exists()


def test_cli_literature_scout_writes_artifacts(tmp_path, capsys):
    memory_path = tmp_path / "literature_memory.json"
    exit_code = cli.main(
        [
            "literature",
            "scout",
            "--topic",
            "DeFi replay reproducibility",
            "--memory",
            str(memory_path),
            "--out",
            str(tmp_path),
            "--json",
        ]
    )

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["output_files"]["literature_review.md"] == str(tmp_path / "literature_review.md")
    assert (tmp_path / "paper_claims.jsonl").read_text(encoding="utf-8").strip()
    assert json.loads((tmp_path / "literature_memory.json").read_text(encoding="utf-8"))["paper_count"] >= 3


def test_cli_ideas_evaluate_accepts_example(capsys):
    exit_code = cli.main([
        "ideas",
        "evaluate",
        "tests/fixtures/ideas/defi_replay_reproducibility_boundary_audits.md",
        "--json",
    ])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == "ara.novelty_assessment.v1"
    assert payload["decision"] == "accept"
    assert payload["study_plan_ready"] is True


def test_cli_ideas_evaluate_writes_novelty_assessment(tmp_path, capsys):
    exit_code = cli.main([
        "ideas",
        "evaluate",
        "tests/fixtures/ideas/defi_replay_reproducibility_boundary_audits.md",
        "--out",
        str(tmp_path),
        "--json",
    ])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    output_path = tmp_path / "novelty_assessment.json"
    assert payload["output_file"] == str(output_path)
    assert json.loads(output_path.read_text(encoding="utf-8"))["study_plan_ready"] is True


def test_cli_reproduce_validate_fixture(capsys):
    exit_code = cli.main(["reproduce", "validate", "tests/fixtures/reproduction_bundle", "--json"])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == "ara.reproduction_bundle.validation.v1"
    assert payload["valid"] is True
    assert payload["metadata"]["gate_ready"] is True


def test_cli_reproduce_run_fixture_writes_gate_outputs(tmp_path, capsys):
    exit_code = cli.main(
        ["reproduce", "run", "tests/fixtures/reproduction_bundle", "--out", str(tmp_path), "--json"]
    )

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == "ara.independent_reproduction_status.v1"
    assert payload["status"] == "pass"
    assert payload["project_completion_allowed"] is True
    assert payload["report_path"] == str(tmp_path / "independent_reproduction_report.md")
    assert json.loads((tmp_path / "reproduction_status.json").read_text(encoding="utf-8"))["status"] == "pass"


def test_cli_release_validate_fixture(capsys):
    exit_code = cli.main(["release", "validate", "tests/fixtures/release_bundle", "--json"])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == "ara.release_bundle.validation.v1"
    assert payload["valid"] is True
    assert payload["metadata"]["reproduction_status"]["project_completion_allowed"] is True


def test_cli_release_build_writes_valid_release(tmp_path, capsys):
    out = tmp_path / "release_bundle"

    exit_code = cli.main(
        [
            "release",
            "build",
            "--paper",
            "tests/fixtures/reproduction_bundle/paper.tex",
            "--result-bundle",
            "tests/fixtures/bundles/aira_valid",
            "--reproduction-bundle",
            "tests/fixtures/reproduction_bundle",
            "--out",
            str(out),
            "--json",
        ]
    )

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == "ara.release_bundle.build.v1"
    assert payload["valid"] is True
    assert payload["release_validation"]["valid"] is True
    assert (out / "release_manifest.json").exists()


def test_cli_drafting_context_valid_bundle(capsys):
    exit_code = cli.main(["drafting", "context", "tests/fixtures/bundles/aira_valid", "--json"])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == "ara.claim_backed_drafting_context.v1"
    assert payload["valid"] is True
    assert payload["allowed_claims"][0]["claim_id"] == "aira-c1"
    assert payload["citation_map"]["aira-c1"][0]["path"] == "artifacts/reproduction_status.json"


def test_cli_drafting_context_reports_blocked_claims(capsys):
    exit_code = cli.main(["drafting", "context", "tests/fixtures/bundles/aira_invalid_unreproduced", "--json"])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["valid"] is False
    assert payload["allowed_claims"] == []
    assert payload["blocked_claims"][0]["claim_id"] == "aira-bad-c1"


def test_cli_top_venue_profiles_emits_catalog(capsys):
    exit_code = cli.main(["top-venue", "profiles", "--validate", "--json"])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == "ara.top_venue.profile_catalog.v1"
    assert payload["validation"]["valid"] is True
    assert any(domain["domain_id"] == "ai_ml" for domain in payload["domains"])
    assert any(venue["venue_id"] == "generic_top_tier" for venue in payload["venues"])


def test_cli_top_venue_export_writes_selected_profiles(tmp_path, capsys):
    exit_code = cli.main(
        [
            "top-venue",
            "export",
            "--domain",
            "ai_ml",
            "--venue",
            "top_ml_conference",
            "--out",
            str(tmp_path),
            "--json",
        ]
    )

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == "ara.top_venue.profile_export.v1"
    assert payload["output_files"]["venue_profile.json"] == str(tmp_path / "venue_profile.json")
    assert json.loads((tmp_path / "venue_profile.json").read_text(encoding="utf-8"))["venue_id"] == "top_ml_conference"
