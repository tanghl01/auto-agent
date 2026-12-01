import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from ara.api_providers import API_PROVIDERS, configure_api_model
from ara.llm import LLMClient


@pytest.fixture(autouse=True)
def isolate_fake_process_signals(monkeypatch):
    # The watchdog tests use synthetic PIDs. A runner can have a real group with that ID.
    if hasattr(os, "killpg"):
        def signal_fake_group(pid, _signal):
            raise ProcessLookupError(pid)

        monkeypatch.setattr(os, "killpg", signal_fake_group)


@pytest.mark.parametrize("provider", API_PROVIDERS)
def test_hosted_model_selection_uses_provider_protocol_and_key(monkeypatch, provider):
    preset = API_PROVIDERS[provider]
    if preset.key_vars:
        monkeypatch.setenv(preset.key_vars[0], "test-api-key")
    cfg = {"llm": {"backend": "ollama"}}
    configure_api_model(cfg, provider, "account/custom-model")
    requests = []

    def post(url, **kwargs):
        requests.append((url, kwargs))
        if provider == "openai":
            payload = {"output_text": "OK"}
        elif provider == "anthropic":
            payload = {"content": [{"type": "thinking", "thinking": "hidden"}, {"type": "text", "text": "OK"}]}
        else:
            payload = {"choices": [{"message": {"content": "OK"}}]}
        return httpx.Response(200, json=payload)

    monkeypatch.setattr(httpx, "post", post)
    assert LLMClient(cfg).chat("test", system="system instruction") == "OK"
    url, options = requests[0]
    suffix = {"openai": "responses", "anthropic": "messages"}.get(provider, "chat/completions")
    assert url == f"{preset.base_url}/{suffix}"
    assert options["json"]["model"] == "account/custom-model"
    assert len(requests) == 1
    if provider == "anthropic":
        assert options["headers"]["x-api-key"] == "test-api-key"
    elif preset.key_vars:
        assert options["headers"]["Authorization"] == "Bearer test-api-key"
    else:
        assert "Authorization" not in options["headers"]


