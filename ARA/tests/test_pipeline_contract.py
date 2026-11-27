import json
import shutil
from pathlib import Path

from ara.labs.registry import LabRegistry
from ara.orchestrator import PIPELINE_STAGES
from ara.pipeline_contract import (
    BUNDLE_BACKED_STAGES,
    build_claim_backed_drafting_context,
    bundle_backed_pipeline_enabled,
    evaluate_bundle_backed_pipeline_contract,
)


ROOT = Path(__file__).parent
IDEA = Path("tests/fixtures/ideas/defi_replay_reproducibility_boundary_audits.md")
RESULT_FIXTURE = ROOT / "fixtures" / "bundles" / "aira_valid"
REPRODUCTION_FIXTURE = ROOT / "fixtures" / "reproduction_bundle"
RELEASE_FIXTURE = ROOT / "fixtures" / "release_bundle"


def _write_lab_manifest(path: Path, lab_id: str = "demo") -> None:
    path.write_text(
        f"""\
lab_id: {lab_id}
system_name: Demo Lab
full_name: Demo Research Lab
domain: demo
entrypoints:
  agent_cli:
    - python3 -m demo
  direct_tools: []
commands:
  allow_prefixes:
    - python3 -m demo
  deny_patterns: []
artifacts:
  include:
    - runs/*/bundle_manifest.json
  exclude: []
bundles:
  produced:
    - aira_result_bundle
safety:
  max_wall_time_minutes: 30
  network_policy: restricted
  destructive_commands: false
""",
        encoding="utf-8",
    )


def _registry(tmp_path: Path) -> LabRegistry:
    lab_dir = tmp_path / "demo-lab"
    lab_dir.mkdir()
    _write_lab_manifest(lab_dir / "research_lab.yaml")
    return LabRegistry(
        base_dir=tmp_path,
        labs={"demo": {"path_candidates": ["demo-lab"], "manifest": "research_lab.yaml"}},
    )


def _copy_reproduction_fixture(tmp_path: Path) -> Path:
    bundle = tmp_path / "reproduction_bundle"
    shutil.copytree(
        REPRODUCTION_FIXTURE,
        bundle,
        ignore=shutil.ignore_patterns(
            ".ara_reproduction_workspace",
            "independent_reproduction_report.md",
            "reproduction_status.json",
        ),
    )
    return bundle


def test_bundle_backed_feature_flag_defaults_to_legacy_contract():
    result = evaluate_bundle_backed_pipeline_contract(topic="demo", enabled=False)
    payload = result.to_dict()

    assert result.final_state == "legacy"
    assert payload["feature_flag"]["enabled"] is False
    assert payload["feature_flag"]["legacy_pipeline_preserved"] is True
    assert [stage["stage"] for stage in payload["stages"]] == list(PIPELINE_STAGES)
    assert [stage["status"] for stage in payload["stages"]] == ["legacy"] * len(PIPELINE_STAGES)


def test_bundle_backed_feature_flag_can_be_enabled_from_config_or_env():
    assert bundle_backed_pipeline_enabled({"pipeline": {"bundle_backed": {"enabled": True}}})
    assert bundle_backed_pipeline_enabled(env={"ARA_BUNDLE_BACKED_PIPELINE": "true"})
    assert not bundle_backed_pipeline_enabled(env={"ARA_BUNDLE_BACKED_PIPELINE": "false"})


def test_bundle_backed_contract_accepts_valid_bundle_and_release(tmp_path):
    reproduction = _copy_reproduction_fixture(tmp_path)

    result = evaluate_bundle_backed_pipeline_contract(
        enabled=True,
        topic="DeFi replay reproducibility",
        idea_path=IDEA,
        lab_id="demo",
        lab_registry=_registry(tmp_path),
        result_bundle=RESULT_FIXTURE,
        paper=reproduction / "paper.tex",
        reproduction_bundle=reproduction,
        release_output=tmp_path / "release_bundle",
    )
    payload = result.to_dict()

    assert result.final_state == "completed"
    assert [stage["stage"] for stage in payload["stages"]] == list(BUNDLE_BACKED_STAGES)
    assert result.stage("lab_dispatch").data["command"] == [
        "python3",
        "-m",
        "demo",
        "run",
        "--goal",
        "DeFi replay reproducibility",
        "--mode",
        "smoke",
    ]
    assert result.gate("result_bundle_ingest").status == "pass"
    assert result.drafting_context is not None
    assert result.drafting_context.valid
    assert result.drafting_context.allowed_claims[0]["claim_id"] == "aira-c1"
    assert result.drafting_context.citable_claims[0]["claim_id"] == "aira-c1"
    assert result.gate("independent_reproduction").status == "pass"
    assert result.gate("release_bundle").status == "pass"
    assert payload["release_build"]["valid"] is True
    assert payload["release_completion"]["status"] == "completed"


