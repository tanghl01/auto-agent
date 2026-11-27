import json
from pathlib import Path

from ara.tools.formal_proof_packager import package_formal_proof_support


def test_formal_proof_packager_copies_reproducible_artifact_and_updates_index(tmp_path):
    source = tmp_path / "source"
    target_dir = source / "FormalConjectures" / "WrittenOnTheWallII"
    target_dir.mkdir(parents=True)
    target_file = target_dir / "GraphConjecture141.lean"
    target_file.write_text(
        "theorem WrittenOnTheWallII.GraphConjecture141.demo : True := by trivial\n",
        encoding="utf-8",
    )
    (source / ".lake").mkdir()
    (source / ".lake" / "cache").write_text("local cache", encoding="utf-8")
    (source / "lakefile.toml").write_text('name = "demo"\n', encoding="utf-8")
    (source / "lean-toolchain").write_text("leanprover/lean4:v4.27.0\n", encoding="utf-8")
    (source / "lake-manifest.json").write_text(
        json.dumps({"packages": [{"name": "mathlib", "rev": "v4.27.0"}]}),
        encoding="utf-8",
    )
    proof = tmp_path / "natural.md"
    proof.write_text("# Natural Proof\n", encoding="utf-8")

    repo = tmp_path / "formal_proof"
    repo.mkdir()
    (repo / ".gitignore").write_text(".lake/\n", encoding="utf-8")

    result = package_formal_proof_support(
        source_workspace=source,
        support_repo=repo,
        package_slug="demo_theorem",
        paper_title="A Demo Theorem",
        target_file="FormalConjectures/WrittenOnTheWallII/GraphConjecture141.lean",
        target_module="FormalConjectures.WrittenOnTheWallII.GraphConjecture141",
        target_theorems=["WrittenOnTheWallII.GraphConjecture141.demo"],
        natural_language_proof=proof,
        public_repository="https://github.com/example/formal_proof",
        run_build=False,
        commit=False,
        push=False,
    )

    package = repo / "demo_theorem"
    manifest = json.loads((package / "ARTIFACT_MANIFEST.json").read_text(encoding="utf-8"))

    assert result["verification_status"] == "packaged_unverified"
    assert result["placeholder_match_count"] == 0
    assert (package / "FormalConjectures" / "WrittenOnTheWallII" / "GraphConjecture141.lean").is_file()
    assert not (package / ".lake").exists()
    assert (package / "DEPENDENCIES_AND_REPRODUCTION.md").is_file()
    assert (package / "natural_language_proof.md").read_text(encoding="utf-8") == "# Natural Proof\n"
    assert manifest["mathlib_revision"] == "v4.27.0"
    assert manifest["public_url"] == "https://github.com/example/formal_proof/tree/main/demo_theorem"
    assert "`demo_theorem`" in (repo / "README.md").read_text(encoding="utf-8")
    assert "WrittenOnTheWallII.GraphConjecture141.demo" in (repo / "README.md").read_text(encoding="utf-8")
