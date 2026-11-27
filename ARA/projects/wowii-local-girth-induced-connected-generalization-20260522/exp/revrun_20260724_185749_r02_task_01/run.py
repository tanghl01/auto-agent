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
import json
import os
import re
import shutil
import subprocess
import sys
import traceback
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Iterable


SCRIPT_DIR = Path(__file__).resolve().parent
AUDIT_DIR = SCRIPT_DIR / "provenance_audit"
STAGED_DIR = AUDIT_DIR / "remediated_source"
RESULTS_PATH = SCRIPT_DIR / "results.json"

TEXT_SUFFIXES = {
    ".bib",
    ".json",
    ".log",
    ".markdown",
    ".md",
    ".tex",
    ".text",
    ".toml",
    ".txt",
    ".yaml",
    ".yml",
}
TEXT_NAMES = {"LICENSE", "README", "lean-toolchain"}
EXCLUDED_DIRECTORY_NAMES = {
    ".git",
    ".lake",
    ".venv",
    "__pycache__",
    "archive",
    "archives",
    "attic",
    "campaign_archives",
    "deprecated",
    "exp",
    "legacy",
    "review",
    "reviews",
    "revision",
    "revisions",
    "submission_package",
}
PROVENANCE_NAME_TERMS = (
    "artifact",
    "build_log",
    "commit_metadata",
    "contribution",
    "formal_proof",
    "formalization",
    "formalisation",
    "manifest",
    "provenance",
    "reproduc",
    "supplement",
    "verification",
)
STATUS_TOKEN_PATTERN = (
    r"formally[ _-]+verified|kernel[ _-]+checked|not[ _-]+independently"
    r"[ _-]+verified|not[ _-]+verified|not[ _-]+audited|unaudited|"
    r"unverified|unchecked|verified|audited|certified|validated|pending|unknown"
)
KEY_NAME_PATTERN = (
    r"formalization[_ -]?status|formalisation[_ -]?status|"
    r"verification[_ -]?status|formal[_ -]?proof[_ -]?status|"
    r"proof[_ -]?verification[_ -]?status|audit[_ -]?status"
)
FULL_SHA_RE = re.compile(r"(?<![0-9a-fA-F])([0-9a-fA-F]{40})(?![0-9a-fA-F])")
SOURCE_REF_RE = re.compile(
    r"(?<![A-Za-z0-9_.-])"
    r"([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+\.lean)"
)