def test_api_error_does_not_fall_back_or_include_provider_response(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-api-key")
    cfg = {"llm": {}}
    configure_api_model(cfg, "deepseek", "deepseek-flash")
    calls = []

    def unauthorized(url, **kwargs):
        calls.append(url)
        return httpx.Response(401, text="internal-provider-payload")

    monkeypatch.setattr(httpx, "post", unauthorized)
    with pytest.raises(RuntimeError, match="HTTP 401") as exc:
        LLMClient(cfg).chat("test")
    assert "internal-provider-payload" not in str(exc.value)
    assert calls == ["https://api.deepseek.com/chat/completions"]


def test_call_codex_cli_uses_configured_binary_path(monkeypatch, tmp_path):
    cfg = {
        "llm": {
            "backend": "codex-cli",
            "disable_api_backends": True,
            "codex_cli": {
                "model": "gpt-5.4",
                "timeout": 30,
                "timeout_retries": 0,
                "timeout_schedule_seconds": [],
                "model_reasoning_effort": "low",
                "large_prompt_reasoning_effort": "low",
                "model_verbosity": "low",
                "prompt_shrink_threshold_chars": 6000,
                "sandbox": "workspace-write",
                "workdir": str(tmp_path),
                "binary_path": "/custom/bin/codex",
            },
        }
    }
    client = LLMClient(cfg)

    monkeypatch.setattr(client, "_prepare_codex_cli_env", lambda env: env)

    captured = {}

    class FakeProc:
        def __init__(self, cmd):
            captured["cmd"] = cmd
            self.pid = 1111
            self.returncode = 0

        def communicate(self, input=None, timeout=None):
            output_path = captured["cmd"][captured["cmd"].index("--output-last-message") + 1]
            Path(output_path).write_text("OK", encoding="utf-8")
            return ("OK", "")

        def kill(self):
            self.returncode = -9

    monkeypatch.setattr("subprocess.Popen", lambda cmd, **kwargs: FakeProc(cmd))

    result = client._call_codex_cli("Say exactly OK", system=None)

    assert result == "OK"
    assert captured["cmd"][0] == "/custom/bin/codex"


def test_call_codex_cli_supports_output_schema_and_sandbox_override(monkeypatch, tmp_path):
    cfg = {
        "llm": {
            "backend": "codex-cli",
            "disable_api_backends": True,
            "codex_cli": {
                "model": "gpt-5.4",
                "timeout": 30,
                "timeout_retries": 0,
                "timeout_schedule_seconds": [],
                "model_reasoning_effort": "low",
                "large_prompt_reasoning_effort": "low",
                "model_verbosity": "low",
                "prompt_shrink_threshold_chars": 6000,
                "sandbox": "workspace-write",
                "workdir": str(tmp_path),
                "binary_path": "/custom/bin/codex",
            },
        }
    }
    client = LLMClient(cfg)

    monkeypatch.setattr(client, "_prepare_codex_cli_env", lambda env: env)

    captured = {}

    class FakeProc:
        def __init__(self, cmd):
            captured["cmd"] = cmd
            self.pid = 2222
            self.returncode = 0

        def communicate(self, input=None, timeout=None):
            output_path = captured["cmd"][captured["cmd"].index("--output-last-message") + 1]
            Path(output_path).write_text('{"python_code": "print(\\"ok\\")"}', encoding="utf-8")
            return ("", "")

        def kill(self):
            self.returncode = -9

    monkeypatch.setattr("subprocess.Popen", lambda cmd, **kwargs: FakeProc(cmd))

    result = client._call_codex_cli(
        "Return code",
        system=None,
        sandbox_override="read-only",
        output_schema={
            "type": "object",
            "properties": {"python_code": {"type": "string"}},
            "required": ["python_code"],
            "additionalProperties": False,
        },
    )

    assert result == '{"python_code": "print(\\"ok\\")"}'
    assert "--output-schema" in captured["cmd"]
    assert captured["cmd"][captured["cmd"].index("-s") + 1] == "read-only"


def test_call_codex_cli_reads_generated_output_file_when_requested(monkeypatch, tmp_path):
    cfg = {
        "llm": {
            "backend": "codex-cli",
            "disable_api_backends": True,
            "codex_cli": {
                "model": "gpt-5.4",
                "timeout": 30,
                "timeout_retries": 0,
                "timeout_schedule_seconds": [],
                "model_reasoning_effort": "low",
                "large_prompt_reasoning_effort": "low",
                "model_verbosity": "low",
                "prompt_shrink_threshold_chars": 6000,
                "sandbox": "workspace-write",
                "workdir": str(tmp_path),
                "binary_path": "/custom/bin/codex",
            },
        }
    }
    client = LLMClient(cfg)

    monkeypatch.setattr(client, "_prepare_codex_cli_env", lambda env: env)

    captured = {}

    class FakeProc:
        def __init__(self, cmd):
            captured["cmd"] = cmd
            self.pid = 3333
            self.returncode = 0

        def communicate(self, input=None, timeout=None):
            output_path = Path(captured["cmd"][captured["cmd"].index("--output-last-message") + 1])
            output_path.write_text("I verified it parses and ran it end-to-end.", encoding="utf-8")
            workdir = Path(captured["cmd"][captured["cmd"].index("-C") + 1])
            (workdir / "run.py").write_text("print('from file')\n", encoding="utf-8")
            return ("", "")

        def kill(self):
            self.returncode = -9

    monkeypatch.setattr("subprocess.Popen", lambda cmd, **kwargs: FakeProc(cmd))

    result = client._call_codex_cli(
        "Write run.py in the working directory",
        system=None,
        sandbox_override="workspace-write",
        workdir_override=str(tmp_path),
        output_file_path="run.py",
    )

    assert result == "print('from file')"
    assert captured["cmd"][captured["cmd"].index("-s") + 1] == "workspace-write"
    assert captured["cmd"][captured["cmd"].index("-C") + 1] == str(tmp_path)


def test_call_codex_cli_records_heartbeat_status_for_long_running_call(monkeypatch, tmp_path):
    cfg = {
        "llm": {
            "backend": "codex-cli",
            "disable_api_backends": True,
            "codex_cli": {
                "model": "gpt-5.4",
                "timeout": 30,
                "timeout_retries": 0,
                "timeout_schedule_seconds": [],
                "model_reasoning_effort": "low",
                "large_prompt_reasoning_effort": "low",
                "model_verbosity": "low",
                "prompt_shrink_threshold_chars": 6000,
                "sandbox": "workspace-write",
                "workdir": str(tmp_path),
                "binary_path": "/custom/bin/codex",
                "heartbeat_interval_seconds": 5,
            },
        }
    }
    client = LLMClient(cfg)

    monkeypatch.setattr(client, "_prepare_codex_cli_env", lambda env: env)

    monotonic_values = iter([0.0, 5.0, 5.0, 5.0, 5.1])
    monkeypatch.setattr("time.monotonic", lambda: next(monotonic_values))

    class FakeProc:
        def __init__(self):
            self.pid = 4242
            self.returncode = 0
            self.calls = 0

        def communicate(self, input=None, timeout=None):
            self.calls += 1
            if self.calls == 1:
                raise subprocess.TimeoutExpired(cmd=["codex"], timeout=timeout, output="", stderr="")
            return ("done", "")

        def kill(self):
            self.returncode = -9

    monkeypatch.setattr("subprocess.Popen", lambda *args, **kwargs: FakeProc())

    result = client._call_codex_cli("Do work", system=None)

    assert result == "done"
    status = Path(tmp_path, ".ara_codex_status.json")
    assert status.exists()
    payload = json.loads(status.read_text(encoding="utf-8"))
    assert payload["state"] == "completed"
    assert payload["heartbeats_sent"] == 1
    assert payload["pid"] == 4242


def test_call_codex_cli_marks_timeout_in_watchdog_status_when_process_never_finishes(monkeypatch, tmp_path):
    cfg = {
        "llm": {
            "backend": "codex-cli",
            "disable_api_backends": True,
            "codex_cli": {
                "model": "gpt-5.4",
                "timeout": 10,
                "timeout_retries": 0,
                "timeout_schedule_seconds": [],
                "model_reasoning_effort": "low",
                "large_prompt_reasoning_effort": "low",
                "model_verbosity": "low",
                "prompt_shrink_threshold_chars": 6000,
                "sandbox": "workspace-write",
                "workdir": str(tmp_path),
                "binary_path": "/custom/bin/codex",
                "heartbeat_interval_seconds": 5,
            },
        }
    }
    client = LLMClient(cfg)

    monkeypatch.setattr(client, "_prepare_codex_cli_env", lambda env: env)

    monotonic_values = iter([0.0, 5.0, 5.0, 10.5, 10.5])
    monkeypatch.setattr("time.monotonic", lambda: next(monotonic_values))

    class FakeProc:
        def __init__(self):
            self.pid = 5252
            self.returncode = None

        def communicate(self, input=None, timeout=None):
            raise subprocess.TimeoutExpired(cmd=["codex"], timeout=timeout, output="", stderr="")

        def kill(self):
            self.returncode = -9

    monkeypatch.setattr("subprocess.Popen", lambda *args, **kwargs: FakeProc())

    try:
        client._call_codex_cli("Never finish", system=None)
    except subprocess.TimeoutExpired:
        pass
    else:
        raise AssertionError("expected codex timeout")

    payload = json.loads(Path(tmp_path, ".ara_codex_status.json").read_text(encoding="utf-8"))
    assert payload["state"] == "timeout"
    assert payload["heartbeats_sent"] >= 1
    assert payload["pid"] == 5252


def test_call_codex_cli_accepts_generated_output_file_after_timeout(monkeypatch, tmp_path):
    cfg = {
        "llm": {
            "backend": "codex-cli",
            "disable_api_backends": True,
            "codex_cli": {
                "model": "gpt-5.4",
                "timeout": 10,
                "timeout_retries": 0,
                "timeout_schedule_seconds": [],
                "model_reasoning_effort": "low",
                "large_prompt_reasoning_effort": "low",
                "model_verbosity": "low",
                "prompt_shrink_threshold_chars": 6000,
                "sandbox": "workspace-write",
                "workdir": str(tmp_path),
                "binary_path": "/custom/bin/codex",
            },
        }
    }
    client = LLMClient(cfg)

    monkeypatch.setattr(client, "_prepare_codex_cli_env", lambda env: env)

    monotonic_values = iter([0.0, 10.5])
    monkeypatch.setattr("time.monotonic", lambda: next(monotonic_values))

    class FakeProc:
        def __init__(self):
            self.pid = 5757
            self.returncode = None
            self.communicate_calls = 0

        def communicate(self, input=None, timeout=None):
            self.communicate_calls += 1
            (tmp_path / "run.py").write_text("print('rescued after timeout')\n", encoding="utf-8")
            return ("after kill stdout", "")

        def kill(self):
            self.returncode = -9

    monkeypatch.setattr("subprocess.Popen", lambda *args, **kwargs: FakeProc())

    result = client._call_codex_cli(
        "Write run.py in the working directory",
        system=None,
        workdir_override=str(tmp_path),
        output_file_path="run.py",
    )

    assert result == "print('rescued after timeout')"
    payload = json.loads(Path(tmp_path, ".ara_codex_status.json").read_text(encoding="utf-8"))
    assert payload["state"] == "completed"
    assert payload["completed_via_timeout_rescue"] is True
    assert payload["output_file_exists"] is True
    assert payload["pid"] == 5757


def test_call_codex_cli_normalizes_timeout_buffers_before_writing_timeout_status(monkeypatch, tmp_path):
    cfg = {
        "llm": {
            "backend": "codex-cli",
            "disable_api_backends": True,
            "codex_cli": {
                "model": "gpt-5.4",
                "timeout": 10,
                "timeout_retries": 0,
                "timeout_schedule_seconds": [],
                "model_reasoning_effort": "low",
                "large_prompt_reasoning_effort": "low",
                "model_verbosity": "low",
                "prompt_shrink_threshold_chars": 6000,
                "sandbox": "workspace-write",
                "workdir": str(tmp_path),
                "binary_path": "/custom/bin/codex",
                "heartbeat_interval_seconds": 5,
            },
        }
    }
    client = LLMClient(cfg)

    monkeypatch.setattr(client, "_prepare_codex_cli_env", lambda env: env)

    monotonic_values = iter([0.0, 5.0, 5.0, 10.0, 10.0])
    monkeypatch.setattr("time.monotonic", lambda: next(monotonic_values))

    class FakeProc:
        def __init__(self):
            self.pid = 6262
            self.returncode = None
            self.calls = 0

        def communicate(self, input=None, timeout=None):
            self.calls += 1
            if self.calls == 1:
                raise subprocess.TimeoutExpired(cmd=["codex"], timeout=timeout, output=b"partial stdout", stderr=None)
            return ("after kill stdout", "after kill stderr")

        def kill(self):
            self.returncode = -9

    monkeypatch.setattr("subprocess.Popen", lambda *args, **kwargs: FakeProc())

    try:
        client._call_codex_cli("Never finish", system=None)
    except subprocess.TimeoutExpired:
        pass
    else:
        raise AssertionError("expected codex timeout")

    payload = json.loads(Path(tmp_path, ".ara_codex_status.json").read_text(encoding="utf-8"))
    assert payload["state"] == "timeout"
    assert payload["stdout_chars"] == len("partial stdoutafter kill stdout")
    assert payload["stderr_chars"] == len("after kill stderr")
    assert payload["pid"] == 6262


def test_call_codex_cli_marks_nonzero_exit_as_error_in_watchdog_status(monkeypatch, tmp_path):
    cfg = {
        "llm": {
            "backend": "codex-cli",
            "disable_api_backends": True,
            "codex_cli": {
                "model": "gpt-5.4",
                "timeout": 30,
                "timeout_retries": 0,
                "timeout_schedule_seconds": [],
                "model_reasoning_effort": "low",
                "large_prompt_reasoning_effort": "low",
                "model_verbosity": "low",
                "prompt_shrink_threshold_chars": 6000,
                "sandbox": "workspace-write",
                "workdir": str(tmp_path),
                "binary_path": "/custom/bin/codex",
                "heartbeat_interval_seconds": 5,
            },
        }
    }
    client = LLMClient(cfg)

    monkeypatch.setattr(client, "_prepare_codex_cli_env", lambda env: env)

    class FakeProc:
        def __init__(self):
            self.pid = 7272
            self.returncode = 17

        def communicate(self, input=None, timeout=None):
            output_path = tmp_path / "reply.txt"
            output_path.write_text("failure", encoding="utf-8")
            return ("", "codex failed")

        def kill(self):
            self.returncode = -9

    monkeypatch.setattr("subprocess.Popen", lambda *args, **kwargs: FakeProc())

    try:
        client._call_codex_cli("Do work", system=None)
    except RuntimeError as exc:
        assert "Codex CLI failed" in str(exc)
    else:
        raise AssertionError("expected codex failure")

    payload = json.loads(Path(tmp_path, ".ara_codex_status.json").read_text(encoding="utf-8"))
    assert payload["state"] == "error"
    assert payload["pid"] == 7272
    assert payload["stderr_chars"] == len("codex failed")


def test_call_codex_cli_retries_transient_model_refresh_failures(monkeypatch, tmp_path):
    cfg = {
        "llm": {
            "backend": "codex-cli",
            "disable_api_backends": True,
            "codex_cli": {
                "model": "gpt-5.4",
                "timeout": 30,
                "timeout_retries": 0,
                "transient_error_retries": 1,
                "transient_error_backoff_seconds": 0,
                "timeout_schedule_seconds": [],
                "model_reasoning_effort": "low",
                "large_prompt_reasoning_effort": "low",
                "model_verbosity": "low",
                "prompt_shrink_threshold_chars": 6000,
                "sandbox": "workspace-write",
                "workdir": str(tmp_path),
                "binary_path": "/custom/bin/codex",
            },
        }
    }
    client = LLMClient(cfg)

    monkeypatch.setattr(client, "_prepare_codex_cli_env", lambda env: env)

    calls = {"count": 0}

    class FakeProc:
        def __init__(self):
            calls["count"] += 1
            self.pid = 8000 + calls["count"]
            self.returncode = 17 if calls["count"] == 1 else 0

        def communicate(self, input=None, timeout=None):
            if self.returncode != 0:
                return (
                    "",
                    "failed to refresh available models: stream disconnected before completion",
                )
            output_path = tmp_path / "reply.txt"
            output_path.write_text("OK", encoding="utf-8")
            return ("OK", "")

        def kill(self):
            self.returncode = -9

    monkeypatch.setattr("subprocess.Popen", lambda *args, **kwargs: FakeProc())

    result = client._call_codex_cli("Say exactly OK", system=None)

    assert result == "OK"
    assert calls["count"] == 2
    payload = json.loads(Path(tmp_path, ".ara_codex_status.json").read_text(encoding="utf-8"))
    assert payload["state"] == "completed"


def test_call_codex_cli_retries_transcript_style_failures(monkeypatch, tmp_path):
    cfg = {
        "llm": {
            "backend": "codex-cli",
            "disable_api_backends": True,
            "codex_cli": {
                "model": "gpt-5.4",
                "timeout": 30,
                "timeout_retries": 0,
                "transient_error_retries": 1,
                "transient_error_backoff_seconds": 0,
                "timeout_schedule_seconds": [],
                "model_reasoning_effort": "low",
                "large_prompt_reasoning_effort": "low",
                "model_verbosity": "low",
                "prompt_shrink_threshold_chars": 6000,
                "sandbox": "workspace-write",
                "workdir": str(tmp_path),
                "binary_path": "/custom/bin/codex",
            },
        }
    }
    client = LLMClient(cfg)

    monkeypatch.setattr(client, "_prepare_codex_cli_env", lambda env: env)

    calls = {"count": 0}

    class FakeProc:
        def __init__(self):
            calls["count"] += 1
            self.pid = 9000 + calls["count"]
            self.returncode = 23 if calls["count"] == 1 else 0

        def communicate(self, input=None, timeout=None):
            if self.returncode != 0:
                return (
                    "",
                    "OpenAI Codex v0.120.0 (research preview)\n--------\nsession id: test\n--------\nuser\nSystem instruction:\nYou are an expert writer",
                )
            output_path = tmp_path / "reply.txt"
            output_path.write_text("OK", encoding="utf-8")
            return ("OK", "")

        def kill(self):
            self.returncode = -9

    monkeypatch.setattr("subprocess.Popen", lambda *args, **kwargs: FakeProc())

    result = client._call_codex_cli("Say exactly OK", system=None)

    assert result == "OK"
    assert calls["count"] == 2
