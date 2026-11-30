import json
import shutil
import sys
from pathlib import Path

from ara.agents.drafting import DraftingAgent
from ara.orchestrator import Orchestrator, validate_pipeline_request
from ara.shared_fs import ProjectFS


ROOT = Path(__file__).parent
AIRA_VALID = ROOT / "fixtures" / "bundles" / "aira_valid"
IDEA = ROOT / "fixtures" / "ideas" / "defi_replay_reproducibility_boundary_audits.md"
TEST_REFERENCE_VALIDATION = {
    "enabled": True,
    "live_lookup": False,
    "require_live_verification": False,
    "backends": ["curated"],
}


class DummyLLM:
    def chat(self, *args, **kwargs):
        return "ok"


class DummyStageAgent:
    def __init__(self, result):
        self.result = result

    def run(self, **kwargs):
        return dict(self.result)


class DummyResumeOnlyExperimentAgent(DummyStageAgent):
    def requires_stage_slot(self):
        return False


def test_orchestrator_writes_pipeline_status(tmp_path):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "execution": {"python_path": "/usr/bin/python3"},
        "llm": {"backend": "codex-cli", "codex_cli": {}},
        "reference_validation": TEST_REFERENCE_VALIDATION,
    }
    orch = Orchestrator(cfg, "demo-project")
    orch.project.write_text("writing/paper/main.tex", "example manuscript")
    orch.agents = {
        "ideation": DummyStageAgent({"status": "completed"}),
        "planning": DummyStageAgent({"status": "completed"}),
        "experiment": DummyStageAgent({"status": "completed"}),
        "analysis_report": DummyStageAgent({"status": "completed"}),
        "writing": DummyStageAgent({"status": "completed", "tex_path": "writing/paper/main.tex"}),
        "revision": DummyStageAgent({"status": "completed"}),
        "submission": DummyStageAgent({"status": "completed"}),
    }

    result = orch.run("demo topic", start_from="writing", stop_after="writing")

    assert result["writing"]["status"] == "completed"
    status_path = tmp_path / "demo-project" / "pipeline_status.json"
    status = json.loads(status_path.read_text(encoding="utf-8"))
    assert status["state"] == "completed"
    assert status["current_stage"] == "writing"
    assert status["stages"]["writing"]["state"] == "completed"
    assert status["expected_execution_python"] == (shutil.which("/usr/bin/python3") or sys.executable)
    assert status["python_executable"]
    assert status["run_id"].startswith("run_")
    assert status["topic"] == "demo topic"

    events = [
        json.loads(line)
        for line in (tmp_path / "demo-project" / "pipeline_events.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert events[0]["event"] == "pipeline_started"
    assert any(event["event"] == "stage_started" and event["stage"] == "writing" for event in events)
    assert events[-1]["event"] == "pipeline_finished"


def test_orchestrator_skips_stage_slot_for_resume_only_experiment(tmp_path, monkeypatch):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "execution": {"python_path": "/usr/bin/python3"},
        "llm": {"backend": "codex-cli", "codex_cli": {}},
        "reference_validation": TEST_REFERENCE_VALIDATION,
    }
    orch = Orchestrator(cfg, "demo-project")
    orch.agents = {
        "ideation": DummyStageAgent({"status": "completed"}),
        "planning": DummyStageAgent({"status": "completed"}),
        "experiment": DummyResumeOnlyExperimentAgent({"status": "completed", "reused_tasks": ["task_01"]}),
        "analysis_report": DummyStageAgent({"status": "completed"}),
        "drafting": DummyStageAgent({"status": "completed"}),
    }

    def fail_if_called(*args, **kwargs):
        raise AssertionError("acquire_stage_slot should not be called for a resume-only experiment stage")

    monkeypatch.setattr("ara.orchestrator.acquire_stage_slot", fail_if_called)

    result = orch.run("", start_from="experiment", stop_after="experiment")

    assert result["experiment"]["status"] == "completed"
    assert result["experiment"]["reused_tasks"] == ["task_01"]
    pipeline_results = json.loads((tmp_path / "demo-project" / "pipeline_results.json").read_text(encoding="utf-8"))
    assert pipeline_results["experiment"]["status"] == "completed"


def test_validate_pipeline_request_rejects_missing_resume_project(tmp_path):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "execution": {"python_path": "/usr/bin/python3"},
        "llm": {"backend": "codex-cli", "codex_cli": {}},
    }

    try:
        validate_pipeline_request(cfg, "demo topic", "missing-project", start_from="planning")
    except FileNotFoundError as exc:
        assert "missing-project" in str(exc)
        assert "planning" in str(exc)
    else:
        raise AssertionError("expected FileNotFoundError for missing resume project")


