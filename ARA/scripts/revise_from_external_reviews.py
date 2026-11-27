#!/usr/bin/env python3
"""Import paperreview.ai links and optionally run ARA revision from them.

Supported link-file formats:
- one review URL per line
- `project_name<TAB>review_url`
- `project_name::review_url`
- `project_name,review_url`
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
from ara.tools.paper_reviewer import PaperReviewer


LOGGER = logging.getLogger("ara.external_revision")


def default_batch_output_dir(batch_stamp: str) -> Path:
    return REPO_ROOT / "reports" / "batches" / "external_review_batches" / batch_stamp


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
    parser = argparse.ArgumentParser(description="Import external reviews and run ARA revision.")
    parser.add_argument(
        "--config",
        default=str(REPO_ROOT / "config.yaml"),
        help="Path to config.yaml",
    )
    parser.add_argument(
        "--links-file",
        default=None,
        help="Path to a paperreview.ai review link file. Optional if config or projects/ auto-discovery is used.",
    )
    parser.add_argument(
        "--projects",
        nargs="*",
        default=None,
        help="Optional subset of project names to process",
    )
    parser.add_argument(
        "--import-only",
        action="store_true",
        help="Only import/cache external reviews without running the revision loop.",
    )
    parser.add_argument(
        "--max-rounds",
        type=int,
        default=None,
        help="Override revision.max_rounds for this run.",
    )
    parser.add_argument(
        "--accept-threshold",
        type=float,
        default=None,
        help="Override revision.accept_threshold for this run.",
    )
    parser.add_argument(
        "--force-refresh",
        action="store_true",
        help="Refetch external reviews instead of reusing cached imports.",
    )
    parser.add_argument(
        "--disable-scientific-repair",
        action="store_true",
        help="Disable experiment-planning / scientific-repair so the run only performs text revision.",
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
        "--output-dir",
        default=None,
        help="Optional batch summary output directory.",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config(args.config)
    cfg = deepcopy(cfg)

    revision_cfg = cfg.setdefault("revision", {})
    external_cfg = revision_cfg.setdefault("external", {})
    revision_cfg["use_external_review"] = True
    external_cfg["reuse_cached_review"] = not args.force_refresh
    if args.links_file:
        external_cfg["review_links_file"] = str(Path(args.links_file).resolve())
    if args.max_rounds is not None:
        revision_cfg["max_rounds"] = args.max_rounds
    if args.accept_threshold is not None:
        revision_cfg["accept_threshold"] = args.accept_threshold
    if args.disable_scientific_repair:
        revision_cfg["enable_scientific_repair"] = False
    if args.review_model:
        revision_cfg["review_model"] = args.review_model
    if args.revision_model:
        revision_cfg["revision_model"] = args.revision_model
    if args.review_reasoning_effort:
        revision_cfg["review_reasoning_effort_override"] = args.review_reasoning_effort
    if args.revision_reasoning_effort:
        revision_cfg["revision_reasoning_effort_override"] = args.revision_reasoning_effort

    projects_dir = Path(cfg["output"]["projects_dir"]).resolve()
    project_names = args.projects or discover_projects(projects_dir)
    if not project_names:
        raise SystemExit("No projects with writing/paper/main.tex found.")

    batch_stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = Path(args.output_dir).resolve() if args.output_dir else default_batch_output_dir(batch_stamp)
    output_dir.mkdir(parents=True, exist_ok=True)

    reviewer = PaperReviewer(cfg)
    llm = None if args.import_only else LLMClient(cfg)
    summary_rows: list[dict[str, Any]] = []

    LOGGER.info("External review batch starting for %d projects", len(project_names))
    LOGGER.info("Output directory: %s", output_dir)

    for idx, project_name in enumerate(project_names, start=1):
        LOGGER.info("[%d/%d] Processing %s", idx, len(project_names), project_name)
        project = ProjectFS(str(projects_dir), project_name)
        paper_dir = project.writing_dir / "paper"
        main_tex = paper_dir / "main.tex"
        if not main_tex.exists():
            summary_rows.append({
                "project": project_name,
                "imported": False,
                "revision_applied": False,
                "error": "missing writing/paper/main.tex",
            })
            continue

        row: dict[str, Any] = {
            "project": project_name,
            "imported": False,
            "revision_applied": False,
            "accepted": False,
            "best_score": "",
            "review_title": "",
            "match_score": "",
            "error": "",
        }

        try:
            review = reviewer.submit_and_get_review(str(paper_dir / "main.pdf"))
            project.write_json("writing/revisions/external_review_cache.json", review)
            project.write_json("writing/revisions/external_review_source.json", reviewer.last_source_metadata)
            row["imported"] = True
            row["review_title"] = reviewer.last_source_metadata.get("review_title", "")
            row["match_score"] = reviewer.last_source_metadata.get("match_score", "")

            if not args.import_only:
                agent = RevisionAgent(llm, project, cfg)
                result = agent.run()
                row["revision_applied"] = True
                row["accepted"] = result.get("accepted", False)
                row["best_score"] = result.get("best_score", "")
        except Exception as exc:
            LOGGER.exception("External review import/revision failed for %s", project_name)
            row["error"] = str(exc)

        summary_rows.append(row)

    summary_rows.sort(key=lambda item: item["project"])
    write_csv(output_dir / "summary.csv", summary_rows)
    (output_dir / "summary.json").write_text(
        json.dumps(
            {
                "batch_id": batch_stamp,
                "project_count": len(project_names),
                "results": summary_rows,
                "import_only": args.import_only,
                "links_file": external_cfg.get("review_links_file", ""),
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
