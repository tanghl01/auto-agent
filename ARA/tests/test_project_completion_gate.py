import json
import shutil
from pathlib import Path

from ara import cli
from ara.release.status import evaluate_project_completion_status


FIXTURE = Path(__file__).parent / "fixtures" / "release_bundle"


def _copy_release_fixture(tmp_path: Path) -> Path:
    bundle = tmp_path / "release_bundle"
    shutil.copytree(FIXTURE, bundle)
    return bundle


def test_project_completion_status_accepts_reproduced_release_fixture():
    result = evaluate_project_completion_status(FIXTURE)
    payload = result.to_dict()

    assert result.completed
    assert result.project_completion_allowed is True
    assert payload["schema_version"] == "ara.project_completion_status.v1"
    assert payload["status"] == "completed"
    assert payload["release_completion"]["status"] == "completed"
    assert payload["reproduction_gate"]["status"] == "pass"
    assert payload["reproduction_gate"]["metadata"]["supported_claims"]["allowed_claim_count"] == 1


def test_project_completion_status_needs_reproduction_when_status_is_missing(tmp_path):
    bundle = _copy_release_fixture(tmp_path)
    (bundle / "reproduction_status.json").unlink()

    result = evaluate_project_completion_status(bundle)

    assert result.status == "needs_reproduction"
    assert result.project_completion_allowed is False
    assert any("reproduction_status.json is missing" in error for error in result.errors)
    assert any(reason["code"] == "independent_reproduction_required" for reason in result.reasons)


def test_project_completion_status_rejects_stale_reproduction_status(tmp_path):
    bundle = _copy_release_fixture(tmp_path)
    metrics_path = bundle / "reproduction_bundle" / "artifacts" / "metrics.json"
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    metrics["metrics"]["score"] = 0.5
    metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    result = evaluate_project_completion_status(bundle)

    assert result.status == "needs_reproduction"
    assert result.project_completion_allowed is False
    assert result.reproduction_gate is not None
    assert result.reproduction_gate["status"] == "stale"
    assert any(reason["code"] == "independent_reproduction_stale" for reason in result.reasons)
    assert any("does not match current reproduction" in error or "stale" in error for error in result.errors)


def test_project_completion_status_rejects_claims_without_reproduction_checks(tmp_path):
    bundle = _copy_release_fixture(tmp_path)
    expected_path = bundle / "reproduction_bundle" / "expected_results.json"
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    for result in expected["results"]:
        result.pop("claim_id", None)
    expected_path.write_text(json.dumps(expected, indent=2), encoding="utf-8")

    result = evaluate_project_completion_status(bundle)

    assert result.status == "blocked"
    assert result.project_completion_allowed is False
    assert result.reproduction_gate is not None
    assert result.reproduction_gate["status"] == "inconsistent"
    assert any(reason["code"] == "supported_claims_inconsistent" for reason in result.reasons)
    assert any("no passing expected-result check" in error for error in result.errors)


def test_project_complete_status_cli_reports_json(capsys):
    exit_code = cli.main(
        ["projects", "complete-status", "--release-bundle", "tests/fixtures/release_bundle", "--json"]
    )

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == "ara.project_completion_status.v1"
    assert payload["status"] == "completed"
    assert payload["project_completion_allowed"] is True
