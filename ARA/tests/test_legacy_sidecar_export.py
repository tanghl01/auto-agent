import hashlib
import json
from pathlib import Path

from ara import cli
from ara.labs.bundle_ingest import validate_result_bundle
from ara.labs.legacy_sidecar import export_legacy_sidecar


def _write_legacy_project(path: Path, *, domain: str = "blockchain_security", final_paper: bool = True) -> None:
    (path / "idea").mkdir(parents=True)
    (path / "exp").mkdir()
    (path / "analysis_reports" / "report_20260518_000000").mkdir(parents=True)
    (path / "writing" / "paper").mkdir(parents=True)
    (path / "idea" / "proposal.md").write_text("# Demo proposal\n", encoding="utf-8")
    (path / "idea" / "metadata.json").write_text(json.dumps({"research_domain": domain}), encoding="utf-8")
    (path / "exp" / "results_summary.json").write_text(json.dumps({"ok": True}), encoding="utf-8")
    (path / "exp" / "execution_report.json").write_text(json.dumps({"status": "completed"}), encoding="utf-8")
    (path / "analysis_reports" / "index.json").write_text(json.dumps({"reports": []}), encoding="utf-8")
    (path / "analysis_reports" / "report_20260518_000000" / "analysis_report.pdf").write_bytes(b"%PDF-1.4\n")
    (path / "pipeline_results.json").write_text(json.dumps({"state": "completed"}), encoding="utf-8")
    (path / "pipeline_status.json").write_text(
        json.dumps(
            {
                "status": "completed",
                "completed_at": "2026-05-18T00:00:00+00:00",
                "topic": "demo",
            }
        ),
        encoding="utf-8",
    )
    if final_paper:
        (path / "writing" / "paper" / "main.pdf").write_bytes(b"%PDF-1.4\n")
        (path / "writing" / "paper" / "main.tex").write_text("\\section{Demo}\n", encoding="utf-8")


def _file_hashes(root: Path) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        hashes[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def test_export_legacy_sidecar_writes_valid_legacy_compatible_bundle(tmp_path):
    project = tmp_path / "blockchain-static-alert-grouping-20260514"
    sidecar = tmp_path / "sidecar"
    _write_legacy_project(project)
    before_hashes = _file_hashes(project)

    result = export_legacy_sidecar(project, sidecar)

    assert result.valid
    assert _file_hashes(project) == before_hashes
    assert set(result.files_written) == {
        "artifact_manifest.json",
        "artifacts/legacy_artifact_index.json",
        "artifacts/legacy_missing_evidence.json",
        "artifacts/legacy_project_snapshot.json",
        "bundle_manifest.json",
        "claims.json",
        "limitations.md",
        "writing_brief.md",
    }

    validation = validate_result_bundle(sidecar)
    assert validation.valid
    assert validation.metadata["validation_profile"] == "legacy-compatible"
    assert validation.bundle_type == "legacy_sidecar_result_bundle"

    manifest = json.loads((sidecar / "bundle_manifest.json").read_text(encoding="utf-8"))
    assert manifest["compatibility_status"] == "partial"
    assert manifest["source_compatibility_status"] == "read_only_compatible"
    assert manifest["canonical_lab_id"] == "abra"
    assert manifest["target_bundle_type"] == "abra_result_bundle"
    assert manifest["read_only_source"] is True
    assert "No native result-bundle claims.json" in " ".join(manifest["missing_evidence"])

    claims = json.loads((sidecar / "claims.json").read_text(encoding="utf-8"))
    assert claims["claims"][0]["status"] == "partial"
    assert claims["claims"][0]["supported_by"] == [
        "legacy_project_snapshot",
        "legacy_artifact_index",
        "legacy_missing_evidence",
    ]

    artifact_manifest = json.loads((sidecar / "artifact_manifest.json").read_text(encoding="utf-8"))
    source_paths = {artifact["legacy_path"] for artifact in artifact_manifest["legacy_source_artifacts"]}
    assert "writing/paper/main.pdf" in source_paths
    assert "exp/results_summary.json" in source_paths


def test_cli_legacy_export_sidecar_emits_json(tmp_path, capsys):
    projects_dir = tmp_path / "projects"
    project = projects_dir / "blockchain-incident-readiness-20260514"
    sidecar = tmp_path / "sidecar"
    _write_legacy_project(project)

    exit_code = cli.main(
        [
            "legacy",
            "--projects-dir",
            str(projects_dir),
            "export-sidecar",
            project.name,
            "--out",
            str(sidecar),
            "--json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)

    assert exit_code == 0
    assert payload["valid"] is True
    assert payload["compatibility_status"] == "partial"
    assert payload["snapshot"]["canonical_lab_id"] == "abra"
    assert payload["validation"]["valid"] is True
    assert payload["validation"]["metadata"]["validation_profile"] == "legacy-compatible"


def test_partial_legacy_sidecar_records_missing_evidence(tmp_path):
    project = tmp_path / "imo-proof-search-20260518"
    sidecar = tmp_path / "sidecar"
    _write_legacy_project(project, domain="math", final_paper=False)

    result = export_legacy_sidecar(project, sidecar)
    manifest = json.loads((sidecar / "bundle_manifest.json").read_text(encoding="utf-8"))
    limitations = (sidecar / "limitations.md").read_text(encoding="utf-8")

    assert result.valid
    assert manifest["canonical_lab_id"] == "amra"
    assert manifest["target_bundle_type"] == "amra_result_bundle"
    assert manifest["compatibility_status"] == "partial"
    assert "No final paper artifact was found" in " ".join(manifest["missing_evidence"])
    assert "No final paper artifact was found" in limitations


def test_export_sidecar_rejects_output_inside_source(tmp_path):
    project = tmp_path / "blockchain-static-alert-grouping-20260514"
    _write_legacy_project(project)

    result = export_legacy_sidecar(project, project / "sidecar")

    assert not result.valid
    assert "inside the legacy source project" in result.errors[0]
    assert not (project / "sidecar").exists()
