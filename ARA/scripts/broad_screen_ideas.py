#!/usr/bin/env python3
"""Run ideation-first broad screening across many topics and rank idea potential."""

from __future__ import annotations

import argparse
import csv
import copy
import json
import logging
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ara.agents.ideation import IdeationAgent
from ara.agents.planning import PlanningAgent
from ara.config import load_config
from ara.llm import LLMClient
from ara.shared_fs import ProjectFS


LOGGER = logging.getLogger("ara.broad_screen_ideas")


IDEA_SCREEN_SCHEMA = {
    "type": "object",
    "properties": {
        "one_line_thesis": {"type": "string"},
        "scores": {
            "type": "object",
            "properties": {
                "novelty": {"type": "number"},
                "evidence_efficiency": {"type": "number"},
                "experimental_tractability": {"type": "number"},
                "baseline_defensibility": {"type": "number"},
                "significance_potential": {"type": "number"},
                "publishability_potential": {"type": "number"},
                "overall": {"type": "number"},
            },
            "required": ["overall"],
            "additionalProperties": True,
        },
        "verdict": {"type": "string"},
        "rationale": {"type": "string"},
        "best_case_contribution": {"type": "string"},
        "main_failure_mode": {"type": "string"},
        "recommended_next_step": {"type": "string"},
        "critical_risks": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["scores", "verdict", "rationale"],
    "additionalProperties": True,
}


def default_batch_output_dir(batch_stamp: str) -> Path:
    return REPO_ROOT / "reports" / "batches" / "idea_screen_batches" / batch_stamp


def slugify(text: str, limit: int = 48) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:limit].rstrip("-") or "topic"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Broad-screen many topics with ARA ideation + idea scoring.")
    parser.add_argument(
        "--config",
        default=str(REPO_ROOT / "config.yaml"),
        help="Path to config.yaml",
    )
    parser.add_argument(
        "--topic",
        action="append",
        default=[],
        help="Topic to screen. Repeat for multiple topics.",
    )
    parser.add_argument(
        "--topics-file",
        default=None,
        help="Optional newline-delimited file of topics to screen.",
    )
    parser.add_argument(
        "--project-prefix",
        default=f"screen-{datetime.now().strftime('%Y%m%d')}",
        help="Prefix for generated project directories.",
    )
    parser.add_argument(
        "--skip-planning",
        action="store_true",
        help="Run ideation only, without generating a micro-pilot plan.",
    )
    parser.add_argument(
        "--ideation-model",
        default="gpt-5.4-mini",
        help="Model override for ideation/planning during broad screening.",
    )
    parser.add_argument(
        "--scoring-model",
        default="gpt-5.4",
        help="Model override for final screening score synthesis.",
    )
    parser.add_argument(
        "--literature-max-results",
        type=int,
        default=12,
        help="Max papers to retrieve per topic during screening ideation.",
    )
    parser.add_argument(
        "--candidate-count",
        type=int,
        default=5,
        help="How many candidate ideas to generate per topic during screening.",
    )
    parser.add_argument(
        "--shortlist-size",
        type=int,
        default=3,
        help="How many ideas remain in contention after triage during screening.",
    )
    parser.add_argument(
        "--portfolio-size",
        type=int,
        default=2,
        help="How many ideas to keep in the screening portfolio.",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Optional output directory for batch summary files.",
    )
    return parser.parse_args()


def load_topics(args: argparse.Namespace) -> list[str]:
    topics = [item.strip() for item in args.topic if item and item.strip()]
    if args.topics_file:
        path = Path(args.topics_file).expanduser()
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            topics.append(line)
    deduped: list[str] = []
    seen: set[str] = set()
    for topic in topics:
        key = topic.lower()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(topic)
    return deduped


