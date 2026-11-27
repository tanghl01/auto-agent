import json
from pathlib import Path

from ara import cli
from ara.migration import build_rename_compatibility_report


def _write_minimal_repo(root: Path) -> None:
    (root / "ara").mkdir(parents=True)
    (root / "ara" / "__init__.py").write_text('"""ARA test package."""\n', encoding="utf-8")
    (root / "docs").mkdir()
    (root / "docs" / "ara_physical_rename_migration.zh.md").write_text(
        "从 `auto-research-agent` 迁移到 `ara`，Python 包保持 `ara`。\n",
        encoding="utf-8",
    )
    (root / "README.md").write_text(
        "Run `python3 -m ara migration check-rename --json` before renaming.\n",
        encoding="utf-8",
    )
    scripts = root / "scripts"
    scripts.mkdir()
    for name in [
        "run_engineering_harness.sh",
        "start_ara_watchdog.sh",
        "status_ara_watchdog.sh",
        "stop_ara_watchdog.sh",
    ]:
        (scripts / name).write_text("# placeholder\n", encoding="utf-8")


def test_rename_check_accepts_legacy_repo_slug(tmp_path):
    root = tmp_path / "auto-research-agent"
    _write_minimal_repo(root)

    report = build_rename_compatibility_report(root=root, generated_at="2026-05-18T14:30:00Z")

    assert report["schema_version"] == "ara.rename_compatibility.v1"
    assert report["status"] == "ok"
    assert report["current_repo_slug"] == "auto-research-agent"
    assert report["target_repo_slug"] == "ara"
    assert report["python_package"] == "ara"
    by_id = {check["id"]: check for check in report["checks"]}
    assert by_id["repository_directory_slug"]["compatibility_state"] == "legacy_slug_current"
    assert by_id["legacy_reference_scan"]["status"] == "pass"
    assert report["summary"]["unsafe_reference_count"] == 0


def test_rename_check_accepts_target_repo_slug_with_documented_fallback(tmp_path):
    root = tmp_path / "ara"
    _write_minimal_repo(root)

    report = build_rename_compatibility_report(root=root, generated_at="2026-05-18T14:30:00Z")

    assert report["status"] == "ok"
    by_id = {check["id"]: check for check in report["checks"]}
    assert by_id["repository_directory_slug"]["status"] == "pass"
    assert by_id["legacy_path_fallback"]["status"] == "pass"


def test_rename_check_blocks_runtime_legacy_package_and_script_references(tmp_path):
    root = tmp_path / "auto-research-agent"
    _write_minimal_repo(root)
    (root / "auto_research_agent").mkdir()
    (root / "scripts" / "unsafe.sh").write_text(
        "cd /home/biostar/work/projects/auto-research-agent\n",
        encoding="utf-8",
    )

    report = build_rename_compatibility_report(root=root, generated_at="2026-05-18T14:30:00Z")

    assert report["status"] == "blocked"
    by_id = {check["id"]: check for check in report["checks"]}
    assert by_id["python_package_name"]["status"] == "blocked"
    assert by_id["legacy_reference_scan"]["status"] == "blocked"
    assert report["summary"]["unsafe_reference_count"] == 1
    assert report["unsafe_references"][0]["path"] == "scripts/unsafe.sh"


def test_rename_check_cli_emits_machine_readable_payload(capsys):
    exit_code = cli.main(["migration", "check-rename", "--json"])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == "ara.rename_compatibility.v1"
    assert payload["status"] == "ok"
    assert payload["legacy_repo_slug"] == "auto-research-agent"
    assert payload["target_repo_slug"] == "ara"
    assert payload["remote_repository_rename"]["status"] == "completed"
