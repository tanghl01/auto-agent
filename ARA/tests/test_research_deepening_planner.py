import json
from pathlib import Path

from ara import cli
from ara.contribution_model import build_contribution_model
from ara.labs.registry import LabRegistry
from ara.research_deepening import (
    ResearchDeepeningPlanner,
    build_research_deepening_plan,
    build_research_deepening_plan_from_model,
    write_research_deepening_plan_artifacts,
)


def _write_lab_manifest(path: Path, lab_id: str, bundle_type: str, *, allow_prefix: str | None = None) -> None:
    allow = allow_prefix if allow_prefix is not None else f"python3 -m {lab_id}"
    aira_production_profiles = ""
    if lab_id == "aira":
        aira_production_profiles = """\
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
      smoke_command: python3 -m aira experiments deepen --profile production-open --task <task> --source-bundle <source_bundle> --out <bundle> --json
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
"""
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
artifacts:
  include:
    - runs/*/artifact_manifest.json
  exclude: []
bundles:
  produced:
    - {bundle_type}
{aira_production_profiles}\
safety:
  max_wall_time_minutes: 30
  network_policy: restricted
  destructive_commands: false
""",
        encoding="utf-8",
    )


def _registry_with_labs(tmp_path: Path, *lab_ids: str) -> LabRegistry:
    bundle_types = {
        "aira": "aira_result_bundle",
        "amra": "amra_result_bundle",
        "abra": "abra_result_bundle",
    }
    for lab_id in lab_ids:
        lab_dir = tmp_path / lab_id
        lab_dir.mkdir()
        _write_lab_manifest(lab_dir / "research_lab.yaml", lab_id, bundle_types[lab_id])
    return LabRegistry(
        base_dir=tmp_path,
        labs={
            "abra": {"path_candidates": ["abra"], "manifest": "research_lab.yaml"},
            "amra": {"path_candidates": ["amra"], "manifest": "research_lab.yaml"},
            "aira": {"path_candidates": ["aira"], "manifest": "research_lab.yaml"},
        },
    )


def test_deepening_planner_blocks_weak_aira_main_claim_and_emits_executable_task(tmp_path):
    registry = _registry_with_labs(tmp_path, "aira")

    planner = ResearchDeepeningPlanner(lab_registry=registry, task_output_root=tmp_path / "deepening")
    plan = planner.plan_from_bundle(
        "tests/fixtures/bundles/aira_valid",
        topic="fixture benchmark reproducibility",
        venue_id="top_ml_conference",
    )
    payload = plan.to_dict()

    assert payload["schema_version"] == "ara.research_deepening_plan.v1"
    assert payload["formal_manuscript_generated"] is False
    assert payload["writing_gate"]["status"] == "blocked"
    assert payload["writing_gate"]["formal_writing_allowed"] is False
    assert payload["writing_gate"]["blocked_claim_ids"] == ["aira-c1"]
    task = payload["task_packages"][0]
    assert task["lab_id"] == "aira"
    assert task["expected_bundle_type"] == "aira_result_bundle"
    assert task["dispatch_mode"] == "production-open"
    assert task["executable"] is True
    assert task["dispatch_status"] == "ready"
    assert "uncertainty_or_statistical_test" in task["missing_evidence"]
    assert task["claim_text"]
    assert "Do not promote this claim" in task["writing_instruction"]
    assert task["dispatch"]["command"]["argv"][:6] == ["python3", "-m", "aira", "experiments", "deepen", "--profile"]
    assert "production-open" in task["dispatch"]["command"]["argv"]
    assert "--task" in task["dispatch"]["command"]["argv"]


def test_deepening_planner_routes_amra_and_abra_gaps_to_domain_labs(tmp_path):
    registry = _registry_with_labs(tmp_path, "amra", "abra")

    amra = build_research_deepening_plan(
        "tests/fixtures/bundles/amra_valid",
        topic="fixture theorem",
        venue_id="top_math_journal",
        lab_registry=registry,
        task_output_root=tmp_path / "tasks",
    ).to_dict()
    abra = build_research_deepening_plan(
        "tests/fixtures/bundles/abra_valid",
        topic="fixture replay",
        venue_id="top_security_conference",
        lab_registry=registry,
        task_output_root=tmp_path / "tasks",
    ).to_dict()

    assert amra["task_packages"][0]["lab_id"] == "amra"
    assert amra["task_packages"][0]["dispatch_mode"] == "known-problem-smoke"
    assert amra["task_packages"][0]["dispatch"]["command"]["argv"][:3] == ["python3", "-m", "amra"]
    assert abra["task_packages"][0]["lab_id"] == "abra"
    assert abra["task_packages"][0]["dispatch_mode"] == "replay-feasibility"
    assert abra["task_packages"][0]["dispatch"]["command"]["argv"][:5] == [
        "python3",
        "-m",
        "abra",
        "agent",
        "run",
    ]


def test_deepening_planner_retargets_future_lab_instead_of_formal_writing():
    contribution = build_contribution_model(
        "tests/fixtures/bundles/aira_valid",
        topic="materials fixture",
        domain_id="materials",
        venue_id="generic_top_tier",
    )

    plan = build_research_deepening_plan_from_model(contribution).to_dict()

    assert plan["domain_profile"]["domain_id"] == "materials"
    assert plan["writing_gate"]["status"] == "retarget"
    assert plan["writing_gate"]["retarget_recommended"] is True
    task = plan["task_packages"][0]
    assert task["lab_id"] == "materials_lab"
    assert task["lab_kind"] == "future_lab"
    assert task["executable"] is False
    assert task["dispatch_status"] == "future_lab_required"


def test_deepening_planner_repairs_invalid_bundle_before_writing(tmp_path):
    registry = _registry_with_labs(tmp_path, "aira")

    plan = build_research_deepening_plan(
        "tests/fixtures/bundles/aira_invalid_unreproduced",
        topic="unreproduced fixture",
        venue_id="top_ml_conference",
        lab_registry=registry,
    ).to_dict()

    assert plan["contribution_alignment"] == []
    assert plan["writing_gate"]["status"] == "blocked"
    assert plan["writing_gate"]["blocked_claim_ids"] == ["validated-claim-unavailable"]
    task = plan["task_packages"][0]
    assert task["claim_id"] == "validated-claim-unavailable"
    assert task["lab_id"] == "aira"
    assert "validated_result_bundle" in task["missing_evidence"]
    assert any(item.startswith("context_error:") for item in task["missing_evidence"])


def test_deepening_planner_writes_artifacts(tmp_path):
    plan = build_research_deepening_plan(
        "tests/fixtures/bundles/abra_valid",
        topic="fixture replay",
        venue_id="top_security_conference",
    )

    written = write_research_deepening_plan_artifacts(plan, tmp_path)

    assert set(written.output_files) == {
        "research_deepening_plan.json",
        "research_deepening_tasks.md",
    }
    assert "Writing gate" in (tmp_path / "research_deepening_tasks.md").read_text(encoding="utf-8")
    payload = json.loads((tmp_path / "research_deepening_plan.json").read_text(encoding="utf-8"))
    assert payload["public_ara_formal_manuscript_generated"] is False


def test_cli_top_venue_deepening_plan_emits_json(tmp_path, capsys):
    registry_root = tmp_path / "registry"
    registry_root.mkdir()
    _registry_with_labs(registry_root, "aira")
    config_path = registry_root / "config.yaml"
    config_path.write_text(
        """\
output:
  projects_dir: projects
labs:
  aira:
    path_candidates:
      - aira
  amra:
    path_candidates:
      - amra
  abra:
    path_candidates:
      - abra
""",
        encoding="utf-8",
    )

    exit_code = cli.main(
        [
            "top-venue",
            "deepening-plan",
            "tests/fixtures/bundles/aira_valid",
            "--topic",
            "fixture benchmark reproducibility",
            "--venue",
            "top_ml_conference",
            "--config",
            str(config_path),
            "--out",
            str(tmp_path / "out"),
            "--json",
        ]
    )

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == "ara.research_deepening_plan.v1"
    assert payload["writing_gate"]["status"] == "blocked"
    assert payload["task_packages"][0]["dispatch_status"] == "ready"
    assert (tmp_path / "out" / "research_deepening_plan.json").exists()
