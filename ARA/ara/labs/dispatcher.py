"""Manifest-driven domain lab dispatch.

ARA owns the dispatch boundary only. Domain repositories expose a
``research_lab.yaml`` manifest; this module reads that manifest, resolves a
small safe command surface, and optionally executes short commands without
importing domain package internals.
"""

from __future__ import annotations

import os
import shlex
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from ara.labs.registry import LabEntry


DISPATCH_SCHEMA_VERSION = "ara.manifest_dispatch.v1"
DEFAULT_DISPATCH_TIMEOUT_SECONDS = 20.0
MAX_CAPTURED_OUTPUT_CHARS = 2000
DEFAULT_BUNDLE_EXECUTION_TIMEOUT_SECONDS = 60.0


@dataclass(frozen=True)
class DispatchRequest:
    lab_id: str
    goal: str
    mode: str | None = None
    command_name: str = "agent-run"


@dataclass(frozen=True)
class DispatchExecution:
    """Captured result from an executed dispatch command."""

    exit_code: int | None
    stdout: str = ""
    stderr: str = ""
    duration_seconds: float = 0.0
    timed_out: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "exit_code": self.exit_code,
            "stdout": _truncate(self.stdout),
            "stderr": _truncate(self.stderr),
            "duration_seconds": round(self.duration_seconds, 3),
            "timed_out": self.timed_out,
        }


@dataclass(frozen=True)
class ManifestCommand:
    """A command resolved from ``research_lab.yaml`` and policy checks."""

    name: str
    argv: list[str]
    cwd: Path
    source: str
    side_effect_free: bool
    description: str = ""

    @property
    def command(self) -> str:
        return shlex.join(self.argv)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "argv": list(self.argv),
            "command": self.command,
            "cwd": str(self.cwd),
            "source": self.source,
            "side_effect_free": self.side_effect_free,
            "description": self.description,
        }


@dataclass(frozen=True)
class CommandResolution:
    """Policy-checked command resolution details."""

    command: ManifestCommand | None
    checks: list[dict[str, Any]]
    errors: list[str]
    blocked_reasons: list[str]

    @property
    def allowed(self) -> bool:
        return self.command is not None and not self.blocked_reasons and not self.errors


CommandRunner = Callable[[list[str], Path, float], DispatchExecution]


def build_agent_command(entry: LabEntry, request: DispatchRequest) -> list[str]:
    """Build a conservative domain-agent command from a manifest entrypoint."""
    if not entry.valid:
        raise ValueError(f"Lab `{entry.lab_id}` is not valid for dispatch.")
    if not entry.manifest:
        raise ValueError(f"Lab `{entry.lab_id}` has no loaded manifest.")
    entrypoints = entry.manifest.agent_entrypoints
    if not entrypoints:
        raise ValueError(f"Lab `{entry.lab_id}` does not declare an agent CLI entrypoint.")
    command = shlex.split(entrypoints[0])
    command.extend(["run", "--goal", request.goal])
    if request.mode:
        command.extend(["--mode", request.mode])
    return command


