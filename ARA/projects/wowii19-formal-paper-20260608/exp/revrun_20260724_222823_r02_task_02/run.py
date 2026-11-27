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

import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Iterable


SCRIPT_PATH = Path(__file__).resolve()
OUTPUT_ROOT = SCRIPT_PATH.parent
PRIOR_DIR = OUTPUT_ROOT / "prior_work"
API_DIR = PRIOR_DIR / "api"
MAX_TEXT_BYTES = 25_000_000
MAX_PDF_BYTES = 64_000_000
HTTP_TIMEOUT_SECONDS = 20
USER_AGENT = "wowii19-prior-work-audit/1.0 (Crossref/OpenAlex metadata audit)"
DECISIONS = {"yes", "no", "unclear"}
TARGET_TERMS = (
    "diameter",
    "local independence",
    "neighborhood independence",
    "induced bipartite",
    "maximum order",
    "wowii",
)
STOPWORDS = {
    "a",
    "an",
    "and",
    "of",
    "on",
    "the",
    "to",
    "in",
    "for",
    "some",
    "with",
    "from",
}


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_text(path: Path, limit: int = MAX_TEXT_BYTES) -> str:
    with path.open("rb") as handle:
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"text file exceeds {limit} bytes: {path}")
    return data.decode("utf-8", errors="replace")


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        temporary.replace(path)
    finally:
        if temporary.exists():
            temporary.unlink()


def atomic_write_json(path: Path, value: Any) -> None:
    atomic_write_text(
        path,
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=False) + "\n",
    )


def atomic_write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                writer.writerow({key: row.get(key, "") for key in fields})
        temporary.replace(path)
    finally:
        if temporary.exists():
            temporary.unlink()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_json(value: Any) -> str:
    payload = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def compact_space(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def ascii_fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    return "".join(character for character in text if not unicodedata.combining(character))


def strip_tex(text: str) -> str:
    replacements = {
        r"{\~n}": "ñ",
        r"{\~N}": "Ñ",
        r"\~n": "ñ",
        r"\~N": "Ñ",
        r"{\'a}": "á",
        r"{\'e}": "é",
        r"{\'i}": "í",
        r"{\'o}": "ó",
        r"{\'u}": "ú",
        r"{\v{c}}": "č",
        r"{\v{e}}": "ě",
        r"{\v{s}}": "š",
        r"{\v{z}}": "ž",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    text = re.sub(r"\\(?:textit|emph|mathrm|operatorname|text)\s*\{([^{}]*)\}", r"\1", text)
    text = re.sub(r"\\[a-zA-Z]+\*?", " ", text)
    text = text.replace("{", "").replace("}", "")
    text = text.replace("~", " ").replace("--", "–")
    return compact_space(text)


def normalize(text: str) -> str:
    symbol_replacements = {
        "λ": " lambda ",
        "Λ": " lambda ",
        "α": " alpha ",
        "Α": " alpha ",
        "τ": " tau ",
        "δ": " delta ",
        "Δ": " diameter ",
        "≥": " >= ",
        "≤": " <= ",
        r"\lambda": " lambda ",
        r"\alpha": " alpha ",
        r"\tau": " tau ",
        r"\diam": " diameter ",
        r"\operatorname{diam}": " diameter ",
    }
    for old, new in symbol_replacements.items():
        text = text.replace(old, new)
    text = ascii_fold(strip_tex(text)).lower()
    text = text.replace("graffiti.pc", "graffiti pc")
    text = text.replace("–", "-").replace("−", "-").replace("—", "-")
    return compact_space(re.sub(r"[^a-z0-9+\-]+", " ", text))


def words(text: str) -> set[str]:
    return {
        token
        for token in normalize(text).split()
        if len(token) > 1 and token not in STOPWORDS
    }


def title_similarity(left: str | None, right: str | None) -> float:
    if not left or not right:
        return 0.0
    left_norm, right_norm = normalize(left), normalize(right)
    sequence = SequenceMatcher(None, left_norm, right_norm).ratio()
    left_words, right_words = words(left), words(right)
    union = left_words | right_words
    jaccard = len(left_words & right_words) / len(union) if union else 0.0
    coverage = (
        len(left_words & right_words) / min(len(left_words), len(right_words))
        if left_words and right_words
        else 0.0
    )
    return max(sequence, 0.55 * coverage + 0.45 * jaccard)


def relative_display(path: Path, base: Path | None = None) -> str:
    path = path.resolve()
    for parent in (base, OUTPUT_ROOT):
        if parent is None:
            continue
        try:
            return str(path.relative_to(parent.resolve()))
        except ValueError:
            continue
    return str(path)


def discover_project_root(script_path: Path) -> Path:
    ancestors = [script_path.parent, *script_path.parents]
    for candidate in ancestors:
        if (candidate / "writing").is_dir() and (
            (candidate / "result_bundle").exists()
            or (candidate / "references.bib").exists()
        ):
            return candidate
    for candidate in ancestors:
        if (candidate / "writing").is_dir():
            return candidate
    return script_path.parent


def discover_repository_root(project_root: Path) -> Path:
    for candidate in [project_root, *project_root.parents]:
        if (candidate / ".git").exists():
            return candidate
    return project_root


def discover_manuscript_dir(project_root: Path) -> Path:
    ordered = [
        project_root / "writing" / "paper",
        project_root / "writing" / "math_manuscript" / "manuscript_build",
        project_root / "result_bundle" / "manuscript_source",
        project_root,
    ]
    for candidate in ordered:
        if candidate.is_dir() and (
            (candidate / "main.tex").exists()
            or list(candidate.glob("*.bib"))
            or (candidate / "sections").is_dir()
        ):
            return candidate
    return project_root


def split_top_level(text: str, delimiter: str = ",") -> list[str]:
    pieces: list[str] = []
    start = 0
    brace_depth = 0
    parenthesis_depth = 0
    quoted = False
    escaped = False
    for index, character in enumerate(text):
        if escaped:
            escaped = False
            continue
        if character == "\\":
            escaped = True
            continue
        if character == '"':
            quoted = not quoted
            continue
        if quoted:
            continue
        if character == "{":
            brace_depth += 1
        elif character == "}":
            brace_depth = max(0, brace_depth - 1)
        elif character == "(":
            parenthesis_depth += 1
        elif character == ")":
            parenthesis_depth = max(0, parenthesis_depth - 1)
        elif (
            character == delimiter
            and brace_depth == 0
            and parenthesis_depth == 0
        ):
            pieces.append(text[start:index])
            start = index + 1
    pieces.append(text[start:])
    return pieces


def unwrap_bib_value(value: str) -> str:
    value = value.strip().rstrip(",").strip()
    components = split_top_level(value, "#")
    cleaned: list[str] = []
    for component in components:
        component = component.strip()
        while len(component) >= 2 and (
            (component[0] == "{" and component[-1] == "}")
            or (component[0] == '"' and component[-1] == '"')
        ):
            component = component[1:-1].strip()
        cleaned.append(component)
    return strip_tex(" ".join(cleaned))


def parse_bib_file(path: Path) -> list[dict[str, Any]]:
    text = read_text(path)
    entries: list[dict[str, Any]] = []
    entry_pattern = re.compile(r"@([A-Za-z]+)\s*([({])")
    position = 0
    while True:
        match = entry_pattern.search(text, position)
        if not match:
            break
        entry_type = match.group(1).lower()
        opener = match.group(2)
        closer = "}" if opener == "{" else ")"
        depth = 1
        quoted = False
        escaped = False
        cursor = match.end()
        while cursor < len(text) and depth:
            character = text[cursor]
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                quoted = not quoted
            elif not quoted:
                if character == opener:
                    depth += 1
                elif character == closer:
                    depth -= 1
            cursor += 1
        if depth:
            break
        body = text[match.end() : cursor - 1]
        components = split_top_level(body)
        if not components:
            position = cursor
            continue
        key = components[0].strip()
        fields: dict[str, str] = {}
        for component in components[1:]:
            if "=" not in component:
                continue
            name, raw_value = component.split("=", 1)
            fields[name.strip().lower()] = unwrap_bib_value(raw_value)
        entries.append(
            {
                "key": key,
                "entry_type": entry_type,
                "fields": fields,
                "bib_path": str(path.resolve()),
                "raw_hash_sha256": hashlib.sha256(
                    text[match.start() : cursor].encode("utf-8")
                ).hexdigest(),
            }
        )
        position = cursor
    return entries


def parse_authors(author_field: str | None) -> list[str]:
    if not author_field:
        return []
    return [
        compact_space(part)
        for part in re.split(r"\s+and\s+", author_field, flags=re.IGNORECASE)
        if compact_space(part)
    ]


def author_surnames(authors: Iterable[str]) -> set[str]:
    surnames: set[str] = set()
    for author in authors:
        clean = normalize(author)
        if not clean:
            continue
        if "," in author:
            surname = normalize(author.split(",", 1)[0])
        else:
            surname = clean.split()[-1]
        if surname:
            surnames.add(surname)
    return surnames


def year_from_value(value: Any) -> int | None:
    if isinstance(value, int):
        return value
    match = re.search(r"\b(18|19|20)\d{2}\b", str(value or ""))
    return int(match.group(0)) if match else None


def manuscript_files(manuscript_dir: Path) -> list[Path]:
    allowed = {".tex", ".md", ".txt", ".json"}
    paths: list[Path] = []
    for path in manuscript_dir.rglob("*"):
        if (
            path.is_file()
            and path.suffix.lower() in allowed
            and "__pycache__" not in path.parts
            and path.stat().st_size <= 5_000_000
        ):
            paths.append(path)
    return sorted(paths)


def citation_contexts(key: str, files: list[Path]) -> list[dict[str, Any]]:
    contexts: list[dict[str, Any]] = []
    cite_pattern = re.compile(
        r"\\cite[a-zA-Z*]*(?:\[[^\]]*\]){0,2}\{([^}]*)\}", re.MULTILINE
    )
    for path in files:
        try:
            text = read_text(path, 5_000_000)
        except (OSError, ValueError):
            continue
        lines = text.splitlines()
        for line_index, line in enumerate(lines):
            cited = False
            for match in cite_pattern.finditer(line):
                cited_keys = {part.strip() for part in match.group(1).split(",")}
                if key in cited_keys:
                    cited = True
                    break
            if not cited:
                continue
            first = max(0, line_index - 2)
            last = min(len(lines), line_index + 3)
            contexts.append(
                {
                    "path": str(path.resolve()),
                    "line_start": first + 1,
                    "line_end": last,
                    "text": compact_space("\n".join(lines[first:last])),
                }
            )
    return contexts


def score_citation(entry: dict[str, Any], contexts: list[dict[str, Any]]) -> float:
    fields = entry.get("fields", {})
    title = normalize(fields.get("title", ""))
    joined_context = normalize(" ".join(item.get("text", "") for item in contexts))
    score = 0.0
    if year_from_value(fields.get("year")) == 2004:
        score += 4.0
    for term, weight in (
        ("diameter", 6.0),
        ("local independence", 5.0),
        ("neighborhood independence", 5.0),
        ("wowii", 5.0),
        ("induced bipartite", 4.0),
        ("delavina waller", 3.0),
    ):
        if normalize(term) in joined_context:
            score += weight
    for term, weight in (
        ("induced subgraphs", 2.0),
        ("maximum order", 2.0),
        ("graffiti", 2.0),
        ("bipartite", 1.0),
    ):
        if normalize(term) in title:
            score += weight
    score += min(3.0, float(len(contexts)))
    return score


def select_2004_citation(
    bib_paths: list[Path], files: list[Path]
) -> tuple[dict[str, Any] | None, list[dict[str, Any]], bool]:
    entries: list[dict[str, Any]] = []
    for bib_path in bib_paths:
        try:
            entries.extend(parse_bib_file(bib_path))
        except (OSError, ValueError) as error:
            safe_print(f"Warning: could not parse {bib_path}: {error}")
    candidates: list[dict[str, Any]] = []
    for entry in entries:
        if year_from_value(entry.get("fields", {}).get("year")) != 2004:
            continue
        contexts = citation_contexts(entry.get("key", ""), files)
        candidate = dict(entry)
        candidate["contexts"] = contexts
        candidate["relevance_score"] = score_citation(entry, contexts)
        candidates.append(candidate)
    candidates.sort(
        key=lambda item: (-float(item.get("relevance_score", 0.0)), item.get("key", ""))
    )
    if not candidates:
        return None, [], False
    top = candidates[0]
    runner_up = float(candidates[1]["relevance_score"]) if len(candidates) > 1 else -1.0
    unique = (
        float(top["relevance_score"]) >= 12.0
        and float(top["relevance_score"]) - runner_up >= 3.0
    )
    return (top if unique else None), candidates, unique


def metadata_from_bib(entry: dict[str, Any] | None) -> dict[str, Any]:
    if not entry:
        return {
            "title": None,
            "authors": [],
            "year": 2004,
            "doi": None,
            "journal": None,
            "volume": None,
            "pages": None,
            "url": None,
        }
    fields = entry.get("fields", {})
    doi = fields.get("doi")
    doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi, flags=re.I) if doi else None
    return {
        "title": fields.get("title"),
        "authors": parse_authors(fields.get("author")),
        "year": year_from_value(fields.get("year")),
        "doi": doi,
        "journal": fields.get("journal") or fields.get("booktitle"),
        "volume": fields.get("volume"),
        "pages": fields.get("pages"),
        "url": fields.get("url"),
    }


def api_get_json(
    base_url: str,
    params: dict[str, Any],
    request_log: list[dict[str, Any]],
    errors: list[str],
) -> dict[str, Any] | None:
    clean_params = {
        key: value for key, value in params.items() if value is not None and value != ""
    }
    url = base_url + "?" + urllib.parse.urlencode(clean_params, doseq=True)
    logged_params = dict(clean_params)
    if "api_key" in logged_params:
        logged_params["api_key"] = "[redacted]"
    logged_url = base_url + "?" + urllib.parse.urlencode(logged_params, doseq=True)
    request_entry: dict[str, Any] = {
        "url": logged_url,
        "requested_at": utc_now(),
        "status": "started",
    }
    request_log.append(request_entry)
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
    )
    for attempt in range(2):
        try:
            with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
                payload = response.read(12_000_001)
                if len(payload) > 12_000_000:
                    raise ValueError("API response exceeded 12 MB")
                result = json.loads(payload.decode("utf-8"))
                if not isinstance(result, dict):
                    raise ValueError("API response was not a JSON object")
                request_entry.update(
                    {
                        "status": "ok",
                        "http_status": getattr(response, "status", 200),
                        "completed_at": utc_now(),
                    }
                )
                return result
        except urllib.error.HTTPError as error:
            request_entry["http_status"] = error.code
            if error.code == 429 and attempt == 0:
                retry_after = error.headers.get("Retry-After", "1")
                try:
                    delay = min(3.0, max(0.0, float(retry_after)))
                except ValueError:
                    delay = 1.0
                time.sleep(delay)
                continue
            message = f"{base_url} returned HTTP {error.code}"
            errors.append(message)
            request_entry.update(
                {"status": "error", "error": message, "completed_at": utc_now()}
            )
            return None
        except (OSError, ValueError, json.JSONDecodeError) as error:
            message = f"{base_url} request failed: {type(error).__name__}: {error}"
            if attempt == 0 and isinstance(error, TimeoutError):
                continue
            errors.append(message)
            request_entry.update(
                {"status": "error", "error": message, "completed_at": utc_now()}
            )
            return None
    return None