def test_orchestrator_runs_analysis_report_before_writing(tmp_path):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "execution": {"python_path": "/usr/bin/python3"},
        "llm": {"backend": "codex-cli", "codex_cli": {}},
    }
    orch = Orchestrator(cfg, "demo-analysis-report")
    calls = []

    class RecordingStageAgent(DummyStageAgent):
        def __init__(self, stage):
            super().__init__({"status": "completed", "stage": stage})
            self.stage = stage

        def run(self, **kwargs):
            calls.append(self.stage)
            return super().run(**kwargs)

    orch.agents = {
        "ideation": RecordingStageAgent("ideation"),
        "planning": RecordingStageAgent("planning"),
        "experiment": RecordingStageAgent("experiment"),
        "analysis_report": RecordingStageAgent("analysis_report"),
        "writing": RecordingStageAgent("writing"),
        "revision": RecordingStageAgent("revision"),
        "submission": RecordingStageAgent("submission"),
    }

    result = orch.run("demo topic", start_from="experiment", stop_after="writing")

    assert calls == ["experiment", "analysis_report", "writing"]
    assert result["writing"]["status"] == "completed"


def test_drafting_agent_generates_human_decision_scaffold(tmp_path, monkeypatch):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "drafting": {},
    }
    project = ProjectFS(str(tmp_path), "demo-drafting")
    project.write_text("idea/proposal.md", "proposal")
    project.write_json("exp/results_summary.json", {"tasks": {"task_01": {"status": "success"}}})
    project.write_json("exp/execution_report.json", {"completed_tasks": ["task_01"]})
    project.write_json("exp/task_plan.json", {"project_title": "Demo Study"})
    agent = DraftingAgent(DummyLLM(), project, cfg)
    monkeypatch.setattr(agent, "_collect_task_details", lambda **kwargs: "task details")
    monkeypatch.setattr(agent, "_collect_experiment_artifacts", lambda: [])
    monkeypatch.setattr(
        agent,
        "_draft_chat",
        lambda prompt: "# Draft\n\nAUTHOR DECISION: choose claim.\nTODO: verify numbers.\nOPTION A: table.",
    )

    result = agent.run()

    assert result["status"] == "completed"
    scaffold = project.read_text("drafts/manuscript_scaffold.md")
    assert "AUTHOR DECISION" in scaffold
    assert "TODO" in scaffold
    assert "OPTION" in scaffold
    metadata = project.read_json("drafts/draft_metadata.json")
    assert metadata["final_manuscript"] is False
    assert metadata["human_author_required"] is True


def test_bundle_backed_dry_run_emits_claim_backed_draft_artifacts(tmp_path):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "execution": {"python_path": "/usr/bin/python3"},
        "llm": {"backend": "codex-cli", "codex_cli": {}},
        "reference_validation": TEST_REFERENCE_VALIDATION,
    }
    orch = Orchestrator(cfg, "bundle-draft-demo")

    payload = orch.run_bundle_backed_dry_run(
        topic="",
        enabled=True,
        idea_path=IDEA,
        result_bundle=AIRA_VALID,
    )

    draft_artifacts = payload["stages"]["claim_backed_drafting"]["data"]["draft_artifacts"]
    assert payload["state"] == "pending"
    assert draft_artifacts["relative_output_dir"] == "drafts/claim_backed"
    assert draft_artifacts["final_manuscript"] is False
    assert Path(draft_artifacts["entrypoint"]).exists()

    project_root = tmp_path / "bundle-draft-demo"
    scaffold = (project_root / "drafts" / "claim_backed" / "manuscript_scaffold.md").read_text(encoding="utf-8")
    assert "public draft-only first manuscript" in scaffold
    assert "aira-c1" in scaffold

    status = json.loads((project_root / "pipeline_status.json").read_text(encoding="utf-8"))
    status_artifacts = status["stages"]["claim_backed_drafting"]["data"]["draft_artifacts"]
    assert status_artifacts["entrypoint"] == draft_artifacts["entrypoint"]
    results = json.loads((project_root / "pipeline_results.json").read_text(encoding="utf-8"))
    assert results["contract"]["draft_artifacts"]["entrypoint"] == draft_artifacts["entrypoint"]
