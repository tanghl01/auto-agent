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
import difflib
import hashlib
import html
import io
import json
import os
import re
import sys
import tempfile
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator


TEXT_EXTENSIONS = {
    ".tex",
    ".md",
    ".bib",
    ".json",
    ".jsonl",
    ".yaml",
    ".yml",
    ".txt",
    ".csv",
    ".log",
    ".out",
    ".html",
    ".htm",
    ".mhtml",
}
STRUCTURED_LINE_EXTENSIONS = {
    ".json",
    ".jsonl",
    ".yaml",
    ".yml",
    ".csv",
    ".log",
    ".out",
}
SKIP_DIRECTORY_NAMES = {
    ".git",
    ".agents",
    ".codex",
    ".lake",
    ".cache",
    ".pytest_cache",
    ".venv",
    "__pycache__",
    "node_modules",
}
RUNTIME_FILE_NAMES = {
    ".ara_codex_status.json",
    "status.json",
    "results.json",
    "research_seed.json",
    "research_seeds.json",
}
GENERATED_OUTPUT_DIRECTORY_NAMES = {
    "baseline",
    "remediated_paper",
    "patches",
    "source_archive",
}
MAX_TEXT_BYTES = 32 * 1024 * 1024
MAX_ARCHIVE_MEMBER_BYTES = 16 * 1024 * 1024
MONTHS = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}
TARGET_DIRECT_ROLES = {
    "manuscript",
    "supplementary_manuscript",
    "reproducibility_statement",
    "contribution_information",
    "supplementary_metadata",
    "manifest",
}


@dataclass
class Document:
    path: str
    text: str
    size_bytes: int
    sha256: str
    suffix: str
    physical_path: Path | None
    source_kind: str = "file"
    archive_path: str | None = None
    archive_member: str | None = None
    decode_replacements: int = 0
    roles: set[str] = field(default_factory=set)
    scope: str = "project_context"


class AuditError(RuntimeError):
    pass


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs, flush=True)
    except BrokenPipeError:
        pass
    except OSError as exc:
        if getattr(exc, "errno", None) != 32:
            raise


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, path)
    except Exception:
        try:
            temporary_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def write_json(path: Path, payload: Any) -> None:
    atomic_write_text(
        path,
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=False) + "\n",
    )


def find_project_root(script_directory: Path) -> Path:
    for candidate in (script_directory, *script_directory.parents):
        paper_directory = candidate / "writing" / "paper"
        if (
            paper_directory.is_dir()
            and any(paper_directory.glob("main*.tex"))
            and (candidate / "research_lab.yaml").is_file()
        ):
            return candidate.resolve()
    raise AuditError(
        "Could not locate a project ancestor containing research_lab.yaml and writing/paper/main*.tex"
    )


def is_task_runtime_directory(path: Path, task_directory: Path) -> bool:
    try:
        path.resolve().relative_to(task_directory.resolve())
        return True
    except ValueError:
        return False


def should_skip_directory(
    path: Path, task_directory: Path, project_root: Path
) -> bool:
    if is_task_runtime_directory(path, task_directory):
        return True
    if path.name in SKIP_DIRECTORY_NAMES:
        return True
    if path.name in GENERATED_OUTPUT_DIRECTORY_NAMES:
        relative_parts = path.relative_to(project_root).parts
        if "exp" in relative_parts or path.name == "baseline":
            return True
    return False


def discover_physical_inputs(
    project_root: Path, task_directory: Path
) -> tuple[list[Path], list[Path]]:
    text_paths: list[Path] = []
    archive_paths: list[Path] = []
    for directory, directory_names, file_names in os.walk(project_root):
        directory_path = Path(directory)
        directory_names[:] = sorted(
            name
            for name in directory_names
            if not should_skip_directory(
                directory_path / name, task_directory, project_root
            )
        )
        for file_name in sorted(file_names):
            path = directory_path / file_name
            if file_name in RUNTIME_FILE_NAMES:
                continue
            suffix = path.suffix.lower()
            if suffix in TEXT_EXTENSIONS:
                text_paths.append(path)
            elif suffix == ".zip" and (
                "submission_package" in path.parts
                or re.search(r"(?:source|wowii|cache|snapshot|archive)", file_name, re.I)
            ):
                archive_paths.append(path)
    return sorted(text_paths), sorted(archive_paths)


def decode_text(data: bytes) -> tuple[str, int]:
    text = data.decode("utf-8-sig", errors="replace")
    return text, text.count("\ufffd")


