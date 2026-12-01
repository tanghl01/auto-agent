import ast
import json
import sys
from pathlib import Path

from ara.agents.experiment import ExperimentAgent
from ara.shared_fs import ProjectFS
from ara.tools.code_executor import ExecutionResult


class DummyLLM:
    def chat(self, *args, **kwargs):
        return "print('ok')"


def _read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def test_generate_code_prompt_includes_detected_runtime_versions_and_compatibility_guidance(tmp_path, monkeypatch):
    cfg = {
        "execution": {
            "python_path": "/usr/bin/python3",
            "compatibility_probe_packages": ["transformers", "datasets", "accelerate"],
            "package_constraints": {
                "transformers": "transformers==5.3.0",
                "datasets": "datasets==4.6.1",
                "accelerate": "accelerate==1.13.0",
            },
        },
        "resources": {"gpu": {"available": False}},
        "output": {"projects_dir": str(tmp_path)},
    }
    project = ProjectFS(str(tmp_path), "demo-project")
    agent = ExperimentAgent(DummyLLM(), project, cfg)

    monkeypatch.setattr(
        agent.executor,
        "describe_runtime_environment",
        lambda packages, work_dir=None: {
            "python_bin": "/usr/bin/python3",
            "python_version": "3.12.3",
            "packages": {
                "transformers==5.3.0": {
                    "requirement": "transformers==5.3.0",
                    "name": "transformers",
                    "installed": True,
                    "version": "5.3.0",
                    "satisfied": True,
                },
                "datasets==4.6.1": {
                    "requirement": "datasets==4.6.1",
                    "name": "datasets",
                    "installed": True,
                    "version": "4.6.1",
                    "satisfied": True,
                },
                "accelerate==1.13.0": {
                    "requirement": "accelerate==1.13.0",
                    "name": "accelerate",
                    "installed": True,
                    "version": "1.13.0",
                    "satisfied": True,
                },
            },
            "signatures": {
                "transformers.TrainingArguments.__init__": "(self, output_dir=None, eval_strategy='no')"
            },
        },
    )

    captured = {}

    def fake_llm_chat(prompt, **kwargs):
        captured["prompt"] = prompt
        return "print('ok')"

    monkeypatch.setattr(agent, "llm_chat", fake_llm_chat)

    task = {
        "id": "task_03",
        "name": "LoRA experiment",
        "description": "Train a small transformer model using local libraries.",
        "type": "python",
        "inputs": [],
        "outputs": ["results.json"],
        "success_criteria": "Script runs successfully",
        "code_hint": "Use transformers and datasets",
    }

    agent._generate_code(task, work_dir=str(project.exp_dir))

    prompt = captured["prompt"]
    assert "LOCAL RUNTIME ENVIRONMENT" in prompt
    assert "transformers==5.3.0" in prompt
    assert "datasets==4.6.1" in prompt
    assert "accelerate==1.13.0" in prompt
    assert "TrainingArguments.__init__" in prompt
    assert "inspect the locally installed version" in prompt
    assert "Do not use kwargs not supported by the detected local version" in prompt


def test_generate_code_requests_read_only_structured_llm_output(tmp_path, monkeypatch):
    cfg = {
        "execution": {"python_path": "/usr/bin/python3"},
        "resources": {"gpu": {"available": False}},
        "output": {"projects_dir": str(tmp_path)},
    }
    project = ProjectFS(str(tmp_path), "demo-project")
    agent = ExperimentAgent(DummyLLM(), project, cfg)

    monkeypatch.setattr(
        agent.executor,
        "describe_runtime_environment",
        lambda packages, work_dir=None: {
            "python_bin": "/usr/bin/python3",
            "python_version": "3.12.3",
            "packages": {},
            "signatures": {},
        },
    )

    captured = {}

    def fake_llm_chat(prompt, **kwargs):
        captured["kwargs"] = kwargs
        return '{"python_code": "print(\\"ok\\")"}'

    monkeypatch.setattr(agent, "llm_chat", fake_llm_chat)

    task = {
        "id": "task_04",
        "name": "Calibration benchmark",
        "description": "Generate a benchmark runner.",
        "type": "python",
        "inputs": [],
        "outputs": ["results.json"],
        "success_criteria": "Script runs successfully",
        "code_hint": "Use json",
    }

    code = agent._generate_code(task, work_dir=str(project.exp_dir))

    assert captured["kwargs"]["sandbox_override"] == "read-only"
    assert captured["kwargs"]["output_schema"]["type"] == "object"
    assert "python_code" in captured["kwargs"]["output_schema"]["properties"]
    ast.parse(code)


