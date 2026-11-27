import json
import shutil
from pathlib import Path

from ara.release.bundle import build_release_bundle, validate_release_bundle


FIXTURE = Path(__file__).parent / "fixtures" / "release_bundle"
RESULT_FIXTURE = Path(__file__).parent / "fixtures" / "bundles" / "aira_valid"
REPRODUCTION_FIXTURE = Path(__file__).parent / "fixtures" / "reproduction_bundle"


def _copy_release_fixture(tmp_path: Path) -> Path:
    bundle = tmp_path / "release_bundle"
    shutil.copytree(FIXTURE, bundle)
    return bundle


def _copy_clean_reproduction_fixture(tmp_path: Path) -> Path:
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


def test_release_bundle_validation_accepts_fixture():
    result = validate_release_bundle(FIXTURE)
    payload = result.to_dict()

    assert result.valid
    assert payload["schema_version"] == "ara.release_bundle.validation.v1"
    assert payload["metadata"]["bundle_type"] == "ara_release_bundle"
    assert payload["metadata"]["domain_result_bundle"]["bundle_type"] == "aira_result_bundle"
    assert payload["metadata"]["reproduction_status"]["project_completion_allowed"] is True
    assert payload["domain_result_validation"]["valid"] is True
    assert payload["reproduction_bundle_validation"]["valid"] is True


def test_release_bundle_validation_rejects_missing_reproduction_status(tmp_path):
    bundle = _copy_release_fixture(tmp_path)
    (bundle / "reproduction_status.json").unlink()

    result = validate_release_bundle(bundle)

    assert not result.valid
    assert any("reproduction_status.json" in error for error in result.errors)


def test_release_bundle_validation_accepts_structural_failed_status_when_manifest_matches(tmp_path):
    bundle = _copy_release_fixture(tmp_path)
    status_path = bundle / "reproduction_status.json"
    status = json.loads(status_path.read_text(encoding="utf-8"))
    status["status"] = "fail"
    status["project_completion_allowed"] = False
    status_path.write_text(json.dumps(status, indent=2), encoding="utf-8")
    manifest_path = bundle / "release_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["reproduction_status"]["status"] = "fail"
    manifest["reproduction_status"]["project_completion_allowed"] = False
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    result = validate_release_bundle(bundle)

    assert result.valid
    assert result.metadata["reproduction_status"]["status"] == "fail"
    assert result.metadata["reproduction_status"]["project_completion_allowed"] is False


def test_release_build_materializes_valid_bundle_without_mutating_sources(tmp_path):
    source_reproduction = _copy_clean_reproduction_fixture(tmp_path)
    out = tmp_path / "release_out"

    result = build_release_bundle(
        paper=source_reproduction / "paper.tex",
        result_bundle=RESULT_FIXTURE,
        reproduction_bundle=source_reproduction,
        out=out,
    )

    assert result.valid
    assert validate_release_bundle(out).valid
    assert not (source_reproduction / "independent_reproduction_report.md").exists()
    assert not (source_reproduction / "reproduction_status.json").exists()
    assert not (source_reproduction / ".ara_reproduction_workspace").exists()
    assert (out / "independent_reproduction_report.md").exists()
    assert (out / "reproduction_status.json").exists()
    assert not (out / "reproduction_bundle" / "reproduction_status.json").exists()
    assert not (out / "reproduction_bundle" / ".ara_reproduction_workspace").exists()


def test_release_build_rejects_non_empty_output_directory(tmp_path):
    source_reproduction = _copy_clean_reproduction_fixture(tmp_path)
    out = tmp_path / "release_out"
    out.mkdir()
    (out / "keep.txt").write_text("do not overwrite\n", encoding="utf-8")

    result = build_release_bundle(
        paper=source_reproduction / "paper.tex",
        result_bundle=RESULT_FIXTURE,
        reproduction_bundle=source_reproduction,
        out=out,
    )

    assert not result.valid
    assert (out / "keep.txt").read_text(encoding="utf-8") == "do not overwrite\n"
    assert any("not empty" in error for error in result.errors)


def test_release_build_rejects_output_inside_source_bundle(tmp_path):
    source_reproduction = _copy_clean_reproduction_fixture(tmp_path)

    result = build_release_bundle(
        paper=source_reproduction / "paper.tex",
        result_bundle=RESULT_FIXTURE,
        reproduction_bundle=source_reproduction,
        out=source_reproduction / "release_out",
    )

    assert not result.valid
    assert not (source_reproduction / "release_out").exists()
    assert any("inside a source bundle" in error for error in result.errors)
