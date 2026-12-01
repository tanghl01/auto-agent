"""Shared reporting utilities for ARA agents."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ara.agents.base import BaseAgent


NON_EVIDENCE_TASK_STATES = {"running", "started", "pending", "failed", "error", "blocked", "interrupted"}


def is_experiment_evidence_path(path: Path, exp_dir: Path, blocked: set[str]) -> bool:
    parts = path.relative_to(exp_dir).parts
    return (len(parts) == 1 or parts[0] not in blocked) and not any(part.startswith(".") for part in parts)


class ReportingSupportAgent(BaseAgent):
    """Base helpers for report and manuscript agents.

    This class contains shared evidence collection, artifact inventory, and
    text-sanitization helpers used by analysis, writing, and revision stages.
    """

    @staticmethod
    def _truncate_for_prompt(text: str, limit: int) -> str:
        text = (text or "").strip()
        if len(text) <= limit:
            return text
        return text[: limit - 3].rstrip() + "..."

    def _collect_task_details(
        self,
        *,
        max_tasks: int | None = None,
        max_results_chars: int = 1200,
        max_stdout_chars: int = 500,
        total_chars: int | None = None,
    ) -> str:
        """Read compact stdout, status, artifacts, and results from task dirs."""
        parts = []
        entries = self._prioritized_experiment_task_dirs()
        if max_tasks is not None:
            entries = entries[:max_tasks]
        for entry in entries:
            task_id = entry.name
            section = f"### Task: {task_id}\n"
            status = self._read_experiment_task_status(entry)
            if status in NON_EVIDENCE_TASK_STATES:
                parts.append(section + f"Status: {status}\n")
                continue

            results_file = entry / "results.json"
            if results_file.exists():
                try:
                    data = json.loads(results_file.read_text(encoding="utf-8"))
                    compact_json = self._truncate_for_prompt(
                        json.dumps(data, indent=2, ensure_ascii=False),
                        max_results_chars,
                    )
                    section += f"Results:\n```json\n{compact_json}\n```\n"
                except Exception:
                    pass

            stdout_file = entry / "stdout.txt"
            if stdout_file.exists():
                text = stdout_file.read_text(encoding="utf-8", errors="ignore").strip()
                if text:
                    compact_stdout = self._truncate_for_prompt(text, max_stdout_chars)
                    section += f"Output:\n```\n{compact_stdout}\n```\n"

            status_file = entry / "status.json"
            if status_file.exists():
                try:
                    status = json.loads(status_file.read_text(encoding="utf-8"))
                    section += f"Status: {status.get('status', 'unknown')}\n"
                except Exception:
                    pass

            artifact_snippets = self._collect_task_artifact_snippets(entry)
            if artifact_snippets:
                section += "\n".join(artifact_snippets) + "\n"

            parts.append(section)

        combined = "\n".join(parts) if parts else "(no experiment outputs found)"
        if total_chars is not None:
            return self._truncate_for_prompt(combined, total_chars)
        return combined

    def _prioritized_experiment_task_dirs(self) -> list[Path]:
        if not self.project.exp_dir.exists():
            return []
        entries = [
            entry
            for entry in self.project.exp_dir.iterdir()
            if entry.is_dir() and not entry.name.startswith(".")
        ]
        entries.sort(
            key=lambda path: (
                0 if path.name.startswith("revrun_") else 1,
                self._experiment_task_status_priority(path),
                -(path.stat().st_mtime_ns if path.exists() else 0),
                path.name,
            )
        )
        return entries

    def _experiment_task_status_priority(self, task_dir: Path) -> int:
        status = self._read_experiment_task_status(task_dir)
        if status in {"success", "completed", "partial_success"}:
            return 0
        if (task_dir / "results.json").exists():
            return 1
        if status in {"running", "started", "pending"}:
            return 2
        return 3

    @staticmethod
    def _read_experiment_task_status(task_dir: Path) -> str:
        for filename in ("status.json", "results.json"):
            path = task_dir / filename
            if not path.exists():
                continue
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if isinstance(payload, dict) and payload.get("status") is not None:
                return str(payload["status"]).strip().lower()
        return ""

    def _collect_task_artifact_snippets(self, task_dir: Path, max_artifacts: int = 5) -> list[str]:
        artifact_patterns = (
            "dedup_summary.json",
            "validated_findings.csv",
            "validation_manifest.json",
            "research_seeds.json",
            "claim_narrowing_summary.json",
            "artifact_index.json",
            "final_comparison_table.csv",
            "utility_cost_sweep_table.csv",
            "label_sensitivity_table.csv",
            "project_level_robustness_summary.csv",
            "main_results_table_display.csv",
            "main_results_table.csv",
            "main_result_table.csv",
            "main_result_table.tex",
            "main_result_table.txt",
            "baseline_comparison_table.csv",
            "baseline_comparison_by_dataset.csv",
            "calibration_size_sensitivity.csv",
            "controlled_missingness_results.csv",
            "per_stratum_metrics.csv",
            "table_per_dataset_results.csv",
            "table_missingness_statistics.csv",
            "final_results_summary.csv",
            "final_results_summary.json",
            "summary_table.csv",
            "summary_metrics.csv",
            "claim_summary.txt",
            "claim_summary.json",
            "replay_results.csv",
            "replay_results.json",
            "replay_blocker_matrix.csv",
            "error_taxonomy_table.csv",
            "failure_report.json",
            "headline_metrics.csv",
        )
        snippets: list[str] = []
        seen: set[Path] = set()
        for pattern in artifact_patterns:
            for artifact_path in sorted(task_dir.glob(pattern)):
                if artifact_path in seen:
                    continue
                seen.add(artifact_path)
                snippet = self._summarize_task_artifact(artifact_path)
                if not snippet:
                    continue
                rel = artifact_path.relative_to(self.project.root)
                snippets.append(f"Artifact {rel}:\n{snippet}")
                if len(snippets) >= max_artifacts:
                    return snippets
        return snippets

    @staticmethod
    def _summarize_task_artifact(path: Path, max_chars: int = 900) -> str:
        text = path.read_text(encoding="utf-8", errors="ignore")
        suffix = path.suffix.lower()
        if suffix == ".csv":
            return "\n".join(text.splitlines()[:10])[:max_chars]
        if suffix == ".json":
            try:
                payload = json.loads(text)
            except Exception:
                return text[:max_chars]
            if isinstance(payload, list):
                payload = payload[:3]
            elif isinstance(payload, dict):
                payload = dict(list(payload.items())[:12])
            return json.dumps(payload, ensure_ascii=False, indent=2)[:max_chars]
        return text[:max_chars]

    def _collect_experiment_artifacts(self) -> list[Path]:
        """Collect structured experiment artifacts for reports and draft aids."""
        candidates: list[Path] = []
        allowed_suffixes = {".json", ".jsonl", ".csv", ".tsv"}
        excluded_names = {
            "status.json",
            "stdout.txt",
            "stderr.txt",
            "main.pdf",
            "main.tex",
            "references.bib",
        }
        if not self.project.exp_dir.exists():
            return []
        blocked = self._non_evidence_task_dirs()
        for path in sorted(self.project.exp_dir.rglob("*")):
            if not is_experiment_evidence_path(path, self.project.exp_dir, blocked) or not path.is_file():
                continue
            if path.name in excluded_names:
                continue
            if path.suffix.lower() not in allowed_suffixes:
                continue
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if size == 0:
                continue
            candidates.append(path)

        task_rank = {
            task_dir: index for index, task_dir in enumerate(self._prioritized_experiment_task_dirs())
        }

        def artifact_sort_key(path: Path) -> tuple[int, int, str]:
            for task_dir, rank in task_rank.items():
                try:
                    path.relative_to(task_dir)
                except ValueError:
                    continue
                try:
                    mtime = -path.stat().st_mtime_ns
                except OSError:
                    mtime = 0
                return (rank, mtime, str(path.relative_to(self.project.root)))
            return (len(task_rank), 0, str(path.relative_to(self.project.root)))

        candidates.sort(key=artifact_sort_key)
        return candidates[:60]

    def _non_evidence_task_dirs(self) -> set[str]:
        return {
            path.name for path in self._prioritized_experiment_task_dirs()
            if self._read_experiment_task_status(path) in NON_EVIDENCE_TASK_STATES
        }

    def _format_artifact_inventory(self, artifact_paths: list[Path]) -> str:
        lines = []
        for path in artifact_paths:
            rel = path.relative_to(self.project.root)
            try:
                size = path.stat().st_size
            except OSError:
                size = 0
            schema = self._describe_artifact_schema(path)
            suffix = f"; schema={schema}" if schema else ""
            lines.append(f"- {rel} ({size} bytes{suffix})")
        return "\n".join(lines)

    @staticmethod
    def _describe_artifact_schema(path: Path) -> str:
        try:
            suffix = path.suffix.lower()
            if suffix == ".csv":
                import pandas as pd

                df = pd.read_csv(path, nrows=1)
                return "columns=" + ",".join(df.columns[:40])
            if suffix == ".json":
                obj = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(obj, list) and obj and isinstance(obj[0], dict):
                    return "keys=" + ",".join(list(obj[0].keys())[:40])
                if isinstance(obj, dict):
                    return "keys=" + ",".join(list(obj.keys())[:40])
            if suffix == ".jsonl":
                with path.open("r", encoding="utf-8") as handle:
                    first = handle.readline().strip()
                if first:
                    obj = json.loads(first)
                    if isinstance(obj, dict):
                        return "keys=" + ",".join(list(obj.keys())[:40])
        except Exception:
            return ""
        return ""

    @staticmethod
    def _clean_latex(text: str) -> str:
        """Strip markdown fences and clean simple Markdown from LaTeX output."""
        text = text.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            lines = [line for line in lines if not line.strip().startswith("```")]
            text = "\n".join(lines)
        text = re.sub(r"(?<!\\)\*\*(.*?)\*\*", r"\1", text, flags=re.DOTALL)
        text = re.sub(r"(?<!\\)__(.*?)__", r"\1", text, flags=re.DOTALL)
        text = re.sub(r"`([^`\n]+)`", ReportingSupportAgent._replace_markdown_code_span, text)
        text = text.replace("`", "")
        return text

    @staticmethod
    def _replace_markdown_code_span(match: re.Match[str]) -> str:
        code = match.group(1).strip()
        for escaped, raw in (
            (r"\_", "_"),
            (r"\%", "%"),
            (r"\&", "&"),
            (r"\#", "#"),
            (r"\{", "{"),
            (r"\}", "}"),
        ):
            code = code.replace(escaped, raw)
        code = ReportingSupportAgent._escape_latex_text(code)
        return rf"\texttt{{{code}}}"

    @staticmethod
    def _escape_latex_text(text: str) -> str:
        for raw, escaped in (
            ("\\", r"\textbackslash{}"),
            ("&", r"\&"),
            ("%", r"\%"),
            ("#", r"\#"),
            ("_", r"\_"),
            ("{", r"\{"),
            ("}", r"\}"),
        ):
            text = text.replace(raw, escaped)
        return text

    @staticmethod
    def _sanitize_plain_latex_text(text: str) -> str:
        text = text.strip()
        text = re.sub(r"(?<!\\)\*\*(.*?)\*\*", r"\1", text)
        text = re.sub(r"(?<!\\)__(.*?)__", r"\1", text)
        text = text.replace("`", "")
        return ReportingSupportAgent._escape_latex_text(text)

    @staticmethod
    def _sanitize_latex_rich_text(text: str) -> str:
        text = text.strip()
        text = re.sub(r"(?<!\\)\*\*(.*?)\*\*", r"\1", text)
        text = re.sub(r"(?<!\\)__(.*?)__", r"\1", text)
        text = re.sub(r"`([^`\n]+)`", ReportingSupportAgent._replace_markdown_code_span, text)
        text = text.replace("`", "")
        return ReportingSupportAgent._wrap_plain_identifier_tokens(text)

    @staticmethod
    def _wrap_plain_identifier_tokens(text: str) -> str:
        return re.sub(
            r"(?<![\\{])\b([A-Za-z0-9]+(?:_[A-Za-z0-9]+)+)\b",
            lambda match: rf"\texttt{{{ReportingSupportAgent._escape_latex_text(match.group(1))}}}",
            text,
        )