def test_generate_code_strips_validation_summary_text_from_structured_output(tmp_path, monkeypatch):
    cfg = {
        "execution": {"python_path": "/usr/bin/python3"},
        "resources": {"gpu": {"available": False}},
        "output": {"projects_dir": str(tmp_path)},
    }
    project = ProjectFS(str(tmp_path), "demo-project")
    agent = ExperimentAgent(DummyLLM(), project, cfg)

    monkeypatch.setattr(
        agent.executor,
        "describe_runtime_environment",
        lambda packages, work_dir=None: {
            "python_bin": "/usr/bin/python3",
            "python_version": "3.12.3",
            "packages": {},
            "signatures": {},
        },
    )
    monkeypatch.setattr(
        agent,
        "llm_chat",
        lambda prompt, **kwargs: (
            '{"python_code": "I verified it parses and ran it end-to-end in the workspace.\\n'
            'import json\\n'
            'print(\\"ok\\")\\n"}'
        ),
    )

    task = {
        "id": "task_04",
        "name": "Calibration benchmark",
        "description": "Generate a benchmark runner.",
        "type": "python",
        "inputs": [],
        "outputs": ["results.json"],
        "success_criteria": "Script runs successfully",
        "code_hint": "Use json",
    }

    code = agent._generate_code(task, work_dir=str(project.exp_dir))

    assert "I verified it parses" not in code
    ast.parse(code)


def test_generate_code_requests_workspace_file_generation_for_codex(tmp_path, monkeypatch):
    cfg = {
        "execution": {"python_path": "/usr/bin/python3"},
        "resources": {"gpu": {"available": False}},
        "output": {"projects_dir": str(tmp_path)},
    }
    llm = DummyLLM()
    llm.backend = "codex-cli"
    project = ProjectFS(str(tmp_path), "demo-project")
    agent = ExperimentAgent(llm, project, cfg)

    monkeypatch.setattr(
        agent.executor,
        "describe_runtime_environment",
        lambda packages, work_dir=None: {
            "python_bin": "/usr/bin/python3",
            "python_version": "3.12.3",
            "packages": {},
            "signatures": {},
        },
    )

    captured = {}

    def fake_llm_chat(prompt, **kwargs):
        captured["kwargs"] = kwargs
        return "print('ok')"

    monkeypatch.setattr(agent, "llm_chat", fake_llm_chat)

    task = {
        "id": "task_06",
        "name": "Cross-dataset stats",
        "description": "Generate a statistics script.",
        "type": "python",
        "inputs": [],
        "outputs": ["results.json"],
        "success_criteria": "Script runs successfully",
        "code_hint": "Use json",
    }

    code = agent._generate_code(task, work_dir=str(project.exp_dir))

    assert captured["kwargs"]["sandbox_override"] == "workspace-write"
    assert captured["kwargs"]["workdir_override"] == str(project.exp_dir)
    assert captured["kwargs"]["output_file_path"] == "run.py"
    ast.parse(code)