def safe_print(*args: object, **kwargs: object) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        return
    except OSError as exc:
        if getattr(exc, "errno", None) != 32:
            raise


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def json_dump(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    temporary.write_text(payload, encoding="utf-8")
    os.replace(temporary, path)


def text_dump(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    temporary.write_text(value, encoding="utf-8", newline="")
    os.replace(temporary, path)


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def run_process(
    args: list[str],
    cwd: Path,
    *,
    timeout: int = 60,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=str(cwd),
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def git_text(
    git_root: Path,
    args: list[str],
    *,
    allow_failure: bool = False,
) -> str:
    completed = run_process(["git", *args], git_root)
    if completed.returncode != 0 and not allow_failure:
        detail = completed.stderr.strip() or completed.stdout.strip()
        raise RuntimeError(f"git {' '.join(args)} failed: {detail}")
    return completed.stdout


def find_git_root(start: Path) -> Path:
    completed = run_process(
        ["git", "-C", str(start), "rev-parse", "--show-toplevel"], start
    )
    if completed.returncode == 0:
        root = Path(completed.stdout.strip()).resolve()
        if root.is_dir():
            return root
    for candidate in (start, *start.parents):
        git_marker = candidate / ".git"
        if (git_marker / "HEAD").is_file() or git_marker.is_file():
            return candidate
    raise RuntimeError("run.py is not inside a Git working tree")


def find_project_root(script_dir: Path, git_root: Path) -> Path:
    candidates: list[tuple[int, int, Path]] = []
    for distance, candidate in enumerate((script_dir, *script_dir.parents)):
        try:
            candidate.relative_to(git_root)
        except ValueError:
            continue
        score = 0
        if (candidate / "writing" / "paper" / "main.tex").is_file():
            score += 100
        if (candidate / "paper" / "main.tex").is_file():
            score += 80
        if (candidate / "manuscript" / "main.tex").is_file():
            score += 80
        if (candidate / "writing" / "paper").is_dir():
            score += 20
        if (candidate / "writing" / "lean").is_dir():
            score += 10
        if score:
            candidates.append((score, -distance, candidate))
        if candidate == git_root:
            break
    if not candidates:
        return git_root
    candidates.sort(reverse=True, key=lambda item: (item[0], item[1], item[2].as_posix()))
    return candidates[0][2].resolve()


def list_tracked_paths(git_root: Path, project_root: Path) -> list[PurePosixPath]:
    project_relative = project_root.relative_to(git_root).as_posix()
    pathspec = project_relative if project_relative != "." else "."
    completed = subprocess.run(
        ["git", "ls-files", "-z", "--", pathspec],
        cwd=str(git_root),
        check=False,
        capture_output=True,
        timeout=60,
    )
    if completed.returncode != 0:
        detail = completed.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git ls-files failed: {detail}")
    prefix = "" if project_relative == "." else project_relative.rstrip("/") + "/"
    paths: list[PurePosixPath] = []
    for raw in completed.stdout.split(b"\0"):
        if not raw:
            continue
        repository_path = raw.decode("utf-8", errors="strict")
        if prefix and not repository_path.startswith(prefix):
            continue
        relative = repository_path[len(prefix) :] if prefix else repository_path
        posix_path = PurePosixPath(relative)
        if posix_path.is_absolute() or ".." in posix_path.parts:
            raise RuntimeError(f"unsafe tracked path returned by Git: {relative!r}")
        paths.append(posix_path)
    return sorted(set(paths), key=lambda path: path.as_posix())


def is_text_name(path: PurePosixPath) -> bool:
    return path.suffix.lower() in TEXT_SUFFIXES or path.name in TEXT_NAMES


def has_excluded_component(path: PurePosixPath) -> bool:
    lowered = {part.lower() for part in path.parts[:-1]}
    return bool(lowered & EXCLUDED_DIRECTORY_NAMES)


def read_text_exact(path: Path) -> str:
    data = path.read_bytes()
    if b"\0" in data:
        raise UnicodeError("contains NUL bytes")
    return data.decode("utf-8")


def strip_tex_comments(text: str) -> str:
    output: list[str] = []
    for line in text.splitlines(keepends=True):
        cut = len(line)
        for index, character in enumerate(line):
            if character != "%":
                continue
            slash_count = 0
            cursor = index - 1
            while cursor >= 0 and line[cursor] == "\\":
                slash_count += 1
                cursor -= 1
            if slash_count % 2 == 0:
                cut = index
                break
        ending = ""
        if line.endswith("\r\n"):
            ending = "\r\n"
        elif line.endswith("\n"):
            ending = "\n"
        output.append(line[:cut].rstrip("\r\n") + ending)
    return "".join(output)


def normalize_project_candidate(
    project_root: Path,
    candidate: Path,
) -> PurePosixPath | None:
    try:
        resolved = candidate.resolve(strict=False)
        relative = resolved.relative_to(project_root.resolve())
    except ValueError:
        return None
    result = PurePosixPath(relative.as_posix())
    if result.is_absolute() or ".." in result.parts:
        return None
    return result


def resolve_tex_reference(
    raw_target: str,
    kind: str,
    including: PurePosixPath,
    primary: PurePosixPath,
    project_root: Path,
    tracked: set[PurePosixPath],
) -> tuple[PurePosixPath | None, str | None]:
    target = raw_target.strip().strip("\"'")
    if not target or any(character in target for character in ("\\", "#", "$")):
        return None, None
    suffix = ".bib" if kind in {"bibliography", "addbibresource"} else ".tex"
    target_path = PurePosixPath(target)
    if not target_path.suffix:
        target_path = PurePosixPath(target + suffix)
    roots = [project_root / primary.parent.as_posix(), project_root / including.parent.as_posix()]
    matches: list[PurePosixPath] = []
    for base in roots:
        normalized = normalize_project_candidate(project_root, base / target_path.as_posix())
        if normalized is not None and normalized in tracked and normalized not in matches:
            matches.append(normalized)
    if len(matches) == 1:
        return matches[0], None
    if len(matches) > 1:
        choices = ", ".join(path.as_posix() for path in matches)
        return None, (
            f"ambiguous TeX {kind} reference {raw_target!r} in "
            f"{including.as_posix()}: {choices}"
        )
    expected = normalize_project_candidate(
        project_root,
        (project_root / primary.parent.as_posix()) / target_path.as_posix(),
    )
    expected_name = expected.as_posix() if expected is not None else target
    return None, (
        f"TeX {kind} reference is not a present tracked file: "
        f"{including.as_posix()} -> {expected_name}"
    )


def choose_primary_manuscript(
    tracked: set[PurePosixPath],
    project_root: Path,
) -> tuple[PurePosixPath | None, list[str]]:
    candidates: list[tuple[int, int, str, PurePosixPath]] = []
    for path in tracked:
        if path.name.lower() != "main.tex" or has_excluded_component(path):
            continue
        if not (project_root / path.as_posix()).is_file():
            continue
        score = 0
        lowered = tuple(part.lower() for part in path.parts)
        if path == PurePosixPath("writing/paper/main.tex"):
            score += 100
        if "paper" in lowered:
            score += 30
        if "manuscript" in lowered:
            score += 30
        if any(part.endswith(".zh") or part in {"translation", "translations"} for part in lowered):
            score -= 30
        candidates.append((score, -len(path.parts), path.as_posix(), path))
    if not candidates:
        return None, ["no active tracked primary manuscript named main.tex was found"]
    candidates.sort(reverse=True)
    best_score = candidates[0][0:2]
    tied = [item[3] for item in candidates if item[0:2] == best_score]
    if len(tied) > 1:
        names = ", ".join(path.as_posix() for path in sorted(tied, key=str))
        return tied[0], [f"ambiguous primary manuscript candidates: {names}"]
    return candidates[0][3], []


def discover_manuscript_graph(
    primary: PurePosixPath,
    tracked: set[PurePosixPath],
    project_root: Path,
) -> tuple[set[PurePosixPath], list[str]]:
    graph: set[PurePosixPath] = set()
    queue = [primary]
    errors: list[str] = []
    input_re = re.compile(r"\\(?P<kind>input|include)\s*\{(?P<target>[^{}]+)\}")
    bibliography_re = re.compile(
        r"\\(?P<kind>bibliography|addbibresource)\s*\{(?P<target>[^{}]+)\}"
    )
    while queue:
        current = queue.pop(0)
        if current in graph:
            continue
        source_path = project_root / current.as_posix()
        if not source_path.is_file():
            errors.append(f"manuscript dependency is missing: {current.as_posix()}")
            continue
        try:
            text = read_text_exact(source_path)
        except (OSError, UnicodeError) as exc:
            errors.append(f"cannot read manuscript dependency {current.as_posix()}: {exc}")
            continue
        graph.add(current)
        if current.suffix.lower() != ".tex":
            continue
        uncommented = strip_tex_comments(text)
        references: list[tuple[int, str, str]] = []
        for match in input_re.finditer(uncommented):
            references.append((match.start(), match.group("kind"), match.group("target")))
        for match in bibliography_re.finditer(uncommented):
            targets = [item.strip() for item in match.group("target").split(",") if item.strip()]
            for target in targets:
                references.append((match.start(), match.group("kind"), target))
        for _, kind, target in sorted(references):
            resolved, error = resolve_tex_reference(
                target,
                kind,
                current,
                primary,
                project_root,
                tracked,
            )
            if error:
                errors.append(error)
            elif resolved is not None and is_text_name(resolved) and resolved not in graph:
                queue.append(resolved)
    return graph, sorted(set(errors))


def support_artifact_candidate(path: PurePosixPath) -> bool:
    if has_excluded_component(path) or not is_text_name(path):
        return False
    lowered = path.as_posix().lower()
    name = path.name.lower()
    if len(path.parts) == 1 and name in {"readme", "readme.md", "readme.markdown"}:
        return True
    if lowered.startswith("writing/lean/"):
        if path.suffix.lower() == ".lean":
            return False
        if len(path.parts) == 3:
            return True
        return (
            path.suffix.lower() in {".json", ".md", ".txt", ".log", ".yaml", ".yml"}
            and any(term in lowered for term in PROVENANCE_NAME_TERMS)
        )
    if lowered.startswith("writing/paper/"):
        return any(term in name for term in PROVENANCE_NAME_TERMS)
    return any(term in name for term in PROVENANCE_NAME_TERMS)


def classify_role(
    path: PurePosixPath,
    manuscript_graph: set[PurePosixPath],
) -> str:
    if path in manuscript_graph:
        return "manuscript"
    lowered = path.as_posix().lower()
    name = path.name.lower()
    if "contribution" in name:
        return "contribution"
    if "manifest" in name or name.endswith(".lock"):
        return "manifest"
    if (
        "reproduc" in name
        or "verification" in name
        or "build" in name
        or path.suffix.lower() == ".log"
    ):
        return "reproducibility"
    if lowered.startswith("writing/lean/") or "supplement" in name or "artifact" in name:
        return "supplementary_metadata"
    return "project_metadata"


def discover_documents(
    tracked_paths: list[PurePosixPath],
    project_root: Path,
) -> dict[str, Any]:
    tracked = set(tracked_paths)
    primary, primary_errors = choose_primary_manuscript(tracked, project_root)
    manuscript_graph: set[PurePosixPath] = set()
    dependency_errors: list[str] = []
    if primary is not None:
        manuscript_graph, dependency_errors = discover_manuscript_graph(
            primary, tracked, project_root
        )
    documents = set(manuscript_graph)
    documents.update(path for path in tracked if support_artifact_candidate(path))
    missing: list[str] = []
    readable: list[PurePosixPath] = []
    decode_errors: list[str] = []
    texts: dict[str, str] = {}
    hashes: dict[str, str] = {}
    for path in sorted(documents, key=lambda item: item.as_posix()):
        source = project_root / path.as_posix()
        if not source.is_file():
            missing.append(path.as_posix())
            continue
        try:
            data = source.read_bytes()
            if b"\0" in data:
                raise UnicodeError("contains NUL bytes")
            text = data.decode("utf-8")
        except (OSError, UnicodeError) as exc:
            decode_errors.append(f"cannot scan {path.as_posix()}: {exc}")
            continue
        readable.append(path)
        texts[path.as_posix()] = text
        hashes[path.as_posix()] = sha256_bytes(data)
    roles = {
        path.as_posix(): classify_role(path, manuscript_graph) for path in readable
    }
    errors = sorted(set(primary_errors + dependency_errors + decode_errors))
    errors.extend(f"tracked provenance document is missing: {path}" for path in missing)
    return {
        "primary": primary,
        "manuscript_graph": manuscript_graph,
        "documents": readable,
        "roles": roles,
        "texts": texts,
        "hashes": hashes,
        "errors": errors,
        "missing": missing,
    }


def walk_json(
    value: Any,
    prefix: tuple[str, ...] = (),
) -> Iterable[tuple[tuple[str, ...], Any]]:
    if isinstance(value, dict):
        for key, child in value.items():
            yield from walk_json(child, (*prefix, str(key)))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk_json(child, (*prefix, str(index)))
    else:
        yield prefix, value


def json_type_counts(value: Any, counts: Counter[str] | None = None) -> Counter[str]:
    if counts is None:
        counts = Counter()
    counts[type(value).__name__] += 1
    if isinstance(value, dict):
        for child in value.values():
            json_type_counts(child, counts)
    elif isinstance(value, list):
        for child in value:
            json_type_counts(child, counts)
    return counts


def inspect_json_schemas(
    root: Path,
    documents: list[PurePosixPath],
) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    schemas: dict[str, Any] = {}
    parsed: dict[str, Any] = {}
    errors: list[str] = []
    relevant_terms = (
        "build",
        "command",
        "commit",
        "formal",
        "log",
        "proof",
        "returncode",
        "revision",
        "source",
        "status",
        "target",
        "toolchain",
        "verification",
    )
    for path in documents:
        if path.suffix.lower() != ".json":
            continue
        file_path = root / path.as_posix()
        try:
            value = json.loads(read_text_exact(file_path))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            errors.append(f"invalid JSON in {path.as_posix()}: {exc}")
            continue
        parsed[path.as_posix()] = value
        leaves = list(walk_json(value))
        relevant = [
            ".".join(parts)
            for parts, _ in leaves
            if any(term in ".".join(parts).lower() for term in relevant_terms)
        ]
        root_keys = sorted(str(key) for key in value) if isinstance(value, dict) else []
        schemas[path.as_posix()] = {
            "root_type": type(value).__name__,
            "top_level_keys": root_keys,
            "leaf_count": len(leaves),
            "type_counts": dict(sorted(json_type_counts(value).items())),
            "relevant_leaf_paths": relevant[:500],
            "relevant_leaf_paths_truncated": len(relevant) > 500,
        }
    return schemas, parsed, errors


def line_number(text: str, offset: int) -> int:
    return text.count("\n", 0, max(0, offset)) + 1


def compact_excerpt(text: str, start: int, end: int, limit: int = 500) -> str:
    before = text.rfind("\n", 0, start)
    excerpt_start = 0 if before < 0 else before + 1
    after = text.find("\n", end)
    excerpt_end = len(text) if after < 0 else after
    excerpt = text[excerpt_start:excerpt_end].strip()
    if len(excerpt) <= limit:
        return excerpt
    left = max(0, start - excerpt_start - limit // 2)
    shortened = excerpt[left : left + limit]
    prefix = "…" if left else ""
    suffix = "…" if left + limit < len(excerpt) else ""
    return prefix + shortened + suffix


def extract_source_references(texts: dict[str, str]) -> list[str]:
    references = {
        match.group(1)
        for text in texts.values()
        for match in SOURCE_REF_RE.finditer(text)
        if "Formal" in match.group(1) or "formal" in match.group(1)
    }
    return sorted(references)


def active_tracked_matches(
    tracked_paths: list[PurePosixPath],
    predicate: Any,
) -> list[str]:
    return sorted(
        path.as_posix()
        for path in tracked_paths
        if not has_excluded_component(path) and predicate(path)
    )


def git_commit_details(
    git_root: Path,
    sha: str,
    target_repository_paths: list[str],
) -> tuple[bool, list[str]]:
    exists = run_process(
        ["git", "cat-file", "-e", f"{sha}^{{commit}}"], git_root
    ).returncode == 0
    if not exists:
        return False, []
    listing = git_text(git_root, ["ls-tree", "-r", "--name-only", sha])
    tree_paths = set(listing.splitlines())
    matches = [path for path in target_repository_paths if path in tree_paths]
    return True, sorted(matches)


def assess_evidence(
    root: Path,
    documents: list[PurePosixPath],
    texts: dict[str, str],
    parsed_json: dict[str, Any],
    tracked_paths: list[PurePosixPath],
    git_root: Path,
    project_root: Path,
) -> dict[str, Any]:
    project_prefix = project_root.relative_to(git_root).as_posix()
    project_prefix = "" if project_prefix == "." else project_prefix.rstrip("/") + "/"
    source_references = extract_source_references(texts)
    tracked_target_sources: list[str] = []
    target_repository_paths: list[str] = []
    for reference in source_references:
        for path in tracked_paths:
            if path.as_posix().endswith(reference):
                relative = path.as_posix()
                if relative not in tracked_target_sources:
                    tracked_target_sources.append(relative)
                    target_repository_paths.append(project_prefix + relative)
    tracked_target_sources.sort()
    target_repository_paths.sort()

    dependency_lock_files = active_tracked_matches(
        tracked_paths,
        lambda path: (
            path.name.lower() in {
                "lake-manifest.json",
                "poetry.lock",
                "pdm.lock",
                "requirements.lock",
                "uv.lock",
            }
            or path.name.lower().endswith(".lock")
        ),
    )
    toolchain_files = active_tracked_matches(
        tracked_paths,
        lambda path: path.name.lower() in {"lean-toolchain", "rust-toolchain"},
    )

    build_commands: list[dict[str, Any]] = []
    successful_build_return_codes: list[dict[str, Any]] = []
    tail_build_log_records: list[dict[str, Any]] = []
    embedded_full_log_records: list[dict[str, Any]] = []
    cited_commit_candidates: list[dict[str, Any]] = []

    for relative, value in parsed_json.items():
        for parts, leaf in walk_json(value):
            dotted = ".".join(parts)
            lowered_parts = tuple(part.lower() for part in parts)
            final = lowered_parts[-1] if lowered_parts else ""
            parent = ".".join(lowered_parts[:-1])
            if isinstance(leaf, str):
                if "command" in final and re.search(r"\blake\s+build\b", leaf):
                    build_commands.append(
                        {"file": relative, "json_path": dotted, "command": leaf.strip()}
                    )
                if final in {"stdout_tail", "stderr_tail", "log_tail", "build_log_tail"}:
                    if leaf.strip():
                        tail_build_log_records.append(
                            {
                                "file": relative,
                                "json_path": dotted,
                                "character_count": len(leaf),
                            }
                        )
                if (
                    final in {"stdout", "build_log", "complete_log", "verification_log"}
                    and not final.endswith("_tail")
                    and "Build completed successfully" in leaf
                ):
                    embedded_full_log_records.append(
                        {
                            "file": relative,
                            "json_path": dotted,
                            "character_count": len(leaf),
                        }
                    )
                if (
                    final
                    in {
                        "commit",
                        "commit_sha",
                        "immutable_commit",
                        "immutable_revision",
                        "repository_commit",
                        "source_commit",
                    }
                    and FULL_SHA_RE.fullmatch(leaf.strip())
                ):
                    cited_commit_candidates.append(
                        {
                            "file": relative,
                            "hash": leaf.strip().lower(),
                            "line": line_number(texts[relative], texts[relative].find(leaf)),
                            "context": f"{dotted}={leaf.strip()}",
                        }
                    )
            if (
                final in {"returncode", "return_code", "exit_code"}
                and isinstance(leaf, int)
                and not isinstance(leaf, bool)
                and leaf == 0
                and "build" in parent
            ):
                successful_build_return_codes.append(
                    {"file": relative, "json_path": dotted, "value": leaf}
                )

    prose_command_re = re.compile(
        r"(?im)^[ \t]*(?:[$>][ \t]*)?"
        r"(?P<command>lake[ \t]+build(?:[ \t]+[A-Za-z0-9_.:/-]+)?)"
    )
    explicit_commit_patterns = [
        re.compile(
            r"(?i)\b(?:exact|immutable|source|artifact|package|repository|public)"
            r"[ \t\r\n]+(?:commit|revision)(?:[ \t\r\n]+(?:is|at))?"
            r"[ \t:=`'\"-]*([0-9a-f]{40})\b"
        ),
        re.compile(r"(?i)/(?:commit|tree)/([0-9a-f]{40})(?:/|\b)"),
        re.compile(
            r"(?i)\bcommit(?:[ \t]+sha)?[ \t:=`'\"]+([0-9a-f]{40})\b"
        ),
    ]
    for relative, text in texts.items():
        for match in prose_command_re.finditer(text):
            build_commands.append(
                {
                    "file": relative,
                    "line": line_number(text, match.start()),
                    "command": match.group("command").strip(),
                }
            )
        for pattern in explicit_commit_patterns:
            for match in pattern.finditer(text):
                sha = match.group(1).lower()
                context_start = max(0, match.start() - 100)
                context_end = min(len(text), match.end() + 100)
                context = text[context_start:context_end].replace("\n", " ").strip()
                if re.search(
                    r"(?i)\b(mathlib|dependency|lean4-cli|checking out revision)\b",
                    context,
                ):
                    continue
                cited_commit_candidates.append(
                    {
                        "file": relative,
                        "hash": sha,
                        "line": line_number(text, match.start(1)),
                        "context": context[:300],
                    }
                )

    deduplicated_commits: dict[tuple[str, str, int], dict[str, Any]] = {}
    for candidate in cited_commit_candidates:
        key = (candidate["file"], candidate["hash"], candidate["line"])
        deduplicated_commits[key] = candidate
    cited_immutable_commits: list[dict[str, Any]] = []
    for candidate in sorted(
        deduplicated_commits.values(),
        key=lambda item: (item["file"], item["line"], item["hash"]),
    ):
        exists, target_matches = git_commit_details(
            git_root, candidate["hash"], target_repository_paths
        )
        cited_immutable_commits.append(
            {
                **candidate,
                "full_length_immutable_hash": True,
                "valid_local_commit": exists,
                "matching_target_paths": target_matches,
                "contains_referenced_target_source": bool(target_matches),
            }
        )

    full_log_files: list[dict[str, Any]] = []
    for path in tracked_paths:
        if has_excluded_component(path) or path.suffix.lower() != ".log":
            continue
        file_path = project_root / path.as_posix()
        if not file_path.is_file():
            continue
        try:
            log_text = read_text_exact(file_path)
        except (OSError, UnicodeError):
            continue
        if (
            re.search(r"(?i)build completed successfully|built .+\(\d", log_text)
            and any(reference in log_text for reference in source_references)
        ):
            full_log_files.append(
                {
                    "file": path.as_posix(),
                    "character_count": len(log_text),
                    "record_type": "tracked_log_file",
                }
            )
    complete_build_log_records = sorted(
        [*full_log_files, *embedded_full_log_records],
        key=lambda item: (item["file"], item.get("json_path", "")),
    )

    tag_re = re.compile(
        r"https?://github\.com/(?P<repository>[^/\s]+/[^/\s]+)"
        r"/tree/(?P<tag>[^/\s)#}]+)"
    )
    cited_tags: dict[tuple[str, str, str], dict[str, Any]] = {}
    local_tags = set(git_text(git_root, ["tag", "--list"]).splitlines())
    for relative, text in texts.items():
        for match in tag_re.finditer(text):
            tag = match.group("tag").rstrip(".,;")
            if FULL_SHA_RE.fullmatch(tag):
                continue
            key = (relative, match.group("repository"), tag)
            cited_tags[key] = {
                "file": relative,
                "repository": match.group("repository"),
                "tag": tag,
                "tag_exists_in_local_repository": tag in local_tags,
            }

    deduplicated_commands = {
        (
            item["file"],
            item.get("json_path", ""),
            item.get("line", 0),
            item["command"],
        ): item
        for item in build_commands
    }
    build_commands = sorted(
        deduplicated_commands.values(),
        key=lambda item: (
            item["file"],
            item.get("line", 0),
            item.get("json_path", ""),
            item["command"],
        ),
    )
    component_checks = {
        "build_command_is_recorded": bool(build_commands),
        "cited_immutable_commit": any(
            item["valid_local_commit"]
            and item["contains_referenced_target_source"]
            for item in cited_immutable_commits
        ),
        "complete_build_log_is_tracked": bool(complete_build_log_records),
        "dependency_lock_is_tracked": bool(dependency_lock_files),
        "referenced_target_source_is_tracked": bool(tracked_target_sources),
        "successful_target_build_return_code_is_recorded": bool(
            successful_build_return_codes
        ),
        "toolchain_file_is_tracked": bool(toolchain_files),
    }
    complete_record = all(component_checks.values())
    return {
        "assessment_policy": (
            "A verified formalization claim requires a cited full immutable commit "
            "that contains the referenced target source and a tracked complete build "
            "record containing the source, toolchain, dependency lock, command, "
            "successful target return code, and full log. Tail excerpts and movable "
            "tags are insufficient."
        ),
        "source_references": source_references,
        "tracked_target_sources": tracked_target_sources,
        "dependency_lock_files": dependency_lock_files,
        "toolchain_files": toolchain_files,
        "build_commands": build_commands,
        "successful_build_return_codes": sorted(
            successful_build_return_codes,
            key=lambda item: (item["file"], item["json_path"]),
        ),
        "tail_build_log_records": sorted(
            tail_build_log_records,
            key=lambda item: (item["file"], item["json_path"]),
        ),
        "complete_build_log_records": complete_build_log_records,
        "cited_immutable_commits": cited_immutable_commits,
        "cited_movable_tags": sorted(
            cited_tags.values(),
            key=lambda item: (item["file"], item["repository"], item["tag"]),
        ),
        "component_checks": component_checks,
        "cited_immutable_commit_exists": component_checks["cited_immutable_commit"],
        "complete_reproducible_build_record_exists": complete_record,
        "verified_claim_support_sufficient": complete_record,
    }


def normalize_status(raw: str) -> str:
    value = re.sub(r"[_-]+", " ", raw.strip().lower())
    value = re.sub(r"\s+", " ", value)
    if value in {
        "unaudited",
        "unverified",
        "unchecked",
        "not verified",
        "not audited",
        "not independently verified",
        "pending",
        "unknown",
    }:
        return "unaudited"
    if value in {
        "verified",
        "audited",
        "certified",
        "validated",
        "formally verified",
        "kernel checked",
    }:
        return "verified"
    return "ambiguous"


def location_fields(text: str, start: int, end: int) -> dict[str, int]:
    start = max(0, start)
    end = max(start, end)
    start_line_offset = text.rfind("\n", 0, start) + 1
    last_character = max(start, end - 1)
    end_line_offset = text.rfind("\n", 0, last_character) + 1
    return {
        "line": line_number(text, start),
        "column": start - start_line_offset + 1,
        "end_line": line_number(text, last_character),
        "end_column": end - end_line_offset + 1,
    }


def declaration_replacement(label: str) -> str:
    has_lean = bool(re.search(r"(?i)\blean\b", label))
    title_case = "Declarations" in label
    if has_lean:
        return (
            "Reported Lean Declarations (Unaudited)"
            if title_case
            else "Reported Lean declarations (unaudited)"
        )
    return (
        "Reported Declarations (Unaudited)"
        if title_case
        else "Reported declarations (unaudited)"
    )


def scan_documents(
    root: Path,
    documents: list[PurePosixPath],
    roles: dict[str, str],
    texts: dict[str, str],
    evidence: dict[str, Any],
    phase: str,
) -> dict[str, Any]:
    assertions: list[dict[str, Any]] = []
    occupied_by_file: dict[str, list[tuple[int, int]]] = defaultdict(list)
    scan_errors: list[str] = []

    def overlaps(relative: str, start: int, end: int) -> bool:
        return any(start < used_end and end > used_start for used_start, used_end in occupied_by_file[relative])

    def add_assertion(
        *,
        relative: str,
        text: str,
        start: int,
        end: int,
        rule: str,
        assertion_type: str,
        status_scope: str,
        normalized_status: str,
        raw_status: str,
        ambiguous: bool = False,
        remediation_action: str = "none",
        replacement_start: int | None = None,
        replacement_end: int | None = None,
        replacement_text: str | None = None,
        reserve_span: bool = True,
    ) -> None:
        if end <= start:
            return
        if reserve_span and overlaps(relative, start, end):
            return
        role = roles[relative]
        raw_assertion = text[start:end]
        assertion = {
            "file": relative,
            **location_fields(text, start, end),
            "artifact_role": role,
            "assertion_type": assertion_type,
            "status_scope": status_scope,
            "raw_assertion": raw_assertion,
            "raw_status": raw_status,
            "normalized_status": normalized_status,
            "rule_identifier": rule,
            "excerpt": compact_excerpt(text, start, end),
            "is_manuscript_control": role == "manuscript"
            and status_scope == "formalization",
            "conflicts_with_control": False,
            "unsupported_verified_claim": False,
            "evidence_supported": False,
            "ambiguous": ambiguous,
            "remediation_action": remediation_action,
            "_start": start,
            "_end": end,
        }
        if (
            replacement_start is not None
            and replacement_end is not None
            and replacement_text is not None
        ):
            assertion["_replacement_start"] = replacement_start
            assertion["_replacement_end"] = replacement_end
            assertion["_replacement_text"] = replacement_text
        assertions.append(assertion)
        if reserve_span:
            occupied_by_file[relative].append((start, end))

    keyed_re = re.compile(
        rf"(?im)(?P<keyquote>[\"']?)(?P<key>{KEY_NAME_PATTERN})(?P=keyquote)"
        rf"[ \t]*[:=][ \t]*(?P<quote>[`\"']?)(?P<status>{STATUS_TOKEN_PATTERN})"
        rf"(?P=quote)"
    )
    narrative_re = re.compile(
        rf"(?is)\blocal[ \t]+verification[ \t]+status[^\n:]{{0,120}}:"
        rf"[ \t]*(?:\r?\n[ \t]*)?(?P<quote>[`\"']?)"
        rf"(?P<status>{STATUS_TOKEN_PATTERN})(?P=quote)"
    )
    markdown_status_re = re.compile(
        rf"(?im)^[ \t]*[-*][ \t]+(?:formalization[ \t]+|verification[ \t]+)?"
        rf"status[ \t]*:[ \t]*(?P<quote>[`\"']?)(?P<status>{STATUS_TOKEN_PATTERN})"
        rf"(?P=quote)[ \t]*[,.;]?[ \t]*$"
    )
    verified_declaration_re = re.compile(
        r"(?im)^(?P<lead>[ \t]*(?:#{1,6}[ \t]+)?)"
        r"(?P<label>verified(?:[ \t]+lean)?[ \t]+declarations)"
        r"(?P<trail>[ \t]*:?[ \t]*)$"
    )
    reported_declaration_re = re.compile(
        r"(?im)^(?P<lead>[ \t]*(?:#{1,6}[ \t]+)?)"
        r"(?P<label>reported(?:[ \t]+lean)?[ \t]+declarations"
        r"[ \t]*\([ \t]*(?P<status>unaudited)[ \t]*\))"
        r"(?P<trail>[ \t]*:?[ \t]*)$"
    )
    primary_evidence_re = re.compile(r"(?i)\bprimary[ \t]+formal[ \t]+evidence\b")
    primary_unaudited_re = re.compile(
        r"(?i)\bprimary[ \t]+(?P<status>unaudited)[ \t]+"
        r"supplementary[ \t]+source[ \t]+record\b"
    )
    unaudited_prose_re = re.compile(
        r"(?i)\b(?:companion[ \t]+lean[ \t]+sources?|"
        r"lean[ \t]+(?:sources?|material|artifact|package)|"
        r"formalization|formalisation|formal[ \t]+(?:proof|artifact|package))"
        r"[^\n.!?]{0,140}?\b(?P<status>unaudited)\b"
    )
    negated_verification_re = re.compile(
        r"(?is)\bdoes[ \t\r\n]+not[ \t\r\n]+claim[ \t\r\n]+"
        r"(?:an?[ \t\r\n]+)?(?:reproducible[ \t\r\n]+)?"
        r"(?:kernel[ -]?check|formal[ \t\r\n]+verification)"
        r"(?:[ \t\r\n]+or[ \t\r\n]+formal[ \t\r\n]+verification)?"
    )
    immutable_missing_re = re.compile(
        r"(?is)\bdoes[ \t\r\n]+not[ \t\r\n]+"
        r"(?:identify|cite|provide|resolve(?:[ \t\r\n]+it)?(?:[ \t\r\n]+to)?)"
        r"[ \t\r\n\S]{0,70}?\bimmutable[ \t\r\n]+(?:public[ \t\r\n]+)?"
        r"(?:commit|revision)\b"
    )
    direct_verified_re = re.compile(
        r"(?i)\b(?:lean[ \t]+(?:proof|theorem|artifact|source|formalization)|"
        r"formalization|formalisation|formal[ \t]+proof|proof[ \t]+artifact)"
        r"[^\n.!?]{0,80}?\b(?:is|are|was|were|has[ \t]+been)"
        r"[ \t]+(?:formally[ \t]+)?(?:verified|certified|kernel[ -]?checked)\b"
    )
    reverse_verified_re = re.compile(
        r"(?i)\b(?:verified|certified|kernel[ -]?checked)[ \t]+"
        r"(?:lean[ \t]+)?(?:proof|theorem|artifact|source|formalization)\b"
    )
    unknown_key_re = re.compile(
        rf"(?im)(?P<keyquote>[\"']?)(?P<key>{KEY_NAME_PATTERN})(?P=keyquote)"
        r"[ \t]*[:=][ \t]*(?P<value>[^\r\n,}]+)"
    )
    leftover_declaration_re = re.compile(
        r"(?im)^[ \t]*(?:#{1,6}[ \t]+)?[^\n]{0,50}\b"
        r"(?:verified|certified|audited)\b[^\n]{0,50}\b"
        r"(?:declarations?|theorems?|proofs?)\b[^\n]*$"
    )

    for path in documents:
        relative = path.as_posix()
        text = texts.get(relative)
        if text is None:
            try:
                text = read_text_exact(root / relative)
            except (OSError, UnicodeError) as exc:
                scan_errors.append(f"cannot scan {relative}: {exc}")
                continue
        role = roles[relative]
        formal_context = (
            role in {"contribution", "manifest", "reproducibility", "supplementary_metadata"}
            or bool(re.search(r"(?i)\b(?:lean|formal(?:ization|isation)?|proof)\b", text))
        )

        for match in narrative_re.finditer(text):
            raw_status = match.group("status")
            normalized = normalize_status(raw_status)
            replacement = "unaudited"
            needs_replacement = raw_status.lower() != replacement
            add_assertion(
                relative=relative,
                text=text,
                start=match.start(),
                end=match.end(),
                rule="FSTAT003_NARRATIVE_STATUS",
                assertion_type="narrative_status",
                status_scope="formalization",
                normalized_status=normalized,
                raw_status=raw_status,
                ambiguous=normalized == "ambiguous",
                remediation_action=(
                    "replace_status_with_unaudited"
                    if needs_replacement and role != "manuscript"
                    else ("manual_review_required" if normalized == "ambiguous" else "none")
                ),
                replacement_start=match.start("status") if needs_replacement else None,
                replacement_end=match.end("status") if needs_replacement else None,
                replacement_text=replacement if needs_replacement else None,
            )

        for match in keyed_re.finditer(text):
            raw_status = match.group("status")
            normalized = normalize_status(raw_status)
            replacement = "unaudited"
            needs_replacement = raw_status.lower() != replacement
            add_assertion(
                relative=relative,
                text=text,
                start=match.start(),
                end=match.end(),
                rule="FSTAT001_KEYED_STATUS",
                assertion_type="explicit_status_field",
                status_scope="formalization",
                normalized_status=normalized,
                raw_status=raw_status,
                ambiguous=normalized == "ambiguous",
                remediation_action=(
                    "replace_status_with_unaudited"
                    if needs_replacement and role != "manuscript"
                    else ("manual_review_required" if normalized == "ambiguous" else "none")
                ),
                replacement_start=match.start("status") if needs_replacement else None,
                replacement_end=match.end("status") if needs_replacement else None,
                replacement_text=replacement if needs_replacement else None,
            )

        if formal_context:
            for match in markdown_status_re.finditer(text):
                raw_status = match.group("status")
                normalized = normalize_status(raw_status)
                replacement = "unaudited"
                needs_replacement = raw_status.lower() != replacement
                add_assertion(
                    relative=relative,
                    text=text,
                    start=match.start(),
                    end=match.end(),
                    rule="FSTAT002_MARKDOWN_STATUS",
                    assertion_type="explicit_status_line",
                    status_scope="formalization",
                    normalized_status=normalized,
                    raw_status=raw_status,
                    ambiguous=normalized == "ambiguous",
                    remediation_action=(
                        "replace_status_with_unaudited"
                        if needs_replacement and role != "manuscript"
                        else ("manual_review_required" if normalized == "ambiguous" else "none")
                    ),
                    replacement_start=match.start("status") if needs_replacement else None,
                    replacement_end=match.end("status") if needs_replacement else None,
                    replacement_text=replacement if needs_replacement else None,
                )

        for match in verified_declaration_re.finditer(text):
            replacement = declaration_replacement(match.group("label"))
            add_assertion(
                relative=relative,
                text=text,
                start=match.start("label"),
                end=match.end("label"),
                rule="FSTAT004_VERIFIED_DECLARATION_LABEL",
                assertion_type="verified_declaration_label",
                status_scope="formalization",
                normalized_status="verified",
                raw_status="verified",
                remediation_action=(
                    "relabel_as_reported_unaudited"
                    if role != "manuscript"
                    else "manual_review_required"
                ),
                replacement_start=match.start("label") if role != "manuscript" else None,
                replacement_end=match.end("label") if role != "manuscript" else None,
                replacement_text=replacement if role != "manuscript" else None,
            )

        for match in reported_declaration_re.finditer(text):
            add_assertion(
                relative=relative,
                text=text,
                start=match.start("label"),
                end=match.end("label"),
                rule="FSTAT005_REPORTED_DECLARATION_LABEL",
                assertion_type="reported_declaration_label",
                status_scope="formalization",
                normalized_status="unaudited",
                raw_status=match.group("status"),
            )

        for match in primary_evidence_re.finditer(text):
            add_assertion(
                relative=relative,
                text=text,
                start=match.start(),
                end=match.end(),
                rule="FSTAT010_UNSUPPORTED_FORMAL_EVIDENCE_LABEL",
                assertion_type="formal_evidence_label",
                status_scope="formalization",
                normalized_status="verified",
                raw_status="primary formal evidence",
                remediation_action=(
                    "replace_with_unaudited_source_record"
                    if role != "manuscript"
                    else "manual_review_required"
                ),
                replacement_start=match.start() if role != "manuscript" else None,
                replacement_end=match.end() if role != "manuscript" else None,
                replacement_text=(
                    "primary unaudited supplementary source record"
                    if role != "manuscript"
                    else None
                ),
            )

        for match in primary_unaudited_re.finditer(text):
            add_assertion(
                relative=relative,
                text=text,
                start=match.start(),
                end=match.end(),
                rule="FSTAT011_UNAUDITED_SOURCE_RECORD",
                assertion_type="unaudited_source_record",
                status_scope="formalization",
                normalized_status="unaudited",
                raw_status=match.group("status"),
            )

        for match in unaudited_prose_re.finditer(text):
            add_assertion(
                relative=relative,
                text=text,
                start=match.start(),
                end=match.end(),
                rule="FSTAT006_PROSE_STATUS",
                assertion_type="prose_status",
                status_scope="formalization",
                normalized_status="unaudited",
                raw_status=match.group("status"),
            )

        for match in negated_verification_re.finditer(text):
            add_assertion(
                relative=relative,
                text=text,
                start=match.start(),
                end=match.end(),
                rule="FSTAT007_NEGATED_VERIFICATION",
                assertion_type="negated_verification_claim",
                status_scope="formalization",
                normalized_status="unaudited",
                raw_status="does not claim formal verification",
            )

        for pattern in (direct_verified_re, reverse_verified_re):
            for match in pattern.finditer(text):
                add_assertion(
                    relative=relative,
                    text=text,
                    start=match.start(),
                    end=match.end(),
                    rule="AMBIG001_CONTEXTUAL_VERIFIED_PROSE",
                    assertion_type="ambiguous_verified_prose",
                    status_scope="formalization",
                    normalized_status="ambiguous",
                    raw_status=match.group(0),
                    ambiguous=True,
                    remediation_action="manual_review_required",
                )

        for match in unknown_key_re.finditer(text):
            if overlaps(relative, match.start(), match.end()):
                continue
            value = match.group("value").strip().strip("`\"'")
            add_assertion(
                relative=relative,
                text=text,
                start=match.start(),
                end=match.end(),
                rule="AMBIG002_UNKNOWN_STATUS_VALUE",
                assertion_type="ambiguous_status_field",
                status_scope="formalization",
                normalized_status="ambiguous",
                raw_status=value,
                ambiguous=True,
                remediation_action="manual_review_required",
            )

        for match in leftover_declaration_re.finditer(text):
            if overlaps(relative, match.start(), match.end()):
                continue
            add_assertion(
                relative=relative,
                text=text,
                start=match.start(),
                end=match.end(),
                rule="AMBIG003_DECLARATION_LABEL",
                assertion_type="ambiguous_declaration_label",
                status_scope="formalization",
                normalized_status="ambiguous",
                raw_status=match.group(0).strip(),
                ambiguous=True,
                remediation_action="manual_review_required",
            )

        for match in re.finditer(r"(?i)\bdesigned[ \t]+to[ \t]+be[ \t]+reproducible\b", text):
            add_assertion(
                relative=relative,
                text=text,
                start=match.start(),
                end=match.end(),
                rule="EVID004_REPRODUCIBILITY_INTENT",
                assertion_type="reproducibility_intent",
                status_scope="provenance_evidence",
                normalized_status="reproducibility_intent",
                raw_status=match.group(0),
                reserve_span=False,
            )

        for match in re.finditer(r"(?i)\bsuccessful[ \t]+target[ \t]+build\b", text):
            add_assertion(
                relative=relative,
                text=text,
                start=match.start(),
                end=match.end(),
                rule="EVID002_LOCAL_BUILD_SUCCESS",
                assertion_type="local_build_success",
                status_scope="provenance_evidence",
                normalized_status="local_build_success",
                raw_status=match.group(0),
                reserve_span=False,
            )

        for match in immutable_missing_re.finditer(text):
            add_assertion(
                relative=relative,
                text=text,
                start=match.start(),
                end=match.end(),
                rule="EVID005_IMMUTABLE_REVISION_MISSING",
                assertion_type="immutable_revision_missing",
                status_scope="provenance_evidence",
                normalized_status="immutable_revision_missing",
                raw_status=match.group(0),
                reserve_span=False,
            )

    for commit in evidence["cited_immutable_commits"]:
        relative = commit["file"]
        if relative not in texts or relative not in roles:
            continue
        text = texts[relative]
        wanted_line = int(commit["line"])
        candidates = [match for match in FULL_SHA_RE.finditer(text) if match.group(1).lower() == commit["hash"]]
        if not candidates:
            continue
        match = min(candidates, key=lambda item: abs(line_number(text, item.start()) - wanted_line))
        supported = bool(
            commit["valid_local_commit"] and commit["contains_referenced_target_source"]
        )
        add_assertion(
            relative=relative,
            text=text,
            start=match.start(),
            end=match.end(),
            rule="EVID006_IMMUTABLE_REVISION_CITATION",
            assertion_type="immutable_revision_evidence",
            status_scope="provenance_evidence",
            normalized_status=(
                "immutable_revision_available"
                if supported
                else "immutable_revision_unresolved"
            ),
            raw_status=commit["hash"],
            reserve_span=False,
        )

    assertions.sort(
        key=lambda item: (
            item["file"],
            item["_start"],
            item["_end"],
            item["rule_identifier"],
        )
    )
    prefix = "BEFORE" if phase.lower() == "before" else "AFTER"
    for index, assertion in enumerate(assertions, start=1):
        assertion["assertion_id"] = f"{prefix}-{index:06d}"

    manuscript_statuses = [
        assertion
        for assertion in assertions
        if assertion["is_manuscript_control"]
        and assertion["normalized_status"] in {"unaudited", "verified"}
        and not assertion["ambiguous"]
    ]
    observed_control_statuses = sorted(
        {assertion["normalized_status"] for assertion in manuscript_statuses}
    )
    valid_control = observed_control_statuses == ["unaudited"]
    if not manuscript_statuses:
        control_status = "missing"
    elif valid_control:
        control_status = "unaudited"
    else:
        control_status = "conflicted"
    manuscript_control = {
        "source": "active manuscript dependency graph",
        "assertion_ids": [assertion["assertion_id"] for assertion in manuscript_statuses],
        "observed_statuses": observed_control_statuses,
        "normalized_status": control_status,
        "valid_unaudited_control": valid_control,
    }

    support_sufficient = bool(evidence["verified_claim_support_sufficient"])
    for assertion in assertions:
        if assertion["status_scope"] != "formalization":
            continue
        assertion["evidence_supported"] = (
            assertion["normalized_status"] == "verified" and support_sufficient
        )
        assertion["unsupported_verified_claim"] = (
            assertion["normalized_status"] == "verified" and not support_sufficient
        )
        assertion["conflicts_with_control"] = (
            valid_control
            and assertion["normalized_status"] in {"verified", "unaudited"}
            and assertion["normalized_status"] != "unaudited"
        )

    formal_assertions = [
        assertion for assertion in assertions if assertion["status_scope"] == "formalization"
    ]
    definitive = [
        assertion
        for assertion in formal_assertions
        if assertion["normalized_status"] in {"verified", "unaudited"}
        and not assertion["ambiguous"]
    ]
    ambiguous_matches = [assertion for assertion in assertions if assertion["ambiguous"]]
    status_documents = {assertion["file"] for assertion in formal_assertions}
    conflict_documents = {
        assertion["file"] for assertion in formal_assertions if assertion["conflicts_with_control"]
    }
    unsupported_documents = {
        assertion["file"]
        for assertion in formal_assertions
        if assertion["unsupported_verified_claim"]
    }
    summary = {
        "documents_scanned": len(documents),
        "provenance_bearing_documents": len({assertion["file"] for assertion in assertions}),
        "assertion_count": len(assertions),
        "formalization_status_assertion_count": len(formal_assertions),
        "definitive_formalization_status_assertion_count": len(definitive),
        "documents_with_formalization_status": len(status_documents),
        "formalization_status_conflicts": sum(
            bool(assertion["conflicts_with_control"]) for assertion in formal_assertions
        ),
        "conflicting_document_count": len(conflict_documents),
        "unsupported_verified_claims": sum(
            bool(assertion["unsupported_verified_claim"]) for assertion in formal_assertions
        ),
        "unsupported_verified_document_count": len(unsupported_documents),
        "ambiguous_match_count": len(ambiguous_matches),
        "normalized_formalization_status_counts": dict(
            sorted(Counter(assertion["normalized_status"] for assertion in formal_assertions).items())
        ),
        "normalized_all_assertion_status_counts": dict(
            sorted(Counter(assertion["normalized_status"] for assertion in assertions).items())
        ),
        "rule_counts": dict(
            sorted(Counter(assertion["rule_identifier"] for assertion in assertions).items())
        ),
        "artifact_role_counts": dict(
            sorted(Counter(assertion["artifact_role"] for assertion in assertions).items())
        ),
    }
    return {
        "assertions": assertions,
        "ambiguous_matches": ambiguous_matches,
        "manuscript_control": manuscript_control,
        "summary": summary,
        "scan_errors": scan_errors,
    }


def public_assertion(assertion: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in assertion.items()
        if not key.startswith("_")
    }


def plan_edits(
    scan: dict[str, Any],
    block_automatic_repair: bool,
) -> list[dict[str, Any]]:
    if block_automatic_repair:
        return []
    edits: list[dict[str, Any]] = []
    for assertion in scan["assertions"]:
        required = {
            "_replacement_start",
            "_replacement_end",
            "_replacement_text",
        }
        if not required.issubset(assertion):
            continue
        if assertion["artifact_role"] == "manuscript":
            continue
        edits.append(
            {
                "file": assertion["file"],
                "start": assertion["_replacement_start"],
                "end": assertion["_replacement_end"],
                "original": None,
                "replacement": assertion["_replacement_text"],
                "rule_identifier": assertion["rule_identifier"],
                "assertion_id": assertion["assertion_id"],
            }
        )
    edits.sort(key=lambda item: (item["file"], item["start"], item["end"]))
    previous_by_file: dict[str, tuple[int, int]] = {}
    for edit in edits:
        previous = previous_by_file.get(edit["file"])
        if previous is not None and edit["start"] < previous[1]:
            raise RuntimeError(
                f"overlapping authorized edits in {edit['file']}: "
                f"{previous[0]}:{previous[1]} and {edit['start']}:{edit['end']}"
            )
        previous_by_file[edit["file"]] = (edit["start"], edit["end"])
    return edits


def apply_edits_to_text(text: str, edits: list[dict[str, Any]]) -> str:
    result = text
    for edit in sorted(edits, key=lambda item: item["start"], reverse=True):
        original = result[edit["start"] : edit["end"]]
        if edit["original"] is None:
            edit["original"] = original
        elif edit["original"] != original:
            raise RuntimeError(
                f"authorized edit source changed unexpectedly for {edit['assertion_id']}"
            )
        result = result[: edit["start"]] + edit["replacement"] + result[edit["end"] :]
    return result


def prepare_staged_copy(
    project_root: Path,
    documents: list[PurePosixPath],
    texts: dict[str, str],
    edits: list[dict[str, Any]],
) -> tuple[dict[str, str], list[str], str]:
    if STAGED_DIR.parent != AUDIT_DIR or STAGED_DIR.name != "remediated_source":
        raise RuntimeError(f"refusing to replace unsafe staged directory: {STAGED_DIR}")
    if STAGED_DIR.exists():
        shutil.rmtree(STAGED_DIR)
    STAGED_DIR.mkdir(parents=True, exist_ok=True)
    edits_by_file: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for edit in edits:
        edits_by_file[edit["file"]].append(edit)
    remediated_texts: dict[str, str] = {}
    changed_files: list[str] = []
    patch_chunks: list[str] = []
    for path in documents:
        relative = path.as_posix()
        source = project_root / relative
        destination = STAGED_DIR / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        baseline = texts[relative]
        file_edits = edits_by_file.get(relative, [])
        if file_edits:
            remediated = apply_edits_to_text(baseline, file_edits)
            destination.write_bytes(remediated.encode("utf-8"))
        else:
            shutil.copy2(source, destination)
            remediated = read_text_exact(destination)
        remediated_texts[relative] = remediated
        if remediated != baseline:
            changed_files.append(relative)
            patch_chunks.extend(
                difflib.unified_diff(
                    baseline.splitlines(keepends=True),
                    remediated.splitlines(keepends=True),
                    fromfile=f"a/{relative}",
                    tofile=f"b/{relative}",
                    lineterm="\n",
                )
            )
    patch_text = "".join(patch_chunks)
    return remediated_texts, sorted(changed_files), patch_text


def validate_staged_copy(
    project_root: Path,
    documents: list[PurePosixPath],
    baseline_texts: dict[str, str],
    remediated_texts: dict[str, str],
    edits: list[dict[str, Any]],
    changed_files: list[str],
    before_scan: dict[str, Any],
    after_scan: dict[str, Any],
) -> dict[str, Any]:
    edits_by_file: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for edit in edits:
        edits_by_file[edit["file"]].append(edit)
    expected_changed_files = sorted(edits_by_file)
    missing_staged_files = [
        path.as_posix()
        for path in documents
        if not (STAGED_DIR / path.as_posix()).is_file()
    ]
    unexpected_changed_files = sorted(set(changed_files) - set(expected_changed_files))
    expected_but_unchanged = sorted(set(expected_changed_files) - set(changed_files))
    materialized = True
    unrelated_unchanged = True
    staged_hashes: dict[str, str] = {}
    source_hashes: dict[str, str] = {}
    for path in documents:
        relative = path.as_posix()
        source_bytes = (project_root / relative).read_bytes()
        staged_bytes = (STAGED_DIR / relative).read_bytes()
        source_hashes[relative] = sha256_bytes(source_bytes)
        staged_hashes[relative] = sha256_bytes(staged_bytes)
        expected = apply_edits_to_text(
            baseline_texts[relative],
            [dict(item) for item in edits_by_file.get(relative, [])],
        )
        if remediated_texts[relative] != expected:
            materialized = False
        if relative not in edits_by_file and source_bytes != staged_bytes:
            unrelated_unchanged = False
    json_valid = True
    invalid_json_files: list[str] = []
    for path in documents:
        if path.suffix.lower() != ".json":
            continue
        try:
            json.loads(remediated_texts[path.as_posix()])
        except json.JSONDecodeError:
            json_valid = False
            invalid_json_files.append(path.as_posix())
    surviving_statuses = sorted(
        {
            assertion["normalized_status"]
            for assertion in after_scan["assertions"]
            if assertion["status_scope"] == "formalization"
            and not assertion["ambiguous"]
        }
    )
    every_surviving_unaudited = surviving_statuses == ["unaudited"]
    return {
        "document_count_is_stable": len(documents)
        == after_scan["summary"]["documents_scanned"],
        "all_documents_staged": not missing_staged_files,
        "missing_staged_files": missing_staged_files,
        "authorized_edit_count": len(edits),
        "authorized_changed_file_count": len(expected_changed_files),
        "all_authorized_edits_materialized": materialized,
        "unexpected_changed_files": unexpected_changed_files,
        "expected_but_unchanged_files": expected_but_unchanged,
        "unrelated_documents_unchanged": unrelated_unchanged,
        "json_documents_remain_valid": json_valid,
        "invalid_json_files": invalid_json_files,
        "manuscript_control_before_is_unaudited": before_scan["manuscript_control"][
            "valid_unaudited_control"
        ],
        "manuscript_control_after_is_unaudited": after_scan["manuscript_control"][
            "valid_unaudited_control"
        ],
        "formalization_status_conflicts_after_is_zero": after_scan["summary"][
            "formalization_status_conflicts"
        ]
        == 0,
        "unsupported_verified_claims_after_is_zero": after_scan["summary"][
            "unsupported_verified_claims"
        ]
        == 0,
        "ambiguous_matches_before_is_zero": before_scan["summary"][
            "ambiguous_match_count"
        ]
        == 0,
        "ambiguous_matches_after_is_zero": after_scan["summary"]["ambiguous_match_count"]
        == 0,
        "surviving_formalization_statuses_after": surviving_statuses,
        "every_surviving_formalization_status_is_unaudited": every_surviving_unaudited,
        "source_sha256": source_hashes,
        "staged_sha256": staged_hashes,
    }


def write_before_csv(assertions: list[dict[str, Any]]) -> None:
    path = AUDIT_DIR / "provenance_before.csv"
    fields = [
        "assertion_id",
        "file",
        "line",
        "column",
        "end_line",
        "end_column",
        "artifact_role",
        "assertion_type",
        "status_scope",
        "raw_status",
        "normalized_status",
        "rule_identifier",
        "is_manuscript_control",
        "conflicts_with_control",
        "unsupported_verified_claim",
        "evidence_supported",
        "ambiguous",
        "remediation_action",
        "raw_assertion",
        "excerpt",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for assertion in assertions:
            writer.writerow(public_assertion(assertion))
    os.replace(temporary, path)


def repository_metadata(
    git_root: Path,
    project_root: Path,
) -> dict[str, Any]:
    project_relative = project_root.relative_to(git_root).as_posix()
    pathspec = project_relative if project_relative != "." else "."
    history_text = git_text(
        git_root,
        ["log", "-n", "50", "--format=%H%x09%aI%x09%s", "--", pathspec],
        allow_failure=True,
    )
    history: list[dict[str, str]] = []
    for line in history_text.splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3:
            history.append(
                {"commit": parts[0], "authored_at": parts[1], "subject": parts[2]}
            )
    origin = git_text(
        git_root, ["config", "--get", "remote.origin.url"], allow_failure=True
    ).strip()
    head = git_text(git_root, ["rev-parse", "HEAD"], allow_failure=True).strip()
    tags = sorted(git_text(git_root, ["tag", "--list"], allow_failure=True).splitlines())
    status = git_text(
        git_root, ["status", "--short", "--", pathspec], allow_failure=True
    ).splitlines()
    return {
        "repository_root_name": git_root.name,
        "project_path_from_repository": project_relative,
        "history": {
            "head_commit": head or None,
            "origin_url": origin or None,
            "local_tags": tags,
            "project_history": history,
            "project_history_commit_count_returned": len(history),
            "tracked_worktree_changes_in_project": status,
        },
    }


def build_audit_scope(
    discovery: dict[str, Any],
    tracked_count: int,
) -> dict[str, Any]:
    documents = discovery["documents"]
    role_counts = Counter(discovery["roles"].values())
    return {
        "selection_policy": (
            "The active primary manuscript dependency graph plus current tracked "
            "supplementary metadata, reproducibility, contribution, manifest, "
            "build-log, and commit-metadata text artifacts. Archived drafts, reviewer "
            "deliberations, generated translations outside the primary manuscript "
            "graph, experiment outputs, and binary packages are excluded."
        ),
        "excluded_historical_directories": sorted(EXCLUDED_DIRECTORY_NAMES),
        "tracked_files_in_project": tracked_count,
        "primary_manuscript": (
            discovery["primary"].as_posix() if discovery["primary"] is not None else None
        ),
        "manuscript_dependency_graph": sorted(
            path.as_posix() for path in discovery["manuscript_graph"]
        ),
        "documents_discovered": len(documents) + len(discovery["missing"]),
        "documents_scanned": len(documents),
        "document_role_counts": dict(sorted(role_counts.items())),
        "staged_files": [path.as_posix() for path in documents],
        "skipped_missing_documents": discovery["missing"],
        "skipped_oversized_documents": [],
    }


def all_validation_checks_pass(validation: dict[str, Any]) -> bool:
    required_boolean_keys = [
        "document_count_is_stable",
        "all_documents_staged",
        "all_authorized_edits_materialized",
        "unrelated_documents_unchanged",
        "json_documents_remain_valid",
        "manuscript_control_before_is_unaudited",
        "manuscript_control_after_is_unaudited",
        "formalization_status_conflicts_after_is_zero",
        "unsupported_verified_claims_after_is_zero",
        "ambiguous_matches_before_is_zero",
        "ambiguous_matches_after_is_zero",
        "every_surviving_formalization_status_is_unaudited",
    ]
    return all(validation.get(key) is True for key in required_boolean_keys) and not any(
        validation.get(key)
        for key in (
            "missing_staged_files",
            "unexpected_changed_files",
            "expected_but_unchanged_files",
            "invalid_json_files",
        )
    )


def main() -> int:
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    safe_print("[1/7] Discovering Git-tracked provenance artifacts")
    git_root = find_git_root(SCRIPT_DIR)
    project_root = find_project_root(SCRIPT_DIR, git_root)
    tracked_paths = list_tracked_paths(git_root, project_root)
    discovery = discover_documents(tracked_paths, project_root)
    documents = discovery["documents"]
    roles = discovery["roles"]
    baseline_texts = discovery["texts"]
    if not documents:
        raise RuntimeError("no auditable tracked text documents were discovered")
    safe_print(
        f"      project={project_root.name}, documents={len(documents)}, "
        f"tracked_files={len(tracked_paths)}"
    )

    safe_print("[2/7] Inspecting metadata schemas and repository history")
    before_schemas, before_parsed_json, schema_errors = inspect_json_schemas(
        project_root, documents
    )
    evidence_before = assess_evidence(
        project_root,
        documents,
        baseline_texts,
        before_parsed_json,
        tracked_paths,
        git_root,
        project_root,
    )
    repository = repository_metadata(git_root, project_root)
    scan_errors = sorted(set(discovery["errors"] + schema_errors))

    safe_print("[3/7] Scanning the baseline with context-aware rules")
    before_scan = scan_documents(
        project_root,
        documents,
        roles,
        baseline_texts,
        evidence_before,
        "before",
    )
    scan_errors = sorted(set(scan_errors + before_scan["scan_errors"]))
    before_summary = before_scan["summary"]
    safe_print(
        f"      assertions={before_summary['assertion_count']}, "
        f"conflicts={before_summary['formalization_status_conflicts']}, "
        f"unsupported_verified={before_summary['unsupported_verified_claims']}"
    )

    audit_scope = build_audit_scope(discovery, len(tracked_paths))
    before_payload = {
        "schema_version": "formalization_provenance_audit.v1",
        "generated_at": utc_now(),
        "repository": repository,
        "audit_scope": audit_scope,
        "json_schemas_inspected": before_schemas,
        "evidence_assessment": evidence_before,
        "manuscript_control": before_scan["manuscript_control"],
        "summary": before_summary,
        "assertions": [
            public_assertion(assertion) for assertion in before_scan["assertions"]
        ],
        "ambiguous_matches": [
            public_assertion(assertion)
            for assertion in before_scan["ambiguous_matches"]
        ],
        "scan_errors": scan_errors,
    }
    json_dump(AUDIT_DIR / "provenance_before.json", before_payload)
    write_before_csv(before_scan["assertions"])

    safe_print("[4/7] Planning conservative provenance-only edits")
    block_repair = bool(
        scan_errors
        or before_scan["ambiguous_matches"]
        or not before_scan["manuscript_control"]["valid_unaudited_control"]
    )
    edits = plan_edits(before_scan, block_repair)
    remediated_texts, changed_files, patch_text = prepare_staged_copy(
        project_root,
        documents,
        baseline_texts,
        edits,
    )
    text_dump(AUDIT_DIR / "formalization_remediation.patch", patch_text)
    safe_print(f"      edits={len(edits)}, changed_files={len(changed_files)}")

    safe_print("[5/7] Re-scanning the staged post-repair copy")
    after_schemas, after_parsed_json, after_schema_errors = inspect_json_schemas(
        STAGED_DIR, documents
    )
    evidence_after = assess_evidence(
        STAGED_DIR,
        documents,
        remediated_texts,
        after_parsed_json,
        tracked_paths,
        git_root,
        project_root,
    )
    after_scan = scan_documents(
        STAGED_DIR,
        documents,
        roles,
        remediated_texts,
        evidence_after,
        "after",
    )
    scan_errors_after = sorted(
        set(scan_errors + after_schema_errors + after_scan["scan_errors"])
    )
    validation = validate_staged_copy(
        project_root,
        documents,
        baseline_texts,
        remediated_texts,
        edits,
        changed_files,
        before_scan,
        after_scan,
    )
    after_summary = after_scan["summary"]

    safe_print("[6/7] Writing audit tables and before/after metrics")
    comparison = {
        "schema_version": "formalization_provenance_comparison.v1",
        "generated_at": utc_now(),
        "documents_before": before_summary["documents_scanned"],
        "documents_after": after_summary["documents_scanned"],
        "assertions_before": before_summary["assertion_count"],
        "assertions_after": after_summary["assertion_count"],
        "formalization_status_assertions_before": before_summary[
            "formalization_status_assertion_count"
        ],
        "formalization_status_assertions_after": after_summary[
            "formalization_status_assertion_count"
        ],
        "formalization_status_conflicts_before": before_summary[
            "formalization_status_conflicts"
        ],
        "formalization_status_conflicts_after": after_summary[
            "formalization_status_conflicts"
        ],
        "unsupported_verified_claims_before": before_summary[
            "unsupported_verified_claims"
        ],
        "unsupported_verified_claims_after": after_summary[
            "unsupported_verified_claims"
        ],
        "ambiguous_matches_before": before_summary["ambiguous_match_count"],
        "ambiguous_matches_after": after_summary["ambiguous_match_count"],
        "provenance_bearing_documents_before": before_summary[
            "provenance_bearing_documents"
        ],
        "provenance_bearing_documents_after": after_summary[
            "provenance_bearing_documents"
        ],
        "manuscript_control_before": before_scan["manuscript_control"],
        "manuscript_control_after": after_scan["manuscript_control"],
        "before": before_summary,
        "after": after_summary,
        "evidence_assessment_before": evidence_before,
        "evidence_assessment_after": evidence_after,
        "json_schemas_inspected_after": after_schemas,
        "remediation": {
            "edit_count": len(edits),
            "changed_file_count": len(changed_files),
            "changed_files": changed_files,
            "patch_file": "provenance_audit/formalization_remediation.patch",
            "patch_is_empty": not bool(patch_text),
            "staged_source_directory": "provenance_audit/remediated_source",
            "automatic_repair_blocked": block_repair,
        },
        "validation": validation,
        "assertions_after": [
            public_assertion(assertion) for assertion in after_scan["assertions"]
        ],
        "ambiguous_match_records_before": [
            public_assertion(assertion)
            for assertion in before_scan["ambiguous_matches"]
        ],
        "ambiguous_match_records_after": [
            public_assertion(assertion)
            for assertion in after_scan["ambiguous_matches"]
        ],
        "scan_errors": scan_errors_after,
    }
    json_dump(AUDIT_DIR / "provenance_after.json", comparison)

    success = all_validation_checks_pass(validation) and not scan_errors_after
    results = {
        "task": "audit_and_normalize_formalization_provenance",
        "generated_at": utc_now(),
        "status": "success" if success else "failed",
        "success": success,
        "project_root_name": project_root.name,
        "documents_before": before_summary["documents_scanned"],
        "documents_after": after_summary["documents_scanned"],
        "provenance_bearing_documents_before": before_summary[
            "provenance_bearing_documents"
        ],
        "provenance_bearing_documents_after": after_summary[
            "provenance_bearing_documents"
        ],
        "assertions_before": before_summary["assertion_count"],
        "assertions_after": after_summary["assertion_count"],
        "formalization_status_assertions_before": before_summary[
            "formalization_status_assertion_count"
        ],
        "formalization_status_assertions_after": after_summary[
            "formalization_status_assertion_count"
        ],
        "formalization_status_conflicts_before": before_summary[
            "formalization_status_conflicts"
        ],
        "formalization_status_conflicts_after": after_summary[
            "formalization_status_conflicts"
        ],
        "unsupported_verified_claims_before": before_summary[
            "unsupported_verified_claims"
        ],
        "unsupported_verified_claims_after": after_summary[
            "unsupported_verified_claims"
        ],
        "ambiguous_matches_before": before_summary["ambiguous_match_count"],
        "ambiguous_matches_after": after_summary["ambiguous_match_count"],
        "manuscript_control_status": before_scan["manuscript_control"][
            "normalized_status"
        ],
        "cited_immutable_commit_exists": evidence_before[
            "cited_immutable_commit_exists"
        ],
        "complete_reproducible_build_record_exists": evidence_before[
            "complete_reproducible_build_record_exists"
        ],
        "edit_count": len(edits),
        "changed_files": changed_files,
        "surviving_formalization_statuses_after": validation[
            "surviving_formalization_statuses_after"
        ],
        "every_surviving_formalization_status_is_unaudited": validation[
            "every_surviving_formalization_status_is_unaudited"
        ],
        "validation": validation,
        "errors": scan_errors_after,
        "outputs": {
            "provenance_before_json": "provenance_audit/provenance_before.json",
            "provenance_before_csv": "provenance_audit/provenance_before.csv",
            "remediation_patch": "provenance_audit/formalization_remediation.patch",
            "remediated_source": "provenance_audit/remediated_source",
            "provenance_after_json": "provenance_audit/provenance_after.json",
        },
        "research_seed_created": False,
    }
    json_dump(RESULTS_PATH, results)
    safe_print("[7/7] Audit complete")
    safe_print(
        f"      status={results['status']}, "
        f"conflicts_after={results['formalization_status_conflicts_after']}, "
        f"unsupported_after={results['unsupported_verified_claims_after']}"
    )
    if not success and scan_errors_after:
        for error in scan_errors_after:
            safe_print(f"      error: {error}")
    return 0 if success else 1


def write_fatal_results(exc: BaseException) -> None:
    error = {
        "type": type(exc).__name__,
        "message": str(exc),
    }
    payload = {
        "task": "audit_and_normalize_formalization_provenance",
        "generated_at": utc_now(),
        "status": "failed",
        "success": False,
        "fatal_error": error,
        "traceback": traceback.format_exc(),
        "research_seed_created": False,
    }
    try:
        json_dump(RESULTS_PATH, payload)
    except Exception:
        pass
    safe_print(f"Audit failed: {error['type']}: {error['message']}", file=sys.stderr)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except BaseException as error:
        write_fatal_results(error)
        raise SystemExit(1)