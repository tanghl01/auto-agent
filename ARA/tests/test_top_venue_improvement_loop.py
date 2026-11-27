import json
import shutil
from pathlib import Path

from ara import cli
from ara.contribution_model import _evidence_satisfied
from ara.labs.registry import LabRegistry
from ara.top_venue_improvement_loop import _evidence_goal_met, run_top_venue_improvement_loop


def _write_aira_manifest(path: Path) -> None:
    path.write_text(
        """\
lab_id: aira
system_name: AIRA
full_name: Test AIRA Lab
domain: ai_ml
legacy:
  repo_names: []
  lab_ids: []
entrypoints:
  agent_cli:
    - python3 -m aira
  direct_tools: []
commands:
  allow_prefixes:
    - python3 -m aira
  deny_patterns:
    - rm -rf
artifacts:
  include:
    - runs/*/artifact_manifest.json
  exclude: []
bundles:
  produced:
    - aira_result_bundle
  handoff_profiles:
    - profile: ara-production
      smoke_command: python3 -m aira agent production-smoke --out <bundle> --json
      dispatch:
        lab_id: aira
        bundle_type: aira_result_bundle
        profile: production-local
        allowed_interfaces:
          - research_lab.yaml
          - aira_result_bundle
    - profile: ara-production-open
      smoke_command: python3 -m aira experiments run --profile production-open --plan tests/fixtures/production_open_plan.json --out <bundle> --json
      dispatch:
        lab_id: aira
        bundle_type: aira_result_bundle
        profile: production-open
        allowed_interfaces:
          - research_lab.yaml
          - aira_result_bundle
profiles:
  production-local:
    network_policy: none
    live_model_calls: false
    gpu_required: false
    external_datasets_required: false
    max_task_timeout_seconds: 1800
  production-open:
    network_policy: unrestricted
    live_model_calls: true
    gpu_required: true
    external_datasets_required: true
    max_task_timeout_seconds: 3600
safety:
  max_wall_time_minutes: 30
  network_policy: restricted
  destructive_commands: false
""",
        encoding="utf-8",
    )


def _registry(tmp_path: Path) -> LabRegistry:
    lab_dir = tmp_path / "aira"
    lab_dir.mkdir(parents=True)
    _write_aira_manifest(lab_dir / "research_lab.yaml")
    return LabRegistry(
        base_dir=tmp_path,
        labs={"aira": {"path_candidates": ["aira"], "manifest": "research_lab.yaml"}},
    )


def test_top_venue_improvement_loop_plan_only_writes_blocked_handoff(tmp_path):
    result = run_top_venue_improvement_loop(
        "tests/fixtures/bundles/aira_valid",
        project="fixture-loop",
        output_dir=tmp_path / "loop",
        topic="fixture benchmark reproducibility",
        venue_id="top_ml_conference",
        memory_path=None,
        lab_registry=_registry(tmp_path / "registry"),
        execute_deepening=False,
    )
    payload = result.to_dict()

    assert payload["schema_version"] == "ara.top_venue_improvement_loop.v1"
    assert payload["status"] == "blocked"
    assert payload["private_handoff_ready"] is False
    assert payload["dispatch_count"] == 0
    assert payload["iterations"][0]["stop_reason"] == "deepening_execution_disabled"
    assert payload["iterations"][0]["selected_task_ids"] == ["deepen-aira-c1"]
    assert (tmp_path / "loop" / "top_venue_improvement_loop.json").exists()
    assert (tmp_path / "loop" / "final_private_handoff" / "handoff_manifest.json").exists()


def test_top_venue_improvement_loop_dispatches_valid_follow_up_bundle(tmp_path, monkeypatch):
    source_bundle = Path("tests/fixtures/bundles/aira_valid")

    def fake_dispatch(entry, *, mode, output_dir, dry_run, timeout_seconds, **kwargs):
        shutil.copytree(source_bundle, Path(output_dir))
        return {
            "schema_version": "ara.manifest_dispatch.v1",
            "status": "passed",
            "mode": mode,
            "dry_run": dry_run,
            "expected_bundle_path": str(output_dir),
            "command": {"argv": ["python3", "-m", "aira"]},
            "checks": [],
            "errors": [],
            "blocked_reasons": [],
            "execution": {"exit_code": 0, "timed_out": False},
        }

    monkeypatch.setattr("ara.top_venue_improvement_loop.dispatch_lab_bundle_command", fake_dispatch)

    result = run_top_venue_improvement_loop(
        source_bundle,
        project="fixture-loop",
        output_dir=tmp_path / "loop",
        topic="fixture benchmark reproducibility",
        venue_id="top_ml_conference",
        memory_path=None,
        lab_registry=_registry(tmp_path / "registry"),
        max_iterations=1,
        max_total_dispatches=1,
        execute_deepening=True,
    )
    payload = result.to_dict()

    assert payload["dispatch_count"] == 1
    assert payload["iterations"][0]["status"] == "advanced"
    dispatch = payload["iterations"][0]["dispatches"][0]
    assert dispatch["status"] == "passed"
    assert dispatch["bundle_valid"] is True
    assert Path(dispatch["next_bundle"]).exists()


