import json

from ara.agents.ideation import CANDIDATE_IDEAS_SCHEMA, TRIAGE_REPORT_SCHEMA, IdeationAgent
from ara.shared_fs import ProjectFS
from ara.tools.literature import Paper


class DummyLLM:
    def chat(self, *args, **kwargs):
        return "ok"


def test_ideation_agent_writes_funnel_artifacts_and_selected_proposal(tmp_path, monkeypatch):
    cfg = {
        "output": {"projects_dir": str(tmp_path)},
        "ideation": {
            "funnel": {
                "enabled": True,
                "candidate_count": 3,
                "shortlist_size": 2,
                "portfolio_size": 2,
                "seed_context_limit": 4,
            }
        },
        "literature": {},
    }
    project = ProjectFS(str(tmp_path), "demo-idea")
    project.write_json(
        "idea/seeds/experiment_seed_bank.json",
        [
            {
                "seed_id": "demo:task_01:seed",
                "source_project": "demo",
                "source_stage": "experiment",
                "source_task_id": "task_01",
                "created_at": "2026-04-19T00:00:00+00:00",
                "title": "Calibration reversal",
                "summary": "Entropy improved calibration but worsened abstention risk.",
                "seed_type": "observation",
                "trigger": "results_summary",
                "follow_up_questions": ["Does the pattern survive stronger baselines?"],
                "tags": ["entropy", "abstention"],
                "confidence": "medium",
                "evidence_paths": ["exp/task_01/results.json"],
            }
        ],
    )
    agent = IdeationAgent(DummyLLM(), project, cfg)

    monkeypatch.setattr(
        agent.searcher,
        "search",
        lambda topic, max_results=20: [
            Paper(
                title="Paper A",
                authors=["A"],
                abstract="Studies benchmark brittleness under distribution shift.",
                year=2025,
                citation_count=12,
                source="arxiv",
            ),
            Paper(
                title="Paper B",
                authors=["B"],
                abstract="Analyzes negative results as signals for idea generation.",
                year=2024,
                citation_count=8,
                source="s2",
            ),
        ],
    )

    candidate_payload = {
        "research_landscape_summary": "The space has benchmark-heavy work but weak idea triage.",
        "candidate_ideas": [
            {
                "id": "idea_01",
                "title": "Benchmark Audit",
                "gap": "Current papers overfit to narrow benchmarks.",
                "hypothesis": "Many improvements vanish after scope expansion.",
                "novelty_rationale": "Focuses on idea-screening rather than final benchmark wins.",
                "methodology": "Run compact multi-benchmark audits.",
                "minimal_experiment": "Compare one method across three benchmark families.",
                "strongest_baseline": "Vanilla benchmark selection without triage.",
                "negative_result_value": "Shows audit-first filtering saves time.",
                "data_requirements": "Public ML benchmarks.",
                "estimated_effort": "medium",
                "evidence_risk": "medium",
                "scope_expandability": "high",
            },
            {
                "id": "idea_02",
                "title": "Seed-Driven Ideation",
                "gap": "Negative results are not systematically recycled into new hypotheses.",
                "hypothesis": "A seed bank improves hit rate for promising research ideas.",
                "novelty_rationale": "Turns failed experiments into structured research memory.",
                "methodology": "Mine anomaly seeds and feed them into ideation.",
                "minimal_experiment": "Ablate ideation with vs without prior seed bank context.",
                "strongest_baseline": "Literature-only ideation.",
                "negative_result_value": "Still yields a taxonomy of reusable failure modes.",
                "data_requirements": "Existing project logs and seed artifacts.",
                "estimated_effort": "low",
                "evidence_risk": "low",
                "scope_expandability": "high",
            },
            {
                "id": "idea_03",
                "title": "Late-Stage Salvage",
                "gap": "Revision effort is allocated too late.",
                "hypothesis": "Early micro-pilots beat late repair loops.",
                "novelty_rationale": "Shifts effort from revision to earlier go/kill checks.",
                "methodology": "Compare early screening against revision-heavy pipelines.",
                "minimal_experiment": "Retrospective audit on prior projects.",
                "strongest_baseline": "Revision-only pipeline.",
                "negative_result_value": "Quantifies when revision still works.",
                "data_requirements": "Project histories.",
                "estimated_effort": "low",
                "evidence_risk": "medium",
                "scope_expandability": "medium",
            },
        ],
    }
    triage_payload = {
        "triage_summary": "Seed-driven ideation has the best upside-to-cost ratio.",
        "selected_id": "idea_02",
        "candidate_scores": [
            {
                "id": "idea_02",
                "novelty": 4,
                "feasibility": 5,
                "evidence_efficiency": 5,
                "baseline_resilience": 4,
                "negative_result_salvage": 5,
                "scope_elasticity": 4,
                "overall_score": 4.6,
                "decision": "advance",
                "rationale": "Clear productizable improvement with cheap validation.",
                "micro_pilot": {
                    "goal": "Test whether seed context improves selected idea quality.",
                    "tasks": ["sample prior seeds", "run paired ideation", "blind-rank proposals"],
                    "success_signal": "Seed-informed proposals are preferred in blind ranking.",
                    "failure_signal": "No quality gain over literature-only ideation.",
                },
                "go_kill_rule": "Go only if blind ranking improves on at least two of three topics.",
            },
            {
                "id": "idea_01",
                "overall_score": 4.0,
                "decision": "hold",
                "rationale": "Useful but more benchmark-costly.",
                "micro_pilot": {"goal": "Quick audit", "tasks": ["run audit"], "success_signal": "Pattern repeats", "failure_signal": "No reversals"},
                "go_kill_rule": "Kill if reversals do not replicate.",
            },
            {
                "id": "idea_03",
                "overall_score": 3.6,
                "decision": "kill",
                "rationale": "Interesting but weakest causal identification.",
                "micro_pilot": {"goal": "Retrospective analysis", "tasks": ["summarize projects"], "success_signal": "Clear ROI gap", "failure_signal": "Too noisy"},
                "go_kill_rule": "Kill if retrospective evidence stays anecdotal.",
            },
        ],
        "portfolio": [
            {"id": "idea_02", "role": "primary", "why": "Best evidence efficiency."},
            {"id": "idea_01", "role": "secondary", "why": "Good hedge if seed-bank effect is weaker than expected."},
        ],
    }

    def fake_llm_chat(prompt, **kwargs):
        schema = kwargs.get("output_schema")
        if schema == CANDIDATE_IDEAS_SCHEMA:
            return json.dumps(candidate_payload, ensure_ascii=False)
        if schema == TRIAGE_REPORT_SCHEMA:
            return json.dumps(triage_payload, ensure_ascii=False)
        assert "Selected idea payload" in prompt
        return "# Research Proposal: Seed-Driven Ideation\n\n## 1. Motivation\nUse negative results better."

    monkeypatch.setattr(agent, "llm_chat", fake_llm_chat)

    result = agent.run(topic="research ideation from failed experiments")

    assert result["ideation_mode"] == "funnel"
    assert result["seed_context_count"] == 1

    metadata = project.read_json("idea/metadata.json")
    assert metadata["selected_candidate_id"] == "idea_02"
    assert metadata["candidate_count"] == 3

    portfolio = project.read_json("idea/funnel/portfolio.json")
    assert len(portfolio) == 2
    assert portfolio[0]["id"] == "idea_02"
    assert portfolio[0]["portfolio_role"] == "primary"
    assert "blind ranking" in portfolio[0]["triage"]["go_kill_rule"]

    proposal = project.read_text("idea/proposal.md")
    assert "Seed-Driven Ideation" in proposal
