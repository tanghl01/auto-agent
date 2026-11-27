"""Audit rendered English text inside paper figures via a multimodal model."""

from __future__ import annotations

import base64
import json
import logging
import os
import re
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx
from PIL import Image

logger = logging.getLogger(__name__)


class FigureTextAuditor:
    """Detect likely spelling, malformed-English, and layout issues in rendered figure text."""

    DEFAULT_MODEL = "gpt-4.1-mini"
    SUPPORTED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}

    def __init__(self, cfg: dict[str, Any] | None = None):
        cfg = cfg or {}
        self.cfg = cfg
        audit_cfg = cfg.get("audit", {}).get("figure_text", {})
        self.enabled = bool(audit_cfg.get("enabled", True))
        self.backend = str(audit_cfg.get("backend", "openai") or "openai")
        self.model = str(audit_cfg.get("model", self.DEFAULT_MODEL) or self.DEFAULT_MODEL)
        self.max_images_per_paper = int(audit_cfg.get("max_images_per_paper", 8) or 8)
        self.max_side_px = int(audit_cfg.get("max_side_px", 1600) or 1600)
        self.openai_api_key = os.environ.get("OPENAI_API_KEY") or str(
            audit_cfg.get("openai_api_key", "") or ""
        )
        self.base_url = str(audit_cfg.get("base_url", "https://api.openai.com/v1") or "https://api.openai.com/v1").rstrip("/")
        self.timeout_seconds = int(audit_cfg.get("timeout_seconds", 120) or 120)

    def is_available(self) -> bool:
        return self.enabled and self.backend == "openai" and bool(self.openai_api_key)

    def audit_figure(self, image_path: str | Path, context: str | None = None) -> dict[str, Any]:
        path = Path(image_path)
        if not self.enabled:
            return self._result(path, status="disabled", summary="Figure text audit disabled")
        if self.backend != "openai":
            return self._result(path, status="unsupported_backend", summary=f"Unsupported backend: {self.backend}")
        if not self.openai_api_key:
            return self._result(path, status="unavailable", summary="OPENAI_API_KEY is not configured")
        if path.suffix.lower() not in self.SUPPORTED_EXTENSIONS:
            return self._result(path, status="unsupported_format", summary=f"Unsupported image format: {path.suffix}")
        if not path.exists():
            return self._result(path, status="missing", summary="Figure file does not exist")

        try:
            data_url = self._build_data_url(path)
            response_text = self._call_openai(data_url, context=context or "")
            payload = self._parse_response_json(response_text)
            return self._normalize_payload(path, payload)
        except Exception as exc:
            logger.warning("Figure text audit failed for %s: %s", path, exc)
            return self._result(path, status="error", summary=str(exc)[:300], error=str(exc)[:300])

    def audit_diagram_origin(self, image_path: str | Path, context: str | None = None) -> dict[str, Any]:
        """Visually infer whether a required framework diagram looks PaperBanana+Gemini generated."""
        path = Path(image_path)
        if not self.enabled:
            return self._origin_result(path, status="disabled", confidence="low", summary="Vision audit disabled")
        if self.backend != "openai":
            return self._origin_result(path, status="unsupported_backend", confidence="low", summary=f"Unsupported backend: {self.backend}")
        if not self.openai_api_key:
            return self._origin_result(path, status="unavailable", confidence="low", summary="OPENAI_API_KEY is not configured")
        if path.suffix.lower() not in self.SUPPORTED_EXTENSIONS:
            return self._origin_result(path, status="unsupported_format", confidence="low", summary=f"Unsupported image format: {path.suffix}")
        if not path.exists():
            return self._origin_result(path, status="missing", confidence="low", summary="Diagram file does not exist")

        try:
            data_url = self._build_data_url(path)
            response_text = self._call_openai_for_origin(data_url, context=context or "")
            payload = self._parse_response_json(response_text)
            return self._normalize_origin_payload(path, payload)
        except Exception as exc:
            logger.warning("Diagram origin audit failed for %s: %s", path, exc)
            return self._origin_result(path, status="error", confidence="low", summary=str(exc)[:300], error=str(exc)[:300])

    def _build_data_url(self, path: Path) -> str:
        with Image.open(path) as image:
            image = image.convert("RGB")
            max_dim = max(image.size)
            if max_dim > self.max_side_px:
                scale = self.max_side_px / float(max_dim)
                resized = (
                    max(1, int(round(image.size[0] * scale))),
                    max(1, int(round(image.size[1] * scale))),
                )
                image = image.resize(resized)
            buffer = BytesIO()
            image.save(buffer, format="PNG")
        encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
        return f"data:image/png;base64,{encoded}"

    def _call_openai(self, data_url: str, context: str) -> str:
        headers = {
            "Authorization": f"Bearer {self.openai_api_key}",
            "content-type": "application/json",
        }
        prompt = (
            "Audit the visible text and text layout inside this academic paper figure.\n"
            "Focus only on content that is actually visible in the image.\n"
            "Check for: spelling mistakes, malformed English phrases, unreadable text, text overlap, labels colliding with marks/arrows, "
            "and legends/callouts that are cut off or visually ambiguous.\n"
            "Ignore ordinary axis ticks, formulas, abbreviations, dataset/model names, proper nouns, and text that is intentionally tiny but not decision-relevant.\n"
            "Only flag issues when you are confident the rendered figure itself has a text or layout problem.\n"
            "Return JSON only with this schema:\n"
            "{\n"
            '  "status": "clean | issues_found | unreadable",\n'
            '  "summary": "short sentence",\n'
            '  "issues": [\n'
            "    {\n"
            '      "observed_text": "text seen in image",\n'
            '      "suggested_text": "best correction",\n'
            '      "reason": "misspelling | malformed_english | text_overlap | unreadable_text | cut_off_text | ambiguous_label",\n'
            '      "confidence": "high | medium"\n'
            "    }\n"
            "  ]\n"
            "}\n"
            f"Context: {context or 'none'}"
        )

        body = {
            "model": self.model,
            "input": [
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": prompt},
                        {"type": "input_image", "image_url": data_url},
                    ],
                }
            ],
            "max_output_tokens": 500,
        }
        response = httpx.post(
            f"{self.base_url}/responses",
            headers=headers,
            json=body,
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        data = response.json()
        output_text = data.get("output_text")
        if isinstance(output_text, str) and output_text.strip():
            return output_text.strip()

        parts: list[str] = []
        for item in data.get("output", []):
            if not isinstance(item, dict):
                continue
            for chunk in item.get("content", []):
                if isinstance(chunk, dict) and isinstance(chunk.get("text"), str) and chunk["text"].strip():
                    parts.append(chunk["text"].strip())
        if not parts:
            raise RuntimeError("OpenAI figure text audit returned no text")
        return "\n".join(parts).strip()

    def _call_openai_for_origin(self, data_url: str, context: str) -> str:
        headers = {
            "Authorization": f"Bearer {self.openai_api_key}",
            "content-type": "application/json",
        }
        prompt = (
            "Visually audit this academic paper framework/pipeline diagram and infer its likely generation family.\n"
            "The repository expects required system/experiment diagrams to be produced by PaperBanana using Gemini image models.\n"
            "Use visual evidence only. PaperBanana+Gemini diagrams in this project usually have rich but controlled colors, polished academic infographic layout, "
            "many semantically grouped boxes/panels, icons or visual motifs, clean typography, and fewer malformed words. "
            "GPT image fallback diagrams in this project tend to be less colorful or less polished, and often contain malformed labels or awkward text. "
            "Matplotlib/manual diagrams tend to look like simple vector flowcharts, standard plots, or plain boxes/arrows.\n"
            "Also flag any visible spelling error, text overlap, cut-off text, or unreadable labels.\n"
            "Return JSON only with this schema:\n"
            "{\n"
            '  "status": "likely_paperbanana_gemini | likely_gpt_image | likely_matplotlib_or_manual | uncertain | unreadable",\n'
            '  "confidence": "high | medium | low",\n'
            '  "summary": "short sentence",\n'
            '  "visual_evidence": ["brief evidence item"],\n'
            '  "issues": [\n'
            "    {\n"
            '      "kind": "spelling | malformed_text | text_overlap | cut_off_text | unreadable_text | provenance_uncertain",\n'
            '      "observed": "visible problem or reason",\n'
            '      "severity": "blocking | warning"\n'
            "    }\n"
            "  ]\n"
            "}\n"
            f"Context: {context or 'none'}"
        )
        body = {
            "model": self.model,
            "input": [
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": prompt},
                        {"type": "input_image", "image_url": data_url},
                    ],
                }
            ],
            "max_output_tokens": 700,
        }
        response = httpx.post(
            f"{self.base_url}/responses",
            headers=headers,
            json=body,
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        data = response.json()
        output_text = data.get("output_text")
        if isinstance(output_text, str) and output_text.strip():
            return output_text.strip()

        parts: list[str] = []
        for item in data.get("output", []):
            if not isinstance(item, dict):
                continue
            for chunk in item.get("content", []):
                if isinstance(chunk, dict) and isinstance(chunk.get("text"), str) and chunk["text"].strip():
                    parts.append(chunk["text"].strip())
        if not parts:
            raise RuntimeError("OpenAI diagram origin audit returned no text")
        return "\n".join(parts).strip()

    def _parse_response_json(self, text: str) -> dict[str, Any]:
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            match = re.search(r"\{[\s\S]*\}", text)
            if not match:
                raise RuntimeError(f"Could not parse figure text audit JSON: {text[:300]}")
            return json.loads(match.group(0))

    def _normalize_payload(self, path: Path, payload: dict[str, Any]) -> dict[str, Any]:
        raw_status = str(payload.get("status", "") or "").strip().lower()
        status = raw_status if raw_status in {"clean", "issues_found", "unreadable"} else "clean"
        raw_issues = payload.get("issues", [])
        normalized_issues: list[dict[str, str]] = []
        if isinstance(raw_issues, list):
            for entry in raw_issues:
                if not isinstance(entry, dict):
                    continue
                observed = str(entry.get("observed_text", "") or "").strip()
                suggested = str(entry.get("suggested_text", "") or "").strip()
                reason = str(entry.get("reason", "") or "").strip() or "misspelling"
                confidence = str(entry.get("confidence", "") or "").strip() or "medium"
                reason_key = reason.lower().replace("-", "_").strip()
                if reason_key in {"clean", "no_issue", "none", "not_an_issue"}:
                    continue
                if not observed and not suggested:
                    continue
                normalized_issues.append(
                    {
                        "observed_text": observed,
                        "suggested_text": suggested,
                        "reason": reason,
                        "confidence": confidence,
                    }
                )

        if normalized_issues and status == "clean":
            status = "issues_found"
        summary = str(payload.get("summary", "") or "").strip()
        if not summary:
            summary = "No obvious figure-text issue found." if status == "clean" else "Possible figure-text issues found."

        return self._result(
            path,
            status=status,
            summary=summary,
            issues=normalized_issues,
            model=self.model,
        )

    def _normalize_origin_payload(self, path: Path, payload: dict[str, Any]) -> dict[str, Any]:
        raw_status = str(payload.get("status", "") or "").strip().lower()
        allowed = {
            "likely_paperbanana_gemini",
            "likely_gpt_image",
            "likely_matplotlib_or_manual",
            "uncertain",
            "unreadable",
        }
        status = raw_status if raw_status in allowed else "uncertain"
        confidence = str(payload.get("confidence", "") or "").strip().lower()
        if confidence not in {"high", "medium", "low"}:
            confidence = "low"
        visual_evidence = payload.get("visual_evidence", [])
        if not isinstance(visual_evidence, list):
            visual_evidence = [str(visual_evidence)]
        issues = payload.get("issues", [])
        normalized_issues: list[dict[str, str]] = []
        if isinstance(issues, list):
            for entry in issues:
                if not isinstance(entry, dict):
                    continue
                kind = str(entry.get("kind", "") or "provenance_uncertain").strip()
                observed = str(entry.get("observed", "") or "").strip()
                severity = str(entry.get("severity", "") or "warning").strip()
                normalized_issues.append({"kind": kind, "observed": observed, "severity": severity})
        summary = str(payload.get("summary", "") or "").strip() or "Diagram origin audit completed."
        return self._origin_result(
            path,
            status=status,
            confidence=confidence,
            summary=summary,
            visual_evidence=[str(item) for item in visual_evidence if str(item).strip()][:8],
            issues=normalized_issues,
            model=self.model,
        )

    @staticmethod
    def _result(
        path: Path,
        *,
        status: str,
        summary: str,
        issues: list[dict[str, str]] | None = None,
        model: str | None = None,
        error: str | None = None,
    ) -> dict[str, Any]:
        return {
            "figure": path.name,
            "path": str(path),
            "status": status,
            "summary": summary,
            "issues": issues or [],
            "model": model,
            "error": error,
        }

    @staticmethod
    def _origin_result(
        path: Path,
        *,
        status: str,
        confidence: str,
        summary: str,
        visual_evidence: list[str] | None = None,
        issues: list[dict[str, str]] | None = None,
        model: str | None = None,
        error: str | None = None,
    ) -> dict[str, Any]:
        return {
            "figure": path.name,
            "path": str(path),
            "status": status,
            "confidence": confidence,
            "summary": summary,
            "visual_evidence": visual_evidence or [],
            "issues": issues or [],
            "model": model,
            "error": error,
        }
