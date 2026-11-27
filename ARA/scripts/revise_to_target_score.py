#!/usr/bin/env python3
"""Run ARA revision in a target-self-review-score loop.

This is intended for automated remediation toward a local self-review score
threshold (by default >= 7.0). It can optionally seed the first round with
external reviews, while still using local self-review as the acceptance target.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
PUBLIC_ARA_ROOT = REPO_ROOT.parent / "ara"
if PUBLIC_ARA_ROOT.exists() and str(PUBLIC_ARA_ROOT) not in sys.path:
    sys.path.insert(0, str(PUBLIC_ARA_ROOT))

from ara.agents.revision import RevisionAgent
from ara.config import load_config
from ara.llm import LLMClient
from ara.shared_fs import ProjectFS


LOGGER = logging.getLogger("ara.target_score_revision")


def default_batch_output_dir(batch_stamp: str) -> Path:
    return REPO_ROOT / "reports" / "batches" / "target_score_batches" / batch_stamp


def discover_projects(projects_dir: Path) -> list[str]:
    found: list[str] = []
    for main_tex in sorted(projects_dir.glob("*/writing/paper/main.tex")):
        found.append(main_tex.parents[2].name)
    return found


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run ARA revision toward a target local self-review score.")
    parser.add_argument(
        "--config",
        default=str(REPO_ROOT / "config.yaml"),
        help="Path to config.yaml",
    )
    parser.add_argument(
        "--projects",
        nargs="*",
        default=None,
        help="Optional subset of project names to process",
    )
    parser.add_argument(
        "--target-score",
        type=float,
        default=None,
        help="Target local self-review overall score. Defaults to revision.target_self_review_score in config.",
    )
    parser.add_argument(
        "--max-rounds",
        type=int,
        default=None,
        help="Maximum revision rounds. Defaults to revision.max_rounds in config.",
    )
    parser.add_argument(
        "--use-external-seed",
        action="store_true",
        help="Use external review import/caches as the primary review while accepting on local self-review score.",
    )
    parser.add_argument(
        "--disable-scientific-repair",
        action="store_true",
        help="Disable experiment-planning / scientific-repair so the run only performs text revision.",
    )
    parser.add_argument(
        "--scientific-repair-max-rounds",
        type=int,
        default=None,
        help="Override revision.scientific_repair_max_rounds for this run.",
    )
    parser.add_argument(
        "--scientific-repair-max-tasks",
        type=int,
        default=None,
        help="Override revision.scientific_repair_max_tasks for this run.",
    )
    parser.add_argument(
        "--scientific-repair-max-runtime-minutes",
        type=int,
        default=None,
        help="Override revision.scientific_repair_max_runtime_minutes for this run.",
    )
    parser.add_argument(
        "--scientific-repair-max-compute",
        choices=["minimal", "low", "medium", "high"],
        default=None,
        help="Override revision.scientific_repair_max_compute for this run.",
    )
    parser.add_argument(
        "--allow-training-tasks",
        action="store_true",
        help="Allow scientific repair plans to include training tasks.",
    )
    parser.add_argument(
        "--skip-scientific-repair-writing",
        action="store_true",
        help=(
            "Run scientific repair experiments and validation, but skip the full WritingAgent "
            "paper regeneration step. A following revision round can still use the new evidence."
        ),
    )
    parser.add_argument(
        "--execution-timeout",
        type=int,
        default=None,
        help="Override execution.timeout, in seconds, for generated repair scripts.",
    )
    parser.add_argument(
        "--execution-max-retries",
        type=int,
        default=None,
        help="Override execution.max_retries for generated repair scripts.",
    )
    parser.add_argument(
        "--review-model",
        default=None,
        help="Optional override for revision.review_model.",
    )
    parser.add_argument(
        "--revision-model",
        default=None,
        help="Optional override for revision.revision_model.",
    )
    parser.add_argument(
        "--target-review-model",
        default=None,
        help="Optional override for revision.target_self_review_model.",
    )
    parser.add_argument(
        "--repair-planning-model",
        default=None,
        help="Optional override for revision.repair_planning_model.",
    )
    parser.add_argument(
        "--repair-codegen-model",
        default=None,
        help="Optional override for revision.repair_codegen_model.",
    )
    parser.add_argument(
        "--review-reasoning-effort",
        default=None,
        help="Optional override for revision.review_reasoning_effort_override.",
    )
    parser.add_argument(
        "--revision-reasoning-effort",
        default=None,
        help="Optional override for revision.revision_reasoning_effort_override.",
    )
    parser.add_argument(
        "--target-review-reasoning-effort",
        default=None,
        help="Optional override for revision.target_self_review_reasoning_effort_override.",
    )
    parser.add_argument(
        "--reviewer-role",
        default=None,
        choices=["auto", "cs_top_tier", "math"],
        help="Reviewer role for local self-review. Defaults to config, with auto math detection.",
    )
    parser.add_argument(
        "--acceptance-venue-type",
        choices=["auto", "conference", "journal", "both"],
        default=None,
        help=(
            "Recommendation gate to enforce. Use `both` to require at least weak accept "
            "and at least minor revision simultaneously."
        ),
    )
    parser.add_argument(
        "--review-after-final-revision",
        action="store_true",
        help="Run one evaluation-only review after the last permitted revision round.",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Optional batch summary output directory.",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = deepcopy(load_config(args.config))

    revision_cfg = cfg.setdefault("revision", {})
    if args.max_rounds is not None:
        revision_cfg["max_rounds"] = args.max_rounds
    if args.use_external_seed:
        revision_cfg["use_external_review"] = True
    if args.target_score is not None:
        revision_cfg["target_self_review_score"] = args.target_score
    if args.disable_scientific_repair:
        revision_cfg["enable_scientific_repair"] = False
    if args.scientific_repair_max_rounds is not None:
        revision_cfg["scientific_repair_max_rounds"] = args.scientific_repair_max_rounds
    if args.scientific_repair_max_tasks is not None:
        revision_cfg["scientific_repair_max_tasks"] = args.scientific_repair_max_tasks
    if args.scientific_repair_max_runtime_minutes is not None:
        revision_cfg["scientific_repair_max_runtime_minutes"] = args.scientific_repair_max_runtime_minutes
    if args.scientific_repair_max_compute:
        revision_cfg["scientific_repair_max_compute"] = args.scientific_repair_max_compute
    if args.allow_training_tasks:
        revision_cfg["scientific_repair_allow_training_tasks"] = True
    if args.skip_scientific_repair_writing:
        revision_cfg["scientific_repair_skip_writing"] = True
    execution_cfg = cfg.setdefault("execution", {})
    if args.execution_timeout is not None:
        execution_cfg["timeout"] = args.execution_timeout
    if args.execution_max_retries is not None:
        execution_cfg["max_retries"] = args.execution_max_retries
    if args.review_model:
        revision_cfg["review_model"] = args.review_model
    if args.revision_model:
        revision_cfg["revision_model"] = args.revision_model
    if args.target_review_model:
        revision_cfg["target_self_review_model"] = args.target_review_model
    if args.repair_planning_model:
        revision_cfg["repair_planning_model"] = args.repair_planning_model
    if args.repair_codegen_model:
        revision_cfg["repair_codegen_model"] = args.repair_codegen_model
    if args.review_reasoning_effort:
        revision_cfg["review_reasoning_effort_override"] = args.review_reasoning_effort
    if args.revision_reasoning_effort:
        revision_cfg["revision_reasoning_effort_override"] = args.revision_reasoning_effort
    if args.target_review_reasoning_effort:
        revision_cfg["target_self_review_reasoning_effort_override"] = args.target_review_reasoning_effort
    if args.reviewer_role:
        revision_cfg["reviewer_role"] = args.reviewer_role
    if args.acceptance_venue_type:
        revision_cfg["acceptance_venue_type"] = args.acceptance_venue_type
    if args.review_after_final_revision:
        revision_cfg["review_after_final_revision"] = True
    if revision_cfg.get("target_self_review_score") in (None, ""):
        revision_cfg["target_self_review_score"] = 7.0
    effective_target_score = float(revision_cfg["target_self_review_score"])
    effective_use_external_seed = bool(revision_cfg.get("use_external_review", False))

    projects_dir = Path(cfg["output"]["projects_dir"]).resolve()
    project_names = args.projects or discover_projects(projects_dir)
    if not project_names:
        raise SystemExit("No projects with writing/paper/main.tex found.")

    batch_stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = Path(args.output_dir).resolve() if args.output_dir else default_batch_output_dir(batch_stamp)
    output_dir.mkdir(parents=True, exist_ok=True)

    llm = LLMClient(cfg)
    summary_rows: list[dict[str, Any]] = []

    LOGGER.info("Target-score batch starting for %d projects", len(project_names))
    LOGGER.info("Output directory: %s", output_dir)

    for idx, project_name in enumerate(project_names, start=1):
        LOGGER.info("[%d/%d] Revising %s toward score >= %.1f", idx, len(project_names), project_name, effective_target_score)
        project = ProjectFS(str(projects_dir), project_name)
        paper_dir = project.writing_dir / "paper"
        if not (paper_dir / "main.tex").exists():
            summary_rows.append({
                "project": project_name,
                "accepted": False,
                "best_score": "",
                "rounds": "",
                "revision_rounds_completed": "",
                "quality_gate_status": "",
                "conference_decision": "",
                "journal_decision": "",
                "failed_checks": "",
                "scientific_gap_count": "",
                "error": "missing writing/paper/main.tex",
            })
            continue

        row: dict[str, Any] = {
            "project": project_name,
            "accepted": False,
            "best_score": "",
            "rounds": "",
            "revision_rounds_completed": "",
            "quality_gate_status": "",
            "conference_decision": "",
            "journal_decision": "",
            "failed_checks": "",
            "scientific_gap_count": "",
            "error": "",
        }

        try:
            agent = RevisionAgent(llm, project, cfg)
            result = agent.run()
            row["accepted"] = result.get("accepted", False)
            row["best_score"] = result.get("best_score", "")
            row["rounds"] = result.get("rounds", "")
            row["revision_rounds_completed"] = result.get("revision_rounds_completed", "")
            quality_gate = result.get("quality_gate", {}) if isinstance(result.get("quality_gate"), dict) else {}
            conference_gate = quality_gate.get("conference", {}) if isinstance(quality_gate.get("conference"), dict) else {}
            journal_gate = quality_gate.get("journal", {}) if isinstance(quality_gate.get("journal"), dict) else {}
            row["quality_gate_status"] = quality_gate.get("status", "")
            row["conference_decision"] = conference_gate.get("decision", "")
            row["journal_decision"] = journal_gate.get("decision", "")
            row["failed_checks"] = ";".join(quality_gate.get("failed_checks", []))
            row["scientific_gap_count"] = result.get("scientific_gap_count", "")
        except Exception as exc:
            LOGGER.exception("Target-score revision failed for %s", project_name)
            row["error"] = str(exc)

        summary_rows.append(row)

    summary_rows.sort(key=lambda item: item["project"])
    write_csv(output_dir / "summary.csv", summary_rows)
    (output_dir / "summary.json").write_text(
        json.dumps(
            {
                "batch_id": batch_stamp,
                "project_count": len(project_names),
                "target_score": effective_target_score,
                "conference_minimum_decision": "weak_accept",
                "journal_minimum_decision": "minor_revision",
                "max_revision_rounds": int(revision_cfg.get("max_rounds", 3)),
                "use_external_seed": effective_use_external_seed,
                "results": summary_rows,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(str(output_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
