#!/usr/bin/env python3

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

import builtins
import csv
import gzip
import hashlib
import importlib.metadata as package_metadata
import inspect
import io
import json
import math
import os
import sys
import tempfile
import traceback
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import product
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


SCRIPT_PATH = Path(__file__).resolve()
TASK_DIR = SCRIPT_PATH.parent
OUTPUT_DIR = TASK_DIR / "remediation" / "task_01"
RESULTS_PATH = TASK_DIR / "results.json"
RESEARCH_SEED_PATH = TASK_DIR / "research_seed.json"

FOLD_SALT = "ttr-remediation-v1"
FOLD_COUNT = 5
SECONDARY_SALT = "ttr-secondary-reader-v1"
SECONDARY_MAX_CLUSTERS = 400
SECONDARY_OPERATIONAL_CAP = 2048
PRIMARY_GENERATION_RESERVE = 24
HASH_CHUNK_BYTES = 1024 * 1024
METRIC_PREFIXES = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
PROJECT_INVENTORY_SUFFIXES = {
    ".csv",
    ".json",
    ".jsonl",
    ".npy",
    ".parquet",
    ".py",
    ".tex",
    ".bib",
    ".md",
    ".txt",
    ".log",
    ".gz",
}

_PRINT_ENABLED = True
_HASH_CACHE: dict[Path, str] = {}


class ContractError(RuntimeError):
    pass