def dispatch_lab_command(
    entry: LabEntry,
    *,
    command_name: str = "smoke",
    dry_run: bool = True,
    timeout_seconds: float = DEFAULT_DISPATCH_TIMEOUT_SECONDS,
    command_runner: CommandRunner | None = None,
) -> dict[str, Any]:
    """Resolve and optionally run a command through a lab manifest.

    ``dry_run`` never starts the external lab process. It still validates the
    repository path, manifest, command policy, and safety classification so the
    caller receives the same structured ``missing``/``blocked``/``passed``
    status surface as a real dispatch attempt.
    """

    checks: list[dict[str, Any]] = []
    errors: list[str] = list(entry.errors)
    blocked_reasons: list[str] = []
    resolution = CommandResolution(command=None, checks=[], errors=[], blocked_reasons=[])
    execution: DispatchExecution | None = None

    repo_status = _repository_check(entry)
    checks.append(repo_status)
    if repo_status["status"] == "missing":
        return _dispatch_payload(
            entry=entry,
            command_name=command_name,
            dry_run=dry_run,
            status="missing",
            message="Lab repository path is missing.",
            checks=checks,
            resolution=resolution,
            errors=errors,
            blocked_reasons=[str(repo_status["message"])],
            execution=None,
        )

    manifest_status = _manifest_check(entry)
    checks.append(manifest_status)
    if manifest_status["status"] == "blocked":
        blocked_reasons.append(str(manifest_status["message"]))
        blocked_reasons.extend(str(error) for error in manifest_status.get("errors", []))
        return _dispatch_payload(
            entry=entry,
            command_name=command_name,
            dry_run=dry_run,
            status="blocked",
            message="Lab manifest is missing or invalid.",
            checks=checks,
            resolution=resolution,
            errors=errors,
            blocked_reasons=_dedupe(blocked_reasons),
            execution=None,
        )

    resolution = resolve_manifest_command(entry, command_name)
    checks.extend(resolution.checks)
    errors.extend(resolution.errors)
    blocked_reasons.extend(resolution.blocked_reasons)
    if not resolution.allowed:
        return _dispatch_payload(
            entry=entry,
            command_name=command_name,
            dry_run=dry_run,
            status="blocked",
            message="Requested lab command is not safe to dispatch.",
            checks=checks,
            resolution=resolution,
            errors=_dedupe(errors),
            blocked_reasons=_dedupe(blocked_reasons),
            execution=None,
        )

    if dry_run:
        return _dispatch_payload(
            entry=entry,
            command_name=command_name,
            dry_run=True,
            status="passed",
            message="Dry-run dispatch resolved a manifest-approved command.",
            checks=checks,
            resolution=resolution,
            errors=_dedupe(errors),
            blocked_reasons=_dedupe(blocked_reasons),
            execution=None,
        )

    command = resolution.command
    if command is None:  # pragma: no cover - guarded by resolution.allowed
        blocked_reasons.append("No command was resolved.")
    elif not command.side_effect_free:
        blocked_reasons.append("Command is not classified as side-effect-free for default dispatch.")

    if blocked_reasons:
        return _dispatch_payload(
            entry=entry,
            command_name=command_name,
            dry_run=False,
            status="blocked",
            message="Dispatch is blocked by command safety policy.",
            checks=checks,
            resolution=resolution,
            errors=_dedupe(errors),
            blocked_reasons=_dedupe(blocked_reasons),
            execution=None,
        )

    runner = command_runner or _run_subprocess_command
    execution = runner(command.argv, command.cwd, timeout_seconds)
    status = "passed" if execution.exit_code == 0 and not execution.timed_out else "failed"
    if status == "failed":
        errors.append(_execution_failure_reason(execution))
    return _dispatch_payload(
        entry=entry,
        command_name=command_name,
        dry_run=False,
        status=status,
        message="Lab command executed successfully." if status == "passed" else "Lab command failed.",
        checks=checks,
        resolution=resolution,
        errors=_dedupe(errors),
        blocked_reasons=_dedupe(blocked_reasons),
        execution=execution,
    )


