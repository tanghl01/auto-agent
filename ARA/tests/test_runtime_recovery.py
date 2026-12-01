from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys

from fastapi.testclient import TestClient
import pytest

from ara.agents import experiment
from ara.agents.analysis_report import AnalysisReportAgent
from ara.agents.experiment import ExperimentAgent
from ara.reproduction.metrics import verify_task_metrics
from ara.file_lock import LockBusy, exclusive_lock
from ara.shared_fs import ProjectFS
from ara.tools.code_executor import CodeExecutor, ExecutionResult
from ara.tools import sandbox
from frontend import api_server
from frontend.task_store import TaskStore


def test_task_admission_is_atomic_and_durable(tmp_path):
    store = TaskStore(tmp_path / "runtime")
    project = tmp_path / "projects" / "test"
    options = dict(project_root=project, project_name="test", config_path="config.yaml",
                   topic="Test", start_from="ideation", stop_after="planning")
    with ThreadPoolExecutor(max_workers=6) as pool:
        attempts = list(pool.map(lambda _: store.reserve(**options), range(12)))
    assert sum(created for _, created in attempts) == 1
    assert len({task["task_id"] for task, _ in attempts}) == 1
    task_id = attempts[0][0]["task_id"]
    restarted = TaskStore(store.root)
    assert restarted.claim(task_id)
    with exclusive_lock(project / ".ara-project.lock"):
        restarted.reap_stale(stale_after=0)
        assert restarted.get(task_id)["status"] == "running"
        with pytest.raises(LockBusy), exclusive_lock(project / ".ara-project.lock"):
            pytest.fail("Unexpected second writer")
    restarted.reap_stale(stale_after=0)
    assert restarted.get(task_id)["status"] == "interrupted"


def test_dashboard_auth_and_config_guard(tmp_path, monkeypatch):
    config = tmp_path / "config.yaml"
    config.write_text("output:\n  projects_dir: projects\nexecution:\n  backend: docker\n", encoding="utf-8")
    monkeypatch.setattr(api_server, "ACCESS_TOKEN", "demo-test-token")
    monkeypatch.setattr(api_server, "DEFAULT_CONFIG_PATH", str(config))
    monkeypatch.setattr(api_server, "ALLOWED_CONFIGS", {str(config)})
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-api-key")
    monkeypatch.setattr(api_server, "task_store", TaskStore(tmp_path / "runtime"))
    launched = []
    monkeypatch.setattr(api_server, "_launch_worker", lambda task, _python: launched.append(task["task_id"]))
    headers = {"Authorization": "Bearer demo-test-token"}
    client = TestClient(api_server.app, base_url="http://localhost")
    body = {"topic": "Demo", "project_name": "demo", "stop_after": "planning",
            "model_provider": "deepseek", "model_id": "deepseek-v4-pro"}
    assert client.post("/api/run", json=body).status_code == 401
    catalog = client.get("/api/models", headers=headers)
    assert catalog.status_code == 200
    assert "test-api-key" not in catalog.text
    assert any(p["id"] == "deepseek" and p["configured"] for p in catalog.json()["providers"])
    assert client.post("/api/run", headers={**headers, "Origin": "https://example.invalid"}, json=body).status_code == 403
    assert client.post("/api/run", headers=headers, json={**body, "config": "unlisted.yaml"}).status_code == 400
    assert client.post("/api/run", headers=headers, json={**body, "project_name": "../demo"}).status_code == 400
    first_response = client.post("/api/run", headers=headers, json=body)
    assert first_response.status_code == 200, first_response.text
    first = first_response.json()
    repeat = client.post("/api/run", headers=headers, json=body).json()
    assert repeat["task_id"] == first["task_id"]
    assert launched == [first["task_id"]]
    task = client.get(f"/api/tasks/{first['task_id']}", headers=headers).json()
    assert task["status"] == "queued"
    assert (task["model_provider"], task["model_id"]) == ("deepseek", "deepseek-v4-pro")
    api_server.task_store.finish(first["task_id"], "interrupted")
    assert client.post(f"/api/tasks/{first['task_id']}/resume", headers=headers).status_code == 200
    assert len(launched) == 2
    resumed = api_server.task_store.get(launched[-1])
    assert resumed["resumed_from"] == first["task_id"]
    assert (resumed["model_provider"], resumed["model_id"]) == ("deepseek", "deepseek-v4-pro")


def test_task_receipt_invalidates_result_code_input_and_plan(tmp_path):
    project = ProjectFS(str(tmp_path), "research")
    cfg = {"output": {"projects_dir": str(tmp_path)}, "execution": {"python_path": sys.executable}}
    agent = ExperimentAgent(None, project, cfg)
    task = {
        "id": "task_01", "name": "Synthetic", "input_files": ["exp/input.txt"],
        "required_result_fields": ["rows"],
    }
    work = project.exp_dir / task["id"]
    project.write_text("exp/input.txt", "source v1")
    project.write_text("exp/task_01/run.py", "# code v1")
    project.write_json("exp/task_01/results.json", {"rows": 1})
    agent._commit_task_result(work, task, {})
    assert agent._task_completed_successfully(work, task, {})
    assert not agent._task_completed_successfully(work, {**task, "name": "Changed"}, {})
    project.write_text("exp/input.txt", "source v2")
    assert not agent._task_completed_successfully(work, task, {})
    project.write_text("exp/input.txt", "source v1")
    project.write_text("exp/task_01/run.py", "# code v2")
    assert not agent._task_completed_successfully(work, task, {})
    (work / "results.json").unlink()
    assert not agent._task_completed_successfully(work, task, {})


