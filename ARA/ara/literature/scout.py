"""Deterministic literature scouting for the ARA literature gate MVP."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from ara.literature.memory import (
    LiteratureMemory,
    load_literature_memory,
    memory_summary,
    write_literature_memory,
)
from ara.literature.prior_art import (
    PaperMetadata,
    PriorArtEntry,
    build_idea_seed_bank,
    build_prior_art_entries,
    extract_paper_claims,
    load_paper_metadata,
    local_paper_fixtures,
    normalize_topic,
    render_claims_jsonl,
    render_prior_art_csv,
    topic_terms,
)


@dataclass(frozen=True)
class LiteratureSeed:
    topic: str
    search_queries: list[str]
    topic_terms: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": "ara.literature_seed.v1",
            "topic": self.topic,
            "topic_terms": list(self.topic_terms),
            "search_queries": list(self.search_queries),
        }


@dataclass(frozen=True)
class LiteratureScoutingResult:
    seed: LiteratureSeed
    papers: tuple[PaperMetadata, ...]
    prior_art: tuple[PriorArtEntry, ...]
    paper_claims: tuple[dict[str, object], ...]
    idea_seed_bank: tuple[dict[str, object], ...]
    output_files: dict[str, str] = field(default_factory=dict)
    metadata_source: str = "offline_fixture"
    literature_memory: dict[str, object] = field(default_factory=dict)
    memory_snapshot: LiteratureMemory = field(default_factory=LiteratureMemory)

    @property
    def topic(self) -> str:
        return self.seed.topic

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": "ara.literature_scout.v1",
            "topic": self.seed.topic,
            "search_queries": list(self.seed.search_queries),
            "topic_terms": list(self.seed.topic_terms),
            "metadata_source": self.metadata_source,
            "paper_count": len(self.papers),
            "papers": [paper.to_dict() for paper in self.papers],
            "prior_art": [entry.to_dict() for entry in self.prior_art],
            "paper_claims": list(self.paper_claims),
            "idea_seed_bank": {
                "schema_version": "ara.idea_seed_bank.v1",
                "topic": self.seed.topic,
                "seeds": list(self.idea_seed_bank),
            },
            "literature_memory": dict(self.literature_memory),
            "output_files": dict(self.output_files),
        }


def build_literature_seed(topic: str) -> LiteratureSeed:
    clean_topic = normalize_topic(topic)
    terms = topic_terms(clean_topic)
    quoted = f'"{clean_topic}"'
    variants = [
        clean_topic,
        f"{quoted} prior art",
        f"{clean_topic} benchmark artifact",
        f"{clean_topic} reproducibility" if "reproducib" not in clean_topic.lower() else f"{clean_topic} replication evidence",
        f"{clean_topic} baseline comparison",
    ]
    search_queries = list(dict.fromkeys(variants))
    return LiteratureSeed(
        topic=clean_topic,
        search_queries=search_queries,
        topic_terms=terms,
    )


def build_literature_report(
    topic: str,
    *,
    metadata_path: str | Path | None = None,
    memory_path: str | Path | None = None,
    persist_memory: bool = False,
    papers: tuple[PaperMetadata, ...] | None = None,
) -> LiteratureScoutingResult:
    seed = build_literature_seed(topic)
    memory = load_literature_memory(memory_path)
    memory_papers = memory.relevant_papers(seed.topic)
    if papers is not None:
        source_papers = papers
        metadata_source = "provided"
    elif metadata_path:
        source_papers = load_paper_metadata(metadata_path)
        metadata_source = str(Path(metadata_path).expanduser())
    else:
        source_papers = local_paper_fixtures(seed.topic)
        metadata_source = "offline_fixture"
    if not source_papers:
        source_papers = local_paper_fixtures(seed.topic)
        metadata_source = "offline_fixture"
    source_papers = tuple(source_papers)
    selected_papers = _dedupe_papers(source_papers + tuple(memory_papers))
    remembered_topic = seed.topic if (papers is not None or metadata_path) else None
    updated_memory = memory.upsert_papers(remembered_topic, selected_papers)
    memory_updated = False
    if memory_path and persist_memory:
        memory_updated = write_literature_memory(updated_memory, memory_path)
    prior_art = build_prior_art_entries(seed.topic, selected_papers)
    paper_claims = extract_paper_claims(selected_papers)
    idea_seed_bank = build_idea_seed_bank(seed.topic, prior_art)
    return LiteratureScoutingResult(
        seed=seed,
        papers=tuple(selected_papers),
        prior_art=prior_art,
        paper_claims=paper_claims,
        idea_seed_bank=idea_seed_bank,
        metadata_source=metadata_source,
        literature_memory=memory_summary(
            memory=updated_memory,
            topic=seed.topic,
            memory_path=memory_path,
            reused_papers=memory_papers,
            stored_papers=selected_papers,
            persisted=bool(memory_path and persist_memory),
            updated=memory_updated,
        ),
        memory_snapshot=updated_memory,
    )


def render_literature_review(report: LiteratureScoutingResult) -> str:
    lines = [
        f"# Literature Review: {report.topic}",
        "",
        "## Query Seeds",
        "",
    ]
    lines.extend(f"- `{query}`" for query in report.seed.search_queries)
    lines.extend(
        [
            "",
            "## Prior-Art Table",
            "",
            "| Paper | Relation | Methods | Key Claims | Limitations | Open Questions | Gap For This Idea |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    for entry in report.prior_art:
        claims = "<br>".join(entry.key_claims) if entry.key_claims else entry.summary
        methods = "<br>".join(entry.methods) if entry.methods else "metadata only"
        limitations = "<br>".join(entry.limitations) if entry.limitations else "not recorded"
        questions = "<br>".join(entry.open_questions) if entry.open_questions else "not recorded"
        lines.append(
            f"| {entry.title} | {entry.relation} | {methods} | {claims} | {limitations} | {questions} | {entry.gap} |"
        )
    lines.extend(["", "## Idea Seeds", ""])
    for seed in report.idea_seed_bank:
        lines.append(f"- **{seed['title']}**: {seed['rationale']}")
    lines.append("")
    return "\n".join(lines)


def render_literature_artifacts(report: LiteratureScoutingResult) -> dict[str, str]:
    idea_seed_bank = {
        "schema_version": "ara.idea_seed_bank.v1",
        "topic": report.topic,
        "seeds": list(report.idea_seed_bank),
    }
    return {
        "literature_review.md": render_literature_review(report),
        "prior_art_table.csv": render_prior_art_csv(report.prior_art),
        "paper_claims.jsonl": render_claims_jsonl(report.paper_claims),
        "idea_seed_bank.json": json.dumps(idea_seed_bank, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        "literature_memory.json": json.dumps(
            report.memory_snapshot.to_dict(), indent=2, ensure_ascii=False, sort_keys=True
        )
        + "\n",
    }


def write_literature_artifacts(report: LiteratureScoutingResult, output_dir: str | Path) -> LiteratureScoutingResult:
    destination = Path(output_dir).expanduser()
    destination.mkdir(parents=True, exist_ok=True)
    output_files: dict[str, str] = {}
    for filename, content in render_literature_artifacts(report).items():
        path = destination / filename
        path.write_text(content, encoding="utf-8")
        output_files[filename] = str(path)
    return LiteratureScoutingResult(
        seed=report.seed,
        papers=report.papers,
        prior_art=report.prior_art,
        paper_claims=report.paper_claims,
        idea_seed_bank=report.idea_seed_bank,
        output_files=output_files,
        metadata_source=report.metadata_source,
        literature_memory=report.literature_memory,
        memory_snapshot=report.memory_snapshot,
    )


def _dedupe_papers(papers: tuple[PaperMetadata, ...]) -> tuple[PaperMetadata, ...]:
    by_id: dict[str, PaperMetadata] = {}
    for paper in papers:
        by_id.setdefault(paper.paper_id, paper)
    return tuple(sorted(by_id.values(), key=lambda paper: (paper.title.lower(), paper.paper_id)))
