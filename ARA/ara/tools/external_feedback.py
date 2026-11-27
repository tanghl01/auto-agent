"""External manuscript feedback ingestion for top-venue workflows.

The ingestor normalizes operator-supplied review text, JSON exports, and simple
comment lists into the same action-oriented review shape used by the revision
tooling. Raw feedback is treated as manuscript material; callers can use the
pointer metadata returned by ``ingest_to_workspace`` when they need summaries
without full content.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ara.manuscript_workspace import TopVenueWorkspaceManager


EXTERNAL_FEEDBACK_SCHEMA_VERSION = "ara.manuscript_private.external_feedback.v1"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _clean_text(value: Any) -> str:
    text = str(value or "").replace("\r\n", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        cleaned = re.sub(r"\s+", " ", item).strip()
        key = cleaned.lower()
        if cleaned and key not in seen:
            seen.add(key)
            result.append(cleaned)
    return result


@dataclass(frozen=True)
class ExternalFeedbackSource:
    """Operator-visible metadata for an external feedback source."""

    source: str = "operator"
    venue: str = ""
    reviewer: str = ""
    review_ref: str = ""

    def to_dict(self) -> dict[str, str]:
        return {
            "source": self.source,
            "venue": self.venue,
            "reviewer": self.reviewer,
            "review_ref": self.review_ref,
        }


class ExternalFeedbackIngestor:
    """Normalize external review feedback and archive it."""

    ACTION_CUES = (
        "should",
        "must",
        "need",
        "needs",
        "missing",
        "unclear",
        "lacks",
        "add",
        "compare",
        "clarify",
        "report",
        "justify",
        "temper",
        "ablate",
        "baseline",
        "reproduc",
    )

    SCIENTIFIC_CUES = (
        "experiment",
        "baseline",
        "dataset",
        "seed",
        "statistical",
        "significance",
        "ablation",
        "metric",
        "model",
        "analysis",
        "result",
    )

    TARGET_KEYWORDS = {
        "introduction": ("motivation", "introduction", "claim", "abstract", "framing"),
        "related_work": ("related work", "prior work", "literature", "positioning"),
        "method": ("method", "algorithm", "implementation", "definition", "protocol"),
        "experiments": ("experiment", "baseline", "dataset", "metric", "seed", "result", "ablation"),
        "discussion": ("limitation", "discussion", "scope", "generaliz", "temper"),
        "conclusion": ("conclusion", "future work"),
    }

    def __init__(
        self,
        project_name: str | None = None,
        *,
        workspaces_root: str | Path | None = None,
        workspace_manager: TopVenueWorkspaceManager | None = None,
    ) -> None:
        self.project_name = project_name
        self.workspace_manager = workspace_manager
        self.workspaces_root = workspaces_root

    @classmethod
    def normalize(
        cls,
        feedback: str | Path | dict[str, Any] | list[Any],
        *,
        source: str = "operator",
        venue: str = "",
        reviewer: str = "",
        review_ref: str = "",
    ) -> dict[str, Any]:
        """Return a normalized feedback artifact.

        ``feedback`` may be a path, raw text, a review-schema dictionary, an
        OpenReview-like dictionary, or a list of comments/reviews.
        """

        source_meta = ExternalFeedbackSource(source, venue, reviewer, review_ref)
        payload = cls._load_payload(feedback)
        items = cls._extract_feedback_items(payload, source_meta)
        required_changes = _dedupe(
            [item["comment"] for item in items if item.get("actionable", True)]
        )
        change_requests = [
            cls._change_request_from_comment(item["comment"], item.get("reviewer", reviewer), idx)
            for idx, item in enumerate(items, start=1)
            if item.get("actionable", True)
        ]
        scores = cls._extract_scores(payload)

        return {
            "schema_version": EXTERNAL_FEEDBACK_SCHEMA_VERSION,
            "received_at": _now_iso(),
            "source": source_meta.to_dict(),
            "feedback_count": len(items),
            "feedback_items": items,
            "normalized_review": {
                "scores": scores,
                "strengths": cls._extract_strengths(payload, items),
                "weaknesses": required_changes or ["External feedback did not include explicit weaknesses."],
                "section_feedback": cls._section_feedback(items),
                "required_changes": required_changes,
                "change_requests": change_requests,
                "publishability_summary": {
                    "text_ready": not required_changes,
                    "scientific_ready": not any(not req.get("text_only", True) for req in change_requests),
                    "blocking_reason": required_changes[0] if required_changes else "",
                },
                "external_review": {
                    "source": source,
                    "venue": venue,
                    "reviewer": reviewer,
                    "review_ref": review_ref,
                    "score_source": "external_feedback",
                },
            },
            "content_included": True,
        }

    def ingest_to_workspace(
        self,
        feedback: str | Path | dict[str, Any] | list[Any],
        *,
        project_name: str | None = None,
        source: str = "operator",
        venue: str = "",
        reviewer: str = "",
        review_ref: str = "",
        artifact_name: str = "external_feedback.json",
    ) -> dict[str, Any]:
        """Archive normalized feedback and return public-safe pointer metadata."""

        manager = self._manager(project_name)
        normalized = self.normalize(
            feedback,
            source=source,
            venue=venue,
            reviewer=reviewer,
            review_ref=review_ref,
        )
        record = manager.write_artifact(
            "reviews",
            artifact_name,
            json.dumps(normalized, indent=2, sort_keys=True),
            role="external_feedback",
            metadata={
                "source": source,
                "venue": venue,
                "reviewer": reviewer,
                "feedback_count": normalized["feedback_count"],
            },
        )
        pointer = manager.pointer_metadata([record], status="external_feedback_ingested")
        return {
            "schema_version": EXTERNAL_FEEDBACK_SCHEMA_VERSION,
            "status": "ingested",
            "feedback_count": normalized["feedback_count"],
            "private_workspace": pointer,
            "artifact_pointer": pointer["artifact_pointers"][0],
            "content_included": False,
        }

    ingest = ingest_to_workspace

    def _manager(self, project_name: str | None = None) -> TopVenueWorkspaceManager:
        if self.workspace_manager is not None:
            return self.workspace_manager
        resolved_project = project_name or self.project_name
        if not resolved_project:
            raise ValueError("project_name is required when no workspace_manager is supplied")
        self.workspace_manager = TopVenueWorkspaceManager(
            resolved_project,
            workspaces_root=self.workspaces_root,
        )
        return self.workspace_manager

    @classmethod
    def _load_payload(cls, feedback: str | Path | dict[str, Any] | list[Any]) -> Any:
        if isinstance(feedback, (dict, list)):
            return feedback
        text: str
        raw_value = str(feedback)
        if "\n" not in raw_value and len(raw_value) < 4096:
            path = Path(raw_value)
            try:
                if path.exists() and path.is_file():
                    text = path.read_text(encoding="utf-8")
                else:
                    text = raw_value
            except OSError:
                text = raw_value
        else:
            text = raw_value
        stripped = text.strip()
        if stripped.startswith("{") or stripped.startswith("["):
            try:
                return json.loads(stripped)
            except json.JSONDecodeError:
                return text
        return text

    @classmethod
    def _extract_feedback_items(
        cls,
        payload: Any,
        source_meta: ExternalFeedbackSource,
    ) -> list[dict[str, Any]]:
        raw_items: list[Any] = []
        if isinstance(payload, list):
            raw_items = payload
        elif isinstance(payload, dict):
            for key in ("feedback_items", "reviews", "comments", "messages", "notes"):
                value = payload.get(key)
                if isinstance(value, list):
                    raw_items = value
                    break
            if not raw_items:
                raw_items = [payload]
        else:
            raw_items = cls._split_text_feedback(str(payload))

        items: list[dict[str, Any]] = []
        for idx, raw in enumerate(raw_items, start=1):
            reviewer = source_meta.reviewer
            comment = ""
            kind = "comment"
            if isinstance(raw, dict):
                reviewer = str(raw.get("reviewer") or raw.get("signature") or raw.get("author") or reviewer)
                comment = cls._first_text_value(
                    raw,
                    ("comment", "text", "body", "summary", "weakness", "weaknesses", "recommendation"),
                )
                kind = str(raw.get("type") or raw.get("kind") or kind)
            else:
                comment = str(raw)
            comment = _clean_text(comment)
            if not comment:
                continue
            items.append(
                {
                    "id": f"external-{idx}",
                    "source": source_meta.source,
                    "reviewer": reviewer or f"external_reviewer_{idx}",
                    "kind": kind,
                    "comment": comment,
                    "targets": cls._infer_targets(comment),
                    "priority": cls._infer_priority(comment),
                    "actionable": cls._is_actionable(comment),
                }
            )
        return items

    @staticmethod
    def _first_text_value(payload: dict[str, Any], keys: tuple[str, ...]) -> str:
        for key in keys:
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                return value
            if isinstance(value, list):
                joined = "\n".join(str(item) for item in value if str(item).strip())
                if joined.strip():
                    return joined
        sections = payload.get("sections")
        if isinstance(sections, dict):
            return "\n".join(str(value) for value in sections.values() if str(value).strip())
        return ""

    @classmethod
    def _split_text_feedback(cls, text: str) -> list[str]:
        cleaned = _clean_text(text)
        if not cleaned:
            return []
        bullet_items = []
        for line in cleaned.splitlines():
            match = re.match(r"^\s*(?:[-*]|\d+[.)])\s+(.*)$", line)
            if match:
                bullet_items.append(match.group(1).strip())
        if bullet_items:
            return bullet_items
        return [sentence.strip() for sentence in re.split(r"(?<=[.!?])\s+", cleaned) if sentence.strip()]

    @classmethod
    def _change_request_from_comment(cls, comment: str, reviewer: str, idx: int) -> dict[str, Any]:
        targets = cls._infer_targets(comment)
        text_only = not any(cue in comment.lower() for cue in cls.SCIENTIFIC_CUES)
        category = "text_only"
        lowered = comment.lower()
        if "abstract" in lowered or "title" in lowered or "claim" in lowered or "temper" in lowered:
            category = "title_abstract_scope"
            text_only = True
        elif "related work" in lowered or "prior work" in lowered:
            category = "related_work"
            text_only = True
        elif "method" in lowered or "protocol" in lowered or "definition" in lowered:
            category = "method_clarification"
            text_only = True
        elif "baseline" in lowered:
            category = "missing_baseline"
            text_only = False
        elif any(cue in lowered for cue in ("experiment", "ablation", "statistical", "seed", "dataset")):
            category = "new_analysis"
            text_only = False
        return {
            "id": f"external-request-{idx}",
            "request": comment,
            "category": category,
            "priority": cls._infer_priority(comment),
            "targets": targets,
            "rationale": f"External feedback from {reviewer or 'reviewer'}",
            "text_only": text_only,
        }

    @classmethod
    def _infer_targets(cls, text: str) -> list[str]:
        lowered = text.lower()
        targets = [
            target
            for target, keywords in cls.TARGET_KEYWORDS.items()
            if any(keyword in lowered for keyword in keywords)
        ]
        return targets or ["paper"]

    @classmethod
    def _infer_priority(cls, text: str) -> str:
        lowered = text.lower()
        if any(token in lowered for token in ("must", "fatal", "major", "reject", "missing", "invalid")):
            return "high"
        if any(token in lowered for token in ("should", "unclear", "need", "baseline")):
            return "medium"
        return "low"

    @classmethod
    def _is_actionable(cls, text: str) -> bool:
        lowered = text.lower()
        return any(cue in lowered for cue in cls.ACTION_CUES)

    @staticmethod
    def _extract_scores(payload: Any) -> dict[str, float]:
        defaults = {"clarity": 5.0, "soundness": 5.0, "significance": 5.0, "novelty": 5.0, "overall": 5.0}
        if not isinstance(payload, dict):
            return defaults
        scores = payload.get("scores")
        if not isinstance(scores, dict):
            return defaults
        result = dict(defaults)
        for key in result:
            try:
                result[key] = float(scores.get(key, result[key]))
            except (TypeError, ValueError):
                pass
        return result

    @staticmethod
    def _extract_strengths(payload: Any, items: list[dict[str, Any]]) -> list[str]:
        strengths: list[str] = []
        if isinstance(payload, dict):
            raw = payload.get("strengths")
            if isinstance(raw, list):
                strengths.extend(str(item) for item in raw)
            elif isinstance(raw, str):
                strengths.extend(ExternalFeedbackIngestor._split_text_feedback(raw))
        strengths.extend(
            item["comment"]
            for item in items
            if any(token in item["comment"].lower() for token in ("strong", "clear", "useful", "novel"))
            and not item.get("actionable", True)
        )
        return _dedupe(strengths)

    @staticmethod
    def _section_feedback(items: list[dict[str, Any]]) -> dict[str, str]:
        result: dict[str, list[str]] = {
            "introduction": [],
            "related_work": [],
            "method": [],
            "experiments": [],
            "discussion": [],
            "conclusion": [],
        }
        for item in items:
            for target in item.get("targets", []):
                if target in result:
                    result[target].append(item["comment"])
        return {key: " ".join(_dedupe(value)) for key, value in result.items()}


def normalize_external_feedback(
    feedback: str | Path | dict[str, Any] | list[Any],
    **kwargs: Any,
) -> dict[str, Any]:
    """Convenience wrapper for ``ExternalFeedbackIngestor.normalize``."""

    return ExternalFeedbackIngestor.normalize(feedback, **kwargs)


__all__ = [
    "EXTERNAL_FEEDBACK_SCHEMA_VERSION",
    "ExternalFeedbackIngestor",
    "ExternalFeedbackSource",
    "normalize_external_feedback",
]