def test_rebuilt_image_invalidates_experiment_tasks_and_downstream(tmp_path, monkeypatch):
    project = ProjectFS(str(tmp_path), "research")
    agent = ExperimentAgent(None, project, {"execution": {"backend": "docker"}})
    tasks = [{"id": "upstream"}, {"id": "downstream", "dependencies": ["upstream"]}]
    image = "sha256:" + "a" * 64
    monkeypatch.setattr(experiment, "docker_image_id", lambda tag: image)
    context = agent._cache_context({}, None, None)
    for task in tasks:
        project.write_json(f"exp/{task['id']}/results.json", {"score": 5})
        agent._commit_task_result(project.exp_dir / task["id"], task, context)
    assert agent._resolve_tasks_to_rerun(tasks, resume_completed=True, force_rerun_tasks=set(), cache_context=context) == set()
    image = "sha256:" + "b" * 64
    rebuilt = agent._cache_context({}, None, None)
    assert rebuilt["docker_image"]["tag"] == context["docker_image"]["tag"]
    assert agent._resolve_tasks_to_rerun(tasks, resume_completed=True, force_rerun_tasks=set(), cache_context=rebuilt) == {
        "upstream", "downstream",
    }


@pytest.mark.parametrize(("predictions", "train", "error"), [
    ("id,predicted\na,y\nb,n\n", "id\nx\n", None),
    ("id,predicted,actual\na,y,n\nb,n,y\n", "id\nx\n", "original test set"),
    ("id,predicted\na,y\na,n\n", "id\nx\n", "duplicate sample ID"),
    ("id,predicted\na,y\n", "id\nx\n", "coverage mismatch"),
    ("id,predicted\na,y\nb,n\n", "id\na\n", "overlap"),
])
def test_independent_dataset_metric_checks_sample_identity(tmp_path, predictions, train, error):
    (tmp_path / "train.csv").write_text(train, encoding="utf-8")
    (tmp_path / "test.csv").write_text("id,actual\na,y\nb,n\n", encoding="utf-8")
    (tmp_path / "predictions.csv").write_text(predictions, encoding="utf-8")
    checks = [{"metric": "accuracy", "result_key": "accuracy", "evidence": "predictions.csv"}]
    split = {"train": "train.csv", "test": "test.csv", "seed": 42}
    if error:
        with pytest.raises(ValueError, match=error):
            verify_task_metrics(tmp_path, checks, {"accuracy": 1.0}, project_root=tmp_path, split=split)
    else:
        result = verify_task_metrics(tmp_path, checks, {"accuracy": 1.0}, project_root=tmp_path, split=split)
        assert result[0]["computed"] == 1.0


def test_container_stages_test_features_without_access_to_original_labels(tmp_path, monkeypatch):
    source = tmp_path / "test.csv"
    source.write_text('id,actual,feature\nx,positive,"value, with comma"\n', encoding="utf-8")

    def check_container_input(command, **kwargs):
        mount = command[command.index("--mount") + 1]
        staged = Path(mount.removeprefix("type=bind,source=").removesuffix(",target=/work"))
        assert (staged / source.name).read_text(encoding="utf-8") == 'id,feature\nx,"value, with comma"\n'
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(sandbox.shutil, "which", lambda _: "docker")
    monkeypatch.setattr(sandbox.subprocess, "run", check_container_input)
    sandbox.run_in_container([], root=tmp_path, cwd=tmp_path, inputs=[source], destination=None, outputs=None,
        image="test-image", timeout=10, cpus=1, memory="128m", variables={}, private_label_file=source)
    assert "positive" in source.read_text(encoding="utf-8")


