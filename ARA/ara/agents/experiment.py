"""Experiment Agent — code generation, execution, and result collection."""

import ast
import csv
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ara.domain_context import configured_external_repositories, repo_root
from ara.agents.base import BaseAgent
from ara.checkpoint import accepts_task_receipt
from ara.reproduction.metrics import dataset_identity, dataset_split_files, metric_checks, verify_task_metrics
from ara.tools.sandbox import docker_image_id
from ara.research_seed_bank import (
    load_seed_entries,
    merge_seed_entries,
    normalize_seed_entry,
    project_seed_bank_path,
    write_seed_bank,
)
from ara.shared_fs import atomic_write_json, file_digest
from ara.tools.code_executor import CodeExecutor


SYSTEM_PROMPT = """\
You are an expert ML/data-science engineer. You write clean, correct Python code
that runs successfully on the first attempt. You handle edge cases and include
proper error handling. When generating code, output ONLY the Python code with no
markdown fences or explanations unless specifically asked."""


PRINT_GUARD = r"""
import os as __ara_os
import sys as __ara_sys

os = __ara_os
sys = __ara_sys

__ara_orig_print = print
__ara_print_enabled = True

def print(*args, **kwargs):
    global __ara_print_enabled
    if not __ara_print_enabled:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        __ara_orig_print(*args, **kwargs)
    except BrokenPipeError:
        __ara_print_enabled = False
        try:
            __ara_sys.stdout = open(__ara_os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            __ara_print_enabled = False
            try:
                __ara_sys.stdout = open(__ara_os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise
"""


CODE_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "python_code": {
            "type": "string",
            "description": "Complete Python source code only, with no markdown fences and no explanatory prose.",
        }
    },
    "required": ["python_code"],
    "additionalProperties": False,
}

SEED_FILE_NAMES = ("research_seed.json", "research_seeds.json")
EMBEDDED_SEED_KEYS = ("research_seed", "research_seeds", "seed_candidate", "seed_candidates")
RESULT_SUMMARY_KEYS = (
    "surprising_observation",
    "anomaly_summary",
    "negative_result_summary",
    "unexpected_pattern",
    "failure_case_summary",
    "follow_up_hypothesis",
)
EXTERNAL_COMMAND_BLOCKED_PATTERNS = (
    "rm -rf",
    "git reset --hard",
    "git checkout --",
    "git clean -fd",
    "cast send",
    "--broadcast",
    "PRIVATE_KEY",
    "MNEMONIC",
    "withdraw",
)
EXTERNAL_ARTIFACT_SUFFIXES = {".json", ".jsonl", ".csv", ".tsv", ".md", ".txt", ".png", ".jpg", ".jpeg", ".svg", ".pdf"}


