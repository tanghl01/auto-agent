"""Submission Agent — venue targeting, template retrieval, and format adaptation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ara.agents.base import BaseAgent
from ara.tools.author_info import load_author_profile, write_author_profile
from ara.tools.submission_targeting import (
    Venue,
    adapt_latex_for_venue,
    build_submission_plan,
    download_template,
    render_submission_markdown,
)


class SubmissionAgent(BaseAgent):
    """Select plausible submission targets and prepare a first venue package."""

    name = "submission"
    STATUS_PATHS = {
        **BaseAgent.STATUS_PATHS,
        "submission": "writing/submission/status.json",
    }

    def run(self, **kwargs: Any) -> dict[str, Any]:
        self.logger.info("Starting submission agent")
        self.update_status("running", "start", "Submission targeting started")

        try:
            paper_dir = self.project.writing_dir / "paper"
            if not (paper_dir / "main.tex").is_file():
                raise FileNotFoundError(f"Cannot prepare submission package without {paper_dir / 'main.tex'}")

            submission_dir = self.project.writing_dir / "submission"
            submission_dir.mkdir(parents=True, exist_ok=True)
            cfg = self.cfg
            submission_cfg = cfg.get("submission", {})
            template_download_enabled = bool(submission_cfg.get("download_templates", True))

            self.update_status("running", "load_author", "Loading author and affiliation metadata")
            author = load_author_profile(
                cfg.get("author_info", {}).get("basic_info_dir")
                or cfg.get("manuscript_private", {}).get("basic_info_dir")
            )
            author_path = write_author_profile(submission_dir / "author_profile.json", author)

            self.update_status("running", "select_targets", "Selecting journals and conferences")
            revision_summary = self._load_revision_summary()
            plan = build_submission_plan(
                paper_dir=paper_dir,
                revision_summary=revision_summary,
                cfg=cfg,
            )
            plan_path = submission_dir / "venue_recommendations.json"
            plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
            report_path = submission_dir / "submission_recommendations.md"
            report_path.write_text(render_submission_markdown(plan), encoding="utf-8")

            primary_venue_payload = plan.get("primary_venue")
            template_report_path = None
            adapted_main_tex_path = None
            adapted_dir = None
            if isinstance(primary_venue_payload, dict):
                primary_venue = Venue(
                    name=str(primary_venue_payload.get("name") or ""),
                    venue_type=str(primary_venue_payload.get("venue_type") or ""),
                    fields=tuple(primary_venue_payload.get("fields") or ()),
                    sci_indexed=bool(primary_venue_payload.get("sci_indexed", False)),
                    sci_quartile=primary_venue_payload.get("sci_quartile"),
                    ccf_rank=primary_venue_payload.get("ccf_rank"),
                    deadline=primary_venue_payload.get("deadline"),
                    homepage=str(primary_venue_payload.get("homepage") or ""),
                    template_url=str(primary_venue_payload.get("template_url") or ""),
                    template_family=str(primary_venue_payload.get("template_family") or "generic"),
                    notes=str(primary_venue_payload.get("notes") or ""),
                )
                venue_slug = self._venue_slug(primary_venue.name)
                venue_dir = submission_dir / venue_slug
                self.update_status("running", "download_template", f"Downloading/checking template for {primary_venue.name}")
                template_report = download_template(
                    primary_venue,
                    venue_dir / "official_template",
                    enabled=template_download_enabled,
                )
                template_report_path = venue_dir / "template_download_report.json"
                template_report_path.parent.mkdir(parents=True, exist_ok=True)
                template_report_path.write_text(
                    json.dumps(template_report, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )

                self.update_status("running", "adapt_latex", f"Adapting LaTeX for {primary_venue.name}")
                adaptation = adapt_latex_for_venue(
                    paper_dir=paper_dir,
                    venue=primary_venue,
                    output_dir=venue_dir / "adapted_submission",
                    author=author,
                )
                adapted_dir = adaptation["adapted_dir"]
                adapted_main_tex_path = adaptation["main_tex_path"]

            result = {
                "status": "completed",
                "submission_plan_path": str(plan_path),
                "submission_report_path": str(report_path),
                "author_profile_path": str(author_path),
                "primary_venue": plan.get("primary_venue", {}).get("name") if isinstance(plan.get("primary_venue"), dict) else None,
                "template_report_path": str(template_report_path) if template_report_path else None,
                "adapted_submission_dir": adapted_dir,
                "adapted_main_tex_path": adapted_main_tex_path,
                "journal_candidate_count": len(plan.get("journal_candidates", [])),
                "conference_candidate_count": len(plan.get("conference_candidates", [])),
            }
            self.update_status("completed", "complete", "Submission targeting completed", **result)
            return result
        except Exception as exc:
            self.update_status("error", "failed", str(exc)[:500], error=str(exc)[:500])
            raise

    def _load_revision_summary(self) -> dict[str, Any]:
        candidates = [
            self.project.root / "writing" / "revisions" / "status.json",
            self.project.root / "writing" / "revisions" / "best_checkpoint.json",
            self.project.root / "pipeline_results.json",
        ]
        for path in candidates:
            if not path.is_file():
                continue
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            if path.name == "pipeline_results.json" and isinstance(payload, dict):
                revision = payload.get("revision")
                if isinstance(revision, dict):
                    return revision
            if isinstance(payload, dict):
                return payload
        return {}

    @staticmethod
    def _venue_slug(name: str) -> str:
        slug = "".join(ch.lower() if ch.isalnum() else "-" for ch in name)
        return "-".join(part for part in slug.split("-") if part)[:80] or "target-venue"


__all__ = ["SubmissionAgent"]
