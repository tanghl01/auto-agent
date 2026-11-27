"""Ideation Agent — literature search, portfolio generation, and proposal selection."""

from __future__ import annotations

import json
from typing import Any

from ara.agents.base import BaseAgent
from ara.research_seed_bank import load_ranked_seed_context
from ara.tools.literature import LiteratureSearcher, Paper


SYSTEM_PROMPT = """\
You are a research scientist tasked with identifying promising research directions.
You analyze existing literature, identify gaps, and generate novel research hypotheses.
Be specific, cite relevant prior work, assess feasibility realistically, and prefer claims
that can be supported by a compact but credible evidence chain.
Always respond in valid JSON when asked to do so."""


CANDIDATE_IDEAS_SCHEMA = {
    "type": "object",
    "properties": {
        "research_landscape_summary": {"type": "string"},
        "candidate_ideas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "title": {"type": "string"},
                    "gap": {"type": "string"},
                    "hypothesis": {"type": "string"},
                    "novelty_rationale": {"type": "string"},
                    "methodology": {"type": "string"},
                    "minimal_experiment": {"type": "string"},
                    "strongest_baseline": {"type": "string"},
                    "negative_result_value": {"type": "string"},
                    "data_requirements": {"type": "string"},
                    "estimated_effort": {"type": "string"},
                    "evidence_risk": {"type": "string"},
                    "scope_expandability": {"type": "string"},
                },
                "required": [
                    "id",
                    "title",
                    "gap",
                    "hypothesis",
                    "novelty_rationale",
                    "minimal_experiment",
                    "strongest_baseline",
                ],
                "additionalProperties": True,
            },
        },
    },
    "required": ["candidate_ideas"],
    "additionalProperties": True,
}


TRIAGE_REPORT_SCHEMA = {
    "type": "object",
    "properties": {
        "triage_summary": {"type": "string"},
        "selected_id": {"type": "string"},
        "candidate_scores": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "novelty": {"type": "number"},
                    "feasibility": {"type": "number"},
                    "evidence_efficiency": {"type": "number"},
                    "baseline_resilience": {"type": "number"},
                    "negative_result_salvage": {"type": "number"},
                    "scope_elasticity": {"type": "number"},
                    "overall_score": {"type": "number"},
                    "decision": {"type": "string"},
                    "rationale": {"type": "string"},
                    "micro_pilot": {
                        "type": "object",
                        "properties": {
                            "goal": {"type": "string"},
                            "tasks": {"type": "array", "items": {"type": "string"}},
                            "success_signal": {"type": "string"},
                            "failure_signal": {"type": "string"},
                        },
                        "additionalProperties": True,
                    },
                    "go_kill_rule": {"type": "string"},
                },
                "required": ["id", "overall_score", "decision", "rationale"],
                "additionalProperties": True,
            },
        },
        "portfolio": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "role": {"type": "string"},
                    "why": {"type": "string"},
                },
                "required": ["id"],
                "additionalProperties": True,
            },
        },
    },
    "required": ["candidate_scores"],
    "additionalProperties": True,
}


