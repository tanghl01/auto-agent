"""Shared filesystem management for ARA projects."""

import json
import hashlib
import os
import tempfile
from pathlib import Path
from typing import Any


def atomic_write_json(path: Path, data: Any) -> Path:
    """Publish a complete JSON document with an atomic rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(data, indent=2, ensure_ascii=False)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", delete=False,
    ) as handle:
        temporary_path = Path(handle.name)
        try:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        except BaseException:
            handle.close()
            temporary_path.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)
    return path


def file_digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


class ProjectFS:
    """Manages the directory structure for a single research project.

    Layout:
        projects/{name}/
        ├── idea/
        │   ├── funnel/
        │   ├── metadata.json
        │   ├── proposal.md
        │   └── references/
        │   └── seeds/
        ├── exp/
        │   ├── task_plan.json
        │   └── {experiment_name}/
        ├── analysis_reports/
        ├── analysis_reports/
        └── drafts/
            ├── manuscript_scaffold.md
            ├── claim_evidence_matrix.md
            ├── figure_options.md
            └── author_decisions.md
    """

    def __init__(self, projects_dir: str, project_name: str):
        self.root = Path(projects_dir) / project_name
        self._ensure_dirs()

    def _ensure_dirs(self) -> None:
        for subdir in [
            "idea/funnel",
            "idea/references",
            "idea/seeds",
            "exp",
            "analysis_reports",
            "drafts",
        ]:
            (self.root / subdir).mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Path helpers
    # ------------------------------------------------------------------

    @property
    def idea_dir(self) -> Path:
        return self.root / "idea"

    @property
    def exp_dir(self) -> Path:
        return self.root / "exp"

    @property
    def writing_dir(self) -> Path:
        return self.root / "writing"

    @property
    def drafts_dir(self) -> Path:
        return self.root / "drafts"

    @property
    def analysis_reports_dir(self) -> Path:
        return self.root / "analysis_reports"

    # ------------------------------------------------------------------
    # Read / Write helpers
    # ------------------------------------------------------------------

    def write_text(self, rel_path: str, content: str) -> Path:
        p = self.root / rel_path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return p

    def read_text(self, rel_path: str) -> str:
        return (self.root / rel_path).read_text(encoding="utf-8")

    def write_json(self, rel_path: str, data: Any) -> Path:
        return atomic_write_json(self.root / rel_path, data)

    def append_jsonl(self, rel_path: str, data: Any) -> Path:
        p = self.root / rel_path
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(data, ensure_ascii=False) + "\n")
        return p

    def read_json(self, rel_path: str) -> Any:
        return json.loads((self.root / rel_path).read_text(encoding="utf-8"))

    def exists(self, rel_path: str) -> bool:
        return (self.root / rel_path).exists()

    def list_dir(self, rel_path: str = "") -> list[str]:
        d = self.root / rel_path
        if not d.is_dir():
            return []
        return sorted(e.name for e in d.iterdir())