def dispatch_lab_bundle_command(
    entry: LabEntry,
    *,
    mode: str | None,
    output_dir: str | Path,
    task_package_path: str | Path | None = None,
    source_bundle_path: str | Path | None = None,
    dry_run: bool = False,
    timeout_seconds: float = DEFAULT_BUNDLE_EXECUTION_TIMEOUT_SECONDS,
    command_runner: CommandRunner | None = None,
) -> dict[str, Any]:
    """Resolve and optionally run a manifest-approved bundle producer.

    This is the non-dry-run dispatch surface used by ARA's bundle-backed
    pipeline. It remains intentionally narrow: ARA does not import lab
    internals, and the first production profile is the deterministic AIRA smoke
    benchmark. The command still has to match the lab manifest allowlist and
    safety metadata before execution.
    """

    checks: list[dict[str, Any]] = []
    errors: list[str] = list(entry.errors)
    blocked_reasons: list[str] = []
    resolution = CommandResolution(command=None, checks=[], errors=[], blocked_reasons=[])
    execution: DispatchExecution | None = None

    repo_status = _repository_check(entry)
    checks.append(repo_status)
    if repo_status["status"] == "missing":
        return _bundle_dispatch_payload(
            entry=entry,
            mode=mode,
            output_dir=output_dir,
            dry_run=dry_run,
            status="missing",
            message="Lab repository path is missing.",
            checks=checks,
            resolution=resolution,
            errors=errors,
            blocked_reasons=[str(repo_status["message"])],
            execution=None,
        )

    manifest_status = _manifest_check(entry)
    checks.append(manifest_status)
    if manifest_status["status"] == "blocked":
        blocked_reasons.append(str(manifest_status["message"]))
        blocked_reasons.extend(str(error) for error in manifest_status.get("errors", []))
        return _bundle_dispatch_payload(
            entry=entry,
            mode=mode,
            output_dir=output_dir,
            dry_run=dry_run,
            status="blocked",
            message="Lab manifest is missing or invalid.",
            checks=checks,
            resolution=resolution,
            errors=errors,
            blocked_reasons=_dedupe(blocked_reasons),
            execution=None,
        )

    resolution = resolve_bundle_execution_command(
        entry,
        mode=mode,
        output_dir=output_dir,
        task_package_path=task_package_path,
        source_bundle_path=source_bundle_path,
    )
    checks.extend(resolution.checks)
    errors.extend(resolution.errors)
    blocked_reasons.extend(resolution.blocked_reasons)
    if not resolution.allowed:
        return _bundle_dispatch_payload(
            entry=entry,
            mode=mode,
            output_dir=output_dir,
            dry_run=dry_run,
            status="blocked",
            message="Requested bundle execution command is not safe to dispatch.",
            checks=checks,
            resolution=resolution,
            errors=_dedupe(errors),
            blocked_reasons=_dedupe(blocked_reasons),
            execution=None,
        )

    if dry_run:
        return _bundle_dispatch_payload(
            entry=entry,
            mode=mode,
            output_dir=output_dir,
            dry_run=True,
            status="passed",
            message="Dry-run bundle dispatch resolved a manifest-approved local command.",
            checks=checks,
            resolution=resolution,
            errors=_dedupe(errors),
            blocked_reasons=_dedupe(blocked_reasons),
            execution=None,
        )

    command = resolution.command
    if command is None:  # pragma: no cover - guarded by resolution.allowed
        blocked_reasons.append("No bundle execution command was resolved.")
    if blocked_reasons:
        return _bundle_dispatch_payload(
            entry=entry,
            mode=mode,
            output_dir=output_dir,
            dry_run=False,
            status="blocked",
            message="Bundle execution is blocked by command safety policy.",
            checks=checks,
            resolution=resolution,
            errors=_dedupe(errors),
            blocked_reasons=_dedupe(blocked_reasons),
            execution=None,
        )

    runner = command_runner or _run_subprocess_command
    execution = runner(command.argv, command.cwd, timeout_seconds)
    status = "passed" if execution.exit_code == 0 and not execution.timed_out else "failed"
    if status == "failed":
        errors.append(_execution_failure_reason(execution))
    return _bundle_dispatch_payload(
        entry=entry,
        mode=mode,
        output_dir=output_dir,
        dry_run=False,
        status=status,
        message="Lab bundle command executed successfully." if status == "passed" else "Lab bundle command failed.",
        checks=checks,
        resolution=resolution,
        errors=_dedupe(errors),
        blocked_reasons=_dedupe(blocked_reasons),
        execution=execution,
    )


def resolve_manifest_command(entry: LabEntry, command_name: str) -> CommandResolution:
    """Resolve a named lab command and apply manifest allow/deny policy."""

    errors: list[str] = []
    blocked_reasons: list[str] = []
    checks: list[dict[str, Any]] = []
    command_key = str(command_name or "").strip()
    if not command_key:
        errors.append("Command name is required.")
        return CommandResolution(command=None, checks=checks, errors=errors, blocked_reasons=blocked_reasons)
    if not entry.manifest or not entry.path:
        errors.append(f"Lab `{entry.lab_id}` has no loaded manifest.")
        return CommandResolution(command=None, checks=checks, errors=errors, blocked_reasons=blocked_reasons)

    command = _named_manifest_command(entry, command_key)
    if command is None:
        command = _default_manifest_command(entry, command_key)
    if command is None:
        blocked_reasons.append(f"Manifest does not define a safe `{command_key}` command.")
        checks.append(
            {
                "name": "command_resolution",
                "kind": "manifest_command",
                "status": "blocked",
                "command_name": command_key,
                "message": f"No command named `{command_key}` could be resolved from the manifest.",
            }
        )
        return CommandResolution(command=None, checks=checks, errors=errors, blocked_reasons=blocked_reasons)

    checks.append(
        {
            "name": "command_resolution",
            "kind": "manifest_command",
            "status": "passed",
            "command_name": command_key,
            "source": command.source,
            "command": command.command,
            "argv": list(command.argv),
            "cwd": str(command.cwd),
            "side_effect_free": command.side_effect_free,
            "message": "Command resolved from the lab manifest.",
        }
    )
    policy_check = _command_policy_check(entry, command)
    checks.append(policy_check)
    if policy_check["status"] != "passed":
        blocked_reasons.append(str(policy_check["message"]))

    safety_check = _command_safety_check(command)
    checks.append(safety_check)
    if safety_check["status"] != "passed":
        blocked_reasons.append(str(safety_check["message"]))

    return CommandResolution(
        command=command,
        checks=checks,
        errors=errors,
        blocked_reasons=_dedupe(blocked_reasons),
    )


