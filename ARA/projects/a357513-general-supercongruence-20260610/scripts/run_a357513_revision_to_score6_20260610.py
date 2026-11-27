#!/usr/bin/env python3
"""Run ARA's revision agent on A357513 with a target self-review score of 6."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import yaml

ARA_ROOT = Path(__file__).resolve().parents[3]
if str(ARA_ROOT) not in sys.path:
    sys.path.insert(0, str(ARA_ROOT))

from ara.agents.revision import RevisionAgent
from ara.llm import LLMClient
from ara.shared_fs import ProjectFS


PROJECT_NAME = "a357513-general-supercongruence-20260610"
PROJECT_ROOT = ARA_ROOT / "projects" / PROJECT_NAME
MANUSCRIPT_BUILD = PROJECT_ROOT / "writing" / "math_manuscript" / "manuscript_build"
PAPER_DIR = PROJECT_ROOT / "writing" / "paper"
REVISION_STATUS = PROJECT_ROOT / "writing" / "math_manuscript" / "reviews" / "revision_to_score6_status.json"


def load_cfg() -> dict:
    cfg = yaml.safe_load((ARA_ROOT / "config.yaml").read_text(encoding="utf-8"))
    if not isinstance(cfg, dict):
        raise ValueError("config.yaml did not parse to a dictionary")
    cfg.setdefault("output", {})["projects_dir"] = str(ARA_ROOT / "projects")
    cfg["research_domain"] = "math"
    cfg.setdefault("writing", {}).setdefault("chinese_translation", {})["enabled"] = False
    rev_cfg = cfg.setdefault("revision", {})
    rev_cfg["reviewer_role"] = "math"
    rev_cfg["use_external_review"] = False
    rev_cfg["enable_scientific_repair"] = False
    rev_cfg["target_self_review_score"] = 6.0
    rev_cfg["accept_threshold"] = 6.0
    rev_cfg["max_rounds"] = 3
    rev_cfg.setdefault("review_reasoning_effort_override", "medium")
    rev_cfg.setdefault("revision_reasoning_effort_override", "medium")
    rev_cfg.setdefault("review_model", cfg.get("llm", {}).get("codex_cli", {}).get("model", "gpt-5.4"))
    rev_cfg.setdefault("revision_model", rev_cfg["review_model"])
    return cfg


def refresh_paper_dir() -> None:
    if not (MANUSCRIPT_BUILD / "main.tex").is_file():
        raise FileNotFoundError(MANUSCRIPT_BUILD / "main.tex")
    PAPER_DIR.mkdir(parents=True, exist_ok=True)
    for name in ("main.tex", "math_commands.tex", "references.bib", "main.pdf"):
        src = MANUSCRIPT_BUILD / name
        if src.is_file():
            shutil.copy2(src, PAPER_DIR / name)
    sections_src = MANUSCRIPT_BUILD / "sections"
    sections_dst = PAPER_DIR / "sections"
    sections_dst.mkdir(parents=True, exist_ok=True)
    for src in sorted(sections_src.glob("*.tex")):
        shutil.copy2(src, sections_dst / src.name)


def main() -> None:
    refresh_paper_dir()
    cfg = load_cfg()
    project = ProjectFS(str(ARA_ROOT / "projects"), PROJECT_NAME)
    agent = RevisionAgent(LLMClient(cfg), project, cfg)
    result = agent.run()
    REVISION_STATUS.parent.mkdir(parents=True, exist_ok=True)
    REVISION_STATUS.write_text(
        json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "status_path": str(REVISION_STATUS),
                "paper_dir": str(PAPER_DIR),
                "result": result,
            },
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
