"""Revision Agent — structured review, scientific-gap remediation, and best-checkpoint protection."""

import json
import logging
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ara.agents.base import BaseAgent
from ara.tools.latex_compiler import LaTeXCompiler
from ara.tools.chinese_companion import build_formal_chinese_companion

logger = logging.getLogger(__name__)

CS_REVIEWER_ROLE = "cs_top_tier"
MATH_REVIEWER_ROLE = "math"
AUTO_REVIEWER_ROLE = "auto"

REVIEWER_ROLE_ALIASES = {
    "auto": AUTO_REVIEWER_ROLE,
    "default": AUTO_REVIEWER_ROLE,
    "cs": CS_REVIEWER_ROLE,
    "computer_science": CS_REVIEWER_ROLE,
    "computer-science": CS_REVIEWER_ROLE,
    "cs_top_tier": CS_REVIEWER_ROLE,
    "cs-top-tier": CS_REVIEWER_ROLE,
    "top_tier_cs": CS_REVIEWER_ROLE,
    "top-tier-cs": CS_REVIEWER_ROLE,
    "math": MATH_REVIEWER_ROLE,
    "mathematics": MATH_REVIEWER_ROLE,
    "math_journal": MATH_REVIEWER_ROLE,
    "math-journal": MATH_REVIEWER_ROLE,
}

CS_REVIEWER_SYSTEM_PROMPT = """\
You are an expert reviewer for a top-tier computer science conference (e.g., NeurIPS, ICML, ACL).
Provide a thorough, constructive review of the paper. Be specific about issues and suggestions.
Your review must be fair, detailed, and actionable."""

MATH_REVIEWER_SYSTEM_PROMPT = """\
You are an expert reviewer for a selective mathematics journal or mathematics track.
Evaluate theorem statements, proof correctness, novelty relative to prior mathematics,
exposition, definitions, notation, and any claimed formalization artifact. Be rigorous
but constructive. Do not ask for empirical baselines or experiments unless the manuscript
makes empirical or computational claims. Your review must be fair, detailed, and actionable."""

REVIEWER_SYSTEM_PROMPT = CS_REVIEWER_SYSTEM_PROMPT

RECOMMENDATION_SCHEMA_VERSION = "ara.review_recommendations.v1"
CONFERENCE_SEVEN_POINT_DECISIONS = (
    "strong_accept",
    "accept",
    "weak_accept",
    "borderline",
    "weak_reject",
    "reject",
    "strong_reject",
)
JOURNAL_FIVE_POINT_DECISIONS = (
    "accept",
    "minor_revision",
    "major_revision",
    "reject_and_resubmit",
    "reject",
)
RECOMMENDATION_CONFIDENCE_LEVELS = ("high", "medium", "low")

DEFAULT_SELF_REVIEW_SCORE_THRESHOLD = 7.0
DEFAULT_MAX_REVISION_ROUNDS = 3
DEFAULT_CONFERENCE_DECISION_THRESHOLD = "weak_accept"
DEFAULT_JOURNAL_DECISION_THRESHOLD = "minor_revision"

RECOMMENDATION_LABELS = {
    "strong_accept": "Strong Accept",
    "accept": "Accept",
    "weak_accept": "Weak Accept",
    "borderline": "Borderline",
    "weak_reject": "Weak Reject",
    "reject": "Reject",
    "strong_reject": "Strong Reject",
    "minor_revision": "Minor Revision",
    "major_revision": "Major Revision",
    "reject_and_resubmit": "Reject and Resubmit",
}

RECOMMENDATION_DECISION_ALIASES = {
    "borderline_paper": "borderline",
    "borderline_accept": "borderline",
    "minor_revisions": "minor_revision",
    "revise_minor": "minor_revision",
    "major_revisions": "major_revision",
    "revise_major": "major_revision",
    "reject_resubmit": "reject_and_resubmit",
    "revise_and_resubmit": "reject_and_resubmit",
    "resubmit_for_review": "reject_and_resubmit",
    "not_ready": "reject",
    "ready": "accept",
}

RECOMMENDATION_ENTRY_SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {"type": "string"},
        "confidence": {"type": "string"},
        "rationale": {"type": "string"},
    },
    "required": ["decision", "confidence", "rationale"],
    "additionalProperties": True,
}

REVIEW_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "scores": {
            "type": "object",
            "properties": {
                key: {"type": "number"}
                for key in ("clarity", "soundness", "significance", "novelty", "overall")
            },
            "required": ["clarity", "soundness", "significance", "novelty", "overall"],
            "additionalProperties": True,
        },
        "strengths": {"type": "array", "items": {"type": "string"}},
        "weaknesses": {"type": "array", "items": {"type": "string"}},
        "section_feedback": {"type": "object", "additionalProperties": {"type": "string"}},
        "required_changes": {"type": "array", "items": {"type": "string"}},
        "change_requests": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "request": {"type": "string"},
                    "category": {"type": "string"},
                    "priority": {"type": "string"},
                    "targets": {"type": "array", "items": {"type": "string"}},
                    "rationale": {"type": "string"},
                    "text_only": {"type": "boolean"},
                },
                "required": ["request", "category", "priority", "targets", "rationale", "text_only"],
                "additionalProperties": True,
            },
        },
        "recommendations": {
            "type": "object",
            "properties": {
                "conference": {
                    "type": "object",
                    "properties": {
                        "seven_point": RECOMMENDATION_ENTRY_SCHEMA,
                    },
                    "required": ["seven_point"],
                    "additionalProperties": True,
                },
                "journal": RECOMMENDATION_ENTRY_SCHEMA,
            },
            "required": ["conference", "journal"],
            "additionalProperties": True,
        },
        "publishability_summary": {
            "type": "object",
            "properties": {
                "text_ready": {"type": "boolean"},
                "scientific_ready": {"type": "boolean"},
                "blocking_reason": {"type": "string"},
            },
            "required": ["text_ready", "scientific_ready", "blocking_reason"],
            "additionalProperties": True,
        },
    },
    "required": [
        "scores",
        "strengths",
        "weaknesses",
        "section_feedback",
        "required_changes",
        "change_requests",
        "recommendations",
        "publishability_summary",
    ],
    "additionalProperties": True,
}

REVISION_SYSTEM_PROMPT = """\
You are an expert academic writer revising a research paper based on reviewer feedback.
Make targeted improvements to address each piece of feedback while preserving the paper's
overall contribution and evidential boundaries. Tighten claims when evidence is weak,
clarify methods precisely, and write in flowing academic prose."""

CHANGE_CATEGORIES = {
    "text_only",
    "title_abstract_scope",
    "related_work",
    "method_clarification",
    "proof_exposition",
    "proof_gap",
    "theorem_scope",
    "formalization_artifact",
    "submission_compliance",
    "new_experiment",
    "new_analysis",
    "new_figure",
    "new_data_or_model",
    "missing_baseline",
}

TEXT_EDIT_CATEGORIES = {
    "text_only",
    "title_abstract_scope",
    "related_work",
    "method_clarification",
    "proof_exposition",
    "theorem_scope",
    "submission_compliance",
}

COMPUTE_BUDGET_ORDER = {"minimal": 0, "low": 1, "medium": 2, "high": 3}
PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}
SCORE_PLATEAU_THRESHOLD = 5.5
BLOCKER_TYPE_ORDER = {
    "inferential_incoherence": 0,
    "missing_baseline": 1,
    "scope_external_validity": 2,
    "implementation_ambiguity": 3,
    "overclaim": 4,
}
BLOCKER_KEYWORDS = {
    "inferential_incoherence": [
        "statistical",
        "significance",
        "confidence interval",
        "confidence level",
        "uncertainty",
        "multiple testing",
        "holm",
        "bonferroni",
        "seed",
        "seeds",
        "repeated split",
        "repeated-split",
        "resampling",
        "bootstrap",
        "sensitivity",
        "robustness",
        "protocol mismatch",
        "approximation",
        "theory-to-protocol",
        "theory protocol",
        "order-statistic",
        "beta law",
        "quantitative analysis",
        "operating target",
        "coverage level",
    ],
    "missing_baseline": [
        "baseline",
        "compare against",
        "comparison to",
        "conformal",
        "selective prediction",
        "coverage-guaranteed",
        "coverage guaranteed",
        "established alternative",
        "stronger competing method",
        "bootstrap-smoothed",
        "cross-fit",
        "cross fit",
    ],
    "scope_external_validity": [
        "dataset",
        "datasets",
        "benchmark",
        "broaden",
        "broader",
        "general framing",
        "single operating point",
        "single target",
        "multiple targets",
        "additional model",
        "model family",
        "external validity",
        "narrow",
        "adult-only",
        "adult only",
        "single dataset",
    ],
    "implementation_ambiguity": [
        "clarify",
        "reproducibility",
        "accounting",
        "dataset identities",
        "experimental protocol",
        "exact identity",
        "pipeline",
        "ties",
        "degenerate",
        "how candidate thresholds are enumerated",
        "not always described crisply",
    ],
    "overclaim": [
        "overclaim",
        "scope",
        "narrow the title",
        "narrow the abstract",
        "temper",
        "tone down",
        "broader than the evidence",
        "stronger than the empirical breadth warrants",
    ],
}
FIVE_TO_SIX_PRIORITY_LADDER = [
    {
        "key": "inferential_incoherence",
        "title": "Lock down the inferential unit before adding breadth",
        "instruction": (
            "First repair repeated-split or multi-seed stability, confidence intervals, multiplicity control, "
            "and any theory-to-protocol mismatch. A 5-point paper usually does not move to 6 if the statistical "
            "unit of inference is still ambiguous."
        ),
    },
    {
        "key": "missing_baseline",
        "title": "Add one genuinely strong baseline, not another cosmetic comparison",
        "instruction": (
            "Prefer one established or stronger baseline that can falsify the main claim over many weak score "
            "variants. Separate fixed-score baselines from learned rejectors or conformal-style methods in the narrative."
        ),
    },
    {
        "key": "scope_external_validity",
        "title": "Use one compact scope extension when narrowness remains the blocker",
        "instruction": (
            "If the paper is bottlenecked by narrow benchmark scope, add one high-leverage extension such as multiple "
            "operating targets, one extra modern model family, or a cleaner multi-dataset audit instead of a broad rerun."
        ),
    },
    {
        "key": "implementation_ambiguity",
        "title": "Make the protocol auditable",
        "instruction": (
            "Spell out the exact split protocol, fitting objective, tie handling, and dataset/accounting details so "
            "the repaired evidence is actually credible."
        ),
    },
    {
        "key": "overclaim",
        "title": "Downgrade unsupported positives instead of defending them",
        "instruction": (
            "When a positive effect is weak or non-confirmatory, mark it descriptive and move the main claim to the "
            "more defensible benchmark-conditional guidance."
        ),
    },
]