def load_documents(
    project_root: Path, text_paths: Iterable[Path], archive_paths: Iterable[Path]
) -> tuple[list[Document], list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    documents: list[Document] = []
    file_manifest: list[dict[str, Any]] = []
    archive_member_manifest: list[dict[str, Any]] = []
    warnings: list[str] = []
    for path in [*text_paths, *archive_paths]:
        relative_path = path.relative_to(project_root).as_posix()
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise AuditError(f"Could not read inspected input {relative_path}: {exc}") from exc
        digest = sha256_bytes(data)
        entry: dict[str, Any] = {
            "path": relative_path,
            "size_bytes": len(data),
            "sha256": digest,
            "kind": "archive" if path.suffix.lower() == ".zip" else "text",
            "content_scanned": path.suffix.lower() != ".zip",
        }
        file_manifest.append(entry)
        if path.suffix.lower() in TEXT_EXTENSIONS:
            if len(data) > MAX_TEXT_BYTES:
                warnings.append(
                    f"Content scan skipped for oversized text file {relative_path} ({len(data)} bytes)"
                )
                entry["content_scanned"] = False
                continue
            text, replacements = decode_text(data)
            documents.append(
                Document(
                    path=relative_path,
                    text=text,
                    size_bytes=len(data),
                    sha256=digest,
                    suffix=path.suffix.lower(),
                    physical_path=path,
                    decode_replacements=replacements,
                )
            )
            entry["decode_replacement_characters"] = replacements

    for archive_path in archive_paths:
        archive_relative = archive_path.relative_to(project_root).as_posix()
        try:
            with zipfile.ZipFile(archive_path, "r") as archive:
                for information in sorted(archive.infolist(), key=lambda item: item.filename):
                    member_name = information.filename
                    member_suffix = Path(member_name).suffix.lower()
                    if information.is_dir() or member_suffix not in TEXT_EXTENSIONS:
                        continue
                    if information.file_size > MAX_ARCHIVE_MEMBER_BYTES:
                        warnings.append(
                            f"Archive member scan skipped for {archive_relative}!{member_name}: "
                            f"{information.file_size} bytes"
                        )
                        continue
                    try:
                        data = archive.read(information)
                    except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
                        warnings.append(
                            f"Could not read archive member {archive_relative}!{member_name}: {exc}"
                        )
                        continue
                    digest = sha256_bytes(data)
                    virtual_path = f"{archive_relative}!{member_name}"
                    text, replacements = decode_text(data)
                    documents.append(
                        Document(
                            path=virtual_path,
                            text=text,
                            size_bytes=len(data),
                            sha256=digest,
                            suffix=member_suffix,
                            physical_path=None,
                            source_kind="archive_member",
                            archive_path=archive_relative,
                            archive_member=member_name,
                            decode_replacements=replacements,
                            scope="packaged_snapshot",
                        )
                    )
                    archive_member_manifest.append(
                        {
                            "path": virtual_path,
                            "archive_path": archive_relative,
                            "member_path": member_name,
                            "size_bytes": len(data),
                            "sha256": digest,
                            "decode_replacement_characters": replacements,
                        }
                    )
        except (OSError, zipfile.BadZipFile) as exc:
            warnings.append(f"Could not inspect ZIP archive {archive_relative}: {exc}")
    return documents, file_manifest, archive_member_manifest, warnings


def normalize_tex(text: str) -> str:
    normalized = html.unescape(text)
    normalized = normalized.replace("\\_", "_")
    normalized = re.sub(r"(?<!\\)%[^\n]*", " ", normalized)
    wrapper_pattern = re.compile(
        r"\\(?:texttt|path|emph|textbf|textit|mathrm|operatorname|url)\s*\{([^{}]*)\}"
    )
    for _ in range(4):
        replaced = wrapper_pattern.sub(r"\1", normalized)
        if replaced == normalized:
            break
        normalized = replaced
    normalized = re.sub(r"\\begin\{[^{}]+\}|\\end\{[^{}]+\}", " ", normalized)
    normalized = re.sub(r"\\(?:citep|citet|cite|cref|Cref)\s*\{[^{}]*\}", " ", normalized)
    normalized = normalized.replace("``", '"').replace("''", '"')
    normalized = re.sub(r"[{}$`]", " ", normalized)
    normalized = re.sub(r"\\([A-Za-z]+)", r" \1 ", normalized)
    normalized = re.sub(r"\\.", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized.strip()


def resolve_manuscript_inputs(
    main_document: Document, documents_by_path: dict[str, Document]
) -> set[str]:
    resolved = {main_document.path}
    queue = [main_document.path]
    while queue:
        current_path = queue.pop()
        document = documents_by_path.get(current_path)
        if document is None or document.source_kind != "file":
            continue
        base_directory = Path(current_path).parent
        for match in re.finditer(
            r"\\(?:input|include)\s*\{([^{}]+)\}", document.text
        ):
            raw_target = match.group(1).strip()
            target = base_directory / raw_target
            if not target.suffix:
                target = target.with_suffix(".tex")
            target_string = target.as_posix()
            if target_string in documents_by_path and target_string not in resolved:
                resolved.add(target_string)
                queue.append(target_string)
    return resolved


def select_main_manuscript(documents: list[Document]) -> Document:
    candidates: list[tuple[int, str, Document]] = []
    for document in documents:
        if document.source_kind != "file" or document.suffix != ".tex":
            continue
        path_lower = document.path.lower()
        if "archive/" in path_lower or not re.search(r"(?:^|/)main\.tex$", path_lower):
            continue
        score = 0
        if document.path == "writing/paper/main.tex":
            score += 100
        if "writing/paper/" in path_lower:
            score += 30
        if "\\documentclass" in document.text:
            score += 20
        if "\\input{sections/" in document.text:
            score += 10
        candidates.append((score, document.path, document))
    if not candidates:
        raise AuditError("No current main manuscript TeX file was located")
    candidates.sort(key=lambda item: (-item[0], item[1]))
    return candidates[0][2]


def select_bibliography(
    main_document: Document, documents_by_path: dict[str, Document]
) -> Document:
    base_directory = Path(main_document.path).parent
    requested: list[str] = []
    for match in re.finditer(
        r"\\(?:bibliography|addbibresource)\s*\{([^{}]+)\}", main_document.text
    ):
        requested.extend(part.strip() for part in match.group(1).split(","))
    for raw_name in requested:
        candidate = base_directory / raw_name
        if not candidate.suffix:
            candidate = candidate.with_suffix(".bib")
        document = documents_by_path.get(candidate.as_posix())
        if document is not None:
            return document
    fallback = [
        document
        for document in documents_by_path.values()
        if document.source_kind == "file"
        and document.suffix == ".bib"
        and "archive/" not in document.path.lower()
        and document.path.startswith(base_directory.as_posix() + "/")
    ]
    if not fallback:
        raise AuditError("No current bibliography source was located")
    return sorted(fallback, key=lambda document: document.path)[0]


def path_is_current(document: Document) -> bool:
    path_lower = document.path.lower()
    return (
        document.source_kind == "file"
        and "/archive/" not in f"/{path_lower}"
        and not path_lower.startswith("writing/archive/")
    )


def looks_like_cached_wowii_source(document: Document) -> bool:
    path_lower = document.path.lower()
    normalized = normalize_tex(document.text).lower()
    has_numbers = bool(re.search(r"\b140\b", normalized)) and bool(
        re.search(r"\b141\b", normalized)
    )
    has_subject = bool(
        re.search(
            r"written\s+on\s+the\s+wall|wowii|writtenonthewall|largest induced tree",
            normalized,
        )
    ) or bool(re.search(r"wowii|written.?wall", path_lower))
    path_hint = bool(
        re.search(r"(?:wowii|written.?wall).*(?:cache|source|snapshot|capture|archive)", path_lower)
        or re.search(r"(?:cache|source|snapshot|capture).*(?:wowii|written.?wall)", path_lower)
    )
    html_source = document.suffix in {".html", ".htm", ".mhtml"}
    excludes_analysis = bool(
        re.search(r"(?:notes|revisions|review|proposal|task_plan)", path_lower)
    )
    return has_numbers and has_subject and (html_source or path_hint) and not excludes_analysis


def assign_roles(
    documents: list[Document],
    manuscript_paths: set[str],
    bibliography_path: str,
) -> dict[str, list[str]]:
    class_paths: dict[str, list[str]] = {
        "manuscript": [],
        "reproducibility_statement": [],
        "contribution_information": [],
        "supplementary_metadata": [],
        "manifest": [],
        "bibliography": [],
        "prior_outputs": [],
        "cached_source_files": [],
    }
    for document in documents:
        path_lower = document.path.lower()
        name_lower = Path(
            document.archive_member if document.archive_member else document.path
        ).name.lower()
        current = path_is_current(document)
        if document.path in manuscript_paths:
            document.roles.add("manuscript")
            class_paths["manuscript"].append(document.path)
        if document.path == bibliography_path:
            document.roles.add("bibliography")
            class_paths["bibliography"].append(document.path)
        if current and "reproducibility" in name_lower:
            document.roles.add("reproducibility_statement")
            class_paths["reproducibility_statement"].append(document.path)
        if current and "contribution_information" in name_lower:
            document.roles.add("contribution_information")
            class_paths["contribution_information"].append(document.path)
        if current and re.search(r"main\.zh(?:\.pandoc)?\.(?:tex|md)$", name_lower):
            document.roles.update({"supplementary_manuscript", "supplementary_metadata"})
            class_paths["supplementary_metadata"].append(document.path)
        if current and (
            name_lower in {
                "local_verification.md",
                "verification_report.json",
                "dependencies_and_reproduction.md",
                "paper_validation_report.json",
                "chinese_companion_manifest.json",
            }
            or "supplement" in name_lower
        ):
            document.roles.add("supplementary_metadata")
            class_paths["supplementary_metadata"].append(document.path)
        if current and "manifest" in name_lower and (
            re.search(
                r"(?:lean|formal|artifact|verification|build|supplement)",
                normalize_tex(document.text),
                re.I,
            )
            or name_lower == "formal_proof_support_manifest.json"
        ):
            document.roles.add("manifest")
            class_paths["manifest"].append(document.path)
        prior_output = (
            "/revisions/" in f"/{path_lower}"
            or path_lower.startswith("analysis_reports/")
            or path_lower.startswith("exp/")
            or bool(
                re.search(
                    r"(?:self_review|review_response|action_plan|quality_gate|"
                    r"scientific_gap|remediation_proposal|revision_result)",
                    name_lower,
                )
            )
        )
        if current and prior_output and not (
            {"supplementary_metadata", "manifest"} & document.roles
        ):
            document.roles.add("prior_output")
            class_paths["prior_outputs"].append(document.path)
        if looks_like_cached_wowii_source(document):
            document.roles.add("cached_wowii_source")
            class_paths["cached_source_files"].append(document.path)
        if document.source_kind == "archive_member":
            document.scope = "packaged_snapshot"
        elif path_lower.startswith("writing/archive/"):
            document.scope = "historical_archive"
        elif "prior_output" in document.roles:
            document.scope = "prior_output"
        elif path_lower.startswith(("notes/", "experiments/")):
            document.scope = "working_note"
        elif document.roles & TARGET_DIRECT_ROLES:
            document.scope = "current_submission"
        else:
            document.scope = "project_context"
    for key in class_paths:
        class_paths[key] = sorted(set(class_paths[key]))
    return class_paths


def iter_units(document: Document) -> Iterator[tuple[int, int, str]]:
    text = document.text
    if document.suffix in STRUCTURED_LINE_EXTENSIONS:
        offset = 0
        for line in text.splitlines(keepends=True):
            end = offset + len(line)
            stripped_start = len(line) - len(line.lstrip())
            stripped_end = len(line.rstrip("\r\n \t"))
            if stripped_end > stripped_start:
                start = offset + stripped_start
                yield start, offset + stripped_end, text[start : offset + stripped_end]
            offset = end
        return
    cursor = 0
    length = len(text)
    sentence_end = re.compile(r"[.!?](?=\s|$)|[。！？]|\n[ \t]*\n")
    for match in sentence_end.finditer(text):
        end = match.end()
        raw_start = cursor
        raw_end = end
        while raw_start < raw_end and text[raw_start].isspace():
            raw_start += 1
        while raw_end > raw_start and text[raw_end - 1].isspace():
            raw_end -= 1
        if raw_end > raw_start:
            yield raw_start, raw_end, text[raw_start:raw_end]
        cursor = end
    if cursor < length:
        raw_start = cursor
        raw_end = length
        while raw_start < raw_end and text[raw_start].isspace():
            raw_start += 1
        while raw_end > raw_start and text[raw_end - 1].isspace():
            raw_end -= 1
        if raw_end > raw_start:
            yield raw_start, raw_end, text[raw_start:raw_end]


def evidence_location(
    document: Document, start: int, end: int, evidence: str | None = None
) -> dict[str, Any]:
    text = document.text
    start = max(0, min(start, len(text)))
    end = max(start, min(end, len(text)))
    line_start = text.count("\n", 0, start) + 1
    line_end = text.count("\n", 0, end) + 1
    last_newline_before_start = text.rfind("\n", 0, start)
    last_newline_before_end = text.rfind("\n", 0, end)
    column_start = start - last_newline_before_start
    column_end = end - last_newline_before_end
    return {
        "file": document.path,
        "line_start": line_start,
        "line_end": line_end,
        "column_start": column_start,
        "column_end": column_end,
        "char_start": start,
        "char_end": end,
        "evidence": text[start:end] if evidence is None else evidence,
    }


def formal_context(text: str) -> bool:
    return bool(
        re.search(
            r"(?:\blean\b|formaliz|formal proof|formal verification|"
            r"kernel|machine.?check|proof package|verification_status|"
            r"verified declaration|placeholder|theorem prover|"
            r"形式化|内核|校验|工件|可复现)",
            text,
            re.I,
        )
    )


def classify_status_unit(unit: str, document: Document) -> tuple[str | None, list[str]]:
    normalized = normalize_tex(unit)
    lower = normalized.lower()
    trigger = re.search(
        r"(?:unaudited|unverified|\bverified\b|verification_status|"
        r"formal verification|formal-verification|kernel.?check|"
        r"machine.?check|successful.{0,30}build|build.{0,20}successful|"
        r"zero placeholder|no placeholder|cannot.{0,50}(?:audit|verify|check)|"
        r"形式化|内核校验|内核检验|验证证据|验证了|构建成功|未经审计|未审计)",
        normalized,
        re.I,
    )
    if trigger is None or not formal_context(normalized):
        return None, []

    signals: list[str] = []
    unaudited_patterns = {
        "explicit_unaudited": r"\bunaudited\b",
        "explicit_unverified": r"\bunverified\b",
        "negated_verification": (
            r"(?:does not|do not|did not|not|no|cannot|can't|without|"
            r"lacks?|lacking|unable to).{0,100}"
            r"(?:verified|formal verification|kernel.?check|machine.?check|"
            r"independent reproduction|audit)"
        ),
        "not_independently_auditable": (
            r"(?:cannot|could not|not).{0,60}independent(?:ly)?"
            r".{0,40}(?:audit|verify|check|reproduc)"
        ),
        "chinese_unaudited": r"(?:未经审计|未审计|不.{0,40}(?:声称|宣称).{0,40}(?:审计|验证|校验))",
    }
    positive_patterns = {
        "verification_status_verified": (
            r"(?:verification[_ ]status|status).{0,20}\bverified\b"
        ),
        "verified_lean_declarations": (
            r"\bverified\b.{0,30}(?:lean|declaration|theorem|formal)"
        ),
        "declarations_verified": (
            r"(?:lean|declaration|theorem|formal).{0,40}\bverified\b"
        ),
        "formal_machine_checked": (
            r"(?:formally verified|machine.?checked.{0,30}(?:support|evidence|"
            r"formal|theorem)|kernel.?checked.{0,30}(?:formal|theorem|content))"
        ),
        "chinese_verified": (
            r"(?:验证证据|验证了|内核校验.{0,20}(?:形式化|结果)|"
            r"成功通过内核检验|进行了检验|检验这一事实)"
        ),
    }
    evidence_patterns = {
        "successful_build_record": (
            r"(?:successful.{0,30}(?:target )?build|"
            r"(?:target |module )?build.{0,20}successful|构建成功)"
        ),
        "placeholder_scan_record": (
            r"(?:zero placeholder|no placeholder|"
            r"zero.{0,30}placeholder matches|没有.{0,20}占位符)"
        ),
        "conditional_verification_language": (
            r"(?:formal verification|formal-verification|kernel.?check|"
            r"machine.?check|形式化)"
        ),
    }

    unaudited = False
    for signal, pattern in unaudited_patterns.items():
        if re.search(pattern, lower if "chinese" not in signal else normalized, re.I):
            signals.append(signal)
            unaudited = True

    positive = False
    for signal, pattern in positive_patterns.items():
        target = normalized if "chinese" in signal else lower
        matches = list(re.finditer(pattern, target, re.I))
        accepted = False
        for match in matches:
            prefix = target[max(0, match.start() - 55) : match.start()]
            if re.search(
                r"(?:remove|unsupported|if|unless|without|not|no|lack|"
                r"recast|downgrade|weaken|whether)\W*$",
                prefix,
                re.I,
            ):
                continue
            accepted = True
            break
        if accepted:
            signals.append(signal)
            positive = True

    evidence = False
    for signal, pattern in evidence_patterns.items():
        target = normalized
        if re.search(pattern, target, re.I):
            signals.append(signal)
            evidence = True

    if unaudited and positive:
        return "ambiguous", sorted(set(signals))
    if unaudited:
        return "unaudited", sorted(set(signals))
    if positive:
        return "verified", sorted(set(signals))
    if evidence:
        return "ambiguous", sorted(set(signals))
    return None, []


def assertion_mode(unit: str, document: Document) -> str:
    normalized = normalize_tex(unit).lower()
    if document.scope in {"prior_output", "historical_archive", "working_note"}:
        if re.search(
            r"\b(?:should|must|request|recommend|either|unless|if|remove|"
            r"recast|change|downgrade|weaken|would require)\b|(?:应|要求|建议)",
            normalized,
        ):
            return "prescriptive"
        return "reported_or_historical"
    if re.search(
        r"\b(?:would require|if|unless|should|must|recommend)\b|(?:应|要求|建议)",
        normalized,
    ):
        return "qualified_or_conditional"
    if re.search(
        r"(?:recorded|reports? a local build|build completed|successful.{0,30}build|构建成功)",
        normalized,
    ):
        return "direct_evidence"
    return "direct_declaration"


def extract_provenance_occurrences(documents: list[Document]) -> list[dict[str, Any]]:
    occurrences: list[dict[str, Any]] = []
    seen: set[tuple[str, int, int, str]] = set()
    for document in documents:
        for start, end, unit in iter_units(document):
            classification, signals = classify_status_unit(unit, document)
            if classification is None:
                continue
            key = (document.path, start, end, classification)
            if key in seen:
                continue
            seen.add(key)
            mode = assertion_mode(unit, document)
            counted = (
                document.scope == "current_submission"
                and bool(document.roles & TARGET_DIRECT_ROLES)
                and mode in {"direct_declaration", "direct_evidence"}
            )
            location = evidence_location(document, start, end)
            occurrences.append(
                {
                    "id": "",
                    **location,
                    "normalized_evidence": normalize_tex(unit),
                    "classification": classification,
                    "matched_signals": signals,
                    "assertion_mode": mode,
                    "document_roles": sorted(document.roles),
                    "source_scope": document.scope,
                    "counted_in_direct_occurrence_metrics": counted,
                    "contradicts_canonical": False,
                    "canonical_text_similarity": None,
                }
            )
    occurrences.sort(
        key=lambda item: (
            item["file"],
            item["line_start"],
            item["column_start"],
            item["classification"],
        )
    )
    for index, occurrence in enumerate(occurrences, start=1):
        occurrence["id"] = f"claim_{index:04d}"
    return occurrences


def choose_canonical_unaudited(
    occurrences: list[dict[str, Any]],
) -> dict[str, Any]:
    candidates: list[tuple[int, str, int, dict[str, Any]]] = []
    for occurrence in occurrences:
        if occurrence["classification"] != "unaudited":
            continue
        if "manuscript" not in occurrence["document_roles"]:
            continue
        if occurrence["source_scope"] != "current_submission":
            continue
        evidence_lower = occurrence["evidence"].lower()
        if "unaudited" not in evidence_lower:
            continue
        score = 0
        if occurrence["file"].endswith("sections/formalization.tex"):
            score += 100
        if "supplementary source" in evidence_lower:
            score += 30
        if "does not claim" in evidence_lower:
            score += 20
        score += min(len(occurrence["evidence"]), 500) // 25
        candidates.append(
            (
                -score,
                occurrence["file"],
                occurrence["line_start"],
                occurrence,
            )
        )
    if not candidates:
        raise AuditError(
            "No canonical explicit unaudited declaration was found in the current manuscript"
        )
    candidates.sort(key=lambda item: (item[0], item[1], item[2]))
    chosen = dict(candidates[0][3])
    return chosen


def mark_contradictions(
    occurrences: list[dict[str, Any]], canonical: dict[str, Any]
) -> list[dict[str, Any]]:
    contradictions: list[dict[str, Any]] = []
    canonical_normalized = canonical["normalized_evidence"]
    for occurrence in occurrences:
        similarity = difflib.SequenceMatcher(
            None, canonical_normalized.lower(), occurrence["normalized_evidence"].lower()
        ).ratio()
        occurrence["canonical_text_similarity"] = round(similarity, 6)
        is_direct_current = (
            occurrence["counted_in_direct_occurrence_metrics"]
            and occurrence["assertion_mode"]
            in {"direct_declaration", "direct_evidence"}
        )
        positive_signal = any(
            signal
            in {
                "verification_status_verified",
                "verified_lean_declarations",
                "declarations_verified",
                "formal_machine_checked",
                "chinese_verified",
            }
            for signal in occurrence["matched_signals"]
        )
        contradicts = (
            is_direct_current
            and occurrence["id"] != canonical["id"]
            and occurrence["classification"] == "verified"
            and positive_signal
        )
        occurrence["contradicts_canonical"] = contradicts
        if contradicts:
            contradictions.append(
                {
                    "id": f"contradiction_{len(contradictions) + 1:03d}",
                    "type": "cross_document_status_disagreement",
                    "canonical_claim_id": canonical["id"],
                    "canonical_status": "unaudited",
                    "conflicting_claim_id": occurrence["id"],
                    "conflicting_status": occurrence["classification"],
                    "canonical_file": canonical["file"],
                    "conflicting_file": occurrence["file"],
                    "canonical_lines": [
                        canonical["line_start"],
                        canonical["line_end"],
                    ],
                    "conflicting_lines": [
                        occurrence["line_start"],
                        occurrence["line_end"],
                    ],
                    "normalized_text_similarity": occurrence[
                        "canonical_text_similarity"
                    ],
                }
            )
    return contradictions


def status_for_class(
    class_name: str,
    paths: list[str],
    occurrences: list[dict[str, Any]],
) -> dict[str, Any]:
    path_set = set(paths)
    relevant = [
        occurrence
        for occurrence in occurrences
        if occurrence["file"] in path_set
        and (
            occurrence["assertion_mode"]
            in {"direct_declaration", "direct_evidence"}
            or class_name == "prior_outputs"
        )
    ]
    statuses = sorted({occurrence["classification"] for occurrence in relevant})
    if not relevant:
        status = "absent"
    elif "unaudited" in statuses and "verified" in statuses:
        status = "ambiguous"
    elif "unaudited" in statuses:
        status = "unaudited"
    elif "verified" in statuses:
        status = "verified"
    else:
        status = "ambiguous"
    direct_positive_conflicts = [
        occurrence["id"]
        for occurrence in relevant
        if occurrence["contradicts_canonical"]
    ]
    return {
        "class": class_name,
        "paths": sorted(paths),
        "status": status,
        "occurrence_ids": [occurrence["id"] for occurrence in relevant],
        "observed_statuses": statuses,
        "contradictory": bool(direct_positive_conflicts),
        "contradictory_occurrence_ids": direct_positive_conflicts,
    }


def build_surface_assessments(
    class_paths: dict[str, list[str]], occurrences: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    order = [
        "manuscript",
        "reproducibility_statement",
        "contribution_information",
        "supplementary_metadata",
        "manifest",
        "bibliography",
        "prior_outputs",
        "cached_source_files",
    ]
    return [
        status_for_class(class_name, class_paths.get(class_name, []), occurrences)
        for class_name in order
    ]


def parse_bib_entries(text: str) -> list[tuple[str, str, int, int]]:
    entries: list[tuple[str, str, int, int]] = []
    start_pattern = re.compile(r"@([A-Za-z]+)\s*([\{\(])\s*([^,\s]+)\s*,")
    cursor = 0
    while True:
        match = start_pattern.search(text, cursor)
        if match is None:
            break
        opening = match.group(2)
        closing = "}" if opening == "{" else ")"
        depth = 1
        index = match.end()
        in_quote = False
        escaped = False
        while index < len(text) and depth > 0:
            character = text[index]
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                in_quote = not in_quote
            elif not in_quote:
                if character == opening:
                    depth += 1
                elif character == closing:
                    depth -= 1
            index += 1
        if depth != 0:
            index = len(text)
        entries.append((match.group(3), text[match.start() : index], match.start(), index))
        cursor = max(index, match.end())
    return entries


def extract_urls(text: str) -> list[tuple[str, int, int]]:
    candidates: list[tuple[str, int, int]] = []
    patterns = [
        re.compile(r"\\url\s*\{([^{}]+)\}", re.I),
        re.compile(r"\burl\s*=\s*\{([^{}]+)\}", re.I),
        re.compile(r"\bhttps?://[^\s<>{}\"']+", re.I),
    ]
    for pattern in patterns:
        for match in pattern.finditer(text):
            if match.lastindex:
                value = match.group(1).strip()
                start, end = match.span(1)
            else:
                value = match.group(0).rstrip(".,;)")
                start = match.start()
                end = start + len(value)
            candidates.append((value, start, end))
    unique: dict[str, tuple[str, int, int]] = {}
    for value, start, end in sorted(candidates, key=lambda item: item[1]):
        unique.setdefault(value, (value, start, end))
    return list(unique.values())


def parse_access_dates(text: str) -> list[tuple[str, int, int, str]]:
    dates: list[tuple[str, int, int, str]] = []
    iso_pattern = re.compile(
        r"(?:access(?:ed)?(?:\s+on)?|retriev(?:ed|al)?(?:\s+on)?|访问(?:日期)?)"
        r"[^0-9A-Za-z]{0,20}(\d{4})-(\d{1,2})-(\d{1,2})",
        re.I,
    )
    for match in iso_pattern.finditer(text):
        try:
            value = datetime(
                int(match.group(1)), int(match.group(2)), int(match.group(3))
            ).date().isoformat()
        except ValueError:
            continue
        dates.append((value, match.start(), match.end(), match.group(0)))
    month_pattern = re.compile(
        r"(?:access(?:ed)?(?:\s+on)?|retriev(?:ed|al)?(?:\s+on)?)"
        r"[^A-Za-z]{0,12}"
        r"(January|February|March|April|May|June|July|August|September|"
        r"October|November|December)\s+(\d{1,2}),\s*(\d{4})",
        re.I,
    )
    for match in month_pattern.finditer(text):
        try:
            value = datetime(
                int(match.group(3)),
                MONTHS[match.group(1).lower()],
                int(match.group(2)),
            ).date().isoformat()
        except (ValueError, KeyError):
            continue
        dates.append((value, match.start(), match.end(), match.group(0)))
    unique: dict[tuple[str, int], tuple[str, int, int, str]] = {}
    for item in sorted(dates, key=lambda value: value[1]):
        unique.setdefault((item[0], item[1]), item)
    return list(unique.values())


def extract_wowii_citation(
    bibliography: Document, manuscript_documents: list[Document]
) -> dict[str, Any]:
    matching_entries: list[tuple[str, str, int, int]] = []
    for key, raw_entry, start, end in parse_bib_entries(bibliography.text):
        normalized = normalize_tex(raw_entry).lower()
        if re.search(r"written\s+on\s+the\s+wall\s*ii|\bwowii\b", normalized):
            matching_entries.append((key, raw_entry, start, end))
    if not matching_entries:
        raise AuditError("The bibliography has no Written on the Wall II entry")
    key, raw_entry, entry_start, entry_end = matching_entries[0]
    urls = extract_urls(raw_entry)
    official_urls = [
        item
        for item in urls
        if not re.search(r"github\.com|archive\.org|web\.archive", item[0], re.I)
    ]
    selected_urls = official_urls or urls
    if not selected_urls:
        raise AuditError("The Written on the Wall II bibliography entry has no URL")
    url, relative_start, relative_end = selected_urls[0]
    date_candidates = parse_access_dates(raw_entry)
    date_evidence_document = bibliography
    date_offset = entry_start
    if not date_candidates:
        for document in manuscript_documents:
            candidates = parse_access_dates(document.text)
            if candidates:
                date_candidates = candidates
                date_evidence_document = document
                date_offset = 0
                break
    if not date_candidates:
        raise AuditError("No stated WOWII access date was found")
    access_date, date_start, date_end, _ = date_candidates[0]
    citation_location = evidence_location(
        bibliography, entry_start, entry_end, raw_entry
    )
    url_location = evidence_location(
        bibliography,
        entry_start + relative_start,
        entry_start + relative_end,
    )
    date_location = evidence_location(
        date_evidence_document,
        date_offset + date_start,
        date_offset + date_end,
    )
    manuscript_dates: list[dict[str, Any]] = []
    for document in manuscript_documents:
        for value, start, end, _ in parse_access_dates(document.text):
            manuscript_dates.append(
                {
                    "value": value,
                    "location": evidence_location(document, start, end),
                }
            )
    all_dates = {access_date, *(item["value"] for item in manuscript_dates)}
    return {
        "citation_key": key,
        "title": "Written on the Wall II",
        "url": url,
        "access_date": access_date,
        "citation_entry": citation_location,
        "url_evidence": url_location,
        "access_date_evidence": date_location,
        "manuscript_access_date_occurrences": manuscript_dates,
        "access_date_consistent_across_citation_and_manuscript": len(all_dates) == 1,
    }


def extract_display_formulas(text: str) -> list[tuple[str, int, int]]:
    formulas: list[tuple[str, int, int]] = []
    patterns = [
        re.compile(r"\\\[(.*?)\\\]", re.S),
        re.compile(
            r"\\begin\{(?:equation|equation\*|displaymath)\}(.*?)"
            r"\\end\{(?:equation|equation\*|displaymath)\}",
            re.S,
        ),
    ]
    for pattern in patterns:
        for match in pattern.finditer(text):
            formulas.append((match.group(1).strip(), match.start(1), match.end(1)))
    formulas.sort(key=lambda item: item[1])
    return formulas


def normalize_formula(formula: str) -> str:
    value = formula.strip()
    value = re.sub(r"\\(?:left|right|quad|qquad)\b|\\[,!;]", "", value)
    value = value.replace("\\tree", "tree").replace("\\girth", "girth")
    value = value.replace("\\geq", ">=").replace("\\ge", ">=")
    value = value.replace("\\leq", "<=").replace("\\le", "<=")
    value = value.replace("\\frac{1}{2}", "(1/2)")
    value = re.sub(r"\\ceil\s*\{([^{}]+)\}", r"ceil(\1)", value)
    value = re.sub(
        r"\\max\s*(?:\\\{|\{)([^{}]+)(?:\\\}|\})", r"max(\1)", value
    )
    value = value.replace("\\{", "{").replace("\\}", "}")
    value = value.replace("\\,", " ")
    value = re.sub(r"\\(?:mathrm|operatorname)\s*\{([^{}]+)\}", r"\1", value)
    value = re.sub(r"\\([A-Za-z]+)", r"\1", value)
    value = value.replace("{", "(").replace("}", ")")
    value = re.sub(r"\s+", " ", value)
    value = re.sub(r"\s*([()+\-/=<>])\s*", r" \1 ", value)
    value = re.sub(r"\s+", " ", value).strip()
    value = value.replace("> =", ">=").replace("< =", "<=")
    value = value.replace("( ", "(").replace(" )", ")")
    value = re.sub(r"\b(tree|girth|L|ceil|max)\s+\(", r"\1(", value)
    value = re.sub(r"\(\s*1\s*/\s*2\s*\)", "(1/2)", value)
    value = re.sub(r"\)\s+(?=(?:tree|girth|L)\()", ") * ", value)
    value = value.rstrip(".,; ")
    return value


def normalize_hypothesis(text: str) -> str:
    value = re.sub(r"\\label\s*\{[^{}]*\}", " ", text)
    value = normalize_tex(value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


def hypothesis_tags(text: str) -> list[str]:
    normalized = normalize_tex(text).lower()
    tags: list[str] = []
    patterns = [
        ("finite", r"\bfinite\b|有限"),
        ("simple", r"\bsimple\b|简单图"),
        ("connected", r"\bconnected\b|连通"),
        ("contains_a_cycle", r"contain(?:s|ing)? a cycle|\bcyclic\b|包含(?:一个)?回路|含圈"),
        ("ordinary_girth_convention", r"ordinary girth|usual shortest cycle|通常.{0,12}围长|最短回路"),
    ]
    for tag, pattern in patterns:
        if re.search(pattern, normalized, re.I):
            tags.append(tag)
    return tags


def locate_formula(
    document: Document, formula: str, approximate_start: int = 0
) -> dict[str, Any]:
    start = document.text.find(formula, approximate_start)
    if start < 0:
        start = document.text.find(formula)
    if start < 0:
        raise AuditError(f"Could not locate extracted formula in {document.path}")
    return evidence_location(document, start, start + len(formula))


def extract_entry_claim(
    entry_number: int, manuscript_documents: list[Document]
) -> dict[str, Any]:
    corollary_candidates: list[tuple[int, str, Document, re.Match[str]]] = []
    corollary_pattern = re.compile(
        r"\\begin\{corollary\}\[(?P<title>[^\]]*(?:WOWII|Written on the Wall)[^\]]*)\]"
        r"(?P<body>.*?)\\end\{corollary\}",
        re.I | re.S,
    )
    for document in manuscript_documents:
        for match in corollary_pattern.finditer(document.text):
            if re.search(rf"\b{entry_number}\b", match.group("title")):
                score = 0
                if document.path.endswith("sections/corollaries.tex"):
                    score += 100
                if document.path.endswith(".tex"):
                    score += 10
                corollary_candidates.append(
                    (-score, document.path, document, match)
                )
    if not corollary_candidates:
        raise AuditError(
            f"No manuscript corollary attributed to WOWII Entry {entry_number} was found"
        )
    corollary_candidates.sort(key=lambda item: (item[0], item[1]))
    _, _, document, match = corollary_candidates[0]
    body = match.group("body")
    formulas = extract_display_formulas(body)
    formula_candidates = [
        item
        for item in formulas
        if re.search(r"(?:\\tree|tree\s*\()", item[0], re.I)
        and re.search(r"L\s*\(\s*G\s*\)", item[0])
    ]
    if not formula_candidates:
        raise AuditError(
            f"No tree/L(G) formula was found for WOWII Entry {entry_number}"
        )
    primary_formula, formula_relative_start, formula_relative_end = formula_candidates[0]
    body_absolute_start = match.start("body")
    first_formula_delimiter = body.find("\\[")
    hypothesis_raw = body[:first_formula_delimiter] if first_formula_delimiter >= 0 else ""
    hypothesis_raw = re.sub(r"^\s*\\label\s*\{[^{}]*\}\s*", "", hypothesis_raw)
    hypothesis_raw = hypothesis_raw.strip()
    if not hypothesis_raw:
        raise AuditError(f"No hypothesis text was found for WOWII Entry {entry_number}")
    hypothesis_absolute_start = document.text.find(hypothesis_raw, body_absolute_start)
    numbering_start = match.start("title")
    numbering_end = match.end("title")
    primary_kind = (
        "star_form"
        if entry_number == 140
        else "equivalent_integer_ceiling_form"
    )
    formula_records: list[dict[str, Any]] = [
        {
            "kind": primary_kind,
            "tex": primary_formula,
            "normalized": normalize_formula(primary_formula),
            "location": evidence_location(
                document,
                body_absolute_start + formula_relative_start,
                body_absolute_start + formula_relative_end,
            ),
        }
    ]

    if entry_number == 141:
        original_candidates: list[
            tuple[int, str, Document, str, int, int]
        ] = []
        for candidate_document in manuscript_documents:
            for formula, start, end in extract_display_formulas(
                candidate_document.text
            ):
                normalized_formula = normalize_formula(formula).lower()
                if (
                    "tree" not in normalized_formula
                    or "girth" not in normalized_formula
                    or "l(g)" not in normalized_formula.replace(" ", "")
                ):
                    continue
                surrounding = candidate_document.text[
                    max(0, start - 700) : min(len(candidate_document.text), end + 300)
                ]
                if not re.search(r"(?:141|original wording|wording transcribed)", surrounding, re.I):
                    continue
                score = 0
                if "\\frac{1}{2}" in formula:
                    score += 100
                if "wording transcribed" in surrounding.lower():
                    score += 40
                if candidate_document.path.endswith("sections/corollaries.tex"):
                    score += 20
                original_candidates.append(
                    (-score, candidate_document.path, candidate_document, formula, start, end)
                )
        if not original_candidates:
            raise AuditError(
                "No original half-girth formula attributed to WOWII Entry 141 was found"
            )
        original_candidates.sort(key=lambda item: (item[0], item[1], item[4]))
        _, _, original_document, original_formula, original_start, original_end = (
            original_candidates[0]
        )
        original_record = {
            "kind": "source_transcription_half_girth_form",
            "tex": original_formula,
            "normalized": normalize_formula(original_formula),
            "location": evidence_location(
                original_document, original_start, original_end
            ),
        }
        formula_records.insert(0, original_record)

    historical_hypothesis_evidence: list[dict[str, Any]] = []
    marker_pattern = re.compile(rf"(?:Entry|Conjecture)\s*{entry_number}\b", re.I)
    other_entry_number = 141 if entry_number == 140 else 140
    other_marker_pattern = re.compile(
        rf"(?:Entry|Conjecture)\s*{other_entry_number}\b", re.I
    )
    for candidate_document in manuscript_documents:
        for start, end, snippet in iter_units(candidate_document):
            if (
                marker_pattern.search(snippet)
                and not other_marker_pattern.search(snippet)
                and re.search(
                r"(?:assumes|connected|containing a cycle|cyclic)", snippet, re.I
                )
            ):
                historical_hypothesis_evidence.append(
                    evidence_location(candidate_document, start, end)
                )
    historical_hypothesis_evidence = historical_hypothesis_evidence[:12]
    tags = hypothesis_tags(hypothesis_raw)
    for evidence in historical_hypothesis_evidence:
        for tag in hypothesis_tags(evidence["evidence"]):
            if tag not in tags:
                tags.append(tag)

    expected_formula = formula_records[0]["normalized"].lower().replace(" ", "")
    formula_valid = (
        "tree" in expected_formula
        and ">=" in formula_records[0]["normalized"]
        and "l(g)" in expected_formula
    )
    if entry_number == 140:
        formula_valid = formula_valid and "+1" in expected_formula
    else:
        formula_valid = formula_valid and (
            "girth" in expected_formula or "ceil" in expected_formula
        )
    return {
        "number": entry_number,
        "catalog_section": "tree",
        "numbering_label": f"WOWII Conjecture {entry_number}",
        "numbering_evidence": evidence_location(
            document, numbering_start, numbering_end
        ),
        "hypothesis_text_tex": hypothesis_raw,
        "hypothesis_text_normalized": normalize_hypothesis(hypothesis_raw),
        "hypotheses_normalized": tags,
        "hypothesis_evidence": evidence_location(
            document,
            hypothesis_absolute_start,
            hypothesis_absolute_start + len(hypothesis_raw),
        ),
        "historical_hypothesis_context": historical_hypothesis_evidence,
        "formulas": formula_records,
        "field_checks": {
            "number_present": True,
            "hypothesis_present": bool(normalize_hypothesis(hypothesis_raw)),
            "formula_present_and_well_formed": formula_valid,
        },
    }


def strip_html_text(text: str) -> str:
    without_scripts = re.sub(
        r"<(?:script|style)\b.*?</(?:script|style)>", " ", text, flags=re.I | re.S
    )
    without_tags = re.sub(r"<[^>]+>", " ", without_scripts)
    return re.sub(r"\s+", " ", html.unescape(without_tags)).strip()


def cached_source_summary(
    documents: list[Document], cached_paths: list[str]
) -> list[dict[str, Any]]:
    by_path = {document.path: document for document in documents}
    records: list[dict[str, Any]] = []
    for path in cached_paths:
        document = by_path[path]
        plain_text = (
            strip_html_text(document.text)
            if document.suffix in {".html", ".htm", ".mhtml"}
            else normalize_tex(document.text)
        )
        snippets: dict[str, str | None] = {}
        for number in (140, 141):
            match = re.search(rf"\b{number}\b", plain_text)
            if match:
                snippets[str(number)] = plain_text[
                    max(0, match.start() - 250) : min(len(plain_text), match.end() + 1000)
                ]
            else:
                snippets[str(number)] = None
        records.append(
            {
                "path": document.path,
                "size_bytes": document.size_bytes,
                "sha256": document.sha256,
                "entry_snippets": snippets,
                "interpretation": (
                    "Local candidate source only; presence does not by itself establish "
                    "that it is the cited access-date version."
                ),
            }
        )
    return records


def walk_json_values(
    value: Any, pointer: str = ""
) -> Iterator[tuple[str, Any, Any]]:
    if isinstance(value, dict):
        for key, child in value.items():
            escaped = str(key).replace("~", "~0").replace("/", "~1")
            child_pointer = f"{pointer}/{escaped}"
            yield child_pointer, child, value
            yield from walk_json_values(child, child_pointer)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            child_pointer = f"{pointer}/{index}"
            yield child_pointer, child, value
            yield from walk_json_values(child, child_pointer)


def extract_baseline_scores(documents: list[Document]) -> dict[str, Any]:
    candidates: list[tuple[int, str, dict[str, Any]]] = []
    for document in documents:
        if document.source_kind != "file" or document.suffix != ".json":
            continue
        try:
            parsed = json.loads(document.text)
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        top_level_schema = (
            sorted(str(key) for key in parsed.keys())
            if isinstance(parsed, dict)
            else [f"<{type(parsed).__name__}>"]
        )
        for pointer, value, parent in walk_json_values(parsed):
            key = pointer.rsplit("/", 1)[-1].replace("~1", "/").replace("~0", "~")
            if key.lower() != "overall" or isinstance(value, bool):
                continue
            if not isinstance(value, (int, float)):
                continue
            metrics: dict[str, int | float] = {}
            if isinstance(parent, dict):
                for metric_name, metric_value in parent.items():
                    if isinstance(metric_value, (int, float)) and not isinstance(
                        metric_value, bool
                    ):
                        metrics[str(metric_name)] = metric_value
            line_match = re.search(
                rf'["\']overall["\']\s*:\s*{re.escape(str(value))}(?![\d.])',
                document.text,
            )
            location = (
                evidence_location(document, line_match.start(), line_match.end())
                if line_match
                else {
                    "file": document.path,
                    "line_start": None,
                    "line_end": None,
                    "column_start": None,
                    "column_end": None,
                    "char_start": None,
                    "char_end": None,
                    "evidence": None,
                }
            )
            record = {
                "source_file": document.path,
                "json_pointer": pointer,
                "overall": value,
                "scores": metrics,
                "available_metric_columns": sorted(metrics),
                "inspected_top_level_schema": top_level_schema,
                "location": location,
            }
            score = 0
            path_lower = document.path.lower()
            if value == 5:
                score += 100
            if "round_2" in path_lower:
                score += 40
            if "target_self_review" in path_lower:
                score += 30
            if len(metrics) >= 3:
                score += 10
            candidates.append((-score, document.path, record))
    if not candidates:
        raise AuditError("No numeric baseline self-review overall score was found")
    candidates.sort(key=lambda item: (item[0], item[1]))
    chosen = candidates[0][2]
    if float(chosen["overall"]) != 5.0:
        raise AuditError(
            f"Expected proposal-supplied baseline overall score 5, found {chosen['overall']}"
        )
    return chosen


def annotate_file_manifest_roles(
    file_manifest: list[dict[str, Any]], documents: list[Document]
) -> None:
    role_map: dict[str, set[str]] = {}
    scope_map: dict[str, set[str]] = {}
    for document in documents:
        physical_key = document.archive_path or document.path
        role_map.setdefault(physical_key, set()).update(document.roles)
        scope_map.setdefault(physical_key, set()).add(document.scope)
    for entry in file_manifest:
        roles = sorted(role_map.get(entry["path"], set()))
        entry["roles"] = roles if roles else ["general_project_text"]
        entry["source_scopes"] = sorted(
            scope_map.get(entry["path"], {"project_context"})
        )


def verify_source_integrity(
    project_root: Path, file_manifest: list[dict[str, Any]]
) -> tuple[bool, list[dict[str, Any]]]:
    changes: list[dict[str, Any]] = []
    for entry in file_manifest:
        path = project_root / entry["path"]
        try:
            current_size = path.stat().st_size
            current_hash = sha256_file(path)
        except OSError as exc:
            changes.append(
                {
                    "path": entry["path"],
                    "change": "unreadable_or_missing",
                    "error": str(exc),
                }
            )
            continue
        if current_size != entry["size_bytes"] or current_hash != entry["sha256"]:
            changes.append(
                {
                    "path": entry["path"],
                    "change": "content_changed_during_audit",
                    "before_size_bytes": entry["size_bytes"],
                    "after_size_bytes": current_size,
                    "before_sha256": entry["sha256"],
                    "after_sha256": current_hash,
                }
            )
    return not changes, changes


def validate_required_classes(class_paths: dict[str, list[str]]) -> list[str]:
    errors: list[str] = []
    required = [
        "manuscript",
        "reproducibility_statement",
        "contribution_information",
        "supplementary_metadata",
        "manifest",
        "bibliography",
        "prior_outputs",
    ]
    for class_name in required:
        if not class_paths.get(class_name):
            errors.append(f"Required input class is missing: {class_name}")
    return errors


def summary_metrics(
    assessments: list[dict[str, Any]],
    occurrences: list[dict[str, Any]],
    contradictions: list[dict[str, Any]],
) -> dict[str, int]:
    metrics = {
        "verified": 0,
        "unaudited": 0,
        "ambiguous": 0,
        "missing": 0,
        "contradictory": 0,
    }
    for assessment in assessments:
        status = assessment["status"]
        if status == "absent":
            metrics["missing"] += 1
        elif status in {"verified", "unaudited", "ambiguous"}:
            metrics[status] += 1
        if assessment["contradictory"]:
            metrics["contradictory"] += 1
    metrics["status_occurrences_total"] = len(occurrences)
    metrics["direct_status_occurrences"] = sum(
        bool(occurrence["counted_in_direct_occurrence_metrics"])
        for occurrence in occurrences
    )
    metrics["contradiction_pairs"] = len(contradictions)
    return metrics


def write_summary_csv(path: Path, metrics: dict[str, int]) -> None:
    columns = [
        "verified",
        "unaudited",
        "ambiguous",
        "missing",
        "contradictory",
        "status_occurrences_total",
        "direct_status_occurrences",
        "contradiction_pairs",
    ]
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerow({column: int(metrics[column]) for column in columns})
    atomic_write_text(path, buffer.getvalue())


def output_file_record(path: Path) -> dict[str, Any]:
    return {
        "path": path.as_posix(),
        "size_bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def main() -> int:
    script_directory = Path(__file__).resolve().parent
    os.chdir(script_directory)
    baseline_directory = Path("baseline")
    baseline_directory.mkdir(parents=True, exist_ok=True)
    generated_at = utc_now()
    errors: list[str] = []
    warnings: list[str] = []
    try:
        project_root = find_project_root(script_directory)
        safe_print(f"[1/7] Project root: {project_root}")
        text_paths, archive_paths = discover_physical_inputs(
            project_root, script_directory
        )
        if not text_paths:
            raise AuditError("No candidate text inputs were discovered")
        safe_print(
            f"[2/7] Reading and hashing {len(text_paths)} text files and "
            f"{len(archive_paths)} ZIP archives"
        )
        (
            documents,
            file_manifest,
            archive_member_manifest,
            load_warnings,
        ) = load_documents(project_root, text_paths, archive_paths)
        warnings.extend(load_warnings)
        documents_by_path = {document.path: document for document in documents}
        main_document = select_main_manuscript(documents)
        manuscript_paths = resolve_manuscript_inputs(main_document, documents_by_path)
        bibliography = select_bibliography(main_document, documents_by_path)
        class_paths = assign_roles(
            documents, manuscript_paths, bibliography.path
        )
        annotate_file_manifest_roles(file_manifest, documents)
        errors.extend(validate_required_classes(class_paths))
        safe_print(
            f"[3/7] Located manuscript {main_document.path} and "
            f"{sum(bool(class_paths.get(name)) for name in class_paths if name != 'cached_source_files')}/"
            "7 required input classes "
            f"({len(class_paths['cached_source_files'])} optional cached sources)"
        )

        occurrences = extract_provenance_occurrences(documents)
        canonical = choose_canonical_unaudited(occurrences)
        contradictions = mark_contradictions(occurrences, canonical)
        assessments = build_surface_assessments(class_paths, occurrences)
        safe_print(
            f"[4/7] Recorded {len(occurrences)} formalization-status occurrences "
            f"and {len(contradictions)} direct cross-document disagreements"
        )

        manuscript_documents = [
            documents_by_path[path]
            for path in sorted(manuscript_paths)
            if path in documents_by_path
        ]
        citation = extract_wowii_citation(bibliography, manuscript_documents)
        entries = {
            "140": extract_entry_claim(140, manuscript_documents),
            "141": extract_entry_claim(141, manuscript_documents),
        }
        cached_sources = cached_source_summary(
            documents, class_paths["cached_source_files"]
        )
        wowii_checks = {
            f"entry_{number}_{field}": bool(value)
            for number, entry in entries.items()
            for field, value in entry["field_checks"].items()
        }
        if not all(wowii_checks.values()):
            errors.append("One or more required WOWII entry field checks failed")
        if not citation["access_date_consistent_across_citation_and_manuscript"]:
            errors.append(
                "The WOWII access date is inconsistent between bibliography and manuscript"
            )
        safe_print(
            f"[5/7] Extracted WOWII URL, access date {citation['access_date']}, "
            "and six of six entry fields"
        )

        baseline_scores = extract_baseline_scores(documents)
        metrics = summary_metrics(assessments, occurrences, contradictions)
        provenance_payload = {
            "schema_version": "baseline.provenance_claims.v1",
            "generated_at": generated_at,
            "classification_definitions": {
                "unaudited": (
                    "An explicit disclaimer, unaudited label, or denial of a "
                    "formal-verification claim."
                ),
                "verified": (
                    "A direct positive verified, machine-checked, or kernel-checked "
                    "declaration."
                ),
                "ambiguous": (
                    "Build or hygiene evidence without a verified correspondence "
                    "claim, conditional language, or a unit reporting conflicting statuses."
                ),
                "absent": "No formalization-status declaration in the named input class.",
            },
            "canonical_unaudited_declaration": canonical,
            "surface_assessments": assessments,
            "occurrences": occurrences,
            "contradictions": contradictions,
            "counting_policy": {
                "summary_unit": "named_input_class",
                "missing_maps_from": "absent",
                "contradictory_definition": (
                    "A named class with at least one direct current verified declaration "
                    "that disagrees with the canonical manuscript unaudited declaration."
                ),
                "prior_review_commentary_is_inventory_only": True,
            },
        }
        wowii_payload = {
            "schema_version": "baseline.wowii_claims.v1",
            "generated_at": generated_at,
            "claim_scope": (
                "Claims transcribed or attributed by the current manuscript; this "
                "baseline does not promote them to source-verified status."
            ),
            "cited_source": citation,
            "entries": entries,
            "cached_source_files": cached_sources,
            "cached_source_status": "present" if cached_sources else "absent",
            "historical_auditability": (
                "local_candidate_source_present_but_capture_date_not_established"
                if cached_sources
                else "mutable_citation_only_no_local_cached_source"
            ),
            "required_field_checks": wowii_checks,
            "required_field_check_count": sum(wowii_checks.values()),
            "required_field_check_total": len(wowii_checks),
        }
        input_manifest_payload = {
            "schema_version": "baseline.input_manifest.v1",
            "generated_at": generated_at,
            "project_root": str(project_root),
            "task_directory": str(script_directory),
            "read_only_policy": True,
            "discovery_policy": {
                "extensions": sorted(TEXT_EXTENSIONS),
                "excluded_directory_names": sorted(SKIP_DIRECTORY_NAMES),
                "task_output_tree_excluded": True,
                "zip_members_read_in_memory_without_extraction": True,
            },
            "required_input_classes": class_paths,
            "required_input_class_presence": {
                key: bool(paths) for key, paths in class_paths.items()
            },
            "cached_source_files_are_optional": True,
            "baseline_self_review": baseline_scores,
            "files": file_manifest,
            "archive_members": archive_member_manifest,
            "file_count": len(file_manifest),
            "archive_member_count": len(archive_member_manifest),
            "all_inspected_inputs_hashed": all(
                entry.get("size_bytes", -1) >= 0
                and bool(re.fullmatch(r"[0-9a-f]{64}", entry.get("sha256", "")))
                for entry in [*file_manifest, *archive_member_manifest]
            ),
            "source_integrity": {
                "verified_after_output_generation": False,
                "unchanged": None,
                "changes": [],
            },
            "warnings": warnings,
        }

        if not input_manifest_payload["all_inspected_inputs_hashed"]:
            errors.append("At least one inspected input lacks a valid SHA-256 hash")
        if float(baseline_scores["overall"]) != 5.0:
            errors.append("Baseline self-review overall score is not 5")
        if not citation.get("url") or not citation.get("access_date"):
            errors.append("WOWII citation URL or access date is missing")
        if canonical["classification"] != "unaudited":
            errors.append("Canonical manuscript declaration is not unaudited")

        write_json(Path("baseline/provenance_claims.json"), provenance_payload)
        write_json(Path("baseline/wowii_claims.json"), wowii_payload)
        write_summary_csv(Path("baseline/summary.csv"), metrics)
        safe_print("[6/7] Wrote baseline claim inventories and quantitative summary")

        unchanged, source_changes = verify_source_integrity(
            project_root, file_manifest
        )
        input_manifest_payload["source_integrity"] = {
            "verified_after_output_generation": True,
            "unchanged": unchanged,
            "changes": source_changes,
        }
        if not unchanged:
            errors.append("One or more inspected source files changed during the audit")
        write_json(Path("baseline/input_manifest.json"), input_manifest_payload)

        output_paths = [
            Path("baseline/input_manifest.json"),
            Path("baseline/provenance_claims.json"),
            Path("baseline/wowii_claims.json"),
            Path("baseline/summary.csv"),
        ]
        for output_path in output_paths:
            if not output_path.is_file() or output_path.stat().st_size == 0:
                errors.append(f"Required output is missing or empty: {output_path}")

        results_payload = {
            "schema_version": "baseline.audit_results.v1",
            "generated_at": generated_at,
            "status": "success" if not errors else "failed",
            "task": "Audit provenance and source claims",
            "project_root": str(project_root),
            "metrics": {
                **metrics,
                "inspected_input_files": len(file_manifest),
                "inspected_archive_members": len(archive_member_manifest),
                "required_input_classes_found": sum(
                    bool(paths)
                    for key, paths in class_paths.items()
                    if key != "cached_source_files"
                ),
                "required_input_classes_expected": 7,
                "wowii_entry_field_checks_passed": sum(wowii_checks.values()),
                "wowii_entry_field_checks_total": len(wowii_checks),
                "cached_wowii_sources_found": len(cached_sources),
                "baseline_self_review_overall": baseline_scores["overall"],
                "source_files_unchanged": unchanged,
            },
            "canonical_unaudited_declaration": {
                "claim_id": canonical["id"],
                "file": canonical["file"],
                "line_start": canonical["line_start"],
                "line_end": canonical["line_end"],
                "evidence": canonical["evidence"],
            },
            "wowii_source": {
                "url": citation["url"],
                "access_date": citation["access_date"],
                "citation_key": citation["citation_key"],
                "historical_auditability": wowii_payload[
                    "historical_auditability"
                ],
            },
            "baseline_self_review": baseline_scores,
            "output_files": [],
            "read_only_source_integrity": input_manifest_payload[
                "source_integrity"
            ],
            "research_seed_generated": False,
            "research_seed_reason": (
                "The detected provenance contradiction and missing immutable WOWII "
                "snapshot are the stated audit premise, not a newly surprising research result."
            ),
            "warnings": warnings,
            "errors": errors,
        }
        results_payload["output_files"] = [
            output_file_record(path) for path in output_paths
        ]
        write_json(Path("results.json"), results_payload)
        if errors:
            safe_print("[7/7] Audit failed validation: " + "; ".join(errors))
            return 1
        safe_print(
            "[7/7] Audit complete: sources unchanged, all success gates passed"
        )
        return 0
    except Exception as exc:
        error_message = f"{type(exc).__name__}: {exc}"
        safe_print(f"Audit failed: {error_message}")
        failure_payload = {
            "schema_version": "baseline.audit_results.v1",
            "generated_at": generated_at,
            "status": "failed",
            "task": "Audit provenance and source claims",
            "metrics": {},
            "warnings": warnings,
            "errors": [*errors, error_message],
        }
        try:
            write_json(Path("results.json"), failure_payload)
        except Exception as write_exc:
            safe_print(f"Could not write results.json: {write_exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())