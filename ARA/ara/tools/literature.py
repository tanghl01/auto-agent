"""Literature search tools — arXiv + Semantic Scholar."""

import logging
import time
from dataclasses import dataclass, field, asdict
from typing import Any

import httpx

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class Paper:
    title: str
    authors: list[str]
    abstract: str
    year: int | None = None
    url: str = ""
    pdf_url: str = ""
    citation_count: int = 0
    arxiv_id: str = ""
    doi: str = ""
    source: str = ""  # "arxiv" | "s2"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# arXiv search
# ---------------------------------------------------------------------------

class ArxivSearcher:
    """Search arXiv via its public API (no key required)."""

    BASE_URL = "https://export.arxiv.org/api/query"

    def __init__(self, cfg: dict[str, Any]):
        self.max_results = cfg.get("max_results", 20)
        self.sort_by = cfg.get("sort_by", "relevance")

    def search(self, query: str, max_results: int | None = None) -> list[Paper]:
        n = max_results or self.max_results
        sort_map = {
            "relevance": "relevance",
            "date": "lastUpdatedDate",
            "submitted": "submittedDate",
        }
        params = {
            "search_query": f"all:{query}",
            "start": 0,
            "max_results": n,
            "sortBy": sort_map.get(self.sort_by, "relevance"),
            "sortOrder": "descending",
        }

        logger.info("arXiv search: %s (max %d)", query, n)
        resp = httpx.get(self.BASE_URL, params=params, timeout=30, follow_redirects=True)
        resp.raise_for_status()

        return self._parse_atom(resp.text)

    def _parse_atom(self, xml_text: str) -> list[Paper]:
        """Parse Atom XML from arXiv API."""
        import xml.etree.ElementTree as ET

        ns = {"atom": "http://www.w3.org/2005/Atom"}
        root = ET.fromstring(xml_text)
        papers = []

        for entry in root.findall("atom:entry", ns):
            title = (entry.findtext("atom:title", "", ns) or "").strip().replace("\n", " ")
            abstract = (entry.findtext("atom:summary", "", ns) or "").strip()
            authors = [
                a.findtext("atom:name", "", ns)
                for a in entry.findall("atom:author", ns)
            ]
            published = entry.findtext("atom:published", "", ns)
            year = int(published[:4]) if published else None

            # Links
            url = ""
            pdf_url = ""
            for link in entry.findall("atom:link", ns):
                if link.get("type") == "text/html":
                    url = link.get("href", "")
                elif link.get("title") == "pdf":
                    pdf_url = link.get("href", "")

            # Extract arxiv_id from id element
            entry_id = entry.findtext("atom:id", "", ns)
            arxiv_id = entry_id.split("/abs/")[-1] if "/abs/" in entry_id else ""

            if not url:
                url = entry_id

            papers.append(Paper(
                title=title,
                authors=authors,
                abstract=abstract,
                year=year,
                url=url,
                pdf_url=pdf_url,
                arxiv_id=arxiv_id,
                source="arxiv",
            ))

        logger.info("arXiv returned %d papers", len(papers))
        return papers


# ---------------------------------------------------------------------------
# Semantic Scholar search
# ---------------------------------------------------------------------------

class SemanticScholarSearcher:
    """Search Semantic Scholar via its public API (free, rate-limited)."""

    BASE_URL = "https://api.semanticscholar.org/graph/v1"

    def __init__(self, cfg: dict[str, Any]):
        self.max_results = cfg.get("max_results", 20)
        self.fields = cfg.get("fields", [
            "title", "abstract", "year", "citationCount", "url", "externalIds",
        ])
        self._last_call = 0.0

    def _rate_limit(self) -> None:
        """Enforce ~1 req/sec to stay within free-tier limits."""
        elapsed = time.time() - self._last_call
        if elapsed < 1.0:
            time.sleep(1.0 - elapsed)
        self._last_call = time.time()

    def search(self, query: str, max_results: int | None = None) -> list[Paper]:
        n = max_results or self.max_results
        self._rate_limit()

        params = {
            "query": query,
            "limit": min(n, 100),
            "fields": ",".join(self.fields),
        }

        logger.info("Semantic Scholar search: %s (max %d)", query, n)

        # Retry with backoff for 429 rate-limit responses
        for attempt in range(3):
            resp = httpx.get(
                f"{self.BASE_URL}/paper/search",
                params=params,
                timeout=30,
            )
            if resp.status_code == 429:
                wait = 3 * (attempt + 1)
                logger.warning("S2 rate-limited, waiting %ds (attempt %d)", wait, attempt + 1)
                time.sleep(wait)
                continue
            resp.raise_for_status()
            break
        else:
            logger.warning("S2 rate-limited after 3 retries, returning empty")
            return []

        data = resp.json()

        papers = []
        for item in data.get("data", []):
            ext = item.get("externalIds") or {}
            papers.append(Paper(
                title=item.get("title", ""),
                authors=[],  # author names not in default fields
                abstract=item.get("abstract") or "",
                year=item.get("year"),
                url=item.get("url", ""),
                citation_count=item.get("citationCount", 0),
                arxiv_id=ext.get("ArXiv", ""),
                doi=ext.get("DOI", ""),
                source="s2",
            ))

        logger.info("Semantic Scholar returned %d papers", len(papers))
        return papers


# ---------------------------------------------------------------------------
# Unified search interface
# ---------------------------------------------------------------------------

class LiteratureSearcher:
    """Combined search across arXiv and Semantic Scholar, with dedup."""

    def __init__(self, cfg: dict[str, Any]):
        lit_cfg = cfg.get("literature", {})
        self.arxiv = ArxivSearcher(lit_cfg.get("arxiv", {}))
        self.s2 = SemanticScholarSearcher(lit_cfg.get("semantic_scholar", {}))

    def search(self, query: str, max_results: int = 20) -> list[Paper]:
        """Search both sources and deduplicate by title similarity."""
        per_source = max(max_results // 2, 5)

        arxiv_papers = []
        s2_papers = []

        try:
            arxiv_papers = self.arxiv.search(query, per_source)
        except Exception as e:
            logger.warning("arXiv search failed: %s", e)

        try:
            s2_papers = self.s2.search(query, per_source)
        except Exception as e:
            logger.warning("Semantic Scholar search failed: %s", e)

        # Simple dedup by normalized title
        seen: set[str] = set()
        combined: list[Paper] = []
        for p in arxiv_papers + s2_papers:
            key = p.title.lower().strip()
            if key not in seen:
                seen.add(key)
                combined.append(p)

        return combined[:max_results]

    def download_pdf(self, paper: Paper, save_dir: str) -> str | None:
        """Download a paper's PDF. Returns local path or None on failure."""
        from pathlib import Path

        if not paper.pdf_url:
            return None

        fname = (paper.arxiv_id or paper.title[:50]).replace("/", "_") + ".pdf"
        dest = Path(save_dir) / fname
        if dest.exists():
            return str(dest)

        try:
            logger.info("Downloading PDF: %s", paper.pdf_url)
            resp = httpx.get(paper.pdf_url, follow_redirects=True, timeout=60)
            resp.raise_for_status()
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(resp.content)
            return str(dest)
        except Exception as e:
            logger.warning("PDF download failed for %s: %s", paper.title, e)
            return None