def test_generate_code_keeps_future_imports_before_print_guard(tmp_path, monkeypatch):
    cfg = {
        "execution": {"python_path": "/usr/bin/python3"},
        "resources": {"gpu": {"available": False}},
        "output": {"projects_dir": str(tmp_path)},
    }
    project = ProjectFS(str(tmp_path), "demo-project")
    agent = ExperimentAgent(DummyLLM(), project, cfg)

    monkeypatch.setattr(
        agent.executor,
        "describe_runtime_environment",
        lambda packages, work_dir=None: {
            "python_bin": "/usr/bin/python3",
            "python_version": "3.12.3",
            "packages": {},
            "signatures": {},
        },
    )
    monkeypatch.setattr(
        agent,
        "llm_chat",
        lambda prompt, **kwargs: (
            '{"python_code": "from __future__ import annotations\\n\\n'
            'import json\\n'
            'print(\\"ok\\")\\n"}'
        ),
    )

    task = {
        "id": "task_future",
        "name": "Future import benchmark",
        "description": "Generate a script that uses future annotations.",
        "type": "python",
        "inputs": [],
        "outputs": ["results.json"],
        "success_criteria": "Script runs successfully",
        "code_hint": "Use future annotations",
    }

    code = agent._generate_code(task, work_dir=str(project.exp_dir))

    non_empty_lines = [line for line in code.splitlines() if line.strip()]
    assert non_empty_lines[0] == "from __future__ import annotations"
    assert "__ara_orig_print = print" in code
    ast.parse(code)


def test_experiment_agent_persists_explicit_and_fallback_research_seeds(tmp_path):
    cfg = {
        "execution": {"python_path": "/usr/bin/python3"},
        "resources": {"gpu": {"available": False}},
        "output": {"projects_dir": str(tmp_path)},
    }
    project = ProjectFS(str(tmp_path), "demo-project")
    agent = ExperimentAgent(DummyLLM(), project, cfg)

    task_01_dir = project.exp_dir / "task_01"
    task_01_dir.mkdir(parents=True, exist_ok=True)
    (task_01_dir / "research_seed.json").write_text(
        '{"title": "Unexpected calibration reversal", '
        '"summary": "Calibration improved NLL but worsened abstention risk.", '
        '"seed_type": "observation", '
        '"trigger": "results_summary", '
        '"follow_up_questions": ["Does this hold across models?"], '
        '"tags": ["calibration", "abstention"]}',
        encoding="utf-8",
    )

    task_02_dir = project.exp_dir / "task_02"
    task_02_dir.mkdir(parents=True, exist_ok=True)
    (task_02_dir / "status.json").write_text(
        '{"status": "failed", "last_error": "KeyError: missing metric column"}',
        encoding="utf-8",
    )
    (task_02_dir / "stderr.txt").write_text("KeyError: missing metric column", encoding="utf-8")

    merged_entries, metadata = agent._persist_research_seeds(
        [{"id": "task_01"}, {"id": "task_02"}],
        ["task_01"],
        ["task_02"],
    )

    assert len(merged_entries) == 2
    assert metadata["entries_added"] == 2

    local_bank = Path(metadata["project_seed_bank_path"])
    global_bank = Path(metadata["global_seed_bank_path"])
    assert local_bank.exists()
    assert global_bank.exists()

    saved_entries = project.read_json("idea/seeds/experiment_seed_bank.json")
    assert any(entry["title"] == "Unexpected calibration reversal" for entry in saved_entries)
    assert any(entry["seed_type"] == "failure_mode" for entry in saved_entries)


def _commit_fixture_task(agent, task_id):
    plan = agent.project.read_json("exp/task_plan.json")
    task = next(item for item in plan["tasks"] if item["id"] == task_id)
    task_dir = agent.project.exp_dir / task_id
    agent.project.write_json(f"exp/{task_id}/results.json", {"success": True, "rows": 1})
    agent._commit_task_result(task_dir, task, agent._cache_context(plan, None, None))


