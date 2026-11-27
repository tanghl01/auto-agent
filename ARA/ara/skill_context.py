"""Project-local Agent Skill context loading.

The vendored skills are documentation packs, not privileged runtime tools. This
module turns a small, stage-specific subset of their SKILL.md files into compact
prompt guidance for ARA agents.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any


DEFAULT_SKILL_BASE_DIR = "third_party/scientific-agent-skills/skills"

DEFAULT_STAGE_SKILLS: dict[str, list[str]] = {
    "ideation": ["paper-lookup", "database-lookup"],
    "planning": ["paper-lookup", "database-lookup", "statistical-analysis", "scikit-learn"],
    "experiment": [
        "statistical-analysis",
        "exploratory-data-analysis",
        "scikit-learn",
        "matplotlib",
        "seaborn",
    ],
    "writing": ["scientific-visualization", "statistical-analysis", "matplotlib"],
    "revision": ["scientific-visualization", "statistical-analysis", "matplotlib"],
    "submission": ["paper-lookup", "database-lookup"],
    "drafting": ["scientific-visualization", "statistical-analysis", "matplotlib"],
    "analysis_report": [
        "statistical-analysis",
        "exploratory-data-analysis",
        "scientific-visualization",
        "scikit-learn",
    ],
}


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _resolve_skill_base_dir(cfg: dict[str, Any]) -> Path:
    skill_cfg = cfg.get("project_skills", {}) if isinstance(cfg, dict) else {}
    configured = str(skill_cfg.get("base_dir") or DEFAULT_SKILL_BASE_DIR)
    base_dir = Path(configured)
    if not base_dir.is_absolute():
        base_dir = _repo_root() / base_dir
    return base_dir


def _strip_frontmatter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---"):
        return {}, text

    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text

    frontmatter = parts[1]
    body = parts[2].lstrip()
    fields: dict[str, str] = {}
    for line in frontmatter.splitlines():
        if ":" not in line or line.startswith((" ", "\t", "-")):
            continue
        key, value = line.split(":", 1)
        fields[key.strip()] = value.strip().strip("'\"")
    return fields, body


def _compact_body_excerpt(body: str, max_chars: int) -> str:
    lines: list[str] = []
    in_fence = False
    for raw_line in body.splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if not stripped:
            if lines and lines[-1]:
                lines.append("")
            continue
        if stripped.startswith("![") or stripped.startswith("<img"):
            continue
        lines.append(line)

    compact = "\n".join(lines).strip()
    compact = re.sub(r"\n{3,}", "\n\n", compact)
    if len(compact) <= max_chars:
        return compact
    return compact[: max_chars - 3].rstrip() + "..."


def _load_skill_excerpt(skill_dir: Path, max_chars: int) -> str | None:
    skill_path = skill_dir / "SKILL.md"
    if not skill_path.exists():
        return None

    try:
        text = skill_path.read_text(encoding="utf-8")
    except OSError:
        return None

    fields, body = _strip_frontmatter(text)
    name = fields.get("name") or skill_dir.name
    description = fields.get("description", "")
    license_name = fields.get("license", "")
    excerpt = _compact_body_excerpt(body, max_chars=max_chars)

    parts = [f"### {name}"]
    if description:
        parts.append(f"Description: {description}")
    if license_name:
        parts.append(f"License: {license_name}")
    if excerpt:
        parts.append("Guidance excerpt:\n" + excerpt)
    return "\n".join(parts)


def get_stage_skill_context(cfg: dict[str, Any], stage: str) -> str:
    """Return compact local skill guidance for a pipeline stage.

    The result is intentionally bounded because it is inserted into LLM prompts.
    Missing skill files are ignored so tests and partial checkouts keep working.
    """

    skill_cfg = cfg.get("project_skills", {}) if isinstance(cfg, dict) else {}
    if skill_cfg.get("enabled", True) is False:
        return ""

    stage_skills_cfg = skill_cfg.get("stage_skills", {})
    if isinstance(stage_skills_cfg, dict) and stage in stage_skills_cfg:
        skill_names = [str(name) for name in stage_skills_cfg.get(stage, [])]
    else:
        skill_names = DEFAULT_STAGE_SKILLS.get(stage, [])

    if not skill_names:
        return ""

    try:
        max_chars_per_skill = int(skill_cfg.get("max_chars_per_skill", 900))
        max_total_chars = int(skill_cfg.get("max_total_chars_per_stage", 4200))
    except (TypeError, ValueError):
        max_chars_per_skill = 900
        max_total_chars = 4200

    base_dir = _resolve_skill_base_dir(cfg)
    snippets: list[str] = []
    for skill_name in skill_names:
        snippet = _load_skill_excerpt(base_dir / skill_name, max_chars=max_chars_per_skill)
        if snippet:
            snippets.append(snippet)

    if not snippets:
        return ""

    header = (
        "LOCAL PROJECT SKILL GUIDANCE:\n"
        "These are vendored documentation snippets. Use them as methodological guidance only. "
        "Do not assume special tools exist, do not run third-party scripts unless the current task explicitly calls for it, "
        "and prefer public APIs or already installed Python packages.\n"
    )
    context = header + "\n\n".join(snippets)
    if len(context) <= max_total_chars:
        return context
    return context[: max_total_chars - 3].rstrip() + "..."
