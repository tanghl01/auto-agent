#!/usr/bin/env python3
"""Batch-review project papers using ARA's LLM revision reviewer only.

This script intentionally calls RevisionAgent._get_llm_review() and
_normalize_review() without invoking RevisionAgent.run(), so it does not modify
paper text or trigger scientific-repair / compilation loops.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
from datetime import datetime, timezone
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


LOGGER = logging.getLogger("ara.batch_review")


def default_batch_output_dir(batch_stamp: str) -> Path:
    return REPO_ROOT / "reports" / "batches" / "review_batches" / batch_stamp


def discover_projects(projects_dir: Path) -> list[str]:
    found: list[str] = []
    for main_tex in sorted(projects_dir.glob("*/writing/paper/main.tex")):
        found.append(main_tex.parents[2].name)
    return found


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Batch-review project papers with ARA revision reviewer")
    parser.add_argument(
        "--config",
        default=str(Path(__file__).resolve().parents[1] / "config.yaml"),
        help="Path to config.yaml",
    )
    parser.add_argument(
        "--projects",
        nargs="*",
        default=None,
        help="Optional subset of project names to review",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Optional output directory for this review batch",
    )
    parser.add_argument(
        "--reviewer-role",
        default=None,
        choices=["auto", "cs_top_tier", "math"],
        help="Reviewer role for local self-review. Defaults to config, with auto math detection.",
    )
    parser.add_argument(
        "--paper-rel-dir",
        action="append",
        default=[],
        metavar="PROJECT=RELATIVE_PATH",
        help=(
            "Override a project's canonical paper directory. May be repeated; "
            "paths must stay inside the project."
        ),
    )
    parser.add_argument(
        "--register-inventory",
        action="store_true",
        help=(
            "After a completely successful batch, register its review-only scores "
            "as the current self_review values in paper_inventory/config.json."
        ),
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="Number of independent review calls to run concurrently (default: 1).",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Reuse a completed review only when its manuscript-tree digest still matches.",
    )
    return parser


def score_row(
    project_name: str,
    paper_rel_dir: str,
    review: dict[str, Any],
) -> dict[str, Any]:
    scores = review.get("scores", {}) if isinstance(review.get("scores"), dict) else {}
    pub = review.get("publishability_summary", {}) if isinstance(review.get("publishability_summary"), dict) else {}
    recommendations = review.get("recommendations", {}) if isinstance(review.get("recommendations"), dict) else {}
    conference = recommendations.get("conference", {}) if isinstance(recommendations.get("conference"), dict) else {}
    metadata = review.get("review_metadata", {}) if isinstance(review.get("review_metadata"), dict) else {}
    return {
        "project": project_name,
        "paper_rel_dir": paper_rel_dir,
        "reviewer_role": metadata.get("reviewer_role", ""),
        "reviewed_at": metadata.get("reviewed_at", ""),
        "model": metadata.get("model", ""),
        "reasoning_effort": metadata.get("reasoning_effort", ""),
        "overall": scores.get("overall", 0),
        "clarity": scores.get("clarity", 0),
        "soundness": scores.get("soundness", 0),
        "significance": scores.get("significance", 0),
        "novelty": scores.get("novelty", 0),
        "conference_seven_point": conference.get("seven_point", {}).get("decision", ""),
        "journal_five_point": recommendations.get("journal", {}).get("decision", ""),
        "text_ready": pub.get("text_ready", False),
        "scientific_ready": pub.get("scientific_ready", False),
        "blocking_reason": pub.get("blocking_reason", ""),
        "strength_count": len(review.get("strengths", []) or []),
        "weakness_count": len(review.get("weaknesses", []) or []),
        "required_change_count": len(review.get("required_changes", []) or []),
        "scientific_gap_count": len(
            [
                item
                for item in (review.get("change_requests", []) or [])
                if isinstance(item, dict) and not bool(item.get("text_only", False))
            ]
        ),
    }


def parse_paper_rel_dirs(values: list[str]) -> dict[str, str]:
    overrides: dict[str, str] = {}
    for value in values:
        project, separator, raw_path = value.partition("=")
        project = project.strip()
        relative = Path(raw_path.strip())
        if not separator or not project or not raw_path.strip():
            raise SystemExit(
                f"Invalid --paper-rel-dir {value!r}; expected PROJECT=RELATIVE_PATH"
            )
        if relative.is_absolute() or ".." in relative.parts:
            raise SystemExit(
                f"Invalid --paper-rel-dir {value!r}; path must stay inside the project"
            )
        overrides[project] = relative.as_posix()
    return overrides


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def manuscript_tree_digest(paper_dir: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(item for item in paper_dir.rglob("*") if item.is_file()):
        relative = path.relative_to(paper_dir).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(bytes.fromhex(sha256_file(path)))
    return digest.hexdigest()


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_batch_outputs(
    output_dir: Path,
    batch_id: str,
    project_count: int,
    summary_rows: list[dict[str, Any]],
    reviews_index: dict[str, Any],
) -> None:
    ordered = sorted(
        summary_rows,
        key=lambda row: (-float(row["overall"]), row["project"]),
    )
    write_csv(output_dir / "review_scores_summary.csv", ordered)
    (output_dir / "review_scores_summary.json").write_text(
        json.dumps(
            {
                "batch_id": batch_id,
                "project_count": project_count,
                "reviewed_count": len(ordered),
                "error_count": len(reviews_index["errors"]),
                "scores": ordered,
                "errors": reviews_index["errors"],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (output_dir / "review_index.json").write_text(
        json.dumps(reviews_index, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def review_one_project(
    cfg: dict[str, Any],
    projects_dir: Path,
    project_name: str,
    paper_rel_dir: str,
    output_dir: Path,
    batch_id: str,
    position: int,
    project_count: int,
    resume: bool,
) -> tuple[str, dict[str, Any] | None, str | None]:
    project = ProjectFS(str(projects_dir), project_name)
    paper_dir = project.root / paper_rel_dir
    main_tex = paper_dir / "main.tex"
    if not main_tex.exists():
        error = f"missing {paper_rel_dir}/main.tex"
        LOGGER.warning(
            "[%d/%d] %s skipped: %s",
            position,
            project_count,
            project_name,
            error,
        )
        return project_name, None, error

    before_digest = manuscript_tree_digest(paper_dir)
    project_out = output_dir / project_name
    review_path = project_out / "review.json"
    if resume and review_path.is_file():
        try:
            review = json.loads(review_path.read_text(encoding="utf-8"))
            metadata = review.get("review_metadata", {})
            if (
                isinstance(metadata, dict)
                and metadata.get("manuscript_unchanged") is True
                and metadata.get("manuscript_tree_sha256_before_and_after")
                == before_digest
            ):
                LOGGER.info(
                    "[%d/%d] Reusing digest-matched review for %s",
                    position,
                    project_count,
                    project_name,
                )
                return (
                    project_name,
                    score_row(project_name, paper_rel_dir, review),
                    None,
                )
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            LOGGER.warning("Ignoring invalid resumable review for %s", project_name)

    LOGGER.info("[%d/%d] Reviewing %s", position, project_count, project_name)
    project_cfg = deepcopy(cfg)
    project_cfg.setdefault("revision", {})["paper_rel_dir"] = paper_rel_dir
    agent = RevisionAgent(LLMClient(project_cfg), project, project_cfg)
    try:
        raw_review = agent._get_llm_review(paper_dir)
        review = agent._normalize_review(raw_review)
        after_digest = manuscript_tree_digest(paper_dir)
        if after_digest != before_digest:
            raise RuntimeError(
                f"review-only guard failed: manuscript tree changed for {project_name}"
            )
    except Exception as exc:
        LOGGER.exception("Review failed for %s", project_name)
        return project_name, None, str(exc)

    metadata = review.setdefault("review_metadata", {})
    metadata.pop("score_label_zh", None)
    metadata.update(
        {
            "reviewed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "batch_id": batch_id,
            "review_only": True,
            "revision_agent_run_invoked": False,
            "backend": project_cfg.get("llm", {}).get("backend"),
            "model": agent.review_model,
            "reasoning_effort": agent.review_reasoning_effort
            or project_cfg.get("llm", {})
            .get("codex_cli", {})
            .get("model_reasoning_effort"),
            "paper_rel_dir": paper_rel_dir,
            "main_tex_sha256": sha256_file(main_tex),
            "manuscript_tree_sha256_before_and_after": before_digest,
            "manuscript_unchanged": True,
        }
    )
    project_out.mkdir(parents=True, exist_ok=True)
    review_path.write_text(
        json.dumps(review, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    raw_response_path = project.root / "writing/revisions/last_raw_review_response.txt"
    if raw_response_path.is_file():
        (project_out / "raw_response.txt").write_text(
            raw_response_path.read_text(encoding="utf-8"),
            encoding="utf-8",
        )
    return project_name, score_row(project_name, paper_rel_dir, review), None


def register_inventory_scores(
    output_dir: Path,
    summary_rows: list[dict[str, Any]],
    reviews_index: dict[str, Any],
) -> None:
    config_path = REPO_ROOT / "paper_inventory" / "config.json"
    inventory_path = REPO_ROOT / "paper_inventory" / "data" / "inventory.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    papers = config.get("papers", {})
    inventory_by_root = {
        str(item.get("root_path")): item
        for item in inventory.get("papers", [])
        if isinstance(item, dict)
    }

    batch_id = str(reviews_index["batch_id"])
    updated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for row in summary_rows:
        project = str(row["project"])
        root_path = f"projects/{project}"
        override = papers.get(root_path)
        if not isinstance(override, dict):
            raise ValueError(f"No registered paper_inventory entry for {root_path}")

        current_override = override.get("self_review")
        previous = inventory_by_root.get(root_path, {}).get("self_review")
        already_registered = (
            isinstance(current_override, dict)
            and current_override.get("batch_id") == batch_id
        )
        if (
            not already_registered
            and isinstance(previous, dict)
            and previous.get("score") is not None
        ):
            history = override.setdefault("self_review_history", [])
            if not isinstance(history, list):
                raise ValueError(f"{root_path}.self_review_history must be a list")
            historical = {
                **previous,
                "label": "Previous self-review",
                "superseded_at": updated_at,
                "superseded_by": batch_id,
            }
            if historical not in history:
                history.append(historical)

        review_path = output_dir / project / "review.json"
        review = json.loads(review_path.read_text(encoding="utf-8"))
        scores = review.get("scores", {})
        publishability = review.get("publishability_summary", {})
        metadata = review.get("review_metadata", {})
        if isinstance(metadata, dict):
            metadata.pop("score_label_zh", None)
        review_path.write_text(
            json.dumps(review, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        current_review_path = (
            REPO_ROOT
            / root_path
            / "writing"
            / "revisions"
            / "final_self_review.json"
        )
        current_review_path.parent.mkdir(parents=True, exist_ok=True)
        current_review_path.write_text(
            json.dumps(review, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        override["self_review"] = {
            "score": scores.get("overall"),
            "scale": 10,
            "kind": "ara_llm_self_review",
            "label": "ARA LLM review-only reassessment",
            "source": current_review_path.relative_to(REPO_ROOT).as_posix(),
            "dimensions": {
                key: scores.get(key)
                for key in ("clarity", "soundness", "significance", "novelty")
            },
            "blocking_reason": publishability.get("blocking_reason"),
            "reviewed_at": metadata.get("reviewed_at"),
            "batch_id": batch_id,
            "model": metadata.get("model"),
            "reasoning_effort": metadata.get("reasoning_effort"),
            "review_only": True,
        }
    config_path.write_text(
        json.dumps(config, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config(args.config)
    if args.reviewer_role:
        cfg.setdefault("revision", {})["reviewer_role"] = args.reviewer_role
    cfg.setdefault("revision", {})["use_external_review"] = False
    cfg.setdefault("revision", {})["enable_scientific_repair"] = False
    if cfg.get("llm", {}).get("backend") == "codex-cli":
        cfg.setdefault("llm", {}).setdefault("codex_cli", {})["sandbox"] = "read-only"
    projects_dir = Path(cfg["output"]["projects_dir"]).resolve()
    project_names = args.projects or discover_projects(projects_dir)
    paper_rel_dirs = parse_paper_rel_dirs(args.paper_rel_dir)

    if not project_names:
        raise SystemExit("No projects with writing/paper/main.tex found.")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = (
        Path(args.output_dir).resolve()
        if args.output_dir
        else default_batch_output_dir(timestamp)
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    batch_stamp = output_dir.name if args.output_dir else timestamp
    workers = max(1, int(args.workers))

    summary_rows: list[dict[str, Any]] = []
    reviews_index: dict[str, Any] = {
        "batch_id": batch_stamp,
        "review_only": True,
        "revision_agent_run_invoked": False,
        "concurrent_workers": workers,
        "projects": {},
        "errors": {},
    }

    LOGGER.info("Review batch starting for %d projects", len(project_names))
    LOGGER.info("Output directory: %s", output_dir)

    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {
            executor.submit(
                review_one_project,
                cfg,
                projects_dir,
                project_name,
                paper_rel_dirs.get(project_name, "writing/paper"),
                output_dir,
                batch_stamp,
                idx,
                len(project_names),
                args.resume,
            ): project_name
            for idx, project_name in enumerate(project_names, start=1)
        }
        for future in as_completed(futures):
            project_name, row, error = future.result()
            if error is not None:
                reviews_index["errors"][project_name] = error
            elif row is not None:
                summary_rows.append(row)
                reviews_index["projects"][project_name] = row
            write_batch_outputs(
                output_dir,
                batch_stamp,
                len(project_names),
                summary_rows,
                reviews_index,
            )

    if args.register_inventory:
        if reviews_index["errors"] or len(summary_rows) != len(project_names):
            raise SystemExit(
                "Refusing inventory registration because the review batch was incomplete"
            )
        register_inventory_scores(output_dir, summary_rows, reviews_index)

    LOGGER.info(
        "Review batch completed: %d reviewed, %d errors",
        len(summary_rows),
        len(reviews_index["errors"]),
    )
    print(str(output_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
