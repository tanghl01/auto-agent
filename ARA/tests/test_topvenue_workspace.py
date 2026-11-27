import hashlib
import json
import shutil
from pathlib import Path

import pytest

from ara.manuscript_workspace import (
    DEFAULT_WORKSPACES_ROOT,
    POINTER_SCHEMA_VERSION,
    WORKSPACE_CATEGORIES,
    WORKSPACE_SCHEMA_VERSION,
    TopVenueWorkspaceManager,
    WorkspaceError,
    sanitize_project_name,
)


def test_workspace_defaults_to_package_workspace_root():
    manager = TopVenueWorkspaceManager("Top Venue Demo")
    try:
        assert DEFAULT_WORKSPACES_ROOT == Path(__file__).resolve().parents[1] / "ara" / "workspaces"
        assert manager.workspace_root == DEFAULT_WORKSPACES_ROOT / "Top-Venue-Demo"
        for category in WORKSPACE_CATEGORIES:
            assert (manager.workspace_root / category).is_dir()
    finally:
        shutil.rmtree(manager.workspace_root, ignore_errors=True)


def test_workspace_records_hashes_versions_and_manifest(tmp_path: Path):
    manager = TopVenueWorkspaceManager("paper/demo", workspaces_root=tmp_path)

    first = manager.write_artifact(
        "formal_manuscripts",
        "main.tex",
        "\\section{Result}\nFirst version.\n",
        role="latex_source",
        metadata={"venue": "ICML", "content": "must not leak"},
    )
    second = manager.write_artifact(
        "formal_manuscripts",
        "main.tex",
        "\\section{Result}\nSecond version.\n",
        role="latex_source",
    )

    assert first.version == 1
    assert second.version == 2
    assert first.workspace_relative_path == "formal_manuscripts/main.v1.tex"
    assert second.workspace_relative_path == "formal_manuscripts/main.v2.tex"
    assert first.sha256 == hashlib.sha256("\\section{Result}\nFirst version.\n".encode()).hexdigest()
    assert first.metadata == {"venue": "ICML"}

    manifest = json.loads(manager.manifest_path.read_text(encoding="utf-8"))
    assert manifest["schema_version"] == WORKSPACE_SCHEMA_VERSION
    assert manifest["project"] == "paper-demo"
    assert [artifact["version"] for artifact in manifest["artifacts"]] == [1, 2]
    assert (manager.workspace_root / "versions" / "main.v1.json").is_file()
    assert len(manager.history_path.read_text(encoding="utf-8").splitlines()) == 2


def test_workspace_records_all_topvenue_artifact_categories(tmp_path: Path):
    source_root = tmp_path / "source"
    source_root.mkdir()
    files = {
        "formal_manuscripts": source_root / "paper.pdf",
        "reviews": source_root / "review.json",
        "revisions": source_root / "change-log.md",
        "submission_packages": source_root / "submission.zip",
    }
    for path in files.values():
        path.write_text(path.name, encoding="utf-8")

    manager = TopVenueWorkspaceManager("demo", workspaces_root=tmp_path / "workspaces")
    records = [
        manager.record_artifact(category, path, role=category)
        for category, path in files.items()
    ]

    assert {record.category for record in records} == set(WORKSPACE_CATEGORIES)
    assert all(Path(record.workspace_path).is_file() for record in records)
    assert all(record.source_path for record in records)


def test_pointer_metadata_contains_only_private_pointers(tmp_path: Path):
    manager = TopVenueWorkspaceManager("demo", workspaces_root=tmp_path)
    record = manager.write_artifact(
        "reviews",
        "review.json",
        '{"summary": "private review body"}',
        metadata={"score": 7, "review": "must not leak"},
    )

    metadata = manager.pointer_metadata([record])
    pointer = metadata["artifact_pointers"][0]

    assert metadata["schema_version"] == POINTER_SCHEMA_VERSION
    assert metadata["content_included"] is False
    assert pointer["content_included"] is False
    assert pointer["sha256"] == record.sha256
    assert pointer["workspace_relative_path"] == "reviews/review.v1.json"
    serialized = json.dumps(metadata)
    assert "private review body" not in serialized
    assert "must not leak" not in serialized


def test_record_pipeline_outputs_archives_known_private_stage_files(tmp_path: Path):
    project_root = tmp_path / "ara-project"
    paper_dir = project_root / "writing" / "paper"
    revisions_dir = project_root / "writing" / "revisions" / "round_1"
    paper_dir.mkdir(parents=True)
    revisions_dir.mkdir(parents=True)
    blueprint = project_root / "writing" / "PAPER_BLUEPRINT.md"
    tex = paper_dir / "main.tex"
    pdf = paper_dir / "main.pdf"
    zh_md = paper_dir / "main.zh.md"
    zh_tex = paper_dir / "main.zh.tex"
    review = revisions_dir / "review.json"
    blueprint.write_text("private blueprint", encoding="utf-8")
    tex.write_text("\\section{Paper}", encoding="utf-8")
    pdf.write_bytes(b"%PDF demo")
    zh_md.write_text("# 中文正式稿", encoding="utf-8")
    zh_tex.write_text("\\section{中文正式稿}", encoding="utf-8")
    review.write_text('{"overall": 7}', encoding="utf-8")

    manager = TopVenueWorkspaceManager("demo", workspaces_root=tmp_path / "workspaces")
    records = manager.record_pipeline_outputs(
        project_root,
        {
            "writing": {
                "blueprint_path": str(blueprint),
                "tex_path": str(tex),
                "pdf_path": str(pdf),
                "chinese_markdown_path": str(zh_md),
                "chinese_tex_path": str(zh_tex),
            },
            "revision": {"rounds": 1},
        },
    )

    assert [record.category for record in records].count("formal_manuscripts") == 5
    assert [record.category for record in records].count("reviews") == 1
    assert all(Path(record.workspace_path).is_file() for record in records)


@pytest.mark.parametrize("project_name,slug", [("alpha beta", "alpha-beta"), ("../bad", "bad")])
def test_project_names_are_sanitized(project_name: str, slug: str):
    assert sanitize_project_name(project_name) == slug


def test_empty_project_name_is_rejected():
    with pytest.raises(WorkspaceError):
        sanitize_project_name(" ... ")
