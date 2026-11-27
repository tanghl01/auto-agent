import json
from pathlib import Path

import pytest

from ara import cli
from ara.labs.bundle_ingest import materialize_result_bundle_handoff, validate_result_bundle
from ara.labs.dispatcher import DispatchRequest, build_agent_command
from ara.labs.registry import LabRegistry
from ara.reproduction.bundle import validate_reproduction_bundle
from ara.reproduction.checker import run_reproduction_check


BUNDLE_FIXTURES = Path(__file__).parent / "fixtures" / "bundles"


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
  deny_patterns:
    - rm -rf
artifacts:
  include:
    - runs/*/artifact_manifest.json
  exclude: []
bundles:
  produced:
    - demo_bundle
safety:
  max_wall_time_minutes: 30
  network_policy: restricted
  destructive_commands: false
""",
        encoding="utf-8",
    )


def _write_result_bundle(path: Path) -> None:
    path.mkdir(parents=True)
    (path / "bundle_manifest.json").write_text(
        json.dumps({"bundle_type": "demo_bundle", "domain": "demo", "created_at": "2026-05-18T00:00:00Z"}),
        encoding="utf-8",
    )
    (path / "artifact_manifest.json").write_text(
        json.dumps({"artifacts": [{"artifact_id": "artifact-1", "path": "results.json"}]}),
        encoding="utf-8",
    )
    (path / "drafting_brief.md").write_text("Use this for a public draft scaffold.\n", encoding="utf-8")
    (path / "limitations.md").write_text("Demo limitations are intentionally small.\n", encoding="utf-8")
    (path / "results.json").write_text(json.dumps({"ok": True}), encoding="utf-8")
    (path / "claims.json").write_text(
        json.dumps(
            {
                "claims": [
                    {
                        "claim_id": "c1",
                        "claim": "Demo claim is supported.",
                        "status": "supported",
                        "evidence_level": "demo",
                        "supported_by": ["artifact-1"],
                        "limitations": [],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )


def _write_reproduction_bundle(path: Path) -> None:
    path.mkdir(parents=True)
    (path / "paper.tex").write_text("\\section{Demo}\n", encoding="utf-8")
    (path / "README_REPRODUCE.md").write_text("Run the listed scripts to reproduce the claims.\n", encoding="utf-8")
    (path / "artifact_manifest.json").write_text(json.dumps({"artifacts": []}), encoding="utf-8")
    (path / "claims.json").write_text(json.dumps({"claims": []}), encoding="utf-8")
    (path / "expected_results.json").write_text(json.dumps({"claims": []}), encoding="utf-8")
    (path / "tolerance.json").write_text(json.dumps({"claims": []}), encoding="utf-8")


def test_lab_registry_loads_manifest_from_configured_candidate(tmp_path):
    lab_dir = tmp_path / "demo-lab"
    lab_dir.mkdir()
    _write_lab_manifest(lab_dir / "research_lab.yaml", lab_id="demo")

    registry = LabRegistry(
        base_dir=tmp_path,
        labs={"demo": {"path_candidates": ["demo-lab"], "manifest": "research_lab.yaml"}},
    )

    entry = registry.inspect("demo")

    assert entry.found
    assert entry.valid
    assert entry.status == "found"
    assert entry.manifest is not None
    assert entry.manifest.lab_id == "demo"
    assert entry.manifest.produced_bundles == ["demo_bundle"]
    assert entry.to_dict()["entrypoints"]["agent_cli"] == ["python3 -m demo"]
    assert entry.to_dict()["artifact_globs"]["include"] == ["runs/*/artifact_manifest.json"]
    assert entry.to_dict()["safety"]["destructive_commands"] is False


def test_lab_registry_supports_legacy_repo_alias_and_missing_status(tmp_path):
    registry = LabRegistry(
        base_dir=tmp_path,
        labs={
            "demo": {
                "path_candidates": ["missing-demo"],
                "manifest": "research_lab.yaml",
                "legacy_repo_names": ["old-demo"],
            }
        },
    )

    entry = registry.inspect("old-demo")

    assert entry.lab_id == "demo"
    assert entry.status == "missing"
    assert not entry.valid