def test_top_venue_improvement_loop_stops_when_follow_up_has_no_evidence_progress(tmp_path, monkeypatch):
    source_bundle = Path("tests/fixtures/bundles/aira_valid")

    def fake_dispatch(entry, *, mode, output_dir, dry_run, timeout_seconds, **kwargs):
        shutil.copytree(source_bundle, Path(output_dir))
        return {
            "schema_version": "ara.manifest_dispatch.v1",
            "status": "passed",
            "mode": mode,
            "dry_run": dry_run,
            "expected_bundle_path": str(output_dir),
            "command": {"argv": ["python3", "-m", "aira"]},
            "checks": [],
            "errors": [],
            "blocked_reasons": [],
            "execution": {"exit_code": 0, "timed_out": False},
        }

    monkeypatch.setattr("ara.top_venue_improvement_loop.dispatch_lab_bundle_command", fake_dispatch)

    result = run_top_venue_improvement_loop(
        source_bundle,
        project="fixture-loop",
        output_dir=tmp_path / "loop",
        topic="fixture benchmark reproducibility",
        venue_id="top_ml_conference",
        memory_path=None,
        lab_registry=_registry(tmp_path / "registry"),
        max_iterations=3,
        max_total_dispatches=3,
        max_stagnant_iterations=1,
        execute_deepening=True,
    )
    payload = result.to_dict()

    assert payload["status"] == "no_evidence_progress"
    assert payload["dispatch_count"] == 1
    assert len(payload["iterations"]) == 2
    assert payload["iterations"][0]["status"] == "advanced"
    assert payload["iterations"][1]["stop_reason"] == "no_evidence_progress"
    assert payload["iterations"][1]["evidence_progress"]["improved_since_previous"] is False


def test_gap_closure_goal_requires_remaining_evidence_to_close():
    class Score:
        private_handoff_ready = True
        release_ready = False

    assert not _evidence_goal_met(
        "gap_closure",
        score=Score(),
        signal={"missing_evidence_count": 1, "failed_core_gate_count": 0},
        progress={"improved_since_initial": True},
    )
    assert _evidence_goal_met(
        "gap_closure",
        score=Score(),
        signal={"missing_evidence_count": 0, "failed_core_gate_count": 0},
        progress={"improved_since_initial": True},
    )


def test_artifact_availability_satisfies_availability_access_plan():
    assert _evidence_satisfied("availability_or_access_plan", {"artifact_availability"})


def test_cli_top_venue_improve_loop_plan_only_emits_json(tmp_path, capsys):
    registry_root = tmp_path / "registry"
    registry_root.mkdir()
    _registry(registry_root)
    config_path = registry_root / "config.yaml"
    config_path.write_text(
        """\
output:
  projects_dir: projects
labs:
  aira:
    path_candidates:
      - aira
""",
        encoding="utf-8",
    )

    exit_code = cli.main(
        [
            "top-venue",
            "improve-loop",
            "tests/fixtures/bundles/aira_valid",
            "--project",
            "fixture-loop",
            "--topic",
            "fixture benchmark reproducibility",
            "--venue",
            "top_ml_conference",
            "--config",
            str(config_path),
            "--out",
            str(tmp_path / "out"),
            "--plan-only",
            "--evidence-goal",
            "evidence-progress",
            "--no-memory",
            "--json",
        ]
    )

    assert exit_code == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == "ara.top_venue_improvement_loop.v1"
    assert payload["status"] == "blocked"
    assert payload["evidence_goal"] == "evidence_progress"
    assert payload["iterations"][0]["stop_reason"] == "deepening_execution_disabled"