def crossref_authors(item: dict[str, Any]) -> list[str]:
    raw_authors = item.get("author")
    if not isinstance(raw_authors, list):
        return []
    authors: list[str] = []
    for author in raw_authors:
        if not isinstance(author, dict):
            continue
        name = compact_space(
            " ".join(
                part
                for part in (str(author.get("given", "")), str(author.get("family", "")))
                if part
            )
        )
        if name:
            authors.append(name)
    return authors


def crossref_year(item: dict[str, Any]) -> int | None:
    for key in ("published-print", "published-online", "issued", "created"):
        value = item.get(key)
        if not isinstance(value, dict):
            continue
        date_parts = value.get("date-parts")
        if (
            isinstance(date_parts, list)
            and date_parts
            and isinstance(date_parts[0], list)
            and date_parts[0]
        ):
            return year_from_value(date_parts[0][0])
        if key == "created":
            year = year_from_value(value.get("date-time"))
            if year:
                return year
    return None


def first_string(value: Any) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        for item in value:
            if isinstance(item, str) and item.strip():
                return item
    return None


def bibliographic_match_score(
    expected: dict[str, Any],
    title: str | None,
    authors: list[str],
    year: int | None,
    volume: str | None,
    pages: str | None,
) -> float:
    score = 0.64 * title_similarity(expected.get("title"), title)
    expected_surnames = author_surnames(expected.get("authors", []))
    actual_surnames = author_surnames(authors)
    if expected_surnames:
        score += 0.16 * (
            len(expected_surnames & actual_surnames) / len(expected_surnames)
        )
    if expected.get("year") and year == expected.get("year"):
        score += 0.10
    if expected.get("volume") and volume:
        if normalize(str(expected["volume"])) == normalize(str(volume)):
            score += 0.05
    if expected.get("pages") and pages:
        expected_pages = re.sub(r"\D", "", str(expected["pages"]))
        actual_pages = re.sub(r"\D", "", str(pages))
        if expected_pages and expected_pages == actual_pages:
            score += 0.05
    return round(score, 6)