@pytest.mark.parametrize("interruption", ["during_execution", "during_publication", "after_commit"])
def test_experiment_resumes_committed_tasks_and_recomputes_report_metrics(tmp_path, monkeypatch, interruption):
    project = ProjectFS(str(tmp_path), "research")
    cfg = {"output": {"projects_dir": str(tmp_path)}, "execution": {"max_retries": 1}}
    plan = {"tasks": [
        {"id": "prepare", "dependencies": []},
        {"id": "score", "dependencies": ["prepare"], "metric_checks": [
            {"result_key": "accuracy", "metric": "accuracy", "evidence": "predictions.csv"},
        ]},
    ]}
    project.write_json("exp/task_plan.json", plan)
    project.write_json("exp/results_summary.json", {"tasks": {"score": {"accuracy": 42}}})
    executed = []

    def prepare_agent(agent, *, interrupt=False):
        monkeypatch.setattr(agent, "_generate_code", lambda task, *args, **kwargs: task["id"])

        def run_script(script_path, work_dir=None):
            task_id = Path(script_path).read_text(encoding="utf-8")
            executed.append(task_id)
            workspace = Path(work_dir)
            result = {"rows": 2}
            if task_id == "score":
                result["accuracy"] = 0.5
                (workspace / "predictions.csv").write_text("actual,predicted\ny,y\ny,n\n", encoding="utf-8")
                if interrupt and interruption == "during_execution":
                    (workspace / "results.json").write_text('{"accuracy":', encoding="utf-8")
                    raise KeyboardInterrupt
                if interrupt and interruption == "during_publication":
                    (workspace / "stale.csv").write_text("unfinished\n", encoding="utf-8")
            (workspace / "results.json").write_text(json.dumps(result), encoding="utf-8")
            return ExecutionResult(returncode=0, stdout="", stderr="")

        monkeypatch.setattr(agent.executor, "run_script", run_script)

    first = ExperimentAgent(None, project, cfg)
    prepare_agent(first, interrupt=True)
    publish = first._publish_attempt
    atomic_write = experiment.atomic_write_json

    def interrupted_publish(attempt_dir, task_dir, artifacts):
        if task_dir.name == "score" and interruption == "during_publication":
            publish(attempt_dir, task_dir, {"stale.csv": artifacts["stale.csv"]})
            raise KeyboardInterrupt
        publish(attempt_dir, task_dir, artifacts)

    def interrupted_status(path, payload):
        if path.parent.name == "score" and interruption == "after_commit" and payload.get("status") == "success":
            raise KeyboardInterrupt
        return atomic_write(path, payload)

    monkeypatch.setattr(first, "_publish_attempt", interrupted_publish)
    with monkeypatch.context() as patch:
        patch.setattr(experiment, "atomic_write_json", interrupted_status)
        with pytest.raises(KeyboardInterrupt):
            first.run()

    assert "score" not in project.read_json("exp/results_summary.json")["tasks"]
    assert project.exists("exp/.ara-cache/prepare.json")
    assert project.exists("exp/.ara-cache/score.json") == (interruption == "after_commit")
    resumed = ExperimentAgent(None, project, cfg)
    prepare_agent(resumed)
    result = resumed.run()
    assert result["status"] == "completed"
    if interruption == "after_commit":
        assert result["reused_tasks"] == ["prepare", "score"]
        assert project.read_json("exp/score/status.json")["recovered_from_receipt"] is True
        assert executed == ["prepare", "score"]
    else:
        assert result["reused_tasks"] == ["prepare"]
        assert executed == ["prepare", "score", "score"]
    assert not project.exists("exp/score/stale.csv")

    report = AnalysisReportAgent(None, project, cfg)
    payload = report._collect_report_payload()
    assert payload["verified_metrics"][0]["computed"] == 0.5
    assert "Independently Recomputed Metrics" in report._format_system_metric_section(payload)
    summary = project.read_json("exp/results_summary.json")
    summary["tasks"]["score"]["accuracy"] = 0.9
    project.write_json("exp/results_summary.json", summary)
    with pytest.raises(ValueError, match="disagrees with its evidence"):
        report._collect_report_payload()
    summary["tasks"]["score"]["accuracy"] = 0.5
    project.write_json("exp/results_summary.json", summary)
    project.write_text("exp/score/predictions.csv", "actual,predicted\ny,n\ny,y\n")
    with pytest.raises(ValueError, match="Committed metric evidence changed"):
        report._collect_report_payload()


@pytest.mark.skipif(not os.getenv("ARA_TEST_DOCKER_IMAGE"), reason="Set ARA_TEST_DOCKER_IMAGE to a built sandbox image")
def test_real_container_isolates_host_and_enforces_deadline(tmp_path, monkeypatch):
    monkeypatch.setenv("ARA_TEST_HOST_VALUE", "kept-outside")
    marker = tmp_path / "host-only.txt"
    marker.write_text("host file", encoding="utf-8")
    task = tmp_path / "task"
    task.mkdir()
    script = task / "run.py"
    script.write_text("""
import os
from pathlib import Path
import socket
assert os.getenv('ARA_TEST_HOST_VALUE') is None
assert os.getuid() != 0
assert not Path('../host-only.txt').exists()
assert not Path('/var/run/docker.sock').exists()
assert socket.if_nameindex() == [(1, 'lo')]
Path('results.json').write_text('{"success": true}')
""", encoding="utf-8")
    executor = CodeExecutor({"execution": {
        "backend": "docker", "docker_image": os.environ["ARA_TEST_DOCKER_IMAGE"],
    }})
    result = executor.run_script(str(script), str(task), timeout=15)
    assert result.success, result.stderr
    assert (task / "results.json").is_file()
    assert marker.read_text(encoding="utf-8") == "host file"

    script.write_text("import time\ntime.sleep(30)", encoding="utf-8")
    result = executor.run_script(str(script), str(task), timeout=1)
    assert not result.success
    assert result.timed_out
