from __future__ import annotations

import os as __ara_os
import sys as __ara_sys

os = __ara_os
sys = __ara_sys

__ara_orig_print = print
__ara_print_enabled = True

def print(*args, **kwargs):
    global __ara_print_enabled
    if not __ara_print_enabled:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        __ara_orig_print(*args, **kwargs)
    except BrokenPipeError:
        __ara_print_enabled = False
        try:
            __ara_sys.stdout = open(__ara_os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            __ara_print_enabled = False
            try:
                __ara_sys.stdout = open(__ara_os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise

import argparse
import csv
import difflib
import gzip
import hashlib
import html
import http.client
import io
import json
import os
import re
import socket
import sys
import tempfile
import time
import unicodedata
import zlib
from dataclasses import dataclass, field
from datetime import date, datetime, time as datetime_time, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Iterable, Iterator
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlencode, urlparse, urlunparse
from urllib.request import HTTPRedirectHandler, Request, build_opener


REQUIRED_ENTRIES = (140, 141)
TEXT_SUFFIXES = {".tex", ".bib", ".md", ".txt", ".rst"}
CAPTURE_SUFFIXES = {
    ".html",
    ".htm",
    ".xhtml",
    ".mhtml",
    ".mht",
    ".pdf",
    ".warc",
    ".gz",
    ".txt",
}
MAX_MANUSCRIPT_BYTES = 12 * 1024 * 1024
MAX_CAPTURE_BYTES = 80 * 1024 * 1024
MAX_DECOMPRESSED_BYTES = 120 * 1024 * 1024
DEFAULT_TIMEOUT = 30.0
USER_AGENT = (
    "Mozilla/5.0 (compatible; WOWII-Dated-Evidence-Preserver/2.0; "
    "+https://web.archive.org/)"
)
ALLOWED_ARCHIVE_HOSTS = {
    "archive.org",
    "web.archive.org",
    "index.commoncrawl.org",
    "data.commoncrawl.org",
    "commoncrawl.s3.amazonaws.com",
}
KNOWN_WOWII_PATHS = (
    "",
    "index.htm",
    "index.html",
    "all.html",
    "all.htm",
    "open.html",
    "open.htm",
    "openT.htm",
    "resolved.html",
    "resolved.htm",
    "resolvedT.htm",
    "tree.html",
    "tree.htm",
)


class EvidenceError(RuntimeError):
    pass


class UnsafeArchiveRedirect(EvidenceError):
    pass


class PartialDownload(EvidenceError):
    def __init__(
        self,
        message: str,
        partial: bytes = b"",
        expected_length: int | None = None,
        status: int | None = None,
        headers: list[tuple[str, str]] | None = None,
        effective_url: str | None = None,
    ) -> None:
        super().__init__(message)
        self.partial = partial
        self.expected_length = expected_length
        self.status = status
        self.headers = headers or []
        self.effective_url = effective_url


@dataclass
class Claim:
    entry: int
    number: int
    hypothesis: str
    formula: str
    formula_alternatives: list[str]
    source_file: str
    evidence: str


@dataclass
class Manuscript:
    project_root: Path
    files: dict[Path, str]
    original_url: str
    original_url_source: Path
    access_date: date
    access_date_source: Path
    access_date_evidence: str
    claims: dict[int, Claim]


@dataclass
class FetchResult:
    requested_url: str
    effective_url: str
    body: bytes
    status: int
    headers: list[tuple[str, str]]
    fetched_at: str
    partial_recovery_used: bool = False
    recovery_attempts: int = 0

    def header(self, name: str, default: str = "") -> str:
        lowered = name.lower()
        values = [value for key, value in self.headers if key.lower() == lowered]
        return ", ".join(values) if values else default


@dataclass
class EntryText:
    number: int
    statement: str
    hypothesis: str
    formula: str


@dataclass
class ParsedCapture:
    entries: dict[int, EntryText]
    visible_text: str
    content_type: str
    http_headers: dict[str, str] = field(default_factory=dict)
    warc_headers: dict[str, str] = field(default_factory=dict)
    parse_notes: list[str] = field(default_factory=list)


@dataclass
class Candidate:
    raw_bytes: bytes
    parsed: ParsedCapture
    archive_provider: str
    capture_time: datetime
    original_url: str
    stable_locator: str
    source_kind: str
    acquisition: str
    source_path: str | None
    transport_headers: list[tuple[str, str]]
    index_metadata: dict[str, Any]
    integrity_note: str
    digest_scope: str
    sha256: str = ""
    local_snapshot_path: str = ""

    def __post_init__(self) -> None:
        if not self.sha256:
            self.sha256 = hashlib.sha256(self.raw_bytes).hexdigest()


def safe_print(*values: object, **kwargs: Any) -> None:
    try:
        print(*values, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except OSError:
            pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        mode="wb", dir=path.parent, prefix=f".{path.name}.", delete=False
    )
    temporary = Path(handle.name)
    try:
        with handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def atomic_write_text(path: Path, text: str) -> None:
    atomic_write_bytes(path, text.encode("utf-8"))


def write_json(path: Path, value: Any) -> None:
    atomic_write_text(
        path,
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(add_help=True)
    parser.add_argument("--project-root", type=Path)
    parser.add_argument("--manuscript", action="append", type=Path, default=[])
    parser.add_argument("--capture", action="append", type=Path, default=[])
    parser.add_argument("--output-root", type=Path, default=Path("."))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    parser.add_argument("--max-download-mb", type=int, default=80)
    return parser.parse_args()


def env_truthy(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def derive_project_root(script_path: Path) -> Path:
    candidates = [script_path.parent, *script_path.parents]
    for candidate in candidates:
        if (
            (candidate / "writing" / "paper" / "references.bib").is_file()
            and (candidate / "writing" / "paper" / "sections").is_dir()
        ):
            return candidate.resolve()
    for candidate in candidates:
        if (candidate / "references.bib").is_file() and any(
            candidate.glob("*.tex")
        ):
            return candidate.resolve()
    raise EvidenceError(
        "Could not derive the project root from Path(__file__).resolve(); "
        "use --project-root when running a copied script."
    )


def relative_to_project(path: Path, project_root: Path) -> str:
    try:
        return path.resolve().relative_to(project_root.resolve()).as_posix()
    except (OSError, ValueError):
        return str(path.resolve())


def read_text_file(path: Path) -> str:
    size = path.stat().st_size
    if size > MAX_MANUSCRIPT_BYTES:
        raise EvidenceError(f"Manuscript file is too large to inspect: {path}")
    data = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def manuscript_file_candidates(
    project_root: Path, explicit_paths: Iterable[Path]
) -> list[Path]:
    explicit = [path.resolve() for path in explicit_paths]
    if explicit:
        missing = [str(path) for path in explicit if not path.is_file()]
        if missing:
            raise EvidenceError(
                "Specified manuscript file(s) do not exist: " + ", ".join(missing)
            )
        return sorted(set(explicit))
    preferred = [
        project_root / "writing" / "paper" / "references.bib",
        project_root / "writing" / "paper" / "sections" / "corollaries.tex",
        project_root / "writing" / "paper" / "sections" / "introduction.tex",
        project_root / "writing" / "paper" / "sections" / "related_work.tex",
        project_root / "writing" / "paper" / "main.tex",
        project_root / "README.md",
        project_root / "notes" / "wowii_direct_corollaries_scan.md",
    ]
    paths = [path.resolve() for path in preferred if path.is_file()]
    seen = set(paths)
    for path in project_root.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        relative_parts = {
            part.lower() for part in path.relative_to(project_root).parts
        }
        if relative_parts.intersection(
            {".git", "__pycache__", "wowii_archive", "submission_package"}
        ):
            continue
        if "exp" in relative_parts:
            continue
        if path.resolve() in seen:
            continue
        try:
            if path.stat().st_size > MAX_MANUSCRIPT_BYTES:
                continue
            preview = path.read_bytes()[:200_000].decode("utf-8", errors="ignore")
        except OSError:
            continue
        lowered = preview.lower()
        if "wowii" in lowered or "written on the wall ii" in lowered:
            paths.append(path.resolve())
            seen.add(path.resolve())
    return paths


def clean_url(raw: str) -> str:
    value = html.unescape(raw.strip())
    value = value.replace(r"\_", "_")
    value = value.rstrip(".,;:)]}>")
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return ""
    return urlunparse(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path or "/",
            "",
            parsed.query,
            "",
        )
    )


def find_wowii_url(files: dict[Path, str]) -> tuple[str, Path]:
    candidates: list[tuple[int, str, Path]] = []
    pattern = re.compile(r"https?://[^\s<>{}\"']+", re.IGNORECASE)
    for path, text in files.items():
        for match in pattern.finditer(text):
            value = clean_url(match.group(0))
            if not value or "wowii" not in value.lower():
                continue
            host = (urlparse(value).hostname or "").lower()
            if host in ALLOWED_ARCHIVE_HOSTS or host.endswith(".commoncrawl.org"):
                continue
            score = 0
            lowered_path = path.as_posix().lower()
            if path.name.lower() == "references.bib":
                score += 100
            if "delavina2018wowii" in text[
                max(0, match.start() - 500) : match.end() + 500
            ].lower():
                score += 50
            if value.endswith("/"):
                score += 10
            if "references" in lowered_path:
                score += 5
            candidates.append((score, value, path))
    if not candidates:
        raise EvidenceError("No cited non-archive WOWII URL was found in manuscript text.")
    candidates.sort(key=lambda item: (-item[0], item[1], str(item[2])))
    return candidates[0][1], candidates[0][2]


MONTH_DATE_FORMATS = (
    "%B %d, %Y",
    "%b %d, %Y",
    "%d %B %Y",
    "%d %b %Y",
)


def parse_date_value(value: str) -> date | None:
    cleaned = re.sub(r"\s+", " ", value.strip().strip(".,;()[]{}"))
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", cleaned):
        try:
            return date.fromisoformat(cleaned)
        except ValueError:
            return None
    for fmt in MONTH_DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


def find_access_date(
    files: dict[Path, str], url_source: Path
) -> tuple[date, Path, str]:
    expressions = (
        re.compile(
            r"(?:accessed|access\s*date|urldate)\s*(?:=|:|on)?\s*"
            r"[{(\[]?\s*(\d{4}-\d{2}-\d{2})",
            re.IGNORECASE,
        ),
        re.compile(
            r"(?:accessed|access\s*date)\s*(?:on)?\s*"
            r"((?:January|February|March|April|May|June|July|August|"
            r"September|October|November|December)\s+\d{1,2},\s+\d{4})",
            re.IGNORECASE,
        ),
    )
    candidates: list[tuple[int, date, Path, str]] = []
    for path, text in files.items():
        for expression in expressions:
            for match in expression.finditer(text):
                parsed = parse_date_value(match.group(1))
                if parsed is None:
                    continue
                context = text[max(0, match.start() - 500) : match.end() + 500]
                score = 0
                if path == url_source:
                    score += 100
                if "wowii" in context.lower() or "written on the wall" in context.lower():
                    score += 50
                if path.name.lower() == "references.bib":
                    score += 25
                evidence = re.sub(r"\s+", " ", match.group(0)).strip()
                candidates.append((score, parsed, path, evidence))
    if not candidates:
        raise EvidenceError("No cited WOWII access date was found in manuscript text.")
    candidates.sort(key=lambda item: (-item[0], item[1], str(item[2])))
    _, parsed, source, evidence = candidates[0]
    return parsed, source, evidence


def collapse_tex(value: str) -> str:
    text = re.sub(r"(?m)%.*$", "", value)
    text = re.sub(r"\\label\{[^{}]*\}", "", text)
    text = re.sub(r"\\(?:emph|textit|textbf|mathrm|text)\{([^{}]*)\}", r"\1", text)
    text = text.replace(r"\(", "$").replace(r"\)", "$")
    return re.sub(r"\s+", " ", text).strip()


def tex_environment_claim(text: str, entry: int) -> tuple[str, str, str] | None:
    environment = re.compile(
        r"\\begin\{(?:corollary|theorem|proposition)\}"
        r"(?:\[[^\]]*(?:WOWII|Written on the Wall)[^\]]*"
        + str(entry)
        + r"[^\]]*\])?"
        r"(?P<body>.*?)"
        r"\\end\{(?:corollary|theorem|proposition)\}",
        re.IGNORECASE | re.DOTALL,
    )
    for match in environment.finditer(text):
        whole = match.group(0)
        if not re.search(
            rf"(?:WOWII|Written on the Wall).*?(?:Conjecture|Entry)?\s*{entry}\b",
            whole[:500],
            re.IGNORECASE | re.DOTALL,
        ):
            continue
        body = match.group("body")
        display = re.search(r"\\\[(?P<formula>.*?)\\\]", body, re.DOTALL)
        if display is None:
            display = re.search(r"\$\$(?P<formula>.*?)\$\$", body, re.DOTALL)
        if display is None:
            continue
        hypothesis = collapse_tex(body[: display.start()])
        formula = collapse_tex(display.group("formula"))
        if hypothesis and formula:
            return hypothesis, formula, whole
    return None


def markdown_claim(text: str, entry: int) -> tuple[str, str, str] | None:
    marker = re.compile(
        rf"(?:WOWII|Written on the Wall).*?(?:Conjecture|Entry)\s*{entry}\b",
        re.IGNORECASE,
    )
    for match in marker.finditer(text):
        end_markers = [
            next_match.start()
            for next_match in re.finditer(
                r"(?m)^(?:#{1,6}\s+|\d+\.\s+WOWII|WOWII\s+Conjecture\s+\d+)",
                text[match.end() :],
                re.IGNORECASE,
            )
        ]
        block_end = match.end() + (min(end_markers) if end_markers else 2500)
        block = text[match.start() : min(len(text), block_end)]
        fenced = re.search(r"```(?:text|latex|tex)?\s*(.*?)```", block, re.DOTALL)
        formula = ""
        if fenced:
            formula_lines = [
                line.strip()
                for line in fenced.group(1).splitlines()
                if re.search(r"(?:>=|≥|\\ge)", line)
            ]
            if formula_lines:
                formula = formula_lines[0]
        if not formula:
            line_match = re.search(
                r"(?im)^.*?tree\s*\(\s*G\s*\).*?(?:>=|≥|\\ge).*?$", block
            )
            if line_match:
                formula = line_match.group(0).strip()
        statement_match = re.search(
            r"(?is)\b(?:If|For every|Let)\s+G\b.*?\bthen\b", block
        )
        hypothesis = (
            re.sub(r"\s+", " ", statement_match.group(0)).strip()
            if statement_match
            else ""
        )
        if formula:
            return hypothesis, formula, block
    return None


def original_141_formula(files: dict[Path, str]) -> str | None:
    for text in files.values():
        patterns = (
            r"(?:wording|statement)\s+transcribed.*?(?:WOWII\s+141|141\s+source)"
            r".*?(?:uses|states)\s*\\\[(.*?)\\\]",
            r"(?:original\s+WOWII\s+141).*?(?:uses|states)\s*\\\[(.*?)\\\]",
        )
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
            if match:
                formula = collapse_tex(match.group(1))
                if formula:
                    return formula
        remark = re.search(
            r"\\begin\{remark\}.*?(?:wowii141|WOWII\s+141).*?"
            r"\\\[(.*?)\\\].*?\\end\{remark\}",
            text,
            re.IGNORECASE | re.DOTALL,
        )
        if remark:
            formula = collapse_tex(remark.group(1))
            if formula:
                return formula
    return None


def extract_claims(
    files: dict[Path, str], project_root: Path
) -> dict[int, Claim]:
    claims: dict[int, Claim] = {}
    for entry in REQUIRED_ENTRIES:
        found: tuple[str, str, str, Path] | None = None
        ranked_paths = sorted(
            files,
            key=lambda path: (
                0 if path.name.lower() == "corollaries.tex" else 1,
                str(path),
            ),
        )
        for path in ranked_paths:
            result = tex_environment_claim(files[path], entry)
            if result:
                found = (*result, path)
                break
        if found is None:
            for path in ranked_paths:
                result = markdown_claim(files[path], entry)
                if result:
                    found = (*result, path)
                    break
        if found is None:
            raise EvidenceError(
                f"Could not extract the manuscript hypothesis and formula for Entry {entry}."
            )
        hypothesis, formula, evidence, source = found
        alternatives = [formula]
        primary_formula = formula
        if entry == 141:
            original = original_141_formula(files)
            if original:
                primary_formula = original
                alternatives = [original, formula]
        claims[entry] = Claim(
            entry=entry,
            number=entry,
            hypothesis=hypothesis,
            formula=primary_formula,
            formula_alternatives=list(dict.fromkeys(alternatives)),
            source_file=relative_to_project(source, project_root),
            evidence=evidence[:5000],
        )
    return claims


def discover_manuscript(
    project_root: Path, explicit_paths: Iterable[Path]
) -> Manuscript:
    paths = manuscript_file_candidates(project_root, explicit_paths)
    if not paths:
        raise EvidenceError("No manuscript text files were found.")
    files: dict[Path, str] = {}
    for path in paths:
        try:
            files[path] = read_text_file(path)
        except (OSError, EvidenceError):
            continue
    if not files:
        raise EvidenceError("No readable manuscript text files were found.")
    original_url, url_source = find_wowii_url(files)
    accessed, date_source, date_evidence = find_access_date(files, url_source)
    claims = extract_claims(files, project_root)
    return Manuscript(
        project_root=project_root,
        files=files,
        original_url=original_url,
        original_url_source=url_source,
        access_date=accessed,
        access_date_source=date_source,
        access_date_evidence=date_evidence,
        claims=claims,
    )


def parse_capture_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, date):
        parsed = datetime.combine(value, datetime_time.min)
    elif not isinstance(value, (str, int, float)):
        return None
    else:
        text = str(value).strip()
        if not text:
            return None
        if re.fullmatch(r"\d{14}", text):
            try:
                parsed = datetime.strptime(text, "%Y%m%d%H%M%S")
            except ValueError:
                return None
        elif re.fullmatch(r"\d{8}", text):
            try:
                parsed = datetime.strptime(text, "%Y%m%d")
            except ValueError:
                return None
        else:
            normalized = text.replace("Z", "+00:00")
            try:
                parsed = datetime.fromisoformat(normalized)
            except ValueError:
                try:
                    parsed = parsedate_to_datetime(text)
                except (TypeError, ValueError, OverflowError):
                    return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def end_of_access_date(accessed: date) -> datetime:
    return datetime.combine(accessed, datetime_time.max, tzinfo=timezone.utc)


def iso_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def wayback_locator_parts(locator: str) -> tuple[datetime | None, str | None]:
    match = re.search(
        r"https?://(?:www\.)?web\.archive\.org/web/"
        r"(\d{14})(?:[a-z_]+)?/(https?://.+)$",
        locator,
        re.IGNORECASE,
    )
    if not match:
        return None, None
    timestamp = parse_capture_datetime(match.group(1))
    original = clean_url(match.group(2))
    return timestamp, original or None


def provider_from_locator(locator: str) -> str | None:
    host = (urlparse(locator).hostname or "").lower()
    if host == "web.archive.org":
        return "Internet Archive"
    if (
        host in {"data.commoncrawl.org", "commoncrawl.s3.amazonaws.com"}
        or host.endswith(".commoncrawl.org")
    ):
        return "Common Crawl"
    return None


def stable_locator_is_qualified(locator: str, metadata: dict[str, Any]) -> bool:
    if not locator:
        return False
    provider = provider_from_locator(locator)
    if provider == "Internet Archive":
        timestamp, original = wayback_locator_parts(locator)
        return timestamp is not None and original is not None
    if provider == "Common Crawl":
        fragment = parse_qs(urlparse(locator).fragment.replace("&", "&"))
        offset = first_metadata_value(metadata, {"offset", "warc_offset"})
        length = first_metadata_value(metadata, {"length", "warc_length"})
        if offset is None:
            offset = (fragment.get("offset") or [None])[0]
        if length is None:
            length = (fragment.get("length") or [None])[0]
        try:
            return int(str(offset)) >= 0 and int(str(length)) > 0
        except (TypeError, ValueError):
            return False
    return False


class CaptureHTMLParser(HTMLParser):
    BLOCK_TAGS = {
        "address",
        "article",
        "blockquote",
        "br",
        "dd",
        "div",
        "dl",
        "dt",
        "figcaption",
        "footer",
        "form",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "hr",
        "li",
        "main",
        "nav",
        "ol",
        "p",
        "pre",
        "section",
        "table",
        "tr",
        "ul",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.rows: list[list[str]] = []
        self.current_row: list[str] | None = None
        self.current_cell: list[str] | None = None
        self.skip_depth = 0

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        lowered = tag.lower()
        if lowered in {"script", "style", "noscript", "template"}:
            self.skip_depth += 1
            return
        if self.skip_depth:
            return
        if lowered == "tr":
            if self.current_row:
                self.rows.append(self.current_row)
            self.current_row = []
            self.parts.append("\n")
        elif lowered in {"td", "th"}:
            self.current_cell = []
            self.parts.append(" | ")
        elif lowered in self.BLOCK_TAGS:
            self.parts.append("\n")
        if lowered == "img":
            for name, value in attrs:
                if name.lower() == "alt" and value:
                    self._append(value)

    def handle_endtag(self, tag: str) -> None:
        lowered = tag.lower()
        if lowered in {"script", "style", "noscript", "template"}:
            if self.skip_depth:
                self.skip_depth -= 1
            return
        if self.skip_depth:
            return
        if lowered in {"td", "th"} and self.current_cell is not None:
            cell = normalize_visible_text("".join(self.current_cell))
            if self.current_row is None:
                self.current_row = []
            self.current_row.append(cell)
            self.current_cell = None
            self.parts.append(" | ")
        elif lowered == "tr":
            if self.current_row is not None:
                if any(self.current_row):
                    self.rows.append(self.current_row)
                self.current_row = None
            self.parts.append("\n")
        elif lowered in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.skip_depth:
            self._append(data)

    def _append(self, value: str) -> None:
        self.parts.append(value)
        if self.current_cell is not None:
            self.current_cell.append(value)

    def finish(self) -> tuple[str, list[list[str]]]:
        if self.current_cell is not None:
            cell = normalize_visible_text("".join(self.current_cell))
            if self.current_row is None:
                self.current_row = []
            self.current_row.append(cell)
            self.current_cell = None
        if self.current_row and any(self.current_row):
            self.rows.append(self.current_row)
            self.current_row = None
        text = "\n".join(
            normalize_visible_text(line)
            for line in "".join(self.parts).splitlines()
            if normalize_visible_text(line)
        )
        return text, self.rows


def normalize_visible_text(value: str) -> str:
    text = html.unescape(html.unescape(value))
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u00a0", " ").replace("\u200b", "")
    text = re.sub(r"[\t\r\f\v ]+", " ", text)
    text = re.sub(r"\s*\|\s*", " | ", text)
    return text.strip()


def decode_bytes(data: bytes, content_type: str = "") -> str:
    charset_match = re.search(r"charset\s*=\s*[\"']?([\w.-]+)", content_type, re.I)
    candidates: list[str] = []
    if charset_match:
        candidates.append(charset_match.group(1))
    head = data[:8192]
    meta = re.search(
        br"<meta[^>]+charset\s*=\s*[\"']?\s*([A-Za-z0-9._-]+)",
        head,
        re.IGNORECASE,
    )
    if meta:
        candidates.append(meta.group(1).decode("ascii", errors="ignore"))
    candidates.extend(["utf-8-sig", "utf-8", "cp1252", "latin-1"])
    for encoding in dict.fromkeys(candidates):
        try:
            return data.decode(encoding)
        except (LookupError, UnicodeDecodeError):
            continue
    return data.decode("utf-8", errors="replace")


def parse_header_block(block: bytes) -> dict[str, str]:
    headers: dict[str, str] = {}
    current = ""
    for raw_line in block.replace(b"\r\n", b"\n").split(b"\n"):
        line = raw_line.decode("latin-1", errors="replace")
        if not line:
            continue
        if line[:1].isspace() and current:
            headers[current] = headers[current] + " " + line.strip()
            continue
        if ":" not in line:
            continue
        name, value = line.split(":", 1)
        current = name.strip()
        headers[current] = value.strip()
    return headers


def header_value(headers: dict[str, str], name: str, default: str = "") -> str:
    lowered = name.lower()
    for key, value in headers.items():
        if key.lower() == lowered:
            return value
    return default


def decompress_limited(data: bytes, kind: str) -> bytes:
    if kind == "gzip":
        stream = gzip.GzipFile(fileobj=io.BytesIO(data))
    else:
        try:
            decompressor = zlib.decompressobj()
            result = decompressor.decompress(data, MAX_DECOMPRESSED_BYTES + 1)
            result += decompressor.flush(MAX_DECOMPRESSED_BYTES + 1 - len(result))
        except zlib.error:
            decompressor = zlib.decompressobj(-zlib.MAX_WBITS)
            result = decompressor.decompress(data, MAX_DECOMPRESSED_BYTES + 1)
            result += decompressor.flush(MAX_DECOMPRESSED_BYTES + 1 - len(result))
        if len(result) > MAX_DECOMPRESSED_BYTES:
            raise EvidenceError("Decompressed response exceeds the safety limit.")
        return result
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = stream.read(64 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_DECOMPRESSED_BYTES:
            raise EvidenceError("Decompressed response exceeds the safety limit.")
        chunks.append(chunk)
    return b"".join(chunks)


def decode_chunked(data: bytes) -> bytes:
    output = bytearray()
    position = 0
    while position < len(data):
        line_end = data.find(b"\r\n", position)
        separator = 2
        if line_end < 0:
            line_end = data.find(b"\n", position)
            separator = 1
        if line_end < 0:
            raise EvidenceError("Malformed chunked HTTP payload in WARC record.")
        size_text = data[position:line_end].split(b";", 1)[0].strip()
        try:
            size = int(size_text, 16)
        except ValueError as exc:
            raise EvidenceError("Malformed chunk length in WARC record.") from exc
        position = line_end + separator
        if size == 0:
            return bytes(output)
        end = position + size
        if end > len(data):
            raise EvidenceError("Truncated chunked HTTP payload in WARC record.")
        output.extend(data[position:end])
        position = end
        if data[position : position + 2] == b"\r\n":
            position += 2
        elif data[position : position + 1] == b"\n":
            position += 1
        else:
            raise EvidenceError("Malformed chunk terminator in WARC record.")
    raise EvidenceError("Chunked HTTP payload has no terminating chunk.")


def iter_warc_records(data: bytes) -> Iterator[tuple[dict[str, str], bytes]]:
    position = 0
    while True:
        start = data.find(b"WARC/", position)
        if start < 0:
            return
        separator = data.find(b"\r\n\r\n", start)
        separator_length = 4
        if separator < 0:
            separator = data.find(b"\n\n", start)
            separator_length = 2
        if separator < 0:
            return
        first_line_end = data.find(b"\n", start)
        header_start = first_line_end + 1 if first_line_end >= 0 else start
        headers = parse_header_block(data[header_start:separator])
        try:
            content_length = int(header_value(headers, "Content-Length"))
        except ValueError:
            position = separator + separator_length
            continue
        body_start = separator + separator_length
        body_end = body_start + content_length
        if body_end > len(data):
            raise EvidenceError("Truncated WARC record content.")
        yield headers, data[body_start:body_end]
        position = body_end


def parse_http_message(data: bytes) -> tuple[dict[str, str], bytes]:
    separator = data.find(b"\r\n\r\n")
    separator_length = 4
    if separator < 0:
        separator = data.find(b"\n\n")
        separator_length = 2
    if separator < 0:
        raise EvidenceError("WARC response record lacks an HTTP header boundary.")
    first_line_end = data.find(b"\n")
    if first_line_end < 0 or not data[:first_line_end].lstrip().startswith(b"HTTP/"):
        raise EvidenceError("WARC response record does not contain an HTTP response.")
    headers = parse_header_block(data[first_line_end + 1 : separator])
    payload = data[separator + separator_length :]
    transfer_encoding = header_value(headers, "Transfer-Encoding").lower()
    if "chunked" in transfer_encoding:
        payload = decode_chunked(payload)
    content_encoding = header_value(headers, "Content-Encoding").lower()
    if "gzip" in content_encoding:
        payload = decompress_limited(payload, "gzip")
    elif "deflate" in content_encoding:
        payload = decompress_limited(payload, "deflate")
    return headers, payload


def extract_warc_payload(
    raw: bytes,
) -> tuple[bytes, dict[str, str], dict[str, str]]:
    expanded = raw
    if raw.startswith(b"\x1f\x8b"):
        expanded = decompress_limited(raw, "gzip")
    selected: tuple[dict[str, str], bytes] | None = None
    for warc_headers, record_body in iter_warc_records(expanded):
        warc_type = header_value(warc_headers, "WARC-Type").lower()
        target = header_value(warc_headers, "WARC-Target-URI").lower()
        if warc_type == "response" and ("wowii" in target or selected is None):
            selected = (warc_headers, record_body)
            if "wowii" in target:
                break
    if selected is None:
        raise EvidenceError("No HTTP response record was found in the WARC bytes.")
    warc_headers, record_body = selected
    http_headers, payload = parse_http_message(record_body)
    return payload, warc_headers, http_headers


def decode_pdf_string(value: bytes) -> str:
    output = bytearray()
    position = 0
    escape_map = {
        ord("n"): ord("\n"),
        ord("r"): ord("\r"),
        ord("t"): ord("\t"),
        ord("b"): ord("\b"),
        ord("f"): ord("\f"),
    }
    while position < len(value):
        byte = value[position]
        if byte != 92:
            output.append(byte)
            position += 1
            continue
        position += 1
        if position >= len(value):
            break
        byte = value[position]
        if byte in escape_map:
            output.append(escape_map[byte])
            position += 1
        elif byte in b"()\\":
            output.append(byte)
            position += 1
        elif 48 <= byte <= 55:
            end = position + 1
            while end < min(position + 3, len(value)) and 48 <= value[end] <= 55:
                end += 1
            output.append(int(value[position:end], 8) & 0xFF)
            position = end
        elif byte == 13:
            position += 1
            if position < len(value) and value[position] == 10:
                position += 1
        elif byte == 10:
            position += 1
        else:
            output.append(byte)
            position += 1
    if output.startswith((b"\xfe\xff", b"\xff\xfe")):
        encoding = "utf-16-be" if output.startswith(b"\xfe\xff") else "utf-16-le"
        return bytes(output[2:]).decode(encoding, errors="replace")
    return bytes(output).decode("cp1252", errors="replace")


def pdf_text(raw: bytes) -> str:
    streams: list[bytes] = [raw]
    for match in re.finditer(br"stream\r?\n(.*?)\r?\nendstream", raw, re.DOTALL):
        stream = match.group(1)
        dictionary = raw[max(0, match.start() - 3000) : match.start()]
        if b"/FlateDecode" in dictionary:
            try:
                stream = decompress_limited(stream, "deflate")
            except EvidenceError:
                continue
        streams.append(stream)
    pieces: list[str] = []
    literal = re.compile(br"\(((?:\\.|[^\\()])*)\)\s*(?:Tj|'|\")", re.DOTALL)
    array = re.compile(br"\[(.*?)\]\s*TJ", re.DOTALL)
    for stream in streams:
        for match in literal.finditer(stream):
            pieces.append(decode_pdf_string(match.group(1)))
        for array_match in array.finditer(stream):
            for match in re.finditer(br"\(((?:\\.|[^\\()])*)\)", array_match.group(1)):
                pieces.append(decode_pdf_string(match.group(1)))
            pieces.append("\n")
    text = normalize_visible_text(" ".join(pieces))
    if not text:
        raw_strings = re.findall(br"[\x20-\x7e]{12,}", raw)
        text = normalize_visible_text(
            " ".join(value.decode("ascii", errors="ignore") for value in raw_strings)
        )
    return text


def number_cell_match(cell: str, entry: int) -> bool:
    return bool(
        re.fullmatch(
            rf"\s*(?:(?:Entry|Conjecture|No\.?|#)\s*)?{entry}\s*[.):]?\s*",
            cell,
            re.IGNORECASE,
        )
    )


def statement_score(value: str, entry: int) -> int:
    lowered = value.lower()
    score = 0
    if re.search(r"\btree\s*\(\s*g\s*\)", lowered):
        score += 20
    if re.search(r"(?:≥|>=|&ge;|\\ge)", value):
        score += 10
    if "simple" in lowered:
        score += 4
    if "connected" in lowered:
        score += 4
    if entry == 141 and "girth" in lowered:
        score += 8
    if entry == 140 and ("l(v)" in lowered or "local" in lowered):
        score += 6
    if len(value) > 6000:
        score -= 10
    return score


def clean_statement(value: str, entry: int) -> str:
    text = normalize_visible_text(value)
    text = re.sub(
        rf"^\s*(?:[A-Z*]+\s*[|:,-]\s*)?"
        rf"(?:(?:Entry|Conjecture|No\.?|#)\s*)?{entry}\s*[.):]?\s*(?:\|\s*)?",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.split(
        r"\s*\|\s*(?:definitions?|references?|comments?)\b",
        text,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    return text.strip(" |")


def split_hypothesis_formula(statement: str) -> tuple[str, str]:
    then = re.search(r"\bthen\b", statement, re.IGNORECASE)
    if then:
        hypothesis = statement[: then.end()].strip(" ,;")
        formula = statement[then.end() :].strip(" ,;:")
        return hypothesis, formula
    formula_start = re.search(
        r"(?:\\?tree|largest\s+induced\s+tree)\s*\(\s*G\s*\)",
        statement,
        re.IGNORECASE,
    )
    if formula_start:
        hypothesis = statement[: formula_start.start()].strip(" ,;:")
        formula = statement[formula_start.start() :].strip(" ,;:")
        return hypothesis, formula
    relation = re.search(r"(?:≥|>=|\\ge)", statement)
    if relation:
        start = statement.rfind(",", 0, relation.start())
        return statement[: max(start, 0)].strip(), statement[max(start + 1, 0) :].strip()
    return "", statement.strip()


def extract_entries(
    visible_text: str, rows: list[list[str]]
) -> dict[int, EntryText]:
    entries: dict[int, EntryText] = {}
    for entry in REQUIRED_ENTRIES:
        row_candidates: list[tuple[int, str]] = []
        for row in rows:
            for index, cell in enumerate(row):
                if not number_cell_match(cell, entry):
                    continue
                statement_cells = row[index + 1 :]
                if not statement_cells and index == 0:
                    statement_cells = row
                statement = clean_statement(" | ".join(statement_cells), entry)
                row_candidates.append((statement_score(statement, entry) + 30, statement))
        line_pattern = re.compile(
            rf"(?im)^(?P<line>.*?(?:(?:Entry|Conjecture|No\.?|#)\s*)?"
            rf"\b{entry}\s*[.):].*?)$"
        )
        for match in line_pattern.finditer(visible_text):
            statement = clean_statement(match.group("line"), entry)
            row_candidates.append((statement_score(statement, entry), statement))
        if not row_candidates:
            marker = re.search(
                rf"(?is)(?:(?:Entry|Conjecture|No\.?|#)\s*)?\b{entry}\s*[.):]"
                rf"(?P<body>.*?)(?=(?:(?:Entry|Conjecture|No\.?|#)\s*)?"
                rf"\b(?:{entry + 1}|\d{{1,3}})\s*[.):]|\Z)",
                visible_text,
            )
            if marker:
                statement = clean_statement(marker.group("body"), entry)
                row_candidates.append((statement_score(statement, entry), statement))
        if not row_candidates:
            continue
        row_candidates.sort(key=lambda item: (-item[0], len(item[1]), item[1]))
        score, statement = row_candidates[0]
        if score < 12:
            continue
        hypothesis, formula = split_hypothesis_formula(statement)
        entries[entry] = EntryText(
            number=entry,
            statement=statement,
            hypothesis=hypothesis,
            formula=formula,
        )
    return entries


def parse_capture_bytes(
    raw: bytes, content_type: str = "", filename: str = ""
) -> ParsedCapture:
    payload = raw
    warc_headers: dict[str, str] = {}
    http_headers: dict[str, str] = {}
    notes: list[str] = []
    lowered_name = filename.lower()
    lowered_type = content_type.lower()
    gzipped_warc = False
    if raw.startswith(b"\x1f\x8b") and not lowered_name.endswith(".warc.gz"):
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                gzipped_warc = stream.read(64).startswith(b"WARC/")
        except (OSError, EOFError, zlib.error):
            gzipped_warc = False
    if (
        lowered_name.endswith((".warc", ".warc.gz"))
        or raw.startswith(b"WARC/")
        or gzipped_warc
    ):
        payload, warc_headers, http_headers = extract_warc_payload(raw)
        content_type = header_value(http_headers, "Content-Type", content_type)
        notes.append("parsed HTTP response payload from preserved WARC bytes")
        lowered_type = content_type.lower()
    if lowered_name.endswith(".pdf") or payload.startswith(b"%PDF") or "application/pdf" in lowered_type:
        visible = pdf_text(payload)
        rows: list[list[str]] = []
        notes.append("used built-in PDF text extraction")
    else:
        decoded = decode_bytes(payload, content_type)
        if "<html" in decoded[:10000].lower() or re.search(
            r"<(?:table|tr|td|body)\b", decoded[:10000], re.IGNORECASE
        ):
            parser = CaptureHTMLParser()
            try:
                parser.feed(decoded)
                parser.close()
            except Exception as exc:
                notes.append(f"HTML parser recovered after {type(exc).__name__}")
            visible, rows = parser.finish()
        else:
            visible = "\n".join(
                normalize_visible_text(line)
                for line in decoded.splitlines()
                if normalize_visible_text(line)
            )
            rows = []
    entries = extract_entries(visible, rows)
    return ParsedCapture(
        entries=entries,
        visible_text=visible,
        content_type=content_type or "application/octet-stream",
        http_headers=http_headers,
        warc_headers=warc_headers,
        parse_notes=notes,
    )


def normalize_formula(value: str) -> str:
    text = html.unescape(html.unescape(value))
    text = unicodedata.normalize("NFKC", text)
    replacements = {
        r"\left": "",
        r"\right": "",
        r"\,": "",
        r"\;": "",
        r"\!": "",
        r"\tree": "tree",
        r"\girth": "girth",
        r"\geq": ">=",
        r"\ge": ">=",
        "≥": ">=",
        "=>": ">=",
        "−": "-",
        "–": "-",
        "×": "*",
        "·": "*",
        "½": "1/2",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    for _ in range(5):
        previous = text
        text = re.sub(
            r"\\frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}", r"(\1)/(\2)", text
        )
        text = re.sub(
            r"\\ceil\s*\{([^{}]+)\}", r"ceil(\1)", text, flags=re.IGNORECASE
        )
        text = re.sub(
            r"\\max\s*\{([^{}]+)\}", r"max(\1)", text, flags=re.IGNORECASE
        )
        if text == previous:
            break
    text = re.sub(
        r"maximum\s*(?:value\s*)?of\s*l\s*\(\s*v\s*\)",
        "L(G)",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r"max\s*(?:imum)?\s*[_\{\s]*v[^\w]*l\s*\(\s*v\s*\)",
        "L(G)",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\b0?\.5\s*\*?", "1/2*", text, flags=re.IGNORECASE)
    text = re.sub(r"\bL\s*\(\s*G\s*\)", "local(G)", text)
    text = re.sub(r"\bl\s*\(\s*v\s*\)", "local(v)", text, flags=re.IGNORECASE)
    text = text.lower()
    text = re.sub(r"\\[a-zA-Z]+", "", text)
    text = re.sub(r"[\s${}\[\].,;:]", "", text)
    text = text.replace("(1)/(2)", "1/2")
    text = text.replace("1/2*", "half*")
    text = text.replace("1/2", "half")
    text = text.replace("maxlocal(v)", "local(g)")
    text = text.replace("local(v)", "local(g)")
    return text


def formula_signature(value: str) -> dict[str, bool]:
    normalized = normalize_formula(value)
    compact = normalized.replace("(", "").replace(")", "")
    return {
        "tree": "treeg" in compact or "tree(g)" in normalized,
        "relation_ge": ">=" in normalized,
        "local": "localg" in compact or "local(g)" in normalized,
        "girth": "girth" in normalized,
        "half_girth": bool(
            re.search(r"(?:half\*?girth|girth\*?half)", normalized)
        ),
        "ceil_half_girth": bool(
            re.search(r"ceil\(?g(?:irth\(g\))?/2\)?", normalized)
            or (
                "ceil" in normalized
                and "girth" in normalized
                and ("/2" in normalized or "half" in normalized)
            )
        ),
        "plus_one": bool(
            re.search(r"(?:local\(g\)\+1|1\+local\(g\))", normalized)
        ),
        "minus_one": bool(re.search(r"(?:girth\(g\)|ceil\([^)]*\)).*?-1", normalized))
        or bool(re.search(r"-1\+local\(g\)", normalized)),
    }


def hypothesis_features(value: str) -> set[str]:
    text = normalize_visible_text(value).lower()
    features: set[str] = set()
    if re.search(r"\bfinite\b", text):
        features.add("finite")
    if re.search(r"\bsimple\b", text):
        features.add("simple")
    if re.search(r"\bconnected\b", text):
        features.add("connected")
    if re.search(r"\bgraph\b", text):
        features.add("graph")
    if re.search(r"\b(?:contains?|having|with)\s+(?:a\s+)?cycle\b|\bcyclic\b", text):
        features.add("contains_a_cycle")
    if re.search(r"\bbipartite\b", text):
        features.add("bipartite")
    if re.search(r"\bplanar\b", text):
        features.add("planar")
    if re.search(r"\bregular\b", text):
        features.add("regular")
    if re.search(r"\btriangle[- ]free\b", text):
        features.add("triangle_free")
    if re.search(r"\bG\s+is\s+a\s+tree\b", value, re.IGNORECASE):
        features.add("tree_graph")
    return features


def compare_hypothesis(
    entry: int, manuscript_value: str, archive_value: str, archive_formula: str
) -> tuple[bool, str, str, str]:
    expected = hypothesis_features(manuscript_value)
    observed = hypothesis_features(archive_value)
    core = {"simple", "connected", "graph"}
    missing = sorted(core.intersection(expected) - observed)
    extra_constraints = {
        "bipartite",
        "planar",
        "regular",
        "triangle_free",
        "tree_graph",
    }.intersection(observed - expected)
    cycle_ok = True
    if "contains_a_cycle" in expected and "contains_a_cycle" not in observed:
        cycle_ok = "girth" in normalize_formula(archive_formula)
    matched = not missing and not extra_constraints and cycle_ok
    expected_text = ",".join(sorted(expected))
    observed_text = ",".join(sorted(observed))
    if matched and "contains_a_cycle" in expected and "contains_a_cycle" not in observed:
        reason = (
            "simple/connected graph conditions match; the cyclic domain is "
            "implicit in the archived girth formulation"
        )
    elif matched:
        reason = "normalized graph conditions match"
    elif missing:
        reason = "archived hypothesis is missing: " + ", ".join(missing)
    elif extra_constraints:
        reason = "archived hypothesis adds constraints: " + ", ".join(
            sorted(extra_constraints)
        )
    else:
        reason = "manuscript requires a cyclic graph but the archive supplies no cycle or girth condition"
    return matched, expected_text, observed_text, reason


def compare_formula(
    entry: int, manuscript_values: list[str], archive_value: str
) -> tuple[bool, str, str, str]:
    observed_signature = formula_signature(archive_value)
    observed_normalized = normalize_formula(archive_value)
    expected_normalized = " | ".join(
        normalize_formula(value) for value in manuscript_values
    )
    base = (
        observed_signature["tree"]
        and observed_signature["relation_ge"]
        and observed_signature["local"]
    )
    if entry == 140:
        matched = (
            base
            and observed_signature["plus_one"]
            and not observed_signature["girth"]
        )
    else:
        matched = (
            base
            and observed_signature["girth"]
            and (
                observed_signature["half_girth"]
                or observed_signature["ceil_half_girth"]
            )
            and observed_signature["minus_one"]
        )
    reason = (
        "formula has the same normalized tree/local-independence form"
        if matched
        else "normalized mathematical structure does not match the manuscript claim"
    )
    return matched, expected_normalized, observed_normalized, reason


def allowed_archive_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return False
    host = (parsed.hostname or "").lower()
    return host in ALLOWED_ARCHIVE_HOSTS or host.endswith(".commoncrawl.org")


class ArchiveOnlyRedirectHandler(HTTPRedirectHandler):
    def redirect_request(
        self,
        req: Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> Request | None:
        if not allowed_archive_url(newurl):
            raise UnsafeArchiveRedirect(
                f"Archive endpoint attempted a redirect to disallowed URL: {newurl}"
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


ARCHIVE_OPENER = build_opener(ArchiveOnlyRedirectHandler())


def response_header_pairs(response: Any) -> list[tuple[str, str]]:
    try:
        return [(str(key), str(value)) for key, value in response.headers.raw_items()]
    except AttributeError:
        return [(str(key), str(value)) for key, value in response.headers.items()]


def header_from_pairs(
    headers: list[tuple[str, str]], name: str, default: str = ""
) -> str:
    lowered = name.lower()
    values = [value for key, value in headers if key.lower() == lowered]
    return ", ".join(values) if values else default


def parse_content_length(headers: list[tuple[str, str]]) -> int | None:
    value = header_from_pairs(headers, "Content-Length")
    if not re.fullmatch(r"\d+", value.strip()):
        return None
    return int(value)


def read_response_body(
    response: Any,
    max_bytes: int,
    headers: list[tuple[str, str]],
) -> bytes:
    expected = parse_content_length(headers)
    if expected is not None and expected > max_bytes:
        raise EvidenceError(
            f"Archive response declares {expected} bytes, exceeding the "
            f"{max_bytes}-byte limit."
        )
    chunks: list[bytes] = []
    total = 0
    try:
        while True:
            if expected is not None:
                remaining = expected - total
                if remaining <= 0:
                    break
                request_size = min(64 * 1024, remaining)
            else:
                request_size = 64 * 1024
            chunk = response.read(request_size)
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
            if total > max_bytes:
                raise EvidenceError(
                    f"Archive response exceeds the {max_bytes}-byte limit."
                )
    except http.client.IncompleteRead as exc:
        if exc.partial:
            chunks.append(exc.partial)
            total += len(exc.partial)
        partial = b"".join(chunks)
        raise PartialDownload(
            f"Incomplete HTTP response: received {len(partial)}"
            + (f" of {expected} bytes" if expected is not None else " bytes"),
            partial=partial,
            expected_length=expected,
            status=int(getattr(response, "status", response.getcode())),
            headers=headers,
            effective_url=response.geturl(),
        ) from exc
    body = b"".join(chunks)
    if expected is not None and len(body) != expected:
        raise PartialDownload(
            f"HTTP response ended early: received {len(body)} of {expected} bytes",
            partial=body,
            expected_length=expected,
            status=int(getattr(response, "status", response.getcode())),
            headers=headers,
            effective_url=response.geturl(),
        )
    return body


def request_headers(extra: dict[str, str] | None = None) -> dict[str, str]:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/json,application/warc,*/*;q=0.5",
        "Accept-Encoding": "identity",
        "Connection": "close",
    }
    if extra:
        headers.update(extra)
    return headers


def fetch_range_remainder(
    url: str,
    initial: bytes,
    expected_total: int,
    initial_headers: list[tuple[str, str]],
    timeout: float,
    max_bytes: int,
) -> tuple[bytes, int] | None:
    if expected_total > max_bytes or len(initial) >= expected_total:
        return (initial[:expected_total], 0) if len(initial) >= expected_total else None
    accumulated = bytearray(initial)
    attempts = 0
    validator = header_from_pairs(initial_headers, "ETag") or header_from_pairs(
        initial_headers, "Last-Modified"
    )
    while len(accumulated) < expected_total and attempts < 6:
        attempts += 1
        start = len(accumulated)
        end = expected_total - 1
        extra = {"Range": f"bytes={start}-{end}"}
        if validator:
            extra["If-Range"] = validator
        request = Request(url, headers=request_headers(extra))
        try:
            with ARCHIVE_OPENER.open(request, timeout=timeout) as response:
                status = int(getattr(response, "status", response.getcode()))
                headers = response_header_pairs(response)
                if status != 206:
                    return None
                content_range = header_from_pairs(headers, "Content-Range")
                match = re.fullmatch(
                    r"bytes\s+(\d+)-(\d+)/(\d+|\*)", content_range.strip(), re.I
                )
                if not match or int(match.group(1)) != start:
                    return None
                if match.group(3) != "*" and int(match.group(3)) != expected_total:
                    return None
                try:
                    piece = read_response_body(
                        response, min(max_bytes - len(accumulated), expected_total - start), headers
                    )
                except PartialDownload as exc:
                    piece = exc.partial
                if not piece:
                    continue
                remaining = expected_total - len(accumulated)
                accumulated.extend(piece[:remaining])
        except (
            HTTPError,
            URLError,
            TimeoutError,
            socket.timeout,
            OSError,
            http.client.HTTPException,
            EvidenceError,
        ):
            continue
    if len(accumulated) == expected_total:
        return bytes(accumulated), attempts
    return None


def fetch_archive_url(
    url: str,
    timeout: float,
    max_bytes: int,
    *,
    extra_headers: dict[str, str] | None = None,
    retries: int = 4,
) -> FetchResult:
    if not allowed_archive_url(url):
        raise EvidenceError(f"Refusing to request a non-archive URL: {url}")
    last_error: BaseException | None = None
    for attempt in range(retries):
        request = Request(url, headers=request_headers(extra_headers))
        try:
            with ARCHIVE_OPENER.open(request, timeout=timeout) as response:
                effective = response.geturl()
                if not allowed_archive_url(effective):
                    raise UnsafeArchiveRedirect(
                        f"Archive request resolved to a disallowed URL: {effective}"
                    )
                status = int(getattr(response, "status", response.getcode()))
                headers = response_header_pairs(response)
                try:
                    body = read_response_body(response, max_bytes, headers)
                except PartialDownload as exc:
                    if (
                        exc.expected_length is not None
                        and exc.partial
                        and not extra_headers
                    ):
                        recovered = fetch_range_remainder(
                            effective,
                            exc.partial,
                            exc.expected_length,
                            headers,
                            timeout,
                            max_bytes,
                        )
                        if recovered is not None:
                            recovered_body, recovery_attempts = recovered
                            return FetchResult(
                                requested_url=url,
                                effective_url=effective,
                                body=recovered_body,
                                status=status,
                                headers=headers,
                                fetched_at=utc_now(),
                                partial_recovery_used=True,
                                recovery_attempts=recovery_attempts,
                            )
                    raise
                return FetchResult(
                    requested_url=url,
                    effective_url=effective,
                    body=body,
                    status=status,
                    headers=headers,
                    fetched_at=utc_now(),
                )
        except HTTPError as exc:
            last_error = exc
            retryable = exc.code in {408, 425, 429, 500, 502, 503, 504}
            if not retryable:
                break
        except (
            PartialDownload,
            URLError,
            TimeoutError,
            socket.timeout,
            OSError,
            http.client.IncompleteRead,
            http.client.HTTPException,
        ) as exc:
            last_error = exc
        if attempt + 1 < retries:
            time.sleep(min(0.4 * (attempt + 1), 1.2))
    detail = f"{type(last_error).__name__}: {last_error}" if last_error else "unknown error"
    raise EvidenceError(f"Archive request failed after {retries} attempts: {detail}")


def fetch_common_crawl_range(
    url: str,
    offset: int,
    length: int,
    timeout: float,
    max_bytes: int,
) -> FetchResult:
    if length <= 0 or offset < 0:
        raise EvidenceError("Common Crawl index returned an invalid WARC range.")
    if length > max_bytes:
        raise EvidenceError(
            f"Common Crawl WARC range is {length} bytes, exceeding the safety limit."
        )
    end = offset + length - 1
    accumulated = bytearray()
    headers_from_first: list[tuple[str, str]] = []
    effective_url = url
    attempts = 0
    while len(accumulated) < length and attempts < 7:
        attempts += 1
        start = offset + len(accumulated)
        range_header = {"Range": f"bytes={start}-{end}"}
        request = Request(url, headers=request_headers(range_header))
        try:
            with ARCHIVE_OPENER.open(request, timeout=timeout) as response:
                status = int(getattr(response, "status", response.getcode()))
                if status != 206:
                    raise EvidenceError(
                        f"Common Crawl WARC server ignored Range and returned HTTP {status}."
                    )
                headers = response_header_pairs(response)
                content_range = header_from_pairs(headers, "Content-Range")
                match = re.fullmatch(
                    r"bytes\s+(\d+)-(\d+)/(\d+|\*)", content_range.strip(), re.I
                )
                if not match or int(match.group(1)) != start:
                    raise EvidenceError(
                        f"Unexpected Common Crawl Content-Range: {content_range!r}"
                    )
                if not headers_from_first:
                    headers_from_first = headers
                    effective_url = response.geturl()
                try:
                    piece = read_response_body(
                        response, length - len(accumulated), headers
                    )
                except PartialDownload as exc:
                    piece = exc.partial
                if not piece:
                    continue
                accumulated.extend(piece[: length - len(accumulated)])
        except (
            HTTPError,
            URLError,
            TimeoutError,
            socket.timeout,
            OSError,
            http.client.HTTPException,
            EvidenceError,
        ):
            if attempts >= 7:
                raise
            time.sleep(min(0.25 * attempts, 1.0))
    if len(accumulated) != length:
        raise EvidenceError(
            f"Common Crawl WARC range remained incomplete: "
            f"{len(accumulated)} of {length} bytes."
        )
    return FetchResult(
        requested_url=url,
        effective_url=effective_url,
        body=bytes(accumulated),
        status=206,
        headers=headers_from_first,
        fetched_at=utc_now(),
        partial_recovery_used=attempts > 1,
        recovery_attempts=max(0, attempts - 1),
    )


def decode_json_bytes(data: bytes) -> Any:
    text = data.decode("utf-8-sig", errors="strict")
    return json.loads(text)


def parse_cdx_json(payload: Any) -> list[dict[str, str]]:
    if not isinstance(payload, list) or not payload:
        return []
    header = payload[0]
    if not isinstance(header, list) or not all(
        isinstance(value, str) for value in header
    ):
        return []
    records: list[dict[str, str]] = []
    for row in payload[1:]:
        if not isinstance(row, list) or len(row) != len(header):
            continue
        records.append(
            {
                key: "" if value is None else str(value)
                for key, value in zip(header, row)
            }
        )
    return records


def parse_json_lines(data: bytes) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for raw_line in data.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            value = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        if isinstance(value, dict):
            records.append(value)
    return records


def wowii_url_variants(original_url: str) -> list[str]:
    parsed = urlparse(original_url)
    base_path = parsed.path
    if not base_path.endswith("/"):
        base_path = base_path.rsplit("/", 1)[0] + "/"
    variants: list[str] = []
    for scheme in dict.fromkeys([parsed.scheme, "http", "https"]):
        for suffix in KNOWN_WOWII_PATHS:
            variants.append(
                urlunparse(
                    (
                        scheme,
                        parsed.netloc,
                        base_path + suffix,
                        "",
                        "",
                        "",
                    )
                )
            )
    return list(dict.fromkeys(variants))


def internet_archive_index_records(
    manuscript: Manuscript,
    timeout: float,
    max_bytes: int,
    attempts: list[dict[str, Any]],
) -> list[dict[str, str]]:
    cutoff = manuscript.access_date.strftime("%Y%m%d") + "235959"
    endpoint = "https://web.archive.org/cdx/search/cdx"
    variants = wowii_url_variants(manuscript.original_url)
    query_targets = [
        variants[0],
        *[
            value
            for value in variants
            if value.lower().endswith(
                ("all.html", "opent.htm", "resolvedt.htm", "index.htm")
            )
        ],
    ]
    records: list[dict[str, str]] = []
    for target in list(dict.fromkeys(query_targets)):
        params: list[tuple[str, str]] = [
            ("url", target),
            ("output", "json"),
            (
                "fl",
                "timestamp,original,statuscode,mimetype,digest,length,filename,offset",
            ),
            ("filter", "statuscode:200"),
            ("to", cutoff),
            ("collapse", "digest"),
            ("limit", "-10"),
        ]
        query_url = endpoint + "?" + urlencode(params)
        attempt_record: dict[str, Any] = {
            "provider": "Internet Archive",
            "operation": "CDX exact lookup",
            "target": target,
            "index_url": query_url,
        }
        try:
            response = fetch_archive_url(
                query_url, timeout, min(max_bytes, 20 * 1024 * 1024)
            )
            payload = decode_json_bytes(response.body)
            parsed_records = parse_cdx_json(payload)
            records.extend(parsed_records)
            attempt_record.update(
                {
                    "status": "success",
                    "http_status": response.status,
                    "records": len(parsed_records),
                    "partial_recovery_used": response.partial_recovery_used,
                }
            )
        except Exception as exc:
            attempt_record.update(
                {
                    "status": "failed",
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
        attempts.append(attempt_record)
    parsed_original = urlparse(manuscript.original_url)
    base_path = parsed_original.path
    if not base_path.endswith("/"):
        base_path = base_path.rsplit("/", 1)[0] + "/"
    prefix_url = urlunparse(
        (
            parsed_original.scheme,
            parsed_original.netloc,
            base_path,
            "",
            "",
            "",
        )
    )
    prefix_params: list[tuple[str, str]] = [
        ("url", prefix_url),
        ("matchType", "prefix"),
        ("output", "json"),
        (
            "fl",
            "timestamp,original,statuscode,mimetype,digest,length,filename,offset",
        ),
        ("filter", "statuscode:200"),
        ("to", cutoff),
        ("collapse", "digest"),
        ("limit", "-1000"),
    ]
    prefix_query = endpoint + "?" + urlencode(prefix_params)
    prefix_attempt: dict[str, Any] = {
        "provider": "Internet Archive",
        "operation": "CDX prefix lookup",
        "target": prefix_url,
        "index_url": prefix_query,
    }
    try:
        response = fetch_archive_url(
            prefix_query, timeout, min(max_bytes, 30 * 1024 * 1024)
        )
        parsed_records = parse_cdx_json(decode_json_bytes(response.body))
        records.extend(parsed_records)
        prefix_attempt.update(
            {
                "status": "success",
                "http_status": response.status,
                "records": len(parsed_records),
                "partial_recovery_used": response.partial_recovery_used,
            }
        )
    except Exception as exc:
        prefix_attempt.update(
            {"status": "failed", "error": f"{type(exc).__name__}: {exc}"}
        )
    attempts.append(prefix_attempt)
    unique: dict[tuple[str, str, str], dict[str, str]] = {}
    cutoff_dt = end_of_access_date(manuscript.access_date)
    for record in records:
        timestamp = str(record.get("timestamp", ""))
        original = clean_url(str(record.get("original", "")))
        captured = parse_capture_datetime(timestamp)
        status = str(record.get("statuscode", ""))
        if (
            captured is None
            or captured > cutoff_dt
            or not original
            or "wowii" not in original.lower()
            or (status and status != "200")
        ):
            continue
        key = (timestamp, original, str(record.get("digest", "")))
        unique[key] = record
    return sorted(
        unique.values(),
        key=lambda record: (
            str(record.get("timestamp", "")),
            str(record.get("original", "")),
        ),
        reverse=True,
    )


def internet_archive_availability_records(
    manuscript: Manuscript,
    timeout: float,
    max_bytes: int,
    attempts: list[dict[str, Any]],
) -> list[dict[str, str]]:
    records: list[dict[str, str]] = []
    cutoff = manuscript.access_date.strftime("%Y%m%d") + "235959"
    for target in wowii_url_variants(manuscript.original_url):
        if not target.lower().endswith(
            ("/", "all.html", "opent.htm", "resolvedt.htm", "index.htm")
        ):
            continue
        query_url = "https://archive.org/wayback/available?" + urlencode(
            {"url": target, "timestamp": cutoff}
        )
        attempt: dict[str, Any] = {
            "provider": "Internet Archive",
            "operation": "availability lookup",
            "target": target,
            "index_url": query_url,
        }
        try:
            response = fetch_archive_url(
                query_url, timeout, min(max_bytes, 2 * 1024 * 1024)
            )
            payload = decode_json_bytes(response.body)
            closest: Any = None
            if isinstance(payload, dict):
                archived = payload.get("archived_snapshots")
                if isinstance(archived, dict):
                    closest = archived.get("closest")
            if not isinstance(closest, dict):
                attempt.update({"status": "success", "records": 0})
                attempts.append(attempt)
                continue
            timestamp = str(closest.get("timestamp", ""))
            available = bool(closest.get("available"))
            replay = str(closest.get("url", ""))
            captured = parse_capture_datetime(timestamp)
            if (
                available
                and captured is not None
                and captured <= end_of_access_date(manuscript.access_date)
            ):
                _, replay_original = wayback_locator_parts(replay)
                records.append(
                    {
                        "timestamp": timestamp,
                        "original": replay_original or target,
                        "statuscode": str(closest.get("status", "200")),
                        "mimetype": "",
                        "digest": "",
                        "length": "",
                    }
                )
                attempt.update({"status": "success", "records": 1})
            else:
                attempt.update({"status": "success", "records": 0})
        except Exception as exc:
            attempt.update(
                {"status": "failed", "error": f"{type(exc).__name__}: {exc}"}
            )
        attempts.append(attempt)
    return records


def acquire_internet_archive(
    manuscript: Manuscript,
    timeout: float,
    max_bytes: int,
    attempts: list[dict[str, Any]],
) -> list[Candidate]:
    records = internet_archive_index_records(
        manuscript, timeout, max_bytes, attempts
    )
    if not records:
        records = internet_archive_availability_records(
            manuscript, timeout, max_bytes, attempts
        )
    candidates: list[Candidate] = []
    seen_content: set[tuple[str, str]] = set()
    fetched_per_original: dict[str, int] = {}
    for record in records:
        timestamp = str(record.get("timestamp", ""))
        original = clean_url(str(record.get("original", "")))
        captured = parse_capture_datetime(timestamp)
        if captured is None or not original:
            continue
        normalized_original = original.lower()
        count = fetched_per_original.get(normalized_original, 0)
        if count >= 4:
            continue
        fetched_per_original[normalized_original] = count + 1
        replay = f"https://web.archive.org/web/{timestamp}id_/{original}"
        attempt: dict[str, Any] = {
            "provider": "Internet Archive",
            "operation": "replay download",
            "capture_timestamp": timestamp,
            "original": original,
            "stable_locator": replay,
        }
        try:
            response = fetch_archive_url(replay, timeout, max_bytes)
            effective_timestamp, effective_original = wayback_locator_parts(
                response.effective_url
            )
            if (
                effective_timestamp is not None
                and effective_timestamp > end_of_access_date(manuscript.access_date)
            ):
                raise EvidenceError(
                    "Wayback replay redirected to a capture after the access-date cutoff."
                )
            actual_time = effective_timestamp or captured
            actual_original = effective_original or original
            stable = (
                f"https://web.archive.org/web/"
                f"{actual_time.strftime('%Y%m%d%H%M%S')}id_/{actual_original}"
            )
            content_type = (
                response.header("X-Archive-Orig-Content-Type")
                or response.header("Content-Type")
                or str(record.get("mimetype", ""))
            )
            parsed = parse_capture_bytes(
                response.body, content_type, urlparse(actual_original).path
            )
            if not parsed.entries:
                attempt.update(
                    {
                        "status": "rejected",
                        "reason": "capture did not contain Entry 140 or 141",
                        "byte_length": len(response.body),
                    }
                )
                attempts.append(attempt)
                continue
            digest_key = (hashlib.sha256(response.body).hexdigest(), timestamp)
            if digest_key in seen_content:
                continue
            seen_content.add(digest_key)
            original_headers = {
                key.removeprefix("X-Archive-Orig-"): value
                for key, value in response.headers
                if key.lower().startswith("x-archive-orig-")
            }
            if original_headers:
                parsed.http_headers.update(original_headers)
            candidate = Candidate(
                raw_bytes=response.body,
                parsed=parsed,
                archive_provider="Internet Archive",
                capture_time=actual_time,
                original_url=actual_original,
                stable_locator=stable,
                source_kind="internet_archive_replay",
                acquisition="public_archive_download",
                source_path=None,
                transport_headers=response.headers,
                index_metadata=dict(record),
                integrity_note=(
                    "complete replay response verified against Content-Length; "
                    "partial range recovery was used"
                    if response.partial_recovery_used
                    else "complete replay response verified during this run"
                ),
                digest_scope="exact archived replay response body bytes",
            )
            candidates.append(candidate)
            attempt.update(
                {
                    "status": "accepted",
                    "entries": sorted(parsed.entries),
                    "byte_length": len(response.body),
                    "sha256": candidate.sha256,
                    "partial_recovery_used": response.partial_recovery_used,
                }
            )
            if set(REQUIRED_ENTRIES).issubset(
                set().union(*(set(value.parsed.entries) for value in candidates))
            ):
                attempts.append(attempt)
                break
        except Exception as exc:
            attempt.update(
                {"status": "failed", "error": f"{type(exc).__name__}: {exc}"}
            )
        attempts.append(attempt)
    return candidates


def common_crawl_collections(
    timeout: float,
    max_bytes: int,
    attempts: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    url = "https://index.commoncrawl.org/collinfo.json"
    attempt: dict[str, Any] = {
        "provider": "Common Crawl",
        "operation": "collection index lookup",
        "index_url": url,
    }
    try:
        response = fetch_archive_url(
            url, timeout, min(max_bytes, 5 * 1024 * 1024)
        )
        payload = decode_json_bytes(response.body)
        if not isinstance(payload, list):
            raise EvidenceError("Common Crawl collection list is not a JSON array.")
        collections = [value for value in payload if isinstance(value, dict)]
        attempt.update(
            {
                "status": "success",
                "collections": len(collections),
                "partial_recovery_used": response.partial_recovery_used,
            }
        )
        attempts.append(attempt)
        return collections
    except Exception as exc:
        attempt.update(
            {"status": "failed", "error": f"{type(exc).__name__}: {exc}"}
        )
        attempts.append(attempt)
        return []


def collection_sort_timestamp(collection: dict[str, Any]) -> str:
    for key in ("to", "from", "id", "name"):
        value = collection.get(key)
        if isinstance(value, str):
            digits = "".join(re.findall(r"\d", value))
            if len(digits) >= 8:
                return digits[:14].ljust(14, "0")
    return ""


def common_crawl_index_url(collection: dict[str, Any]) -> str | None:
    for key in ("cdx-api", "cdx_api"):
        value = collection.get(key)
        if isinstance(value, str) and allowed_archive_url(value):
            return value
    identifier = collection.get("id")
    if isinstance(identifier, str) and re.fullmatch(r"CC-MAIN-\d{4}-\d{2}", identifier):
        return f"https://index.commoncrawl.org/{identifier}-index"
    return None


def common_crawl_records(
    manuscript: Manuscript,
    timeout: float,
    max_bytes: int,
    attempts: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    collections = common_crawl_collections(timeout, max_bytes, attempts)
    cutoff_digits = manuscript.access_date.strftime("%Y%m%d") + "235959"
    eligible: list[dict[str, Any]] = []
    for collection in collections:
        beginning = parse_capture_datetime(collection.get("from"))
        if beginning is not None and beginning > end_of_access_date(
            manuscript.access_date
        ):
            continue
        eligible.append(collection)
    eligible.sort(key=collection_sort_timestamp, reverse=True)
    records: list[dict[str, Any]] = []
    parsed_original = urlparse(manuscript.original_url)
    base_path = parsed_original.path
    if not base_path.endswith("/"):
        base_path = base_path.rsplit("/", 1)[0] + "/"
    prefix = urlunparse(
        (
            parsed_original.scheme,
            parsed_original.netloc,
            base_path,
            "",
            "",
            "",
        )
    )
    for collection in eligible[:12]:
        endpoint = common_crawl_index_url(collection)
        if not endpoint:
            continue
        params: list[tuple[str, str]] = [
            ("url", prefix),
            ("matchType", "prefix"),
            ("output", "json"),
            ("filter", "status:200"),
            ("filter", "mime:text/html"),
        ]
        query_url = endpoint + "?" + urlencode(params)
        attempt: dict[str, Any] = {
            "provider": "Common Crawl",
            "operation": "CDXJ prefix lookup",
            "collection": collection.get("id") or collection.get("name"),
            "target": prefix,
            "index_url": query_url,
        }
        try:
            response = fetch_archive_url(
                query_url, timeout, min(max_bytes, 20 * 1024 * 1024)
            )
            parsed_records = parse_json_lines(response.body)
            kept = 0
            for record in parsed_records:
                timestamp = str(record.get("timestamp", ""))
                captured = parse_capture_datetime(timestamp)
                record_url = clean_url(str(record.get("url", "")))
                if (
                    captured is None
                    or captured > end_of_access_date(manuscript.access_date)
                    or timestamp > cutoff_digits
                    or not record_url
                    or "wowii" not in record_url.lower()
                ):
                    continue
                record = dict(record)
                record["_collection"] = (
                    collection.get("id") or collection.get("name") or ""
                )
                records.append(record)
                kept += 1
            attempt.update(
                {
                    "status": "success",
                    "records": kept,
                    "partial_recovery_used": response.partial_recovery_used,
                }
            )
        except Exception as exc:
            attempt.update(
                {"status": "failed", "error": f"{type(exc).__name__}: {exc}"}
            )
        attempts.append(attempt)
        if records:
            break
    unique: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for record in records:
        key = (
            str(record.get("timestamp", "")),
            str(record.get("url", "")),
            str(record.get("filename", "")),
            str(record.get("offset", "")),
        )
        unique[key] = record
    return sorted(
        unique.values(),
        key=lambda record: (
            str(record.get("timestamp", "")),
            str(record.get("url", "")),
        ),
        reverse=True,
    )


def acquire_common_crawl(
    manuscript: Manuscript,
    timeout: float,
    max_bytes: int,
    attempts: list[dict[str, Any]],
) -> list[Candidate]:
    records = common_crawl_records(manuscript, timeout, max_bytes, attempts)
    candidates: list[Candidate] = []
    seen_content: set[str] = set()
    fetched_per_original: dict[str, int] = {}
    for record in records:
        timestamp = str(record.get("timestamp", ""))
        captured = parse_capture_datetime(timestamp)
        original = clean_url(str(record.get("url", "")))
        filename = str(record.get("filename", "")).lstrip("/")
        try:
            offset = int(str(record.get("offset", "")))
            length = int(str(record.get("length", "")))
        except ValueError:
            continue
        if captured is None or not original or not filename:
            continue
        count = fetched_per_original.get(original.lower(), 0)
        if count >= 4:
            continue
        fetched_per_original[original.lower()] = count + 1
        warc_url = "https://data.commoncrawl.org/" + quote(
            filename, safe="/._-"
        )
        stable = f"{warc_url}#offset={offset}&length={length}"
        attempt: dict[str, Any] = {
            "provider": "Common Crawl",
            "operation": "WARC range download",
            "capture_timestamp": timestamp,
            "original": original,
            "stable_locator": stable,
            "warc_filename": filename,
            "offset": offset,
            "length": length,
        }
        try:
            response = fetch_common_crawl_range(
                warc_url, offset, length, timeout, max_bytes
            )
            parsed = parse_capture_bytes(
                response.body, "application/warc", filename
            )
            if not parsed.entries:
                attempt.update(
                    {
                        "status": "rejected",
                        "reason": "WARC record did not contain Entry 140 or 141",
                    }
                )
                attempts.append(attempt)
                continue
            digest = hashlib.sha256(response.body).hexdigest()
            if digest in seen_content:
                continue
            seen_content.add(digest)
            candidate = Candidate(
                raw_bytes=response.body,
                parsed=parsed,
                archive_provider="Common Crawl",
                capture_time=captured,
                original_url=original,
                stable_locator=stable,
                source_kind="common_crawl_warc_range",
                acquisition="public_archive_download",
                source_path=None,
                transport_headers=response.headers,
                index_metadata=dict(record),
                integrity_note=(
                    "exact indexed WARC byte range retrieved and length-verified"
                ),
                digest_scope="exact compressed Common Crawl WARC record range bytes",
            )
            candidates.append(candidate)
            attempt.update(
                {
                    "status": "accepted",
                    "entries": sorted(parsed.entries),
                    "byte_length": len(response.body),
                    "sha256": candidate.sha256,
                    "partial_recovery_used": response.partial_recovery_used,
                }
            )
            if set(REQUIRED_ENTRIES).issubset(
                set().union(*(set(value.parsed.entries) for value in candidates))
            ):
                attempts.append(attempt)
                break
        except Exception as exc:
            attempt.update(
                {"status": "failed", "error": f"{type(exc).__name__}: {exc}"}
            )
        attempts.append(attempt)
    return candidates


def normalized_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def walk_metadata_objects(value: Any) -> Iterator[dict[str, Any]]:
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk_metadata_objects(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_metadata_objects(child)


def first_metadata_value(
    metadata: dict[str, Any], names: set[str]
) -> Any:
    normalized_names = {normalized_key(name) for name in names}
    for object_value in walk_metadata_objects(metadata):
        for key, value in object_value.items():
            if (
                normalized_key(str(key)) in normalized_names
                and value is not None
                and value != ""
            ):
                return value
    return None


def safe_read_json(path: Path) -> Any:
    try:
        if path.stat().st_size > 20 * 1024 * 1024:
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None


def metadata_sidecars(source: Path) -> list[Path]:
    paths = [
        Path(str(source) + ".json"),
        Path(str(source) + ".metadata.json"),
        source.with_suffix(".json"),
        source.with_name(source.stem + ".metadata.json"),
        source.parent / "archive_metadata.json",
        source.parent / "metadata.json",
        source.parent / "source_manifest.json",
        source.parent.parent / "archive_metadata.json",
        source.parent.parent / "metadata.json",
        source.parent.parent / "source_manifest.json",
    ]
    return list(dict.fromkeys(path.resolve() for path in paths if path.is_file()))


def metadata_path_match_score(
    object_value: dict[str, Any], source: Path, metadata_path: Path
) -> int:
    score = 0
    source_resolved = source.resolve()
    path_names = {
        "path",
        "source_path",
        "local_path",
        "snapshot_path",
        "local_snapshot_path",
        "filename",
        "file",
    }
    for key, value in object_value.items():
        if normalized_key(str(key)) not in {
            normalized_key(name) for name in path_names
        }:
            continue
        if not isinstance(value, str) or not value:
            continue
        if Path(value).name == source.name:
            score += 20
        value_path = Path(value)
        if not value_path.is_absolute():
            value_path = metadata_path.parent / value_path
        try:
            if value_path.resolve() == source_resolved:
                score += 100
        except OSError:
            pass
    if first_metadata_value(
        object_value,
        {
            "stable_locator",
            "replay_url",
            "archive_url",
            "memento_url",
            "warc_uri",
        },
    ):
        score += 10
    if first_metadata_value(
        object_value,
        {
            "capture_timestamp",
            "timestamp",
            "capture_time",
            "warc_date",
            "memento_datetime",
        },
    ):
        score += 10
    return score


def metadata_for_source(source: Path) -> tuple[dict[str, Any], list[str]]:
    choices: list[tuple[int, dict[str, Any], Path]] = []
    inspected: list[str] = []
    for sidecar in metadata_sidecars(source):
        payload = safe_read_json(sidecar)
        if payload is None:
            continue
        inspected.append(str(sidecar))
        for object_value in walk_metadata_objects(payload):
            score = metadata_path_match_score(object_value, source, sidecar)
            if sidecar.name in {
                source.name + ".json",
                source.name + ".metadata.json",
                source.stem + ".metadata.json",
            }:
                score += 50
            choices.append((score, object_value, sidecar))
    if not choices:
        return {}, inspected
    choices.sort(key=lambda item: (-item[0], str(item[2])))
    return dict(choices[0][1]), inspected


def embedded_archive_details(raw: bytes) -> tuple[str | None, datetime | None, str | None]:
    preview = raw[: min(len(raw), 2 * 1024 * 1024)].decode(
        "latin-1", errors="ignore"
    )
    replay_match = re.search(
        r"https?://(?:www\.)?web\.archive\.org/web/"
        r"\d{14}(?:[a-z_]+)?/https?://[^\s\"'<>]+",
        preview,
        re.IGNORECASE,
    )
    if replay_match:
        locator = html.unescape(replay_match.group(0)).rstrip(".,;)")
        timestamp, original = wayback_locator_parts(locator)
        return locator, timestamp, original
    timestamp_match = re.search(
        r"(?:wbinfo\.timestamp|capture_timestamp|timestamp)"
        r"\s*[:=]\s*[\"'](\d{14})[\"']",
        preview,
        re.IGNORECASE,
    )
    timestamp = (
        parse_capture_datetime(timestamp_match.group(1))
        if timestamp_match
        else None
    )
    return None, timestamp, None


def url_same_wowii_scope(candidate_url: str, cited_url: str) -> bool:
    candidate = urlparse(candidate_url)
    cited = urlparse(cited_url)
    candidate_host = (candidate.hostname or "").lower()
    cited_host = (cited.hostname or "").lower()
    if candidate_host != cited_host:
        return False
    candidate_path = candidate.path.lower().rstrip("/")
    cited_path = cited.path.lower().rstrip("/")
    return candidate_path.startswith(cited_path) or cited_path.startswith(
        candidate_path
    )


def capture_paths(
    project_root: Path,
    output_root: Path,
    explicit_paths: Iterable[Path],
) -> list[Path]:
    paths: list[Path] = []
    for explicit in explicit_paths:
        resolved = explicit.resolve()
        if not resolved.is_file():
            raise EvidenceError(f"Specified local capture does not exist: {explicit}")
        paths.append(resolved)
    environment_paths = os.environ.get("WOWII_CAPTURE", "")
    if environment_paths:
        for value in environment_paths.split(os.pathsep):
            if value.strip():
                path = Path(value.strip()).resolve()
                if path.is_file():
                    paths.append(path)
    for root in dict.fromkeys([project_root.resolve(), output_root.resolve()]):
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            try:
                relative = path.relative_to(root)
            except ValueError:
                continue
            lowered_parts = {part.lower() for part in relative.parts}
            if lowered_parts.intersection(
                {".git", "__pycache__", "node_modules", "submission_package"}
            ):
                continue
            lowered_name = path.name.lower()
            suffix = path.suffix.lower()
            is_warc_gz = lowered_name.endswith(".warc.gz")
            if suffix not in CAPTURE_SUFFIXES and not is_warc_gz:
                continue
            relative_text = relative.as_posix().lower()
            likely = (
                suffix in {".html", ".htm", ".xhtml", ".mhtml", ".mht", ".warc"}
                or is_warc_gz
                or any(
                    token in relative_text
                    for token in ("wowii", "capture", "snapshot", "source_snapshot")
                )
            )
            if not likely:
                continue
            try:
                if path.stat().st_size <= 0 or path.stat().st_size > MAX_CAPTURE_BYTES:
                    continue
            except OSError:
                continue
            paths.append(path.resolve())
            if len(paths) >= 600:
                break
    return list(dict.fromkeys(paths))


def local_candidate_from_path(
    source: Path,
    manuscript: Manuscript,
    project_root: Path,
) -> tuple[Candidate | None, dict[str, Any]]:
    inspection: dict[str, Any] = {
        "source": relative_to_project(source, project_root),
        "accepted": False,
    }
    try:
        raw = source.read_bytes()
    except OSError as exc:
        inspection["reason"] = f"could not read file: {exc}"
        return None, inspection
    metadata, sidecars = metadata_for_source(source)
    inspection["metadata_files_inspected"] = sidecars
    warc_headers: dict[str, str] = {}
    http_headers: dict[str, str] = {}
    try:
        if (
            source.name.lower().endswith((".warc", ".warc.gz"))
            or raw.startswith(b"WARC/")
        ):
            _, warc_headers, http_headers = extract_warc_payload(raw)
    except EvidenceError as exc:
        inspection["warc_parse_warning"] = str(exc)
    locator_value = first_metadata_value(
        metadata,
        {
            "stable_locator",
            "replay_url",
            "archive_url",
            "memento_url",
            "warc_uri",
            "warc_url",
        },
    )
    locator = str(locator_value).strip() if locator_value is not None else ""
    timestamp_value = first_metadata_value(
        metadata,
        {
            "capture_timestamp",
            "timestamp",
            "capture_time",
            "capture_date",
            "warc_date",
            "memento_datetime",
            "memento-datetime",
        },
    )
    captured = parse_capture_datetime(timestamp_value)
    original_value = first_metadata_value(
        metadata,
        {
            "original_url",
            "target_url",
            "warc_target_uri",
            "url",
            "original",
        },
    )
    original = clean_url(str(original_value)) if original_value is not None else ""
    embedded_locator, embedded_time, embedded_original = embedded_archive_details(raw)
    if not locator and embedded_locator:
        locator = embedded_locator
    locator_time, locator_original = wayback_locator_parts(locator)
    if captured is None:
        captured = (
            locator_time
            or embedded_time
            or parse_capture_datetime(header_value(warc_headers, "WARC-Date"))
        )
    if not original:
        original = (
            locator_original
            or embedded_original
            or clean_url(header_value(warc_headers, "WARC-Target-URI"))
        )
    provider_value = first_metadata_value(
        metadata, {"archive_provider", "provider"}
    )
    provider = (
        str(provider_value).strip()
        if provider_value is not None
        else provider_from_locator(locator) or ""
    )
    if provider.lower() in {"wayback", "wayback machine", "internetarchive"}:
        provider = "Internet Archive"
    if not captured:
        inspection["reason"] = "no independently recorded capture timestamp"
        return None, inspection
    inspection["capture_timestamp"] = iso_timestamp(captured)
    if captured > end_of_access_date(manuscript.access_date):
        inspection["reason"] = "capture is after the cited access-date cutoff"
        return None, inspection
    if not stable_locator_is_qualified(locator, metadata):
        inspection["reason"] = (
            "no qualified Internet Archive replay or Common Crawl WARC locator"
        )
        return None, inspection
    if not provider:
        provider = provider_from_locator(locator) or ""
    if provider not in {"Internet Archive", "Common Crawl"}:
        inspection["reason"] = "archive provider is not Internet Archive or Common Crawl"
        return None, inspection
    if not original or not url_same_wowii_scope(original, manuscript.original_url):
        inspection["reason"] = "capture target does not match the cited WOWII URL scope"
        return None, inspection
    content_type_value = first_metadata_value(
        metadata, {"content_type", "mime", "mimetype"}
    )
    content_type = (
        str(content_type_value)
        if content_type_value is not None
        else header_value(http_headers, "Content-Type")
    )
    try:
        parsed = parse_capture_bytes(raw, content_type, source.name)
    except Exception as exc:
        inspection["reason"] = f"capture parse failed: {type(exc).__name__}: {exc}"
        return None, inspection
    if not parsed.entries:
        inspection["reason"] = "capture contains neither numbered entry"
        return None, inspection
    parsed.warc_headers.update(warc_headers)
    parsed.http_headers.update(http_headers)
    candidate = Candidate(
        raw_bytes=raw,
        parsed=parsed,
        archive_provider=provider,
        capture_time=captured,
        original_url=original,
        stable_locator=locator,
        source_kind="local_capture",
        acquisition="existing_local_capture",
        source_path=relative_to_project(source, project_root),
        transport_headers=[],
        index_metadata={
            "local_sidecars": sidecars,
            "warc_headers": warc_headers,
            "metadata": metadata,
        },
        integrity_note="digest calculated from the exact existing local bytes during this run",
        digest_scope="exact bytes read from the existing local capture",
    )
    inspection.update(
        {
            "accepted": True,
            "archive_provider": provider,
            "stable_locator": locator,
            "entries": sorted(parsed.entries),
            "byte_length": len(raw),
            "sha256": candidate.sha256,
        }
    )
    return candidate, inspection


def acquire_local_candidates(
    manuscript: Manuscript,
    project_root: Path,
    output_root: Path,
    explicit_paths: Iterable[Path],
) -> tuple[list[Candidate], list[dict[str, Any]]]:
    candidates: list[Candidate] = []
    inspections: list[dict[str, Any]] = []
    seen: set[str] = set()
    for path in capture_paths(project_root, output_root, explicit_paths):
        candidate, inspection = local_candidate_from_path(
            path, manuscript, project_root
        )
        inspections.append(inspection)
        if candidate is None:
            continue
        key = (
            candidate.sha256
            + "|"
            + iso_timestamp(candidate.capture_time)
            + "|"
            + candidate.stable_locator
        )
        if key in seen:
            continue
        seen.add(key)
        candidates.append(candidate)
    candidates.sort(
        key=lambda candidate: (
            0 if candidate.archive_provider == "Internet Archive" else 1,
            -candidate.capture_time.timestamp(),
            candidate.stable_locator,
        )
    )
    return candidates, inspections


def candidate_rank(candidate: Candidate) -> tuple[int, float, int, str]:
    provider_rank = 0 if candidate.archive_provider == "Internet Archive" else 1
    local_rank = 0 if candidate.acquisition == "existing_local_capture" else 1
    return (
        provider_rank,
        -candidate.capture_time.timestamp(),
        local_rank,
        candidate.stable_locator,
    )


def select_entry_sources(
    candidates: Iterable[Candidate],
) -> dict[int, Candidate]:
    selected: dict[int, Candidate] = {}
    ordered = sorted(candidates, key=candidate_rank)
    for entry in REQUIRED_ENTRIES:
        for candidate in ordered:
            if entry in candidate.parsed.entries:
                selected[entry] = candidate
                break
    return selected


def build_validation_checks(
    manuscript: Manuscript,
    selected: dict[int, Candidate],
) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    for entry in REQUIRED_ENTRIES:
        claim = manuscript.claims[entry]
        candidate = selected.get(entry)
        extracted = candidate.parsed.entries.get(entry) if candidate else None
        common = {
            "entry": entry,
            "qualifying_dated_archive": candidate is not None,
            "archive_provider": candidate.archive_provider if candidate else "",
            "capture_timestamp": (
                iso_timestamp(candidate.capture_time) if candidate else ""
            ),
            "stable_locator": candidate.stable_locator if candidate else "",
            "sha256": candidate.sha256 if candidate else "",
        }
        if candidate is None or extracted is None:
            reason = "no qualifying dated archive record supplied this field"
            for field_name, manuscript_value in (
                ("number", str(claim.number)),
                ("hypothesis", claim.hypothesis),
                ("formula", claim.formula),
            ):
                checks.append(
                    {
                        **common,
                        "field": field_name,
                        "manuscript_value": manuscript_value,
                        "archive_value": "",
                        "normalized_manuscript": (
                            str(claim.number)
                            if field_name == "number"
                            else (
                                ",".join(
                                    sorted(hypothesis_features(claim.hypothesis))
                                )
                                if field_name == "hypothesis"
                                else " | ".join(
                                    normalize_formula(value)
                                    for value in claim.formula_alternatives
                                )
                            )
                        ),
                        "normalized_archive": "",
                        "field_match": False,
                        "passed": False,
                        "reason": reason,
                    }
                )
            continue
        number_match = extracted.number == claim.number
        checks.append(
            {
                **common,
                "field": "number",
                "manuscript_value": str(claim.number),
                "archive_value": str(extracted.number),
                "normalized_manuscript": str(claim.number),
                "normalized_archive": str(extracted.number),
                "field_match": number_match,
                "passed": number_match,
                "reason": (
                    "exact numbered entry label"
                    if number_match
                    else "numbered entry label differs"
                ),
            }
        )
        hypothesis_match, normalized_manuscript, normalized_archive, reason = (
            compare_hypothesis(
                entry,
                claim.hypothesis,
                extracted.hypothesis,
                extracted.formula,
            )
        )
        checks.append(
            {
                **common,
                "field": "hypothesis",
                "manuscript_value": claim.hypothesis,
                "archive_value": extracted.hypothesis,
                "normalized_manuscript": normalized_manuscript,
                "normalized_archive": normalized_archive,
                "field_match": hypothesis_match,
                "passed": hypothesis_match,
                "reason": reason,
            }
        )
        formula_match, normalized_manuscript, normalized_archive, reason = (
            compare_formula(
                entry, claim.formula_alternatives, extracted.formula
            )
        )
        checks.append(
            {
                **common,
                "field": "formula",
                "manuscript_value": claim.formula,
                "archive_value": extracted.formula,
                "normalized_manuscript": normalized_manuscript,
                "normalized_archive": normalized_archive,
                "field_match": formula_match,
                "passed": formula_match,
                "reason": reason,
            }
        )
    return checks


def checks_passed(checks: Iterable[dict[str, Any]]) -> int:
    return sum(bool(check.get("passed")) for check in checks)


def candidate_extension(candidate: Candidate) -> str:
    if candidate.source_kind == "common_crawl_warc_range":
        return ".warc.gz"
    content_type = candidate.parsed.content_type.lower()
    if "pdf" in content_type or candidate.raw_bytes.startswith(b"%PDF"):
        return ".pdf"
    if (
        "html" in content_type
        or b"<html" in candidate.raw_bytes[:10000].lower()
        or b"<table" in candidate.raw_bytes[:10000].lower()
    ):
        return ".html"
    if candidate.raw_bytes.startswith(b"WARC/"):
        return ".warc"
    if candidate.raw_bytes.startswith(b"\x1f\x8b"):
        return ".gz"
    return ".bin"


def preserve_selected_sources(
    selected: dict[int, Candidate], archive_root: Path
) -> list[Candidate]:
    source_directory = archive_root / "source_snapshot"
    source_directory.mkdir(parents=True, exist_ok=True)
    unique: list[Candidate] = []
    seen: set[str] = set()
    for entry in REQUIRED_ENTRIES:
        candidate = selected.get(entry)
        if candidate is None or candidate.sha256 in seen:
            continue
        seen.add(candidate.sha256)
        unique.append(candidate)
    for index, candidate in enumerate(unique, start=1):
        supported = [
            str(entry)
            for entry, source in selected.items()
            if source.sha256 == candidate.sha256
        ]
        provider_slug = (
            "internet_archive"
            if candidate.archive_provider == "Internet Archive"
            else "common_crawl"
        )
        timestamp = candidate.capture_time.strftime("%Y%m%d%H%M%S")
        name = (
            f"{index:02d}_entries_{'_'.join(supported)}_"
            f"{provider_slug}_{timestamp}_{candidate.sha256[:12]}"
            f"{candidate_extension(candidate)}"
        )
        destination = source_directory / name
        atomic_write_bytes(destination, candidate.raw_bytes)
        written_digest = hashlib.sha256(destination.read_bytes()).hexdigest()
        if written_digest != candidate.sha256:
            raise EvidenceError(
                f"Digest verification failed after preserving {destination}."
            )
        candidate.local_snapshot_path = (
            Path("source_snapshot") / destination.name
        ).as_posix()
    return unique


def transport_headers_payload(
    headers: list[tuple[str, str]]
) -> list[dict[str, str]]:
    return [{"name": name, "value": value} for name, value in headers]


def capture_metadata_record(
    candidate: Candidate, manuscript: Manuscript, selected: dict[int, Candidate]
) -> dict[str, Any]:
    cutoff = end_of_access_date(manuscript.access_date)
    seconds = int((cutoff - candidate.capture_time).total_seconds())
    supports = sorted(
        entry
        for entry, source in selected.items()
        if source.sha256 == candidate.sha256
    )
    return {
        "archive_provider": candidate.archive_provider,
        "source_kind": candidate.source_kind,
        "acquisition": candidate.acquisition,
        "original_url": candidate.original_url,
        "capture_timestamp": iso_timestamp(candidate.capture_time),
        "cited_access_date": manuscript.access_date.isoformat(),
        "access_date_cutoff_utc": iso_timestamp(cutoff),
        "temporal_relation": "at_or_before_access_date",
        "seconds_before_access_date_cutoff": seconds,
        "temporal_distance_days": round(seconds / 86400, 6),
        "calendar_days_before_access_date": (
            manuscript.access_date - candidate.capture_time.date()
        ).days,
        "stable_locator": candidate.stable_locator,
        "stable_locator_kind": (
            "internet_archive_replay"
            if candidate.archive_provider == "Internet Archive"
            else "common_crawl_warc_range"
        ),
        "local_snapshot_path": candidate.local_snapshot_path,
        "source_path_before_preservation": candidate.source_path,
        "byte_length": len(candidate.raw_bytes),
        "sha256": candidate.sha256,
        "digest_scope": candidate.digest_scope,
        "integrity_note": candidate.integrity_note,
        "content_type": candidate.parsed.content_type,
        "http_metadata": candidate.parsed.http_headers,
        "warc_metadata": candidate.parsed.warc_headers,
        "retrieval_transport_headers": transport_headers_payload(
            candidate.transport_headers
        ),
        "archive_index_metadata": candidate.index_metadata,
        "parse_notes": candidate.parsed.parse_notes,
        "supports_entries": supports,
    }


def archive_metadata_payload(
    manuscript: Manuscript,
    selected: dict[int, Candidate],
    preserved: list[Candidate],
    success: bool,
    error: str | None = None,
) -> dict[str, Any]:
    captures = [
        capture_metadata_record(candidate, manuscript, selected)
        for candidate in preserved
    ]
    entry_sources: dict[str, Any] = {}
    for entry, candidate in selected.items():
        entry_sources[str(entry)] = {
            "archive_provider": candidate.archive_provider,
            "capture_timestamp": iso_timestamp(candidate.capture_time),
            "stable_locator": candidate.stable_locator,
            "local_snapshot_path": candidate.local_snapshot_path,
            "sha256": candidate.sha256,
        }
    primary = selected.get(140) or selected.get(141)
    cutoff = end_of_access_date(manuscript.access_date)
    payload: dict[str, Any] = {
        "schema_version": "wowii.archive_metadata.v1",
        "status": "success" if success else "failed",
        "original_url": manuscript.original_url,
        "original_url_manuscript_source": relative_to_project(
            manuscript.original_url_source, manuscript.project_root
        ),
        "cited_access_date": manuscript.access_date.isoformat(),
        "access_date_cutoff_utc": iso_timestamp(cutoff),
        "access_date_manuscript_source": relative_to_project(
            manuscript.access_date_source, manuscript.project_root
        ),
        "access_date_evidence": manuscript.access_date_evidence,
        "archive_provider": primary.archive_provider if primary else None,
        "capture_timestamp": (
            iso_timestamp(primary.capture_time) if primary else None
        ),
        "temporal_distance_days": (
            round((cutoff - primary.capture_time).total_seconds() / 86400, 6)
            if primary
            else None
        ),
        "stable_locator": primary.stable_locator if primary else None,
        "http_metadata": primary.parsed.http_headers if primary else None,
        "sha256": primary.sha256 if primary else None,
        "digest_scope": "exact preserved raw response bytes",
        "captures": captures,
        "entry_sources": entry_sources,
        "no_live_page_used": True,
        "network_policy": (
            "Only Internet Archive and Common Crawl index/replay/WARC endpoints "
            "were eligible. The original mutable webpage was never requested."
        ),
    }
    if error:
        payload["error"] = error
    return payload


VALIDATION_COLUMNS = [
    "entry",
    "field",
    "manuscript_value",
    "archive_value",
    "normalized_manuscript",
    "normalized_archive",
    "field_match",
    "qualifying_dated_archive",
    "passed",
    "reason",
    "archive_provider",
    "capture_timestamp",
    "stable_locator",
    "sha256",
]


def write_validation_csv(path: Path, checks: list[dict[str, Any]]) -> None:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=VALIDATION_COLUMNS, extrasaction="ignore")
    writer.writeheader()
    for check in checks:
        writer.writerow(check)
    atomic_write_text(path, output.getvalue())


def validation_json_payload(
    manuscript: Manuscript, checks: list[dict[str, Any]], success: bool
) -> dict[str, Any]:
    return {
        "schema_version": "wowii.entry_validation.v1",
        "status": "success" if success else "failed",
        "original_url": manuscript.original_url,
        "cited_access_date": manuscript.access_date.isoformat(),
        "checks_total": 6,
        "checks_passed": checks_passed(checks),
        "all_passed": success,
        "comparison_policy": {
            "number": "exact numbered label",
            "hypothesis": (
                "normalized simple/connected graph conditions; finite is a "
                "manuscript convention and cyclicity may be implicit in the "
                "archived girth formulation"
            ),
            "formula": (
                "normalized mathematical structure, treating L(G) as maximum "
                "local independence and the half-girth and integer ceiling forms "
                "as equivalent on the stated cyclic domain"
            ),
        },
        "manuscript_claims": {
            str(entry): {
                "number": claim.number,
                "hypothesis": claim.hypothesis,
                "hypothesis_features": sorted(
                    hypothesis_features(claim.hypothesis)
                ),
                "formula": claim.formula,
                "formula_alternatives": claim.formula_alternatives,
                "source_file": claim.source_file,
                "evidence": claim.evidence,
            }
            for entry, claim in manuscript.claims.items()
        },
        "checks": checks,
    }


def bib_escape(value: str) -> str:
    replacements = {
        "&": r"\&",
        "%": r"\%",
        "#": r"\#",
        "_": r"\_",
    }
    output = value
    for old, new in replacements.items():
        output = output.replace(old, new)
    return output


def build_stable_citation(
    manuscript: Manuscript,
    selected: dict[int, Candidate],
) -> tuple[str, str]:
    unique: list[Candidate] = []
    seen: set[str] = set()
    for entry in REQUIRED_ENTRIES:
        candidate = selected[entry]
        key = candidate.sha256 + "|" + candidate.stable_locator
        if key not in seen:
            seen.add(key)
            unique.append(candidate)
    archive_descriptions = []
    locator_values = []
    digest_values = []
    for candidate in unique:
        archive_descriptions.append(
            f"{candidate.archive_provider} capture "
            f"{candidate.capture_time.strftime('%Y-%m-%d %H:%M:%S UTC')}"
        )
        locator_values.append(r"\url{" + candidate.stable_locator + "}")
        digest_values.append(candidate.sha256)
    note = (
        "Entries 140 and 141; "
        + "; ".join(archive_descriptions)
        + "; cited access date "
        + manuscript.access_date.isoformat()
        + "; SHA-256 "
        + ", ".join(digest_values)
    )
    howpublished = "; ".join(locator_values)
    bib = (
        "@misc{delavina2018wowii,\n"
        "  author = {DeLaVi{\\~n}a, Ermelinda},\n"
        "  title = {Written on the Wall II: Entries 140 and 141},\n"
        "  year = {2018},\n"
        f"  howpublished = {{{howpublished}}},\n"
        f"  note = {{{bib_escape(note)}}}\n"
        "}\n"
    )
    text_parts = [
        "DeLaViña, Ermelinda. Written on the Wall II, Entries 140 and 141."
    ]
    for candidate in unique:
        text_parts.append(
            f"Archived by {candidate.archive_provider} on "
            f"{candidate.capture_time.strftime('%Y-%m-%d at %H:%M:%S UTC')}: "
            f"{candidate.stable_locator}."
        )
        text_parts.append(
            f"Preserved-response SHA-256: {candidate.sha256}."
        )
    text_parts.append(
        f"Historical version cited as accessed {manuscript.access_date.isoformat()}."
    )
    text_parts.append(f"Original URL: {manuscript.original_url}.")
    return bib, " ".join(text_parts) + "\n"


def bib_entry_span(text: str, key: str) -> tuple[int, int] | None:
    match = re.search(
        rf"@\w+\s*\{{\s*{re.escape(key)}\s*,", text, re.IGNORECASE
    )
    if not match:
        return None
    depth = 0
    in_quote = False
    escaped = False
    opening = text.find("{", match.start())
    if opening < 0:
        return None
    for position in range(opening, len(text)):
        character = text[position]
        if escaped:
            escaped = False
            continue
        if character == "\\":
            escaped = True
            continue
        if character == '"':
            in_quote = not in_quote
        if in_quote:
            continue
        if character == "{":
            depth += 1
        elif character == "}":
            depth -= 1
            if depth == 0:
                end = position + 1
                if end < len(text) and text[end] == "\n":
                    end += 1
                return match.start(), end
    return None


def unified_file_diff(
    original: str,
    updated: str,
    relative_path: str,
) -> str:
    if original == updated:
        return ""
    return "".join(
        difflib.unified_diff(
            original.splitlines(keepends=True),
            updated.splitlines(keepends=True),
            fromfile=f"a/{relative_path}",
            tofile=f"b/{relative_path}",
        )
    )


def build_citation_patch(manuscript: Manuscript, citation_bib: str) -> str:
    path = manuscript.original_url_source
    original = manuscript.files.get(path)
    if original is None:
        return ""
    span = bib_entry_span(original, "delavina2018wowii")
    if span is None:
        updated = original.rstrip() + "\n\n" + citation_bib
    else:
        updated = original[: span[0]] + citation_bib + original[span[1] :]
    return unified_file_diff(
        original,
        updated,
        relative_to_project(path, manuscript.project_root),
    )


def remove_unsupported_claims(text: str, path: Path) -> str:
    updated = text
    updated = re.sub(
        r"(?is)The labels in this section refer to Entries 140 and 141.*?"
        r"mutable site\.\s*\n\s*\n",
        (
            "The following mathematical consequences are retained without "
            "numbered historical attribution because no qualifying dated "
            "archive was available to verify the former WOWII labels.\n\n"
        ),
        updated,
    )
    updated = re.sub(
        r"(?is)The historical source used here is the version of the online "
        r"Written on the\s+Wall II list.*?(?=\n\s*\n)",
        (
            "The former entry-specific historical transcription has been "
            "removed pending a qualifying dated archival source."
        ),
        updated,
    )
    updated = re.sub(
        r"(?is)\\begin\{remark\}\[Original wording and domain\]"
        r".*?\\end\{remark\}\s*",
        "",
        updated,
    )
    updated = re.sub(
        r"(?i)(Star form)\s*;\s*WOWII\s+(?:Conjecture|Entry)\s*140",
        r"\1",
        updated,
    )
    updated = re.sub(
        r"(?i)(Ceiling girth form)\s*;\s*WOWII\s+"
        r"(?:Conjecture|Entry)\s*141",
        r"\1",
        updated,
    )
    updated = re.sub(
        r"(?i)\b(?:dated\s+)?WOWII\s+(?:Conjecture\s+|Entry\s+)?140\b",
        "the source-unattributed star-bound statement",
        updated,
    )
    updated = re.sub(
        r"(?i)\b(?:dated\s+)?WOWII\s+(?:Conjecture\s+|Entry\s+)?141\b",
        "the source-unattributed half-girth statement",
        updated,
    )
    updated = updated.replace(
        r"\citep{delavina2005graffiti,delavina2018wowii}",
        r"\citep{delavina2005graffiti}",
    )
    updated = updated.replace(r"\citep{delavina2018wowii}", "")
    updated = updated.replace(r"\cite{delavina2018wowii}", "")
    if path.name.lower() == "references.bib":
        span = bib_entry_span(updated, "delavina2018wowii")
        if span is not None:
            updated = updated[: span[0]] + updated[span[1] :]
    return updated


def fallback_claim_removal_patch(error: str) -> str:
    content = (
        "The numbered WOWII claims for Entries 140 and 141 must be removed "
        "from the manuscript until a qualifying dated archival source is "
        "available.\n\n"
        f"Validation blocker: {error}\n"
    )
    return "".join(
        difflib.unified_diff(
            [],
            content.splitlines(keepends=True),
            fromfile="/dev/null",
            tofile="b/WOWII_CLAIM_REMOVAL_REQUIRED.txt",
        )
    )


def build_claim_removal_patch(manuscript: Manuscript, error: str) -> str:
    diffs: list[str] = []
    for path, original in sorted(
        manuscript.files.items(), key=lambda item: str(item[0])
    ):
        relative = relative_to_project(path, manuscript.project_root)
        if not (
            relative.startswith("writing/paper/")
            or path.name.lower() == "references.bib"
        ):
            continue
        if not re.search(
            r"(?:WOWII|Written on the Wall).{0,80}(?:140|141)|"
            r"(?:140|141).{0,80}(?:WOWII|Written on the Wall)",
            original,
            re.IGNORECASE | re.DOTALL,
        ) and "delavina2018wowii" not in original:
            continue
        updated = remove_unsupported_claims(original, path)
        diff = unified_file_diff(original, updated, relative)
        if diff:
            diffs.append(diff)
    return "".join(diffs) or fallback_claim_removal_patch(error)


def diagnostic_payload(
    success: bool,
    checks: list[dict[str, Any]],
    attempts: list[dict[str, Any]],
    local_inspections: list[dict[str, Any]],
    offline: bool,
) -> dict[str, Any]:
    failed = [
        {
            "entry": check.get("entry"),
            "field": check.get("field"),
            "reason": check.get("reason"),
        }
        for check in checks
        if not check.get("passed")
    ]
    missing_entries = sorted(
        {
            int(check["entry"])
            for check in checks
            if not check.get("qualifying_dated_archive")
        }
    )
    return {
        "schema_version": "wowii.archive_diagnostic.v1",
        "status": "success" if success else "failed",
        "no_live_page_used": True,
        "offline_mode": offline,
        "local_capture_inspection": local_inspections,
        "archive_attempts": attempts,
        "failed_checks": failed,
        "missing_entries": missing_entries,
        "disallowed_evidence": [
            "undated local files",
            "captures after the cited access date",
            "the current mutable source webpage",
            "manuscript-derived notes without archived source bytes",
            "truncated or length-mismatched HTTP responses",
        ],
        "recommended_action": (
            "Use the generated stable archival citation."
            if success
            else "Apply claim_removal.patch unless a qualifying dated capture can be supplied."
        ),
    }


def contradiction_seed(
    checks: list[dict[str, Any]],
    selected: dict[int, Candidate],
) -> dict[str, Any] | None:
    mismatches = [
        check
        for check in checks
        if check.get("qualifying_dated_archive")
        and check.get("field") in {"hypothesis", "formula"}
        and not check.get("field_match")
    ]
    if not mismatches:
        return None
    mismatch_text = "; ".join(
        f"Entry {check['entry']} {check['field']}: {check['reason']}"
        for check in mismatches
    )
    evidence_paths = [
        "wowii_archive/archive_metadata.json",
        "wowii_archive/entry_validation.json",
    ]
    evidence_paths.extend(
        "wowii_archive/" + candidate.local_snapshot_path
        for candidate in dict.fromkeys(selected.values())
        if candidate.local_snapshot_path
    )
    return {
        "title": "Dated WOWII capture contradicts the manuscript transcription",
        "summary": (
            "A qualifying capture at or before the cited access date was found, "
            f"but one or more substantive fields did not match: {mismatch_text}"
        ),
        "seed_type": "source_contradiction",
        "trigger": mismatch_text,
        "follow_up_questions": [
            "Did the WOWII entry change between archived captures?",
            "Does another independently preserved capture resolve the discrepancy?",
            "Should the manuscript state the archived wording rather than an equivalent reformulation?",
        ],
        "tags": [
            "WOWII",
            "provenance",
            "historical-source",
            "graph-theory",
            "contradiction",
        ],
        "confidence": "high",
        "evidence_paths": list(dict.fromkeys(evidence_paths)),
    }


def output_paths() -> dict[str, str]:
    return {
        "source_snapshot": "wowii_archive/source_snapshot",
        "archive_metadata": "wowii_archive/archive_metadata.json",
        "entry_validation_csv": "wowii_archive/entry_validation.csv",
        "entry_validation_json": "wowii_archive/entry_validation.json",
        "stable_citation_bib": "wowii_archive/stable_citation.bib",
        "stable_citation_txt": "wowii_archive/stable_citation.txt",
        "diagnostic_report": "wowii_archive/diagnostic_report.json",
        "claim_removal_patch": "wowii_archive/claim_removal.patch",
        "wowii_citation_patch": "wowii_archive/wowii_citation.patch",
    }


def base_results(
    started_at: str,
    output_root: Path,
    project_root: Path | None,
    manuscript: Manuscript | None,
) -> dict[str, Any]:
    return {
        "schema_version": "wowii.archive_task_results.v1",
        "started_at": started_at,
        "completed_at": utc_now(),
        "project_root": str(project_root) if project_root else None,
        "output_root": str(output_root),
        "original_url": manuscript.original_url if manuscript else None,
        "cited_access_date": (
            manuscript.access_date.isoformat() if manuscript else None
        ),
        "no_live_page_used": True,
        "outputs": output_paths(),
    }


def failure_checks(error: str) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    for entry in REQUIRED_ENTRIES:
        for field_name in ("number", "hypothesis", "formula"):
            checks.append(
                {
                    "entry": entry,
                    "field": field_name,
                    "manuscript_value": "",
                    "archive_value": "",
                    "normalized_manuscript": "",
                    "normalized_archive": "",
                    "field_match": False,
                    "qualifying_dated_archive": False,
                    "passed": False,
                    "reason": error,
                    "archive_provider": "",
                    "capture_timestamp": "",
                    "stable_locator": "",
                    "sha256": "",
                }
            )
    return checks


def emit_unexpected_failure(
    output_root: Path,
    started_at: str,
    project_root: Path | None,
    manuscript: Manuscript | None,
    error: str,
) -> int:
    try:
        archive_root = output_root / "wowii_archive"
        (archive_root / "source_snapshot").mkdir(parents=True, exist_ok=True)
        checks = failure_checks(error)
        write_validation_csv(archive_root / "entry_validation.csv", checks)
        validation: dict[str, Any] = {
            "schema_version": "wowii.entry_validation.v1",
            "status": "failed",
            "checks_total": 6,
            "checks_passed": 0,
            "all_passed": False,
            "checks": checks,
            "error": error,
        }
        if manuscript:
            validation.update(
                {
                    "original_url": manuscript.original_url,
                    "cited_access_date": manuscript.access_date.isoformat(),
                }
            )
        write_json(archive_root / "entry_validation.json", validation)
        metadata = {
            "schema_version": "wowii.archive_metadata.v1",
            "status": "failed",
            "original_url": manuscript.original_url if manuscript else None,
            "cited_access_date": (
                manuscript.access_date.isoformat() if manuscript else None
            ),
            "archive_provider": None,
            "capture_timestamp": None,
            "temporal_distance_days": None,
            "stable_locator": None,
            "http_metadata": None,
            "sha256": None,
            "captures": [],
            "no_live_page_used": True,
            "error": error,
        }
        write_json(archive_root / "archive_metadata.json", metadata)
        write_json(
            archive_root / "diagnostic_report.json",
            {
                "schema_version": "wowii.archive_diagnostic.v1",
                "status": "failed",
                "no_live_page_used": True,
                "error": error,
                "recommended_action": (
                    "Apply claim_removal.patch unless a qualifying dated "
                    "capture can be supplied."
                ),
            },
        )
        patch = (
            build_claim_removal_patch(manuscript, error)
            if manuscript
            else fallback_claim_removal_patch(error)
        )
        atomic_write_text(archive_root / "claim_removal.patch", patch)
        atomic_write_text(archive_root / "wowii_citation.patch", patch)
        atomic_write_text(
            archive_root / "stable_citation.bib",
            "% No archival citation generated because validation failed.\n",
        )
        atomic_write_text(
            archive_root / "stable_citation.txt",
            (
                "No archival citation generated because no qualifying dated "
                "archive source supported all six required field checks. The "
                "mutable current webpage was not used as historical evidence.\n"
            ),
        )
        results = base_results(
            started_at, output_root, project_root, manuscript
        )
        results.update(
            {
                "status": "failed",
                "success": False,
                "exit_code": 2,
                "checks_total": 6,
                "checks_passed": 0,
                "entry_coverage": 0,
                "stable_locator_coverage": 0,
                "source_snapshot_count": 0,
                "archive_providers": [],
                "sha256_digests": [],
                "research_seed_created": False,
                "error": error,
            }
        )
        write_json(output_root / "results.json", results)
    except Exception as write_error:
        safe_print(
            f"ERROR: {error}; additionally failed to write diagnostics: "
            f"{type(write_error).__name__}: {write_error}"
        )
        return 1
    safe_print(f"ERROR: {error}")
    return 2