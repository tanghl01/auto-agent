#!/usr/bin/env python3
"""Run ARA's LLM self-review module on the WOWII 19 manuscript draft."""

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


PROJECT_NAME = "wowii19-formal-paper-20260608"
PROJECT_ROOT = ARA_ROOT / "projects" / PROJECT_NAME
MANUSCRIPT_BUILD = PROJECT_ROOT / "writing" / "math_manuscript" / "manuscript_build"
REVIEW_DIR = PROJECT_ROOT / "writing" / "math_manuscript" / "reviews"
REVIEW_JSON = REVIEW_DIR / "llm_self_review.v1.json"
REVIEW_SUMMARY = REVIEW_DIR / "llm_self_review_summary.v1.md"
PAPER_MIRROR = PROJECT_ROOT / "writing" / "paper"


def load_cfg() -> dict:
    cfg = yaml.safe_load((ARA_ROOT / "config.yaml").read_text(encoding="utf-8"))
    if not isinstance(cfg, dict):
        raise ValueError("config.yaml did not parse to a dictionary")
    cfg.setdefault("output", {})["projects_dir"] = str(ARA_ROOT / "projects")
    cfg["research_domain"] = "math"
    rev_cfg = cfg.setdefault("revision", {})
    rev_cfg["reviewer_role"] = "math"
    rev_cfg["use_external_review"] = False
    rev_cfg["enable_scientific_repair"] = False
    rev_cfg.setdefault("review_reasoning_effort_override", "medium")
    rev_cfg.setdefault("review_model", cfg.get("llm", {}).get("codex_cli", {}).get("model", "gpt-5.4"))
    return cfg


def refresh_paper_mirror() -> None:
    if not (MANUSCRIPT_BUILD / "main.tex").is_file():
        raise FileNotFoundError(MANUSCRIPT_BUILD / "main.tex")
    PAPER_MIRROR.mkdir(parents=True, exist_ok=True)
    for name in ("main.tex", "math_commands.tex", "references.bib", "main.pdf"):
        src = MANUSCRIPT_BUILD / name
        if src.is_file():
            shutil.copy2(src, PAPER_MIRROR / name)
    sections_src = MANUSCRIPT_BUILD / "sections"
    sections_dst = PAPER_MIRROR / "sections"
    sections_dst.mkdir(parents=True, exist_ok=True)
    for src in sorted(sections_src.glob("*.tex")):
        shutil.copy2(src, sections_dst / src.name)
    (PAPER_MIRROR / ".ara_review_mirror").write_text(
        "Generated from writing/math_manuscript/manuscript_build for ARA LLM self-review.\n",
        encoding="utf-8",
    )


def markdown_summary(review: dict) -> str:
    scores = review.get("scores", {}) if isinstance(review.get("scores"), dict) else {}
    publishability = (
        review.get("publishability_summary", {})
        if isinstance(review.get("publishability_summary"), dict)
        else {}
    )
    recommendations = review.get("recommendations", {})
    conference = recommendations.get("conference", {})
    lines = [
        "# ARA LLM Self-Review Summary",
        "",
        f"- Overall: {scores.get('overall', 'n/a')}",
        f"- Clarity: {scores.get('clarity', 'n/a')}",
        f"- Soundness: {scores.get('soundness', 'n/a')}",
        f"- Significance: {scores.get('significance', 'n/a')}",
        f"- Novelty: {scores.get('novelty', 'n/a')}",
        f"- Conference (7-point): {conference.get('seven_point', {}).get('label', 'n/a')}",
        f"- Journal (5-point): {recommendations.get('journal', {}).get('label', 'n/a')}",
        f"- Text ready: {publishability.get('text_ready', 'n/a')}",
        f"- Scientific ready: {publishability.get('scientific_ready', 'n/a')}",
        f"- Blocking reason: {publishability.get('blocking_reason', '')}",
        "",
        "## Required Changes",
    ]
    for item in review.get("required_changes", []) or []:
        lines.append(f"- {item}")
    lines.extend(["", "## Strengths"])
    for item in review.get("strengths", []) or []:
        lines.append(f"- {item}")
    lines.extend(["", "## Weaknesses"])
    for item in review.get("weaknesses", []) or []:
        lines.append(f"- {item}")
    return "\n".join(lines).strip() + "\n"


def main() -> None:
    refresh_paper_mirror()
    cfg = load_cfg()
    project = ProjectFS(str(ARA_ROOT / "projects"), PROJECT_NAME)
    agent = RevisionAgent(LLMClient(cfg), project, cfg)
    review = agent._normalize_review(agent._get_llm_review(PAPER_MIRROR))
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    REVIEW_JSON.write_text(json.dumps(review, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    REVIEW_SUMMARY.write_text(markdown_summary(review), encoding="utf-8")
    print(json.dumps({
        "review_json": str(REVIEW_JSON),
        "summary": str(REVIEW_SUMMARY),
        "scores": review.get("scores", {}),
        "recommendations": review.get("recommendations", {}),
    }, indent=2))


if __name__ == "__main__":
    main()