def test_bundle_backed_contract_accepts_existing_release_bundle():
    result = evaluate_bundle_backed_pipeline_contract(
        enabled=True,
        topic="",
        idea_path=IDEA,
        result_bundle=RESULT_FIXTURE,
        release_bundle=RELEASE_FIXTURE,
    )
    payload = result.to_dict()

    assert result.final_state == "completed"
    assert [stage["stage"] for stage in payload["stages"]] == list(BUNDLE_BACKED_STAGES)
    assert result.stage("independent_reproduction").status == "completed"
    assert result.stage("release_bundle").status == "completed"
    assert result.gate("release_bundle").status == "pass"
    assert result.release_completion is not None
    assert result.release_completion.status == "completed"
    assert payload["release_completion"]["project_completion_allowed"] is True
    assert payload["metadata"]["release_completion"]["status"] == "completed"


def test_novelty_reject_blocks_lab_dispatch(tmp_path):
    rejected_idea = (
        "# Exact Replay\n\n"
        "This has no novelty and is the same as prior work. It would just reproduce the existing "
        "baseline without a new contribution, gap, benchmark, or differentiator."
    )

    result = evaluate_bundle_backed_pipeline_contract(
        enabled=True,
        topic="Exact replay",
        idea_text=rejected_idea,
        lab_id="demo",
        lab_registry=_registry(tmp_path),
        result_bundle=RESULT_FIXTURE,
    )

    assert result.final_state == "blocked"
    assert result.gate("novelty_gate").status == "block"
    assert result.stage("lab_dispatch").status == "blocked"
    assert result.stage("lab_dispatch").blocked_by == "novelty_gate"
    assert result.stage("lab_dispatch").data == {}


def test_invalid_result_bundle_blocks_claim_backed_drafting(tmp_path):
    invalid_bundle = tmp_path / "invalid_result_bundle"
    shutil.copytree(RESULT_FIXTURE, invalid_bundle)
    (invalid_bundle / "claims.json").unlink()

    result = evaluate_bundle_backed_pipeline_contract(
        enabled=True,
        topic="DeFi replay reproducibility",
        idea_path=IDEA,
        lab_id="demo",
        lab_registry=_registry(tmp_path),
        result_bundle=invalid_bundle,
    )

    assert result.final_state == "failed"
    assert result.gate("result_bundle_ingest").status == "block"
    assert result.stage("claim_backed_drafting").status == "blocked"
    assert result.stage("claim_backed_drafting").blocked_by == "result_bundle_ingest"
    assert any("Missing required bundle file: claims.json" in error for error in result.errors)


def test_failed_reproduction_blocks_release_completion(tmp_path):
    reproduction = _copy_reproduction_fixture(tmp_path)
    metrics_path = reproduction / "artifacts" / "metrics.json"
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    metrics["metrics"]["score"] = 0.5
    metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    result = evaluate_bundle_backed_pipeline_contract(
        enabled=True,
        topic="DeFi replay reproducibility",
        idea_path=IDEA,
        lab_id="demo",
        lab_registry=_registry(tmp_path),
        result_bundle=RESULT_FIXTURE,
        paper=reproduction / "paper.tex",
        reproduction_bundle=reproduction,
        release_output=tmp_path / "release_bundle",
    )

    assert result.final_state == "failed"
    assert result.gate("independent_reproduction").status == "block"
    assert result.stage("independent_reproduction").status == "failed"
    assert result.stage("release_bundle").status == "blocked"
    assert result.release_build is not None
    assert result.release_build.reproduction_run is not None
    assert result.release_build.reproduction_run.project_completion_allowed is False
    assert result.release_completion is not None
    assert result.release_completion.status == "failed"


def test_claim_backed_drafting_only_exposes_citable_claims(tmp_path):
    bundle = tmp_path / "mixed_claims"
    shutil.copytree(RESULT_FIXTURE, bundle)
    claims_path = bundle / "claims.json"
    claims = json.loads(claims_path.read_text(encoding="utf-8"))
    claims["claims"].append(
        {
            "claim_id": "blocked-c1",
            "claim": "This negative result should not be cited as a supported finding.",
            "status": "unsupported",
            "reproduction_status": "reproduced",
            "supported_by": ["reproduction_status"],
            "limitations": ["Unsupported fixture claim."],
        }
    )
    claims_path.write_text(json.dumps(claims, indent=2), encoding="utf-8")

    context = build_claim_backed_drafting_context(bundle)

    assert context.valid
    assert [claim["claim_id"] for claim in context.allowed_claims] == ["aira-c1"]
    assert [claim["claim_id"] for claim in context.citable_claims] == ["aira-c1"]
    assert [claim["claim_id"] for claim in context.blocked_claims] == ["blocked-c1"]