def parse_json_object(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    if text.startswith("```"):
        lines = [line for line in text.splitlines() if not line.strip().startswith("```")]
        text = "\n".join(lines).strip()
    payload = json.loads(text)
    if not isinstance(payload, dict):
        raise ValueError("Expected JSON object")
    return payload


def score_idea_potential(
    llm: LLMClient,
    *,
    topic: str,
    proposal: str,
    metadata: dict[str, Any],
    triage: dict[str, Any] | None,
    portfolio: list[dict[str, Any]] | None,
    plan: dict[str, Any] | None,
    model_override: str | None,
) -> dict[str, Any]:
    triage_blob = json.dumps(triage or {}, ensure_ascii=False, indent=2)[:12000]
    portfolio_blob = json.dumps(portfolio or [], ensure_ascii=False, indent=2)[:12000]
    plan_blob = json.dumps(plan or {}, ensure_ascii=False, indent=2)[:12000]
    metadata_blob = json.dumps(metadata or {}, ensure_ascii=False, indent=2)
    prompt = f"""Evaluate this candidate research project for likely paper potential under ARA's current capabilities.

Topic:
{topic}

Ideation metadata:
{metadata_blob}

Selected proposal:
{proposal[:12000]}

Triage report:
{triage_blob}

Portfolio:
{portfolio_blob}

Planned micro-pilot / task plan:
{plan_blob}

Score the idea from 1-7 on:
- novelty
- evidence_efficiency
- experimental_tractability
- baseline_defensibility
- significance_potential
- publishability_potential
- overall

Use `verdict` from: `promote`, `hold`, `kill`.
Be conservative. A `6-7` overall should mean there is a realistic path to a solid accept-level paper if the experiments work.
Return JSON only."""

    raw = llm.chat(
        prompt,
        system="You are a skeptical research director. Return only valid JSON.",
        model_override=model_override,
        sandbox_override="read-only",
        output_schema=IDEA_SCREEN_SCHEMA,
    )
    return parse_json_object(raw)


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    args = parse_args()
    topics = load_topics(args)
    if not topics:
        raise SystemExit("Provide at least one --topic or --topics-file.")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config(args.config)
    cfg = copy.deepcopy(cfg)
    cfg.setdefault("ideation", {})
    cfg["ideation"]["literature_max_results"] = max(4, int(args.literature_max_results))
    cfg["ideation"].setdefault("funnel", {})
    cfg["ideation"]["funnel"]["candidate_count"] = max(3, int(args.candidate_count))
    cfg["ideation"]["funnel"]["shortlist_size"] = max(1, min(int(args.shortlist_size), cfg["ideation"]["funnel"]["candidate_count"]))
    cfg["ideation"]["funnel"]["portfolio_size"] = max(1, min(int(args.portfolio_size), cfg["ideation"]["funnel"]["shortlist_size"]))
    codex_cfg = cfg.get("llm", {}).get("codex_cli", {})
    if isinstance(codex_cfg, dict) and args.ideation_model:
        codex_cfg["timeout_retry_model"] = args.ideation_model
    llm = LLMClient(cfg)
    projects_dir = Path(cfg["output"]["projects_dir"]).resolve()
    batch_stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = Path(args.output_dir).resolve() if args.output_dir else default_batch_output_dir(batch_stamp)
    output_dir.mkdir(parents=True, exist_ok=True)

    summary_rows: list[dict[str, Any]] = []
    errors: dict[str, str] = {}

    for idx, topic in enumerate(topics, start=1):
        project_name = f"{args.project_prefix}-{idx:02d}-{slugify(topic)}"
        LOGGER.info("[%d/%d] Screening %s", idx, len(topics), project_name)
        project = ProjectFS(str(projects_dir), project_name)
        ideation = IdeationAgent(llm, project, cfg)

        try:
            ideation.run(topic=topic, model_override=args.ideation_model)
            plan = None
            if not args.skip_planning:
                planner = PlanningAgent(llm, project, cfg)
                planner.run(model_override=args.ideation_model)
                if project.exists("exp/task_plan.json"):
                    plan = project.read_json("exp/task_plan.json")

            proposal = project.read_text("idea/proposal.md")
            metadata = project.read_json("idea/metadata.json")
            triage = project.read_json("idea/funnel/triage_report.json") if project.exists("idea/funnel/triage_report.json") else {}
            portfolio = project.read_json("idea/funnel/portfolio.json") if project.exists("idea/funnel/portfolio.json") else []
            screen_review = score_idea_potential(
                llm,
                topic=topic,
                proposal=proposal,
                metadata=metadata,
                triage=triage,
                portfolio=portfolio,
                plan=plan,
                model_override=args.scoring_model,
            )
        except Exception as exc:
            LOGGER.exception("Broad screening failed for %s", project_name)
            errors[project_name] = str(exc)
            continue

        batch_project_dir = output_dir / project_name
        batch_project_dir.mkdir(parents=True, exist_ok=True)
        (batch_project_dir / "screen_review.json").write_text(
            json.dumps(screen_review, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        scores = screen_review.get("scores", {}) if isinstance(screen_review.get("scores"), dict) else {}
        row = {
            "project": project_name,
            "topic": topic,
            "overall": scores.get("overall", 0),
            "novelty": scores.get("novelty", 0),
            "evidence_efficiency": scores.get("evidence_efficiency", 0),
            "experimental_tractability": scores.get("experimental_tractability", 0),
            "baseline_defensibility": scores.get("baseline_defensibility", 0),
            "significance_potential": scores.get("significance_potential", 0),
            "publishability_potential": scores.get("publishability_potential", 0),
            "verdict": screen_review.get("verdict", ""),
            "selected_candidate_id": metadata.get("selected_candidate_id", ""),
            "recommended_next_step": screen_review.get("recommended_next_step", ""),
            "main_failure_mode": screen_review.get("main_failure_mode", ""),
        }
        summary_rows.append(row)

    summary_rows.sort(key=lambda item: (-float(item["overall"]), str(item["project"])))
    write_csv(output_dir / "screen_summary.csv", summary_rows)
    (output_dir / "screen_summary.json").write_text(
        json.dumps(
            {
                "batch_id": batch_stamp,
                "topic_count": len(topics),
                "screened_count": len(summary_rows),
                "error_count": len(errors),
                "scores": summary_rows,
                "errors": errors,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(str(output_dir))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
