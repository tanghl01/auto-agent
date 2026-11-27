#!/usr/bin/env python3
"""LLM-review every registered paper and revise failures at most three times.

The campaign is intentionally inventory-driven: each paper is reviewed and edited in
the canonical manuscript directory selected by ``paper_inventory``.  A paper passes
only when its overall score reaches the configured target, its conference recommendation
is at least weak accept, and its journal recommendation is accept.
Completed three-round failures are marked ``on_hold`` in
the submission tracker and ``frozen`` in the campaign metadata.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ara.agents.revision import RevisionAgent
from ara.config import load_config
from ara.llm import LLMClient
from ara.night_run import archive_revision_round_cache
from ara.shared_fs import ProjectFS


LOGGER = logging.getLogger("ara.paper_quality_campaign")
TARGET_SCORE = 7.0
MAX_REVISION_ROUNDS = 3
CONFERENCE_MINIMUM_DECISION = "weak_accept"
JOURNAL_MINIMUM_DECISION = "accept"
CONFIG_PATH = REPO_ROOT / "paper_inventory" / "config.json"
INVENTORY_PATH = REPO_ROOT / "paper_inventory" / "data" / "inventory.json"
ACTIVE_OR_TERMINAL_SUBMISSION_STATUSES = {
    "submitted",
    "under_review",
    "pending_editor_decision",
    "major_revision",
    "minor_revision",
    "rejected",
    "accepted",
    "published",
    "withdrawn",
    "abandoned",
}
ARCHIVE_FILES = (
    "history.json",
    "best_checkpoint.json",
    "scientific_gap_report.json",
    "night_run_evidence_gate.json",
    "status.json",
    "last_raw_review_response.txt",
    "last_raw_target_self_review_response.txt",
)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def default_campaign_id() -> str:
    return datetime.now().strftime("target7_%Y%m%d_%H%M%S")


def load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return payload


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def inventory_records(project_filter: set[str] | None = None) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for paper in load_json(INVENTORY_PATH).get("papers", []):
        root_path = Path(str(paper["root_path"]))
        project_name = root_path.name
        if project_filter and project_name not in project_filter:
            continue
        manuscript_dir = Path(str(paper["manuscript"]["directory"]))
        paper_rel_dir = manuscript_dir.relative_to(root_path)
        domain = str(paper.get("metadata", {}).get("domain") or "").lower()
        target_journal = paper.get("target_journal", {}).get("name")
        venue_type = "journal" if target_journal or domain == "math" else "conference"
        records.append(
            {
                "paper_id": str(paper["id"]),
                "project": project_name,
                "root_path": root_path.as_posix(),
                "paper_rel_dir": paper_rel_dir.as_posix(),
                "venue_type": venue_type,
                "target_venue": str(target_journal or ""),
                "previous_score": paper.get("self_review", {}).get("score"),
            }
        )
    return records


def archive_previous_revision_state(project: ProjectFS, campaign_id: str) -> None:
    archive_revision_round_cache(project, archive_label=campaign_id, mutate=True)
    revisions_dir = project.writing_dir / "revisions"
    archive_dir = revisions_dir / "campaign_archives" / campaign_id
    for name in ARCHIVE_FILES:
        source = revisions_dir / name
        if not source.exists():
            continue
        archive_dir.mkdir(parents=True, exist_ok=True)
        target = archive_dir / name
        suffix = 1
        while target.exists():
            suffix += 1
            target = archive_dir / f"{Path(name).stem}_{suffix}{Path(name).suffix}"
        shutil.move(str(source), str(target))


def recommendation_from_result(result: dict[str, Any], venue_type: str) -> str:
    recommendations = result.get("retained_recommendations") or result.get("recommendations", {})
    if not isinstance(recommendations, dict):
        return ""
    if venue_type == "journal":
        journal = recommendations.get("journal", {})
        return str(journal.get("decision") or "") if isinstance(journal, dict) else ""
    conference = recommendations.get("conference", {})
    seven_point = conference.get("seven_point", {}) if isinstance(conference, dict) else {}
    return str(seven_point.get("decision") or "") if isinstance(seven_point, dict) else ""


def build_project_config(
    base_cfg: dict[str, Any],
    record: dict[str, Any],
    *,
    max_rounds: int,
    enable_scientific_repair: bool,
) -> dict[str, Any]:
    cfg = deepcopy(base_cfg)
    revision = cfg.setdefault("revision", {})
    revision.update(
        {
            "target_self_review_score": TARGET_SCORE,
            "require_positive_recommendation_for_accept": True,
            "max_rounds": max_rounds,
            "review_after_final_revision": True,
            "holistic_workspace_revision": True,
            "paper_rel_dir": record["paper_rel_dir"],
            "acceptance_venue_type": "both",
            "conference_minimum_decision": CONFERENCE_MINIMUM_DECISION,
            "journal_minimum_decision": JOURNAL_MINIMUM_DECISION,
            "use_external_review": False,
            "enable_scientific_repair": enable_scientific_repair,
        }
    )
    if record["venue_type"] == "journal" and record["paper_rel_dir"] != "writing/paper":
        # WritingAgent always targets writing/paper.  Keep custom canonical manuscripts
        # authoritative and let later text rounds incorporate any new repair evidence.
        revision["scientific_repair_skip_writing"] = True
    cfg.setdefault("writing", {}).setdefault("chinese_translation", {})["enabled"] = False
    return cfg


def run_one(
    base_cfg: dict[str, Any],
    record: dict[str, Any],
    *,
    phase: str,
    campaign_id: str,
    enable_scientific_repair: bool,
) -> dict[str, Any]:
    started_at = now_iso()
    project = ProjectFS(str(REPO_ROOT / "projects"), record["project"])
    row = {
        **record,
        "campaign_id": campaign_id,
        "phase": phase,
        "started_at": started_at,
        "finished_at": "",
        "accepted": False,
        "score": None,
        "decision": "",
        "revision_rounds_completed": 0,
        "campaign_status": "error",
        "error": "",
    }
    paper_dir = project.root / record["paper_rel_dir"]
    if not (paper_dir / "main.tex").is_file():
        row["error"] = f"missing canonical manuscript: {paper_dir / 'main.tex'}"
        row["finished_at"] = now_iso()
        return row

    try:
        if phase == "baseline":
            archive_previous_revision_state(project, campaign_id)
            max_rounds = 0
        else:
            max_rounds = MAX_REVISION_ROUNDS
        cfg = build_project_config(
            base_cfg,
            record,
            max_rounds=max_rounds,
            enable_scientific_repair=enable_scientific_repair and phase == "revise",
        )
        result = RevisionAgent(LLMClient(cfg), project, cfg).run()
        row["accepted"] = bool(result.get("accepted", False))
        row["final_evaluation_score"] = result.get("final_score")
        row["score"] = result.get("retained_score", result.get("final_score"))
        row["best_score"] = result.get("best_score")
        row["decision"] = recommendation_from_result(result, record["venue_type"])
        quality_gate = result.get("quality_gate", {}) if isinstance(result.get("quality_gate"), dict) else {}
        conference_gate = quality_gate.get("conference", {}) if isinstance(quality_gate.get("conference"), dict) else {}
        journal_gate = quality_gate.get("journal", {}) if isinstance(quality_gate.get("journal"), dict) else {}
        row["conference_decision"] = conference_gate.get("decision")
        row["journal_decision"] = journal_gate.get("decision")
        row["quality_gate_status"] = quality_gate.get("status")
        row["quality_gate_failed_checks"] = quality_gate.get("failed_checks", [])
        row["revision_rounds_completed"] = int(result.get("revision_rounds_completed", 0) or 0)
        if row["accepted"]:
            row["campaign_status"] = "passed"
        elif phase == "baseline":
            row["campaign_status"] = "revision_required"
        elif row["revision_rounds_completed"] >= MAX_REVISION_ROUNDS:
            row["campaign_status"] = "frozen"
        else:
            row["campaign_status"] = "incomplete"
    except Exception as exc:
        LOGGER.exception("%s failed for %s", phase, record["project"])
        row["error"] = str(exc)
    row["finished_at"] = now_iso()
    project.write_json("writing/revisions/target7_campaign.json", row)
    return row


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames: list[str] = []
    for row in rows:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_phase_results(output_dir: Path, phase: str, rows: list[dict[str, Any]]) -> None:
    ordered = sorted(rows, key=lambda row: row["paper_id"])
    write_json(output_dir / f"{phase}.json", {"phase": phase, "results": ordered})
    write_csv(output_dir / f"{phase}.csv", ordered)


def run_phase(
    base_cfg: dict[str, Any],
    records: list[dict[str, Any]],
    *,
    phase: str,
    campaign_id: str,
    output_dir: Path,
    workers: int,
    enable_scientific_repair: bool,
) -> list[dict[str, Any]]:
    selected_projects = {record["project"] for record in records}
    rows = [
        row
        for row in load_phase_rows(output_dir, phase)
        if row.get("project") not in selected_projects
    ]
    write_lock = Lock()
    with ThreadPoolExecutor(max_workers=max(1, workers)) as executor:
        futures = {
            executor.submit(
                run_one,
                base_cfg,
                record,
                phase=phase,
                campaign_id=campaign_id,
                enable_scientific_repair=enable_scientific_repair,
            ): record
            for record in records
        }
        for future in as_completed(futures):
            row = future.result()
            with write_lock:
                rows.append(row)
                write_phase_results(output_dir, phase, rows)
            LOGGER.info(
                "%s %s: score=%s decision=%s status=%s",
                phase,
                row["project"],
                row.get("score"),
                row.get("decision"),
                row.get("campaign_status"),
            )
    return rows


def load_phase_rows(output_dir: Path, phase: str) -> list[dict[str, Any]]:
    path = output_dir / f"{phase}.json"
    if not path.is_file():
        return []
    rows = load_json(path).get("results", [])
    return [row for row in rows if isinstance(row, dict)]


def publish_retained_checkpoint_review(row: dict[str, Any]) -> dict[str, Any]:
    """Make the review for the manuscript actually retained on disk authoritative."""
    result = dict(row)
    revisions_dir = REPO_ROOT / str(row["root_path"]) / "writing" / "revisions"
    history_path = revisions_dir / "history.json"
    if not history_path.is_file():
        return result
    history = load_json(history_path)
    best_round = int(history.get("best_round", 0) or 0)
    if best_round < 1:
        return result
    round_dir = revisions_dir / f"round_{best_round}"
    self_review_path = round_dir / "target_self_review.json"
    if not self_review_path.is_file():
        self_review_path = round_dir / "review.json"
    if not self_review_path.is_file():
        return result
    self_review = load_json(self_review_path)
    scores = self_review.get("scores", {})
    retained_score = scores.get("overall") if isinstance(scores, dict) else None
    merged_path = round_dir / "merged_review.json"
    merged_review = load_json(merged_path) if merged_path.is_file() else self_review
    retained_recommendations = merged_review.get("recommendations", {})

    payload = dict(self_review)
    metadata = dict(payload.get("review_metadata", {}))
    metadata.update(
        {
            "score_kind": "ara_llm_self_review",
            "score_label": "LLM 返修后保留版本自评",
            "retained_checkpoint": True,
            "best_round": best_round,
            "campaign_id": row.get("campaign_id"),
            "campaign_target_score": TARGET_SCORE,
        }
    )
    payload["review_metadata"] = metadata
    write_json(revisions_dir / "final_self_review.json", payload)

    if result.get("final_evaluation_score") is None:
        result["final_evaluation_score"] = result.get("score")
    if retained_score is not None:
        result["score"] = retained_score
        result["best_score"] = retained_score
    result["best_round"] = best_round
    result["decision"] = recommendation_from_result(
        {"retained_recommendations": retained_recommendations},
        str(row.get("venue_type") or "conference"),
    )
    result["retained_review_source"] = self_review_path.relative_to(REPO_ROOT).as_posix()
    return result


def update_registry(rows: list[dict[str, Any]], campaign_id: str) -> None:
    config = load_json(CONFIG_PATH)
    papers = config.get("papers", {})
    updated_at = now_iso()
    for row in rows:
        if row.get("campaign_status") not in {"passed", "frozen"}:
            continue
        key = str(row["root_path"])
        override = papers.get(key)
        if not isinstance(override, dict):
            LOGGER.warning("No registry entry for %s", key)
            continue
        submission = override.setdefault("submission", {})
        existing_status = str(submission.get("status") or "")
        if existing_status not in ACTIVE_OR_TERMINAL_SUBMISSION_STATUSES:
            submission["status"] = "ready_to_submit" if row["campaign_status"] == "passed" else "on_hold"
        override["status_updated_at"] = updated_at
        override["llm_revision"] = {
            "campaign_id": campaign_id,
            "status": row["campaign_status"],
            "target_score": TARGET_SCORE,
            "score": row.get("score"),
            "best_score": row.get("best_score"),
            "venue_type": row.get("venue_type"),
            "decision": row.get("decision"),
            "conference_decision": row.get("conference_decision"),
            "journal_decision": row.get("journal_decision"),
            "conference_minimum_decision": CONFERENCE_MINIMUM_DECISION,
            "journal_minimum_decision": JOURNAL_MINIMUM_DECISION,
            "quality_gate_status": row.get("quality_gate_status"),
            "quality_gate_failed_checks": row.get("quality_gate_failed_checks", []),
            "revision_rounds_completed": row.get("revision_rounds_completed", 0),
            "max_revision_rounds": MAX_REVISION_ROUNDS,
            "reviewed_at": row.get("finished_at"),
        }
        notes = override.setdefault("notes", [])
        if not isinstance(notes, list):
            notes = [str(notes)]
            override["notes"] = notes
        note = (
            f"2026-07-24 LLM 自评返修：达到 {row.get('score')}/10，"
            f"会议建议为 {row.get('conference_decision')}，期刊建议为 {row.get('journal_decision')}，"
            "已达到投稿门槛。"
            if row["campaign_status"] == "passed"
            else f"2026-07-24 LLM 自评返修：完成 {MAX_REVISION_ROUNDS} 轮后为 "
            f"{row.get('score')}/10，会议建议为 {row.get('conference_decision')}，"
            f"期刊建议为 {row.get('journal_decision')}，仍未达标，标记冻结。"
        )
        if note not in notes:
            notes.append(note)
    write_json(CONFIG_PATH, config)


def write_summary(output_dir: Path, campaign_id: str, rows: list[dict[str, Any]]) -> None:
    counts: dict[str, int] = {}
    for row in rows:
        status = str(row.get("campaign_status") or "error")
        counts[status] = counts.get(status, 0) + 1
    payload = {
        "campaign_id": campaign_id,
        "target_score": TARGET_SCORE,
        "journal_minimum_decision": JOURNAL_MINIMUM_DECISION,
        "conference_minimum_decision": CONFERENCE_MINIMUM_DECISION,
        "max_revision_rounds": MAX_REVISION_ROUNDS,
        "completed_at": now_iso(),
        "counts": counts,
        "results": sorted(rows, key=lambda row: row["paper_id"]),
    }
    write_json(output_dir / "summary.json", payload)
    write_csv(output_dir / "summary.csv", payload["results"])
    lines = [
        f"# 论文 LLM 自评返修批次 {campaign_id}",
        "",
        f"- 目标分数：{TARGET_SCORE}/10",
        "- 期刊门槛：accept",
        "- 会议门槛：weak accept 或更好",
        f"- 最大返修轮数：{MAX_REVISION_ROUNDS}",
        f"- 结果：{json.dumps(counts, ensure_ascii=False)}",
        "",
        "| ID | 项目 | 类型 | 分数 | 建议 | 返修轮数 | 状态 |",
        "|---|---|---:|---:|---|---:|---|",
    ]
    for row in payload["results"]:
        lines.append(
            f"| {row['paper_id']} | {row['project']} | {row['venue_type']} | "
            f"{row.get('score')} | {row.get('decision')} | "
            f"{row.get('revision_rounds_completed', 0)} | {row.get('campaign_status')} |"
        )
    (output_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(REPO_ROOT / "config.yaml"))
    parser.add_argument("--campaign-id", default=default_campaign_id())
    parser.add_argument("--phase", choices=("all", "baseline", "revise", "finalize"), default="all")
    parser.add_argument("--projects", nargs="*", default=None)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument(
        "--disable-scientific-repair",
        action="store_true",
        help="Limit revisions to evidence-preserving manuscript edits.",
    )
    parser.add_argument("--output-dir", default=None)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    base_cfg = load_config(args.config)
    campaign_id = args.campaign_id
    output_dir = (
        Path(args.output_dir).resolve()
        if args.output_dir
        else REPO_ROOT / "reports" / "batches" / "paper_quality" / campaign_id
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    records = inventory_records(set(args.projects) if args.projects else None)
    if not records:
        raise SystemExit("No registered papers selected")

    baseline_rows = load_phase_rows(output_dir, "baseline")
    if args.phase in {"all", "baseline"}:
        baseline_rows = run_phase(
            base_cfg,
            records,
            phase="baseline",
            campaign_id=campaign_id,
            output_dir=output_dir,
            workers=args.workers,
            enable_scientific_repair=False,
        )
    if args.phase == "baseline":
        print(output_dir)
        return 0

    revise_rows = load_phase_rows(output_dir, "revise")
    if args.phase in {"all", "revise"}:
        if not baseline_rows:
            raise SystemExit(f"Missing baseline results in {output_dir}")
        by_project = {record["project"]: record for record in records}
        completed_projects = (
            set()
            if args.projects
            else {
                row["project"]
                for row in revise_rows
                if row.get("campaign_status") in {"passed", "frozen"}
            }
        )
        failed_records = [
            by_project[row["project"]]
            for row in baseline_rows
            if row.get("campaign_status") == "revision_required"
            and row["project"] in by_project
            and row["project"] not in completed_projects
        ]
        revise_rows = run_phase(
            base_cfg,
            failed_records,
            phase="revise",
            campaign_id=campaign_id,
            output_dir=output_dir,
            workers=args.workers,
            enable_scientific_repair=not args.disable_scientific_repair,
        )
    if args.phase == "revise":
        print(output_dir)
        return 0

    revised_by_project = {row["project"]: row for row in revise_rows}
    final_rows = [
        revised_by_project.get(row["project"], row)
        for row in baseline_rows
    ]
    final_rows = [publish_retained_checkpoint_review(row) for row in final_rows]
    update_registry(final_rows, campaign_id)
    write_summary(output_dir, campaign_id, final_rows)
    print(output_dir)
    return 1 if any(row.get("campaign_status") in {"error", "incomplete"} for row in final_rows) else 0


if __name__ == "__main__":
    raise SystemExit(main())