def test_experiment_agent_resume_reruns_failed_tasks_and_downstream_dependents(tmp_path, monkeypatch):
    cfg = {
        "execution": {"python_path": "/usr/bin/python3"},
        "resources": {"gpu": {"available": False}},
        "output": {"projects_dir": str(tmp_path)},
    }
    project = ProjectFS(str(tmp_path), "demo-project")
    project.write_json(
        "exp/task_plan.json",
        {
            "tasks": [
                {"id": "task_01", "name": "Setup", "dependencies": []},
                {"id": "task_02", "name": "Main experiment", "dependencies": ["task_01"]},
                {"id": "task_03", "name": "Analysis", "dependencies": ["task_02"]},
            ]
        },
    )
    agent = ExperimentAgent(DummyLLM(), project, cfg)

    _commit_fixture_task(agent, "task_01")
    _commit_fixture_task(agent, "task_02")
    _commit_fixture_task(agent, "task_03")
    (project.exp_dir / "task_02" / "results.json").unlink()

    executed: list[str] = []

    def fake_execute_task(task, task_dir, **kwargs):
        executed.append(task["id"])
        return True

    monkeypatch.setattr(agent, "_execute_task", fake_execute_task)
    monkeypatch.setattr(agent, "_aggregate_results", lambda completed_tasks: {"tasks": {}})
    monkeypatch.setattr(agent, "_persist_research_seeds", lambda tasks, completed, failed: ([], {}))

    result = agent.run()

    assert executed == ["task_02", "task_03"]
    assert result["status"] == "completed"
    assert result["completed_tasks"] == ["task_01", "task_02", "task_03"]
    assert result["failed_tasks"] == []
    assert result["reused_tasks"] == ["task_01"]
    assert result["executed_tasks"] == ["task_02", "task_03"]


def test_experiment_agent_writes_execution_report(tmp_path, monkeypatch):
    cfg = {
        "execution": {"python_path": "/usr/bin/python3"},
        "resources": {"gpu": {"available": False}},
        "output": {"projects_dir": str(tmp_path)},
    }
    project = ProjectFS(str(tmp_path), "demo-report")
    project.write_json(
        "exp/task_plan.json",
        {
            "tasks": [
                {"id": "task_01", "name": "Setup", "dependencies": []},
                {"id": "task_02", "name": "Run", "dependencies": ["task_01"]},
            ]
        },
    )
    agent = ExperimentAgent(DummyLLM(), project, cfg)

    def fake_execute_task(task, task_dir, **kwargs):
        task_path = Path(task_dir)
        task_path.mkdir(parents=True, exist_ok=True)
        if task["id"] == "task_01":
            (task_path / "status.json").write_text('{"status": "success", "attempt": 1}', encoding="utf-8")
            (task_path / "results.json").write_text('{"metric": 1.0}', encoding="utf-8")
            return True
        (task_path / "status.json").write_text('{"status": "failed", "last_error": "boom"}', encoding="utf-8")
        (task_path / "stderr.txt").write_text("boom", encoding="utf-8")
        return False

    monkeypatch.setattr(agent, "_execute_task", fake_execute_task)
    monkeypatch.setattr(agent, "_persist_research_seeds", lambda tasks, completed, failed: ([], {}))

    result = agent.run()

    report = project.read_json("exp/execution_report.json")
    assert Path(result["execution_report_path"]).as_posix().endswith("exp/execution_report.json")
    assert Path(result["task_events_path"]).as_posix().endswith("exp/task_events.jsonl")
    assert report["completed_tasks"] == ["task_01"]
    assert report["failed_tasks"] == ["task_02"]
    assert report["failure_summaries"][0]["id"] == "task_02"
    assert report["tasks"][0]["paths"]["status_path"] == "exp/task_01/status.json"
    assert Path(report["task_events_path"]).as_posix().endswith("exp/task_events.jsonl")


def test_experiment_agent_writes_task_events_for_resume_and_completion(tmp_path, monkeypatch):
    cfg = {
        "execution": {"python_path": "/usr/bin/python3"},
        "resources": {"gpu": {"available": False}},
        "output": {"projects_dir": str(tmp_path)},
    }
    project = ProjectFS(str(tmp_path), "demo-events")
    project.write_json(
        "exp/task_plan.json",
        {
            "tasks": [
                {"id": "task_01", "name": "Setup", "dependencies": []},
                {"id": "task_02", "name": "Run", "dependencies": ["task_01"]},
            ]
        },
    )
    agent = ExperimentAgent(DummyLLM(), project, cfg)

    _commit_fixture_task(agent, "task_01")

    def fake_execute_task(task, task_dir, **kwargs):
        task_path = Path(task_dir)
        task_path.mkdir(parents=True, exist_ok=True)
        (task_path / "status.json").write_text('{"status": "success", "attempt": 1}', encoding="utf-8")
        return True

    monkeypatch.setattr(agent, "_execute_task", fake_execute_task)
    monkeypatch.setattr(agent, "_aggregate_results", lambda completed_tasks: {"tasks": {}})
    monkeypatch.setattr(agent, "_persist_research_seeds", lambda tasks, completed, failed: ([], {}))

    result = agent.run()

    assert result["status"] == "completed"
    events = _read_jsonl(project.root / "exp" / "task_events.jsonl")
    assert [event["event"] for event in events] == [
        "plan_loaded",
        "task_reused",
        "task_started",
        "task_completed",
        "experiment_completed",
    ]
    assert events[1]["task_id"] == "task_01"
    assert events[2]["task_id"] == "task_02"
    assert events[-1]["completed_tasks"] == ["task_01", "task_02"]


