from ara.skill_context import get_stage_skill_context
from ara.domain_context import get_stage_domain_context


def test_stage_skill_context_loads_configured_skill(tmp_path):
    skill_dir = tmp_path / "skills" / "demo-skill"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        """---
name: demo-skill
description: Demo guidance for testing.
license: MIT
---

# Demo Skill

Use this guidance when it is relevant to the stage.
""",
        encoding="utf-8",
    )

    cfg = {
        "project_skills": {
            "enabled": True,
            "base_dir": str(tmp_path / "skills"),
            "max_chars_per_skill": 400,
            "max_total_chars_per_stage": 1000,
            "stage_skills": {"ideation": ["demo-skill"]},
        }
    }

    context = get_stage_skill_context(cfg, "ideation")

    assert "LOCAL PROJECT SKILL GUIDANCE" in context
    assert "### demo-skill" in context
    assert "Demo guidance for testing" in context
    assert "Use this guidance" in context


def test_stage_skill_context_can_be_disabled(tmp_path):
    cfg = {
        "project_skills": {
            "enabled": False,
            "base_dir": str(tmp_path / "missing"),
            "stage_skills": {"ideation": ["demo-skill"]},
        }
    }

    assert get_stage_skill_context(cfg, "ideation") == ""


def test_blockchain_security_domain_context_is_stage_specific():
    cfg = {"research_domain": "blockchain_security"}

    planning_context = get_stage_domain_context(cfg, "planning")
    writing_context = get_stage_domain_context(cfg, "writing")

    assert "blockchain security" in planning_context
    assert "external-repository commands" in planning_context
    assert "mainnet writes" in planning_context
    assert "threat model" in writing_context
    assert "artifact availability" in writing_context
