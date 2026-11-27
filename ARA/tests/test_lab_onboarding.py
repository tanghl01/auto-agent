import json
from pathlib import Path

from ara import cli
from ara.labs.onboarding import build_onboarding_plan
from ara.labs.registry import LabRegistry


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


def test_onboarding_plan_uses_fixed_lab_order_and_required_contract(tmp_path):
    for lab_id, bundle_type in [
        ("abra", "abra_result_bundle"),
        ("amra", "amra_result_bundle"),
        ("aira", "aira_result_bundle"),
    ]:
        lab_dir = tmp_path / lab_id
        lab_dir.mkdir()
        _write_lab_manifest(lab_dir / "research_lab.yaml", lab_id=lab_id, bundle_type=bundle_type)

    payload = build_onboarding_plan(_registry_with_tmp_labs(tmp_path))

    assert payload["schema_version"] == "ara.lab_onboarding_plan.v1"
    assert [lab["lab_id"] for lab in payload["labs"]] == ["abra", "amra", "aira"]
    assert payload["summary"] == {"ready": 3, "missing": 0, "blocked": 0}
    assert [lab["produced_result_bundle_type"] for lab in payload["labs"]] == [
        "abra_result_bundle",
        "amra_result_bundle",
        "aira_result_bundle",
    ]
    for lab in payload["labs"]:
        assert lab["status"] == "ready"
        assert lab["registry_status"] == "found"
        assert lab["expected_manifest_path"].endswith("research_lab.yaml")
        assert lab["old_repo_names"]
        assert lab["path_candidates"]
        assert lab["smoke_commands"]


def test_onboarding_plan_reports_missing_repo_and_missing_manifest_without_crashing(tmp_path):
    abra_dir = tmp_path / "abra"
    abra_dir.mkdir()
    _write_lab_manifest(abra_dir / "research_lab.yaml", lab_id="abra", bundle_type="abra_result_bundle")
    (tmp_path / "amra").mkdir()

    payload = build_onboarding_plan(_registry_with_tmp_labs(tmp_path))
    labs = {lab["lab_id"]: lab for lab in payload["labs"]}

    assert labs["abra"]["status"] == "ready"
    assert labs["amra"]["status"] == "blocked"
    assert labs["amra"]["registry_status"] == "missing"
    assert "research_lab.yaml" in " ".join(labs["amra"]["blocked_reasons"])
    assert labs["aira"]["status"] == "missing"
    assert labs["aira"]["registry_status"] == "missing"
    assert "Repository path is missing" in " ".join(labs["aira"]["blocked_reasons"])


def test_cli_labs_onboarding_plan_emits_json_even_when_lab_is_missing(tmp_path, capsys):
    abra_dir = tmp_path / "abra"
    abra_dir.mkdir()
    _write_lab_manifest(abra_dir / "research_lab.yaml", lab_id="abra", bundle_type="abra_result_bundle")
    amra_dir = tmp_path / "amra"
    amra_dir.mkdir()
    _write_lab_manifest(amra_dir / "research_lab.yaml", lab_id="amra", bundle_type="amra_result_bundle")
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

    exit_code = cli.main(["labs", "--config", str(config_path), "onboarding-plan", "--json"])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert [lab["lab_id"] for lab in payload["labs"]] == ["abra", "amra", "aira"]
    assert payload["summary"] == {"ready": 2, "missing": 1, "blocked": 0}
    assert payload["labs"][2]["status"] == "missing"
