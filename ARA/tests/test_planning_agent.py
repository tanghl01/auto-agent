from ara.agents.planning import PlanningAgent
from ara.shared_fs import ProjectFS


class DummyLLM:
    def chat(self, *args, **kwargs):
        return "{}"


def test_planning_agent_includes_funnel_micro_pilot_context(tmp_path, monkeypatch):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "resources": {"gpu": {"available": False}, "max_cpu_cores": 2, "max_memory_gb": 8},
    }
    project = ProjectFS(str(tmp_path), "demo-planning")
    project.write_text("idea/proposal.md", "# Research Proposal: Demo")
    project.write_json(
        "idea/metadata.json",
        {
            "selected_candidate_id": "idea_02",
        },
    )
    project.write_json(
        "idea/funnel/triage_report.json",
        {
            "selected_id": "idea_02",
            "candidate_scores": [
                {
                    "id": "idea_02",
                    "decision": "advance",
                    "rationale": "Cheap and decisive.",
                    "micro_pilot": {
                        "goal": "Check whether seed context improves proposal quality.",
                        "tasks": ["sample seeds", "paired ideation", "blind ranking"],
                        "success_signal": "Seed-informed ideas win blind ranking.",
                        "failure_signal": "No improvement over literature-only ideation.",
                    },
                    "go_kill_rule": "Go only if two of three topics improve.",
                }
            ],
        },
    )
    project.write_json(
        "idea/funnel/portfolio.json",
        [
            {
                "id": "idea_02",
                "title": "Seed-Driven Ideation",
                "portfolio_role": "primary",
                "selection_reason": "Best evidence efficiency.",
            }
        ],
    )
    agent = PlanningAgent(DummyLLM(), project, cfg)

    captured = {}

    def fake_llm_chat(prompt, **kwargs):
        captured["prompt"] = prompt
        return (
            '{"project_title":"demo","research_question":"demo","tasks":[{"id":"task_01","dependencies":[]}],'
            '"resource_requirements":{"estimated_runtime_minutes":30}}'
        )

    monkeypatch.setattr(agent, "llm_chat", fake_llm_chat)

    result = agent.run()

    assert result["funnel_context_used"] is True
    prompt = captured["prompt"]
    assert "Ideation funnel context is available" in prompt
    assert "micro_pilot" in prompt
    assert "blind ranking" in prompt
    assert "go/kill decision point" in prompt


def test_planning_agent_includes_blockchain_security_domain_guidance(tmp_path, monkeypatch):
    cfg = {
        "research_domain": "blockchain_security",
        "output": {"projects_dir": str(tmp_path)},
        "resources": {"gpu": {"available": False}, "max_cpu_cores": 2, "max_memory_gb": 8},
    }
    project = ProjectFS(str(tmp_path), "demo-security-planning")
    project.write_text("idea/proposal.md", "# Research Proposal: DeFi replay benchmark")
    agent = PlanningAgent(DummyLLM(), project, cfg)

    captured = {}

    def fake_llm_chat(prompt, **kwargs):
        captured["prompt"] = prompt
        return (
            '{"project_title":"demo","research_question":"demo","tasks":[{"id":"task_01","dependencies":[]}],'
            '"resource_requirements":{"estimated_runtime_minutes":30}}'
        )

    monkeypatch.setattr(agent, "llm_chat", fake_llm_chat)

    agent.run()

    prompt = captured["prompt"]
    assert "RESEARCH DOMAIN: blockchain security" in prompt
    assert 'execution.kind="external_command"' in prompt
    assert "External-command tasks must contain exact runnable commands" in prompt
    assert "success_returncodes must be a JSON array of integers" in prompt
    assert "fork_replay" in prompt
    assert "private keys" in prompt
