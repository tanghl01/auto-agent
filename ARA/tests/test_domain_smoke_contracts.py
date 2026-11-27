import json
from pathlib import Path

from ara import cli
from ara.labs.registry import LabRegistry
from ara.labs.smoke import CommandExecution, run_domain_smoke_contracts


def _write_lab_manifest(path: Path, lab_id: str, bundle_type: str) -> None:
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
    - python3 -m {lab_id}
  deny_patterns:
    - rm -rf
artifacts:
  include:
    - runs/*/artifact_manifest.json
  exclude: []
bundles:
  produced:
    - {bundle_type}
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


def test_domain_smoke_reports_passed_blocked_and_missing_without_long_commands(tmp_path):
    abra_dir = tmp_path / "abra"
    abra_dir.mkdir()
    _write_lab_manifest(abra_dir / "research_lab.yaml", "abra", "abra_result_bundle")
    (tmp_path / "amra").mkdir()
    executed: list[str] = []

    def fake_runner(command: str, timeout_seconds: float) -> CommandExecution:
        executed.append(command)
        return CommandExecution(exit_code=0, stdout="ok\n")

    payload = run_domain_smoke_contracts(_registry_with_tmp_labs(tmp_path), command_runner=fake_runner)
    labs = {lab["lab_id"]: lab for lab in payload["labs"]}

    assert payload["schema_version"] == "ara.domain_smoke_contracts.v1"
    assert payload["summary"] == {"total": 3, "passed": 1, "failed": 0, "blocked": 1, "missing": 1}
    assert labs["abra"]["status"] == "passed"
    assert labs["amra"]["status"] == "blocked"
    assert labs["aira"]["status"] == "missing"
    assert all(" run --mode " not in command for command in executed)
    assert all(" bundles validate " not in command for command in executed)
    assert {check["status"] for check in labs["abra"]["command_checks"] if check["executed"]} == {"passed"}


def test_domain_smoke_marks_command_failure_failed(tmp_path):
    amra_dir = tmp_path / "amra"
    amra_dir.mkdir()
    _write_lab_manifest(amra_dir / "research_lab.yaml", "amra", "amra_result_bundle")

    def fake_runner(command: str, timeout_seconds: float) -> CommandExecution:
        if "python3 -m amra --help" in command:
            return CommandExecution(exit_code=7, stderr="missing dependency\n")
        return CommandExecution(exit_code=0, stdout="ok\n")

    payload = run_domain_smoke_contracts(_registry_with_tmp_labs(tmp_path), lab_id="amra", command_runner=fake_runner)
    lab = payload["labs"][0]

    assert lab["status"] == "failed"
    failed_checks = [check for check in lab["command_checks"] if check["status"] == "failed"]
    assert len(failed_checks) == 1
    assert failed_checks[0]["exit_code"] == 7
    assert "missing dependency" in failed_checks[0]["stderr"]


def test_cli_labs_smoke_emits_single_lab_json_and_skips_stateful_commands(tmp_path, capsys):
    abra_dir = tmp_path / "abra"
    package_dir = abra_dir / "abra"
    package_dir.mkdir(parents=True)
    _write_lab_manifest(abra_dir / "research_lab.yaml", "abra", "abra_result_bundle")
    (package_dir / "__init__.py").write_text("", encoding="utf-8")
    (package_dir / "__main__.py").write_text(
        """\
import sys

if "--help" in sys.argv or sys.argv[1:] == ["tools", "list"]:
    print("abra smoke ok")
    raise SystemExit(0)
raise SystemExit(2)
""",
        encoding="utf-8",
    )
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

    exit_code = cli.main(["labs", "--config", str(config_path), "smoke", "abra", "--json"])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["summary"] == {"total": 1, "passed": 1, "failed": 0, "blocked": 0, "missing": 0}
    assert payload["labs"][0]["lab_id"] == "abra"
    assert payload["labs"][0]["status"] == "passed"
    assert all(
        " run --mode " not in check["command"]
        for check in payload["labs"][0]["command_checks"]
        if check["executed"]
    )
    assert any(check["executed"] for check in payload["labs"][0]["command_checks"])
