"""Deterministic prior-art helpers for the ARA literature gate.

The MVP intentionally stays local/offline. Imported paper metadata can be used
when available, otherwise a small deterministic fixture set gives the gate a
stable prior-art surface for tests and dry runs.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class PriorArtEntry:
    title: str
    paper_id: str = ""
    authors: tuple[str, ...] = ()
    url: str = ""
    year: int | None = None
    venue: str = ""
    summary: str = ""
    relation: str = ""
    source: str = ""
    key_claims: tuple[str, ...] = ()
    methods: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    open_questions: tuple[str, ...] = ()
    overlap_terms: tuple[str, ...] = ()
    gap: str = ""

    def to_dict(self) -> dict[str, object]:
        return {
            "paper_id": self.paper_id,
            "title": self.title,
            "authors": list(self.authors),
            "year": self.year,
            "venue": self.venue,
            "url": self.url,
            "summary": self.summary,
            "relation": self.relation,
            "source": self.source,
            "key_claims": list(self.key_claims),
            "methods": list(self.methods),
            "limitations": list(self.limitations),
            "open_questions": list(self.open_questions),
            "overlap_terms": list(self.overlap_terms),
            "gap": self.gap,
        }


@dataclass(frozen=True)
class PaperMetadata:
    paper_id: str
    title: str
    authors: tuple[str, ...] = ()
    year: int | None = None
    venue: str = ""
    url: str = ""
    abstract: str = ""
    claims: tuple[str, ...] = ()
    methods: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    open_questions: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()
    source: str = "imported"

    def to_dict(self) -> dict[str, object]:
        return {
            "paper_id": self.paper_id,
            "title": self.title,
            "authors": list(self.authors),
            "year": self.year,
            "venue": self.venue,
            "url": self.url,
            "abstract": self.abstract,
            "summary": self.abstract,
            "claims": list(self.claims),
            "methods": list(self.methods),
            "limitations": list(self.limitations),
            "open_questions": list(self.open_questions),
            "keywords": list(self.keywords),
            "source": self.source,
        }


STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "in",
    "into",
    "is",
    "it",
    "of",
    "on",
    "or",
    "our",
    "that",
    "the",
    "their",
    "this",
    "to",
    "using",
    "we",
    "with",
}


def normalize_topic(topic: str) -> str:
    clean_topic = " ".join(topic.split())
    if not clean_topic:
        raise ValueError("Literature topic must not be empty.")
    return clean_topic


def tokenize(text: str) -> tuple[str, ...]:
    tokens = re.findall(r"[a-z0-9][a-z0-9_-]*", text.lower())
    return tuple(token for token in tokens if token not in STOPWORDS and len(token) > 1)


def topic_terms(topic: str, *, limit: int = 8) -> tuple[str, ...]:
    seen: list[str] = []
    for token in tokenize(topic):
        if token not in seen:
            seen.append(token)
        if len(seen) >= limit:
            break
    return tuple(seen)


def stable_id(prefix: str, text: str) -> str:
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]
    return f"{prefix}-{digest}"


def _as_string_list(value: object) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        clean = value.strip()
        return (clean,) if clean else ()
    if isinstance(value, Iterable):
        result: list[str] = []
        for item in value:
            clean = str(item).strip()
            if clean:
                result.append(clean)
        return tuple(result)
    clean = str(value).strip()
    return (clean,) if clean else ()


def _as_year(value: object) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _first_sentence(text: str) -> str:
    sentence = re.split(r"(?<=[.!?])\s+", text.strip(), maxsplit=1)[0].strip()
    return sentence or text.strip()


def paper_from_dict(raw: dict[str, object], index: int, *, source: str = "imported") -> PaperMetadata:
    title = str(raw.get("title") or raw.get("name") or f"Imported paper {index + 1}").strip()
    abstract = str(raw.get("abstract") or raw.get("summary") or "").strip()
    claims = _as_string_list(raw.get("claims") or raw.get("key_claims") or raw.get("findings"))
    if not claims and abstract:
        claims = (_first_sentence(abstract),)
    keywords = _as_string_list(raw.get("keywords") or raw.get("tags"))
    if not keywords:
        keywords = topic_terms(" ".join([title, abstract]))
    paper_id = str(raw.get("paper_id") or raw.get("id") or stable_id("paper", title)).strip()
    return PaperMetadata(
        paper_id=paper_id,
        title=title,
        authors=_as_string_list(raw.get("authors")),
        year=_as_year(raw.get("year")),
        venue=str(raw.get("venue") or raw.get("source") or "").strip(),
        url=str(raw.get("url") or raw.get("doi") or "").strip(),
        abstract=abstract,
        claims=claims,
        methods=_as_string_list(raw.get("methods") or raw.get("method")),
        limitations=_as_string_list(raw.get("limitations") or raw.get("limits") or raw.get("known_limits")),
        open_questions=_as_string_list(
            raw.get("open_questions")
            or raw.get("open_questions_for_followup")
            or raw.get("future_work")
            or raw.get("questions")
        ),
        keywords=keywords,
        source=source,
    )


def load_paper_metadata(path: str | Path) -> tuple[PaperMetadata, ...]:
    metadata_path = Path(path).expanduser()
    raw = json.loads(metadata_path.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        raw_papers = raw.get("papers", [])
    else:
        raw_papers = raw
    if not isinstance(raw_papers, list):
        raise ValueError("Paper metadata JSON must be a list or an object with a 'papers' list.")
    papers: list[PaperMetadata] = []
    for index, item in enumerate(raw_papers):
        if not isinstance(item, dict):
            raise ValueError("Each paper metadata item must be an object.")
        papers.append(paper_from_dict(item, index, source="imported"))
    return tuple(papers)


def local_paper_fixtures(topic: str) -> tuple[PaperMetadata, ...]:
    terms = topic_terms(topic)
    fixtures = [
        {
            "id": "fixture-defi-local-fork-replay",
            "title": "Local Fork Replay Patterns for DeFi Incident Reproduction",
            "authors": ["ARA offline fixture"],
            "year": 2024,
            "venue": "local_fixture",
            "abstract": (
                "Summarizes recurring approaches for replaying DeFi incidents on local forks, "
                "including transaction traces, fork height control, and environment pinning."
            ),
            "claims": [
                "Replay studies need pinned chain state, transaction order, and protocol addresses to be reproducible.",
                "Most local fork reports validate one client/runtime and do not quantify cross-client determinism.",
            ],
            "methods": ["local fork replay", "trace comparison", "environment pinning"],
            "limitations": ["Does not cover theorem-proving or AI-agent evaluation settings."],
            "open_questions": ["Which replay evidence fields transfer cleanly to non-blockchain reproducibility gates?"],
            "keywords": ["defi", "replay", "reproducibility", "local", "fork"],
        },
        {
            "id": "fixture-smart-contract-benchmarks",
            "title": "Smart Contract Security Benchmark Curation",
            "authors": ["ARA offline fixture"],
            "year": 2023,
            "venue": "local_fixture",
            "abstract": (
                "Surveys benchmark construction for smart contract vulnerability detection, "
                "with emphasis on labeled cases, oracle design, and regression-test reuse."
            ),
            "claims": [
                "Benchmark quality depends on explicit case labels, executable artifacts, and stable oracles.",
                "Security benchmark papers often under-specify negative controls for incident replay tasks.",
            ],
            "methods": ["benchmark audit", "oracle design", "case labeling"],
            "limitations": ["Focuses on curated smart-contract cases rather than cross-domain research planning."],
            "open_questions": ["How should benchmark oracle quality be represented in prior-art memory?"],
            "keywords": ["smart", "contract", "security", "benchmark", "oracle"],
        },
        {
            "id": "fixture-artifact-reproducibility-checklists",
            "title": "Artifact Reproducibility Checklists for Computational Research",
            "authors": ["ARA offline fixture"],
            "year": 2022,
            "venue": "local_fixture",
            "abstract": (
                "Collects reproducibility checklist patterns for computational papers, "
                "including data provenance, environment capture, and rerun evidence."
            ),
            "claims": [
                "A reproducibility gate should require executable artifacts, data provenance, and rerun logs.",
                "Checklist-only review is insufficient without a machine-readable evidence table.",
            ],
            "methods": ["artifact checklist", "evidence audit", "rerun log review"],
            "limitations": ["Checklist structure does not identify novelty gaps by itself."],
            "open_questions": ["Can reusable evidence tables improve early idea screening before experiments start?"],
            "keywords": ["reproducibility", "artifact", "evidence", "checklist"],
        },
        {
            "id": "fixture-ledger-simulation-determinism",
            "title": "Determinism Risks in Ledger Simulation and Event Replay",
            "authors": ["ARA offline fixture"],
            "year": 2024,
            "venue": "local_fixture",
            "abstract": (
                "Identifies nondeterminism sources in ledger simulation, including RPC behavior, "
                "timestamp assumptions, dependency versions, and event ordering."
            ),
            "claims": [
                "Replay systems should report sensitivity to RPC providers, client versions, and timestamp controls.",
                "Determinism failures are easier to debug when traces are normalized before comparison.",
            ],
            "methods": ["event replay", "sensitivity analysis", "trace normalization"],
            "limitations": ["Ledger-specific nondeterminism does not cover proof-search or model-training variance."],
            "open_questions": ["Which deterministic replay checks can become generic ARA release gates?"],
            "keywords": ["ledger", "simulation", "replay", "determinism", "trace"],
        },
    ]

    scored: list[tuple[int, int, dict[str, object]]] = []
    term_set = set(terms)
    for index, fixture in enumerate(fixtures):
        fixture_terms = set(tokenize(" ".join(_as_string_list(fixture.get("keywords"))) + " " + str(fixture["title"])))
        score = len(term_set & fixture_terms)
        scored.append((score, -index, fixture))
    scored.sort(reverse=True)
    selected = [fixture for score, _, fixture in scored if score > 0]
    if len(selected) < 3:
        for _, _, fixture in scored:
            if fixture not in selected:
                selected.append(fixture)
            if len(selected) >= 3:
                break
    return tuple(paper_from_dict(fixture, index, source="offline_fixture") for index, fixture in enumerate(selected))


def build_prior_art_entries(topic: str, papers: Iterable[PaperMetadata]) -> tuple[PriorArtEntry, ...]:
    terms = set(topic_terms(topic))
    entries: list[PriorArtEntry] = []
    for paper in papers:
        text = " ".join([paper.title, paper.abstract, " ".join(paper.claims), " ".join(paper.keywords)])
        paper_terms = set(tokenize(text))
        overlap = tuple(sorted(terms & paper_terms))
        if len(overlap) >= 3:
            relation = "direct"
        elif overlap:
            relation = "adjacent"
        else:
            relation = "background"
        if relation == "direct":
            gap = "Use as a direct baseline; novelty must add a sharper claim, broader setting, or stronger evidence."
        elif relation == "adjacent":
            gap = "Borrow evaluation structure, but state why the new topic differs from this adjacent work."
        else:
            gap = "Background context only; do not rely on it as the primary novelty contrast."
        entries.append(
            PriorArtEntry(
                paper_id=paper.paper_id,
                title=paper.title,
                authors=paper.authors,
                url=paper.url,
                year=paper.year,
                venue=paper.venue,
                summary=paper.abstract,
                relation=relation,
                source=paper.source,
                key_claims=paper.claims,
                methods=paper.methods,
                limitations=paper.limitations,
                open_questions=paper.open_questions,
                overlap_terms=overlap,
                gap=gap,
            )
        )
    relation_rank = {"direct": 0, "adjacent": 1, "background": 2}
    return tuple(sorted(entries, key=lambda item: (relation_rank[item.relation], item.title.lower())))


def extract_paper_claims(papers: Iterable[PaperMetadata]) -> tuple[dict[str, object], ...]:
    claims: list[dict[str, object]] = []
    for paper in papers:
        for index, claim in enumerate(paper.claims, start=1):
            claims.append(
                {
                    "claim_id": f"{paper.paper_id}-c{index:02d}",
                    "paper_id": paper.paper_id,
                    "paper_title": paper.title,
                    "claim": claim,
                    "evidence_hint": ", ".join(paper.methods) if paper.methods else "metadata claim",
                    "methods": list(paper.methods),
                    "limitations": list(paper.limitations),
                    "open_questions": list(paper.open_questions),
                }
            )
    return tuple(claims)


def build_idea_seed_bank(topic: str, prior_art: Iterable[PriorArtEntry]) -> tuple[dict[str, object], ...]:
    terms = topic_terms(topic, limit=5)
    seeds: list[dict[str, object]] = []
    for entry in list(prior_art)[:3]:
        label = " ".join(terms[:3]) or "research"
        title = f"{label.title()} gap audit after {entry.title}"
        seeds.append(
            {
                "seed_id": stable_id("idea", f"{topic}:{entry.paper_id}:{entry.gap}"),
                "title": title,
                "rationale": entry.gap,
                "prior_art_ids": [entry.paper_id],
                "novelty_angle": "Narrow the claim to the untested boundary condition named in the gap.",
                "validation_path": "Define a baseline, an executable artifact, and at least one falsifiable metric before planning a study.",
            }
        )
    return tuple(seeds)


def render_prior_art_csv(entries: Iterable[PriorArtEntry]) -> str:
    fieldnames = [
        "paper_id",
        "title",
        "year",
        "venue",
        "relation",
        "overlap_terms",
        "methods",
        "key_claims",
        "limitations",
        "open_questions",
        "gap",
        "url",
        "source",
    ]
    handle = io.StringIO()
    writer = csv.DictWriter(handle, fieldnames=fieldnames)
    writer.writeheader()
    for entry in entries:
        writer.writerow(
            {
                "paper_id": entry.paper_id,
                "title": entry.title,
                "year": entry.year if entry.year is not None else "",
                "venue": entry.venue,
                "relation": entry.relation,
                "overlap_terms": "; ".join(entry.overlap_terms),
                "methods": " | ".join(entry.methods),
                "key_claims": " | ".join(entry.key_claims),
                "limitations": " | ".join(entry.limitations),
                "open_questions": " | ".join(entry.open_questions),
                "gap": entry.gap,
                "url": entry.url,
                "source": entry.source,
            }
        )
    return handle.getvalue()


def render_claims_jsonl(claims: Iterable[dict[str, object]]) -> str:
    return "".join(json.dumps(claim, ensure_ascii=False, sort_keys=True) + "\n" for claim in claims)
