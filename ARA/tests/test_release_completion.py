import json
import shutil
from pathlib import Path

from ara import cli
from ara.release.status import evaluate_release_completion_status


FIXTURE = Path(__file__).parent / "fixtures" / "release_bundle"


def _copy_release_fixture(tmp_path: Path) -> Path:
    bundle = tmp_path / "release_bundle"
    shutil.copytree(FIXTURE, bundle)
    return bundle


def _set_reproduction_status(
    bundle: Path,
    *,
    status: str,
    project_completion_allowed: bool,
    validation_valid: bool = True,
) -> None:
    status_path = bundle / "reproduction_status.json"
    status_payload = json.loads(status_path.read_text(encoding="utf-8"))
    status_payload["status"] = status
    status_payload["project_completion_allowed"] = project_completion_allowed
    status_payload["validation_valid"] = validation_valid
    status_path.write_text(json.dumps(status_payload, indent=2), encoding="utf-8")

    manifest_path = bundle / "release_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["reproduction_status"]["status"] = status
    manifest["reproduction_status"]["project_completion_allowed"] = project_completion_allowed
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def test_release_completion_status_accepts_fixture():
    result = evaluate_release_completion_status(FIXTURE)
    payload = result.to_dict()

    assert result.status == "completed"
    assert result.completed
    assert result.project_completion_allowed
    assert payload["schema_version"] == "ara.release_completion_status.v1"
    assert payload["release_bundle_valid"] is True
    assert payload["reproduction_status"]["status"] == "pass"
    assert [reason["code"] for reason in payload["reasons"]] == [
        "release_bundle_valid",
        "independent_reproduction_passed",
    ]


def test_release_completion_status_needs_reproduction_when_status_missing(tmp_path):
    bundle = _copy_release_fixture(tmp_path)
    (bundle / "reproduction_status.json").unlink()

    result = evaluate_release_completion_status(bundle)

    assert result.status == "needs_reproduction"
    assert not result.project_completion_allowed
    assert result.release_bundle_valid is False
    assert any("reproduction_status.json is missing" in error for error in result.errors)
    assert any(reason["code"] == "independent_reproduction_required" for reason in result.reasons)


def test_release_completion_status_fails_when_independent_reproduction_failed(tmp_path):
    bundle = _copy_release_fixture(tmp_path)
    _set_reproduction_status(bundle, status="fail", project_completion_allowed=False)

    result = evaluate_release_completion_status(bundle)

    assert result.status == "failed"
    assert result.release_bundle_valid is True
    assert not result.project_completion_allowed
    assert any("not passing" in error for error in result.errors)
    assert any(reason["code"] == "independent_reproduction_failed" for reason in result.reasons)


def test_release_completion_status_blocks_invalid_release_manifest(tmp_path):
    bundle = _copy_release_fixture(tmp_path)
    manifest_path = bundle / "release_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest.pop("bundle_type")
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    result = evaluate_release_completion_status(bundle)

    assert result.status == "blocked"
    assert result.release_bundle_valid is False
    assert any("release_manifest.json field `bundle_type`" in error for error in result.errors)
    assert any(reason["code"] == "release_completion_blocked" for reason in result.reasons)


def test_release_status_cli_reports_completion(capsys):
    exit_code = cli.main(["release", "status", "tests/fixtures/release_bundle", "--json"])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "completed"
    assert payload["project_completion_allowed"] is True
