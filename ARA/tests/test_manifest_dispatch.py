import json
from pathlib import Path

from ara import cli
from ara.labs.dispatcher import (
    DispatchExecution,
    dispatch_lab_bundle_command,
    dispatch_lab_command,
    resolve_bundle_execution_command,
    resolve_manifest_command,
)
from ara.labs.registry import LabRegistry


def _write_lab_manifest(
    path: Path,
    lab_id: str,
    bundle_type: str,
    *,
    allow_prefix: str | None = None,
    extra_commands: str = "",
    extra_bundles: str = "",
) -> None:
    allow = allow_prefix if allow_prefix is not None else f"python3 -m {lab_id}"
    path.write_text(
        f"""\
lab_id: {lab_id}
system_name: {lab_id.upper()}
full_name: Test {lab_id.upper()} Lab
domain: test
legacy:
  repo_names:
    - old-{lab_id}
  lab_ids: []
entrypoints:
  agent_cli:
    - python3 -m {lab_id}
  direct_tools: []
commands:
  allow_prefixes:
    - {allow}
  deny_patterns:
    - rm -rf
    - --broadcast
{extra_commands}artifacts:
  include:
    - runs/*/artifact_manifest.json
  exclude: []
bundles:
  produced:
    - {bundle_type}
{extra_bundles}
safety:
  max_wall_time_minutes: 30
  network_policy: restricted
  destructive_commands: false
""",
        encoding="utf-8",
    )


def _registry_with_tmp_labs(tmp_path: Path) -> LabRegistry:
    return LabRegistry(
        base_dir=tmp_path,
        labs={
            "abra": {"path_candidates": ["abra"], "manifest": "research_lab.yaml"},
            "amra": {"path_candidates": ["amra"], "manifest": "research_lab.yaml"},
            "aira": {"path_candidates": ["aira"], "manifest": "research_lab.yaml"},
        },
    )


def test_manifest_dispatch_dry_run_resolves_allowed_smoke_without_execution(tmp_path):
    lab_dir = tmp_path / "abra"
    lab_dir.mkdir()
    _write_lab_manifest(lab_dir / "research_lab.yaml", "abra", "abra_result_bundle")
    registry = _registry_with_tmp_labs(tmp_path)

    result = dispatch_lab_command(registry.inspect("abra"), command_name="smoke", dry_run=True)

    assert result["schema_version"] == "ara.manifest_dispatch.v1"
    assert result["status"] == "passed"
    assert result["dry_run"] is True
    assert result["execution"] is None
    assert result["command"]["argv"] == ["python3", "-m", "abra", "--help"]
    assert result["command"]["cwd"] == str(lab_dir)
    assert {check["name"]: check["status"] for check in result["checks"]}["command_policy"] == "passed"


def test_manifest_dispatch_reports_missing_repo_and_missing_manifest(tmp_path):
    registry = _registry_with_tmp_labs(tmp_path)

    missing_repo = dispatch_lab_command(registry.inspect("aira"), command_name="smoke", dry_run=True)

    assert missing_repo["status"] == "missing"
    assert missing_repo["command"] is None
    assert any(check["name"] == "repository_path" for check in missing_repo["checks"])

    (tmp_path / "amra").mkdir()
    missing_manifest = dispatch_lab_command(registry.inspect("amra"), command_name="smoke", dry_run=True)

    assert missing_manifest["status"] == "blocked"
    assert missing_manifest["command"] is None
    assert "research_lab.yaml" in " ".join(missing_manifest["blocked_reasons"])


def test_manifest_dispatch_blocks_commands_outside_manifest_allowlist(tmp_path):
    lab_dir = tmp_path / "abra"
    lab_dir.mkdir()
    _write_lab_manifest(
        lab_dir / "research_lab.yaml",
        "abra",
        "abra_result_bundle",
        allow_prefix="python3 safe.py",
    )
    registry = _registry_with_tmp_labs(tmp_path)

    result = dispatch_lab_command(registry.inspect("abra"), command_name="smoke", dry_run=True)

    assert result["status"] == "blocked"
    assert "allow_prefixes" in " ".join(result["blocked_reasons"])
    policy_checks = [check for check in result["checks"] if check["name"] == "command_policy"]
    assert policy_checks[0]["status"] == "blocked"


