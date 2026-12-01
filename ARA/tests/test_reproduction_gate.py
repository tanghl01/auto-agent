import json
import shutil
from pathlib import Path

from ara.reproduction.bundle import validate_reproduction_bundle
from ara.reproduction.checker import run_reproduction_check
from ara.shared_fs import file_digest


FIXTURE = Path(__file__).parent / "fixtures" / "reproduction_bundle"


def _copy_fixture(tmp_path: Path) -> Path:
    bundle = tmp_path / "reproduction_bundle"
    shutil.copytree(FIXTURE, bundle)
    return bundle


def test_reproduction_bundle_validation_accepts_release_fixture():
    result = validate_reproduction_bundle(FIXTURE)
    payload = result.to_dict()

    assert result.valid
    assert payload["schema_version"] == "ara.reproduction_bundle.validation.v1"
    assert payload["metadata"]["gate_ready"] is True
    assert payload["metadata"]["expected_result_count"] == 5
    assert payload["metadata"]["generic_expected_result_count"] == 2
    assert payload["metadata"]["domain_template_count"] == 3
    assert "fixture_metrics" in payload["metadata"]["artifact_ids"]
    assert "abra_replay_evidence" in payload["metadata"]["artifact_ids"]
    assert not result.errors


def test_reproduction_gate_runs_fixture_in_isolated_workspace(tmp_path):
    bundle = _copy_fixture(tmp_path)
    (bundle / "reproduction_status.json").write_text('{"status": "poisoned"}\n', encoding="utf-8")
    out_dir = tmp_path / "gate"

    result = run_reproduction_check(bundle, output_dir=out_dir)

    assert result.status == "pass"
    assert result.project_completion_allowed is True
    assert [check["status"] for check in result.result_checks] == ["pass", "pass", "pass", "pass", "pass"]
    assert {check["template"] for check in result.result_checks if check["comparison"] == "domain_template"} == {
        "abra.replay_evidence.v1",
        "amra.lean_proof.v1",
        "aira.benchmark.v1",
    }
    assert result.workspace_path is not None and result.workspace_path.exists()
    assert "artifacts/metrics.json" in result.consumed_files
    assert "artifacts/domain/abra_replay_evidence.json" in result.consumed_files
    assert "reproduction_status.json" not in result.consumed_files
    assert (out_dir / "independent_reproduction_report.md").exists()

    status_payload = json.loads((out_dir / "reproduction_status.json").read_text(encoding="utf-8"))
    assert status_payload["schema_version"] == "ara.independent_reproduction_status.v1"
    assert status_payload["status"] == "pass"
    assert status_payload["project_completion_allowed"] is True
    assert status_payload["validation"]["valid"] is True


def test_reproduction_gate_fails_on_mismatched_required_result(tmp_path):
    bundle = _copy_fixture(tmp_path)
    metrics_path = bundle / "artifacts" / "metrics.json"
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    metrics["metrics"]["score"] = 0.5
    metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    result = run_reproduction_check(bundle, output_dir=tmp_path / "gate")

    assert result.status == "fail"
    assert result.project_completion_allowed is False
    assert any(check["id"] == "fixture_score" and check["status"] == "fail" for check in result.result_checks)