def resolve_bundle_execution_command(
    entry: LabEntry,
    *,
    mode: str | None,
    output_dir: str | Path,
    task_package_path: str | Path | None = None,
    source_bundle_path: str | Path | None = None,
) -> CommandResolution:
    """Resolve an ARA-owned local bundle execution profile through manifest policy."""

    output_path = _absolute_output_dir(output_dir)
    errors: list[str] = []
    blocked_reasons: list[str] = []
    checks: list[dict[str, Any]] = []
    command = _bundle_execution_command(
        entry,
        mode=mode,
        output_dir=output_path,
        task_package_path=task_package_path,
        source_bundle_path=source_bundle_path,
    )
    if command is None:
        blocked_reasons.append(
            f"No deterministic local bundle execution profile exists for lab `{entry.lab_id}` mode `{mode or 'smoke'}`."
        )
        checks.append(
            {
                "name": "bundle_execution_profile",
                "kind": "ara_bundle_execution_profile",
                "status": "blocked",
                "lab_id": entry.lab_id,
                "mode": mode or "smoke",
                "message": "ARA only enables explicit deterministic local bundle producers.",
            }
        )
        return CommandResolution(command=None, checks=checks, errors=errors, blocked_reasons=blocked_reasons)

    open_profile = command.name == "bundle-production-open"
    checks.append(
        {
            "name": "bundle_execution_profile",
            "kind": "ara_bundle_execution_profile",
            "status": "passed",
            "lab_id": entry.lab_id,
            "mode": mode or "smoke",
            "command": command.command,
            "argv": list(command.argv),
            "cwd": str(command.cwd),
            "output_dir": str(output_path),
            "message": (
                "Bundle execution command resolved from a manifest-declared open production profile."
                if open_profile
                else "Bundle execution command resolved from an ARA-owned deterministic profile."
            ),
        }
    )

    policy_check = _command_policy_check(entry, command)
    checks.append(policy_check)
    if policy_check["status"] != "passed":
        blocked_reasons.append(str(policy_check["message"]))

    safety_check = _bundle_execution_safety_check(entry, command)
    checks.append(safety_check)
    if safety_check["status"] != "passed":
        blocked_reasons.append(str(safety_check["message"]))

    return CommandResolution(
        command=command,
        checks=checks,
        errors=errors,
        blocked_reasons=_dedupe(blocked_reasons),
    )


def _repository_check(entry: LabEntry) -> dict[str, Any]:
    if not entry.found:
        return {
            "name": "repository_path",
            "kind": "repository",
            "status": "missing",
            "path": str(entry.path) if entry.path else None,
            "path_candidates": entry.path_candidates,
            "message": "No repository path candidate exists.",
        }
    return {
        "name": "repository_path",
        "kind": "repository",
        "status": "passed",
        "path": str(entry.path),
        "message": "Repository path exists.",
    }


def _manifest_check(entry: LabEntry) -> dict[str, Any]:
    if not entry.manifest_found or not entry.manifest or not entry.valid:
        return {
            "name": "manifest",
            "kind": "research_lab_manifest",
            "status": "blocked",
            "path": str(entry.manifest_path) if entry.manifest_path else None,
            "manifest_found": entry.manifest_found,
            "valid": bool(entry.manifest and entry.manifest.validation.valid),
            "errors": list(entry.errors),
            "message": "Required research_lab.yaml manifest is missing or invalid.",
        }
    return {
        "name": "manifest",
        "kind": "research_lab_manifest",
        "status": "passed",
        "path": str(entry.manifest_path),
        "manifest_found": True,
        "valid": True,
        "message": "Manifest exists and validates.",
    }


def _named_manifest_command(entry: LabEntry, command_name: str) -> ManifestCommand | None:
    manifest = entry.manifest
    if not manifest or not entry.path:
        return None

    raw_command = _lookup_manifest_command(manifest.raw, command_name)
    if raw_command is None:
        return None

    argv, metadata = _coerce_command(raw_command)
    if not argv:
        return None
    side_effect_free = metadata.get("side_effect_free")
    if side_effect_free is None:
        side_effect_free = _looks_side_effect_free(argv)
    return ManifestCommand(
        name=command_name,
        argv=argv,
        cwd=entry.path,
        source=str(metadata.get("source") or "manifest.commands"),
        side_effect_free=bool(side_effect_free),
        description=str(metadata.get("description") or ""),
    )