def test_manifest_dispatch_executes_side_effect_free_command_and_reports_failure(tmp_path):
    lab_dir = tmp_path / "amra"
    lab_dir.mkdir()
    _write_lab_manifest(lab_dir / "research_lab.yaml", "amra", "amra_result_bundle")
    registry = _registry_with_tmp_labs(tmp_path)
    executed: list[tuple[list[str], Path, float]] = []

    def fake_runner(argv: list[str], cwd: Path, timeout_seconds: float) -> DispatchExecution:
        executed.append((argv, cwd, timeout_seconds))
        return DispatchExecution(exit_code=7, stderr="missing dependency\n")

    result = dispatch_lab_command(
        registry.inspect("amra"),
        command_name="smoke",
        dry_run=False,
        timeout_seconds=3.0,
        command_runner=fake_runner,
    )

    assert result["status"] == "failed"
    assert result["execution"]["exit_code"] == 7
    assert result["execution"]["stderr"] == "missing dependency\n"
    assert executed == [(["python3", "-m", "amra", "--help"], lab_dir, 3.0)]


def test_manifest_dispatch_resolves_explicit_manifest_command(tmp_path):
    lab_dir = tmp_path / "abra"
    lab_dir.mkdir()
    _write_lab_manifest(
        lab_dir / "research_lab.yaml",
        "abra",
        "abra_result_bundle",
        extra_commands="""\
  smoke:
    argv:
      - python3
      - -m
      - abra
      - tools
      - list
    side_effect_free: true
    description: List ABRA tools.
""",
    )
    registry = _registry_with_tmp_labs(tmp_path)

    resolution = resolve_manifest_command(registry.inspect("abra"), "smoke")

    assert resolution.allowed
    assert resolution.command is not None
    assert resolution.command.argv == ["python3", "-m", "abra", "tools", "list"]
    assert resolution.command.description == "List ABRA tools."


def test_manifest_dispatch_resolves_aira_bundle_execution_profile(tmp_path):
    lab_dir = tmp_path / "aira"
    lab_dir.mkdir()
    _write_lab_manifest(lab_dir / "research_lab.yaml", "aira", "aira_result_bundle")
    registry = _registry_with_tmp_labs(tmp_path)
    output_dir = tmp_path / "out" / "aira_result_bundle"

    resolution = resolve_bundle_execution_command(registry.inspect("aira"), mode="smoke", output_dir=output_dir)

    assert resolution.allowed
    assert resolution.command is not None
    assert resolution.command.argv == [
        "python3",
        "-m",
        "aira",
        "run-fixture-benchmark",
        "--out",
        str(output_dir),
        "--json",
    ]
    assert {check["name"]: check["status"] for check in resolution.checks}["command_policy"] == "passed"
    assert {check["name"]: check["status"] for check in resolution.checks}["bundle_execution_safety"] == "passed"


def test_manifest_dispatch_resolves_aira_production_local_handoff_from_manifest(tmp_path):
    lab_dir = tmp_path / "aira"
    lab_dir.mkdir()
    _write_lab_manifest(
        lab_dir / "research_lab.yaml",
        "aira",
        "aira_result_bundle",
        extra_bundles="""\
  handoff_profiles:
    - profile: ara-production
      bundle_schema_version: ara.result_bundle.v1
      smoke_command: python3 -m aira agent production-smoke --out <bundle> --json
      dispatch:
        lab_id: aira
        manifest_path: research_lab.yaml
        bundle_type: aira_result_bundle
        profile: production-local
        allowed_interfaces:
          - research_lab.yaml
          - aira_result_bundle
""",
    )
    registry = _registry_with_tmp_labs(tmp_path)
    output_dir = tmp_path / "out" / "aira_result_bundle"

    resolution = resolve_bundle_execution_command(
        registry.inspect("aira"),
        mode="production-local",
        output_dir=output_dir,
    )

    assert resolution.allowed
    assert resolution.command is not None
    assert resolution.command.argv == [
        "python3",
        "-m",
        "aira",
        "agent",
        "production-smoke",
        "--out",
        str(output_dir),
        "--json",
    ]
    assert resolution.command.source == "manifest.bundles.handoff_profiles[0].smoke_command"
    assert {check["name"]: check["status"] for check in resolution.checks}["command_policy"] == "passed"
    assert {check["name"]: check["status"] for check in resolution.checks}["bundle_execution_safety"] == "passed"


