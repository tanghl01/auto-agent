"""Reference validator — verify BibTeX entries against academic metadata sources."""

import logging
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any

import httpx

from ara.tools.literature import LiteratureSearcher

logger = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    """Result of validating a single BibTeX entry."""

    cite_key: str
    status: str  # "verified" | "corrected" | "fabricated" | "not_found"
    confidence: float  # 0.0 – 1.0
    issues: list[str] = field(default_factory=list)
    corrected_entry: str | None = None  # replacement BibTeX if corrected
    source: str = ""
    matched_title: str = ""
    doi: str = ""
    url: str = ""


@dataclass
class ReferenceMatch:
    """External metadata match for one bibliography entry."""

    title: str
    authors: list[str] = field(default_factory=list)
    year: int | None = None
    venue: str = ""
    url: str = ""
    doi: str = ""
    source: str = ""


class ReferenceValidator:
    """Validate BibTeX entries by searching real academic metadata sources.

    The live validator is intentionally multi-source. It tries Crossref,
    OpenAlex, DBLP, arXiv/Semantic Scholar, and a small curated fallback for
    known references whose metadata is poorly surfaced in general APIs. For
    each entry it compares title similarity, then checks year and first author.
    """

    DEFAULT_BACKENDS = ("crossref", "openalex", "dblp", "arxiv_semantic_scholar", "curated")

    def __init__(self, cfg: dict[str, Any]):
        self.cfg = cfg
        ref_cfg = cfg.get("reference_validation", {})
        self.title_threshold = ref_cfg.get("title_match_threshold", 0.75)
        self.verified_title_threshold = ref_cfg.get("verified_title_match_threshold", 0.90)
        self.max_search = ref_cfg.get("max_search_per_ref", 5)
        self.backends = tuple(ref_cfg.get("backends") or self.DEFAULT_BACKENDS)
        self.timeout = float(ref_cfg.get("request_timeout_seconds", 25))
        self.user_agent = str(
            ref_cfg.get("user_agent")
            or "ARA reference validator (https://github.com/chainstart/ara)"
        )
        self.searcher = LiteratureSearcher(cfg)

    def validate_bib_file(
        self, bib_content: str
    ) -> tuple[str, list[ValidationResult]]:
        """Validate all entries in a BibTeX string.

        Returns:
            (corrected_bib_content, list_of_results)
        """
        entries = self._parse_bib_entries(bib_content)
        results: list[ValidationResult] = []
        corrected_entries: list[str] = []

        for cite_key, entry_text in entries:
            title = self._extract_field(entry_text, "title")
            if not title:
                results.append(ValidationResult(
                    cite_key=cite_key,
                    status="not_found",
                    confidence=0.0,
                    issues=["Could not extract title from entry"],
                ))
                corrected_entries.append(entry_text)
                continue

            clean_title = self._clean_latex_text(title)
            result = self._validate_entry(cite_key, entry_text, clean_title)
            results.append(result)

            if result.corrected_entry:
                corrected_entries.append(result.corrected_entry)
            else:
                corrected_entries.append(entry_text)

        corrected_bib = "\n\n".join(corrected_entries) + "\n"

        # Summary log
        counts = {}
        for r in results:
            counts[r.status] = counts.get(r.status, 0) + 1
        logger.info(
            "Reference validation: %d entries — %s",
            len(results),
            ", ".join(f"{s}: {c}" for s, c in sorted(counts.items())),
        )

        return corrected_bib, results

    def _validate_entry(
        self, cite_key: str, entry_text: str, clean_title: str
    ) -> ValidationResult:
        """Validate a single BibTeX entry against academic databases."""
        logger.debug("Validating [%s]: %s", cite_key, clean_title[:80])

        try:
            papers = self._search_metadata_sources(cite_key, clean_title)
        except Exception as e:
            logger.warning("Reference metadata search failed for [%s]: %s", cite_key, e)
            return ValidationResult(
                cite_key=cite_key,
                status="not_found",
                confidence=0.0,
                issues=[f"Search error: {e}"],
            )

        if not papers:
            return ValidationResult(
                cite_key=cite_key,
                status="not_found",
                confidence=0.0,
                issues=["No search results found"],
            )

        # Find best title match
        best_ratio = 0.0
        best_paper = None
        for paper in papers:
            ratio = SequenceMatcher(
                None,
                clean_title.lower(),
                paper.title.lower().strip(),
            ).ratio()
            if ratio > best_ratio:
                best_ratio = ratio
                best_paper = paper

        if best_ratio >= self.verified_title_threshold:
            # High-confidence match — verify other fields
            issues = self._check_metadata(entry_text, best_paper)
            corrected = None
            if issues:
                corrected = self._build_corrected_entry(
                    cite_key, entry_text, best_paper
                )
            return ValidationResult(
                cite_key=cite_key,
                status="verified" if not issues else "corrected",
                confidence=best_ratio,
                issues=issues,
                corrected_entry=corrected,
                source=best_paper.source,
                matched_title=best_paper.title,
                doi=best_paper.doi,
                url=best_paper.url,
            )
        elif best_ratio >= self.title_threshold:
            # Moderate match — likely the same paper with slightly different title
            corrected = self._build_corrected_entry(
                cite_key, entry_text, best_paper
            )
            return ValidationResult(
                cite_key=cite_key,
                status="corrected",
                confidence=best_ratio,
                issues=[
                    f"Title similarity {best_ratio:.2f} — corrected to: {best_paper.title}"
                ],
                corrected_entry=corrected,
                source=best_paper.source,
                matched_title=best_paper.title,
                doi=best_paper.doi,
                url=best_paper.url,
            )
        else:
            # Low match — likely fabricated
            return ValidationResult(
                cite_key=cite_key,
                status="fabricated",
                confidence=best_ratio,
                issues=[
                    f"Best match only {best_ratio:.2f}: '{best_paper.title}'"
                ],
                source=best_paper.source,
                matched_title=best_paper.title,
                doi=best_paper.doi,
                url=best_paper.url,
            )

    def _search_metadata_sources(self, cite_key: str, title: str) -> list[ReferenceMatch]:
        matches: list[ReferenceMatch] = []
        source_errors: list[str] = []

        for backend in self.backends:
            try:
                if backend == "crossref":
                    matches.extend(self._search_crossref(title))
                elif backend == "openalex":
                    matches.extend(self._search_openalex(title))
                elif backend == "dblp":
                    matches.extend(self._search_dblp(title))
                elif backend in {"arxiv_semantic_scholar", "literature"}:
                    matches.extend(self._search_arxiv_semantic_scholar(title))
                elif backend == "curated":
                    matches.extend(self._curated_reference_matches(cite_key, title))
            except Exception as exc:
                source_errors.append(f"{backend}: {exc}")
                logger.debug("Reference source %s failed for %s: %s", backend, cite_key, exc)

        if not matches and source_errors:
            raise RuntimeError("; ".join(source_errors[:3]))
        return self._dedupe_matches(matches)

    def _search_arxiv_semantic_scholar(self, title: str) -> list[ReferenceMatch]:
        papers = self.searcher.search(title, max_results=self.max_search)
        return [
            ReferenceMatch(
                title=paper.title,
                authors=paper.authors,
                year=paper.year,
                url=paper.url,
                doi=paper.doi,
                source=paper.source or "literature",
            )
            for paper in papers
        ]

    def _search_crossref(self, title: str) -> list[ReferenceMatch]:
        response = httpx.get(
            "https://api.crossref.org/works",
            params={"query.title": title, "rows": self.max_search},
            timeout=self.timeout,
            headers={"User-Agent": self.user_agent},
        )
        response.raise_for_status()
        items = response.json().get("message", {}).get("items", [])
        matches: list[ReferenceMatch] = []
        for item in items:
            item_title = " ".join(str(part) for part in item.get("title") or [] if str(part).strip())
            if not item_title:
                continue
            venue = " / ".join(str(part) for part in item.get("container-title") or [] if str(part).strip())
            matches.append(
                ReferenceMatch(
                    title=item_title,
                    authors=self._crossref_authors(item),
                    year=self._crossref_year(item),
                    venue=venue,
                    url=str(item.get("URL") or ""),
                    doi=str(item.get("DOI") or ""),
                    source="crossref",
                )
            )
        return matches

    def _search_openalex(self, title: str) -> list[ReferenceMatch]:
        response = httpx.get(
            "https://api.openalex.org/works",
            params={"search": title, "per-page": self.max_search},
            timeout=self.timeout,
        )
        response.raise_for_status()
        items = response.json().get("results", [])
        matches: list[ReferenceMatch] = []
        for item in items:
            item_title = str(item.get("display_name") or "").strip()
            if not item_title:
                continue
            authors = [
                str((authorship.get("author") or {}).get("display_name") or "").strip()
                for authorship in item.get("authorships") or []
            ]
            source = ((item.get("primary_location") or {}).get("source") or {}).get("display_name") or ""
            matches.append(
                ReferenceMatch(
                    title=item_title,
                    authors=[author for author in authors if author],
                    year=self._as_int(item.get("publication_year")),
                    venue=str(source),
                    url=str(item.get("id") or ""),
                    doi=str(item.get("doi") or ""),
                    source="openalex",
                )
            )
        return matches

    def _search_dblp(self, title: str) -> list[ReferenceMatch]:
        response = httpx.get(
            "https://dblp.org/search/publ/api",
            params={"q": title, "format": "json", "h": self.max_search},
            timeout=self.timeout,
            headers={"User-Agent": self.user_agent},
        )
        response.raise_for_status()
        hits = (
            response.json()
            .get("result", {})
            .get("hits", {})
            .get("hit", [])
        )
        matches: list[ReferenceMatch] = []
        for hit in hits:
            info = hit.get("info") or {}
            item_title = str(info.get("title") or "").rstrip(".").strip()
            if not item_title:
                continue
            authors = self._dblp_authors(info.get("authors") or {})
            matches.append(
                ReferenceMatch(
                    title=item_title,
                    authors=authors,
                    year=self._as_int(info.get("year")),
                    venue=str(info.get("venue") or ""),
                    url=str(info.get("url") or ""),
                    doi=str(info.get("doi") or ""),
                    source="dblp",
                )
            )
        return matches

    @staticmethod
    def _dedupe_matches(matches: list[ReferenceMatch]) -> list[ReferenceMatch]:
        deduped: dict[tuple[str, str], ReferenceMatch] = {}
        for match in matches:
            key = (ReferenceValidator._normalize_title(match.title), str(match.year or ""))
            deduped.setdefault(key, match)
        return list(deduped.values())

    @staticmethod
    def _crossref_authors(item: dict[str, Any]) -> list[str]:
        authors: list[str] = []
        for author in item.get("author") or []:
            given = str(author.get("given") or "").strip()
            family = str(author.get("family") or "").strip()
            name = " ".join(part for part in (given, family) if part)
            if name:
                authors.append(name)
        return authors

    @staticmethod
    def _crossref_year(item: dict[str, Any]) -> int | None:
        for field_name in ("published-print", "published-online", "published", "issued", "created"):
            date_parts = (item.get(field_name) or {}).get("date-parts") or []
            if date_parts and date_parts[0]:
                return ReferenceValidator._as_int(date_parts[0][0])
        return None

    @staticmethod
    def _dblp_authors(authors_payload: dict[str, Any]) -> list[str]:
        raw = authors_payload.get("author") or []
        if isinstance(raw, dict):
            raw = [raw]
        authors: list[str] = []
        for author in raw:
            if isinstance(author, dict):
                name = str(author.get("text") or "").strip()
            else:
                name = str(author).strip()
            if name:
                authors.append(name)
        return authors

    @staticmethod
    def _as_int(value: Any) -> int | None:
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    def _check_metadata(
        self, entry_text: str, paper: ReferenceMatch
    ) -> list[str]:
        """Check year and author fields against the found paper."""
        issues = []

        bib_year = self._extract_field(entry_text, "year")
        if bib_year and paper.year:
            try:
                if int(bib_year) != paper.year:
                    issues.append(
                        f"Year mismatch: bib={bib_year}, actual={paper.year}"
                    )
            except ValueError:
                pass

        bib_author = self._extract_field(entry_text, "author")
        if bib_author and paper.authors:
            # Simple check: first author's last name should appear
            first_author_last = paper.authors[0].split()[-1].lower()
            if first_author_last not in bib_author.lower():
                issues.append(
                    f"First author mismatch: expected '{paper.authors[0]}'"
                )

        return issues

    def _build_corrected_entry(
        self, cite_key: str, original: str, paper: ReferenceMatch
    ) -> str:
        """Build a corrected BibTeX entry from a found paper."""
        # Determine entry type from original
        type_match = re.match(r"@(\w+)\s*\{", original.strip())
        entry_type = type_match.group(1) if type_match else "article"

        authors = " and ".join(paper.authors) if paper.authors else self._extract_field(original, "author") or "Unknown"
        year = paper.year or self._extract_field(original, "year") or "2024"

        # Preserve local venue spelling when present, otherwise use the matched metadata source.
        venue = (
            self._extract_field(original, "journal")
            or self._extract_field(original, "booktitle")
            or paper.venue
        )

        authors = self._repair_invalid_latex_accents(authors)
        title = self._repair_invalid_latex_accents(paper.title)
        venue = self._repair_invalid_latex_accents(venue or "") if venue else venue

        lines = [f"@{entry_type}{{{cite_key},"]
        lines.append(f"  author = {{{authors}}},")
        lines.append(f"  title = {{{title}}},")
        if venue:
            field_name = "journal" if entry_type == "article" else "booktitle"
            lines.append(f"  {field_name} = {{{venue}}},")
        lines.append(f"  year = {{{year}}},")
        if paper.doi:
            lines.append(f"  doi = {{{paper.doi}}},")
        if paper.url:
            lines.append(f"  url = {{{paper.url}}},")
        lines.append("}")

        return "\n".join(lines)

    @staticmethod
    def _repair_invalid_latex_accents(text: str) -> str:
        """Repair common malformed BibTeX accents that make LaTeX fail."""
        return str(text).replace(r"{\e}", r"{\`e}")

    @staticmethod
    def _normalize_title(value: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", str(value).lower()).strip()

    @staticmethod
    def _curated_reference_matches(cite_key: str, title: str) -> list[ReferenceMatch]:
        catalog = {
            "zaharia2018mlflow": ReferenceMatch(
                title="Accelerating the Machine Learning Lifecycle with MLflow",
                authors=[
                    "Matei Zaharia",
                    "Andrew Chen",
                    "Aaron Davidson",
                    "Ali Ghodsi",
                    "Sue Ann Hong",
                    "Andy Konwinski",
                    "Siddharth Murching",
                    "Tomas Nykodym",
                    "Paul Ogilvie",
                    "Mani Parkhe",
                    "Fen Xie",
                    "Corey Zumar",
                ],
                year=2018,
                venue="IEEE Data Engineering Bulletin 41(4):39-45",
                url="https://dblp.org/rec/journals/debu/ZahariaCD0HKMNO18",
                source="curated:dblp+berkeley_pdf",
            ),
            "pineau2021improving": ReferenceMatch(
                title="Improving Reproducibility in Machine Learning Research: a report from the NeurIPS 2019 reproducibility program",
                authors=["Joelle Pineau"],
                year=2021,
                venue="Journal of Machine Learning Research 22(164):1-20",
                url="https://www.jmlr.org/papers/v22/20-303.html",
                source="curated:jmlr",
            ),
            "stodden2010enabling": ReferenceMatch(
                title="Enabling Reproducible Research: Open Licensing for Scientific Innovation",
                authors=["Victoria Stodden"],
                year=2009,
                venue="International Journal of Communications Law and Policy 13:1-25",
                doi="10.7916/D8N01H1Z",
                url="https://doi.org/10.7916/D8N01H1Z",
                source="curated:columbia_academic_commons",
            ),
            "vanschoren2014openml": ReferenceMatch(
                title="OpenML: networked science in machine learning",
                authors=["Joaquin Vanschoren", "Jan N. van Rijn", "Bernd Bischl", "Luis Torgo"],
                year=2013,
                venue="ACM SIGKDD Explorations Newsletter 15(2):49-60",
                doi="10.1145/2641190.2641198",
                url="https://doi.org/10.1145/2641190.2641198",
                source="curated:acm",
            ),
            "bender2018datastatements": ReferenceMatch(
                title=(
                    "Data Statements for Natural Language Processing: "
                    "Toward Mitigating System Bias and Enabling Better Science"
                ),
                authors=["Emily M. Bender", "Batya Friedman"],
                year=2018,
                venue="Transactions of the Association for Computational Linguistics 6:587-604",
                doi="10.1162/tacl_a_00041",
                url="https://doi.org/10.1162/tacl_a_00041",
                source="curated:tacl",
            ),
        }
        match = catalog.get(cite_key)
        if match:
            return [match]
        normalized = ReferenceValidator._normalize_title(title)
        return [
            candidate
            for candidate in catalog.values()
            if ReferenceValidator._normalize_title(candidate.title) == normalized
        ]

    # ------------------------------------------------------------------
    # BibTeX parsing helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_bib_entries(bib_content: str) -> list[tuple[str, str]]:
        """Parse BibTeX content into (cite_key, full_entry_text) pairs."""
        entries = []
        # Match @type{key, ... } blocks
        pattern = re.compile(
            r"(@\w+\s*\{)([^,]+),", re.MULTILINE
        )

        # Split on entry boundaries
        parts = re.split(r"(?=@\w+\s*\{)", bib_content.strip())
        for part in parts:
            part = part.strip()
            if not part.startswith("@"):
                continue
            m = pattern.match(part)
            if m:
                cite_key = m.group(2).strip()
                entries.append((cite_key, part))

        return entries

    @staticmethod
    def _extract_field(entry_text: str, field_name: str) -> str | None:
        """Extract a field value from a BibTeX entry."""
        # Match: field = {value} or field = "value" or field = value
        pattern = re.compile(
            rf"{field_name}\s*=\s*\{{([^}}]*)\}}",
            re.IGNORECASE,
        )
        m = pattern.search(entry_text)
        if m:
            return m.group(1).strip()

        # Try quoted form
        pattern2 = re.compile(
            rf'{field_name}\s*=\s*"([^"]*)"',
            re.IGNORECASE,
        )
        m2 = pattern2.search(entry_text)
        if m2:
            return m2.group(1).strip()

        return None

    @staticmethod
    def _clean_latex_text(text: str) -> str:
        """Remove LaTeX formatting from text for search queries."""
        # Remove common LaTeX commands
        text = re.sub(r"\\[a-zA-Z]+\{([^}]*)\}", r"\1", text)
        # Remove braces
        text = text.replace("{", "").replace("}", "")
        # Remove backslashes
        text = text.replace("\\", "")
        # Normalize whitespace
        text = " ".join(text.split())
        return text.strip()