def test_dispatcher_builds_command_without_executing(tmp_path):
    lab_dir = tmp_path / "demo-lab"
    lab_dir.mkdir()
    _write_lab_manifest(lab_dir / "research_lab.yaml", lab_id="demo")
    registry = LabRegistry(
        base_dir=tmp_path,
        labs={"demo": {"path_candidates": ["demo-lab"], "manifest": "research_lab.yaml"}},
    )

    command = build_agent_command(registry.inspect("demo"), DispatchRequest(lab_id="demo", goal="prove x", mode="smoke"))

    assert command == ["python3", "-m", "demo", "run", "--goal", "prove x", "--mode", "smoke"]


def test_cli_labs_inspect_exposes_manifest_contract(tmp_path, capsys):
    lab_dir = tmp_path / "demo-lab"
    lab_dir.mkdir()
    _write_lab_manifest(lab_dir / "research_lab.yaml", lab_id="demo")
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        f"""\
output:
  projects_dir: projects
labs:
  demo:
    path_candidates:
      - {lab_dir}
    manifest: research_lab.yaml
""",
        encoding="utf-8",
    )

    exit_code = cli.main(["labs", "--config", str(config_path), "inspect", "demo", "--json"])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "found"
    assert payload["entrypoints"]["agent_cli"] == ["python3 -m demo"]
    assert payload["bundle_types"] == ["demo_bundle"]
    assert payload["artifact_globs"]["include"] == ["runs/*/artifact_manifest.json"]
    assert payload["safety"]["network_policy"] == "restricted"


def test_result_bundle_validation_accepts_minimum_contract(tmp_path):
    bundle = tmp_path / "bundle"
    _write_result_bundle(bundle)

    result = validate_result_bundle(bundle)

    assert result.valid
    assert result.metadata["claim_count"] == 1
    assert result.metadata["canonical_brief_file"] == "drafting_brief.md"
    assert result.metadata["legacy_file_aliases"] == {"drafting_brief.md": "writing_brief.md"}
    assert result.to_dict()["schema_version"] == "ara.result_bundle.validation.v1"
    assert result.to_dict()["files"]["claims.json"]["present"] is True
    assert result.to_dict()["files"]["drafting_brief.md"]["present"] is True


def test_result_bundle_validation_accepts_legacy_writing_brief_alias(tmp_path):
    bundle = tmp_path / "bundle"
    _write_result_bundle(bundle)
    (bundle / "drafting_brief.md").rename(bundle / "writing_brief.md")

    result = validate_result_bundle(bundle)
    payload = result.to_dict()

    assert result.valid
    assert payload["files"]["drafting_brief.md"]["present"] is False
    assert payload["files"]["writing_brief.md"]["present"] is True
    assert any("writing_brief.md is accepted as a legacy alias" in warning for warning in result.warnings)


def test_result_bundle_validation_rejects_missing_claims(tmp_path):
    bundle = tmp_path / "bundle"
    _write_result_bundle(bundle)
    (bundle / "claims.json").unlink()

    result = validate_result_bundle(bundle)

    assert not result.valid
    assert "Missing required bundle file: claims.json" in result.errors


