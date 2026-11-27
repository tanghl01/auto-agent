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

import ast
import csv
import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
from collections import Counter, defaultdict, deque
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from time import perf_counter
from typing import Any, Iterable


TASK_NAME = "Reproduce the original result and audit the Lean artifact"
TARGET_M = 1
TARGET_EXPONENT = 3
METRIC_PREFIXES = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
STANDARD_LEAN_AXIOMS = {
    "Classical.choice",
    "propext",
    "Quot.sound",
}
PLACEHOLDER_TOKENS = ("sorry", "admit", "sorryAx")
OUTPUT_NAMES = (
    "artifact_manifest.json",
    "baseline_reproduction.json",
    "lean_audit.json",
    "lean_audit.txt",
    "artifact_positioning.txt",
)
_PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except OSError:
            pass
    except OSError as exc:
        if exc.errno != 32:
            raise
        _PRINT_ENABLED = False


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_fingerprint(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {"bytes": len(data), "sha256": sha256_bytes(data)}


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
            temporary = handle.name
        os.replace(temporary, path)
    except Exception:
        if temporary:
            try:
                Path(temporary).unlink(missing_ok=True)
            except OSError:
                pass
        raise


def write_json(path: Path, value: Any) -> None:
    atomic_write_text(
        path,
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
    )


def find_project_root(script_path: Path) -> Path:
    for candidate in (script_path.parent, *script_path.parents):
        if (
            (candidate / "writing" / "paper" / "main.tex").is_file()
            and (candidate / "result_bundle").is_dir()
            and (candidate / "exp").is_dir()
        ):
            return candidate.resolve()
    raise FileNotFoundError(
        "No ancestor of run.py contains writing/paper/main.tex, result_bundle, and exp."
    )


def display_path(path: Path, project_root: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(project_root.resolve()).as_posix()
    except ValueError:
        return str(resolved)


def json_type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, dict):
        return "object"
    if isinstance(value, list):
        return "array"
    if isinstance(value, str):
        return "string"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    return type(value).__name__


def inspect_json_schema(path: Path) -> tuple[dict[str, Any], Any | None]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return {"status": "invalid", "error": f"{type(exc).__name__}: {exc}"}, None
    schema: dict[str, Any] = {
        "status": "inspected",
        "top_level_type": json_type_name(payload),
    }
    if isinstance(payload, dict):
        keys = sorted(str(key) for key in payload)
        schema["top_level_keys"] = keys
        schema["top_level_value_types"] = {
            str(key): json_type_name(payload[key]) for key in sorted(payload, key=str)
        }
    elif isinstance(payload, list):
        schema["item_count"] = len(payload)
        schema["sample_item_types"] = sorted(
            {json_type_name(value) for value in payload[:100]}
        )
        if payload and all(isinstance(value, dict) for value in payload[:100]):
            schema["sample_object_keys"] = sorted(
                {
                    str(key)
                    for value in payload[:100]
                    for key in value
                }
            )
    return schema, payload


def infer_scalar_type(text: str) -> str:
    stripped = text.strip()
    if not stripped:
        return "empty"
    if stripped.lower() in {"true", "false"}:
        return "boolean"
    try:
        int(stripped)
        return "integer"
    except ValueError:
        pass
    try:
        Fraction(stripped)
        return "rational"
    except (ValueError, ZeroDivisionError):
        return "text"


def inspect_csv_schema(path: Path) -> dict[str, Any]:
    previous_limit = csv.field_size_limit()
    try:
        csv.field_size_limit(min(sys.maxsize, 2_147_483_647))
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            try:
                header = next(reader)
            except StopIteration:
                return {
                    "status": "inspected",
                    "columns": [],
                    "row_count": 0,
                    "metric_family_columns": {
                        prefix: [] for prefix in METRIC_PREFIXES
                    },
                }
            columns = [str(value) for value in header]
            samples: dict[str, list[str]] = {column: [] for column in columns}
            row_count = 0
            width_mismatches = 0
            for row in reader:
                row_count += 1
                if len(row) != len(columns):
                    width_mismatches += 1
                if row_count <= 100:
                    for index, column in enumerate(columns):
                        if index < len(row) and row[index].strip():
                            samples[column].append(row[index])
            return {
                "status": "inspected",
                "columns": columns,
                "row_count": row_count,
                "width_mismatch_count": width_mismatches,
                "sample_column_types": {
                    column: sorted(
                        {infer_scalar_type(value) for value in values}
                    )
                    for column, values in samples.items()
                },
                "metric_family_columns": {
                    prefix: sorted(
                        column for column in columns if column.startswith(prefix)
                    )
                    for prefix in METRIC_PREFIXES
                },
            }
    except (OSError, UnicodeError, csv.Error) as exc:
        return {"status": "invalid", "error": f"{type(exc).__name__}: {exc}"}
    finally:
        csv.field_size_limit(previous_limit)


def load_csv_after_schema(
    path: Path, schema: dict[str, Any]
) -> tuple[list[str], list[dict[str, str]]]:
    if schema.get("status") != "inspected":
        raise ValueError(f"Cannot load uninspected CSV {path}")
    columns = schema.get("columns")
    if not isinstance(columns, list):
        raise TypeError(f"CSV schema for {path} has no columns list")
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        actual = list(reader.fieldnames or [])
        if actual != columns:
            raise ValueError(f"CSV header changed while inspecting {path}")
        return actual, [dict(row) for row in reader]


def inspect_python_schema(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text, filename=str(path))
    except (OSError, UnicodeError, SyntaxError) as exc:
        return {"status": "invalid", "error": f"{type(exc).__name__}: {exc}"}
    functions = sorted(
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    )
    assignments = sorted(
        {
            target.id
            for node in ast.walk(tree)
            if isinstance(node, (ast.Assign, ast.AnnAssign))
            for target in (
                node.targets
                if isinstance(node, ast.Assign)
                else [node.target]
            )
            if isinstance(target, ast.Name)
        }
    )
    return {
        "status": "inspected",
        "function_names": functions,
        "module_assignment_names": assignments,
        "uses_fraction": "Fraction" in text,
        "uses_math_comb": bool(re.search(r"\b(?:math\.)?comb\s*\(", text)),
        "mentions_a357513": "A357513" in text or "a357513" in text.lower(),
        "metric_family_names": {
            prefix: sorted(
                set(re.findall(rf"\b{re.escape(prefix)}[A-Za-z0-9_.]+", text))
            )
            for prefix in METRIC_PREFIXES
        },
    }


def strip_lean_comments_and_strings(text: str) -> str:
    output = list(text)
    index = 0
    block_depth = 0
    in_line_comment = False
    in_string = False
    escaped = False
    while index < len(text):
        char = text[index]
        next_char = text[index + 1] if index + 1 < len(text) else ""
        if in_line_comment:
            if char == "\n":
                in_line_comment = False
            else:
                output[index] = " "
            index += 1
            continue
        if block_depth:
            if char == "/" and next_char == "-":
                output[index] = output[index + 1] = " "
                block_depth += 1
                index += 2
                continue
            if char == "-" and next_char == "/":
                output[index] = output[index + 1] = " "
                block_depth -= 1
                index += 2
                continue
            if char != "\n":
                output[index] = " "
            index += 1
            continue
        if in_string:
            if char != "\n":
                output[index] = " "
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            index += 1
            continue
        if char == "-" and next_char == "-":
            output[index] = output[index + 1] = " "
            in_line_comment = True
            index += 2
            continue
        if char == "/" and next_char == "-":
            output[index] = output[index + 1] = " "
            block_depth = 1
            index += 2
            continue
        if char == '"':
            output[index] = " "
            in_string = True
        index += 1
    return "".join(output)


DECLARATION_LINE = re.compile(
    r"^[ \t]*"
    r"(?P<modifiers>(?:(?:private|protected|noncomputable|unsafe|partial|local)"
    r"[ \t]+)*)"
    r"(?P<kind>theorem|lemma|def|abbrev|axiom|constant|opaque|instance|"
    r"inductive|structure|class)"
    r"[ \t]+(?P<name>[A-Za-z_][A-Za-z0-9_'.]*)",
)


def count_token_occurrences(text: str, token: str) -> int:
    return len(
        re.findall(
            rf"(?<![A-Za-z0-9_']){re.escape(token)}(?![A-Za-z0-9_'])",
            text,
        )
    )


def parse_lean_source(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    stripped = strip_lean_comments_and_strings(text)
    imports: list[str] = []
    declaration_starts: list[dict[str, Any]] = []
    namespace_stack: list[str] = []
    offset = 0
    for line_number, line in enumerate(stripped.splitlines(keepends=True), start=1):
        import_match = re.match(r"^[ \t]*import[ \t]+(.+?)[ \t]*$", line.rstrip("\n"))
        if import_match:
            imports.extend(import_match.group(1).split())
        namespace_match = re.match(
            r"^[ \t]*namespace[ \t]+([A-Za-z_][A-Za-z0-9_'.]*)[ \t]*$",
            line.rstrip("\n"),
        )
        if namespace_match:
            namespace_stack.append(namespace_match.group(1))
            offset += len(line)
            continue
        if re.match(
            r"^[ \t]*end(?:[ \t]+[A-Za-z_][A-Za-z0-9_'.]*)?[ \t]*$",
            line.rstrip("\n"),
        ):
            if namespace_stack:
                namespace_stack.pop()
            offset += len(line)
            continue
        declaration_match = DECLARATION_LINE.match(line.rstrip("\n"))
        if declaration_match:
            local_name = declaration_match.group("name")
            full_name = (
                ".".join([*namespace_stack, local_name])
                if namespace_stack and "." not in local_name
                else local_name
            )
            declaration_starts.append(
                {
                    "name": local_name,
                    "base_name": local_name.rsplit(".", 1)[-1],
                    "full_name": full_name,
                    "kind": declaration_match.group("kind"),
                    "modifiers": declaration_match.group("modifiers").split(),
                    "line": line_number,
                    "start": offset + declaration_match.start(),
                }
            )
        offset += len(line)

    declarations: list[dict[str, Any]] = []
    base_to_names: dict[str, list[str]] = defaultdict(list)
    for declaration in declaration_starts:
        base_to_names[declaration["base_name"]].append(declaration["full_name"])
    for index, declaration in enumerate(declaration_starts):
        end = (
            declaration_starts[index + 1]["start"]
            if index + 1 < len(declaration_starts)
            else len(stripped)
        )
        block = stripped[declaration["start"] : end]
        dependencies: set[str] = set()
        for base_name, full_names in base_to_names.items():
            for full_name in full_names:
                if full_name == declaration["full_name"]:
                    continue
                full_pattern = rf"(?<![A-Za-z0-9_']){re.escape(full_name)}(?![A-Za-z0-9_'])"
                simple_pattern = rf"(?<![A-Za-z0-9_']){re.escape(base_name)}(?![A-Za-z0-9_'])"
                if re.search(full_pattern, block) or (
                    len(base_name) >= 4
                    and len(full_names) == 1
                    and re.search(simple_pattern, block)
                ):
                    dependencies.add(full_name)
        item = {
            key: value
            for key, value in declaration.items()
            if key not in {"start"}
        }
        item["direct_dependencies"] = sorted(dependencies)
        item["placeholder_counts"] = {
            token: count_token_occurrences(block, token)
            for token in PLACEHOLDER_TOKENS
        }
        item["unsafe_declaration"] = "unsafe" in declaration["modifiers"]
        item["custom_axiom_declaration"] = declaration["kind"] in {
            "axiom",
            "constant",
        }
        declarations.append(item)
    return {
        "imports": sorted(dict.fromkeys(imports)),
        "declarations": declarations,
        "declaration_count": len(declarations),
        "file_placeholder_counts": {
            token: count_token_occurrences(stripped, token)
            for token in PLACEHOLDER_TOKENS
        },
        "unsafe_declaration_count": sum(
            bool(item["unsafe_declaration"]) for item in declarations
        ),
        "custom_axiom_declaration_count": sum(
            bool(item["custom_axiom_declaration"]) for item in declarations
        ),
    }


def inspect_lean_schema(path: Path) -> dict[str, Any]:
    try:
        parsed = parse_lean_source(path)
    except (OSError, UnicodeError) as exc:
        return {"status": "invalid", "error": f"{type(exc).__name__}: {exc}"}
    return {
        "status": "inspected",
        "imports": parsed["imports"],
        "declaration_count": parsed["declaration_count"],
        "declared_names": [
            item["full_name"] for item in parsed["declarations"]
        ],
        "placeholder_counts": parsed["file_placeholder_counts"],
        "unsafe_declaration_count": parsed["unsafe_declaration_count"],
        "custom_axiom_declaration_count": parsed[
            "custom_axiom_declaration_count"
        ],
    }


def file_categories(path: Path, project_root: Path, text: str | None) -> list[str]:
    relative = display_path(path, project_root)
    categories: set[str] = set()
    suffix = path.suffix.lower()
    if relative.startswith("writing/paper/") and suffix in {".tex", ".md", ".bib"}:
        categories.add("current_manuscript_source")
    if relative.startswith("writing/math_manuscript/") and suffix in {
        ".tex",
        ".md",
        ".bib",
        ".json",
    }:
        categories.add("archived_manuscript_or_review")
    if suffix == ".csv" or (text is not None and "\\begin{tabular}" in text):
        categories.add("table")
    if suffix in {".json", ".csv", ".txt", ".log"} and (
        relative.startswith("exp/")
        or relative.startswith("result_bundle/")
        or relative.startswith("writing/result_bundle/")
    ):
        categories.add("stored_result_or_log")
    if suffix == ".py" and text is not None and (
        ("A357513" in text or "a357513" in text.lower())
        and ("comb(" in text or "apery_kernel" in text or "weighted_sum" in text)
    ):
        categories.add("kernel_evaluator")
    if suffix == ".lean":
        categories.add("lean_source")
    if path.name in {"lakefile.lean", "lake-manifest.json", "lean-toolchain"}:
        categories.add("lean_build_metadata")
    if "lean_build" in path.name.lower() or (
        suffix == ".log" and text is not None and "lake env lean" in text
    ):
        categories.add("lean_compilation_record")
    return sorted(categories)


def discover_input_paths(
    project_root: Path, script_dir: Path, task_plan_path: Path
) -> list[Path]:
    roots = [
        project_root / "writing" / "paper",
        project_root / "writing" / "math_manuscript",
        project_root / "writing" / "result_bundle",
        project_root / "writing" / "github_support_materials",
        project_root / "result_bundle",
        project_root / "scripts",
        project_root / "exp",
    ]
    allowed_suffixes = {
        ".tex",
        ".md",
        ".bib",
        ".json",
        ".csv",
        ".txt",
        ".log",
        ".lean",
        ".py",
    }
    paths: set[Path] = {task_plan_path.resolve()}
    for root in roots:
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            resolved = path.resolve()
            if resolved == script_dir or script_dir in resolved.parents:
                continue
            if "__pycache__" in resolved.parts:
                continue
            if path.name == "lean-toolchain":
                paths.add(resolved)
                continue
            if path.suffix.lower() not in allowed_suffixes:
                continue
            relative = display_path(resolved, project_root)
            if relative.startswith("exp/"):
                if path.name in {
                    "status.json",
                    ".ara_codex_status.json",
                    "stderr.txt",
                    "stdout.txt",
                }:
                    continue
                if (
                    "revrun_20260724_063748" not in relative
                    and path.name != "results_summary.json"
                    and resolved != task_plan_path.resolve()
                ):
                    continue
            paths.add(resolved)
    return sorted(paths, key=lambda value: display_path(value, project_root))


def inventory_artifacts(
    project_root: Path, script_dir: Path, task_plan_path: Path
) -> tuple[dict[str, Any], dict[Path, dict[str, Any]]]:
    entries: list[dict[str, Any]] = []
    metadata_by_path: dict[Path, dict[str, Any]] = {}
    for path in discover_input_paths(project_root, script_dir, task_plan_path):
        suffix = path.suffix.lower()
        text: str | None = None
        if suffix in {".tex", ".md", ".bib", ".txt", ".log", ".lean", ".py"}:
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                text = None
        categories = file_categories(path, project_root, text)
        if not categories and path != task_plan_path.resolve():
            continue
        entry: dict[str, Any] = {
            "path": display_path(path, project_root),
            "kind": suffix.lstrip(".") if suffix else path.name,
            "categories": categories,
            **file_fingerprint(path),
        }
        if suffix == ".json":
            schema, payload = inspect_json_schema(path)
            entry["schema"] = schema
            metadata_by_path[path] = {
                "schema": schema,
                "payload": payload,
                "entry": entry,
            }
        elif suffix == ".csv":
            schema = inspect_csv_schema(path)
            entry["schema"] = schema
            metadata_by_path[path] = {"schema": schema, "entry": entry}
        elif suffix == ".lean":
            schema = inspect_lean_schema(path)
            entry["schema"] = schema
            metadata_by_path[path] = {"schema": schema, "entry": entry}
        elif suffix == ".py":
            schema = inspect_python_schema(path)
            entry["schema"] = schema
            metadata_by_path[path] = {"schema": schema, "entry": entry}
        else:
            entry["schema"] = {
                "status": "inspected" if text is not None else "unreadable",
                "line_count": len(text.splitlines()) if text is not None else None,
                "contains_latex_table": (
                    "\\begin{tabular}" in text if text is not None else None
                ),
            }
            metadata_by_path[path] = {"schema": entry["schema"], "entry": entry}
        entries.append(entry)

    hashes: dict[str, list[str]] = defaultdict(list)
    for entry in entries:
        hashes[entry["sha256"]].append(entry["path"])
    duplicate_groups = [
        {"sha256": digest, "paths": sorted(paths), "copy_count": len(paths)}
        for digest, paths in sorted(hashes.items())
        if len(paths) > 1
    ]
    category_counts = Counter(
        category for entry in entries for category in entry["categories"]
    )
    manifest = {
        "schema_version": "a357513.task01.artifact_manifest.v1",
        "generated_at_utc": utc_now(),
        "project_root": str(project_root),
        "inventory_scope": {
            "current_task_directory_excluded": str(script_dir),
            "binary_archives_and_rendered_pdfs_excluded": True,
            "structured_files_schema_inspected_before_field_access": True,
            "description": (
                "Current and archived manuscript sources, prior experiment tables "
                "and structured results, exact evaluators, Lean sources, build "
                "metadata, and compilation records relevant to A357513."
            ),
        },
        "counts": {
            "files": len(entries),
            "unique_content_hashes": len(hashes),
            "duplicate_content_groups": len(duplicate_groups),
            "by_category": dict(sorted(category_counts.items())),
        },
        "duplicate_content_groups": duplicate_groups,
        "artifacts": entries,
        "generated_outputs": [f"artifacts/task_01/{name}" for name in OUTPUT_NAMES],
    }
    return manifest, metadata_by_path


def choose_task_plan(project_root: Path, script_dir: Path) -> Path:
    run_match = re.fullmatch(r"(revrun_\d{8}_\d{6})_r(\d+)_task_\d+", script_dir.name)
    if run_match:
        candidate = (
            project_root
            / "exp"
            / f"{run_match.group(1)}_round_{int(run_match.group(2))}_task_plan.json"
        )
        if candidate.is_file():
            schema, payload = inspect_json_schema(candidate)
            if (
                schema.get("status") == "inspected"
                and isinstance(payload, dict)
                and isinstance(payload.get("tasks"), list)
                and any(
                    isinstance(task, dict)
                    and task.get("id") == "task_01"
                    and task.get("name") == TASK_NAME
                    for task in payload["tasks"]
                )
            ):
                return candidate.resolve()
    matches: list[Path] = []
    for path in sorted((project_root / "exp").glob("*task_plan.json")):
        schema, payload = inspect_json_schema(path)
        if schema.get("status") != "inspected" or not isinstance(payload, dict):
            continue
        tasks = payload.get("tasks")
        if not isinstance(tasks, list):
            continue
        if any(
            isinstance(task, dict)
            and task.get("id") == "task_01"
            and task.get("name") == TASK_NAME
            for task in tasks
        ):
            matches.append(path.resolve())
    if len(matches) != 1:
        raise RuntimeError(
            f"Expected one task plan containing task_01 '{TASK_NAME}', found "
            f"{len(matches)}: {matches}"
        )
    return matches[0]


def extract_embedded_published_snapshots(
    project_root: Path, metadata_by_path: dict[Path, dict[str, Any]]
) -> list[dict[str, Any]]:
    snapshots: list[dict[str, Any]] = []
    for path, metadata in metadata_by_path.items():
        schema = metadata.get("schema", {})
        if path.suffix.lower() != ".py" or schema.get("status") != "inspected":
            continue
        if not schema.get("mentions_a357513"):
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (OSError, UnicodeError, SyntaxError):
            continue
        string_constants: dict[str, str] = {}
        for node in tree.body:
            if isinstance(node, ast.Assign):
                targets = [target for target in node.targets if isinstance(target, ast.Name)]
                if not targets:
                    continue
                try:
                    value = ast.literal_eval(node.value)
                except (ValueError, SyntaxError):
                    continue
                for target in targets:
                    if isinstance(value, str):
                        string_constants[target.id] = value
                    if (
                        isinstance(value, dict)
                        and "PUBLISHED" in target.id.upper()
                        and "357513" in target.id
                        and value
                        and all(
                            isinstance(key, int)
                            and isinstance(item, int)
                            and key >= 0
                            and item >= 0
                            for key, item in value.items()
                        )
                    ):
                        snapshots.append(
                            {
                                "source_path": display_path(path, project_root),
                                "source_sha256": metadata["entry"]["sha256"],
                                "assignment": target.id,
                                "source_url": string_constants.get(
                                    "OEIS_SOURCE_URL"
                                ),
                                "snapshot_date": string_constants.get(
                                    "OEIS_SNAPSHOT_DATE"
                                ),
                                "values": dict(sorted(value.items())),
                            }
                        )
    return snapshots


def extract_formal_test_observations(
    project_root: Path, metadata_by_path: dict[Path, dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    candidates = [
        path
        for path in metadata_by_path
        if path.name == "FormalConjectures_OEIS_357513.lean"
    ]
    by_hash: dict[str, list[Path]] = defaultdict(list)
    for path in candidates:
        by_hash[metadata_by_path[path]["entry"]["sha256"]].append(path)
    observations: list[dict[str, Any]] = []
    sources: list[dict[str, Any]] = []
    pattern = re.compile(
        r"\btheorem\s+([A-Za-z0-9_']+)\s*:\s*a\s+(\d+)\s*=\s*(\d+)\s*:="
    )
    for digest, paths in sorted(by_hash.items()):
        representative = sorted(paths)[0]
        text = strip_lean_comments_and_strings(
            representative.read_text(encoding="utf-8")
        )
        parsed_values: dict[int, int] = {}
        for theorem_name, n_text, value_text in pattern.findall(text):
            n = int(n_text)
            value = int(value_text)
            if n in parsed_values and parsed_values[n] != value:
                raise ValueError(
                    f"Conflicting FormalConjectures values at n={n} in {representative}"
                )
            parsed_values[n] = value
            observations.append(
                {
                    "source_class": "formalconjectures_concrete_test",
                    "source_path": display_path(representative, project_root),
                    "source_sha256": digest,
                    "locator": theorem_name,
                    "field": "a",
                    "n": n,
                    "semantic": "sequence_value",
                    "observed_raw": str(value),
                }
            )
        sources.append(
            {
                "representative_path": display_path(representative, project_root),
                "sha256": digest,
                "duplicate_paths": [
                    display_path(path, project_root) for path in sorted(paths)
                ],
                "parsed_values": {str(key): value for key, value in parsed_values.items()},
            }
        )
    return observations, sources


def current_manuscript_files(project_root: Path) -> list[Path]:
    paper_root = project_root / "writing" / "paper"
    return sorted(
        path
        for path in paper_root.rglob("*.tex")
        if path.is_file() and path.name not in {"main.aux", "main.out"}
    )


def extract_paper_value_observations(project_root: Path) -> list[dict[str, Any]]:
    patterns = [
        ("a(0)", 0, 0, re.compile(r"a\s*\(\s*0\s*\)\s*=\s*0")),
        (
            "u_m(1)",
            1,
            4,
            re.compile(r"u_\s*m\s*\(\s*1\s*\)\s*=\s*4"),
        ),
    ]
    observations: list[dict[str, Any]] = []
    for path in current_manuscript_files(project_root):
        text = path.read_text(encoding="utf-8")
        for label, n, value, pattern in patterns:
            for match in pattern.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                observations.append(
                    {
                        "source_class": "current_manuscript_explicit_value",
                        "source_path": display_path(path, project_root),
                        "source_sha256": file_fingerprint(path)["sha256"],
                        "locator": f"line {line}: {label}",
                        "field": label,
                        "n": n,
                        "semantic": "sequence_value",
                        "observed_raw": str(value),
                    }
                )
    return observations


def select_column(columns: list[str], candidates: Iterable[str]) -> str | None:
    lowered = {column.lower(): column for column in columns}
    for candidate in candidates:
        if candidate.lower() in lowered:
            return lowered[candidate.lower()]
    return None


def classify_baseline_column(column: str) -> str | None:
    lower = column.lower()
    if any(lower.startswith(prefix) for prefix in METRIC_PREFIXES):
        return None
    if "control" in lower or lower.startswith("target_minus_"):
        return None
    if lower.endswith("exact_sum"):
        return "rational_sum"
    if lower in {"direct_numerator", "claimed_numerator"}:
        return "signed_numerator"
    if lower in {"direct_denominator", "claimed_denominator"}:
        return "denominator"
    if (
        lower.endswith("sequence_value")
        or lower == "published_value"
        or lower == "claimed_value"
    ):
        return "sequence_value"
    if "residual" in lower and lower.endswith("denominator"):
        return "residual_denominator"
    if "residual" in lower:
        return "zero_residual"
    if lower.endswith("_match"):
        return "true_boolean"
    return None


def extract_csv_baseline_observations(
    project_root: Path, metadata_by_path: dict[Path, dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    observations: list[dict[str, Any]] = []
    inspected_tables: list[dict[str, Any]] = []
    for path, metadata in sorted(
        metadata_by_path.items(), key=lambda item: display_path(item[0], project_root)
    ):
        if path.suffix.lower() != ".csv":
            continue
        schema = metadata.get("schema", {})
        if schema.get("status") != "inspected":
            continue
        columns_value = schema.get("columns")
        if not isinstance(columns_value, list):
            continue
        columns = [str(column) for column in columns_value]
        n_column = select_column(columns, ("n", "sequence_index", "index"))
        semantic_columns = {
            column: classify_baseline_column(column)
            for column in columns
            if classify_baseline_column(column) is not None
        }
        if n_column is None or not semantic_columns:
            continue
        m_column = select_column(columns, ("target_m", "m"))
        exponent_column = select_column(
            columns, ("target_weight_exponent", "weight_exponent", "exponent")
        )
        weight_column = select_column(columns, ("weight", "target_weight"))
        _, rows = load_csv_after_schema(path, schema)
        accepted_rows = 0
        for row_number, row in enumerate(rows, start=2):
            raw_n = (row.get(n_column) or "").strip()
            try:
                n = int(raw_n)
            except ValueError:
                continue
            if n < 0:
                continue
            if m_column and (row.get(m_column) or "").strip():
                try:
                    if int(Fraction((row[m_column] or "").strip())) != TARGET_M:
                        continue
                except (ValueError, ZeroDivisionError):
                    continue
            if exponent_column and (row.get(exponent_column) or "").strip():
                try:
                    if (
                        int(Fraction((row[exponent_column] or "").strip()))
                        != TARGET_EXPONENT
                    ):
                        continue
                except (ValueError, ZeroDivisionError):
                    continue
            if weight_column and (row.get(weight_column) or "").strip():
                normalized_weight = re.sub(
                    r"\s+", "", (row[weight_column] or "").lower()
                )
                if normalized_weight not in {"1/k^3", "k^-3", "1/(k^3)"}:
                    continue
            accepted_rows += 1
            for column, semantic in semantic_columns.items():
                raw_value = (row.get(column) or "").strip()
                if not raw_value:
                    continue
                observations.append(
                    {
                        "source_class": "stored_csv_value",
                        "source_path": display_path(path, project_root),
                        "source_sha256": metadata["entry"]["sha256"],
                        "locator": f"row {row_number}",
                        "field": column,
                        "n": n,
                        "semantic": semantic,
                        "observed_raw": raw_value,
                    }
                )
        if accepted_rows:
            inspected_tables.append(
                {
                    "path": display_path(path, project_root),
                    "sha256": metadata["entry"]["sha256"],
                    "headers": columns,
                    "metric_family_columns": schema.get(
                        "metric_family_columns", {}
                    ),
                    "row_count": schema.get("row_count"),
                    "accepted_target_rows": accepted_rows,
                    "selected_index_column": n_column,
                    "discovered_target_value_columns": sorted(semantic_columns),
                }
            )
    return observations, inspected_tables


def apery_kernel(n: int, k: int) -> int:
    if n < 0 or k < 0 or k > n:
        raise ValueError(f"Kernel domain violation: n={n}, k={k}")
    return math.comb(n, k) ** 2 * math.comb(n + k, k) ** 2


def direct_weighted_sum(n: int, exponent: int) -> Fraction:
    if n < 0 or exponent < 0:
        raise ValueError(f"Invalid weighted-sum arguments n={n}, exponent={exponent}")
    return sum(
        (
            Fraction(apery_kernel(n, k), k**exponent)
            for k in range(1, n + 1)
        ),
        Fraction(0, 1),
    )


def ratio_kernel_terms(n: int) -> list[tuple[int, int]]:
    if n < 0:
        raise ValueError(f"n must be nonnegative, got {n}")
    if n == 0:
        return []
    k = 1
    kernel = n**2 * (n + 1) ** 2
    result = [(k, kernel)]
    while k < n:
        numerator = kernel * (n - k) ** 2 * (n + k + 1) ** 2
        denominator = (k + 1) ** 4
        next_kernel, remainder = divmod(numerator, denominator)
        if remainder:
            raise ArithmeticError(
                f"Nonintegral term ratio at n={n}, k={k}: remainder={remainder}"
            )
        k += 1
        kernel = next_kernel
        result.append((k, kernel))
    return result


def ratio_weighted_sum(terms: list[tuple[int, int]], exponent: int) -> Fraction:
    return sum(
        (Fraction(kernel, k**exponent) for k, kernel in terms),
        Fraction(0, 1),
    )


def fraction_text(value: Fraction) -> str:
    return (
        str(value.numerator)
        if value.denominator == 1
        else f"{value.numerator}/{value.denominator}"
    )


def determine_reproduction_indices(
    observations: list[dict[str, Any]]
) -> tuple[list[int], dict[str, Any]]:
    observed_indices = sorted(
        {
            int(observation["n"])
            for observation in observations
            if isinstance(observation.get("n"), int)
            and int(observation["n"]) >= 0
        }
    )
    if not observed_indices:
        raise ValueError("No concrete baseline indices were discovered")
    maximum = max(observed_indices)
    if maximum <= 250 and observed_indices == list(range(min(observed_indices), maximum + 1)):
        indices = list(range(0, maximum + 1))
        mode = "contiguous_zero_through_maximum_available_index"
    elif maximum <= 250:
        indices = sorted(set(observed_indices) | set(range(0, maximum + 1)))
        mode = "filled_contiguous_zero_through_maximum_available_index"
    else:
        indices = observed_indices
        mode = "observed_indices_only_large_range_guard"
    return indices, {
        "mode": mode,
        "available_observed_indices": observed_indices,
        "n_min": min(indices),
        "n_max": max(indices),
        "count": len(indices),
    }


def recompute_baseline(indices: list[int]) -> tuple[list[dict[str, Any]], dict[int, dict[str, Any]], dict[str, Any]]:
    values: list[dict[str, Any]] = []
    by_n: dict[int, dict[str, Any]] = {}
    kernel_term_checks = 0
    kernel_mismatches: list[dict[str, Any]] = []
    formula_mismatches: list[dict[str, Any]] = []
    for n in indices:
        expected = direct_weighted_sum(n, TARGET_EXPONENT)
        terms = ratio_kernel_terms(n)
        for k, ratio_value in terms:
            kernel_term_checks += 1
            direct_kernel = apery_kernel(n, k)
            if ratio_value != direct_kernel:
                kernel_mismatches.append(
                    {
                        "n": n,
                        "k": k,
                        "expected_kernel": str(direct_kernel),
                        "observed_ratio_kernel": str(ratio_value),
                    }
                )
        observed = ratio_weighted_sum(terms, TARGET_EXPONENT)
        residual = observed - expected
        if residual:
            formula_mismatches.append(
                {
                    "n": n,
                    "expected_exact_sum": fraction_text(expected),
                    "observed_ratio_exact_sum": fraction_text(observed),
                    "residual": fraction_text(residual),
                }
            )
        row = {
            "n": n,
            "expected_exact_sum_direct_binomial": fraction_text(expected),
            "observed_exact_sum_kernel_ratio": fraction_text(observed),
            "exact_sum_residual": fraction_text(residual),
            "expected_signed_numerator": str(expected.numerator),
            "observed_signed_numerator": str(observed.numerator),
            "expected_denominator": str(expected.denominator),
            "observed_denominator": str(observed.denominator),
            "expected_sequence_value": str(abs(expected.numerator)),
            "observed_sequence_value": str(abs(observed.numerator)),
            "match": residual == 0,
        }
        values.append(row)
        by_n[n] = {
            "sum": expected,
            "sequence_value": abs(expected.numerator),
            "signed_numerator": expected.numerator,
            "denominator": expected.denominator,
        }
    return values, by_n, {
        "kernel_term_checks": kernel_term_checks,
        "kernel_term_mismatches": kernel_mismatches,
        "formula_mismatches": formula_mismatches,
    }


def parse_bool(text: str) -> bool:
    normalized = text.strip().lower()
    if normalized in {"true", "1", "yes"}:
        return True
    if normalized in {"false", "0", "no"}:
        return False
    raise ValueError(f"Not a Boolean: {text!r}")


def compare_source_observation(
    observation: dict[str, Any], computed: dict[int, dict[str, Any]]
) -> dict[str, Any]:
    result = dict(observation)
    n = int(observation["n"])
    semantic = str(observation["semantic"])
    raw = str(observation["observed_raw"])
    expected_record = computed.get(n)
    if expected_record is None:
        result.update(
            {
                "expected_exact": None,
                "observed_exact": raw,
                "residual_exact": None,
                "match": False,
                "error": "index_not_recomputed",
            }
        )
        return result
    try:
        if semantic == "rational_sum":
            expected = expected_record["sum"]
            observed = Fraction(raw)
            residual = observed - expected
            result.update(
                {
                    "expected_exact": fraction_text(expected),
                    "observed_exact": fraction_text(observed),
                    "residual_exact": fraction_text(residual),
                    "match": residual == 0,
                }
            )
        elif semantic == "signed_numerator":
            expected_int = int(expected_record["signed_numerator"])
            observed_int = int(Fraction(raw))
            result.update(
                {
                    "expected_exact": str(expected_int),
                    "observed_exact": str(observed_int),
                    "residual_exact": str(observed_int - expected_int),
                    "match": observed_int == expected_int,
                }
            )
        elif semantic == "denominator":
            expected_int = int(expected_record["denominator"])
            observed_int = int(Fraction(raw))
            result.update(
                {
                    "expected_exact": str(expected_int),
                    "observed_exact": str(observed_int),
                    "residual_exact": str(observed_int - expected_int),
                    "match": observed_int == expected_int,
                }
            )
        elif semantic == "sequence_value":
            expected_int = int(expected_record["sequence_value"])
            observed_int = int(Fraction(raw))
            result.update(
                {
                    "expected_exact": str(expected_int),
                    "observed_exact": str(observed_int),
                    "residual_exact": str(observed_int - expected_int),
                    "match": observed_int == expected_int,
                }
            )
        elif semantic == "zero_residual":
            observed_fraction = Fraction(raw)
            result.update(
                {
                    "expected_exact": "0",
                    "observed_exact": fraction_text(observed_fraction),
                    "residual_exact": fraction_text(observed_fraction),
                    "match": observed_fraction == 0,
                }
            )
        elif semantic == "residual_denominator":
            observed_int = int(Fraction(raw))
            result.update(
                {
                    "expected_exact": "1",
                    "observed_exact": str(observed_int),
                    "residual_exact": str(observed_int - 1),
                    "match": observed_int == 1,
                }
            )
        elif semantic == "true_boolean":
            observed_bool = parse_bool(raw)
            result.update(
                {
                    "expected_exact": "true",
                    "observed_exact": str(observed_bool).lower(),
                    "residual_exact": None,
                    "match": observed_bool,
                }
            )
        else:
            raise ValueError(f"Unknown observation semantic {semantic!r}")
    except (ValueError, ZeroDivisionError, OverflowError) as exc:
        result.update(
            {
                "expected_exact": None,
                "observed_exact": raw,
                "residual_exact": None,
                "match": False,
                "error": f"{type(exc).__name__}: {exc}",
            }
        )
    return result


def recursively_find_numeric_keys(
    value: Any, wanted: set[str], pointer: str = ""
) -> list[tuple[str, str, int]]:
    found: list[tuple[str, str, int]] = []
    if isinstance(value, dict):
        for key, item in value.items():
            child_pointer = f"{pointer}/{key}"
            if key in wanted and isinstance(item, int) and not isinstance(item, bool):
                found.append((child_pointer, key, item))
            found.extend(recursively_find_numeric_keys(item, wanted, child_pointer))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found.extend(
                recursively_find_numeric_keys(item, wanted, f"{pointer}/{index}")
            )
    return found


def compare_stored_aggregate_claims(
    project_root: Path,
    metadata_by_path: dict[Path, dict[str, Any]],
    expectations: dict[str, int],
) -> list[dict[str, Any]]:
    comparisons: list[dict[str, Any]] = []
    wanted = set(expectations)
    for path, metadata in sorted(
        metadata_by_path.items(), key=lambda item: display_path(item[0], project_root)
    ):
        if path.suffix.lower() != ".json":
            continue
        schema = metadata.get("schema", {})
        payload = metadata.get("payload")
        if schema.get("status") != "inspected" or payload is None:
            continue
        relative = display_path(path, project_root)
        if (
            "revrun_20260724_063748_r02_task_01" not in relative
            and path.name != "results_summary.json"
        ):
            continue
        for pointer, key, observed in recursively_find_numeric_keys(payload, wanted):
            expected = expectations[key]
            comparisons.append(
                {
                    "source_path": relative,
                    "source_sha256": metadata["entry"]["sha256"],
                    "json_pointer": pointer,
                    "metric": key,
                    "expected": expected,
                    "observed": observed,
                    "residual": observed - expected,
                    "match": observed == expected,
                }
            )
    return comparisons


def build_baseline_report(
    project_root: Path, metadata_by_path: dict[Path, dict[str, Any]]
) -> tuple[dict[str, Any], dict[str, Any]]:
    paper_observations = extract_paper_value_observations(project_root)
    formal_observations, formal_sources = extract_formal_test_observations(
        project_root, metadata_by_path
    )
    snapshots = extract_embedded_published_snapshots(project_root, metadata_by_path)
    snapshot_observations: list[dict[str, Any]] = []
    for snapshot in snapshots:
        for n, value in snapshot["values"].items():
            snapshot_observations.append(
                {
                    "source_class": "embedded_published_snapshot",
                    "source_path": snapshot["source_path"],
                    "source_sha256": snapshot["source_sha256"],
                    "locator": snapshot["assignment"],
                    "field": "published_sequence_value",
                    "n": n,
                    "semantic": "sequence_value",
                    "observed_raw": str(value),
                }
            )
    csv_observations, baseline_tables = extract_csv_baseline_observations(
        project_root, metadata_by_path
    )
    all_observations = [
        *paper_observations,
        *formal_observations,
        *snapshot_observations,
        *csv_observations,
    ]
    indices, range_info = determine_reproduction_indices(all_observations)
    values, computed, computation = recompute_baseline(indices)
    comparisons = [
        compare_source_observation(observation, computed)
        for observation in all_observations
    ]
    comparison_mismatches = [
        comparison for comparison in comparisons if not comparison["match"]
    ]

    largest_snapshot = max(
        snapshots,
        key=lambda item: (len(item["values"]), max(item["values"], default=-1)),
        default=None,
    )
    published_indices = (
        sorted(largest_snapshot["values"]) if largest_snapshot is not None else []
    )
    published_comparisons = [
        comparison
        for comparison in comparisons
        if comparison["source_class"] == "embedded_published_snapshot"
        and (
            largest_snapshot is None
            or comparison["source_path"] == largest_snapshot["source_path"]
        )
    ]
    unique_formal_indices = sorted(
        {int(observation["n"]) for observation in formal_observations}
    )
    expected_counts = {
        "checks_recorded": len(indices),
        "formula_checks_expected": len(indices),
        "formula_zero_residual_count": len(indices),
        "extended_rows_expected": len(indices),
        "extended_rows_recorded": len(indices),
        "kernel_terms_checked": computation["kernel_term_checks"],
        "published_values_expected": len(published_indices),
        "published_values_reproduced": len(published_indices),
        "published_value_residuals": len(published_indices),
        "local_lean_values_expected": len(unique_formal_indices),
        "local_lean_values_reproduced": len(unique_formal_indices),
        "direct_sum_minus_manuscript_formula": len(indices),
        "direct_value_minus_claimed_value": len(indices),
    }
    aggregate_comparisons = compare_stored_aggregate_claims(
        project_root, metadata_by_path, expected_counts
    )
    aggregate_mismatches = [
        comparison
        for comparison in aggregate_comparisons
        if not comparison["match"]
    ]

    by_class = Counter(comparison["source_class"] for comparison in comparisons)
    matches_by_class = Counter(
        comparison["source_class"]
        for comparison in comparisons
        if comparison["match"]
    )
    paper_indices = sorted({int(item["n"]) for item in paper_observations})
    stored_indices = sorted(
        {
            int(item["n"])
            for item in csv_observations
            if item["source_class"] == "stored_csv_value"
        }
    )
    success_criteria = {
        "all_direct_and_ratio_exact_sums_match": (
            not computation["formula_mismatches"]
        ),
        "all_kernel_ratio_terms_match_math_comb": (
            not computation["kernel_term_mismatches"]
        ),
        "all_current_manuscript_explicit_values_match": all(
            comparison["match"]
            for comparison in comparisons
            if comparison["source_class"] == "current_manuscript_explicit_value"
        ),
        "all_formalconjectures_test_values_match": all(
            comparison["match"]
            for comparison in comparisons
            if comparison["source_class"] == "formalconjectures_concrete_test"
        ),
        "full_embedded_published_snapshot_matches": (
            bool(published_comparisons)
            and len(published_comparisons) == len(published_indices)
            and all(comparison["match"] for comparison in published_comparisons)
        ),
        "all_stored_csv_target_fields_match": all(
            comparison["match"]
            for comparison in comparisons
            if comparison["source_class"] == "stored_csv_value"
        ),
        "all_stored_aggregate_claims_match": not aggregate_mismatches,
        "exact_rational_arithmetic_only": True,
    }
    success = all(success_criteria.values())
    report = {
        "schema_version": "a357513.task01.baseline_reproduction.v1",
        "generated_at_utc": utc_now(),
        "status": "success" if success else "mismatch",
        "target": {
            "sequence": "OEIS A357513",
            "m": TARGET_M,
            "weight_exponent": TARGET_EXPONENT,
            "support": "1 <= k <= n",
            "kernel": "comb(n,k)^2 * comb(n+k,k)^2",
            "rational_sum": "sum(K(n,k)/k^3, k=1..n)",
            "reported_value": "absolute numerator of the reduced rational sum",
        },
        "exact_arithmetic": {
            "implementation": "fractions.Fraction and arbitrary-precision integers",
            "floating_point_used_for_value_comparisons": False,
            "independent_evaluators": [
                "direct math.comb kernel",
                "exact adjacent-term kernel ratio",
            ],
        },
        "ranges": {
            "current_manuscript_explicit_value_indices": paper_indices,
            "formalconjectures_test_indices": unique_formal_indices,
            "embedded_published_snapshot_indices": published_indices,
            "stored_output_indices": stored_indices,
            "recomputed": range_info,
            "note": (
                "The current manuscript contains explicit values at n=0 and n=1 "
                "but no numerical table. The locally recorded published snapshot "
                "covers n=0..14, and the stored exact baseline table covers n=0..60."
            ),
        },
        "source_discovery": {
            "paper_observation_count": len(paper_observations),
            "formal_sources": formal_sources,
            "embedded_published_snapshots": snapshots,
            "stored_baseline_tables": baseline_tables,
        },
        "counts": {
            "checked_n_values": len(indices),
            "kernel_terms_checked": computation["kernel_term_checks"],
            "source_field_comparisons": len(comparisons),
            "source_field_matches": sum(
                bool(comparison["match"]) for comparison in comparisons
            ),
            "source_field_mismatches": len(comparison_mismatches),
            "stored_aggregate_comparisons": len(aggregate_comparisons),
            "stored_aggregate_mismatches": len(aggregate_mismatches),
            "comparisons_by_source_class": dict(sorted(by_class.items())),
            "matches_by_source_class": dict(sorted(matches_by_class.items())),
        },
        "success_criteria": success_criteria,
        "computed_values": values,
        "source_field_comparisons": comparisons,
        "stored_aggregate_comparisons": aggregate_comparisons,
        "mismatches": {
            "independent_formula": computation["formula_mismatches"],
            "kernel_terms": computation["kernel_term_mismatches"],
            "source_fields": comparison_mismatches,
            "stored_aggregates": aggregate_mismatches,
        },
        "limitations": [
            "Finite exact agreement reproduces recorded values; it is not a formal proof of the supercongruence.",
            "The 15-value published snapshot is local provenance embedded in an earlier evaluator; this run performs no network retrieval.",
        ],
    }
    summary = {
        "success": success,
        "checked_n_values": len(indices),
        "source_field_comparisons": len(comparisons),
        "source_field_mismatches": len(comparison_mismatches),
        "aggregate_mismatches": len(aggregate_mismatches),
        "published_values_checked": len(published_indices),
        "published_values_matched": sum(
            bool(comparison["match"]) for comparison in published_comparisons
        ),
        "authoritative_mismatches": [
            comparison
            for comparison in comparison_mismatches
            if comparison["source_class"]
            in {
                "current_manuscript_explicit_value",
                "formalconjectures_concrete_test",
                "embedded_published_snapshot",
            }
        ],
    }
    return report, summary


def resolve_local_import_closure(
    target_path: Path, source_root: Path, project_root: Path
) -> dict[str, Any]:
    queue: deque[Path] = deque([target_path.resolve()])
    visited: set[Path] = set()
    files: list[dict[str, Any]] = []
    external_imports: set[str] = set()
    unresolved_local_imports: set[str] = set()
    while queue:
        path = queue.popleft()
        if path in visited:
            continue
        visited.add(path)
        parsed = parse_lean_source(path)
        files.append(
            {
                "path": display_path(path, project_root),
                **file_fingerprint(path),
                "imports": parsed["imports"],
                "placeholder_counts": parsed["file_placeholder_counts"],
                "unsafe_declaration_count": parsed["unsafe_declaration_count"],
                "custom_axiom_declaration_count": parsed[
                    "custom_axiom_declaration_count"
                ],
            }
        )
        for module in parsed["imports"]:
            clean_module = module.replace("«", "").replace("»", "")
            candidate = source_root / (clean_module.replace(".", "/") + ".lean")
            if candidate.is_file():
                queue.append(candidate.resolve())
            elif clean_module.startswith(("Mathlib", "Batteries", "Qq", "Aesop")):
                external_imports.add(module)
            else:
                unresolved_local_imports.add(module)
    return {
        "files": sorted(files, key=lambda item: item["path"]),
        "file_count": len(files),
        "external_package_imports": sorted(external_imports),
        "unresolved_local_imports": sorted(unresolved_local_imports),
    }


def dependency_closure(
    full_name: str, declarations_by_name: dict[str, dict[str, Any]]
) -> list[str]:
    seen: set[str] = set()
    queue: deque[str] = deque([full_name])
    while queue:
        name = queue.popleft()
        if name in seen or name not in declarations_by_name:
            continue
        seen.add(name)
        queue.extend(declarations_by_name[name]["direct_dependencies"])
    return sorted(seen)


def extract_manuscript_named_declarations(
    project_root: Path, declarations: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    manuscript_texts: list[tuple[Path, str, str]] = []
    for path in current_manuscript_files(project_root):
        raw = path.read_text(encoding="utf-8")
        manuscript_texts.append((path, raw, raw.replace("\\_", "_")))
    mapped: list[dict[str, Any]] = []
    for declaration in declarations:
        base = declaration["base_name"]
        full = declaration["full_name"]
        mentions: list[dict[str, Any]] = []
        for path, raw, unescaped in manuscript_texts:
            patterns = [
                re.compile(
                    rf"(?<![A-Za-z0-9_']){re.escape(full)}(?![A-Za-z0-9_'])"
                )
            ]
            if len(base) >= 4:
                patterns.append(
                    re.compile(
                        rf"(?<![A-Za-z0-9_']){re.escape(base)}(?![A-Za-z0-9_'])"
                    )
                )
            elif base == "u":
                patterns.extend(
                    [
                        re.compile(r"OeisA357513\.u"),
                        re.compile(r"\\texttt\{u\}"),
                        re.compile(r"noncomputable\s+def\s+u"),
                    ]
                )
            offsets: set[int] = set()
            for pattern in patterns:
                for match in pattern.finditer(unescaped):
                    offsets.add(match.start())
            for offset in sorted(offsets):
                mentions.append(
                    {
                        "path": display_path(path, project_root),
                        "line": raw.count("\n", 0, offset) + 1,
                    }
                )
        if mentions:
            mapped.append(
                {
                    "manuscript_reference": base,
                    "full_name": full,
                    "source_line": declaration["line"],
                    "kind": declaration["kind"],
                    "mentions": mentions,
                }
            )

    mapped_names = {item["full_name"] for item in mapped}
    unresolved: list[dict[str, Any]] = []
    external_references: list[dict[str, Any]] = []
    texttt_pattern = re.compile(r"\\texttt\{([^{}]+)\}")
    for path, raw, _ in manuscript_texts:
        for match in texttt_pattern.finditer(raw):
            value = match.group(1).replace("\\_", "_")
            identifiers = re.findall(
                r"[A-Za-z_][A-Za-z0-9_']*(?:\.[A-Za-z_][A-Za-z0-9_']*)*",
                value,
            )
            for identifier in identifiers:
                matching = [
                    declaration["full_name"]
                    for declaration in declarations
                    if identifier
                    in {
                        declaration["base_name"],
                        declaration["full_name"],
                    }
                ]
                if matching:
                    continue
                record = {
                    "reference": identifier,
                    "path": display_path(path, project_root),
                    "line": raw.count("\n", 0, match.start()) + 1,
                }
                if identifier.startswith(
                    (
                        "zmod_",
                        "general_supercongruence",
                        "OeisA357513NextRound",
                        "OeisA357513.u",
                    )
                ):
                    unresolved.append(record)
                elif "." in identifier or identifier in {
                    "Finset",
                    "Rat",
                    "Int",
                    "Nat",
                    "ZMod",
                }:
                    external_references.append(record)
    unresolved_unique = {
        (item["reference"], item["path"], item["line"]): item for item in unresolved
    }
    external_unique = {
        (item["reference"], item["path"], item["line"]): item
        for item in external_references
    }
    return (
        sorted(mapped, key=lambda item: item["full_name"]),
        sorted(
            unresolved_unique.values(),
            key=lambda item: (item["reference"], item["path"], item["line"]),
        ),
        sorted(
            external_unique.values(),
            key=lambda item: (item["reference"], item["path"], item["line"]),
        ),
    )


def find_lake_and_environment(runtime_project: Path) -> tuple[Path | None, dict[str, str], dict[str, Any]]:
    candidate_text = shutil.which("lake")
    if candidate_text is None:
        return None, dict(os.environ), {
            "available": False,
            "reason": "lake_not_found_on_path",
        }
    candidate = Path(candidate_text).resolve()
    environment = dict(os.environ)
    original_candidate = Path(candidate_text)
    if original_candidate.parent.name == "bin" and original_candidate.parent.parent.name == ".elan":
        environment["ELAN_HOME"] = str(original_candidate.parent.parent)
    try:
        probe = subprocess.run(
            [str(original_candidate), "--version"],
            cwd=runtime_project,
            env=environment,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, environment, {
            "available": False,
            "path": str(original_candidate),
            "reason": f"{type(exc).__name__}: {exc}",
        }
    if probe.returncode != 0:
        return None, environment, {
            "available": False,
            "path": str(original_candidate),
            "reason": (probe.stderr or probe.stdout).strip(),
        }
    return original_candidate, environment, {
        "available": True,
        "path": str(original_candidate),
        "resolved_path": str(candidate),
        "version": (probe.stdout or probe.stderr).strip(),
        "elan_home_inferred_from_shim": environment.get("ELAN_HOME"),
    }


def find_runtime_lean_project(
    project_root: Path, target_hash: str
) -> tuple[Path | None, list[dict[str, Any]], dict[str, Any] | None]:
    candidates: list[Path] = []
    build_report_path = project_root / "result_bundle" / "lean_build_report.json"
    build_schema, build_payload = inspect_json_schema(build_report_path)
    if (
        build_schema.get("status") == "inspected"
        and isinstance(build_payload, dict)
        and "target_file" in build_schema.get("top_level_keys", [])
        and isinstance(build_payload.get("target_file"), str)
    ):
        reported_target = Path(build_payload["target_file"])
        if reported_target.is_file():
            for parent in reported_target.parents:
                if (parent / "lakefile.lean").is_file():
                    candidates.append(parent.resolve())
                    break
    support_roots = sorted(
        path.parent
        for path in project_root.rglob("lakefile.lean")
        if "github_support_materials" in path.parts
    )
    candidates.extend(path.resolve() for path in support_roots)
    candidate_reports: list[dict[str, Any]] = []
    selected: Path | None = None
    for candidate in dict.fromkeys(candidates):
        target = (
            candidate
            / "AmraLibrary"
            / "OpenProblemBatches"
            / "TrueOpenNextRound20260606"
            / "04_general_supercongruence_zmod_cast.lean"
        )
        report: dict[str, Any] = {
            "project": str(candidate),
            "lakefile_exists": (candidate / "lakefile.lean").is_file(),
            "target_exists": target.is_file(),
            "package_cache_available": (candidate / ".lake" / "packages").is_dir(),
        }
        if target.is_file():
            report["target_sha256"] = file_fingerprint(target)["sha256"]
            report["target_hash_matches_assessed_source"] = (
                report["target_sha256"] == target_hash
            )
        else:
            report["target_hash_matches_assessed_source"] = False
        candidate_reports.append(report)
        if (
            selected is None
            and report["lakefile_exists"]
            and report["target_hash_matches_assessed_source"]
            and report["package_cache_available"]
        ):
            selected = candidate
    build_record = (
        {
            "path": display_path(build_report_path, project_root),
            "schema": build_schema,
            "payload": build_payload,
        }
        if build_report_path.is_file()
        else None
    )
    return selected, candidate_reports, build_record


def parse_axiom_segment(segment: str) -> tuple[list[str] | None, str | None]:
    if re.search(r"does not depend on any axioms", segment):
        return [], None
    match = re.search(r"depends on axioms:\s*\[(.*?)\]", segment, flags=re.DOTALL)
    if not match:
        return None, "axiom_report_not_recognized"
    axioms = [
        item.strip().strip("'\"")
        for item in match.group(1).split(",")
        if item.strip()
    ]
    return sorted(dict.fromkeys(axioms)), None


def run_dynamic_lean_audit(
    output_root: Path,
    canonical_source: Path,
    named_full_names: list[str],
    runtime_project: Path | None,
) -> dict[str, Any]:
    if runtime_project is None:
        return {
            "attempted": False,
            "complete": False,
            "reason": "no_matching_local_lake_project_with_package_cache",
            "declaration_reports": {},
        }
    lake_path, environment, lake_info = find_lake_and_environment(runtime_project)
    if lake_path is None:
        return {
            "attempted": False,
            "complete": False,
            "reason": lake_info.get("reason", "lake_unavailable"),
            "lake": lake_info,
            "declaration_reports": {},
        }
    source_text = canonical_source.read_text(encoding="utf-8")
    probe_lines = [
        "",
        "-- Temporary audit commands appended by task_01_reproduce_and_audit.py.",
    ]
    for full_name in named_full_names:
        probe_lines.extend(
            [
                f'#eval IO.println "ARA_AUDIT_BEGIN::{full_name}"',
                f"#print axioms {full_name}",
                f'#eval IO.println "ARA_AUDIT_END::{full_name}"',
            ]
        )
    probe_text = source_text + "\n" + "\n".join(probe_lines) + "\n"
    started = perf_counter()
    command: list[str] = []
    try:
        with tempfile.TemporaryDirectory(
            prefix=".lean_audit_", dir=output_root
        ) as temporary_directory:
            probe_path = Path(temporary_directory) / "A357513Audit.lean"
            probe_path.write_text(probe_text, encoding="utf-8")
            command = [str(lake_path), "env", "lean", str(probe_path)]
            environment["LEAN_NUM_THREADS"] = "1"
            environment["OMP_NUM_THREADS"] = "1"
            completed = subprocess.run(
                command,
                cwd=runtime_project,
                env=environment,
                capture_output=True,
                text=True,
                timeout=600,
                check=False,
            )
    except subprocess.TimeoutExpired as exc:
        return {
            "attempted": True,
            "complete": False,
            "reason": "lean_audit_timeout_after_600_seconds",
            "command_argv": command,
            "runtime_project": str(runtime_project),
            "lake": lake_info,
            "duration_seconds": round(perf_counter() - started, 6),
            "stdout": (exc.stdout or "")[-20000:] if isinstance(exc.stdout, str) else "",
            "stderr": (exc.stderr or "")[-20000:] if isinstance(exc.stderr, str) else "",
            "declaration_reports": {},
        }
    except OSError as exc:
        return {
            "attempted": True,
            "complete": False,
            "reason": f"{type(exc).__name__}: {exc}",
            "command_argv": command,
            "runtime_project": str(runtime_project),
            "lake": lake_info,
            "duration_seconds": round(perf_counter() - started, 6),
            "declaration_reports": {},
        }
    combined = completed.stdout + "\n" + completed.stderr
    declaration_reports: dict[str, Any] = {}
    for full_name in named_full_names:
        begin_marker = f"ARA_AUDIT_BEGIN::{full_name}"
        end_marker = f"ARA_AUDIT_END::{full_name}"
        begin = combined.find(begin_marker)
        end = combined.find(end_marker, begin + len(begin_marker)) if begin >= 0 else -1
        if begin < 0 or end < 0:
            declaration_reports[full_name] = {
                "status": "missing",
                "reported_axioms": None,
                "parse_error": "audit_markers_missing",
            }
            continue
        segment = combined[begin + len(begin_marker) : end]
        axioms, parse_error = parse_axiom_segment(segment)
        if axioms is None:
            declaration_reports[full_name] = {
                "status": "unparsed",
                "reported_axioms": None,
                "parse_error": parse_error,
                "raw_segment": segment.strip()[-4000:],
            }
            continue
        standard = sorted(axiom for axiom in axioms if axiom in STANDARD_LEAN_AXIOMS)
        custom = sorted(axiom for axiom in axioms if axiom not in STANDARD_LEAN_AXIOMS)
        declaration_reports[full_name] = {
            "status": "reported",
            "reported_axioms": axioms,
            "reported_axiom_count": len(axioms),
            "standard_axioms": standard,
            "standard_axiom_count": len(standard),
            "custom_or_unrecognized_axioms": custom,
            "custom_or_unrecognized_axiom_count": len(custom),
            "sorry_axiom_present": "sorryAx" in axioms,
        }
    complete = (
        completed.returncode == 0
        and len(declaration_reports) == len(named_full_names)
        and all(
            report.get("status") == "reported"
            for report in declaration_reports.values()
        )
    )
    return {
        "attempted": True,
        "complete": complete,
        "reason": None if complete else "compilation_or_axiom_report_incomplete",
        "returncode": completed.returncode,
        "command_argv": command,
        "runtime_project": str(runtime_project),
        "lake": lake_info,
        "duration_seconds": round(perf_counter() - started, 6),
        "assessed_source_sha256": file_fingerprint(canonical_source)["sha256"],
        "temporary_probe_sha256": sha256_bytes(probe_text.encode("utf-8")),
        "temporary_probe_removed": True,
        "stdout": completed.stdout[-20000:],
        "stderr": completed.stderr[-20000:],
        "declaration_reports": declaration_reports,
    }


def build_lean_audit(
    project_root: Path, output_root: Path
) -> tuple[dict[str, Any], str, str, dict[str, Any]]:
    canonical_source = (
        project_root
        / "result_bundle"
        / "artifacts"
        / "04_general_supercongruence_zmod_cast.lean"
    )
    raw_formal_source = (
        project_root
        / "result_bundle"
        / "artifacts"
        / "FormalConjectures_OEIS_357513.lean"
    )
    if not canonical_source.is_file():
        raise FileNotFoundError(f"Missing assessed Lean target {canonical_source}")
    target_fingerprint = file_fingerprint(canonical_source)
    parsed = parse_lean_source(canonical_source)
    declarations = parsed["declarations"]
    declarations_by_name = {
        declaration["full_name"]: declaration for declaration in declarations
    }
    mapped, unresolved, external_references = extract_manuscript_named_declarations(
        project_root, declarations
    )
    source_root = canonical_source.parent
    local_import_closure = resolve_local_import_closure(
        canonical_source, source_root, project_root
    )
    runtime_project, runtime_candidates, build_record = find_runtime_lean_project(
        project_root, target_fingerprint["sha256"]
    )
    dynamic = run_dynamic_lean_audit(
        output_root,
        canonical_source,
        [item["full_name"] for item in mapped],
        runtime_project,
    )

    declaration_reports: list[dict[str, Any]] = []
    union_closure_names: set[str] = set()
    for item in mapped:
        full_name = item["full_name"]
        closure_names = dependency_closure(full_name, declarations_by_name)
        union_closure_names.update(closure_names)
        closure_items = [
            declarations_by_name[name]
            for name in closure_names
            if name in declarations_by_name
        ]
        placeholder_counts = {
            token: sum(
                declaration["placeholder_counts"][token]
                for declaration in closure_items
            )
            for token in PLACEHOLDER_TOKENS
        }
        custom_axiom_declarations = [
            declaration["full_name"]
            for declaration in closure_items
            if declaration["custom_axiom_declaration"]
        ]
        unsafe_declarations = [
            declaration["full_name"]
            for declaration in closure_items
            if declaration["unsafe_declaration"]
        ]
        dynamic_report = dynamic.get("declaration_reports", {}).get(full_name)
        static_placeholder_total = sum(placeholder_counts.values())
        no_sorry_status = (
            "pass"
            if static_placeholder_total == 0
            and (
                dynamic_report is None
                or not dynamic_report.get("sorry_axiom_present", False)
            )
            else "fail"
        )
        if dynamic_report and dynamic_report.get("status") == "reported":
            axiom_status = (
                "pass_standard_axioms_only"
                if not dynamic_report.get("custom_or_unrecognized_axioms")
                else "fail_custom_or_unrecognized_axioms"
            )
        else:
            axiom_status = "unaudited_dynamic_report_unavailable"
        dynamic_reported_axiom_count = (
            dynamic_report.get("reported_axiom_count")
            if isinstance(dynamic_report, dict)
            and dynamic_report.get("status") == "reported"
            else None
        )
        dynamic_custom_axiom_count = (
            dynamic_report.get("custom_or_unrecognized_axiom_count")
            if isinstance(dynamic_report, dict)
            and dynamic_report.get("status") == "reported"
            else None
        )
        declaration_reports.append(
            {
                **item,
                "direct_dependencies": declarations_by_name[full_name][
                    "direct_dependencies"
                ],
                "local_dependency_closure": closure_names,
                "local_dependency_closure_count": len(closure_names),
                "placeholder_counts_in_local_closure": placeholder_counts,
                "placeholder_total_in_local_closure": static_placeholder_total,
                "custom_axiom_declarations_in_local_closure": custom_axiom_declarations,
                "custom_axiom_declaration_count_in_local_closure": len(
                    custom_axiom_declarations
                ),
                "unsafe_declarations_in_local_closure": unsafe_declarations,
                "unsafe_declaration_count_in_local_closure": len(
                    unsafe_declarations
                ),
                "no_sorry_status": no_sorry_status,
                "axiom_status": axiom_status,
                "dynamic_reported_axiom_count": dynamic_reported_axiom_count,
                "dynamic_custom_or_unrecognized_axiom_count": (
                    dynamic_custom_axiom_count
                ),
                "dynamic_axiom_report": dynamic_report,
            }
        )

    union_closure_items = [
        declarations_by_name[name]
        for name in sorted(union_closure_names)
        if name in declarations_by_name
    ]
    union_placeholder_counts = {
        token: sum(
            declaration["placeholder_counts"][token]
            for declaration in union_closure_items
        )
        for token in PLACEHOLDER_TOKENS
    }
    union_custom_axiom_declarations = sorted(
        declaration["full_name"]
        for declaration in union_closure_items
        if declaration["custom_axiom_declaration"]
    )
    union_unsafe_declarations = sorted(
        declaration["full_name"]
        for declaration in union_closure_items
        if declaration["unsafe_declaration"]
    )
    dynamic_custom_axioms = sorted(
        {
            axiom
            for report in dynamic.get("declaration_reports", {}).values()
            if isinstance(report, dict)
            for axiom in report.get("custom_or_unrecognized_axioms", []) or []
        }
    )
    dynamic_standard_axioms = sorted(
        {
            axiom
            for report in dynamic.get("declaration_reports", {}).values()
            if isinstance(report, dict)
            for axiom in report.get("standard_axioms", []) or []
        }
    )
    raw_scan = parse_lean_source(raw_formal_source)
    build_claim_counts: dict[str, int] | None = None
    if build_record and isinstance(build_record.get("payload"), dict):
        payload = build_record["payload"]
        keys = build_record["schema"].get("top_level_keys", [])
        if (
            "forbidden_placeholder_counts" in keys
            and isinstance(payload.get("forbidden_placeholder_counts"), dict)
        ):
            build_claim_counts = {
                str(key): int(value)
                for key, value in payload["forbidden_placeholder_counts"].items()
                if isinstance(value, int) and not isinstance(value, bool)
            }
    static_total = sum(union_placeholder_counts.values())
    audited = (
        bool(mapped)
        and not unresolved
        and dynamic.get("complete") is True
        and static_total == 0
        and not union_custom_axiom_declarations
        and not union_unsafe_declarations
        and not dynamic_custom_axioms
        and all(
            report["no_sorry_status"] == "pass"
            and report["axiom_status"] == "pass_standard_axioms_only"
            for report in declaration_reports
        )
    )
    if audited:
        positioning = (
            "Audited supplementary wording\n\n"
            f"The checksummed Lean source (SHA256 {target_fingerprint['sha256']}) "
            "was recompiled locally with temporary #print axioms commands for every "
            "manuscript-named declaration. A comment- and string-stripped scan of "
            "their local declaration dependency closures found no sorry, admit, "
            "sorryAx, unsafe declaration, or custom axiom declaration. The dynamic "
            f"reports contained only the standard Lean axioms "
            f"{', '.join(dynamic_standard_axioms) if dynamic_standard_axioms else 'none'}. "
            "This audit applies only to the checksummed inequality-based Lean "
            "artifact and its named interfaces. It does not formalize the paper's "
            "exact exceptional-prime classification, and finite numerical "
            "reproduction is not a formal proof."
        )
        outcome = "audited_within_stated_scope"
    else:
        positioning = (
            "Mandatory unaudited-compilation wording\n\n"
            f"The supplementary Lean artifact is presented only as an unaudited "
            f"compilation record for source SHA256 {target_fingerprint['sha256']}. "
            "The available run did not complete a declaration-level no-sorry and "
            "axiom-dependency audit for every manuscript-named declaration. "
            "Accordingly, the artifact must not be described as assumption-audited "
            "machine verification. At most, the existing checksummed build record "
            "may be reported. The Lean source covers the inequality-based eventual "
            "corollary, not the paper's complete exceptional-prime classification."
        )
        outcome = "unaudited_compilation_record"

    counts = {
        "manuscript_named_declarations": len(mapped),
        "declarations_with_static_closure_scan": len(declaration_reports),
        "declarations_with_dynamic_axiom_report": sum(
            report.get("dynamic_axiom_report", {}).get("status") == "reported"
            if isinstance(report.get("dynamic_axiom_report"), dict)
            else False
            for report in declaration_reports
        ),
        "unresolved_manuscript_declarations": len(unresolved),
        "unique_local_declarations_in_union_closure": len(union_closure_names),
        "placeholder_tokens_in_union_closure": static_total,
        "sorry_tokens_in_union_closure": union_placeholder_counts["sorry"],
        "admit_tokens_in_union_closure": union_placeholder_counts["admit"],
        "sorry_axiom_tokens_in_union_closure": union_placeholder_counts["sorryAx"],
        "custom_axiom_declarations_in_union_closure": len(
            union_custom_axiom_declarations
        ),
        "dynamic_custom_or_unrecognized_axioms": len(dynamic_custom_axioms),
        "unsafe_declarations_in_union_closure": len(union_unsafe_declarations),
        "raw_formalconjectures_placeholder_tokens_outside_target_closure": sum(
            raw_scan["file_placeholder_counts"].values()
        ),
    }
    report = {
        "schema_version": "a357513.task01.lean_audit.v1",
        "generated_at_utc": utc_now(),
        "outcome": outcome,
        "artifact_is_assumption_audited_within_stated_scope": audited,
        "assessed_source": {
            "path": display_path(canonical_source, project_root),
            **target_fingerprint,
            "declaration_count": parsed["declaration_count"],
            "imports": parsed["imports"],
            "file_placeholder_counts": parsed["file_placeholder_counts"],
            "file_unsafe_declaration_count": parsed[
                "unsafe_declaration_count"
            ],
            "file_custom_axiom_declaration_count": parsed[
                "custom_axiom_declaration_count"
            ],
        },
        "manuscript_reference_resolution": {
            "current_manuscript_files": [
                display_path(path, project_root)
                for path in current_manuscript_files(project_root)
            ],
            "mapped_declarations": mapped,
            "unresolved_intended_local_declarations": unresolved,
            "recognized_external_or_library_references": external_references,
        },
        "source_import_closure": local_import_closure,
        "declarations": declaration_reports,
        "union_local_declaration_closure": {
            "declarations": sorted(union_closure_names),
            "placeholder_counts": union_placeholder_counts,
            "custom_axiom_declarations": union_custom_axiom_declarations,
            "unsafe_declarations": union_unsafe_declarations,
        },
        "dynamic_audit": dynamic,
        "axiom_summary": {
            "standard_axioms_allowlist": sorted(STANDARD_LEAN_AXIOMS),
            "standard_axioms_observed": dynamic_standard_axioms,
            "custom_or_unrecognized_axioms_observed": dynamic_custom_axioms,
        },
        "runtime_project_resolution": {
            "selected_project": str(runtime_project) if runtime_project else None,
            "candidates": runtime_candidates,
        },
        "recorded_build_claim": {
            "report": build_record,
            "reported_forbidden_placeholder_counts": build_claim_counts,
        },
        "separate_raw_formalconjectures_source": {
            "path": display_path(raw_formal_source, project_root),
            **file_fingerprint(raw_formal_source),
            "placeholder_counts": raw_scan["file_placeholder_counts"],
            "outside_assessed_target_import_closure": True,
            "note": (
                "The raw source contains open theorem placeholders, but the assessed "
                "target defines its own OeisA357513.u and does not import this file."
            ),
        },
        "counts": counts,
        "positioning_text": positioning,
        "scope_limitations": [
            "Static dependency closure means declarations and local source imports in the assessed package; external Mathlib dependencies are covered by dynamic #print axioms reports when available.",
            "The audit does not claim that the exact exceptional-prime classification is formalized.",
            "Successful finite exact recomputation is independent empirical reproduction, not a Lean proof.",
        ],
    }
    text_lines = [
        "LEAN ARTIFACT AUDIT FOR OEIS A357513",
        "",
        f"Outcome: {outcome}",
        f"Assessed source: {display_path(canonical_source, project_root)}",
        f"SHA256: {target_fingerprint['sha256']}",
        "",
        "Counts",
        f"- Manuscript-named declarations: {counts['manuscript_named_declarations']}",
        f"- Unresolved manuscript declarations: {counts['unresolved_manuscript_declarations']}",
        f"- Unique local declarations in union closure: {counts['unique_local_declarations_in_union_closure']}",
        f"- Placeholder tokens in union closure: {counts['placeholder_tokens_in_union_closure']}",
        f"- Custom axiom declarations in union closure: {counts['custom_axiom_declarations_in_union_closure']}",
        f"- Dynamic custom or unrecognized axioms: {counts['dynamic_custom_or_unrecognized_axioms']}",
        f"- Unsafe declarations in union closure: {counts['unsafe_declarations_in_union_closure']}",
        f"- Dynamic axiom reports: {counts['declarations_with_dynamic_axiom_report']}/{counts['manuscript_named_declarations']}",
        "",
        "Declaration-level results",
    ]
    for declaration in declaration_reports:
        dynamic_report = declaration.get("dynamic_axiom_report")
        if isinstance(dynamic_report, dict) and dynamic_report.get("status") == "reported":
            axioms = dynamic_report.get("reported_axioms") or []
            axiom_text = ", ".join(axioms) if axioms else "none"
        else:
            axiom_text = "unavailable"
        text_lines.append(
            f"- {declaration['full_name']} (line {declaration['source_line']}): "
            f"closure={declaration['local_dependency_closure_count']}, "
            f"placeholders={declaration['placeholder_total_in_local_closure']}, "
            f"custom_axiom_declarations="
            f"{declaration['custom_axiom_declaration_count_in_local_closure']}, "
            f"unsafe={declaration['unsafe_declaration_count_in_local_closure']}, "
            f"no-sorry={declaration['no_sorry_status']}, "
            f"axioms={axiom_text}, axiom-status={declaration['axiom_status']}."
        )
    text_lines.extend(
        [
            "",
            "Dependency and source notes",
            f"- Local source import closure: {local_import_closure['file_count']} file(s).",
            f"- External package imports: {', '.join(local_import_closure['external_package_imports']) or 'none'}.",
            f"- Raw FormalConjectures placeholders outside target closure: "
            f"{counts['raw_formalconjectures_placeholder_tokens_outside_target_closure']}.",
            "",
            "Required artifact positioning",
            positioning,
            "",
        ]
    )
    summary = {
        "audited": audited,
        "outcome": outcome,
        "counts": counts,
        "dynamic_complete": dynamic.get("complete") is True,
        "build_report_claimed_zero_placeholders": (
            build_claim_counts is not None
            and all(value == 0 for value in build_claim_counts.values())
        ),
        "audit_contradiction": (
            build_claim_counts is not None
            and all(value == 0 for value in build_claim_counts.values())
            and (
                static_total > 0
                or bool(union_custom_axiom_declarations)
                or bool(dynamic_custom_axioms)
            )
        ),
    }
    return report, "\n".join(text_lines), positioning + "\n", summary


def maybe_build_research_seed(
    baseline_summary: dict[str, Any], lean_summary: dict[str, Any]
) -> dict[str, Any] | None:
    authoritative = baseline_summary.get("authoritative_mismatches", [])
    if authoritative:
        first = authoritative[0]
        return {
            "title": "Exact recomputation contradicts a recorded A357513 value",
            "summary": (
                "At least one manuscript, FormalConjectures test, or locally "
                "recorded published-snapshot value differs from an independent "
                "exact-rational recomputation."
            ),
            "seed_type": "contradiction",
            "trigger": first,
            "follow_up_questions": [
                "Is the disagreement a source-version or indexing-convention mismatch?",
                "Does the discrepancy persist under an independently implemented kernel evaluator?",
                "Which downstream theorem or table claims rely on the conflicting value?",
            ],
            "tags": ["A357513", "exact-arithmetic", "reproducibility"],
            "confidence": "high_for_the_recorded_local_inputs",
            "evidence_paths": [
                "artifacts/task_01/baseline_reproduction.json",
                "artifacts/task_01/artifact_manifest.json",
            ],
        }
    if lean_summary.get("audit_contradiction"):
        return {
            "title": "Lean dependency audit contradicts the recorded zero-placeholder claim",
            "summary": (
                "The checksummed target's static or dynamic dependency audit found "
                "a placeholder or custom assumption despite a stored build report "
                "claiming zero forbidden placeholders."
            ),
            "seed_type": "broken_assumption",
            "trigger": lean_summary,
            "follow_up_questions": [
                "Did the build report scan only the target file rather than declaration dependencies?",
                "Does the contradiction reproduce in a clean checkout at the recorded commit?",
                "Which manuscript claims require immediate demotion?",
            ],
            "tags": ["Lean", "axiom-audit", "artifact-integrity", "A357513"],
            "confidence": "high_for_the_checksummed_local_source",
            "evidence_paths": [
                "artifacts/task_01/lean_audit.json",
                "artifacts/task_01/lean_audit.txt",
            ],
        }
    return None


def main() -> int:
    started = perf_counter()
    started_at = utc_now()
    script_path = Path(__file__).resolve()
    script_dir = script_path.parent
    output_root = Path.cwd().resolve()
    artifact_dir = output_root / "artifacts" / "task_01"
    results_path = output_root / "results.json"
    safe_print("Starting exact baseline reproduction and Lean artifact audit.")
    try:
        project_root = find_project_root(script_path)
        task_plan_path = choose_task_plan(project_root, script_dir)
        safe_print(f"Derived project root and selected {task_plan_path.name}.")

        inventory_started = perf_counter()
        manifest, metadata_by_path = inventory_artifacts(
            project_root, script_dir, task_plan_path
        )
        inventory_seconds = perf_counter() - inventory_started
        safe_print(
            f"Inventoried {manifest['counts']['files']} relevant files and inspected "
            "all structured schemas."
        )

        baseline_started = perf_counter()
        baseline_report, baseline_summary = build_baseline_report(
            project_root, metadata_by_path
        )
        baseline_seconds = perf_counter() - baseline_started
        safe_print(
            f"Recomputed {baseline_summary['checked_n_values']} values exactly; "
            f"source-field mismatches={baseline_summary['source_field_mismatches']}."
        )

        lean_started = perf_counter()
        lean_report, lean_text, positioning_text, lean_summary = build_lean_audit(
            project_root, output_root
        )
        lean_seconds = perf_counter() - lean_started
        safe_print(
            f"Lean audit outcome: {lean_summary['outcome']}; "
            f"declarations={lean_summary['counts']['manuscript_named_declarations']}, "
            f"unresolved={lean_summary['counts']['unresolved_manuscript_declarations']}."
        )

        artifact_dir.mkdir(parents=True, exist_ok=True)
        manifest_path = artifact_dir / "artifact_manifest.json"
        baseline_path = artifact_dir / "baseline_reproduction.json"
        lean_json_path = artifact_dir / "lean_audit.json"
        lean_text_path = artifact_dir / "lean_audit.txt"
        positioning_path = artifact_dir / "artifact_positioning.txt"
        write_json(baseline_path, baseline_report)
        write_json(lean_json_path, lean_report)
        atomic_write_text(lean_text_path, lean_text)
        atomic_write_text(positioning_path, positioning_text)
        write_json(manifest_path, manifest)

        research_seed = maybe_build_research_seed(
            baseline_summary, lean_summary
        )
        research_seed_path = output_root / "research_seed.json"
        if research_seed is not None:
            write_json(research_seed_path, research_seed)

        artifact_paths = {
            "artifact_manifest": manifest_path,
            "baseline_reproduction": baseline_path,
            "lean_audit_json": lean_json_path,
            "lean_audit_text": lean_text_path,
            "artifact_positioning": positioning_path,
        }
        artifact_hashes = {
            name: file_fingerprint(path)
            for name, path in artifact_paths.items()
        }
        handling_criterion = bool(
            lean_summary["audited"]
            or lean_summary["outcome"] == "unaudited_compilation_record"
        )
        success_criteria = {
            "baseline_reproduced_without_exact_mismatch": baseline_summary[
                "success"
            ],
            "full_local_published_snapshot_reproduced": (
                baseline_summary["published_values_checked"] > 0
                and baseline_summary["published_values_checked"]
                == baseline_summary["published_values_matched"]
            ),
            "all_manuscript_named_declarations_mapped_or_explicitly_unresolved": True,
            "lean_artifact_audited_or_mandatorily_demoted": handling_criterion,
            "required_outputs_written": all(path.is_file() for path in artifact_paths.values()),
        }
        success = all(success_criteria.values())
        counts = lean_summary["counts"]
        results: dict[str, Any] = {
            "schema_version": "a357513.task01.results.v1",
            "status": "success" if success else "failed",
            "task": TASK_NAME,
            "started_at_utc": started_at,
            "completed_at_utc": utc_now(),
            "exact_arithmetic": True,
            "key_metrics": {
                "checked_values": baseline_summary["checked_n_values"],
                "source_field_comparisons": baseline_summary[
                    "source_field_comparisons"
                ],
                "exact_mismatches": baseline_summary[
                    "source_field_mismatches"
                ],
                "published_values_checked": baseline_summary[
                    "published_values_checked"
                ],
                "published_values_matched": baseline_summary[
                    "published_values_matched"
                ],
                "declarations": counts["manuscript_named_declarations"],
                "declarations_with_dynamic_axiom_reports": counts[
                    "declarations_with_dynamic_axiom_report"
                ],
                "placeholders": counts[
                    "placeholder_tokens_in_union_closure"
                ],
                "custom_axioms": (
                    counts["custom_axiom_declarations_in_union_closure"]
                    + counts["dynamic_custom_or_unrecognized_axioms"]
                ),
                "unsafe_declarations": counts[
                    "unsafe_declarations_in_union_closure"
                ],
                "unresolved_declarations": counts[
                    "unresolved_manuscript_declarations"
                ],
                "lean_dynamic_audit_complete": lean_summary["dynamic_complete"],
                "lean_artifact_outcome": lean_summary["outcome"],
            },
            "success_criteria": success_criteria,
            "artifacts": {
                name: str(path.relative_to(output_root))
                for name, path in artifact_paths.items()
            },
            "artifact_hashes": artifact_hashes,
            "timings_seconds": {
                "inventory": round(inventory_seconds, 6),
                "baseline_reproduction": round(baseline_seconds, 6),
                "lean_audit": round(lean_seconds, 6),
                "total_before_results_write": round(
                    perf_counter() - started, 6
                ),
            },
            "research_seed_created": research_seed is not None,
        }
        if research_seed is not None:
            results["research_seed"] = research_seed
            results["research_seed_path"] = str(
                research_seed_path.relative_to(output_root)
            )
        write_json(results_path, results)
        if success:
            safe_print(
                "Success: exact baseline matched all available values and the Lean "
                f"artifact was classified as {lean_summary['outcome']}."
            )
            safe_print(
                "Wrote artifacts/task_01/* and results.json"
                + (" plus research_seed.json." if research_seed else ".")
            )
            return 0
        safe_print(
            "Completed with failed criteria; exact mismatch and audit details were written.",
            file=sys.stderr,
        )
        return 2
    except Exception as exc:
        error_payload = {
            "schema_version": "a357513.task01.results.v1",
            "status": "error",
            "task": TASK_NAME,
            "started_at_utc": started_at,
            "failed_at_utc": utc_now(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
            "research_seed_created": False,
        }
        try:
            write_json(results_path, error_payload)
        except Exception as write_error:
            safe_print(
                f"Could not write results.json after failure: {write_error}",
                file=sys.stderr,
            )
        safe_print(f"Error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())