class IdeationAgent(BaseAgent):
    name = "ideation"
    DEFAULT_FUNNEL_CFG = {
        "enabled": True,
        "candidate_count": 8,
        "shortlist_size": 4,
        "portfolio_size": 3,
        "seed_context_limit": 8,
    }

    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, **kwargs)
        self.searcher = LiteratureSearcher(self.cfg)

    def run(self, topic: str, **kwargs: Any) -> dict[str, Any]:
        """Full ideation pipeline: search → funnel/classic analysis → proposal."""
        self.logger.info("Starting ideation for topic: %s", topic)
        model_override = kwargs.get("model_override")
        backend_override = kwargs.get("backend_override")

        papers = self._search_literature(topic)
        self.logger.info("Found %d papers", len(papers))
        self.project.write_json("idea/references/papers.json", [p.to_dict() for p in papers])

        funnel_cfg = self._funnel_cfg()
        seed_context = load_ranked_seed_context(
            self.project.root,
            topic,
            limit=int(funnel_cfg["seed_context_limit"]),
        )
        self.project.write_json("idea/funnel/seed_context.json", seed_context)

        selected_candidate_id = None
        candidate_ideas: list[dict[str, Any]] = []
        portfolio: list[dict[str, Any]] = []
        mode = "classic"

        if funnel_cfg["enabled"]:
            try:
                mode = "funnel"
                candidate_payload = self._generate_candidate_ideas(
                    topic,
                    papers,
                    seed_context,
                    model_override=model_override,
                    backend_override=backend_override,
                )
                candidate_ideas = candidate_payload.get("candidate_ideas", [])
                triage_report = self._triage_candidates(
                    topic,
                    papers,
                    seed_context,
                    candidate_payload,
                    shortlist_size=int(funnel_cfg["shortlist_size"]),
                    portfolio_size=int(funnel_cfg["portfolio_size"]),
                    model_override=model_override,
                    backend_override=backend_override,
                )
                selected_candidate_id = str(triage_report.get("selected_id") or "").strip() or None
                portfolio = self._build_portfolio(
                    candidate_ideas,
                    triage_report,
                    portfolio_size=int(funnel_cfg["portfolio_size"]),
                )
                selected_payload = self._select_candidate_payload(portfolio, candidate_ideas, selected_candidate_id)
                proposal = self._render_selected_proposal(
                    topic,
                    papers,
                    seed_context,
                    selected_payload,
                    triage_report,
                    model_override=model_override,
                    backend_override=backend_override,
                )

                self.project.write_json("idea/funnel/candidate_ideas.json", candidate_payload)
                self.project.write_json("idea/funnel/triage_report.json", triage_report)
                self.project.write_json("idea/funnel/portfolio.json", portfolio)
            except Exception:
                self.logger.warning("Funnel ideation failed; falling back to classic ideation", exc_info=True)
                mode = "classic_fallback"
                analysis = self._analyze_and_generate(
                    topic,
                    papers,
                    model_override=model_override,
                    backend_override=backend_override,
                )
                proposal = self._rank_and_select(
                    topic,
                    analysis,
                    model_override=model_override,
                    backend_override=backend_override,
                )
        else:
            analysis = self._analyze_and_generate(
                topic,
                papers,
                model_override=model_override,
                backend_override=backend_override,
            )
            proposal = self._rank_and_select(
                topic,
                analysis,
                model_override=model_override,
                backend_override=backend_override,
            )

        self.project.write_text("idea/proposal.md", proposal)

        metadata = {
            "topic": topic,
            "num_references": len(papers),
            "num_seed_context_items": len(seed_context),
            "agent": self.name,
            "status": "completed",
            "ideation_mode": mode,
            "funnel_enabled": bool(funnel_cfg["enabled"]),
            "candidate_count": len(candidate_ideas),
            "portfolio_size": len(portfolio),
            "selected_candidate_id": selected_candidate_id,
        }
        self.project.write_json("idea/metadata.json", metadata)

        result = {
            "proposal_path": str(self.project.idea_dir / "proposal.md"),
            "metadata_path": str(self.project.idea_dir / "metadata.json"),
            "num_references": len(papers),
            "seed_context_count": len(seed_context),
            "ideation_mode": mode,
        }
        if portfolio:
            result["portfolio_path"] = str(self.project.idea_dir / "funnel" / "portfolio.json")
        return result

    # ------------------------------------------------------------------
    # Internal steps
    # ------------------------------------------------------------------

    def _funnel_cfg(self) -> dict[str, Any]:
        cfg = dict(self.DEFAULT_FUNNEL_CFG)
        user_cfg = self.cfg.get("ideation", {}).get("funnel", {})
        if isinstance(user_cfg, dict):
            cfg.update(user_cfg)
        cfg["candidate_count"] = max(3, int(cfg.get("candidate_count", 8)))
        cfg["shortlist_size"] = max(1, min(int(cfg.get("shortlist_size", 4)), cfg["candidate_count"]))
        cfg["portfolio_size"] = max(1, min(int(cfg.get("portfolio_size", 3)), cfg["shortlist_size"]))
        cfg["seed_context_limit"] = max(0, int(cfg.get("seed_context_limit", 8)))
        cfg["enabled"] = bool(cfg.get("enabled", True))
        return cfg

    def _search_literature(self, topic: str) -> list[Paper]:
        max_results = int(self.cfg.get("ideation", {}).get("literature_max_results", 20) or 20)
        return self.searcher.search(topic, max_results=max_results)

    @staticmethod
    def _paper_summaries(papers: list[Paper], limit: int = 15) -> str:
        return "\n".join(
            f"- [{p.year}] {p.title} (cited {p.citation_count}x): {p.abstract[:300]}..."
            for p in papers[:limit]
        )

    @staticmethod
    def _seed_context_text(seed_context: list[dict[str, Any]]) -> str:
        if not seed_context:
            return "No prior research seeds available."
        lines = []
        for item in seed_context:
            source = f"{item.get('source_project', 'unknown')}/{item.get('source_task_id', 'project')}"
            tags = ", ".join(str(tag) for tag in (item.get("tags") or [])[:4])
            suffix = f" | tags: {tags}" if tags else ""
            lines.append(f"- [{source}] {item.get('title', 'Untitled')}: {item.get('summary', '')}{suffix}")
        return "\n".join(lines)

    def _parse_json_payload(self, raw: str, *, purpose: str) -> dict[str, Any]:
        text = (raw or "").strip()
        if text.startswith("```"):
            lines = [line for line in text.splitlines() if not line.strip().startswith("```")]
            text = "\n".join(lines).strip()
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            fix_prompt = f"""The following text was supposed to be valid JSON for {purpose}, but it is malformed.
Return ONLY corrected JSON, preserving the original structure and content when possible.

{text[:6000]}"""
            fixed = self.llm_chat(
                fix_prompt,
                system="Return only valid JSON.",
                sandbox_override="read-only",
            )
            fixed = fixed.strip().strip("`").strip()
            if fixed.startswith("json"):
                fixed = fixed[4:].strip()
            payload = json.loads(fixed)
        if not isinstance(payload, dict):
            raise ValueError(f"{purpose} payload must be a JSON object")
        return payload

    def _generate_candidate_ideas(
        self,
        topic: str,
        papers: list[Paper],
        seed_context: list[dict[str, Any]],
        model_override: str | None = None,
        backend_override: str | None = None,
    ) -> dict[str, Any]:
        funnel_cfg = self._funnel_cfg()
        skill_context = self.stage_skill_context()
        prompt = f"""Topic: {topic}

{skill_context}

Relevant papers:
{self._paper_summaries(papers)}

Prior surprising observations / anomaly seeds from earlier projects:
{self._seed_context_text(seed_context)}

Generate {funnel_cfg["candidate_count"]} candidate research ideas.
Prioritize ideas that:
- have a clear one-sentence novelty claim
- can be pressure-tested with a 1-2 day micro-pilot
- have an identifiable strongest baseline or null explanation
- would still produce publishable insight even if the original hypothesis fails
- can plausibly expand beyond a single narrow benchmark if the pilot works

Return JSON with:
- `research_landscape_summary`: a short synthesis of the space
- `candidate_ideas`: each item must include
  - `id` such as `idea_01`
  - `title`
  - `gap`
  - `hypothesis`
  - `novelty_rationale`
  - `methodology`
  - `minimal_experiment`
  - `strongest_baseline`
  - `negative_result_value`
  - `data_requirements`
  - `estimated_effort` as `low`, `medium`, or `high`
  - `evidence_risk` as `low`, `medium`, or `high`
  - `scope_expandability` as `low`, `medium`, or `high`

Be concrete, varied, and avoid near-duplicates."""
        raw = self.llm_chat(
            prompt,
            system=SYSTEM_PROMPT,
            model_override=model_override,
            backend_override=backend_override,
            sandbox_override="read-only",
            output_schema=CANDIDATE_IDEAS_SCHEMA,
        )
        payload = self._parse_json_payload(raw, purpose="candidate idea generation")
        ideas = payload.get("candidate_ideas")
        if not isinstance(ideas, list) or not ideas:
            raise ValueError("candidate idea generation returned no ideas")
        return payload

    def _triage_candidates(
        self,
        topic: str,
        papers: list[Paper],
        seed_context: list[dict[str, Any]],
        candidate_payload: dict[str, Any],
        *,
        shortlist_size: int,
        portfolio_size: int,
        model_override: str | None = None,
        backend_override: str | None = None,
    ) -> dict[str, Any]:
        prompt = f"""Topic: {topic}

{self.stage_skill_context()}

Relevant papers:
{self._paper_summaries(papers, limit=12)}

Prior anomaly seeds:
{self._seed_context_text(seed_context)}

Candidate ideas JSON:
{json.dumps(candidate_payload, ensure_ascii=False, indent=2)[:12000]}

Triage these ideas like an investment committee deciding what to pursue.
Score each idea from 1-5 on:
- `novelty`
- `feasibility`
- `evidence_efficiency` (can strong evidence be obtained cheaply?)
- `baseline_resilience` (is it likely to survive strong baselines?)
- `negative_result_salvage` (is a negative result still useful?)
- `scope_elasticity` (can it expand beyond one narrow setting?)

For each candidate:
- compute `overall_score`
- assign `decision` as `advance`, `hold`, or `kill`
- explain the main rationale
- define a compact `micro_pilot` with `goal`, `tasks`, `success_signal`, and `failure_signal`
- define a crisp `go_kill_rule`

Then:
- choose `selected_id` for the single best idea to fully propose next
- return a `portfolio` of at most {portfolio_size} ideas, mixing one primary bet plus secondary bets if justified
- assume only the top {shortlist_size} ideas are realistically in contention

Return JSON only."""
        raw = self.llm_chat(
            prompt,
            system=SYSTEM_PROMPT,
            model_override=model_override,
            backend_override=backend_override,
            sandbox_override="read-only",
            output_schema=TRIAGE_REPORT_SCHEMA,
        )
        payload = self._parse_json_payload(raw, purpose="idea triage")
        scores = payload.get("candidate_scores")
        if not isinstance(scores, list) or not scores:
            raise ValueError("idea triage returned no candidate scores")
        return payload

    @staticmethod
    def _build_portfolio(
        candidate_ideas: list[dict[str, Any]],
        triage_report: dict[str, Any],
        *,
        portfolio_size: int,
    ) -> list[dict[str, Any]]:
        by_id = {str(item.get("id") or ""): item for item in candidate_ideas}
        score_by_id = {
            str(item.get("id") or ""): item
            for item in triage_report.get("candidate_scores", [])
            if isinstance(item, dict)
        }
        selected_id = str(triage_report.get("selected_id") or "").strip()
        portfolio_refs = triage_report.get("portfolio") or []
        refs: list[dict[str, Any]] = []
        for item in portfolio_refs:
            if isinstance(item, dict) and str(item.get("id") or "").strip():
                refs.append(item)
        if not refs:
            ranked = sorted(
                score_by_id.values(),
                key=lambda item: float(item.get("overall_score", 0.0)),
                reverse=True,
            )
            for score in ranked:
                decision = str(score.get("decision") or "").lower()
                if decision not in {"advance", "hold"}:
                    continue
                refs.append({"id": score.get("id"), "role": "secondary", "why": score.get("rationale", "")})
                if len(refs) >= portfolio_size:
                    break
        if selected_id and not any(str(item.get("id")) == selected_id for item in refs):
            refs.insert(0, {"id": selected_id, "role": "primary", "why": "Highest-conviction idea after triage."})

        portfolio: list[dict[str, Any]] = []
        for item in refs[:portfolio_size]:
            idea_id = str(item.get("id") or "")
            candidate = by_id.get(idea_id)
            if not candidate:
                continue
            triage = score_by_id.get(idea_id, {})
            role = item.get("role") or ("primary" if idea_id == selected_id else "secondary")
            portfolio.append(
                {
                    **candidate,
                    "portfolio_role": role,
                    "selection_reason": item.get("why", ""),
                    "triage": triage,
                }
            )
        return portfolio

    @staticmethod
    def _select_candidate_payload(
        portfolio: list[dict[str, Any]],
        candidate_ideas: list[dict[str, Any]],
        selected_candidate_id: str | None,
    ) -> dict[str, Any]:
        if selected_candidate_id:
            for item in portfolio:
                if str(item.get("id") or "") == selected_candidate_id:
                    return item
            for item in candidate_ideas:
                if str(item.get("id") or "") == selected_candidate_id:
                    return item
        if portfolio:
            return portfolio[0]
        if candidate_ideas:
            return candidate_ideas[0]
        raise ValueError("no candidate payload available for proposal rendering")

    def _render_selected_proposal(
        self,
        topic: str,
        papers: list[Paper],
        seed_context: list[dict[str, Any]],
        selected_payload: dict[str, Any],
        triage_report: dict[str, Any],
        model_override: str | None = None,
        backend_override: str | None = None,
    ) -> str:
        prompt = f"""You are writing the final selected proposal for topic "{topic}".

{self.stage_skill_context()}

Relevant papers:
{self._paper_summaries(papers, limit=12)}

Prior anomaly seeds:
{self._seed_context_text(seed_context)}

Selected idea payload:
{json.dumps(selected_payload, ensure_ascii=False, indent=2)[:12000]}

Triage summary:
{json.dumps(triage_report, ensure_ascii=False, indent=2)[:12000]}

Write a complete research proposal in Markdown with these sections:

# Research Proposal: [Title]

## 1. Motivation
Why this research matters and what gap it fills.

## 2. Related Work
Key prior work and how this project differs.

## 3. Research Question & Hypothesis
State the main question and hypothesis clearly.

## 4. Proposed Methodology
- Data
- Method
- Evaluation
- Strongest baseline / falsification check

## 5. Micro-Pilot & Go/Kill Criteria
- Minimal decisive experiment
- What result would justify scaling up
- What result would kill or redirect the idea

## 6. Expected Results
What positive and negative outcomes would each teach us?

## 7. Feasibility Assessment
- Compute requirements
- Data availability
- Timeline estimate (experiment steps, not calendar dates)
- Main risks

Keep the proposal grounded, avoid inflated claims, and explicitly align the scope to what the evidence could realistically support."""
        return self.llm_chat(
            prompt,
            system=SYSTEM_PROMPT,
            model_override=model_override,
            backend_override=backend_override,
            sandbox_override="read-only",
        )

    def _analyze_and_generate(
        self,
        topic: str,
        papers: list[Paper],
        model_override: str | None = None,
        backend_override: str | None = None,
    ) -> str:
        prompt = f"""Topic: {topic}

Here are relevant recent papers:
{self._paper_summaries(papers)}

Based on these papers, please:
1. Summarize the current state of research on this topic (2-3 paragraphs).
2. Identify 3-5 specific research gaps or open questions.
3. For each gap, propose a concrete research hypothesis with:
   - Hypothesis statement
   - Why it's novel (what hasn't been done)
   - Proposed methodology (high-level)
   - Expected difficulty (easy/medium/hard)
   - Potential impact (low/medium/high)

Respond in a structured format with clear section headers."""
        return self.llm_chat(
            prompt,
            system=SYSTEM_PROMPT,
            model_override=model_override,
            backend_override=backend_override,
            sandbox_override="read-only",
        )

    def _rank_and_select(
        self,
        topic: str,
        analysis: str,
        model_override: str | None = None,
        backend_override: str | None = None,
    ) -> str:
        prompt = f"""You previously analyzed the research landscape for "{topic}" and generated hypotheses:

{analysis}

Now, select the SINGLE BEST hypothesis to pursue as a research project.
Prioritize: (1) feasibility with limited compute, (2) novelty, (3) potential impact.

Write a complete research proposal in Markdown with these sections:

# Research Proposal: [Title]

## 1. Motivation
Why this research matters. What gap does it fill?

## 2. Related Work
Key prior work and how this builds on it (cite specific papers from the literature).

## 3. Research Question & Hypothesis
Clear statement of what we're investigating and what we expect to find.

## 4. Proposed Methodology
- Data: what data do we need and how to obtain it
- Method: specific algorithms/approaches
- Evaluation: metrics and baselines

## 5. Expected Results
What outcomes would support/reject the hypothesis?

## 6. Feasibility Assessment
- Compute requirements
- Data availability
- Timeline estimate (in experiment steps, not calendar time)
- Key risks

Write the full proposal now."""
        return self.llm_chat(
            prompt,
            system=SYSTEM_PROMPT,
            model_override=model_override,
            backend_override=backend_override,
            sandbox_override="read-only",
        )
