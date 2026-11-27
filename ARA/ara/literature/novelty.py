"""Deterministic novelty gate helpers for early idea screening."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from ara.literature.memory import load_literature_memory
from ara.literature.prior_art import (
    PaperMetadata,
    build_prior_art_entries,
    load_paper_metadata,
    local_paper_fixtures,
    stable_id,
    tokenize,
    topic_terms,
)


@dataclass(frozen=True)
class NoveltyAssessment:
    decision: str
    reasons: list[str]
    study_plan_ready: bool = False
    scores: dict[str, object] = field(default_factory=dict)
    matched_prior_art: list[dict[str, object]] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)
    idea_id: str = ""
    topic: str = ""

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": "ara.novelty_assessment.v1",
            "idea_id": self.idea_id,
            "topic": self.topic,
            "decision": self.decision,
            "study_plan_ready": self.study_plan_ready,
            "scores": dict(self.scores),
            "matched_prior_art": list(self.matched_prior_art),
            "reasons": list(self.reasons),
            "recommendations": list(self.recommendations),
        }


NOVELTY_MARKERS = {
    "novel",
    "new",
    "different",
    "differentiator",
    "gap",
    "extend",
    "extension",
    "contrast",
    "unlike",
    "contribution",
    "adds",
}
VALIDATION_MARKERS = {
    "ablation",
    "artifact",
    "baseline",
    "benchmark",
    "compare",
    "dataset",
    "evaluate",
    "experiment",
    "falsifiable",
    "measure",
    "metric",
    "prove",
    "replay",
    "reproduce",
    "rerun",
    "validate",
}
PRIOR_ART_MARKERS = {
    "baseline",
    "compared",
    "existing",
    "literature",
    "prior",
    "related",
    "survey",
}
DUPLICATE_MARKERS = (
    "no novelty",
    "without novelty",
    "same as prior",
    "copy the prior",
    "replicate exactly",
    "repeat the existing",
    "just reproduce",
)


def extract_idea_topic(idea_text: str) -> str:
    for line in idea_text.splitlines():
        clean = line.strip()
        if clean.startswith("#"):
            title = clean.lstrip("#").strip()
            if title:
                return title
        if clean.lower().startswith("topic:"):
            topic = clean.split(":", 1)[1].strip()
            if topic:
                return topic
    for line in idea_text.splitlines():
        clean = line.strip()
        if clean:
            return re.sub(r"[*_`]", "", clean)[:120]
    return ""


def _load_assessment_papers(
    idea_text: str,
    *,
    topic: str | None = None,
    metadata_path: str | Path | None = None,
    memory_path: str | Path | None = None,
    papers: tuple[PaperMetadata, ...] | None = None,
) -> tuple[str, tuple[PaperMetadata, ...]]:
    idea_topic = topic or extract_idea_topic(idea_text) or "Untitled idea"
    memory_papers = load_literature_memory(memory_path).relevant_papers(idea_topic) if memory_path else ()
    if papers is not None:
        return idea_topic, _dedupe_papers(tuple(papers) + tuple(memory_papers))
    if metadata_path:
        imported = load_paper_metadata(metadata_path)
        if imported:
            return idea_topic, _dedupe_papers(tuple(imported) + tuple(memory_papers))
    return idea_topic, _dedupe_papers(tuple(local_paper_fixtures(idea_topic)) + tuple(memory_papers))


def assess_idea_text(
    idea_text: str,
    *,
    topic: str | None = None,
    metadata_path: str | Path | None = None,
    memory_path: str | Path | None = None,
    papers: tuple[PaperMetadata, ...] | None = None,
) -> NoveltyAssessment:
    """Return a conservative local novelty assessment.

    This is not a semantic literature review. It is an offline gate that blocks
    duplicate or under-specified ideas before they become study-plan ready.
    """
    text = idea_text.strip()
    idea_topic, assessment_papers = _load_assessment_papers(
        text, topic=topic, metadata_path=metadata_path, memory_path=memory_path, papers=papers
    )
    idea_id = stable_id("idea", text or idea_topic)
    if len(text) < 80:
        return NoveltyAssessment(
            "revise",
            ["Idea is too short to assess against prior art."],
            study_plan_ready=False,
            scores={"specificity": 0.0, "novelty_signal": 0.0, "validation_signal": 0.0, "prior_art_signal": 0.0},
            recommendations=["Add the claim, prior-art contrast, baseline, and validation path."],
            idea_id=idea_id,
            topic=idea_topic,
        )

    lowered = text.lower()
    tokens = set(tokenize(text))
    has_novelty = bool(tokens & NOVELTY_MARKERS) or any(marker in lowered for marker in NOVELTY_MARKERS)
    has_validation = bool(tokens & VALIDATION_MARKERS) or any(marker in lowered for marker in VALIDATION_MARKERS)
    has_prior_art = bool(tokens & PRIOR_ART_MARKERS) or any(marker in lowered for marker in PRIOR_ART_MARKERS)
    duplicate_signal = any(marker in lowered for marker in DUPLICATE_MARKERS)
    specificity = min(1.0, round(len(tokens) / 45, 2))

    entries = build_prior_art_entries(idea_topic, assessment_papers)
    matched: list[dict[str, object]] = []
    max_overlap = 0
    for entry in entries[:5]:
        prior_text = " ".join([entry.title, entry.summary, " ".join(entry.key_claims), " ".join(entry.methods)])
        overlap = sorted(tokens & set(tokenize(prior_text)))
        max_overlap = max(max_overlap, len(overlap))
        matched.append(
            {
                "paper_id": entry.paper_id,
                "title": entry.title,
                "relation": entry.relation,
                "overlap_terms": overlap[:12],
                "methods": list(entry.methods),
                "limitations": list(entry.limitations),
                "open_questions": list(entry.open_questions),
            }
        )

    reasons: list[str] = []
    recommendations: list[str] = []
    if duplicate_signal:
        reasons.append("Idea contains duplicate-work language such as exact replication or no novelty.")
    if not has_novelty:
        reasons.append("Idea does not state a clear novelty angle or prior-art gap.")
        recommendations.append("State the differentiator in one falsifiable sentence.")
    if not has_validation:
        reasons.append("Idea does not include a verifiable evaluation, reproduction, proof, or benchmark path.")
        recommendations.append("Name the baseline, metric, executable artifact, and pass/fail criterion.")
    if not has_prior_art:
        reasons.append("Idea does not explicitly contrast against prior art or a baseline.")
        recommendations.append("Tie the claim to at least one prior-art entry and explain the gap.")
    if specificity < 0.45:
        reasons.append("Idea is still underspecified for study planning.")
        recommendations.append("Add scope boundaries, required inputs, and expected evidence.")

    if duplicate_signal or (not has_novelty and not has_validation):
        decision = "reject"
    elif reasons:
        decision = "revise"
    else:
        decision = "accept"
        reasons.append("Idea states novelty, prior-art contrast, and a verifiable validation path.")
        recommendations.append("Proceed to a study plan with explicit baseline and artifact outputs.")

    scores = {
        "specificity": specificity,
        "novelty_signal": 1.0 if has_novelty else 0.0,
        "validation_signal": 1.0 if has_validation else 0.0,
        "prior_art_signal": 1.0 if has_prior_art else 0.0,
        "max_prior_art_overlap_terms": max_overlap,
        "topic_terms": list(topic_terms(idea_topic)),
    }
    return NoveltyAssessment(
        decision=decision,
        reasons=reasons,
        study_plan_ready=decision == "accept",
        scores=scores,
        matched_prior_art=matched,
        recommendations=recommendations,
        idea_id=idea_id,
        topic=idea_topic,
    )


def write_novelty_assessment(assessment: NoveltyAssessment, output_path: str | Path) -> None:
    path = Path(output_path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(assessment.to_dict(), indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _dedupe_papers(papers: tuple[PaperMetadata, ...]) -> tuple[PaperMetadata, ...]:
    by_id: dict[str, PaperMetadata] = {}
    for paper in papers:
        by_id.setdefault(paper.paper_id, paper)
    return tuple(sorted(by_id.values(), key=lambda paper: (paper.title.lower(), paper.paper_id)))