def test_manifest_dispatch_resolves_aira_production_open_handoff_from_manifest(tmp_path):
    lab_dir = tmp_path / "aira"
    lab_dir.mkdir()
    _write_lab_manifest(
        lab_dir / "research_lab.yaml",
        "aira",
        "aira_result_bundle",
        extra_bundles="""\
  handoff_profiles:
    - profile: ara-production-open
      bundle_schema_version: ara.result_bundle.v1
      smoke_command: python3 -m aira experiments deepen --profile production-open --task <task> --source-bundle <source_bundle> --out <bundle> --json
      dispatch:
        lab_id: aira
        manifest_path: research_lab.yaml
        bundle_type: aira_result_bundle
        profile: production-open
        allowed_interfaces:
          - research_lab.yaml
          - aira_result_bundle
profiles:
  production-open:
    network_policy: unrestricted
    live_model_calls: true
    external_datasets_required: true
    gpu_required: true
    package_installation: true
    max_task_timeout_seconds: 3600
""",
    )
    registry = _registry_with_tmp_labs(tmp_path)
    output_dir = tmp_path / "out" / "aira_result_bundle"
    task_package = tmp_path / "out" / "task_package.json"
    source_bundle = tmp_path / "source_bundle"

    resolution = resolve_bundle_execution_command(
        registry.inspect("aira"),
        mode="production-open",
        output_dir=output_dir,
        task_package_path=task_package,
        source_bundle_path=source_bundle,
    )

    assert resolution.allowed
    assert resolution.command is not None
    assert resolution.command.argv == [
        "python3",
        "-m",
        "aira",
        "experiments",
        "deepen",
        "--profile",
        "production-open",
        "--task",
        str(task_package),
        "--source-bundle",
        str(source_bundle),
        "--out",
        str(output_dir),
        "--json",
    ]
    checks = {check["name"]: check for check in resolution.checks}
    assert checks["command_policy"]["status"] == "passed"
    assert checks["bundle_execution_safety"]["status"] == "passed"
    assert checks["bundle_execution_safety"]["network_policy"] == "unrestricted"
    assert checks["bundle_execution_safety"]["live_model_calls"] is True


def test_manifest_dispatch_resolves_amra_known_problem_bundle_profile(tmp_path):
    lab_dir = tmp_path / "amra"
    lab_dir.mkdir()
    _write_lab_manifest(
        lab_dir / "research_lab.yaml",
        "amra",
        "amra_result_bundle",
        extra_commands="""\
interfaces:
  smoke_commands:
    known_problem:
      command: python3 -m amra run-known-problem-smoke --problem imo_2025_p1 --max-seconds 60 --out amra_known_problem_bundle --json
      output_bundle: amra_result_bundle
      deterministic: true
      llm_calls: 0
""",
    )
    registry = _registry_with_tmp_labs(tmp_path)
    output_dir = tmp_path / "out" / "amra_result_bundle"

    resolution = resolve_bundle_execution_command(
        registry.inspect("amra"),
        mode="known-problem-smoke",
        output_dir=output_dir,
    )

    assert resolution.allowed
    assert resolution.command is not None
    assert resolution.command.argv == [
        "python3",
        "-m",
        "amra",
        "run-known-problem-smoke",
        "--problem",
        "imo_2025_p1",
        "--max-seconds",
        "60",
        "--out",
        str(output_dir),
        "--json",
    ]
    assert {check["name"]: check["status"] for check in resolution.checks}["command_policy"] == "passed"
    assert {check["name"]: check["status"] for check in resolution.checks}["bundle_execution_safety"] == "passed"


