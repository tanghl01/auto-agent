"""Planning Agent — convert research proposals into structured experiment plans."""

import json
from typing import Any

from ara.agents.base import BaseAgent


SYSTEM_PROMPT = """\
You are an expert research engineer who converts research proposals into
concrete, executable experiment plans. You think carefully about dependencies,
resource requirements, and success criteria. Always respond in valid JSON when asked."""

TASK_PLAN_SCHEMA = """\
The task_plan.json must follow this schema. Populate input_files only with actual
project-relative files. Use required_output_files for exact output paths and
required_result_fields for the guaranteed keys in results.json.
For accuracy, MAE, or RMSE computed from sample-level predictions, declare a
metric check for each reported value. Use an exact top-level results.json key,
metric accuracy/mae/rmse and a task-relative CSV with actual,predicted columns.
Use an empty list when the task has no applicable prediction metric.
When pre-existing train and test CSVs are available, declare dataset_split with
project-relative train/test paths and a nonnegative seed. Both files must have
stable id values and the test file must have an actual column.
{
  "project_title": "string",
  "research_question": "string",
  "tasks": [
    {
      "id": "task_01",
      "name": "string — short descriptive name",
      "type": "setup | data | baseline | experiment | training | ablation | analysis",
      "description": "string — what this task does",
      "dependencies": ["task_id", ...],
      "inputs": ["description of required inputs"],
      "input_files": [],
      "required_output_files": ["results.json"],
      "required_result_fields": [],
      "dataset_split": null,
      "metric_checks": [{"result_key": "accuracy", "metric": "accuracy", "evidence": "predictions.csv"}],
      "outputs": ["description of expected outputs"],
      "success_criteria": "string — how to know this task succeeded",
      "estimated_compute": "minimal | low | medium | high",
      "code_hint": "string — rough description of what the code should do",
      "execution": {
        "kind": "python | external_command",
        "repository": "optional external repository id, e.g. abra",
        "commands": ["optional exact allowlisted argv commands to run in that repository; never prose placeholders"],
        "success_returncodes": [0],
        "artifact_globs": ["optional relative glob patterns to copy back into the task directory"]
      }
    }
  ],
  "expected_total_tasks": int,
  "resource_requirements": {
    "python_packages": ["pkg1", "pkg2"],
    "data_sources": ["description"],
    "gpu_required": false,
    "estimated_runtime_minutes": int
  }
}"""