class ExperimentAgent(BaseAgent):
    name = "experiment"

    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, **kwargs)
        self.executor = CodeExecutor(self.cfg)

    def requires_stage_slot(self, **kwargs: Any) -> bool:
        """Return whether this experiment run still needs a bounded execution slot."""
        plan_rel_path = str(kwargs.get("plan_rel_path", "exp/task_plan.json"))
        task_id_prefix = str(kwargs.get("task_id_prefix", ""))
        resume_completed = bool(kwargs.get("resume_completed", True))
        force_rerun_tasks = {
            str(task_id)
            for task_id in (kwargs.get("force_rerun_tasks") or [])
            if str(task_id).strip()
        }
        if not resume_completed:
            return True
        try:
            plan = self.project.read_json(plan_rel_path)
            tasks = self._validate_task_graph(self._namespace_tasks(plan.get("tasks", []), task_id_prefix))
            rerun_task_ids = self._resolve_tasks_to_rerun(
                tasks,
                resume_completed=resume_completed,
                force_rerun_tasks=force_rerun_tasks,
                cache_context=self._cache_context(plan, kwargs.get("model_override"), kwargs.get("backend_override")),
            )
        except Exception:
            self.logger.warning(
                "Experiment slot preflight failed; falling back to acquiring a stage slot",
                exc_info=True,
            )
            return True
        return bool(rerun_task_ids)

    @staticmethod
    def _trim_text(value: str, limit: int) -> str:
        value = (value or "").strip()
        if len(value) <= limit:
            return value
        return value[: limit - 3].rstrip() + "..."

    @staticmethod
    def _is_explanatory_line(line: str) -> bool:
        stripped = line.strip()
        if not stripped:
            return False
        if stripped.startswith(("#", '"""', "'''")):
            return False
        if stripped.startswith("```"):
            return True
        if "`" in stripped or re.search(r"\[[^\]]+\]\([^\)]+\)", stripped):
            return True

        lowered = stripped.lower()
        narrative_prefixes = (
            "implemented ",
            "replaced ",
            "updated ",
            "created ",
            "wrote ",
            "here is",
            "here's",
            "below is",
            "the following",
            "this script",
            "i implemented",
            "i replaced",
            "i wrote",
            "i verified",
            "i ran",
            "i tested",
            "the generated",
        )
        if lowered.startswith(narrative_prefixes):
            return True

        python_like_prefixes = (
            "import ",
            "from ",
            "def ",
            "class ",
            "if ",
            "elif ",
            "else:",
            "for ",
            "while ",
            "try:",
            "except",
            "finally:",
            "with ",
            "return",
            "raise ",
            "assert ",
            "pass",
            "break",
            "continue",
            "@",
        )
        if stripped.startswith(python_like_prefixes):
            return False
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*\s*=", stripped):
            return False
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*\(", stripped):
            return False
        if re.match(r"^[\]\)\}].*", stripped):
            return False

        words = re.findall(r"[A-Za-z]+", stripped)
        if len(words) >= 5 and not any(token in stripped for token in ("=", "(", ")", ":", "[", "]", "{", "}")):
            return True
        return False

    @staticmethod
    def _extract_python_code_payload(response: str) -> str:
        payload = (response or "").strip()
        if not payload:
            return ""
        try:
            parsed = json.loads(payload)
        except json.JSONDecodeError:
            return payload
        if isinstance(parsed, dict):
            for key in ("python_code", "code"):
                value = parsed.get(key)
                if isinstance(value, str):
                    return value
        return payload

    def _sanitize_generated_code(self, code: str) -> str:
        sanitized = (code or "").strip()
        if sanitized.startswith("```"):
            lines = sanitized.split("\n")
            lines = [line for line in lines if not line.strip().startswith("```")]
            sanitized = "\n".join(lines).strip()

        lines = sanitized.splitlines()
        max_passes = max(len(lines), 1)
        for _ in range(max_passes):
            candidate = "\n".join(lines).strip()
            if not candidate:
                return candidate
            try:
                ast.parse(candidate)
                return candidate
            except SyntaxError as exc:
                idx = max((exc.lineno or 1) - 1, 0)
                removal_idx = None
                for probe in range(max(0, idx - 1), min(len(lines), idx + 1)):
                    if self._is_explanatory_line(lines[probe]):
                        removal_idx = probe
                        break
                if removal_idx is None:
                    break
                del lines[removal_idx]

        return "\n".join(lines).strip()

    @staticmethod
    def _initial_trivia_line_count(lines: list[str]) -> int:
        coding_re = re.compile(r"^#.*coding[:=]\s*([-.\w]+)")
        count = 0
        while count < len(lines):
            raw_line = lines[count]
            stripped = raw_line.strip()
            if count == 0 and raw_line.startswith("#!"):
                count += 1
                continue
            if coding_re.match(raw_line):
                count += 1
                continue
            if not stripped or stripped.startswith("#"):
                count += 1
                continue
            break
        return count

    def _prepend_print_guard(self, code: str) -> str:
        lines = code.splitlines()
        insertion_line = self._initial_trivia_line_count(lines)
        try:
            parsed = ast.parse(code)
        except SyntaxError:
            parsed = None

        if parsed is not None:
            body = list(parsed.body)
            body_index = 0
            if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) and isinstance(body[0].value.value, str):
                insertion_line = max(insertion_line, body[0].end_lineno or body[0].lineno or insertion_line)
                body_index = 1
            while body_index < len(body):
                node = body[body_index]
                if isinstance(node, ast.ImportFrom) and node.module == "__future__":
                    insertion_line = max(insertion_line, node.end_lineno or node.lineno or insertion_line)
                    body_index += 1
                    continue
                break

        prefix = "\n".join(lines[:insertion_line]).rstrip("\n")
        suffix = "\n".join(lines[insertion_line:]).lstrip("\n")
        parts = []
        if prefix:
            parts.append(prefix)
        parts.append(PRINT_GUARD.strip("\n"))
        if suffix:
            parts.append(suffix)
        return "\n\n".join(parts)

    def _compact_task_context(self, task: dict[str, Any], minimal_mode: bool) -> str:
        input_limit = 2 if minimal_mode else 4
        output_limit = 2 if minimal_mode else 4
        inputs = task.get("inputs", [])[:input_limit]
        outputs = task.get("outputs", [])[:output_limit]
        desc_limit = 420 if minimal_mode else 900
        hint_limit = 220 if minimal_mode else 500
        success_limit = 220 if minimal_mode else 400
        return f"""Task: {task.get('name', '')}
Description: {self._trim_text(task.get('description', ''), desc_limit)}
Type: {task.get('type', '')}
Inputs: {json.dumps(inputs, ensure_ascii=False)}
Expected outputs: {json.dumps(outputs, ensure_ascii=False)}
Success criteria: {self._trim_text(task.get('success_criteria', ''), success_limit)}
Code hint: {self._trim_text(task.get('code_hint', ''), hint_limit)}"""

    def _dependency_schema_context(self, task: dict[str, Any]) -> str:
        """Summarize dependency CSV schemas so analysis code can use real column names."""
        dependency_ids = task.get("dependencies", []) or []
        if not dependency_ids:
            return ""

        lines: list[str] = []
        max_files = 10
        seen = 0

        for dep_id in dependency_ids:
            dep_dir = self.project.exp_dir / dep_id
            if not dep_dir.exists():
                continue
            csv_files = sorted(dep_dir.rglob("*.csv"))
            for csv_path in csv_files:
                if seen >= max_files:
                    break
                try:
                    with csv_path.open("r", encoding="utf-8", newline="") as handle:
                        reader = csv.reader(handle)
                        header = next(reader, [])
                except Exception:
                    continue
                if not header:
                    continue
                rel_path = csv_path.relative_to(self.project.root)
                shown_cols = header[:18]
                suffix = " ..." if len(header) > len(shown_cols) else ""
                lines.append(f"- {rel_path}: columns={shown_cols}{suffix}")
                seen += 1
            if seen >= max_files:
                break

        if not lines:
            return ""

        return (
            "\nREAL ARTIFACT SCHEMA SNAPSHOT (use these real column names; do not guess):\n"
            + "\n".join(lines)
        )

    def run(self, **kwargs: Any) -> dict[str, Any]:
        """Execute tasks from a task plan, optionally namespaced for remediation."""
        self.logger.info("Starting experiment execution")

        plan_rel_path = kwargs.get("plan_rel_path", "exp/task_plan.json")
        plan = self.project.read_json(plan_rel_path)
        task_id_prefix = kwargs.get("task_id_prefix", "")
        append_summary = kwargs.get("append_summary", True)
        summary_rel_path = kwargs.get("summary_rel_path", "exp/results_summary.json")
        model_override = kwargs.get("model_override")
        backend_override = kwargs.get("backend_override")
        resume_completed = bool(kwargs.get("resume_completed", True))
        force_rerun_tasks = {str(task_id) for task_id in (kwargs.get("force_rerun_tasks") or []) if str(task_id).strip()}
        report_rel_path = kwargs.get("report_rel_path")
        events_rel_path = self._resolve_task_events_path(task_id_prefix, kwargs.get("events_rel_path"))
        started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

        tasks = self._namespace_tasks(plan.get("tasks", []), task_id_prefix)
        try:
            tasks = self._validate_task_graph(tasks)
        except ValueError as exc:
            self._append_task_event(
                events_rel_path,
                "plan_invalid",
                message=str(exc),
                plan_path=str(self.project.root / plan_rel_path),
                task_count=len(tasks),
                task_id_prefix=task_id_prefix or None,
            )
            self.update_status(
                "error",
                "invalid_plan",
                str(exc),
                plan_path=str(self.project.root / plan_rel_path),
                task_count=len(tasks),
                task_events_path=str(self.project.root / events_rel_path),
            )
            raise
        cache_context = self._cache_context(plan, model_override, backend_override)
        image = cache_context.get("docker_image")
        self.executor.pinned_image_id = image["id"] if image else None
        rerun_task_ids = self._resolve_tasks_to_rerun(
            tasks,
            resume_completed=resume_completed,
            force_rerun_tasks=force_rerun_tasks,
            cache_context=cache_context,
        )
        if append_summary and self.project.exists(summary_rel_path):
            previous_summary = self.project.read_json(summary_rel_path)
            for task_id in rerun_task_ids:
                previous_summary.get("tasks", {}).pop(task_id, None)
            self.project.write_json(summary_rel_path, previous_summary)
        reused_tasks: list[str] = []
        self._append_task_event(
            events_rel_path,
            "plan_loaded",
            plan_path=str(self.project.root / plan_rel_path),
            task_count=len(tasks),
            rerun_task_count=len(rerun_task_ids),
            rerun_task_ids=sorted(rerun_task_ids),
            task_id_prefix=task_id_prefix or None,
        )
        self.update_status(
            "running",
            "plan_loaded",
            f"Loaded experiment plan with {len(tasks)} tasks",
            plan_path=str(self.project.root / plan_rel_path),
            task_count=len(tasks),
            rerun_task_count=len(rerun_task_ids),
            rerun_task_ids=sorted(rerun_task_ids),
            task_events_path=str(self.project.root / events_rel_path),
        )

        pkgs = plan.get("resource_requirements", {}).get("python_packages", [])
        if pkgs:
            self._install_packages(pkgs)

        completed = []
        failed = []
        for task_index, task in enumerate(tasks, start=1):
            task_id = task["id"]
            self.logger.info("=== Task %s: %s ===", task_id, task.get("name", ""))

            task_dir = self.project.exp_dir / task_id
            task_dir.mkdir(parents=True, exist_ok=True)

            # Preserve successful task outputs across resumed experiment runs unless
            # the task itself (or an upstream dependency) needs to be recomputed.
            if task_id not in rerun_task_ids and self._task_completed_successfully(task_dir, task, cache_context):
                status = self._read_json_if_exists(task_dir / "status.json")
                if not isinstance(status, dict) or status.get("status") != "success":
                    atomic_write_json(task_dir / "status.json", {
                        "status": "success", "recovered_from_receipt": True,
                        "results_path": str(task_dir / "results.json"), "returncode": 0,
                    })
                completed.append(task_id)
                reused_tasks.append(task_id)
                self.logger.info("Reusing completed task %s from previous run", task_id)
                self._append_task_event(
                    events_rel_path,
                    "task_reused",
                    task=task,
                    task_dir=self._relative_path(task_dir),
                    task_index=task_index,
                    task_count=len(tasks),
                    completed_task_count=len(completed),
                    failed_task_count=len(failed),
                    reused_task_count=len(reused_tasks),
                )
                self.update_status(
                    "running",
                    f"task_{task_id}",
                    f"Reusing completed task {task_id}",
                    current_task_id=task_id,
                    completed_tasks=len(completed),
                    failed_tasks=len(failed),
                    reused_tasks=len(reused_tasks),
                )
                continue

            self._append_task_event(
                events_rel_path,
                "task_started",
                task=task,
                task_dir=self._relative_path(task_dir),
                task_index=task_index,
                task_count=len(tasks),
            )
            unmet = set(task.get("dependencies") or []) - set(completed)
            if unmet:
                self.logger.warning("Task %s blocked by unfinished dependencies: %s", task_id, sorted(unmet))
                self._reset_task_publication(task_dir, self._required_outputs(task))
                atomic_write_json(task_dir / "status.json", {
                    "status": "blocked", "last_error": "Unfinished dependencies: " + ", ".join(sorted(unmet)),
                })
                success = False
            else:
                success = self._execute_task(
                    task,
                    str(task_dir),
                    model_override=model_override,
                    backend_override=backend_override,
                    events_rel_path=events_rel_path,
                    task_position=task_index,
                    task_count=len(tasks),
                    cache_context=cache_context,
                )
            if success:
                completed.append(task_id)
                if append_summary:
                    self._write_incremental_results_summary(completed, summary_rel_path)
                self.logger.info("Task %s completed successfully", task_id)
                self._append_task_event(
                    events_rel_path,
                    "task_completed",
                    task=task,
                    task_dir=self._relative_path(task_dir),
                    task_index=task_index,
                    task_count=len(tasks),
                    completed_task_count=len(completed),
                    failed_task_count=len(failed),
                    reused_task_count=len(reused_tasks),
                )
            else:
                failed.append(task_id)
                self.logger.warning("Task %s failed after retries", task_id)
                self._append_task_event(
                    events_rel_path,
                    "task_failed",
                    task=task,
                    task_dir=self._relative_path(task_dir),
                    task_index=task_index,
                    task_count=len(tasks),
                    completed_task_count=len(completed),
                    failed_task_count=len(failed),
                    reused_task_count=len(reused_tasks),
                )
            self.update_status(
                "running",
                f"task_{task_id}",
                f"Processed task {task_id}",
                current_task_id=task_id,
                completed_tasks=len(completed),
                failed_tasks=len(failed),
                reused_tasks=len(reused_tasks),
            )

        results_summary = self._aggregate_results(completed)
        if append_summary and self.project.exists(summary_rel_path):
            merged = self.project.read_json(summary_rel_path)
            merged.setdefault("tasks", {})
            merged["tasks"].update(results_summary.get("tasks", {}))
            results_summary = merged

        seed_entries, seed_metadata = self._persist_research_seeds(tasks, completed, failed)
        if seed_metadata:
            results_summary["seed_bank"] = seed_metadata
        self.project.write_json(summary_rel_path, results_summary)
        execution_report_rel_path = self._resolve_execution_report_path(task_id_prefix, report_rel_path)
        self.project.write_json(
            execution_report_rel_path,
            self._build_execution_report(
                plan_rel_path=plan_rel_path,
                summary_rel_path=summary_rel_path,
                task_events_rel_path=events_rel_path,
                started_at=started_at,
                completed_tasks=completed,
                failed_tasks=failed,
                reused_tasks=reused_tasks,
                rerun_task_ids=sorted(rerun_task_ids),
                tasks=tasks,
            ),
        )

        status = "completed" if not failed else "error"
        self.logger.info(
            "Experiment complete: %d/%d tasks succeeded",
            len(completed), len(tasks),
        )
        if failed:
            self.logger.warning(
                "Experiment stage finished with failed tasks: %s",
                ", ".join(failed),
            )
        result = {
            "status": status,
            "completed_tasks": completed,
            "failed_tasks": failed,
            "reused_tasks": reused_tasks,
            "executed_tasks": [task_id for task_id in completed if task_id not in reused_tasks] + failed,
            "results_dir": str(self.project.exp_dir),
            "plan_path": str(self.project.root / plan_rel_path),
            "summary_path": str(self.project.root / summary_rel_path),
            "execution_report_path": str(self.project.root / execution_report_rel_path),
            "task_events_path": str(self.project.root / events_rel_path),
            "research_seed_count": len(seed_entries),
            "seed_bank": seed_metadata,
        }
        if image:
            result["docker_image"] = image
        self._append_task_event(
            events_rel_path,
            "experiment_completed",
            state=status,
            completed_tasks=completed,
            failed_tasks=failed,
            reused_tasks=reused_tasks,
            summary_path=str(self.project.root / summary_rel_path),
            execution_report_path=str(self.project.root / execution_report_rel_path),
        )
        self.update_status(
            status,
            "complete",
            "Experiment completed" if status == "completed" else "Experiment completed with failed tasks",
            completed_tasks=completed,
            failed_tasks=failed,
            reused_tasks=reused_tasks,
            results_summary_path=str(self.project.root / summary_rel_path),
            execution_report_path=str(self.project.root / execution_report_rel_path),
            task_events_path=str(self.project.root / events_rel_path),
            research_seed_count=len(seed_entries),
        )
        return result

    def _write_incremental_results_summary(self, completed_task_ids: list[str], summary_rel_path: str) -> None:
        results_summary = self._aggregate_results(completed_task_ids)
        if self.project.exists(summary_rel_path):
            merged = self.project.read_json(summary_rel_path)
            merged.setdefault("tasks", {})
            merged["tasks"].update(results_summary.get("tasks", {}))
            results_summary = merged
        self.project.write_json(summary_rel_path, results_summary)

    def _cache_context(self, plan, model_override, backend_override) -> dict:
        llm = self.cfg.get("llm", {})
        context = {
            "resources": plan.get("resource_requirements", {}),
            "research_domain": self.cfg.get("research_domain"),
            "model": model_override or llm.get("model"),
            "backend": backend_override or llm.get("backend"),
            "models": {
                key: {field: value[field] for field in ("model", "temperature", "model_reasoning_effort")
                      if field in value}
                for key, value in llm.items() if isinstance(value, dict)
            },
            "execution": self.cfg.get("execution", {}),
            "resource_limits": self.cfg.get("resources", {}),
            "external_repositories": self.cfg.get("external_repositories", {}),
        }
        if self.executor.backend == "docker":
            tag = self.executor.docker_image
            context["docker_image"] = {"tag": tag, "id": docker_image_id(tag)}
        return context

    def _input_files(self, task: dict) -> list[Path]:
        root = self.project.root.resolve()
        files = []
        for item in task.get("input_files", []):
            candidate = root / item
            if candidate.is_symlink() or not candidate.resolve().is_relative_to(root) or not candidate.is_file():
                raise ValueError(f"Missing or invalid project input file: {item}")
            files.append(candidate)
        for dep in task.get("dependencies", []):
            dependency = self.project.exp_dir / dep / "results.json"
            if dependency.is_symlink() or not dependency.resolve().is_relative_to(root) or not dependency.is_file():
                raise ValueError(f"Missing result for experiment dependency: {dep}")
            files.append(dependency)
        if task.get("dataset_split") is not None:
            files.extend(dataset_split_files(root, task["dataset_split"]).values())
        return list(dict.fromkeys(files))

    @staticmethod
    def _required_outputs(task: dict) -> set[str]:
        outputs = {"results.json", *task.get("required_output_files", []),
                   *(check["evidence"] for check in metric_checks(task.get("metric_checks", [])))}
        for name in outputs:
            artifact = Path(name)
            if (artifact.is_absolute() or artifact.drive or not artifact.parts
                or any(piece.startswith(".") for piece in artifact.parts)
                or artifact.as_posix() in {"status.json", "stdout.txt", "stderr.txt", "run.py"}):
                raise ValueError(f"Invalid experiment output file: {name}")
        return outputs

    def _task_receipt(self, task_dir: Path, task: dict, cache_context: dict, *, extra_outputs=()) -> dict:
        project_root = self.project.root.resolve()
        inputs = {
            path.resolve().relative_to(project_root).as_posix(): file_digest(path)
            for path in self._input_files(task)
        }
        fingerprint_data = {"task": task, "context": cache_context, "inputs": inputs}
        if task.get("dataset_split") and cache_context.get("docker_image"):
            fingerprint_data["test_input_policy"] = "exclude_actual_column"
        fingerprint = hashlib.sha256(json.dumps(fingerprint_data, sort_keys=True).encode("utf-8")).hexdigest()
        results_path = task_dir / "results.json"
        outputs = self._required_outputs(task) | set(extra_outputs)
        if (task_dir / "run.py").is_file():
            outputs.add("run.py")
        artifacts = {}
        for item in sorted(outputs):
            path = task_dir / item
            if path.is_symlink() or not path.resolve().is_relative_to(task_dir.resolve()) or not path.is_file():
                raise ValueError(f"Missing or invalid experiment artifact: {item}")
            artifacts[item] = file_digest(path)
        results = self._read_json_if_exists(results_path)
        if not isinstance(results, dict) or not results or results.get("success") is False or (
            str(results.get("status", "")).lower() in {"error", "failed", "failure"}
        ):
            raise ValueError("results.json must contain a valid, successful JSON object.")
        missing_keys = set(task.get("required_result_fields", [])) - results.keys()
        if missing_keys:
            raise ValueError(f"results.json is missing required fields: {', '.join(sorted(missing_keys))}")
        checks = metric_checks(task.get("metric_checks", []))
        split = task.get("dataset_split")
        dataset = dataset_identity(project_root, split) if split is not None else None
        verified = verify_task_metrics(task_dir, checks, results, project_root=project_root, split=split)
        if any(artifacts[item["evidence"]] != item["evidence_sha256"] for item in verified):
            raise ValueError("Experiment evidence changed during verification.")
        receipt = {
            "version": 2, "returncode": 0, "input_hash": fingerprint, "inputs": inputs, "artifacts": artifacts,
            "verified_metrics": verified,
        }
        if dataset is not None:
            if dataset_identity(project_root, split) != dataset:
                raise ValueError("Dataset split changed during verification.")
            receipt["dataset_split"] = dataset
        if image := cache_context.get("docker_image"):
            receipt["docker_image"] = image
        return receipt

    def _receipt_path(self, task_dir: Path) -> Path:
        return self.project.exp_dir / ".ara-cache" / f"{task_dir.name}.json"

    def _pending_outputs_path(self, task_dir: Path) -> Path:
        receipt_path = self._receipt_path(task_dir)
        return receipt_path.with_name(f".{receipt_path.name}.pending")

    def _reset_task_publication(self, task_dir: Path, required_outputs: set[str]) -> None:
        receipt_path = self._receipt_path(task_dir)
        pending_path = self._pending_outputs_path(task_dir)
        receipt = self._read_json_if_exists(receipt_path)
        pending = self._read_json_if_exists(pending_path)
        artifacts = receipt.get("artifacts", {}) if isinstance(receipt, dict) else {}
        outputs = required_outputs | set(artifacts) | set(pending or ())
        atomic_write_json(pending_path, sorted(outputs))
        receipt_path.unlink(missing_ok=True)
        self._archive_previous_outputs(task_dir, outputs)
        pending_path.unlink(missing_ok=True)

    def _task_completed_successfully(self, task_dir: Path, task: dict, cache_context: dict) -> bool:
        receipt = self._read_json_if_exists(self._receipt_path(task_dir))
        if not accepts_task_receipt(receipt, self._read_json_if_exists(task_dir / "status.json")):
            return False
        try:
            current = self._task_receipt(task_dir, task, cache_context, extra_outputs=receipt.get("artifacts", ()))
            if receipt["version"] == 1:
                return not current["verified_metrics"] and all(
                    receipt.get(key) == current[key] for key in ("input_hash", "inputs", "artifacts")
                )
            return receipt == current
        except (OSError, TypeError, ValueError, OverflowError, csv.Error):
            return False

    def _commit_task_result(
        self, task_dir: Path, task: dict, cache_context: dict, *, attempt: int | None = None,
        prepared_receipt: dict | None = None, status_fields: dict | None = None,
    ) -> None:
        receipt = prepared_receipt if prepared_receipt is not None else self._task_receipt(task_dir, task, cache_context)
        atomic_write_json(self._receipt_path(task_dir), receipt)
        atomic_write_json(task_dir / "status.json", {
            **(status_fields or {}),
            "status": "success",
            "completed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "results_path": str(task_dir / "results.json"),
            "attempt": attempt,
            "returncode": 0,
        })

    def _validate_task_graph(self, tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
        task_ids: list[str] = []
        duplicate_ids: list[str] = []
        task_map: dict[str, dict[str, Any]] = {}
        for task in tasks:
            task_id = str(task.get("id", "")).strip()
            if not re.fullmatch(r"[\w-][\w.-]{0,119}", task_id) or task_id.endswith("."):
                raise ValueError(f"Invalid experiment task directory name: {task_id!r}")
            if task_id in task_map and task_id not in duplicate_ids:
                duplicate_ids.append(task_id)
            task_map[task_id] = task
            task_ids.append(task_id)
            self._required_outputs(task)
        if duplicate_ids:
            raise ValueError(f"Experiment task plan contains duplicate task ids: {', '.join(sorted(duplicate_ids))}")

        missing_dependencies: list[str] = []
        for task in tasks:
            task_id = str(task.get("id", "")).strip()
            for dep in task.get("dependencies", []) or []:
                dep_id = str(dep).strip()
                if dep_id and dep_id not in task_map:
                    missing_dependencies.append(f"{task_id}->{dep_id}")
        if missing_dependencies:
            raise ValueError(
                "Experiment task plan references missing dependencies: "
                + ", ".join(sorted(missing_dependencies))
            )

        visiting: set[str] = set()
        visited: set[str] = set()
        ordered = []

        def dfs(task_id: str, trail: list[str]) -> None:
            if task_id in visited:
                return
            if task_id in visiting:
                raise ValueError(
                    "Experiment task plan contains a dependency cycle: "
                    + " -> ".join(trail + [task_id])
                )
            visiting.add(task_id)
            node = task_map[task_id]
            for dep in node.get("dependencies", []) or []:
                dep_id = str(dep).strip()
                if dep_id:
                    dfs(dep_id, trail + [task_id])
            visiting.remove(task_id)
            visited.add(task_id)
            ordered.append(task_map[task_id])

        for task_id in task_ids:
            dfs(task_id, [])
        return ordered

    def _resolve_tasks_to_rerun(
        self,
        tasks: list[dict[str, Any]],
        *,
        resume_completed: bool,
        force_rerun_tasks: set[str],
        cache_context: dict,
    ) -> set[str]:
        if not resume_completed:
            return {str(task.get("id", "")).strip() for task in tasks if str(task.get("id", "")).strip()}

        dependents: dict[str, set[str]] = {}
        task_ids: list[str] = []
        rerun_roots = set(force_rerun_tasks)

        for task in tasks:
            task_id = str(task.get("id", "")).strip()
            if not task_id:
                continue
            task_ids.append(task_id)
            dependents.setdefault(task_id, set())
            task_dir = self.project.exp_dir / task_id
            if not self._task_completed_successfully(task_dir, task, cache_context):
                rerun_roots.add(task_id)
            for dep in task.get("dependencies", []) or []:
                dep_id = str(dep).strip()
                if dep_id:
                    dependents.setdefault(dep_id, set()).add(task_id)

        rerun_ids = set(rerun_roots)
        queue = list(rerun_roots)
        while queue:
            current = queue.pop()
            for dependent in dependents.get(current, set()):
                if dependent not in rerun_ids:
                    rerun_ids.add(dependent)
                    queue.append(dependent)

        if rerun_ids:
            self.logger.info("Experiment resume plan — rerunning tasks: %s", ", ".join(sorted(rerun_ids)))
        else:
            self.logger.info("Experiment resume plan — all tasks already completed successfully")
        return {task_id for task_id in task_ids if task_id in rerun_ids}

    @staticmethod
    def _external_execution_spec(task: dict[str, Any]) -> dict[str, Any] | None:
        execution = task.get("execution")
        spec: dict[str, Any] = dict(execution) if isinstance(execution, dict) else {}
        kind = str(spec.get("kind") or task.get("executor") or task.get("execution_kind") or "").strip()
        has_command = bool(spec.get("command") or spec.get("commands") or task.get("command") or task.get("commands"))
        if kind not in {"external_command", "shell_command", "command"} and not has_command:
            return None
        if kind == "python" and not has_command:
            return None
        for key in ("repository", "repo", "repo_id", "working_dir", "command", "commands", "artifact_globs"):
            if key in task and key not in spec:
                spec[key] = task[key]
        spec.setdefault("kind", kind or "external_command")
        return spec

    @staticmethod
    def _coerce_command_entries(raw_commands: Any) -> list[dict[str, Any]]:
        if raw_commands is None:
            return []
        if isinstance(raw_commands, (str, dict)):
            raw_items = [raw_commands]
        elif isinstance(raw_commands, list):
            raw_items = raw_commands
        else:
            return []

        entries: list[dict[str, Any]] = []
        for item in raw_items:
            if isinstance(item, str):
                command = item.strip()
                if command:
                    entries.append({"command": command, "required": True})
            elif isinstance(item, dict):
                command = str(item.get("command") or "").strip()
                if command:
                    entry = dict(item)
                    entry["command"] = command
                    entry["required"] = bool(item.get("required", True))
                    entries.append(entry)
        return entries

    def _normalize_success_returncodes(self, raw_value: Any, *, command: str = "") -> list[int]:
        if raw_value is None:
            return [0]
        if isinstance(raw_value, bool):
            return [int(raw_value)]
        if isinstance(raw_value, int):
            return [raw_value]
        if isinstance(raw_value, str):
            codes = [int(match.group(0)) for match in re.finditer(r"-?\d+", raw_value)]
            if codes:
                return sorted(set(codes))
            lowered = raw_value.lower()
            if "nonzero" in lowered and ("finding" in lowered or "scanner" in lowered):
                return [0, 1]
            self.logger.warning(
                "Ignoring invalid success_returncodes for external command %r: %r; defaulting to [0]",
                command,
                raw_value,
            )
            return [0]
        if isinstance(raw_value, (list, tuple, set)):
            codes: list[int] = []
            for item in raw_value:
                item_codes = self._normalize_success_returncodes(item, command=command)
                if item_codes == [0] and item not in (0, "0"):
                    continue
                codes.extend(item_codes)
            return sorted(set(codes)) or [0]
        self.logger.warning(
            "Ignoring invalid success_returncodes for external command %r: %r; defaulting to [0]",
            command,
            raw_value,
        )
        return [0]

    def _resolve_external_repository(self, spec: dict[str, Any]) -> tuple[str, Path, dict[str, Any]]:
        repo_id = str(spec.get("repository") or spec.get("repo") or spec.get("repo_id") or "").strip()
        if not repo_id:
            raise ValueError("External command task must specify execution.repository")

        repos = configured_external_repositories(self.cfg)
        if repo_id not in repos:
            raise ValueError(f"External repository is not configured: {repo_id}")

        repo_cfg = repos[repo_id]
        raw_path = str(repo_cfg.get("path") or "").strip()
        if not raw_path:
            raise ValueError(f"External repository {repo_id} has no configured path")
        repo_path = Path(raw_path).expanduser()
        if not repo_path.is_absolute():
            repo_path = repo_root() / repo_path
        repo_path = repo_path.resolve()
        if not repo_path.is_dir():
            raise FileNotFoundError(f"External repository {repo_id} does not exist: {repo_path}")
        return repo_id, repo_path, repo_cfg

    @staticmethod
    def _resolve_external_workdir(repo_path: Path, spec: dict[str, Any]) -> Path:
        raw_workdir = str(spec.get("working_dir") or ".").strip() or "."
        if Path(raw_workdir).is_absolute():
            raise ValueError("External command working_dir must be relative to the configured repository")
        workdir = (repo_path / raw_workdir).resolve()
        if repo_path != workdir and repo_path not in workdir.parents:
            raise ValueError("External command working_dir escapes the configured repository")
        if not workdir.is_dir():
            raise FileNotFoundError(f"External command working_dir does not exist: {workdir}")
        return workdir

    @staticmethod
    def _external_argv(command: str) -> list[str]:
        tokens = shlex.split(command, posix=os.name != "nt")
        if os.name == "nt":
            return [token[1:-1] if token[:1] in ("'", '"') and token[-1:] == token[:1] else token
                    for token in tokens]
        return tokens

    @classmethod
    def _command_uses_shell_features(cls, command: str) -> bool:
        try:
            tokens = cls._external_argv(command)
        except ValueError:
            return True
        if not tokens:
            return True
        shell_tokens = {"&&", "||", ";", "|", ">", ">>", "<", "$(", "`"}
        return any(token in shell_tokens for token in tokens) or any(token in command for token in ("\n", "\r"))

    @staticmethod
    def _validate_external_command(command: str, repo_cfg: dict[str, Any]) -> None:
        normalized = " ".join(command.strip().split())
        if not normalized:
            raise ValueError("External command is empty")
        if ExperimentAgent._command_uses_shell_features(normalized):
            raise ValueError(f"External command must be a single argv command without shell operators: {normalized}")

        blocked_patterns = list(EXTERNAL_COMMAND_BLOCKED_PATTERNS)
        blocked_patterns.extend(str(item) for item in repo_cfg.get("blocked_patterns", []) or [])
        lowered = f" {normalized.lower()} "
        for pattern in blocked_patterns:
            pattern_text = str(pattern).strip()
            if pattern_text and pattern_text.lower() in lowered:
                raise ValueError(f"External command contains blocked pattern `{pattern_text}`: {normalized}")

        allowed_prefixes = [str(item).strip() for item in repo_cfg.get("allowed_command_prefixes", []) or [] if str(item).strip()]
        if allowed_prefixes and not any(normalized.startswith(prefix) for prefix in allowed_prefixes):
            raise ValueError(
                "External command is not allowlisted for this repository: "
                f"{normalized}. Allowed prefixes: {allowed_prefixes}"
            )

    def _copy_external_artifacts(
        self,
        repo_path: Path,
        task_dir: Path,
        artifact_globs: list[str],
        *,
        max_file_bytes: int,
        max_total_bytes: int,
    ) -> list[str]:
        copied: list[str] = []
        copied_sources: set[Path] = set()
        total_bytes = 0
        dest_root = task_dir / "external_artifacts"

        for raw_pattern in artifact_globs:
            pattern = str(raw_pattern).strip()
            if not pattern or Path(pattern).is_absolute() or ".." in Path(pattern).parts:
                continue
            for src in sorted(repo_path.glob(pattern)):
                if not src.is_file():
                    continue
                try:
                    resolved = src.resolve()
                    if repo_path != resolved and repo_path not in resolved.parents:
                        continue
                    size = resolved.stat().st_size
                except OSError:
                    continue
                if resolved in copied_sources or size <= 0 or size > max_file_bytes:
                    continue
                if resolved.suffix.lower() not in EXTERNAL_ARTIFACT_SUFFIXES:
                    continue
                if total_bytes + size > max_total_bytes:
                    continue

                rel_src = resolved.relative_to(repo_path)
                dest = dest_root / rel_src
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(resolved, dest)
                copied_sources.add(resolved)
                total_bytes += size
                copied.append(self._relative_path(dest))
        return copied

    @staticmethod
    def _extract_json_payload_from_text(text: str) -> Any:
        """Extract the first JSON object/array embedded in tool output."""
        if not text:
            return None
        decoder = json.JSONDecoder()
        for start, char in enumerate(text):
            if char not in "{[":
                continue
            try:
                payload, _end = decoder.raw_decode(text[start:])
            except json.JSONDecodeError:
                continue
            return payload
        return None

    @staticmethod
    def _compact_external_json_payload(payload: Any, *, max_findings: int = 12) -> dict[str, Any]:
        if isinstance(payload, dict):
            summary: dict[str, Any] = {}
            stats = payload.get("stats")
            if isinstance(stats, dict):
                summary["stats"] = stats
            findings = payload.get("findings")
            if isinstance(findings, list):
                summary["finding_count"] = len(findings)
                compact_findings: list[dict[str, Any]] = []
                for finding in findings[:max_findings]:
                    if not isinstance(finding, dict):
                        continue
                    compact_findings.append(
                        {
                            key: finding.get(key)
                            for key in ("analyzer", "title", "severity", "category", "file", "line")
                            if finding.get(key) is not None
                        }
                    )
                if compact_findings:
                    summary["sample_findings"] = compact_findings
            for key in ("summary", "metrics", "counts", "verdict", "status"):
                value = payload.get(key)
                if value is not None and key not in summary:
                    summary[key] = value
            if not summary:
                summary["top_level_keys"] = sorted(str(key) for key in payload.keys())[:20]
            return summary
        if isinstance(payload, list):
            return {
                "item_count": len(payload),
                "sample_items": payload[: min(max_findings, len(payload))],
            }
        return {"value": payload}

    @staticmethod
    def _build_external_command_summary(command_records: list[dict[str, Any]]) -> dict[str, Any]:
        summaries = [
            record.get("stdout_json_summary")
            for record in command_records
            if isinstance(record.get("stdout_json_summary"), dict)
        ]
        if not summaries:
            return {}

        scanner_stats = [summary.get("stats") for summary in summaries if isinstance(summary.get("stats"), dict)]
        sample_findings: list[dict[str, Any]] = []
        for summary in summaries:
            findings = summary.get("sample_findings")
            if isinstance(findings, list):
                sample_findings.extend(finding for finding in findings if isinstance(finding, dict))

        payload: dict[str, Any] = {
            "json_payload_count": len(summaries),
        }
        if scanner_stats:
            first_stats = scanner_stats[0]
            payload["scanner_stats"] = first_stats
            payload["scanner_total_findings"] = first_stats.get("total_findings")
            payload["scanner_files_scanned"] = first_stats.get("files_scanned")
            payload["scanner_analyzers_run"] = first_stats.get("analyzers_run")
            payload["scanner_by_severity"] = first_stats.get("by_severity")
            payload["scanner_by_analyzer"] = first_stats.get("by_analyzer")
        if sample_findings:
            payload["sample_findings"] = sample_findings[:12]
        return payload

    def _execute_external_command_task(
        self,
        task: dict[str, Any],
        spec: dict[str, Any],
        task_dir: str,
        *,
        events_rel_path: str | None = None,
        task_position: int | None = None,
        task_count: int | None = None,
    ) -> bool:
        task_dir_path = Path(task_dir)
        task_dir_path.mkdir(parents=True, exist_ok=True)
        rel_task_dir = self._relative_path(task_dir_path)
        started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

        commands = self._coerce_command_entries(spec.get("commands") or spec.get("command"))
        if not commands:
            raise ValueError("External command task must provide execution.commands or execution.command")

        repo_id, repo_path, repo_cfg = self._resolve_external_repository(spec)
        workdir = self._resolve_external_workdir(repo_path, spec)
        timeout_default = int(spec.get("timeout_seconds") or self.executor.timeout)

        self._append_task_event(
            events_rel_path,
            "external_task_started",
            task=task,
            task_dir=rel_task_dir,
            task_index=task_position,
            task_count=task_count,
            repository=repo_id,
            workdir=str(workdir),
            command_count=len(commands),
        )
        task_dir_path.joinpath("status.json").write_text(
            json.dumps(
                {
                    "status": "running",
                    "executor": "external_command",
                    "repository": repo_id,
                    "started_at": started_at,
                }
            ),
            encoding="utf-8",
        )

        command_records: list[dict[str, Any]] = []
        required_failure = False
        for index, command_entry in enumerate(commands, start=1):
            command = str(command_entry["command"])
            required = bool(command_entry.get("required", True))
            timeout = int(command_entry.get("timeout_seconds") or timeout_default)
            success_returncodes = command_entry.get("success_returncodes")
            if success_returncodes is None:
                success_returncodes = spec.get("success_returncodes")
            success_returncodes = self._normalize_success_returncodes(success_returncodes, command=command)
            record: dict[str, Any] = {
                "index": index,
                "command": command,
                "required": required,
                "timeout_seconds": timeout,
                "success_returncodes": success_returncodes,
            }
            try:
                self._validate_external_command(command, repo_cfg)
                argv = self._external_argv(command)
                proc = subprocess.run(
                    argv,
                    cwd=workdir,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                )
                stdout_path = task_dir_path / f"command_{index:02d}_stdout.txt"
                stderr_path = task_dir_path / f"command_{index:02d}_stderr.txt"
                stdout_path.write_text(proc.stdout, encoding="utf-8", errors="ignore")
                stderr_path.write_text(proc.stderr, encoding="utf-8", errors="ignore")
                command_success = proc.returncode in success_returncodes
                stdout_json = self._extract_json_payload_from_text(proc.stdout)
                record.update(
                    {
                        "returncode": proc.returncode,
                        "success": command_success,
                        "stdout_path": self._relative_path(stdout_path),
                        "stderr_path": self._relative_path(stderr_path),
                    }
                )
                if stdout_json is not None:
                    record["stdout_json_summary"] = self._compact_external_json_payload(stdout_json)
                if not command_success and required:
                    required_failure = True
            except subprocess.TimeoutExpired as exc:
                stdout_path = task_dir_path / f"command_{index:02d}_stdout.txt"
                stderr_path = task_dir_path / f"command_{index:02d}_stderr.txt"
                stdout_path.write_text(exc.stdout or "", encoding="utf-8", errors="ignore")
                stderr_path.write_text(exc.stderr or "Timed out", encoding="utf-8", errors="ignore")
                record.update(
                    {
                        "returncode": -1,
                        "success": False,
                        "timed_out": True,
                        "stdout_path": self._relative_path(stdout_path),
                        "stderr_path": self._relative_path(stderr_path),
                    }
                )
                if required:
                    required_failure = True
            except Exception as exc:
                stderr_path = task_dir_path / f"command_{index:02d}_stderr.txt"
                stderr_path.write_text(str(exc), encoding="utf-8")
                record.update(
                    {
                        "returncode": -1,
                        "success": False,
                        "error": str(exc)[:500],
                        "stderr_path": self._relative_path(stderr_path),
                    }
                )
                if required:
                    required_failure = True
            command_records.append(record)

        artifact_globs = list(spec.get("artifact_globs") or repo_cfg.get("artifact_globs") or [])
        max_file_bytes = int(spec.get("artifact_max_file_bytes") or repo_cfg.get("artifact_max_file_bytes") or 5_000_000)
        max_total_bytes = int(spec.get("artifact_max_total_bytes") or repo_cfg.get("artifact_max_total_bytes") or 25_000_000)
        copied_artifacts = self._copy_external_artifacts(
            repo_path,
            task_dir_path,
            [str(item) for item in artifact_globs],
            max_file_bytes=max_file_bytes,
            max_total_bytes=max_total_bytes,
        )

        success = not required_failure
        manifest = {
            "executor": "external_command",
            "repository": repo_id,
            "repository_path": str(repo_path),
            "working_dir": str(workdir),
            "started_at": started_at,
            "completed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "success": success,
            "commands": command_records,
            "artifact_globs": artifact_globs,
            "copied_artifacts": copied_artifacts,
        }
        manifest_path = task_dir_path / "external_command_manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        (task_dir_path / "stdout.txt").write_text(
            "\n".join(
                f"[command {record['index']}] {record['command']} -> {record.get('returncode')}"
                for record in command_records
            ),
            encoding="utf-8",
        )
        stderr_preview = "\n".join(
            str(record.get("error") or "")
            for record in command_records
            if not record.get("success")
        ).strip()
        (task_dir_path / "stderr.txt").write_text(stderr_preview, encoding="utf-8")
        external_command_summary = self._build_external_command_summary(command_records)
        results_payload = {
            "success": success,
            "status": "success" if success else "failed",
            "executor": "external_command",
            "repository": repo_id,
            "command_count": len(command_records),
            "successful_command_count": len([record for record in command_records if record.get("success")]),
            "required_failure_count": len(
                [record for record in command_records if record.get("required") and not record.get("success")]
            ),
            "artifact_count": len(copied_artifacts),
            "artifact_paths": copied_artifacts,
            "manifest_path": self._relative_path(manifest_path),
        }
        if external_command_summary:
            results_payload["external_command_summary"] = external_command_summary
            for key, value in external_command_summary.items():
                if key.startswith("scanner_") or key == "sample_findings":
                    results_payload[key] = value
        atomic_write_json(task_dir_path / "results.json", results_payload)
        (task_dir_path / "status.json").write_text(
            json.dumps(
                {
                    "status": "running" if success else "failed",
                    "executor": "external_command",
                    "repository": repo_id,
                    "completed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "results_path": self._relative_path(task_dir_path / "results.json"),
                    "manifest_path": self._relative_path(manifest_path),
                    "last_error": "" if success else stderr_preview[:500],
                }
            ),
            encoding="utf-8",
        )
        self._append_task_event(
            events_rel_path,
            "external_task_completed" if success else "external_task_failed",
            task=task,
            task_dir=rel_task_dir,
            task_index=task_position,
            task_count=task_count,
            repository=repo_id,
            artifact_count=len(copied_artifacts),
            command_count=len(command_records),
            required_failure_count=results_payload["required_failure_count"],
            manifest_path=self._relative_path(manifest_path),
        )
        return success

    def _execute_task(
        self,
        task: dict,
        task_dir: str,
        model_override: str | None = None,
        backend_override: str | None = None,
        events_rel_path: str | None = None,
        task_position: int | None = None,
        task_count: int | None = None,
        cache_context: dict | None = None,
    ) -> bool:
        cache_context = cache_context or {}
        task_dir_path = Path(task_dir)
        task_dir_path.mkdir(parents=True, exist_ok=True)
        receipt_path = self._receipt_path(task_dir_path)
        pending_path = self._pending_outputs_path(task_dir_path)
        outputs = self._required_outputs(task)
        self._reset_task_publication(task_dir_path, outputs)
        external_spec = self._external_execution_spec(task)
        if external_spec is not None:
            try:
                if self.executor.backend == "docker":
                    raise ValueError("External repository commands require execution.backend=trusted_host.")
                atomic_write_json(task_dir_path / "status.json", {"status": "running", "executor": "external_command"})
                success = self._execute_external_command_task(
                    task,
                    external_spec,
                    task_dir,
                    events_rel_path=events_rel_path,
                    task_position=task_position,
                    task_count=task_count,
                )
                if success:
                    external_status = self._read_json_if_exists(task_dir_path / "status.json")
                    self._commit_task_result(task_dir_path, task, cache_context, status_fields=external_status)
                return success
            except Exception as exc:
                if receipt_path.exists():
                    raise
                self._record_external_task_setup_failure(
                    task,
                    task_dir,
                    exc,
                    events_rel_path=events_rel_path,
                    task_position=task_position,
                    task_count=task_count,
                )
                return False

        max_retries = self.executor.max_retries
        last_error = ""
        task_id = str(task.get("id", "")).strip()
        rel_task_dir = self._relative_path(task_dir_path)
        last_attempt_dir = None
        last_returncode = None

        for attempt in range(1, max_retries + 1):
            attempt_dir = Path(tempfile.mkdtemp(prefix=".ara-attempt-", dir=task_dir_path.parent))
            last_attempt_dir = self._relative_path(attempt_dir)
            last_returncode = None
            publishing = {}
            self.logger.info("Attempt %d/%d for %s", attempt, max_retries, task["id"])
            self._append_task_event(
                events_rel_path,
                "task_attempt_started",
                task=task,
                task_dir=rel_task_dir,
                task_index=task_position,
                task_count=task_count,
                attempt=attempt,
                max_attempts=max_retries,
            )
            atomic_write_json(task_dir_path / "status.json", {
                "status": "running", "attempt": attempt, "attempt_workspace": last_attempt_dir,
                "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "last_error": self._trim_text(last_error, 500),
            })
            try:
                code = self._generate_code(
                    task,
                    last_error,
                    model_override=model_override,
                    backend_override=backend_override,
                    work_dir=str(attempt_dir),
                )

                script_path = str((attempt_dir / "run.py").resolve())
                Path(script_path).write_text(code, encoding="utf-8")

                if self.executor.backend == "docker":
                    input_files = self._input_files(task)
                    split = task.get("dataset_split")
                    private_labels = dataset_split_files(self.project.root, split)["test"] if split is not None else None
                    input_hashes = {
                        path.resolve().relative_to(self.project.root.resolve()).as_posix(): file_digest(path)
                        for path in input_files
                    }
                    result = self.executor.run_script(
                        script_path, work_dir=str(attempt_dir), sandbox_root=self.project.root,
                        input_files=input_files,
                        private_label_file=private_labels,
                        output_files=outputs if task.get("required_output_files") else None,
                    )
                else:
                    input_hashes = None
                    result = self.executor.run_script(script_path, work_dir=str(attempt_dir))
                last_returncode = result.returncode
                task_dir_path.joinpath("stdout.txt").write_text(result.stdout, encoding="utf-8")
                task_dir_path.joinpath("stderr.txt").write_text(result.stderr, encoding="utf-8")

                if result.success:
                    generated = []
                    for path in attempt_dir.rglob("*"):
                        relative = path.relative_to(attempt_dir)
                        if relative.as_posix() in {"status.json", "stdout.txt", "stderr.txt"}:
                            continue
                        if any(part.startswith(".") for part in relative.parts) or path.is_symlink():
                            continue
                        if path.is_file() and path.stat().st_size > 0:
                            generated.append(relative.as_posix())
                    prepared_receipt = self._task_receipt(attempt_dir, task, cache_context, extra_outputs=generated)
                    if input_hashes is not None and input_hashes != prepared_receipt["inputs"]:
                        raise ValueError("Experiment inputs changed while the container was running.")
                    publishing = prepared_receipt["artifacts"]
                    atomic_write_json(pending_path, list(publishing))
                    self._publish_attempt(attempt_dir, task_dir_path, publishing)
                    self._commit_task_result(
                        task_dir_path, task, cache_context, attempt=attempt, prepared_receipt=prepared_receipt,
                    )
                    pending_path.unlink(missing_ok=True)
                    self._append_task_event(
                        events_rel_path,
                        "task_attempt_succeeded",
                        task=task,
                        task_dir=rel_task_dir,
                        task_index=task_position,
                        task_count=task_count,
                        attempt=attempt,
                        max_attempts=max_retries,
                        verified_metric_count=len(prepared_receipt["verified_metrics"]),
                        status_path=f"{rel_task_dir}/status.json",
                        script_path=f"{rel_task_dir}/run.py",
                        results_path=f"{rel_task_dir}/results.json",
                    )
                    shutil.rmtree(attempt_dir, ignore_errors=True)
                    return True

                failure_kind = "timeout" if result.timed_out else "runtime_error"
                last_error = result.stderr[-2000:] if result.stderr else f"Process exited with code {result.returncode}"
                self.logger.warning(
                    "Task %s attempt %d failed: %s",
                    task["id"], attempt, last_error[:200],
                )
                self._append_task_event(
                    events_rel_path,
                    "task_attempt_failed",
                    task=task,
                    task_dir=rel_task_dir,
                    task_index=task_position,
                    task_count=task_count,
                    attempt=attempt,
                    max_attempts=max_retries,
                    failure_kind=failure_kind,
                    returncode=result.returncode,
                    attempt_workspace=last_attempt_dir,
                    error_preview=self._trim_text(last_error, 500),
                    status_path=f"{rel_task_dir}/status.json",
                    stderr_path=f"{rel_task_dir}/stderr.txt",
                )
            except Exception as exc:
                if publishing:
                    if receipt_path.exists():
                        raise
                    self._archive_previous_outputs(task_dir_path, set(publishing))
                    pending_path.unlink(missing_ok=True)
                last_error = str(exc)[:2000] or "Unknown error"
                task_dir_path.joinpath("stderr.txt").write_text(last_error, encoding="utf-8")
                self.logger.warning(
                    "Task %s attempt %d raised an exception before completion: %s",
                    task["id"], attempt, last_error[:200],
                )
                self._append_task_event(
                    events_rel_path,
                    "task_attempt_failed",
                    task=task,
                    task_dir=rel_task_dir,
                    task_index=task_position,
                    task_count=task_count,
                    attempt=attempt,
                    max_attempts=max_retries,
                    failure_kind="exception",
                    attempt_workspace=last_attempt_dir,
                    error_preview=self._trim_text(last_error, 500),
                    status_path=f"{rel_task_dir}/status.json",
                    stderr_path=f"{rel_task_dir}/stderr.txt",
                )

        atomic_write_json(task_dir_path / "status.json", {
            "status": "failed", "attempts": max_retries, "attempt_workspace": last_attempt_dir,
            "returncode": last_returncode,
            "completed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "last_error": last_error[:500],
        })
        self._append_task_event(
            events_rel_path,
            "task_terminal_failure",
            task=task,
            task_dir=rel_task_dir,
            task_index=task_position,
            task_count=task_count,
            attempts=max_retries,
            error_preview=self._trim_text(last_error, 500),
            status_path=f"{rel_task_dir}/status.json",
            stderr_path=f"{rel_task_dir}/stderr.txt",
        )
        return False

    @staticmethod
    def _archive_previous_outputs(task_dir: Path, outputs: set[str]) -> None:
        archive_dir = None
        for name in sorted(outputs):
            artifact = Path(name)
            if artifact.is_absolute() or artifact.drive or any(piece.startswith(".") for piece in artifact.parts):
                raise ValueError(f"Invalid experiment output file: {name}")
            previous = task_dir / artifact
            if not previous.parent.resolve().is_relative_to(task_dir.resolve()):
                raise ValueError(f"Invalid experiment output directory: {previous.parent}")
            if previous.is_file() or previous.is_symlink():
                if archive_dir is None:
                    archive_dir = Path(tempfile.mkdtemp(prefix=".ara-previous-", dir=task_dir))
                archive = archive_dir / artifact
                archive.parent.mkdir(parents=True, exist_ok=True)
                previous.replace(archive)

    @staticmethod
    def _publish_attempt(attempt_dir: Path, task_dir: Path, artifacts: dict[str, str]) -> None:
        for relative, digest in artifacts.items():
            source = attempt_dir / relative
            target = task_dir / relative
            if not target.resolve().is_relative_to(task_dir.resolve()):
                raise ValueError(f"Invalid experiment output path: {relative}")
            target.parent.mkdir(parents=True, exist_ok=True)
            source.replace(target)
            if file_digest(target) != digest:
                raise ValueError(f"Experiment output changed during publication: {relative}")

    def _record_external_task_setup_failure(
        self,
        task: dict[str, Any],
        task_dir: str,
        exc: Exception,
        *,
        events_rel_path: str | None = None,
        task_position: int | None = None,
        task_count: int | None = None,
    ) -> None:
        task_dir_path = Path(task_dir)
        task_dir_path.mkdir(parents=True, exist_ok=True)
        rel_task_dir = self._relative_path(task_dir_path)
        error = str(exc) or exc.__class__.__name__
        stderr_path = task_dir_path / "stderr.txt"
        stderr_path.write_text(error, encoding="utf-8")
        status_payload = {
            "status": "failed",
            "executor": "external_command",
            "failure_kind": "setup_error",
            "completed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "last_error": error[:500],
            "stderr_path": self._relative_path(stderr_path),
        }
        (task_dir_path / "status.json").write_text(
            json.dumps(status_payload, ensure_ascii=False),
            encoding="utf-8",
        )
        (task_dir_path / "results.json").write_text(
            json.dumps(
                {
                    "success": False,
                    "status": "failed",
                    "executor": "external_command",
                    "failure_kind": "setup_error",
                    "error": error[:1000],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        self._append_task_event(
            events_rel_path,
            "external_task_setup_failed",
            task=task,
            task_dir=rel_task_dir,
            task_index=task_position,
            task_count=task_count,
            failure_kind="setup_error",
            error_preview=self._trim_text(error, 500),
            status_path=f"{rel_task_dir}/status.json",
            stderr_path=f"{rel_task_dir}/stderr.txt",
        )

    def _runtime_probe_packages(self, task: dict[str, Any]) -> list[str]:
        packages = list(self.executor.compatibility_probe_packages)
        task_blob = json.dumps(task, ensure_ascii=False).lower()
        keyword_map = {
            "transformer": "transformers",
            "distilbert": "transformers",
            "gpt": "transformers",
            "tokenizer": "transformers",
            "dataset": "datasets",
            "accelerate": "accelerate",
            "peft": "peft",
            "lora": "peft",
            "torch": "torch",
            "openml": "openml",
            "sklearn": "scikit-learn",
            "scikit": "scikit-learn",
            "pandas": "pandas",
            "numpy": "numpy",
        }
        for marker, package in keyword_map.items():
            if marker in task_blob and package not in packages:
                packages.append(package)
        return packages

    def _build_runtime_compatibility_context(self, task: dict[str, Any], work_dir: str | None = None) -> str:
        runtime_packages = self._runtime_probe_packages(task)
        runtime_info = self.executor.describe_runtime_environment(runtime_packages, work_dir=work_dir)
        lines = [
            "LOCAL RUNTIME ENVIRONMENT (detected from the exact Python interpreter that will run this script):",
            f"- python_bin: {runtime_info.get('python_bin', 'unknown')}",
            f"- python_version: {runtime_info.get('python_version', 'unknown')}",
        ]

        package_entries = runtime_info.get("packages", {}) or {}
        if package_entries:
            lines.append("- detected package versions:")
            for requirement, entry in package_entries.items():
                version = entry.get("version") or "MISSING"
                status = "ok" if entry.get("satisfied") else "check"
                lines.append(f"  - {requirement} -> installed={version} status={status}")

        signatures = runtime_info.get("signatures", {}) or {}
        if signatures:
            lines.append("- detected API signatures:")
            for target, signature in signatures.items():
                lines.append(f"  - {target}: {signature}")

        lines.extend(
            [
                "Compatibility rules:",
                "- Before using non-trivial library APIs, inspect the locally installed version and available signatures in code (for example with `import inspect`, `import importlib.metadata as md`, and `inspect.signature(...)`).",
                "- Do not use kwargs not supported by the detected local version.",
                "- If an API differs by version, branch on the detected version/signature or choose the safe subset supported locally.",
                "- If a required package is missing or version-mismatched, fail clearly or degrade gracefully instead of assuming the newest API.",
            ]
        )
        return "\n".join(lines)

    def _generate_code(
        self,
        task: dict,
        last_error: str = "",
        model_override: str | None = None,
        backend_override: str | None = None,
        work_dir: str | None = None,
    ) -> str:
        last_error_lower = last_error.lower()
        minimal_mode = "timed out after 300 seconds" in last_error_lower or "timed out" in last_error_lower
        context = self._compact_task_context(task, minimal_mode=minimal_mode)

        special_clause = ""
        if not task.get("metric_checks") and self._should_use_openml_curated_template(task, last_error_lower):
            template_path = Path(__file__).resolve().parents[1] / "templates_openml_curated_task01.py"
            return template_path.read_text(encoding="utf-8")

        if last_error:
            context += f"""

PREVIOUS ATTEMPT FAILED with this error:
{self._trim_text(last_error, 600)}

Fix the code to avoid this error. Do not repeat the same mistake."""

        runtime_context = self._build_runtime_compatibility_context(task, work_dir=work_dir)

        schema_context = ""
        task_name_blob = f"{task.get('name', '')} {task.get('description', '')}".lower()
        if (
            "analysis" in task_name_blob
            or "figure" in task_name_blob
            or "summary" in task_name_blob
            or "plot" in task_name_blob
            or "keyerror" in last_error_lower
        ):
            schema_context = self._dependency_schema_context(task)

        res = self.cfg.get("resources", {})
        gpu_cfg = res.get("gpu", {})
        gpu_guidance = ""
        if gpu_cfg.get("available", False):
            gpu_name = gpu_cfg.get("name", "Unknown GPU")
            gpu_mem = float(gpu_cfg.get("memory_gb", 12) or 12)
            gpu_fraction = float(gpu_cfg.get("max_memory_fraction", res.get("max_gpu_memory_fraction", 1.0)) or 1.0)
            gpu_budget_gb = min(float(res.get("max_gpu_memory_gb", gpu_mem) or gpu_mem), gpu_mem * gpu_fraction)
            gpu_util_limit = gpu_cfg.get("max_utilization_percent", "unbounded")
            max_train_min = gpu_cfg.get("max_training_minutes", 30)
            gpu_guidance = f"""
GPU AVAILABLE: {gpu_name} with {gpu_mem:g}GB VRAM
When the task involves model training or fine-tuning:
- Use HuggingFace transformers, datasets, and accelerate libraries
- Prefer small models: GPT-2 (124M), TinyLlama-1.1B, Qwen2.5-0.5B, distilbert, etc.
- Use PEFT/LoRA (from peft library) for parameter-efficient fine-tuning
- Use 4-bit/8-bit quantization via bitsandbytes if the model is >1B parameters
- Treat {gpu_budget_gb:.1f}GB VRAM ({gpu_fraction:.0%} of the GPU) as the hard ARA budget
- Avoid batch sizes or model choices that sustain full GPU usage; target ≤{gpu_util_limit}% GPU utilization when practical
- Limit training to {max_train_min} minutes max (set max_steps or check elapsed time)
- Limit dataset to ≤10,000 training examples
- Use torch.cuda.is_available() to select device
- Use accelerate for GPU memory management
- Save checkpoints and metrics at the end of training"""

        brevity_clause = ""
        if minimal_mode:
            brevity_clause = """
- PREVIOUS CODE GENERATION TIMED OUT: return the SHORTEST viable script
- Prefer <=140 lines of code
- Avoid classes, long comments, and unnecessary helper functions
- Reuse existing CSV/JSON artifacts instead of rebuilding full pipelines
- Skip optional plotting or extra analysis unless required by success criteria
"""

        codegen_via_workspace_file = (
            getattr(self.llm, "backend", None) in ("codex-cli", "openai-subscription")
            and bool(work_dir)
        )
        output_instruction = "Output ONLY the Python code, no markdown fences."
        llm_kwargs: dict[str, Any] = {
            "system": SYSTEM_PROMPT,
            "model_override": model_override,
            "backend_override": backend_override,
        }
        if codegen_via_workspace_file:
            output_instruction = (
                "Write the complete Python source code into `run.py` in the current working directory. "
                "Do not put explanatory prose inside that file, and do not modify unrelated files."
            )
            generated_script_path = Path(work_dir) / "run.py"
            try:
                generated_script_path.unlink()
            except FileNotFoundError:
                pass
            llm_kwargs.update(
                {
                    "sandbox_override": "workspace-write",
                    "workdir_override": work_dir,
                    "output_file_path": "run.py",
                }
            )
        else:
            llm_kwargs.update(
                {
                    "sandbox_override": "read-only",
                    "output_schema": CODE_OUTPUT_SCHEMA,
                }
            )

        checks = metric_checks(task.get("metric_checks", []))
        if checks:
            context += "\nIndependent metric checks: " + json.dumps(checks, ensure_ascii=False)
            context += (
                "\nWrite each reported metric as a full-precision number at its result_key in results.json. "
                "Export all evaluation rows to the specified CSV with columns actual,predicted. "
                "Use accuracy as a fraction, mae as mean absolute error, and rmse as root mean squared error."
            )
            if split := task.get("dataset_split"):
                context += (
                    "\nThe fixed dataset_split is " + json.dumps(split) +
                    ". Preserve its sample IDs and seed. Train only on the train split, "
                    "evaluate on the test split, and export one id,predicted row per test sample. "
                    "The sandbox removes the actual column from the test CSV."
                )
        prompt = f"""{context}

{self.stage_skill_context()}

Write a complete, self-contained Python script for this task.
Requirements:
- The script should be runnable with `python run.py` from the task directory
- Save all results/outputs to the current directory (use relative paths)
- Record output references relative to the task, since the execution directory is temporary
- Save key metrics to a file called `results.json`
- If the task uncovers a genuinely surprising negative result, contradiction, subgroup reversal, or broken assumption that could seed a future paper, save it to `research_seed.json` (single object) or `research_seeds.json` (list of objects)
- Research seed objects should use fields such as: `title`, `summary`, `seed_type`, `trigger`, `follow_up_questions`, `tags`, `confidence`, and `evidence_paths`
- You may also embed `research_seed` or `research_seeds` inside `results.json`
- Do not invent seed files unless there is a real observation worth preserving
- Print progress to stdout, but make logging robust to closed pipes: define a safe print helper that ignores `BrokenPipeError`
- Handle errors gracefully
- If the script needs the project root, derive it deterministically from `Path(__file__).resolve()` instead of guessing from cwd
- Use only standard library + common packages (numpy, pandas, matplotlib, scikit-learn, torch, transformers, datasets, peft, accelerate)
- Keep it simple and focused — no unnecessary complexity
- Before indexing any artifact columns or JSON keys, inspect the real schema first and derive available metric columns dynamically
- Never assume a preferred metric column (for example `risk_at_cov_0.90`) exists without checking; if absent, select from available columns or skip that sub-analysis cleanly
- When merging DataFrames with overlapping metric columns, set explicit suffixes or rename columns before the merge, then reference the resolved names that actually exist
- For families of metrics such as `risk_at_cov_*`, `coverage_*`, `threshold_*`, or `delta_*`, discover matching columns by prefix and sort them instead of hard-coding a fixed list when possible
{special_clause}{brevity_clause}{gpu_guidance}
{schema_context}

{runtime_context}
{output_instruction}"""

        code_response = self.llm_chat(prompt, **llm_kwargs)
        code = self._extract_python_code_payload(code_response)
        code = self._sanitize_generated_code(code)
        if not code.strip():
            raise ValueError("Generated code payload was empty after sanitization")
        if "__ara_orig_print" not in code:
            code = self._prepend_print_guard(code)
        try:
            ast.parse(code)
        except SyntaxError as exc:
            raise ValueError(
                f"Generated output is not valid Python after sanitization (line {exc.lineno}: {exc.msg})"
            ) from exc
        return code

    def _should_use_openml_curated_template(self, task: dict[str, Any], last_error_lower: str) -> bool:
        task_blob = json.dumps(task, ensure_ascii=False).lower()
        if "openml" not in task_blob:
            return False

        if "412" in last_error_lower or "precondition failed" in last_error_lower:
            return True

        task_context = " ".join(
            [
                str(task.get("id", "")),
                str(task.get("name", "")),
                str(task.get("description", "")),
                " ".join(str(item) for item in task.get("inputs", []) or []),
                " ".join(str(item) for item in task.get("outputs", []) or []),
                str(task.get("success_criteria", "")),
            ]
        ).lower()

        markers = (
            "curation",
            "split generation",
            "benchmark assembly",
            "reproducible splits",
            "dataset manifest",
            "benchmark config",
            "benchmark suite",
            "selected dataset ids",
            "fixed repeated split",
            "train/calibration/test split",
        )
        return any(marker in task_context for marker in markers)

    def _install_packages(self, packages: list[str]) -> None:
        resolved = self.executor.normalize_package_specs(packages)
        resolved, skipped = self._filter_uninstallable_package_specs(resolved)
        if skipped:
            self.logger.info("Skipping stdlib/runtime package specs: %s", skipped)
        if not resolved:
            return
        self.logger.info("Installing packages: %s", resolved)
        result = self.executor.pip_install(resolved)
        if not result.success:
            self.logger.warning("Package install issues: %s", result.stderr[:500])

    @staticmethod
    def _filter_uninstallable_package_specs(packages: list[str]) -> tuple[list[str], list[str]]:
        stdlib_names = {name.lower() for name in getattr(sys, "stdlib_module_names", set())}
        runtime_names = {"python", "pip"}
        kept: list[str] = []
        skipped: list[str] = []
        for spec in packages:
            package_name = re.split(r"[<>=!~\[]", spec, maxsplit=1)[0].strip().lower()
            normalized = package_name.replace("-", "_")
            if package_name in runtime_names or normalized in stdlib_names:
                skipped.append(spec)
            else:
                kept.append(spec)
        return kept, skipped

    def _aggregate_results(self, completed_tasks: list[str]) -> dict[str, Any]:
        summary: dict[str, Any] = {"tasks": {}}
        for task_id in completed_tasks:
            results_file = self.project.exp_dir / task_id / "results.json"
            if results_file.exists():
                try:
                    data = json.loads(results_file.read_text(encoding="utf-8"))
                    summary["tasks"][task_id] = data
                except json.JSONDecodeError:
                    summary["tasks"][task_id] = {"error": "invalid JSON"}
            else:
                stdout_file = self.project.exp_dir / task_id / "stdout.txt"
                if stdout_file.exists():
                    summary["tasks"][task_id] = {
                        "note": "no results.json, see stdout",
                        "stdout_preview": stdout_file.read_text(encoding="utf-8")[:1000],
                    }
        return summary

    @staticmethod
    def _status_preview(status_payload: Any) -> dict[str, Any]:
        if not isinstance(status_payload, dict):
            return {}
        preview: dict[str, Any] = {}
        for key in ("status", "attempt", "attempts", "last_error", "completed_at", "started_at"):
            value = status_payload.get(key)
            if value not in (None, ""):
                preview[key] = value
        return preview

    def _resolve_execution_report_path(self, task_id_prefix: str, explicit_rel_path: str | None = None) -> str:
        if explicit_rel_path:
            return str(explicit_rel_path)
        prefix = str(task_id_prefix or "").strip("_")
        if prefix:
            return f"exp/{prefix}_execution_report.json"
        return "exp/execution_report.json"

    def _resolve_task_events_path(self, task_id_prefix: str, explicit_rel_path: str | None = None) -> str:
        if explicit_rel_path:
            return str(explicit_rel_path)
        prefix = str(task_id_prefix or "").strip("_")
        if prefix:
            return f"exp/{prefix}_task_events.jsonl"
        return "exp/task_events.jsonl"

    def _append_task_event(
        self,
        events_rel_path: str | None,
        event_type: str,
        *,
        task: dict[str, Any] | None = None,
        message: str | None = None,
        **details: Any,
    ) -> dict[str, Any]:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "event": event_type,
            "agent": self.name,
            "project_name": self.project.root.name,
        }
        if message:
            payload["message"] = message
        if task is not None:
            task_id = str(task.get("id", "")).strip()
            if task_id:
                payload["task_id"] = task_id
            task_name = str(task.get("name", "")).strip()
            if task_name:
                payload["task_name"] = task_name
            dependencies = [str(dep).strip() for dep in (task.get("dependencies") or []) if str(dep).strip()]
            if dependencies:
                payload["dependencies"] = dependencies
        for key, value in details.items():
            if value is not None:
                payload[key] = value
        if events_rel_path:
            self.project.append_jsonl(events_rel_path, payload)
        return payload

    def _build_task_execution_record(self, task: dict[str, Any], *, reused: bool) -> dict[str, Any]:
        task_id = str(task.get("id", "")).strip()
        task_dir = self.project.exp_dir / task_id
        status_path = task_dir / "status.json"
        stdout_path = task_dir / "stdout.txt"
        stderr_path = task_dir / "stderr.txt"
        results_path = task_dir / "results.json"
        script_path = task_dir / "run.py"
        status_payload = self._read_json_if_exists(status_path)
        stderr_preview = ""
        if stderr_path.exists():
            stderr_preview = stderr_path.read_text(encoding="utf-8", errors="ignore")[-1000:]
        return {
            "id": task_id,
            "name": task.get("name"),
            "type": task.get("type"),
            "dependencies": [str(dep) for dep in (task.get("dependencies") or [])],
            "reused": reused,
            "status": str((status_payload or {}).get("status") or "missing"),
            "status_preview": self._status_preview(status_payload),
            "has_results_json": results_path.exists(),
            "has_stdout": stdout_path.exists(),
            "has_stderr": stderr_path.exists(),
            "paths": {
                "task_dir": self._relative_path(task_dir),
                "script_path": self._relative_path(script_path),
                "status_path": self._relative_path(status_path),
                "results_path": self._relative_path(results_path),
                "stdout_path": self._relative_path(stdout_path),
                "stderr_path": self._relative_path(stderr_path),
            },
            "error_preview": self._trim_text(
                str((status_payload or {}).get("last_error") or stderr_preview or ""),
                600,
            ),
        }

    def _build_execution_report(
        self,
        *,
        plan_rel_path: str,
        summary_rel_path: str,
        task_events_rel_path: str,
        started_at: str,
        completed_tasks: list[str],
        failed_tasks: list[str],
        reused_tasks: list[str],
        rerun_task_ids: list[str],
        tasks: list[dict[str, Any]],
    ) -> dict[str, Any]:
        failed_set = set(failed_tasks)
        reused_set = set(reused_tasks)
        task_records = [
            self._build_task_execution_record(task, reused=str(task.get("id", "")).strip() in reused_set)
            for task in tasks
        ]
        failure_summaries = [
            {
                "id": record["id"],
                "name": record.get("name"),
                "status": record.get("status"),
                "error_preview": record.get("error_preview"),
                "status_path": record.get("paths", {}).get("status_path"),
                "stderr_path": record.get("paths", {}).get("stderr_path"),
            }
            for record in task_records
            if record["id"] in failed_set
        ]
        return {
            "project_name": self.project.root.name,
            "started_at": started_at,
            "completed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "plan_path": str(self.project.root / plan_rel_path),
            "summary_path": str(self.project.root / summary_rel_path),
            "task_events_path": str(self.project.root / task_events_rel_path),
            "task_count": len(tasks),
            "completed_task_count": len(completed_tasks),
            "failed_task_count": len(failed_tasks),
            "reused_task_count": len(reused_tasks),
            "executed_task_count": len([task_id for task_id in completed_tasks if task_id not in reused_set]) + len(failed_tasks),
            "completed_tasks": completed_tasks,
            "failed_tasks": failed_tasks,
            "reused_tasks": reused_tasks,
            "rerun_task_ids": rerun_task_ids,
            "failure_summaries": failure_summaries,
            "tasks": task_records,
        }

    @staticmethod
    def _coerce_seed_payload(payload: Any) -> list[dict[str, Any]]:
        if payload is None:
            return []
        if isinstance(payload, dict):
            return [payload]
        if isinstance(payload, list):
            coerced: list[dict[str, Any]] = []
            for item in payload:
                if isinstance(item, dict):
                    coerced.append(item)
                elif isinstance(item, str) and item.strip():
                    coerced.append({"summary": item.strip()})
            return coerced
        if isinstance(payload, str) and payload.strip():
            return [{"summary": payload.strip()}]
        return []

    @staticmethod
    def _read_json_if_exists(path: Path) -> Any:
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None

    def _relative_path(self, path: Path) -> str:
        try:
            return path.relative_to(self.project.root).as_posix()
        except Exception:
            return str(path)

    def _extract_results_summary_seed(self, task_id: str, results_payload: dict[str, Any]) -> list[dict[str, Any]]:
        if not isinstance(results_payload, dict):
            return []

        entries: list[dict[str, Any]] = []
        for key in EMBEDDED_SEED_KEYS:
            entries.extend(self._coerce_seed_payload(results_payload.get(key)))
        if entries:
            return entries

        summary = ""
        for key in RESULT_SUMMARY_KEYS:
            value = results_payload.get(key)
            if isinstance(value, str) and value.strip():
                summary = value.strip()
                break
        if not summary:
            return []

        follow_up_questions = results_payload.get("follow_up_questions") or results_payload.get("next_questions") or []
        if not isinstance(follow_up_questions, list):
            follow_up_questions = [str(follow_up_questions)]
        tags = results_payload.get("tags") or results_payload.get("seed_tags") or ["unexpected-result"]
        if not isinstance(tags, list):
            tags = [str(tags)]
        return [
            {
                "title": str(results_payload.get("observation_title") or f"Unexpected result in {task_id}"),
                "summary": summary,
                "seed_type": str(results_payload.get("seed_type") or "observation"),
                "trigger": str(results_payload.get("trigger") or "results_summary"),
                "follow_up_questions": [str(item) for item in follow_up_questions if str(item).strip()],
                "tags": [str(item) for item in tags if str(item).strip()],
                "confidence": str(results_payload.get("confidence") or "medium"),
            }
        ]

    def _extract_explicit_research_seeds(self, task_id: str, task_dir: Path) -> list[dict[str, Any]]:
        raw_entries: list[dict[str, Any]] = []
        evidence_paths: list[str] = []

        for filename in SEED_FILE_NAMES:
            seed_path = task_dir / filename
            payload = self._read_json_if_exists(seed_path)
            if payload is None:
                continue
            raw_entries.extend(self._coerce_seed_payload(payload))
            evidence_paths.append(self._relative_path(seed_path))

        results_path = task_dir / "results.json"
        results_payload = self._read_json_if_exists(results_path)
        if isinstance(results_payload, dict):
            raw_entries.extend(self._extract_results_summary_seed(task_id, results_payload))
            evidence_paths.append(self._relative_path(results_path))

        normalized: list[dict[str, Any]] = []
        for entry in raw_entries:
            merged_entry = dict(entry)
            merged_paths = list(merged_entry.get("evidence_paths") or []) + evidence_paths
            merged_entry["evidence_paths"] = list(dict.fromkeys(path for path in merged_paths if str(path).strip()))
            normalized.append(
                normalize_seed_entry(
                    merged_entry,
                    source_project=self.project.root.name,
                    source_task_id=task_id,
                )
            )
        return normalized

    def _fallback_failure_seed(self, task_id: str, task_dir: Path) -> list[dict[str, Any]]:
        status_payload = self._read_json_if_exists(task_dir / "status.json")
        if not isinstance(status_payload, dict) or status_payload.get("status") != "failed":
            return []
        if str(status_payload.get("failure_kind") or "").strip() == "setup_error":
            return []

        stderr_text = ""
        stderr_path = task_dir / "stderr.txt"
        if stderr_path.exists():
            stderr_text = stderr_path.read_text(encoding="utf-8").strip()
        summary = str(status_payload.get("last_error") or stderr_text[:700]).strip()
        if not summary:
            return []

        entry = normalize_seed_entry(
            {
                "title": f"Failure mode in {task_id}",
                "summary": summary,
                "seed_type": "failure_mode",
                "trigger": "task_failed",
                "follow_up_questions": [
                    "Is this a tooling failure only, or does it reveal an invalid research assumption?",
                    "Can this failure mode be turned into a narrower, testable hypothesis?",
                ],
                "tags": ["failure", "debug", "fallback-seed"],
                "confidence": "low",
                "evidence_paths": [
                    self._relative_path(task_dir / "status.json"),
                    self._relative_path(stderr_path),
                ],
            },
            source_project=self.project.root.name,
            source_task_id=task_id,
        )
        return [entry]

    def _persist_research_seeds(
        self,
        tasks: list[dict[str, Any]],
        completed_tasks: list[str],
        failed_tasks: list[str],
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        task_ids = list(dict.fromkeys([task["id"] for task in tasks] + completed_tasks + failed_tasks))
        harvested: list[dict[str, Any]] = []

        for task_id in task_ids:
            task_dir = self.project.exp_dir / task_id
            if not task_dir.exists():
                continue
            harvested.extend(self._extract_explicit_research_seeds(task_id, task_dir))
            harvested.extend(self._fallback_failure_seed(task_id, task_dir))

        if not harvested:
            existing_entries = load_seed_entries(project_seed_bank_path(self.project.root))
            if not existing_entries:
                return [], {}
            return existing_entries, {
                "entries_added": 0,
                "total_entries": len(existing_entries),
                "project_seed_bank_path": str(project_seed_bank_path(self.project.root)),
            }

        existing_entries = load_seed_entries(project_seed_bank_path(self.project.root))
        merged_entries = merge_seed_entries(existing_entries, harvested)
        paths = write_seed_bank(self.project.root, self.project.root.name, merged_entries)
        metadata = {
            "entries_added": len(harvested),
            "total_entries": len(merged_entries),
            **paths,
        }
        return merged_entries, metadata

    @staticmethod
    def _namespace_tasks(tasks: list[dict[str, Any]], prefix: str) -> list[dict[str, Any]]:
        if not prefix:
            return tasks
        remapped = []
        for task in tasks:
            cloned = json.loads(json.dumps(task))
            original_id = cloned.get("id", "task")
            cloned["id"] = f"{prefix}{original_id}"
            cloned["dependencies"] = [f"{prefix}{dep}" for dep in cloned.get("dependencies", [])]
            remapped.append(cloned)
        return remapped