def test_execute_task_logs_attempt_events(tmp_path, monkeypatch):
    cfg = {
        "execution": {"python_path": "/usr/bin/python3", "max_retries": 2},
        "resources": {"gpu": {"available": False}},
        "output": {"projects_dir": str(tmp_path)},
    }
    project = ProjectFS(str(tmp_path), "demo-attempt-events")
    agent = ExperimentAgent(DummyLLM(), project, cfg)
    task_dir = project.exp_dir / "task_01"
    task_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(agent, "_generate_code", lambda *args, **kwargs: "print('ok')")
    results = iter(
        [
            ExecutionResult(returncode=1, stdout="", stderr="first failure"),
            ExecutionResult(returncode=0, stdout="ok", stderr=""),
        ]
    )
    def run_attempt(script_path, work_dir=None):
        result = next(results)
        if result.success:
            Path(work_dir, "results.json").write_text('{"success": true}', encoding="utf-8")
        return result

    monkeypatch.setattr(agent.executor, "run_script", run_attempt)

    success = agent._execute_task(
        {"id": "task_01", "name": "Run", "dependencies": []},
        str(task_dir),
        events_rel_path="exp/task_events.jsonl",
        task_position=1,
        task_count=1,
    )

    assert success is True
    events = _read_jsonl(project.root / "exp" / "task_events.jsonl")
    assert [event["event"] for event in events] == [
        "task_attempt_started",
        "task_attempt_failed",
        "task_attempt_started",
        "task_attempt_succeeded",
    ]
    assert events[1]["failure_kind"] == "runtime_error"
    assert events[3]["attempt"] == 2
    status = project.read_json("exp/task_01/status.json")
    assert status["status"] == "success"
    assert status["attempt"] == 2


def test_execute_task_rejects_nonzero_exit_with_successful_results_json(tmp_path, monkeypatch):
    cfg = {
        "execution": {"python_path": "/usr/bin/python3", "max_retries": 2},
        "resources": {"gpu": {"available": False}},
        "output": {"projects_dir": str(tmp_path)},
    }
    project = ProjectFS(str(tmp_path), "demo-recover-success")
    agent = ExperimentAgent(DummyLLM(), project, cfg)
    task_dir = project.exp_dir / "task_01"
    task_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(agent, "_generate_code", lambda *args, **kwargs: "print('ok')")

    def fake_run_script(script_path, work_dir=None):
        Path(work_dir, "results.json").write_text('{"success": true, "rows": 10}', encoding="utf-8")
        return ExecutionResult(returncode=1, stdout="ok", stderr="late native teardown crash")

    monkeypatch.setattr(agent.executor, "run_script", fake_run_script)

    success = agent._execute_task(
        {"id": "task_01", "name": "Run", "dependencies": []},
        str(task_dir),
        events_rel_path="exp/task_events.jsonl",
        task_position=1,
        task_count=1,
    )

    assert success is False
    events = _read_jsonl(project.root / "exp" / "task_events.jsonl")
    assert [event["event"] for event in events] == [
        "task_attempt_started",
        "task_attempt_failed",
        "task_attempt_started",
        "task_attempt_failed",
        "task_terminal_failure",
    ]
    assert events[1]["returncode"] == 1
    assert not (task_dir / "results.json").exists()
    assert not agent._receipt_path(task_dir).exists()
    status = project.read_json("exp/task_01/status.json")
    assert status["status"] == "failed"
    assert status["returncode"] == 1
    assert project.exists(f"{status['attempt_workspace']}/results.json")


