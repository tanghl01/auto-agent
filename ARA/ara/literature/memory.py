"""Persistent local literature memory for ARA scouting.

The memory store is intentionally plain JSON and deterministic. It keeps ARA's
offline scout useful across runs without adding a network dependency.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from ara.literature.prior_art import PaperMetadata, normalize_topic, paper_from_dict, tokenize, topic_terms


MEMORY_SCHEMA_VERSION = "ara.literature_memory.v1"
DEFAULT_MEMORY_PATH = Path(__file__).with_name("literature_memory.json")
MEMORY_FIELDS = ("metadata", "summary", "claims", "methods", "limitations", "open_questions")


@dataclass(frozen=True)
class LiteratureMemoryRecord:
    paper_id: str
    title: str
    authors: tuple[str, ...] = ()
    year: int | None = None
    venue: str = ""
    url: str = ""
    summary: str = ""
    claims: tuple[str, ...] = ()
    methods: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    open_questions: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()
    sources: tuple[str, ...] = ()
    topics: tuple[str, ...] = ()

    @classmethod
    def from_paper(cls, paper: PaperMetadata, *, topic: str | None = None) -> "LiteratureMemoryRecord":
        topics = (normalize_topic(topic),) if topic else ()
        return cls(
            paper_id=paper.paper_id,
            title=paper.title,
            authors=paper.authors,
            year=paper.year,
            venue=paper.venue,
            url=paper.url,
            summary=paper.abstract,
            claims=paper.claims,
            methods=paper.methods,
            limitations=paper.limitations,
            open_questions=paper.open_questions,
            keywords=paper.keywords,
            sources=(paper.source,) if paper.source else (),
            topics=topics,
        )

    @classmethod
    def from_dict(cls, raw: dict[str, object]) -> "LiteratureMemoryRecord":
        paper = paper_from_dict(
            {
                "paper_id": raw.get("paper_id") or raw.get("id"),
                "title": raw.get("title"),
                "authors": raw.get("authors"),
                "year": raw.get("year"),
                "venue": raw.get("venue"),
                "url": raw.get("url"),
                "summary": raw.get("summary") or raw.get("abstract"),
                "claims": raw.get("claims") or raw.get("key_claims"),
                "methods": raw.get("methods"),
                "limitations": raw.get("limitations"),
                "open_questions": raw.get("open_questions"),
                "keywords": raw.get("keywords"),
            },
            0,
            source="literature_memory",
        )
        return cls(
            paper_id=paper.paper_id,
            title=paper.title,
            authors=paper.authors,
            year=paper.year,
            venue=paper.venue,
            url=paper.url,
            summary=paper.abstract,
            claims=paper.claims,
            methods=paper.methods,
            limitations=paper.limitations,
            open_questions=paper.open_questions,
            keywords=paper.keywords,
            sources=_string_tuple(raw.get("sources") or raw.get("source") or "literature_memory"),
            topics=_sorted_unique(_string_tuple(raw.get("topics"))),
        )

    def merge(self, paper: PaperMetadata, *, topic: str | None = None) -> "LiteratureMemoryRecord":
        other = LiteratureMemoryRecord.from_paper(paper, topic=topic)
        return LiteratureMemoryRecord(
            paper_id=self.paper_id,
            title=paper.title or self.title,
            authors=_prefer_tuple(paper.authors, self.authors),
            year=paper.year if paper.year is not None else self.year,
            venue=paper.venue or self.venue,
            url=paper.url or self.url,
            summary=paper.abstract or self.summary,
            claims=_sorted_unique(self.claims + other.claims),
            methods=_sorted_unique(self.methods + other.methods),
            limitations=_sorted_unique(self.limitations + other.limitations),
            open_questions=_sorted_unique(self.open_questions + other.open_questions),
            keywords=_sorted_unique(self.keywords + other.keywords),
            sources=_sorted_unique(self.sources + other.sources),
            topics=_sorted_unique(self.topics + other.topics),
        )

    def to_paper_metadata(self) -> PaperMetadata:
        return PaperMetadata(
            paper_id=self.paper_id,
            title=self.title,
            authors=self.authors,
            year=self.year,
            venue=self.venue,
            url=self.url,
            abstract=self.summary,
            claims=self.claims,
            methods=self.methods,
            limitations=self.limitations,
            open_questions=self.open_questions,
            keywords=self.keywords,
            source="literature_memory",
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "paper_id": self.paper_id,
            "title": self.title,
            "authors": list(self.authors),
            "year": self.year,
            "venue": self.venue,
            "url": self.url,
            "summary": self.summary,
            "claims": list(self.claims),
            "methods": list(self.methods),
            "limitations": list(self.limitations),
            "open_questions": list(self.open_questions),
            "keywords": list(self.keywords),
            "sources": list(self.sources),
            "topics": list(self.topics),
        }


@dataclass(frozen=True)
class LiteratureMemory:
    records: tuple[LiteratureMemoryRecord, ...] = ()
    source_path: str = ""

    def to_dict(self) -> dict[str, object]:
        records = sorted(self.records, key=lambda record: (record.title.lower(), record.paper_id))
        return {
            "schema_version": MEMORY_SCHEMA_VERSION,
            "fields": list(MEMORY_FIELDS),
            "paper_count": len(records),
            "papers": [record.to_dict() for record in records],
            "topic_index": build_topic_index(records),
        }

    def relevant_papers(self, topic: str, *, limit: int = 8) -> tuple[PaperMetadata, ...]:
        terms = set(topic_terms(topic))
        if not terms:
            return ()
        scored: list[tuple[int, str, LiteratureMemoryRecord]] = []
        for record in self.records:
            text = " ".join(
                [
                    record.title,
                    record.summary,
                    " ".join(record.claims),
                    " ".join(record.methods),
                    " ".join(record.limitations),
                    " ".join(record.open_questions),
                    " ".join(record.keywords),
                    " ".join(record.topics),
                ]
            )
            score = len(terms & set(tokenize(text)))
            if score:
                scored.append((score, record.title.lower(), record))
        scored.sort(key=lambda item: (-item[0], item[1], item[2].paper_id))
        return tuple(record.to_paper_metadata() for _, _, record in scored[:limit])

    def upsert_papers(self, topic: str | None, papers: Iterable[PaperMetadata]) -> "LiteratureMemory":
        by_id = {record.paper_id: record for record in self.records}
        for paper in papers:
            if paper.paper_id in by_id:
                by_id[paper.paper_id] = by_id[paper.paper_id].merge(paper, topic=topic)
            else:
                by_id[paper.paper_id] = LiteratureMemoryRecord.from_paper(paper, topic=topic)
        return LiteratureMemory(
            records=tuple(sorted(by_id.values(), key=lambda record: (record.title.lower(), record.paper_id))),
            source_path=self.source_path,
        )


def default_literature_memory_path() -> Path:
    return DEFAULT_MEMORY_PATH


def load_literature_memory(path: str | Path | None) -> LiteratureMemory:
    if path is None:
        return LiteratureMemory()
    memory_path = Path(path).expanduser()
    if not memory_path.exists():
        return LiteratureMemory(source_path=str(memory_path))
    raw = json.loads(memory_path.read_text(encoding="utf-8"))
    raw_papers = raw.get("papers", []) if isinstance(raw, dict) else []
    if not isinstance(raw_papers, list):
        raise ValueError("Literature memory JSON must contain a 'papers' list.")
    records = []
    for item in raw_papers:
        if not isinstance(item, dict):
            raise ValueError("Each literature memory paper must be an object.")
        records.append(LiteratureMemoryRecord.from_dict(item))
    return LiteratureMemory(
        records=tuple(sorted(records, key=lambda record: (record.title.lower(), record.paper_id))),
        source_path=str(memory_path),
    )


def write_literature_memory(memory: LiteratureMemory, path: str | Path) -> bool:
    memory_path = Path(path).expanduser()
    memory_path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(memory.to_dict(), indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    if memory_path.exists() and memory_path.read_text(encoding="utf-8") == content:
        return False
    memory_path.write_text(content, encoding="utf-8")
    return True


def build_topic_index(records: Iterable[LiteratureMemoryRecord]) -> dict[str, list[str]]:
    index: dict[str, list[str]] = {}
    for record in records:
        for topic in record.topics:
            index.setdefault(topic, []).append(record.paper_id)
    return {topic: sorted(set(paper_ids)) for topic, paper_ids in sorted(index.items())}


def memory_summary(
    *,
    memory: LiteratureMemory,
    topic: str,
    memory_path: str | Path | None,
    reused_papers: Iterable[PaperMetadata],
    stored_papers: Iterable[PaperMetadata],
    persisted: bool,
    updated: bool,
) -> dict[str, object]:
    return {
        "schema_version": "ara.literature_memory.summary.v1",
        "path": str(Path(memory_path).expanduser()) if memory_path else "",
        "topic": normalize_topic(topic),
        "fields": list(MEMORY_FIELDS),
        "record_count": len(memory.records),
        "reused_paper_ids": [paper.paper_id for paper in reused_papers],
        "stored_paper_ids": [paper.paper_id for paper in stored_papers],
        "persisted": persisted,
        "updated": updated,
    }


def _string_tuple(value: object) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        clean = value.strip()
        return (clean,) if clean else ()
    if isinstance(value, Iterable):
        return tuple(str(item).strip() for item in value if str(item).strip())
    clean = str(value).strip()
    return (clean,) if clean else ()


def _sorted_unique(values: Iterable[str]) -> tuple[str, ...]:
    return tuple(sorted(set(value.strip() for value in values if value.strip()), key=str.lower))


def _prefer_tuple(primary: tuple[str, ...], fallback: tuple[str, ...]) -> tuple[str, ...]:
    return primary if primary else fallback
