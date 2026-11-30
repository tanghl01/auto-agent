"""Domain smoke contract runner for ARA ecosystem labs."""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
import time
from dataclasses import dataclass
from typing import Any, Callable

from ara.domain_context import repo_root
from ara.labs.onboarding import build_onboarding_plan
from ara.labs.registry import LabRegistry


DEFAULT_SMOKE_TIMEOUT_SECONDS = 20.0
MAX_CAPTURED_OUTPUT_CHARS = 2000
TERMINAL_LAB_STATUSES = ("passed", "failed", "blocked", "missing")


@dataclass(frozen=True)
class CommandExecution:
    """Captured output from a shell command smoke check."""

    exit_code: int | None
    stdout: str = ""
    stderr: str = ""
    duration_seconds: float = 0.0
    timed_out: bool = False


CommandRunner = Callable[[str, float], CommandExecution]


def run_domain_smoke_contracts(
    registry: LabRegistry,
    lab_id: str | None = None,
    *,
    timeout_seconds: float = DEFAULT_SMOKE_TIMEOUT_SECONDS,
    command_runner: CommandRunner | None = None,
) -> dict[str, Any]:
    """Run short, side-effect-free smoke checks derived from the onboarding plan."""
    plan = build_onboarding_plan(registry)
    target_lab_id = _canonical_target_lab_id(registry, lab_id) if lab_id else None
    runner = command_runner or _run_shell_command
    labs: list[dict[str, Any]] = []

    for lab_plan in plan["labs"]:
        if target_lab_id and lab_plan["lab_id"] != target_lab_id:
            continue
        labs.append(_run_lab_smoke_contract(lab_plan, timeout_seconds=timeout_seconds, command_runner=runner))

    if target_lab_id and not labs:
        raise ValueError(f"Unknown lab id `{lab_id}`.")

    return {
        "schema_version": "ara.domain_smoke_contracts.v1",
        "mode": "default-short-side-effect-free",
        "source_schema_version": plan["schema_version"],
        "order": [lab["lab_id"] for lab in labs],
        "status": "passed" if labs and all(lab["status"] == "passed" for lab in labs) else "reported",
        "summary": _summarize_labs(labs),
        "labs": labs,
    }


def _run_lab_smoke_contract(
    lab_plan: dict[str, Any],
    *,
    timeout_seconds: float,
    command_runner: CommandRunner,
) -> dict[str, Any]:
    checks = _preflight_checks(lab_plan)
    commands = _command_checks(lab_plan, timeout_seconds=timeout_seconds, command_runner=command_runner)
    executable_results = [check for check in commands if check.get("executed")]
    status = _lab_status(lab_plan, checks, executable_results)

    return {
        "lab_id": lab_plan["lab_id"],
        "display_name": lab_plan["display_name"],
        "status": status,
        "repo_path": lab_plan.get("path"),
        "path": lab_plan.get("path"),
        "manifest_path": lab_plan.get("manifest_path"),
        "manifest_found": lab_plan.get("manifest_found", False),
        "expected_result_bundle_type": lab_plan.get("expected_result_bundle_type"),
        "manifest_bundle_types": list(lab_plan.get("manifest_bundle_types", [])),
        "registry_status": lab_plan.get("registry_status"),
        "onboarding_status": lab_plan.get("status"),
        "smoke_commands": list(lab_plan.get("smoke_commands", [])),
        "checks": checks,
        "command_checks": commands,
        "errors": list(lab_plan.get("errors", [])),
        "blocked_reasons": list(lab_plan.get("blocked_reasons", [])),
    }


def _preflight_checks(lab_plan: dict[str, Any]) -> list[dict[str, Any]]:
    path = lab_plan.get("path")
    manifest_path = lab_plan.get("manifest_path")
    expected_bundle = str(lab_plan.get("expected_result_bundle_type") or "")
    manifest_bundle_types = list(lab_plan.get("manifest_bundle_types", []))
    checks: list[dict[str, Any]] = []

    if lab_plan.get("status") == "missing":
        checks.append(
            {
                "name": "repository_path",
                "kind": "repository",
                "status": "missing",
                "path": path,
                "message": "No repository path candidate exists.",
            }
        )
        return checks

    checks.append(
        {
            "name": "repository_path",
            "kind": "repository",
            "status": "passed",
            "path": path,
            "message": "Repository path exists.",
        }
    )

    registry = lab_plan.get("registry", {})
    if not lab_plan.get("manifest_found") or not registry.get("valid"):
        checks.append(
            {
                "name": "manifest",
                "kind": "manifest",
                "status": "blocked",
                "path": manifest_path,
                "message": "Required research_lab.yaml manifest is missing or invalid.",
                "errors": list(registry.get("errors", [])),
            }
        )
        return checks

    checks.append(
        {
            "name": "manifest",
            "kind": "manifest",
            "status": "passed",
            "path": manifest_path,
            "message": "Manifest exists and validates.",
        }
    )

    if expected_bundle and expected_bundle in manifest_bundle_types:
        bundle_status = "passed"
        message = "Manifest declares the expected result bundle type."
    else:
        bundle_status = "blocked"
        message = "Manifest does not declare the expected result bundle type."
    checks.append(
        {
            "name": "result_bundle_type",
            "kind": "manifest_bundle_type",
            "status": bundle_status,
            "expected": expected_bundle,
            "manifest_bundle_types": manifest_bundle_types,
            "message": message,
        }
    )
    return checks