def query_crossref(
    metadata: dict[str, Any],
    request_log: list[dict[str, Any]],
    errors: list[str],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    if not metadata.get("title"):
        return None, None
    params: dict[str, Any] = {
        "query.title": metadata.get("title"),
        "query.author": " ".join(metadata.get("authors", [])),
        "rows": 20,
        "filter": "from-pub-date:2004-01-01,until-pub-date:2004-12-31",
    }
    contact = os.environ.get("CROSSREF_MAILTO") or os.environ.get("CONTACT_EMAIL")
    if contact:
        params["mailto"] = contact
    raw = api_get_json(
        "https://api.crossref.org/works", params, request_log, errors
    )
    if raw is None:
        return None, None
    message = raw.get("message")
    items = message.get("items") if isinstance(message, dict) else None
    if not isinstance(items, list):
        return raw, None
    ranked: list[tuple[float, dict[str, Any]]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        score = bibliographic_match_score(
            metadata,
            first_string(item.get("title")),
            crossref_authors(item),
            crossref_year(item),
            str(item.get("volume", "")) or None,
            str(item.get("page", "")) or None,
        )
        ranked.append((score, item))
    ranked.sort(key=lambda pair: -pair[0])
    if not ranked or ranked[0][0] < 0.78:
        return raw, None
    selected = dict(ranked[0][1])
    selected["_match_score"] = ranked[0][0]
    return raw, selected


def openalex_authors(item: dict[str, Any]) -> list[str]:
    authorships = item.get("authorships")
    if not isinstance(authorships, list):
        return []
    authors: list[str] = []
    for authorship in authorships:
        if not isinstance(authorship, dict):
            continue
        author = authorship.get("author")
        if isinstance(author, dict) and isinstance(author.get("display_name"), str):
            authors.append(author["display_name"])
    return authors


def openalex_biblio(item: dict[str, Any], key: str) -> str | None:
    biblio = item.get("biblio")
    if isinstance(biblio, dict) and biblio.get(key) is not None:
        return str(biblio[key])
    return None


def query_openalex(
    metadata: dict[str, Any],
    request_log: list[dict[str, Any]],
    errors: list[str],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    if not metadata.get("title"):
        return None, None
    params: dict[str, Any] = {
        "search": metadata.get("title"),
        "filter": "publication_year:2004",
        "per-page": 25,
    }
    contact = os.environ.get("OPENALEX_MAILTO") or os.environ.get("CONTACT_EMAIL")
    api_key = os.environ.get("OPENALEX_API_KEY")
    if contact:
        params["mailto"] = contact
    if api_key:
        params["api_key"] = api_key
    raw = api_get_json(
        "https://api.openalex.org/works", params, request_log, errors
    )
    if raw is None:
        return None, None
    results = raw.get("results")
    if not isinstance(results, list):
        return raw, None
    ranked: list[tuple[float, dict[str, Any]]] = []
    for item in results:
        if not isinstance(item, dict):
            continue
        score = bibliographic_match_score(
            metadata,
            item.get("title") if isinstance(item.get("title"), str) else None,
            openalex_authors(item),
            year_from_value(item.get("publication_year")),
            openalex_biblio(item, "volume"),
            (
                f"{openalex_biblio(item, 'first_page') or ''}-"
                f"{openalex_biblio(item, 'last_page') or ''}"
            ),
        )
        ranked.append((score, item))
    ranked.sort(key=lambda pair: -pair[0])
    if not ranked or ranked[0][0] < 0.78:
        return raw, None
    selected = dict(ranked[0][1])
    selected["_match_score"] = ranked[0][0]
    return raw, selected


def merge_metadata(
    bib_metadata: dict[str, Any],
    crossref: dict[str, Any] | None,
    openalex: dict[str, Any] | None,
    warnings: list[str],
) -> dict[str, Any]:
    metadata = dict(bib_metadata)
    crossref_values = {
        "title": first_string(crossref.get("title")) if crossref else None,
        "authors": crossref_authors(crossref) if crossref else [],
        "year": crossref_year(crossref) if crossref else None,
        "doi": crossref.get("DOI") if crossref else None,
        "journal": first_string(crossref.get("container-title")) if crossref else None,
        "volume": str(crossref.get("volume")) if crossref and crossref.get("volume") else None,
        "pages": str(crossref.get("page")) if crossref and crossref.get("page") else None,
        "url": crossref.get("URL") if crossref else None,
    }
    openalex_doi = openalex.get("doi") if openalex else None
    if isinstance(openalex_doi, str):
        openalex_doi = re.sub(
            r"^https?://(?:dx\.)?doi\.org/", "", openalex_doi, flags=re.I
        )
    openalex_values = {
        "title": openalex.get("title") if openalex else None,
        "authors": openalex_authors(openalex) if openalex else [],
        "year": year_from_value(openalex.get("publication_year")) if openalex else None,
        "doi": openalex_doi,
        "journal": None,
        "volume": openalex_biblio(openalex, "volume") if openalex else None,
        "pages": (
            f"{openalex_biblio(openalex, 'first_page') or ''}--"
            f"{openalex_biblio(openalex, 'last_page') or ''}"
            if openalex
            and (
                openalex_biblio(openalex, "first_page")
                or openalex_biblio(openalex, "last_page")
            )
            else None
        ),
        "url": openalex.get("id") if openalex else None,
    }
    for key in ("title", "authors", "year", "doi", "journal", "volume", "pages", "url"):
        existing = metadata.get(key)
        for source_name, values in (
            ("Crossref", crossref_values),
            ("OpenAlex", openalex_values),
        ):
            candidate = values.get(key)
            if not existing and candidate:
                metadata[key] = candidate
                existing = candidate
            elif existing and candidate and key in {"title", "year", "doi"}:
                if key == "title":
                    disagrees = title_similarity(str(existing), str(candidate)) < 0.8
                elif key == "doi":
                    disagrees = normalize(str(existing)) != normalize(str(candidate))
                else:
                    disagrees = existing != candidate
                if disagrees:
                    warnings.append(
                        f"{source_name} {key} disagrees with the selected local citation; "
                        "the local citation value was retained"
                    )
    return metadata


def command_available(name: str) -> bool:
    return shutil.which(name) is not None


def run_command(
    arguments: list[str], timeout: int = 120
) -> tuple[int, str, str]:
    completed = subprocess.run(
        arguments,
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
    )
    return (
        completed.returncode,
        completed.stdout.decode("utf-8", errors="replace"),
        completed.stderr.decode("utf-8", errors="replace"),
    )


def pdf_probe_text(path: Path, pages: int = 3) -> str:
    if not command_available("pdftotext"):
        return ""
    code, stdout, _ = run_command(
        [
            shutil.which("pdftotext") or "pdftotext",
            "-f",
            "1",
            "-l",
            str(pages),
            "-layout",
            "-enc",
            "UTF-8",
            str(path),
            "-",
        ],
        timeout=45,
    )
    return stdout if code == 0 else ""


def pdf_info_title(path: Path) -> str:
    if not command_available("pdfinfo"):
        return ""
    code, stdout, _ = run_command(
        [shutil.which("pdfinfo") or "pdfinfo", str(path)], timeout=30
    )
    if code:
        return ""
    match = re.search(r"(?mi)^Title:\s*(.+)$", stdout)
    return match.group(1).strip() if match else ""


def source_match_score(
    metadata: dict[str, Any], path: Path, probe: str, info_title: str = ""
) -> float:
    expected_title = metadata.get("title") or ""
    expected_words = words(expected_title)
    filename = normalize(path.stem)
    probe_norm = normalize(probe[:8_000])
    score = max(
        title_similarity(expected_title, info_title),
        title_similarity(expected_title, path.stem),
    )
    if expected_words:
        probe_words = set(probe_norm.split())
        coverage = len(expected_words & probe_words) / len(expected_words)
        score = max(score, 0.82 * coverage)
    surnames = author_surnames(metadata.get("authors", []))
    if surnames and any(surname in probe_norm[:80_000] for surname in surnames):
        score += 0.10
    if surnames and any(surname in filename for surname in surnames):
        score += 0.08
    return min(1.0, score)


def candidate_source_paths(
    project_root: Path, repository_root: Path, manuscript_dir: Path
) -> list[Path]:
    paths: dict[Path, int] = {}

    def add(path: Path, priority: int) -> None:
        try:
            resolved = path.resolve()
            if not resolved.is_file() or resolved == SCRIPT_PATH:
                return
            generated_names = {
                "current_manuscript_pages.txt",
                "source_pages.txt",
                "stdout.txt",
                "stderr.txt",
            }
            if resolved.name in generated_names:
                return
            if resolved.suffix.lower() not in {".pdf", ".txt", ".text"}:
                return
            size = resolved.stat().st_size
            if size < 200 or size > MAX_PDF_BYTES:
                return
            if resolved.is_relative_to(manuscript_dir.resolve()):
                return
            if resolved.name in {"status.json", "results.json"}:
                return
            paths[resolved] = min(priority, paths.get(resolved, priority))
        except (OSError, ValueError):
            return

    existing_download = PRIOR_DIR / "source.pdf"
    if existing_download.exists():
        add(existing_download, 0)
    if OUTPUT_ROOT.exists():
        for path in OUTPUT_ROOT.iterdir():
            add(path, 1)
    named_directories = {
        "prior_work",
        "prior-work",
        "literature",
        "papers",
        "sources",
        "source",
        "downloads",
        "cache",
        "cached",
        "references",
    }
    for root in (project_root, repository_root):
        if not root.exists():
            continue
        for directory, child_directories, filenames in os.walk(root):
            directory_path = Path(directory)
            child_directories[:] = [
                name
                for name in child_directories
                if name
                not in {
                    ".git",
                    "__pycache__",
                    "node_modules",
                    "models",
                    "checkpoints",
                    "adapter_checkpoint",
                }
            ]
            is_named = directory_path.name.lower() in named_directories
            for filename in filenames:
                suffix = Path(filename).suffix.lower()
                if suffix not in {".pdf", ".txt", ".text"}:
                    continue
                path = directory_path / filename
                name_norm = normalize(path.stem)
                looks_named = any(
                    token in name_norm
                    for token in (
                        "waller",
                        "delavina",
                        "graffiti",
                        "induced subgraph",
                        "2004",
                    )
                )
                if root == project_root and (
                    is_named or looks_named or directory_path == project_root
                ):
                    add(path, 2 if is_named else 3)
                elif root == repository_root and (is_named or looks_named):
                    add(path, 4)
    return [
        path
        for path, _ in sorted(paths.items(), key=lambda item: (item[1], str(item[0])))
    ][:300]


def find_local_source(
    metadata: dict[str, Any],
    project_root: Path,
    repository_root: Path,
    manuscript_dir: Path,
    warnings: list[str],
) -> tuple[Path | None, dict[str, Any] | None]:
    if not metadata.get("title"):
        return None, None
    best: tuple[float, Path, str] | None = None
    for path in candidate_source_paths(project_root, repository_root, manuscript_dir):
        try:
            if path.suffix.lower() == ".pdf":
                probe = pdf_probe_text(path)
                info_title = pdf_info_title(path)
            else:
                probe = read_text(path)
                info_title = ""
            score = source_match_score(metadata, path, probe, info_title)
            if best is None or score > best[0]:
                best = (score, path, info_title)
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            warnings.append(f"could not inspect local source candidate {path}: {error}")
    if best is None or best[0] < 0.66:
        return None, None
    path = best[1]
    return path, {
        "path": str(path.resolve()),
        "match_score": round(best[0], 6),
        "pdf_metadata_title": best[2] or None,
        "selection": "highest title/author match among local cached-source candidates",
    }


def openalex_oa_pdf_urls(record: dict[str, Any] | None) -> list[str]:
    if not record:
        return []
    locations: list[tuple[dict[str, Any], bool]] = []
    best = record.get("best_oa_location")
    if isinstance(best, dict):
        locations.append((best, True))
    primary = record.get("primary_location")
    if isinstance(primary, dict):
        locations.append((primary, bool(primary.get("is_oa"))))
    raw_locations = record.get("locations")
    if isinstance(raw_locations, list):
        for location in raw_locations:
            if isinstance(location, dict):
                locations.append((location, bool(location.get("is_oa"))))
    urls: list[str] = []
    for location, inherently_oa in locations:
        if not inherently_oa and location.get("is_oa") is not True:
            continue
        url = location.get("pdf_url")
        if not isinstance(url, str):
            continue
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            continue
        if url not in urls:
            urls.append(url)
    return urls


def download_open_pdf(
    urls: list[str], destination: Path, errors: list[str]
) -> tuple[Path | None, str | None]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    for url in urls[:5]:
        safe_print(f"Trying OpenAlex-recorded open PDF: {url}")
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/pdf",
                "User-Agent": USER_AGENT,
            },
        )
        temporary: Path | None = None
        try:
            with urllib.request.urlopen(
                request, timeout=HTTP_TIMEOUT_SECONDS
            ) as response:
                content_length = response.headers.get("Content-Length")
                if content_length and int(content_length) > MAX_PDF_BYTES:
                    raise ValueError("open PDF exceeds the 64 MB size limit")
                fd, temporary_name = tempfile.mkstemp(
                    prefix=".source.", suffix=".pdf", dir=destination.parent
                )
                temporary = Path(temporary_name)
                total = 0
                prefix = b""
                with os.fdopen(fd, "wb") as handle:
                    while True:
                        block = response.read(1024 * 1024)
                        if not block:
                            break
                        if not prefix:
                            prefix = block[:5]
                        total += len(block)
                        if total > MAX_PDF_BYTES:
                            raise ValueError("open PDF exceeds the 64 MB size limit")
                        handle.write(block)
                if prefix != b"%PDF-":
                    raise ValueError("OpenAlex PDF URL did not return a PDF")
                temporary.replace(destination)
                return destination, url
        except (OSError, ValueError, urllib.error.HTTPError) as error:
            errors.append(f"open PDF download failed for {url}: {error}")
        finally:
            if temporary is not None and temporary.exists():
                temporary.unlink()
    return None, None


@dataclass
class Page:
    pdf_index: int | None
    text: str
    marker: str | None = None


def pdf_page_count(path: Path) -> int | None:
    if not command_available("pdfinfo"):
        return None
    code, stdout, _ = run_command(
        [shutil.which("pdfinfo") or "pdfinfo", str(path)], timeout=30
    )
    if code:
        return None
    match = re.search(r"(?mi)^Pages:\s*(\d+)\s*$", stdout)
    return int(match.group(1)) if match else None


def extract_pdf_pages(path: Path) -> list[Page]:
    if not command_available("pdftotext"):
        raise RuntimeError("pdftotext is unavailable; page-preserving PDF extraction cannot run")
    count = pdf_page_count(path)
    if count is not None and count > 800:
        raise ValueError(f"PDF has {count} pages; refusing an unbounded full-volume extraction")
    code, stdout, stderr = run_command(
        [
            shutil.which("pdftotext") or "pdftotext",
            "-layout",
            "-enc",
            "UTF-8",
            str(path),
            "-",
        ],
        timeout=180,
    )
    if code:
        raise RuntimeError(f"pdftotext failed: {compact_space(stderr)[:400]}")
    parts = stdout.split("\f")
    if parts and not parts[-1].strip():
        parts.pop()
    if count is not None and len(parts) != count:
        pages: list[Page] = []
        for index in range(1, count + 1):
            page_code, page_stdout, page_stderr = run_command(
                [
                    shutil.which("pdftotext") or "pdftotext",
                    "-f",
                    str(index),
                    "-l",
                    str(index),
                    "-layout",
                    "-enc",
                    "UTF-8",
                    str(path),
                    "-",
                ],
                timeout=45,
            )
            if page_code:
                raise RuntimeError(
                    f"pdftotext failed on page {index}: "
                    f"{compact_space(page_stderr)[:300]}"
                )
            pages.append(Page(index, page_stdout.rstrip("\f")))
        return pages
    return [Page(index, text) for index, text in enumerate(parts, start=1)]


def extract_text_pages(path: Path) -> list[Page]:
    text = read_text(path)
    if "\f" in text:
        pieces = text.split("\f")
        if pieces and not pieces[-1].strip():
            pieces.pop()
        return [Page(index, piece) for index, piece in enumerate(pieces, start=1)]
    marker_pattern = re.compile(
        r"(?mi)^\s*(?:={2,}|-{2,}|\[{0,2})\s*"
        r"(?:PDF\s+PAGE(?:\s+INDEX)?|PAGE)\s+(\d+)"
        r"(?:\s*\(.*?\))?\s*(?:={2,}|-{2,}|\]{0,2})?\s*$"
    )
    matches = list(marker_pattern.finditer(text))
    if matches:
        pages: list[Page] = []
        for index, match in enumerate(matches):
            end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
            marker_number = int(match.group(1))
            pages.append(Page(marker_number, text[match.end() : end], match.group(0).strip()))
        return pages
    return [Page(None, text, None)]


def extract_pages(path: Path) -> list[Page]:
    if path.suffix.lower() == ".pdf":
        return extract_pdf_pages(path)
    return extract_text_pages(path)


def render_pages(pages: list[Page]) -> str:
    pieces: list[str] = []
    for ordinal, page in enumerate(pages, start=1):
        label = page.pdf_index if page.pdf_index is not None else ordinal
        pieces.append(f"=== PDF PAGE INDEX {label} (1-based) ===\n{page.text.rstrip()}\n")
    return "\n".join(pieces)


def parse_page_range(value: str | None) -> tuple[int, int] | None:
    if not value:
        return None
    numbers = [int(item) for item in re.findall(r"\d+", str(value))]
    if len(numbers) < 2:
        return None
    start, end = numbers[0], numbers[-1]
    if start <= end:
        return start, end
    return None


def likely_article_start_page(pages: list[Page], title: str | None) -> int | None:
    title_words = words(title or "")
    if not title_words:
        return None
    best: tuple[float, int] | None = None
    for ordinal, page in enumerate(pages, start=1):
        page_words = set(normalize(page.text[:9000]).split())
        coverage = len(title_words & page_words) / len(title_words)
        if best is None or coverage > best[0]:
            best = (coverage, ordinal)
    return best[1] if best and best[0] >= 0.70 else None


def detected_printed_number(
    page_text: str, page_range: tuple[int, int] | None, expected: int | None
) -> int | None:
    lines = [compact_space(line) for line in page_text.splitlines() if line.strip()]
    boundary_lines = lines[:7] + lines[-7:]
    candidates: list[int] = []
    for line in boundary_lines:
        match = re.fullmatch(r"(?:page\s*)?(\d{1,4})", line, flags=re.I)
        if match:
            candidates.append(int(match.group(1)))
            continue
        for pattern in (r"^(\d{1,4})\s+\D", r"\D\s+(\d{1,4})$"):
            match = re.match(pattern, line)
            if match:
                candidates.append(int(match.group(1)))
    if page_range:
        candidates = [
            number for number in candidates if page_range[0] <= number <= page_range[1]
        ]
    else:
        candidates = [number for number in candidates if 1 <= number <= 999]
    if not candidates:
        return None
    if expected is not None:
        return min(candidates, key=lambda number: abs(number - expected))
    return candidates[0]


def build_printed_page_map(
    pages: list[Page], metadata: dict[str, Any]
) -> dict[int, dict[str, Any]]:
    page_range = parse_page_range(metadata.get("pages"))
    article_start = likely_article_start_page(pages, metadata.get("title"))
    mapping: dict[int, dict[str, Any]] = {}
    for ordinal, page in enumerate(pages, start=1):
        expected = None
        if page_range and article_start is not None:
            expected = page_range[0] + (ordinal - article_start)
            if not (page_range[0] <= expected <= page_range[1]):
                expected = None
        detected = detected_printed_number(page.text, page_range, expected)
        if detected is not None:
            mapping[ordinal] = {
                "printed_page": detected,
                "method": "detected_in_page_header_or_footer",
            }
        elif expected is not None:
            mapping[ordinal] = {
                "printed_page": expected,
                "method": "inferred_from_bibliographic_page_range_and_article_title_page",
            }
        else:
            mapping[ordinal] = {"printed_page": None, "method": "unknown"}
    return mapping


def combined_pages(
    pages: list[Page],
) -> tuple[str, list[tuple[int, int, int]]]:
    pieces: list[str] = []
    intervals: list[tuple[int, int, int]] = []
    position = 0
    for ordinal, page in enumerate(pages, start=1):
        marker = f"\n\n[[PDF_PAGE_{ordinal}]]\n"
        piece = marker + page.text
        pieces.append(piece)
        start = position + len(marker)
        position += len(piece)
        intervals.append((start, position, ordinal))
    return "".join(pieces), intervals


def ordinal_at(
    position: int, intervals: list[tuple[int, int, int]]
) -> int | None:
    for start, end, ordinal in intervals:
        if start <= position <= end:
            return ordinal
    if intervals and position < intervals[0][0]:
        return intervals[0][2]
    if intervals and position > intervals[-1][1]:
        return intervals[-1][2]
    return None


RESULT_PATTERN = re.compile(
    r"(?im)^[ \t]*(Theorem|Proposition|Lemma|Corollary)"
    r"(?:"
    r"[ \t]+\(?([0-9]+(?:\.[0-9]+)*[A-Za-z]?|[IVXLC]+)\)?"
    r"[ \t]*(?:[.:\-–—][ \t]*)?(?=\s|\(|$)"
    r"|[ \t]+(?![0-9])"
    r")"
)
SECTION_PATTERN = re.compile(
    r"(?m)^[ \t]*(\d+(?:\.\d+)*)[.)]?[ \t]+"
    r"([A-Z][^\n]{2,110})[ \t]*$"
)


def mathematical_candidate_score(text: str) -> tuple[float, dict[str, bool]]:
    value = normalize(text)
    flags = {
        "diameter": "diameter" in value or bool(re.search(r"\bdiam\b", value)),
        "bipartite": "bipart" in value,
        "independence": "independ" in value
        or "alpha" in value
        or "lambda" in value
        or bool(re.search(r"\bl\s+[a-z]\b", value)),
        "neighborhood": "neighbor" in value or " n v " in f" {value} ",
        "induced": "induced" in value,
        "order": "order" in value or "cardinal" in value,
        "minus_one": "- 1" in value or "minus one" in value,
        "proof": "proof" in value,
    }
    weights = {
        "diameter": 7.0,
        "bipartite": 7.0,
        "independence": 4.0,
        "neighborhood": 2.5,
        "induced": 2.0,
        "order": 1.5,
        "minus_one": 1.5,
        "proof": 0.5,
    }
    score = sum(weights[key] for key, present in flags.items() if present)
    if flags["diameter"] and flags["bipartite"]:
        score += 4.0
    return score, flags


def enclosing_section(text: str, position: int) -> tuple[str | None, str | None]:
    matches = [match for match in SECTION_PATTERN.finditer(text, 0, position)]
    if not matches:
        return None, None
    match = matches[-1]
    title = compact_space(match.group(2))
    if normalize(title).startswith(
        ("theorem ", "proposition ", "lemma ", "corollary ")
    ):
        return None, None
    return match.group(1), title


def page_location(
    ordinal: int | None,
    pages: list[Page],
    printed_map: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    if ordinal is None or not (1 <= ordinal <= len(pages)):
        return {
            "printed_page": None,
            "printed_page_method": "unknown",
            "pdf_page_index": None,
            "pdf_page_index_zero_based": None,
        }
    page = pages[ordinal - 1]
    printed = printed_map.get(ordinal, {})
    pdf_index = page.pdf_index
    return {
        "printed_page": printed.get("printed_page"),
        "printed_page_method": printed.get("method", "unknown"),
        "pdf_page_index": pdf_index,
        "pdf_page_index_zero_based": pdf_index - 1 if pdf_index is not None else None,
    }


def locate_target_theorem(
    pages: list[Page], metadata: dict[str, Any], source_path: Path
) -> dict[str, Any]:
    text, intervals = combined_pages(pages)
    headings = list(RESULT_PATTERN.finditer(text))
    candidates: list[dict[str, Any]] = []
    for index, heading in enumerate(headings):
        next_start = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        block_end = min(next_start, heading.start() + 24_000)
        context = text[heading.start() : min(block_end, heading.start() + 7000)]
        score, flags = mathematical_candidate_score(context)
        start_ordinal = ordinal_at(heading.start(), intervals)
        end_ordinal = ordinal_at(max(heading.start(), block_end - 1), intervals)
        section_number, section_title = enclosing_section(text, heading.start())
        candidates.append(
            {
                "result_type": heading.group(1),
                "result_number": heading.group(2),
                "score": round(score, 3),
                "term_flags": flags,
                "section_number": section_number,
                "section_title": section_title,
                "start": heading.start(),
                "block_end": block_end,
                "next_start": next_start,
                "start_ordinal": start_ordinal,
                "end_ordinal": end_ordinal,
                "statement_excerpt": compact_space(text[heading.start() : min(block_end, heading.start() + 1800)]),
            }
        )
    candidates.sort(
        key=lambda item: (
            -float(item["score"]),
            item["start_ordinal"] or 10**9,
            item.get("result_number") or "",
        )
    )
    if not candidates:
        return {
            "location_status": "unclear",
            "reason": "No numbered theorem, proposition, lemma, or corollary heading was extracted.",
            "source_path": str(source_path.resolve()),
            "section": None,
            "section_number": None,
            "theorem_type": None,
            "theorem_number": None,
            "printed_page": None,
            "pdf_page_index": None,
            "pdf_page_index_zero_based": None,
            "proof_span": None,
            "candidates": [],
        }
    best = candidates[0]
    verified_terms = (
        best["score"] >= 18.0
        and best["term_flags"].get("diameter")
        and best["term_flags"].get("bipartite")
        and best["term_flags"].get("independence")
    )
    proof_match = re.search(
        r"(?im)^[ \t]*Proof(?:\s+of\s+(?:the|this)\s+\w+)?[ \t]*[.:]",
        text[best["start"] : best["next_start"]],
    )
    proof_span: dict[str, Any] | None = None
    if proof_match:
        proof_start = best["start"] + proof_match.start()
        proof_end = best["next_start"]
        proof_segment = text[proof_start:proof_end]
        qed_end = max(
            proof_segment.rfind("□"),
            proof_segment.rfind("■"),
            proof_segment.rfind("∎"),
        )
        if qed_end >= 0:
            proof_end = proof_start + qed_end + 1
        else:
            trailing = re.search(
                r"(?:\s|\[\[PDF_PAGE_\d+\]\])+$", proof_segment
            )
            if trailing:
                proof_end = proof_start + trailing.start()
        start_ordinal = ordinal_at(proof_start, intervals)
        end_ordinal = ordinal_at(max(proof_start, proof_end - 1), intervals)
        proof_span = {
            "start": page_location(start_ordinal, pages, build_printed_page_map(pages, metadata)),
            "end": page_location(end_ordinal, pages, build_printed_page_map(pages, metadata)),
            "start_excerpt": compact_space(text[proof_start : min(proof_end, proof_start + 1600)]),
            "end_excerpt": compact_space(text[max(proof_start, proof_end - 800) : proof_end]),
        }
    printed_map = build_printed_page_map(pages, metadata)
    theorem_location = page_location(best["start_ordinal"], pages, printed_map)
    precise = (
        verified_terms
        and bool(best.get("result_number"))
        and bool(best.get("section_title"))
        and theorem_location.get("pdf_page_index") is not None
        and theorem_location.get("printed_page") is not None
        and proof_span is not None
    )
    public_candidates: list[dict[str, Any]] = []
    for candidate in candidates[:10]:
        location = page_location(candidate["start_ordinal"], pages, printed_map)
        public_candidates.append(
            {
                key: candidate.get(key)
                for key in (
                    "result_type",
                    "result_number",
                    "score",
                    "term_flags",
                    "section_number",
                    "section_title",
                    "statement_excerpt",
                )
            }
            | location
        )
    return {
        "location_status": "verified" if precise else ("candidate" if verified_terms else "unclear"),
        "reason": (
            "Highest-ranked numbered result jointly contains diameter, bipartite, and "
            "local-independence evidence."
            if verified_terms
            else "No extracted numbered result met the joint-term verification threshold."
        ),
        "source_path": str(source_path.resolve()),
        "source_hash_sha256": sha256_file(source_path),
        "section": best.get("section_title"),
        "section_number": best.get("section_number"),
        "theorem_type": best.get("result_type"),
        "theorem_number": best.get("result_number"),
        **theorem_location,
        "proof_span": proof_span,
        "candidate_score": best.get("score"),
        "term_flags": best.get("term_flags"),
        "statement_excerpt": best.get("statement_excerpt"),
        "candidates": public_candidates,
        "_internal": {
            "start_ordinal": best.get("start_ordinal"),
            "end_ordinal": best.get("end_ordinal"),
        },
    }


def page_excerpt(
    page: Page, anchors: list[str], width: int = 1300
) -> str:
    text = page.text
    normalized_text = normalize(text)
    position = 0
    for anchor in anchors:
        anchor_norm = normalize(anchor)
        found = normalized_text.find(anchor_norm)
        if found >= 0:
            ratio = found / max(1, len(normalized_text))
            position = int(ratio * len(text))
            break
    start = max(0, position - width // 4)
    end = min(len(text), start + width)
    return compact_space(text[start:end])


def find_page_evidence(
    pages: list[Page],
    printed_map: dict[int, dict[str, Any]],
    required_groups: list[list[str]],
    source_path: Path,
    evidence_id: str,
    construction: str,
    criterion: str,
    decision: str,
    reasoning: str,
    allowed_ordinals: set[int] | None = None,
) -> dict[str, Any] | None:
    best: tuple[int, int] | None = None
    for ordinal, page in enumerate(pages, start=1):
        if allowed_ordinals is not None and ordinal not in allowed_ordinals:
            continue
        value = normalize(page.text)
        score = 0
        all_groups = True
        for alternatives in required_groups:
            present = any(normalize(alternative) in value for alternative in alternatives)
            if present:
                score += 1
            else:
                all_groups = False
        if all_groups and (best is None or score > best[0]):
            best = (score, ordinal)
    if best is None:
        return None
    ordinal = best[1]
    anchors = [group[0] for group in required_groups if group]
    return {
        "evidence_id": evidence_id,
        "construction": construction,
        "criterion": criterion,
        "decision": decision if decision in DECISIONS else "unclear",
        "source_kind": "published_2004_full_text"
        if construction == "published_2004_witness"
        else "current_manuscript",
        "source_path": str(source_path.resolve()),
        **page_location(ordinal, pages, printed_map),
        "passage": page_excerpt(pages[ordinal - 1], anchors),
        "reasoning": reasoning,
    }


def find_ordered_page_evidence(
    pages: list[Page],
    printed_map: dict[int, dict[str, Any]],
    first_patterns: list[str],
    later_patterns: list[str],
    source_path: Path,
    evidence_id: str,
    construction: str,
    criterion: str,
    decision: str,
    reasoning: str,
    allowed_ordinals: set[int] | None = None,
) -> dict[str, Any] | None:
    normalized_pages = [normalize(page.text) for page in pages]
    for first_ordinal, value in enumerate(normalized_pages, start=1):
        if allowed_ordinals is not None and first_ordinal not in allowed_ordinals:
            continue
        first_positions = [
            value.find(normalize(pattern))
            for pattern in first_patterns
            if value.find(normalize(pattern)) >= 0
        ]
        if not first_positions:
            continue
        first_position = min(first_positions)
        for later_ordinal in range(first_ordinal, min(len(pages), first_ordinal + 2) + 1):
            if allowed_ordinals is not None and later_ordinal not in allowed_ordinals:
                continue
            later_value = normalized_pages[later_ordinal - 1]
            later_positions = [
                later_value.find(normalize(pattern))
                for pattern in later_patterns
                if later_value.find(normalize(pattern)) >= 0
            ]
            if not later_positions:
                continue
            if later_ordinal == first_ordinal and max(later_positions) <= first_position:
                continue
            return {
                "evidence_id": evidence_id,
                "construction": construction,
                "criterion": criterion,
                "decision": decision if decision in DECISIONS else "unclear",
                "source_kind": (
                    "published_2004_full_text"
                    if construction == "published_2004_witness"
                    else "current_manuscript"
                ),
                "source_path": str(source_path.resolve()),
                **page_location(first_ordinal, pages, printed_map),
                "passage": page_excerpt(
                    pages[first_ordinal - 1], first_patterns + later_patterns
                ),
                "reasoning": reasoning,
                "ordered_construction_page": page_location(
                    later_ordinal, pages, printed_map
                ),
                "ordered_construction_passage": page_excerpt(
                    pages[later_ordinal - 1], later_patterns
                ),
            }
    return None


def source_line_evidence(
    files: list[Path],
    groups: list[list[str]],
    evidence_id: str,
    construction: str,
    criterion: str,
    decision: str,
    reasoning: str,
) -> dict[str, Any] | None:
    for path in files:
        try:
            lines = read_text(path, 5_000_000).splitlines()
        except (OSError, ValueError):
            continue
        for index in range(len(lines)):
            start = max(0, index - 3)
            end = min(len(lines), index + 7)
            passage = compact_space("\n".join(lines[start:end]))
            value = normalize(passage)
            if all(
                any(normalize(alternative) in value for alternative in alternatives)
                for alternatives in groups
            ):
                return {
                    "evidence_id": evidence_id,
                    "construction": construction,
                    "criterion": criterion,
                    "decision": decision if decision in DECISIONS else "unclear",
                    "source_kind": "current_manuscript_source",
                    "source_path": str(path.resolve()),
                    "source_line_start": start + 1,
                    "source_line_end": end,
                    "printed_page": None,
                    "printed_page_method": "not_available",
                    "pdf_page_index": None,
                    "pdf_page_index_zero_based": None,
                    "passage": passage,
                    "reasoning": reasoning,
                }
    return None


def decision_with_evidence(
    desired: str, evidence: dict[str, Any] | None, require_page: bool = True
) -> str:
    if evidence is None:
        return "unclear"
    if require_page and evidence.get("pdf_page_index") is None:
        return "unclear"
    return desired if desired in DECISIONS else "unclear"


def add_evidence(
    collection: list[dict[str, Any]], evidence: dict[str, Any] | None
) -> str:
    if evidence is None:
        return ""
    collection.append(evidence)
    return str(evidence["evidence_id"])


def current_pdf_path(manuscript_dir: Path) -> Path | None:
    candidates = [
        manuscript_dir / "main.pdf",
        manuscript_dir.parent / "manuscript_build" / "main.pdf",
        manuscript_dir.parent / "formal_manuscripts" / "main.v2.pdf",
    ]
    for path in candidates:
        if path.exists() and path.is_file():
            return path
    return None


def current_evidence_and_rows(
    manuscript_dir: Path,
    source_files: list[Path],
    warnings: list[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    evidence: list[dict[str, Any]] = []
    pdf_path = current_pdf_path(manuscript_dir)
    pages: list[Page] = []
    printed_map: dict[int, dict[str, Any]] = {}
    if pdf_path:
        try:
            pages = extract_pdf_pages(pdf_path)
            printed_map = build_printed_page_map(pages, {"title": None, "pages": None})
            atomic_write_text(PRIOR_DIR / "current_manuscript_pages.txt", render_pages(pages))
        except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
            warnings.append(f"current manuscript PDF extraction failed: {error}")
            pages = []

    def evidence_for(
        identifier: str,
        construction: str,
        criterion: str,
        desired_decision: str,
        groups: list[list[str]],
        reasoning: str,
    ) -> tuple[str, str]:
        item = (
            find_page_evidence(
                pages,
                printed_map,
                groups,
                pdf_path or manuscript_dir,
                identifier,
                construction,
                criterion,
                desired_decision,
                reasoning,
            )
            if pages and pdf_path
            else None
        )
        if item is None:
            item = source_line_evidence(
                source_files,
                groups,
                identifier,
                construction,
                criterion,
                desired_decision,
                reasoning,
            )
        decision = decision_with_evidence(desired_decision, item, require_page=True)
        if item is not None:
            item["decision"] = decision
        return decision, add_evidence(evidence, item)

    fixed_vertex, fixed_vertex_ev = evidence_for(
        "CUR-FIX-01",
        "current_fixed_vertex_diameter_witness",
        "vertex_fixed_before_construction",
        "yes",
        [["for every vertex v", "arbitrary vertex v"], ["put D", "let A"]],
        "The proof quantifies over v and chooses its independent neighborhood set before "
        "constructing the diametral path witness.",
    )
    fixed_arbitrary, fixed_arbitrary_ev = evidence_for(
        "CUR-FIX-02",
        "current_fixed_vertex_diameter_witness",
        "arbitrary_prescribed_vertex",
        "yes",
        [["vertexwise strengthening"], ["for every vertex v", "arbitrary vertex"]],
        "An explicit universal vertexwise strengthening is affirmative evidence that the "
        "vertex is arbitrary rather than selected only as a maximizer.",
    )
    fixed_general, fixed_general_ev = evidence_for(
        "CUR-FIX-03",
        "current_fixed_vertex_diameter_witness",
        "self_centeredness_required",
        "no",
        [["for every finite nontrivial connected simple graph"], ["diam", "lambda"], ["b(g)"]],
        "The construction proves a proposition for every connected graph, so "
        "self-centeredness is logically not a hypothesis.",
    )
    fixed_equality, fixed_equality_ev = evidence_for(
        "CUR-FIX-04",
        "current_fixed_vertex_diameter_witness",
        "equality_case_applicable",
        "no",
        [["strict case", "strict-average"], ["d + lambda(g) - 1", "d+lambda(g)-1"]],
        "The current manuscript explicitly uses this guarantee only for the strict branch; "
        "its guaranteed lower bound is one below the d+lambda target of the equality branch.",
    )
    fixed_cardinality, fixed_cardinality_ev = evidence_for(
        "CUR-FIX-05",
        "current_fixed_vertex_diameter_witness",
        "witness_cardinality_established",
        "yes",
        [["order at least"], ["D + |A| - 1", "d + alpha", "D+|A|-1"]],
        "The proof explicitly states the retained witness order lower bound.",
    )

    equality_vertex, equality_vertex_ev = evidence_for(
        "CUR-EQ-01",
        "current_equality_case_witness",
        "vertex_fixed_before_construction",
        "yes",
        [["choose v"], ["lambda"], ["choose y", "fix a geodesic"]],
        "The maximizing neighborhood vertex v is chosen before y and the geodesic.",
    )
    equality_arbitrary, equality_arbitrary_ev = evidence_for(
        "CUR-EQ-02",
        "current_equality_case_witness",
        "arbitrary_prescribed_vertex",
        "no",
        [["choose v"], ["alpha", "independent"], ["lambda"]],
        "The proof affirmatively selects v to attain maximum neighborhood independence; "
        "it is not quantified as an arbitrary prescribed vertex in this application.",
    )
    equality_self, equality_self_ev = evidence_for(
        "CUR-EQ-03",
        "current_equality_case_witness",
        "self_centeredness_required",
        "yes",
        [["average is d", "average eccentricity is d"], ["every vertex"], ["eccentricity d"]],
        "Equality of the average with the diameter is used to prove every vertex is "
        "diametral, which makes the maximizing v an endpoint of a length-d geodesic.",
    )
    equality_applicable, equality_applicable_ev = evidence_for(
        "CUR-EQ-04",
        "current_equality_case_witness",
        "equality_case_applicable",
        "yes",
        [["equality case", "it remains to consider"], ["d + lambda", "d+lambda"], ["b(g)"]],
        "The manuscript applies this witness in the equality branch and obtains the full "
        "d+lambda guarantee.",
    )
    equality_cardinality, equality_cardinality_ev = evidence_for(
        "CUR-EQ-05",
        "current_equality_case_witness",
        "witness_cardinality_established",
        "yes",
        [["order"], ["d + lambda", "d+lambda"], ["bipartite"]],
        "The equality-case proof explicitly gives an induced bipartite witness of order "
        "d+lambda.",
    )

    rows = [
        {
            "construction": "current_fixed_vertex_diameter_witness",
            "source_year": "",
            "vertex_fixed_before_construction": fixed_vertex,
            "vertex_fixed_evidence_ids": fixed_vertex_ev,
            "arbitrary_prescribed_vertex": fixed_arbitrary,
            "arbitrary_vertex_evidence_ids": fixed_arbitrary_ev,
            "self_centeredness_required": fixed_general,
            "self_centeredness_evidence_ids": fixed_general_ev,
            "equality_case_applicable": fixed_equality,
            "equality_applicability_evidence_ids": fixed_equality_ev,
            "witness_cardinality_established": fixed_cardinality,
            "witness_cardinality_expression": (
                "D + alpha(G[N(v)]) - 1" if fixed_cardinality == "yes" else "unclear"
            ),
            "cardinality_evidence_ids": fixed_cardinality_ev,
            "bound_offset_from_d_plus_lambda": -1
            if fixed_cardinality == "yes"
            else "",
        },
        {
            "construction": "current_equality_case_witness",
            "source_year": "",
            "vertex_fixed_before_construction": equality_vertex,
            "vertex_fixed_evidence_ids": equality_vertex_ev,
            "arbitrary_prescribed_vertex": equality_arbitrary,
            "arbitrary_vertex_evidence_ids": equality_arbitrary_ev,
            "self_centeredness_required": equality_self,
            "self_centeredness_evidence_ids": equality_self_ev,
            "equality_case_applicable": equality_applicable,
            "equality_applicability_evidence_ids": equality_applicable_ev,
            "witness_cardinality_established": equality_cardinality,
            "witness_cardinality_expression": (
                "d + lambda(G)" if equality_cardinality == "yes" else "unclear"
            ),
            "cardinality_evidence_ids": equality_cardinality_ev,
            "bound_offset_from_d_plus_lambda": 0
            if equality_cardinality == "yes"
            else "",
        },
    ]
    return rows, evidence, {
        "pdf_path": str(pdf_path.resolve()) if pdf_path else None,
        "page_count": len(pages),
    }


def theorem_allowed_ordinals(
    theorem_location: dict[str, Any], page_count: int
) -> set[int]:
    internal = theorem_location.get("_internal")
    if not isinstance(internal, dict):
        return set(range(1, page_count + 1))
    start = internal.get("start_ordinal")
    end = internal.get("end_ordinal")
    if not isinstance(start, int):
        return set(range(1, page_count + 1))
    if not isinstance(end, int):
        end = start
    proof_span = theorem_location.get("proof_span")
    if isinstance(proof_span, dict):
        proof_end = proof_span.get("end")
        if isinstance(proof_end, dict) and isinstance(
            proof_end.get("pdf_page_index"), int
        ):
            end = max(end, int(proof_end["pdf_page_index"]))
    return set(range(max(1, start - 1), min(page_count, end + 1) + 1))


def infer_prior_bound(
    pages: list[Page], allowed_ordinals: set[int]
) -> tuple[int | None, list[str]]:
    candidate_passages: list[tuple[int, str]] = []
    for ordinal, page in enumerate(pages, start=1):
        if ordinal not in allowed_ordinals:
            continue
        paragraphs = re.split(r"\n\s*\n", page.text)
        for paragraph in paragraphs:
            value = normalize(paragraph)
            score = 0
            if "bipart" in value:
                score += 3
            if "diameter" in value or re.search(r"\bdiam\b", value):
                score += 3
            if (
                "independ" in value
                or "lambda" in value
                or "alpha" in value
                or bool(re.search(r"\bl\s+[a-z]\b", value))
            ):
                score += 2
            if "order" in value:
                score += 1
            if "- 1" in value or "minus one" in value:
                score += 2
            if score >= 7:
                candidate_passages.append((score, compact_space(paragraph)))
    candidate_passages.sort(key=lambda pair: -pair[0])
    excerpts = [passage for _, passage in candidate_passages[:5]]
    for passage in excerpts:
        value = normalize(passage)
        if "- 1" in value or "minus one" in value:
            return -1, excerpts
    for passage in excerpts:
        value = normalize(passage)
        if (
            ("diameter" in value or re.search(r"\bdiam\b", value))
            and "bipart" in value
            and "- 1" not in value
        ):
            return 0, excerpts
    return None, excerpts


def prior_evidence_and_row(
    pages: list[Page],
    source_path: Path,
    metadata: dict[str, Any],
    theorem_location: dict[str, Any],
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    evidence: list[dict[str, Any]] = []
    printed_map = build_printed_page_map(pages, metadata)
    allowed = theorem_allowed_ordinals(theorem_location, len(pages))

    arbitrary_patterns = [
        ["arbitrary vertex", "any vertex", "for every vertex", "given a vertex"],
        ["independent", "neighborhood", "neighbor"],
    ]
    maximizing_patterns = [
        ["choose a vertex", "let v be a vertex", "there is a vertex"],
        ["maximum", "maximal", "l(v) = l(g)", "l v l g"],
    ]
    arbitrary_evidence = find_page_evidence(
        pages,
        printed_map,
        arbitrary_patterns,
        source_path,
        "PUB-FIX-ARB",
        "published_2004_witness",
        "arbitrary_prescribed_vertex",
        "yes",
        "The published proof explicitly quantifies over an arbitrary/any vertex before "
        "constructing its neighborhood witness.",
        allowed,
    )
    maximizing_evidence = find_page_evidence(
        pages,
        printed_map,
        maximizing_patterns,
        source_path,
        "PUB-FIX-MAX",
        "published_2004_witness",
        "arbitrary_prescribed_vertex",
        "no",
        "The published proof explicitly chooses a vertex by a maximizing property, which "
        "is affirmative evidence against an arbitrary prescribed-vertex formulation.",
        allowed,
    )
    path_evidence = find_ordered_page_evidence(
        pages,
        printed_map,
        [
            "let v be a vertex",
            "let v be any vertex",
            "choose a vertex v",
            "choose v",
            "fix a vertex v",
            "fix v",
            "take a vertex v",
        ],
        ["path", "geodesic", "diametral", "induced bipartite subgraph"],
        source_path,
        "PUB-FIX-ORDER",
        "published_2004_witness",
        "vertex_fixed_before_construction",
        "yes",
        "A vertex is explicitly fixed before the path/geodesic part of the witness is "
        "constructed.",
        allowed_ordinals=allowed,
    )
    vertex_decision = decision_with_evidence("yes", path_evidence)
    vertex_ev = add_evidence(evidence, path_evidence)
    if arbitrary_evidence:
        arbitrary_decision = decision_with_evidence("yes", arbitrary_evidence)
        arbitrary_ev = add_evidence(evidence, arbitrary_evidence)
    elif maximizing_evidence:
        arbitrary_decision = decision_with_evidence("no", maximizing_evidence)
        arbitrary_ev = add_evidence(evidence, maximizing_evidence)
    else:
        arbitrary_decision, arbitrary_ev = "unclear", ""

    self_yes_evidence = find_page_evidence(
        pages,
        printed_map,
        [
            [
                "self-centered",
                "self centered",
                "every vertex has eccentricity",
                "all vertices have eccentricity",
            ],
            ["eccentricity", "diameter"],
        ],
        source_path,
        "PUB-SELF-YES",
        "published_2004_witness",
        "self_centeredness_required",
        "yes",
        "The published proof explicitly assumes self-centeredness or that every vertex has "
        "eccentricity equal to the diameter.",
        allowed,
    )
    general_evidence = find_page_evidence(
        pages,
        printed_map,
        [
            ["every connected graph", "any connected graph", "let G be a connected graph"],
            ["bipartite"],
            ["diameter", "diam"],
        ],
        source_path,
        "PUB-SELF-NO",
        "published_2004_witness",
        "self_centeredness_required",
        "no",
        "The result and witness are proved for every connected graph, which is affirmative "
        "logical evidence that self-centeredness is not required.",
        allowed,
    )
    if self_yes_evidence:
        self_decision = decision_with_evidence("yes", self_yes_evidence)
        self_ev = add_evidence(evidence, self_yes_evidence)
    elif general_evidence:
        self_decision = decision_with_evidence("no", general_evidence)
        self_ev = add_evidence(evidence, general_evidence)
    else:
        self_decision, self_ev = "unclear", ""

    offset, bound_excerpts = infer_prior_bound(pages, allowed)
    cardinality_evidence = find_page_evidence(
        pages,
        printed_map,
        [
            ["bipartite"],
            ["diameter", "diam"],
            ["- 1", "minus one"],
        ],
        source_path,
        "PUB-CARD-01",
        "published_2004_witness",
        "witness_cardinality_established",
        "yes",
        "The published result explicitly records the diameter plus local-independence "
        "guarantee with the minus-one term.",
        allowed,
    )
    if offset == -1 and cardinality_evidence:
        cardinality_decision = decision_with_evidence("yes", cardinality_evidence)
        cardinality_expression = "d + lambda(G) - 1"
        cardinality_ev = add_evidence(evidence, cardinality_evidence)
    elif offset == 0:
        cardinality_decision = "yes"
        cardinality_expression = "d + lambda(G)"
        zero_evidence = find_page_evidence(
            pages,
            printed_map,
            [["bipartite"], ["diameter", "diam"], ["independent", "neighborhood"]],
            source_path,
            "PUB-CARD-00",
            "published_2004_witness",
            "witness_cardinality_established",
            "yes",
            "The published result records the full diameter plus local-independence guarantee.",
            allowed,
        )
        cardinality_decision = decision_with_evidence("yes", zero_evidence)
        cardinality_ev = add_evidence(evidence, zero_evidence)
    else:
        cardinality_decision = "unclear"
        cardinality_expression = "unclear"
        cardinality_ev = ""

    if offset == -1 and cardinality_decision == "yes":
        equality_decision = "no"
        equality_evidence = dict(cardinality_evidence) if cardinality_evidence else None
        if equality_evidence:
            equality_evidence["evidence_id"] = "PUB-EQ-01"
            equality_evidence["criterion"] = "equality_case_applicable"
            equality_evidence["decision"] = "no"
            equality_evidence["reasoning"] = (
                "The published guarantee is d+lambda-1. The manuscript's equality branch "
                "requires d+lambda, so this theorem-level guarantee does not close that branch."
            )
        equality_ev = add_evidence(evidence, equality_evidence)
    elif offset is not None and offset >= 0 and cardinality_decision == "yes":
        equality_decision = "yes"
        equality_evidence = dict(cardinality_evidence) if cardinality_evidence else None
        if equality_evidence:
            equality_evidence["evidence_id"] = "PUB-EQ-00"
            equality_evidence["criterion"] = "equality_case_applicable"
            equality_evidence["decision"] = "yes"
            equality_evidence["reasoning"] = (
                "The published witness supplies at least d+lambda and therefore meets the "
                "equality-case cardinality target."
            )
        equality_ev = add_evidence(evidence, equality_evidence)
    else:
        equality_decision, equality_ev = "unclear", ""

    row = {
        "construction": "published_2004_witness",
        "source_year": metadata.get("year") or 2004,
        "vertex_fixed_before_construction": vertex_decision,
        "vertex_fixed_evidence_ids": vertex_ev,
        "arbitrary_prescribed_vertex": arbitrary_decision,
        "arbitrary_vertex_evidence_ids": arbitrary_ev,
        "self_centeredness_required": self_decision,
        "self_centeredness_evidence_ids": self_ev,
        "equality_case_applicable": equality_decision,
        "equality_applicability_evidence_ids": equality_ev,
        "witness_cardinality_established": cardinality_decision,
        "witness_cardinality_expression": cardinality_expression,
        "cardinality_evidence_ids": cardinality_ev,
        "bound_offset_from_d_plus_lambda": (
            offset if cardinality_decision == "yes" and offset is not None else ""
        ),
    }
    diagnostics = {
        "allowed_pdf_page_ordinals": sorted(allowed),
        "bound_offset": offset,
        "bound_candidate_excerpts": bound_excerpts,
    }
    return row, evidence, diagnostics


def unclear_prior_row() -> dict[str, Any]:
    return {
        "construction": "published_2004_witness",
        "source_year": 2004,
        "vertex_fixed_before_construction": "unclear",
        "vertex_fixed_evidence_ids": "",
        "arbitrary_prescribed_vertex": "unclear",
        "arbitrary_vertex_evidence_ids": "",
        "self_centeredness_required": "unclear",
        "self_centeredness_evidence_ids": "",
        "equality_case_applicable": "unclear",
        "equality_applicability_evidence_ids": "",
        "witness_cardinality_established": "unclear",
        "witness_cardinality_expression": "unclear",
        "cardinality_evidence_ids": "",
        "bound_offset_from_d_plus_lambda": "",
    }


def comparison_objects(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    criteria = [
        ("vertex_fixed_before_construction", "vertex_fixed_evidence_ids"),
        ("arbitrary_prescribed_vertex", "arbitrary_vertex_evidence_ids"),
        ("self_centeredness_required", "self_centeredness_evidence_ids"),
        ("equality_case_applicable", "equality_applicability_evidence_ids"),
        ("witness_cardinality_established", "cardinality_evidence_ids"),
    ]
    objects: list[dict[str, Any]] = []
    for criterion, evidence_field in criteria:
        item: dict[str, Any] = {"criterion": criterion, "constructions": {}}
        for row in rows:
            construction = str(row.get("construction"))
            item["constructions"][construction] = {
                "decision": row.get(criterion, "unclear"),
                "evidence_ids": [
                    value
                    for value in str(row.get(evidence_field, "")).split(";")
                    if value
                ],
            }
            if criterion == "witness_cardinality_established":
                item["constructions"][construction]["expression"] = row.get(
                    "witness_cardinality_expression", "unclear"
                )
        objects.append(item)
    return objects


def ensure_decision_integrity(
    rows: list[dict[str, Any]], evidence: list[dict[str, Any]]
) -> list[str]:
    problems: list[str] = []
    evidence_by_id = {
        str(item.get("evidence_id")): item
        for item in evidence
        if item.get("evidence_id")
    }
    mappings = [
        ("vertex_fixed_before_construction", "vertex_fixed_evidence_ids"),
        ("arbitrary_prescribed_vertex", "arbitrary_vertex_evidence_ids"),
        ("self_centeredness_required", "self_centeredness_evidence_ids"),
        ("equality_case_applicable", "equality_applicability_evidence_ids"),
        ("witness_cardinality_established", "cardinality_evidence_ids"),
    ]
    for row in rows:
        for decision_field, evidence_field in mappings:
            decision = row.get(decision_field)
            if decision not in DECISIONS:
                row[decision_field] = "unclear"
                problems.append(
                    f"invalid decision normalized to unclear: "
                    f"{row.get('construction')}.{decision_field}"
                )
                decision = "unclear"
            evidence_ids = [
                value
                for value in str(row.get(evidence_field, "")).split(";")
                if value
            ]
            valid_anchored = [
                evidence_by_id[value]
                for value in evidence_ids
                if value in evidence_by_id
                and evidence_by_id[value].get("pdf_page_index") is not None
            ]
            if decision in {"yes", "no"} and not valid_anchored:
                row[decision_field] = "unclear"
                problems.append(
                    f"unsupported decision downgraded to unclear: "
                    f"{row.get('construction')}.{decision_field}"
                )
    return problems


def write_minimal_expected_outputs(
    source_record: dict[str, Any],
    theorem_location: dict[str, Any],
    rows: list[dict[str, Any]],
    evidence_document: dict[str, Any],
) -> None:
    atomic_write_json(PRIOR_DIR / "prior_work_source.json", source_record)
    clean_location = dict(theorem_location)
    clean_location.pop("_internal", None)
    atomic_write_json(PRIOR_DIR / "theorem_location.json", clean_location)
    csv_fields = [
        "construction",
        "source_year",
        "vertex_fixed_before_construction",
        "vertex_fixed_evidence_ids",
        "arbitrary_prescribed_vertex",
        "arbitrary_vertex_evidence_ids",
        "self_centeredness_required",
        "self_centeredness_evidence_ids",
        "equality_case_applicable",
        "equality_applicability_evidence_ids",
        "witness_cardinality_established",
        "witness_cardinality_expression",
        "cardinality_evidence_ids",
        "bound_offset_from_d_plus_lambda",
        "equality_case_bound_difference_current_minus_2004",
        "difference_status",
    ]
    atomic_write_csv(PRIOR_DIR / "witness_comparison.csv", rows, csv_fields)
    atomic_write_json(PRIOR_DIR / "related_work_evidence.json", evidence_document)


def main() -> int:
    PRIOR_DIR.mkdir(parents=True, exist_ok=True)
    API_DIR.mkdir(parents=True, exist_ok=True)
    warnings: list[str] = []
    errors: list[str] = []
    request_log: list[dict[str, Any]] = []
    project_root = discover_project_root(SCRIPT_PATH)
    repository_root = discover_repository_root(project_root)
    manuscript_dir = discover_manuscript_dir(project_root)
    safe_print(f"Project root: {project_root}")
    safe_print(f"Manuscript directory: {manuscript_dir}")

    files = manuscript_files(manuscript_dir)
    bib_paths = sorted(manuscript_dir.rglob("*.bib"))
    if not bib_paths:
        bib_paths = sorted(project_root.rglob("*.bib"))[:50]
    safe_print(f"Scanning {len(bib_paths)} bibliography file(s) and {len(files)} manuscript file(s)")
    selected_citation, citation_candidates, citation_unique = select_2004_citation(
        bib_paths, files
    )
    if selected_citation:
        safe_print(
            f"Selected 2004 citation: {selected_citation.get('key')} "
            f"(score {selected_citation.get('relevance_score')})"
        )
    else:
        errors.append(
            "No unique 2004 bibliography entry associated jointly with diameter and "
            "local independence was resolved."
        )
        safe_print("No unique target citation was resolved; downstream decisions will be unclear")

    bib_metadata = metadata_from_bib(selected_citation)
    local_source, local_source_details = find_local_source(
        bib_metadata, project_root, repository_root, manuscript_dir, warnings
    )
    if local_source:
        safe_print(f"Using matched local source: {local_source}")
    else:
        safe_print("No matching cached local full text was found")

    need_api = (
        local_source is None
        or not bib_metadata.get("doi")
        or not bib_metadata.get("url")
    )
    crossref_raw: dict[str, Any] | None = None
    crossref_selected: dict[str, Any] | None = None
    openalex_raw: dict[str, Any] | None = None
    openalex_selected: dict[str, Any] | None = None
    if selected_citation and need_api:
        safe_print("Querying Crossref for exact-match metadata")
        crossref_raw, crossref_selected = query_crossref(
            bib_metadata, request_log, errors
        )
        if crossref_raw is not None:
            atomic_write_json(API_DIR / "crossref_response.json", crossref_raw)
        safe_print("Querying OpenAlex for exact-match metadata and an open-access PDF record")
        openalex_raw, openalex_selected = query_openalex(
            bib_metadata, request_log, errors
        )
        if openalex_raw is not None:
            atomic_write_json(API_DIR / "openalex_response.json", openalex_raw)

    metadata = merge_metadata(
        bib_metadata, crossref_selected, openalex_selected, warnings
    )
    downloaded_url: str | None = None
    if local_source is None and openalex_selected is not None:
        oa_urls = openalex_oa_pdf_urls(openalex_selected)
        if oa_urls:
            local_source, downloaded_url = download_open_pdf(
                oa_urls, PRIOR_DIR / "source.pdf", errors
            )
            if local_source:
                local_source_details = {
                    "path": str(local_source.resolve()),
                    "match_score": openalex_selected.get("_match_score"),
                    "selection": "downloaded only from an OpenAlex-recorded open-access PDF URL",
                }
        else:
            warnings.append(
                "The matched OpenAlex record did not expose a direct open-access pdf_url; "
                "no landing page was scraped."
            )
    if local_source is None:
        stale_extraction = PRIOR_DIR / "source_pages.txt"
        if stale_extraction.exists():
            try:
                stale_extraction.unlink()
            except OSError as error:
                warnings.append(f"could not remove stale source extraction: {error}")

    source_url = (
        downloaded_url
        or metadata.get("url")
        or (crossref_selected.get("URL") if crossref_selected else None)
        or (openalex_selected.get("id") if openalex_selected else None)
    )
    metadata_core = {
        "title": metadata.get("title"),
        "authors": metadata.get("authors") or [],
        "year": metadata.get("year"),
        "doi": metadata.get("doi"),
        "journal": metadata.get("journal"),
        "volume": metadata.get("volume"),
        "pages": metadata.get("pages"),
        "source_url": source_url,
    }
    if local_source:
        source_hash = sha256_file(local_source)
        source_hash_scope = "full_text_file"
    else:
        source_hash = sha256_json(metadata_core)
        source_hash_scope = "canonical_metadata_record_only"

    source_record = {
        "schema_version": "prior_work_source.v1",
        **metadata_core,
        "doi_status": (
            "resolved"
            if metadata.get("doi")
            else (
                "not_found_in_matched_public_records"
                if crossref_raw is not None or openalex_raw is not None
                else "unresolved"
            )
        ),
        "source_hash": source_hash,
        "source_hash_algorithm": "sha256",
        "source_hash_scope": source_hash_scope,
        "full_text_available": local_source is not None,
        "full_text_path": str(local_source.resolve()) if local_source else None,
        "full_text_origin": (
            "openalex_recorded_open_access_pdf"
            if downloaded_url
            else ("local_cache" if local_source else None)
        ),
        "local_source_match": local_source_details,
        "bibliography_key": selected_citation.get("key") if selected_citation else None,
        "bibliography_path": (
            selected_citation.get("bib_path") if selected_citation else None
        ),
        "bibliography_entry_hash_sha256": (
            selected_citation.get("raw_hash_sha256") if selected_citation else None
        ),
        "citation_resolution": {
            "unique": citation_unique,
            "candidate_count": len(citation_candidates),
            "selected_score": (
                selected_citation.get("relevance_score") if selected_citation else None
            ),
            "candidates": [
                {
                    "key": candidate.get("key"),
                    "title": candidate.get("fields", {}).get("title"),
                    "authors": parse_authors(
                        candidate.get("fields", {}).get("author")
                    ),
                    "year": year_from_value(
                        candidate.get("fields", {}).get("year")
                    ),
                    "relevance_score": candidate.get("relevance_score"),
                    "citation_contexts": candidate.get("contexts", []),
                }
                for candidate in citation_candidates
            ],
        },
        "public_record_matches": {
            "crossref": (
                {
                    "match_score": crossref_selected.get("_match_score"),
                    "doi": crossref_selected.get("DOI"),
                    "url": crossref_selected.get("URL"),
                }
                if crossref_selected
                else None
            ),
            "openalex": (
                {
                    "match_score": openalex_selected.get("_match_score"),
                    "id": openalex_selected.get("id"),
                    "doi": openalex_selected.get("doi"),
                    "open_access": openalex_selected.get("open_access"),
                    "recorded_open_pdf_urls": openalex_oa_pdf_urls(
                        openalex_selected
                    ),
                }
                if openalex_selected
                else None
            ),
        },
        "api_request_log": request_log,
        "generated_at": utc_now(),
    }

    theorem_location: dict[str, Any] = {
        "schema_version": "theorem_location.v1",
        "location_status": "unclear",
        "reason": "No page-preserving 2004 full text was available.",
        "source_path": None,
        "section": None,
        "section_number": None,
        "theorem_type": None,
        "theorem_number": None,
        "printed_page": None,
        "printed_page_method": "unknown",
        "pdf_page_index": None,
        "pdf_page_index_zero_based": None,
        "proof_span": None,
        "candidates": [],
    }
    prior_pages: list[Page] = []
    if local_source:
        try:
            safe_print("Extracting the 2004 source with page boundaries preserved")
            prior_pages = extract_pages(local_source)
            atomic_write_text(PRIOR_DIR / "source_pages.txt", render_pages(prior_pages))
            theorem_location = locate_target_theorem(
                prior_pages, metadata, local_source
            )
            theorem_location["schema_version"] = "theorem_location.v1"
            safe_print(
                "Theorem location status: "
                f"{theorem_location.get('location_status')}"
            )
        except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
            errors.append(f"page-preserving source extraction failed: {error}")

    current_rows, current_evidence, current_diagnostics = current_evidence_and_rows(
        manuscript_dir, files, warnings
    )
    if prior_pages and theorem_location.get("location_status") in {
        "verified",
        "candidate",
    }:
        prior_row, prior_evidence, prior_diagnostics = prior_evidence_and_row(
            prior_pages, local_source or Path("."), metadata, theorem_location
        )
    else:
        prior_row = unclear_prior_row()
        prior_evidence = []
        prior_diagnostics = {
            "allowed_pdf_page_ordinals": [],
            "bound_offset": None,
            "bound_candidate_excerpts": [],
        }
    rows = current_rows + [prior_row]
    all_evidence = current_evidence + prior_evidence
    if prior_row.get("equality_case_applicable") in {"yes", "no"}:
        current_target_row = next(
            (
                row
                for row in current_rows
                if row.get("construction") == "current_equality_case_witness"
            ),
            {},
        )
        current_target_id = current_target_row.get("cardinality_evidence_ids")
        if current_target_id:
            existing_ids = str(
                prior_row.get("equality_applicability_evidence_ids", "")
            )
            prior_row["equality_applicability_evidence_ids"] = ";".join(
                value for value in (existing_ids, str(current_target_id)) if value
            )
    integrity_warnings = ensure_decision_integrity(rows, all_evidence)
    warnings.extend(integrity_warnings)

    current_equality_row = next(
        (
            row
            for row in rows
            if row.get("construction") == "current_equality_case_witness"
        ),
        {},
    )
    published_row = next(
        (
            row
            for row in rows
            if row.get("construction") == "published_2004_witness"
        ),
        {},
    )
    current_offset = current_equality_row.get("bound_offset_from_d_plus_lambda")
    prior_offset = published_row.get("bound_offset_from_d_plus_lambda")
    if isinstance(current_offset, int) and isinstance(prior_offset, int):
        cardinality_difference: int | None = current_offset - prior_offset
        difference_status = "computed_from_page_anchored_guaranteed_bounds"
    else:
        cardinality_difference = None
        difference_status = "unclear_due_to_missing_page_anchored_bound"
    for row in rows:
        row["equality_case_bound_difference_current_minus_2004"] = (
            cardinality_difference if cardinality_difference is not None else ""
        )
        row["difference_status"] = difference_status

    evidence_document = {
        "schema_version": "related_work_evidence.v1",
        "decision_vocabulary": ["yes", "no", "unclear"],
        "rubric": {
            "evidence_rule": (
                "A yes or no requires affirmative textual or logical evidence on an "
                "identified source page. Missing terminology is never evidence of absence; "
                "unsupported fields are unclear."
            ),
            "vertex_fixed_before_construction": (
                "yes iff the source fixes the neighborhood vertex before constructing the "
                "path/geodesic witness; no requires an explicit contrary order; otherwise unclear."
            ),
            "arbitrary_prescribed_vertex": (
                "yes iff the claim/proof explicitly quantifies over an arbitrary or every "
                "vertex; no iff it explicitly selects the vertex by a maximizing or other "
                "dependent property; otherwise unclear."
            ),
            "self_centeredness_required": (
                "yes iff self-centeredness, or every vertex being diametral, is an explicit "
                "logical hypothesis for the construction's claimed bound; no iff the same "
                "construction is proved for all connected graphs; otherwise unclear."
            ),
            "equality_case_applicable": (
                "yes iff the proved witness guarantee reaches d+lambda(G), the target when "
                "average eccentricity equals diameter; no iff its page-anchored theorem-level "
                "guarantee is only d+lambda(G)-1; otherwise unclear. This classifies the proved "
                "guarantee, not possible unstated augmentations."
            ),
            "witness_cardinality_established": (
                "yes iff a page explicitly establishes the reported witness-order expression; "
                "no requires an explicit contradiction; otherwise unclear."
            ),
            "difference_definition": (
                "current equality-case guaranteed bound offset minus the 2004 guaranteed "
                "bound offset, both relative to d+lambda(G). It is not an assertion that every "
                "constructed set has exactly that size."
            ),
        },
        "comparisons": comparison_objects(rows),
        "equality_case_cardinality_difference": {
            "current_expression": current_equality_row.get(
                "witness_cardinality_expression", "unclear"
            ),
            "published_2004_expression": published_row.get(
                "witness_cardinality_expression", "unclear"
            ),
            "current_minus_2004": cardinality_difference,
            "status": difference_status,
            "evidence_ids": [
                value
                for value in (
                    current_equality_row.get("cardinality_evidence_ids"),
                    published_row.get("cardinality_evidence_ids"),
                )
                if value
            ],
        },
        "evidence": all_evidence,
        "diagnostics": {
            "current_manuscript": current_diagnostics,
            "published_2004": prior_diagnostics,
        },
        "generated_at": utc_now(),
    }
    write_minimal_expected_outputs(
        source_record, theorem_location, rows, evidence_document
    )

    decision_counts = {"yes": 0, "no": 0, "unclear": 0}
    for row in rows:
        for field in (
            "vertex_fixed_before_construction",
            "arbitrary_prescribed_vertex",
            "self_centeredness_required",
            "equality_case_applicable",
            "witness_cardinality_established",
        ):
            value = row.get(field, "unclear")
            if value in decision_counts:
                decision_counts[value] += 1
    prior_unclear = sum(
        1
        for field in (
            "vertex_fixed_before_construction",
            "arbitrary_prescribed_vertex",
            "self_centeredness_required",
            "equality_case_applicable",
            "witness_cardinality_established",
        )
        if prior_row.get(field) == "unclear"
    )
    precise_location = theorem_location.get("location_status") == "verified"
    complete = (
        citation_unique
        and local_source is not None
        and precise_location
        and prior_unclear == 0
        and cardinality_difference is not None
    )
    results = {
        "schema_version": "results.v1",
        "status": "complete" if complete else "partial",
        "project_root": str(project_root.resolve()),
        "manuscript_directory": str(manuscript_dir.resolve()),
        "citation_candidate_count": len(citation_candidates),
        "citation_uniquely_resolved": citation_unique,
        "selected_bibliography_key": (
            selected_citation.get("key") if selected_citation else None
        ),
        "metadata": {
            "title_resolved": bool(metadata.get("title")),
            "authors_resolved": bool(metadata.get("authors")),
            "year_resolved": bool(metadata.get("year")),
            "doi": metadata.get("doi"),
            "doi_status": source_record["doi_status"],
            "source_url_resolved": bool(source_url),
        },
        "full_text_available": local_source is not None,
        "full_text_source_hash_sha256": (
            source_hash if source_hash_scope == "full_text_file" else None
        ),
        "theorem_location_status": theorem_location.get("location_status"),
        "theorem_number": theorem_location.get("theorem_number"),
        "printed_page": theorem_location.get("printed_page"),
        "pdf_page_index": theorem_location.get("pdf_page_index"),
        "prior_classification_unclear_count": prior_unclear,
        "classification_counts": decision_counts,
        "equality_case_cardinality_difference_current_minus_2004": cardinality_difference,
        "difference_status": difference_status,
        "outputs": {
            "prior_work_source": "prior_work/prior_work_source.json",
            "theorem_location": "prior_work/theorem_location.json",
            "witness_comparison": "prior_work/witness_comparison.csv",
            "related_work_evidence": "prior_work/related_work_evidence.json",
        },
        "warnings": warnings,
        "errors": errors,
        "generated_at": utc_now(),
    }

    seed_path = OUTPUT_ROOT / "research_seed.json"
    if (
        prior_row.get("equality_case_applicable") == "yes"
        and prior_row.get("witness_cardinality_established") == "yes"
        and precise_location
    ):
        research_seed = {
            "title": "The 2004 witness may already reach the claimed equality-case target",
            "summary": (
                "Page-anchored evidence indicates that the published 2004 witness guarantees "
                "at least d+lambda(G), contrary to the manuscript's one-vertex novelty boundary. "
                "This requires manual proof comparison before any novelty claim is retained."
            ),
            "seed_type": "prior_work_contradiction",
            "trigger": (
                "The conservative rubric classified the published witness as equality-case "
                "applicable with a verified d+lambda(G) guarantee."
            ),
            "follow_up_questions": [
                "Does the 2004 construction use self-centeredness or another hypothesis?",
                "Is its d+lambda(G) expression a witness bound or only a nearby unrelated formula?",
                "Which present theorem claims must be narrowed if the match survives manual review?",
            ],
            "tags": [
                "graph-theory",
                "prior-work",
                "induced-bipartite-subgraph",
                "novelty-audit",
            ],
            "confidence": "medium",
            "evidence_paths": [
                "prior_work/theorem_location.json",
                "prior_work/related_work_evidence.json",
                "prior_work/source_pages.txt",
            ],
        }
        atomic_write_json(seed_path, research_seed)
        results["research_seed"] = research_seed
    elif seed_path.exists():
        try:
            seed_path.unlink()
        except OSError as error:
            warnings.append(f"could not remove stale research_seed.json: {error}")

    atomic_write_json(OUTPUT_ROOT / "results.json", results)
    safe_print(
        f"Finished with status={results['status']}; "
        f"theorem_location={results['theorem_location_status']}; "
        f"prior_unclear={prior_unclear}"
    )
    return 0


def emergency_outputs(error: BaseException) -> None:
    PRIOR_DIR.mkdir(parents=True, exist_ok=True)
    message = f"{type(error).__name__}: {error}"
    source_record = {
        "schema_version": "prior_work_source.v1",
        "title": None,
        "authors": [],
        "year": 2004,
        "doi": None,
        "source_url": None,
        "source_hash": sha256_json({"fatal_error": message}),
        "source_hash_algorithm": "sha256",
        "source_hash_scope": "fatal_error_record_only",
        "full_text_available": False,
        "fatal_error": message,
    }
    theorem_location = {
        "schema_version": "theorem_location.v1",
        "location_status": "unclear",
        "reason": message,
        "section": None,
        "theorem_number": None,
        "printed_page": None,
        "pdf_page_index": None,
        "proof_span": None,
    }
    rows = [unclear_prior_row()]
    evidence_document = {
        "schema_version": "related_work_evidence.v1",
        "decision_vocabulary": ["yes", "no", "unclear"],
        "comparisons": comparison_objects(rows),
        "evidence": [],
        "fatal_error": message,
    }
    write_minimal_expected_outputs(
        source_record, theorem_location, rows, evidence_document
    )
    atomic_write_json(
        OUTPUT_ROOT / "results.json",
        {
            "schema_version": "results.v1",
            "status": "failed",
            "errors": [message],
            "outputs": {
                "prior_work_source": "prior_work/prior_work_source.json",
                "theorem_location": "prior_work/theorem_location.json",
                "witness_comparison": "prior_work/witness_comparison.csv",
                "related_work_evidence": "prior_work/related_work_evidence.json",
            },
            "generated_at": utc_now(),
        },
    )


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except BaseException as fatal_error:
        safe_print(f"Fatal error: {type(fatal_error).__name__}: {fatal_error}", file=sys.stderr)
        try:
            emergency_outputs(fatal_error)
        except BaseException as output_error:
            safe_print(
                f"Could not write emergency outputs: "
                f"{type(output_error).__name__}: {output_error}",
                file=sys.stderr,
            )
        raise SystemExit(1)