"""Unified LLM client with pluggable backends (OpenAI, Codex, Claude, Ollama)."""

import json
import logging
import os
import signal
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ara.api_providers import API_PROVIDERS, provider_for_backend, provider_settings

logger = logging.getLogger(__name__)


class LLMClient:
    """Unified interface to LLM backends.

    Typical setup:
    - Primary: OpenAI API (GPT models)
    - Optional subscription path: Codex CLI login session
    - Fallback: Anthropic API / Claude Code CLI
    - Optional local: Ollama
    """

    def __init__(self, cfg: dict[str, Any]):
        self.backend = cfg["llm"]["backend"]
        self.cfg = cfg["llm"]
        self.usage = {"responses": 0, "metered_responses": 0, "input_tokens": 0, "output_tokens": 0}

    def _record_usage(self, data: dict[str, Any]) -> None:
        self.usage["responses"] += 1
        usage = data.get("usage")
        if not isinstance(usage, dict):
            return
        input_tokens = usage.get("input_tokens", usage.get("prompt_tokens"))
        output_tokens = usage.get("output_tokens", usage.get("completion_tokens"))
        if any(type(value) is not int or value < 0 for value in (input_tokens, output_tokens)):
            return
        self.usage["metered_responses"] += 1
        self.usage["input_tokens"] += input_tokens
        self.usage["output_tokens"] += output_tokens

    def _prepare_codex_cli_env(self, env: dict[str, str]) -> dict[str, str]:
        """Point Codex CLI state at a writable home while reusing existing auth/config."""
        base_home = Path(env.get("HOME", str(Path.home())))
        source_codex_home = Path(env.get("CODEX_HOME", str(base_home / ".codex")))
        runtime_home = base_home / ".codex" / "memories" / "ara-runtime-home"
        runtime_codex_home = runtime_home / ".codex"
        runtime_codex_home.mkdir(parents=True, exist_ok=True)

        for name in ("auth.json", "config.toml", "installation_id", "version.json"):
            src = source_codex_home / name
            dst = runtime_codex_home / name
            if not src.exists():
                continue
            try:
                if not dst.exists() or src.stat().st_mtime > dst.stat().st_mtime:
                    shutil.copy2(src, dst)
            except OSError:
                logger.debug("Failed to mirror Codex state file %s into writable runtime home", name)

        (runtime_codex_home / "memories").mkdir(parents=True, exist_ok=True)

        prepared = dict(env)
        prepared["HOME"] = str(runtime_home)
        prepared["CODEX_HOME"] = str(runtime_codex_home)
        prepared["XDG_CONFIG_HOME"] = str(runtime_home / ".config")
        prepared["XDG_STATE_HOME"] = str(runtime_home / ".local" / "state")
        prepared["XDG_CACHE_HOME"] = str(runtime_home / ".cache")
        for key in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
            Path(prepared[key]).mkdir(parents=True, exist_ok=True)
        return prepared

    @staticmethod
    def _codex_status_path(workdir: str | None) -> Path | None:
        if not workdir:
            return None
        return Path(workdir) / ".ara_codex_status.json"

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def _write_codex_status(self, status_path: Path | None, payload: dict[str, Any]) -> None:
        if status_path is None:
            return
        try:
            status_path.parent.mkdir(parents=True, exist_ok=True)
            status_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            logger.debug("Failed to write Codex status file at %s", status_path, exc_info=True)

    @staticmethod
    def _coerce_text_buffer(value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, bytes):
            return value.decode("utf-8", errors="replace")
        return str(value)

    @staticmethod
    def _is_transient_codex_error_message(message: str) -> bool:
        lowered = str(message or "").lower()
        transient_markers = (
            "failed to refresh available models",
            "stream disconnected before completion",
            "stream disconnected",
            "error fetching https://chatgpt.com/backend-api/codex/models",
            "temporarily unavailable",
            "connection reset by peer",
        )
        if any(marker in lowered for marker in transient_markers):
            return True
        return (
            "openai codex v" in lowered
            and "session id:" in lowered
            and "user\nsystem instruction:" in lowered
        )


    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def chat(
        self,
        prompt: str,
        system: str | None = None,
        max_turns: int | None = None,
        model_override: str | None = None,
        backend_override: str | None = None,
        reasoning_effort_override: str | None = None,
        timeout_schedule_override: list[int] | None = None,
        reasoning_effort_schedule_override: list[str] | None = None,
        sandbox_override: str | None = None,
        output_schema: dict[str, Any] | None = None,
        workdir_override: str | None = None,
        output_file_path: str | None = None,
    ) -> str:
        """Send a prompt and return the assistant's text response."""
        backend = backend_override or self.backend
        disable_api_backends = self.cfg.get("disable_api_backends", False)
        provider = provider_for_backend(backend)
        if disable_api_backends and provider:
            raise ValueError(
                f"LLM backend {backend} is disabled by configuration; use subscription backends instead"
            )
        if backend == "claude-code":
            return self._call_claude_code(prompt, system, max_turns, model_override)
        if backend in ("codex-cli", "openai-subscription"):
            return self._call_codex_cli(
                prompt,
                system,
                model_override,
                reasoning_effort_override,
                timeout_schedule_override,
                reasoning_effort_schedule_override,
                sandbox_override=sandbox_override,
                output_schema=output_schema,
                workdir_override=workdir_override,
                output_file_path=output_file_path,
            )
        if backend in ("openai-api", "gpt-api"):
            return self._call_openai_api(prompt, system, model_override)
        if backend == "anthropic-api":
            return self._call_anthropic_api(prompt, system, model_override)
        if provider:
            return self._call_chat_api(provider, prompt, system, model_override)
        if backend == "ollama":
            return self._call_ollama(prompt, system, model_override)
        raise ValueError(f"Unknown LLM backend: {backend}")

    # ------------------------------------------------------------------
    # Claude Code CLI backend
    # ------------------------------------------------------------------

    def _call_claude_code(
        self,
        prompt: str,
        system: str | None = None,
        max_turns: int | None = None,
        model_override: str | None = None,
    ) -> str:
        cc = self.cfg["claude_code"]
        timeout = cc.get("timeout", 300)
        turns = max_turns or cc.get("max_turns", 10)
        model = model_override or cc.get("model", "sonnet")
        effort = str(cc.get("effort") or "low")

        cmd = [
            "claude",
            "-p", prompt,
            "--output-format", "text",
            "--max-turns", str(turns),
            "--model", model,
            "--effort", effort,
            "--tools", "",
            "--safe-mode",
            "--disable-slash-commands",
            "--no-session-persistence",
        ]
        if system:
            cmd += ["--system-prompt", system]

        logger.debug("Claude Code CLI call: %s", " ".join(cmd[:6]) + " ...")
        env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                env=env,
            )
        except subprocess.TimeoutExpired:
            logger.error("Claude Code CLI timed out after %ds", timeout)
            raise

        if result.returncode != 0:
            logger.error("Claude Code CLI error: %s", result.stderr[:500])
            raise RuntimeError(
                f"Claude Code CLI failed (rc={result.returncode}): {result.stderr[:500]}"
            )

        output = result.stdout.strip()
        if output.startswith("{") and '"type":"result"' in output:
            try:
                data = json.loads(output)
                if isinstance(data, dict):
                    text = data.get("result", "")
                    if data.get("subtype") == "error_max_turns" and not text:
                        raise RuntimeError("Claude Code hit max turns without producing output")
                    return text
            except json.JSONDecodeError:
                pass
        return output

    # ------------------------------------------------------------------
    # Codex CLI backend (ChatGPT subscription login)
    # ------------------------------------------------------------------

    def _call_codex_cli(
        self,
        prompt: str,
        system: str | None,
        model_override: str | None = None,
        reasoning_effort_override: str | None = None,
        timeout_schedule_override: list[int] | None = None,
        reasoning_effort_schedule_override: list[str] | None = None,
        sandbox_override: str | None = None,
        output_schema: dict[str, Any] | None = None,
        workdir_override: str | None = None,
        output_file_path: str | None = None,
    ) -> str:
        codex_cfg = self.cfg.get("codex_cli", {})
        base_timeout = codex_cfg.get("timeout", 600)
        model = model_override or codex_cfg.get("model", "gpt-5.4")
        sandbox = sandbox_override or codex_cfg.get("sandbox", "read-only")
        if output_file_path and sandbox == "read-only":
            sandbox = "workspace-write"
        workdir = workdir_override or codex_cfg.get("workdir", ".")
        codex_binary = codex_cfg.get("binary_path") or "codex"
        default_effort = codex_cfg.get("model_reasoning_effort", "medium")
        large_prompt_effort = codex_cfg.get("large_prompt_reasoning_effort", "low")
        verbosity = codex_cfg.get("model_verbosity", "low")
        prompt_shrink_threshold = int(codex_cfg.get("prompt_shrink_threshold_chars", 6000))
        retry_model = codex_cfg.get("timeout_retry_model") or codex_cfg.get("model", model)
        timeout_schedule = list(timeout_schedule_override or codex_cfg.get("timeout_schedule_seconds", []))
        timeout_retries = int(codex_cfg.get("timeout_retries", 2))
        transient_error_retries = int(codex_cfg.get("transient_error_retries", 0))
        transient_error_backoff = float(codex_cfg.get("transient_error_backoff_seconds", 5) or 0)
        heartbeat_interval = float(codex_cfg.get("heartbeat_interval_seconds", 60) or 0)

        full_prompt = prompt if not system else (
            f"System instruction:\n{system}\n\nUser request:\n{prompt}"
        )
        resolved_workdir = str(Path(workdir).resolve()) if workdir else os.getcwd()
        status_path = self._codex_status_path(resolved_workdir)
        env = {
            k: v for k, v in os.environ.items()
            if k not in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY")
        }
        env = self._prepare_codex_cli_env(env)

        attempt_count = max(timeout_retries + 1, transient_error_retries + 1, 1)
        if timeout_schedule:
            attempt_count = max(attempt_count, len(timeout_schedule))

        large_prompt = len(full_prompt) >= prompt_shrink_threshold
        attempt_plan: list[dict[str, Any]] = []
        effort_schedule = list(reasoning_effort_schedule_override or [])
        for index in range(attempt_count):
            timeout = (
                int(timeout_schedule[index])
                if index < len(timeout_schedule)
                else int(base_timeout)
            )
            effort = reasoning_effort_override or default_effort
            attempt_model = model
            if effort_schedule:
                effort = effort_schedule[index] if index < len(effort_schedule) else effort_schedule[-1]
            elif reasoning_effort_override is None and (large_prompt or index > 0):
                effort = large_prompt_effort
            if index > 0:
                attempt_model = retry_model
            attempt_plan.append({
                "timeout": timeout,
                "effort": effort,
                "model": attempt_model,
            })

        last_timeout_error: subprocess.TimeoutExpired | None = None
        last_runtime_error: RuntimeError | None = None
        for attempt_num, attempt in enumerate(attempt_plan, start=1):
            with tempfile.NamedTemporaryFile(mode="w+", suffix=".txt", delete=False) as f:
                output_path = f.name

            schema_path = None
            if output_schema is not None:
                with tempfile.NamedTemporaryFile(mode="w+", suffix=".json", delete=False) as schema_file:
                    json.dump(output_schema, schema_file)
                    schema_file.flush()
                    schema_path = schema_file.name

            cmd = [
                codex_binary, "exec",
                "--skip-git-repo-check",
                "--ephemeral",
                "--output-last-message", output_path,
            ]
            if schema_path is not None:
                cmd += ["--output-schema", schema_path]
            cmd += [
                "--color", "never",
                "-m", str(attempt["model"]),
                "-c", f'model_reasoning_effort="{attempt["effort"]}"',
                "-c", f'model_verbosity="{verbosity}"',
                "-s", sandbox,
                "-C", resolved_workdir,
                "-",
            ]
            logger.debug(
                "Codex CLI attempt %d/%d: model=%s effort=%s timeout=%ss",
                attempt_num,
                len(attempt_plan),
                attempt["model"],
                attempt["effort"],
                attempt["timeout"],
            )

            generated_path = Path(resolved_workdir) / output_file_path if output_file_path else None
            if generated_path is not None and generated_path.exists():
                try:
                    generated_path.unlink()
                except OSError:
                    logger.debug("Failed to delete stale generated output file %s", generated_path, exc_info=True)

            started_at = self._now_iso()
            base_status = {
                "state": "running",
                "backend": "codex-cli",
                "attempt": attempt_num,
                "attempts_total": len(attempt_plan),
                "pid": None,
                "model": attempt["model"],
                "reasoning_effort": attempt["effort"],
                "sandbox": sandbox,
                "workdir": resolved_workdir,
                "timeout_seconds": int(attempt["timeout"]),
                "heartbeat_interval_seconds": heartbeat_interval,
                "prompt_chars": len(full_prompt),
                "heartbeats_sent": 0,
                "started_at": started_at,
                "updated_at": started_at,
                "output_last_message_path": output_path,
                "expected_output_file": str(generated_path) if generated_path is not None else None,
                "output_file_exists": bool(generated_path and generated_path.exists()),
            }
            self._write_codex_status(status_path, base_status)

            def _finalize_timeout_status(
                proc: Any,
                current_status: dict[str, Any],
                elapsed_seconds: float,
                stdout_so_far: str,
                stderr_so_far: str,
            ) -> tuple[dict[str, Any], str, str]:
                final_stdout = self._coerce_text_buffer(stdout_so_far)
                final_stderr = self._coerce_text_buffer(stderr_so_far)
                try:
                    more_stdout, more_stderr = proc.communicate()
                except subprocess.TimeoutExpired:
                    more_stdout, more_stderr = "", ""
                final_stdout = final_stdout + self._coerce_text_buffer(more_stdout)
                final_stderr = final_stderr + self._coerce_text_buffer(more_stderr)
                timeout_status = dict(current_status)
                finished_at = self._now_iso()
                timeout_status.update({
                    "state": "timeout",
                    "elapsed_seconds": round(elapsed_seconds, 1),
                    "updated_at": finished_at,
                    "completed_at": finished_at,
                    "stdout_chars": len(final_stdout),
                    "stderr_chars": len(final_stderr),
                    "output_file_exists": bool(generated_path and generated_path.exists()),
                })
                self._write_codex_status(status_path, timeout_status)
                return timeout_status, final_stdout, final_stderr

            def _terminate_codex_process_group(proc: Any) -> None:
                if os.name == "nt":
                    try:
                        proc.kill()
                    except ProcessLookupError:
                        pass
                    return
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                except ProcessLookupError:
                    return
                except OSError:
                    try:
                        proc.terminate()
                    except OSError:
                        return
                try:
                    proc.wait(timeout=2)
                    return
                except subprocess.TimeoutExpired:
                    pass
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    return
                except OSError:
                    try:
                        proc.kill()
                    except OSError:
                        return

            def _maybe_rescue_generated_output(
                timeout_status: dict[str, Any],
                final_stdout: str,
                final_stderr: str,
            ) -> str | None:
                if generated_path is None or not generated_path.exists():
                    return None
                try:
                    rescued_output = generated_path.read_text(encoding="utf-8").strip()
                except OSError:
                    return None
                if not rescued_output:
                    return None

                rescued_status = dict(timeout_status)
                rescued_status.update({
                    "state": "completed",
                    "completed_via_timeout_rescue": True,
                    "stdout_chars": len(final_stdout),
                    "stderr_chars": len(final_stderr),
                    "output_file_exists": True,
                })
                self._write_codex_status(status_path, rescued_status)
                logger.warning(
                    "Codex CLI exceeded timeout but created expected file %s; accepting generated output",
                    generated_path,
                )
                return rescued_output

            try:
                proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    env=env,
                    **({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
                       if os.name == "nt" else {"start_new_session": True}),
                )

                heartbeats_sent = 0
                start_time = time.monotonic()
                last_stdout = ""
                last_stderr = ""
                communicate_input = full_prompt
                running_status = dict(base_status)
                running_status.update({
                    "pid": proc.pid,
                    "updated_at": self._now_iso(),
                })
                self._write_codex_status(status_path, running_status)

                while True:
                    elapsed = time.monotonic() - start_time
                    remaining = max(float(attempt["timeout"]) - elapsed, 0.0)
                    if remaining <= 0:
                        _terminate_codex_process_group(proc)
                        timeout_status = dict(running_status)
                        timeout_status["heartbeats_sent"] = heartbeats_sent
                        timeout_status, final_stdout, final_stderr = _finalize_timeout_status(
                            proc,
                            timeout_status,
                            elapsed,
                            last_stdout,
                            last_stderr,
                        )
                        rescued_output = _maybe_rescue_generated_output(timeout_status, final_stdout, final_stderr)
                        if rescued_output is not None:
                            return rescued_output
                        raise subprocess.TimeoutExpired(
                            cmd=cmd,
                            timeout=int(attempt["timeout"]),
                            output=final_stdout,
                            stderr=final_stderr,
                        )

                    timeout_chunk = remaining
                    if heartbeat_interval > 0:
                        timeout_chunk = min(timeout_chunk, heartbeat_interval)

                    try:
                        last_stdout, last_stderr = proc.communicate(communicate_input, timeout=timeout_chunk)
                        last_stdout = self._coerce_text_buffer(last_stdout)
                        last_stderr = self._coerce_text_buffer(last_stderr)
                        break
                    except subprocess.TimeoutExpired as exc:
                        communicate_input = None
                        heartbeats_sent += 1
                        elapsed = time.monotonic() - start_time
                        last_stdout = self._coerce_text_buffer(exc.output) or last_stdout or ""
                        last_stderr = self._coerce_text_buffer(exc.stderr) or last_stderr or ""
                        heartbeat_status = dict(running_status)
                        heartbeat_status.update({
                            "state": "running",
                            "heartbeats_sent": heartbeats_sent,
                            "elapsed_seconds": round(elapsed, 1),
                            "updated_at": self._now_iso(),
                            "last_heartbeat_at": self._now_iso(),
                            "stdout_chars": len(last_stdout),
                            "stderr_chars": len(last_stderr),
                            "output_file_exists": bool(generated_path and generated_path.exists()),
                        })
                        self._write_codex_status(status_path, heartbeat_status)
                        running_status = heartbeat_status
                        logger.info(
                            "Codex CLI heartbeat attempt %d/%d pid=%s elapsed=%.1fs/%ss workdir=%s output_file=%s exists=%s",
                            attempt_num,
                            len(attempt_plan),
                            proc.pid,
                            elapsed,
                            int(attempt["timeout"]),
                            resolved_workdir,
                            generated_path.name if generated_path is not None else "<last-message>",
                            bool(generated_path and generated_path.exists()),
                        )
                        if elapsed >= float(attempt["timeout"]):
                            _terminate_codex_process_group(proc)
                            timeout_status, final_stdout, final_stderr = _finalize_timeout_status(
                                proc,
                                heartbeat_status,
                                elapsed,
                                last_stdout,
                                last_stderr,
                            )
                            rescued_output = _maybe_rescue_generated_output(timeout_status, final_stdout, final_stderr)
                            if rescued_output is not None:
                                return rescued_output
                            raise subprocess.TimeoutExpired(
                                cmd=cmd,
                                timeout=int(attempt["timeout"]),
                                output=final_stdout,
                                stderr=final_stderr,
                            )

                elapsed = time.monotonic() - start_time
                finished_at = self._now_iso()

                if proc.returncode != 0:
                    err = (last_stderr or last_stdout or "").strip()
                    msg = err[:500] if err else "unknown codex cli error"
                    error_status = dict(running_status)
                    error_status.update({
                        "state": "error",
                        "heartbeats_sent": heartbeats_sent,
                        "elapsed_seconds": round(elapsed, 1),
                        "updated_at": finished_at,
                        "completed_at": finished_at,
                        "stdout_chars": len(last_stdout or ""),
                        "stderr_chars": len(last_stderr or ""),
                        "output_file_exists": bool(generated_path and generated_path.exists()),
                        "error": msg,
                    })
                    self._write_codex_status(status_path, error_status)
                    runtime_error = RuntimeError(
                        "Codex CLI failed. Ensure `codex login status` is authenticated. "
                        f"Details: {msg}"
                    )
                    if (
                        self._is_transient_codex_error_message(msg)
                        and attempt_num < len(attempt_plan)
                    ):
                        last_runtime_error = runtime_error
                        backoff_seconds = transient_error_backoff * attempt_num if transient_error_backoff > 0 else 0
                        logger.warning(
                            "Codex CLI transient failure on attempt %d/%d (model=%s). Retrying in %.1fs. Details: %s",
                            attempt_num,
                            len(attempt_plan),
                            attempt["model"],
                            backoff_seconds,
                            msg,
                        )
                        if backoff_seconds > 0:
                            time.sleep(backoff_seconds)
                        continue
                    raise runtime_error

                success_status = dict(running_status)
                success_status.update({
                    "state": "completed",
                    "heartbeats_sent": heartbeats_sent,
                    "elapsed_seconds": round(elapsed, 1),
                    "updated_at": finished_at,
                    "completed_at": finished_at,
                    "stdout_chars": len(last_stdout or ""),
                    "stderr_chars": len(last_stderr or ""),
                    "output_file_exists": bool(generated_path and generated_path.exists()),
                })
                self._write_codex_status(status_path, success_status)

                if output_file_path:
                    if not generated_path.exists():
                        raise RuntimeError(
                            f"Codex CLI did not create expected file: {generated_path}"
                        )
                    return generated_path.read_text(encoding="utf-8").strip()

                try:
                    with open(output_path, encoding="utf-8") as f:
                        output = f.read().strip()
                except Exception:
                    output = ""
                if not output:
                    output = (last_stdout or "").strip()
                if not output:
                    raise RuntimeError("Codex CLI returned empty output")
                return output
            except subprocess.TimeoutExpired as exc:
                last_timeout_error = exc
                logger.warning(
                    "Codex CLI timed out on attempt %d/%d after %ss (model=%s, effort=%s, prompt_chars=%d)",
                    attempt_num,
                    len(attempt_plan),
                    attempt["timeout"],
                    attempt["model"],
                    attempt["effort"],
                    len(full_prompt),
                )
                if attempt_num >= len(attempt_plan):
                    raise
            finally:
                try:
                    os.unlink(output_path)
                except OSError:
                    pass
                if schema_path is not None:
                    try:
                        os.unlink(schema_path)
                    except OSError:
                        pass

        if last_timeout_error is not None:
            raise last_timeout_error
        if last_runtime_error is not None:
            raise last_runtime_error
        raise RuntimeError("Codex CLI call failed without a captured error")

    # ------------------------------------------------------------------
    # OpenAI API backend (recommended default)
    # ------------------------------------------------------------------

    def _call_openai_api(
        self,
        prompt: str,
        system: str | None,
        model_override: str | None = None,
    ) -> str:
        import httpx

        openai_cfg = provider_settings(self.cfg, "openai")
        api_key = openai_cfg["api_key"]
        if not api_key:
            raise ValueError(
                "OpenAI API key not set. Set OPENAI_API_KEY env var or configure "
                "llm.openai.api_key in config.yaml"
            )

        model = model_override or openai_cfg.get("model", "gpt-4.1")
        base_url = openai_cfg.get("base_url", "https://api.openai.com/v1").rstrip("/")
        max_tokens = openai_cfg.get("max_tokens", 8192)
        temperature = openai_cfg.get("temperature")

        input_messages: list[dict[str, str]] = []
        if system:
            input_messages.append({"role": "system", "content": system})
        input_messages.append({"role": "user", "content": prompt})

        headers = {
            "Authorization": f"Bearer {api_key}",
            "content-type": "application/json",
        }

        responses_body: dict[str, Any] = {
            "model": model,
            "input": input_messages,
        }
        if max_tokens is not None:
            responses_body["max_output_tokens"] = max_tokens
        if temperature is not None:
            responses_body["temperature"] = temperature

        last_error = "unknown openai responses error"
        for attempt in range(1, 4):
            try:
                resp = httpx.post(
                    f"{base_url}/responses",
                    headers=headers,
                    json=responses_body,
                    timeout=300,
                )
                if resp.is_success:
                    data = resp.json()
                    self._record_usage(data)
                    text = self._extract_openai_responses_text(data)
                    if text:
                        return text
                    logger.warning("OpenAI responses endpoint returned empty text, trying chat completions")
                    break

                last_error = f"responses endpoint failed ({resp.status_code}): {resp.text[:300]}"
                logger.warning("OpenAI responses attempt %d/3 failed: %s", attempt, last_error)
                if resp.status_code < 500 and resp.status_code != 429:
                    break
            except httpx.HTTPError as exc:
                last_error = str(exc)[:300] or exc.__class__.__name__
                logger.warning("OpenAI responses attempt %d/3 raised %s", attempt, last_error)

            if attempt < 3:
                time.sleep(min(2 ** (attempt - 1), 4))

        chat_body: dict[str, Any] = {
            "model": model,
            "messages": input_messages,
        }
        if max_tokens is not None:
            chat_body["max_tokens"] = max_tokens
        if temperature is not None:
            chat_body["temperature"] = temperature

        last_chat_error = last_error
        for attempt in range(1, 4):
            try:
                resp = httpx.post(
                    f"{base_url}/chat/completions",
                    headers=headers,
                    json=chat_body,
                    timeout=300,
                )
                if resp.is_success:
                    break
                last_chat_error = f"chat completions failed ({resp.status_code}): {resp.text[:300]}"
                logger.warning("OpenAI chat attempt %d/3 failed: %s", attempt, last_chat_error)
                if resp.status_code < 500 and resp.status_code != 429:
                    break
            except httpx.HTTPError as exc:
                last_chat_error = str(exc)[:300] or exc.__class__.__name__
                logger.warning("OpenAI chat attempt %d/3 raised %s", attempt, last_chat_error)

            if attempt < 3:
                time.sleep(min(2 ** (attempt - 1), 4))
        else:
            raise RuntimeError(f"OpenAI API request failed: {last_chat_error}")

        if not resp.is_success:
            raise RuntimeError(f"OpenAI API request failed: {last_chat_error}")
        data = resp.json()
        self._record_usage(data)
        text = self._extract_openai_chat_text(data)
        if not text:
            raise RuntimeError("OpenAI API returned no text content")
        return text

    @staticmethod
    def _extract_openai_responses_text(data: dict[str, Any]) -> str:
        output_text = data.get("output_text")
        if isinstance(output_text, str) and output_text.strip():
            return output_text.strip()

        parts: list[str] = []
        for item in data.get("output", []):
            if not isinstance(item, dict):
                continue
            content = item.get("content", [])
            if not isinstance(content, list):
                continue
            for chunk in content:
                if not isinstance(chunk, dict):
                    continue
                text = chunk.get("text")
                if isinstance(text, str) and text.strip():
                    parts.append(text.strip())

        return "\n".join(parts).strip()

    @staticmethod
    def _extract_openai_chat_text(data: dict[str, Any]) -> str:
        choices = data.get("choices", [])
        if not choices:
            return ""
        content = choices[0].get("message", {}).get("content")
        if isinstance(content, str):
            return content.strip()
        if isinstance(content, list):
            parts: list[str] = []
            for chunk in content:
                if not isinstance(chunk, dict):
                    continue
                text = chunk.get("text")
                if isinstance(text, str) and text.strip():
                    parts.append(text.strip())
            return "\n".join(parts).strip()
        return ""

    # ------------------------------------------------------------------
    # Anthropic API backend (optional)
    # ------------------------------------------------------------------

    def _api_request(self, provider: str, suffix: str, body: dict[str, Any], *, anthropic: bool = False) -> dict:
        import httpx

        settings = provider_settings(self.cfg, provider)
        preset = API_PROVIDERS[provider]
        key = settings["api_key"]
        if not key and preset.key_vars:
            raise ValueError(f"{preset.label} API key is missing. Set {' or '.join(preset.key_vars)}.")
        headers = (
            {"x-api-key": key, "anthropic-version": "2023-06-01"}
            if anthropic else ({"Authorization": f"Bearer {key}"} if key else {})
        )
        endpoint = f"{settings['base_url'].rstrip('/')}/{suffix}"
        for attempt in range(3):
            try:
                response = httpx.post(endpoint, headers=headers, json=body, timeout=settings.get("timeout", 300))
            except httpx.HTTPError as exc:
                raise RuntimeError(f"{preset.label} API connection failed ({type(exc).__name__}).") from None
            if response.is_success:
                data = response.json()
                self._record_usage(data)
                return data
            status = response.status_code
            if attempt < 2 and (status == 429 or status >= 500):
                time.sleep(2 ** attempt)
                continue
            raise RuntimeError(f"{preset.label} API rejected model {body['model']} (HTTP {status}).")
        raise RuntimeError(f"{preset.label} API request failed.")

    def _call_chat_api(self, provider: str, prompt: str, system: str | None, model_override: str | None) -> str:
        settings = provider_settings(self.cfg, provider)
        model = model_override or settings["model"]
        messages = [{"role": "user", "content": prompt}]
        if system:
            messages.insert(0, {"role": "system", "content": system})
        body = {"model": model, "messages": messages, "max_tokens": settings.get("max_tokens", 8192)}
        if provider == "deepseek" and model == "deepseek-flash":
            body["thinking"] = {"type": settings.get("thinking", "disabled")}
        if "temperature" in settings:
            body["temperature"] = settings["temperature"]
        text = self._extract_openai_chat_text(self._api_request(provider, "chat/completions", body))
        if not text:
            raise RuntimeError(f"{API_PROVIDERS[provider].label} returned no text for model {model}.")
        return text

    def _call_anthropic_api(
        self,
        prompt: str,
        system: str | None,
        model_override: str | None = None,
    ) -> str:
        settings = provider_settings(self.cfg, "anthropic")
        model = model_override or settings["model"]
        messages = [{"role": "user", "content": prompt}]
        body: dict[str, Any] = {
            "model": model,
            "max_tokens": settings.get("max_tokens", 8192),
            "messages": messages,
        }
        if system:
            body["system"] = system

        data = self._api_request("anthropic", "messages", body, anthropic=True)
        text = "\n".join(
            item["text"] for item in data.get("content", [])
            if isinstance(item, dict) and item.get("type") == "text" and isinstance(item.get("text"), str)
        ).strip()
        if not text:
            raise RuntimeError(f"Anthropic Claude returned no text for model {model}.")
        return text

    # ------------------------------------------------------------------
    # Ollama backend (optional local)
    # ------------------------------------------------------------------

    def _call_ollama(
        self,
        prompt: str,
        system: str | None,
        model_override: str | None = None,
    ) -> str:
        import httpx

        base = self.cfg["ollama"]["base_url"]
        model = model_override or self.cfg["ollama"]["model"]
        body: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "stream": False,
        }
        if system:
            body["system"] = system

        resp = httpx.post(f"{base}/api/generate", json=body, timeout=300)
        resp.raise_for_status()
        return resp.json()["response"]
