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
import gzip
import importlib.metadata as importlib_metadata
import inspect
import io
import json
import math
import multiprocessing
import os
import re
import sys
import tempfile
import time
import traceback
from collections import defaultdict, deque
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator, Sequence

import numpy as np
from scipy import stats


METHODS = (
    "wilson",
    "jeffreys",
    "clopper_pearson",
    "bootstrap_percentile",
    "bootstrap_basic",
    "bootstrap_bca",
    "smoothed_percentile",
)
METHOD_INDEX = {name: index for index, name in enumerate(METHODS)}
REQUIRED_N = (5, 8, 12, 20, 30, 50, 100, 101, 150, 200, 250)
REQUIRED_ALPHAS = (0.01, 0.05, 0.10)
DEFAULT_SENSITIVITY_B = (400, 2_000, 10_000, 50_000)
DEFAULT_SENSITIVITY_SEEDS = tuple(range(20))
METRIC_PREFIXES = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
METHOD_COLUMNS = ("method", "interval_method", "bound_method", "procedure")
N_COLUMNS = (
    "n",
    "accepted_set_size_n",
    "accepted_n",
    "n_accepted",
    "n_accept",
    "n_accept_calib",
    "calib_n",
    "calibration_n",
    "calib_accepted_count",
    "sample_size",
)
N_COLLECTION_KEYS = (
    "n_grid",
    "n_values",
    "sample_sizes",
    "accepted_set_sizes",
    "accepted_n_values",
)
ALPHA_COLUMNS = ("alpha", "miscoverage", "error_probability")
ALPHA_COLLECTION_KEYS = ("alphas", "alpha_grid", "alpha_values")
CONFIDENCE_COLUMNS = ("confidence", "confidence_level", "coverage_level")
CONFIDENCE_COLLECTION_KEYS = ("confidences", "confidence_levels")
OUTPUT_NAMES = {
    "endpoint_lookup": "endpoint_lookup.npz",
    "coverage_curves": "coverage_curves.csv.gz",
    "coverage_summary": "coverage_summary.csv",
    "bootstrap_sensitivity": "bootstrap_sensitivity.csv",
    "method_specification": "method_specification.json",
    "results": "results.json",
    "research_seed": "research_seed.json",
}


def safe_print(*args: Any, **kwargs: Any) -> None:
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        return
    except OSError as exc:
        if exc.errno != 32:
            raise


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return float(value)
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, set):
        return sorted(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


@contextmanager
def atomic_target(final_path: Path) -> Iterator[Path]:
    final_path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{final_path.name}.",
        suffix=".tmp",
        dir=str(final_path.parent),
    )
    os.close(descriptor)
    temporary_path = Path(temporary_name)
    try:
        yield temporary_path
        os.replace(temporary_path, final_path)
    except BaseException:
        try:
            temporary_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def atomic_write_json(path: Path, payload: Any) -> None:
    with atomic_target(path) as temporary_path:
        with temporary_path.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(
                payload,
                handle,
                indent=2,
                sort_keys=True,
                ensure_ascii=False,
                allow_nan=False,
                default=json_default,
            )
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())


def atomic_write_csv(path: Path, fieldnames: Sequence[str], rows: Iterable[dict[str, Any]]) -> int:
    count = 0
    with atomic_target(path) as temporary_path:
        with temporary_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                writer.writerow(row)
                count += 1
            handle.flush()
            os.fsync(handle.fileno())
    return count


def atomic_write_npz(path: Path, **arrays: Any) -> None:
    with atomic_target(path) as temporary_path:
        with temporary_path.open("wb") as handle:
            np.savez_compressed(handle, **arrays)
            handle.flush()
            os.fsync(handle.fileno())


def derive_project_root(script_path: Path) -> Path:
    script_directory = script_path.resolve().parent
    for candidate in (script_directory, *script_directory.parents):
        if (candidate / "exp").is_dir() and (candidate / "writing").is_dir():
            return candidate
    return script_directory


def relative_display(path: Path, project_root: Path) -> str:
    try:
        return str(path.resolve().relative_to(project_root.resolve()))
    except ValueError:
        return str(path.resolve())


