from argparse import Namespace
from pathlib import Path

import scripts.run_parallel_pipelines as runner
from ara.orchestrator import PIPELINE_STAGES


class FakeProc:
    def __init__(self, return_codes):
        self.pid = 9999
        self._return_codes = list(return_codes)

    def poll(self):
        if self._return_codes:
            return self._return_codes.pop(0)
        return 0


def test_parallel_runner_uses_current_pipeline_stages():
    assert runner.PIPELINE_STAGES == PIPELINE_STAGES
    assert runner.PIPELINE_STAGES[-3:] == ("writing", "revision", "submission")


def test_stage_hint_recognizes_current_writing_stages(tmp_path):
    log_path = tmp_path / "run.log"
    log_path.write_text("INFO STAGE: SUBMISSION\n", encoding="utf-8")
    assert runner.stage_hint(tmp_path / "missing-project", log_path) == "submission"


def test_parallel_runner_uses_repo_root_for_worker_cwd(monkeypatch, tmp_path):
    config_path = tmp_path / "external" / "config.yaml"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text("output: {}\n", encoding="utf-8")

    monkeypatch.setattr(
        runner,
        "parse_args",
        lambda: Namespace(
            spec=[runner.ProjectSpec(name="demo-project", topic="demo topic")],
            config=str(config_path),
            start_from="ideation",
            stop_after=None,
            poll_seconds=0,
            detach=True,
        ),
    )
    monkeypatch.setattr(
        runner,
        "load_config",
        lambda path: {"output": {"projects_dir": str(tmp_path / "projects")}},
    )
    monkeypatch.setattr(runner, "resolve_execution_python", lambda cfg: "/usr/bin/python3")

    captured = {}

    def fake_popen(cmd, cwd=None, stdout=None, stderr=None, text=None, env=None):
        captured["cwd"] = cwd
        captured["cmd"] = cmd
        return FakeProc([None])

    monkeypatch.setattr(runner.subprocess, "Popen", fake_popen)

    rc = runner.main()

    assert rc == 0
    assert captured["cwd"] == str(Path(runner.__file__).resolve().parents[1])


def test_parallel_runner_returns_nonzero_when_any_worker_fails(monkeypatch, tmp_path):
    config_path = tmp_path / "config.yaml"
    config_path.write_text("output: {}\n", encoding="utf-8")

    monkeypatch.setattr(
        runner,
        "parse_args",
        lambda: Namespace(
            spec=[runner.ProjectSpec(name="demo-project", topic="demo topic")],
            config=str(config_path),
            start_from="ideation",
            stop_after=None,
            poll_seconds=0,
            detach=False,
        ),
    )
    monkeypatch.setattr(
        runner,
        "load_config",
        lambda path: {"output": {"projects_dir": str(tmp_path / "projects")}},
    )
    monkeypatch.setattr(runner, "resolve_execution_python", lambda cfg: "/usr/bin/python3")
    monkeypatch.setattr(runner.time, "sleep", lambda _: None)
    monkeypatch.setattr(runner, "stage_hint", lambda project_dir, log_path: "experiment")
    monkeypatch.setattr(runner.subprocess, "Popen", lambda *args, **kwargs: FakeProc([1]))

    rc = runner.main()

    assert rc == 1
