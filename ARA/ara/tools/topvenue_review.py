"""Top-venue review, revision strategy, and submission packaging tools."""

from __future__ import annotations

import json
import re
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ara.tools.external_feedback import ExternalFeedbackIngestor
from ara.manuscript_workspace import TopVenueWorkspaceManager


TOPVENUE_REVIEW_SCHEMA_VERSION = "ara.manuscript_private.topvenue_review.v1"
REVISION_STRATEGY_SCHEMA_VERSION = "ara.manuscript_private.revision_strategy.v1"
SUBMISSION_CHECKLIST_SCHEMA_VERSION = "ara.manuscript_private.submission_checklist.v1"
SUBMISSION_PACKAGE_SCHEMA_VERSION = "ara.manuscript_private.submission_package.v1"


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
        cleaned = re.sub(r"\s+", " ", str(item)).strip()
        key = cleaned.lower()
        if cleaned and key not in seen:
            seen.add(key)
            result.append(cleaned)
    return result


def _safe_name(value: str, default: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("._")
    return cleaned or default


@dataclass(frozen=True)
class SubmissionArtifactInput:
    """One file to include in a submission package."""

    path: str | Path
    role: str
    package_name: str | None = None

    def resolved(self) -> Path:
        return Path(self.path).expanduser().resolve()


class TopVenueReviewSimulator:
    """Deterministic top-tier reviewer simulation for local pre-submission checks."""

    REVIEWER_PROFILES = (
        {
            "id": "R1",
            "role": "methodologist",
            "focus": ("method", "protocol", "soundness", "reproduc"),
            "default_concern": "Clarify the method and evaluation protocol enough for independent reproduction.",
        },
        {
            "id": "R2",
            "role": "empirical_reviewer",
            "focus": ("experiment", "baseline", "dataset", "statistical", "ablation"),
            "default_concern": "Strengthen empirical evidence with baselines, robustness checks, or statistical support.",
        },
        {
            "id": "R3",
            "role": "area_chair_calibrator",
            "focus": ("claim", "related work", "limitation", "abstract", "significance"),
            "default_concern": "Align claims, related-work positioning, and limitations with the evidence.",
        },
    )

    SECTION_PATTERNS = {
        "abstract": (r"\\begin\{abstract\}", r"^#*\s*abstract\b"),
        "introduction": (r"\\section\{Introduction\}", r"^#*\s*introduction\b"),
        "related_work": (r"\\section\{Related", r"^#*\s*related work\b"),
        "method": (r"\\section\{(?:Method|Approach|Model)", r"^#*\s*(method|approach|model)\b"),
        "experiments": (r"\\section\{(?:Experiment|Evaluation|Result)", r"^#*\s*(experiments|evaluation|results)\b"),
        "discussion": (r"\\section\{(?:Discussion|Limitation)", r"^#*\s*(discussion|limitations)\b"),
        "conclusion": (r"\\section\{Conclusion\}", r"^#*\s*conclusion\b"),
    }

    def simulate(
        self,
        manuscript: str | Path,
        *,
        venue: str = "top-tier CS conference",
        external_feedback: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Return a review simulation artifact."""

        text = self._read_manuscript(manuscript)
        diagnostics = self._diagnostics(text)
        reviews = [
            self._review_for_profile(profile, diagnostics)
            for profile in self.REVIEWER_PROFILES
        ]
        external_requests = self._external_change_requests(external_feedback)
        required_changes = _dedupe(
            [change for review in reviews for change in review["required_changes"]]
            + [request["request"] for request in external_requests]
        )
        change_requests = [
            request for review in reviews for request in review["change_requests"]
        ] + external_requests
        scores = self._aggregate_scores([review["scores"] for review in reviews])
        decision = self._decision(scores["overall"], required_changes)
        score_metadata = {
            "score_source": "TopVenueReviewSimulator",
            "score_kind": "deterministic_pipeline_self_review_preflight",
            "score_method": "section_and_signal_diagnostics",
            "not_external_peer_review": True,
            "interpretation": (
                "Use this score as an internal readiness heuristic, not as a real reviewer score "
                "or an acceptance probability."
            ),
        }

        return {
            "schema_version": TOPVENUE_REVIEW_SCHEMA_VERSION,
            "generated_at": _now_iso(),
            "venue": venue,
            "reviewer_profiles": [dict(profile) for profile in self.REVIEWER_PROFILES],
            "diagnostics": diagnostics,
            "reviews": reviews,
            "scores": scores,
            "strengths": _dedupe([strength for review in reviews for strength in review["strengths"]]),
            "weaknesses": _dedupe([weakness for review in reviews for weakness in review["weaknesses"]]),
            "required_changes": required_changes,
            "change_requests": change_requests,
            "score_metadata": score_metadata,
            "publishability_summary": {
                "decision": decision,
                "text_ready": not any(req.get("text_only", True) for req in change_requests),
                "scientific_ready": not any(not req.get("text_only", True) for req in change_requests),
                "blocking_reason": required_changes[0] if required_changes else "",
            },
            "external_feedback_included": bool(external_requests),
            "content_included": True,
        }

    def simulate_to_workspace(
        self,
        manuscript: str | Path,
        *,
        project_name: str,
        workspaces_root: str | Path | None = None,
        venue: str = "top-tier CS conference",
        artifact_name: str = "topvenue_review.json",
        external_feedback: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Archive a review simulation and return pointer/status metadata."""

        review = self.simulate(manuscript, venue=venue, external_feedback=external_feedback)
        manager = TopVenueWorkspaceManager(project_name, workspaces_root=workspaces_root)
        record = manager.write_artifact(
            "reviews",
            artifact_name,
            json.dumps(review, indent=2, sort_keys=True),
            role="topvenue_review_simulation",
            metadata={
                "venue": venue,
                "overall": review["scores"]["overall"],
                "decision": review["publishability_summary"]["decision"],
                "required_change_count": len(review["required_changes"]),
            },
        )
        pointer = manager.pointer_metadata([record], status="topvenue_review_completed")
        return {
            "schema_version": TOPVENUE_REVIEW_SCHEMA_VERSION,
            "status": "completed",
            "summary": {
                "venue": venue,
                "overall": review["scores"]["overall"],
                "decision": review["publishability_summary"]["decision"],
                "reviewer_count": len(review["reviews"]),
                "required_change_count": len(review["required_changes"]),
                "score_source": review["score_metadata"]["score_source"],
                "score_kind": review["score_metadata"]["score_kind"],
            },
            "private_workspace": pointer,
            "artifact_pointer": pointer["artifact_pointers"][0],
            "content_included": False,
        }

    @classmethod
    def _read_manuscript(cls, manuscript: str | Path) -> str:
        path = Path(manuscript)
        if path.exists() and path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace")
            if path.suffix.lower() == ".tex":
                return cls._expand_latex_inputs(path, text, seen=set())
            return text
        return str(manuscript)

    @classmethod
    def _expand_latex_inputs(cls, path: Path, text: str, *, seen: set[Path]) -> str:
        """Inline local LaTeX inputs so manuscript diagnostics see section content."""

        resolved = path.resolve()
        if resolved in seen:
            return text
        seen = {*seen, resolved}

        def replace(match: re.Match[str]) -> str:
            raw_target = match.group(1).strip()
            if not raw_target:
                return match.group(0)
            candidate = (path.parent / raw_target).resolve()
            if not candidate.suffix:
                candidate = candidate.with_suffix(".tex")
            try:
                candidate.relative_to(path.parent.resolve())
            except ValueError:
                return match.group(0)
            if not candidate.is_file() or candidate in seen:
                return match.group(0)
            child = candidate.read_text(encoding="utf-8", errors="replace")
            expanded = cls._expand_latex_inputs(candidate, child, seen=seen)
            rel = candidate.relative_to(path.parent.resolve())
            return f"\n% BEGIN expanded {rel}\n{expanded}\n% END expanded {rel}\n"

        return re.sub(r"\\(?:input|include)\{([^}]+)\}", replace, text)

    @classmethod
    def _diagnostics(cls, text: str) -> dict[str, Any]:
        lowered = text.lower()
        negated_baseline = any(
            token in lowered
            for token in (
                "omit baseline",
                "omit baselines",
                "no baseline",
                "no baselines",
                "without baseline",
                "without baselines",
                "missing baseline",
                "missing baselines",
            )
        )
        negated_statistics = any(
            token in lowered
            for token in (
                "omit uncertainty",
                "no uncertainty",
                "without uncertainty",
                "missing statistical",
                "without statistical",
            )
        )
        sections = {
            section: any(re.search(pattern, text, flags=re.IGNORECASE | re.MULTILINE) for pattern in patterns)
            for section, patterns in cls.SECTION_PATTERNS.items()
        }
        signals = {
            "has_baseline": ("baseline" in lowered or "compare" in lowered) and not negated_baseline,
            "has_statistics": (
                any(token in lowered for token in ("confidence", "p-value", "statistical", "bootstrap"))
                and not negated_statistics
            ),
            "has_limitations": "limitation" in lowered or "threat" in lowered,
            "has_reproducibility": any(token in lowered for token in ("code", "reproduc", "seed", "hyperparameter")),
            "has_ethics": "ethic" in lowered or "broader impact" in lowered,
            "has_related_positioning": sections["related_work"] and any(token in lowered for token in ("prior", "related", "position")),
        }
        missing_sections = [section for section, present in sections.items() if not present]
        missing_signals = [key for key, present in signals.items() if not present]
        return {
            "word_count": len(re.findall(r"\b\w+\b", text)),
            "sections": sections,
            "signals": signals,
            "missing_sections": missing_sections,
            "missing_signals": missing_signals,
        }

    def _review_for_profile(self, profile: dict[str, Any], diagnostics: dict[str, Any]) -> dict[str, Any]:
        concerns = self._profile_concerns(profile, diagnostics)
        strengths = self._profile_strengths(profile, diagnostics)
        change_requests = [
            self._change_request(concern, profile["id"], idx)
            for idx, concern in enumerate(concerns, start=1)
        ]
        scores = self._score_profile(profile, diagnostics, change_requests)
        return {
            "reviewer_id": profile["id"],
            "role": profile["role"],
            "scores": scores,
            "strengths": strengths,
            "weaknesses": concerns,
            "required_changes": concerns,
            "change_requests": change_requests,
            "confidence": "medium" if diagnostics["word_count"] < 1200 else "high",
        }

    @staticmethod
    def _profile_concerns(profile: dict[str, Any], diagnostics: dict[str, Any]) -> list[str]:
        missing = diagnostics["missing_sections"]
        signals = diagnostics["signals"]
        concerns: list[str] = []
        role = profile["role"]
        if role == "methodologist":
            if not diagnostics["sections"].get("method"):
                concerns.append("Add a precise method section with definitions, algorithmic steps, and reproducibility details.")
            if not signals["has_reproducibility"]:
                concerns.append("Clarify seeds, code availability, hyperparameters, and exact evaluation protocol.")
        elif role == "empirical_reviewer":
            if not diagnostics["sections"].get("experiments"):
                concerns.append("Add an experiments section with datasets, metrics, baselines, and quantitative results.")
            if not signals["has_baseline"]:
                concerns.append("Compare against a credible baseline or established competing method.")
            if not signals["has_statistics"]:
                concerns.append("Report uncertainty, repeated runs, or statistical evidence for the main quantitative claims.")
        else:
            if not signals["has_related_positioning"]:
                concerns.append("Position the contribution against the closest related work and explain the incremental novelty.")
            if not signals["has_limitations"]:
                concerns.append("Add limitations and temper claims that exceed the empirical scope.")
            if "abstract" in missing:
                concerns.append("Add a submission-ready abstract that states the problem, method, evidence, and bounded claim.")
        return concerns

    @staticmethod
    def _profile_strengths(profile: dict[str, Any], diagnostics: dict[str, Any]) -> list[str]:
        strengths = []
        if diagnostics["word_count"] >= 1200:
            strengths.append("The manuscript has enough substance for detailed pre-submission review.")
        if diagnostics["sections"].get("experiments"):
            strengths.append("The paper includes an empirical evaluation section.")
        if diagnostics["signals"].get("has_limitations"):
            strengths.append("The manuscript acknowledges limitations or scope boundaries.")
        return strengths or [f"The {profile['role']} review found a coherent starting point for revision."]

    @staticmethod
    def _score_profile(
        profile: dict[str, Any],
        diagnostics: dict[str, Any],
        change_requests: list[dict[str, Any]],
    ) -> dict[str, float]:
        base = 7.0
        base -= 0.35 * len(diagnostics["missing_sections"])
        base -= 0.45 * len([req for req in change_requests if req["priority"] == "high"])
        base -= 0.25 * len([req for req in change_requests if not req["text_only"]])
        if diagnostics["word_count"] < 800:
            base -= 1.0
        role = profile["role"]
        clarity = base + (0.4 if role == "area_chair_calibrator" else 0.0)
        soundness = base + (0.3 if role == "methodologist" else -0.1)
        significance = base + (0.3 if role == "empirical_reviewer" else 0.0)
        novelty = base + (0.2 if diagnostics["signals"].get("has_related_positioning") else -0.2)
        overall = (clarity + soundness + significance + novelty) / 4.0
        return {
            "clarity": round(max(1.0, min(10.0, clarity)), 1),
            "soundness": round(max(1.0, min(10.0, soundness)), 1),
            "significance": round(max(1.0, min(10.0, significance)), 1),
            "novelty": round(max(1.0, min(10.0, novelty)), 1),
            "overall": round(max(1.0, min(10.0, overall)), 1),
        }

    @staticmethod
    def _change_request(concern: str, reviewer_id: str, idx: int) -> dict[str, Any]:
        lowered = concern.lower()
        text_only = not any(token in lowered for token in ("experiment", "baseline", "statistical", "quantitative"))
        category = "text_only"
        targets = ["paper"]
        if "baseline" in lowered:
            category = "missing_baseline"
            targets = ["experiments"]
            text_only = False
        elif "experiment" in lowered or "statistical" in lowered or "quantitative" in lowered:
            category = "new_analysis"
            targets = ["experiments"]
            text_only = False
        elif "method" in lowered or "protocol" in lowered or "reproduc" in lowered:
            category = "method_clarification"
            targets = ["method"]
        elif "related" in lowered or "novelty" in lowered:
            category = "related_work"
            targets = ["related_work"]
        elif "claim" in lowered or "abstract" in lowered or "limitation" in lowered:
            category = "title_abstract_scope"
            targets = ["introduction", "discussion"]
        return {
            "id": f"{reviewer_id}-request-{idx}",
            "request": concern,
            "category": category,
            "priority": "high" if not text_only else "medium",
            "targets": targets,
            "rationale": f"Top-venue reviewer simulation concern from {reviewer_id}.",
            "text_only": text_only,
        }

    @staticmethod
    def _aggregate_scores(scores: list[dict[str, float]]) -> dict[str, float]:
        result: dict[str, float] = {}
        for key in ("clarity", "soundness", "significance", "novelty", "overall"):
            result[key] = round(sum(score.get(key, 5.0) for score in scores) / max(1, len(scores)), 1)
        return result

    @staticmethod
    def _decision(overall: float, required_changes: list[str]) -> str:
        if overall >= 8.0 and not required_changes:
            return "ready"
        if overall >= 6.5:
            return "revise_minor"
        if overall >= 5.0:
            return "revise_major"
        return "not_ready"

    @staticmethod
    def _external_change_requests(external_feedback: dict[str, Any] | None) -> list[dict[str, Any]]:
        if not external_feedback:
            return []
        review = external_feedback.get("normalized_review", external_feedback)
        requests = review.get("change_requests", []) if isinstance(review, dict) else []
        return [request for request in requests if isinstance(request, dict)]


class RevisionStrategyBuilder:
    """Build a revision and rebuttal strategy from top-venue reviews."""

    def build(
        self,
        review: dict[str, Any],
        *,
        external_feedback: dict[str, Any] | None = None,
        venue: str = "top-tier CS conference",
    ) -> dict[str, Any]:
        primary_requests = [
            request for request in review.get("change_requests", []) if isinstance(request, dict)
        ]
        external_requests = TopVenueReviewSimulator._external_change_requests(external_feedback)
        all_requests = self._prioritize(primary_requests + external_requests)
        text_edits = [request for request in all_requests if request.get("text_only", False)]
        scientific_repairs = [request for request in all_requests if not request.get("text_only", False)]
        rebuttal_points = [self._rebuttal_point(request, idx) for idx, request in enumerate(all_requests, start=1)]

        return {
            "schema_version": REVISION_STRATEGY_SCHEMA_VERSION,
            "generated_at": _now_iso(),
            "venue": venue,
            "status": "strategy_ready",
            "revision_plan": {
                "priority_order": [request["id"] for request in all_requests],
                "text_edit_requests": text_edits,
                "scientific_repair_requests": scientific_repairs,
                "acceptance_gate": {
                    "minimum_overall_score": 7.0,
                    "requires_no_high_priority_scientific_gaps": True,
                    "requires_checklist_complete": True,
                },
            },
            "rebuttal_strategy": {
                "stance": "acknowledge_repair_then_bound_claims",
                "response_points": rebuttal_points,
                "do_not_claim": [
                    "Do not assert new experiments were run unless corresponding artifacts exist.",
                    "Do not promise unavailable code, data, ethics approvals, or supplemental material.",
                ],
            },
            "content_included": True,
        }

    def build_to_workspace(
        self,
        review: dict[str, Any],
        *,
        project_name: str,
        workspaces_root: str | Path | None = None,
        external_feedback: dict[str, Any] | None = None,
        venue: str = "top-tier CS conference",
    ) -> dict[str, Any]:
        strategy = self.build(review, external_feedback=external_feedback, venue=venue)
        rebuttal_md = self.rebuttal_markdown(strategy)
        manager = TopVenueWorkspaceManager(project_name, workspaces_root=workspaces_root)
        strategy_record = manager.write_artifact(
            "revisions",
            "revision_strategy.json",
            json.dumps(strategy, indent=2, sort_keys=True),
            role="revision_strategy",
            metadata={"venue": venue, "request_count": len(strategy["revision_plan"]["priority_order"])},
        )
        rebuttal_record = manager.write_artifact(
            "revisions",
            "rebuttal_strategy.md",
            rebuttal_md,
            role="rebuttal_strategy",
            metadata={"venue": venue},
        )
        pointer = manager.pointer_metadata([strategy_record, rebuttal_record], status="revision_strategy_ready")
        return {
            "schema_version": REVISION_STRATEGY_SCHEMA_VERSION,
            "status": "strategy_ready",
            "private_workspace": pointer,
            "artifact_pointers": pointer["artifact_pointers"],
            "content_included": False,
        }

    @staticmethod
    def rebuttal_markdown(strategy: dict[str, Any]) -> str:
        lines = ["# Rebuttal Strategy", "", f"Venue: {strategy.get('venue', '')}", ""]
        for point in strategy.get("rebuttal_strategy", {}).get("response_points", []):
            lines.extend(
                [
                    f"## {point['concern_id']}",
                    f"- Stance: {point['stance']}",
                    f"- Manuscript action: {point['manuscript_action']}",
                    f"- Evidence needed: {point['evidence_needed']}",
                    f"- Response: {point['response_summary']}",
                    "",
                ]
            )
        return "\n".join(lines).strip() + "\n"

    @staticmethod
    def _prioritize(requests: list[dict[str, Any]]) -> list[dict[str, Any]]:
        priority_rank = {"high": 0, "medium": 1, "low": 2}
        normalized: list[dict[str, Any]] = []
        seen: set[str] = set()
        for idx, request in enumerate(requests, start=1):
            item = dict(request)
            item.setdefault("id", f"request-{idx}")
            item.setdefault("priority", "medium")
            item.setdefault("text_only", True)
            item.setdefault("targets", ["paper"])
            key = re.sub(r"\s+", " ", str(item.get("request", "")).lower()).strip()
            if not key or key in seen:
                continue
            seen.add(key)
            normalized.append(item)
        return sorted(
            normalized,
            key=lambda item: (
                priority_rank.get(str(item.get("priority", "medium")), 1),
                bool(item.get("text_only", True)),
                str(item.get("id")),
            ),
        )

    @staticmethod
    def _rebuttal_point(request: dict[str, Any], idx: int) -> dict[str, str]:
        text_only = bool(request.get("text_only", True))
        request_text = str(request.get("request", "Address reviewer concern."))
        return {
            "concern_id": str(request.get("id") or f"concern-{idx}"),
            "concern": request_text,
            "stance": "addressed_in_revision" if text_only else "addressed_with_evidence_or_bounded_claim",
            "manuscript_action": "Revise targeted prose/structure." if text_only else "Add or cite concrete supporting evidence before claiming resolution.",
            "evidence_needed": "No new evidence required." if text_only else "Experiment, analysis, baseline, or statistical artifact.",
            "response_summary": f"We will address this by: {request_text}",
        }


class SubmissionChecklistGenerator:
    """Generate venue-aware submission checklists."""

    REQUIRED_BY_VENUE = {
        "neurips": ("paper_pdf", "source_archive", "anonymity", "ethics_statement", "reproducibility_checklist", "code_availability"),
        "icml": ("paper_pdf", "source_archive", "anonymity", "impact_statement", "reproducibility_checklist", "code_availability"),
        "acl": ("paper_pdf", "source_archive", "anonymity", "limitations", "ethics_statement", "responsible_nlp_checklist"),
        "generic": ("paper_pdf", "source_archive", "anonymity", "ethics_statement", "code_availability"),
    }

    def generate(
        self,
        *,
        venue: str = "generic",
        artifacts: dict[str, str | Path | bool | None] | None = None,
        forms: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        artifacts = artifacts or {}
        forms = forms or {}
        venue_key = self._venue_key(venue)
        required = self.REQUIRED_BY_VENUE.get(venue_key, self.REQUIRED_BY_VENUE["generic"])
        items = []
        for requirement in required:
            present = self._is_present(requirement, artifacts, forms)
            items.append(
                {
                    "id": requirement,
                    "label": requirement.replace("_", " ").title(),
                    "required": True,
                    "status": "complete" if present else "missing",
                    "private_artifact": requirement in artifacts and bool(artifacts.get(requirement)),
                }
            )
        missing = [item["id"] for item in items if item["status"] != "complete"]
        return {
            "schema_version": SUBMISSION_CHECKLIST_SCHEMA_VERSION,
            "generated_at": _now_iso(),
            "venue": venue,
            "status": "complete" if not missing else "incomplete",
            "items": items,
            "missing_required": missing,
            "content_included": True,
        }

    @staticmethod
    def _venue_key(venue: str) -> str:
        lowered = venue.lower()
        if "neurips" in lowered or "nips" in lowered:
            return "neurips"
        if "icml" in lowered:
            return "icml"
        if "acl" in lowered or "emnlp" in lowered or "naacl" in lowered:
            return "acl"
        return "generic"

    @staticmethod
    def _is_present(requirement: str, artifacts: dict[str, Any], forms: dict[str, Any]) -> bool:
        value = artifacts.get(requirement)
        if isinstance(value, bool):
            return value
        if value:
            path = Path(value)
            return path.exists() if path.suffix or "/" in str(value) else True
        form_value = forms.get(requirement)
        if isinstance(form_value, bool):
            return form_value
        if isinstance(form_value, dict):
            return form_value.get("status") == "complete" and bool(form_value.get("value", True))
        return bool(form_value)


class RequiredFormsSupport:
    """Create required-form payloads for submission packages."""

    def required_forms(self, venue: str = "generic") -> list[str]:
        checklist = SubmissionChecklistGenerator()
        venue_key = checklist._venue_key(venue)
        return [
            item
            for item in checklist.REQUIRED_BY_VENUE.get(venue_key, checklist.REQUIRED_BY_VENUE["generic"])
            if item not in {"paper_pdf", "source_archive", "anonymity"}
        ]

    def build_forms(
        self,
        *,
        venue: str = "generic",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        metadata = metadata or {}
        forms = {
            "schema_version": SUBMISSION_CHECKLIST_SCHEMA_VERSION,
            "generated_at": _now_iso(),
            "venue": venue,
            "forms": {},
            "content_included": True,
        }
        for form_id in self.required_forms(venue):
            forms["forms"][form_id] = {
                "status": "complete" if metadata.get(form_id) else "draft",
                "value": metadata.get(form_id, ""),
            }
        return forms


class SubmissionPackageBuilder:
    """Build a submission ZIP plus checklist/forms artifacts."""

    def __init__(
        self,
        project_name: str,
        *,
        workspaces_root: str | Path | None = None,
        workspace_manager: TopVenueWorkspaceManager | None = None,
    ) -> None:
        self.workspace_manager = workspace_manager or TopVenueWorkspaceManager(
            project_name,
            workspaces_root=workspaces_root,
        )

    def build_package(
        self,
        *,
        venue: str = "generic",
        artifacts: dict[str, str | Path | bool | None] | None = None,
        extra_files: list[SubmissionArtifactInput | dict[str, Any] | str | Path] | None = None,
        forms_metadata: dict[str, Any] | None = None,
        package_name: str = "submission_package.zip",
    ) -> dict[str, Any]:
        artifacts = artifacts or {}
        forms = RequiredFormsSupport().build_forms(venue=venue, metadata=forms_metadata or {})
        checklist = SubmissionChecklistGenerator().generate(
            venue=venue,
            artifacts=artifacts,
            forms=forms.get("forms", {}),
        )
        package_manifest = {
            "schema_version": SUBMISSION_PACKAGE_SCHEMA_VERSION,
            "generated_at": _now_iso(),
            "venue": venue,
            "checklist_status": checklist["status"],
            "included_files": [],
            "missing_required": checklist["missing_required"],
            "content_included": True,
        }
        files = self._artifact_inputs(artifacts, extra_files or [])

        with tempfile.TemporaryDirectory(prefix="ara_submission_package_") as tmp_dir:
            tmp_path = Path(tmp_dir)
            forms_path = tmp_path / "required_forms.json"
            checklist_path = tmp_path / "submission_checklist.json"
            manifest_path = tmp_path / "submission_manifest.json"
            forms_path.write_text(json.dumps(forms, indent=2, sort_keys=True), encoding="utf-8")
            checklist_path.write_text(json.dumps(checklist, indent=2, sort_keys=True), encoding="utf-8")
            archive_path = tmp_path / _safe_name(package_name, "submission_package.zip")
            with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                for item in files:
                    source = item.resolved()
                    if not source.is_file():
                        continue
                    arcname = item.package_name or f"{item.role}/{source.name}"
                    archive.write(source, arcname=arcname)
                    package_manifest["included_files"].append(
                        {"role": item.role, "archive_path": arcname, "source_path": str(source)}
                    )
                manifest_path.write_text(json.dumps(package_manifest, indent=2, sort_keys=True), encoding="utf-8")
                archive.write(forms_path, arcname="required_forms.json")
                archive.write(checklist_path, arcname="submission_checklist.json")
                archive.write(manifest_path, arcname="submission_manifest.json")

            package_record = self.workspace_manager.record_artifact(
                "submission_packages",
                archive_path,
                artifact_name=archive_path.name,
                role="submission_zip",
                metadata={
                    "venue": venue,
                    "checklist_status": checklist["status"],
                    "included_file_count": len(package_manifest["included_files"]),
                },
            )
            checklist_record = self.workspace_manager.write_artifact(
                "submission_packages",
                "submission_checklist.json",
                json.dumps(checklist, indent=2, sort_keys=True),
                role="submission_checklist",
                metadata={"venue": venue, "status": checklist["status"]},
            )
            forms_record = self.workspace_manager.write_artifact(
                "submission_packages",
                "required_forms.json",
                json.dumps(forms, indent=2, sort_keys=True),
                role="required_forms",
                metadata={"venue": venue, "form_count": len(forms["forms"])},
            )

        records = [package_record, checklist_record, forms_record]
        pointer = self.workspace_manager.pointer_metadata(records, status="submission_package_built")
        return {
            "schema_version": SUBMISSION_PACKAGE_SCHEMA_VERSION,
            "status": "built" if checklist["status"] == "complete" else "built_with_missing_items",
            "checklist_status": checklist["status"],
            "missing_required": checklist["missing_required"],
            "included_file_count": len(package_manifest["included_files"]),
            "private_workspace": pointer,
            "artifact_pointers": pointer["artifact_pointers"],
            "content_included": False,
        }

    @staticmethod
    def _artifact_inputs(
        artifacts: dict[str, str | Path | bool | None],
        extra_files: list[SubmissionArtifactInput | dict[str, Any] | str | Path],
    ) -> list[SubmissionArtifactInput]:
        inputs: list[SubmissionArtifactInput] = []
        for role, value in artifacts.items():
            if isinstance(value, (str, Path)):
                inputs.append(SubmissionArtifactInput(value, role))
        for item in extra_files:
            if isinstance(item, SubmissionArtifactInput):
                inputs.append(item)
            elif isinstance(item, dict):
                inputs.append(
                    SubmissionArtifactInput(
                        item["path"],
                        str(item.get("role") or "extra"),
                        item.get("package_name"),
                    )
                )
            else:
                inputs.append(SubmissionArtifactInput(item, "extra"))
        return inputs


def simulate_topvenue_review(
    manuscript: str | Path,
    **kwargs: Any,
) -> dict[str, Any]:
    """Convenience wrapper for ``TopVenueReviewSimulator.simulate``."""

    return TopVenueReviewSimulator().simulate(manuscript, **kwargs)


__all__ = [
    "REVISION_STRATEGY_SCHEMA_VERSION",
    "SUBMISSION_CHECKLIST_SCHEMA_VERSION",
    "SUBMISSION_PACKAGE_SCHEMA_VERSION",
    "TOPVENUE_REVIEW_SCHEMA_VERSION",
    "RequiredFormsSupport",
    "RevisionStrategyBuilder",
    "SubmissionArtifactInput",
    "SubmissionChecklistGenerator",
    "SubmissionPackageBuilder",
    "TopVenueReviewSimulator",
    "simulate_topvenue_review",
]