def _default_manifest_command(entry: LabEntry, command_name: str) -> ManifestCommand | None:
    manifest = entry.manifest
    if not manifest or not entry.path:
        return None

    if command_name in {"smoke", "help"}:
        entrypoint = _first_entrypoint(manifest.agent_entrypoints)
        if not entrypoint:
            return None
        return ManifestCommand(
            name=command_name,
            argv=[*shlex.split(entrypoint), "--help"],
            cwd=entry.path,
            source="entrypoints.agent_cli[0] + --help",
            side_effect_free=True,
            description="Default smoke dispatch uses the lab CLI help command.",
        )

    if command_name == "tools-list":
        entrypoint = _first_entrypoint(manifest.agent_entrypoints)
        if not entrypoint:
            return None
        return ManifestCommand(
            name=command_name,
            argv=[*shlex.split(entrypoint), "tools", "list"],
            cwd=entry.path,
            source="entrypoints.agent_cli[0] + tools list",
            side_effect_free=True,
            description="Default tool inventory dispatch.",
        )

    return None


def _bundle_execution_command(
    entry: LabEntry,
    *,
    mode: str | None,
    output_dir: str | Path,
    task_package_path: str | Path | None = None,
    source_bundle_path: str | Path | None = None,
) -> ManifestCommand | None:
    manifest = entry.manifest
    if not manifest or not entry.path:
        return None

    mode_key = str(mode or "smoke").strip().lower()
    entrypoint = _first_entrypoint(manifest.agent_entrypoints)
    if not entrypoint:
        return None

    produced_bundles = set(manifest.produced_bundles)
    manifest_handoff_command = _manifest_handoff_bundle_command(
        entry,
        mode_key=mode_key,
        output_dir=output_dir,
        task_package_path=task_package_path,
        source_bundle_path=source_bundle_path,
    )
    if manifest_handoff_command is not None:
        return manifest_handoff_command

    if (
        entry.lab_id == "amra"
        and "amra_result_bundle" in produced_bundles
        and mode_key in {"known-problem-smoke", "known_problem_smoke"}
    ):
        command = _amra_known_problem_smoke_command(entry, output_dir=output_dir)
        if command is not None:
            return command
        return ManifestCommand(
            name="bundle-known-problem-smoke",
            argv=[
                *shlex.split(entrypoint),
                "run-known-problem-smoke",
                "--out",
                str(Path(output_dir).expanduser()),
                "--json",
            ],
            cwd=entry.path,
            source="ara.bundle_execution_profile.amra.known_problem_smoke",
            side_effect_free=False,
            description="Run AMRA's deterministic known-problem proof smoke and emit an amra_result_bundle.",
        )

    if (
        entry.lab_id == "abra"
        and "abra_result_bundle" in produced_bundles
        and mode_key in {"replay-feasibility", "replay_feasibility", "fork-replay-smoke", "fork_replay_smoke"}
    ):
        return ManifestCommand(
            name=f"bundle-{mode_key}",
            argv=[
                *shlex.split(entrypoint),
                "agent",
                "run",
                "--mode",
                "replay-feasibility",
                "--out",
                str(Path(output_dir).expanduser()),
                "--json",
            ],
            cwd=entry.path,
            source="ara.bundle_execution_profile.abra.replay_feasibility",
            side_effect_free=False,
            description="Run ABRA's deterministic replay-feasibility evidence pass and emit an abra_result_bundle.",
        )

    if entry.lab_id == "aira" and "aira_result_bundle" in produced_bundles and mode_key in {"smoke", "fixture"}:
        return ManifestCommand(
            name=f"bundle-{mode_key}",
            argv=[
                *shlex.split(entrypoint),
                "run-fixture-benchmark",
                "--out",
                str(Path(output_dir).expanduser()),
                "--json",
            ],
            cwd=entry.path,
            source="ara.bundle_execution_profile.aira.fixture_smoke",
            side_effect_free=False,
            description="Run AIRA's deterministic fixture benchmark and emit an aira_result_bundle.",
        )

    if entry.lab_id == "aira" and "aira_result_bundle" in produced_bundles and mode_key == "local":
        return ManifestCommand(
            name="bundle-local",
            argv=[
                *shlex.split(entrypoint),
                "run-local-benchmark",
                "--out",
                str(Path(output_dir).expanduser()),
                "--json",
            ],
            cwd=entry.path,
            source="ara.bundle_execution_profile.aira.local_benchmark",
            side_effect_free=False,
            description="Run AIRA's deterministic local benchmark and emit an aira_result_bundle.",
        )

    return None