def test_experiment_agent_reruns_legacy_results_without_input_receipts(tmp_path, monkeypatch):
    cfg = {
        "execution": {"python_path": "/usr/bin/python3"},
        "resources": {"gpu": {"available": False}},
        "output": {"projects_dir": str(tmp_path)},
    }
    project = ProjectFS(str(tmp_path), "demo-resume-recover")
    project.write_json(
        "exp/task_plan.json",
        {
            "tasks": [
                {"id": "task_01", "name": "Setup", "dependencies": []},
                {"id": "task_02", "name": "Run", "dependencies": ["task_01"]},
            ]
        },
    )
    agent = ExperimentAgent(DummyLLM(), project, cfg)

    task_01_dir = project.exp_dir / "task_01"
    task_01_dir.mkdir(parents=True, exist_ok=True)
    (task_01_dir / "status.json").write_text('{"status": "failed", "last_error": "crash after write"}', encoding="utf-8")
    (task_01_dir / "results.json").write_text('{"success": true, "artifact": "ok"}', encoding="utf-8")

    task_02_dir = project.exp_dir / "task_02"
    task_02_dir.mkdir(parents=True, exist_ok=True)
    (task_02_dir / "status.json").write_text('{"status": "success"}', encoding="utf-8")

    executed: list[str] = []

    def fake_execute_task(task, task_dir, **kwargs):
        executed.append(task["id"])
        return True

    monkeypatch.setattr(agent, "_execute_task", fake_execute_task)
    monkeypatch.setattr(agent, "_aggregate_results", lambda completed_tasks: {"tasks": {}})
    monkeypatch.setattr(agent, "_persist_research_seeds", lambda tasks, completed, failed: ([], {}))

    result = agent.run()

    assert executed == ["task_01", "task_02"]
    assert result["status"] == "completed"
    assert result["reused_tasks"] == []


def test_experiment_agent_rejects_invalid_task_graph(tmp_path):
    cfg = {
        "execution": {"python_path": "/usr/bin/python3"},
        "resources": {"gpu": {"available": False}},
        "output": {"projects_dir": str(tmp_path)},
    }
    project = ProjectFS(str(tmp_path), "demo-invalid-graph")
    project.write_json(
        "exp/task_plan.json",
        {
            "tasks": [
                {"id": "task_01", "name": "Setup", "dependencies": ["missing_task"]},
                {"id": "task_01", "name": "Duplicate", "dependencies": []},
            ]
        },
    )
    agent = ExperimentAgent(DummyLLM(), project, cfg)

    try:
        agent.run()
    except ValueError as exc:
        assert "duplicate task ids" in str(exc).lower() or "missing dependencies" in str(exc).lower()
    else:
        raise AssertionError("expected invalid task graph to raise ValueError")


def test_experiment_agent_runs_allowlisted_external_repository_command(tmp_path):
    external_repo = tmp_path / "security-repo"
    external_repo.mkdir()
    (external_repo / "reports").mkdir()
    (external_repo / "data" / "processed").mkdir(parents=True)
    (external_repo / "collect.py").write_text(
        "from pathlib import Path\n"
        "Path('reports/summary.md').write_text('# Summary\\nverified replay evidence', encoding='utf-8')\n"
        "Path('data/processed/incidents.csv').write_text('id,loss_usd\\neuler,197000000\\n', encoding='utf-8')\n"
        "print('collected')\n",
        encoding="utf-8",
    )

    cfg = {
        "execution": {"python_path": sys.executable, "timeout": 30},
        "resources": {"gpu": {"available": False}},
        "output": {"projects_dir": str(tmp_path)},
        "external_repositories": {
            "security-demo": {
                "path": str(external_repo),
                "allowed_command_prefixes": [f"{sys.executable} collect.py"],
                "artifact_globs": ["reports/*.md", "data/processed/*.csv"],
            }
        },
    }
    project = ProjectFS(str(tmp_path), "demo-external-command")
    project.write_json(
        "exp/task_plan.json",
        {
            "tasks": [
                {
                    "id": "task_01",
                    "name": "Collect incidents",
                    "dependencies": [],
                    "execution": {
                        "kind": "external_command",
                        "repository": "security-demo",
                        "commands": [f"{sys.executable} collect.py"],
                    },
                }
            ]
        },
    )
    agent = ExperimentAgent(DummyLLM(), project, cfg)

    result = agent.run()

    assert result["status"] == "completed"
    results = project.read_json("exp/task_01/results.json")
    assert results["executor"] == "external_command"
    assert results["success"] is True
    assert results["artifact_count"] == 2
    assert (project.root / "exp/task_01/external_artifacts/reports/summary.md").exists()
    assert (project.root / "exp/task_01/external_artifacts/data/processed/incidents.csv").exists()
    manifest = project.read_json("exp/task_01/external_command_manifest.json")
    assert manifest["commands"][0]["success"] is True


