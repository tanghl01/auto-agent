"""Contribution model agent for top-venue public handoff artifacts."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ara.agents.base import BaseAgent
from ara.contribution_model import build_contribution_model, write_contribution_model_artifacts


class ContributionModelAgent(BaseAgent):
    """Build contribution alignment, evidence-gap, and venue-risk artifacts."""

    name = "contribution_model"
    OUTPUT_DIR = "top_venue/contribution_model"

    def run(self, **kwargs: Any) -> dict[str, Any]:
        result_bundle = kwargs.get("result_bundle") or self.cfg.get("result_bundle")
        if not result_bundle:
            raise ValueError("ContributionModelAgent requires result_bundle.")

        self.update_status("running", "start", "Contribution model agent started")
        bundle_path = self._resolve_path(result_bundle)
        output_dir = kwargs.get("output_dir") or self.OUTPUT_DIR
        destination = self._resolve_output_dir(output_dir)

        self.update_status("running", "build_model", "Building contribution and venue-fit model")
        result = build_contribution_model(
            bundle_path,
            topic=kwargs.get("topic") or self.cfg.get("topic"),
            domain_id=kwargs.get("domain_id") or self.cfg.get("research_domain"),
            venue_id=kwargs.get("venue_id") or self.cfg.get("venue_id", "generic_top_tier"),
            metadata_path=kwargs.get("metadata_path") or self.cfg.get("papers"),
            memory_path=kwargs.get("memory_path") or self.cfg.get("literature_memory_path"),
        )

        self.update_status("running", "write_artifacts", "Writing public top-venue handoff artifacts")
        result = write_contribution_model_artifacts(result, destination)
        payload = result.to_dict()
        status = {
            "status": "completed",
            "schema_version": payload["schema_version"],
            "output_dir": str(destination),
            "output_files": payload["output_files"],
            "private_handoff_ready": payload["private_handoff_ready"],
            "formal_manuscript_generated": False,
        }
        self.update_status("completed", "complete", "Contribution model artifacts generated", **status)
        return status

    def _resolve_path(self, value: object) -> Path:
        path = Path(str(value)).expanduser()
        if path.is_absolute():
            return path
        project_path = self.project.root / path
        return project_path if project_path.exists() else path

    def _resolve_output_dir(self, value: object) -> Path:
        path = Path(str(value)).expanduser()
        if path.is_absolute():
            return path
        return self.project.root / path
