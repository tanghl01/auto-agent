"""External review ingestion utilities for paperreview.ai links.

This module reads existing paperreview.ai review links, fetches the underlying
JSON review payloads directly from the public API, matches them to local ARA
projects by project name or title similarity, and normalizes the result into
ARA's internal review schema.
"""

from __future__ import annotations

import json
import logging
import re
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

logger = logging.getLogger(__name__)

REVIEW_API_TEMPLATE = "https://paperreview.ai/api/review/{token}"


class PaperReviewer:
    """Resolve and normalize external paperreview.ai reviews for ARA projects."""

    _payload_cache: dict[str, dict[str, Any]] = {}
    _links_cache: dict[str, list[dict[str, str]]] = {}

    def __init__(self, cfg: dict[str, Any]):
        self.cfg = cfg
        ext_cfg = cfg.get("revision", {}).get("external", {})
        self.review_link = str(ext_cfg.get("review_link", "") or "").strip()
        self.review_links_file = str(ext_cfg.get("review_links_file", "") or "").strip()
        self.request_timeout = int(ext_cfg.get("request_timeout_seconds", 20) or 20)
        self.title_match_min_score = float(ext_cfg.get("title_match_min_score", 0.42) or 0.42)
        self.projects_dir = Path(cfg.get("output", {}).get("projects_dir", ".")).resolve()
        self.last_source_metadata: dict[str, Any] = {}

    def is_available(self) -> bool:
        """Return whether there is enough configuration to resolve an external review."""
        if self.review_link:
            return True
        return self._resolve_links_file() is not None

    def submit_and_get_review(self, pdf_path: str) -> dict[str, Any]:
        """Resolve the matching paperreview.ai review and return ARA-normalized JSON."""
        paper_dir = Path(pdf_path).resolve().parent
        project_name = self._infer_project_name(paper_dir)
        project_title = self._extract_project_title(paper_dir, project_name)
        raw_review, metadata = self._resolve_review_payload(project_name, project_title)
        metadata["project_name"] = project_name
        metadata["project_title"] = project_title
        self.last_source_metadata = metadata
        return self.normalize_external_review(raw_review, metadata)

    def _resolve_review_payload(self, project_name: str, project_title: str) -> tuple[dict[str, Any], dict[str, Any]]:
        if self.review_link:
            payload = self._fetch_review_payload(self.review_link)
            return payload, self._build_source_metadata(self.review_link, payload, project_title, 1.0, True)

        entries = self._load_review_entries()
        if not entries:
            raise FileNotFoundError(
                "No paperreview.ai link available. Set revision.external.review_link or "
                "revision.external.review_links_file, or place a paperreview link list under projects/."
            )

        normalized_project = self._normalize_title(project_name)
        explicit_matches = [
            entry for entry in entries
            if self._normalize_title(entry.get("project_name", "")) == normalized_project
        ]
        if explicit_matches:
            chosen = explicit_matches[0]
            payload = self._fetch_review_payload(chosen["review_ref"])
            return payload, self._build_source_metadata(
                chosen["review_ref"],
                payload,
                project_title,
                1.0,
                False,
                explicit_project=chosen.get("project_name", ""),
            )

        candidates: list[tuple[float, dict[str, str], dict[str, Any]]] = []
        for entry in entries:
            payload = self._fetch_review_payload(entry["review_ref"])
            candidate_title = str(payload.get("title", "") or "")
            score = self._title_similarity(project_title, candidate_title)
            candidates.append((score, entry, payload))

        if not candidates:
            raise FileNotFoundError("No usable review payloads found in external review link file.")

        candidates.sort(key=lambda item: item[0], reverse=True)
        best_score, best_entry, best_payload = candidates[0]
        if best_score < self.title_match_min_score:
            preview = [
                {
                    "score": round(score, 3),
                    "review_title": str(payload.get("title", "") or ""),
                    "review_ref": entry["review_ref"],
                }
                for score, entry, payload in candidates[:3]
            ]
            raise ValueError(
                "No confident external review match found for "
                f"project '{project_name}' / title '{project_title}'. Top candidates: {preview}"
            )

        return best_payload, self._build_source_metadata(
            best_entry["review_ref"],
            best_payload,
            project_title,
            best_score,
            False,
            explicit_project=best_entry.get("project_name", ""),
        )

    def _build_source_metadata(
        self,
        review_ref: str,
        payload: dict[str, Any],
        project_title: str,
        match_score: float,
        direct_link: bool,
        explicit_project: str = "",
    ) -> dict[str, Any]:
        return {
            "source": "paperreview.ai",
            "review_ref": review_ref,
            "review_title": str(payload.get("title", "") or ""),
            "project_title": project_title,
            "match_score": round(float(match_score), 4),
            "direct_link": bool(direct_link),
            "explicit_project": explicit_project,
            "venue": str(payload.get("venue", "") or ""),
            "submission_date": str(payload.get("submission_date", "") or ""),
            "review_date": str(payload.get("review_date", "") or ""),
            "raw_review": payload,
        }

    def _load_review_entries(self) -> list[dict[str, str]]:
        links_path = self._resolve_links_file()
        if links_path is None:
            return []
        cache_key = str(links_path.resolve())
        if cache_key in self._links_cache:
            return self._links_cache[cache_key]

        entries: list[dict[str, str]] = []
        for raw_line in links_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            project_name = ""
            review_ref = line
            for delimiter in ("\t", "::", ","):
                if delimiter not in line:
                    continue
                left, right = line.split(delimiter, 1)
                if "paperreview.ai" in right or "token=" in right:
                    project_name = left.strip()
                    review_ref = right.strip()
                    break
            entries.append({"project_name": project_name, "review_ref": review_ref})

        self._links_cache[cache_key] = entries
        return entries

    def _resolve_links_file(self) -> Path | None:
        if self.review_links_file:
            return self._resolve_candidate_path(self.review_links_file)

        candidates = sorted(self.projects_dir.glob("*paperreview*.txt")) + sorted(self.projects_dir.glob("*reviewtoken*.txt"))
        if candidates:
            return candidates[0]
        return None

    @staticmethod
    def _resolve_candidate_path(value: str) -> Path:
        path = Path(value).expanduser()
        if path.is_absolute():
            return path
        repo_root = Path(__file__).resolve().parents[2]
        local = Path.cwd() / path
        if local.exists():
            return local
        repo_candidate = repo_root / path
        if repo_candidate.exists():
            return repo_candidate
        return path

    def _fetch_review_payload(self, review_ref: str) -> dict[str, Any]:
        token = self._extract_token(review_ref)
        if token in self._payload_cache:
            return self._payload_cache[token]

        url = REVIEW_API_TEMPLATE.format(token=token)
        request = Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": "ARA External Review Importer/1.0",
            },
        )
        with urlopen(request, timeout=self.request_timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))

        if not isinstance(payload, dict) or payload.get("success") is False:
            raise ValueError(f"paperreview.ai returned an invalid payload for token '{token}'")

        self._payload_cache[token] = payload
        return payload

    @staticmethod
    def _extract_token(review_ref: str) -> str:
        text = review_ref.strip()
        if not text:
            raise ValueError("Empty review reference")
        if "token=" not in text and "/" not in text:
            return text
        parsed = urlparse(text)
        query_token = parse_qs(parsed.query).get("token", [])
        if query_token:
            return query_token[0]
        if parsed.path:
            return parsed.path.rstrip("/").split("/")[-1]
        raise ValueError(f"Could not extract review token from '{review_ref}'")

    @classmethod
    def normalize_external_review(
        cls,
        raw_review: dict[str, Any],
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        sections = raw_review.get("sections", {})
        if not isinstance(sections, dict):
            sections = {}

        summary = cls._clean_text(sections.get("summary", ""))
        strengths_text = cls._clean_text(sections.get("strengths", ""))
        weaknesses_text = cls._clean_text(sections.get("weaknesses", ""))
        detailed_text = cls._clean_text(sections.get("detailed_comments", ""))
        questions_text = cls._clean_text(sections.get("questions", ""))
        assessment_text = cls._clean_text(sections.get("assessment", ""))
        binary_scores_text = cls._clean_text(sections.get("binary_scores", ""))

        strengths = cls._dedupe_preserve(
            cls._extract_list_items(strengths_text) or cls._extract_action_sentences(strengths_text)
        )
        weaknesses = cls._dedupe_preserve(
            cls._extract_list_items(weaknesses_text) or cls._extract_action_sentences(weaknesses_text)
        )
        detailed_items = cls._dedupe_preserve(
            cls._extract_list_items(detailed_text) or cls._extract_action_sentences(detailed_text)
        )
        question_items = cls._dedupe_preserve(
            cls._extract_list_items(questions_text) or cls._extract_action_sentences(questions_text)
        )

        required_changes = cls._dedupe_preserve(
            weaknesses
            + detailed_items
            + question_items
            + cls._extract_action_sentences(assessment_text)
        )

        scores, score_meta = cls._derive_scores(raw_review.get("numerical_score"), binary_scores_text, assessment_text)
        blocking_reason = required_changes[0] if required_changes else (
            assessment_text or "External review indicates remaining issues."
        )

        review = {
            "scores": scores,
            "strengths": strengths,
            "weaknesses": weaknesses or ["External review identified unresolved concerns."],
            "section_feedback": {
                "introduction": summary,
                "related_work": cls._filter_sentences(
                    detailed_text + "\n" + assessment_text,
                    ["related work", "prior work", "literature", "baseline", "position"],
                ),
                "method": cls._filter_sentences(
                    detailed_text + "\n" + questions_text,
                    ["method", "implementation", "reproduc", "specif", "metric", "definition"],
                ),
                "experiments": cls._filter_sentences(
                    weaknesses_text + "\n" + detailed_text + "\n" + questions_text,
                    ["experiment", "baseline", "dataset", "seed", "latency", "cost", "analysis", "statistic", "model"],
                ),
                "discussion": assessment_text,
                "conclusion": cls._filter_sentences(
                    assessment_text,
                    ["claim", "scope", "conclusion", "generaliz", "overclaim", "temper"],
                ),
            },
            "required_changes": required_changes,
            "change_requests": required_changes,
            "publishability_summary": {
                "text_ready": not required_changes,
                "scientific_ready": bool(scores.get("overall", 5) >= 7 and not required_changes),
                "blocking_reason": blocking_reason,
            },
            "external_review": {
                "source": "paperreview.ai",
                "review_title": str(raw_review.get("title", "") or ""),
                "venue": str(raw_review.get("venue", "") or ""),
                "review_date": str(raw_review.get("review_date", "") or ""),
                "raw_numerical_score": score_meta.get("raw_numerical_score"),
                "has_numeric_score": bool(score_meta.get("has_numeric_score", False)),
                "score_source": str(score_meta.get("overall_source", "unknown")),
                "match_score": metadata.get("match_score") if metadata else None,
                "review_ref": metadata.get("review_ref") if metadata else None,
            },
        }
        return review

    @classmethod
    def _derive_scores(
        cls,
        numerical_score: Any,
        binary_scores_text: str,
        assessment_text: str,
    ) -> tuple[dict[str, float], dict[str, Any]]:
        binary_scores = cls._parse_binary_scores(binary_scores_text)
        clarity = cls._map_triple_score(binary_scores.get("writing_clarity"))
        novelty = cls._map_triple_score(binary_scores.get("originality"))
        soundness = cls._map_triple_score(
            cls._average_triple(
                binary_scores.get("claims_support"),
                binary_scores.get("experimental_soundness"),
            )
        )
        significance = cls._map_triple_score(
            cls._average_triple(
                binary_scores.get("question_importance"),
                binary_scores.get("value_to_community"),
            )
        )

        raw_numerical_score = cls._coerce_float(numerical_score)
        overall = raw_numerical_score
        overall_source = "numerical_score"
        if overall is None:
            overall = cls._infer_overall_from_assessment(assessment_text)
            overall_source = "assessment_inferred"
        if overall is None:
            overall = round((clarity + soundness + significance + novelty) / 4.0, 2)
            overall_source = "binary_scores_inferred"

        normalized_scores = {
            "clarity": float(clarity),
            "soundness": float(soundness),
            "significance": float(significance),
            "novelty": float(novelty),
            "overall": float(max(1.0, min(10.0, overall))),
        }
        score_meta = {
            "raw_numerical_score": raw_numerical_score,
            "has_numeric_score": raw_numerical_score is not None,
            "overall_source": overall_source,
        }
        return normalized_scores, score_meta

    @staticmethod
    def _average_triple(*values: int | None) -> float | None:
        usable = [float(v) for v in values if v is not None]
        if not usable:
            return None
        return sum(usable) / len(usable)

    @staticmethod
    def _map_triple_score(value: float | int | None) -> float:
        if value is None:
            return 5.0
        return max(1.0, min(10.0, round(5.0 + 2.0 * float(value), 2)))

    @staticmethod
    def _parse_binary_scores(text: str) -> dict[str, int]:
        cleaned = text.replace("```", " ")
        matches = re.findall(r"-\s*([A-Za-z_]+)\s*:\s*(?:\[)?([+-]?\d+)(?:\])?", cleaned)
        result: dict[str, int] = {}
        for key, value in matches:
            try:
                result[key.lower()] = int(value)
            except ValueError:
                continue
        return result

    @staticmethod
    def _infer_overall_from_assessment(text: str) -> float | None:
        lowered = text.lower()
        ordered_patterns = [
            ("strong accept", 8.5),
            ("weak accept", 6.5),
            ("accept", 7.5),
            ("borderline", 5.0),
            ("strong reject", 3.0),
            ("weak reject", 4.5),
            ("recommend rejection", 4.0),
            ("recommend reject", 4.0),
            ("reject", 4.0),
        ]
        for pattern, score in ordered_patterns:
            if pattern in lowered:
                return score
        return None

    @staticmethod
    def _extract_list_items(text: str) -> list[str]:
        items: list[str] = []
        bullet_like = False
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            original = line
            line = re.sub(r"^[\-\*\u2022]\s*", "", line)
            line = re.sub(r"^\d+[.)]\s*", "", line)
            line = line.strip()
            if not line:
                continue
            if original != line:
                bullet_like = True
            if line.endswith(":") and len(line.split()) <= 6:
                continue
            if (
                len(line.split()) <= 6
                and not re.search(r"[.!?0-9]", line)
                and re.fullmatch(r"[A-Za-z][A-Za-z\s\-]+", line)
            ):
                continue
            items.append(line)
        if bullet_like:
            return items
        return []

    @classmethod
    def _extract_action_sentences(cls, text: str) -> list[str]:
        cleaned = cls._clean_text(text)
        if not cleaned:
            return []
        sentences = re.split(r"(?<=[.!?])\s+", cleaned)
        cues = (
            "should",
            "need",
            "needs",
            "must",
            "missing",
            "unclear",
            "lacks",
            "lack",
            "remove",
            "clarify",
            "add",
            "expand",
            "measure",
            "compare",
            "report",
            "specify",
            "justify",
        )
        selected = [sentence.strip() for sentence in sentences if any(cue in sentence.lower() for cue in cues)]
        if selected:
            return selected[:8]
        return [cleaned] if cleaned else []

    @staticmethod
    def _filter_sentences(text: str, keywords: list[str]) -> str:
        cleaned = PaperReviewer._clean_text(text)
        if not cleaned:
            return ""
        sentences = re.split(r"(?<=[.!?])\s+", cleaned)
        selected = [sentence.strip() for sentence in sentences if any(key in sentence.lower() for key in keywords)]
        return " ".join(selected[:4]) if selected else ""

    @staticmethod
    def _dedupe_preserve(items: list[str]) -> list[str]:
        seen: set[str] = set()
        result: list[str] = []
        for item in items:
            cleaned = item.strip()
            key = re.sub(r"\s+", " ", cleaned.lower())
            if not cleaned or key in seen:
                continue
            seen.add(key)
            result.append(cleaned)
        return result

    @staticmethod
    def _clean_text(value: Any) -> str:
        text = str(value or "")
        text = text.replace("```", " ")
        text = re.sub(r"\s+\n", "\n", text)
        text = re.sub(r"\n{2,}", "\n\n", text)
        return text.strip()

    @staticmethod
    def _coerce_float(value: Any) -> float | None:
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        text = str(value).strip()
        if not text:
            return None
        try:
            return float(text)
        except ValueError:
            return None

    @staticmethod
    def _infer_project_name(paper_dir: Path) -> str:
        try:
            return paper_dir.parents[1].name
        except IndexError:
            return paper_dir.parent.name

    @classmethod
    def _extract_project_title(cls, paper_dir: Path, project_name: str) -> str:
        main_path = paper_dir / "main.tex"
        if main_path.exists():
            main_text = main_path.read_text(encoding="utf-8")
            match = re.search(r"\\title(?:\[[^\]]*\])?\{([\s\S]*?)\}", main_text)
            if match:
                title = cls._strip_markup(match.group(1))
                if title:
                    return title

        blueprint_path = paper_dir.parent / "PAPER_BLUEPRINT.md"
        if blueprint_path.exists():
            lines = blueprint_path.read_text(encoding="utf-8").splitlines()
            for idx, line in enumerate(lines):
                if line.strip().lower() == "## title":
                    for candidate in lines[idx + 1: idx + 6]:
                        title = cls._strip_markup(candidate.strip())
                        if title:
                            return title

        return project_name.replace("-", " ")

    @classmethod
    def _strip_markup(cls, text: str) -> str:
        cleaned = text.strip()
        cleaned = cleaned.strip("*`_")
        cleaned = re.sub(r"\\[A-Za-z]+\*?(?:\[[^\]]*\])?\{([^{}]*)\}", r"\1", cleaned)
        cleaned = re.sub(r"\\[A-Za-z]+\*?", " ", cleaned)
        cleaned = cleaned.replace("{", " ").replace("}", " ")
        cleaned = re.sub(r"\s+", " ", cleaned)
        return cleaned.strip(" -*_`")

    @classmethod
    def _normalize_title(cls, text: str) -> str:
        lowered = cls._strip_markup(text).lower()
        lowered = lowered.replace("-", " ")
        lowered = re.sub(r"[^a-z0-9\s]", " ", lowered)
        lowered = re.sub(r"\s+", " ", lowered)
        return lowered.strip()

    @classmethod
    def _title_similarity(cls, left: str, right: str) -> float:
        norm_left = cls._normalize_title(left)
        norm_right = cls._normalize_title(right)
        if not norm_left or not norm_right:
            return 0.0
        tokens_left = set(norm_left.split())
        tokens_right = set(norm_right.split())
        overlap = len(tokens_left & tokens_right)
        union = len(tokens_left | tokens_right) or 1
        token_jaccard = overlap / union
        coverage = overlap / max(1, min(len(tokens_left), len(tokens_right)))
        sequence = SequenceMatcher(None, norm_left, norm_right).ratio()
        return round(max(coverage, 0.55 * sequence + 0.25 * token_jaccard + 0.20 * coverage), 4)
