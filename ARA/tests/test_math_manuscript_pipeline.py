import json
from pathlib import Path

from ara import cli
from ara.math_manuscript_pipeline import (
    MATH_MANUSCRIPT_WORKSPACE_SCHEMA_VERSION,
    build_math_manuscript_from_result_bundle,
)


ROOT = Path(__file__).parent.parent
AMRA_FIXTURE = ROOT / "tests" / "fixtures" / "bundles" / "amra_valid"
ERDOS866_BUNDLE = ROOT / "projects" / "erdos-866-new-bounds-20260718" / "result_bundle"
ERDOS1063_BUNDLE = (
    ROOT
    / "projects"
    / "erdos-1063-dense-prime-deletion-20260720"
    / "result_bundle"
)


def test_math_manuscript_pipeline_writes_formal_workspace(tmp_path):
    project_root = tmp_path / "projects" / "math-demo"

    payload = build_math_manuscript_from_result_bundle(
        AMRA_FIXTURE,
        project_root=project_root,
        project_name="math-demo",
        topic="Fixture formal math manuscript",
        compile_pdf=False,
        build_chinese=False,
    )

    assert payload["status"] == "completed"
    workspace = Path(payload["output_dir"])
    build_dir = workspace / "manuscript_build"
    formal_dir = workspace / "formal_manuscripts"
    manifest = json.loads((workspace / "manuscript_manifest.json").read_text(encoding="utf-8"))
    main_tex = (build_dir / "main.tex").read_text(encoding="utf-8")

    assert manifest["schema_version"] == MATH_MANUSCRIPT_WORKSPACE_SCHEMA_VERSION
    assert manifest["bundle_type"] == "amra_result_bundle"
    assert "The fixture theorem statement was Lean verified" in main_tex
    assert (build_dir / "formal_proof_support_manifest.json").is_file()
    assert (build_dir / "paper_validation_report.json").is_file()
    assert (build_dir / "generic_topvenue_preflight_review.json").is_file()
    assert (build_dir / "math_structural_preflight_review.json").is_file()
    assert (formal_dir / "main.v1.tex").is_file()
    assert (formal_dir / "source_archive.v1.zip").is_file()


def test_cli_manuscript_math_from_bundle(capsys, tmp_path):
    exit_code = cli.main(
        [
            "manuscript",
            "math-from-bundle",
            str(AMRA_FIXTURE),
            "--project",
            "math-cli",
            "--projects-dir",
            str(tmp_path / "projects"),
            "--topic",
            "Fixture formal math manuscript",
            "--no-compile",
            "--no-chinese",
            "--json",
        ]
    )

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "completed"
    assert Path(payload["manifest_path"]).is_file()


def test_erdos866_bundle_uses_claim_backed_manuscript_source(tmp_path):
    payload = build_math_manuscript_from_result_bundle(
        ERDOS866_BUNDLE,
        project_root=tmp_path / "projects" / "erdos-866-regenerated",
        project_name="erdos-866-regenerated",
        topic="Erdos Problem 866",
        compile_pdf=False,
        build_chinese=False,
    )

    assert payload["status"] == "completed"
    build_dir = Path(payload["output_dir"]) / "manuscript_build"
    main_tex = (build_dir / "main.tex").read_text(encoding="utf-8")
    contribution = (build_dir / "contribution_information.md").read_text(encoding="utf-8")

    assert "New Bounds and Algebraic Obstructions for an Erdős Pairwise-Sum Problem" in main_tex
    assert "\\input{sections/paraboloid}" in main_tex
    assert "both natural-language proofs and Lean-verified results" in contribution


def test_source_backed_nonlean_bundle_uses_claim_evidence_gate(tmp_path):
    payload = build_math_manuscript_from_result_bundle(
        ERDOS1063_BUNDLE,
        project_root=tmp_path / "projects" / "erdos-1063-regenerated",
        project_name="erdos-1063-regenerated",
        topic="Erdos Problem 1063",
        compile_pdf=False,
        build_chinese=False,
    )

    assert payload["status"] == "completed"
    workspace = Path(payload["output_dir"])
    build_dir = workspace / "manuscript_build"
    manifest = json.loads((workspace / "manuscript_manifest.json").read_text(encoding="utf-8"))
    support = json.loads(
        (build_dir / "formal_proof_support_manifest.json").read_text(encoding="utf-8")
    )
    structural = json.loads(
        (build_dir / "math_structural_preflight_review.json").read_text(encoding="utf-8")
    )
    reproducibility = (build_dir / "reproducibility_statement.md").read_text(
        encoding="utf-8"
    )

    assert manifest["support_package_verified"] is False
    assert manifest["claim_evidence_supported"] is True
    assert support["verification_status"] == "not_formally_verified"
    assert support["claim_evidence_status"] == "supported"
    assert "Problem/source record" in reproducibility
    assert "Lean support package" not in reproducibility
    assert support["public_url"] is None
    assert support["problem_url"] == "https://www.erdosproblems.com/1063"
    assert "Source evidence bundle: `result_bundle/` (repository-relative)" in reproducibility
    assert structural["lean_verified"] is False
    assert structural["claim_evidence_supported"] is True
    assert (
        "The validated AMRA bundle supplies claims admitted by ARA's evidence gate."
        in structural["strengths"]
    )
    assert not any("Lean verification" in issue for issue in structural["issues"])