def _manifest_handoff_bundle_command(
    entry: LabEntry,
    *,
    mode_key: str,
    output_dir: str | Path,
    task_package_path: str | Path | None = None,
    source_bundle_path: str | Path | None = None,
) -> ManifestCommand | None:
    manifest = entry.manifest
    if not manifest or not entry.path:
        return None
    if not mode_key:
        return None

    bundles = manifest.raw.get("bundles")
    if not isinstance(bundles, dict):
        return None
    profiles = bundles.get("handoff_profiles")
    if not isinstance(profiles, list):
        return None

    produced_bundles = set(manifest.produced_bundles)
    for index, profile in enumerate(profiles):
        if not isinstance(profile, dict):
            continue
        dispatch = profile.get("dispatch")
        if not isinstance(dispatch, dict):
            continue
        if str(dispatch.get("lab_id") or entry.lab_id).strip() != entry.lab_id:
            continue
        if str(dispatch.get("profile") or "").strip().lower() != mode_key:
            continue
        bundle_type = str(dispatch.get("bundle_type") or "").strip()
        if bundle_type and bundle_type not in produced_bundles:
            continue
        allowed_interfaces = dispatch.get("allowed_interfaces")
        if isinstance(allowed_interfaces, list) and "research_lab.yaml" not in allowed_interfaces:
            continue
        command_template = str(profile.get("smoke_command") or "").strip()
        if not command_template:
            continue
        replacements = {
            "<bundle>": str(Path(output_dir).expanduser()),
            "<task>": str(Path(task_package_path).expanduser()) if task_package_path is not None else "<task>",
            "<source_bundle>": (
                str(Path(source_bundle_path).expanduser()) if source_bundle_path is not None else "<source_bundle>"
            ),
        }
        command_text = command_template
        if source_bundle_path is None:
            command_text = command_text.replace("--source-bundle <source_bundle>", "")
        for placeholder, value in replacements.items():
            command_text = command_text.replace(placeholder, value)
        if "<" in command_text or ">" in command_text:
            continue
        argv = shlex.split(command_text)
        if not argv:
            continue
        return ManifestCommand(
            name=f"bundle-{mode_key}",
            argv=argv,
            cwd=entry.path,
            source=f"manifest.bundles.handoff_profiles[{index}].smoke_command",
            side_effect_free=False,
            description=(
                "Run a manifest-declared production handoff bundle producer "
                f"for profile `{mode_key}`."
            ),
        )
    return None


def _amra_known_problem_smoke_command(entry: LabEntry, *, output_dir: str | Path) -> ManifestCommand | None:
    manifest = entry.manifest
    if not manifest or not entry.path:
        return None

    smoke_commands = (((manifest.raw.get("interfaces") or {}).get("smoke_commands") or {}))
    if not isinstance(smoke_commands, dict):
        return None
    known_problem = smoke_commands.get("known_problem")
    if not isinstance(known_problem, dict):
        return None
    if known_problem.get("output_bundle") != "amra_result_bundle":
        return None
    try:
        llm_calls = int(known_problem.get("llm_calls", -1))
    except (TypeError, ValueError):
        llm_calls = -1
    if known_problem.get("deterministic") is not True or llm_calls != 0:
        return None

    argv, metadata = _coerce_command(known_problem)
    if not argv:
        return None
    argv = _replace_option_value(argv, "--out", str(Path(output_dir).expanduser()))
    if "--json" not in argv:
        argv.append("--json")
    return ManifestCommand(
        name="bundle-known-problem-smoke",
        argv=argv,
        cwd=entry.path,
        source=str(metadata.get("source") or "manifest.interfaces.smoke_commands.known_problem"),
        side_effect_free=False,
        description="Run AMRA's deterministic known-problem proof smoke and emit an amra_result_bundle.",
    )


def _lookup_manifest_command(raw: dict[str, Any], command_name: str) -> Any:
    containers = [
        raw.get("dispatch"),
        raw.get("commands"),
        raw.get("interfaces"),
    ]
    for container in containers:
        if not isinstance(container, dict):
            continue
        commands = container.get("commands")
        if isinstance(commands, dict) and command_name in commands:
            return commands[command_name]
        named = container.get("named")
        if isinstance(named, dict) and command_name in named:
            return named[command_name]
        if command_name in container and command_name not in {"allow_prefixes", "deny_patterns"}:
            return container[command_name]
    return None


def _coerce_command(value: Any) -> tuple[list[str], dict[str, Any]]:
    metadata: dict[str, Any] = {}
    if isinstance(value, str):
        return shlex.split(value), metadata
    if isinstance(value, list):
        argv = [str(item) for item in value if str(item).strip()]
        return argv, metadata
    if isinstance(value, dict):
        metadata.update(value)
        if isinstance(value.get("argv"), list):
            return [str(item) for item in value["argv"] if str(item).strip()], metadata
        for key in ("command", "run", "exec"):
            if isinstance(value.get(key), str):
                return shlex.split(value[key]), metadata
    return [], metadata