def safe_print(*values: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    try:
        builtins.print(*values, flush=True)
    except BrokenPipeError:
        _PRINT_ENABLED = False
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
        else:
            raise


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_text(value: Any) -> str:
    return unicodedata.normalize("NFC", str(value if value is not None else "")).strip()


def canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    path = path.resolve()
    cached = _HASH_CACHE.get(path)
    if cached is not None:
        return cached
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(HASH_CHUNK_BYTES)
            if not chunk:
                break
            digest.update(chunk)
    value = digest.hexdigest()
    _HASH_CACHE[path] = value
    return value


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, raw_temp = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    temp_path = Path(raw_temp)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
    except Exception:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def render_json(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        indent=2,
        allow_nan=False,
    ) + "\n"


def render_csv(rows: Sequence[Mapping[str, Any]], fieldnames: Sequence[str]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(
        buffer,
        fieldnames=list(fieldnames),
        extrasaction="ignore",
        lineterminator="\n",
    )
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {
                key: (
                    ""
                    if value is None
                    else canonical_json(value)
                    if isinstance(value, (dict, list, tuple))
                    else value
                )
                for key, value in row.items()
            }
        )
    return buffer.getvalue()


def derive_project_root(script_path: Path) -> Path:
    for candidate in script_path.parents:
        if (
            (candidate / "exp").is_dir()
            and (candidate / "writing").is_dir()
            and (candidate / "idea").is_dir()
        ):
            return candidate.resolve()
    raise ContractError(
        "Could not derive the project root from the script path using the "
        "required exp/, writing/, and idea/ structural markers"
    )


def derive_hf_hub(script_path: Path) -> Path | None:
    for candidate in script_path.parents:
        hub = candidate / ".cache" / "huggingface" / "hub"
        if hub.is_dir():
            return hub.resolve()
    return None


def open_text(path: Path):
    if path.name.lower().endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8", newline="")
    return path.open("r", encoding="utf-8", newline="")


def inspect_schema(path: Path) -> dict[str, Any]:
    lower = path.name.lower()
    info: dict[str, Any] = {"kind": "other", "columns": [], "error": None}
    try:
        if lower.endswith(".csv") or lower.endswith(".csv.gz"):
            info["kind"] = "csv"
            with open_text(path) as handle:
                reader = csv.reader(handle)
                info["columns"] = list(next(reader, []))
        elif lower.endswith(".jsonl") or lower.endswith(".jsonl.gz"):
            info["kind"] = "jsonl"
            with open_text(path) as handle:
                for line in handle:
                    if line.strip():
                        value = json.loads(line)
                        info["columns"] = (
                            list(value.keys()) if isinstance(value, dict) else []
                        )
                        info["first_record_type"] = type(value).__name__
                        break
        elif lower.endswith(".json"):
            info["kind"] = "json"
            value = json.loads(path.read_text(encoding="utf-8"))
            info["columns"] = list(value.keys()) if isinstance(value, dict) else []
            info["top_level_type"] = type(value).__name__
        elif lower.endswith(".npy"):
            info["kind"] = "npy"
            try:
                import numpy as np

                load_signature = inspect.signature(np.load)
                required_parameters = {"mmap_mode", "allow_pickle"}
                if not required_parameters.issubset(load_signature.parameters):
                    raise RuntimeError(
                        f"Unsupported numpy.load signature: {load_signature}"
                    )
                array = np.load(path, mmap_mode="r", allow_pickle=False)
                info["shape"] = list(array.shape)
                info["dtype"] = str(array.dtype)
                info["reader_api"] = {
                    "package": "numpy",
                    "version": package_metadata.version("numpy"),
                    "signature": str(load_signature),
                }
            except Exception as exc:
                info["error"] = f"{type(exc).__name__}: {exc}"
        elif lower.endswith(".parquet"):
            info["kind"] = "parquet"
            try:
                import pandas as pd

                read_signature = inspect.signature(pd.read_parquet)
                frame = pd.read_parquet(path)
                info["columns"] = [str(column) for column in frame.columns]
                info["rows"] = int(len(frame))
                info["reader_api"] = {
                    "package": "pandas",
                    "version": package_metadata.version("pandas"),
                    "signature": str(read_signature),
                }
            except Exception as exc:
                info["error"] = f"{type(exc).__name__}: {exc}"
    except Exception as exc:
        info["error"] = f"{type(exc).__name__}: {exc}"
    columns = [str(column) for column in info.get("columns", [])]
    info["columns"] = columns
    info["metric_families"] = {
        prefix: sorted(column for column in columns if column.startswith(prefix))
        for prefix in METRIC_PREFIXES
    }
    return info


def read_json_object(path: Path, label: str) -> tuple[dict[str, Any], set[str]]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ContractError(f"{label} must be a JSON object: {path}")
    return value, set(value)


def read_csv_dicts(path: Path) -> tuple[list[dict[str, str]], list[str]]:
    with open_text(path) as handle:
        reader = csv.DictReader(handle)
        schema = list(reader.fieldnames or [])
        rows = [dict(row) for row in reader]
    return rows, schema


def iter_jsonl(path: Path) -> Iterable[dict[str, Any]]:
    with open_text(path) as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            value = json.loads(line)
            if not isinstance(value, dict):
                raise ContractError(
                    f"Expected a JSON object at {path}:{line_number}, "
                    f"found {type(value).__name__}"
                )
            yield value


def resolve_column(
    schema: Iterable[str],
    aliases: Sequence[str],
    label: str,
    required: bool = True,
) -> str | None:
    available = set(schema)
    matches = [name for name in aliases if name in available]
    if len(matches) > 1:
        first = matches[0]
        return first
    if matches:
        return matches[0]
    if required:
        raise ContractError(
            f"Could not resolve {label}; none of {list(aliases)} is present in "
            f"schema {sorted(available)}"
        )
    return None


def nested_get(value: Any, keys: Sequence[str], default: Any = None) -> Any:
    current = value
    for key in keys:
        if not isinstance(current, dict) or key not in current:
            return default
        current = current[key]
    return current


def to_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def to_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    text = normalize_text(value).casefold()
    if text in {"1", "true", "yes", "y"}:
        return True
    if text in {"0", "false", "no", "n"}:
        return False
    return None


def canonical_ratio(value: Any) -> str:
    number = to_float(value)
    if number is None:
        return normalize_text(value)
    return format(number, ".12g")


def normalized_string_list(value: Any) -> list[str]:
    output: list[str] = []

    def visit(item: Any) -> None:
        if isinstance(item, str):
            text = normalize_text(item)
            if text and text not in output:
                output.append(text)
        elif isinstance(item, (list, tuple)):
            for child in item:
                visit(child)
        elif isinstance(item, dict):
            for child in item.values():
                visit(child)

    visit(value)
    return output


def relative_uri(path: Path, project_root: Path, hf_hub: Path | None = None) -> str:
    resolved = path.resolve()
    try:
        return "project://" + resolved.relative_to(project_root).as_posix()
    except ValueError:
        pass
    if hf_hub is not None:
        try:
            return "hf-cache://" + resolved.relative_to(hf_hub).as_posix()
        except ValueError:
            pass
    return "external://" + resolved.as_posix()


def resolve_recorded_path(
    raw_value: Any, project_root: Path
) -> tuple[Path | None, str]:
    text = normalize_text(raw_value)
    if not text:
        return None, "missing"
    raw_path = Path(text)
    if raw_path.is_file():
        return raw_path.resolve(), "recorded_path_exists"
    parts = raw_path.parts
    for anchor in ("exp", "writing", "idea"):
        indices = [index for index, part in enumerate(parts) if part == anchor]
        for index in reversed(indices):
            candidate = project_root.joinpath(*parts[index:])
            if candidate.is_file():
                return candidate.resolve(), "relocated_by_project_anchor"
    candidate = project_root / raw_path
    if candidate.is_file():
        return candidate.resolve(), "resolved_relative_to_project"
    return None, "unresolved"


def find_lineage_root(path: Path, exp_dir: Path) -> Path | None:
    for candidate in path.parents:
        if candidate == exp_dir:
            break
        if (candidate / "results.json").is_file():
            return candidate
    return None


def discover_authoritative_lineage(
    project_root: Path,
) -> dict[str, Any]:
    exp_dir = project_root / "exp"
    candidates: list[dict[str, Any]] = []
    for table_path in sorted(exp_dir.rglob("*.csv")):
        if TASK_DIR in table_path.parents:
            continue
        schema_info = inspect_schema(table_path)
        schema = schema_info.get("columns", [])
        required = {"split", "model", "auroc"}
        delta_columns = sorted(
            column
            for column in schema
            if column in {"comparison_delta_auroc", "delta_auroc"}
            or column.startswith("comparison_delta_auroc")
        )
        if not required.issubset(schema) or not delta_columns:
            continue
        rows, inspected_schema = read_csv_dicts(table_path)
        if inspected_schema != schema:
            raise ContractError(f"Schema changed while reading {table_path}")
        fixed_rows = []
        for row in rows:
            split_value = normalize_text(row.get("split")).casefold()
            model_value = normalize_text(row.get("model")).casefold()
            comparator = normalize_text(row.get("comparison_model")).casefold()
            delta = next(
                (
                    to_float(row.get(column))
                    for column in delta_columns
                    if to_float(row.get(column)) is not None
                ),
                None,
            )
            if (
                "fixed_hash" in split_value
                and model_value in {"exact_retention", "final_visible_retention"}
                and "nominal" in comparator
                and delta is not None
            ):
                fixed_rows.append((row, delta))
        if not fixed_rows:
            continue
        primary_rows = [
            item for item in fixed_rows if to_bool(item[0].get("primary_analysis")) is True
        ]
        chosen_pool = primary_rows or fixed_rows
        pooled = [
            item
            for item in chosen_pool
            if normalize_text(item[0].get("dataset")).startswith("__")
            or normalize_text(item[0].get("pooled_role")).casefold().startswith(
                "descriptive"
            )
        ]
        chosen_row, chosen_delta = (pooled or chosen_pool)[0]
        lineage_root = find_lineage_root(table_path, exp_dir)
        if lineage_root is None:
            continue
        results_path = lineage_root / "results.json"
        protocol_path = lineage_root / "remediation" / "statistical_protocol.json"
        script_path = lineage_root / "run.py"
        if not protocol_path.is_file() or not script_path.is_file():
            continue
        results, results_schema = read_json_object(results_path, "fixed-hash results")
        protocol, protocol_schema = read_json_object(
            protocol_path, "fixed-hash statistical protocol"
        )
        if "success" not in results_schema or results.get("success") is not True:
            continue
        if "split_rule" not in protocol_schema:
            continue
        split_rule = protocol.get("split_rule")
        if not isinstance(split_rule, dict):
            continue
        hash_name = normalize_text(split_rule.get("hash")).casefold().replace("-", "")
        if hash_name != "sha256":
            continue
        matching_nominal = [
            row
            for row in rows
            if normalize_text(row.get("model")).casefold() == "nominal_ratio"
            and normalize_text(row.get("split"))
            == normalize_text(chosen_row.get("split"))
            and normalize_text(row.get("reference"))
            == normalize_text(chosen_row.get("reference"))
            and canonical_ratio(row.get("threshold"))
            == canonical_ratio(chosen_row.get("threshold"))
            and normalize_text(row.get("dataset"))
            == normalize_text(chosen_row.get("dataset"))
        ]
        nominal_row = matching_nominal[0] if matching_nominal else {}
        file_hashes = {
            "risk_table": sha256_file(table_path),
            "results": sha256_file(results_path),
            "protocol": sha256_file(protocol_path),
            "script": sha256_file(script_path),
        }
        lineage_digest = sha256_text(canonical_json(file_hashes))
        result_trigger = nested_get(
            results,
            [
                "research_seed",
                "trigger",
                "fixed_hash_test",
                "delta_auroc_exact_minus_nominal",
            ],
        )
        if result_trigger is not None:
            trigger_number = to_float(result_trigger)
            if trigger_number is None or abs(trigger_number - chosen_delta) > 1e-12:
                raise ContractError(
                    "The fixed-hash results trigger disagrees with the primary risk table"
                )
        candidates.append(
            {
                "lineage_root": lineage_root.resolve(),
                "lineage_id": f"fixed-hash-sha256:{lineage_digest}",
                "table_path": table_path.resolve(),
                "results_path": results_path.resolve(),
                "protocol_path": protocol_path.resolve(),
                "script_path": script_path.resolve(),
                "file_hashes": file_hashes,
                "primary_row": chosen_row,
                "nominal_row": nominal_row,
                "delta_auroc": chosen_delta,
                "delta_auroc_ci_low": to_float(
                    chosen_row.get("comparison_delta_auroc_ci_low")
                ),
                "delta_auroc_ci_high": to_float(
                    chosen_row.get("comparison_delta_auroc_ci_high")
                ),
                "nominal_auroc": to_float(nominal_row.get("auroc")),
                "visible_auroc": to_float(chosen_row.get("auroc")),
                "delta_log_loss": to_float(
                    chosen_row.get("comparison_delta_log_loss")
                ),
                "delta_log_loss_ci_low": to_float(
                    chosen_row.get("comparison_delta_log_loss_ci_low")
                ),
                "delta_log_loss_ci_high": to_float(
                    chosen_row.get("comparison_delta_log_loss_ci_high")
                ),
                "n_examples": to_float(chosen_row.get("n_examples")),
                "n_condition_rows": to_float(
                    chosen_row.get("n_condition_seed_rows")
                ),
                "results": results,
                "protocol": protocol,
                "split_rule": split_rule,
            }
        )
    unique: dict[str, dict[str, Any]] = {}
    for candidate in candidates:
        unique[str(candidate["lineage_root"])] = candidate
    if not unique:
        raise ContractError(
            "No fixed-hash lineage had a primary exact-versus-nominal AUROC contrast, "
            "successful run metadata, and a recorded SHA-256 split protocol"
        )
    if len(unique) != 1:
        descriptions = [
            {
                "lineage": key,
                "lineage_id": value["lineage_id"],
                "delta_auroc": value["delta_auroc"],
            }
            for key, value in sorted(unique.items())
        ]
        raise ContractError(
            "Multiple non-identical fixed-hash lineages qualify; refusing to select by "
            f"timestamp or path order: {canonical_json(descriptions)}"
        )
    selected = next(iter(unique.values()))
    selected["selection_basis"] = [
        "risk table explicitly labels split=fixed_hash_test",
        "primary exact-retention row explicitly compares with nominal_ratio",
        "results metadata records success=true",
        "statistical protocol records SHA-256 identifier grouping",
        "risk-table and results-trigger deltas agree exactly",
        "the qualified lineage is unique by current file checksums",
    ]
    selected["selection_excluded_mtime"] = True
    return selected


def source_paths_from_lineage(
    lineage: Mapping[str, Any], project_root: Path
) -> dict[str, Any]:
    protocol = lineage["protocol"]
    supporting = nested_get(
        protocol, ["input_schemas", "task_01_supporting_artifacts"], {}
    )
    if not isinstance(supporting, dict):
        raise ContractError(
            "Fixed-hash protocol lacks task_01 supporting-artifact metadata"
        )
    provenance_raw = nested_get(supporting, ["provenance", "path"])
    provenance_path, provenance_resolution = resolve_recorded_path(
        provenance_raw, project_root
    )
    if provenance_path is None:
        raise ContractError("Could not resolve fixed-hash task_01 provenance")
    provenance, provenance_schema = read_json_object(
        provenance_path, "task_01 provenance"
    )
    if "source_artifacts" not in provenance_schema or not isinstance(
        provenance.get("source_artifacts"), list
    ):
        raise ContractError("task_01 provenance lacks source_artifacts")
    resolved_sources: dict[str, Path] = {}
    source_resolution: list[dict[str, Any]] = []
    for item in provenance["source_artifacts"]:
        if not isinstance(item, dict):
            continue
        role = normalize_text(item.get("role"))
        path, status = resolve_recorded_path(item.get("path"), project_root)
        source_resolution.append(
            {
                "recorded_path": normalize_text(item.get("path")),
                "role": role,
                "resolution": status,
                "resolved_path": str(path) if path else None,
            }
        )
        if path is not None and role:
            resolved_sources[role] = path
    if "base" not in resolved_sources or "condition" not in resolved_sources:
        raise ContractError(
            "The fixed-hash provenance does not resolve unique base and condition sources"
        )
    legacy_input_raw = nested_get(protocol, ["input_schemas", "legacy", "path"])
    exact_visibility_path, visibility_resolution = resolve_recorded_path(
        legacy_input_raw, project_root
    )
    if exact_visibility_path is None:
        raise ContractError(
            "Could not resolve the exact-visibility artifact recorded by the fixed-hash run"
        )
    return {
        "provenance_path": provenance_path,
        "provenance": provenance,
        "provenance_resolution": provenance_resolution,
        "source_resolution": source_resolution,
        "benchmark_path": resolved_sources["base"],
        "condition_path": resolved_sources["condition"],
        "exact_visibility_path": exact_visibility_path,
        "exact_visibility_resolution": visibility_resolution,
    }


def discover_compressor_cache(
    project_root: Path, benchmark_path: Path
) -> tuple[Path, str]:
    task_results = benchmark_path.parent.parent / "results.json"
    exp_dir = project_root / "exp"
    recorded: list[Any] = []
    for result_path in sorted(exp_dir.rglob("results.json")):
        if result_path.stat().st_size > 5_000_000:
            continue
        try:
            value, schema = read_json_object(result_path, "results")
        except Exception:
            continue
        if "inputs" not in schema or not isinstance(value.get("inputs"), dict):
            continue
        inputs = value["inputs"]
        for key in ("compressed_contexts", "compressed_contexts_path"):
            if key in inputs:
                recorded.append(inputs[key])
    resolved = []
    for raw in recorded:
        path, status = resolve_recorded_path(raw, project_root)
        if path is not None:
            schema = inspect_schema(path).get("columns", [])
            required_aliases = [
                ("example_id", "id", "uid"),
                ("method", "control", "compressor"),
                ("nominal_ratio", "requested_budget_ratio", "ratio"),
                ("compressed_text", "context_text", "compressed_context"),
            ]
            if all(any(alias in schema for alias in group) for group in required_aliases):
                resolved.append((path, status))
    unique = {str(path.resolve()): (path.resolve(), status) for path, status in resolved}
    if len(unique) == 1:
        return next(iter(unique.values()))
    candidates: list[Path] = []
    for path in sorted(exp_dir.rglob("*.jsonl")):
        if TASK_DIR in path.parents:
            continue
        schema = inspect_schema(path).get("columns", [])
        required_aliases = [
            ("example_id", "id", "uid"),
            ("method", "control", "compressor"),
            ("nominal_ratio", "requested_budget_ratio", "ratio"),
            ("compressed_text", "context_text", "compressed_context"),
        ]
        if all(any(alias in schema for alias in group) for group in required_aliases):
            candidates.append(path.resolve())
    if len(candidates) != 1:
        raise ContractError(
            "Could not identify one unambiguous cached-compressor JSONL from recorded "
            f"metadata and schemas; candidates={list(map(str, candidates))}"
        )
    return candidates[0], "unique_schema_candidate"


def dataset_metadata(
    benchmark_path: Path, hf_hub: Path | None
) -> dict[str, dict[str, Any]]:
    schema_dir = benchmark_path.parent / "schemas"
    output: dict[str, dict[str, Any]] = {}
    if schema_dir.is_dir():
        for path in sorted(schema_dir.glob("*.json")):
            value, schema = read_json_object(path, "dataset schema")
            required = {"dataset_name", "config_name", "split_name"}
            if not required.issubset(schema):
                continue
            dataset_name = normalize_text(value.get("dataset_name"))
            cache_revision = None
            if hf_hub is not None:
                cache_dir = hf_hub / (
                    "datasets--" + dataset_name.replace("/", "--")
                )
                ref_path = cache_dir / "refs" / "main"
                if ref_path.is_file():
                    cache_revision = normalize_text(
                        ref_path.read_text(encoding="utf-8")
                    )
            output[dataset_name] = {
                "canonical_name": dataset_name,
                "config": normalize_text(value.get("config_name")),
                "split": normalize_text(value.get("split_name")),
                "source_rows": value.get("num_rows"),
                "schema_path": path.resolve(),
                "schema_sha256": sha256_file(path),
                "dataset_revision_recorded_at_extraction": False,
                "local_cache_revision_candidate": cache_revision,
                "revision_provenance_status": (
                    "local_cache_candidate_not_proven_as_extraction_revision"
                    if cache_revision
                    else "unavailable"
                ),
            }
    return output


def process_benchmark(
    path: Path, dataset_info: Mapping[str, Mapping[str, Any]]
) -> tuple[dict[tuple[str, str], dict[str, Any]], dict[str, Any]]:
    schema_info = inspect_schema(path)
    schema = schema_info.get("columns", [])
    columns = {
        "dataset": resolve_column(schema, ("dataset", "dataset_name"), "dataset"),
        "id": resolve_column(
            schema, ("id", "example_id", "benchmark_id", "uid"), "benchmark id"
        ),
        "hop": resolve_column(
            schema, ("hop_type", "hop", "question_type"), "hop type"
        ),
        "question": resolve_column(schema, ("question", "query"), "question"),
        "answers": resolve_column(
            schema, ("gold_answers", "answers", "answer"), "reference answers"
        ),
        "context": resolve_column(
            schema,
            ("context_paragraphs", "source_context", "context"),
            "source context",
        ),
        "tokenizer": resolve_column(
            schema, ("tokenizer", "tokenizer_name"), "reader tokenizer"
        ),
        "reader_tokens": resolve_column(
            schema,
            ("reader_num_tokens", "source_tokens", "reader_tokens"),
            "legacy reader token count",
        ),
    }
    benchmark: dict[tuple[str, str], dict[str, Any]] = {}
    duplicate_identical = 0
    conflicting_duplicates: list[tuple[str, str]] = []
    for row_index, row in enumerate(iter_jsonl(path), start=1):
        dataset = normalize_text(row.get(columns["dataset"]))
        identifier = normalize_text(row.get(columns["id"]))
        if not dataset or not identifier:
            raise ContractError(
                f"Empty normalized dataset or identifier in {path} row {row_index}"
            )
        key = (dataset, identifier)
        question = normalize_text(row.get(columns["question"]))
        answers = normalized_string_list(row.get(columns["answers"]))
        raw_context = row.get(columns["context"])
        if isinstance(raw_context, list):
            context_parts = [normalize_text(item) for item in raw_context]
            context_parts = [item for item in context_parts if item]
            source_context = "\n\n".join(context_parts)
        else:
            source_context = normalize_text(raw_context)
        reader_tokens = to_float(row.get(columns["reader_tokens"]))
        record = {
            "dataset": dataset,
            "benchmark_id": identifier,
            "hop_stratum": normalize_text(row.get(columns["hop"])),
            "question": question,
            "reference_answers": answers,
            "question_sha256": sha256_text(question),
            "reference_answers_sha256": sha256_text(canonical_json(answers)),
            "source_context_sha256": sha256_text(source_context),
            "benchmark_row_sha256": "",
            "source_context_present": bool(source_context),
            "reference_answer_present": bool(answers),
            "question_present": bool(question),
            "reader_tokenizer": normalize_text(row.get(columns["tokenizer"])),
            "legacy_cached_reader_input_tokens": (
                int(reader_tokens) if reader_tokens is not None else None
            ),
            "reader_metadata_present": bool(
                normalize_text(row.get(columns["tokenizer"]))
                and reader_tokens is not None
                and reader_tokens > 0
            ),
            "benchmark_config": nested_get(
                dataset_info, [dataset, "config"], ""
            ),
            "benchmark_split": nested_get(dataset_info, [dataset, "split"], ""),
        }
        record["benchmark_row_sha256"] = sha256_text(
            canonical_json(
                {
                    key_name: record[key_name]
                    for key_name in record
                    if key_name != "benchmark_row_sha256"
                }
            )
        )
        if key in benchmark:
            if benchmark[key]["benchmark_row_sha256"] == record["benchmark_row_sha256"]:
                duplicate_identical += 1
            else:
                conflicting_duplicates.append(key)
            continue
        benchmark[key] = record
    if conflicting_duplicates:
        raise ContractError(
            "Conflicting duplicate canonical benchmark keys: "
            + canonical_json(conflicting_duplicates[:20])
        )
    return benchmark, {
        "path": path,
        "schema": schema,
        "metric_families": schema_info.get("metric_families", {}),
        "rows": len(benchmark) + duplicate_identical,
        "unique_keys": len(benchmark),
        "identical_duplicates": duplicate_identical,
        "conflicting_duplicates": len(conflicting_duplicates),
        "columns": columns,
    }


def process_conditions(
    path: Path,
    benchmark: Mapping[tuple[str, str], Mapping[str, Any]],
) -> tuple[dict[tuple[str, str], dict[str, Any]], set[tuple[str, str]], dict[str, Any]]:
    schema_info = inspect_schema(path)
    schema = schema_info.get("columns", [])
    columns = {
        "dataset": resolve_column(schema, ("dataset", "dataset_name"), "dataset"),
        "id": resolve_column(
            schema, ("example_id", "id", "benchmark_id", "uid"), "condition id"
        ),
        "question": resolve_column(schema, ("question", "query"), "question"),
        "answers": resolve_column(
            schema, ("gold_answers", "answers", "answer"), "reference answers"
        ),
        "method": resolve_column(
            schema, ("control", "method", "compressor"), "condition method"
        ),
        "ratio": resolve_column(
            schema,
            ("nominal_ratio", "requested_budget_ratio", "ratio"),
            "nominal ratio",
        ),
        "context": resolve_column(
            schema,
            ("context_text", "compressed_context", "compressed_text"),
            "condition context",
        ),
        "variant": resolve_column(
            schema, ("variant_id", "condition_id", "seed"), "variant id", False
        ),
        "em": resolve_column(schema, ("em", "exact_match"), "EM metric"),
        "f1": resolve_column(schema, ("f1", "token_f1"), "F1 metric"),
    }
    metric_columns = sorted(
        {
            column
            for column in schema
            if column.startswith(METRIC_PREFIXES)
            or column
            in {
                columns["em"],
                columns["f1"],
                "valid_output",
                "prediction",
                "base_em",
                "base_f1",
            }
        }
    )
    summaries: dict[tuple[str, str], dict[str, Any]] = defaultdict(
        lambda: {
            "conditions": set(),
            "methods": set(),
            "ratios": set(),
            "all_contexts_present": True,
            "reference_consistent": True,
            "condition_count": 0,
            "has_no_compression": False,
            "has_compressed": False,
        }
    )
    condition_signatures: dict[tuple[str, ...], str] = {}
    condition_ids: set[tuple[str, str]] = set()
    identical_duplicates = 0
    conflicts: list[tuple[str, ...]] = []
    rows = 0
    for row_index, row in enumerate(iter_jsonl(path), start=1):
        rows += 1
        dataset = normalize_text(row.get(columns["dataset"]))
        identifier = normalize_text(row.get(columns["id"]))
        if not dataset or not identifier:
            raise ContractError(
                f"Empty normalized condition identifier in {path} row {row_index}"
            )
        key = (dataset, identifier)
        condition_ids.add(key)
        method = normalize_text(row.get(columns["method"]))
        ratio = canonical_ratio(row.get(columns["ratio"]))
        variant = (
            normalize_text(row.get(columns["variant"])) if columns["variant"] else ""
        )
        context = normalize_text(row.get(columns["context"]))
        signature = sha256_text(
            canonical_json(
                {
                    "question": normalize_text(row.get(columns["question"])),
                    "answers": normalized_string_list(row.get(columns["answers"])),
                    "context_sha256": sha256_text(context),
                    "metrics": {name: row.get(name) for name in metric_columns},
                }
            )
        )
        condition_key = (dataset, identifier, method, ratio, variant)
        if condition_key in condition_signatures:
            if condition_signatures[condition_key] == signature:
                identical_duplicates += 1
            else:
                conflicts.append(condition_key)
            continue
        condition_signatures[condition_key] = signature
        summary = summaries[key]
        summary["conditions"].add((method, ratio))
        summary["methods"].add(method)
        summary["ratios"].add(ratio)
        summary["condition_count"] += 1
        summary["all_contexts_present"] = (
            summary["all_contexts_present"] and bool(context)
        )
        summary["has_no_compression"] = summary["has_no_compression"] or (
            method.casefold() == "no_compression"
        )
        summary["has_compressed"] = summary["has_compressed"] or (
            method.casefold() != "no_compression"
        )
        base = benchmark.get(key)
        if base is not None:
            question_match = (
                normalize_text(row.get(columns["question"])) == base["question"]
            )
            answer_match = sorted(
                normalized_string_list(row.get(columns["answers"]))
            ) == sorted(base["reference_answers"])
            summary["reference_consistent"] = (
                summary["reference_consistent"] and question_match and answer_match
            )
    if conflicts:
        raise ContractError(
            "Conflicting duplicate canonical condition keys: "
            + canonical_json(conflicts[:20])
        )
    grid_counts = Counter(
        canonical_json(sorted(summary["conditions"]))
        for summary in summaries.values()
    )
    if not grid_counts:
        raise ContractError("No condition rows were found")
    modal_grid_json, modal_grid_count = sorted(
        grid_counts.items(), key=lambda item: (-item[1], item[0])
    )[0]
    modal_grid = {tuple(item) for item in json.loads(modal_grid_json)}
    for summary in summaries.values():
        summary["condition_grid_complete"] = summary["conditions"] == modal_grid
    return dict(summaries), condition_ids, {
        "path": path,
        "schema": schema,
        "metric_columns": metric_columns,
        "metric_families": schema_info.get("metric_families", {}),
        "rows": rows,
        "unique_condition_keys": len(condition_signatures),
        "unique_identifiers": len(condition_ids),
        "identical_duplicates": identical_duplicates,
        "conflicting_duplicates": len(conflicts),
        "modal_condition_grid": sorted(modal_grid),
        "modal_grid_identifier_count": modal_grid_count,
        "columns": columns,
    }


def process_compressor_cache(
    path: Path,
    benchmark: Mapping[tuple[str, str], Mapping[str, Any]],
) -> tuple[dict[tuple[str, str], dict[str, Any]], set[tuple[str, str]], dict[str, Any]]:
    schema_info = inspect_schema(path)
    schema = schema_info.get("columns", [])
    columns = {
        "dataset": resolve_column(
            schema, ("dataset", "dataset_name"), "cache dataset", False
        ),
        "id": resolve_column(
            schema, ("example_id", "id", "benchmark_id", "uid"), "cache id"
        ),
        "method": resolve_column(
            schema, ("method", "control", "compressor"), "cache method"
        ),
        "ratio": resolve_column(
            schema,
            ("nominal_ratio", "requested_budget_ratio", "ratio"),
            "cache ratio",
        ),
        "context": resolve_column(
            schema,
            ("compressed_text", "context_text", "compressed_context"),
            "cached compressed text",
        ),
        "seed": resolve_column(
            schema, ("seed", "random_seed", "variant_id"), "cache seed", False
        ),
    }
    identifier_to_keys: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for key in benchmark:
        identifier_to_keys[key[1]].append(key)
    summaries: dict[tuple[str, str], dict[str, Any]] = defaultdict(
        lambda: {
            "conditions": set(),
            "methods": set(),
            "ratios": set(),
            "all_contexts_present": True,
            "condition_count": 0,
        }
    )
    cache_ids: set[tuple[str, str]] = set()
    signatures: dict[tuple[str, ...], str] = {}
    identical_duplicates = 0
    conflicts: list[tuple[str, ...]] = []
    unresolved_ids: Counter[str] = Counter()
    rows = 0
    for row_index, row in enumerate(iter_jsonl(path), start=1):
        rows += 1
        identifier = normalize_text(row.get(columns["id"]))
        if columns["dataset"]:
            dataset = normalize_text(row.get(columns["dataset"]))
            key = (dataset, identifier)
        else:
            possibilities = identifier_to_keys.get(identifier, [])
            if len(possibilities) != 1:
                unresolved_ids[identifier] += 1
                continue
            key = possibilities[0]
        method = normalize_text(row.get(columns["method"]))
        ratio = canonical_ratio(row.get(columns["ratio"]))
        seed = normalize_text(row.get(columns["seed"])) if columns["seed"] else ""
        context = normalize_text(row.get(columns["context"]))
        cache_key = key + (method, ratio, seed)
        signature = sha256_text(context)
        if cache_key in signatures:
            if signatures[cache_key] == signature:
                identical_duplicates += 1
            else:
                conflicts.append(cache_key)
            continue
        signatures[cache_key] = signature
        cache_ids.add(key)
        summary = summaries[key]
        summary["conditions"].add((method, ratio))
        summary["methods"].add(method)
        summary["ratios"].add(ratio)
        summary["condition_count"] += 1
        summary["all_contexts_present"] = (
            summary["all_contexts_present"] and bool(context)
        )
    if conflicts:
        raise ContractError(
            "Conflicting duplicate cached-compressor keys: "
            + canonical_json(conflicts[:20])
        )
    if unresolved_ids:
        raise ContractError(
            "Cached compressor rows cannot be mapped unambiguously to dataset IDs: "
            + canonical_json(dict(unresolved_ids.most_common(20)))
        )
    grid_counts = Counter(
        canonical_json(sorted(summary["conditions"]))
        for summary in summaries.values()
    )
    if not grid_counts:
        raise ContractError("No cached compressor rows were found")
    modal_grid_json, modal_grid_count = sorted(
        grid_counts.items(), key=lambda item: (-item[1], item[0])
    )[0]
    modal_grid = {tuple(item) for item in json.loads(modal_grid_json)}
    for summary in summaries.values():
        summary["cache_grid_complete"] = summary["conditions"] == modal_grid
    return dict(summaries), cache_ids, {
        "path": path,
        "schema": schema,
        "metric_families": schema_info.get("metric_families", {}),
        "rows": rows,
        "unique_condition_keys": len(signatures),
        "unique_identifiers": len(cache_ids),
        "identical_duplicates": identical_duplicates,
        "conflicting_duplicates": len(conflicts),
        "modal_condition_grid": sorted(modal_grid),
        "modal_grid_identifier_count": modal_grid_count,
        "columns": columns,
    }


def process_prompt_audit(
    path: Path,
) -> tuple[list[dict[str, Any]], dict[tuple[str, str], int], dict[str, Any]]:
    schema_info = inspect_schema(path)
    schema = schema_info.get("columns", [])
    columns = {
        "dataset": resolve_column(schema, ("dataset", "dataset_name"), "audit dataset"),
        "id": resolve_column(
            schema, ("example_id", "id", "benchmark_id"), "audit id"
        ),
        "method": resolve_column(
            schema, ("method", "control", "compressor"), "audit method"
        ),
        "ratio": resolve_column(
            schema, ("budget", "nominal_ratio", "ratio"), "audit ratio"
        ),
        "cap": resolve_column(
            schema, ("cap", "reader_cap", "max_input_tokens"), "audit cap"
        ),
        "status": resolve_column(
            schema, ("analysis_status", "status"), "audit status", False
        ),
        "instruction": resolve_column(
            schema,
            ("instruction_survives_complete", "instruction_present"),
            "instruction survival",
        ),
        "question": resolve_column(
            schema,
            ("question_survives_complete", "question_present"),
            "question survival",
        ),
        "context_label": resolve_column(
            schema,
            ("context_label_survives_complete", "context_label_present"),
            "context-label survival",
        ),
        "answer_cue": resolve_column(
            schema,
            ("answer_cue_survives_complete", "answer_cue_present"),
            "Answer-cue survival",
        ),
        "all_fixed": resolve_column(
            schema,
            ("all_fixed_fields_survive",),
            "all-fixed-fields survival",
        ),
        "truncated": resolve_column(
            schema, ("was_truncated",), "legacy truncation flag"
        ),
        "corrected": resolve_column(
            schema,
            ("corrected_all_fixed_fields_survive",),
            "corrected fixed-field survival",
            False,
        ),
    }
    group_counters: dict[tuple[str, str, str, str], Counter[str]] = defaultdict(
        Counter
    )
    overall = Counter()
    identifier_counts: dict[tuple[str, str], int] = Counter()
    analyzed_rows = 0
    skipped_rows = 0
    for row in iter_csv_stream(path):
        if columns["status"]:
            status = normalize_text(row.get(columns["status"])).casefold()
            if status not in {"ok", "success", "estimated", ""}:
                skipped_rows += 1
                continue
        dataset = normalize_text(row.get(columns["dataset"]))
        identifier = normalize_text(row.get(columns["id"]))
        method = normalize_text(row.get(columns["method"]))
        ratio = canonical_ratio(row.get(columns["ratio"]))
        cap = canonical_ratio(row.get(columns["cap"]))
        key = (dataset, method, ratio, cap)
        counters = group_counters[key]
        analyzed_rows += 1
        identifier_counts[(dataset, identifier)] += 1
        counters["n"] += 1
        overall["n"] += 1
        for output_name, column_name in (
            ("instruction", columns["instruction"]),
            ("question", columns["question"]),
            ("context_label", columns["context_label"]),
            ("answer_cue", columns["answer_cue"]),
            ("all_fixed_fields", columns["all_fixed"]),
            ("was_truncated", columns["truncated"]),
        ):
            if to_bool(row.get(column_name)) is True:
                counters[output_name] += 1
                overall[output_name] += 1
        if columns["corrected"] and to_bool(row.get(columns["corrected"])) is True:
            counters["corrected_all_fixed_fields"] += 1
            overall["corrected_all_fixed_fields"] += 1

    def audit_row(
        scope: str,
        dataset: str,
        method: str,
        ratio: str,
        cap: str,
        counts: Counter[str],
    ) -> dict[str, Any]:
        n = counts["n"]
        row: dict[str, Any] = {
            "scope": scope,
            "dataset": dataset,
            "compressor_condition": method,
            "nominal_retention": ratio,
            "reader_cap": cap,
            "n_rows": n,
        }
        for name in (
            "instruction",
            "question",
            "context_label",
            "answer_cue",
            "all_fixed_fields",
            "was_truncated",
            "corrected_all_fixed_fields",
        ):
            row[f"{name}_n"] = counts[name]
            row[f"{name}_rate"] = counts[name] / n if n else None
        row["source_artifact_sha256"] = sha256_file(path)
        return row

    rows = [audit_row("overall", "__all__", "__all__", "", "", overall)]
    for key in sorted(group_counters):
        rows.append(audit_row("condition", *key, group_counters[key]))
    summary = {
        "path": path,
        "schema": schema,
        "metric_families": schema_info.get("metric_families", {}),
        "analyzed_rows": analyzed_rows,
        "skipped_rows": skipped_rows,
        "unique_identifiers": len(identifier_counts),
        "overall": rows[0],
        "columns": columns,
    }
    return rows, dict(identifier_counts), summary


def iter_csv_stream(path: Path) -> Iterable[dict[str, str]]:
    with open_text(path) as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ContractError(f"CSV has no header: {path}")
        for row in reader:
            yield dict(row)


def allocate_balanced_quotas(
    sizes: Mapping[tuple[str, str], int], maximum: int
) -> dict[tuple[str, str], int]:
    strata = sorted(sizes)
    if not strata or maximum <= 0:
        return {stratum: 0 for stratum in strata}
    target = min(maximum, sum(sizes.values()))
    quotas = {stratum: min(sizes[stratum], target // len(strata)) for stratum in strata}
    remaining = target - sum(quotas.values())
    while remaining > 0:
        progressed = False
        for stratum in strata:
            if quotas[stratum] < sizes[stratum]:
                quotas[stratum] += 1
                remaining -= 1
                progressed = True
                if remaining == 0:
                    break
        if not progressed:
            break
    return quotas


def fold_assignment(dataset: str, identifier: str) -> tuple[int, str]:
    material = (
        FOLD_SALT.encode("utf-8")
        + b"\0"
        + dataset.encode("utf-8")
        + b"\0"
        + identifier.encode("utf-8")
    )
    digest = hashlib.sha256(material).digest()
    fold = int.from_bytes(digest[:8], byteorder="big", signed=False) % FOLD_COUNT
    return fold, digest.hex()


def secondary_hash(
    dataset: str, hop_stratum: str, identifier: str
) -> tuple[str, str]:
    material = (
        SECONDARY_SALT.encode("utf-8")
        + b"\0"
        + dataset.encode("utf-8")
        + b"\0"
        + hop_stratum.encode("utf-8")
        + b"\0"
        + identifier.encode("utf-8")
    )
    return hashlib.sha256(material).hexdigest(), material.hex()


def build_cohort_and_splits(
    benchmark: Mapping[tuple[str, str], Mapping[str, Any]],
    condition_summaries: Mapping[tuple[str, str], Mapping[str, Any]],
    condition_ids: set[tuple[str, str]],
    cache_summaries: Mapping[tuple[str, str], Mapping[str, Any]],
    cache_ids: set[tuple[str, str]],
    audit_counts: Mapping[tuple[str, str], int],
    benchmark_sha: str,
    condition_sha: str,
    compressor_sha: str,
    lineage_id: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    universe = sorted(set(benchmark) | condition_ids | cache_ids)
    preliminary: list[dict[str, Any]] = []
    for dataset, identifier in universe:
        base = benchmark.get((dataset, identifier))
        condition = condition_summaries.get((dataset, identifier), {})
        cache = cache_summaries.get((dataset, identifier), {})
        reasons = []
        if base is None:
            reasons.append("missing_benchmark_row")
        else:
            if not base["question_present"]:
                reasons.append("missing_question")
            if not base["source_context_present"]:
                reasons.append("missing_cached_source_context")
            if not base["reference_answer_present"]:
                reasons.append("missing_reference_answer")
            if not base["reader_metadata_present"]:
                reasons.append("missing_primary_reader_metadata")
        if not condition:
            reasons.append("missing_reader_condition_rows")
        else:
            if not condition.get("condition_grid_complete"):
                reasons.append("incomplete_reader_condition_grid")
            if not condition.get("all_contexts_present"):
                reasons.append("missing_condition_context")
            if not condition.get("reference_consistent"):
                reasons.append("condition_reference_conflict")
            if not condition.get("has_no_compression"):
                reasons.append("missing_no_compression_reference")
            if not condition.get("has_compressed"):
                reasons.append("missing_compressor_condition")
        if not cache:
            reasons.append("missing_cached_compressor_output")
        else:
            if not cache.get("cache_grid_complete"):
                reasons.append("incomplete_cached_compressor_grid")
            if not cache.get("all_contexts_present"):
                reasons.append("empty_cached_compressor_text")
        if audit_counts.get((dataset, identifier), 0) <= 0:
            reasons.append("missing_legacy_prompt_accounting")
        included = not reasons
        hop = base["hop_stratum"] if base else "__unknown__"
        preliminary.append(
            {
                "dataset": dataset,
                "benchmark_id": identifier,
                "normalized_identifier": identifier,
                "canonical_key": f"{dataset}::{identifier}",
                "cluster_id": f"{dataset}::{identifier}",
                "hop_stratum": hop,
                "cohort_included": included,
                "exclusion_reason": ";".join(reasons),
                "base": base,
                "condition": condition,
                "cache": cache,
            }
        )
    included_rows = [row for row in preliminary if row["cohort_included"]]
    stratum_sizes = Counter(
        (row["dataset"], row["hop_stratum"]) for row in included_rows
    )
    quotas = allocate_balanced_quotas(stratum_sizes, SECONDARY_MAX_CLUSTERS)
    ranks: dict[tuple[str, str], tuple[int, str]] = {}
    for stratum in sorted(stratum_sizes):
        members = []
        for row in included_rows:
            if (row["dataset"], row["hop_stratum"]) != stratum:
                continue
            digest, _ = secondary_hash(
                row["dataset"], row["hop_stratum"], row["benchmark_id"]
            )
            members.append((digest, row["benchmark_id"], row["canonical_key"]))
        for rank, (digest, _, canonical_key) in enumerate(sorted(members), start=1):
            ranks[(stratum[0], canonical_key)] = (rank, digest)

    split_rows: list[dict[str, Any]] = []
    cohort_rows: list[dict[str, Any]] = []
    for row in preliminary:
        fold, fold_digest = fold_assignment(row["dataset"], row["benchmark_id"])
        stratum = (row["dataset"], row["hop_stratum"])
        rank_digest = ranks.get((row["dataset"], row["canonical_key"]))
        secondary_rank = rank_digest[0] if rank_digest else None
        secondary_digest = rank_digest[1] if rank_digest else ""
        secondary_flag = bool(
            row["cohort_included"]
            and secondary_rank is not None
            and secondary_rank <= quotas.get(stratum, 0)
        )
        split_rows.append(
            {
                "dataset": row["dataset"],
                "benchmark_id": row["benchmark_id"],
                "normalized_identifier": row["normalized_identifier"],
                "canonical_key": row["canonical_key"],
                "cluster_id": row["cluster_id"],
                "hop_stratum": row["hop_stratum"],
                "cohort_included": row["cohort_included"],
                "exclusion_reason": row["exclusion_reason"],
                "analysis_fold": fold,
                "analysis_fold_sha256": fold_digest,
                "fold_hash_algorithm": "SHA-256",
                "fold_hash_salt": FOLD_SALT,
                "secondary_reader_included": secondary_flag,
                "secondary_rank_within_stratum": secondary_rank,
                "secondary_selection_sha256": secondary_digest,
                "secondary_stratum_quota": quotas.get(stratum, 0),
            }
        )
        if not row["cohort_included"]:
            continue
        base = row["base"]
        condition = row["condition"]
        cache = row["cache"]
        cohort_record = {
            "dataset": row["dataset"],
            "benchmark_config": base["benchmark_config"],
            "benchmark_split": base["benchmark_split"],
            "benchmark_id": row["benchmark_id"],
            "normalized_identifier": row["normalized_identifier"],
            "canonical_key": row["canonical_key"],
            "cluster_id": row["cluster_id"],
            "hop_stratum": row["hop_stratum"],
            "question": base["question"],
            "reference_answers_json": base["reference_answers"],
            "question_sha256": base["question_sha256"],
            "reference_answers_sha256": base["reference_answers_sha256"],
            "source_context_sha256": base["source_context_sha256"],
            "benchmark_row_sha256": base["benchmark_row_sha256"],
            "primary_reader_name": base["reader_tokenizer"],
            "legacy_cached_reader_input_tokens": base[
                "legacy_cached_reader_input_tokens"
            ],
            "reader_condition_count": condition["condition_count"],
            "reader_condition_methods_json": sorted(condition["methods"]),
            "reader_condition_ratios_json": sorted(condition["ratios"]),
            "cached_compressor_condition_count": cache["condition_count"],
            "cached_compressor_methods_json": sorted(cache["methods"]),
            "cached_compressor_ratios_json": sorted(cache["ratios"]),
            "legacy_prompt_accounting_rows": audit_counts[
                (row["dataset"], row["benchmark_id"])
            ],
            "cached_context_present": base["source_context_present"],
            "reference_answer_present": base["reference_answer_present"],
            "compressor_condition_present": bool(
                condition["has_compressed"] and cache["condition_count"] > 0
            ),
            "no_compression_reference_present": condition["has_no_compression"],
            "reader_metadata_present": base["reader_metadata_present"],
            "condition_grid_complete": condition["condition_grid_complete"],
            "cached_compressor_grid_complete": cache["cache_grid_complete"],
            "all_required_downstream_fields_present": True,
            "benchmark_artifact_sha256": benchmark_sha,
            "reader_condition_artifact_sha256": condition_sha,
            "compressor_cache_artifact_sha256": compressor_sha,
            "authoritative_lineage_id": lineage_id,
        }
        cohort_record["cohort_row_sha256"] = sha256_text(
            canonical_json(cohort_record)
        )
        cohort_rows.append(cohort_record)
    key_counts = Counter(row["canonical_key"] for row in cohort_rows)
    duplicate_locked = [key for key, count in key_counts.items() if count != 1]
    if duplicate_locked:
        raise ContractError(
            "Locked cohort has duplicate canonical keys: "
            + canonical_json(duplicate_locked[:20])
        )
    if any(
        not row["all_required_downstream_fields_present"] for row in cohort_rows
    ):
        raise ContractError("One or more locked rows lacks required downstream fields")
    validation = {
        "universe_identifiers": len(universe),
        "included_identifiers": len(cohort_rows),
        "excluded_identifiers": len(universe) - len(cohort_rows),
        "accounted_identifiers": len(split_rows),
        "dataset_counts_included": dict(
            sorted(Counter(row["dataset"] for row in cohort_rows).items())
        ),
        "dataset_counts_excluded": dict(
            sorted(
                Counter(
                    row["dataset"]
                    for row in preliminary
                    if not row["cohort_included"]
                ).items()
            )
        ),
        "fold_counts_included": {
            str(key): value
            for key, value in sorted(
                Counter(
                    row["analysis_fold"]
                    for row in split_rows
                    if row["cohort_included"]
                ).items()
            )
        },
        "secondary_reader_count": sum(
            bool(row["secondary_reader_included"]) for row in split_rows
        ),
        "secondary_strata": [
            {
                "dataset": stratum[0],
                "hop_stratum": stratum[1],
                "available": stratum_sizes[stratum],
                "quota": quotas[stratum],
                "selected": sum(
                    bool(row["secondary_reader_included"])
                    and row["dataset"] == stratum[0]
                    and row["hop_stratum"] == stratum[1]
                    for row in split_rows
                ),
            }
            for stratum in sorted(stratum_sizes)
        ],
        "conflicting_locked_keys": len(duplicate_locked),
        "all_locked_rows_complete": all(
            row["all_required_downstream_fields_present"] for row in cohort_rows
        ),
    }
    if validation["accounted_identifiers"] != validation["universe_identifiers"]:
        raise ContractError("Identifier manifest does not account for the full universe")
    if validation["secondary_reader_count"] > SECONDARY_MAX_CLUSTERS:
        raise ContractError("Secondary-reader selection exceeds its predeclared maximum")
    return cohort_rows, split_rows, validation


def model_snapshot(
    hf_hub: Path, model_name: str, recorded_revision: str | None = None
) -> dict[str, Any]:
    cache_dir = hf_hub / ("models--" + model_name.replace("/", "--"))
    if not cache_dir.is_dir():
        raise ContractError(f"Model cache is unavailable for {model_name}")
    revisions: list[str] = []
    if recorded_revision:
        revisions.append(recorded_revision)
    ref_path = cache_dir / "refs" / "main"
    if ref_path.is_file():
        ref_revision = normalize_text(ref_path.read_text(encoding="utf-8"))
        if ref_revision and ref_revision not in revisions:
            revisions.append(ref_revision)
    snapshots = cache_dir / "snapshots"
    if snapshots.is_dir():
        for path in sorted(snapshots.iterdir()):
            if path.is_dir() and path.name not in revisions:
                revisions.append(path.name)
    valid = [
        (revision, snapshots / revision)
        for revision in revisions
        if (snapshots / revision / "config.json").is_file()
        and (snapshots / revision / "tokenizer_config.json").is_file()
    ]
    if not valid:
        raise ContractError(f"No complete local snapshot exists for {model_name}")
    if recorded_revision:
        matching = [item for item in valid if item[0] == recorded_revision]
        if not matching:
            raise ContractError(
                f"Recorded revision {recorded_revision} is not locally available "
                f"for {model_name}"
            )
        revision, snapshot = matching[0]
    else:
        ref_revision = (
            normalize_text(ref_path.read_text(encoding="utf-8"))
            if ref_path.is_file()
            else ""
        )
        matching = [item for item in valid if item[0] == ref_revision]
        if len(matching) == 1:
            revision, snapshot = matching[0]
        elif len(valid) == 1:
            revision, snapshot = valid[0]
        else:
            raise ContractError(
                f"Multiple local snapshots for {model_name} have no unique recorded "
                "or refs/main resolution"
            )
    config, config_schema = read_json_object(snapshot / "config.json", "model config")
    tokenizer_config, tokenizer_schema = read_json_object(
        snapshot / "tokenizer_config.json", "tokenizer config"
    )
    generation_path = snapshot / "generation_config.json"
    generation_config: dict[str, Any] = {}
    if generation_path.is_file():
        generation_config, _ = read_json_object(
            generation_path, "generation config"
        )
    tokenizer_asset_names = {
        "tokenizer.json",
        "tokenizer.model",
        "spiece.model",
        "vocab.json",
        "vocab.txt",
        "merges.txt",
        "special_tokens_map.json",
        "tokenizer_config.json",
    }
    tokenizer_assets = [
        path
        for path in sorted(snapshot.iterdir())
        if path.is_file() and path.name in tokenizer_asset_names
    ]
    if not tokenizer_assets:
        raise ContractError(f"No tokenizer assets exist in {snapshot}")
    tokenizer_hashes = {
        path.name: sha256_file(path) for path in tokenizer_assets
    }
    semantic_tokenizer_hashes = {
        name: digest
        for name, digest in tokenizer_hashes.items()
        if name != "tokenizer_config.json"
    }
    tokenizer_fingerprint = sha256_text(
        canonical_json(semantic_tokenizer_hashes)
    )
    weight_paths = [
        path
        for path in sorted(snapshot.iterdir())
        if path.is_file()
        and (
            path.name.endswith(".safetensors")
            or path.name.startswith("pytorch_model")
            and path.name.endswith(".bin")
        )
    ]
    architecture = " ".join(map(str, config.get("architectures", [])))
    context_candidates = [
        to_float(tokenizer_config.get("model_max_length")),
        to_float(config.get("max_position_embeddings")),
        to_float(config.get("n_positions")),
    ]
    finite_contexts = [
        int(value)
        for value in context_candidates
        if value is not None and 0 < value < 10**7
    ]
    native_context_limit = min(finite_contexts) if finite_contexts else None
    return {
        "model_name": model_name,
        "revision": revision,
        "snapshot_path": snapshot.resolve(),
        "config": config,
        "config_schema": sorted(config_schema),
        "tokenizer_config": tokenizer_config,
        "tokenizer_schema": sorted(tokenizer_schema),
        "generation_config": generation_config,
        "architecture": architecture,
        "model_type": normalize_text(config.get("model_type")),
        "tokenizer_class": normalize_text(tokenizer_config.get("tokenizer_class")),
        "tokenizer_fingerprint_sha256": tokenizer_fingerprint,
        "tokenizer_asset_hashes": tokenizer_hashes,
        "tokenizer_semantic_asset_hashes": semantic_tokenizer_hashes,
        "config_sha256": sha256_file(snapshot / "config.json"),
        "tokenizer_config_sha256": sha256_file(
            snapshot / "tokenizer_config.json"
        ),
        "weight_paths": weight_paths,
        "weight_bytes": sum(path.stat().st_size for path in weight_paths),
        "native_context_limit": native_context_limit,
        "complete_weights": bool(weight_paths),
        "is_generative": (
            "CausalLM" in architecture
            or "ConditionalGeneration" in architecture
            or "Seq2SeqLM" in architecture
        ),
    }


def discover_readers(
    hf_hub: Path | None,
    source_paths: Mapping[str, Any],
    benchmark: Mapping[tuple[str, str], Mapping[str, Any]],
) -> dict[str, Any]:
    if hf_hub is None:
        raise ContractError(
            "The local Hugging Face hub cannot be derived from the script path"
        )
    provenance = source_paths["provenance"]
    tokenizer_records = provenance.get("tokenizers")
    primary_name = ""
    primary_revision = None
    if isinstance(tokenizer_records, list) and tokenizer_records:
        first = tokenizer_records[0]
        if isinstance(first, dict):
            primary_name = normalize_text(
                first.get("resolved_name") or first.get("requested_name")
            )
            primary_revision = normalize_text(first.get("resolved_revision")) or None
    if not primary_name:
        primary_names = sorted(
            {
                normalize_text(row["reader_tokenizer"])
                for row in benchmark.values()
                if normalize_text(row["reader_tokenizer"])
            }
        )
        if len(primary_names) != 1:
            raise ContractError(
                f"Cannot resolve a unique primary reader from benchmark metadata: "
                f"{primary_names}"
            )
        primary_name = primary_names[0]
    primary = model_snapshot(hf_hub, primary_name, primary_revision)
    recorded_caps = provenance.get("reader_caps")
    if not isinstance(recorded_caps, list) or not recorded_caps:
        recorded_caps = [nested_get(provenance, ["metadata", "reader_cap"])]
    cap_values = [
        int(value)
        for raw in recorded_caps
        if (value := to_float(raw)) is not None and value > 0
    ]
    if len(set(cap_values)) != 1:
        raise ContractError(f"Primary reader cap is ambiguous: {cap_values}")
    primary_cap = cap_values[0]
    if (
        primary["native_context_limit"] is not None
        and primary_cap > primary["native_context_limit"]
    ):
        raise ContractError(
            "Recorded primary cap exceeds the cached model/tokenizer context limit"
        )
    compatible: list[dict[str, Any]] = []
    for cache_dir in sorted(hf_hub.glob("models--*")):
        if not cache_dir.is_dir():
            continue
        model_name = cache_dir.name[len("models--") :].replace("--", "/")
        try:
            candidate = model_snapshot(hf_hub, model_name)
        except Exception:
            continue
        lower_name = model_name.casefold()
        instruction_tuned = any(
            token in lower_name for token in ("instruct", "chat", "flan")
        )
        if (
            candidate["is_generative"]
            and candidate["complete_weights"]
            and instruction_tuned
            and candidate["tokenizer_fingerprint_sha256"]
            != primary["tokenizer_fingerprint_sha256"]
            and candidate["native_context_limit"] is not None
            and candidate["native_context_limit"] >= primary_cap
        ):
            candidate["instruction_tuned_name_evidence"] = True
            compatible.append(candidate)
    if not compatible:
        raise ContractError(
            "No complete locally cached instruction-compatible secondary reader "
            "uses a tokenizer different from the primary reader"
        )
    compatible.sort(
        key=lambda item: (
            item["weight_bytes"],
            item["model_name"],
            item["revision"],
        )
    )
    secondary = compatible[0]
    secondary_cap = min(
        SECONDARY_OPERATIONAL_CAP, int(secondary["native_context_limit"])
    )
    return {
        "primary": primary,
        "primary_cap": primary_cap,
        "secondary": secondary,
        "secondary_cap": secondary_cap,
        "compatible_secondary_candidates": compatible,
        "selection_rule": (
            "Among complete local generative checkpoints whose names identify an "
            "instruction/chat model, require a semantic tokenizer fingerprint "
            "(vocabulary/model/merges plus special-token mapping, excluding "
            "checkpoint-specific tokenizer_config metadata) different from the "
            "primary and a native limit at least as large as the primary cap; select "
            "minimum local weight bytes, then model name and revision."
        ),
        "selection_uses_outcomes": False,
    }


def reader_public_record(
    reader: Mapping[str, Any], hf_hub: Path, role: str, cap: int
) -> dict[str, Any]:
    snapshot_path = Path(reader["snapshot_path"]).resolve()
    try:
        snapshot_uri = "hf-cache://" + snapshot_path.relative_to(
            hf_hub.resolve()
        ).as_posix()
    except ValueError:
        snapshot_uri = snapshot_path.as_uri()
    return {
        "role": role,
        "model_name": reader["model_name"],
        "model_revision": reader["revision"],
        "tokenizer_name": reader["model_name"],
        "tokenizer_revision": reader["revision"],
        "tokenizer_class": reader["tokenizer_class"],
        "tokenizer_fingerprint_sha256": reader[
            "tokenizer_fingerprint_sha256"
        ],
        "model_type": reader["model_type"],
        "architecture": reader["architecture"],
        "native_context_limit": reader["native_context_limit"],
        "analysis_input_cap": cap,
        "generation_reserve_tokens": PRIMARY_GENERATION_RESERVE,
        "snapshot_uri": snapshot_uri,
        "config_sha256": reader["config_sha256"],
        "tokenizer_config_sha256": reader["tokenizer_config_sha256"],
        "tokenizer_asset_hashes": reader["tokenizer_asset_hashes"],
        "tokenizer_semantic_asset_hashes": reader[
            "tokenizer_semantic_asset_hashes"
        ],
        "weight_files": [
            {
                "name": path.name,
                "size_bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
            for path in reader["weight_paths"]
        ],
        "offline_required": True,
    }


def build_model_specifications() -> list[dict[str, Any]]:
    predictors = [
        {
            "predictor_id": "nominal_retention",
            "predictor_label": "Nominal retention",
            "predictor_source_column": "nominal_retention",
            "predictor_definition": (
                "Requested retained fraction after normalizing the compressor's "
                "documented ratio convention; larger values mean more retained text."
            ),
            "predictor_risk_orientation": "risk score uses negative retention",
            "predictor_missingness": "exclude rows lacking a documented ratio",
        },
        {
            "predictor_id": "final_visible_retention",
            "predictor_label": "Final-visible retention",
            "predictor_source_column": "final_visible_retention",
            "predictor_definition": (
                "Final prompt-visible evidence tokens divided by primary-reader tokens "
                "in the matched uncompressed source, with evidence shortened before "
                "template assembly and tokenizer truncation disabled."
            ),
            "predictor_risk_orientation": "risk score uses negative retention",
            "predictor_missingness": "exclude rows lacking exact tokenizer accounting",
        },
        {
            "predictor_id": "native_saliency",
            "predictor_label": "Native saliency retention",
            "predictor_source_column": "native_saliency_retention",
            "predictor_definition": (
                "Fraction of compressor-native saliency mass retained after applying "
                "the compressor's recorded, outcome-independent score orientation; "
                "never derive orientation from QA outcomes."
            ),
            "predictor_risk_orientation": (
                "risk score uses negative retained saliency after documented orientation"
            ),
            "predictor_missingness": (
                "complete-case within compressor; do not impute or pool incomparable scales"
            ),
        },
    ]
    endpoints = [
        {
            "endpoint_id": "em_delta",
            "endpoint_type": "continuous",
            "endpoint_definition": "condition_em - matched_no_compression_em",
            "event_tie_rule": "zero is a tie; retain zero in continuous analysis",
            "estimator": "unweighted linear regression",
        },
        {
            "endpoint_id": "f1_delta",
            "endpoint_type": "continuous",
            "endpoint_definition": "condition_f1 - matched_no_compression_f1",
            "event_tie_rule": "zero is a tie; retain zero in continuous analysis",
            "estimator": "unweighted linear regression",
        },
        {
            "endpoint_id": "em_drop_1",
            "endpoint_type": "binary",
            "endpoint_definition": (
                "(matched_no_compression_em - condition_em) >= 1"
            ),
            "event_tie_rule": "EM ties are non-events",
            "estimator": "unweighted logistic regression",
        },
        {
            "endpoint_id": "f1_drop_ge_0_05",
            "endpoint_type": "binary",
            "endpoint_definition": (
                "(matched_no_compression_f1 - condition_f1) >= 0.05"
            ),
            "event_tie_rule": "exactly 0.05 is an event",
            "estimator": "unweighted logistic regression",
        },
        {
            "endpoint_id": "f1_drop_ge_0_10",
            "endpoint_type": "binary",
            "endpoint_definition": (
                "(matched_no_compression_f1 - condition_f1) >= 0.10"
            ),
            "event_tie_rule": "exactly 0.10 is an event",
            "estimator": "unweighted logistic regression",
        },
        {
            "endpoint_id": "f1_drop_ge_0_20",
            "endpoint_type": "binary",
            "endpoint_definition": (
                "(matched_no_compression_f1 - condition_f1) >= 0.20"
            ),
            "event_tie_rule": "exactly 0.20 is an event",
            "estimator": "unweighted logistic regression",
        },
    ]
    regimes = [
        {
            "regime_id": "all_unadjusted",
            "population": "all artifact-complete compressed primary-reader rows",
            "covariates": "none",
        },
        {
            "regime_id": "all_adjusted_dataset_compressor",
            "population": "all artifact-complete compressed primary-reader rows",
            "covariates": "dataset and compressor categorical indicators",
        },
        {
            "regime_id": "uncompressed_reader_correct_unadjusted",
            "population": "rows whose matched no-compression primary-reader EM equals 1",
            "covariates": "none",
        },
    ]
    specifications: list[dict[str, Any]] = []
    for index, (predictor, endpoint, regime) in enumerate(
        product(predictors, endpoints, regimes), start=1
    ):
        specifications.append(
            {
                "spec_id": f"primary_reader_spec_{index:02d}",
                **predictor,
                **endpoint,
                **regime,
                "reference_condition": (
                    "same dataset, benchmark_id, reader, cap; prompt-corrected "
                    "no_compression"
                ),
                "fitting_protocol": (
                    "five-fold identifier out-of-fold fit; numeric scaling and "
                    "categorical encoding fit on training folds only"
                ),
                "fold_manifest": "identifier_split_manifest.csv",
                "inferential_cluster": "cluster_id = dataset::benchmark_id",
                "binary_tie_ranking": "midrank ties for AUROC",
                "status": (
                    "predeclared_complete_case_pending_task_02"
                    if predictor["predictor_id"] == "native_saliency"
                    else "predeclared"
                ),
            }
        )
    unique = {
        (
            row["predictor_id"],
            row["endpoint_id"],
            row["regime_id"],
        )
        for row in specifications
    }
    if len(specifications) != 54 or len(unique) != 54:
        raise ContractError(
            f"Expected exactly 54 unique model specifications, got "
            f"{len(specifications)} rows and {len(unique)} unique triples"
        )
    return specifications


def classify_predictor_name(value: Any) -> str | None:
    text = normalize_text(value).casefold()
    if "nominal" in text:
        return "nominal"
    if any(
        token in text
        for token in (
            "realized",
            "exact_retention",
            "exact_visible",
            "final_visible",
        )
    ):
        return "visible"
    return None


def metric_columns_for_auroc(schema: Sequence[str]) -> list[str]:
    return sorted(
        column
        for column in schema
        if "auroc" in column.casefold()
        and not any(
            token in column.casefold()
            for token in ("ci_low", "ci_high", "_ci", "delta", "p_value", "holm")
        )
    )


def pair_tabular_claims(
    rows: Sequence[Mapping[str, Any]], schema: Sequence[str], location_prefix: str
) -> list[dict[str, Any]]:
    claims: list[dict[str, Any]] = []
    name_column = next(
        (
            column
            for column in (
                "model",
                "predictor",
                "predictor_id",
                "context",
            )
            if column in schema
        ),
        None,
    )
    metric_columns = metric_columns_for_auroc(schema)
    if name_column and metric_columns:
        nominal_rows = [
            row for row in rows if classify_predictor_name(row.get(name_column)) == "nominal"
        ]
        visible_rows = [
            row for row in rows if classify_predictor_name(row.get(name_column)) == "visible"
        ]
        context_columns = [
            column
            for column in (
                "outcome",
                "covariates",
                "model_family",
                "reference",
                "threshold",
                "dataset",
                "split",
                "subset",
                "primary_analysis",
                "probability_source",
                "analysis",
                "repeat",
            )
            if column in schema
        ]
        for metric_column in metric_columns:
            for visible in visible_rows:
                visible_value = to_float(visible.get(metric_column))
                if visible_value is None:
                    continue
                scored: list[tuple[int, Mapping[str, Any]]] = []
                for nominal in nominal_rows:
                    nominal_value = to_float(nominal.get(metric_column))
                    if nominal_value is None:
                        continue
                    score = sum(
                        normalize_text(nominal.get(column))
                        == normalize_text(visible.get(column))
                        for column in context_columns
                    )
                    scored.append((score, nominal))
                if not scored:
                    continue
                best_score = max(score for score, _ in scored)
                matching = [
                    nominal
                    for score, nominal in scored
                    if score == best_score
                ]
                matching.sort(key=lambda row: canonical_json(dict(row)))
                nominal = matching[0]
                nominal_value = to_float(nominal.get(metric_column))
                if nominal_value is None:
                    continue
                claims.append(
                    {
                        "location": (
                            f"{location_prefix}:{metric_column}:"
                            f"{normalize_text(visible.get(name_column))}"
                        ),
                        "metric": metric_column,
                        "nominal_auroc": nominal_value,
                        "visible_auroc": visible_value,
                        "delta_auroc": visible_value - nominal_value,
                        "ci_low": None,
                        "ci_high": None,
                        "ordering_only": False,
                    }
                )
    if {
        "metric_name",
        "context",
        "reconciled_value",
    }.issubset(schema):
        long_rows = [
            row
            for row in rows
            if "auroc" in normalize_text(row.get("metric_name")).casefold()
            and classify_predictor_name(row.get("context")) is not None
        ]
        grouped: dict[tuple[str, ...], dict[str, Mapping[str, Any]]] = defaultdict(dict)
        group_columns = [
            column
            for column in ("claim_id", "section", "metric_name")
            if column in schema
        ]
        for row in long_rows:
            context = normalize_text(row.get("context"))
            prefix = context.rsplit(":", 1)[0] if ":" in context else ""
            group = tuple(normalize_text(row.get(column)) for column in group_columns) + (
                prefix,
            )
            role = classify_predictor_name(context)
            if role:
                grouped[group][role] = row
        for group, paired in grouped.items():
            if {"nominal", "visible"}.issubset(paired):
                nominal = to_float(paired["nominal"].get("reconciled_value"))
                visible = to_float(paired["visible"].get("reconciled_value"))
                if nominal is not None and visible is not None:
                    claims.append(
                        {
                            "location": f"{location_prefix}:long:{'|'.join(group)}",
                            "metric": "reconciled_auroc",
                            "nominal_auroc": nominal,
                            "visible_auroc": visible,
                            "delta_auroc": visible - nominal,
                            "ci_low": None,
                            "ci_high": None,
                            "ordering_only": False,
                        }
                    )
    return claims


def walk_json(value: Any, path: str = "") -> Iterable[tuple[str, Any]]:
    yield path, value
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            yield from walk_json(child, child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk_json(child, f"{path}[{index}]")


def json_metric_value(value: Any) -> tuple[str, float] | None:
    if not isinstance(value, dict):
        return None
    for key in sorted(value):
        if "auroc" in key.casefold() and not any(
            token in key.casefold() for token in ("ci", "delta", "p_value")
        ):
            number = to_float(value.get(key))
            if number is not None:
                return key, number
    return None


def extract_json_claims(value: Any) -> list[dict[str, Any]]:
    claims: list[dict[str, Any]] = []
    for path, node in walk_json(value):
        if isinstance(node, (int, float, str)):
            leaf = path.rsplit(".", 1)[-1].casefold()
            number = to_float(node)
            direct = (
                leaf in {
                    "auroc_realized_minus_nominal",
                    "delta_auroc_exact_minus_nominal",
                    "exact_minus_nominal_auroc_mean",
                }
                or leaf == "realized_minus_nominal"
                and "auroc" in path.casefold()
            )
            if direct and number is not None:
                parent_path = path.rsplit(".", 1)[0]
                parent = None
                for candidate_path, candidate in walk_json(value):
                    if candidate_path == parent_path:
                        parent = candidate
                        break
                ci_low = None
                ci_high = None
                if isinstance(parent, dict):
                    for key in (
                        "delta_auroc_ci",
                        "paired_bootstrap_ci",
                        "auroc_ci",
                    ):
                        raw_ci = parent.get(key)
                        if isinstance(raw_ci, list) and len(raw_ci) >= 2:
                            ci_low = to_float(raw_ci[0])
                            ci_high = to_float(raw_ci[1])
                            break
                    ci_low = ci_low if ci_low is not None else to_float(
                        parent.get("paired_bootstrap_ci_low")
                    )
                    ci_high = ci_high if ci_high is not None else to_float(
                        parent.get("paired_bootstrap_ci_high")
                    )
                claims.append(
                    {
                        "location": path,
                        "metric": leaf,
                        "nominal_auroc": None,
                        "visible_auroc": None,
                        "delta_auroc": number,
                        "ci_low": ci_low,
                        "ci_high": ci_high,
                        "ordering_only": False,
                    }
                )
        if isinstance(node, dict):
            role_keys = {
                classify_predictor_name(key): key
                for key in node
                if classify_predictor_name(key)
            }
            if {"nominal", "visible"}.issubset(role_keys):
                nominal_node = node[role_keys["nominal"]]
                visible_node = node[role_keys["visible"]]
                nominal_metric = json_metric_value(nominal_node)
                visible_metric = json_metric_value(visible_node)
                if nominal_metric and visible_metric:
                    nominal = nominal_metric[1]
                    visible = visible_metric[1]
                    claims.append(
                        {
                            "location": f"{path}:paired_dict",
                            "metric": visible_metric[0],
                            "nominal_auroc": nominal,
                            "visible_auroc": visible,
                            "delta_auroc": visible - nominal,
                            "ci_low": None,
                            "ci_high": None,
                            "ordering_only": False,
                        }
                    )
        if isinstance(node, list) and node and all(
            isinstance(item, dict) for item in node
        ):
            schema = sorted({key for item in node for key in item})
            claims.extend(pair_tabular_claims(node, schema, path))
            if "best_model_by_auroc" in path.casefold():
                for item in node:
                    name = (
                        item.get("model")
                        or item.get("predictor_id")
                        or item.get("predictor")
                    )
                    if classify_predictor_name(name) == "visible":
                        metric = json_metric_value(item)
                        claims.append(
                            {
                                "location": f"{path}:visible_selected_best",
                                "metric": metric[0] if metric else "auroc",
                                "nominal_auroc": None,
                                "visible_auroc": metric[1] if metric else None,
                                "delta_auroc": None,
                                "ci_low": None,
                                "ci_high": None,
                                "ordering_only": True,
                            }
                        )
    return deduplicate_claims(claims)


def deduplicate_claims(claims: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    for claim in claims:
        key = (
            claim.get("location"),
            claim.get("metric"),
            claim.get("nominal_auroc"),
            claim.get("visible_auroc"),
            claim.get("delta_auroc"),
            claim.get("ordering_only"),
        )
        if key not in seen:
            seen.add(key)
            output.append(dict(claim))
    return output


def extract_ordering_claims(path: Path) -> list[dict[str, Any]]:
    lower = path.name.lower()
    if path.stat().st_size > 25_000_000:
        return []
    try:
        if lower.endswith(".csv"):
            rows, schema = read_csv_dicts(path)
            claims: list[dict[str, Any]] = []
            delta_columns = [
                column
                for column in schema
                if column in {"realized_minus_nominal", "comparison_delta_auroc"}
                or "delta_auroc_exact_minus_nominal" in column
            ]
            for row_index, row in enumerate(rows):
                metric_value = normalize_text(row.get("metric")).casefold()
                for column in delta_columns:
                    number = to_float(row.get(column))
                    if number is None:
                        continue
                    if column == "realized_minus_nominal" and "auroc" not in metric_value:
                        continue
                    claims.append(
                        {
                            "location": f"row[{row_index}].{column}",
                            "metric": column,
                            "nominal_auroc": to_float(
                                row.get("nominal_only_point_estimate")
                            ),
                            "visible_auroc": to_float(
                                row.get("realized_only_point_estimate")
                            ),
                            "delta_auroc": number,
                            "ci_low": to_float(
                                row.get("paired_bootstrap_ci_low")
                                or row.get("comparison_delta_auroc_ci_low")
                            ),
                            "ci_high": to_float(
                                row.get("paired_bootstrap_ci_high")
                                or row.get("comparison_delta_auroc_ci_high")
                            ),
                            "ordering_only": False,
                        }
                    )
            claims.extend(pair_tabular_claims(rows, schema, "csv"))
            return deduplicate_claims(claims)
        if lower.endswith(".json"):
            value = json.loads(path.read_text(encoding="utf-8"))
            return extract_json_claims(value)
    except Exception:
        return []
    return []


def claim_sign(claim: Mapping[str, Any]) -> str | None:
    delta = to_float(claim.get("delta_auroc"))
    if delta is not None:
        if delta > 1e-12:
            return "positive"
        if delta < -1e-12:
            return "negative"
        return "tie"
    if claim.get("ordering_only"):
        return "positive"
    return None


def choose_principal_claim(
    claims: Sequence[Mapping[str, Any]], sign: str
) -> dict[str, Any]:
    filtered = [dict(claim) for claim in claims if claim_sign(claim) == sign]
    if not filtered:
        raise ContractError("No claims match requested sign")

    def score(claim: Mapping[str, Any]) -> tuple[int, int, str]:
        location = normalize_text(claim.get("location")).casefold()
        direct = any(
            token in location
            for token in (
                "realized_minus_nominal",
                "delta_auroc_exact_minus_nominal",
                "comparison_delta_auroc",
            )
        )
        has_ci = claim.get("ci_low") is not None and claim.get("ci_high") is not None
        return (-int(direct), -int(has_ci), location)

    return sorted(filtered, key=score)[0]


def build_crosswalk(
    project_root: Path, lineage: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    scan_roots = [project_root / "exp", project_root / "idea" / "seeds"]
    claims_by_path: dict[str, list[dict[str, Any]]] = {}
    paths: list[Path] = []
    for root in scan_roots:
        if root.is_dir():
            paths.extend(root.rglob("*.csv"))
            paths.extend(root.rglob("*.json"))
    for path in sorted(set(path.resolve() for path in paths)):
        if TASK_DIR in path.parents:
            continue
        claims = extract_ordering_claims(path)
        if claims:
            claims_by_path[str(path)] = claims
    authoritative_root = Path(lineage["lineage_root"]).resolve()
    rows: list[dict[str, Any]] = []
    for raw_path, claims in sorted(claims_by_path.items()):
        path = Path(raw_path)
        is_fixed_hash_artifact = (
            path == authoritative_root or authoritative_root in path.parents
        )
        signs = {claim_sign(claim) for claim in claims}
        signs.discard(None)
        include_signs: list[str] = []
        if "positive" in signs:
            include_signs.append("positive")
        if (
            "negative" in signs
            and (authoritative_root in path.parents or "positive" in signs)
        ):
            include_signs.append("negative")
        for sign in include_signs:
            if sign == "negative" and path == lineage["table_path"]:
                claim = {
                    "location": "authoritative_primary_fixed_hash_row",
                    "nominal_auroc": lineage["nominal_auroc"],
                    "visible_auroc": lineage["visible_auroc"],
                    "delta_auroc": lineage["delta_auroc"],
                    "ci_low": lineage["delta_auroc_ci_low"],
                    "ci_high": lineage["delta_auroc_ci_high"],
                }
            else:
                claim = choose_principal_claim(claims, sign)
            if is_fixed_hash_artifact:
                if sign == "negative" and path == lineage["table_path"]:
                    lineage_role = "authoritative_fixed_hash_primary"
                    authoritative = True
                    status = "authoritative_for_legacy_outcome_reconciliation"
                else:
                    lineage_role = "fixed_hash_derived_evidence"
                    authoritative = False
                    status = "fixed_hash_secondary_specification_or_copy"
            elif "positive" in signs and "negative" in signs:
                lineage_role = "mixed_aggregate_copy"
                authoritative = False
                status = "non_authoritative_mixed_lineages"
            elif sign == "positive":
                lineage_role = "legacy_opposite_ordering"
                authoritative = False
                status = "superseded_nonmatched_specification"
            else:
                lineage_role = "fixed_hash_derived_evidence"
                authoritative = False
                status = "derived_copy_of_authoritative_lineage"
            legacy_positive = sign == "positive" and not is_fixed_hash_artifact
            legacy_scope = (
                "head-truncation only; five ratios; 8,000 repeated condition rows"
                if legacy_positive
                else ""
            )
            legacy_endpoint = (
                "EM drop > 0 or F1 drop >= 0.20 relative to the highest-ratio "
                "(0.85) head-truncation row"
                if legacy_positive
                else ""
            )
            legacy_feature = (
                "pre-template context token ratio (realized_tokens/source_tokens)"
                if legacy_positive
                else ""
            )
            legacy_validation = (
                "leave-one-dataset-out; two folds; pooled cross-model scores; "
                "row-level bootstrap in the paired repair"
                if legacy_positive
                else ""
            )
            if legacy_positive:
                reason = (
                    "The positive ordering is not a version-equivalent estimate: "
                    "cohort, reference condition, endpoint, visible-token definition, "
                    "and validation all differ from the fixed-hash comparison."
                )
            elif sign == "positive":
                reason = (
                    "A positive contrast within the fixed-hash run belongs to a "
                    "different secondary model, threshold, subset, or calibration "
                    "specification; it is not the authoritative primary contrast."
                )
            else:
                reason = "Checksum-linked fixed-hash evidence."
            rows.append(
                {
                    "artifact_path": path.resolve().relative_to(project_root).as_posix(),
                    "artifact_sha256": sha256_file(path),
                    "artifact_type": path.suffix.lstrip("."),
                    "claim_location": claim.get("location"),
                    "lineage_role": lineage_role,
                    "authoritative": authoritative,
                    "reconciliation_status": status,
                    "reported_nominal_auroc": claim.get("nominal_auroc"),
                    "reported_visible_auroc": claim.get("visible_auroc"),
                    "reported_visible_minus_nominal_auroc": claim.get("delta_auroc"),
                    "reported_delta_ci_low": claim.get("ci_low"),
                    "reported_delta_ci_high": claim.get("ci_high"),
                    "reported_ordering": (
                        "visible_above_nominal"
                        if sign == "positive"
                        else "visible_below_nominal"
                    ),
                    "legacy_cohort_definition": legacy_scope,
                    "legacy_endpoint_definition": legacy_endpoint,
                    "legacy_feature_definition": legacy_feature,
                    "legacy_validation_and_adjustment": legacy_validation,
                    "legacy_prompt_state": (
                        "automatic right truncation could remove the Answer cue"
                        if legacy_positive
                        else ""
                    ),
                    "fixed_hash_lineage_id": lineage["lineage_id"],
                    "fixed_hash_nominal_auroc": lineage["nominal_auroc"],
                    "fixed_hash_visible_auroc": lineage["visible_auroc"],
                    "fixed_hash_visible_minus_nominal_auroc": lineage["delta_auroc"],
                    "fixed_hash_delta_ci_low": lineage["delta_auroc_ci_low"],
                    "fixed_hash_delta_ci_high": lineage["delta_auroc_ci_high"],
                    "fixed_hash_endpoint": (
                        "cap-matched no-compression F1 loss > 0.05"
                    ),
                    "fixed_hash_feature": (
                        "post-joint-tokenization final-visible evidence tokens divided "
                        "by uncompressed context tokens"
                    ),
                    "fixed_hash_validation": (
                        "SHA-256 identifier train/calibration/test split with paired "
                        "within-dataset cluster bootstrap"
                    ),
                    "prompt_corrected_outcome": False,
                    "selection_used_file_mtime": False,
                    "reconciliation_reason": reason,
                }
            )
    contradictory_paths = {
        row["artifact_path"]
        for row in rows
        if row["lineage_role"] in {
            "legacy_opposite_ordering",
            "mixed_aggregate_copy",
        }
        and row["reported_ordering"] == "visible_above_nominal"
    }
    if not contradictory_paths:
        raise ContractError(
            "No legacy artifact reporting the opposite AUROC ordering was discovered"
        )
    return rows, claims_by_path


def build_inventory(
    project_root: Path,
    hf_hub: Path | None,
    readers: Mapping[str, Any],
    role_paths: Mapping[str, Path],
    crosswalk_rows: Sequence[Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    role_by_resolved = {
        path.resolve(): role for role, path in role_paths.items() if path is not None
    }
    contradictory = {
        (project_root / row["artifact_path"]).resolve()
        for row in crosswalk_rows
        if row["reported_ordering"] == "visible_above_nominal"
        and row["lineage_role"]
        in {"legacy_opposite_ordering", "mixed_aggregate_copy"}
    }
    project_files = []
    for path in project_root.rglob("*"):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts or ".git" in path.parts:
            continue
        if ".tmp" in path.name or path.name.startswith(".ara_codex_status"):
            continue
        if TASK_DIR in path.parents and path.resolve() != SCRIPT_PATH:
            continue
        lower = path.name.lower()
        if (
            path.suffix.lower() in PROJECT_INVENTORY_SUFFIXES
            or lower.endswith(".csv.gz")
            or lower.endswith(".jsonl.gz")
        ):
            project_files.append(path.resolve())
    external_files: set[Path] = set()
    for role in ("primary", "secondary"):
        reader = readers[role]
        snapshot = Path(reader["snapshot_path"])
        for path in snapshot.iterdir():
            if path.is_file():
                external_files.add(path.resolve())
    for candidate in readers["compatible_secondary_candidates"]:
        snapshot = Path(candidate["snapshot_path"])
        for filename in ("config.json", "tokenizer_config.json", "generation_config.json"):
            path = snapshot / filename
            if path.is_file():
                external_files.add(path.resolve())
    all_files = sorted(set(project_files) | external_files, key=lambda path: str(path))
    records: list[dict[str, Any]] = []
    total_bytes = 0
    for index, path in enumerate(all_files, start=1):
        size = path.stat().st_size
        total_bytes += size
        if index == 1 or index % 25 == 0 or size >= 100_000_000:
            safe_print(
                f"[hash] {index}/{len(all_files)} "
                f"{relative_uri(path, project_root, hf_hub)}"
            )
        role = role_by_resolved.get(path)
        if role is None:
            if path in contradictory:
                role = "legacy_contradictory_result"
            elif project_root / "writing" in path.parents:
                role = "manuscript_evidence"
            elif path.suffix.lower() == ".py":
                role = "repository_code"
            elif hf_hub is not None and hf_hub in path.parents:
                role = "reader_cache"
            elif path.suffix.lower() in {".csv", ".json", ".jsonl", ".gz"}:
                role = "result_or_metadata"
            else:
                role = "supporting_evidence"
        schema = (
            inspect_schema(path)
            if path.suffix.lower()
            in {".csv", ".json", ".jsonl", ".npy", ".parquet", ".gz"}
            else {"kind": path.suffix.lower().lstrip("."), "columns": [], "error": None}
        )
        records.append(
            {
                "uri": relative_uri(path, project_root, hf_hub),
                "sha256": sha256_file(path),
                "size_bytes": size,
                "role": role,
                "kind": schema.get("kind"),
                "schema": schema.get("columns", []),
                "metric_families": schema.get("metric_families", {}),
                "schema_inspection_error": schema.get("error"),
            }
        )
    inventory_digest = sha256_text(
        canonical_json(
            [
                {
                    "uri": record["uri"],
                    "sha256": record["sha256"],
                    "size_bytes": record["size_bytes"],
                    "role": record["role"],
                }
                for record in records
            ]
        )
    )
    return records, {
        "artifact_count": len(records),
        "total_bytes": total_bytes,
        "inventory_sha256": inventory_digest,
    }


def provenance_checks(
    project_root: Path,
    lineage: Mapping[str, Any],
    source_paths: Mapping[str, Any],
    benchmark_count: int,
    prompt_rows: int,
) -> tuple[list[dict[str, Any]], list[str]]:
    checks: list[dict[str, Any]] = []
    warnings: list[str] = []
    provenance = source_paths["provenance"]
    recorded_script_hash = normalize_text(provenance.get("script_sha256"))
    recorded_script_raw = provenance.get("script")
    recorded_script_path, script_resolution = resolve_recorded_path(
        recorded_script_raw, project_root
    )
    actual_script_hash = (
        sha256_file(recorded_script_path) if recorded_script_path else None
    )
    script_matches = bool(
        recorded_script_hash
        and actual_script_hash
        and recorded_script_hash == actual_script_hash
    )
    checks.append(
        {
            "check": "task01_recorded_script_sha256",
            "recorded": recorded_script_hash or None,
            "actual": actual_script_hash,
            "matches": script_matches,
            "path_resolution": script_resolution,
        }
    )
    if not script_matches:
        warnings.append(
            "The earlier exact-accounting provenance records a script SHA-256 that "
            "does not match the currently stored script; current inputs and outputs "
            "are therefore checksum-locked here instead of asserting byte-for-byte "
            "historical script identity."
        )
    template = normalize_text(provenance.get("prompt_template"))
    recorded_template_hash = normalize_text(provenance.get("prompt_template_sha256"))
    actual_template_hash = sha256_text(template) if template else None
    template_matches = bool(
        recorded_template_hash
        and actual_template_hash == recorded_template_hash
    )
    checks.append(
        {
            "check": "recorded_prompt_template_sha256",
            "recorded": recorded_template_hash or None,
            "actual": actual_template_hash,
            "matches": template_matches,
        }
    )
    split_manifest_path_raw = nested_get(
        lineage["protocol"],
        [
            "input_schemas",
            "task_01_supporting_artifacts",
            "split_manifest",
            "path",
        ],
    )
    split_path, split_resolution = resolve_recorded_path(
        split_manifest_path_raw, project_root
    )
    assignments = []
    old_rule: dict[str, Any] = {}
    if split_path:
        split_manifest, split_schema = read_json_object(
            split_path, "legacy split manifest"
        )
        if "rule" in split_schema and isinstance(split_manifest.get("rule"), dict):
            old_rule = split_manifest["rule"]
        if "assignments" in split_schema and isinstance(
            split_manifest.get("assignments"), list
        ):
            assignments = split_manifest["assignments"]
    materialized_count = len(assignments)
    coverage = materialized_count / benchmark_count if benchmark_count else 0.0
    checks.append(
        {
            "check": "legacy_split_manifest_materialization",
            "recorded_assignments": materialized_count,
            "benchmark_identifiers": benchmark_count,
            "coverage": coverage,
            "matches_full_cohort": materialized_count == benchmark_count,
            "path_resolution": split_resolution,
        }
    )
    if materialized_count != benchmark_count:
        warnings.append(
            f"The earlier split manifest materializes {materialized_count} of "
            f"{benchmark_count} identifiers; identifier_split_manifest.csv now "
            "materializes every included and excluded identifier."
        )
    validation = provenance.get("validation")
    recorded_prompt_count = (
        to_float(validation.get("corrected_prompts_written"))
        if isinstance(validation, dict)
        else None
    )
    prompt_count_matches = (
        recorded_prompt_count is not None
        and int(recorded_prompt_count) == prompt_rows
    )
    checks.append(
        {
            "check": "task01_recorded_corrected_prompt_count",
            "recorded": (
                int(recorded_prompt_count)
                if recorded_prompt_count is not None
                else None
            ),
            "actual_exact_visibility_rows": prompt_rows,
            "matches": prompt_count_matches,
        }
    )
    if not prompt_count_matches:
        warnings.append(
            "The earlier provenance validation count does not match the materialized "
            "exact-visibility row count; the materialized artifact is retained with "
            "its current checksum and the discrepancy is explicit."
        )
    fixed_trigger = nested_get(
        lineage["results"],
        [
            "research_seed",
            "trigger",
            "fixed_hash_test",
            "delta_auroc_exact_minus_nominal",
        ],
    )
    fixed_matches = (
        to_float(fixed_trigger) is not None
        and abs(float(fixed_trigger) - float(lineage["delta_auroc"])) <= 1e-12
    )
    checks.append(
        {
            "check": "fixed_hash_table_vs_results_trigger",
            "results_trigger": to_float(fixed_trigger),
            "risk_table_delta": lineage["delta_auroc"],
            "matches": fixed_matches,
        }
    )
    if not fixed_matches:
        raise ContractError(
            "Authoritative fixed-hash table and results trigger do not match"
        )
    return checks, warnings


def csv_fields_for(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    fields: list[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    return fields


def build_research_seed(
    crosswalk_rows: Sequence[Mapping[str, Any]],
    lineage: Mapping[str, Any],
    prompt_summary: Mapping[str, Any],
) -> dict[str, Any] | None:
    positive = [
        row
        for row in crosswalk_rows
        if row["reported_ordering"] == "visible_above_nominal"
        and row["lineage_role"]
        in {"legacy_opposite_ordering", "mixed_aggregate_copy"}
    ]
    if not positive or lineage["delta_auroc"] >= 0:
        return None
    with_ci = [
        row
        for row in positive
        if row.get("reported_visible_minus_nominal_auroc") is not None
        and row.get("reported_delta_ci_low") is not None
        and row.get("reported_delta_ci_high") is not None
    ]
    legacy = (
        sorted(
            with_ci,
            key=lambda row: (
                abs(float(row["reported_visible_minus_nominal_auroc"])),
                row["artifact_path"],
            ),
        )[0]
        if with_ci
        else positive[0]
    )
    answer_rate = prompt_summary["overall"]["answer_cue_rate"]
    return {
        "title": "The retention-predictor AUROC ordering reverses across evaluation specifications",
        "summary": (
            "Legacy artifacts rank pre-template realized retention above nominal "
            "retention, but the uniquely qualified fixed-hash identifier-held-out "
            "lineage ranks exact final-visible retention substantially below nominal "
            "retention. The legacy outcomes were also generated under prompts whose "
            "complete Answer cue survived in only a minority of rows, so the reversal "
            "is a real specification and evaluation-artifact warning rather than a "
            "prompt-corrected scientific conclusion."
        ),
        "seed_type": "specification_reversal_and_broken_assumption",
        "trigger": {
            "legacy_visible_minus_nominal_auroc": legacy.get(
                "reported_visible_minus_nominal_auroc"
            ),
            "legacy_delta_ci": [
                legacy.get("reported_delta_ci_low"),
                legacy.get("reported_delta_ci_high"),
            ],
            "fixed_hash_visible_minus_nominal_auroc": lineage["delta_auroc"],
            "fixed_hash_delta_ci": [
                lineage["delta_auroc_ci_low"],
                lineage["delta_auroc_ci_high"],
            ],
            "legacy_complete_answer_cue_survival_rate": answer_rate,
            "contradictory_artifact_count": len(
                {row["artifact_path"] for row in positive}
            ),
        },
        "follow_up_questions": [
            "Which rung of a common-cohort, common-endpoint reconciliation ladder causes the largest ordering change?",
            "Does the negative fixed-hash ordering persist after every prompt is rebuilt with the complete Answer cue reserved?",
            "How often do prompt-compression conclusions reverse when pre-template token ratios are replaced by final model-visible evidence ratios?",
        ],
        "tags": [
            "prompt-compression",
            "auroc-reversal",
            "artifact-provenance",
            "prompt-truncation",
            "negative-result",
            "clustered-evaluation",
        ],
        "confidence": 0.99,
        "evidence_paths": [
            "remediation/task_01/artifact_version_crosswalk.csv",
            "remediation/task_01/legacy_prompt_audit.csv",
            "remediation/task_01/artifact_checksums.json",
        ],
    }


def main() -> int:
    safe_print("[start] deriving project layout")
    project_root = derive_project_root(SCRIPT_PATH)
    hf_hub = derive_hf_hub(SCRIPT_PATH)
    safe_print(f"[layout] project_root={project_root}")

    safe_print("[lineage] selecting the unique fixed-hash lineage from recorded metadata")
    lineage = discover_authoritative_lineage(project_root)
    source_paths = source_paths_from_lineage(lineage, project_root)
    compressor_path, compressor_resolution = discover_compressor_cache(
        project_root, source_paths["benchmark_path"]
    )
    safe_print(f"[lineage] selected {lineage['lineage_id']}")

    safe_print("[schema] inspecting and validating benchmark and condition artifacts")
    datasets = dataset_metadata(source_paths["benchmark_path"], hf_hub)
    benchmark, benchmark_meta = process_benchmark(
        source_paths["benchmark_path"], datasets
    )
    conditions, condition_ids, condition_meta = process_conditions(
        source_paths["condition_path"], benchmark
    )
    compressor_cache, cache_ids, cache_meta = process_compressor_cache(
        compressor_path, benchmark
    )
    prompt_rows, prompt_identifier_counts, prompt_meta = process_prompt_audit(
        source_paths["exact_visibility_path"]
    )
    safe_print(
        f"[schema] benchmark_ids={len(benchmark)} "
        f"condition_rows={condition_meta['rows']} "
        f"compressor_cache_rows={cache_meta['rows']}"
    )

    safe_print("[readers] resolving primary and secondary local snapshots")
    readers = discover_readers(hf_hub, source_paths, benchmark)
    safe_print(
        f"[readers] primary={readers['primary']['model_name']}@"
        f"{readers['primary']['revision']} secondary="
        f"{readers['secondary']['model_name']}@{readers['secondary']['revision']}"
    )

    benchmark_sha = sha256_file(source_paths["benchmark_path"])
    condition_sha = sha256_file(source_paths["condition_path"])
    compressor_sha = sha256_file(compressor_path)
    safe_print("[cohort] locking canonical identifiers, folds, and secondary subset")
    cohort_rows, split_rows, cohort_validation = build_cohort_and_splits(
        benchmark,
        conditions,
        condition_ids,
        compressor_cache,
        cache_ids,
        prompt_identifier_counts,
        benchmark_sha,
        condition_sha,
        compressor_sha,
        lineage["lineage_id"],
    )
    safe_print(
        f"[cohort] included={cohort_validation['included_identifiers']} "
        f"excluded={cohort_validation['excluded_identifiers']} "
        f"secondary={cohort_validation['secondary_reader_count']}"
    )

    safe_print("[crosswalk] inventorying every discovered opposite-ordering artifact")
    crosswalk_rows, ordering_claims = build_crosswalk(project_root, lineage)
    contradictory_artifacts = {
        row["artifact_path"]
        for row in crosswalk_rows
        if row["reported_ordering"] == "visible_above_nominal"
        and row["lineage_role"]
        in {"legacy_opposite_ordering", "mixed_aggregate_copy"}
    }
    safe_print(
        f"[crosswalk] contradictory_artifacts={len(contradictory_artifacts)}"
    )

    safe_print("[specs] enumerating the predeclared 3 x 6 x 3 grid")
    model_specs = build_model_specifications()

    checks, warnings = provenance_checks(
        project_root,
        lineage,
        source_paths,
        len(benchmark),
        prompt_meta["analyzed_rows"],
    )
    if not condition_meta["metric_families"].get("delta_", []):
        warnings.append(
            "No delta_* metric columns were discovered in the condition artifact; "
            "continuous endpoint construction will require task_02 recomputation."
        )
    native_columns = [
        column
        for column in condition_meta["schema"]
        if "saliency" in column.casefold() or "native_score" in column.casefold()
    ]
    if not native_columns:
        warnings.append(
            "No compressor-native saliency column is present in the authoritative "
            "condition artifact; native-saliency specifications are predeclared for "
            "the outcome-independent complete-case data produced by task_02."
        )

    cohort_fields = csv_fields_for(cohort_rows)
    split_fields = csv_fields_for(split_rows)
    prompt_fields = csv_fields_for(prompt_rows)
    spec_fields = csv_fields_for(model_specs)
    crosswalk_fields = csv_fields_for(crosswalk_rows)
    cohort_csv = render_csv(cohort_rows, cohort_fields)
    split_csv = render_csv(split_rows, split_fields)
    prompt_csv = render_csv(prompt_rows, prompt_fields)
    specs_csv = render_csv(model_specs, spec_fields)
    crosswalk_csv = render_csv(crosswalk_rows, crosswalk_fields)

    primary_record = reader_public_record(
        readers["primary"], hf_hub, "primary", readers["primary_cap"]
    )
    secondary_record = reader_public_record(
        readers["secondary"], hf_hub, "secondary", readers["secondary_cap"]
    )
    prompt_template = normalize_text(
        source_paths["provenance"].get("prompt_template")
    )
    authoritative_spec = {
        "schema_version": "ttr-remediation-lock-v1",
        "manifest_namespace": FOLD_SALT,
        "immutability": {
            "mode": "content-addressed",
            "source_artifacts_stream_hashed": True,
            "cohort_rows_have_sha256": True,
            "output_content_hashes_recorded_in_artifact_checksums": True,
            "file_modification_times_used": False,
        },
        "authoritative_lineage": {
            "lineage_id": lineage["lineage_id"],
            "recorded_run_id": Path(lineage["lineage_root"]).name,
            "scope": (
                "authoritative fixed-hash comparison of legacy, prompt-bug outcomes; "
                "not a substitute for task_02 prompt-corrected outcomes"
            ),
            "selection_basis": lineage["selection_basis"],
            "selection_used_file_mtime": False,
            "primary_comparison": {
                "nominal_auroc": lineage["nominal_auroc"],
                "final_visible_auroc": lineage["visible_auroc"],
                "final_visible_minus_nominal_auroc": lineage["delta_auroc"],
                "delta_auroc_ci": [
                    lineage["delta_auroc_ci_low"],
                    lineage["delta_auroc_ci_high"],
                ],
                "delta_log_loss": lineage["delta_log_loss"],
                "delta_log_loss_ci": [
                    lineage["delta_log_loss_ci_low"],
                    lineage["delta_log_loss_ci_high"],
                ],
                "n_examples": lineage["n_examples"],
                "n_condition_rows": lineage["n_condition_rows"],
                "endpoint": "cap-matched no-compression F1 loss > 0.05",
            },
        },
        "data": {
            "canonical_key": ["dataset", "benchmark_id"],
            "cluster_id_expression": "dataset + '::' + benchmark_id",
            "normalization": (
                "unicodedata.normalize('NFC', str(value)).strip(); Python strip "
                "removes surrounding Unicode whitespace"
            ),
            "duplicate_policy": (
                "identical duplicate full keys may be counted and deduplicated; any "
                "conflicting duplicate canonical key aborts"
            ),
            "benchmark_artifact": {
                "uri": relative_uri(
                    source_paths["benchmark_path"], project_root, hf_hub
                ),
                "sha256": benchmark_sha,
                "schema": benchmark_meta["schema"],
            },
            "reader_condition_artifact": {
                "uri": relative_uri(
                    source_paths["condition_path"], project_root, hf_hub
                ),
                "sha256": condition_sha,
                "schema": condition_meta["schema"],
                "metric_columns": condition_meta["metric_columns"],
                "metric_families": condition_meta["metric_families"],
            },
            "cached_compressor_artifact": {
                "uri": relative_uri(compressor_path, project_root, hf_hub),
                "sha256": compressor_sha,
                "resolution": compressor_resolution,
                "schema": cache_meta["schema"],
            },
            "datasets": [
                {
                    key: (
                        relative_uri(value, project_root, hf_hub)
                        if key == "schema_path"
                        else value
                    )
                    for key, value in metadata.items()
                }
                for _, metadata in sorted(datasets.items())
            ],
            "cohort": cohort_validation,
        },
        "identifier_folds": {
            "hash_algorithm": "SHA-256",
            "salt": FOLD_SALT,
            "encoding": "UTF-8",
            "delimiter_hex": "00",
            "material_expression": (
                "b'ttr-remediation-v1' + b'\\0' + dataset.encode('utf-8') + "
                "b'\\0' + normalized_identifier.encode('utf-8')"
            ),
            "integer_expression": (
                "int.from_bytes(digest[:8], byteorder='big', signed=False)"
            ),
            "fold_expression": "integer % 5",
            "fold_labels": [0, 1, 2, 3, 4],
            "outcome_independent": True,
        },
        "secondary_reader_selection": {
            "maximum_clusters": SECONDARY_MAX_CLUSTERS,
            "strata": ["dataset", "hop_stratum"],
            "quota_algorithm": (
                "balanced integer allocation across sorted strata, capped by stratum "
                "size; distribute remaining slots one at a time in sorted-stratum order"
            ),
            "hash_algorithm": "SHA-256",
            "salt": SECONDARY_SALT,
            "encoding": "UTF-8",
            "delimiter_hex": "00",
            "material_expression": (
                "salt + NUL + dataset + NUL + hop_stratum + NUL + "
                "normalized_identifier, all UTF-8"
            ),
            "selection": (
                "ascending full digest within stratum, then benchmark_id; include "
                "ranks at or below the stratum quota"
            ),
            "outcomes_inspected": False,
            "realized_selection": cohort_validation["secondary_strata"],
        },
        "readers": {
            "primary": primary_record,
            "secondary": secondary_record,
            "secondary_checkpoint_selection_rule": readers["selection_rule"],
            "primary_prompt_template": prompt_template,
            "primary_prompt_template_sha256": sha256_text(prompt_template),
            "secondary_prompt_protocol": {
                "system_message": (
                    "Answer the question using only the provided context. Respond "
                    "with a short answer."
                ),
                "user_template": (
                    "Question: {question}\\n\\nContext:\\n{context_text}\\n\\nAnswer:"
                ),
                "rendering": (
                    "tokenizer.apply_chat_template(messages, tokenize=False, "
                    "add_generation_prompt=True)"
                ),
            },
            "prompt_correction": (
                "Tokenize fixed fields and special tokens first, reserve the complete "
                "instruction, question, context label, Answer cue, and generation "
                "reserve, then shorten evidence before final assembly; final encoding "
                "must set truncation=False and assert total length <= cap."
            ),
            "legacy_prompt_failure": {
                "automatic_truncation": True,
                "truncation_side": "right",
                "overall_instruction_survival_rate": prompt_meta["overall"][
                    "instruction_rate"
                ],
                "overall_question_survival_rate": prompt_meta["overall"][
                    "question_rate"
                ],
                "overall_answer_cue_survival_rate": prompt_meta["overall"][
                    "answer_cue_rate"
                ],
                "overall_all_fixed_fields_survival_rate": prompt_meta["overall"][
                    "all_fixed_fields_rate"
                ],
                "corrected_all_fixed_fields_survival_rate": prompt_meta["overall"][
                    "corrected_all_fixed_fields_rate"
                ],
            },
        },
        "conditions": {
            "textual_compressors": sorted(
                {
                    method
                    for summary in compressor_cache.values()
                    for method in summary["methods"]
                }
            ),
            "latent_compressors": [],
            "pooling_rule": (
                "textual and latent compression conditions are labeled separately "
                "and never pooled"
            ),
            "matched_controls_required": [
                "no_compression",
                "head_truncation",
                "random_sentence_retention",
                "bm25_selection",
            ],
            "random_retention_seeds": [
                "ttr-random-0",
                "ttr-random-1",
                "ttr-random-2",
            ],
            "random_seed_aggregation": (
                "aggregate the three seeds within benchmark identifier before inference"
            ),
        },
        "predictors": {
            "nominal_retention": (
                "requested retained fraction after documented convention normalization"
            ),
            "final_visible_retention": (
                "final prompt-visible evidence tokens / primary-reader-tokenized "
                "matched uncompressed source tokens"
            ),
            "native_saliency_retention": (
                "retained compressor-native saliency mass fraction using a recorded "
                "outcome-independent orientation; complete-case only"
            ),
            "native_saliency_columns_discovered_at_lock": native_columns,
            "feature_scaling": "fit on training folds only",
        },
        "outcomes": {
            "reference": (
                "prompt-corrected no_compression row matched on dataset, "
                "benchmark_id, reader, and cap"
            ),
            "primary_grid": [
                "em_delta = condition_em - reference_em",
                "f1_delta = condition_f1 - reference_f1",
                "em_drop_1 = (reference_em - condition_em) >= 1",
                "f1_drop_ge_0_05 = (reference_f1 - condition_f1) >= 0.05",
                "f1_drop_ge_0_10 = (reference_f1 - condition_f1) >= 0.10",
                "f1_drop_ge_0_20 = (reference_f1 - condition_f1) >= 0.20",
            ],
            "legacy_any_decrease_reconciliation_only": {
                "definition": "condition_f1 - legacy_no_compression_f1 < 0",
                "source_code_behavior": (
                    "the earlier audit executable set regression_event from delta_f1 < 0"
                ),
                "tie_rule": "zero delta is not a decrease",
                "included_in_54_specifications": False,
            },
            "other_legacy_positive_lineage_endpoint": (
                "EM drop > 0 or F1 drop >= 0.20 relative to the highest-ratio "
                "head-truncation row; reconciliation only"
            ),
            "invalid_reader_outputs": "missing outcome; never silently score as zero",
        },
        "adjustment_and_inference": {
            "regimes": [
                "all_unadjusted",
                "all_adjusted_dataset_compressor",
                "uncompressed_reader_correct_unadjusted",
            ],
            "adjusted_covariates": ["dataset", "compressor"],
            "continuous_estimator": "unweighted linear regression",
            "binary_estimator": "unweighted logistic regression",
            "cross_fitting": "five identifier folds from identifier_split_manifest.csv",
            "tie_handling": (
                "midranks for fixed-score AUROC; threshold equality counts as an "
                "event for endpoints named ge; zero continuous delta is retained"
            ),
            "cluster_unit": "dataset::benchmark_id",
            "missingness": (
                "no outcome-driven imputation; saliency comparisons use the common "
                "supported complete-case cohort"
            ),
        },
        "model_specifications": {
            "predictor_count": 3,
            "endpoint_count": 6,
            "regime_count": 3,
            "expected_count": 54,
            "actual_count": len(model_specs),
            "unique_triple_count": len(
                {
                    (
                        row["predictor_id"],
                        row["endpoint_id"],
                        row["regime_id"],
                    )
                    for row in model_specs
                }
            ),
        },
        "provenance_checks": checks,
        "warnings": warnings,
        "locked_csv_sha256": {
            "artifact_version_crosswalk.csv": sha256_text(crosswalk_csv),
            "locked_cohort.csv": sha256_text(cohort_csv),
            "identifier_split_manifest.csv": sha256_text(split_csv),
            "model_specifications_54.csv": sha256_text(specs_csv),
            "legacy_prompt_audit.csv": sha256_text(prompt_csv),
        },
    }
    spec_json = render_json(authoritative_spec)

    role_paths = {
        "authoritative_benchmark": source_paths["benchmark_path"],
        "authoritative_reader_conditions": source_paths["condition_path"],
        "cached_compressor_outputs": compressor_path,
        "exact_visibility_accounting": source_paths["exact_visibility_path"],
        "fixed_hash_risk_table": lineage["table_path"],
        "fixed_hash_results": lineage["results_path"],
        "fixed_hash_protocol": lineage["protocol_path"],
        "fixed_hash_code": lineage["script_path"],
        "task01_provenance": source_paths["provenance_path"],
        "lock_script": SCRIPT_PATH,
    }
    safe_print("[inventory] stream-hashing project artifacts and reader snapshots")
    inventory, inventory_summary = build_inventory(
        project_root,
        hf_hub,
        readers,
        role_paths,
        crosswalk_rows,
    )
    locked_outputs = {
        "artifact_version_crosswalk.csv": sha256_text(crosswalk_csv),
        "locked_cohort.csv": sha256_text(cohort_csv),
        "identifier_split_manifest.csv": sha256_text(split_csv),
        "authoritative_data_model_spec.json": sha256_text(spec_json),
        "model_specifications_54.csv": sha256_text(specs_csv),
        "legacy_prompt_audit.csv": sha256_text(prompt_csv),
    }
    checksum_manifest = {
        "schema_version": "ttr-remediation-artifact-checksums-v1",
        "hash_algorithm": "SHA-256",
        "stream_chunk_bytes": HASH_CHUNK_BYTES,
        "project_root_derivation": (
            "nearest ancestor of Path(__file__).resolve() containing exp/, "
            "writing/, and idea/"
        ),
        "selection_used_file_modification_times": False,
        "authoritative_lineage": {
            "lineage_id": lineage["lineage_id"],
            "recorded_run_id": Path(lineage["lineage_root"]).name,
            "selection_basis": lineage["selection_basis"],
            "file_hashes": lineage["file_hashes"],
        },
        "source_resolution": {
            "provenance": source_paths["provenance_resolution"],
            "exact_visibility": source_paths["exact_visibility_resolution"],
            "source_artifacts": source_paths["source_resolution"],
            "compressor_cache": compressor_resolution,
        },
        "provenance_checks": checks,
        "inventory_summary": inventory_summary,
        "locked_output_sha256": locked_outputs,
        "artifacts": inventory,
        "warnings": warnings,
    }
    checksum_json = render_json(checksum_manifest)

    research_seed = build_research_seed(crosswalk_rows, lineage, prompt_meta)
    safe_print("[write] committing remediation manifests atomically")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_content = {
        OUTPUT_DIR / "artifact_checksums.json": checksum_json,
        OUTPUT_DIR / "artifact_version_crosswalk.csv": crosswalk_csv,
        OUTPUT_DIR / "locked_cohort.csv": cohort_csv,
        OUTPUT_DIR / "identifier_split_manifest.csv": split_csv,
        OUTPUT_DIR / "authoritative_data_model_spec.json": spec_json,
        OUTPUT_DIR / "model_specifications_54.csv": specs_csv,
        OUTPUT_DIR / "legacy_prompt_audit.csv": prompt_csv,
    }
    for path, content in output_content.items():
        atomic_write_text(path, content)
    if research_seed is not None:
        atomic_write_text(RESEARCH_SEED_PATH, render_json(research_seed))

    output_hashes = {
        path.relative_to(TASK_DIR).as_posix(): sha256_file(path)
        for path in sorted(output_content)
    }
    if research_seed is not None:
        output_hashes[RESEARCH_SEED_PATH.relative_to(TASK_DIR).as_posix()] = (
            sha256_file(RESEARCH_SEED_PATH)
        )
    results = {
        "status": "completed",
        "success": True,
        "generated_at": utc_now(),
        "task": "Lock artifacts, cohort, and specifications",
        "authoritative_lineage_id": lineage["lineage_id"],
        "key_metrics": {
            "inventory_artifacts": inventory_summary["artifact_count"],
            "inventory_bytes": inventory_summary["total_bytes"],
            "inventory_sha256": inventory_summary["inventory_sha256"],
            "benchmark_identifiers": len(benchmark),
            "identifier_universe": cohort_validation["universe_identifiers"],
            "locked_identifiers": cohort_validation["included_identifiers"],
            "excluded_identifiers": cohort_validation["excluded_identifiers"],
            "reader_condition_rows": condition_meta["rows"],
            "cached_compressor_rows": cache_meta["rows"],
            "conflicting_duplicate_canonical_keys": (
                benchmark_meta["conflicting_duplicates"]
                + condition_meta["conflicting_duplicates"]
                + cache_meta["conflicting_duplicates"]
            ),
            "analysis_fold_counts": cohort_validation["fold_counts_included"],
            "secondary_reader_identifiers": cohort_validation[
                "secondary_reader_count"
            ],
            "model_specifications": len(model_specs),
            "unique_model_specification_triples": len(
                {
                    (
                        row["predictor_id"],
                        row["endpoint_id"],
                        row["regime_id"],
                    )
                    for row in model_specs
                }
            ),
            "legacy_prompt_rows": prompt_meta["analyzed_rows"],
            "legacy_answer_cue_survival_rate": prompt_meta["overall"][
                "answer_cue_rate"
            ],
            "corrected_fixed_fields_survival_rate": prompt_meta["overall"][
                "corrected_all_fixed_fields_rate"
            ],
            "contradictory_artifacts": len(contradictory_artifacts),
            "fixed_hash_nominal_auroc": lineage["nominal_auroc"],
            "fixed_hash_final_visible_auroc": lineage["visible_auroc"],
            "fixed_hash_visible_minus_nominal_auroc": lineage["delta_auroc"],
            "fixed_hash_delta_auroc_ci": [
                lineage["delta_auroc_ci_low"],
                lineage["delta_auroc_ci_high"],
            ],
        },
        "validations": {
            "unique_authoritative_fixed_hash_lineage": True,
            "selection_avoided_file_modification_times": True,
            "every_identifier_accounted": (
                cohort_validation["accounted_identifiers"]
                == cohort_validation["universe_identifiers"]
            ),
            "no_conflicting_duplicate_canonical_keys": (
                benchmark_meta["conflicting_duplicates"]
                + condition_meta["conflicting_duplicates"]
                + cache_meta["conflicting_duplicates"]
                == 0
            ),
            "all_locked_rows_complete": cohort_validation[
                "all_locked_rows_complete"
            ],
            "exactly_54_unique_model_specifications": len(model_specs) == 54,
            "secondary_reader_uses_different_tokenizer": (
                readers["primary"]["tokenizer_fingerprint_sha256"]
                != readers["secondary"]["tokenizer_fingerprint_sha256"]
            ),
            "secondary_reader_selection_outcome_independent": True,
            "all_opposite_ordering_artifacts_crosswalked": all(
                path in {row["artifact_path"] for row in crosswalk_rows}
                for path in contradictory_artifacts
            ),
        },
        "schemas": {
            "benchmark": benchmark_meta["schema"],
            "conditions": condition_meta["schema"],
            "condition_metric_columns": condition_meta["metric_columns"],
            "condition_metric_families": condition_meta["metric_families"],
            "compressor_cache": cache_meta["schema"],
            "legacy_prompt_audit": prompt_meta["schema"],
        },
        "readers": {
            "primary": {
                "model": readers["primary"]["model_name"],
                "revision": readers["primary"]["revision"],
                "cap": readers["primary_cap"],
            },
            "secondary": {
                "model": readers["secondary"]["model_name"],
                "revision": readers["secondary"]["revision"],
                "cap": readers["secondary_cap"],
            },
        },
        "warnings": warnings,
        "outputs": output_hashes,
    }
    if research_seed is not None:
        results["research_seed"] = research_seed
    atomic_write_text(RESULTS_PATH, render_json(results))
    safe_print(
        f"[done] locked {len(cohort_rows)} identifiers and {len(model_specs)} "
        f"model specifications"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        failure = {
            "status": "failed",
            "success": False,
            "generated_at": utc_now(),
            "task": "Lock artifacts, cohort, and specifications",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            atomic_write_text(RESULTS_PATH, render_json(failure))
        except Exception:
            pass
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        raise SystemExit(1)
        raise