class RevisionAgent(BaseAgent):
    """Iterative review -> repair/revise -> recompile loop."""

    name = "revision"
    STATUS_PATHS = {
        **BaseAgent.STATUS_PATHS,
        "writing": "writing/status.json",
        "revision": "writing/revisions/status.json",
    }

    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, **kwargs)
        rev_cfg = self.cfg.get("revision", {})
        configured_max_rounds = rev_cfg.get(
            "max_rounds", DEFAULT_MAX_REVISION_ROUNDS
        )
        self.max_rounds = max(
            0,
            int(
                DEFAULT_MAX_REVISION_ROUNDS
                if configured_max_rounds in (None, "")
                else configured_max_rounds
            ),
        )
        self.review_after_final_revision = bool(
            rev_cfg.get("review_after_final_revision", True)
        )
        self.holistic_workspace_revision = bool(
            rev_cfg.get("holistic_workspace_revision", False)
        )
        self.accept_threshold = float(
            rev_cfg.get("accept_threshold", DEFAULT_SELF_REVIEW_SCORE_THRESHOLD)
            or DEFAULT_SELF_REVIEW_SCORE_THRESHOLD
        )
        self.use_external = rev_cfg.get("use_external_review", False)
        target_score = rev_cfg.get(
            "target_self_review_score", DEFAULT_SELF_REVIEW_SCORE_THRESHOLD
        )
        self.target_self_review_score = float(target_score) if target_score not in (None, "", False) else None
        self.use_self_review_target = bool(self.target_self_review_score)
        self.require_positive_recommendation_for_accept = bool(
            rev_cfg.get("require_positive_recommendation_for_accept", True)
        )
        self.enable_scientific_repair = rev_cfg.get("enable_scientific_repair", False)
        self.scientific_repair_max_rounds = rev_cfg.get("scientific_repair_max_rounds", 1)
        self.scientific_repair_max_tasks = int(rev_cfg.get("scientific_repair_max_tasks", 3) or 0)
        self.scientific_repair_max_runtime_minutes = int(rev_cfg.get("scientific_repair_max_runtime_minutes", 120) or 0)
        self.scientific_repair_allow_training_tasks = bool(
            rev_cfg.get("scientific_repair_allow_training_tasks", False)
        )
        self.scientific_repair_skip_writing = bool(
            rev_cfg.get("scientific_repair_skip_writing", False)
        )
        self.scientific_repair_max_compute = str(
            rev_cfg.get("scientific_repair_max_compute", "medium") or "medium"
        ).lower()
        if self.scientific_repair_max_compute not in COMPUTE_BUDGET_ORDER:
            self.scientific_repair_max_compute = "medium"
        llm_cfg = self.cfg.get("llm", {})
        codex_default_model = llm_cfg.get("codex_cli", {}).get("model")
        self.review_model = rev_cfg.get("review_model") or codex_default_model or "gpt-5.4"
        self.revision_model = rev_cfg.get("revision_model") or self.review_model
        self.review_reasoning_effort = rev_cfg.get("review_reasoning_effort_override")
        self.revision_reasoning_effort = rev_cfg.get("revision_reasoning_effort_override")
        self.timeout_schedule_override = rev_cfg.get("timeout_schedule_override")
        self.holistic_revision_timeout_schedule = rev_cfg.get(
            "holistic_revision_timeout_schedule_override",
            self.timeout_schedule_override,
        )
        self.reviewer_role_config = self._normalize_reviewer_role(
            rev_cfg.get("reviewer_role")
            or rev_cfg.get("reviewer_profile")
            or rev_cfg.get("reviewer_domain")
            or AUTO_REVIEWER_ROLE
        )
        venue_type = str(rev_cfg.get("acceptance_venue_type") or "both").strip().lower()
        self.acceptance_venue_type = (
            venue_type if venue_type in {"auto", "conference", "journal", "both"} else "both"
        )
        conference_threshold = self._recommendation_token(
            rev_cfg.get(
                "conference_minimum_decision",
                DEFAULT_CONFERENCE_DECISION_THRESHOLD,
            )
        )
        self.conference_minimum_decision = (
            conference_threshold
            if conference_threshold in CONFERENCE_SEVEN_POINT_DECISIONS
            else DEFAULT_CONFERENCE_DECISION_THRESHOLD
        )
        journal_threshold = self._recommendation_token(
            rev_cfg.get(
                "journal_minimum_decision",
                DEFAULT_JOURNAL_DECISION_THRESHOLD,
            )
        )
        self.journal_minimum_decision = (
            journal_threshold
            if journal_threshold in JOURNAL_FIVE_POINT_DECISIONS
            else DEFAULT_JOURNAL_DECISION_THRESHOLD
        )
        paper_rel_dir = Path(str(rev_cfg.get("paper_rel_dir") or "writing/paper"))
        if paper_rel_dir.is_absolute() or ".." in paper_rel_dir.parts:
            raise ValueError("revision.paper_rel_dir must be a project-relative path")
        self.paper_rel_dir = paper_rel_dir
        self.paper_dir = self.project.root / self.paper_rel_dir
        self.target_review_model = rev_cfg.get("target_self_review_model") or self.review_model
        self.target_review_reasoning_effort = (
            rev_cfg.get("target_self_review_reasoning_effort_override")
            or self.review_reasoning_effort
        )
        self.repair_planning_model = (
            rev_cfg.get("repair_planning_model")
            or codex_default_model
            or self.revision_model
        )
        self.repair_codegen_model = (
            rev_cfg.get("repair_codegen_model")
            or codex_default_model
            or self.revision_model
        )
        self.revision_run_id = datetime.now(timezone.utc).strftime("revrun_%Y%m%d_%H%M%S")
        self.latex = LaTeXCompiler(self.cfg)
        translation_cfg = self.cfg.get("writing", {}).get("chinese_translation", {})
        self.chinese_translation_enabled = bool(translation_cfg.get("enabled", True))
        self.chinese_translation_compiler = str(translation_cfg.get("latex_compiler") or "xelatex")

    def run(self, **kwargs: Any) -> dict[str, Any]:
        self.logger.info(
            "Starting revision agent (max %d rounds, threshold %.1f, scientific repair=%s, target_self_review=%s)",
            self.max_rounds,
            self.accept_threshold,
            self.enable_scientific_repair,
            self.target_self_review_score,
        )
        self.update_status("running", "start", "Revision agent started")

        revisions_dir = self.project.writing_dir / "revisions"
        revisions_dir.mkdir(parents=True, exist_ok=True)

        paper_dir = self.paper_dir
        revision_history: list[dict[str, Any]] = []
        scientific_gaps: list[dict[str, Any]] = []
        final_score = 0.0
        final_recommendations: dict[str, Any] = {}
        final_quality_gate: dict[str, Any] = {}
        accepted = False

        best_score = float("-inf")
        best_round = 0
        best_quality: tuple[int, float, int] = (-1, float("-inf"), -1)
        best_snapshot = self._snapshot_paper_state(paper_dir)
        best_primary_review: dict[str, Any] | None = None
        best_target_self_review: dict[str, Any] | None = None
        best_recommendations: dict[str, Any] = {}
        best_quality_gate: dict[str, Any] = {}
        paper_changed_since_review = False
        revision_rounds_completed = 0

        try:
            review_round_count = self.max_rounds + (1 if self.review_after_final_revision else 0)
            for round_num in range(1, review_round_count + 1):
                evaluation_only = self.review_after_final_revision and round_num > self.max_rounds
                self.logger.info("=" * 40)
                self.logger.info(
                    "%s %d / %d",
                    "Final evaluation" if evaluation_only else "Revision round",
                    round_num if not evaluation_only else 1,
                    self.max_rounds if not evaluation_only else 1,
                )
                self.logger.info("=" * 40)
                self.update_status("running", f"review_round_{round_num}", f"Running review round {round_num}")

                round_dir = revisions_dir / f"round_{round_num}"
                round_dir.mkdir(parents=True, exist_ok=True)

                current_snapshot = self._snapshot_paper_state(paper_dir)
                cached_round = self._load_cached_round_artifacts(round_num, round_dir)
                cached_repair_result = None
                if cached_round is not None:
                    self.logger.info(
                        "Resuming revision round %d using cached review artifacts from %s",
                        round_num,
                        round_dir,
                    )
                    primary_review = cached_round["primary_review"]
                    target_self_review = cached_round["target_self_review"]
                    review = cached_round["merged_review"]
                    action_plan = cached_round["action_plan"]
                    cached_repair_result = cached_round.get("repair_result")
                else:
                    primary_review = self._normalize_review(self._get_review(paper_dir))
                    target_self_review = self._get_target_self_review(paper_dir, primary_review)
                    review = self._merge_reviews_for_action_plan(primary_review, target_self_review)
                    action_plan = self._build_action_plan(review)
                    self.project.write_json(f"writing/revisions/round_{round_num}/review.json", primary_review)
                    if target_self_review is not None:
                        self.project.write_json(
                            f"writing/revisions/round_{round_num}/target_self_review.json",
                            target_self_review,
                        )
                    self.project.write_json(
                        f"writing/revisions/round_{round_num}/merged_review.json",
                        review,
                    )
                    self.project.write_json(
                        f"writing/revisions/round_{round_num}/action_plan.json", action_plan,
                    )
                final_recommendations = review.get("recommendations", {})
                paper_changed_since_review = False

                primary_overall = float(primary_review.get("scores", {}).get("overall", 0))
                target_overall = (
                    float(target_self_review.get("scores", {}).get("overall", 0))
                    if target_self_review is not None
                    else None
                )
                acceptance_score = target_overall if target_overall is not None else primary_overall
                acceptance_threshold = self.target_self_review_score or self.accept_threshold
                final_score = acceptance_score
                self.logger.info(
                    "Review scores — primary overall: %.1f, target self-review overall: %s, acceptance threshold: %.1f",
                    primary_overall,
                    f"{target_overall:.1f}" if target_overall is not None else "n/a",
                    acceptance_threshold,
                )
                self.logger.info(
                    "Action plan — text edits: %d, scientific gaps: %d",
                    len(action_plan.get("text_edit_requests", [])),
                    len(action_plan.get("scientific_gap_requests", [])),
                )

                review_source_eligible = self._can_auto_accept(primary_review)
                if target_overall is not None:
                    review_source_eligible = True
                quality_gate = self._evaluate_quality_gate(
                    review,
                    score=acceptance_score,
                    threshold=acceptance_threshold,
                    review_source_eligible=review_source_eligible,
                )
                final_quality_gate = quality_gate
                self.project.write_json(
                    f"writing/revisions/round_{round_num}/quality_gate.json",
                    quality_gate,
                )
                recommendation_gate_passed = bool(
                    quality_gate["conference"]["passed"]
                    and quality_gate["journal"]["passed"]
                    and quality_gate["scientific_ready"]
                )
                meets_campaign_target = bool(quality_gate["passed"])
                checkpoint_quality = (
                    int(meets_campaign_target),
                    acceptance_score,
                    self._recommendation_rank(review),
                )
                if checkpoint_quality > best_quality:
                    best_quality = checkpoint_quality
                    best_score = acceptance_score
                    best_round = round_num
                    best_snapshot = current_snapshot
                    best_primary_review = primary_review
                    best_target_self_review = target_self_review
                    best_recommendations = dict(review.get("recommendations", {}))
                    best_quality_gate = dict(quality_gate)
                if quality_gate["passed"]:
                    accepted = True
                    revision_history.append({
                        "round": round_num,
                        "scores": primary_review.get("scores", {}),
                        "target_self_review_scores": target_self_review.get("scores", {}) if target_self_review else None,
                        "accepted": True,
                        "evaluation_only": evaluation_only,
                        "changes_made": False,
                        "quality_gate": quality_gate,
                        "action_plan": action_plan,
                    })
                    break
                if acceptance_score >= acceptance_threshold and not quality_gate["passed"]:
                    source_meta = primary_review.get("external_review", {}) if isinstance(primary_review.get("external_review"), dict) else {}
                    self.logger.info(
                        "Skipping auto-accept despite score %.1f because external score source is %s "
                        "or the quality gate did not pass (%s; failures=%s)",
                        acceptance_score,
                        source_meta.get("score_source", "unknown"),
                        recommendation_gate_passed,
                        ",".join(quality_gate["failed_checks"]),
                    )

                if evaluation_only:
                    revision_history.append({
                        "round": round_num,
                        "scores": primary_review.get("scores", {}),
                        "target_self_review_scores": target_self_review.get("scores", {}) if target_self_review else None,
                        "accepted": False,
                        "evaluation_only": True,
                        "changes_made": False,
                        "quality_gate": quality_gate,
                        "action_plan": action_plan,
                    })
                    break

                revision_rounds_completed += 1

                cached_holistic_result = (
                    cached_round.get("holistic_revision_result")
                    if cached_round is not None
                    else None
                )
                if (
                    self.holistic_workspace_revision
                    and isinstance(cached_holistic_result, dict)
                    and cached_holistic_result.get("changed")
                ):
                    self.logger.info(
                        "Reusing completed holistic manuscript revision for round %d",
                        round_num,
                    )
                    revision_history.append({
                        "round": round_num,
                        "scores": primary_review.get("scores", {}),
                        "target_self_review_scores": target_self_review.get("scores", {}) if target_self_review else None,
                        "accepted": False,
                        "changes_made": True,
                        "holistic_revision": True,
                        "holistic_revision_result": cached_holistic_result,
                        "quality_gate": quality_gate,
                        "action_plan": action_plan,
                    })
                    paper_changed_since_review = True
                    continue

                scientific_gaps = action_plan.get("scientific_gap_requests", [])
                repair_result = None
                can_repair = (
                    self.enable_scientific_repair
                    and scientific_gaps
                    and round_num <= self.scientific_repair_max_rounds
                )
                if cached_repair_result and cached_repair_result.get("performed"):
                    self.logger.info(
                        "Reusing completed scientific repair artifacts for round %d",
                        round_num,
                    )
                    revision_history.append({
                        "round": round_num,
                        "scores": primary_review.get("scores", {}),
                        "target_self_review_scores": target_self_review.get("scores", {}) if target_self_review else None,
                        "accepted": False,
                        "changes_made": True,
                        "repair_performed": True,
                        "repair_result": cached_repair_result,
                        "quality_gate": quality_gate,
                        "action_plan": action_plan,
                    })
                    paper_changed_since_review = True
                    continue
                if can_repair:
                    self.update_status(
                        "running",
                        f"scientific_repair_round_{round_num}",
                        f"Running scientific repair for round {round_num}",
                    )
                    repair_result = self._run_scientific_repair(round_num, review, action_plan, round_dir)
                    if repair_result.get("performed"):
                        self.logger.info(
                            "Scientific repair completed for round %d: %d tasks succeeded",
                            round_num,
                            len(repair_result.get("completed_tasks", [])),
                        )
                        revision_history.append({
                            "round": round_num,
                            "scores": primary_review.get("scores", {}),
                            "target_self_review_scores": target_self_review.get("scores", {}) if target_self_review else None,
                            "accepted": False,
                            "changes_made": True,
                            "repair_performed": True,
                            "repair_result": repair_result,
                            "quality_gate": quality_gate,
                            "action_plan": action_plan,
                        })
                        paper_changed_since_review = True
                        continue

                if not action_plan.get("text_edit_requests") and not action_plan.get("main_tex_requests"):
                    self.logger.info(
                        "No text-only edits available for round %d; scientific gaps remain external to revision.",
                        round_num,
                    )
                    revision_history.append({
                        "round": round_num,
                        "scores": primary_review.get("scores", {}),
                        "target_self_review_scores": target_self_review.get("scores", {}) if target_self_review else None,
                        "accepted": False,
                        "changes_made": False,
                        "repair_performed": bool(repair_result and repair_result.get("performed")),
                        "repair_result": repair_result,
                        "quality_gate": quality_gate,
                        "action_plan": action_plan,
                    })
                    continue

                self.update_status(
                    "running",
                    f"text_revision_round_{round_num}",
                    f"Applying text revisions for round {round_num}",
                )
                if self.holistic_workspace_revision:
                    holistic_result = self._revise_paper_holistically(
                        paper_dir,
                        review,
                        action_plan,
                        round_dir,
                    )
                    changes = {
                        Path(path).stem: ""
                        for path in holistic_result.get("changed_section_paths", [])
                    }
                    main_tex_changed = bool(holistic_result.get("main_tex_changed", False))
                else:
                    changes = self._revise_paper(paper_dir, review, action_plan)
                    main_tex_changed = self._revise_main_tex(paper_dir, action_plan, round_dir)

                if not self.holistic_workspace_revision:
                    for section_name, content in changes.items():
                        self.project.write_text(
                            str(self.paper_rel_dir / "sections" / f"{section_name}.tex"),
                            content,
                        )
                        self.project.write_text(
                            f"writing/revisions/round_{round_num}/{section_name}.tex", content,
                        )

                self.logger.info(
                    "Revised %d sections%s",
                    len(changes),
                    " + main.tex" if main_tex_changed else "",
                )
                self.update_status(
                    "running",
                    f"compile_round_{round_num}",
                    f"Compiling revision round {round_num}",
                )
                attempted_changes = bool(changes or main_tex_changed)
                compiled_pdf_path = self._compile_paper(paper_dir)
                compile_rollback = False
                if attempted_changes and not compiled_pdf_path:
                    self.logger.warning(
                        "Revision round %d did not compile; restoring the pre-round paper snapshot",
                        round_num,
                    )
                    self._restore_paper_state(paper_dir, current_snapshot)
                    self._compile_paper(paper_dir)
                    compile_rollback = True
                    changes = {}
                    main_tex_changed = False
                    self.project.write_json(
                        f"writing/revisions/round_{round_num}/compile_rollback.json",
                        {
                            "round": round_num,
                            "rolled_back": True,
                            "reason": "revised manuscript failed LaTeX compilation",
                        },
                    )

                revision_history.append({
                    "round": round_num,
                    "scores": primary_review.get("scores", {}),
                    "target_self_review_scores": target_self_review.get("scores", {}) if target_self_review else None,
                    "accepted": False,
                    "changes_made": bool(changes or main_tex_changed),
                    "sections_revised": list(changes.keys()),
                    "main_tex_revised": main_tex_changed,
                    "attempted_changes": attempted_changes,
                    "compile_rollback": compile_rollback,
                    "repair_performed": False,
                    "quality_gate": quality_gate,
                    "action_plan": action_plan,
                })
                paper_changed_since_review = bool(changes or main_tex_changed)

            if best_score > float("-inf"):
                if paper_changed_since_review:
                    self.logger.info(
                        "Keeping latest paper state because the final round changed the paper after the last completed review"
                    )
                    self.project.write_json("writing/revisions/best_checkpoint.json", {
                        "best_round": best_round,
                        "best_score": best_score,
                        "kept_latest_unreviewed_revision": True,
                        "quality_gate": best_quality_gate,
                    })
                else:
                    self.update_status("running", "restore_best_checkpoint", "Restoring best paper checkpoint")
                    self._restore_paper_state(paper_dir, best_snapshot)
                    self.project.write_json("writing/revisions/best_checkpoint.json", {
                        "best_round": best_round,
                        "best_score": best_score,
                        "kept_latest_unreviewed_revision": False,
                        "quality_gate": best_quality_gate,
                    })
                    self._compile_paper(paper_dir)

                retained_review = best_target_self_review or best_primary_review
                if retained_review is not None:
                    retained_review_payload = dict(retained_review)
                    review_metadata = dict(retained_review_payload.get("review_metadata", {}))
                    review_metadata.update({
                        "score_kind": "ara_llm_self_review",
                        "score_label": "LLM 返修后保留版本自评",
                        "retained_checkpoint": True,
                        "best_round": best_round,
                        "campaign_target_score": self.target_self_review_score,
                    })
                    retained_review_payload["review_metadata"] = review_metadata
                    retained_review_payload["quality_gate"] = best_quality_gate
                    self.project.write_json(
                        "writing/revisions/final_self_review.json",
                        retained_review_payload,
                    )

            retained_quality_gate = dict(best_quality_gate or final_quality_gate)
            retained_quality_gate.update({
                "revision_rounds_completed": revision_rounds_completed,
                "review_rounds_completed": len(revision_history),
                "best_round": best_round,
            })
            self.project.write_json(
                "writing/revisions/quality_gate.json",
                retained_quality_gate,
            )
            self.project.write_json("writing/revisions/history.json", {
                "rounds_completed": len(revision_history),
                "revision_rounds_completed": revision_rounds_completed,
                "final_score": final_score,
                "best_score": best_score if best_score > float("-inf") else 0,
                "retained_score": best_score if best_score > float("-inf") else 0,
                "best_round": best_round,
                "accepted": accepted,
                "target_self_review_score": self.target_self_review_score,
                "recommendations": final_recommendations,
                "retained_recommendations": best_recommendations,
                "quality_gate": final_quality_gate,
                "retained_quality_gate": retained_quality_gate,
                "scientific_gap_count": len(scientific_gaps),
                "history": revision_history,
            })
            self.project.write_json("writing/revisions/scientific_gap_report.json", {
                "project": str(self.project.root.name),
                "best_score": best_score if best_score > float("-inf") else 0,
                "accepted": accepted,
                "target_self_review_score": self.target_self_review_score,
                "recommendations": final_recommendations,
                "scientific_gap_count": len(scientific_gaps),
                "scientific_gap_requests": scientific_gaps,
            })
            self._compile_paper(paper_dir)
            chinese_paths = self._write_chinese_companion(paper_dir)

            result = {
                "rounds": len(revision_history),
                "revision_rounds_completed": revision_rounds_completed,
                "final_score": final_score,
                "best_score": best_score if best_score > float("-inf") else 0,
                "retained_score": best_score if best_score > float("-inf") else 0,
                "best_round": best_round,
                "accepted": accepted,
                "recommendations": final_recommendations,
                "retained_recommendations": best_recommendations,
                "quality_gate": retained_quality_gate,
                "final_quality_gate": final_quality_gate,
                "scientific_gap_count": len(scientific_gaps),
                "revision_history": revision_history,
                **chinese_paths,
            }
            self.update_status("completed", "complete", "Revision completed", **result)
            return result
        except Exception as exc:
            self.update_status("error", "failed", str(exc)[:500], error=str(exc)[:500])
            raise

    # ------------------------------------------------------------------
    # Review and revision LLM routing
    # ------------------------------------------------------------------

    def _write_chinese_companion(self, paper_dir: Path) -> dict[str, str | None]:
        if not self.chinese_translation_enabled:
            return {
                "chinese_markdown_path": None,
                "chinese_tex_path": None,
                "chinese_pdf_path": None,
            }
        self.update_status(
            "running",
            "translate_chinese_companion",
            "Regenerating Chinese companion manuscript after revision",
        )
        result = build_formal_chinese_companion(
            paper_dir,
            translator=self._translate_formal_chunk_to_chinese,
            latex_compiler=self.chinese_translation_compiler,
        )
        self.project.write_json("writing/chinese_companion_manifest.json", result)
        return result

    def _translate_formal_chunk_to_chinese(self, label: str, text: str) -> str:
        prompt = f"""Translate the following revised formal paper {label} into Simplified Chinese.

Rules:
- Preserve technical terms, citation keys, dataset names, model names, math symbols, file names, and numeric values.
- Write polished Chinese academic prose suitable for author review.
- Do not add new claims, citations, explanations, reviewer comments, or draft notes.
- Output only the Chinese translation as plain text.

SOURCE:
{text[:9000]}
"""
        return self._revision_chat(prompt, REVISION_SYSTEM_PROMPT)

    def _review_chat(self, prompt: str, system: str) -> str:
        return self.llm_chat(
            prompt,
            system=system,
            model_override=self.review_model,
            reasoning_effort_override=self.review_reasoning_effort,
            timeout_schedule_override=self.timeout_schedule_override,
            sandbox_override="read-only",
        )

    def _target_review_chat(self, prompt: str, system: str) -> str:
        return self.llm_chat(
            prompt,
            system=system,
            model_override=self.target_review_model,
            reasoning_effort_override=self.target_review_reasoning_effort,
            timeout_schedule_override=self.timeout_schedule_override,
            sandbox_override="read-only",
        )

    def _revision_scratch_rel_path(self, file_name: str) -> str:
        safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", file_name).strip("._") or "revision_output.tex"
        return f".ara_revision_outputs/{safe_name}"

    def _revision_chat(self, prompt: str, system: str, output_rel_path: str | None = None) -> str:
        final_prompt = prompt
        sandbox = "read-only"
        workdir_override = None
        supports_file_output = self.llm.backend in ("codex-cli", "openai-subscription")
        effective_output_rel_path = output_rel_path if supports_file_output else None
        if effective_output_rel_path:
            final_prompt = (
                f"{prompt}\n\n"
                "---\n\n"
                "FILE OUTPUT REQUIREMENT:\n"
                f"- Write the final LaTeX content to `{effective_output_rel_path}` relative to the current working directory.\n"
                "- Output only the same final LaTeX content, with no markdown fences or commentary."
            )
            sandbox = "workspace-write"
            workdir_override = str(self.project.root)

        response = self.llm_chat(
            final_prompt,
            system=system,
            model_override=self.revision_model,
            reasoning_effort_override=self.revision_reasoning_effort,
            timeout_schedule_override=self.timeout_schedule_override,
            sandbox_override=sandbox,
            workdir_override=workdir_override,
            output_file_path=effective_output_rel_path,
        )
        if effective_output_rel_path:
            try:
                (self.project.root / effective_output_rel_path).unlink()
            except OSError:
                self.logger.debug(
                    "Failed to delete revision scratch output %s",
                    effective_output_rel_path,
                    exc_info=True,
                )
        return response

    # ------------------------------------------------------------------
    # Review
    # ------------------------------------------------------------------

    def _get_review(self, paper_dir: Path) -> dict[str, Any]:
        if self.use_external:
            return self._get_external_review(paper_dir)
        return self._get_llm_review(paper_dir)

    def _load_cached_round_artifacts(self, round_num: int, round_dir: Path) -> dict[str, Any] | None:
        review_rel = f"writing/revisions/round_{round_num}/review.json"
        merged_rel = f"writing/revisions/round_{round_num}/merged_review.json"
        action_rel = f"writing/revisions/round_{round_num}/action_plan.json"
        if not (
            self.project.exists(review_rel)
            and self.project.exists(merged_rel)
            and self.project.exists(action_rel)
        ):
            return None

        try:
            primary_review = self._normalize_review(self.project.read_json(review_rel))
            merged_review = self._normalize_review(self.project.read_json(merged_rel))
            action_plan = self.project.read_json(action_rel)
            if not isinstance(action_plan, dict):
                return None
        except Exception:
            self.logger.warning(
                "Failed to load cached revision artifacts for round %d; regenerating review",
                round_num,
                exc_info=True,
            )
            return None

        target_self_review = None
        target_rel = f"writing/revisions/round_{round_num}/target_self_review.json"
        if self.project.exists(target_rel):
            try:
                target_payload = self.project.read_json(target_rel)
                if isinstance(target_payload, dict):
                    target_self_review = self._normalize_review(target_payload)
            except Exception:
                self.logger.warning(
                    "Failed to load cached target self-review for round %d",
                    round_num,
                    exc_info=True,
                )

        cached_repair_result = self._load_cached_repair_result(round_dir)
        holistic_result = None
        holistic_rel = f"writing/revisions/{round_dir.name}/holistic_revision_result.json"
        if self.project.exists(holistic_rel):
            try:
                payload = self.project.read_json(holistic_rel)
                if isinstance(payload, dict):
                    holistic_result = payload
            except Exception:
                self.logger.warning(
                    "Failed to load cached holistic revision result for round %d",
                    round_num,
                    exc_info=True,
                )
        return {
            "primary_review": primary_review,
            "target_self_review": target_self_review,
            "merged_review": merged_review,
            "action_plan": action_plan,
            "repair_result": cached_repair_result,
            "holistic_revision_result": holistic_result,
        }

    def _load_cached_repair_result(self, round_dir: Path) -> dict[str, Any] | None:
        repair_rel = f"writing/revisions/{round_dir.name}/repair_result.json"
        if not self.project.exists(repair_rel):
            return None
        try:
            payload = self.project.read_json(repair_rel)
        except Exception:
            self.logger.warning(
                "Failed to load cached repair result for %s",
                round_dir.name,
                exc_info=True,
            )
            return None
        if not isinstance(payload, dict):
            return None

        validation = payload.get("validation", {})
        if not isinstance(validation, dict) or not validation.get("usable_for_rewrite", False):
            return None

        experiment = payload.get("experiment", {})
        if not isinstance(experiment, dict):
            experiment = {}

        return {
            "performed": True,
            "plan_path": payload.get("planning", {}).get("plan_path") if isinstance(payload.get("planning"), dict) else None,
            "completed_tasks": experiment.get("completed_tasks", []),
            "failed_tasks": experiment.get("failed_tasks", []),
            "execution_report_path": experiment.get("execution_report_path"),
            "task_events_path": payload.get("task_events_path"),
            "validation_report_path": str(self.project.root / f"writing/revisions/{round_dir.name}/repair_validation.json"),
            "pdf_path": payload.get("compiled_pdf_path"),
        }

    def _get_target_self_review(self, paper_dir: Path, primary_review: dict[str, Any] | None = None) -> dict[str, Any] | None:
        if not self.use_self_review_target:
            return None
        if not self.use_external:
            return self._normalize_review(json.loads(json.dumps(primary_review or {})))
        return self._normalize_review(self._get_llm_review(paper_dir, use_target_model=True))

    def _get_llm_review(self, paper_dir: Path, use_target_model: bool = False) -> dict[str, Any]:
        reviewer_role = self._resolve_reviewer_role(paper_dir)
        venue_description = self._reviewer_venue_description(reviewer_role)
        category_options = self._reviewer_category_options(reviewer_role)
        role_rules = self._reviewer_role_rules(reviewer_role)
        system_prompt = self._reviewer_system_prompt(reviewer_role)
        available_section_keys = ", ".join(self._paper_section_names_from_review())
        prompt = f"""Review the following academic paper as if you were a reviewer for {venue_description}.

{self.stage_skill_context()}

PAPER CONTENT:

{self._assemble_review_packet(paper_dir)}

---

Available section keys in this manuscript: {available_section_keys}

Provide your review as a JSON object with exactly this structure:
{{
  "scores": {{
    "clarity": <1-10>,
    "soundness": <1-10>,
    "significance": <1-10>,
    "novelty": <1-10>,
    "overall": <1-10>
  }},
  "strengths": ["strength 1", "strength 2"],
  "weaknesses": ["weakness 1", "weakness 2"],
  "section_feedback": {{
    "introduction": "specific feedback for introduction...",
    "related_work": "specific feedback for related work...",
    "preliminaries": "specific feedback for preliminaries, definitions, or setup...",
    "proof": "specific feedback for the main proof...",
    "formalization": "specific feedback for formal proof artifacts...",
    "sharpness": "specific feedback for scope, sharpness, limitations, or examples..."
  }},
  "required_changes": ["change 1", "change 2"],
  "change_requests": [
    {{
      "request": "concrete change request",
      "category": "{category_options}",
      "priority": "high | medium | low",
      "targets": ["introduction", "experiments"],
      "rationale": "why this matters",
      "text_only": true
    }}
  ],
  "recommendations": {{
    "conference": {{
      "seven_point": {{
        "decision": "strong_accept | accept | weak_accept | borderline | weak_reject | reject | strong_reject",
        "confidence": "high | medium | low",
        "rationale": "decision-specific explanation"
      }}
    }},
    "journal": {{
      "decision": "accept | minor_revision | major_revision | reject_and_resubmit | reject",
      "confidence": "high | medium | low",
      "rationale": "decision-specific explanation"
    }}
  }},
  "publishability_summary": {{
    "text_ready": true,
    "scientific_ready": false,
    "blocking_reason": "short explanation of the main blocker"
  }}
}}

Rules:
{role_rules}
- When the manuscript uses different section filenames, use those exact section keys in
  section_feedback and change_requests.targets whenever possible.
- Use text_only=true only when the issue can be addressed without new experiments, new data,
  new figures, new quantitative analysis, new proof work, or new formalization artifacts.
- If the paper overclaims relative to the evidence, classify that as title_abstract_scope.
- If the paper needs new baselines, new seeds, new datasets, new models, or new statistics,
  those are not text-only changes.
- Give both recommendation views.  The conference recommendation assumes a
  fixed accept/reject decision at a selective venue; the journal recommendation
  assumes a revision-capable selective journal.
- Judge recommendations independently from the numeric average.  A substantive
  proof gap, invalid inference, or unsupported central claim must prevent an
  accept recommendation even when other dimensions score highly.
- Use minor_revision only when the scientific contribution is already sound and
  the remaining changes do not require a new central proof, experiment, or claim.
- Use major_revision for a potentially publishable paper requiring substantial
  scientific repair within the same submission, reject_and_resubmit when the
  repair needs a fundamentally new review cycle, and reject when the paper is not
  viable in its present contribution or scope.
- Score fairly: most submission-stage papers are 5-7; only genuinely strong, well-evidenced papers score 8+.
- Output ONLY the JSON object, no markdown fences or extra text."""
        response = (
            self._target_review_chat(prompt, system_prompt)
            if use_target_model
            else self._review_chat(prompt, system_prompt)
        )
        self.project.write_text(
            "writing/revisions/last_raw_target_self_review_response.txt"
            if use_target_model
            else "writing/revisions/last_raw_review_response.txt",
            response,
        )
        review = self._parse_review_json(response)
        if isinstance(review, dict):
            review_metadata = review.setdefault("review_metadata", {})
            if isinstance(review_metadata, dict):
                review_metadata.setdefault("reviewer_role", reviewer_role)
                review_metadata.setdefault("reviewer_role_config", self.reviewer_role_config)
                review_metadata.setdefault("score_kind", "ara_llm_self_review")
                review_metadata.setdefault("score_label", "LLM self-review")
                review_metadata.setdefault("score_label_zh", "LLM自评")
                review_metadata.setdefault(
                    "score_description",
                    "ARA RevisionAgent LLM reviewer-prompt self-review; not a deterministic formal-readiness score and not external peer review.",
                )
                review_metadata.setdefault("not_external_peer_review", True)
                review_metadata.setdefault(
                    "recommendation_schema_version",
                    RECOMMENDATION_SCHEMA_VERSION,
                )
                review_metadata.setdefault(
                    "recommendation_views",
                    ["conference_seven_point", "journal_five_point"],
                )
        return review

    @staticmethod
    def _normalize_reviewer_role(value: Any) -> str:
        raw = re.sub(r"\s+", "_", str(value or AUTO_REVIEWER_ROLE).strip().lower())
        raw = raw.replace("__", "_")
        return REVIEWER_ROLE_ALIASES.get(raw, raw if raw in {AUTO_REVIEWER_ROLE, CS_REVIEWER_ROLE, MATH_REVIEWER_ROLE} else AUTO_REVIEWER_ROLE)

    def _resolve_reviewer_role(self, paper_dir: Path) -> str:
        if self.reviewer_role_config != AUTO_REVIEWER_ROLE:
            return self.reviewer_role_config
        domain = self._normalize_reviewer_role(self.cfg.get("research_domain"))
        if domain == MATH_REVIEWER_ROLE:
            return MATH_REVIEWER_ROLE
        text = self._reviewer_detection_text(paper_dir)
        if self._looks_like_math_manuscript(text, paper_dir):
            return MATH_REVIEWER_ROLE
        return CS_REVIEWER_ROLE

    @staticmethod
    def _reviewer_system_prompt(reviewer_role: str) -> str:
        if reviewer_role == MATH_REVIEWER_ROLE:
            return MATH_REVIEWER_SYSTEM_PROMPT
        return CS_REVIEWER_SYSTEM_PROMPT

    @staticmethod
    def _reviewer_venue_description(reviewer_role: str) -> str:
        if reviewer_role == MATH_REVIEWER_ROLE:
            return "a selective mathematics journal or mathematics track"
        return "a top-tier computer science conference (NeurIPS/ICML/ACL)"

    @staticmethod
    def _reviewer_category_options(reviewer_role: str) -> str:
        if reviewer_role == MATH_REVIEWER_ROLE:
            return (
                "text_only | title_abstract_scope | related_work | method_clarification | "
                "proof_exposition | proof_gap | theorem_scope | formalization_artifact | "
                "submission_compliance | new_analysis | new_figure"
            )
        return (
            "text_only | title_abstract_scope | related_work | method_clarification | "
            "new_experiment | new_analysis | new_figure | new_data_or_model | missing_baseline"
        )

    @staticmethod
    def _reviewer_role_rules(reviewer_role: str) -> str:
        if reviewer_role == MATH_REVIEWER_ROLE:
            return """- Judge mathematical soundness by theorem statement precision, definitions, proof completeness, and hidden assumptions.
- Treat a missing or incomplete proof step, unverified lemma, wrong quantifier, or unsupported formalization claim as a scientific gap.
- Conventional mathematics papers do not require proof-assistant formalization. Do not lower soundness or scientific readiness merely because a complete natural-language proof has not been formalized.
- Judge the proof presented in the manuscript yourself. Do not make prior external peer review a prerequisite for scientific readiness; peer review is the purpose of this evaluation.
- A transparently bounded literature search may reduce novelty confidence, but it must not by itself make an otherwise sound submission scientifically unready unless a concrete competing result is identified.
- Do not request empirical baselines, seeds, datasets, or model comparisons unless the manuscript itself makes empirical or computational claims.
- Use proof_exposition for clarification-only proof-writing changes, proof_gap for mathematical gaps needing new proof work, theorem_scope for statement or claim-scope issues, and formalization_artifact for Lean/mathlib or supplementary artifact issues."""
        return """- Judge scientific soundness by method validity, experimental protocol, evidence strength, baselines, statistics, and reproducibility."""

    def _reviewer_detection_text(self, paper_dir: Path, max_chars: int = 20000) -> str:
        chunks: list[str] = [str(paper_dir)]
        for rel_path in ("main.tex", "math_commands.tex", "references.bib"):
            path = paper_dir / rel_path
            if path.exists():
                chunks.append(path.read_text(encoding="utf-8", errors="ignore")[:max_chars])
        sections_dir = paper_dir / "sections"
        if sections_dir.is_dir():
            for tex_file in sorted(sections_dir.glob("*.tex"))[:8]:
                chunks.append(tex_file.read_text(encoding="utf-8", errors="ignore")[:4000])
        return "\n".join(chunks)[:max_chars]

    @staticmethod
    def _looks_like_math_manuscript(text: str, paper_dir: Path | None = None) -> bool:
        lowered = text.lower()
        path_text = str(paper_dir or "").lower()
        strong_markers = (
            r"\begin{theorem}",
            r"\begin{lemma}",
            r"\begin{proof}",
            r"\newtheorem",
            "mathlib",
            "lean formalization",
            "formalconjectures",
            "written on the wall",
            "graffiti.pc",
        )
        if any(marker in lowered for marker in strong_markers):
            return True
        if any(marker in path_text for marker in ("math", "amra", "conjecture", "theorem", "proof")):
            path_bonus = 1
        else:
            path_bonus = 0
        markers = (
            " theorem",
            " lemma",
            " proof",
            " conjecture",
            " corollary",
            " proposition",
            " graph theoretic",
            " graph-theoretic",
            " girth",
            " induced tree",
            " number theory",
            " algebraic",
            " combinatorial",
            " formal proof",
        )
        hits = sum(1 for marker in markers if marker in lowered)
        empirical_markers = sum(1 for marker in ("dataset", "baseline", "experiment", "model", "benchmark") if marker in lowered)
        return hits + path_bonus >= 3 and empirical_markers <= 3

    def _get_external_review(self, paper_dir: Path) -> dict[str, Any]:
        ext_cfg = self.cfg.get("revision", {}).get("external", {})
        cache_rel_path = "writing/revisions/external_review_cache.json"
        source_rel_path = "writing/revisions/external_review_source.json"

        if bool(ext_cfg.get("reuse_cached_review", True)) and self.project.exists(cache_rel_path):
            try:
                return self.project.read_json(cache_rel_path)
            except Exception as exc:
                self.logger.warning("Failed to read cached external review, refetching: %s", exc)

        try:
            from ara.tools.paper_reviewer import PaperReviewer
            reviewer = PaperReviewer(self.cfg)
            pdf_path = paper_dir / "main.pdf"
            if pdf_path.exists():
                review = reviewer.submit_and_get_review(str(pdf_path))
                self.project.write_json(cache_rel_path, review)
                if reviewer.last_source_metadata:
                    self.project.write_json(source_rel_path, reviewer.last_source_metadata)
                return review
        except ImportError:
            self.logger.warning("paper_reviewer not available, falling back to LLM review")
        except Exception as e:
            self.logger.warning("External review failed: %s, falling back to LLM review", e)
        return self._get_llm_review(paper_dir)

    # ------------------------------------------------------------------
    # Scientific repair
    # ------------------------------------------------------------------

    def _scientific_repair_budget_rel_path(self, round_num: int) -> str:
        return f"writing/revisions/round_{round_num}/budget_guardrail_{self.revision_run_id}.json"

    def _scientific_repair_budget_compat_rel_path(self, round_num: int) -> str:
        return f"writing/revisions/round_{round_num}/budget_guardrail.json"

    def _assess_scientific_repair_budget(
        self,
        plan: dict[str, Any],
        round_num: int,
        plan_rel_path: str,
    ) -> dict[str, Any]:
        tasks = plan.get("tasks", [])
        if not isinstance(tasks, list):
            tasks = []

        runtime_minutes = plan.get("resource_requirements", {}).get("estimated_runtime_minutes", 0)
        try:
            runtime_minutes = int(runtime_minutes or 0)
        except (TypeError, ValueError):
            runtime_minutes = 0

        task_summaries = []
        training_tasks: list[str] = []
        compute_exceeded_tasks: list[str] = []
        max_compute_rank = COMPUTE_BUDGET_ORDER.get(self.scientific_repair_max_compute, COMPUTE_BUDGET_ORDER["medium"])
        for task in tasks:
            task_name = str(task.get("id") or task.get("name") or "unknown")
            task_type = str(task.get("type", "")).lower()
            compute_level = str(task.get("estimated_compute", "low")).lower()
            task_summaries.append({
                "id": task.get("id"),
                "name": task.get("name"),
                "type": task_type,
                "estimated_compute": compute_level,
            })
            if task_type == "training":
                training_tasks.append(task_name)
            if COMPUTE_BUDGET_ORDER.get(compute_level, COMPUTE_BUDGET_ORDER["high"]) > max_compute_rank:
                compute_exceeded_tasks.append(task_name)

        reasons: list[str] = []
        if self.scientific_repair_max_tasks and len(tasks) > self.scientific_repair_max_tasks:
            reasons.append("task_count_exceeded")
        if self.scientific_repair_max_runtime_minutes and runtime_minutes > self.scientific_repair_max_runtime_minutes:
            reasons.append("runtime_minutes_exceeded")
        if not self.scientific_repair_allow_training_tasks and training_tasks:
            reasons.append("training_tasks_disallowed")
        if compute_exceeded_tasks:
            reasons.append("compute_limit_exceeded")

        report = {
            "allowed": not reasons,
            "round": round_num,
            "plan_path": str(self.project.root / plan_rel_path),
            "budget": {
                "max_tasks": self.scientific_repair_max_tasks,
                "max_runtime_minutes": self.scientific_repair_max_runtime_minutes,
                "allow_training_tasks": self.scientific_repair_allow_training_tasks,
                "max_compute": self.scientific_repair_max_compute,
            },
            "task_count": len(tasks),
            "estimated_runtime_minutes": runtime_minutes,
            "training_tasks": training_tasks,
            "compute_exceeded_tasks": compute_exceeded_tasks,
            "tasks": task_summaries,
            "reasons": reasons,
        }
        self.project.write_json(self._scientific_repair_budget_rel_path(round_num), report)
        self.project.write_json(self._scientific_repair_budget_compat_rel_path(round_num), report)
        return report

    def _validate_scientific_repair_execution(
        self,
        round_num: int,
        round_dir: Path,
        experiment_result: dict[str, Any],
        execution_report_rel_path: str,
        task_events_rel_path: str | None = None,
    ) -> dict[str, Any]:
        completed_tasks = [str(task_id) for task_id in experiment_result.get("completed_tasks", []) if str(task_id).strip()]
        failed_tasks = [str(task_id) for task_id in experiment_result.get("failed_tasks", []) if str(task_id).strip()]
        reused_tasks = [str(task_id) for task_id in experiment_result.get("reused_tasks", []) if str(task_id).strip()]
        execution_report_path = self.project.root / execution_report_rel_path
        task_events_path = self.project.root / task_events_rel_path if task_events_rel_path else None
        warnings: list[str] = []
        reason = ""
        artifact_backed_completed_tasks: list[str] = []
        execution_report_payload: dict[str, Any] | None = None

        if not execution_report_path.exists():
            warnings.append("execution_report_missing")
        else:
            try:
                loaded = self.project.read_json(execution_report_rel_path)
                if isinstance(loaded, dict):
                    execution_report_payload = loaded
            except Exception:
                warnings.append("execution_report_unreadable")
        if task_events_path is not None and not task_events_path.exists():
            warnings.append("task_events_missing")
        if not completed_tasks:
            reason = "repair experiments completed zero tasks"
        elif execution_report_payload is not None:
            task_records = execution_report_payload.get("tasks")
            if isinstance(task_records, list) and task_records:
                completed_set = set(completed_tasks)
                for record in task_records:
                    if not isinstance(record, dict):
                        continue
                    task_id = str(record.get("id", "")).strip()
                    if task_id not in completed_set:
                        continue
                    if bool(record.get("has_results_json")) or bool(record.get("has_stdout")):
                        artifact_backed_completed_tasks.append(task_id)
                if not artifact_backed_completed_tasks:
                    reason = "repair experiments completed tasks but produced no inspectable artifacts"
            else:
                warnings.append("execution_report_missing_task_records")

        report = {
            "round": round_num,
            "usable_for_rewrite": not reason,
            "reason": reason,
            "completed_tasks": completed_tasks,
            "failed_tasks": failed_tasks,
            "reused_tasks": reused_tasks,
            "execution_report_path": str(execution_report_path),
            "task_events_path": str(task_events_path) if task_events_path is not None else "",
            "artifact_backed_completed_tasks": artifact_backed_completed_tasks,
            "warnings": warnings,
        }
        self.project.write_json(f"writing/revisions/{round_dir.name}/repair_validation.json", report)
        return report

    def _run_scientific_repair(
        self,
        round_num: int,
        review: dict[str, Any],
        action_plan: dict[str, Any],
        round_dir: Path,
    ) -> dict[str, Any]:
        from ara.agents.experiment import ExperimentAgent
        from ara.agents.planning import PlanningAgent

        remediation_brief = self._build_remediation_proposal(review, action_plan)
        brief_rel_path = f"writing/revisions/{round_dir.name}/remediation_proposal.md"
        self.project.write_text(brief_rel_path, remediation_brief)

        self.update_status(
            "running",
            f"scientific_repair_planning_round_{round_num}",
            f"Planning scientific repair tasks for round {round_num}",
        )
        planner = PlanningAgent(self.llm, self.project, self.cfg)
        plan_rel_path = f"exp/{self.revision_run_id}_round_{round_num}_task_plan.json"
        plan_result = planner.run(
            proposal_text=remediation_brief,
            output_rel_path=plan_rel_path,
            model_override=self.repair_planning_model,
        )
        if plan_result.get("num_tasks", 0) <= 0:
            return {
                "performed": False,
                "reason": "planning produced no remediation tasks",
                "plan_path": str(self.project.root / plan_rel_path),
            }

        plan = self.project.read_json(plan_rel_path)
        budget_report = self._assess_scientific_repair_budget(plan, round_num, plan_rel_path)
        if not budget_report.get("allowed", True):
            self.logger.warning(
                "Scientific repair plan blocked by budget guardrails in round %d: %s",
                round_num,
                ", ".join(budget_report.get("reasons", [])) or "unknown reason",
            )
            self.update_status(
                "running",
                f"scientific_repair_budget_blocked_round_{round_num}",
                f"Scientific repair blocked by budget guardrails for round {round_num}",
                budget_reasons=budget_report.get("reasons", []),
            )
            return {
                "performed": False,
                "reason": "repair plan exceeds configured budget",
                "plan_path": str(self.project.root / plan_rel_path),
                "budget_report_path": str(self.project.root / self._scientific_repair_budget_rel_path(round_num)),
                "budget_reasons": budget_report.get("reasons", []),
            }

        self.update_status(
            "running",
            f"scientific_repair_experiment_round_{round_num}",
            f"Running remediation experiments for round {round_num}",
        )
        experiment = ExperimentAgent(self.llm, self.project, self.cfg)
        task_prefix = f"{self.revision_run_id}_r{round_num:02d}_"
        execution_report_rel_path = f"exp/{self.revision_run_id}_round_{round_num}_execution_report.json"
        task_events_rel_path = f"exp/{self.revision_run_id}_round_{round_num}_task_events.jsonl"
        experiment_result = experiment.run(
            plan_rel_path=plan_rel_path,
            task_id_prefix=task_prefix,
            append_summary=True,
            model_override=self.repair_codegen_model,
            report_rel_path=execution_report_rel_path,
            events_rel_path=task_events_rel_path,
        )
        validation = self._validate_scientific_repair_execution(
            round_num,
            round_dir,
            experiment_result,
            execution_report_rel_path,
            task_events_rel_path,
        )
        if not validation.get("usable_for_rewrite", False):
            return {
                "performed": False,
                "reason": validation.get("reason") or "repair execution produced no usable outputs",
                "plan_path": str(self.project.root / plan_rel_path),
                "completed_tasks": experiment_result.get("completed_tasks", []),
                "failed_tasks": experiment_result.get("failed_tasks", []),
                "execution_report_path": str(self.project.root / execution_report_rel_path),
                "task_events_path": str(self.project.root / task_events_rel_path),
                "validation_report_path": str(
                    self.project.root / f"writing/revisions/{round_dir.name}/repair_validation.json"
                ),
            }

        writing_skip_reason = self._scientific_repair_writing_skip_reason()
        if writing_skip_reason:
            self.project.write_json(
                f"writing/revisions/{round_dir.name}/repair_result.json",
                {
                    "planning": plan_result,
                    "experiment": experiment_result,
                    "validation": validation,
                    "writing": {
                        "skipped": True,
                        "reason": writing_skip_reason,
                    },
                    "compiled_pdf_path": None,
                    "task_events_path": str(self.project.root / task_events_rel_path),
                },
            )
            return {
                "performed": True,
                "plan_path": plan_result.get("plan_path"),
                "completed_tasks": experiment_result.get("completed_tasks", []),
                "failed_tasks": experiment_result.get("failed_tasks", []),
                "execution_report_path": str(self.project.root / execution_report_rel_path),
                "task_events_path": str(self.project.root / task_events_rel_path),
                "validation_report_path": str(
                    self.project.root / f"writing/revisions/{round_dir.name}/repair_validation.json"
                ),
                "writing_skipped": True,
                "writing_skip_reason": writing_skip_reason,
            }

        self.update_status(
            "running",
            f"scientific_repair_writing_round_{round_num}",
            f"Rewriting paper after remediation round {round_num}",
        )
        from ara.agents.writing import WritingAgent

        writer = WritingAgent(self.llm, self.project, self.cfg)
        writing_result = writer.run(force_regenerate=True)
        compiled_pdf_path = self._compile_paper(self.paper_dir)
        final_pdf_path = compiled_pdf_path or writing_result.get("pdf_path")

        self.project.write_json(
            f"writing/revisions/{round_dir.name}/repair_result.json",
            {
                "planning": plan_result,
                "experiment": experiment_result,
                "validation": validation,
                "writing": writing_result,
                "compiled_pdf_path": final_pdf_path,
                "task_events_path": str(self.project.root / task_events_rel_path),
            },
        )
        return {
            "performed": True,
            "plan_path": plan_result.get("plan_path"),
            "completed_tasks": experiment_result.get("completed_tasks", []),
            "failed_tasks": experiment_result.get("failed_tasks", []),
            "execution_report_path": str(self.project.root / execution_report_rel_path),
            "task_events_path": str(self.project.root / task_events_rel_path),
            "validation_report_path": str(
                self.project.root / f"writing/revisions/{round_dir.name}/repair_validation.json"
            ),
            "pdf_path": final_pdf_path,
        }

    def _scientific_repair_writing_skip_reason(self) -> str | None:
        """Explain why repair evidence should flow through the revision agent, not WritingAgent."""
        if self.scientific_repair_skip_writing:
            return "revision.scientific_repair_skip_writing is enabled"
        if not self.project.exists("idea/proposal.md"):
            return (
                "idea/proposal.md is absent; preserve the canonical manuscript and "
                "let the next RevisionAgent round incorporate the validated repair evidence"
            )
        return None

    def _build_remediation_proposal(self, review: dict[str, Any], action_plan: dict[str, Any]) -> str:
        original_proposal = ""
        if self.project.exists("idea/proposal.md"):
            original_proposal = self.project.read_text("idea/proposal.md")
        strategy = action_plan.get("score_uplift_strategy", {})
        plateau_mode = bool(strategy.get("plateau_mode"))
        blocker_lines = "\n".join(
            f"- {item}" for item in strategy.get("blocker_types", [])
        ) or "- none identified"
        priority_lines = "\n".join(
            f"- {item.get('title')}: {item.get('instruction')}"
            for item in strategy.get("priority_ladder", [])
        ) or "- Preserve a minimal credible repair plan."
        claim_policy_lines = "\n".join(
            f"- {item}" for item in strategy.get("claim_policy", [])
        ) or "- Keep claims proportional to the evidence."
        blueprint_lines = "\n".join(
            f"- {item}" for item in strategy.get("task_blueprint", [])
        ) or "- End with one aggregation task that turns the repair into tables or figures."

        return f"""# Research Proposal: Targeted Revision Remediation

## 1. Original Project Context
{original_proposal[:6000]}

## 2. Reviewer-Identified Scientific Gaps
{self._format_requests(action_plan.get('scientific_gap_requests', []))}

## 3. Revision Objective
Design only the minimal set of additional experiments, analyses, baselines, or data/model extensions needed to address the scientific blockers above. Prioritize high-leverage tasks that materially improve publishability. Do not restate completed work unless it is necessary for dependency tracking.
{"- The concrete target for this remediation loop is to reach a local self-review overall score of at least " + str(self.target_self_review_score) + "." if self.target_self_review_score else ""}

## 4. Constraints
- This is a remediation plan for an existing paper, not a fresh project.
- Prefer 1-3 tasks total unless the reviewer explicitly requires more.
- Hard task budget: do not exceed {self.scientific_repair_max_tasks or 3} tasks.
- Hard runtime budget: estimated total runtime must stay within {self.scientific_repair_max_runtime_minutes or 120} minutes.
- Highest allowed per-task compute level: {self.scientific_repair_max_compute}.
- {"Do not include training or full retraining tasks." if not self.scientific_repair_allow_training_tasks else "Training tasks are allowed only if truly unavoidable and still within budget."}
- Tasks must be executable locally in the existing ARA experiment framework.
- If a task uses execution.kind="external_command", every command must be an exact allowlisted command line that can be executed as argv in the configured repository; never write prose placeholders such as "documented scanner command".
- For scanner commands that return nonzero when findings are present, use success_returncodes as a JSON integer array such as [0, 1], not explanatory text.
- If the exact external command is uncertain, make the task a Python analysis over existing ARA artifacts instead of an external_command task.
- Reuse existing artifacts, datasets, and outputs whenever possible.
- Strongly prefer compact evaluation, recomputation, and baseline comparison over new training.
- Do not introduce model fine-tuning or new dataset collection unless it is clearly unavoidable.
- At least one task should produce quantitative evidence directly tied to the blocking review items.
- End with an analysis task that aggregates the remediation results into figures or tables usable by the paper.

## 4.5 Score-Uplift Strategy
Current mode: {"5-to-6 plateau repair" if plateau_mode else "general scientific repair"}
Detected blocker types:
{blocker_lines}

Priority ladder:
{priority_lines}

Claim discipline:
{claim_policy_lines}

Preferred task blueprint:
{blueprint_lines}

## 5. Current Review Summary
Scores: {json.dumps(review.get('scores', {}), indent=2)}
Blocking reason: {action_plan.get('publishability_summary', {}).get('blocking_reason', '')}
{"Target self-review summary: " + json.dumps(review.get('target_self_review', {}), indent=2) if review.get('target_self_review') else ""}

## 6. Planning Instructions
- If this looks like a 5-point paper stalled on evidence, do not spend the only repair slot on prose-only polishing.
- Prefer compact analyses that turn existing artifacts into stronger inferential evidence before proposing broad new sweeps.
- If the strongest new result is still weak or mixed, preserve it as descriptive and let the paper claim a narrower benchmark-conditional lesson.
- Avoid proposing multiple weak baselines. Choose one strong baseline or one high-yield scope extension that can materially change reviewer confidence.
"""

    # ------------------------------------------------------------------
    # Text revision
    # ------------------------------------------------------------------

    def _revise_paper_holistically(
        self,
        paper_dir: Path,
        review: dict[str, Any],
        action_plan: dict[str, Any],
        round_dir: Path,
    ) -> dict[str, Any]:
        """Use one workspace-aware Codex turn to apply a coherent paper revision."""
        before = self._snapshot_paper_state(paper_dir)
        relative_paper_dir = self.paper_rel_dir.as_posix()
        revision_brief = {
            "scores": review.get("scores", {}),
            "weaknesses": review.get("weaknesses", []),
            "required_changes": review.get("required_changes", []),
            "publishability_summary": review.get("publishability_summary", {}),
            "text_edit_requests": action_plan.get("text_edit_requests", []),
            "main_tex_requests": action_plan.get("main_tex_requests", []),
            "scientific_gaps_to_scope_or_disclose": action_plan.get("scientific_gap_requests", []),
        }
        revision_brief_text = json.dumps(
            revision_brief,
            ensure_ascii=False,
            separators=(",", ":"),
        )[:8000]
        prompt = f"""Revise the canonical academic manuscript in `{relative_paper_dir}` according to the structured review below.

{self.stage_skill_context()}

REVISION BRIEF:
{revision_brief_text}

Instructions:
- Read only `main.tex`, its included section files, and the specific evidence files already named in the revision brief; do not scan the project broadly.
- Edit the canonical `main.tex` and/or its included section `.tex` files directly in the workspace.
- Resolve the review requests coherently across title, abstract, claims, method, results, limitations, and conclusion.
- Preserve valid LaTeX, existing factual citations, and the manuscript's author information.
- Never invent experiments, data, numeric results, baselines, proofs, formal artifacts, or citations.
- Use concrete evidence only when it already exists in the project; otherwise narrow claims and state limitations.
- Write final-manuscript prose. Do not mention reviewers, revision rounds, earlier drafts, or these instructions.
- Do not edit pipeline code, experiment outputs, inventory files, or files outside `{relative_paper_dir}`.
- Do not run tests, compilation, Git commands, or broad searches; the caller will compile and validate after you finish editing.
- Finish by briefly listing the manuscript files you changed.
"""
        try:
            response = self.llm_chat(
                prompt,
                system=REVISION_SYSTEM_PROMPT,
                model_override=self.revision_model,
                reasoning_effort_override=self.revision_reasoning_effort,
                timeout_schedule_override=self.holistic_revision_timeout_schedule,
                sandbox_override="workspace-write",
                workdir_override=str(self.project.root),
            )
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            self.logger.warning("Skipping holistic paper revision after Codex failure: %s", str(exc)[:240])
            response = f"Revision failed: {exc}"

        self.project.write_text(
            f"writing/revisions/{round_dir.name}/holistic_revision_summary.txt",
            response,
        )
        after = self._snapshot_paper_state(paper_dir)
        before_sections = before.get("sections", {})
        after_sections = after.get("sections", {})
        changed_sections = sorted(
            str(self.paper_rel_dir / "sections" / name)
            for name in set(before_sections) | set(after_sections)
            if before_sections.get(name) != after_sections.get(name)
        )
        result = {
            "main_tex_changed": before.get("main_tex") != after.get("main_tex"),
            "changed_section_paths": changed_sections,
            "changed": bool(changed_sections or before.get("main_tex") != after.get("main_tex")),
        }
        self.project.write_json(
            f"writing/revisions/{round_dir.name}/holistic_revision_result.json",
            result,
        )
        return result

    def _revise_paper(self, paper_dir: Path, review: dict[str, Any], action_plan: dict[str, Any]) -> dict[str, str]:
        section_feedback = review.get("section_feedback", {})
        text_requests = action_plan.get("text_edit_requests", [])
        global_feedback = self._format_action_plan_for_prompt(action_plan)
        evidence_packet = self._assemble_experiment_evidence_packet()

        changes: dict[str, str] = {}
        sections_dir = paper_dir / "sections"
        for section_name in self._paper_section_names_from_review(review):
            section_file = sections_dir / f"{section_name}.tex"
            if not section_file.exists():
                continue

            direct_feedback = section_feedback.get(section_name, "")
            section_requests = [
                item
                for item in text_requests
                if section_name in item.get("targets", []) or "all_sections" in item.get("targets", [])
            ]
            if not direct_feedback and not section_requests:
                continue

            current_content = section_file.read_text(encoding="utf-8")
            prompt = f"""Revise the following LaTeX section based on reviewer feedback.

{self.stage_skill_context()}

CURRENT SECTION ({section_name}.tex):
{current_content}

SUPPORTING EXPERIMENT EVIDENCE:
{evidence_packet}

SECTION-SPECIFIC FEEDBACK:
{direct_feedback}

TEXT-EDIT ACTION ITEMS FOR THIS SECTION:
{self._format_requests(section_requests)}

GLOBAL ACTION PLAN:
{global_feedback}

---

INSTRUCTIONS:
- Only address issues that can be fixed through writing, clarification, scoping, or better positioning.
- Do not invent new experiments, new numeric results, new datasets, or new baselines.
- For mathematics manuscripts, you may expand omitted derivations, case checks, and proof
  explanations already implicit in the stated theorem and formal proof artifact; do not add
  unsupported new theorems or claims.
- You may incorporate concrete numbers, tables, or figure takeaways only if they appear in the supporting experiment evidence above.
- Tighten claims if the evidence is weaker than the prose suggests.
- Preserve existing citations when possible and keep LaTeX valid.
- You may restructure paragraphs or subsection text if needed.
- Write as clean final-manuscript prose. Do not refer to the revised paper, earlier draft, reviewers, editors, or changes made in this version.
- Do not introduce \\paragraph{{}} mini-headings unless they already exist in the section and are genuinely necessary.
- Output ONLY the revised LaTeX code, with no markdown fences or commentary."""

            try:
                revised = self._revision_chat(
                    prompt,
                    REVISION_SYSTEM_PROMPT,
                    output_rel_path=self._revision_scratch_rel_path(f"{section_name}.tex"),
                )
            except (RuntimeError, subprocess.TimeoutExpired) as exc:
                self.logger.warning(
                    "Skipping revision rewrite for %s after Codex failure: %s",
                    section_name,
                    str(exc)[:240],
                )
                continue
            revised = self._clean_latex(revised)
            if revised and len(revised) > 100:
                changes[section_name] = revised
        return changes

    def _paper_section_names_from_review(self, review: dict[str, Any] | None = None) -> list[str]:
        sections_dir = self.paper_dir / "sections"
        if sections_dir.is_dir():
            names = [path.stem for path in sorted(sections_dir.glob("*.tex"))]
            if names:
                preferred = [
                    "introduction",
                    "related_work",
                    "preliminaries",
                    "method",
                    "proof",
                    "experiments",
                    "sharpness",
                    "formalization",
                    "discussion",
                    "conclusion",
                ]
                order = {name: idx for idx, name in enumerate(preferred)}
                return sorted(names, key=lambda name: (order.get(name, len(order)), name))

        if review and isinstance(review.get("section_feedback"), dict):
            names = [str(name) for name in review["section_feedback"].keys() if str(name).strip()]
            if names:
                return names
        return ["introduction", "related_work", "method", "experiments", "discussion", "conclusion"]

    def _revise_main_tex(self, paper_dir: Path, action_plan: dict[str, Any], round_dir: Path) -> bool:
        scope_requests = action_plan.get("main_tex_requests", [])
        if not scope_requests:
            return False

        main_path = paper_dir / "main.tex"
        if not main_path.exists():
            return False

        main_tex = main_path.read_text(encoding="utf-8")
        evidence_packet = self._assemble_experiment_evidence_packet()
        prompt = f"""Revise the title and abstract in the following LaTeX main.tex to align claims with the available evidence.

{self.stage_skill_context()}

CURRENT main.tex:
{main_tex}

SUPPORTING EXPERIMENT EVIDENCE:
{evidence_packet}

SCOPE-ALIGNMENT REQUESTS:
{self._format_requests(scope_requests)}

---

INSTRUCTIONS:
- Only revise the title and abstract content.
- Keep the rest of the LaTeX document structure unchanged.
- Tighten or narrow claims when the evidence is limited.
- Do not invent new experiments, results, citations, or figures.
- You may cite concrete numerical findings only if they appear in the supporting experiment evidence above.
- Write as a final manuscript. Do not mention revisions, reviewer feedback, editors, or what changed in this version.
- Output ONLY the complete revised main.tex content."""

        try:
            revised = self._revision_chat(
                prompt,
                REVISION_SYSTEM_PROMPT,
                output_rel_path=self._revision_scratch_rel_path("main.tex"),
            )
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            self.logger.warning("Skipping main.tex revision after Codex failure: %s", str(exc)[:240])
            return False
        revised = self._clean_latex(revised)
        if not revised or "\\begin{abstract}" not in revised or "\\title{" not in revised:
            return False

        self.project.write_text(str(self.paper_rel_dir / "main.tex"), revised)
        self.project.write_text(f"writing/revisions/{round_dir.name}/main.tex", revised)
        return True

    # ------------------------------------------------------------------
    # Action planning
    # ------------------------------------------------------------------

    def _build_action_plan(self, review: dict[str, Any]) -> dict[str, Any]:
        change_requests = list(review.get("change_requests", []))
        if not change_requests:
            change_requests.extend(
                self._heuristic_change_request(request)
                for request in review.get("required_changes", [])
            )

        normalized_requests = [self._normalize_change_request(item) for item in change_requests]
        text_edit_requests = []
        scientific_gap_requests = []
        main_tex_requests = []
        for item in normalized_requests:
            category = item.get("category", "text_only")
            if category == "title_abstract_scope":
                main_tex_requests.append(item)
                text_edit_requests.append(item)
            elif self._can_handle_math_gap_as_text_revision(item):
                text_edit_requests.append(item)
            elif category in TEXT_EDIT_CATEGORIES and item.get("text_only", False):
                text_edit_requests.append(item)
            else:
                scientific_gap_requests.append(item)

        text_edit_requests = self._sort_requests(text_edit_requests)
        main_tex_requests = self._sort_requests(main_tex_requests)

        publishability = review.get("publishability_summary", {})
        if not isinstance(publishability, dict):
            publishability = {}
        score_uplift_strategy = self._build_score_uplift_strategy(review, scientific_gap_requests)
        scientific_gap_requests = self._sort_requests(
            scientific_gap_requests,
            preferred_categories=score_uplift_strategy.get("preferred_scientific_categories", []),
        )

        return {
            "text_edit_requests": text_edit_requests,
            "main_tex_requests": main_tex_requests,
            "scientific_gap_requests": scientific_gap_requests,
            "recommendations": review.get("recommendations", {}),
            "publishability_summary": {
                "text_ready": bool(publishability.get("text_ready", not text_edit_requests)),
                "scientific_ready": bool(
                    publishability.get("scientific_ready", len(scientific_gap_requests) == 0)
                ),
                "blocking_reason": publishability.get(
                    "blocking_reason",
                    "Scientific evidence gaps remain" if scientific_gap_requests else "No major scientific blocker detected",
                ),
            },
            "score_uplift_strategy": score_uplift_strategy,
        }

    def _can_handle_math_gap_as_text_revision(self, item: dict[str, Any]) -> bool:
        """Treat pure-math proof/artifact gaps as manuscript revision when no experiment repair is enabled."""
        if self.enable_scientific_repair:
            return False
        category = item.get("category", "")
        if category not in {"proof_gap", "theorem_scope", "formalization_artifact"}:
            return False
        available_sections = set(self._paper_section_names_from_review())
        math_targets = {"proof", "preliminaries", "formalization", "sharpness", "introduction", "related_work"}
        targets = {str(target) for target in item.get("targets", [])}
        return bool((targets & available_sections) or (available_sections & math_targets))

    @staticmethod
    def _recommendation_token(value: Any) -> str:
        token = re.sub(r"[^a-z0-9]+", "_", str(value or "").strip().lower()).strip("_")
        return RECOMMENDATION_DECISION_ALIASES.get(token, token)

    @classmethod
    def _coerce_recommendation_entry(
        cls,
        value: Any,
        *,
        allowed: tuple[str, ...],
        fallback: dict[str, str],
    ) -> dict[str, str]:
        raw = value if isinstance(value, dict) else {}
        candidate = (
            raw.get("decision")
            or raw.get("recommendation")
            or raw.get("label")
            if raw
            else value
        )
        decision = cls._recommendation_token(candidate)
        direct = decision in allowed
        if not direct:
            decision = fallback["decision"]

        confidence = str(raw.get("confidence", "") if raw else "").strip().lower()
        if confidence not in RECOMMENDATION_CONFIDENCE_LEVELS:
            confidence = fallback.get("confidence", "medium")

        rationale = str(raw.get("rationale", "") if raw else "").strip()
        if not rationale:
            rationale = fallback.get(
                "rationale",
                "Compatibility inference from legacy review fields.",
            )

        return {
            "decision": decision,
            "label": RECOMMENDATION_LABELS[decision],
            "confidence": confidence,
            "rationale": rationale,
            "source": (
                str(raw.get("source") or "reviewer_provided")
                if direct
                else fallback.get("source", "inferred_legacy")
            ),
        }

    @classmethod
    def _infer_recommendations(cls, review: dict[str, Any]) -> dict[str, dict[str, str]]:
        scores = review.get("scores", {}) if isinstance(review.get("scores"), dict) else {}

        def score(key: str, default: float = 5.0) -> float:
            try:
                return float(scores.get(key, default))
            except (TypeError, ValueError):
                return default

        overall = score("overall")
        soundness = score("soundness")
        publishability = (
            review.get("publishability_summary", {})
            if isinstance(review.get("publishability_summary"), dict)
            else {}
        )
        change_requests = (
            review.get("change_requests", [])
            if isinstance(review.get("change_requests"), list)
            else []
        )
        required_changes = (
            review.get("required_changes", [])
            if isinstance(review.get("required_changes"), list)
            else []
        )
        scientific_gaps = [
            item
            for item in change_requests
            if isinstance(item, dict) and item.get("text_only") is False
        ]
        scientific_ready_value = publishability.get("scientific_ready")
        scientific_ready = (
            scientific_ready_value
            if isinstance(scientific_ready_value, bool)
            else bool(overall >= 7 and soundness >= 7 and not scientific_gaps)
        )
        text_ready_value = publishability.get("text_ready")
        text_ready = (
            text_ready_value
            if isinstance(text_ready_value, bool)
            else not bool(required_changes)
        )

        if soundness <= 2 or overall <= 2:
            conference_seven = "strong_reject"
        elif soundness <= 4 or overall <= 3:
            conference_seven = "reject"
        elif not scientific_ready:
            conference_seven = "weak_reject" if overall >= 5 and soundness >= 5 else "reject"
        elif overall >= 9 and text_ready:
            conference_seven = "strong_accept"
        elif overall >= 8 and text_ready:
            conference_seven = "accept"
        elif overall >= 7:
            conference_seven = "weak_accept"
        elif overall >= 6:
            conference_seven = "borderline"
        else:
            conference_seven = "weak_reject"

        if soundness <= 3 or overall <= 2:
            journal = "reject"
        elif scientific_ready and text_ready:
            journal = "accept"
        elif scientific_ready:
            journal = "minor_revision"
        elif overall >= 6 and soundness >= 6:
            journal = "major_revision"
        elif overall >= 4 and soundness >= 5:
            journal = "reject_and_resubmit"
        else:
            journal = "reject"

        rationale = (
            "Compatibility inference from legacy numeric scores and readiness fields; "
            "the original review did not store this recommendation view."
        )
        fallback = {
            "confidence": "medium",
            "rationale": rationale,
            "source": "inferred_legacy",
        }
        return {
            "conference_seven_point": {"decision": conference_seven, **fallback},
            "journal_five_point": {"decision": journal, **fallback},
        }

    @classmethod
    def _normalize_recommendations(cls, review: dict[str, Any]) -> dict[str, Any]:
        inferred = cls._infer_recommendations(review)
        recommendations = (
            review.get("recommendations", {})
            if isinstance(review.get("recommendations"), dict)
            else {}
        )
        conference = recommendations.get("conference", {})
        if not isinstance(conference, dict):
            conference = {"seven_point": conference}

        raw_seven = conference.get("seven_point")
        if raw_seven is None and any(
            key in conference for key in ("decision", "recommendation", "label")
        ):
            raw_seven = conference
        if raw_seven is None:
            raw_seven = review.get("conference_recommendation")

        raw_journal = recommendations.get("journal")
        if raw_journal is None:
            raw_journal = review.get("journal_recommendation")

        return {
            "schema_version": RECOMMENDATION_SCHEMA_VERSION,
            "conference": {
                "seven_point": cls._coerce_recommendation_entry(
                    raw_seven,
                    allowed=CONFERENCE_SEVEN_POINT_DECISIONS,
                    fallback=inferred["conference_seven_point"],
                ),
            },
            "journal": cls._coerce_recommendation_entry(
                raw_journal,
                allowed=JOURNAL_FIVE_POINT_DECISIONS,
                fallback=inferred["journal_five_point"],
            ),
        }

    def _normalize_review(self, review: dict[str, Any]) -> dict[str, Any]:
        review.setdefault("scores", {})
        for key in ("clarity", "soundness", "significance", "novelty", "overall"):
            review["scores"].setdefault(key, 5)
        review.setdefault("strengths", [])
        review.setdefault("weaknesses", [])
        review.setdefault("required_changes", [])
        review.setdefault("change_requests", [])
        review.setdefault("section_feedback", {})
        for section_name in self._paper_section_names_from_review(review):
            review["section_feedback"].setdefault(section_name, "")
        if not isinstance(review.get("publishability_summary"), dict):
            review["publishability_summary"] = {}
        review["recommendations"] = self._normalize_recommendations(review)
        review_metadata = review.setdefault("review_metadata", {})
        if isinstance(review_metadata, dict):
            review_metadata.setdefault(
                "recommendation_schema_version",
                RECOMMENDATION_SCHEMA_VERSION,
            )
        return review

    @staticmethod
    def _dedupe_text_items(items: list[Any]) -> list[str]:
        deduped: list[str] = []
        seen: set[str] = set()
        for item in items:
            text = str(item or "").strip()
            if not text:
                continue
            key = re.sub(r"\s+", " ", text).strip().lower()
            if key in seen:
                continue
            seen.add(key)
            deduped.append(text)
        return deduped

    @classmethod
    def _merge_recommendation_entries(
        cls,
        first: dict[str, Any],
        second: dict[str, Any],
        *,
        allowed: tuple[str, ...],
    ) -> dict[str, str]:
        first_decision = cls._recommendation_token(first.get("decision"))
        second_decision = cls._recommendation_token(second.get("decision"))
        if first_decision not in allowed:
            first_decision = allowed[-1]
        if second_decision not in allowed:
            second_decision = allowed[-1]
        decision = max(
            (first_decision, second_decision),
            key=lambda item: allowed.index(item),
        )

        confidence_order = {value: index for index, value in enumerate(RECOMMENDATION_CONFIDENCE_LEVELS)}
        confidence = max(
            (
                str(first.get("confidence", "medium")).lower(),
                str(second.get("confidence", "medium")).lower(),
            ),
            key=lambda item: confidence_order.get(item, confidence_order["medium"]),
        )
        rationales = cls._dedupe_text_items(
            [first.get("rationale", ""), second.get("rationale", "")]
        )
        return {
            "decision": decision,
            "label": RECOMMENDATION_LABELS[decision],
            "confidence": confidence,
            "rationale": " | ".join(rationales),
            "source": "merged_conservative",
        }

    @classmethod
    def _merge_recommendations(
        cls,
        first: dict[str, Any],
        second: dict[str, Any],
    ) -> dict[str, Any]:
        first_conference = first.get("conference", {}) if isinstance(first, dict) else {}
        second_conference = second.get("conference", {}) if isinstance(second, dict) else {}
        return {
            "schema_version": RECOMMENDATION_SCHEMA_VERSION,
            "conference": {
                "seven_point": cls._merge_recommendation_entries(
                    first_conference.get("seven_point", {}),
                    second_conference.get("seven_point", {}),
                    allowed=CONFERENCE_SEVEN_POINT_DECISIONS,
                ),
            },
            "journal": cls._merge_recommendation_entries(
                first.get("journal", {}) if isinstance(first, dict) else {},
                second.get("journal", {}) if isinstance(second, dict) else {},
                allowed=JOURNAL_FIVE_POINT_DECISIONS,
            ),
        }

    def _merge_reviews_for_action_plan(
        self,
        primary_review: dict[str, Any],
        target_self_review: dict[str, Any] | None,
    ) -> dict[str, Any]:
        merged = json.loads(json.dumps(primary_review))
        if target_self_review is None:
            return merged

        merged["strengths"] = self._dedupe_text_items(
            list(primary_review.get("strengths", [])) + list(target_self_review.get("strengths", []))
        )
        merged["weaknesses"] = self._dedupe_text_items(
            list(primary_review.get("weaknesses", [])) + list(target_self_review.get("weaknesses", []))
        )
        merged["required_changes"] = self._dedupe_text_items(
            list(primary_review.get("required_changes", [])) + list(target_self_review.get("required_changes", []))
        )

        combined_requests = list(primary_review.get("change_requests", [])) + list(target_self_review.get("change_requests", []))
        normalized_requests = [self._normalize_change_request(item) for item in combined_requests]
        deduped_requests: list[dict[str, Any]] = []
        seen_requests: set[str] = set()
        for item in normalized_requests:
            key = re.sub(r"\s+", " ", item.get("request", "")).strip().lower()
            if key in seen_requests:
                continue
            seen_requests.add(key)
            deduped_requests.append(item)
        merged["change_requests"] = deduped_requests

        merged_feedback = {}
        section_names = sorted(
            set(self._paper_section_names_from_review(primary_review))
            | set(self._paper_section_names_from_review(target_self_review))
        )
        for section_name in section_names:
            merged_feedback[section_name] = "\n\n".join(
                self._dedupe_text_items(
                    [
                        primary_review.get("section_feedback", {}).get(section_name, ""),
                        target_self_review.get("section_feedback", {}).get(section_name, ""),
                    ]
                )
            )
        merged["section_feedback"] = merged_feedback

        primary_pub = primary_review.get("publishability_summary", {})
        target_pub = target_self_review.get("publishability_summary", {})
        blocking_reasons = self._dedupe_text_items([
            primary_pub.get("blocking_reason", ""),
            target_pub.get("blocking_reason", ""),
        ])
        merged["publishability_summary"] = {
            "text_ready": bool(primary_pub.get("text_ready", False) and target_pub.get("text_ready", False)),
            "scientific_ready": bool(primary_pub.get("scientific_ready", False) and target_pub.get("scientific_ready", False)),
            "blocking_reason": " | ".join(blocking_reasons),
        }
        merged["recommendations"] = self._merge_recommendations(
            primary_review.get("recommendations", {}),
            target_self_review.get("recommendations", {}),
        )
        merged["target_self_review"] = {
            "enabled": True,
            "target_score": self.target_self_review_score,
            "scores": target_self_review.get("scores", {}),
            "recommendations": target_self_review.get("recommendations", {}),
        }
        return merged

    @staticmethod
    def _can_auto_accept(review: dict[str, Any]) -> bool:
        ext = review.get("external_review", {})
        if not isinstance(ext, dict) or not ext:
            return True
        if ext.get("source") == "paperreview.ai":
            return bool(ext.get("has_numeric_score", False))
        return True

    def _recommendations_allow_auto_accept(self, review: dict[str, Any]) -> bool:
        return bool(self._recommendation_gate_details(review)["passed"])

    def _resolved_acceptance_venue_type(self, review: dict[str, Any]) -> str:
        venue_type = self.acceptance_venue_type
        if venue_type != "auto":
            return venue_type
        review_metadata = (
            review.get("review_metadata", {})
            if isinstance(review.get("review_metadata"), dict)
            else {}
        )
        reviewer_role = self._normalize_reviewer_role(
            review_metadata.get("reviewer_role") or self.reviewer_role_config
        )
        return "journal" if reviewer_role == MATH_REVIEWER_ROLE else "conference"

    def _recommendation_gate_details(self, review: dict[str, Any]) -> dict[str, Any]:
        recommendations = (
            review.get("recommendations", {})
            if isinstance(review.get("recommendations"), dict)
            else {}
        )
        conference = recommendations.get("conference", {})
        conference_seven = (
            conference.get("seven_point", {})
            if isinstance(conference, dict)
            else {}
        )
        journal = recommendations.get("journal", {})
        conference_decision = self._recommendation_token(
            conference_seven.get("decision") if isinstance(conference_seven, dict) else ""
        )
        journal_decision = self._recommendation_token(
            journal.get("decision") if isinstance(journal, dict) else ""
        )
        publishability = (
            review.get("publishability_summary", {})
            if isinstance(review.get("publishability_summary"), dict)
            else {}
        )
        venue_type = self._resolved_acceptance_venue_type(review)
        conference_passed = self._decision_meets_threshold(
            conference_decision,
            self.conference_minimum_decision,
            CONFERENCE_SEVEN_POINT_DECISIONS,
        )
        journal_passed = self._decision_meets_threshold(
            journal_decision,
            self.journal_minimum_decision,
            JOURNAL_FIVE_POINT_DECISIONS,
        )
        conference_required = venue_type in {"conference", "both"}
        journal_required = venue_type in {"journal", "both"}
        scientific_ready = publishability.get("scientific_ready") is not False
        passed = (
            scientific_ready
            and (conference_passed or not conference_required)
            and (journal_passed or not journal_required)
        )
        return {
            "passed": passed,
            "venue_type": venue_type,
            "scientific_ready": scientific_ready,
            "conference": {
                "decision": conference_decision or None,
                "minimum": self.conference_minimum_decision,
                "required": conference_required,
                "passed": conference_passed,
            },
            "journal": {
                "decision": journal_decision or None,
                "minimum": self.journal_minimum_decision,
                "required": journal_required,
                "passed": journal_passed,
            },
        }

    @staticmethod
    def _decision_meets_threshold(
        decision: str,
        minimum: str,
        ordered_decisions: tuple[str, ...],
    ) -> bool:
        """Return whether a recommendation is at least as favorable as the configured floor."""
        try:
            return ordered_decisions.index(decision) <= ordered_decisions.index(minimum)
        except ValueError:
            return False

    def _evaluate_quality_gate(
        self,
        review: dict[str, Any],
        *,
        score: float,
        threshold: float,
        review_source_eligible: bool,
    ) -> dict[str, Any]:
        recommendation_gate = self._recommendation_gate_details(review)
        score_passed = score >= threshold
        recommendations_required = self.require_positive_recommendation_for_accept
        recommendations_passed = (
            recommendation_gate["passed"] if recommendations_required else True
        )
        failed_checks: list[str] = []
        if not score_passed:
            failed_checks.append("overall_score_below_threshold")
        if recommendations_required:
            conference = recommendation_gate["conference"]
            journal = recommendation_gate["journal"]
            if conference["required"] and not conference["passed"]:
                failed_checks.append(
                    f"conference_decision_below_{conference['minimum']}"
                )
            if journal["required"] and not journal["passed"]:
                failed_checks.append(
                    f"journal_decision_below_{journal['minimum']}"
                )
            if not recommendation_gate["scientific_ready"]:
                failed_checks.append("scientific_not_ready")
        if not review_source_eligible:
            failed_checks.append("review_source_not_eligible")
        passed = score_passed and recommendations_passed and review_source_eligible
        return {
            "schema_version": "ara.llm_self_review_quality_gate.v1",
            "status": "passed" if passed else "revision_required",
            "passed": passed,
            "score": {
                "value": score,
                "minimum": threshold,
                "passed": score_passed,
            },
            "conference": recommendation_gate["conference"],
            "journal": recommendation_gate["journal"],
            "scientific_ready": recommendation_gate["scientific_ready"],
            "review_source_eligible": review_source_eligible,
            "recommendations_required": recommendations_required,
            "failed_checks": failed_checks,
            "max_revision_rounds": self.max_rounds,
        }

    def _recommendation_rank(self, review: dict[str, Any]) -> int:
        """Rank the configured venue decision so equal-score checkpoints are stable."""
        recommendations = (
            review.get("recommendations", {})
            if isinstance(review.get("recommendations"), dict)
            else {}
        )
        venue_type = self._resolved_acceptance_venue_type(review)
        conference = recommendations.get("conference", {})
        seven_point = conference.get("seven_point", {}) if isinstance(conference, dict) else {}
        conference_decision = self._recommendation_token(
            seven_point.get("decision") if isinstance(seven_point, dict) else ""
        )
        journal = recommendations.get("journal", {})
        journal_decision = self._recommendation_token(
            journal.get("decision") if isinstance(journal, dict) else ""
        )

        def rank(decision: str, decisions: tuple[str, ...]) -> int:
            ordered = tuple(reversed(decisions))
            try:
                return ordered.index(decision) + 1
            except ValueError:
                return 0

        conference_rank = rank(conference_decision, CONFERENCE_SEVEN_POINT_DECISIONS)
        journal_rank = rank(journal_decision, JOURNAL_FIVE_POINT_DECISIONS)
        if venue_type == "conference":
            return conference_rank
        if venue_type == "journal":
            return journal_rank
        return conference_rank * (len(JOURNAL_FIVE_POINT_DECISIONS) + 1) + journal_rank

    def _normalize_change_request(self, item: Any) -> dict[str, Any]:
        if isinstance(item, str):
            return self._heuristic_change_request(item)
        if not isinstance(item, dict):
            return self._heuristic_change_request(str(item))

        request = str(item.get("request", "")).strip() or "Unspecified change request"
        category = str(item.get("category", "")).strip() or self._classify_change_request(request)
        if category not in CHANGE_CATEGORIES:
            category = self._classify_change_request(request)

        priority = str(item.get("priority", "medium")).strip().lower()
        if priority not in {"high", "medium", "low"}:
            priority = "medium"

        targets = item.get("targets", [])
        if not isinstance(targets, list) or not targets:
            targets = self._infer_targets(request, category)

        text_only = item.get("text_only")
        if not isinstance(text_only, bool):
            text_only = category in TEXT_EDIT_CATEGORIES

        return {
            "request": request,
            "category": category,
            "priority": priority,
            "targets": targets,
            "rationale": str(item.get("rationale", "")).strip(),
            "text_only": text_only,
        }

    def _heuristic_change_request(self, request: str) -> dict[str, Any]:
        category = self._classify_change_request(request)
        return {
            "request": request,
            "category": category,
            "priority": "high" if category not in TEXT_EDIT_CATEGORIES else "medium",
            "targets": self._infer_targets(request, category),
            "rationale": "Derived heuristically from required_changes",
            "text_only": category in TEXT_EDIT_CATEGORIES,
        }

    @staticmethod
    def _classify_change_request(request: str) -> str:
        text = request.lower()
        if any(term in text for term in ["title", "abstract", "overclaim", "scope", "tone down", "temper"]):
            return "title_abstract_scope"
        if any(term in text for term in ["related work", "position", "prior work", "literature"]):
            return "related_work"
        if any(term in text for term in ["anonymous author", "author metadata", "conflict of interest", "funding statement", "declaration", "submission checklist"]):
            return "submission_compliance"
        if any(term in text for term in ["lean", "mathlib", "formalization", "formalisation", "artifact", "supplement", "commit", "toolchain"]):
            return "formalization_artifact"
        if any(term in text for term in ["theorem statement", "statement scope", "girth convention", "quantifier", "hypothesis", "assumption", "bound is tight", "tightness"]):
            return "theorem_scope"
        if any(term in text for term in ["proof gap", "missing proof", "incorrect proof", "unproven lemma", "counterexample", "hidden assumption", "case split"]):
            return "proof_gap"
        if any(term in text for term in ["proof detail", "proof exposition", "clarify the proof", "spell out", "inequality", "cycle-construction", "cycle construction"]):
            return "proof_exposition"
        if any(term in text for term in [
            "formal definition",
            "specification",
            "clarify method",
            "methodological detail",
            "reproducible description",
            "experimental protocol",
            "accounting",
            "dataset identities",
            "tie handling",
            "pipeline",
            "exact threshold-selection rule",
            "protocol",
        ]):
            return "method_clarification"
        if any(term in text for term in [
            "baseline",
            "ablation",
            "compare against",
            "comparison to",
            "conformal",
            "coverage-guaranteed",
            "coverage guaranteed",
            "stronger competing method",
            "bootstrap-smoothed",
            "cross-fit",
            "cross fit",
        ]):
            return "missing_baseline"
        if any(term in text for term in ["new model", "additional model", "additional domain", "additional dataset", "real-data", "real data", "benchmark"]):
            return "new_data_or_model"
        if any(term in text for term in ["figure", "diagram", "plot", "visualization"]):
            return "new_figure"
        if any(term in text for term in [
            "confidence interval",
            "significance",
            "statistical",
            "uncertainty",
            "error analysis",
            "breakdown",
            "decompose",
            "robustness",
            "sensitivity",
            "bootstrap",
            "repeated split",
            "repeated-split",
            "multi-seed",
            "seeds",
            "multiple testing",
            "holm",
            "approximation",
            "theory-to-protocol",
            "order-statistic",
            "beta law",
            "operating target",
            "coverage level",
        ]):
            return "new_analysis"
        if any(term in text for term in [
            "experiment",
            "seed",
            "evaluate",
            "evaluation",
            "run at least",
            "backbone",
            "multiple datasets",
            "multiple targets",
            "single operating point",
        ]):
            return "new_experiment"
        return "text_only"

    @staticmethod
    def _infer_targets(request: str, category: str) -> list[str]:
        text = request.lower()
        section_hits = []
        for section_name in [
            "introduction", "related_work", "preliminaries", "method",
            "proof", "experiments", "formalization", "sharpness",
            "discussion", "conclusion",
        ]:
            if section_name.replace("_", " ") in text:
                section_hits.append(section_name)
        if section_hits:
            return section_hits
        if category == "related_work":
            return ["related_work", "introduction"]
        if category == "method_clarification":
            return ["preliminaries", "method"]
        if category in {"proof_exposition", "proof_gap"}:
            return ["proof", "preliminaries", "discussion"]
        if category == "theorem_scope":
            return ["main_tex", "introduction", "preliminaries", "proof"]
        if category == "formalization_artifact":
            return ["formalization", "proof", "discussion"]
        if category == "submission_compliance":
            return ["main_tex", "formalization", "discussion"]
        if category in {"new_experiment", "new_analysis", "new_figure", "new_data_or_model", "missing_baseline"}:
            return ["experiments", "discussion"]
        if category == "title_abstract_scope":
            return ["main_tex", "introduction", "sharpness", "conclusion"]
        return ["all_sections"]

    @staticmethod
    def _format_requests(requests: list[dict[str, Any]]) -> str:
        if not requests:
            return "(none)"
        parts = []
        for idx, item in enumerate(requests, start=1):
            parts.append(
                f"{idx}. [{item.get('priority', 'medium')}] {item.get('category', 'text_only')}: {item.get('request', '')}"
            )
            rationale = item.get("rationale", "")
            if rationale:
                parts.append(f"   rationale: {rationale}")
        return "\n".join(parts)

    def _format_action_plan_for_prompt(self, action_plan: dict[str, Any]) -> str:
        return (
            "Text-edit requests:\n"
            f"{self._format_requests(action_plan.get('text_edit_requests', []))}\n\n"
            "Scientific gap requests:\n"
            f"{self._format_requests(action_plan.get('scientific_gap_requests', []))}\n\n"
            "Score-uplift strategy:\n"
            f"{json.dumps(action_plan.get('score_uplift_strategy', {}), indent=2)}\n\n"
            "Conference and journal recommendations:\n"
            f"{json.dumps(action_plan.get('recommendations', {}), indent=2)}\n\n"
            "Publishability summary:\n"
            f"{json.dumps(action_plan.get('publishability_summary', {}), indent=2)}"
        )

    @staticmethod
    def _sort_requests(
        requests: list[dict[str, Any]],
        preferred_categories: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        preferred_map = {category: idx for idx, category in enumerate(preferred_categories or [])}
        return sorted(
            requests,
            key=lambda item: (
                preferred_map.get(item.get("category", ""), len(preferred_map)),
                PRIORITY_ORDER.get(str(item.get("priority", "medium")).lower(), PRIORITY_ORDER["medium"]),
                item.get("category", ""),
                item.get("request", ""),
            ),
        )

    def _build_score_uplift_strategy(
        self,
        review: dict[str, Any],
        scientific_gap_requests: list[dict[str, Any]],
    ) -> dict[str, Any]:
        scores = review.get("scores", {})
        overall = float(scores.get("overall", 0) or 0)
        plateau_mode = bool(
            scientific_gap_requests
            and (
                overall <= SCORE_PLATEAU_THRESHOLD
                or (
                    self.target_self_review_score is not None
                    and overall < self.target_self_review_score
                    and self.target_self_review_score <= 6.0
                )
            )
        )

        blocker_types = self._infer_blocker_types(review, scientific_gap_requests)
        if plateau_mode and "overclaim" not in blocker_types:
            blocker_types.append("overclaim")
        blocker_types = sorted(
            blocker_types,
            key=lambda key: BLOCKER_TYPE_ORDER.get(key, len(BLOCKER_TYPE_ORDER)),
        )

        priority_ladder = []
        for entry in FIVE_TO_SIX_PRIORITY_LADDER:
            if entry["key"] in blocker_types or (plateau_mode and entry["key"] in {"inferential_incoherence", "overclaim"}):
                priority_ladder.append({
                    "blocker_type": entry["key"],
                    "title": entry["title"],
                    "instruction": entry["instruction"],
                })
        if not priority_ladder:
            priority_ladder.append({
                "blocker_type": "general",
                "title": "Minimal credible repair",
                "instruction": (
                    "Choose the smallest experiment or analysis set that resolves the blocking evidence gap, "
                    "then narrow the claims to match the repaired scope."
                ),
            })

        claim_policy = [
            "Do not turn borderline or post-hoc positive effects into headline claims.",
            "When a result survives only descriptively, label it descriptive and move the main claim to the stronger, narrower finding.",
            "Prefer benchmark-conditional practical guidance over broad deployment claims when scope remains limited.",
        ]
        if "missing_baseline" in blocker_types:
            claim_policy.append(
                "Separate fixed-score baselines from supervised or conformal-style baselines so readers can see which regime actually wins."
            )
        if "scope_external_validity" in blocker_types:
            claim_policy.append(
                "If only one compact scope extension fits the budget, make the paper explicitly conditional on that repaired benchmark rather than pretending breadth."
            )

        task_blueprint = [
            "Task 1: produce inferential evidence tied directly to the blocker, usually repeated-split robustness, approximation error, or uncertainty summaries.",
        ]
        if "missing_baseline" in blocker_types:
            task_blueprint.append(
                "Task 2: add one genuinely stronger baseline or operating-control method that can falsify the current recommendation."
            )
        elif "scope_external_validity" in blocker_types:
            task_blueprint.append(
                "Task 2: add one compact scope extension, such as extra operating targets, one extra model family, or a cleaner multi-dataset audit."
            )
        else:
            task_blueprint.append(
                "Task 2: if budget remains, add one compact scope extension or mitigation procedure rather than many small variants."
            )
        task_blueprint.append(
            "Task 3: aggregate the repaired evidence into one table/figure set and rewrite the claims to make confirmatory versus descriptive findings explicit."
        )

        preferred_scientific_categories = ["new_analysis", "missing_baseline", "new_experiment", "new_data_or_model", "new_figure"]
        if "scope_external_validity" in blocker_types:
            preferred_scientific_categories = ["new_analysis", "missing_baseline", "new_data_or_model", "new_experiment", "new_figure"]

        return {
            "plateau_mode": plateau_mode,
            "target_score": self.target_self_review_score,
            "current_overall": overall,
            "blocker_types": blocker_types,
            "priority_ladder": priority_ladder,
            "claim_policy": claim_policy,
            "task_blueprint": task_blueprint,
            "preferred_scientific_categories": preferred_scientific_categories,
        }

    def _infer_blocker_types(
        self,
        review: dict[str, Any],
        scientific_gap_requests: list[dict[str, Any]],
    ) -> list[str]:
        blocker_types: set[str] = set()
        text_chunks = [
            review.get("publishability_summary", {}).get("blocking_reason", ""),
            *review.get("weaknesses", []),
            *review.get("required_changes", []),
        ]
        text_chunks.extend(item.get("request", "") for item in scientific_gap_requests)
        text_chunks.extend(item.get("rationale", "") for item in scientific_gap_requests)
        combined_text = " \n ".join(str(chunk or "").lower() for chunk in text_chunks)

        for blocker_type, keywords in BLOCKER_KEYWORDS.items():
            if any(keyword in combined_text for keyword in keywords):
                blocker_types.add(blocker_type)

        category_map = {
            "new_analysis": "inferential_incoherence",
            "missing_baseline": "missing_baseline",
            "new_experiment": "scope_external_validity",
            "new_data_or_model": "scope_external_validity",
            "method_clarification": "implementation_ambiguity",
            "title_abstract_scope": "overclaim",
        }
        for item in review.get("change_requests", []):
            if not isinstance(item, dict):
                continue
            mapped = category_map.get(str(item.get("category", "")).strip())
            if mapped:
                blocker_types.add(mapped)
        for item in scientific_gap_requests:
            mapped = category_map.get(item.get("category", ""))
            if mapped:
                blocker_types.add(mapped)

        scores = review.get("scores", {})
        if float(scores.get("soundness", 0) or 0) <= 5:
            blocker_types.add("inferential_incoherence")
        if float(scores.get("significance", 0) or 0) <= 5:
            blocker_types.add("scope_external_validity")
        if float(scores.get("clarity", 0) or 0) >= 7 and scientific_gap_requests:
            blocker_types.add("implementation_ambiguity")

        return list(blocker_types)

    # ------------------------------------------------------------------
    # State helpers and utilities
    # ------------------------------------------------------------------

    def _compile_paper(self, paper_dir: Path) -> str | None:
        tex_path = paper_dir / "main.tex"
        if LaTeXCompiler.is_available():
            pdf_path = self.latex.compile_with_bibtex(str(tex_path), output_dir=str(paper_dir))
            if pdf_path:
                self.logger.info("Recompiled PDF: %s", pdf_path)
                return pdf_path
            self.logger.warning("PDF recompilation failed (non-fatal)")
        return None

    def _snapshot_paper_state(self, paper_dir: Path) -> dict[str, Any]:
        sections_dir = paper_dir / "sections"
        sections = {}
        if sections_dir.is_dir():
            for tex_file in sorted(sections_dir.glob("*.tex")):
                sections[tex_file.name] = tex_file.read_text(encoding="utf-8")
        main_tex = ""
        main_path = paper_dir / "main.tex"
        if main_path.exists():
            main_tex = main_path.read_text(encoding="utf-8")
        return {"main_tex": main_tex, "sections": sections}

    def _restore_paper_state(self, paper_dir: Path, snapshot: dict[str, Any]) -> None:
        main_path = paper_dir / "main.tex"
        if snapshot.get("main_tex"):
            main_path.write_text(snapshot["main_tex"], encoding="utf-8")
        sections_dir = paper_dir / "sections"
        sections_dir.mkdir(parents=True, exist_ok=True)
        for filename, content in snapshot.get("sections", {}).items():
            (sections_dir / filename).write_text(content, encoding="utf-8")

    def _assemble_review_packet(self, paper_dir: Path) -> str:
        parts = []
        main_path = paper_dir / "main.tex"
        main_text = ""
        if main_path.exists():
            main_text = main_path.read_text(encoding="utf-8")
            parts.append("--- main.tex ---\n" + main_text)
            for tex_file in self._referenced_tex_files(paper_dir, main_path):
                relative = tex_file.relative_to(paper_dir).as_posix()
                parts.append(
                    f"--- {relative} ---\n"
                    + tex_file.read_text(encoding="utf-8", errors="ignore")
                )
        for attachment_name in (
            "references.bib",
            "contribution_information.md",
            "reproducibility_statement.md",
            "literature_search_record.md",
            "supplement_manifest.md",
            "formal_artifact_review_packet.md",
            "formal_proof_support_manifest.json",
        ):
            attachment_path = paper_dir / attachment_name
            if attachment_path.is_file():
                attachment_text = attachment_path.read_text(encoding="utf-8")
                if attachment_name == "formal_proof_support_manifest.json":
                    attachment_text = self._summarize_formal_support_manifest_for_review(
                        attachment_text
                    )
                parts.append(f"--- {attachment_name} ---\n" + attachment_text[:30000])
        authoritative_manifest = self._latest_authoritative_validation_manifest()
        if authoritative_manifest is None and self.project.exists("exp/results_summary.json"):
            results = self.project.read_json("exp/results_summary.json")
            parts.append("--- exp/results_summary ---\n" + self._summarize_results_summary_for_review(results))
        evidence_packet = self._assemble_experiment_evidence_packet()
        if evidence_packet:
            parts.append("--- exp/evidence_packet ---\n" + evidence_packet)
        return "\n\n".join(parts) if parts else "(no paper files found)"

    def _latest_authoritative_validation_manifest(
        self,
    ) -> tuple[Path, dict[str, Any]] | None:
        """Return the newest manifest that explicitly declares itself authoritative.

        Historical runner summaries are useful provenance, but their timeout or
        blocked states can be stale after a separately audited recovery.  Only a
        manifest with the literal ``authoritative: true`` marker may supersede
        those status summaries in an LLM review packet.
        """

        exp_dir = self.project.exp_dir
        if not exp_dir.is_dir():
            return None
        candidates: list[tuple[Path, dict[str, Any]]] = []
        for path in exp_dir.rglob("authoritative_validation_manifest.json"):
            if not path.is_file():
                continue
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(payload, dict) and payload.get("authoritative") is True:
                candidates.append((path, payload))
        if not candidates:
            return None
        candidates.sort(
            key=lambda item: (
                str(item[1].get("created_at_utc", "")),
                item[0].stat().st_mtime_ns,
                item[0].as_posix(),
            ),
            reverse=True,
        )
        return candidates[0]

    def _summarize_authoritative_validation_for_review(
        self,
        path: Path,
        payload: dict[str, Any],
        max_chars: int = 12000,
    ) -> str:
        try:
            relative = path.relative_to(self.project.root).as_posix()
        except ValueError:
            relative = path.as_posix()
        summary = {
            "review_packet_status": (
                "AUTHORITATIVE: this manifest supersedes historical runner and "
                "exp/results_summary status fields for scientific readiness. "
                "Historical files remain on disk as provenance."
            ),
            "path": relative,
            "schema_version": payload.get("schema_version"),
            "authoritative": payload.get("authoritative"),
            "created_at_utc": payload.get("created_at_utc"),
            "task_status_reconciliation": payload.get(
                "task_status_reconciliation"
            ),
            "numeric_reconciliation": payload.get("numeric_reconciliation"),
            "outcome_blind_extension": payload.get("outcome_blind_extension"),
            "sensitivity_extensions": payload.get("sensitivity_extensions"),
            "source_artifacts": payload.get("source_artifacts"),
            "regeneration_command": payload.get("regeneration_command"),
        }
        return json.dumps(summary, ensure_ascii=False, indent=2)[:max_chars]

    @staticmethod
    def _referenced_tex_files(paper_dir: Path, main_path: Path) -> list[Path]:
        """Resolve the manuscript's transitive ``\\input``/``\\include`` graph.

        Review packets must expose proof appendices and generated tables, not
        only files under ``sections/``.  Resolution is confined to the paper
        directory, follows first-reference order, and suppresses cycles and
        duplicate inputs.
        """

        paper_root = paper_dir.resolve()
        main_resolved = main_path.resolve()
        visited: set[Path] = {main_resolved}
        ordered: list[Path] = []
        input_pattern = re.compile(r"\\(?:input|include)\s*\{([^}]+)\}")

        def without_comments(text: str) -> str:
            lines: list[str] = []
            for line in text.splitlines():
                match = re.search(r"(?<!\\)%", line)
                lines.append(line[: match.start()] if match else line)
            return "\n".join(lines)

        def safe_candidate(raw_reference: str, parent: Path) -> Path | None:
            reference = raw_reference.strip()
            if not reference or any(token in reference for token in ("\\", "#")):
                return None
            relative = Path(reference)
            if relative.suffix == "":
                relative = relative.with_suffix(".tex")
            if relative.suffix.lower() != ".tex":
                return None
            candidates = [paper_root / relative, parent / relative]
            for candidate in candidates:
                resolved = candidate.resolve()
                try:
                    resolved.relative_to(paper_root)
                except ValueError:
                    continue
                if resolved.is_file():
                    return resolved
            return None

        def visit(path: Path) -> None:
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                return
            for match in input_pattern.finditer(without_comments(text)):
                candidate = safe_candidate(match.group(1), path.parent)
                if candidate is None or candidate in visited:
                    continue
                visited.add(candidate)
                ordered.append(candidate)
                visit(candidate)

        visit(main_resolved)
        return ordered

    @staticmethod
    def _summarize_formal_support_manifest_for_review(raw_text: str) -> str:
        """Keep claim and verification boundaries without sending build inventories."""
        try:
            payload = json.loads(raw_text)
        except (TypeError, json.JSONDecodeError):
            return raw_text[:8000]
        if not isinstance(payload, dict):
            return raw_text[:8000]

        allowed_claims = []
        for claim in payload.get("allowed_claims", []):
            if not isinstance(claim, dict):
                continue
            allowed_claims.append(
                {
                    key: claim.get(key)
                    for key in (
                        "claim_id",
                        "claim",
                        "status",
                        "evidence_level",
                        "verification_status",
                        "limitations",
                    )
                    if key in claim
                }
            )
        build = payload.get("build", {})
        if not isinstance(build, dict):
            build = {}
        summary = {
            "schema_version": payload.get("schema_version"),
            "source": payload.get("source"),
            "verification_status": payload.get("verification_status"),
            "claim_evidence_status": payload.get("claim_evidence_status"),
            "problem_url": payload.get("problem_url"),
            "formal_support_public_url": payload.get("public_url"),
            "target_theorems": payload.get("target_theorems", []),
            "build": {
                "status": build.get("status"),
                "summary": build.get("summary"),
            },
            "allowed_claims": allowed_claims,
            "note": (
                "Build inventories and absolute diagnostic paths are omitted from the LLM "
                "review packet; the full manifest remains in the manuscript directory."
            ),
        }
        return json.dumps(summary, ensure_ascii=False, indent=2)

    def _summarize_results_summary_for_review(self, results: dict[str, Any], max_chars: int = 12000) -> str:
        tasks = results.get("tasks")
        if not isinstance(tasks, dict):
            return json.dumps(results, indent=2)[:max_chars]

        items = [(name, payload) for name, payload in tasks.items() if isinstance(payload, dict)]
        items.sort(key=lambda item: item[0])
        items.sort(key=lambda item: str(item[1].get("generated_at", "")), reverse=True)
        items.sort(key=lambda item: 0 if item[0].startswith("revrun_") else 1)

        lines: list[str] = []
        for task_name, payload in items:
            task_lines: list[str] = []
            for key in (
                "status",
                "summary",
                "conclusion_summary",
                "hypothesis_assessment",
                "best_main_view_model",
                "best_main_view_project_avg_macro_f1",
                "n_views",
                "n_prediction_rows",
                "n_metric_rows",
                "n_project_states",
                "n_earliest_actionable_rows",
                "n_latest_rows",
                "n_best_score_rows",
                "n_lopo_folds",
            ):
                if key in payload:
                    task_lines.append(f"{task_name}.{key}: {payload[key]}")

            label_counts = payload.get("label_counts")
            if isinstance(label_counts, dict):
                task_lines.append(
                    f"{task_name}.label_counts: {json.dumps(label_counts, ensure_ascii=False, sort_keys=True)}"
                )

            agreement_summary = payload.get("agreement_summary")
            if isinstance(agreement_summary, dict):
                agreement_rates = {
                    key: value.get("agreement_rate")
                    for key, value in agreement_summary.items()
                    if isinstance(value, dict) and value.get("agreement_rate") is not None
                }
                if agreement_rates:
                    task_lines.append(
                        f"{task_name}.agreement_rates: {json.dumps(agreement_rates, ensure_ascii=False, sort_keys=True)}"
                    )

            comparison_best = payload.get("comparison_artifact")
            if isinstance(comparison_best, dict):
                compact = {
                    key: comparison_best.get(key)
                    for key in (
                        "best_model",
                        "best_project_avg_macro_f1",
                        "score_threshold_project_avg_macro_f1",
                        "sequential_project_avg_macro_f1",
                        "ranking",
                    )
                    if comparison_best.get(key) is not None
                }
                if compact:
                    task_lines.append(
                        f"{task_name}.comparison_artifact: {json.dumps(compact, ensure_ascii=False, sort_keys=True)}"
                    )

            key_metrics = payload.get("key_metrics")
            if isinstance(key_metrics, dict):
                main_trace_best = (
                    key_metrics.get("comparison", {}).get("main_trace_best", {})
                    if isinstance(key_metrics.get("comparison"), dict)
                    else {}
                )
                if isinstance(main_trace_best, dict) and main_trace_best:
                    compact = {
                        key: main_trace_best.get(key)
                        for key in ("model", "project_avg_macro_f1", "row_macro_f1", "ranking")
                        if main_trace_best.get(key) is not None
                    }
                    if compact:
                        task_lines.append(
                            f"{task_name}.main_trace_best: {json.dumps(compact, ensure_ascii=False, sort_keys=True)}"
                        )

                utility = key_metrics.get("utility", {})
                if isinstance(utility, dict) and utility:
                    compact = {
                        key: utility.get(key)
                        for key in ("utility_metric_used", "best_model")
                        if utility.get(key) is not None
                    }
                    if compact:
                        task_lines.append(
                            f"{task_name}.utility: {json.dumps(compact, ensure_ascii=False, sort_keys=True)}"
                        )

                label_sensitivity = key_metrics.get("label_sensitivity", {})
                if isinstance(label_sensitivity, dict) and label_sensitivity:
                    compact = {
                        key: label_sensitivity.get(key)
                        for key in ("main_policy", "variant_count", "matches_main_count")
                        if label_sensitivity.get(key) is not None
                    }
                    if compact:
                        task_lines.append(
                            f"{task_name}.label_sensitivity: {json.dumps(compact, ensure_ascii=False, sort_keys=True)}"
                        )

            if task_lines:
                lines.extend(task_lines)

        context = "\n".join(lines) if lines else json.dumps(results, indent=2)
        return context[:max_chars]

    def _assemble_experiment_evidence_packet(self, max_chars: int = 12000) -> str:
        exp_dir = self.project.exp_dir
        if not exp_dir.exists():
            return "(no experiment evidence found)"

        authoritative_manifest = self._latest_authoritative_validation_manifest()
        task_dirs = [path for path in exp_dir.iterdir() if path.is_dir()]
        task_dirs.sort(
            key=lambda path: (
                (
                    0
                    if authoritative_manifest is not None
                    and path == authoritative_manifest[0].parent
                    else 2
                    if path.name.startswith("revrun_")
                    else 1
                ),
                -(path.stat().st_mtime_ns if path.exists() else 0),
                path.name,
            )
        )

        snippets: list[str] = []
        used = 0
        if authoritative_manifest is not None:
            manifest_path, manifest_payload = authoritative_manifest
            manifest_summary = self._summarize_authoritative_validation_for_review(
                manifest_path,
                manifest_payload,
                max_chars=max_chars,
            )
            snippets.append(
                "--- authoritative validation (supersedes historical statuses) ---\n"
                + manifest_summary
            )
            used += len(snippets[-1])
        for task_dir in task_dirs:
            include_results_json = not (
                authoritative_manifest is not None
                and task_dir.name.startswith("revrun_")
            )
            task_snippets = self._collect_task_evidence_snippets(
                task_dir,
                include_results_json=include_results_json,
            )
            if not task_snippets:
                continue
            block = "\n\n".join(task_snippets).strip()
            if not block:
                continue
            if used >= max_chars:
                break
            remaining = max_chars - used
            block = block[:remaining].rstrip()
            snippets.append(block)
            used += len(block)
            if used >= max_chars:
                break

        return "\n\n".join(snippets) if snippets else "(no experiment evidence found)"

    def _collect_task_evidence_snippets(
        self,
        task_dir: Path,
        *,
        include_results_json: bool = True,
    ) -> list[str]:
        snippets: list[str] = []
        results_path = task_dir / "results.json"
        if include_results_json and results_path.exists():
            snippet = self._summarize_results_json(results_path)
            if snippet:
                snippets.append(f"--- exp/{task_dir.name}/results.json ---\n{snippet}")

        artifact_patterns = (
            "claim_narrowing_summary.json",
            "artifact_index.json",
            "final_comparison_table.csv",
            "utility_cost_sweep_table.csv",
            "label_sensitivity_table.csv",
            "project_level_robustness_summary.csv",
            "publication_*.json",
            "publication_*.csv",
            "claims_summary.json",
            "paired_significance_summary.json",
            "deltas_vs_best_baseline.json",
            "main_results_table_display.csv",
            "main_results_table.csv",
            "main_result_table.csv",
            "main_result_table.tex",
            "main_result_table.txt",
            "summary_metrics.csv",
            "manuscript_transfer_summary.csv",
            "baseline_comparison_table.csv",
            "baseline_comparison.csv",
            "baseline_comparison_by_dataset.csv",
            "calibration_size_sensitivity.csv",
            "controlled_missingness_results.csv",
            "per_stratum_metrics.csv",
            "table_per_dataset_results.csv",
            "table_missingness_statistics.csv",
            "final_results_summary.csv",
            "final_results_summary.json",
            "summary_table.csv",
            "quality_band_summary.csv",
            "paired_delta_summary.csv",
            "ranking_stability_summary.csv",
            "seed_variability_summary.json",
            "selective_risk_summary.csv",
            "claim_summary.csv",
            "claim_summary_table.csv",
            "claim_summary.txt",
            "error_taxonomy_table.csv",
            "failure_report.json",
            "audit_log.csv",
            "method_summary.csv",
            "headline_metrics.csv",
        )
        seen: set[Path] = set()
        for pattern in artifact_patterns:
            for artifact_path in sorted(task_dir.glob(pattern)):
                if artifact_path in seen:
                    continue
                seen.add(artifact_path)
                snippet = self._summarize_artifact_file(artifact_path)
                if snippet:
                    rel = artifact_path.relative_to(self.project.root)
                    snippets.append(f"--- {rel} ---\n{snippet}")
                if len(snippets) >= 4:
                    return snippets
        return snippets

    def _summarize_results_json(self, path: Path) -> str:
        try:
            payload = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            return path.read_text(encoding="utf-8", errors="ignore")[:1600]

        if isinstance(payload, list):
            summary_items: list[Any] = []
            for item in payload[:3]:
                if isinstance(item, dict):
                    summary_items.append(dict(list(item.items())[:12]))
                else:
                    summary_items.append(item)
            return json.dumps(summary_items, ensure_ascii=False, indent=2)[:2200]
        if not isinstance(payload, dict):
            return json.dumps(payload, ensure_ascii=False, indent=2)[:2200]

        prioritized_keys = (
            "status",
            "headline_metrics",
            "summary_metrics",
            "claims_summary",
            "claims",
            "condition_summary",
            "paired_delta_summary",
            "ranking_stability_summary",
            "research_seed",
            "research_seeds",
            "summary",
            "success_criteria",
        )
        summary: dict[str, Any] = {}
        for key in prioritized_keys:
            if key not in payload:
                continue
            value = payload[key]
            if isinstance(value, list):
                summary[key] = value[:3]
            elif isinstance(value, dict):
                summary[key] = dict(list(value.items())[:12])
            else:
                summary[key] = value
        if not summary:
            summary = {
                key: payload[key]
                for key in list(payload.keys())[:8]
                if key not in {"inputs", "artifacts", "output_files", "outputs", "schema", "artifact_paths"}
            }
        return json.dumps(summary, ensure_ascii=False, indent=2)[:2200]

    def _summarize_artifact_file(self, path: Path) -> str:
        suffix = path.suffix.lower()
        text = path.read_text(encoding="utf-8", errors="ignore")
        if suffix == ".csv":
            return "\n".join(text.splitlines()[:12])[:1800]
        if suffix == ".json":
            try:
                payload = json.loads(text)
            except Exception:
                return text[:1800]
            if isinstance(payload, list):
                payload = payload[:3]
            elif isinstance(payload, dict):
                payload = dict(list(payload.items())[:16])
            return json.dumps(payload, ensure_ascii=False, indent=2)[:1800]
        return text[:1800]

    @staticmethod
    def _parse_review_json(response: str) -> dict[str, Any]:
        text = response.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            lines = [line for line in lines if not line.strip().startswith("```")]
            text = "\n".join(lines)
        def _escape_invalid_json_backslashes(payload: str) -> str:
            return re.sub(r'(?<!\\)\\(?!["\\/bfnrtu])', r"\\\\", payload)

        def _is_review_object(payload: Any) -> bool:
            return (
                isinstance(payload, dict)
                and isinstance(payload.get("scores"), dict)
                and any(
                    key in payload
                    for key in (
                        "strengths",
                        "weaknesses",
                        "required_changes",
                        "change_requests",
                        "publishability_summary",
                    )
                )
            )

        def _decode_exact(payload: str) -> dict[str, Any] | None:
            for candidate in (payload, _escape_invalid_json_backslashes(payload)):
                try:
                    parsed = json.loads(candidate)
                except json.JSONDecodeError:
                    continue
                if isinstance(parsed, dict):
                    return parsed
            return None

        exact = _decode_exact(text)
        if exact is not None and _is_review_object(exact):
            return exact
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            decoder = json.JSONDecoder()
            fallback: dict[str, Any] | None = exact
            for match in re.finditer(r"\{", text):
                fragment = text[match.start():]
                for candidate in (fragment, _escape_invalid_json_backslashes(fragment)):
                    try:
                        parsed, _end = decoder.raw_decode(candidate)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(parsed, dict):
                        continue
                    if _is_review_object(parsed):
                        return parsed
                    if fallback is None:
                        fallback = parsed
            if fallback is not None:
                return fallback
            logger.warning("Failed to parse review JSON, using defaults")
            return {
                "scores": {
                    "clarity": 5, "soundness": 5, "significance": 5,
                    "novelty": 5, "overall": 5,
                },
                "strengths": [],
                "weaknesses": ["Could not parse detailed review"],
                "section_feedback": {},
                "required_changes": ["Review parsing failed — manual review needed"],
                "change_requests": [],
                "publishability_summary": {
                    "text_ready": False,
                    "scientific_ready": False,
                    "blocking_reason": "Review parsing failed",
                },
            }

    @staticmethod
    def _clean_latex(text: str) -> str:
        text = text.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            lines = [line for line in lines if not line.strip().startswith("```")]
            text = "\n".join(lines)
        return text.strip()