def normalize_name(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")


def finite_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def accepted_n(value: Any) -> int | None:
    number = finite_float(value)
    if number is None:
        return None
    rounded = int(round(number))
    if abs(number - rounded) > 1e-9 or rounded < 1 or rounded > 100_000:
        return None
    return rounded


def accepted_alpha(value: Any, confidence: bool = False) -> float | None:
    number = finite_float(value)
    if number is None:
        return None
    alpha = 1.0 - number if confidence else number
    if not (0.0 < alpha < 0.5):
        return None
    return round(alpha, 12)


def flatten_scalars(value: Any, limit: int = 100_000) -> Iterator[Any]:
    pending = [value]
    visited = 0
    while pending and visited < limit:
        current = pending.pop()
        visited += 1
        if isinstance(current, dict):
            pending.extend(current.values())
        elif isinstance(current, (list, tuple, set)):
            pending.extend(current)
        else:
            yield current


def inspect_json_artifact(path: Path, project_root: Path) -> dict[str, Any]:
    record: dict[str, Any] = {
        "path": relative_display(path, project_root),
        "format": "json",
        "size_bytes": path.stat().st_size,
        "schema_inspected": False,
        "n_values": [],
        "alphas": [],
        "smoothed_labels": [],
        "smoothed_occurrences": 0,
    }
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    record["schema_inspected"] = True
    if isinstance(payload, dict):
        record["top_level_type"] = "object"
        record["top_level_keys"] = sorted(str(key) for key in payload)
    elif isinstance(payload, list):
        record["top_level_type"] = "array"
        record["top_level_length"] = len(payload)
        first = payload[0] if payload else None
        record["first_item_keys"] = sorted(str(key) for key in first) if isinstance(first, dict) else []
    else:
        record["top_level_type"] = type(payload).__name__

    n_values: set[int] = set()
    alphas: set[float] = set()
    smoothed_labels: set[str] = set()
    stack: list[tuple[str | None, Any]] = [(None, payload)]
    visited = 0
    while stack and visited < 2_000_000:
        parent_key, current = stack.pop()
        visited += 1
        normalized_key = normalize_name(parent_key) if parent_key is not None else ""
        if isinstance(current, dict):
            normalized_items = {
                normalize_name(key): value for key, value in current.items()
            }
            local_keys = set(normalized_items)
            statistic_context_keys = {
                "n",
                "k",
                "accepted_set_size_n",
                "observed_errors_k",
                "calib_error_count",
                "k_bin",
                "n_bin",
                "p_true",
                "true_risk",
                "upper_bound",
                "lower_bound",
            }
            statistic_hits = local_keys.intersection(statistic_context_keys)
            level_hits = local_keys.intersection(
                set(ALPHA_COLUMNS)
                | set(ALPHA_COLLECTION_KEYS)
                | set(CONFIDENCE_COLUMNS)
                | set(CONFIDENCE_COLLECTION_KEYS)
            )
            interval_context = bool(
                (
                    len(current) <= 200
                    and (
                        local_keys.intersection(METHOD_COLUMNS)
                        or len(statistic_hits) >= 2
                        or (statistic_hits and level_hits)
                        or any(
                        marker in key
                        for key in local_keys
                        for marker in (
                            "bootstrap",
                            "interval",
                            "miscoverage",
                            "violation_rate",
                        )
                    )
                    )
                )
                or "interval" in path.name.lower()
                or "bootstrap" in path.name.lower()
            )
            for key, value in current.items():
                child_key = normalize_name(key)
                if child_key in N_COLLECTION_KEYS:
                    for scalar in flatten_scalars(value):
                        parsed = accepted_n(scalar)
                        if parsed is not None:
                            n_values.add(parsed)
                elif child_key in N_COLUMNS and interval_context:
                    parsed = accepted_n(value)
                    if parsed is not None:
                        n_values.add(parsed)
                elif child_key in ALPHA_COLLECTION_KEYS:
                    for scalar in flatten_scalars(value):
                        parsed = accepted_alpha(scalar)
                        if parsed is not None:
                            alphas.add(parsed)
                elif child_key in ALPHA_COLUMNS and interval_context:
                    parsed = accepted_alpha(value)
                    if parsed is not None:
                        alphas.add(parsed)
                elif child_key in CONFIDENCE_COLLECTION_KEYS:
                    for scalar in flatten_scalars(value):
                        parsed = accepted_alpha(scalar, confidence=True)
                        if parsed is not None:
                            alphas.add(parsed)
                elif child_key in CONFIDENCE_COLUMNS and interval_context:
                    parsed = accepted_alpha(value, confidence=True)
                    if parsed is not None:
                        alphas.add(parsed)
                stack.append((str(key), value))
            continue
        if isinstance(current, list):
            if normalized_key in N_COLLECTION_KEYS:
                for scalar in flatten_scalars(current):
                    parsed = accepted_n(scalar)
                    if parsed is not None:
                        n_values.add(parsed)
            elif normalized_key in ALPHA_COLLECTION_KEYS:
                for scalar in flatten_scalars(current):
                    parsed = accepted_alpha(scalar)
                    if parsed is not None:
                        alphas.add(parsed)
            elif normalized_key in CONFIDENCE_COLLECTION_KEYS:
                for scalar in flatten_scalars(current):
                    parsed = accepted_alpha(scalar, confidence=True)
                    if parsed is not None:
                        alphas.add(parsed)
            for value in current:
                stack.append((parent_key, value))
            continue

        if normalized_key in METHOD_COLUMNS or "method" in normalized_key:
            label = str(current)
            if "smooth" in label.lower():
                smoothed_labels.add(label)
                record["smoothed_occurrences"] += 1

    record["nodes_inspected"] = visited
    record["scan_truncated"] = bool(stack)
    record["n_values"] = sorted(n_values)
    record["alphas"] = sorted(alphas)
    record["smoothed_labels"] = sorted(smoothed_labels)
    return record


def open_csv_text(path: Path) -> Any:
    if path.suffix.lower() == ".gz":
        return gzip.open(path, "rt", encoding="utf-8", newline="")
    return path.open("r", encoding="utf-8", newline="")


def inspect_csv_artifact(path: Path, project_root: Path) -> dict[str, Any]:
    record: dict[str, Any] = {
        "path": relative_display(path, project_root),
        "format": "csv.gz" if path.suffix.lower() == ".gz" else "csv",
        "size_bytes": path.stat().st_size,
        "schema_inspected": False,
        "n_values": [],
        "alphas": [],
        "smoothed_labels": [],
        "smoothed_occurrences": 0,
    }
    with open_csv_text(path) as handle:
        reader = csv.DictReader(handle)
        header = list(reader.fieldnames or [])
        record["columns"] = header
        record["schema_inspected"] = True
        normalized_to_original: dict[str, str] = {}
        for column in header:
            normalized_to_original.setdefault(normalize_name(column), column)
        method_columns = [
            normalized_to_original[name]
            for name in METHOD_COLUMNS
            if name in normalized_to_original
        ]
        n_columns = [
            normalized_to_original[name]
            for name in N_COLUMNS
            if name in normalized_to_original
        ]
        alpha_columns = [
            normalized_to_original[name]
            for name in ALPHA_COLUMNS
            if name in normalized_to_original
        ]
        confidence_columns = [
            normalized_to_original[name]
            for name in CONFIDENCE_COLUMNS
            if name in normalized_to_original
        ]
        record["resolved_method_columns"] = method_columns
        record["resolved_n_columns"] = n_columns
        record["resolved_alpha_columns"] = alpha_columns
        record["resolved_confidence_columns"] = confidence_columns
        record["metric_family_columns"] = sorted(
            column
            for column in header
            if normalize_name(column).startswith(METRIC_PREFIXES)
        )

        n_values: set[int] = set()
        alphas: set[float] = set()
        smoothed_labels: set[str] = set()
        row_count = 0
        for row in reader:
            row_count += 1
            for column in n_columns:
                parsed_n = accepted_n(row.get(column))
                if parsed_n is not None:
                    n_values.add(parsed_n)
            for column in alpha_columns:
                parsed_alpha = accepted_alpha(row.get(column))
                if parsed_alpha is not None:
                    alphas.add(parsed_alpha)
            for column in confidence_columns:
                parsed_alpha = accepted_alpha(row.get(column), confidence=True)
                if parsed_alpha is not None:
                    alphas.add(parsed_alpha)
            for column in method_columns:
                label = str(row.get(column, ""))
                if "smooth" in label.lower():
                    smoothed_labels.add(label)
                    record["smoothed_occurrences"] += 1

    record["row_count"] = row_count
    record["n_values"] = sorted(n_values)
    record["alphas"] = sorted(alphas)
    record["smoothed_labels"] = sorted(smoothed_labels)
    return record


def inspect_npz_artifact(path: Path, project_root: Path) -> dict[str, Any]:
    record: dict[str, Any] = {
        "path": relative_display(path, project_root),
        "format": "npz",
        "size_bytes": path.stat().st_size,
        "schema_inspected": False,
        "n_values": [],
        "alphas": [],
        "smoothed_labels": [],
        "smoothed_occurrences": 0,
    }
    n_values: set[int] = set()
    alphas: set[float] = set()
    smoothed_labels: set[str] = set()
    with np.load(path, allow_pickle=False) as archive:
        keys = list(archive.files)
        record["arrays"] = {}
        for key in keys:
            array = archive[key]
            record["arrays"][key] = {"shape": list(array.shape), "dtype": str(array.dtype)}
        record["schema_inspected"] = True
        normalized = {normalize_name(key): key for key in keys}
        for key_name in (*N_COLLECTION_KEYS, "n"):
            if key_name in normalized:
                for scalar in np.asarray(archive[normalized[key_name]]).ravel():
                    parsed_n = accepted_n(scalar)
                    if parsed_n is not None:
                        n_values.add(parsed_n)
        for key_name in (*ALPHA_COLLECTION_KEYS, "alpha"):
            if key_name in normalized:
                for scalar in np.asarray(archive[normalized[key_name]]).ravel():
                    parsed_alpha = accepted_alpha(scalar)
                    if parsed_alpha is not None:
                        alphas.add(parsed_alpha)
        for key in keys:
            array = np.asarray(archive[key])
            if array.dtype.kind in {"U", "S"} and ("method" in normalize_name(key) or "name" in normalize_name(key)):
                for scalar in array.ravel():
                    label = str(scalar)
                    if "smooth" in label.lower():
                        smoothed_labels.add(label)
                        record["smoothed_occurrences"] += 1
    record["n_values"] = sorted(n_values)
    record["alphas"] = sorted(alphas)
    record["smoothed_labels"] = sorted(smoothed_labels)
    return record


def classify_smoothed_source(source: str) -> dict[str, Any]:
    lower = source.lower()
    compact = re.sub(r"\s+", "", lower)
    if "betabinom" in lower or "beta-binomial" in lower or "beta_binomial" in lower:
        return {
            "definition": "beta_binomial_posterior_predictive_mixture",
            "mapping_status": "unusable_posterior_predictive_mixture",
            "usable_in_canonical_comparison": False,
        }
    beta_draw = "betavariate" in lower or "beta.rvs" in lower or "beta.ppf" in lower or "beta_ppf" in lower
    if beta_draw and ("k+0.5" in compact or "k+1/2" in compact):
        return {
            "definition": "beta_posterior_draw_or_quantile",
            "mapping_status": "unusable_beta_posterior_endpoint",
            "usable_in_canonical_comparison": False,
        }
    plugin_formula = (
        "(k+0.5)/(n+1)" in compact
        or "(k+.5)/(n+1)" in compact
        or "p_s=(k+0.5)/(n+1)" in compact
    )
    binomial_resampling = "binom" in lower or "binomial" in lower
    if plugin_formula and binomial_resampling:
        return {
            "definition": "plugin_parametric_binomial_smoothed_percentile",
            "mapping_status": "verified_canonical_definition",
            "usable_in_canonical_comparison": True,
        }
    return {
        "definition": "unverified_smoothed_implementation",
        "mapping_status": "unusable_unverified",
        "usable_in_canonical_comparison": False,
    }


def nearest_run_source(path: Path, project_root: Path) -> Path | None:
    current = path.parent
    root = project_root.resolve()
    while True:
        candidate = current / "run.py"
        if candidate.is_file():
            return candidate
        if current.resolve() == root or current.parent == current:
            return None
        current = current.parent


def audit_legacy_inputs(
    project_root: Path,
    task_directory: Path,
    max_file_bytes: int,
) -> dict[str, Any]:
    exp_root = project_root / "exp"
    records: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    source_definitions: dict[str, dict[str, Any]] = {}
    n_values: set[int] = set()
    alphas: set[float] = set()

    if not exp_root.is_dir():
        return {
            "search_root": relative_display(exp_root, project_root),
            "artifacts": [],
            "source_definitions": [],
            "legacy_smoothed_results": [],
            "errors": [{"path": str(exp_root), "error": "search root does not exist"}],
            "discovered_n": [],
            "discovered_alphas": [],
        }

    candidates: list[Path] = []
    for path in exp_root.rglob("*"):
        if not path.is_file():
            continue
        if task_directory.resolve() in (path.resolve(), *path.resolve().parents):
            continue
        lower_name = path.name.lower()
        is_supported = (
            lower_name.endswith(".csv")
            or lower_name.endswith(".csv.gz")
            or lower_name.endswith(".json")
            or lower_name.endswith(".npz")
        )
        if is_supported:
            candidates.append(path)

    for path in sorted(candidates):
        try:
            size = path.stat().st_size
            if size > max_file_bytes:
                errors.append(
                    {
                        "path": relative_display(path, project_root),
                        "error": f"skipped: size {size} exceeds limit {max_file_bytes}",
                    }
                )
                continue
            lower_name = path.name.lower()
            if lower_name.endswith(".csv") or lower_name.endswith(".csv.gz"):
                record = inspect_csv_artifact(path, project_root)
            elif lower_name.endswith(".json"):
                record = inspect_json_artifact(path, project_root)
            else:
                record = inspect_npz_artifact(path, project_root)
            if (
                record.get("n_values")
                or record.get("alphas")
                or record.get("smoothed_occurrences", 0)
            ):
                records.append(record)
            n_values.update(record.get("n_values", []))
            alphas.update(record.get("alphas", []))
        except Exception as exc:
            errors.append(
                {
                    "path": relative_display(path, project_root),
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )

    source_paths: set[Path] = set()
    for record in records:
        if record.get("smoothed_occurrences", 0) <= 0:
            continue
        source_path = nearest_run_source(project_root / record["path"], project_root)
        if source_path is not None:
            source_paths.add(source_path)
    for source_path in sorted(source_paths):
        try:
            source_text = source_path.read_text(encoding="utf-8")
            classification = classify_smoothed_source(source_text)
            source_definitions[relative_display(source_path, project_root)] = {
                "source_path": relative_display(source_path, project_root),
                **classification,
            }
        except Exception as exc:
            source_definitions[relative_display(source_path, project_root)] = {
                "source_path": relative_display(source_path, project_root),
                "definition": "unreadable",
                "mapping_status": "unusable_unverified",
                "usable_in_canonical_comparison": False,
                "error": f"{type(exc).__name__}: {exc}",
            }

    legacy_smoothed_results: list[dict[str, Any]] = []
    for record in records:
        if record.get("smoothed_occurrences", 0) <= 0:
            continue
        artifact_path = project_root / record["path"]
        source_path = nearest_run_source(artifact_path, project_root)
        source_key = relative_display(source_path, project_root) if source_path is not None else None
        mapping = source_definitions.get(
            source_key or "",
            {
                "definition": "unverified_smoothed_implementation",
                "mapping_status": "unusable_unverified",
                "usable_in_canonical_comparison": False,
            },
        )
        legacy_smoothed_results.append(
            {
                "artifact_path": record["path"],
                "source_path": source_key,
                "labels": record.get("smoothed_labels", []),
                "occurrences_or_rows": int(record.get("smoothed_occurrences", 0)),
                "definition": mapping["definition"],
                "mapping_status": mapping["mapping_status"],
                "usable_in_canonical_comparison": bool(mapping["usable_in_canonical_comparison"]),
            }
        )

    return {
        "search_root": relative_display(exp_root, project_root),
        "artifacts": records,
        "source_definitions": list(source_definitions.values()),
        "legacy_smoothed_results": legacy_smoothed_results,
        "errors": errors,
        "discovered_n": sorted(n_values),
        "discovered_alphas": sorted(alphas),
    }


def runtime_inventory() -> dict[str, Any]:
    packages: dict[str, Any] = {}
    for package_name in ("numpy", "scipy", "pandas"):
        try:
            packages[package_name] = {
                "installed": True,
                "version": importlib_metadata.version(package_name),
            }
        except importlib_metadata.PackageNotFoundError:
            packages[package_name] = {"installed": False, "version": None}
    signatures: dict[str, str] = {}
    for name, function in (
        ("scipy.stats.binom.pmf", stats.binom.pmf),
        ("scipy.stats.binom.ppf", stats.binom.ppf),
        ("scipy.stats.beta.ppf", stats.beta.ppf),
        ("scipy.stats.norm.ppf", stats.norm.ppf),
    ):
        try:
            signatures[name] = str(inspect.signature(function))
        except (TypeError, ValueError):
            signatures[name] = "unavailable"
    return {
        "python": sys.version,
        "python_executable": sys.executable,
        "packages": packages,
        "api_signatures": signatures,
    }


def parse_number_list(text: str | None, kind: str) -> list[Any]:
    if text is None or not text.strip():
        return []
    values: list[Any] = []
    for token in text.split(","):
        token = token.strip()
        if not token:
            continue
        if kind == "int":
            value = accepted_n(token)
            if value is None:
                raise ValueError(f"Invalid positive integer value: {token}")
        else:
            value = accepted_alpha(token)
            if value is None:
                raise ValueError(f"Invalid alpha value in (0, 0.5): {token}")
        values.append(value)
    return values


def parse_seed_spec(text: str) -> list[int]:
    values: set[int] = set()
    for token in text.split(","):
        token = token.strip()
        if not token:
            continue
        match = re.fullmatch(r"(\d+)-(\d+)", token)
        if match:
            start, stop = int(match.group(1)), int(match.group(2))
            if stop < start:
                raise ValueError(f"Invalid descending seed range: {token}")
            values.update(range(start, stop + 1))
        else:
            value = int(token)
            if value < 0:
                raise ValueError("Sensitivity seeds must be nonnegative")
            values.add(value)
    if not values:
        raise ValueError("At least one sensitivity seed is required")
    return sorted(values)


def make_probability_grid(step: float) -> np.ndarray:
    if not math.isfinite(step) or step <= 0.0 or step > 1.0:
        raise ValueError("--p-step must be in (0, 1]")
    intervals = int(round(1.0 / step))
    if intervals < 1 or abs(intervals * step - 1.0) > 1e-12:
        raise ValueError("--p-step must divide 1 exactly within numerical tolerance")
    return np.arange(intervals + 1, dtype=np.float64) / float(intervals)


def normalize_pmf(probabilities: np.ndarray) -> tuple[np.ndarray, float]:
    probabilities = np.asarray(probabilities, dtype=np.float64)
    if probabilities.ndim != 1 or probabilities.size == 0:
        raise ValueError("A nonempty one-dimensional probability vector is required")
    if not np.all(np.isfinite(probabilities)):
        raise ValueError("Probability vector contains non-finite values")
    probabilities = np.maximum(probabilities, 0.0)
    total = float(probabilities.sum(dtype=np.float64))
    error = abs(total - 1.0)
    if total <= 0.0:
        raise ValueError("Probability vector has nonpositive total mass")
    return probabilities / total, error


def rng_from_components(*components: int) -> np.random.Generator:
    normalized = [int(component) & 0xFFFFFFFF for component in components]
    return np.random.default_rng(np.random.SeedSequence(normalized))


def empirical_quantile_from_counts(counts: np.ndarray, probability: float) -> int:
    counts = np.asarray(counts, dtype=np.int64)
    total = int(counts.sum())
    if total <= 0:
        raise ValueError("Empirical quantile requires at least one resample")
    probability = float(min(1.0, max(0.0, probability)))
    rank = min(total, max(1, int(math.ceil(probability * total))))
    cumulative = np.cumsum(counts, dtype=np.int64)
    return int(np.searchsorted(cumulative, rank, side="left"))


def jackknife_acceleration(k: int, n: int) -> float | None:
    if n <= 1 or k <= 0 or k >= n:
        return None
    success_difference = (n - k) / (n * (n - 1.0))
    failure_difference = -k / (n * (n - 1.0))
    sum_squares = k * success_difference**2 + (n - k) * failure_difference**2
    if not math.isfinite(sum_squares) or sum_squares <= 0.0:
        return None
    sum_cubes = k * success_difference**3 + (n - k) * failure_difference**3
    acceleration = sum_cubes / (6.0 * sum_squares**1.5)
    return float(acceleration) if math.isfinite(acceleration) else None


def bca_from_counts(
    counts: np.ndarray,
    k: int,
    n: int,
    alpha: float,
) -> dict[str, Any]:
    counts = np.asarray(counts, dtype=np.int64)
    total = int(counts.sum())
    if total <= 0:
        raise ValueError("BCa requires at least one resample")
    less_count = int(counts[:k].sum()) if k > 0 else 0
    less_fraction = less_count / total
    acceleration = jackknife_acceleration(k, n)
    reasons: list[str] = []
    if less_count <= 0 or less_count >= total:
        reasons.append("bias_correction_undefined")
        z0 = math.nan
    else:
        z0 = float(stats.norm.ppf(less_fraction))
        if not math.isfinite(z0):
            reasons.append("bias_correction_nonfinite")
    if acceleration is None:
        reasons.append("jackknife_acceleration_undefined")

    adjusted_probability = math.nan
    raw_endpoint = math.nan
    if not reasons:
        z_alpha = float(stats.norm.ppf(1.0 - alpha))
        denominator = 1.0 - acceleration * (z0 + z_alpha)
        if not math.isfinite(denominator) or abs(denominator) <= 1e-14:
            reasons.append("bca_adjustment_singular")
        else:
            adjusted_probability = float(
                stats.norm.cdf(z0 + (z0 + z_alpha) / denominator)
            )
            if not math.isfinite(adjusted_probability):
                reasons.append("bca_adjustment_nonfinite")
            else:
                adjusted_probability = min(1.0, max(0.0, adjusted_probability))
                raw_endpoint = empirical_quantile_from_counts(
                    counts, adjusted_probability
                ) / n

    undefined = bool(reasons)
    return {
        "upper": 1.0 if undefined else float(np.clip(raw_endpoint, 0.0, 1.0)),
        "raw_upper": raw_endpoint,
        "undefined": undefined,
        "fallback": undefined,
        "reason": "|".join(reasons) if reasons else "ok",
        "z0": z0,
        "acceleration": acceleration if acceleration is not None else math.nan,
        "adjusted_probability": adjusted_probability,
        "less_fraction": less_fraction,
        "unique_resample_values": int(np.count_nonzero(counts)),
    }


def deterministic_endpoints(n: int, alpha: float) -> np.ndarray:
    k = np.arange(n + 1, dtype=np.float64)
    phat = k / n
    z = float(stats.norm.ppf(1.0 - alpha))
    z_squared = z * z
    denominator = 1.0 + z_squared / n
    wilson = (
        phat
        + z_squared / (2.0 * n)
        + z
        * np.sqrt(
            phat * (1.0 - phat) / n
            + z_squared / (4.0 * n * n)
        )
    ) / denominator
    wilson = np.clip(wilson, 0.0, 1.0)
    wilson[-1] = 1.0

    jeffreys = np.asarray(
        stats.beta.ppf(1.0 - alpha, k + 0.5, n - k + 0.5),
        dtype=np.float64,
    )
    jeffreys = np.clip(jeffreys, 0.0, 1.0)

    clopper_pearson = np.ones(n + 1, dtype=np.float64)
    clopper_pearson[:-1] = stats.beta.ppf(
        1.0 - alpha,
        k[:-1] + 1.0,
        n - k[:-1],
    )
    clopper_pearson = np.clip(clopper_pearson, 0.0, 1.0)

    percentile = np.asarray(
        stats.binom.ppf(1.0 - alpha, n, phat),
        dtype=np.float64,
    ) / n
    lower_quantile = np.asarray(
        stats.binom.ppf(alpha, n, phat),
        dtype=np.float64,
    ) / n
    basic = np.clip(2.0 * phat - lower_quantile, 0.0, 1.0)

    smoothed_probability = (k + 0.5) / (n + 1.0)
    smoothed_percentile = np.asarray(
        stats.binom.ppf(1.0 - alpha, n, smoothed_probability),
        dtype=np.float64,
    ) / n

    result = np.vstack(
        (
            wilson,
            jeffreys,
            clopper_pearson,
            percentile,
            basic,
            np.full(n + 1, np.nan, dtype=np.float64),
            smoothed_percentile,
        )
    )
    return np.clip(result, 0.0, 1.0)


def reference_bca_endpoints(
    n: int,
    alpha: float,
    reference_B: int,
    master_seed: int,
) -> dict[str, np.ndarray]:
    upper = np.empty(n + 1, dtype=np.float64)
    raw_upper = np.full(n + 1, np.nan, dtype=np.float64)
    undefined = np.zeros(n + 1, dtype=bool)
    fallback = np.zeros(n + 1, dtype=bool)
    reason_code = np.zeros(n + 1, dtype=np.int16)
    z0 = np.full(n + 1, np.nan, dtype=np.float64)
    acceleration = np.full(n + 1, np.nan, dtype=np.float64)
    adjusted_probability = np.full(n + 1, np.nan, dtype=np.float64)
    less_fraction = np.full(n + 1, np.nan, dtype=np.float64)
    unique_values = np.zeros(n + 1, dtype=np.int32)
    support = np.arange(n + 1)
    alpha_code = int(round(alpha * 1_000_000_000))

    for k in range(n + 1):
        bootstrap_probability = k / n
        probabilities, _ = normalize_pmf(
            stats.binom.pmf(support, n, bootstrap_probability)
        )
        rng = rng_from_components(
            master_seed,
            1_001,
            n,
            alpha_code,
            k,
            reference_B,
        )
        counts = rng.multinomial(reference_B, probabilities)
        outcome = bca_from_counts(counts, k, n, alpha)
        upper[k] = outcome["upper"]
        raw_upper[k] = outcome["raw_upper"]
        undefined[k] = outcome["undefined"]
        fallback[k] = outcome["fallback"]
        z0[k] = outcome["z0"]
        acceleration[k] = outcome["acceleration"]
        adjusted_probability[k] = outcome["adjusted_probability"]
        less_fraction[k] = outcome["less_fraction"]
        unique_values[k] = outcome["unique_resample_values"]
        code = 0
        if "bias_correction" in outcome["reason"]:
            code |= 1
        if "jackknife_acceleration" in outcome["reason"]:
            code |= 2
        if "adjustment" in outcome["reason"]:
            code |= 4
        reason_code[k] = code

    return {
        "upper": upper,
        "raw_upper": raw_upper,
        "undefined": undefined,
        "fallback": fallback,
        "reason_code": reason_code,
        "z0": z0,
        "acceleration": acceleration,
        "adjusted_probability": adjusted_probability,
        "less_fraction": less_fraction,
        "unique_values": unique_values,
    }


def coverage_worker(payload: tuple[int, float, int, int, int]) -> dict[str, Any]:
    n, alpha, p_count, reference_B, master_seed = payload
    p_grid = np.arange(p_count, dtype=np.float64) / float(p_count - 1)
    endpoints = deterministic_endpoints(n, alpha)
    bca = reference_bca_endpoints(n, alpha, reference_B, master_seed)
    endpoints[METHOD_INDEX["bootstrap_bca"]] = bca["upper"]

    raw_endpoints = endpoints.copy()
    raw_endpoints[METHOD_INDEX["bootstrap_bca"]] = bca["raw_upper"]
    undefined_flags = np.zeros_like(endpoints, dtype=bool)
    fallback_flags = np.zeros_like(endpoints, dtype=bool)
    undefined_flags[METHOD_INDEX["bootstrap_bca"]] = bca["undefined"]
    fallback_flags[METHOD_INDEX["bootstrap_bca"]] = bca["fallback"]

    support = np.arange(n + 1, dtype=np.int64)
    raw_pmf = np.asarray(
        stats.binom.pmf(support[None, :], n, p_grid[:, None]),
        dtype=np.float64,
    )
    raw_sums = raw_pmf.sum(axis=1, dtype=np.float64)
    max_probability_sum_error = float(np.max(np.abs(raw_sums - 1.0)))
    if np.any(raw_sums <= 0.0) or not np.all(np.isfinite(raw_sums)):
        raise ValueError(f"Invalid binomial probability sums for n={n}, alpha={alpha}")
    pmf = raw_pmf / raw_sums[:, None]

    method_count = len(METHODS)
    coverage = np.empty((method_count, p_count), dtype=np.float64)
    expected_upper = np.empty_like(coverage)
    undefined_probability = np.zeros_like(coverage)
    fallback_probability = np.zeros_like(coverage)
    analytic_boundary_lower = np.zeros_like(coverage)
    summary_rows: list[dict[str, Any]] = []

    for method_index, method in enumerate(METHODS):
        upper = endpoints[method_index]
        covered = upper[None, :] >= p_grid[:, None]
        method_coverage = np.einsum(
            "pk,pk->p",
            pmf,
            covered,
            optimize=True,
        )
        method_coverage = np.clip(method_coverage, 0.0, 1.0)
        expectation = pmf @ upper
        coverage[method_index] = method_coverage
        expected_upper[method_index] = expectation
        undefined_probability[method_index] = pmf @ undefined_flags[method_index].astype(float)
        fallback_probability[method_index] = pmf @ fallback_flags[method_index].astype(float)
        if method in {"bootstrap_percentile", "bootstrap_basic"}:
            lower = np.power(1.0 - p_grid, n)
            lower[0] = 0.0
            analytic_boundary_lower[method_index] = lower

        miscoverage = 1.0 - method_coverage
        signed_excess = miscoverage - alpha
        worst_index = int(np.argmax(miscoverage))
        interior_slice = slice(1, -1) if p_count > 2 else slice(0, p_count)
        interior_values = miscoverage[interior_slice]
        interior_offset = 1 if p_count > 2 else 0
        interior_index = int(np.argmax(interior_values)) + interior_offset
        ordinary_gap = (
            miscoverage - analytic_boundary_lower[method_index]
            if method in {"bootstrap_percentile", "bootstrap_basic"}
            else np.full(p_count, np.nan)
        )
        summary_rows.append(
            {
                "method": method,
                "n": n,
                "alpha": alpha,
                "nominal_coverage": 1.0 - alpha,
                "worst_case_coverage": float(method_coverage[worst_index]),
                "worst_case_miscoverage": float(miscoverage[worst_index]),
                "worst_case_excess_miscoverage": float(
                    max(0.0, signed_excess[worst_index])
                ),
                "worst_case_signed_excess_miscoverage": float(
                    signed_excess[worst_index]
                ),
                "worst_case_p": float(p_grid[worst_index]),
                "average_coverage": float(np.mean(method_coverage)),
                "average_miscoverage": float(np.mean(miscoverage)),
                "average_expected_upper_risk_bound": float(np.mean(expectation)),
                "average_expected_lower_accuracy_bound": float(
                    np.mean(1.0 - expectation)
                ),
                "minimum_expected_upper_risk_bound": float(np.min(expectation)),
                "maximum_expected_upper_risk_bound": float(np.max(expectation)),
                "interior_worst_case_coverage": float(
                    method_coverage[interior_index]
                ),
                "interior_worst_case_miscoverage": float(
                    miscoverage[interior_index]
                ),
                "interior_worst_case_excess_miscoverage": float(
                    max(0.0, signed_excess[interior_index])
                ),
                "interior_worst_case_p": float(p_grid[interior_index]),
                "ordinary_boundary_min_gap": (
                    float(np.nanmin(ordinary_gap))
                    if method in {"bootstrap_percentile", "bootstrap_basic"}
                    else ""
                ),
                "bca_undefined_k_count": (
                    int(undefined_flags[method_index].sum())
                    if method == "bootstrap_bca"
                    else 0
                ),
                "bca_fallback_k_count": (
                    int(fallback_flags[method_index].sum())
                    if method == "bootstrap_bca"
                    else 0
                ),
                "bca_max_undefined_probability": (
                    float(np.max(undefined_probability[method_index]))
                    if method == "bootstrap_bca"
                    else 0.0
                ),
                "bca_max_fallback_probability": (
                    float(np.max(fallback_probability[method_index]))
                    if method == "bootstrap_bca"
                    else 0.0
                ),
                "endpoint_monotone_in_k": bool(
                    np.all(np.diff(upper) >= -1e-12)
                ),
                "endpoint_reversal_count": int(
                    np.count_nonzero(np.diff(upper) < -1e-12)
                ),
                "endpoint_minimum": float(np.min(upper)),
                "endpoint_maximum": float(np.max(upper)),
            }
        )

    return {
        "n": n,
        "alpha": alpha,
        "endpoints": endpoints,
        "raw_endpoints": raw_endpoints,
        "undefined_flags": undefined_flags,
        "fallback_flags": fallback_flags,
        "bca_reason_code": bca["reason_code"],
        "bca_z0": bca["z0"],
        "bca_acceleration": bca["acceleration"],
        "bca_adjusted_probability": bca["adjusted_probability"],
        "bca_less_fraction": bca["less_fraction"],
        "bca_unique_values": bca["unique_values"],
        "coverage": coverage,
        "expected_upper": expected_upper,
        "undefined_probability": undefined_probability,
        "fallback_probability": fallback_probability,
        "analytic_boundary_lower": analytic_boundary_lower,
        "summary_rows": summary_rows,
        "max_probability_sum_error": max_probability_sum_error,
    }


def bounded_ordered_map(
    function: Any,
    payloads: Sequence[Any],
    processes: int,
) -> Iterator[Any]:
    if processes <= 1:
        for payload in payloads:
            yield function(payload)
        return
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(max_workers=processes, mp_context=context) as executor:
        pending: deque[Any] = deque()
        iterator = iter(payloads)
        for _ in range(min(len(payloads), processes * 2)):
            try:
                pending.append(executor.submit(function, next(iterator)))
            except StopIteration:
                break
        while pending:
            future = pending.popleft()
            yield future.result()
            try:
                pending.append(executor.submit(function, next(iterator)))
            except StopIteration:
                pass


def format_float(value: float) -> str:
    if not math.isfinite(float(value)):
        return ""
    return format(float(value), ".15g")


def coverage_csv_block(result: dict[str, Any], p_grid: np.ndarray) -> str:
    n = int(result["n"])
    alpha = float(result["alpha"])
    alpha_text = format(alpha, ".12g")
    blocks: list[str] = []
    for method_index, method in enumerate(METHODS):
        coverage = result["coverage"][method_index]
        expected = result["expected_upper"][method_index]
        undefined_probability = result["undefined_probability"][method_index]
        fallback_probability = result["fallback_probability"][method_index]
        analytic_lower = result["analytic_boundary_lower"][method_index]
        ordinary = method in {"bootstrap_percentile", "bootstrap_basic"}
        lines: list[str] = []
        for index, p_value in enumerate(p_grid):
            method_coverage = float(coverage[index])
            miscoverage = 1.0 - method_coverage
            expected_upper = float(expected[index])
            analytic_text = format_float(analytic_lower[index]) if ordinary else ""
            analytic_excess_text = (
                format_float(max(0.0, analytic_lower[index] - alpha))
                if ordinary
                else ""
            )
            lines.append(
                f"{method},{n},{alpha_text},{format_float(p_value)},"
                f"{format_float(method_coverage)},{format_float(miscoverage)},"
                f"{format_float(expected_upper)},{format_float(1.0 - expected_upper)},"
                f"{format_float(expected_upper - p_value)},"
                f"{format_float(miscoverage - alpha)},{analytic_text},"
                f"{analytic_excess_text},"
                f"{format_float(undefined_probability[index])},"
                f"{format_float(fallback_probability[index])}\n"
            )
        blocks.append("".join(lines))
    return "".join(blocks)


def stress_k_values(n: int) -> list[int]:
    candidates = {
        0,
        1,
        int(round(0.01 * n)),
        int(round(0.05 * n)),
        int(round(0.10 * n)),
        n // 2,
        n - 1,
        n,
    }
    return sorted(min(n, max(0, value)) for value in candidates)


def stress_cell_type(k: int, n: int) -> str:
    if k == 0:
        return "boundary_k0"
    if k == n:
        return "boundary_kn"
    if k == 1:
        return "single_error"
    if k == n - 1:
        return "single_nonerror"
    rate = k / n
    if rate <= 0.02:
        return "very_low_error_rate"
    if rate <= 0.10:
        return "low_error_rate"
    if 0.40 <= rate <= 0.60:
        return "interior_half"
    return "intermediate"


def dense_rank(values: dict[str, float], method: str) -> int:
    target = values[method]
    return 1 + len(
        {
            value
            for other_method, value in values.items()
            if other_method != method and value < target - 1e-15
        }
    )


def sensitivity_worker(payload: tuple[Any, ...]) -> list[dict[str, Any]]:
    (
        n,
        alpha,
        B_values,
        seeds,
        master_seed,
        reference_bca,
        reference_smoothed,
    ) = payload
    support = np.arange(n + 1)
    alpha_code = int(round(alpha * 1_000_000_000))
    rows: list[dict[str, Any]] = []
    for k in stress_k_values(n):
        p_hat_probabilities, _ = normalize_pmf(
            stats.binom.pmf(support, n, k / n)
        )
        p_s = (k + 0.5) / (n + 1.0)
        smoothed_probabilities, _ = normalize_pmf(
            stats.binom.pmf(support, n, p_s)
        )
        references = {
            "bootstrap_bca": float(reference_bca[k]),
            "smoothed_percentile": float(reference_smoothed[k]),
        }
        reference_ranks = {
            method: dense_rank(references, method) for method in references
        }
        for B in B_values:
            for seed in seeds:
                bca_rng = rng_from_components(
                    master_seed,
                    2_001,
                    n,
                    alpha_code,
                    k,
                    B,
                    seed,
                )
                bca_counts = bca_rng.multinomial(B, p_hat_probabilities)
                bca_outcome = bca_from_counts(bca_counts, k, n, alpha)
                smoothed_rng = rng_from_components(
                    master_seed,
                    2_002,
                    n,
                    alpha_code,
                    k,
                    B,
                    seed,
                )
                smoothed_counts = smoothed_rng.multinomial(
                    B, smoothed_probabilities
                )
                smoothed_upper = (
                    empirical_quantile_from_counts(
                        smoothed_counts, 1.0 - alpha
                    )
                    / n
                )
                finite_endpoints = {
                    "bootstrap_bca": float(bca_outcome["upper"]),
                    "smoothed_percentile": float(smoothed_upper),
                }
                finite_ranks = {
                    method: dense_rank(finite_endpoints, method)
                    for method in finite_endpoints
                }
                outcomes = {
                    "bootstrap_bca": bca_outcome,
                    "smoothed_percentile": {
                        "upper": float(smoothed_upper),
                        "raw_upper": float(smoothed_upper),
                        "undefined": False,
                        "fallback": False,
                        "reason": "ok",
                    },
                }
                for method in ("bootstrap_bca", "smoothed_percentile"):
                    endpoint = finite_endpoints[method]
                    reference = references[method]
                    outcome = outcomes[method]
                    rows.append(
                        {
                            "row_type": "cell",
                            "method": method,
                            "n": n,
                            "k": k,
                            "alpha": alpha,
                            "B": B,
                            "seed": seed,
                            "stress_cell_type": stress_cell_type(k, n),
                            "endpoint": endpoint,
                            "raw_endpoint": (
                                ""
                                if not math.isfinite(float(outcome["raw_upper"]))
                                else float(outcome["raw_upper"])
                            ),
                            "reference_endpoint": reference,
                            "endpoint_delta": endpoint - reference,
                            "absolute_endpoint_delta": abs(endpoint - reference),
                            "endpoint_rank": finite_ranks[method],
                            "reference_rank": reference_ranks[method],
                            "rank_change": int(
                                finite_ranks[method] != reference_ranks[method]
                            ),
                            "undefined": int(outcome["undefined"]),
                            "fallback_used": int(outcome["fallback"]),
                            "undefined_reason": outcome["reason"],
                            "undefined_rate": "",
                            "fallback_rate": "",
                            "mean_absolute_endpoint_delta": "",
                            "max_absolute_endpoint_delta": "",
                            "rank_change_rate": "",
                            "n_cells": "",
                        }
                    )
    return rows


def method_specification(
    reference_B: int,
    master_seed: int,
    legacy_audit: dict[str, Any],
) -> dict[str, Any]:
    return {
        "schema_version": "fixed_risk_endpoint_audit.v1",
        "generated_at": utc_now(),
        "estimand": "Population accepted-set error risk p for a prespecified accepted set or threshold.",
        "canonical_orientation": {
            "risk_endpoint": "U_alpha(k,n)",
            "coverage_event": "U_alpha(K,n) >= p with K distributed Binomial(n,p)",
            "reported_lower_accuracy_bound": "1 - U_alpha(k,n)",
            "one_sided_nominal_coverage": "1 - alpha",
            "endpoint_clipping": "[0,1]",
        },
        "quantile_convention": {
            "exact_discrete": "infimum x such that CDF(x) >= q, as scipy.stats.binom.ppf",
            "finite_resample": "nearest-rank empirical quantile: order statistic ceil(q B), clamped to ranks 1 through B",
        },
        "methods": {
            "wilson": {
                "definition": "(p_hat+z^2/(2n)+z*sqrt(p_hat(1-p_hat)/n+z^2/(4n^2)))/(1+z^2/n), z=Phi^-1(1-alpha)",
                "endpoint_type": "one-sided Wilson score upper endpoint",
                "primary_endpoint_exact_given_k_n": True,
                "asserted_exact_finite_sample_guarantee": False,
            },
            "jeffreys": {
                "definition": "Beta quantile Q_(1-alpha)[Beta(k+1/2,n-k+1/2)]",
                "endpoint_type": "one-sided Jeffreys posterior upper endpoint evaluated for frequentist coverage",
                "boundary_convention": "No ad-hoc replacement at k=n; the posterior quantile is retained, so p=1 coverage is explicitly audited.",
                "primary_endpoint_exact_given_k_n": True,
                "asserted_exact_finite_sample_guarantee": False,
            },
            "clopper_pearson": {
                "definition": "Q_(1-alpha)[Beta(k+1,n-k)] for k<n and 1 for k=n",
                "endpoint_type": "one-sided exact Clopper-Pearson upper confidence bound",
                "primary_endpoint_exact_given_k_n": True,
                "asserted_exact_finite_sample_guarantee": True,
            },
            "bootstrap_percentile": {
                "definition": "Q_(1-alpha)[K*/n], K* distributed Binomial(n,k/n)",
                "endpoint_type": "ordinary nonparametric percentile-bootstrap upper endpoint computed from its exact conditional distribution",
                "primary_endpoint_exact_given_k_n": True,
                "seed_independent": True,
                "asserted_exact_finite_sample_guarantee": False,
            },
            "bootstrap_basic": {
                "definition": "clip(2k/n - Q_alpha[K*/n],0,1), K* distributed Binomial(n,k/n)",
                "endpoint_type": "ordinary nonparametric basic-bootstrap upper endpoint computed from its exact conditional distribution",
                "primary_endpoint_exact_given_k_n": True,
                "seed_independent": True,
                "asserted_exact_finite_sample_guarantee": False,
            },
            "bootstrap_bca": {
                "definition": "BCa-adjusted nearest-rank quantile of B nonparametric bootstrap means K*/n with strict-less-than bias correction and delete-one jackknife acceleration",
                "reference_B": reference_B,
                "bias_correction_ties": "strict: number of bootstrap estimates less than k/n divided by B",
                "undefined_rule": "Bias correction is undefined at empirical proportions 0 or 1; acceleration is undefined for a flat jackknife; singular or nonfinite adjustment is also undefined.",
                "operational_fallback": "U_alpha=1 whenever the BCa endpoint is undefined; raw endpoint remains missing and is flagged.",
                "primary_endpoint_exact_given_k_n": False,
                "seed_components": [
                    master_seed,
                    1001,
                    "n",
                    "round(alpha*1e9)",
                    "k",
                    reference_B,
                ],
                "asserted_exact_finite_sample_guarantee": False,
            },
            "smoothed_percentile": {
                "definition": "p_s=(k+1/2)/(n+1); K* distributed Binomial(n,p_s); U_alpha=Q_(1-alpha)[K*/n]",
                "endpoint_type": "plug-in parametric bootstrap smoothed-percentile comparator",
                "not_equivalent_to": [
                    "Beta posterior quantile",
                    "beta-binomial posterior-predictive mixture",
                ],
                "primary_endpoint_exact_given_k_n": True,
                "finite_B_versions": "Nearest-rank quantiles are reported only in bootstrap_sensitivity.csv.",
                "asserted_exact_finite_sample_guarantee": False,
            },
        },
        "legacy_audit": legacy_audit,
    }


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Exact fixed-risk coverage and bootstrap implementation audit."
    )
    parser.add_argument("--output-dir", default=".")
    parser.add_argument("--n-values", default=None)
    parser.add_argument("--alphas", default=None)
    parser.add_argument("--p-step", type=float, default=0.0005)
    parser.add_argument("--processes", type=int, default=3)
    parser.add_argument("--seed", type=int, default=20_260_724)
    parser.add_argument("--bca-reference-B", type=int, default=50_000)
    parser.add_argument(
        "--sensitivity-B",
        default=",".join(str(value) for value in DEFAULT_SENSITIVITY_B),
    )
    parser.add_argument("--sensitivity-seeds", default="0-19")
    parser.add_argument("--legacy-max-file-mb", type=float, default=100.0)
    parser.add_argument("--skip-legacy-discovery", action="store_true")
    parser.add_argument("--quick", action="store_true")
    return parser


def validate_args(args: argparse.Namespace) -> None:
    if args.processes < 1:
        raise ValueError("--processes must be at least 1")
    if args.seed < 0:
        raise ValueError("--seed must be nonnegative")
    if args.bca_reference_B < 2:
        raise ValueError("--bca-reference-B must be at least 2")
    if not math.isfinite(args.legacy_max_file_mb) or args.legacy_max_file_mb <= 0:
        raise ValueError("--legacy-max-file-mb must be positive")


def endpoint_flag_arrays() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    exact = np.asarray(
        [True, True, True, True, True, False, True],
        dtype=bool,
    )
    stochastic = ~exact
    asserted_guarantee = np.asarray(
        [False, False, True, False, False, False, False],
        dtype=bool,
    )
    return exact, stochastic, asserted_guarantee


def run_audit(args: argparse.Namespace) -> dict[str, Any]:
    started = time.monotonic()
    script_path = Path(__file__).resolve()
    task_directory = script_path.parent
    project_root = derive_project_root(script_path)
    output_directory = Path(args.output_dir)
    if not output_directory.is_absolute():
        output_directory = task_directory / output_directory
    output_directory = output_directory.resolve()
    output_directory.mkdir(parents=True, exist_ok=True)

    safe_print(f"[audit] task_directory={task_directory}")
    safe_print(f"[audit] project_root={project_root}")
    safe_print(f"[audit] output_directory={output_directory}")

    if args.skip_legacy_discovery or args.quick:
        legacy_audit = {
            "search_root": relative_display(project_root / "exp", project_root),
            "artifacts": [],
            "source_definitions": [],
            "legacy_smoothed_results": [],
            "errors": [],
            "discovered_n": [],
            "discovered_alphas": [],
            "discovery_skipped": True,
        }
    else:
        safe_print("[audit] inspecting legacy schemas and implementations")
        legacy_audit = audit_legacy_inputs(
            project_root,
            task_directory,
            max_file_bytes=int(args.legacy_max_file_mb * 1024 * 1024),
        )
        safe_print(
            "[audit] legacy artifacts="
            f"{len(legacy_audit['artifacts'])} "
            f"smoothed_results={len(legacy_audit['legacy_smoothed_results'])}"
        )

    requested_n = parse_number_list(args.n_values, "int")
    requested_alphas = parse_number_list(args.alphas, "float")
    if args.quick:
        n_values = sorted(set(requested_n or (5, 12)))
        alphas = sorted(set(requested_alphas or (0.05, 0.10)))
        p_grid = make_probability_grid(0.005)
        reference_B = min(args.bca_reference_B, 2_000)
        sensitivity_B = [400, 2_000]
        sensitivity_seeds = [0, 1]
    else:
        n_values = sorted(
            set(REQUIRED_N)
            | set(legacy_audit["discovered_n"])
            | set(requested_n)
        )
        alphas = sorted(
            set(REQUIRED_ALPHAS)
            | set(legacy_audit["discovered_alphas"])
            | set(requested_alphas)
        )
        p_grid = make_probability_grid(args.p_step)
        reference_B = args.bca_reference_B
        sensitivity_B = sorted(
            set(parse_number_list(args.sensitivity_B, "int"))
        )
        sensitivity_seeds = parse_seed_spec(args.sensitivity_seeds)
    if not n_values or not alphas:
        raise ValueError("The n and alpha grids must both be nonempty")
    if max(n_values) > 5_000:
        raise ValueError(
            "Discovered n exceeds 5000; pass a reviewed --n-values grid with "
            "--skip-legacy-discovery rather than allocating an unsafe lookup."
        )
    if len(p_grid) < 2:
        raise ValueError("The p grid must contain at least two points")

    safe_print(
        f"[audit] n_values={len(n_values)} range={n_values[0]}..{n_values[-1]} "
        f"alphas={alphas} p_points={len(p_grid)}"
    )
    safe_print(
        f"[audit] BCa reference B={reference_B}; sensitivity "
        f"B={sensitivity_B}, seeds={len(sensitivity_seeds)}"
    )

    n_count = len(n_values)
    alpha_count = len(alphas)
    method_count = len(METHODS)
    maximum_n = max(n_values)
    lookup_shape = (n_count, alpha_count, method_count, maximum_n + 1)
    upper_lookup = np.full(lookup_shape, np.nan, dtype=np.float64)
    raw_upper_lookup = np.full(lookup_shape, np.nan, dtype=np.float64)
    lower_accuracy_lookup = np.full(lookup_shape, np.nan, dtype=np.float64)
    undefined_lookup = np.zeros(lookup_shape, dtype=bool)
    fallback_lookup = np.zeros(lookup_shape, dtype=bool)
    valid_k_mask = np.zeros((n_count, maximum_n + 1), dtype=bool)
    bca_reason_code = np.zeros((n_count, alpha_count, maximum_n + 1), dtype=np.int16)
    bca_z0 = np.full((n_count, alpha_count, maximum_n + 1), np.nan)
    bca_acceleration = np.full_like(bca_z0, np.nan)
    bca_adjusted_probability = np.full_like(bca_z0, np.nan)
    bca_less_fraction = np.full_like(bca_z0, np.nan)
    bca_unique_values = np.zeros(
        (n_count, alpha_count, maximum_n + 1), dtype=np.int32
    )
    for n_index, n in enumerate(n_values):
        valid_k_mask[n_index, : n + 1] = True

    n_index_lookup = {n: index for index, n in enumerate(n_values)}
    alpha_index_lookup = {alpha: index for index, alpha in enumerate(alphas)}
    payloads = [
        (n, alpha, len(p_grid), reference_B, args.seed)
        for n in n_values
        for alpha in alphas
    ]
    total_tasks = len(payloads)
    summary_rows: list[dict[str, Any]] = []
    coverage_row_count = 0
    max_probability_sum_error = 0.0
    coverage_path = output_directory / OUTPUT_NAMES["coverage_curves"]
    coverage_header = (
        "method,n,alpha,p,coverage,miscoverage,"
        "expected_upper_risk_bound,expected_lower_accuracy_bound,"
        "expected_slack,excess_miscoverage,"
        "analytic_k0_miscoverage_lower_bound,"
        "analytic_excess_miscoverage_lower_bound,"
        "bca_undefined_probability,bca_fallback_probability\n"
    )

    safe_print(f"[coverage] computing {total_tasks} (n, alpha) tasks")
    with atomic_target(coverage_path) as temporary_path:
        with gzip.open(
            temporary_path,
            "wt",
            encoding="utf-8",
            newline="",
            compresslevel=6,
        ) as coverage_handle:
            coverage_handle.write(coverage_header)
            for completed, result in enumerate(
                bounded_ordered_map(
                    coverage_worker,
                    payloads,
                    min(3, args.processes),
                ),
                start=1,
            ):
                n = int(result["n"])
                alpha = round(float(result["alpha"]), 12)
                n_index = n_index_lookup[n]
                alpha_index = alpha_index_lookup[alpha]
                upper_lookup[
                    n_index, alpha_index, :, : n + 1
                ] = result["endpoints"]
                raw_upper_lookup[
                    n_index, alpha_index, :, : n + 1
                ] = result["raw_endpoints"]
                lower_accuracy_lookup[
                    n_index, alpha_index, :, : n + 1
                ] = 1.0 - result["endpoints"]
                undefined_lookup[
                    n_index, alpha_index, :, : n + 1
                ] = result["undefined_flags"]
                fallback_lookup[
                    n_index, alpha_index, :, : n + 1
                ] = result["fallback_flags"]
                bca_reason_code[
                    n_index, alpha_index, : n + 1
                ] = result["bca_reason_code"]
                bca_z0[n_index, alpha_index, : n + 1] = result["bca_z0"]
                bca_acceleration[
                    n_index, alpha_index, : n + 1
                ] = result["bca_acceleration"]
                bca_adjusted_probability[
                    n_index, alpha_index, : n + 1
                ] = result["bca_adjusted_probability"]
                bca_less_fraction[
                    n_index, alpha_index, : n + 1
                ] = result["bca_less_fraction"]
                bca_unique_values[
                    n_index, alpha_index, : n + 1
                ] = result["bca_unique_values"]
                coverage_handle.write(coverage_csv_block(result, p_grid))
                coverage_row_count += method_count * len(p_grid)
                summary_rows.extend(result["summary_rows"])
                max_probability_sum_error = max(
                    max_probability_sum_error,
                    float(result["max_probability_sum_error"]),
                )
                if (
                    completed == 1
                    or completed == total_tasks
                    or completed % max(1, total_tasks // 20) == 0
                ):
                    safe_print(
                        f"[coverage] {completed}/{total_tasks} "
                        f"n={n} alpha={alpha:g}"
                    )

    expected_coverage_rows = (
        n_count * alpha_count * method_count * len(p_grid)
    )
    summary_fieldnames = [
        "method",
        "n",
        "alpha",
        "nominal_coverage",
        "worst_case_coverage",
        "worst_case_miscoverage",
        "worst_case_excess_miscoverage",
        "worst_case_signed_excess_miscoverage",
        "worst_case_p",
        "average_coverage",
        "average_miscoverage",
        "average_expected_upper_risk_bound",
        "average_expected_lower_accuracy_bound",
        "minimum_expected_upper_risk_bound",
        "maximum_expected_upper_risk_bound",
        "interior_worst_case_coverage",
        "interior_worst_case_miscoverage",
        "interior_worst_case_excess_miscoverage",
        "interior_worst_case_p",
        "ordinary_boundary_min_gap",
        "bca_undefined_k_count",
        "bca_fallback_k_count",
        "bca_max_undefined_probability",
        "bca_max_fallback_probability",
        "endpoint_monotone_in_k",
        "endpoint_reversal_count",
        "endpoint_minimum",
        "endpoint_maximum",
    ]
    summary_path = output_directory / OUTPUT_NAMES["coverage_summary"]
    summary_count = atomic_write_csv(
        summary_path, summary_fieldnames, summary_rows
    )
    safe_print(f"[coverage] wrote rows={coverage_row_count} summaries={summary_count}")

    exact_flags, stochastic_flags, guarantee_flags = endpoint_flag_arrays()
    endpoint_path = output_directory / OUTPUT_NAMES["endpoint_lookup"]
    atomic_write_npz(
        endpoint_path,
        U_alpha=upper_lookup,
        lower_accuracy_bound=lower_accuracy_lookup,
        raw_U_alpha=raw_upper_lookup,
        undefined_flags=undefined_lookup,
        fallback_flags=fallback_lookup,
        valid_k_mask=valid_k_mask,
        method_names=np.asarray(METHODS, dtype="U32"),
        n_values=np.asarray(n_values, dtype=np.int64),
        alphas=np.asarray(alphas, dtype=np.float64),
        exact_endpoint_flags=exact_flags,
        stochastic_endpoint_flags=stochastic_flags,
        asserted_finite_sample_guarantee_flags=guarantee_flags,
        bca_reason_code=bca_reason_code,
        bca_z0=bca_z0,
        bca_acceleration=bca_acceleration,
        bca_adjusted_probability=bca_adjusted_probability,
        bca_less_fraction=bca_less_fraction,
        bca_unique_resample_values=bca_unique_values,
        bca_reference_B=np.asarray(reference_B, dtype=np.int64),
        master_seed=np.asarray(args.seed, dtype=np.int64),
        p_grid=p_grid,
    )
    safe_print(f"[endpoint] wrote {endpoint_path.name}")

    sensitivity_path = output_directory / OUTPUT_NAMES["bootstrap_sensitivity"]
    sensitivity_fields = [
        "row_type",
        "method",
        "n",
        "k",
        "alpha",
        "B",
        "seed",
        "stress_cell_type",
        "endpoint",
        "raw_endpoint",
        "reference_endpoint",
        "endpoint_delta",
        "absolute_endpoint_delta",
        "endpoint_rank",
        "reference_rank",
        "rank_change",
        "undefined",
        "fallback_used",
        "undefined_reason",
        "undefined_rate",
        "fallback_rate",
        "mean_absolute_endpoint_delta",
        "max_absolute_endpoint_delta",
        "rank_change_rate",
        "n_cells",
    ]
    sensitivity_payloads: list[tuple[Any, ...]] = []
    for n in n_values:
        n_index = n_index_lookup[n]
        for alpha in alphas:
            alpha_index = alpha_index_lookup[alpha]
            sensitivity_payloads.append(
                (
                    n,
                    alpha,
                    tuple(sensitivity_B),
                    tuple(sensitivity_seeds),
                    args.seed,
                    upper_lookup[
                        n_index,
                        alpha_index,
                        METHOD_INDEX["bootstrap_bca"],
                        : n + 1,
                    ].copy(),
                    upper_lookup[
                        n_index,
                        alpha_index,
                        METHOD_INDEX["smoothed_percentile"],
                        : n + 1,
                    ].copy(),
                )
            )
    aggregate: dict[tuple[str, int, int], dict[str, float]] = defaultdict(
        lambda: {
            "count": 0.0,
            "undefined": 0.0,
            "fallback": 0.0,
            "sum_absolute_delta": 0.0,
            "max_absolute_delta": 0.0,
            "rank_change": 0.0,
        }
    )
    sensitivity_cell_rows = 0
    sensitivity_aggregate_rows = 0
    safe_print(
        f"[sensitivity] computing {len(sensitivity_payloads)} "
        "(n, alpha) stress tasks"
    )
    with atomic_target(sensitivity_path) as temporary_path:
        with temporary_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=sensitivity_fields,
                extrasaction="ignore",
            )
            writer.writeheader()
            for completed, rows in enumerate(
                bounded_ordered_map(
                    sensitivity_worker,
                    sensitivity_payloads,
                    min(3, args.processes),
                ),
                start=1,
            ):
                for row in rows:
                    writer.writerow(row)
                    sensitivity_cell_rows += 1
                    key = (str(row["method"]), int(row["B"]), int(row["seed"]))
                    item = aggregate[key]
                    item["count"] += 1.0
                    item["undefined"] += float(row["undefined"])
                    item["fallback"] += float(row["fallback_used"])
                    absolute_delta = float(row["absolute_endpoint_delta"])
                    item["sum_absolute_delta"] += absolute_delta
                    item["max_absolute_delta"] = max(
                        item["max_absolute_delta"], absolute_delta
                    )
                    item["rank_change"] += float(row["rank_change"])
                if (
                    completed == 1
                    or completed == len(sensitivity_payloads)
                    or completed % max(1, len(sensitivity_payloads) // 10) == 0
                ):
                    safe_print(
                        f"[sensitivity] {completed}/{len(sensitivity_payloads)}"
                    )
            for (method, B, seed), item in sorted(aggregate.items()):
                count = item["count"]
                writer.writerow(
                    {
                        "row_type": "aggregate",
                        "method": method,
                        "n": "",
                        "k": "",
                        "alpha": "",
                        "B": B,
                        "seed": seed,
                        "stress_cell_type": "all_stress_cells",
                        "endpoint": "",
                        "raw_endpoint": "",
                        "reference_endpoint": "",
                        "endpoint_delta": "",
                        "absolute_endpoint_delta": "",
                        "endpoint_rank": "",
                        "reference_rank": "",
                        "rank_change": "",
                        "undefined": "",
                        "fallback_used": "",
                        "undefined_reason": "",
                        "undefined_rate": item["undefined"] / count,
                        "fallback_rate": item["fallback"] / count,
                        "mean_absolute_endpoint_delta": (
                            item["sum_absolute_delta"] / count
                        ),
                        "max_absolute_endpoint_delta": item["max_absolute_delta"],
                        "rank_change_rate": item["rank_change"] / count,
                        "n_cells": int(count),
                    }
                )
                sensitivity_aggregate_rows += 1
            handle.flush()
            os.fsync(handle.fileno())
    safe_print(
        f"[sensitivity] wrote cells={sensitivity_cell_rows} "
        f"aggregates={sensitivity_aggregate_rows}"
    )

    specification = method_specification(
        reference_B, args.seed, legacy_audit
    )
    specification_path = output_directory / OUTPUT_NAMES["method_specification"]
    atomic_write_json(specification_path, specification)

    valid_upper_values = upper_lookup[
        np.broadcast_to(
            valid_k_mask[:, None, None, :],
            upper_lookup.shape,
        )
    ]
    endpoints_in_range = bool(
        np.all(np.isfinite(valid_upper_values))
        and np.all(valid_upper_values >= 0.0)
        and np.all(valid_upper_values <= 1.0)
    )
    deterministic_methods = {
        "wilson",
        "jeffreys",
        "clopper_pearson",
        "bootstrap_percentile",
        "bootstrap_basic",
        "smoothed_percentile",
    }
    deterministic_monotonic = bool(
        all(
            bool(row["endpoint_monotone_in_k"])
            for row in summary_rows
            if row["method"] in deterministic_methods
        )
    )
    bca_reversal_count = int(
        sum(
            int(row["endpoint_reversal_count"])
            for row in summary_rows
            if row["method"] == "bootstrap_bca"
        )
    )
    ordinary_rows = [
        row
        for row in summary_rows
        if row["method"] in {"bootstrap_percentile", "bootstrap_basic"}
    ]
    ordinary_min_gap = min(
        float(row["ordinary_boundary_min_gap"]) for row in ordinary_rows
    )
    cp_max_excess = max(
        float(row["worst_case_excess_miscoverage"])
        for row in summary_rows
        if row["method"] == "clopper_pearson"
    )
    bca_undefined_count = int(
        undefined_lookup[:, :, METHOD_INDEX["bootstrap_bca"], :].sum()
    )
    bca_fallback_count = int(
        fallback_lookup[:, :, METHOD_INDEX["bootstrap_bca"], :].sum()
    )
    exact_repeat_pass = True
    for n in n_values:
        for alpha in alphas:
            first = deterministic_endpoints(n, alpha)
            second = deterministic_endpoints(n, alpha)
            if not (
                np.array_equal(
                    first[METHOD_INDEX["bootstrap_percentile"]],
                    second[METHOD_INDEX["bootstrap_percentile"]],
                )
                and np.array_equal(
                    first[METHOD_INDEX["bootstrap_basic"]],
                    second[METHOD_INDEX["bootstrap_basic"]],
                )
            ):
                exact_repeat_pass = False
                break

    legacy_smoothed = legacy_audit["legacy_smoothed_results"]
    legacy_classified = bool(
        all(
            item["mapping_status"] == "verified_canonical_definition"
            or item["mapping_status"].startswith("unusable_")
            for item in legacy_smoothed
        )
    )
    checks = {
        "complete_fixed_p_curves": coverage_row_count == expected_coverage_rows,
        "complete_summary_cells": summary_count
        == n_count * alpha_count * method_count,
        "binomial_probability_sums_within_1e-10": (
            max_probability_sum_error <= 1e-10
        ),
        "all_operational_endpoints_finite_and_in_unit_interval": endpoints_in_range,
        "deterministic_endpoints_monotone_in_k": deterministic_monotonic,
        "ordinary_percentile_and_basic_seed_independent": exact_repeat_pass,
        "ordinary_bootstrap_k0_analytic_lower_bound_within_1e-10": (
            ordinary_min_gap >= -1e-10
        ),
        "clopper_pearson_finite_sample_coverage": cp_max_excess <= 1e-10,
        "bca_undefined_events_counted": bca_undefined_count > 0,
        "bca_fallback_events_counted": (
            bca_fallback_count == bca_undefined_count
        ),
        "legacy_smoothed_rows_classified": legacy_classified,
    }
    overall_pass = bool(all(checks.values()))

    by_method: dict[str, Any] = {}
    for method in METHODS:
        rows = [row for row in summary_rows if row["method"] == method]
        worst = max(
            rows,
            key=lambda row: float(row["worst_case_excess_miscoverage"]),
        )
        interior_worst = max(
            rows,
            key=lambda row: float(
                row["interior_worst_case_excess_miscoverage"]
            ),
        )
        by_method[method] = {
            "maximum_excess_miscoverage": float(
                worst["worst_case_excess_miscoverage"]
            ),
            "worst_n": int(worst["n"]),
            "worst_alpha": float(worst["alpha"]),
            "worst_p": float(worst["worst_case_p"]),
            "maximum_interior_excess_miscoverage": float(
                interior_worst["interior_worst_case_excess_miscoverage"]
            ),
            "interior_worst_n": int(interior_worst["n"]),
            "interior_worst_alpha": float(interior_worst["alpha"]),
            "interior_worst_p": float(interior_worst["interior_worst_case_p"]),
            "mean_uniform_grid_coverage": float(
                np.mean([float(row["average_coverage"]) for row in rows])
            ),
        }

    sensitivity_summary: dict[str, Any] = {}
    for (method, B, seed), item in sorted(aggregate.items()):
        method_item = sensitivity_summary.setdefault(method, {})
        B_item = method_item.setdefault(str(B), [])
        count = item["count"]
        B_item.append(
            {
                "seed": seed,
                "undefined_rate": item["undefined"] / count,
                "fallback_rate": item["fallback"] / count,
                "mean_absolute_endpoint_delta": (
                    item["sum_absolute_delta"] / count
                ),
                "max_absolute_endpoint_delta": item["max_absolute_delta"],
                "rank_change_rate": item["rank_change"] / count,
                "n_cells": int(count),
            }
        )

    definition_classes = sorted(
        {
            item["definition"]
            for item in legacy_smoothed
            if item["definition"] != "unverified_smoothed_implementation"
        }
    )
    research_seed: dict[str, Any] | None = None
    if len(definition_classes) >= 2:
        research_seed = {
            "title": "One smoothed-bootstrap label concealed incompatible inferential targets",
            "summary": (
                "The legacy artifact audit found the same smoothed-bootstrap "
                "label attached to both Beta-posterior endpoints and "
                "beta-binomial posterior-predictive mixtures. These objects "
                "target different distributions and neither matches the "
                "canonical plug-in Binomial smoothed-percentile comparator."
            ),
            "seed_type": "implementation_contradiction",
            "trigger": {
                "distinct_verified_legacy_definition_classes": definition_classes,
                "legacy_smoothed_artifact_count": len(legacy_smoothed),
                "usable_legacy_artifact_count": sum(
                    int(item["usable_in_canonical_comparison"])
                    for item in legacy_smoothed
                ),
            },
            "follow_up_questions": [
                "How often do published smoothed-bootstrap labels conflate posterior, posterior-predictive, and plug-in bootstrap endpoints?",
                "How much of the reported small-sample ranking changes after definitions are provenance-verified?",
                "Can a reporting standard prevent inferential-target drift in resampling comparisons?",
            ],
            "tags": [
                "bootstrap",
                "implementation_audit",
                "posterior_predictive",
                "selective_risk",
                "reproducibility",
            ],
            "confidence": "high",
            "evidence_paths": [
                OUTPUT_NAMES["method_specification"],
                OUTPUT_NAMES["coverage_summary"],
                OUTPUT_NAMES["bootstrap_sensitivity"],
            ],
        }
        atomic_write_json(
            output_directory / OUTPUT_NAMES["research_seed"],
            research_seed,
        )

    result_payload: dict[str, Any] = {
        "status": "success" if overall_pass else "completed_with_failed_checks",
        "task": "Exact fixed-risk coverage and implementation audit",
        "generated_at": utc_now(),
        "runtime_seconds": time.monotonic() - started,
        "script_path": str(script_path),
        "project_root": str(project_root),
        "output_directory": str(output_directory),
        "runtime_inventory": runtime_inventory(),
        "configuration": {
            "n_values": n_values,
            "alphas": alphas,
            "p_min": float(p_grid[0]),
            "p_max": float(p_grid[-1]),
            "p_step": float(p_grid[1] - p_grid[0]),
            "p_points": len(p_grid),
            "methods": list(METHODS),
            "processes": min(3, args.processes),
            "master_seed": args.seed,
            "bca_reference_B": reference_B,
            "sensitivity_B": sensitivity_B,
            "sensitivity_seeds": sensitivity_seeds,
            "quick_mode": bool(args.quick),
        },
        "artifacts": {
            "endpoint_lookup": {
                "path": OUTPUT_NAMES["endpoint_lookup"],
                "shape": list(lookup_shape),
            },
            "coverage_curves": {
                "path": OUTPUT_NAMES["coverage_curves"],
                "rows": coverage_row_count,
            },
            "coverage_summary": {
                "path": OUTPUT_NAMES["coverage_summary"],
                "rows": summary_count,
            },
            "bootstrap_sensitivity": {
                "path": OUTPUT_NAMES["bootstrap_sensitivity"],
                "cell_rows": sensitivity_cell_rows,
                "aggregate_rows": sensitivity_aggregate_rows,
            },
            "method_specification": {
                "path": OUTPUT_NAMES["method_specification"]
            },
        },
        "checks": checks,
        "overall_pass": overall_pass,
        "key_metrics": {
            "maximum_binomial_probability_sum_error": max_probability_sum_error,
            "ordinary_bootstrap_min_analytic_lower_bound_gap": ordinary_min_gap,
            "clopper_pearson_maximum_excess_miscoverage": cp_max_excess,
            "bca_reference_undefined_endpoint_count": bca_undefined_count,
            "bca_reference_fallback_endpoint_count": bca_fallback_count,
            "bca_reference_endpoint_reversal_count": bca_reversal_count,
            "legacy_smoothed_artifact_count": len(legacy_smoothed),
            "legacy_smoothed_usable_count": sum(
                int(item["usable_in_canonical_comparison"])
                for item in legacy_smoothed
            ),
            "legacy_smoothed_definition_classes": definition_classes,
            "coverage_by_method": by_method,
            "sensitivity_by_method_B_seed": sensitivity_summary,
        },
    }
    if research_seed is not None:
        result_payload["research_seed"] = research_seed
        result_payload["artifacts"]["research_seed"] = {
            "path": OUTPUT_NAMES["research_seed"]
        }
    results_path = output_directory / OUTPUT_NAMES["results"]
    atomic_write_json(results_path, result_payload)
    safe_print(
        f"[done] status={result_payload['status']} "
        f"runtime={result_payload['runtime_seconds']:.1f}s"
    )
    return result_payload


def main() -> int:
    parser = make_parser()
    args: argparse.Namespace | None = None
    try:
        args = parser.parse_args()
        validate_args(args)
        result = run_audit(args)
        return 0 if result["overall_pass"] else 2
    except KeyboardInterrupt:
        safe_print("[error] interrupted", file=sys.stderr)
        return 130
    except Exception as exc:
        safe_print(
            f"[error] {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        traceback.print_exc()
        try:
            script_directory = Path(__file__).resolve().parent
            output_directory = script_directory
            if args is not None:
                requested_output = Path(args.output_dir)
                output_directory = (
                    requested_output
                    if requested_output.is_absolute()
                    else script_directory / requested_output
                )
            atomic_write_json(
                output_directory.resolve() / OUTPUT_NAMES["results"],
                {
                    "status": "failed",
                    "generated_at": utc_now(),
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                },
            )
        except Exception as write_error:
            safe_print(
                f"[error] could not write failure results.json: {write_error}",
                file=sys.stderr,
            )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())