def _replace_option_value(argv: list[str], option: str, value: str) -> list[str]:
    updated = list(argv)
    if option in updated:
        index = updated.index(option)
        if index + 1 < len(updated):
            updated[index + 1] = value
            return updated
    updated.extend([option, value])
    return updated


def _command_policy_check(entry: LabEntry, command: ManifestCommand) -> dict[str, Any]:
    manifest = entry.manifest
    policy = manifest.command_policy if manifest else {"allow_prefixes": [], "deny_patterns": []}
    deny_patterns = list(policy.get("deny_patterns", []))
    allow_prefixes = list(policy.get("allow_prefixes", []))
    command_text = command.command

    for pattern in deny_patterns:
        if pattern and pattern in command_text:
            return {
                "name": "command_policy",
                "kind": "manifest_command_policy",
                "status": "blocked",
                "command": command_text,
                "deny_pattern": pattern,
                "message": f"Command matches denied pattern `{pattern}`.",
            }

    if not allow_prefixes:
        return {
            "name": "command_policy",
            "kind": "manifest_command_policy",
            "status": "blocked",
            "command": command_text,
            "allow_prefixes": [],
            "message": "Manifest does not declare commands.allow_prefixes.",
        }

    for prefix in allow_prefixes:
        if _command_matches_prefix(command.argv, prefix):
            return {
                "name": "command_policy",
                "kind": "manifest_command_policy",
                "status": "passed",
                "command": command_text,
                "allow_prefix": prefix,
                "message": "Command is allowed by manifest command policy.",
            }

    return {
        "name": "command_policy",
        "kind": "manifest_command_policy",
        "status": "blocked",
        "command": command_text,
        "allow_prefixes": allow_prefixes,
        "message": "Command is not covered by manifest commands.allow_prefixes.",
    }


def _command_safety_check(command: ManifestCommand) -> dict[str, Any]:
    if command.side_effect_free:
        return {
            "name": "command_safety",
            "kind": "default_dispatch_safety",
            "status": "passed",
            "side_effect_free": True,
            "message": "Command is classified as side-effect-free.",
        }
    return {
        "name": "command_safety",
        "kind": "default_dispatch_safety",
        "status": "blocked",
        "side_effect_free": False,
        "message": "Default dispatch only runs side-effect-free commands.",
    }


def _bundle_execution_safety_check(entry: LabEntry, command: ManifestCommand) -> dict[str, Any]:
    manifest = entry.manifest
    safety = _profile_safety(entry, command) or (manifest.safety if manifest else {})
    network_policy = str(safety.get("network_policy", "")).strip().lower()
    destructive = safety.get("destructive_commands")
    max_wall_time = safety.get("max_wall_time_minutes")
    live_model_calls = safety.get("live_model_calls")
    deterministic_amra_smoke = entry.lab_id == "amra" and command.name == "bundle-known-problem-smoke"
    production_open = command.name == "bundle-production-open"

    reasons: list[str] = []
    if destructive is not False:
        reasons.append("Manifest safety.destructive_commands must be false.")
    allowed_network_policies = {"none", "restricted", "offline", "local"}
    if deterministic_amra_smoke:
        allowed_network_policies.add("optional_for_literature")
    if production_open:
        allowed_network_policies.add("unrestricted")
    if network_policy not in allowed_network_policies:
        reasons.append("Manifest safety.network_policy must be none, restricted, offline, local, or an approved open profile.")
    if isinstance(max_wall_time, int) and max_wall_time > 30 and not (deterministic_amra_smoke or production_open):
        reasons.append("Manifest safety.max_wall_time_minutes exceeds the local execution limit.")
    if live_model_calls is True and not production_open:
        reasons.append("Manifest safety.live_model_calls must not be true for default local execution.")

    status = "passed" if not reasons else "blocked"
    return {
        "name": "bundle_execution_safety",
        "kind": "default_local_bundle_execution_safety",
        "status": status,
        "side_effect_free": command.side_effect_free,
        "network_policy": network_policy or None,
        "destructive_commands": destructive,
        "max_wall_time_minutes": max_wall_time,
        "live_model_calls": live_model_calls,
        "message": "Bundle command satisfies local execution safety metadata." if not reasons else " ".join(reasons),
    }


