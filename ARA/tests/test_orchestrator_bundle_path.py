import json
import shutil
from pathlib import Path

from ara import cli
from ara.orchestrator import BUNDLE_BACKED_ORCHESTRATOR_SCHEMA_VERSION, Orchestrator
from ara.labs.registry import LabRegistry
from ara.pipeline_contract import BUNDLE_BACKED_STAGES


ROOT = Path(__file__).parent.parent
IDEA = ROOT / "tests" / "fixtures" / "ideas" / "defi_replay_reproducibility_boundary_audits.md"
RESULT_FIXTURE = ROOT / "tests" / "fixtures" / "bundles" / "aira_valid"
RELEASE_FIXTURE = ROOT / "tests" / "fixtures" / "release_bundle"


def _cfg(tmp_path: Path) -> dict[str, object]:
    return {
        "output": {"projects_dir": str(tmp_path / "projects")},
        "execution": {"python_path": "/usr/bin/python3"},
        "llm": {"backend": "codex-cli", "codex_cli": {}},
        "reference_validation": {
            "enabled": True,
            "live_lookup": False,
            "require_live_verification": False,
            "backends": ["curated"],
        },
    }


def _write_config(tmp_path: Path) -> Path:
    path = tmp_path / "config.yaml"
    path.write_text(
        """\
output:
  projects_dir: projects
execution:
  python_path: /usr/bin/python3
llm:
  backend: codex-cli
  codex_cli: {}
reference_validation:
  enabled: true
  live_lookup: false
  require_live_verification: false
  backends:
    - curated
""",
        encoding="utf-8",
    )
    return path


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
    - runs/*/aira_result_bundle/**
  exclude: []
bundles:
  produced:
    - aira_result_bundle
safety:
  max_wall_time_minutes: 5
  network_policy: none
  destructive_commands: false
  live_model_calls: false
""",
        encoding="utf-8",
    )


def _write_amra_manifest(path: Path) -> None:
    path.write_text(
        """\
lab_id: amra
system_name: AMRA
full_name: Test AMRA Lab
domain: formal_math
legacy:
  repo_names: []
  lab_ids: []
entrypoints:
  agent_cli:
    - python3 -m amra
  direct_tools: []
commands:
  allow_prefixes:
    - python3 -m amra
  deny_patterns:
    - rm -rf
artifacts:
  include:
    - amra_result_bundle/**
  exclude: []
bundles:
  produced:
    - amra_result_bundle
interfaces:
  smoke_commands:
    known_problem:
      command: python3 -m amra run-known-problem-smoke --problem imo_2025_p1 --max-seconds 60 --out amra_known_problem_bundle --json
      output_bundle: amra_result_bundle
      deterministic: true
      llm_calls: 0
safety:
  max_wall_time_minutes: 5
  network_policy: none
  destructive_commands: false
  live_model_calls: false
""",
        encoding="utf-8",
    )


def _write_native_amra_bundle(path: Path) -> None:
    path.mkdir(parents=True)
    (path / "artifact_manifest.json").write_text(
        json.dumps(
            {
                "bundle_schema_version": "amra.result_bundle.v1",
                "artifacts": [
                    {"path": "verified_declarations.json", "kind": "lean_verified_declarations"},
                    {"path": "lean_build_report.json", "kind": "lean_build_report"},
                ],
            }
        ),
        encoding="utf-8",
    )
    (path / "verified_declarations.json").write_text(
        json.dumps(
            {
                "problem_id": "imo_2025_p1",
                "declarations": [
                    {
                        "full_name": "AMRA.KnownProblemSmoke.fixture_identity",
                        "statement": "theorem fixture_identity (n : Nat) : n = n",
                        "status": "lean_verified",
                        "lean_verified": True,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (path / "lean_build_report.json").write_text(
        json.dumps({"status": "passed", "generated_at": "2026-05-19T00:00:00Z"}),
        encoding="utf-8",
    )
    (path / "writing_brief.md").write_text("Use only Lean verified claims.\n", encoding="utf-8")
    (path / "limitations.md").write_text("Known-problem smoke only.\n", encoding="utf-8")


def test_orchestrator_bundle_backed_dry_run_writes_structured_state(tmp_path):
    orch = Orchestrator(_cfg(tmp_path), "bundle-demo")

    payload = orch.run_bundle_backed_dry_run(
        topic="",
        enabled=True,
        idea_path=IDEA,
        result_bundle=RESULT_FIXTURE,
        release_bundle=RELEASE_FIXTURE,
    )

    assert payload["schema_version"] == BUNDLE_BACKED_ORCHESTRATOR_SCHEMA_VERSION
    assert payload["mode"] == "bundle_backed"
    assert payload["dry_run"] is True
    assert payload["state"] == "completed"
    assert payload["stage_order"] == list(BUNDLE_BACKED_STAGES)
    assert payload["stages"]["literature_scout"]["status"] == "completed"
    assert payload["stages"]["result_bundle_ingest"]["status"] == "completed"
    assert payload["stages"]["claim_backed_drafting"]["data"]["allowed_claims"][0]["claim_id"] == "aira-c1"
    assert payload["stages"]["independent_reproduction"]["status"] == "completed"
    assert payload["stages"]["release_bundle"]["status"] == "completed"

    project_root = tmp_path / "projects" / "bundle-demo"
    status = json.loads((project_root / "pipeline_status.json").read_text(encoding="utf-8"))
    assert status["schema_version"] == BUNDLE_BACKED_ORCHESTRATOR_SCHEMA_VERSION
    assert status["mode"] == "bundle_backed"
    assert status["dry_run"] is True
    assert status["state"] == "completed"
    assert status["current_stage"] == "release_bundle"
    assert status["stages"]["release_bundle"]["state"] == "completed"
    assert status["stages"]["lab_dispatch"]["dry_run"] is True

    run_payload = json.loads((project_root / "pipeline_run.json").read_text(encoding="utf-8"))
    assert run_payload["mode"] == "bundle_backed"
    assert run_payload["dry_run"] is True
    assert run_payload["state"] == "completed"

    results = json.loads((project_root / "pipeline_results.json").read_text(encoding="utf-8"))
    assert results["state"] == "completed"
    assert results["contract"]["release_completion"]["status"] == "completed"

    events = [
        json.loads(line)
        for line in (project_root / "pipeline_events.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert events[0]["event"] == "pipeline_started"
    assert any(event["event"] == "stage_completed" and event["stage"] == "release_bundle" for event in events)
    assert events[-1]["event"] == "pipeline_finished"


def test_orchestrator_bundle_backed_dry_run_records_blocked_gate(tmp_path):
    orch = Orchestrator(_cfg(tmp_path), "bundle-blocked")

    payload = orch.run_bundle_backed_dry_run(
        topic="Exact replay",
        enabled=True,
        idea_text=(
            "# Exact Replay\n\n"
            "This has no novelty and is the same as prior work. It would just reproduce the existing "
            "baseline without a new contribution, gap, benchmark, or differentiator."
        ),
        result_bundle=RESULT_FIXTURE,
        release_bundle=RELEASE_FIXTURE,
    )

    assert payload["state"] == "blocked"
    assert payload["stages"]["lab_dispatch"]["status"] == "blocked"
    assert payload["stages"]["lab_dispatch"]["blocked_by"] == "novelty_gate"
    assert payload["gates"][0]["gate"] == "novelty_gate"
    assert payload["gates"][0]["blocking"] is True

    status = json.loads((tmp_path / "projects" / "bundle-blocked" / "pipeline_status.json").read_text(encoding="utf-8"))
    assert status["state"] == "blocked"
    assert status["stages"]["release_bundle"]["blocked_by"] == "novelty_gate"


def test_orchestrator_bundle_backed_execution_runs_dispatch_and_ingests_bundle(monkeypatch, tmp_path):
    lab_dir = tmp_path / "aira"
    lab_dir.mkdir()
    _write_aira_manifest(lab_dir / "research_lab.yaml")
    registry = LabRegistry(
        base_dir=tmp_path,
        labs={"aira": {"path_candidates": ["aira"], "manifest": "research_lab.yaml"}},
    )
    orch = Orchestrator(_cfg(tmp_path), "bundle-exec")

    def fake_dispatch(entry, *, mode, output_dir, dry_run, timeout_seconds):
        shutil.copytree(RESULT_FIXTURE, output_dir)
        return {
            "schema_version": "ara.manifest_dispatch.v1",
            "lab_id": entry.lab_id,
            "command_name": f"bundle-{mode}",
            "dispatch_kind": "bundle_execution",
            "mode": mode,
            "dry_run": dry_run,
            "status": "passed",
            "message": "fake dispatch wrote fixture bundle",
            "lab": entry.to_dict(),
            "command": {
                "argv": ["python3", "-m", "aira", "run-fixture-benchmark", "--out", str(output_dir), "--json"],
                "cwd": str(entry.path),
            },
            "checks": [],
            "execution": {"exit_code": 0, "stdout": "", "stderr": "", "duration_seconds": 0.01, "timed_out": False},
            "errors": [],
            "blocked_reasons": [],
            "expected_bundle_path": str(output_dir),
        }

    monkeypatch.setattr("ara.orchestrator.dispatch_lab_bundle_command", fake_dispatch)

    payload = orch.run_bundle_backed_execution(lab_id="aira", lab_registry=registry, dispatch_mode="smoke")

    assert payload["schema_version"] == BUNDLE_BACKED_ORCHESTRATOR_SCHEMA_VERSION
    assert payload["mode"] == "bundle_backed"
    assert payload["dry_run"] is False
    assert payload["state"] == "pending"
    assert payload["stages"]["lab_dispatch"]["status"] == "completed"
    assert payload["stages"]["result_bundle_ingest"]["status"] == "completed"
    assert payload["stages"]["claim_backed_drafting"]["data"]["allowed_claims"][0]["claim_id"] == "aira-c1"
    assert payload["result_bundle"]["validation"]["valid"] is True
    assert Path(payload["result_bundle"]["path"]).exists()

    project_root = tmp_path / "projects" / "bundle-exec"
    status = json.loads((project_root / "pipeline_status.json").read_text(encoding="utf-8"))
    assert status["mode"] == "bundle_backed"
    assert status["dry_run"] is False
    assert status["state"] == "pending"
    assert status["stages"]["lab_dispatch"]["data"]["dispatch"]["dispatch_kind"] == "bundle_execution"

    results = json.loads((project_root / "pipeline_results.json").read_text(encoding="utf-8"))
    assert results["result_bundle"]["validation"]["bundle_type"] == "aira_result_bundle"


def test_orchestrator_bundle_backed_execution_adapts_amra_native_bundle(monkeypatch, tmp_path):
    lab_dir = tmp_path / "amra"
    lab_dir.mkdir()
    _write_amra_manifest(lab_dir / "research_lab.yaml")
    registry = LabRegistry(
        base_dir=tmp_path,
        labs={"amra": {"path_candidates": ["amra"], "manifest": "research_lab.yaml"}},
    )
    orch = Orchestrator(_cfg(tmp_path), "amra-exec")

    def fake_dispatch(entry, *, mode, output_dir, dry_run, timeout_seconds):
        _write_native_amra_bundle(Path(output_dir))
        return {
            "schema_version": "ara.manifest_dispatch.v1",
            "lab_id": entry.lab_id,
            "command_name": f"bundle-{mode}",
            "dispatch_kind": "bundle_execution",
            "mode": mode,
            "dry_run": dry_run,
            "status": "passed",
            "message": "fake AMRA dispatch wrote native bundle",
            "lab": entry.to_dict(),
            "command": {
                "argv": ["python3", "-m", "amra", "run-known-problem-smoke"],
                "cwd": str(entry.path),
            },
            "checks": [],
            "execution": {"exit_code": 0, "stdout": "", "stderr": "", "duration_seconds": 0.01, "timed_out": False},
            "errors": [],
            "blocked_reasons": [],
            "expected_bundle_path": str(output_dir),
        }

    monkeypatch.setattr("ara.orchestrator.dispatch_lab_bundle_command", fake_dispatch)

    payload = orch.run_bundle_backed_execution(
        lab_id="amra",
        lab_registry=registry,
        dispatch_mode="known-problem-smoke",
    )

    assert payload["stages"]["lab_dispatch"]["status"] == "completed"
    assert payload["stages"]["lab_dispatch"]["data"]["result_bundle_handoff"]["status"] == "materialized"
    assert payload["stages"]["result_bundle_ingest"]["status"] == "completed"
    assert payload["result_bundle"]["validation"]["bundle_type"] == "amra_result_bundle"
    assert payload["stages"]["claim_backed_drafting"]["data"]["allowed_claims"][0]["claim_id"].startswith("amra-")


def test_cli_pipeline_run_bundle_backed_dry_run(capsys, tmp_path):
    config_path = _write_config(tmp_path)

    exit_code = cli.main(
        [
            "pipeline",
            "--config",
            str(config_path),
            "run",
            "--bundle-backed",
            "--idea",
            str(IDEA),
            "--result-bundle",
            str(RESULT_FIXTURE),
            "--release-bundle",
            str(RELEASE_FIXTURE),
            "--dry-run",
            "--json",
        ]
    )

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == BUNDLE_BACKED_ORCHESTRATOR_SCHEMA_VERSION
    assert payload["state"] == "completed"
    assert payload["project_name"] == "defi-replay-reproducibility-boundary-audits"
    assert payload["stages"]["release_bundle"]["status"] == "completed"
    assert Path(payload["artifacts"]["pipeline_results"]).exists()