def test_reproduction_gate_independently_recomputes_metrics_from_pinned_evidence(tmp_path):
    bundle = _copy_fixture(tmp_path)
    evidence = bundle / "artifacts/predictions.csv"
    evidence.write_text("actual,predicted\na,a\na,b\n", encoding="utf-8")
    manifest_path = bundle / "artifact_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["artifacts"].append({"artifact_id": "predictions", "path": "artifacts/predictions.csv", "kind": "data"})
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    expected_path = bundle / "expected_results.json"
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    expected["results"][0].update(expected=0.5, recompute={
        "metric": "accuracy", "artifact_id": "predictions", "sha256": file_digest(evidence),
    })
    expected_path.write_text(json.dumps(expected), encoding="utf-8")
    metrics_path = bundle / "artifacts/metrics.json"
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    metrics["metrics"]["score"] = 0.5
    metrics_path.write_text(json.dumps(metrics), encoding="utf-8")

    result = run_reproduction_check(bundle, output_dir=tmp_path / "gate")
    assert result.status == "pass", result.to_dict()
    check = result.result_checks[0]
    assert check["verification"] == "metric_recomputation"
    assert check["recomputed"] == 0.5

    metrics["metrics"]["score"] = 0.6
    metrics_path.write_text(json.dumps(metrics), encoding="utf-8")
    result = run_reproduction_check(bundle, output_dir=tmp_path / "gate")
    assert result.status == "fail"
    assert "differs from recomputed value" in result.result_checks[0]["message"]

    evidence.write_text("actual,predicted\na,b\na,a\n", encoding="utf-8")
    result = run_reproduction_check(bundle, output_dir=tmp_path / "gate")
    assert result.status == "fail"
    assert "SHA-256 mismatch" in result.result_checks[0]["message"]


def test_reproduction_gate_supports_conditional_pass_for_optional_checks(tmp_path):
    bundle = _copy_fixture(tmp_path)
    expected_path = bundle / "expected_results.json"
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    expected["results"].append(
        {
            "result_id": "optional_case_count_stress",
            "artifact_id": "fixture_metrics",
            "json_path": "$.metrics.case_count",
            "expected": 999,
            "comparison": "exact",
            "optional": True
        }
    )
    expected_path.write_text(json.dumps(expected, indent=2), encoding="utf-8")

    result = run_reproduction_check(bundle, output_dir=tmp_path / "gate")

    assert result.status == "conditional_pass"
    assert result.project_completion_allowed is True
    assert any(check["id"] == "optional_case_count_stress" and check["status"] == "warn" for check in result.result_checks)
    assert any("Optional check did not pass" in warning for warning in result.warnings)


def test_reproduction_gate_fails_when_no_executable_checks_are_declared(tmp_path):
    bundle = _copy_fixture(tmp_path)
    expected_path = bundle / "expected_results.json"
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    expected["results"] = []
    expected["domain_templates"] = []
    expected_path.write_text(json.dumps(expected, indent=2), encoding="utf-8")

    result = run_reproduction_check(bundle, output_dir=tmp_path / "gate")

    assert result.status == "fail"
    assert result.project_completion_allowed is False
    assert result.workspace_path is not None and result.workspace_path.exists()
    assert "No executable expected-result checks" in "\n".join(result.errors)


def test_reproduction_bundle_validation_rejects_artifact_paths_outside_bundle(tmp_path):
    bundle = _copy_fixture(tmp_path)
    manifest_path = bundle / "artifact_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["artifacts"][0]["path"] = "../outside.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    result = validate_reproduction_bundle(bundle)

    assert not result.valid
    assert any("safe relative path within the bundle" in error for error in result.errors)


def test_reproduction_gate_fails_on_invalid_abra_domain_template(tmp_path):
    bundle = _copy_fixture(tmp_path)
    replay_path = bundle / "artifacts" / "domain" / "abra_replay_evidence.json"
    replay = json.loads(replay_path.read_text(encoding="utf-8"))
    replay["replay"]["rpc_access"] = "live"
    replay_path.write_text(json.dumps(replay, indent=2), encoding="utf-8")

    result = run_reproduction_check(bundle, output_dir=tmp_path / "gate")

    assert result.status == "fail"
    assert any(
        check["id"] == "abra_replay_template"
        and check["status"] == "fail"
        and "live RPC" in check["message"]
        for check in result.result_checks
    )


def test_reproduction_bundle_validation_rejects_unknown_domain_template(tmp_path):
    bundle = _copy_fixture(tmp_path)
    expected_path = bundle / "expected_results.json"
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    expected["domain_templates"][0]["template"] = "abra.live_rpc.v1"
    expected_path.write_text(json.dumps(expected, indent=2), encoding="utf-8")

    result = validate_reproduction_bundle(bundle)

    assert not result.valid
    assert any("domain_templates[0].template" in error for error in result.errors)