def _command_checks(
    lab_plan: dict[str, Any],
    *,
    timeout_seconds: float,
    command_runner: CommandRunner,
) -> list[dict[str, Any]]:
    commands = list(lab_plan.get("smoke_commands", []))
    checks: list[dict[str, Any]] = []
    preflight_ready = lab_plan.get("status") == "ready"

    for command in commands:
        if _is_internal_inspect_command(command):
            status = "passed" if preflight_ready else str(lab_plan.get("status") or "blocked")
            checks.append(
                {
                    "name": "ara_labs_inspect",
                    "kind": "internal_cli_contract",
                    "command": command,
                    "status": status,
                    "executed": False,
                    "side_effect_free": True,
                    "reason": "Covered by registry and manifest preflight checks in this process.",
                }
            )
            continue

        runnable, reason = _default_command_policy(command)
        if not preflight_ready:
            checks.append(
                {
                    "name": "planned_command",
                    "kind": "command",
                    "command": command,
                    "status": "skipped",
                    "executed": False,
                    "side_effect_free": runnable,
                    "reason": "Lab preflight is not ready; command was not executed.",
                }
            )
            continue
        if not runnable:
            checks.append(
                {
                    "name": "planned_command",
                    "kind": "command",
                    "command": command,
                    "status": "skipped",
                    "executed": False,
                    "side_effect_free": False,
                    "reason": reason,
                }
            )
            continue

        checks.append(_execute_command_check(command, timeout_seconds=timeout_seconds, command_runner=command_runner))

    return checks


def _execute_command_check(
    command: str,
    *,
    timeout_seconds: float,
    command_runner: CommandRunner,
) -> dict[str, Any]:
    try:
        execution = command_runner(command, timeout_seconds)
        status = "passed" if execution.exit_code == 0 and not execution.timed_out else "failed"
        reason = "" if status == "passed" else _failure_reason(execution)
        return {
            "name": "command",
            "kind": "command",
            "command": command,
            "status": status,
            "executed": True,
            "side_effect_free": True,
            "exit_code": execution.exit_code,
            "timed_out": execution.timed_out,
            "timeout_seconds": timeout_seconds,
            "duration_seconds": round(execution.duration_seconds, 3),
            "stdout": _truncate(execution.stdout),
            "stderr": _truncate(execution.stderr),
            "reason": reason,
        }
    except Exception as exc:  # pragma: no cover - defensive path for unusual local runners
        return {
            "name": "command",
            "kind": "command",
            "command": command,
            "status": "failed",
            "executed": True,
            "side_effect_free": True,
            "exit_code": None,
            "timed_out": False,
            "timeout_seconds": timeout_seconds,
            "duration_seconds": 0.0,
            "stdout": "",
            "stderr": "",
            "reason": str(exc),
        }


def _run_shell_command(command: str, timeout_seconds: float) -> CommandExecution:
    start = time.monotonic()
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    working_directory = repo_root()
    argv = command
    shell = True
    prefix, separator, check = command.partition(" && ")
    if separator and prefix.startswith("cd ") and check.startswith("python3 "):
        working_directory = prefix[3:].strip().strip("'").strip('"')
        argv = [sys.executable, *shlex.split(check.removeprefix("python3 "))]
        shell = False
    try:
        completed = subprocess.run(
            argv,
            cwd=working_directory,
            shell=shell,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            env=env,
        )
        return CommandExecution(
            exit_code=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
            duration_seconds=time.monotonic() - start,
            timed_out=False,
        )
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else str(exc.stdout or "")
        stderr = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else str(exc.stderr or "")
        return CommandExecution(
            exit_code=None,
            stdout=stdout,
            stderr=stderr,
            duration_seconds=time.monotonic() - start,
            timed_out=True,
        )


def _default_command_policy(command: str) -> tuple[bool, str]:
    normalized = " ".join(command.strip().split())
    if " bundles validate " in normalized:
        return False, "Default smoke mode does not run generated-bundle validation."
    if " run " in normalized and " --out " in normalized:
        return False, "Default smoke mode does not start lab run commands."
    if normalized.endswith(" --help") or " --help " in normalized:
        return True, ""
    if normalized.endswith(" tools list"):
        return True, ""
    return False, "Command is not in the default short side-effect-free allowlist."


def _is_internal_inspect_command(command: str) -> bool:
    return "python3 -m ara labs inspect " in " ".join(command.strip().split())


def _lab_status(
    lab_plan: dict[str, Any],
    checks: list[dict[str, Any]],
    executable_results: list[dict[str, Any]],
) -> str:
    if any(check["status"] == "missing" for check in checks):
        return "missing"
    if any(check["status"] == "blocked" for check in checks):
        return "blocked"
    if any(check["status"] == "failed" for check in executable_results):
        return "failed"
    if lab_plan.get("status") == "ready":
        return "passed"
    return str(lab_plan.get("status") or "blocked")


def _summarize_labs(labs: list[dict[str, Any]]) -> dict[str, int]:
    summary = {"total": len(labs)}
    for status in TERMINAL_LAB_STATUSES:
        summary[status] = sum(1 for lab in labs if lab["status"] == status)
    return summary


def _canonical_target_lab_id(registry: LabRegistry, lab_id: str) -> str:
    entry = registry.inspect(lab_id)
    return entry.lab_id


def _failure_reason(execution: CommandExecution) -> str:
    if execution.timed_out:
        return "Command timed out."
    return f"Command exited with status {execution.exit_code}."


def _truncate(value: str) -> str:
    if len(value) <= MAX_CAPTURED_OUTPUT_CHARS:
        return value
    return value[:MAX_CAPTURED_OUTPUT_CHARS] + "\n[truncated]"
