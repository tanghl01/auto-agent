#!/usr/bin/env python3
"""Run unattended overnight ARA paper-improvement loops."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
PUBLIC_ARA_ROOT = REPO_ROOT.parent / "ara"
if PUBLIC_ARA_ROOT.exists() and str(PUBLIC_ARA_ROOT) not in sys.path:
    sys.path.insert(0, str(PUBLIC_ARA_ROOT))

from ara.config import load_config
from ara.night_run import NightRunController


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run unattended target-score paper revision with repair experiments and snapshots."
    )
    parser.add_argument("--config", default=str(REPO_ROOT / "config.yaml"), help="Path to config.yaml")
    parser.add_argument("--projects", nargs="*", default=None, help="Optional project names. Defaults to all projects with writing/paper/main.tex.")
    parser.add_argument("--target-score", type=float, default=7.0, help="Target local self-review score.")
    parser.add_argument("--max-rounds", type=int, default=3, help="Maximum RevisionAgent rounds per project.")
    parser.add_argument("--max-hours", type=float, default=8.0, help="Wall-clock budget for the batch.")
    parser.add_argument("--stale-after-minutes", type=int, default=120, help="Mark old running status files stale before starting.")
    parser.add_argument("--output-dir", default=None, help="Directory for summary, events, and PDF snapshots.")
    parser.add_argument("--disable-scientific-repair", action="store_true", help="Run text-only revision without repair experiments.")
    parser.add_argument("--scientific-repair-max-rounds", type=int, default=None, help="Override repair rounds.")
    parser.add_argument("--scientific-repair-max-tasks", type=int, default=None, help="Override repair task budget.")
    parser.add_argument("--scientific-repair-max-runtime-minutes", type=int, default=None, help="Override repair runtime budget.")
    parser.add_argument(
        "--scientific-repair-max-compute",
        choices=["minimal", "low", "medium", "high"],
        default=None,
        help="Override maximum per-task repair compute.",
    )
    parser.add_argument("--allow-training-tasks", action="store_true", help="Allow repair plans to include training tasks.")
    parser.add_argument(
        "--skip-scientific-repair-writing",
        action="store_true",
        help="Run repair experiments but skip the immediate full paper rewrite step.",
    )
    parser.add_argument("--execution-timeout", type=int, default=None, help="Override generated-task timeout in seconds.")
    parser.add_argument("--execution-max-retries", type=int, default=None, help="Override generated-task retry count.")
    parser.add_argument(
        "--reuse-revision-cache",
        action="store_true",
        help="Reuse existing writing/revisions/round_* artifacts instead of archiving them for a fresh run.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Only write the planned batch summary; do not call LLMs.")
    parser.add_argument("--json", action="store_true", help="Print full JSON summary instead of just the output directory.")
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Console log level.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    logging.basicConfig(level=getattr(logging, args.log_level), format="[ARA night-run] %(message)s")

    cfg = load_config(args.config)
    controller = NightRunController(cfg)
    summary = controller.run(
        project_names=args.projects,
        output_dir=Path(args.output_dir).resolve() if args.output_dir else None,
        target_score=args.target_score,
        max_rounds=args.max_rounds,
        max_hours=args.max_hours,
        stale_after_minutes=args.stale_after_minutes,
        enable_scientific_repair=not args.disable_scientific_repair,
        scientific_repair_max_rounds=args.scientific_repair_max_rounds,
        scientific_repair_max_tasks=args.scientific_repair_max_tasks,
        scientific_repair_max_runtime_minutes=args.scientific_repair_max_runtime_minutes,
        scientific_repair_max_compute=args.scientific_repair_max_compute,
        allow_training_tasks=args.allow_training_tasks,
        skip_scientific_repair_writing=args.skip_scientific_repair_writing,
        execution_timeout=args.execution_timeout,
        execution_max_retries=args.execution_max_retries,
        fresh_revision=not args.reuse_revision_cache,
        dry_run=args.dry_run,
    )
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(summary["output_dir"])
    return 0 if summary.get("state") != "completed_with_errors" else 1


if __name__ == "__main__":
    raise SystemExit(main())