def test_result_bundle_validation_rejects_claim_without_evidence(tmp_path):
    bundle = tmp_path / "bundle"
    _write_result_bundle(bundle)
    (bundle / "claims.json").write_text(
        json.dumps(
            {
                "claims": [
                    {
                        "claim_id": "c1",
                        "claim": "Demo claim is supported.",
                        "status": "supported",
                        "supported_by": ["artifact-1"],
                        "limitations": [],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    result = validate_result_bundle(bundle)

    assert not result.valid
    assert "claims[0] must include evidence_level, verification_status, or reproduction_status." in result.errors


def test_result_bundle_validation_rejects_abra_l1_fork_replay_claim(tmp_path):
    bundle = tmp_path / "abra_result_bundle"
    _write_result_bundle(bundle)
    (bundle / "bundle_manifest.json").write_text(
        json.dumps(
            {
                "bundle_type": "abra_result_bundle",
                "domain": "blockchain_security",
                "created_at": "2026-05-18T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )
    (bundle / "claims.json").write_text(
        json.dumps(
            {
                "claims": [
                    {
                        "claim_id": "c1",
                        "claim": "The exploit was fork replayed successfully.",
                        "status": "supported",
                        "evidence_level": "L1",
                        "supported_by": ["artifact-1"],
                        "limitations": [],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    result = validate_result_bundle(bundle)

    assert not result.valid
    assert "claims[0] claims fork replay reproduction but evidence_level is below L4." in result.errors


@pytest.mark.parametrize(
    ("fixture_name", "bundle_type"),
    [
        ("amra_valid", "amra_result_bundle"),
        ("abra_valid", "abra_result_bundle"),
        ("aira_valid", "aira_result_bundle"),
    ],
)
def test_result_bundle_validation_accepts_domain_fixtures(fixture_name, bundle_type):
    result = validate_result_bundle(BUNDLE_FIXTURES / fixture_name)
    payload = result.to_dict()

    assert result.valid
    assert payload["schema_version"] == "ara.result_bundle.validation.v1"
    assert payload["bundle_type"] == bundle_type
    assert payload["metadata"]["validation_profile"] == "ecosystem"
    assert payload["metadata"]["claim_count"] == 1
    assert payload["metadata"]["artifact_count"] >= 1
    assert payload["metadata"]["canonical_brief_file"] == "drafting_brief.md"
    assert payload["files"]["drafting_brief.md"]["present"] is True
    assert payload["files"]["writing_brief.md"]["present"] is False
    assert not any("legacy alias" in warning for warning in payload["warnings"])
    assert {check["status"] for check in payload["checks"]} <= {"pass", "warn"}


def test_result_bundle_validation_checks_aira_production_handoff_inputs(tmp_path):
    bundle = tmp_path / "aira_production_bundle"
    artifacts = bundle / "artifacts"
    artifacts.mkdir(parents=True)
    (bundle / "bundle_manifest.json").write_text(
        json.dumps(
            {
                "schema_version": "ara.result_bundle.v1",
                "bundle_type": "aira_result_bundle",
                "domain": "ai_ml",
                "created_at": "2026-05-20T00:00:00Z",
                "ara_handoff": {
                    "artifact": "artifacts/ara_handoff.json",
                    "validation_profile": "ara-production",
                },
            }
        ),
        encoding="utf-8",
    )
    (bundle / "artifact_manifest.json").write_text(
        json.dumps(
            {
                "artifacts": [
                    {
                        "artifact_id": "ara_handoff",
                        "path": "artifacts/ara_handoff.json",
                        "kind": "ara_handoff",
                    },
                    {
                        "artifact_id": "reproduction_status",
                        "path": "artifacts/reproduction_status.json",
                        "kind": "reproduction_status",
                    },
                    {
                        "artifact_id": "production_plan",
                        "path": "artifacts/production_plan.json",
                        "kind": "production_plan",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    (artifacts / "ara_handoff.json").write_text(
        json.dumps(
            {
                "schema_version": "aira.ara_handoff.v1",
                "status": "ready",
                "validation_profile": "ara-production",
                "gate_profile": "ara-public-bundle-reproduction-gate.v1",
                "dispatch": {
                    "lab_id": "aira",
                    "profile": "production-local",
                    "bundle_type": "aira_result_bundle",
                    "validation_profile": "ara-production",
                    "allowed_interfaces": ["research_lab.yaml", "aira_result_bundle"],
                },
                "required_gate_inputs": {
                    "bundle_manifest": "bundle_manifest.json",
                    "artifact_manifest": "artifact_manifest.json",
                    "claims": "claims.json",
                    "production_plan": "artifacts/production_plan.json",
                    "reproduction_status": "artifacts/reproduction_status.json",
                    "writing_brief": "writing_brief.md",
                },
            }
        ),
        encoding="utf-8",
    )
    (artifacts / "production_plan.json").write_text(json.dumps({"plan_id": "p1"}), encoding="utf-8")
    (artifacts / "reproduction_status.json").write_text(json.dumps({"status": "pass"}), encoding="utf-8")
    (bundle / "writing_brief.md").write_text("Production handoff drafting brief.\n", encoding="utf-8")
    (bundle / "limitations.md").write_text("Production-local deterministic fixture only.\n", encoding="utf-8")
    (bundle / "claims.json").write_text(
        json.dumps(
            {
                "claims": [
                    {
                        "claim_id": "aira-prod-c1",
                        "claim": "AIRA production-local handoff completed with reproduced status.",
                        "status": "confirmed",
                        "reproduction_status": "reproduced",
                        "supported_by": ["reproduction_status"],
                        "limitations": ["Static local handoff fixture."],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    result = validate_result_bundle(bundle)
    payload = result.to_dict()

    assert result.valid
    assert {check["id"]: check["status"] for check in payload["checks"]}["aira_production_handoff"] == "pass"
    assert payload["metadata"]["aira_production_handoff"]["required_gate_inputs_present"] is True
    assert payload["metadata"]["aira_production_handoff"]["required_gate_input_count"] == 6


def test_result_bundle_validation_rejects_missing_aira_production_handoff_input(tmp_path):
    bundle = tmp_path / "aira_production_bundle"
    artifacts = bundle / "artifacts"
    artifacts.mkdir(parents=True)
    (bundle / "bundle_manifest.json").write_text(
        json.dumps(
            {
                "schema_version": "ara.result_bundle.v1",
                "bundle_type": "aira_result_bundle",
                "domain": "ai_ml",
                "created_at": "2026-05-20T00:00:00Z",
                "ara_handoff": {
                    "artifact": "artifacts/ara_handoff.json",
                    "validation_profile": "ara-production",
                },
            }
        ),
        encoding="utf-8",
    )
    (bundle / "artifact_manifest.json").write_text(
        json.dumps(
            {
                "artifacts": [
                    {
                        "artifact_id": "ara_handoff",
                        "path": "artifacts/ara_handoff.json",
                        "kind": "ara_handoff",
                    },
                    {
                        "artifact_id": "reproduction_status",
                        "path": "artifacts/reproduction_status.json",
                        "kind": "reproduction_status",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    (artifacts / "ara_handoff.json").write_text(
        json.dumps(
            {
                "dispatch": {
                    "lab_id": "aira",
                    "profile": "production-local",
                    "bundle_type": "aira_result_bundle",
                    "validation_profile": "ara-production",
                    "allowed_interfaces": ["research_lab.yaml", "aira_result_bundle"],
                },
                "required_gate_inputs": {
                    "missing_plan": "artifacts/production_plan.json",
                },
            }
        ),
        encoding="utf-8",
    )
    (artifacts / "reproduction_status.json").write_text(json.dumps({"status": "pass"}), encoding="utf-8")
    (bundle / "writing_brief.md").write_text("Production handoff drafting brief.\n", encoding="utf-8")
    (bundle / "limitations.md").write_text("Production-local deterministic fixture only.\n", encoding="utf-8")
    (bundle / "claims.json").write_text(
        json.dumps(
            {
                "claims": [
                    {
                        "claim_id": "aira-prod-c1",
                        "claim": "AIRA production-local handoff completed with reproduced status.",
                        "status": "confirmed",
                        "reproduction_status": "reproduced",
                        "supported_by": ["reproduction_status"],
                        "limitations": ["Static local handoff fixture."],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    result = validate_result_bundle(bundle)

    assert not result.valid
    assert any("missing_plan" in error for error in result.errors)


def test_amra_native_bundle_handoff_materializes_ara_ingest_contract(tmp_path):
    bundle = tmp_path / "amra_native"
    bundle.mkdir()
    (bundle / "artifact_manifest.json").write_text(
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
    (bundle / "verified_declarations.json").write_text(
        json.dumps(
            {
                "schema_version": "amra.verified_declarations.v1",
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
    (bundle / "lean_build_report.json").write_text(
        json.dumps({"schema_version": "amra.lean_build_report.v1", "status": "passed", "generated_at": "2026-05-19T00:00:00Z"}),
        encoding="utf-8",
    )
    (bundle / "writing_brief.md").write_text("Use only Lean verified claims.\n", encoding="utf-8")
    (bundle / "limitations.md").write_text("Known-problem smoke only.\n", encoding="utf-8")

    handoff = materialize_result_bundle_handoff(bundle, lab_id="amra")
    result = validate_result_bundle(bundle)

    assert handoff["status"] == "materialized"
    assert handoff["verified_declaration_count"] == 1
    assert result.valid
    assert result.bundle_type == "amra_result_bundle"
    assert result.metadata["claim_count"] == 1
    assert (bundle / "artifact_manifest.amra.json").exists()


@pytest.mark.parametrize(
    ("fixture_name", "expected_error"),
    [
        ("amra_invalid_proof_sketch", "marks a natural-language proof sketch as formally verified"),
        ("abra_invalid_l1_fork_replay", "claims fork replay reproduction but evidence_level is below L4"),
        ("aira_invalid_unreproduced", "marks an AIRA claim confirmed without a reproduced reproduction_status"),
        ("invalid_missing_artifact", "references artifacts not declared in artifact_manifest.json"),
    ],
)
def test_result_bundle_validation_rejects_invalid_domain_fixtures(fixture_name, expected_error):
    result = validate_result_bundle(BUNDLE_FIXTURES / fixture_name)

    assert not result.valid
    assert any(expected_error in error for error in result.errors)


def test_reproduction_bundle_validation_accepts_minimum_contract(tmp_path):
    bundle = tmp_path / "repro"
    _write_reproduction_bundle(bundle)

    result = validate_reproduction_bundle(bundle)

    assert result.valid
    assert result.warnings


def test_reproduction_run_writes_gate_outputs(tmp_path):
    bundle = tmp_path / "repro"
    _write_reproduction_bundle(bundle)
    out_dir = tmp_path / "gate"

    result = run_reproduction_check(bundle, output_dir=out_dir)

    assert result.status == "fail"
    assert result.validation_valid
    assert (out_dir / "independent_reproduction_report.md").exists()
    status_payload = json.loads((out_dir / "reproduction_status.json").read_text(encoding="utf-8"))
    assert status_payload["status"] == "fail"
    assert status_payload["project_completion_allowed"] is False


def test_cli_bundle_validate_subcommand(tmp_path, capsys):
    bundle = tmp_path / "bundle"
    _write_result_bundle(bundle)

    exit_code = cli.main(["bundles", "validate", str(bundle), "--json"])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["valid"] is True


def test_cli_literature_and_idea_gates(tmp_path, capsys):
    assert cli.main(["literature", "scout", "--topic", "agentic theorem proving", "--json"]) == 0
    literature_payload = json.loads(capsys.readouterr().out)
    assert any("benchmark" in query for query in literature_payload["search_queries"])

    idea = tmp_path / "idea.md"
    idea.write_text(
        "# Agentic theorem proving benchmark audit\n\n"
        "This idea is novel because it contrasts against prior baselines and will evaluate "
        "reproducible proof-search behavior across benchmark theorem statements. The study "
        "scope is IMO-style algebra problems with fixed prompts, executable artifacts, "
        "rerun logs, pass/fail metrics, and an explicit baseline comparison.",
        encoding="utf-8",
    )

    assert cli.main(["ideas", "evaluate", str(idea), "--json"]) == 0
    idea_payload = json.loads(capsys.readouterr().out)
    assert idea_payload["decision"] == "accept"