def test_experiment_agent_blocks_unsafe_external_command(tmp_path):
    external_repo = tmp_path / "security-repo"
    external_repo.mkdir()
    cfg = {
        "execution": {"python_path": sys.executable, "timeout": 30},
        "resources": {"gpu": {"available": False}},
        "output": {"projects_dir": str(tmp_path)},
        "external_repositories": {
            "security-demo": {
                "path": str(external_repo),
                "allowed_command_prefixes": ["cast send "],
            }
        },
    }
    project = ProjectFS(str(tmp_path), "demo-blocked-command")
    agent = ExperimentAgent(DummyLLM(), project, cfg)

    success = agent._execute_task(
        {
            "id": "task_01",
            "name": "Unsafe command",
            "dependencies": [],
            "execution": {
                "kind": "external_command",
                "repository": "security-demo",
                "commands": ["cast send 0x0000000000000000000000000000000000000000 --broadcast"],
            },
        },
        str(project.exp_dir / "task_01"),
        events_rel_path="exp/task_events.jsonl",
    )

    assert success is False
    status = project.read_json("exp/task_01/status.json")
    assert status["status"] == "failed"
    manifest = project.read_json("exp/task_01/external_command_manifest.json")
    assert manifest["commands"][0]["success"] is False
    assert "blocked pattern" in manifest["commands"][0]["error"]


def test_experiment_agent_isolates_external_command_setup_failure(tmp_path, monkeypatch):
    cfg = {
        "execution": {"python_path": sys.executable, "timeout": 30, "max_retries": 1},
        "resources": {"gpu": {"available": False}},
        "output": {"projects_dir": str(tmp_path)},
        "external_repositories": {},
    }
    project = ProjectFS(str(tmp_path), "demo-external-setup-failure")
    project.write_json(
        "exp/task_plan.json",
        {
            "tasks": [
                {
                    "id": "task_01",
                    "name": "Invalid external setup",
                    "dependencies": [],
                    "execution": {
                        "kind": "external_command",
                        "repository": "missing-repo",
                        "commands": [f"{sys.executable} missing.py"],
                    },
                },
                {
                    "id": "task_02",
                    "name": "Independent follow-up",
                    "dependencies": [],
                    "type": "python",
                    "outputs": [],
                },
            ]
        },
    )
    agent = ExperimentAgent(DummyLLM(), project, cfg)

    monkeypatch.setattr(
        agent, "_generate_code",
        lambda *args, **kwargs: "from pathlib import Path\nPath('results.json').write_text('{\"success\": true}')",
    )
    result = agent.run()

    assert result["status"] == "error"
    assert result["failed_tasks"] == ["task_01"]
    assert result["completed_tasks"] == ["task_02"]
    assert result["research_seed_count"] == 0
    status = project.read_json("exp/task_01/status.json")
    assert status["status"] == "failed"
    assert status["failure_kind"] == "setup_error"
    results = project.read_json("exp/task_01/results.json")
    assert results["failure_kind"] == "setup_error"
    assert "not configured" in results["error"]
    report = project.read_json("exp/execution_report.json")
    assert report["completed_task_count"] == 1
    assert report["failed_task_count"] == 1
    events = _read_jsonl(project.root / "exp/task_events.jsonl")
    assert any(event["event"] == "external_task_setup_failed" for event in events)
    assert any(event["event"] == "task_completed" and event["task_id"] == "task_02" for event in events)