class PlanningAgent(BaseAgent):
    name = "planning"

    def run(self, **kwargs: Any) -> dict[str, Any]:
        """Generate a task plan from proposal text or the default idea/proposal.md."""
        self.logger.info("Starting planning")

        proposal = kwargs.get("proposal_text")
        use_funnel_context = proposal is None
        if not proposal:
            proposal = self.project.read_text("idea/proposal.md")
        self.logger.info("Read proposal (%d chars)", len(proposal))

        funnel_context = self._load_funnel_context() if use_funnel_context else {}

        output_rel_path = kwargs.get("output_rel_path", "exp/task_plan.json")
        model_override = kwargs.get("model_override")
        backend_override = kwargs.get("backend_override")

        plan_json = self._generate_plan(
            proposal,
            funnel_context=funnel_context,
            model_override=model_override,
            backend_override=backend_override,
        )
        plan = self._parse_plan(plan_json)

        self.project.write_json(output_rel_path, plan)
        num_tasks = len(plan.get("tasks", []))
        self.logger.info("Plan generated with %d tasks at %s", num_tasks, output_rel_path)

        return {
            "plan_path": str(self.project.root / output_rel_path),
            "num_tasks": num_tasks,
            "funnel_context_used": bool(funnel_context),
        }

    def _generate_plan(
        self,
        proposal: str,
        funnel_context: dict[str, Any] | None = None,
        model_override: str | None = None,
        backend_override: str | None = None,
    ) -> str:
        res = self.cfg.get("resources", {})
        gpu_cfg = res.get("gpu", {})
        cpu_cores = res.get("max_cpu_cores", 3)
        mem_gb = res.get("max_memory_gb", 12)

        if gpu_cfg.get("available", False):
            gpu_name = gpu_cfg.get("name", "Unknown GPU")
            gpu_mem = float(gpu_cfg.get("memory_gb", 12) or 12)
            gpu_fraction = float(gpu_cfg.get("max_memory_fraction", res.get("max_gpu_memory_fraction", 1.0)) or 1.0)
            gpu_budget_gb = min(float(res.get("max_gpu_memory_gb", gpu_mem) or gpu_mem), gpu_mem * gpu_fraction)
            gpu_util_limit = gpu_cfg.get("max_utilization_percent", "unbounded")
            max_train_min = gpu_cfg.get("max_training_minutes", 30)
            hw_desc = (
                f"a local machine with {cpu_cores} CPU cores, {mem_gb}GB RAM, "
                f"and an {gpu_name} GPU with {gpu_mem:g}GB VRAM "
                f"({gpu_budget_gb:.1f}GB per-process ARA budget)"
            )
            gpu_guidance = f"""
IMPORTANT — Real experiment guidance (GPU available: {gpu_name}, {gpu_mem:g}GB VRAM):
- PRIORITIZE real, small-scale experiments over pure simulation/synthetic experiments.
- Use HuggingFace transformers + small models (GPT-2, TinyLlama-1.1B, Qwen2.5-0.5B, etc.)
  for real training or fine-tuning tasks.
- Use PEFT/LoRA for parameter-efficient fine-tuning to fit within the ARA GPU budget:
  at most {gpu_budget_gb:.1f}GB VRAM, about {gpu_fraction:.0%} of the GPU.
- Use 4-bit or 8-bit quantization (bitsandbytes) when needed to save memory.
- Single training task must NOT exceed {max_train_min} minutes.
- Dataset size per task: ≤10,000 examples for training, ≤2,000 for evaluation.
- Avoid plans that require sustained full-GPU utilization; target ≤{gpu_util_limit}% GPU utilization when practical.
- Use "training" as the task type for real model training/fine-tuning tasks.
- Simulation and synthetic experiments are acceptable as SUPPLEMENTS, not the sole approach.
- Include at least one task that trains or fine-tunes a real model on real data."""
        else:
            hw_desc = f"a local PC with {cpu_cores} CPU cores, {mem_gb}GB RAM, no GPU"
            gpu_guidance = ""

        remediation_mode = "Targeted Remediation" in proposal or "Targeted Revision Remediation" in proposal
        remediation_guidance = ""
        if remediation_mode:
            gpu_guidance = """
IMPORTANT — Remediation compute discipline:
- Even if a GPU is available, do not default to new model training, HuggingFace model downloads,
  or public dataset downloads for a remediation run.
- First look for existing local CSV/JSON/NPY/parquet artifacts, previous experiment outputs, paper tables,
  logs, and manifests. Prefer re-analysis, confidence intervals, paired tests, ablations from stored scores,
  robustness tables, and audit manifests.
- Only include model inference or training if the review explicitly requires it and no local artifact-backed
  analysis could address the blocker.
"""
            remediation_guidance = """
IMPORTANT — This proposal is a remediation plan, not a new project:
- Prefer the MINIMAL credible repair plan: 1-3 tasks total unless the proposal explicitly requires more.
- Reuse existing artifacts, datasets, and prior results whenever possible.
- Strongly prefer lightweight evaluation, recomputation, and baseline comparison over new training.
- Do NOT add model fine-tuning or new dataset collection unless the proposal explicitly says they are unavoidable.
- Prefer no new Python packages; use the standard scientific stack already available in the environment.
- If one analysis task plus one compact benchmark/baseline task can address the blocker, choose that.
- Do NOT propose full experiment-matrix reruns, exhaustive seed sweeps, or all-dataset retraining unless the review explicitly says they are required.
- If the blocker can be addressed with one representative dataset, one critical split, or one to two high-leverage conditions, choose that narrower repair.
- Default to plans whose total estimated runtime is <=120 minutes, ideally <=90 minutes, and whose code can fit in short single-file scripts.
- The goal is to repair a paper's evidential gap quickly, not to expand the project scope.
"""

        funnel_guidance = ""
        funnel_task_count_guidance = "3-8"
        if funnel_context:
            funnel_task_count_guidance = "2-5"
            micro_pilot = funnel_context.get("micro_pilot", {}) if isinstance(funnel_context.get("micro_pilot"), dict) else {}
            funnel_guidance = f"""
IMPORTANT — Ideation funnel context is available for the selected idea:
{json.dumps(funnel_context, ensure_ascii=False, indent=2)}

Planning rules for funnel-selected ideas:
- The first phase must implement the selected idea's `micro_pilot`, not a full project expansion.
- The first 1-3 tasks should map directly onto the micro-pilot goal/tasks or the closest executable equivalents.
- Include a dedicated analysis task that checks the stated `success_signal` and `failure_signal`.
- Include an explicit go/kill decision point, usually in the final analysis task or plan-level success criteria.
- Do not propose a full benchmark matrix, large retraining sweep, or expansive data collection before the micro-pilot is read out unless the proposal explicitly requires it.
- Prefer decisive, cheap experiments that can falsify the claim early.
"""

        skill_context = self.stage_skill_context()
        prompt = f"""Here is a research proposal:

---
{proposal}
---

{skill_context}

Convert this proposal into a detailed, executable experiment plan.

Requirements:
- Break the work into {funnel_task_count_guidance} concrete tasks unless this is a remediation plan, in which case prefer 1-3 tasks
- Each task should be implementable as a single Python script
- For non-Python domain tools, a task may instead use execution.kind="external_command" with allowlisted commands in a configured external repository
- External-command tasks must contain exact runnable commands, not descriptions such as "documented command"; use a Python analysis task if the exact command is unknown
- success_returncodes must be a JSON array of integers such as [0] or [0, 1], never prose
- Include a "setup" task for environment/data preparation only when genuinely needed
- Include at least one "baseline" or control task when the proposal requires comparisons
- Include the main experiment or analysis task(s)
- Include an "analysis" task that computes final metrics and generates figures whenever results need to be reconciled
- Order tasks by dependencies (setup first, analysis last)
- This will run on {hw_desc}
- All data should be either generated synthetically or fetched from public APIs/datasets
{gpu_guidance}
{remediation_guidance}
{funnel_guidance}

{TASK_PLAN_SCHEMA}

Respond with ONLY the JSON (no markdown fences, no explanation)."""

        return self.llm_chat(
            prompt,
            system=SYSTEM_PROMPT,
            model_override=model_override,
            backend_override=backend_override,
        )

    def _load_funnel_context(self) -> dict[str, Any]:
        triage_rel = "idea/funnel/triage_report.json"
        portfolio_rel = "idea/funnel/portfolio.json"
        metadata_rel = "idea/metadata.json"
        if not self.project.exists(triage_rel) or not self.project.exists(portfolio_rel):
            return {}

        triage = self.project.read_json(triage_rel)
        portfolio = self.project.read_json(portfolio_rel)
        metadata = self.project.read_json(metadata_rel) if self.project.exists(metadata_rel) else {}

        if not isinstance(triage, dict) or not isinstance(portfolio, list):
            return {}

        selected_id = str(metadata.get("selected_candidate_id") or triage.get("selected_id") or "").strip()
        selected_portfolio = None
        for item in portfolio:
            if not isinstance(item, dict):
                continue
            if selected_id and str(item.get("id") or "") == selected_id:
                selected_portfolio = item
                break
        if selected_portfolio is None:
            for item in portfolio:
                if isinstance(item, dict) and str(item.get("portfolio_role") or "") == "primary":
                    selected_portfolio = item
                    break
        if selected_portfolio is None and portfolio:
            first_item = portfolio[0]
            if isinstance(first_item, dict):
                selected_portfolio = first_item
        if selected_portfolio is None:
            return {}

        triage_items = triage.get("candidate_scores", [])
        selected_triage = {}
        if isinstance(triage_items, list):
            for item in triage_items:
                if isinstance(item, dict) and str(item.get("id") or "") == str(selected_portfolio.get("id") or ""):
                    selected_triage = item
                    break

        return {
            "selected_candidate_id": str(selected_portfolio.get("id") or selected_id or ""),
            "selected_title": str(selected_portfolio.get("title") or ""),
            "portfolio_role": str(selected_portfolio.get("portfolio_role") or selected_portfolio.get("role") or ""),
            "selection_reason": str(selected_portfolio.get("selection_reason") or ""),
            "decision": str(selected_triage.get("decision") or ""),
            "rationale": str(selected_triage.get("rationale") or ""),
            "micro_pilot": selected_triage.get("micro_pilot") or {},
            "go_kill_rule": str(selected_triage.get("go_kill_rule") or ""),
        }

    def _parse_plan(self, raw: str) -> dict[str, Any]:
        text = raw.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            lines = [l for l in lines if not l.strip().startswith("```")]
            text = "\n".join(lines)

        try:
            plan = json.loads(text)
        except json.JSONDecodeError:
            self.logger.warning("Failed to parse plan JSON, asking LLM to fix")
            fix_prompt = f"""The following text was supposed to be valid JSON but has errors.
Fix it and return ONLY valid JSON (no fences, no explanation):

{text[:4000]}"""
            fixed = self.llm_chat(fix_prompt, system="Return only valid JSON.")
            fixed = fixed.strip().strip("`").strip()
            if fixed.startswith("json"):
                fixed = fixed[4:].strip()
            plan = json.loads(fixed)

        if "tasks" not in plan:
            plan = {"tasks": [], "project_title": "unknown", "research_question": "unknown"}
        for i, task in enumerate(plan["tasks"]):
            task.setdefault("id", f"task_{i+1:02d}")
            task.setdefault("dependencies", [])

        return plan