def _profile_safety(entry: LabEntry, command: ManifestCommand) -> dict[str, Any] | None:
    manifest = entry.manifest
    if not manifest:
        return None
    if not command.name.startswith("bundle-"):
        return None
    profile_name = command.name.removeprefix("bundle-")
    profiles = manifest.raw.get("profiles")
    if not isinstance(profiles, dict):
        return None
    profile = profiles.get(profile_name)
    if not isinstance(profile, dict):
        return None
    return {
        "network_policy": profile.get("network_policy"),
        "live_model_calls": profile.get("live_model_calls"),
        "destructive_commands": (manifest.safety or {}).get("destructive_commands", False),
        "max_wall_time_minutes": max(1, int(profile.get("max_task_timeout_seconds", 60)) // 60),
    }


def _run_subprocess_command(argv: list[str], cwd: Path, timeout_seconds: float) -> DispatchExecution:
    start = time.monotonic()
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        completed = subprocess.run(
            argv,
            cwd=cwd,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            env=env,
        )
        return DispatchExecution(
            exit_code=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
            duration_seconds=time.monotonic() - start,
            timed_out=False,
        )
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else str(exc.stdout or "")
        stderr = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else str(exc.stderr or "")
        return DispatchExecution(
            exit_code=None,
            stdout=stdout,
            stderr=stderr,
            duration_seconds=time.monotonic() - start,
            timed_out=True,
        )


def _dispatch_payload(
    *,
    entry: LabEntry,
    command_name: str,
    dry_run: bool,
    status: str,
    message: str,
    checks: list[dict[str, Any]],
    resolution: CommandResolution,
    errors: list[str],
    blocked_reasons: list[str],
    execution: DispatchExecution | None,
) -> dict[str, Any]:
    command = resolution.command
    return {
        "schema_version": DISPATCH_SCHEMA_VERSION,
        "lab_id": entry.lab_id,
        "command_name": command_name,
        "dry_run": dry_run,
        "status": status,
        "message": message,
        "lab": entry.to_dict(),
        "command": command.to_dict() if command else None,
        "checks": checks,
        "execution": execution.to_dict() if execution else None,
        "errors": _dedupe(errors),
        "blocked_reasons": _dedupe(blocked_reasons),
    }


def _bundle_dispatch_payload(
    *,
    entry: LabEntry,
    mode: str | None,
    output_dir: str | Path,
    dry_run: bool,
    status: str,
    message: str,
    checks: list[dict[str, Any]],
    resolution: CommandResolution,
    errors: list[str],
    blocked_reasons: list[str],
    execution: DispatchExecution | None,
) -> dict[str, Any]:
    payload = _dispatch_payload(
        entry=entry,
        command_name=f"bundle-{mode or 'smoke'}",
        dry_run=dry_run,
        status=status,
        message=message,
        checks=checks,
        resolution=resolution,
        errors=errors,
        blocked_reasons=blocked_reasons,
        execution=execution,
    )
    payload.update(
        {
            "dispatch_kind": "bundle_execution",
            "mode": mode or "smoke",
            "expected_bundle_path": str(_absolute_output_dir(output_dir)),
        }
    )
    return payload


def _absolute_output_dir(output_dir: str | Path) -> Path:
    return Path(output_dir).expanduser().resolve()


def _command_matches_prefix(argv: list[str], prefix: str) -> bool:
    prefix_argv = shlex.split(prefix)
    if prefix_argv and argv[: len(prefix_argv)] == prefix_argv:
        return True

    command_text = " ".join(argv)
    normalized_prefix = " ".join(str(prefix).strip().split())
    return bool(normalized_prefix and command_text.startswith(normalized_prefix))


def _looks_side_effect_free(argv: list[str]) -> bool:
    normalized = " ".join(argv)
    if any(flag in argv for flag in ("--help", "-h", "--version", "-V")):
        return True
    return normalized.endswith(" tools list") or normalized.endswith(" list-tools")


def _first_entrypoint(entrypoints: list[str]) -> str:
    return next((entrypoint for entrypoint in entrypoints if str(entrypoint).strip()), "")


def _execution_failure_reason(execution: DispatchExecution) -> str:
    if execution.timed_out:
        return "Command timed out."
    return f"Command exited with status {execution.exit_code}."


def _truncate(value: str) -> str:
    if len(value) <= MAX_CAPTURED_OUTPUT_CHARS:
        return value
    return value[:MAX_CAPTURED_OUTPUT_CHARS] + "\n[truncated]"


def _dedupe(values: list[str]) -> list[str]:
    return list(dict.fromkeys(value for value in values if value))