def test_experiment_agent_allows_configured_nonzero_success_returncode(tmp_path):
    external_repo = tmp_path / "security-repo"
    external_repo.mkdir()
    (external_repo / "scanner.py").write_text(
        "print('scanner banner')\n"
        "print('{\"stats\":{\"files_scanned\":2,\"analyzers_run\":5,\"total_findings\":3,"
        "\"by_severity\":{\"High\":1,\"Medium\":2}},"
        "\"findings\":[{\"analyzer\":\"access-control\",\"title\":\"Missing owner check\","
        "\"severity\":\"High\",\"category\":\"SC-02\",\"file\":\"A.sol\",\"line\":7}]}')\n"
        "raise SystemExit(1)\n",
        encoding="utf-8",
    )
    cfg = {
        "execution": {"python_path": sys.executable, "timeout": 30},
        "resources": {"gpu": {"available": False}},
        "output": {"projects_dir": str(tmp_path)},
        "external_repositories": {
            "security-demo": {
                "path": str(external_repo),
                "allowed_command_prefixes": [f"{sys.executable} scanner.py"],
            }
        },
    }
    project = ProjectFS(str(tmp_path), "demo-nonzero-success")
    agent = ExperimentAgent(DummyLLM(), project, cfg)

    success = agent._execute_task(
        {
            "id": "task_01",
            "name": "Scanner",
            "dependencies": [],
            "execution": {
                "kind": "external_command",
                "repository": "security-demo",
                "commands": [
                    {
                        "command": f"{sys.executable} scanner.py",
                        "success_returncodes": [0, 1],
                    }
                ],
            },
        },
        str(project.exp_dir / "task_01"),
        events_rel_path="exp/task_events.jsonl",
    )

    assert success is True
    results = project.read_json("exp/task_01/results.json")
    assert results["success"] is True
    assert results["scanner_total_findings"] == 3
    assert results["scanner_by_severity"] == {"High": 1, "Medium": 2}
    assert results["sample_findings"][0]["title"] == "Missing owner check"
    manifest = project.read_json("exp/task_01/external_command_manifest.json")
    assert manifest["commands"][0]["returncode"] == 1
    assert manifest["commands"][0]["success"] is True
    assert manifest["commands"][0]["stdout_json_summary"]["stats"]["files_scanned"] == 2


def test_experiment_agent_tolerates_descriptive_success_returncodes(tmp_path):
    external_repo = tmp_path / "security-repo"
    external_repo.mkdir()
    (external_repo / "scanner.py").write_text(
        "print('{\"stats\":{\"files_scanned\":1,\"analyzers_run\":1,\"total_findings\":1},\"findings\":[]}')\n"
        "raise SystemExit(1)\n",
        encoding="utf-8",
    )
    cfg = {
        "execution": {"python_path": sys.executable, "timeout": 30},
        "resources": {"gpu": {"available": False}},
        "output": {"projects_dir": str(tmp_path)},
        "external_repositories": {
            "security-demo": {
                "path": str(external_repo),
                "allowed_command_prefixes": [f"{sys.executable} scanner.py"],
            }
        },
    }
    project = ProjectFS(str(tmp_path), "demo-descriptive-success")
    agent = ExperimentAgent(DummyLLM(), project, cfg)

    success = agent._execute_task(
        {
            "id": "task_01",
            "name": "Scanner",
            "dependencies": [],
            "execution": {
                "kind": "external_command",
                "repository": "security-demo",
                "commands": [f"{sys.executable} scanner.py"],
                "success_returncodes": (
                    "Treat the scanner's documented nonzero findings return code as success "
                    "if it still emits parseable findings artifacts."
                ),
            },
        },
        str(project.exp_dir / "task_01"),
        events_rel_path="exp/task_events.jsonl",
    )

    assert success is True
    manifest = project.read_json("exp/task_01/external_command_manifest.json")
    assert manifest["commands"][0]["success_returncodes"] == [0, 1]
    assert manifest["commands"][0]["success"] is True
