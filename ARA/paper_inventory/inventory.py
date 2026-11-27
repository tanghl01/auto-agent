"""Discover manuscripts and assemble a reviewable paper inventory.

The scanner intentionally treats submission facts differently from filesystem
clues.  It may infer that a manuscript is being drafted or appears ready to
submit, but submitted/review/revision/decision states only come from the
manually maintained configuration file.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping


SCHEMA_VERSION = "ara.paper_inventory.v2"
PAPER_ID_PATTERN = re.compile(r"^\d{8}[a-z]+\d{4}$")
FINAL_RECORD_STATUS = "final_manuscript"
DEFAULT_EXCLUDED_ROOTS = (
    ".git",
    ".venv",
    ".ara_venv",
    ".cache",
    "node_modules",
    "存档",
    "旧版ara",
)
WALK_PRUNE_PARTS = {
    ".git",
    ".venv",
    ".ara_venv",
    ".cache",
    ".lake",
    "__pycache__",
    "node_modules",
    "night_run_archives",
}
WALK_PRUNE_FILES = {".ara_codex_status.json", "last_raw_review_response.txt"}
BUILD_SUFFIXES = {
    ".aux",
    ".bbl",
    ".blg",
    ".fdb_latexmk",
    ".fls",
    ".log",
    ".out",
    ".synctex.gz",
    ".toc",
    ".xdv",
}
STATUS_LABELS = {
    "unverified": "待核实",
    "drafting": "撰写中",
    "ready_to_submit": "可投稿",
    "submitted": "已投稿",
    "under_review": "审稿中",
    "pending_editor_decision": "等待编辑决定",
    "major_revision": "大修",
    "minor_revision": "小修",
    "rejected": "已拒稿",
    "accepted": "已接收",
    "published": "已发表",
    "on_hold": "暂停",
    "withdrawn": "已撤稿",
    "abandoned": "放弃投稿",
}
MANUAL_SUBMISSION_STATUSES = {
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
ACTIVE_SUBMISSION_STATUSES = MANUAL_SUBMISSION_STATUSES - {
    "rejected",
    "withdrawn",
    "accepted",
    "published",
    "abandoned",
}
JOURNAL_CODES = {
    "aadm": "AADM（期刊缩写，名称待核实）",
    "aims": "AIMS Mathematics",
    "akce": "AKCE International Journal of Graphs and Combinatorics",
    "ejc": "European Journal of Combinatorics",
    "jbi": "Journal of Biomedical Informatics",
    "jgt": "Journal of Graph Theory",
    "jss": "Journal of Systems and Software",
}
SUPPORT_ITEMS = (
    ("manuscript_source", "论文源文件", 10),
    ("compiled_pdf", "已编译 PDF", 10),
    ("references", "参考文献库", 8),
    ("figures", "图表文件", 8),
    ("code_or_proof", "代码或形式化证明", 12),
    ("data_or_results", "数据或结果", 12),
    ("environment", "运行环境说明", 10),
    ("reproduction_guide", "复现说明", 12),
    ("artifact_manifest", "材料清单", 8),
    ("supplement", "补充/投稿材料", 5),
    ("public_release", "Zenodo 归档与 DOI", 5),
)
SUPPORT_PUBLICATION_MODES = {"zenodo_only", "github_zenodo", "not_required"}
SUPPORT_PUBLICATION_STATUSES = {
    "planned",
    "prepared",
    "draft",
    "published",
    "update_required",
    "not_required",
}
SUPPORT_PUBLICATION_MODE_LABELS = {
    "zenodo_only": "仅 Zenodo",
    "github_zenodo": "GitHub + Zenodo",
    "not_required": "无需公开发布",
}
SUPPORT_PUBLICATION_STATUS_LABELS = {
    "planned": "待整理",
    "prepared": "材料包已准备",
    "draft": "Zenodo 草稿",
    "published": "Zenodo 已归档",
    "update_required": "归档待更新",
    "not_required": "无需归档",
}


def default_repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def default_config_path() -> Path:
    return Path(__file__).with_name("config.json")


def default_output_path() -> Path:
    return Path(__file__).with_name("data") / "inventory.json"


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    config_path = Path(path) if path else default_config_path()
    if not config_path.exists():
        return {"schema_version": SCHEMA_VERSION, "papers": {}}
    with config_path.open(encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError(f"Inventory config must be a JSON object: {config_path}")
    papers = payload.get("papers", {})
    if not isinstance(papers, dict):
        raise ValueError("config.papers must be an object keyed by repository-relative paper root")
    return payload


def write_inventory(payload: Mapping[str, Any], path: str | Path | None = None) -> Path:
    output_path = Path(path) if path else default_output_path()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return output_path


def build_inventory(
    repo_root: str | Path | None = None,
    config: Mapping[str, Any] | None = None,
    config_path: str | Path | None = None,
) -> dict[str, Any]:
    root = Path(repo_root or default_repo_root()).resolve()
    if config is None:
        config = load_config(config_path)
    config = dict(config)
    paper_overrides = config.get("papers", {})
    require_registration = config.get("require_registration") is True
    _validate_support_publication_policy(config.get("support_publication"))
    _validate_registry_overrides(paper_overrides, require_registration)
    excluded_roots = set(DEFAULT_EXCLUDED_ROOTS)
    excluded_roots.update(str(item) for item in config.get("exclude_roots", []))

    records = _discover_record_roots(root, config, excluded_roots)
    warnings: list[str] = []
    record_paths = {_rel(record, root) for record, _ in records}
    merged_sources: set[str] = set()
    merged_by_target: dict[str, list[str]] = defaultdict(list)
    for source, override in paper_overrides.items():
        if not isinstance(override, Mapping) or not override.get("merge_into"):
            continue
        target = str(override["merge_into"]).strip("/")
        if source not in record_paths:
            continue
        if target not in record_paths or target == source:
            warnings.append(f"{source}: invalid merge_into target: {target}")
            continue
        merged_sources.add(source)
        merged_by_target[target].append(source)

    papers: list[dict[str, Any]] = []
    for record_path, manuscript_dirs in records:
        rel_root = _rel(record_path, root)
        override = paper_overrides.get(rel_root, {})
        if override.get("exclude") is True or rel_root in merged_sources:
            continue
        if require_registration and override.get("record_status") != FINAL_RECORD_STATUS:
            warnings.append(f"{rel_root}: omitted because it is not registered as {FINAL_RECORD_STATUS}")
            continue
        try:
            papers.append(
                _build_paper_record(
                    root,
                    record_path,
                    manuscript_dirs,
                    override,
                    sorted(merged_by_target.get(rel_root, [])),
                    config,
                )
            )
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            warnings.append(f"{rel_root}: scan failed: {exc}")

    papers.sort(key=lambda item: (item["title"].casefold(), item["root_path"]))
    papers.sort(
        key=lambda item: item.get("metadata", {}).get("status_updated_at") or "",
        reverse=True,
    )
    statuses = Counter(paper["submission"]["status"] for paper in papers)
    screening_dispositions = Counter(
        paper.get("submission_screening", {}).get("disposition")
        for paper in papers
        if paper.get("submission_screening", {}).get("disposition")
    )
    journals = Counter(
        paper["target_journal"]["name"]
        for paper in papers
        if paper["target_journal"]["name"]
    )
    support_scores = [paper["support"]["score"] for paper in papers]
    support_publication_modes = Counter(
        paper.get("support", {}).get("publication", {}).get("mode")
        for paper in papers
        if paper.get("support", {}).get("publication", {}).get("mode")
    )
    support_publication_statuses = Counter(
        paper.get("support", {}).get("publication", {}).get("status")
        for paper in papers
        if paper.get("support", {}).get("publication", {}).get("status")
    )
    scored_papers = [paper for paper in papers if paper["self_review"]["score"] is not None]
    papers_with_authors = [paper for paper in papers if paper.get("authors", {}).get("names")]
    papers_with_generation_records = [
        paper
        for paper in papers
        if paper.get("research_records", {}).get("generation", {}).get("count", 0)
    ]
    papers_with_experiment_records = [
        paper
        for paper in papers
        if paper.get("research_records", {}).get("experiments", {}).get("count", 0)
    ]
    papers_with_internal_revision_records = [
        paper
        for paper in papers
        if paper.get("research_records", {}).get("internal_revisions", {}).get("count", 0)
    ]
    summary = {
        "total": len(papers),
        "registered": sum(bool(paper.get("metadata", {}).get("paper_id")) for paper in papers),
        "statuses": dict(sorted(statuses.items())),
        "status_labels": STATUS_LABELS,
        "submission_screening": dict(sorted(screening_dispositions.items())),
        "target_journals": dict(journals.most_common()),
        "with_self_score": len(scored_papers),
        "without_self_score": len(papers) - len(scored_papers),
        "with_authors": len(papers_with_authors),
        "without_authors": len(papers) - len(papers_with_authors),
        "with_generation_records": len(papers_with_generation_records),
        "with_experiment_records": len(papers_with_experiment_records),
        "with_internal_revision_records": len(papers_with_internal_revision_records),
        "average_self_score": round(
            sum(float(paper["self_review"]["score"]) for paper in scored_papers)
            / len(scored_papers),
            2,
        )
        if scored_papers
        else None,
        "average_support_score": round(sum(support_scores) / len(support_scores), 1)
        if support_scores
        else None,
        "support_publication_modes": dict(sorted(support_publication_modes.items())),
        "support_publication_statuses": dict(sorted(support_publication_statuses.items())),
        "with_zenodo_doi": sum(
            bool(paper.get("support", {}).get("publication", {}).get("zenodo", {}).get("version_doi"))
            for paper in papers
        ),
        "zenodo_archived": support_publication_statuses.get("published", 0),
        "with_github_and_zenodo_policy": support_publication_modes.get("github_zenodo", 0),
        "ready_to_submit": statuses.get("ready_to_submit", 0),
        "active_submissions": sum(
            statuses.get(status, 0) for status in ACTIVE_SUBMISSION_STATUSES
        ),
        "needs_attention": sum(bool(paper["needs_attention"]) for paper in papers),
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": ".",
        "summary": summary,
        "methodology": {
            "scope": "Current ARA repository; archive, legacy, cache and dependency roots are excluded.",
            "latest_version": "Manual override, then canonical manuscript variant/source, with Git last-change evidence when available.",
            "submission_truth": "Submitted and later states are accepted only from config.json manual records.",
            "support_score": "Weighted file-presence checklist; it measures material completeness, not scientific quality.",
            "support_publication": "Static artifacts default to Zenodo-only; maintained software may use GitHub plus a versioned Zenodo archive.",
            "self_score": "Extracted from an existing self-review/readiness artifact or supplied manually; it is not external peer review.",
            "registration": "Formal dashboard records are explicitly registered in paper_inventory/config.json with stable IDs and title history.",
            "sorting": "Records are sorted by the latest manuscript, title, submission, decision, or manually recorded status update.",
        },
        "papers": papers,
        "warnings": warnings,
    }


def _validate_registry_overrides(
    paper_overrides: Any,
    require_registration: bool,
) -> None:
    if not isinstance(paper_overrides, Mapping):
        raise ValueError("config.papers must be an object")
    registered_ids: dict[str, str] = {}
    required_fields = {
        "paper_id",
        "project_name",
        "created_at",
        "domain",
        "subdomain",
        "title",
        "title_history",
        "record_status",
    }
    for root_path, raw_override in paper_overrides.items():
        if not isinstance(raw_override, Mapping):
            raise ValueError(f"config.papers[{root_path!r}] must be an object")
        manual_authors = raw_override.get("authors")
        if manual_authors is not None:
            if not isinstance(manual_authors, list) or not manual_authors:
                raise ValueError(f"{root_path}: authors must be an array of non-empty strings")
            normalized_authors: list[str] = []
            for author in manual_authors:
                if not isinstance(author, str) or not author.strip():
                    raise ValueError(f"{root_path}: authors must be an array of non-empty strings")
                normalized = author.strip().casefold()
                if normalized in normalized_authors:
                    raise ValueError(f"{root_path}: authors must not contain duplicates")
                normalized_authors.append(normalized)
        if raw_override.get("exclude") is True or raw_override.get("merge_into"):
            continue
        is_final = raw_override.get("record_status") == FINAL_RECORD_STATUS
        if require_registration and not is_final:
            continue
        if not is_final and not raw_override.get("paper_id"):
            continue
        missing = sorted(field for field in required_fields if field not in raw_override)
        if missing:
            raise ValueError(f"{root_path}: missing registry fields: {', '.join(missing)}")
        paper_id = str(raw_override["paper_id"])
        if not PAPER_ID_PATTERN.fullmatch(paper_id):
            raise ValueError(f"{root_path}: invalid paper_id: {paper_id}")
        created_at = str(raw_override["created_at"])
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", created_at):
            raise ValueError(f"{root_path}: created_at must use YYYY-MM-DD")
        domain = str(raw_override["domain"])
        subdomain = str(raw_override["subdomain"])
        expected_prefix = f"{created_at.replace('-', '')}{domain}{subdomain}"
        if not paper_id.startswith(expected_prefix):
            raise ValueError(
                f"{root_path}: paper_id must start with creation date + domain + subdomain: {expected_prefix}"
            )
        previous_root = registered_ids.get(paper_id)
        if previous_root:
            raise ValueError(f"duplicate paper_id {paper_id}: {previous_root}, {root_path}")
        registered_ids[paper_id] = str(root_path)
        if not isinstance(raw_override.get("title_history"), list):
            raise ValueError(f"{root_path}: title_history must be an array")
        _validate_support_publication(root_path, raw_override.get("support"))
        screening = raw_override.get("submission_screening")
        if screening is not None:
            if not isinstance(screening, Mapping):
                raise ValueError(f"{root_path}: submission_screening must be an object")
            disposition = screening.get("disposition")
            if disposition not in {"retain_candidate", "abandon"}:
                raise ValueError(f"{root_path}: invalid submission_screening disposition: {disposition}")
            reason_codes = screening.get("reason_codes")
            if not isinstance(reason_codes, list) or not reason_codes:
                raise ValueError(f"{root_path}: submission_screening.reason_codes must be a non-empty array")
            submission = raw_override.get("submission", {})
            submission_status = submission.get("status") if isinstance(submission, Mapping) else None
            if disposition == "abandon" and submission_status != "abandoned":
                tracks_active_submission = (
                    submission_status in ACTIVE_SUBMISSION_STATUSES
                    and "active_submission_no_further_investment" in reason_codes
                )
                if not tracks_active_submission:
                    raise ValueError(
                        f"{root_path}: abandoned screening must use "
                        "submission.status=abandoned unless an active submission is "
                        "preserved with reason code active_submission_no_further_investment"
                    )
            if disposition == "retain_candidate" and submission_status == "abandoned":
                raise ValueError(f"{root_path}: retained screening cannot use submission.status=abandoned")


def _validate_support_publication_policy(policy: Any) -> None:
    if policy is None:
        return
    if not isinstance(policy, Mapping):
        raise ValueError("config.support_publication must be an object")
    for field in ("default_mode", "abandoned_mode"):
        mode = policy.get(field)
        if mode is not None and mode not in SUPPORT_PUBLICATION_MODES:
            raise ValueError(f"config.support_publication.{field} has invalid mode: {mode}")
    infer = policy.get("infer_github_mode_from_existing_url")
    if infer is not None and not isinstance(infer, bool):
        raise ValueError("config.support_publication.infer_github_mode_from_existing_url must be boolean")
    environment = policy.get("zenodo_environment")
    if environment is not None and environment not in {"sandbox", "production"}:
        raise ValueError(f"config.support_publication.zenodo_environment is invalid: {environment}")


def _validate_support_publication(root_path: str, support: Any) -> None:
    if support is None:
        return
    if not isinstance(support, Mapping):
        raise ValueError(f"{root_path}: support must be an object")
    publication = support.get("publication")
    if publication is None:
        return
    if not isinstance(publication, Mapping):
        raise ValueError(f"{root_path}: support.publication must be an object")
    mode = publication.get("mode")
    if mode is not None and mode not in SUPPORT_PUBLICATION_MODES:
        raise ValueError(f"{root_path}: invalid support.publication.mode: {mode}")
    status = publication.get("status")
    if status is not None and status not in SUPPORT_PUBLICATION_STATUSES:
        raise ValueError(f"{root_path}: invalid support.publication.status: {status}")
    for section in ("zenodo", "github"):
        value = publication.get(section)
        if value is not None and not isinstance(value, Mapping):
            raise ValueError(f"{root_path}: support.publication.{section} must be an object")
    if mode == "not_required" and status not in {None, "not_required"}:
        raise ValueError(f"{root_path}: not_required publication mode must use status=not_required")
    if status == "not_required" and mode not in {None, "not_required"}:
        raise ValueError(f"{root_path}: not_required publication status must use mode=not_required")
    zenodo = publication.get("zenodo", {})
    if status == "published" and not zenodo.get("version_doi"):
        raise ValueError(f"{root_path}: published Zenodo support requires zenodo.version_doi")
    if status == "published" and zenodo.get("environment") == "sandbox":
        raise ValueError(f"{root_path}: sandbox deposits cannot be registered as published support")
    github = publication.get("github", {})
    if mode == "github_zenodo" and not (
        github.get("repository_url") or github.get("release_url") or support.get("public_url")
    ):
        raise ValueError(f"{root_path}: github_zenodo mode requires a GitHub repository or release URL")


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    normalized = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _status_updated_at(
    override: Mapping[str, Any],
    version: Mapping[str, Any],
    submission: Mapping[str, Any],
) -> str | None:
    candidates: list[Any] = [
        override.get("status_updated_at"),
        version.get("changed_at"),
        submission.get("submitted_at"),
        submission.get("decision_at"),
    ]
    title_history = override.get("title_history", [])
    if isinstance(title_history, list):
        for entry in title_history:
            if isinstance(entry, Mapping):
                candidates.extend((entry.get("changed_at"), entry.get("valid_from"), entry.get("valid_to")))
    rounds = submission.get("rounds", [])
    if isinstance(rounds, list):
        for round_payload in rounds:
            if isinstance(round_payload, Mapping):
                candidates.append(round_payload.get("received_at"))
    parsed = [timestamp for value in candidates if (timestamp := _parse_timestamp(value)) is not None]
    return max(parsed).isoformat() if parsed else None


def _overdue_revision_due_at(
    submission: Mapping[str, Any],
    *,
    now: datetime | None = None,
) -> str | None:
    if submission.get("status") not in {"major_revision", "minor_revision"}:
        return None
    rounds = submission.get("rounds", [])
    if not isinstance(rounds, list):
        return None
    current_round = submission.get("current_round")
    round_payloads = [item for item in rounds if isinstance(item, Mapping)]
    candidates = (
        round_payloads[-1:]
        if current_round is None
        else [item for item in round_payloads if item.get("round") == current_round]
    )
    if not candidates:
        candidates = round_payloads[-1:]
    reference = now or datetime.now(timezone.utc)
    for item in candidates:
        raw_due_at = item.get("due_at")
        due_at = _parse_timestamp(raw_due_at)
        if due_at is None:
            continue
        date_only = isinstance(raw_due_at, str) and re.fullmatch(
            r"\d{4}-\d{2}-\d{2}", raw_due_at.strip()
        )
        overdue = due_at.date() < reference.date() if date_only else due_at < reference
        if overdue:
            return str(raw_due_at).strip()
    return None


def _discover_record_roots(
    root: Path,
    config: Mapping[str, Any],
    excluded_roots: set[str],
) -> list[tuple[Path, list[Path]]]:
    grouped: dict[Path, set[Path]] = {}

    paper_root = root / "paper"
    if paper_root.is_dir():
        for child in sorted(paper_root.iterdir()):
            if child.is_dir() and not _is_excluded(child, root, excluded_roots):
                dirs = _manuscript_dirs_for_record(child)
                if dirs:
                    grouped.setdefault(child.resolve(), set()).update(dirs)

    projects_root = root / "projects"
    if projects_root.is_dir():
        for project in sorted(projects_root.iterdir()):
            if not project.is_dir() or _is_excluded(project, root, excluded_roots):
                continue
            dirs = _manuscript_dirs_for_record(project)
            if dirs:
                grouped.setdefault(project.resolve(), set()).update(dirs)

    for raw_path in config.get("include_paths", []):
        candidate = (root / str(raw_path)).resolve()
        if not candidate.is_dir() or not _inside(candidate, root):
            continue
        dirs = _manuscript_dirs_for_record(candidate)
        if _has_manuscript(candidate):
            dirs.add(candidate)
        if dirs:
            grouped.setdefault(candidate, set()).update(dirs)

    return [(record, sorted(dirs)) for record, dirs in sorted(grouped.items())]


def _manuscript_dirs_for_record(record: Path) -> set[Path]:
    candidates: set[Path] = set()
    direct = (
        record,
        record / "latex",
        record / "writing" / "paper",
        record / "writing" / "math_manuscript" / "manuscript_build",
        record / "drafts" / "claim_backed",
    )
    for candidate in direct:
        if candidate.is_dir() and _has_manuscript(candidate):
            candidates.add(candidate.resolve())

    writing = record / "writing"
    if writing.is_dir():
        for candidate in writing.glob("paper*"):
            name = candidate.name.casefold()
            if (
                candidate.is_dir()
                and name not in {"paper_cn", "paper_zh", "paper_chinese"}
                and _has_manuscript(candidate)
            ):
                candidates.add(candidate.resolve())
    return candidates


def _has_manuscript(directory: Path) -> bool:
    names = (
        "main.tex",
        "main.pdf",
        "draft_manuscript.tex",
        "draft_manuscript.pdf",
        "manuscript.tex",
        "manuscript.pdf",
    )
    if any((directory / name).is_file() for name in names):
        return True
    return any(directory.glob("main.v*.tex")) or any(directory.glob("main.v*.pdf"))


def _build_paper_record(
    repo_root: Path,
    record_root: Path,
    manuscript_dirs: list[Path],
    override: Mapping[str, Any],
    related_roots: list[str],
    inventory_config: Mapping[str, Any],
) -> dict[str, Any]:
    manual_manuscript_dir = override.get("manuscript_dir")
    if manual_manuscript_dir:
        selected_dir = (repo_root / str(manual_manuscript_dir)).resolve()
        if not _inside(selected_dir, record_root) or not selected_dir.is_dir():
            raise ValueError(f"invalid manuscript_dir override: {manual_manuscript_dir}")
        if selected_dir not in manuscript_dirs:
            manuscript_dirs = [*manuscript_dirs, selected_dir]
    else:
        selected_dir = max(manuscript_dirs, key=_manuscript_dir_rank)

    source = _select_source(selected_dir, repo_root, override.get("latest_source"))
    pdf = _select_pdf(selected_dir, repo_root, override.get("latest_pdf"))
    if source is None and pdf is None:
        raise ValueError("no canonical manuscript source or PDF found")
    version_basis = source or pdf
    version = _version_evidence(version_basis, repo_root, override.get("version"))
    detected_title = _extract_title(source)
    title = str(override.get("title") or detected_title or _humanize_slug(record_root.name))
    paper_id = str(override.get("paper_id") or _paper_id(record_root, repo_root))
    authors = _apply_author_defaults(
        _extract_authors(source, repo_root),
        inventory_config.get("defaults", {}),
        paper_id,
        override.get("created_at"),
        override.get("authors"),
    )

    configured_related = override.get("related_projects", [])
    if isinstance(configured_related, str):
        configured_related = [configured_related]
    if not isinstance(configured_related, list):
        configured_related = []
    related_roots = sorted(
        {
            *related_roots,
            *(str(path) for path in configured_related if isinstance(path, str) and path),
        }
    )

    files, scan_truncated = _collect_files(record_root)
    readiness_path, readiness = _find_readiness(files)
    self_review = _find_self_review(files, repo_root, override.get("self_review"))
    target_journal = _target_journal(
        override,
        readiness,
        selected_dir,
        record_root,
        files,
    )
    submission = _submission_record(
        override,
        readiness,
        inventory_config.get("defaults", {}),
        authors,
    )
    llm_revision = override.get("llm_revision", {})
    if not isinstance(llm_revision, Mapping):
        llm_revision = {}
    submission_screening = override.get("submission_screening", {})
    if not isinstance(submission_screening, Mapping):
        submission_screening = {}
    support = _support_record(
        repo_root,
        record_root,
        files,
        source,
        pdf,
        override.get("support", {}),
        submission.get("status"),
        inventory_config.get("support_publication", {}),
    )
    review_files = _review_files(files, repo_root, self_review.get("source"))
    research_records = _research_records(
        repo_root,
        record_root,
        related_roots,
        override,
        inventory_config,
    )
    variants = []
    for variant_dir in sorted(set(manuscript_dirs)):
        variant_source = _select_source(variant_dir, repo_root, None)
        variant_pdf = _select_pdf(variant_dir, repo_root, None)
        variants.append(
            {
                "label": _variant_label(record_root, variant_dir),
                "directory": _rel(variant_dir, repo_root),
                "source": _rel_or_none(variant_source, repo_root),
                "pdf": _rel_or_none(variant_pdf, repo_root),
                "selected": variant_dir == selected_dir,
            }
        )

    notes = override.get("notes", [])
    if isinstance(notes, str):
        notes = [notes]
    needs_attention: list[str] = []
    title_history = override.get("title_history", [])
    if not isinstance(title_history, list):
        title_history = []
    if detected_title and override.get("title") and detected_title != title:
        needs_attention.append("主稿标题与注册标题不一致，请更新 title 和 title_history")
    if not override.get("paper_id"):
        needs_attention.append("尚未注册稳定论文 ID")
    if self_review["score"] is None:
        needs_attention.append("缺少可识别的自评分")
    if not target_journal["name"]:
        needs_attention.append("尚未记录目标期刊")
    if pdf is None:
        needs_attention.append("缺少已编译 PDF")
    if support["score"] < 60:
        needs_attention.append("支撑材料完备度低于 60")
    publication = support.get("publication", {})
    if (
        submission["status"]
        in {
            "ready_to_submit",
            "submitted",
            "under_review",
            "major_revision",
            "minor_revision",
            "accepted",
            "published",
        }
        and publication.get("mode") != "not_required"
        and publication.get("status") != "published"
    ):
        needs_attention.append("支撑材料尚未形成 Zenodo 版本 DOI")
    if scan_truncated:
        needs_attention.append("文件数量较多，自动材料扫描已截断")
    if submission["status"] in MANUAL_SUBMISSION_STATUSES:
        if not submission.get("journal"):
            needs_attention.append("投稿状态已记录，但缺少实际投稿期刊")
        if not submission.get("submitted_by"):
            needs_attention.append("投稿状态已记录，但缺少投稿人")
        if not submission.get("submitted_at"):
            needs_attention.append("投稿状态已记录，但缺少投稿日期")
    overdue_due_at = _overdue_revision_due_at(submission)
    if overdue_due_at:
        needs_attention.append(
            f"返修期限已过（{overdue_due_at}），请立即确认期刊系统状态并处理返修"
        )

    source_kind = "curated_paper" if _rel(record_root, repo_root).startswith("paper/") else "project"
    readiness_ready = readiness.get("ready_for_submission") if readiness else None
    status_updated_at = _status_updated_at(override, version, submission)
    return {
        "id": paper_id,
        "title": title,
        "root_path": _rel(record_root, repo_root),
        "related_roots": related_roots,
        "source_kind": source_kind,
        "metadata": {
            "paper_id": override.get("paper_id"),
            "project_name": override.get("project_name") or record_root.name,
            "created_at": override.get("created_at"),
            "domain": override.get("domain"),
            "subdomain": override.get("subdomain"),
            "record_status": override.get("record_status"),
            "title": title,
            "title_history": title_history,
            "authors": authors["names"],
            "authors_source": authors["source"],
            "review_file": override.get("review_file")
            or (f"paper_inventory/reviews/{paper_id}.md" if override.get("paper_id") else None),
            "status_updated_at": status_updated_at,
        },
        "manuscript": {
            "directory": _rel(selected_dir, repo_root),
            "source": _rel_or_none(source, repo_root),
            "pdf": _rel_or_none(pdf, repo_root),
            "version": version,
            "variants": variants,
        },
        "authors": authors,
        "self_review": self_review,
        "target_journal": target_journal,
        "submission": submission,
        "llm_revision": dict(llm_revision),
        "submission_screening": dict(submission_screening),
        "readiness": {
            "ready_for_submission": readiness_ready,
            "source": _rel_or_none(readiness_path, repo_root),
            "blocking_reason": readiness.get("blocking_reason") if readiness else None,
        },
        "support": support,
        "review_files": review_files,
        "research_records": research_records,
        "notes": list(notes),
        "needs_attention": needs_attention,
        "manual_override": bool(override),
    }


def _manuscript_dir_rank(directory: Path) -> tuple[int, float, str]:
    name = directory.name.casefold()
    if name.startswith("paper_") and name not in {"paper_cn", "paper_zh"}:
        preference = 50
    elif name == "paper":
        preference = 40
    elif name == "latex":
        preference = 35
    elif name == "manuscript_build":
        preference = 30
    elif name == "claim_backed":
        preference = 20
    else:
        preference = 10
    try:
        modified = max((path.stat().st_mtime for path in directory.glob("*.*")), default=0.0)
    except OSError:
        modified = 0.0
    return preference, modified, directory.as_posix()


def _select_source(
    directory: Path,
    repo_root: Path,
    manual_path: Any,
) -> Path | None:
    if manual_path:
        candidate = (repo_root / str(manual_path)).resolve()
        if candidate.is_file() and _inside(candidate, directory):
            return candidate
        raise ValueError(f"invalid latest_source override: {manual_path}")
    candidates = [path for path in directory.glob("*.tex") if _looks_like_main_tex(path)]
    candidates.extend(path for path in directory.glob("*.md") if path.name.casefold() in {"paper.md", "manuscript.md"})
    if not candidates:
        return None
    return max(candidates, key=_source_rank)


def _source_rank(path: Path) -> tuple[int, int, float, str]:
    name = path.name.casefold()
    version_match = re.search(r"(?:^|[._-])v(\d+)(?:[._-]|$)", name)
    version = int(version_match.group(1)) if version_match else 0
    if name == "main.tex":
        preference = 60
    elif name.startswith("main.v"):
        preference = 55
    elif name == "draft_manuscript.tex":
        preference = 45
    elif "manuscript" in name:
        preference = 40
    elif name in {"paper.tex", "paper.md", "manuscript.md"}:
        preference = 35
    else:
        preference = 10
    return preference, version, path.stat().st_mtime, path.name


def _looks_like_main_tex(path: Path) -> bool:
    name = path.name.casefold()
    if any(token in name for token in ("cover", "supplement", "appendix", ".zh", "_zh", "_cn")):
        return False
    if name in {"main.tex", "draft_manuscript.tex", "manuscript.tex", "paper.tex"}:
        return True
    return bool(re.match(r"main[._-]v\d+\.tex$", name))


def _select_pdf(directory: Path, repo_root: Path, manual_path: Any) -> Path | None:
    if manual_path:
        candidate = (repo_root / str(manual_path)).resolve()
        if candidate.is_file() and _inside(candidate, directory):
            return candidate
        raise ValueError(f"invalid latest_pdf override: {manual_path}")
    candidates = [
        path
        for path in directory.glob("*.pdf")
        if not any(token in path.name.casefold() for token in ("cover", "supplement", ".zh", "_zh", "_cn"))
    ]
    if not candidates:
        return None
    return max(candidates, key=_pdf_rank)


def _pdf_rank(path: Path) -> tuple[int, int, float, str]:
    name = path.name.casefold()
    version_match = re.search(r"(?:^|[._-])v(\d+)(?:[._-]|$)", name)
    version = int(version_match.group(1)) if version_match else 0
    preference = 60 if name == "main.pdf" else 55 if name.startswith("main.v") else 40 if "manuscript" in name else 10
    return preference, version, path.stat().st_mtime, path.name


def _version_evidence(path: Path, repo_root: Path, manual_version: Any) -> dict[str, Any]:
    git_data = _git_last_change(repo_root, path)
    version_match = re.search(r"(?:^|[._-])v(\d+)(?:[._-]|$)", path.name.casefold())
    if manual_version:
        label = str(manual_version)
        basis = "manual"
    elif version_match:
        label = f"v{version_match.group(1)}"
        basis = "filename"
    elif git_data:
        label = f"git:{git_data['commit'][:8]}"
        basis = "git"
    else:
        label = "workspace"
        basis = "filesystem"
    changed_at = git_data["changed_at"] if git_data else datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
    return {
        "label": label,
        "basis": basis,
        "changed_at": changed_at,
        "git_commit": git_data["commit"] if git_data else None,
        "file": _rel(path, repo_root),
    }


def _git_last_change(repo_root: Path, path: Path) -> dict[str, str] | None:
    try:
        result = subprocess.run(
            ["git", "log", "-1", "--format=%H%x1f%cI", "--", _rel(path, repo_root)],
            cwd=repo_root,
            text=True,
            capture_output=True,
            check=False,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    value = result.stdout.strip()
    if not value or "\x1f" not in value:
        return None
    commit, changed_at = value.split("\x1f", 1)
    return {"commit": commit, "changed_at": changed_at}


def _extract_title(source: Path | None) -> str | None:
    if source is None or not source.exists():
        return None
    text = source.read_text(encoding="utf-8", errors="replace")
    if source.suffix.casefold() == ".md":
        match = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
        return match.group(1).strip() if match else None
    text = re.sub(r"(?<!\\)%.*", "", text)
    match = re.search(r"\\title(?:\[[^\]]*\])?\s*\{", text)
    if not match:
        return None
    start = match.end()
    depth = 1
    index = start
    while index < len(text) and depth:
        if text[index] == "{" and (index == 0 or text[index - 1] != "\\"):
            depth += 1
        elif text[index] == "}" and (index == 0 or text[index - 1] != "\\"):
            depth -= 1
        index += 1
    if depth:
        return None
    raw = text[start : index - 1]
    for _ in range(4):
        raw = re.sub(r"\\[A-Za-z]+\*?(?:\[[^\]]*\])?\{([^{}]*)\}", r"\1", raw)
    raw = re.sub(r"\\[A-Za-z]+\*?", " ", raw)
    raw = raw.replace("\\\\", " ").replace("\\(", "").replace("\\)", "")
    raw = raw.replace("~", " ").replace("\\&", "&").replace("\\_", "_")
    return re.sub(r"\s+", " ", raw).strip() or None


def _balanced_latex_arguments(text: str, command: str) -> list[str]:
    pattern = re.compile(rf"\\{re.escape(command)}\*?(?:\[[^\]]*\])?\s*\{{")
    values: list[str] = []
    offset = 0
    while match := pattern.search(text, offset):
        start = match.end()
        depth = 1
        index = start
        while index < len(text) and depth:
            if text[index] == "{" and (index == 0 or text[index - 1] != "\\"):
                depth += 1
            elif text[index] == "}" and (index == 0 or text[index - 1] != "\\"):
                depth -= 1
            index += 1
        if depth:
            break
        values.append(text[start : index - 1])
        offset = index
    return values


def _clean_author_name(raw: str) -> str | None:
    value = raw
    value = re.sub(r"\\textsuperscript\s*\{[^{}]*\}", " ", value)
    for _ in range(4):
        value = re.sub(r"\\(?:fnm|sur|given|family)\s*\{([^{}]*)\}", r"\1", value)
        value = re.sub(
            r"\\(?:affil|affiliation|corref|thanks|email|ead|orcid|inst|authorref)"
            r"(?:\[[^\]]*\])?\s*\{[^{}]*\}",
            " ",
            value,
        )
    value = re.sub(r"\\(?:corrauth|correspondingauthor|and)\b", " ", value)
    value = re.sub(r"\\[A-Za-z]+\*?(?:\[[^\]]*\])?", " ", value)
    value = value.replace("~", " ").replace("\\&", "&").replace("\\_", "_")
    value = re.sub(r"[{}]", " ", value)
    value = re.sub(r"\s+", " ", value).strip(" ,;:\\")
    if not value or "@" in value:
        return None
    affiliation_tokens = (
        "university",
        "institute",
        "department",
        "school of",
        "laboratory",
        "academy",
        "college",
        "shanghai 20",
    )
    if any(token in value.casefold() for token in affiliation_tokens):
        return None
    return value


def _extract_authors(source: Path | None, repo_root: Path) -> dict[str, Any]:
    result = {
        "names": [],
        "source": _rel_or_none(source, repo_root),
        "status": "source_unavailable",
        "anonymous": False,
    }
    if source is None or not source.exists():
        return result
    text = source.read_text(encoding="utf-8", errors="replace")
    if source.suffix.casefold() == ".md":
        match = re.search(r"^authors?\s*:\s*(.+)$", text, re.IGNORECASE | re.MULTILINE)
        if not match:
            result["status"] = "not_declared"
            return result
        names = [name.strip() for name in re.split(r"\s*[,;]\s*", match.group(1)) if name.strip()]
    else:
        text = re.sub(r"(?<!\\)%.*", "", text)
        arguments = _balanced_latex_arguments(text, "author")
        if not arguments:
            result["status"] = "not_declared"
            return result
        names = []
        for argument in arguments:
            raw_author_line = re.split(r"\\\\(?:\[[^\]]*\])?", argument, maxsplit=1)[0]
            raw_author_line = re.sub(
                r"\\and\b", " and ", raw_author_line, flags=re.IGNORECASE
            )
            author_line = _clean_author_name(raw_author_line)
            if not author_line:
                continue
            uses_comma_list = re.search(
                r",\s*and\b", author_line, flags=re.IGNORECASE
            )
            separator = (
                r"\s*,\s*and\s+|\s+and\s+|\\and\b|\s*[,;]\s*"
                if uses_comma_list
                else r"\s+and\s+|\\and\b|\s*;\s*"
            )
            for candidate in re.split(separator, author_line, flags=re.IGNORECASE):
                if name := _clean_author_name(candidate):
                    names.append(name)
    deduplicated: list[str] = []
    for name in names:
        if name not in deduplicated:
            deduplicated.append(name)
    result["names"] = deduplicated
    result["anonymous"] = any("anonymous" in name.casefold() for name in deduplicated)
    result["status"] = "declared" if deduplicated else "declared_blank"
    return result


def _default_author_people(defaults: Any) -> list[dict[str, Any]]:
    if not isinstance(defaults, Mapping):
        return []
    configured = defaults.get("authors", [])
    if not isinstance(configured, list):
        return []
    people: list[dict[str, Any]] = []
    for entry in configured:
        if not isinstance(entry, Mapping):
            continue
        name = str(entry.get("name") or "").strip()
        if not name:
            continue
        person = dict(entry)
        person["name"] = name
        name_zh = str(person.get("name_zh") or "").strip()
        person["name_zh"] = name_zh or None
        person["display_name"] = f"{name_zh}（{name}）" if name_zh else name
        affiliation_ids = person.get("affiliation_ids", [])
        person["affiliation_ids"] = affiliation_ids if isinstance(affiliation_ids, list) else []
        people.append(person)
    return people


def _apply_author_defaults(
    extracted: Mapping[str, Any],
    defaults: Any,
    paper_id: str | None = None,
    created_at: Any = None,
    manual: Any = None,
) -> dict[str, Any]:
    result = dict(extracted)
    defaults = defaults if isinstance(defaults, Mapping) else {}
    default_people = _default_author_people(defaults)
    extracted_names = extracted.get("names", [])
    if not isinstance(extracted_names, list):
        extracted_names = []
    if manual is not None:
        if not isinstance(manual, list):
            raise ValueError("paper authors must be an array of non-empty strings")
        names = [str(name).strip() for name in manual]
        defaults_by_name = {
            str(person.get("name") or "").casefold(): person for person in default_people
        }
        people: list[dict[str, Any]] = []
        for name in names:
            default_person = defaults_by_name.get(name.casefold())
            if default_person:
                people.append(dict(default_person))
            else:
                people.append(
                    {
                        "name": name,
                        "name_zh": None,
                        "display_name": name,
                        "affiliation_ids": [],
                    }
                )
        affiliation_ids = {
            str(affiliation_id)
            for person in people
            for affiliation_id in person.get("affiliation_ids", [])
        }
        configured_affiliations = defaults.get("affiliations", [])
        affiliations = (
            [
                dict(affiliation)
                for affiliation in configured_affiliations
                if isinstance(affiliation, Mapping)
                and str(affiliation.get("id") or "") in affiliation_ids
            ]
            if isinstance(configured_affiliations, list)
            else []
        )
        result.update(
            {
                "names": names,
                "people": people,
                "source": "paper_inventory/config.json",
                "manuscript_source": extracted.get("source"),
                "manuscript_names": extracted_names,
                "status": "manual",
                "defaulted": False,
                "anonymous": bool(extracted.get("anonymous")),
                "affiliations": affiliations,
                "funding": [],
                "metadata_source_paper_id": (
                    defaults.get("metadata_source_paper_id")
                    if any(name.casefold() in defaults_by_name for name in names)
                    else None
                ),
                "metadata_source_manuscript": (
                    defaults.get("metadata_source_manuscript")
                    if any(name.casefold() in defaults_by_name for name in names)
                    else None
                ),
            }
        )
        return result

    effective_from = str(defaults.get("authors_effective_from") or "").strip()
    created_date = str(created_at or "").strip()[:10]
    eligible_for_defaults = bool(default_people) and (
        not effective_from or bool(created_date and created_date >= effective_from)
    )
    use_defaults = eligible_for_defaults and (
        not extracted_names or bool(extracted.get("anonymous"))
    )
    source_profile = bool(
        paper_id and paper_id == str(defaults.get("metadata_source_paper_id") or "")
    )
    use_full_profile = use_defaults or source_profile

    if use_defaults:
        people = [dict(person) for person in default_people]
        result.update(
            {
                "names": [person["name"] for person in people],
                "people": people,
                "source": "paper_inventory/config.json#defaults.authors",
                "manuscript_source": extracted.get("source"),
                "manuscript_names": extracted_names,
                "status": (
                    "defaulted_for_anonymous_manuscript"
                    if extracted.get("anonymous")
                    else "defaulted"
                ),
                "defaulted": True,
                "anonymous": bool(extracted.get("anonymous")),
            }
        )
    else:
        defaults_by_name = {
            str(person.get("name") or "").casefold(): person for person in default_people
        }
        people = []
        for name in extracted_names:
            default_person = defaults_by_name.get(str(name).casefold())
            if default_person and use_full_profile:
                people.append(dict(default_person))
            else:
                name_zh = default_person.get("name_zh") if default_person else None
                people.append(
                    {
                        "name": name,
                        "name_zh": name_zh,
                        "display_name": f"{name_zh}（{name}）" if name_zh else name,
                        "affiliation_ids": [],
                    }
                )
        result["people"] = people
        result["manuscript_source"] = extracted.get("source")
        result["manuscript_names"] = extracted_names
        result["defaulted"] = False

    affiliations = defaults.get("affiliations", []) if use_full_profile else []
    funding = defaults.get("funding", []) if use_full_profile else []
    result["affiliations"] = affiliations if isinstance(affiliations, list) else []
    result["funding"] = funding if isinstance(funding, list) else []
    result["metadata_source_paper_id"] = defaults.get("metadata_source_paper_id") if use_full_profile else None
    result["metadata_source_manuscript"] = defaults.get("metadata_source_manuscript") if use_full_profile else None
    return result


def _collect_files(root: Path, limit: int = 6000) -> tuple[list[Path], bool]:
    files: list[Path] = []
    truncated = False
    for current, dirs, names in os.walk(root):
        dirs[:] = [
            name
            for name in dirs
            if name not in WALK_PRUNE_PARTS
            and not (
                Path(current).name.casefold().startswith("llm_self_review_")
                and name.casefold().startswith("run_")
            )
        ]
        for name in names:
            if name.casefold() in WALK_PRUNE_FILES:
                continue
            path = Path(current) / name
            if any(name.casefold().endswith(suffix) for suffix in BUILD_SUFFIXES):
                continue
            files.append(path)
            if len(files) >= limit:
                truncated = True
                return files, truncated
    return files, truncated


def _collect_evidence_files(
    root: Path,
    match_pattern: str | None = None,
    limit: int = 20_000,
) -> tuple[list[Path], bool]:
    matcher = re.compile(match_pattern, re.IGNORECASE) if match_pattern else None
    files: list[Path] = []
    for current, dirs, names in os.walk(root):
        dirs[:] = [name for name in dirs if name not in WALK_PRUNE_PARTS]
        for name in names:
            if name.casefold() in WALK_PRUNE_FILES:
                continue
            if any(name.casefold().endswith(suffix) for suffix in BUILD_SUFFIXES):
                continue
            path = Path(current) / name
            relative = path.relative_to(root).as_posix()
            if matcher and not matcher.search(relative):
                continue
            files.append(path)
            if len(files) >= limit:
                return files, True
    return files, False


def _research_categories(path: Path, relative: str) -> set[str]:
    parts = {part.casefold() for part in Path(relative).parts}
    name = path.name.casefold()
    stem = path.stem.casefold()
    categories: set[str] = set()
    if (
        name in {
            "pipeline_status.json",
            "pipeline_results.json",
            "pipeline_events.jsonl",
            "project_manifest.json",
            "workspace_manifest.json",
            "manuscript_manifest.json",
            "formal_math_pipeline_summary.json",
        }
        or "plans" in parts
        or any(token in stem for token in ("pipeline", "manifest", "drafting_brief", "manuscript_report"))
        or "plan" in stem
        or name in {"paper_blueprint.md", "proposal.md"}
    ):
        categories.add("generation")
    if (
        parts.intersection({"exp", "experiments", "runs", "results", "proof", "formal", "lean", "result_bundle"})
        or any(
            token in stem
            for token in (
                "experiment",
                "execution_report",
                "task_events",
                "benchmark",
                "result",
                "proof_search",
                "verifier",
                "verified_declaration",
                "certificate",
            )
        )
    ):
        categories.add("experiments")
    if (
        parts.intersection({"revision", "revisions", "review", "reviews"})
        or any(
            token in stem
            for token in (
                "review",
                "revision",
                "self_review",
                "repair",
                "rebuttal",
                "action_plan",
                "verifier_feedback",
            )
        )
    ):
        categories.add("internal_revisions")
    return categories


def _research_records(
    repo_root: Path,
    record_root: Path,
    related_roots: list[str],
    override: Mapping[str, Any],
    inventory_config: Mapping[str, Any],
) -> dict[str, Any]:
    sources: list[dict[str, Any]] = [
        {
            "repository": "ara",
            "repository_root": repo_root,
            "source_root": record_root,
            "relationship": "canonical_paper",
            "label": "ARA 当前论文目录",
        }
    ]
    for related in related_roots:
        candidate = (repo_root / related).resolve()
        if candidate.is_dir() and _inside(candidate, repo_root):
            sources.append(
                {
                    "repository": "ara",
                    "repository_root": repo_root,
                    "source_root": candidate,
                    "relationship": "related_project",
                    "label": "ARA 上游项目目录",
                }
            )

    configured_sources: list[Any] = []
    domain_key = f"{override.get('domain')}:{override.get('subdomain')}"
    domain_sources = inventory_config.get("domain_evidence_sources", {})
    if isinstance(domain_sources, Mapping):
        raw_domain_sources = domain_sources.get(domain_key, [])
        if isinstance(raw_domain_sources, list):
            configured_sources.extend(raw_domain_sources)
    raw_paper_sources = override.get("evidence_sources", [])
    if isinstance(raw_paper_sources, list):
        configured_sources.extend(raw_paper_sources)

    repositories: dict[str, Any] = {"ara": "."}
    configured_repositories = inventory_config.get("evidence_repositories", {})
    if isinstance(configured_repositories, Mapping):
        repositories.update(configured_repositories)
    for raw_source in configured_sources:
        if not isinstance(raw_source, Mapping):
            continue
        repository = str(raw_source.get("repository") or "").strip()
        repository_path = repositories.get(repository)
        if not repository or not isinstance(repository_path, str):
            continue
        external_root = (repo_root / repository_path).resolve()
        source_root = (external_root / str(raw_source.get("path") or ".")).resolve()
        if not external_root.is_dir() or not source_root.is_dir() or not _inside(source_root, external_root):
            continue
        sources.append(
            {
                "repository": repository,
                "repository_root": external_root,
                "source_root": source_root,
                "relationship": str(raw_source.get("relationship") or "external_evidence"),
                "label": str(raw_source.get("label") or repository),
                "match": str(raw_source.get("match")) if raw_source.get("match") else None,
            }
        )

    category_files: dict[str, dict[tuple[str, str], dict[str, Any]]] = {
        "generation": {},
        "experiments": {},
        "internal_revisions": {},
    }
    source_summaries: list[dict[str, Any]] = []
    scan_truncated = False
    for source_info in sources:
        source_root = Path(source_info["source_root"])
        repository_root = Path(source_info["repository_root"])
        source_git_change = _git_last_change(repository_root, source_root)
        source_updated_at = source_git_change["changed_at"] if source_git_change else None
        try:
            files, truncated = _collect_evidence_files(source_root, source_info.get("match"))
        except (OSError, re.error):
            continue
        matched_paths: set[tuple[str, str]] = set()
        for path in files:
            repository_path = _rel(path, repository_root)
            categories = _research_categories(path, repository_path)
            if not categories:
                continue
            key = (str(source_info["repository"]), repository_path)
            matched_paths.add(key)
            updated_at = source_updated_at
            if updated_at is None:
                try:
                    updated_at = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
                except OSError:
                    updated_at = None
            item = {
                "repository": source_info["repository"],
                "path": repository_path,
                "relationship": source_info["relationship"],
                "source_label": source_info["label"],
                "updated_at": updated_at,
            }
            for category in categories:
                category_files[category][key] = item
        source_summaries.append(
            {
                "repository": source_info["repository"],
                "path": _rel(source_root, repository_root) if source_root != repository_root else ".",
                "relationship": source_info["relationship"],
                "label": source_info["label"],
                "matched_files": len(matched_paths),
                "truncated": truncated,
            }
        )
        scan_truncated = scan_truncated or truncated

    result: dict[str, Any] = {
        "source_roots": source_summaries,
        "scan_truncated": scan_truncated,
    }
    for category, items in category_files.items():
        ordered = sorted(
            items.values(),
            key=lambda item: (str(item.get("updated_at") or ""), str(item.get("path") or "")),
            reverse=True,
        )
        result[category] = {
            "count": len(ordered),
            "latest_updated_at": ordered[0].get("updated_at") if ordered else None,
            "files": ordered[:40],
            "files_truncated": len(ordered) > 40,
        }
    return result


def _find_readiness(files: Iterable[Path]) -> tuple[Path | None, dict[str, Any]]:
    candidates = [path for path in files if path.name == "submission_readiness_current.json"]
    for path in sorted(candidates, key=lambda item: item.stat().st_mtime, reverse=True):
        payload = _load_json_object(path)
        if payload:
            return path, payload
    return None, {}


def _find_self_review(
    files: Iterable[Path],
    repo_root: Path,
    manual_review: Any,
) -> dict[str, Any]:
    if isinstance(manual_review, Mapping) and manual_review.get("score") is not None:
        score = _number(manual_review.get("score"))
        return {
            "score": score,
            "scale": _number(manual_review.get("scale")) or 10,
            "kind": str(manual_review.get("kind") or "manual_self_review"),
            "label": str(manual_review.get("label") or "人工自评"),
            "source": manual_review.get("source"),
            "dimensions": dict(manual_review.get("dimensions", {})),
            "blocking_reason": manual_review.get("blocking_reason"),
            "not_external_peer_review": True,
        }

    ranked: list[tuple[tuple[int, float], Path, dict[str, Any], float]] = []
    for path in files:
        name = path.name.casefold()
        is_llm_aggregate = (
            name == "aggregate.json"
            and path.parent.name.casefold().startswith("llm_self_review_")
        )
        if path.suffix.casefold() != ".json" or not (
            is_llm_aggregate
            or any(
                marker in name
                for marker in ("self_review", "submission_readiness", "presubmission_review", "preflight_review")
            )
        ):
            continue
        payload = _load_json_object(path)
        score = _extract_overall_score(payload)
        if score is None:
            continue
        if name == "llm_self_review_current.json":
            priority = 100
        elif is_llm_aggregate:
            priority = 95
        elif name == "submission_readiness_current.json":
            priority = 90
        elif "final_self_review" in name or "submission_ready" in name:
            priority = 80
        elif "self_review" in name:
            priority = 70
        else:
            priority = 50
        ranked.append(((priority, path.stat().st_mtime), path, payload, score))
    if not ranked:
        return {
            "score": None,
            "scale": 10,
            "kind": None,
            "label": "未记录",
            "source": None,
            "dimensions": {},
            "blocking_reason": None,
            "not_external_peer_review": True,
        }
    _, path, payload, score = max(ranked, key=lambda item: item[0])
    metadata = payload.get("review_metadata", {}) if isinstance(payload.get("review_metadata"), dict) else {}
    scores = payload.get("scores", {}) if isinstance(payload.get("scores"), dict) else {}
    dimensions = {}
    for key, value in scores.items():
        if key == "overall":
            continue
        dimension_score = value if isinstance(value, (int, float)) else None
        if dimension_score is None and isinstance(value, Mapping):
            dimension_score = _number(value.get("mean"))
        if dimension_score is not None:
            dimensions[key] = dimension_score
    summary = payload.get("publishability_summary", {})
    if not isinstance(summary, Mapping):
        summary = {}
    aggregate_summary = payload.get("publishability_votes", {})
    if not isinstance(aggregate_summary, Mapping):
        aggregate_summary = {}
    blocking_reason = summary.get("blocking_reason") or payload.get("blocking_reason")
    if not blocking_reason:
        reasons = aggregate_summary.get("blocking_reasons", [])
        if isinstance(reasons, list) and reasons:
            blocking_reason = str(reasons[0])
    is_llm_aggregate = path.name.casefold() == "aggregate.json" and path.parent.name.casefold().startswith("llm_self_review_")
    kind = metadata.get("score_kind") or payload.get("self_review_kind") or (
        "triple_llm_self_review" if is_llm_aggregate else "structured_self_review"
    )
    label = metadata.get("score_label") or payload.get("self_review_label") or (
        "三次独立 LLM 自评均值" if is_llm_aggregate else "既有自评"
    )
    return {
        "score": score,
        "scale": 10,
        "kind": kind,
        "label": label,
        "source": _rel(path, repo_root),
        "dimensions": dimensions,
        "blocking_reason": blocking_reason,
        "not_external_peer_review": True,
    }


def _extract_overall_score(payload: Mapping[str, Any]) -> float | None:
    scores = payload.get("scores")
    if isinstance(scores, dict):
        score = _number(scores.get("overall"))
        if score is None and isinstance(scores.get("overall"), Mapping):
            score = _number(scores["overall"].get("mean"))
        if score is not None:
            return score
    for key in ("overall_score", "average_score", "score"):
        score = _number(payload.get(key))
        if score is not None:
            return score
    return None


def _target_journal(
    override: Mapping[str, Any],
    readiness: Mapping[str, Any],
    manuscript_dir: Path,
    record_root: Path,
    files: Iterable[Path],
) -> dict[str, Any]:
    manual = override.get("target_journal")
    if manual:
        return {"name": str(manual), "source": "manual", "confidence": "confirmed"}
    if readiness.get("target_journal"):
        return {
            "name": str(readiness["target_journal"]),
            "source": "submission_readiness_current.json",
            "confidence": "recorded_target",
        }
    recorded_target = _find_recorded_target_journal(manuscript_dir, files)
    if recorded_target:
        name, source = recorded_target
        return {
            "name": name,
            "source": source,
            "confidence": "recorded_target",
        }
    token_sources: list[tuple[list[str], str]] = [
        (re.split(r"[-_.]", manuscript_dir.name.casefold()), "manuscript directory"),
    ]
    cover_files = sorted(
        (path for path in files if "cover_letter" in path.name.casefold()),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    token_sources.extend(
        (re.split(r"[-_.]", path.name.casefold()), f"cover letter: {path.name}")
        for path in cover_files
    )
    token_sources.append((re.split(r"[-_.]", record_root.name.casefold()), "paper path"))
    for tokens, source in token_sources:
        for code in tokens:
            if code in JOURNAL_CODES:
                return {
                    "name": JOURNAL_CODES[code],
                    "source": f"{source} acronym: {code.upper()}",
                    "confidence": "inferred_target",
                }
    return {"name": None, "source": None, "confidence": "unknown"}


def _find_recorded_target_journal(
    manuscript_dir: Path, files: Iterable[Path]
) -> tuple[str, str] | None:
    main_tex = manuscript_dir / "main.tex"
    if main_tex.is_file():
        try:
            text = main_tex.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        match = re.search(r"\\journal\s*\{([^{}]+)\}", text)
        if match and not _placeholder_journal(match.group(1)):
            return re.sub(r"\s+", " ", match.group(1)).strip(), f"manuscript metadata: {main_tex.name}"

    json_candidates = sorted(
        (
            path
            for path in files
            if path.suffix.casefold() == ".json"
            and any(token in path.name.casefold() for token in ("readiness", "manifest", "submission"))
        ),
        key=lambda path: ("current" in path.name.casefold(), path.stat().st_mtime),
        reverse=True,
    )
    for path in json_candidates:
        payload = _load_json_object(path)
        for key in ("target_journal", "venue_target"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip() and not _placeholder_journal(value):
                return value.strip(), f"recorded metadata: {path.name}"

    readmes = sorted(
        (path for path in files if path.name.casefold().startswith("readme") and path.suffix.casefold() == ".md"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    pattern = re.compile(r"^\s*[-*]?\s*Target journal(?: format)?\s*:\s*`?([^`\n/]+)", re.IGNORECASE | re.MULTILINE)
    for path in readmes:
        try:
            match = pattern.search(path.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        if match and not _placeholder_journal(match.group(1)):
            return match.group(1).strip(), f"README metadata: {path.name}"
    return None


def _placeholder_journal(value: str) -> bool:
    normalized = re.sub(r"[^a-z]+", " ", value.casefold()).strip()
    return normalized in {"journal", "journal name", "target journal", "to be decided", "tbd"}


def _submission_record(
    override: Mapping[str, Any],
    readiness: Mapping[str, Any],
    defaults: Any = None,
    authors: Any = None,
) -> dict[str, Any]:
    manual = override.get("submission", {})
    if not isinstance(manual, Mapping):
        manual = {}
    defaults = defaults if isinstance(defaults, Mapping) else {}
    status = str(manual.get("status") or override.get("status") or "").strip()
    manual_truth = bool(status)
    if status not in STATUS_LABELS:
        status = "ready_to_submit" if readiness.get("ready_for_submission") is True else "drafting"
        manual_truth = False
    rounds = manual.get("rounds", [])
    if not isinstance(rounds, list):
        rounds = []
    submitted_by = manual.get("submitted_by")
    submitted_by_source = "manual" if submitted_by else None
    if not submitted_by and defaults.get("submitter_policy") == "second_author":
        people = authors.get("people", []) if isinstance(authors, Mapping) else []
        if isinstance(people, list) and len(people) >= 2 and isinstance(people[1], Mapping):
            submitted_by = people[1].get("name_zh") or people[1].get("name")
            submitted_by_source = "second_author"
    return {
        "status": status,
        "status_label": STATUS_LABELS[status],
        "source": "manual" if manual_truth else "automatic",
        "journal": manual.get("journal"),
        "submitted_by": submitted_by,
        "submitted_by_source": submitted_by_source,
        "submitted_at": manual.get("submitted_at"),
        "manuscript_id": manual.get("manuscript_id"),
        "current_round": manual.get("current_round"),
        "decision_at": manual.get("decision_at"),
        "rounds": rounds,
    }


def _support_record(
    repo_root: Path,
    record_root: Path,
    files: list[Path],
    source: Path | None,
    pdf: Path | None,
    manual: Any,
    submission_status: Any,
    publication_policy: Any,
) -> dict[str, Any]:
    manual = manual if isinstance(manual, Mapping) else {}
    publication_policy = publication_policy if isinstance(publication_policy, Mapping) else {}
    overrides = manual.get("items", {}) if isinstance(manual.get("items", {}), Mapping) else {}
    paths = [(path, _rel(path, record_root).casefold()) for path in files]

    def evidence(predicate: Any, limit: int = 5) -> list[str]:
        return [_rel(path, repo_root) for path, relative in paths if predicate(path, relative)][:limit]

    detected: dict[str, tuple[str, list[str]]] = {}
    detected["manuscript_source"] = ("complete" if source else "missing", [_rel(source, repo_root)] if source else [])
    detected["compiled_pdf"] = ("complete" if pdf else "missing", [_rel(pdf, repo_root)] if pdf else [])
    refs = evidence(lambda path, rel: path.suffix.casefold() in {".bib", ".bbl"})
    detected["references"] = ("complete" if refs else "missing", refs)
    figures = evidence(
        lambda path, rel: any(part in {"figures", "figure", "plots", "visualizations"} for part in Path(rel).parts)
        and path.suffix.casefold() in {".png", ".jpg", ".jpeg", ".pdf", ".svg", ".eps", ".tex"}
    )
    detected["figures"] = ("complete" if figures else "missing", figures)
    code = evidence(
        lambda path, rel: path.suffix.casefold()
        in {".py", ".r", ".ipynb", ".lean", ".sh", ".jl", ".cpp", ".c", ".java"}
    )
    detected["code_or_proof"] = ("complete" if code else "missing", code)
    data = evidence(
        lambda path, rel: any(token in Path(rel).parts for token in ("data", "datasets", "results", "evidence", "exp", "experiments", "artifacts"))
        and path.suffix.casefold() in {".csv", ".tsv", ".json", ".jsonl", ".parquet", ".txt", ".npz"}
    )
    detected["data_or_results"] = ("complete" if data else "missing", data)
    environments = evidence(
        lambda path, rel: path.name.casefold()
        in {
            "requirements.txt",
            "environment.yml",
            "environment.yaml",
            "pyproject.toml",
            "dockerfile",
            "lean-toolchain",
            "lakefile.lean",
            "package.json",
        }
    )
    detected["environment"] = ("complete" if environments else "missing", environments)
    explicit_repro = evidence(
        lambda path, rel: any(token in path.name.casefold() for token in ("reproduc", "replication"))
        and path.suffix.casefold() in {".md", ".txt", ".json", ".yml", ".yaml"}
    )
    generic_readme = evidence(lambda path, rel: path.name.casefold().startswith("readme") and path.suffix.casefold() in {".md", ".txt"})
    repro_status = "complete" if explicit_repro else "partial" if generic_readme else "missing"
    detected["reproduction_guide"] = (repro_status, explicit_repro or generic_readme)
    manifests = evidence(lambda path, rel: "manifest" in path.name.casefold() and path.suffix.casefold() in {".json", ".md", ".yaml", ".yml"})
    detected["artifact_manifest"] = ("complete" if manifests else "missing", manifests)
    supplements = evidence(
        lambda path, rel: any(token in rel for token in ("supplement", "submission_package", "source_archive", "appendix"))
        and path.suffix.casefold() in {".zip", ".pdf", ".tex", ".md"}
    )
    detected["supplement"] = ("complete" if supplements else "missing", supplements)
    detected_public_url = _find_public_url(files)
    legacy_public_url = manual.get("public_url") or detected_public_url
    public_files = evidence(lambda path, rel: "github_support_materials" in Path(rel).parts or "public_release" in Path(rel).parts)
    publication = _support_publication_record(
        manual,
        publication_policy,
        str(submission_status or ""),
        legacy_public_url,
    )
    if publication["mode"] == "not_required":
        public_status = "not_applicable"
    elif publication["status"] == "published":
        public_status = "complete"
    elif publication["status"] in {"prepared", "draft", "update_required"} or publication["github"]["repository_url"] or public_files:
        public_status = "partial"
    else:
        public_status = "missing"
    detected["public_release"] = (public_status, public_files)

    items: list[dict[str, Any]] = []
    earned = 0.0
    applicable_weight = 0.0
    for key, label, weight in SUPPORT_ITEMS:
        status, item_evidence = detected[key]
        manual_item = overrides.get(key)
        note = None
        if isinstance(manual_item, str):
            status = manual_item
        elif isinstance(manual_item, Mapping):
            status = str(manual_item.get("status", status))
            note = manual_item.get("note")
            if isinstance(manual_item.get("evidence"), list):
                item_evidence = [str(value) for value in manual_item["evidence"]]
        if status not in {"complete", "partial", "missing", "not_applicable"}:
            status = "missing"
        if status != "not_applicable":
            applicable_weight += weight
            earned += weight if status == "complete" else weight * 0.5 if status == "partial" else 0
        items.append(
            {
                "key": key,
                "label": label,
                "status": status,
                "weight": weight,
                "evidence": item_evidence,
                "note": note,
            }
        )
    score = round(100 * earned / applicable_weight) if applicable_weight else 100
    public_url = (
        publication["zenodo"].get("version_doi_url")
        or publication["zenodo"].get("record_url")
        or publication["github"].get("release_url")
        or publication["github"].get("repository_url")
        or legacy_public_url
    )
    return {
        "score": score,
        "label": "支撑材料完备度",
        "items": items,
        "public_url": public_url,
        "public_url_source": "manual" if manual.get("public_url") else "automatic" if detected_public_url else None,
        "publication": publication,
        "notes": manual.get("notes"),
    }


def _support_publication_record(
    manual_support: Mapping[str, Any],
    policy: Mapping[str, Any],
    submission_status: str,
    legacy_public_url: Any,
) -> dict[str, Any]:
    raw = manual_support.get("publication", {})
    raw = raw if isinstance(raw, Mapping) else {}
    zenodo_raw = raw.get("zenodo", {})
    zenodo_raw = zenodo_raw if isinstance(zenodo_raw, Mapping) else {}
    github_raw = raw.get("github", {})
    github_raw = github_raw if isinstance(github_raw, Mapping) else {}

    if raw.get("mode"):
        mode = str(raw["mode"])
        mode_source = "manual"
    elif submission_status == "abandoned":
        mode = str(policy.get("abandoned_mode") or "not_required")
        mode_source = "policy"
    elif (
        policy.get("infer_github_mode_from_existing_url") is True
        and isinstance(legacy_public_url, str)
        and "github.com/" in legacy_public_url.casefold()
    ):
        mode = "github_zenodo"
        mode_source = "detected"
    else:
        mode = str(policy.get("default_mode") or "zenodo_only")
        mode_source = "policy"
    if mode not in SUPPORT_PUBLICATION_MODES:
        mode = "zenodo_only"
        mode_source = "fallback"

    github_repository_url = github_raw.get("repository_url")
    github_release_url = github_raw.get("release_url")
    if isinstance(legacy_public_url, str) and "github.com/" in legacy_public_url.casefold():
        github_repository_url = github_repository_url or legacy_public_url

    concept_doi = _normalize_doi(zenodo_raw.get("concept_doi"))
    version_doi = _normalize_doi(zenodo_raw.get("version_doi"))
    zenodo_environment = zenodo_raw.get("environment") or policy.get("zenodo_environment") or "sandbox"
    record_url = zenodo_raw.get("record_url")
    if isinstance(legacy_public_url, str) and "zenodo.org/" in legacy_public_url.casefold():
        record_url = record_url or legacy_public_url
    if raw.get("status"):
        status = str(raw["status"])
        status_source = "manual"
    elif mode == "not_required":
        status = "not_required"
        status_source = "policy"
    elif version_doi:
        status = "published"
        status_source = "doi"
    elif zenodo_raw.get("deposition_id"):
        status = "draft"
        status_source = "zenodo_draft"
    elif raw.get("package_files"):
        status = "prepared"
        status_source = "package"
    else:
        status = "planned"
        status_source = "policy"
    if status not in SUPPORT_PUBLICATION_STATUSES:
        status = "planned"
        status_source = "fallback"
    if status == "published" and zenodo_environment != "production":
        status = "draft"
        status_source = "sandbox_guard"

    version_doi_url = _doi_url(version_doi)
    concept_doi_url = _doi_url(concept_doi)
    zenodo = {
        "environment": zenodo_environment,
        "upload_type": zenodo_raw.get("upload_type") or ("software" if mode == "github_zenodo" else "other"),
        "access_right": zenodo_raw.get("access_right") or "open",
        "license": zenodo_raw.get("license"),
        "deposition_id": zenodo_raw.get("deposition_id"),
        "record_id": zenodo_raw.get("record_id"),
        "concept_record_id": zenodo_raw.get("concept_record_id"),
        "concept_doi": concept_doi,
        "concept_doi_url": concept_doi_url,
        "version_doi": version_doi,
        "version_doi_url": version_doi_url,
        "record_url": record_url or version_doi_url,
        "version": zenodo_raw.get("version") or raw.get("version"),
        "published_at": zenodo_raw.get("published_at"),
        "publication_date": zenodo_raw.get("publication_date"),
        "title": zenodo_raw.get("title"),
        "description": zenodo_raw.get("description"),
        "notes": zenodo_raw.get("notes"),
        "language": zenodo_raw.get("language"),
        "keywords": zenodo_raw.get("keywords") if isinstance(zenodo_raw.get("keywords"), list) else [],
        "related_identifiers": (
            zenodo_raw.get("related_identifiers")
            if isinstance(zenodo_raw.get("related_identifiers"), list)
            else []
        ),
        "communities": zenodo_raw.get("communities") if isinstance(zenodo_raw.get("communities"), list) else [],
        "grants": zenodo_raw.get("grants") if isinstance(zenodo_raw.get("grants"), list) else [],
    }
    github = {
        "repository_url": github_repository_url,
        "release_url": github_release_url,
        "commit": github_raw.get("commit"),
    }
    package_files = raw.get("package_files", [])
    if not isinstance(package_files, list):
        package_files = []
    return {
        "mode": mode,
        "mode_label": SUPPORT_PUBLICATION_MODE_LABELS[mode],
        "mode_source": mode_source,
        "status": status,
        "status_label": SUPPORT_PUBLICATION_STATUS_LABELS[status],
        "status_source": status_source,
        "requires_github": mode == "github_zenodo",
        "package_files": [str(value) for value in package_files if isinstance(value, str) and value],
        "zenodo": zenodo,
        "github": github,
    }


def _normalize_doi(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    normalized = value.strip()
    normalized = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", normalized, flags=re.IGNORECASE)
    return normalized


def _doi_url(value: str | None) -> str | None:
    return f"https://doi.org/{value}" if value else None


def _find_public_url(files: Iterable[Path]) -> str | None:
    key_names = {"public_url", "repository", "release_url", "artifact_url"}
    json_candidates = sorted(
        (
            path
            for path in files
            if path.suffix.casefold() == ".json"
            and any(token in path.name.casefold() for token in ("manifest", "reproduc", "artifact"))
        ),
        key=lambda path: (
            "formal_proof_support" in path.name.casefold(),
            "artifact_manifest" in path.name.casefold(),
            path.stat().st_mtime,
        ),
        reverse=True,
    )

    def find_value(value: Any) -> str | None:
        if isinstance(value, Mapping):
            for key, child in value.items():
                if str(key).casefold() in key_names and isinstance(child, str):
                    if _looks_like_public_artifact_url(child):
                        return child
            for child in value.values():
                found = find_value(child)
                if found:
                    return found
        elif isinstance(value, list):
            for child in value:
                found = find_value(child)
                if found:
                    return found
        return None

    for path in json_candidates:
        try:
            if path.stat().st_size > 2_000_000:
                continue
        except OSError:
            continue
        found = find_value(_load_json_object(path))
        if found:
            return found

    text_candidates = [
        path
        for path in files
        if path.suffix.casefold() in {".md", ".txt"}
        and any(token in path.name.casefold() for token in ("reproduc", "manifest", "artifact"))
    ]
    pattern = re.compile(r"https?://(?:github\.com|zenodo\.org|doi\.org|osf\.io|figshare\.com)/[^\s`<>\])}]+", re.IGNORECASE)
    for path in text_candidates:
        try:
            if path.stat().st_size > 1_000_000:
                continue
            match = pattern.search(path.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        if match:
            return match.group(0).rstrip(".,;:")
    return None


def _looks_like_public_artifact_url(value: str) -> bool:
    return bool(
        re.match(
            r"^https?://(?:www\.)?(?:github\.com|zenodo\.org|doi\.org|osf\.io|figshare\.com)/",
            value,
            re.IGNORECASE,
        )
    )


def _review_files(files: Iterable[Path], repo_root: Path, selected_self_review: Any) -> list[dict[str, Any]]:
    reviews: list[dict[str, Any]] = []
    for path in files:
        name = path.name.casefold()
        relative = _rel(path, repo_root)
        if path.suffix.casefold() not in {".json", ".md", ".txt", ".pdf"}:
            continue
        if relative != selected_self_review and not any(
            token in name for token in ("review", "decision", "rebuttal", "response", "revision")
        ):
            continue
        if relative == selected_self_review:
            kind = "selected_self_review"
        elif "external" in name or "decision" in name:
            kind = "possible_external_feedback"
        else:
            kind = "internal_review"
        reviews.append({"path": relative, "kind": kind})
        if len(reviews) >= 30:
            break
    return reviews


def _variant_label(record_root: Path, directory: Path) -> str:
    try:
        relative = directory.relative_to(record_root).as_posix()
    except ValueError:
        relative = directory.name
    return "主目录" if relative == "." else relative


def _load_json_object(path: Path) -> dict[str, Any]:
    try:
        with path.open(encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return None


def _paper_id(path: Path, root: Path) -> str:
    value = _rel(path, root).casefold()
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value or "paper"


def _humanize_slug(value: str) -> str:
    value = re.sub(r"^\d{8}-", "", value)
    return re.sub(r"[-_]+", " ", value).strip().title()


def _rel(path: Path, root: Path) -> str:
    # Do not resolve symlinks here: a tracked link may point to a system binary,
    # while its inventory path still legitimately belongs to the repository.
    absolute_path = Path(os.path.abspath(path))
    absolute_root = Path(os.path.abspath(root))
    return absolute_path.relative_to(absolute_root).as_posix()


def _rel_or_none(path: Path | None, root: Path) -> str | None:
    return _rel(path, root) if path else None


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _is_excluded(path: Path, root: Path, excluded_roots: set[str]) -> bool:
    try:
        parts = path.resolve().relative_to(root.resolve()).parts
    except ValueError:
        return True
    return any(part in excluded_roots for part in parts)
