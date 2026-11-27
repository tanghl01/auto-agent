#!/usr/bin/env python3
"""Run three independent ARA LLM math self-reviews of the Erdős 866 paper.

This helper calls only ``RevisionAgent._get_llm_review``.  It does not invoke
the revision loop and therefore cannot rewrite the manuscript.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import statistics
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml


ARA_ROOT = Path(__file__).resolve().parents[1]
if str(ARA_ROOT) not in sys.path:
    sys.path.insert(0, str(ARA_ROOT))

from ara.agents.revision import (
    CONFERENCE_SEVEN_POINT_DECISIONS,
    JOURNAL_FIVE_POINT_DECISIONS,
    RevisionAgent,
)
from ara.llm import LLMClient
from ara.shared_fs import ProjectFS


PROJECT_NAME = "erdos-866-new-bounds-20260718"
PROJECT_ROOT = ARA_ROOT / "projects" / PROJECT_NAME
SOURCE_PAPER_DIR = PROJECT_ROOT / "writing" / "math_manuscript" / "manuscript_build"
REVIEW_PAPER_DIR = PROJECT_ROOT / "writing" / "paper"
FORMAL_ARCHIVE = (
    PROJECT_ROOT
    / "writing"
    / "math_manuscript"
    / "formal_manuscripts"
    / "erdos866_lean_support.v1.zip"
)
EXPECTED_FORMAL_ARCHIVE_SHA256 = (
    "4113996a47b50905171fc0e48c60011b8fd502b8006d446596e29afe21e8338c"
)
REVIEW_BATCH = os.environ.get(
    "ARA_REVIEW_BATCH",
    "llm_self_review_triple_gpt56_20260718",
)
if not re.fullmatch(r"[A-Za-z0-9_.-]+", REVIEW_BATCH):
    raise ValueError(f"invalid ARA_REVIEW_BATCH: {REVIEW_BATCH!r}")
REVIEW_DIR = (
    PROJECT_ROOT
    / "writing"
    / "math_manuscript"
    / "reviews"
    / REVIEW_BATCH
)
SCORE_KEYS = ("clarity", "soundness", "significance", "novelty", "overall")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_cfg() -> dict[str, Any]:
    cfg = yaml.safe_load((ARA_ROOT / "config.yaml").read_text(encoding="utf-8"))
    if not isinstance(cfg, dict):
        raise ValueError("config.yaml did not parse to a dictionary")

    cfg.setdefault("output", {})["projects_dir"] = str(ARA_ROOT / "projects")
    cfg["research_domain"] = "math"
    cfg.setdefault("project_skills", {})["enabled"] = False

    llm_cfg = cfg.setdefault("llm", {})
    llm_cfg["backend"] = "codex-cli"
    codex_cfg = llm_cfg.setdefault("codex_cli", {})
    codex_cfg["model"] = "gpt-5.6-sol"
    codex_cfg["timeout_retry_model"] = "gpt-5.6-sol"
    codex_cfg["workdir"] = str(ARA_ROOT)
    codex_cfg["sandbox"] = "read-only"
    codex_cfg["timeout"] = 600
    codex_cfg["timeout_schedule_seconds"] = [600, 600]
    codex_cfg["timeout_retries"] = 1
    codex_cfg["transient_error_retries"] = 1

    rev_cfg = cfg.setdefault("revision", {})
    rev_cfg["reviewer_role"] = "math"
    rev_cfg["use_external_review"] = False
    rev_cfg["enable_scientific_repair"] = False
    rev_cfg["review_model"] = "gpt-5.6-sol"
    rev_cfg["review_reasoning_effort_override"] = "high"
    rev_cfg["timeout_schedule_override"] = [600, 600]
    return cfg


def prepare_frozen_review_input() -> str:
    if not (SOURCE_PAPER_DIR / "main.tex").is_file():
        raise FileNotFoundError(SOURCE_PAPER_DIR / "main.tex")
    if not (SOURCE_PAPER_DIR / "main.pdf").is_file():
        raise FileNotFoundError(SOURCE_PAPER_DIR / "main.pdf")
    if not FORMAL_ARCHIVE.is_file():
        raise FileNotFoundError(FORMAL_ARCHIVE)
    formal_archive_hash = sha256(FORMAL_ARCHIVE)
    if formal_archive_hash != EXPECTED_FORMAL_ARCHIVE_SHA256:
        raise ValueError(
            "formal archive digest mismatch: "
            f"expected {EXPECTED_FORMAL_ARCHIVE_SHA256}, got {formal_archive_hash}"
        )

    REVIEW_PAPER_DIR.mkdir(parents=True, exist_ok=True)
    for name in (
        "main.tex",
        "main.pdf",
        "math_commands.tex",
        "references.bib",
        "formal_proof_support_manifest.json",
        "reproducibility_statement.md",
        "contribution_information.md",
        "formal_artifact_review_packet.md",
    ):
        source = SOURCE_PAPER_DIR / name
        if source.is_file():
            shutil.copy2(source, REVIEW_PAPER_DIR / name)
    shutil.copy2(FORMAL_ARCHIVE, REVIEW_PAPER_DIR / FORMAL_ARCHIVE.name)
    review_sections = REVIEW_PAPER_DIR / "sections"
    if review_sections.exists():
        shutil.rmtree(review_sections)
    shutil.copytree(
        SOURCE_PAPER_DIR / "sections",
        review_sections,
    )
    return sha256(REVIEW_PAPER_DIR / "main.pdf")


def validate_review(review: dict[str, Any]) -> None:
    scores = review.get("scores")
    if not isinstance(scores, dict):
        raise ValueError("review has no scores object")
    for key in SCORE_KEYS:
        value = scores.get(key)
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise ValueError(f"review score {key!r} is not numeric: {value!r}")
        if not 1 <= float(value) <= 10:
            raise ValueError(f"review score {key!r} is outside 1--10: {value!r}")
    recommendations = review.get("recommendations")
    if not isinstance(recommendations, dict):
        raise ValueError("review has no normalized recommendations object")
    conference = recommendations.get("conference")
    if not isinstance(conference, dict):
        raise ValueError("review has no normalized conference recommendations")
    decisions = {
        "conference.seven_point": (
            conference.get("seven_point"),
            CONFERENCE_SEVEN_POINT_DECISIONS,
        ),
        "journal": (
            recommendations.get("journal"),
            JOURNAL_FIVE_POINT_DECISIONS,
        ),
    }
    for name, (entry, allowed) in decisions.items():
        if not isinstance(entry, dict) or entry.get("decision") not in allowed:
            raise ValueError(f"review recommendation {name!r} is invalid: {entry!r}")


def recommendation_decision(review: dict[str, Any], view: str) -> str:
    recommendations = review.get("recommendations", {})
    conference = recommendations.get("conference", {})
    if view == "conference_seven_point":
        entry = conference.get("seven_point", {})
    elif view == "journal_five_point":
        entry = recommendations.get("journal", {})
    else:
        raise ValueError(f"unknown recommendation view: {view}")
    return str(entry.get("decision", "unknown"))


def aggregate_recommendation_view(reviews: list[dict[str, Any]], view: str) -> dict[str, Any]:
    values = [recommendation_decision(review, view) for review in reviews]
    counts = Counter(values)
    highest_count = max(counts.values())
    majority_candidates = sorted(
        decision for decision, count in counts.items() if count == highest_count
    )
    return {
        "values": values,
        "counts": dict(sorted(counts.items())),
        "unanimous": len(counts) == 1,
        "consensus": values[0] if len(counts) == 1 else None,
        "majority": majority_candidates[0] if len(majority_candidates) == 1 else None,
    }


def markdown_summary(run_number: int, review: dict[str, Any]) -> str:
    scores = review.get("scores", {})
    publishability = review.get("publishability_summary", {})
    lines = [
        f"# ARA LLM Independent Math Self-Review {run_number}",
        "",
        f"- Overall: {scores.get('overall', 'n/a')}",
        f"- Clarity: {scores.get('clarity', 'n/a')}",
        f"- Soundness: {scores.get('soundness', 'n/a')}",
        f"- Significance: {scores.get('significance', 'n/a')}",
        f"- Novelty: {scores.get('novelty', 'n/a')}",
        f"- Conference recommendation (7-point): {recommendation_decision(review, 'conference_seven_point')}",
        f"- Journal recommendation (5-point): {recommendation_decision(review, 'journal_five_point')}",
        f"- Text ready: {publishability.get('text_ready', 'n/a')}",
        f"- Scientific ready: {publishability.get('scientific_ready', 'n/a')}",
        f"- Blocking reason: {publishability.get('blocking_reason', '')}",
        "",
        "## Required changes",
    ]
    lines.extend(f"- {item}" for item in review.get("required_changes", []) or [])
    lines.extend(["", "## Strengths"])
    lines.extend(f"- {item}" for item in review.get("strengths", []) or [])
    lines.extend(["", "## Weaknesses"])
    lines.extend(f"- {item}" for item in review.get("weaknesses", []) or [])
    return "\n".join(lines).strip() + "\n"


def aggregate_reviews(reviews: list[dict[str, Any]], paper_hash: str, cfg: dict[str, Any]) -> dict[str, Any]:
    score_summary: dict[str, Any] = {}
    for key in SCORE_KEYS:
        values = [float(review["scores"][key]) for review in reviews]
        score_summary[key] = {
            "values": values,
            "mean": round(statistics.fmean(values), 3),
            "median": round(statistics.median(values), 3),
            "population_stdev": round(statistics.pstdev(values), 3),
            "min": min(values),
            "max": max(values),
        }

    publishability = [review.get("publishability_summary", {}) for review in reviews]
    return {
        "schema_version": "ara.llm_math_self_review_triple.v1",
        "generated_at": now_iso(),
        "project": PROJECT_NAME,
        "review_batch": REVIEW_BATCH,
        "paper_dir": str(REVIEW_PAPER_DIR.relative_to(ARA_ROOT)),
        "paper_pdf_sha256_before_and_after": paper_hash,
        "formal_archive": {
            "path": str((REVIEW_PAPER_DIR / FORMAL_ARCHIVE.name).relative_to(ARA_ROOT)),
            "sha256": sha256(REVIEW_PAPER_DIR / FORMAL_ARCHIVE.name),
        },
        "review_count": len(reviews),
        "independence_protocol": {
            "fresh_ephemeral_codex_session_per_review": True,
            "same_frozen_manuscript": True,
            "same_math_reviewer_prompt_and_scale": True,
            "sequential_execution": True,
            "paper_revision_loop_invoked": False,
        },
        "model": cfg["revision"]["review_model"],
        "model_resolution": {
            "requested_family": "gpt-5.6",
            "resolved_codex_subscription_model": "gpt-5.6-sol",
            "bare_gpt-5.6_supported_by_chatgpt_codex": False,
        },
        "reasoning_effort": cfg["revision"]["review_reasoning_effort_override"],
        "scores": score_summary,
        "recommendations": {
            "conference_seven_point": aggregate_recommendation_view(
                reviews,
                "conference_seven_point",
            ),
            "journal_five_point": aggregate_recommendation_view(
                reviews,
                "journal_five_point",
            ),
        },
        "publishability_votes": {
            "text_ready_true": sum(bool(item.get("text_ready", False)) for item in publishability),
            "scientific_ready_true": sum(bool(item.get("scientific_ready", False)) for item in publishability),
            "blocking_reasons": [str(item.get("blocking_reason", "")) for item in publishability],
        },
        "run_files": [f"run_{index}/review.json" for index in range(1, len(reviews) + 1)],
        "score_disclaimer": (
            "ARA RevisionAgent LLM self-review; this is not deterministic formal verification "
            "and not external peer review."
        ),
    }


def main() -> None:
    cfg = load_cfg()
    frozen_hash = prepare_frozen_review_input()
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)

    project = ProjectFS(str(ARA_ROOT / "projects"), PROJECT_NAME)
    reviews: list[dict[str, Any]] = []
    failed_attempts: list[dict[str, str]] = []
    attempt = 0

    while len(reviews) < 3 and attempt < 5:
        attempt += 1
        run_number = len(reviews) + 1
        print(
            json.dumps(
                {
                    "event": "review_started",
                    "attempt": attempt,
                    "run": run_number,
                    "timestamp": now_iso(),
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
        try:
            agent = RevisionAgent(LLMClient(cfg), project, cfg)
            review = agent._normalize_review(agent._get_llm_review(REVIEW_PAPER_DIR))
            validate_review(review)
            metadata = review.setdefault("review_metadata", {})
            metadata.update(
                {
                    "independent_run": run_number,
                    "physical_attempt": attempt,
                    "completed_at": now_iso(),
                    "frozen_paper_pdf_sha256": frozen_hash,
                    "fresh_ephemeral_codex_session": True,
                    "paper_revision_loop_invoked": False,
                    "model": cfg["revision"]["review_model"],
                    "reasoning_effort": cfg["revision"]["review_reasoning_effort_override"],
                }
            )

            run_dir = REVIEW_DIR / f"run_{run_number}"
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "review.json").write_text(
                json.dumps(review, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            raw_path = PROJECT_ROOT / "writing" / "revisions" / "last_raw_review_response.txt"
            if raw_path.is_file():
                shutil.copy2(raw_path, run_dir / "raw_response.txt")
            (run_dir / "summary.md").write_text(
                markdown_summary(run_number, review),
                encoding="utf-8",
            )
            reviews.append(review)
            print(
                json.dumps(
                    {
                        "event": "review_completed",
                        "run": run_number,
                        "scores": review["scores"],
                        "publishability_summary": review.get("publishability_summary", {}),
                    },
                    ensure_ascii=False,
                ),
                flush=True,
            )
        except Exception as exc:  # retain failure provenance, then obtain the requested three reviews
            failure = {
                "attempt": str(attempt),
                "timestamp": now_iso(),
                "error_type": type(exc).__name__,
                "error": str(exc),
            }
            failed_attempts.append(failure)
            print(json.dumps({"event": "review_failed", **failure}, ensure_ascii=False), flush=True)

    if len(reviews) != 3:
        raise RuntimeError(f"obtained {len(reviews)} successful reviews after {attempt} attempts")

    final_hash = sha256(REVIEW_PAPER_DIR / "main.pdf")
    if final_hash != frozen_hash:
        raise RuntimeError("frozen review PDF changed during self-review")

    aggregate = aggregate_reviews(reviews, frozen_hash, cfg)
    aggregate["failed_attempts"] = failed_attempts
    (REVIEW_DIR / "aggregate.json").write_text(
        json.dumps(aggregate, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "event": "triple_review_completed",
                "review_dir": str(REVIEW_DIR),
                "aggregate": aggregate,
            },
            indent=2,
            ensure_ascii=False,
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