def test_manifest_dispatch_resolves_abra_replay_feasibility_bundle_profile(tmp_path):
    lab_dir = tmp_path / "abra"
    lab_dir.mkdir()
    _write_lab_manifest(lab_dir / "research_lab.yaml", "abra", "abra_result_bundle")
    registry = _registry_with_tmp_labs(tmp_path)
    output_dir = tmp_path / "out" / "abra_result_bundle"

    resolution = resolve_bundle_execution_command(
        registry.inspect("abra"),
        mode="replay-feasibility",
        output_dir=output_dir,
    )

    assert resolution.allowed
    assert resolution.command is not None
    assert resolution.command.argv == [
        "python3",
        "-m",
        "abra",
        "agent",
        "run",
        "--mode",
        "replay-feasibility",
        "--out",
        str(output_dir),
        "--json",
    ]
    assert resolution.command.source == "ara.bundle_execution_profile.abra.replay_feasibility"
    assert {check["name"]: check["status"] for check in resolution.checks}["command_policy"] == "passed"
    assert {check["name"]: check["status"] for check in resolution.checks}["bundle_execution_safety"] == "passed"


def test_manifest_dispatch_executes_bundle_command_with_runner(tmp_path):
    lab_dir = tmp_path / "aira"
    lab_dir.mkdir()
    _write_lab_manifest(lab_dir / "research_lab.yaml", "aira", "aira_result_bundle")
    registry = _registry_with_tmp_labs(tmp_path)
    output_dir = tmp_path / "bundle"
    executed: list[tuple[list[str], Path, float]] = []

    def fake_runner(argv: list[str], cwd: Path, timeout_seconds: float) -> DispatchExecution:
        executed.append((argv, cwd, timeout_seconds))
        return DispatchExecution(exit_code=0, stdout='{"status":"passed"}\n')

    result = dispatch_lab_bundle_command(
        registry.inspect("aira"),
        mode="smoke",
        output_dir=output_dir,
        timeout_seconds=9.0,
        command_runner=fake_runner,
    )

    assert result["status"] == "passed"
    assert result["dispatch_kind"] == "bundle_execution"
    assert result["expected_bundle_path"] == str(output_dir)
    assert result["execution"]["exit_code"] == 0
    assert executed == [
        (
            ["python3", "-m", "aira", "run-fixture-benchmark", "--out", str(output_dir), "--json"],
            lab_dir,
            9.0,
        )
    ]


def test_manifest_dispatch_blocks_explicit_stateful_command_by_default(tmp_path):
    lab_dir = tmp_path / "abra"
    lab_dir.mkdir()
    _write_lab_manifest(
        lab_dir / "research_lab.yaml",
        "abra",
        "abra_result_bundle",
        extra_commands="""\
  smoke:
    command: python3 -m abra run --mode replay-feasibility --out runs/smoke
""",
    )
    registry = _registry_with_tmp_labs(tmp_path)

    result = dispatch_lab_command(registry.inspect("abra"), command_name="smoke", dry_run=True)

    assert result["status"] == "blocked"
    assert "side-effect-free" in " ".join(result["blocked_reasons"])


def test_cli_labs_dispatch_emits_json_for_dry_run_blockers(tmp_path, capsys):
    abra_dir = tmp_path / "abra"
    abra_dir.mkdir()
    _write_lab_manifest(abra_dir / "research_lab.yaml", "abra", "abra_result_bundle")
    (tmp_path / "aira").mkdir()
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        """\
output:
  projects_dir: projects
labs:
  abra:
    path_candidates:
      - abra
  amra:
    path_candidates:
      - amra
  aira:
    path_candidates:
      - aira
""",
        encoding="utf-8",
    )

    exit_code = cli.main(
        [
            "labs",
            "--config",
            str(config_path),
            "dispatch",
            "--lab",
            "aira",
            "--command",
            "smoke",
            "--dry-run",
            "--json",
        ]
    )

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["lab_id"] == "aira"
    assert payload["status"] == "blocked"
    assert payload["command"] is None
