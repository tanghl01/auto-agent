"""Base class for all ARA agents."""

import logging
import os
import sys
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any

from ara.domain_context import get_stage_domain_context
from ara.llm import LLMClient
from ara.skill_context import get_stage_skill_context
from ara.shared_fs import ProjectFS


class BaseAgent(ABC):
    """Abstract base for all ARA pipeline agents."""

    name: str = "base"
    STATUS_PATHS = {
        "ideation": "idea/status.json",
        "planning": "exp/planning_status.json",
        "experiment": "exp/status.json",
        "analysis_report": "analysis_reports/status.json",
        "drafting": "drafts/status.json",
        "writing": "writing/status.json",
        "revision": "writing/revisions/status.json",
        "submission": "writing/submission/status.json",
        "contribution_model": "top_venue/contribution_model/status.json",
    }

    def __init__(self, llm: LLMClient, project: ProjectFS, cfg: dict[str, Any]):
        self.llm = llm
        self.project = project
        self.cfg = cfg
        self.logger = logging.getLogger(f"ara.agents.{self.name}")

    @abstractmethod
    def run(self, **kwargs: Any) -> dict[str, Any]:
        """Execute the agent's task. Returns a status dict."""
        ...

    @property
    def status_rel_path(self) -> str:
        return self.STATUS_PATHS.get(self.name, f"status/{self.name}.json")

    def update_status(
        self,
        state: str,
        step: str,
        message: str | None = None,
        **extra: Any,
    ) -> dict[str, Any]:
        """Persist structured progress for long-running agents."""
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        previous: dict[str, Any] = {}
        if self.project.exists(self.status_rel_path):
            try:
                loaded = self.project.read_json(self.status_rel_path)
                if isinstance(loaded, dict):
                    previous = loaded
            except Exception:
                previous = {}
        payload = {
            "agent": self.name,
            "state": state,
            "step": step,
            "message": message or "",
            "updated_at": now,
            "run_started_at": previous.get("run_started_at", now),
            "step_started_at": now,
            "python_executable": sys.executable,
            "pid": os.getpid(),
        }
        payload.update(extra)
        self.project.write_json(self.status_rel_path, payload)
        return payload

    def llm_chat(
        self,
        prompt: str,
        system: str | None = None,
        *,
        max_turns: int | None = None,
        model_override: str | None = None,
        backend_override: str | None = None,
        reasoning_effort_override: str | None = None,
        timeout_schedule_override: list[int] | None = None,
        reasoning_effort_schedule_override: list[str] | None = None,
        sandbox_override: str | None = None,
        output_schema: dict[str, Any] | None = None,
        workdir_override: str | None = None,
        output_file_path: str | None = None,
    ) -> str:
        """Convenience wrapper around self.llm.chat with optional model/backend/reasoning overrides."""
        self.logger.debug("LLM prompt (%d chars)", len(prompt))
        response = self.llm.chat(
            prompt,
            system=system,
            max_turns=max_turns,
            model_override=model_override,
            backend_override=backend_override,
            reasoning_effort_override=reasoning_effort_override,
            timeout_schedule_override=timeout_schedule_override,
            reasoning_effort_schedule_override=reasoning_effort_schedule_override,
            sandbox_override=sandbox_override,
            output_schema=output_schema,
            workdir_override=workdir_override,
            output_file_path=output_file_path,
        )
        self.logger.debug("LLM response (%d chars)", len(response))
        return response

    def stage_skill_context(self, stage: str | None = None) -> str:
        """Load compact project-local skill and domain guidance for this agent stage."""
        resolved_stage = stage or self.name
        parts = [
            get_stage_skill_context(self.cfg, resolved_stage),
            get_stage_domain_context(self.cfg, resolved_stage),
        ]
        return "\n\n".join(part for part in parts if part)
