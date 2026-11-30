from concurrent.futures import ThreadPoolExecutor
import os
import sys

from fastapi.testclient import TestClient
import pytest

from ara.agents.experiment import ExperimentAgent
from ara.file_lock import LockBusy, exclusive_lock
from ara.shared_fs import ProjectFS
from ara.tools.code_executor import CodeExecutor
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
    monkeypatch.setattr(api_server, "task_store", TaskStore(tmp_path / "runtime"))
    launched = []
    monkeypatch.setattr(api_server, "_launch_worker", lambda task, _python: launched.append(task["task_id"]))
    headers = {"Authorization": "Bearer demo-test-token"}
    client = TestClient(api_server.app, base_url="http://localhost")
    body = {"topic": "Demo", "project_name": "demo", "stop_after": "planning"}
    assert client.post("/api/run", json=body).status_code == 401
    assert client.post("/api/run", headers={**headers, "Origin": "https://example.invalid"}, json=body).status_code == 403
    assert client.post("/api/run", headers=headers, json={**body, "config": "unlisted.yaml"}).status_code == 400
    assert client.post("/api/run", headers=headers, json={**body, "project_name": "../demo"}).status_code == 400
    first_response = client.post("/api/run", headers=headers, json=body)
    assert first_response.status_code == 200, first_response.text
    first = first_response.json()
    repeat = client.post("/api/run", headers=headers, json=body).json()
    assert repeat["task_id"] == first["task_id"]
    assert launched == [first["task_id"]]
    assert client.get(f"/api/tasks/{first['task_id']}", headers=headers).json()["status"] == "queued"
    api_server.task_store.finish(first["task_id"], "interrupted")
    assert client.post(f"/api/tasks/{first['task_id']}/resume", headers=headers).status_code == 200
    assert len(launched) == 2
    assert api_server.task_store.get(launched[-1])["resumed_from"] == first["task_id"]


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
