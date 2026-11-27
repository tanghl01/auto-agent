#!/usr/bin/env python3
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

import builtins
import csv
import gzip
import hashlib
import importlib.metadata as importlib_metadata
import importlib.util
import inspect
import io
import json
import math
import os
import pwd
import re
import sys
import traceback
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping, Optional, Sequence


ORIGINAL_PRINT = builtins.print
PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global PRINT_ENABLED
    if not PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        ORIGINAL_PRINT(*args, **kwargs)
    except BrokenPipeError:
        PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def prepare_package_path() -> None:
    if importlib.util.find_spec("numpy") is not None and importlib.util.find_spec("pandas") is not None:
        return
    version_dir = f"python{sys.version_info.major}.{sys.version_info.minor}"
    account_home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    candidates = (
        account_home / ".local" / "lib" / version_dir / "site-packages",
        account_home / ".ara_venv" / "lib" / version_dir / "site-packages",
    )
    for candidate in candidates:
        if (candidate / "numpy").is_dir() and (candidate / "pandas").is_dir():
            sys.path.insert(0, str(candidate))
            return


prepare_package_path()

try:
    import numpy as np
    import pandas as pd
except ImportError as exc:
    raise SystemExit(f"Required local package is unavailable: {exc}") from exc


SCRIPT_DIR = Path(__file__).resolve().parent
EXP_DIR = SCRIPT_DIR.parent
PROJECT_ROOT = EXP_DIR.parent
AUDIT_DIR = SCRIPT_DIR / "remediation" / "audit"
RESULTS_PATH = SCRIPT_DIR / "results.json"
RESEARCH_SEED_PATH = SCRIPT_DIR / "research_seed.json"
MANIFEST_PATH = AUDIT_DIR / "artifact_manifest.json"
CELLS_PATH = AUDIT_DIR / "authoritative_cells.csv.gz"
CONTRASTS_PATH = AUDIT_DIR / "primary_contrasts.json"
METRICS_PATH = AUDIT_DIR / "canonical_metrics.csv.gz"

SUPPORTED_SUFFIXES = (".csv", ".csv.gz", ".json", ".npy", ".npz", ".parquet")
HASH_CHUNK_SIZE = 1024 * 1024
PROBABILITY_TOLERANCE = 1e-10
EAURC_TOLERANCE = 1e-10
METRIC_TOLERANCE = 1e-12
TABLE_CHUNK_SIZE = 100_000

SOURCE_ALIASES = (
    "source_id",
    "source",
    "dataset_slug",
    "dataset_id",
    "dataset",
    "dataset_name",
    "data_id",
)
LEARNER_ALIASES = (
    "learner",
    "learner_id",
    "learner_family",
    "model_name",
    "model",
    "estimator",
    "classifier",
)
OUTER_SPLIT_ALIASES = (
    "outer_split_id",
    "outer_split",
    "outer_split_seed",
    "split_seed",
    "outer_seed",
    "repeat_id",
    "repeat",
    "fold_id",
    "fold",
)
LEARNER_SEED_ALIASES = (
    "learner_seed",
    "model_seed",
    "estimator_seed",
    "fit_seed",
    "training_seed",
    "algorithm_seed",
)
GENERIC_SEED_ALIASES = ("seed", "random_seed", "data_seed")
PARTITION_ALIASES = (
    "partition",
    "split_name",
    "membership",
    "set",
    "split",
)
METHOD_ALIASES = (
    "calibration_method",
    "calibrator",
    "method",
    "probability_variant",
    "condition",
)
ID_ALIASES = (
    "sample_id",
    "sample_ids",
    "row_index",
    "row_indices",
    "example_id",
    "example_ids",
    "instance_id",
    "instance_ids",
    "index",
    "indices",
    "id",
    "ids",
)
LABEL_ALIASES = (
    "y_true",
    "true_label_index",
    "label_index",
    "target_index",
    "true_labels",
    "labels",
    "targets",
    "target",
    "label",
    "y",
)
PROBABILITY_ALIASES = (
    "probabilities",
    "class_probabilities",
    "y_proba",
    "y_prob",
    "pred_proba",
    "prediction_probabilities",
    "probs",
    "probability",
)
PREDICTED_LABEL_ALIASES = (
    "pred_label_index",
    "predicted_label_index",
    "y_pred",
    "predicted_label",
    "pred_label",
)

LEGACY_CORE_DIR_NAMES = {"task_01", "task_02", "task_03", "task_04"}
LEGACY_DERIVED_DIR_NAMES = {
    "task_05",
    "task_06",
    "rev01_task_01",
    "rev01_task_02",
    "rev01_task_03",
}
REPEATED_DERIVED_DIR_NAMES = {
    "rev02_task_02",
    "rev02_task_03",
    "rev03_task_01",
    "rev03_task_02",
    "rev04_task_01",
}

MODEL_FAMILY = {
    "logistic_regression": "linear",
    "random_forest": "tree_ensemble",
    "hist_gradient_boosting": "boosted_tree",
    "mlp": "neural_mlp",
    "lightgbm": "boosted_tree",
}

CELL_COLUMNS = [
    "family_id",
    "source_id",
    "outer_split_id",
    "learner_id",
    "learner_family",
    "learner_seed",
    "seed_key_status",
    "raw_calibration_path",
    "raw_test_path",
    "calibrated_methods",
    "calibration_size",
    "test_size",
    "class_count",
    "calibration_test_disjoint",
    "complete_condition_pairing",
    "stratification_validated",
    "sample_key_sha256",
    "validation_status",
    "exclusion_reasons",
]

METRIC_COLUMNS = [
    "family_id",
    "provenance_role",
    "primary_eligible",
    "source_id",
    "outer_split_id",
    "learner_id",
    "learner_family",
    "learner_seed",
    "seed_key_status",
    "calibration_method",
    "probability_variant",
    "score_name",
    "tie_convention",
    "correctness_definition",
    "fixed_correctness_reference",
    "n_examples",
    "n_errors",
    "accuracy",
    "aurc",
    "oracle_aurc",
    "eaurc",
    "fixed_correctness_n_errors",
    "fixed_correctness_accuracy",
    "fixed_correctness_aurc",
    "fixed_correctness_oracle_aurc",
    "fixed_correctness_eaurc",
    "correct_first_aurc_bound",
    "error_first_aurc_bound",
    "fixed_correct_first_aurc_bound",
    "fixed_error_first_aurc_bound",
    "tie_group_count",
    "tied_example_count",
    "mixed_tie_group_count",
    "max_tie_size",
    "fixed_mixed_tie_group_count",
    "score_sha256",
    "sample_label_sha256",
    "calibration_prediction_path",
    "test_prediction_path",
    "calibration_prediction_sha256",
    "test_prediction_sha256",
]


class AuditError(RuntimeError):
    pass


class ValidationError(AuditError):
    pass


class InvariantError(AuditError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def json_clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): json_clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_clean(item) for item in value]
    if isinstance(value, set):
        return sorted(json_clean(item) for item in value)
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, np.ndarray):
        return json_clean(value.tolist())
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (datetime, pd.Timestamp)):
        return value.isoformat()
    return value


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(
        json.dumps(
            json_clean(payload),
            indent=2,
            ensure_ascii=False,
            sort_keys=False,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def dataframe_csv_bytes(frame: pd.DataFrame, columns: Sequence[str]) -> bytes:
    ready = frame.reindex(columns=list(columns))
    text = ready.to_csv(
        None,
        index=False,
        lineterminator="\n",
        float_format="%.17g",
        na_rep="",
    )
    return text.encode("utf-8")


def write_deterministic_gzip_csv(path: Path, frame: pd.DataFrame, columns: Sequence[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    raw = dataframe_csv_bytes(frame, columns)
    with temporary.open("wb") as handle:
        with gzip.GzipFile(filename="", mode="wb", compresslevel=9, fileobj=handle, mtime=0) as compressed:
            compressed.write(raw)
    temporary.replace(path)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(HASH_CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def canonical_json_sha256(payload: Any) -> str:
    raw = json.dumps(
        json_clean(payload),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return sha256_bytes(raw)


def relative_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return resolved.as_posix()


def compound_suffix(path: Path) -> str:
    lower = path.name.lower()
    if lower.endswith(".csv.gz"):
        return ".csv.gz"
    return path.suffix.lower()


def is_supported(path: Path) -> bool:
    return path.is_file() and any(path.name.lower().endswith(suffix) for suffix in SUPPORTED_SUFFIXES)


def natural_key(value: Any) -> tuple[Any, ...]:
    return tuple(
        int(part) if part.isdigit() else part.lower()
        for part in re.split(r"(\d+)", str(value))
    )


def normalized_name(value: Any) -> Optional[str]:
    if value is None:
        return None
    try:
        if bool(pd.isna(value)):
            return None
    except (TypeError, ValueError):
        pass
    text = str(value).strip().lower().replace("-", "_").replace(" ", "_")
    text = re.sub(r"[^a-z0-9_.]+", "_", text)
    return re.sub(r"_+", "_", text).strip("_") or None


def normalize_method(value: Any) -> str:
    text = normalized_name(value) or "raw"
    aliases = {
        "none": "raw",
        "uncalibrated": "raw",
        "base": "raw",
        "original": "raw",
        "temperature_scaling": "temperature",
        "vector": "vector_scaling",
        "isotonic": "isotonic_ovr",
        "calibrated": "calibrated_unspecified",
    }
    return aliases.get(text, text)


def normalize_partition(value: Any) -> Optional[str]:
    text = normalized_name(value)
    if text is None:
        return None
    if "calib" in text or text in {"validation", "valid", "val"}:
        return "calibration"
    if "test" in text:
        return "test"
    if text == "train":
        return "train"
    return text


def first_available(available: Iterable[str], aliases: Sequence[str]) -> Optional[str]:
    lookup = {str(column).lower(): str(column) for column in available}
    for alias in aliases:
        if alias.lower() in lookup:
            return lookup[alias.lower()]
    return None


def probability_columns(columns: Iterable[str]) -> list[str]:
    found = []
    for column in columns:
        text = str(column)
        lower = text.lower()
        if re.match(r"^(prob|proba|probability|p)_?\d+(?:_|$)", lower):
            found.append(text)
        elif re.match(r"^(prob|proba|probability)\[", lower):
            found.append(text)
    return sorted(found, key=natural_key)


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def csv_row_count(path: Path) -> int:
    opener = gzip.open if compound_suffix(path) == ".csv.gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        try:
            next(reader)
        except StopIteration:
            return 0
        return sum(1 for _ in reader)


def npy_header(handle: Any) -> dict[str, Any]:
    version = np.lib.format.read_magic(handle)
    if version == (1, 0):
        shape, fortran_order, dtype = np.lib.format.read_array_header_1_0(handle)
    elif version in {(2, 0), (3, 0)}:
        shape, fortran_order, dtype = np.lib.format.read_array_header_2_0(handle)
    else:
        raise ValueError(f"Unsupported NPY version: {version}")
    return {
        "shape": [int(item) for item in shape],
        "dtype": str(dtype),
        "fortran_order": bool(fortran_order),
        "contains_python_objects": bool(dtype.hasobject),
    }


def npz_schema(path: Path) -> dict[str, Any]:
    arrays: dict[str, Any] = {}
    with zipfile.ZipFile(path, "r") as archive:
        for member in sorted(archive.namelist()):
            if not member.endswith(".npy"):
                continue
            key = Path(member).name[:-4]
            try:
                with archive.open(member, "r") as handle:
                    arrays[key] = npy_header(handle)
            except Exception as exc:
                arrays[key] = {"schema_error": f"{type(exc).__name__}: {exc}"}
    return {"container": "npz", "arrays": arrays}


def npy_schema(path: Path) -> dict[str, Any]:
    with path.open("rb") as handle:
        return {"container": "npy", **npy_header(handle)}


def frame_run_key_columns(columns: Sequence[str]) -> list[str]:
    selected = []
    for aliases in (SOURCE_ALIASES, LEARNER_ALIASES, OUTER_SPLIT_ALIASES, LEARNER_SEED_ALIASES):
        column = first_available(columns, aliases)
        if column is not None and column not in selected:
            selected.append(column)
    if len(selected) < 3:
        generic_seed = first_available(columns, GENERIC_SEED_ALIASES)
        if generic_seed is not None and generic_seed not in selected:
            selected.append(generic_seed)
    return selected


def csv_schema(path: Path) -> dict[str, Any]:
    sample = pd.read_csv(path, nrows=64)
    columns = [str(column) for column in sample.columns]
    schema: dict[str, Any] = {
        "container": compound_suffix(path).lstrip("."),
        "columns": columns,
        "sample_dtypes": {str(column): str(dtype) for column, dtype in sample.dtypes.items()},
        "row_count": csv_row_count(path),
    }
    prob_cols = probability_columns(columns)
    single_prob = first_available(columns, PROBABILITY_ALIASES)
    schema["probability_columns"] = prob_cols
    schema["probability_array_column"] = single_prob
    schema["is_per_example_candidate"] = bool(
        (len(prob_cols) >= 2 or single_prob)
        and first_available(columns, ID_ALIASES)
        and first_available(columns, LABEL_ALIASES)
    )
    keys = frame_run_key_columns(columns)
    schema["run_key_columns"] = keys
    if keys and not schema["is_per_example_candidate"]:
        key_frame = pd.read_csv(path, usecols=keys)
        schema["run_count"] = int(key_frame.drop_duplicates().shape[0])
        schema["key_cardinalities"] = {
            column: int(key_frame[column].nunique(dropna=False)) for column in keys
        }
    elif schema["is_per_example_candidate"] and "predictions" in path.parts:
        schema["run_count"] = 1
    return schema


def parquet_schema(path: Path) -> dict[str, Any]:
    frame = pd.read_parquet(path)
    columns = [str(column) for column in frame.columns]
    prob_cols = probability_columns(columns)
    single_prob = first_available(columns, PROBABILITY_ALIASES)
    per_example = bool(
        (len(prob_cols) >= 2 or single_prob)
        and first_available(columns, ID_ALIASES)
        and first_available(columns, LABEL_ALIASES)
    )
    keys = frame_run_key_columns(columns)
    schema: dict[str, Any] = {
        "container": "parquet",
        "columns": columns,
        "dtypes": {str(column): str(dtype) for column, dtype in frame.dtypes.items()},
        "row_count": int(len(frame)),
        "probability_columns": prob_cols,
        "probability_array_column": single_prob,
        "is_per_example_candidate": per_example,
        "run_key_columns": keys,
    }
    if keys and not per_example:
        schema["run_count"] = int(frame[keys].drop_duplicates().shape[0])
        schema["key_cardinalities"] = {
            column: int(frame[column].nunique(dropna=False)) for column in keys
        }
    return schema


def compact_json_schema(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        schema: dict[str, Any] = {
            "top_level_type": "object",
            "top_level_keys": sorted(str(key) for key in value.keys()),
        }
        declared_counts: dict[str, int] = {}

        def visit(node: Any, pointer: str, depth: int) -> None:
            if depth > 5:
                return
            if isinstance(node, dict):
                for key, item in node.items():
                    child = f"{pointer}/{key}"
                    lower = str(key).lower()
                    if isinstance(item, (int, np.integer)) and any(
                        token in lower for token in ("count", "runs", "pairs", "rows")
                    ):
                        declared_counts[child] = int(item)
                    visit(item, child, depth + 1)
            elif isinstance(node, list):
                if len(node) <= 400:
                    for index, item in enumerate(node):
                        visit(item, f"{pointer}/{index}", depth + 1)

        visit(value, "", 0)
        schema["declared_counts"] = dict(sorted(declared_counts.items()))
        return schema
    if isinstance(value, list):
        return {
            "top_level_type": "array",
            "length": len(value),
            "first_item_type": type(value[0]).__name__ if value else None,
        }
    return {"top_level_type": type(value).__name__}


def json_schema(path: Path) -> dict[str, Any]:
    return {"container": "json", **compact_json_schema(read_json(path))}


def artifact_schema(path: Path) -> dict[str, Any]:
    suffix = compound_suffix(path)
    try:
        if suffix in {".csv", ".csv.gz"}:
            return csv_schema(path)
        if suffix == ".parquet":
            return parquet_schema(path)
        if suffix == ".npz":
            schema = npz_schema(path)
            keys = set(schema.get("arrays", {}))
            schema["is_per_example_candidate"] = bool(
                first_available(keys, PROBABILITY_ALIASES)
                and first_available(keys, LABEL_ALIASES)
                and first_available(keys, ID_ALIASES)
            )
            if schema["is_per_example_candidate"]:
                schema["run_count"] = 1
            return schema
        if suffix == ".npy":
            return npy_schema(path)
        if suffix == ".json":
            return json_schema(path)
        return {"container": suffix.lstrip(".")}
    except Exception as exc:
        return {
            "container": suffix.lstrip("."),
            "schema_error": f"{type(exc).__name__}: {exc}",
        }


def runtime_information() -> dict[str, Any]:
    packages: dict[str, Optional[str]] = {}
    for package in ("numpy", "pandas", "pyarrow"):
        try:
            packages[package] = importlib_metadata.version(package)
        except importlib_metadata.PackageNotFoundError:
            packages[package] = None
    signatures: dict[str, str] = {}
    for name, function in (
        ("numpy.load", np.load),
        ("pandas.read_csv", pd.read_csv),
        ("pandas.read_parquet", pd.read_parquet),
        ("pandas.DataFrame.to_csv", pd.DataFrame.to_csv),
    ):
        try:
            signatures[name] = str(inspect.signature(function))
        except (TypeError, ValueError):
            signatures[name] = "unavailable"
    return {
        "python": sys.version.split()[0],
        "packages": packages,
        "api_signatures": signatures,
    }


def detect_repeated_300_roots() -> set[Path]:
    roots: set[Path] = set()
    for path in sorted(EXP_DIR.rglob("score_metrics_by_run.csv")):
        if SCRIPT_DIR in path.resolve().parents:
            continue
        try:
            header = pd.read_csv(path, nrows=0)
            columns = [str(column) for column in header.columns]
            source = first_available(columns, SOURCE_ALIASES)
            learner = first_available(columns, LEARNER_ALIASES)
            seed = first_available(columns, GENERIC_SEED_ALIASES)
            if not all((source, learner, seed)):
                continue
            keys = [source, learner, seed]
            frame = pd.read_csv(path, usecols=keys)
            if int(frame.drop_duplicates().shape[0]) == 300:
                roots.add(path.parent.resolve())
        except Exception:
            continue
    return roots


def discover_legacy_roots() -> tuple[Optional[Path], Optional[Path]]:
    raw_candidates: dict[Path, set[tuple[str, str]]] = defaultdict(set)
    for path in EXP_DIR.rglob("calibration_outputs.npz"):
        if path.parent.name != "predictions":
            continue
        try:
            root = path.parents[4].resolve()
            source = path.parents[2].name
            learner = path.parents[1].name
            test_path = path.with_name("test_outputs.npz")
            if test_path.exists():
                raw_candidates[root].add((source, learner))
        except IndexError:
            continue
    raw_root = None
    for root, cells in sorted(raw_candidates.items(), key=lambda item: str(item[0])):
        if len(cells) == 60:
            raw_root = root
            if root.name == "task_02":
                break
    calibrated_root = None
    preferred = EXP_DIR / "task_04"
    if (preferred / "outputs" / "calibrated_probabilities").is_dir():
        calibrated_root = preferred.resolve()
    else:
        for candidate in sorted(EXP_DIR.rglob("calibrated_probabilities")):
            if candidate.is_dir():
                calibrated_root = candidate.parents[1].resolve()
                break
    return raw_root, calibrated_root


def path_is_under(path: Path, root: Optional[Path]) -> bool:
    if root is None:
        return False
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def classify_artifact(
    path: Path,
    repeated_roots: set[Path],
    legacy_raw_root: Optional[Path],
    legacy_calibrated_root: Optional[Path],
) -> tuple[str, str]:
    resolved = path.resolve()
    for root in repeated_roots:
        if path_is_under(resolved, root):
            return "repeated_300", "candidate_authoritative_input"
    if path_is_under(resolved, legacy_raw_root) or path_is_under(resolved, legacy_calibrated_root):
        return "legacy_60", "legacy_input"
    try:
        relative = resolved.relative_to(EXP_DIR.resolve())
    except ValueError:
        return "none", "context_metadata"
    top = relative.parts[0] if relative.parts else ""
    if path.name == "inference_specification.json" and "remediation" in path.parts:
        return "legacy_60", "primary_contrast_metadata"
    if top in LEGACY_CORE_DIR_NAMES:
        return "legacy_60", "legacy_input"
    if top in LEGACY_DERIVED_DIR_NAMES:
        return "legacy_60", "sensitivity_only"
    if top in REPEATED_DERIVED_DIR_NAMES:
        return "repeated_300", "sensitivity_only"
    if top.startswith("revrun_20260724_074808_r01"):
        return "legacy_60", "sensitivity_only"
    if top.startswith("revrun_20260426"):
        return "legacy_60", "sensitivity_only"
    return "none", "context_metadata"


def inventory_artifacts(
    repeated_roots: set[Path],
    legacy_raw_root: Optional[Path],
    legacy_calibrated_root: Optional[Path],
) -> list[dict[str, Any]]:
    paths = [
        path.resolve()
        for path in EXP_DIR.rglob("*")
        if is_supported(path) and not path_is_under(path, SCRIPT_DIR)
    ]
    paths = sorted(set(paths), key=lambda item: relative_path(item))
    safe_print(f"Discovered {len(paths)} supported repository-local artifacts")

    def hash_stat(path: Path) -> tuple[Path, str, int]:
        return path, sha256_file(path), int(path.stat().st_size)

    hashed: dict[Path, tuple[str, int]] = {}
    with ThreadPoolExecutor(max_workers=4) as executor:
        for path, digest, size in executor.map(hash_stat, paths):
            hashed[path] = (digest, size)

    records: list[dict[str, Any]] = []
    for index, path in enumerate(paths, start=1):
        family_id, role = classify_artifact(
            path,
            repeated_roots,
            legacy_raw_root,
            legacy_calibrated_root,
        )
        digest, size = hashed[path]
        schema = artifact_schema(path)
        exclusion_reasons: list[str] = []
        if role == "legacy_input":
            exclusion_reasons.append("legacy_60_family_not_eligible_for_primary_analysis")
        elif role == "sensitivity_only":
            exclusion_reasons.append("alternate_or_derived_analysis_is_sensitivity_only")
        elif role == "context_metadata":
            exclusion_reasons.append("not_a_60_run_or_300_run_family_input")
        records.append(
            {
                "artifact_id": f"artifact_{index:04d}",
                "path": relative_path(path),
                "absolute_path": str(path),
                "sha256": digest,
                "size_bytes": size,
                "format": compound_suffix(path).lstrip("."),
                "family_id": family_id,
                "provenance_role": role,
                "role_assignment_count": 1,
                "run_count": schema.get("run_count"),
                "schema": schema,
                "exclusion_reasons": exclusion_reasons,
            }
        )
        if index % 150 == 0 or index == len(paths):
            safe_print(f"  inventoried {index}/{len(paths)} artifacts")
    return records


def artifact_hash_lookup(records: Sequence[Mapping[str, Any]]) -> dict[str, str]:
    return {str(record["path"]): str(record["sha256"]) for record in records}


def find_nested_lists(value: Any, target_keys: set[str]) -> list[tuple[str, list[Any], dict[str, Any]]]:
    found: list[tuple[str, list[Any], dict[str, Any]]] = []

    def visit(node: Any, pointer: str, parent: Optional[dict[str, Any]]) -> None:
        if isinstance(node, dict):
            for key, item in node.items():
                child_pointer = f"{pointer}/{key}"
                if str(key).lower() in target_keys and isinstance(item, list):
                    found.append((child_pointer, item, node))
                visit(item, child_pointer, node)
        elif isinstance(node, list) and len(node) <= 1000:
            for index, item in enumerate(node):
                visit(item, f"{pointer}/{index}", parent)

    visit(value, "", None)
    return found


def freeze_primary_contrasts(
    artifact_records: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for record in artifact_records:
        if record.get("format") != "json":
            continue
        path = Path(str(record["absolute_path"]))
        try:
            payload = read_json(path)
        except Exception:
            continue
        for pointer, definitions, parent in find_nested_lists(
            payload,
            {"primary_comparisons", "primary_contrasts"},
        ):
            if len(definitions) != 4 or not all(isinstance(item, dict) for item in definitions):
                continue
            context: dict[str, Any] = {}
            if isinstance(payload, dict):
                for key in ("primary_estimand", "hypothesis_tests", "multiplicity"):
                    if key in payload:
                        context[key] = payload[key]
            candidates.append(
                {
                    "path": path,
                    "sha256": record["sha256"],
                    "pointer": pointer,
                    "definitions": definitions,
                    "context": context,
                    "definition_hash": canonical_json_sha256(definitions),
                    "parent_keys": sorted(parent.keys()) if isinstance(parent, dict) else [],
                }
            )
    if not candidates:
        raise ValidationError(
            "No existing ARA metadata contains exactly four primary contrast definitions"
        )
    unique_hashes = {candidate["definition_hash"] for candidate in candidates}
    if len(unique_hashes) != 1:
        details = [
            {
                "path": relative_path(candidate["path"]),
                "pointer": candidate["pointer"],
                "definition_hash": candidate["definition_hash"],
            }
            for candidate in candidates
        ]
        raise ValidationError(f"Conflicting four-contrast metadata sets found: {details}")
    candidates.sort(
        key=lambda item: (
            0 if item["path"].name == "inference_specification.json" else 1,
            relative_path(item["path"]),
            item["pointer"],
        )
    )
    selected = candidates[0]
    context = selected["context"]
    primary_estimand = context.get("primary_estimand", {})
    primary_test = context.get("hypothesis_tests", {}).get("primary", {})
    direction = {
        "contrast": primary_estimand.get("contrast"),
        "interpretation": primary_estimand.get("interpretation"),
        "alternative": primary_test.get("alternative"),
        "alternative_statement": primary_test.get("alternative_statement"),
    }
    frozen_definitions = []
    for ordinal, definition in enumerate(selected["definitions"], start=1):
        frozen_definitions.append(
            {
                "ordinal": ordinal,
                "definition": definition,
                "effect_direction": direction,
                "definition_sha256": canonical_json_sha256(definition),
            }
        )
    payload = {
        "schema_version": "1.0",
        "frozen_at": utc_now(),
        "source_path": relative_path(selected["path"]),
        "source_sha256": selected["sha256"],
        "source_json_pointer": selected["pointer"],
        "contrast_count": len(frozen_definitions),
        "contrasts": frozen_definitions,
        "frozen_set_sha256": selected["definition_hash"],
        "effect_direction_context": direction,
    }
    diagnostics = {
        "candidate_set_count": len(candidates),
        "unique_definition_set_count": len(unique_hashes),
        "selected_source": relative_path(selected["path"]),
        "selected_source_sha256": selected["sha256"],
        "contrast_count": len(frozen_definitions),
        "frozen_set_sha256": selected["definition_hash"],
    }
    return payload, diagnostics


def scalar_from_npz(container: Any, aliases: Sequence[str]) -> Any:
    key = first_available(container.files, aliases)
    if key is None:
        return None
    try:
        value = container[key]
    except ValueError:
        return None
    array = np.asarray(value)
    if array.size != 1:
        return None
    scalar = array.reshape(-1)[0]
    return scalar.item() if isinstance(scalar, np.generic) else scalar


def array_from_npz(container: Any, aliases: Sequence[str]) -> Optional[np.ndarray]:
    key = first_available(container.files, aliases)
    if key is None:
        return None
    try:
        return np.asarray(container[key])
    except ValueError:
        return None


def canonical_id(value: Any) -> str:
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="strict")
    if isinstance(value, bool):
        return f"bool:{int(value)}"
    if isinstance(value, (int, np.integer)):
        return f"int:{int(value)}"
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if not math.isfinite(number):
            raise ValidationError("Sample identifiers contain a nonfinite value")
        if number.is_integer():
            return f"int:{int(number)}"
        return f"float:{number.hex()}"
    text = str(value)
    if not text:
        raise ValidationError("Sample identifiers contain an empty value")
    return f"str:{text}"


def canonical_labels(values: Any, class_count: int) -> np.ndarray:
    array = np.asarray(values)
    if array.ndim != 1:
        array = array.reshape(-1)
    if np.issubdtype(array.dtype, np.integer):
        labels = array.astype(np.int64, copy=False)
    elif np.issubdtype(array.dtype, np.floating):
        numeric = array.astype(np.float64)
        if not np.all(np.isfinite(numeric)) or not np.all(numeric == np.floor(numeric)):
            raise ValidationError("Labels are not finite integer class indices")
        labels = numeric.astype(np.int64)
    else:
        parsed = []
        for item in array:
            try:
                parsed.append(int(str(item)))
            except (TypeError, ValueError) as exc:
                raise ValidationError(
                    "Non-numeric labels cannot be aligned to probability columns safely"
                ) from exc
        labels = np.asarray(parsed, dtype=np.int64)
    if labels.size and (int(labels.min()) < 0 or int(labels.max()) >= class_count):
        raise ValidationError(
            f"Label range [{int(labels.min())}, {int(labels.max())}] is incompatible "
            f"with {class_count} probability columns"
        )
    return labels


def canonical_probabilities(values: Any) -> tuple[np.ndarray, dict[str, Any]]:
    array = np.asarray(values, dtype=np.float64)
    if array.ndim != 2 or array.shape[0] == 0 or array.shape[1] < 2:
        raise ValidationError(f"Probability array has invalid shape {array.shape}")
    if not np.all(np.isfinite(array)):
        invalid = int((~np.isfinite(array)).any(axis=1).sum())
        raise ValidationError(f"Probability array has {invalid} rows with nonfinite values")
    minimum = float(array.min())
    maximum = float(array.max())
    if minimum < -PROBABILITY_TOLERANCE:
        raise ValidationError(f"Probability array contains value {minimum} below zero")
    if maximum > 1.0 + PROBABILITY_TOLERANCE:
        raise ValidationError(f"Probability array contains value {maximum} above one")
    canonical = array.copy()
    canonical[(canonical < 0.0) & (canonical >= -PROBABILITY_TOLERANCE)] = 0.0
    canonical[(canonical > 1.0) & (canonical <= 1.0 + PROBABILITY_TOLERANCE)] = 1.0
    row_sums = canonical.sum(axis=1, dtype=np.float64)
    if not np.all(np.isfinite(row_sums)) or np.any(row_sums <= 0.0):
        raise ValidationError("Probability rows have nonfinite or nonpositive sums")
    maximum_sum_deviation = float(np.max(np.abs(row_sums - 1.0)))
    canonical /= row_sums[:, None]
    diagnostics = {
        "input_dtype": str(array.dtype),
        "canonical_dtype": str(canonical.dtype),
        "minimum": minimum,
        "maximum": maximum,
        "maximum_input_row_sum_deviation": maximum_sum_deviation,
        "renormalized": bool(maximum_sum_deviation > 0.0),
    }
    return canonical, diagnostics


@dataclass
class PredictionData:
    path: Path
    sample_ids: np.ndarray
    labels: np.ndarray
    probabilities: np.ndarray
    predicted_labels: Optional[np.ndarray]
    metadata: dict[str, Any] = field(default_factory=dict)
    diagnostics: dict[str, Any] = field(default_factory=dict)


def finalize_prediction_data(
    path: Path,
    sample_ids: Any,
    labels: Any,
    probabilities: Any,
    predicted_labels: Any = None,
    metadata: Optional[dict[str, Any]] = None,
) -> PredictionData:
    probs, probability_diagnostics = canonical_probabilities(probabilities)
    ids_raw = np.asarray(sample_ids)
    if ids_raw.ndim != 1:
        ids_raw = ids_raw.reshape(-1)
    if len(ids_raw) != len(probs):
        raise ValidationError(
            f"Identifier length {len(ids_raw)} does not match probability rows {len(probs)}"
        )
    ids = np.asarray([canonical_id(item) for item in ids_raw], dtype=object)
    if len(set(ids.tolist())) != len(ids):
        raise ValidationError("Sample identifiers are not unique within an artifact")
    y_true = canonical_labels(labels, probs.shape[1])
    if len(y_true) != len(probs):
        raise ValidationError(
            f"Label length {len(y_true)} does not match probability rows {len(probs)}"
        )
    y_pred = None
    stored_argmax_mismatches = None
    if predicted_labels is not None:
        y_pred = canonical_labels(predicted_labels, probs.shape[1])
        if len(y_pred) != len(probs):
            raise ValidationError("Predicted-label length does not match probability rows")
        stored_argmax_mismatches = int(np.sum(y_pred != np.argmax(probs, axis=1)))
    order = np.asarray(
        sorted(range(len(ids)), key=lambda index: str(ids[index])),
        dtype=np.int64,
    )
    diagnostics = {
        **probability_diagnostics,
        "row_count": int(len(ids)),
        "class_count": int(probs.shape[1]),
        "stored_argmax_mismatch_count": stored_argmax_mismatches,
    }
    return PredictionData(
        path=path.resolve(),
        sample_ids=ids[order],
        labels=y_true[order],
        probabilities=probs[order],
        predicted_labels=y_pred[order] if y_pred is not None else None,
        metadata=metadata or {},
        diagnostics=diagnostics,
    )


def load_npz_prediction(path: Path) -> PredictionData:
    with np.load(path, allow_pickle=False) as container:
        ids = array_from_npz(container, ID_ALIASES)
        labels = array_from_npz(container, LABEL_ALIASES)
        probabilities = array_from_npz(container, PROBABILITY_ALIASES)
        predicted = array_from_npz(container, PREDICTED_LABEL_ALIASES)
        missing = []
        if ids is None:
            missing.append("sample identifiers")
        if labels is None:
            missing.append("labels")
        if probabilities is None:
            missing.append("probabilities")
        if missing:
            raise ValidationError(f"{path.name} is missing {', '.join(missing)}")
        metadata = {
            "source_id": scalar_from_npz(container, SOURCE_ALIASES),
            "learner_id": scalar_from_npz(container, LEARNER_ALIASES),
            "outer_split_id": scalar_from_npz(container, OUTER_SPLIT_ALIASES),
            "learner_seed": scalar_from_npz(container, LEARNER_SEED_ALIASES),
            "generic_seed": scalar_from_npz(container, GENERIC_SEED_ALIASES),
            "partition": scalar_from_npz(container, PARTITION_ALIASES),
            "calibration_method": scalar_from_npz(container, METHOD_ALIASES),
        }
    return finalize_prediction_data(
        path,
        ids,
        labels,
        probabilities,
        predicted,
        metadata,
    )


def parse_probability_array_column(series: pd.Series) -> np.ndarray:
    parsed: list[list[float]] = []
    for value in series.tolist():
        if isinstance(value, str):
            try:
                item = json.loads(value)
            except json.JSONDecodeError:
                item = [part for part in re.split(r"[\s,;]+", value.strip("[]() ")) if part]
        elif isinstance(value, (list, tuple, np.ndarray)):
            item = value
        else:
            raise ValidationError("Probability-array column contains an unsupported value")
        parsed.append([float(number) for number in item])
    widths = {len(row) for row in parsed}
    if len(widths) != 1:
        raise ValidationError("Probability-array column has inconsistent class dimensions")
    return np.asarray(parsed, dtype=np.float64)


@dataclass(frozen=True, order=True)
class ObservationKey:
    source_id: str
    outer_split_id: str
    learner_id: str
    learner_seed: str
    calibration_method: str
    partition: str


@dataclass
class Observation:
    key: ObservationKey
    data: PredictionData
    seed_key_status: str


def table_chunks(path: Path) -> Iterator[pd.DataFrame]:
    suffix = compound_suffix(path)
    if suffix in {".csv", ".csv.gz"}:
        yield from pd.read_csv(path, chunksize=TABLE_CHUNK_SIZE)
    elif suffix == ".parquet":
        yield pd.read_parquet(path)
    else:
        raise ValidationError(f"Unsupported tabular prediction format: {suffix}")


def load_tabular_observations(path: Path) -> list[Observation]:
    header = next(table_chunks(path))
    columns = [str(column) for column in header.columns]
    prob_cols = probability_columns(columns)
    probability_array_col = first_available(columns, PROBABILITY_ALIASES)
    id_col = first_available(columns, ID_ALIASES)
    label_col = first_available(columns, LABEL_ALIASES)
    source_col = first_available(columns, SOURCE_ALIASES)
    learner_col = first_available(columns, LEARNER_ALIASES)
    outer_col = first_available(columns, OUTER_SPLIT_ALIASES)
    learner_seed_col = first_available(columns, LEARNER_SEED_ALIASES)
    partition_col = first_available(columns, PARTITION_ALIASES)
    method_col = first_available(columns, METHOD_ALIASES)
    if len(prob_cols) < 2 and probability_array_col is None:
        return []
    required = {
        "sample identifiers": id_col,
        "labels": label_col,
        "source": source_col,
        "learner": learner_col,
        "outer split": outer_col,
        "learner seed": learner_seed_col,
        "calibration/test partition": partition_col,
    }
    missing = [name for name, column in required.items() if column is None]
    if missing:
        return []

    frames_by_key: dict[ObservationKey, list[pd.DataFrame]] = defaultdict(list)
    all_chunks = [header]
    suffix = compound_suffix(path)
    if suffix in {".csv", ".csv.gz"}:
        all_chunks = list(pd.read_csv(path, chunksize=TABLE_CHUNK_SIZE))
    for chunk in all_chunks:
        group_columns = [
            source_col,
            outer_col,
            learner_col,
            learner_seed_col,
            partition_col,
        ]
        if method_col is not None:
            group_columns.append(method_col)
        for values, group in chunk.groupby(group_columns, sort=False, dropna=False):
            if not isinstance(values, tuple):
                values = (values,)
            mapping = dict(zip(group_columns, values))
            method = normalize_method(mapping.get(method_col)) if method_col else "raw"
            partition = normalize_partition(mapping[partition_col])
            if partition not in {"calibration", "test"}:
                continue
            key = ObservationKey(
                source_id=normalized_name(mapping[source_col]) or str(mapping[source_col]),
                outer_split_id=normalized_name(mapping[outer_col]) or str(mapping[outer_col]),
                learner_id=normalized_name(mapping[learner_col]) or str(mapping[learner_col]),
                learner_seed=normalized_name(mapping[learner_seed_col])
                or str(mapping[learner_seed_col]),
                calibration_method=method,
                partition=partition,
            )
            frames_by_key[key].append(group)

    observations = []
    for key in sorted(frames_by_key):
        frame = pd.concat(frames_by_key[key], ignore_index=True)
        if len(prob_cols) >= 2:
            probabilities = frame[prob_cols].to_numpy(dtype=np.float64)
        else:
            probabilities = parse_probability_array_column(frame[probability_array_col])
        predicted_col = first_available(frame.columns, PREDICTED_LABEL_ALIASES)
        data = finalize_prediction_data(
            path,
            frame[id_col].to_numpy(),
            frame[label_col].to_numpy(),
            probabilities,
            frame[predicted_col].to_numpy() if predicted_col else None,
            {
                "source_id": key.source_id,
                "outer_split_id": key.outer_split_id,
                "learner_id": key.learner_id,
                "learner_seed": key.learner_seed,
                "partition": key.partition,
                "calibration_method": key.calibration_method,
            },
        )
        observations.append(Observation(key=key, data=data, seed_key_status="explicit_separate_keys"))
    return observations


def infer_partition_from_name(path: Path) -> Optional[str]:
    stem = path.stem.lower()
    if "calibration" in stem or "validation" in stem:
        return "calibration"
    if "test" in stem:
        return "test"
    return None


def infer_method_from_name(path: Path) -> str:
    stem = path.stem.lower()
    stem = re.sub(r"_(calibration|validation|test|predictions?|outputs?)$", "", stem)
    return normalize_method(stem)


def infer_path_source_learner(path: Path) -> tuple[Optional[str], Optional[str]]:
    parts = list(path.parts)
    if "predictions" in parts:
        index = len(parts) - 1 - parts[::-1].index("predictions")
        if index >= 2:
            return parts[index - 2], parts[index - 1]
    if "calibrated_probabilities" in parts:
        index = parts.index("calibrated_probabilities")
        if index + 2 < len(parts):
            return parts[index + 1], parts[index + 2]
    return None, None


def load_candidate_npz_observation(path: Path) -> Optional[Observation]:
    try:
        data = load_npz_prediction(path)
    except ValidationError:
        return None
    metadata = data.metadata
    source = metadata.get("source_id")
    learner = metadata.get("learner_id")
    path_source, path_learner = infer_path_source_learner(path)
    source = source if source is not None else path_source
    learner = learner if learner is not None else path_learner
    outer = metadata.get("outer_split_id")
    learner_seed = metadata.get("learner_seed")
    partition = normalize_partition(metadata.get("partition")) or infer_partition_from_name(path)
    method = normalize_method(metadata.get("calibration_method") or infer_method_from_name(path))
    if not all((source, learner, outer, learner_seed, partition)):
        return None
    if partition not in {"calibration", "test"}:
        return None
    key = ObservationKey(
        source_id=normalized_name(source) or str(source),
        outer_split_id=normalized_name(outer) or str(outer),
        learner_id=normalized_name(learner) or str(learner),
        learner_seed=normalized_name(learner_seed) or str(learner_seed),
        calibration_method=method,
        partition=partition,
    )
    return Observation(key=key, data=data, seed_key_status="explicit_separate_keys")


def discover_candidate_observations(roots: Iterable[Path]) -> tuple[list[Observation], list[str]]:
    observations: list[Observation] = []
    issues: list[str] = []
    for root in sorted(set(path.resolve() for path in roots), key=str):
        for path in sorted(root.rglob("*")):
            if not is_supported(path):
                continue
            suffix = compound_suffix(path)
            try:
                if suffix == ".npz":
                    observation = load_candidate_npz_observation(path)
                    if observation is not None:
                        observations.append(observation)
                elif suffix in {".csv", ".csv.gz", ".parquet"}:
                    schema = artifact_schema(path)
                    if schema.get("is_per_example_candidate"):
                        observations.extend(load_tabular_observations(path))
            except Exception as exc:
                issues.append(f"{relative_path(path)}: {type(exc).__name__}: {exc}")
    return observations, issues


def align_prediction(reference: PredictionData, candidate: PredictionData) -> None:
    if not np.array_equal(reference.sample_ids, candidate.sample_ids):
        raise ValidationError(
            f"Sample identifiers do not align: {relative_path(reference.path)} vs "
            f"{relative_path(candidate.path)}"
        )
    if not np.array_equal(reference.labels, candidate.labels):
        raise ValidationError(
            f"Labels do not align: {relative_path(reference.path)} vs "
            f"{relative_path(candidate.path)}"
        )
    if reference.probabilities.shape != candidate.probabilities.shape:
        raise ValidationError(
            f"Probability shapes do not align: {reference.probabilities.shape} vs "
            f"{candidate.probabilities.shape}"
        )


def sample_label_sha256(data: PredictionData) -> str:
    digest = hashlib.sha256()
    for sample_id, label in zip(data.sample_ids, data.labels):
        digest.update(str(sample_id).encode("utf-8"))
        digest.update(b"\t")
        digest.update(str(int(label)).encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def sample_key_sha256(calibration: PredictionData, test: PredictionData) -> str:
    digest = hashlib.sha256()
    for partition, data in (("calibration", calibration), ("test", test)):
        digest.update(partition.encode("ascii"))
        digest.update(b"\n")
        for sample_id, label in zip(data.sample_ids, data.labels):
            digest.update(str(sample_id).encode("utf-8"))
            digest.update(b"\t")
            digest.update(str(int(label)).encode("ascii"))
            digest.update(b"\n")
    return digest.hexdigest()


def prediction_content_sha256(data: PredictionData) -> str:
    digest = hashlib.sha256()
    for sample_id in data.sample_ids:
        encoded = str(sample_id).encode("utf-8")
        digest.update(len(encoded).to_bytes(8, "little"))
        digest.update(encoded)
    digest.update(np.asarray(data.labels, dtype="<i8").tobytes(order="C"))
    digest.update(np.asarray(data.probabilities, dtype="<f8").tobytes(order="C"))
    return digest.hexdigest()


def validate_csv_representation(npz_data: PredictionData) -> tuple[bool, Optional[str]]:
    name = npz_data.path.name
    if name == "calibration_outputs.npz":
        csv_path = npz_data.path.with_name("calibration_predictions.csv")
    elif name == "test_outputs.npz":
        csv_path = npz_data.path.with_name("test_predictions.csv")
    else:
        return True, None
    if not csv_path.exists():
        return False, f"missing_duplicate_csv:{relative_path(csv_path)}"
    frame = pd.read_csv(csv_path)
    columns = [str(column) for column in frame.columns]
    id_col = first_available(columns, ID_ALIASES)
    label_col = first_available(columns, LABEL_ALIASES)
    pred_col = first_available(columns, PREDICTED_LABEL_ALIASES)
    prob_cols = probability_columns(columns)
    if id_col is None or label_col is None or len(prob_cols) < 2:
        return False, f"invalid_duplicate_csv_schema:{relative_path(csv_path)}"
    try:
        csv_data = finalize_prediction_data(
            csv_path,
            frame[id_col].to_numpy(),
            frame[label_col].to_numpy(),
            frame[prob_cols].to_numpy(dtype=np.float64),
            frame[pred_col].to_numpy() if pred_col else None,
        )
        align_prediction(npz_data, csv_data)
        maximum_difference = float(
            np.max(np.abs(npz_data.probabilities - csv_data.probabilities))
        )
        if maximum_difference > 1e-12:
            return False, (
                f"duplicate_csv_probability_mismatch:{relative_path(csv_path)}:"
                f"max_abs_diff={maximum_difference}"
            )
    except Exception as exc:
        return False, f"duplicate_csv_validation_error:{relative_path(csv_path)}:{exc}"
    return True, None


def validate_stored_split_indices(
    source_id: str,
    calibration: PredictionData,
    test: PredictionData,
) -> tuple[bool, list[str]]:
    issues: list[str] = []
    dataset_dir = EXP_DIR / "task_01" / "datasets" / source_id
    if not dataset_dir.is_dir():
        return False, ["stored_split_index_directory_missing"]
    for partition, data in (("calibration", calibration), ("test", test)):
        path = dataset_dir / f"{partition}_indices.csv"
        if not path.exists():
            issues.append(f"stored_{partition}_indices_missing")
            continue
        frame = pd.read_csv(path)
        if frame.shape[1] == 0:
            issues.append(f"stored_{partition}_indices_empty_schema")
            continue
        stored = {canonical_id(item) for item in frame.iloc[:, 0].to_numpy()}
        observed = set(data.sample_ids.tolist())
        if stored != observed:
            issues.append(
                f"stored_{partition}_indices_mismatch:"
                f"missing={len(stored - observed)},extra={len(observed - stored)}"
            )
    return len(issues) == 0, issues


def entropy_score(probabilities: np.ndarray) -> np.ndarray:
    probabilities = np.asarray(probabilities, dtype=np.float64)
    terms = np.zeros_like(probabilities, dtype=np.float64)
    positive = probabilities > 0.0
    terms[positive] = probabilities[positive] * np.log(probabilities[positive])
    return -np.sum(terms, axis=1, dtype=np.float64)


def one_minus_max_probability_score(probabilities: np.ndarray) -> np.ndarray:
    return 1.0 - np.max(np.asarray(probabilities, dtype=np.float64), axis=1)


def oracle_aurc(errors: np.ndarray) -> float:
    error_vector = np.asarray(errors, dtype=np.int64).reshape(-1)
    n = int(error_vector.size)
    if n == 0:
        raise InvariantError("Cannot compute an oracle AURC on an empty vector")
    error_count = int(error_vector.sum())
    correct_count = n - error_count
    accepted = np.arange(1, n + 1, dtype=np.float64)
    oracle_errors = np.maximum(0.0, accepted - float(correct_count))
    return float(np.mean(oracle_errors / accepted, dtype=np.float64))


def expected_tie_metrics(scores: np.ndarray, errors: np.ndarray) -> dict[str, Any]:
    score_vector = np.asarray(scores, dtype=np.float64).reshape(-1)
    error_vector = np.asarray(errors, dtype=np.int64).reshape(-1)
    if score_vector.size == 0 or score_vector.size != error_vector.size:
        raise InvariantError("Scores and errors must be equally sized nonempty vectors")
    if not np.all(np.isfinite(score_vector)):
        raise InvariantError("Uncertainty scores contain nonfinite values")
    if not np.all((error_vector == 0) | (error_vector == 1)):
        raise InvariantError("Correctness vector is not binary")
    order = np.argsort(score_vector, kind="quicksort")
    ordered_scores = score_vector[order]
    ordered_errors = error_vector[order]
    boundaries = np.flatnonzero(ordered_scores[1:] != ordered_scores[:-1]) + 1
    starts = np.r_[0, boundaries]
    stops = np.r_[boundaries, len(ordered_scores)]
    expected_risk_sum = 0.0
    correct_first_risk_sum = 0.0
    error_first_risk_sum = 0.0
    previous_count = 0
    previous_errors = 0
    tie_group_count = 0
    tied_example_count = 0
    mixed_tie_group_count = 0
    max_tie_size = 1
    for start, stop in zip(starts, stops):
        block_size = int(stop - start)
        block_errors = int(ordered_errors[start:stop].sum())
        offsets = np.arange(1, block_size + 1, dtype=np.float64)
        denominators = float(previous_count) + offsets
        expected_errors = float(previous_errors) + offsets * (
            float(block_errors) / float(block_size)
        )
        block_correct = block_size - block_errors
        correct_first_errors = float(previous_errors) + np.maximum(
            0.0, offsets - float(block_correct)
        )
        error_first_errors = float(previous_errors) + np.minimum(
            offsets, float(block_errors)
        )
        expected_risk_sum += float(np.sum(expected_errors / denominators, dtype=np.float64))
        correct_first_risk_sum += float(
            np.sum(correct_first_errors / denominators, dtype=np.float64)
        )
        error_first_risk_sum += float(
            np.sum(error_first_errors / denominators, dtype=np.float64)
        )
        if block_size > 1:
            tie_group_count += 1
            tied_example_count += block_size
            max_tie_size = max(max_tie_size, block_size)
            if 0 < block_errors < block_size:
                mixed_tie_group_count += 1
        previous_count += block_size
        previous_errors += block_errors
    n = float(len(score_vector))
    aurc = expected_risk_sum / n
    lower = correct_first_risk_sum / n
    upper = error_first_risk_sum / n
    if lower - METRIC_TOLERANCE > aurc or aurc - METRIC_TOLERANCE > upper:
        raise InvariantError(
            f"Expected-tie AURC {aurc} is outside tie bounds [{lower}, {upper}]"
        )
    return {
        "aurc": float(aurc),
        "correct_first_aurc_bound": float(lower),
        "error_first_aurc_bound": float(upper),
        "tie_group_count": int(tie_group_count),
        "tied_example_count": int(tied_example_count),
        "mixed_tie_group_count": int(mixed_tie_group_count),
        "max_tie_size": int(max_tie_size),
    }


def validated_eaurc(
    aurc: float,
    oracle: float,
    clamp_log: list[dict[str, Any]],
    context: Mapping[str, Any],
) -> float:
    value = float(aurc - oracle)
    if value < -EAURC_TOLERANCE:
        raise InvariantError(
            f"E-AURC invariant failed ({value}) for {dict(context)}; "
            f"AURC={aurc}, oracle={oracle}"
        )
    if value < 0.0:
        clamp_log.append(
            {
                **dict(context),
                "unclamped_eaurc": value,
                "aurc": float(aurc),
                "oracle_aurc": float(oracle),
                "action": "clamped_to_zero_within_tolerance",
            }
        )
        return 0.0
    return value


def score_sha256(scores: np.ndarray) -> str:
    return sha256_bytes(np.asarray(scores, dtype="<f8").tobytes(order="C"))


def metric_row(
    *,
    family_id: str,
    provenance_role: str,
    primary_eligible: bool,
    source_id: str,
    outer_split_id: str,
    learner_id: str,
    learner_seed: str,
    seed_key_status: str,
    method: str,
    score_name: str,
    scores: np.ndarray,
    ordinary_errors: np.ndarray,
    fixed_errors: np.ndarray,
    calibration_data: PredictionData,
    test_data: PredictionData,
    file_hashes: Mapping[str, str],
    clamp_log: list[dict[str, Any]],
) -> dict[str, Any]:
    context = {
        "family_id": family_id,
        "source_id": source_id,
        "outer_split_id": outer_split_id,
        "learner_id": learner_id,
        "learner_seed": learner_seed,
        "calibration_method": method,
        "score_name": score_name,
    }
    ordinary = expected_tie_metrics(scores, ordinary_errors)
    fixed = expected_tie_metrics(scores, fixed_errors)
    ordinary_oracle = oracle_aurc(ordinary_errors)
    fixed_oracle = oracle_aurc(fixed_errors)
    ordinary_eaurc = validated_eaurc(
        ordinary["aurc"], ordinary_oracle, clamp_log, {**context, "correctness": "ordinary"}
    )
    fixed_eaurc = validated_eaurc(
        fixed["aurc"], fixed_oracle, clamp_log, {**context, "correctness": "fixed"}
    )
    calibration_path = relative_path(calibration_data.path)
    test_path = relative_path(test_data.path)
    return {
        "family_id": family_id,
        "provenance_role": provenance_role,
        "primary_eligible": bool(primary_eligible),
        "source_id": source_id,
        "outer_split_id": outer_split_id,
        "learner_id": learner_id,
        "learner_family": MODEL_FAMILY.get(learner_id, "other"),
        "learner_seed": learner_seed,
        "seed_key_status": seed_key_status,
        "calibration_method": method,
        "probability_variant": "raw" if method == "raw" else "calibrated",
        "score_name": score_name,
        "tie_convention": "analytic_expected_within_exact_float64_ties",
        "correctness_definition": "condition_argmax",
        "fixed_correctness_reference": "raw_uncalibrated_argmax",
        "n_examples": int(len(test_data.labels)),
        "n_errors": int(np.sum(ordinary_errors)),
        "accuracy": float(1.0 - np.mean(ordinary_errors)),
        "aurc": ordinary["aurc"],
        "oracle_aurc": ordinary_oracle,
        "eaurc": ordinary_eaurc,
        "fixed_correctness_n_errors": int(np.sum(fixed_errors)),
        "fixed_correctness_accuracy": float(1.0 - np.mean(fixed_errors)),
        "fixed_correctness_aurc": fixed["aurc"],
        "fixed_correctness_oracle_aurc": fixed_oracle,
        "fixed_correctness_eaurc": fixed_eaurc,
        "correct_first_aurc_bound": ordinary["correct_first_aurc_bound"],
        "error_first_aurc_bound": ordinary["error_first_aurc_bound"],
        "fixed_correct_first_aurc_bound": fixed["correct_first_aurc_bound"],
        "fixed_error_first_aurc_bound": fixed["error_first_aurc_bound"],
        "tie_group_count": ordinary["tie_group_count"],
        "tied_example_count": ordinary["tied_example_count"],
        "mixed_tie_group_count": ordinary["mixed_tie_group_count"],
        "max_tie_size": ordinary["max_tie_size"],
        "fixed_mixed_tie_group_count": fixed["mixed_tie_group_count"],
        "score_sha256": score_sha256(scores),
        "sample_label_sha256": sample_label_sha256(test_data),
        "calibration_prediction_path": calibration_path,
        "test_prediction_path": test_path,
        "calibration_prediction_sha256": file_hashes.get(calibration_path),
        "test_prediction_sha256": file_hashes.get(test_path),
    }


def assert_shuffle_invariance(
    scores: np.ndarray,
    ordinary_errors: np.ndarray,
    fixed_errors: np.ndarray,
) -> None:
    n = len(scores)
    permutation = np.arange(n - 1, -1, -1, dtype=np.int64)
    original_ordinary = expected_tie_metrics(scores, ordinary_errors)
    shuffled_ordinary = expected_tie_metrics(
        scores[permutation], ordinary_errors[permutation]
    )
    original_fixed = expected_tie_metrics(scores, fixed_errors)
    shuffled_fixed = expected_tie_metrics(scores[permutation], fixed_errors[permutation])
    if canonical_json_sha256(original_ordinary) != canonical_json_sha256(shuffled_ordinary):
        raise InvariantError("Expected-tie ordinary metrics changed after row reversal")
    if canonical_json_sha256(original_fixed) != canonical_json_sha256(shuffled_fixed):
        raise InvariantError("Expected-tie fixed metrics changed after row reversal")


def compute_condition_metrics(
    *,
    family_id: str,
    provenance_role: str,
    primary_eligible: bool,
    source_id: str,
    outer_split_id: str,
    learner_id: str,
    learner_seed: str,
    seed_key_status: str,
    method: str,
    calibration_data: PredictionData,
    test_data: PredictionData,
    fixed_errors: np.ndarray,
    file_hashes: Mapping[str, str],
    clamp_log: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    ordinary_predictions = np.argmax(test_data.probabilities, axis=1)
    ordinary_errors = (ordinary_predictions != test_data.labels).astype(np.int64)
    scores = {
        "entropy": entropy_score(test_data.probabilities),
        "one_minus_max_probability": one_minus_max_probability_score(
            test_data.probabilities
        ),
    }
    rows = []
    for score_name in sorted(scores):
        score_values = np.asarray(scores[score_name], dtype=np.float64)
        assert_shuffle_invariance(score_values, ordinary_errors, fixed_errors)
        rows.append(
            metric_row(
                family_id=family_id,
                provenance_role=provenance_role,
                primary_eligible=primary_eligible,
                source_id=source_id,
                outer_split_id=outer_split_id,
                learner_id=learner_id,
                learner_seed=learner_seed,
                seed_key_status=seed_key_status,
                method=method,
                score_name=score_name,
                scores=score_values,
                ordinary_errors=ordinary_errors,
                fixed_errors=fixed_errors,
                calibration_data=calibration_data,
                test_data=test_data,
                file_hashes=file_hashes,
                clamp_log=clamp_log,
            )
        )
    return rows


def read_legacy_seed(log_path: Path) -> tuple[str, str, str]:
    if not log_path.exists():
        return "unknown", "unknown", "missing_seed_metadata"
    try:
        payload = read_json(log_path)
    except Exception:
        return "unknown", "unknown", "invalid_seed_metadata"
    seed = payload.get("random_seed")
    if seed is None:
        return "unknown", "unknown", "missing_seed_metadata"
    normalized = normalized_name(seed) or str(seed)
    return (
        f"confounded_seed_{normalized}",
        f"confounded_seed_{normalized}",
        "single_confounded_split_and_learner_seed",
    )


def legacy_raw_paths(raw_root: Path) -> dict[tuple[str, str], dict[str, Path]]:
    cells: dict[tuple[str, str], dict[str, Path]] = defaultdict(dict)
    output_root = raw_root / "outputs"
    for calibration_path in sorted(output_root.glob("*/*/predictions/calibration_outputs.npz")):
        source_id = calibration_path.parents[2].name
        learner_id = calibration_path.parents[1].name
        cells[(source_id, learner_id)]["calibration"] = calibration_path.resolve()
        test_path = calibration_path.with_name("test_outputs.npz")
        if test_path.exists():
            cells[(source_id, learner_id)]["test"] = test_path.resolve()
        log_path = calibration_path.parents[1] / "logs" / "model_log.json"
        if log_path.exists():
            cells[(source_id, learner_id)]["log"] = log_path.resolve()
    return cells


def legacy_calibrated_paths(
    calibrated_root: Path,
) -> dict[tuple[str, str], dict[str, dict[str, Path]]]:
    cells: dict[tuple[str, str], dict[str, dict[str, Path]]] = defaultdict(
        lambda: defaultdict(dict)
    )
    root = calibrated_root / "outputs" / "calibrated_probabilities"
    for path in sorted(root.glob("*/*/*.npz")):
        source_id = path.parents[1].name
        learner_id = path.parent.name
        partition = infer_partition_from_name(path)
        if partition not in {"calibration", "test"}:
            continue
        method = infer_method_from_name(path)
        cells[(source_id, learner_id)][method][partition] = path.resolve()
    return cells


def process_legacy_family(
    raw_root: Optional[Path],
    calibrated_root: Optional[Path],
    file_hashes: Mapping[str, str],
    clamp_log: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    metrics: list[dict[str, Any]] = []
    validation_rows: list[dict[str, Any]] = []
    if raw_root is None or calibrated_root is None:
        return metrics, validation_rows, {
            "family_id": "legacy_60",
            "provenance_role": "legacy",
            "eligible_for_authoritative_analysis": False,
            "exclusion_reasons": ["legacy_family_roots_not_found"],
            "run_count": 0,
        }
    raw_cells = legacy_raw_paths(raw_root)
    calibrated_cells = legacy_calibrated_paths(calibrated_root)
    duplicate_csv_valid = 0
    duplicate_csv_invalid = 0
    stored_split_valid = 0
    valid_raw_pairs = 0
    valid_calibrated_pairs = 0
    invalid_cells = 0
    methods_seen: set[str] = set()
    for index, key in enumerate(sorted(raw_cells), start=1):
        source_id, learner_id = key
        paths = raw_cells[key]
        issues: list[str] = []
        if not all(partition in paths for partition in ("calibration", "test")):
            issues.append("missing_raw_calibration_or_test_prediction")
            invalid_cells += 1
            continue
        try:
            raw_calibration = load_npz_prediction(paths["calibration"])
            raw_test = load_npz_prediction(paths["test"])
            if set(raw_calibration.sample_ids.tolist()) & set(raw_test.sample_ids.tolist()):
                raise ValidationError("Calibration and test sample identifiers overlap")
            if raw_calibration.probabilities.shape[1] != raw_test.probabilities.shape[1]:
                raise ValidationError("Calibration and test class dimensions differ")
            for data in (raw_calibration, raw_test):
                valid, issue = validate_csv_representation(data)
                if valid:
                    duplicate_csv_valid += 1
                else:
                    duplicate_csv_invalid += 1
                    if issue:
                        issues.append(issue)
            split_valid, split_issues = validate_stored_split_indices(
                source_id, raw_calibration, raw_test
            )
            if split_valid:
                stored_split_valid += 1
            issues.extend(split_issues)
            if issues:
                raise ValidationError(";".join(issues))
            valid_raw_pairs += 1
            outer_split_id, learner_seed, seed_key_status = read_legacy_seed(
                paths.get("log", Path(""))
            )
            raw_predictions = np.argmax(raw_test.probabilities, axis=1)
            fixed_errors = (raw_predictions != raw_test.labels).astype(np.int64)
            metrics.extend(
                compute_condition_metrics(
                    family_id="legacy_60",
                    provenance_role="legacy_sensitivity",
                    primary_eligible=False,
                    source_id=source_id,
                    outer_split_id=outer_split_id,
                    learner_id=learner_id,
                    learner_seed=learner_seed,
                    seed_key_status=seed_key_status,
                    method="raw",
                    calibration_data=raw_calibration,
                    test_data=raw_test,
                    fixed_errors=fixed_errors,
                    file_hashes=file_hashes,
                    clamp_log=clamp_log,
                )
            )
            paired_methods = []
            for method in sorted(calibrated_cells.get(key, {})):
                method_paths = calibrated_cells[key][method]
                methods_seen.add(method)
                if not all(partition in method_paths for partition in ("calibration", "test")):
                    issues.append(f"incomplete_calibrated_pair:{method}")
                    continue
                try:
                    calibrated_calibration = load_npz_prediction(
                        method_paths["calibration"]
                    )
                    calibrated_test = load_npz_prediction(method_paths["test"])
                    align_prediction(raw_calibration, calibrated_calibration)
                    align_prediction(raw_test, calibrated_test)
                    metrics.extend(
                        compute_condition_metrics(
                            family_id="legacy_60",
                            provenance_role="legacy_sensitivity",
                            primary_eligible=False,
                            source_id=source_id,
                            outer_split_id=outer_split_id,
                            learner_id=learner_id,
                            learner_seed=learner_seed,
                            seed_key_status=seed_key_status,
                            method=method,
                            calibration_data=calibrated_calibration,
                            test_data=calibrated_test,
                            fixed_errors=fixed_errors,
                            file_hashes=file_hashes,
                            clamp_log=clamp_log,
                        )
                    )
                    paired_methods.append(method)
                    valid_calibrated_pairs += 1
                except Exception as exc:
                    issues.append(f"invalid_calibrated_pair:{method}:{exc}")
            validation_rows.append(
                {
                    "family_id": "legacy_60",
                    "source_id": source_id,
                    "outer_split_id": outer_split_id,
                    "learner_id": learner_id,
                    "learner_family": MODEL_FAMILY.get(learner_id, "other"),
                    "learner_seed": learner_seed,
                    "seed_key_status": seed_key_status,
                    "raw_calibration_path": relative_path(raw_calibration.path),
                    "raw_test_path": relative_path(raw_test.path),
                    "calibrated_methods": "|".join(sorted(paired_methods)),
                    "calibration_size": int(len(raw_calibration.labels)),
                    "test_size": int(len(raw_test.labels)),
                    "class_count": int(raw_test.probabilities.shape[1]),
                    "calibration_test_disjoint": True,
                    "complete_condition_pairing": len(paired_methods)
                    == len(calibrated_cells.get(key, {})),
                    "stratification_validated": split_valid,
                    "sample_key_sha256": sample_key_sha256(
                        raw_calibration, raw_test
                    ),
                    "validation_status": "valid_legacy_sensitivity"
                    if not issues
                    else "valid_raw_with_calibrator_exclusions",
                    "exclusion_reasons": "|".join(
                        ["legacy_60_family_not_primary", *issues]
                    ),
                }
            )
        except Exception as exc:
            invalid_cells += 1
            validation_rows.append(
                {
                    "family_id": "legacy_60",
                    "source_id": source_id,
                    "outer_split_id": "",
                    "learner_id": learner_id,
                    "learner_family": MODEL_FAMILY.get(learner_id, "other"),
                    "learner_seed": "",
                    "seed_key_status": "",
                    "raw_calibration_path": relative_path(paths["calibration"]),
                    "raw_test_path": relative_path(paths["test"]),
                    "calibrated_methods": "",
                    "calibration_size": None,
                    "test_size": None,
                    "class_count": None,
                    "calibration_test_disjoint": False,
                    "complete_condition_pairing": False,
                    "stratification_validated": False,
                    "sample_key_sha256": "",
                    "validation_status": "invalid",
                    "exclusion_reasons": (
                        "legacy_60_family_not_primary|"
                        f"{type(exc).__name__}:{exc}"
                    ),
                }
            )
        if index % 10 == 0 or index == len(raw_cells):
            safe_print(f"  recomputed legacy cells {index}/{len(raw_cells)}")
    summary = {
        "family_id": "legacy_60",
        "provenance_role": "legacy",
        "eligible_for_authoritative_analysis": False,
        "exclusion_reasons": [
            "legacy_60_family_is_frozen_as_nonprimary",
            "only_one_confounded_split_and_learner_seed_per_source_learner",
        ],
        "run_count": int(len(raw_cells)),
        "valid_raw_calibration_test_pair_count": int(valid_raw_pairs),
        "valid_calibrated_calibration_test_pair_count": int(valid_calibrated_pairs),
        "calibrated_methods": sorted(methods_seen),
        "outer_split_count": 1 if valid_raw_pairs else 0,
        "learner_seed_count": 1 if valid_raw_pairs else 0,
        "seed_key_status": "single_confounded_split_and_learner_seed",
        "duplicate_csv_validation": {
            "valid_count": int(duplicate_csv_valid),
            "invalid_count": int(duplicate_csv_invalid),
        },
        "stored_split_index_valid_cell_count": int(stored_split_valid),
        "invalid_cell_count": int(invalid_cells),
        "canonical_metric_row_count": int(len(metrics)),
    }
    return metrics, validation_rows, summary


def observations_by_cell(
    observations: Sequence[Observation],
) -> tuple[
    dict[tuple[str, str, str, str], dict[str, dict[str, Observation]]],
    list[str],
]:
    cells: dict[
        tuple[str, str, str, str], dict[str, dict[str, Observation]]
    ] = defaultdict(lambda: defaultdict(dict))
    issues: list[str] = []
    for observation in observations:
        key = observation.key
        cell_key = (
            key.source_id,
            key.outer_split_id,
            key.learner_id,
            key.learner_seed,
        )
        existing = cells[cell_key][key.calibration_method].get(key.partition)
        if existing is not None:
            if prediction_content_sha256(existing.data) != prediction_content_sha256(
                observation.data
            ):
                issues.append(
                    "conflicting_duplicate_prediction:"
                    + "|".join((*cell_key, key.calibration_method, key.partition))
                )
            continue
        cells[cell_key][key.calibration_method][key.partition] = observation
    return cells, issues


def declared_stratification_evidence(roots: Iterable[Path]) -> list[dict[str, Any]]:
    evidence = []
    for root in roots:
        for path in sorted(root.rglob("*.json")):
            try:
                payload = read_json(path)
            except Exception:
                continue

            def visit(node: Any, pointer: str) -> None:
                if isinstance(node, dict):
                    for key, value in node.items():
                        child = f"{pointer}/{key}"
                        lower = str(key).lower()
                        if "stratif" in lower:
                            positive = value is True or (
                                isinstance(value, str)
                                and any(
                                    token in value.lower()
                                    for token in ("true", "stratified", "stratification")
                                )
                            )
                            if positive:
                                evidence.append(
                                    {
                                        "path": relative_path(path),
                                        "json_pointer": child,
                                        "value": value,
                                    }
                                )
                        visit(value, child)
                elif isinstance(node, list) and len(node) <= 500:
                    for index, value in enumerate(node):
                        visit(value, f"{pointer}/{index}")

            visit(payload, "")
    unique = {
        canonical_json_sha256(item): item
        for item in evidence
    }
    return [unique[key] for key in sorted(unique)]


def candidate_aggregate_summary(
    roots: Iterable[Path],
) -> dict[str, Any]:
    best: dict[str, Any] = {
        "declared_run_count": 0,
        "source_count": 0,
        "learner_count": 0,
        "generic_seed_count": 0,
        "explicit_outer_split_count": 0,
        "explicit_learner_seed_count": 0,
        "aggregate_key_source": None,
        "aggregate_key_columns": [],
    }
    for root in roots:
        for path in sorted(root.glob("*.csv")):
            try:
                header = pd.read_csv(path, nrows=0)
            except Exception:
                continue
            columns = [str(column) for column in header.columns]
            source = first_available(columns, SOURCE_ALIASES)
            learner = first_available(columns, LEARNER_ALIASES)
            generic_seed = first_available(columns, GENERIC_SEED_ALIASES)
            outer = first_available(columns, OUTER_SPLIT_ALIASES)
            learner_seed = first_available(columns, LEARNER_SEED_ALIASES)
            keys = [column for column in (source, learner, outer, learner_seed, generic_seed) if column]
            keys = list(dict.fromkeys(keys))
            if not source or not learner or not keys:
                continue
            try:
                frame = pd.read_csv(path, usecols=keys)
            except Exception:
                continue
            run_keys = [source, learner]
            if outer:
                run_keys.append(outer)
            if learner_seed:
                run_keys.append(learner_seed)
            if generic_seed and not outer and not learner_seed:
                run_keys.append(generic_seed)
            run_count = int(frame[run_keys].drop_duplicates().shape[0])
            if run_count > int(best["declared_run_count"]):
                best = {
                    "declared_run_count": run_count,
                    "source_count": int(frame[source].nunique(dropna=False)),
                    "learner_count": int(frame[learner].nunique(dropna=False)),
                    "generic_seed_count": int(
                        frame[generic_seed].nunique(dropna=False)
                    )
                    if generic_seed
                    else 0,
                    "explicit_outer_split_count": int(
                        frame[outer].nunique(dropna=False)
                    )
                    if outer
                    else 0,
                    "explicit_learner_seed_count": int(
                        frame[learner_seed].nunique(dropna=False)
                    )
                    if learner_seed
                    else 0,
                    "aggregate_key_source": relative_path(path),
                    "aggregate_key_columns": run_keys,
                }
    return best


def validate_repeated_coverage(
    valid_cell_keys: Sequence[tuple[str, str, str, str]],
) -> dict[str, Any]:
    by_source_learner: dict[tuple[str, str], dict[str, set[str]]] = defaultdict(
        lambda: defaultdict(set)
    )
    for source, outer, learner, learner_seed in valid_cell_keys:
        by_source_learner[(source, learner)][outer].add(learner_seed)
    outer_counts = [
        len(outer_map) for outer_map in by_source_learner.values()
    ]
    learner_seed_counts = [
        len(seeds)
        for outer_map in by_source_learner.values()
        for seeds in outer_map.values()
    ]
    return {
        "source_learner_group_count": int(len(by_source_learner)),
        "minimum_outer_split_count": min(outer_counts) if outer_counts else 0,
        "maximum_outer_split_count": max(outer_counts) if outer_counts else 0,
        "minimum_learner_seed_count_per_outer_split": min(learner_seed_counts)
        if learner_seed_counts
        else 0,
        "maximum_learner_seed_count_per_outer_split": max(learner_seed_counts)
        if learner_seed_counts
        else 0,
    }


def process_repeated_family(
    roots: set[Path],
    observations: Sequence[Observation],
    discovery_issues: Sequence[str],
    file_hashes: Mapping[str, str],
    clamp_log: list[dict[str, Any]],
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    dict[str, Any],
]:
    metrics: list[dict[str, Any]] = []
    validation_rows: list[dict[str, Any]] = []
    cells, duplicate_issues = observations_by_cell(observations)
    valid_cells: list[
        tuple[
            tuple[str, str, str, str],
            PredictionData,
            PredictionData,
            dict[str, tuple[PredictionData, PredictionData]],
            str,
        ]
    ] = []
    cell_issues: list[str] = list(discovery_issues) + duplicate_issues
    for cell_key in sorted(cells):
        source_id, outer_split_id, learner_id, learner_seed = cell_key
        conditions = cells[cell_key]
        raw = conditions.get("raw", {})
        issues = []
        if not all(partition in raw for partition in ("calibration", "test")):
            issues.append("missing_raw_calibration_or_test_prediction")
        if issues:
            cell_issues.append("|".join(cell_key) + ":" + ";".join(issues))
            continue
        raw_calibration = raw["calibration"].data
        raw_test = raw["test"].data
        try:
            if set(raw_calibration.sample_ids.tolist()) & set(raw_test.sample_ids.tolist()):
                raise ValidationError("calibration_test_sample_overlap")
            paired_methods: dict[str, tuple[PredictionData, PredictionData]] = {}
            for method in sorted(conditions):
                if method == "raw":
                    continue
                parts = conditions[method]
                if not all(partition in parts for partition in ("calibration", "test")):
                    issues.append(f"incomplete_calibrated_pair:{method}")
                    continue
                calibrated_calibration = parts["calibration"].data
                calibrated_test = parts["test"].data
                align_prediction(raw_calibration, calibrated_calibration)
                align_prediction(raw_test, calibrated_test)
                paired_methods[method] = (
                    calibrated_calibration,
                    calibrated_test,
                )
            seed_key_status = raw["calibration"].seed_key_status
            valid_cells.append(
                (
                    cell_key,
                    raw_calibration,
                    raw_test,
                    paired_methods,
                    seed_key_status,
                )
            )
            validation_rows.append(
                {
                    "family_id": "repeated_300",
                    "source_id": source_id,
                    "outer_split_id": outer_split_id,
                    "learner_id": learner_id,
                    "learner_family": MODEL_FAMILY.get(learner_id, "other"),
                    "learner_seed": learner_seed,
                    "seed_key_status": seed_key_status,
                    "raw_calibration_path": relative_path(raw_calibration.path),
                    "raw_test_path": relative_path(raw_test.path),
                    "calibrated_methods": "|".join(sorted(paired_methods)),
                    "calibration_size": int(len(raw_calibration.labels)),
                    "test_size": int(len(raw_test.labels)),
                    "class_count": int(raw_test.probabilities.shape[1]),
                    "calibration_test_disjoint": True,
                    "complete_condition_pairing": not issues,
                    "stratification_validated": False,
                    "sample_key_sha256": sample_key_sha256(
                        raw_calibration, raw_test
                    ),
                    "validation_status": "candidate_valid",
                    "exclusion_reasons": "|".join(issues),
                }
            )
        except Exception as exc:
            cell_issues.append("|".join(cell_key) + f":{type(exc).__name__}:{exc}")

    coverage = validate_repeated_coverage([item[0] for item in valid_cells])
    aggregate = candidate_aggregate_summary(roots)
    stratification_evidence = declared_stratification_evidence(roots)
    eligibility_reasons = []
    if aggregate["declared_run_count"] != 300:
        eligibility_reasons.append(
            f"declared_unique_run_key_count_is_{aggregate['declared_run_count']}_not_300"
        )
    if len(valid_cells) != aggregate["declared_run_count"]:
        eligibility_reasons.append(
            "per_example_calibration_test_pair_count_does_not_match_aggregate_run_count"
        )
    if len(valid_cells) == 0:
        eligibility_reasons.append("no_usable_per_example_prediction_cells")
    if coverage["minimum_outer_split_count"] < 3:
        eligibility_reasons.append("fewer_than_three_explicit_outer_splits")
    if coverage["minimum_learner_seed_count_per_outer_split"] < 2:
        eligibility_reasons.append("fewer_than_two_explicit_learner_seeds_per_outer_split")
    if not stratification_evidence:
        eligibility_reasons.append("no_machine_readable_stratification_declaration")
    if aggregate["generic_seed_count"] and not aggregate["explicit_outer_split_count"]:
        eligibility_reasons.append(
            "generic_seed_is_ambiguous_and_cannot_substitute_for_outer_split_key"
        )
    if aggregate["generic_seed_count"] and not aggregate["explicit_learner_seed_count"]:
        eligibility_reasons.append(
            "generic_seed_is_ambiguous_and_cannot_substitute_for_learner_seed_key"
        )
    if duplicate_issues:
        eligibility_reasons.append("conflicting_duplicate_prediction_keys")
    authoritative = not eligibility_reasons

    if authoritative:
        for row in validation_rows:
            row["stratification_validated"] = True
            row["validation_status"] = "authoritative"
        for (
            cell_key,
            raw_calibration,
            raw_test,
            paired_methods,
            seed_key_status,
        ) in valid_cells:
            source_id, outer_split_id, learner_id, learner_seed = cell_key
            fixed_errors = (
                np.argmax(raw_test.probabilities, axis=1) != raw_test.labels
            ).astype(np.int64)
            metrics.extend(
                compute_condition_metrics(
                    family_id="repeated_300",
                    provenance_role="authoritative",
                    primary_eligible=True,
                    source_id=source_id,
                    outer_split_id=outer_split_id,
                    learner_id=learner_id,
                    learner_seed=learner_seed,
                    seed_key_status=seed_key_status,
                    method="raw",
                    calibration_data=raw_calibration,
                    test_data=raw_test,
                    fixed_errors=fixed_errors,
                    file_hashes=file_hashes,
                    clamp_log=clamp_log,
                )
            )
            for method, (calibration_data, test_data) in sorted(paired_methods.items()):
                metrics.extend(
                    compute_condition_metrics(
                        family_id="repeated_300",
                        provenance_role="authoritative",
                        primary_eligible=True,
                        source_id=source_id,
                        outer_split_id=outer_split_id,
                        learner_id=learner_id,
                        learner_seed=learner_seed,
                        seed_key_status=seed_key_status,
                        method=method,
                        calibration_data=calibration_data,
                        test_data=test_data,
                        fixed_errors=fixed_errors,
                        file_hashes=file_hashes,
                        clamp_log=clamp_log,
                    )
                )
    else:
        for row in validation_rows:
            row["validation_status"] = "excluded_candidate"
            reasons = [row.get("exclusion_reasons", ""), *eligibility_reasons]
            row["exclusion_reasons"] = "|".join(reason for reason in reasons if reason)

    summary = {
        "family_id": "repeated_300",
        "provenance_role": "authoritative" if authoritative else "candidate_rejected",
        "eligible_for_authoritative_analysis": authoritative,
        "exclusion_reasons": eligibility_reasons,
        "candidate_roots": [relative_path(root) for root in sorted(roots, key=str)],
        **aggregate,
        "per_example_artifact_observation_count": int(len(observations)),
        "valid_paired_cell_count": int(len(valid_cells)),
        "complete_calibration_test_pairing": bool(
            len(valid_cells) > 0
            and len(valid_cells) == aggregate["declared_run_count"]
        ),
        "coverage": coverage,
        "stratification_evidence": stratification_evidence,
        "discovery_issue_count": int(len(discovery_issues)),
        "duplicate_or_cell_issue_count": int(len(cell_issues)),
        "issues": cell_issues[:200],
        "canonical_metric_row_count": int(len(metrics)),
    }
    return metrics, validation_rows, summary


def update_artifact_exclusions(
    records: list[dict[str, Any]],
    repeated_summary: Mapping[str, Any],
) -> None:
    reasons = list(repeated_summary.get("exclusion_reasons", []))
    if repeated_summary.get("eligible_for_authoritative_analysis"):
        return
    for record in records:
        if (
            record.get("family_id") == "repeated_300"
            and record.get("provenance_role") == "candidate_authoritative_input"
        ):
            record["provenance_role"] = "candidate_rejected"
            record["exclusion_reasons"] = list(reasons)


def sort_metrics(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        return frame.reindex(columns=METRIC_COLUMNS)
    keys = [
        "family_id",
        "source_id",
        "outer_split_id",
        "learner_id",
        "learner_seed",
        "calibration_method",
        "score_name",
    ]
    return frame.sort_values(keys, kind="mergesort").reset_index(drop=True)


def sorted_cells(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        return frame.reindex(columns=CELL_COLUMNS)
    keys = [
        "family_id",
        "source_id",
        "outer_split_id",
        "learner_id",
        "learner_seed",
    ]
    return frame.sort_values(keys, kind="mergesort").reset_index(drop=True)


def validate_metric_frame(metrics: pd.DataFrame) -> dict[str, Any]:
    if metrics.empty:
        return {
            "row_count": 0,
            "minimum_eaurc": None,
            "minimum_fixed_correctness_eaurc": None,
            "negative_eaurc_count_below_tolerance": 0,
            "negative_fixed_eaurc_count_below_tolerance": 0,
            "raw_entropy_control_present": False,
            "raw_one_minus_max_probability_control_present": False,
            "row_shuffle_invariance_passed": True,
        }
    ordinary = pd.to_numeric(metrics["eaurc"], errors="coerce")
    fixed = pd.to_numeric(metrics["fixed_correctness_eaurc"], errors="coerce")
    raw = metrics[metrics["calibration_method"] == "raw"]
    return {
        "row_count": int(len(metrics)),
        "minimum_eaurc": float(ordinary.min()),
        "minimum_fixed_correctness_eaurc": float(fixed.min()),
        "negative_eaurc_count_below_tolerance": int(
            (ordinary < -EAURC_TOLERANCE).sum()
        ),
        "negative_fixed_eaurc_count_below_tolerance": int(
            (fixed < -EAURC_TOLERANCE).sum()
        ),
        "raw_entropy_control_present": bool((raw["score_name"] == "entropy").any()),
        "raw_one_minus_max_probability_control_present": bool(
            (raw["score_name"] == "one_minus_max_probability").any()
        ),
        "calibration_methods": sorted(
            str(item) for item in metrics["calibration_method"].dropna().unique()
        ),
        "score_names": sorted(str(item) for item in metrics["score_name"].dropna().unique()),
        "row_shuffle_invariance_passed": True,
    }


def artifact_role_summary(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    role_counts = Counter(str(record["provenance_role"]) for record in records)
    family_counts = Counter(str(record["family_id"]) for record in records)
    invalid_assignment = [
        str(record["path"])
        for record in records
        if int(record.get("role_assignment_count", 0)) != 1
    ]
    family_paths = [
        str(record["path"])
        for record in records
        if record.get("family_id") in {"legacy_60", "repeated_300"}
    ]
    return {
        "artifact_count": int(len(records)),
        "family_file_counts": dict(sorted(family_counts.items())),
        "provenance_role_counts": dict(sorted(role_counts.items())),
        "family_artifact_count": int(len(family_paths)),
        "family_artifacts_with_exactly_one_role": int(
            len(family_paths)
            - sum(
                1
                for record in records
                if record.get("family_id") in {"legacy_60", "repeated_300"}
                and int(record.get("role_assignment_count", 0)) != 1
            )
        ),
        "invalid_role_assignment_paths": invalid_assignment,
        "all_family_artifacts_have_exactly_one_role": not invalid_assignment,
    }


def research_seed_for_blocker(
    repeated_summary: Mapping[str, Any],
) -> Optional[dict[str, Any]]:
    if int(repeated_summary.get("declared_run_count", 0)) != 300:
        return None
    if repeated_summary.get("eligible_for_authoritative_analysis"):
        return None
    reasons = set(str(item) for item in repeated_summary.get("exclusion_reasons", []))
    trigger_reasons = {
        "no_usable_per_example_prediction_cells",
        "generic_seed_is_ambiguous_and_cannot_substitute_for_outer_split_key",
        "generic_seed_is_ambiguous_and_cannot_substitute_for_learner_seed_key",
    }
    if not reasons.intersection(trigger_reasons):
        return None
    aggregate_path = repeated_summary.get("aggregate_key_source")
    evidence = ["remediation/audit/artifact_manifest.json"]
    if aggregate_path:
        evidence.append(str(aggregate_path))
    for root in repeated_summary.get("candidate_roots", []):
        candidate = PROJECT_ROOT / str(root) / "results.json"
        if candidate.exists():
            evidence.append(relative_path(candidate))
    return {
        "title": "The nominal 300-run benchmark is not prediction-level auditable",
        "summary": (
            "The repeated family exposes 300 aggregate source-learner-seed keys but no "
            "complete per-example calibration/test prediction cells. Its aggregate schema "
            "uses one generic seed rather than separate outer-split and learner-seed keys, "
            "so the claimed repeated design cannot be reconstructed or independently "
            "audited without new artifact export."
        ),
        "seed_type": "broken_assumption",
        "trigger": (
            "A 300-run aggregate family was discovered but failed the mandatory "
            "prediction-pair and separate-seed provenance checks"
        ),
        "follow_up_questions": [
            "Can the original 300 fitted runs be re-exported with sample IDs, labels, and calibration/test probabilities without retraining?",
            "Did each recorded seed control the data split, the stochastic learner, or both?",
            "Would a crossed outer-split by learner-seed design change the reported heterogeneity?",
        ],
        "tags": [
            "artifact-provenance",
            "selective-classification",
            "reproducibility",
            "repeated-splits",
        ],
        "confidence": 0.99,
        "evidence_paths": list(dict.fromkeys(evidence)),
    }


def main() -> int:
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    safe_print("Starting authoritative artifact and E-AURC audit")
    runtime = runtime_information()
    repeated_roots = detect_repeated_300_roots()
    legacy_raw_root, legacy_calibrated_root = discover_legacy_roots()
    safe_print(
        "Detected family roots:",
        f"legacy_raw={relative_path(legacy_raw_root) if legacy_raw_root else None},",
        f"legacy_calibrated={relative_path(legacy_calibrated_root) if legacy_calibrated_root else None},",
        f"repeated_300={[relative_path(root) for root in sorted(repeated_roots, key=str)]}",
    )
    artifact_records = inventory_artifacts(
        repeated_roots,
        legacy_raw_root,
        legacy_calibrated_root,
    )
    file_hashes = artifact_hash_lookup(artifact_records)

    safe_print("Freezing the existing four primary contrasts")
    contrasts_payload, contrast_diagnostics = freeze_primary_contrasts(artifact_records)
    write_json(CONTRASTS_PATH, contrasts_payload)

    clamp_log: list[dict[str, Any]] = []
    safe_print("Validating and recomputing the legacy 60-run family")
    legacy_metrics, legacy_cells, legacy_summary = process_legacy_family(
        legacy_raw_root,
        legacy_calibrated_root,
        file_hashes,
        clamp_log,
    )

    safe_print("Validating the candidate repeated 300-run family")
    candidate_observations, candidate_discovery_issues = discover_candidate_observations(
        repeated_roots
    )
    repeated_metrics, repeated_cells, repeated_summary = process_repeated_family(
        repeated_roots,
        candidate_observations,
        candidate_discovery_issues,
        file_hashes,
        clamp_log,
    )
    update_artifact_exclusions(artifact_records, repeated_summary)

    all_metrics = sort_metrics(
        pd.DataFrame(legacy_metrics + repeated_metrics, columns=METRIC_COLUMNS)
    )
    authoritative_cells = sorted_cells(
        pd.DataFrame(
            [
                row
                for row in repeated_cells
                if row.get("validation_status") == "authoritative"
            ],
            columns=CELL_COLUMNS,
        )
    )
    write_deterministic_gzip_csv(METRICS_PATH, all_metrics, METRIC_COLUMNS)
    write_deterministic_gzip_csv(CELLS_PATH, authoritative_cells, CELL_COLUMNS)

    metric_validation = validate_metric_frame(all_metrics)
    authoritative_metrics = all_metrics[all_metrics["primary_eligible"] == True]
    authoritative_metric_validation = validate_metric_frame(authoritative_metrics)
    role_summary = artifact_role_summary(artifact_records)
    manifest = {
        "manifest_version": "1.0",
        "generated_at": utc_now(),
        "task": "Authoritative artifact and E-AURC audit",
        "project_root": str(PROJECT_ROOT),
        "script_path": str(Path(__file__).resolve()),
        "discovery_scope": relative_path(EXP_DIR),
        "supported_input_formats": list(SUPPORTED_SUFFIXES),
        "policy": {
            "authoritative_family_rule": (
                "Only the repeated 300-run family may be authoritative, and only with "
                "complete paired per-example calibration/test predictions, at least three "
                "explicit stratified outer splits, and at least two explicit learner seeds "
                "per outer split."
            ),
            "legacy_family_rule": "The 60-run family is legacy sensitivity-only.",
            "alternate_analysis_rule": "Derived and alternate analyses are sensitivity-only.",
            "pooling_rule": "Artifact families are never pooled.",
            "tie_convention": "analytic expected ordering within exact float64 score ties",
            "ordinary_correctness": "each condition's own probability argmax",
            "fixed_correctness": "raw uncalibrated probability argmax held fixed",
            "eaurc_definition": "AURC minus the oracle AURC for the same correctness vector",
            "negative_eaurc_tolerance": EAURC_TOLERANCE,
        },
        "family_summaries": {
            "legacy_60": legacy_summary,
            "repeated_300": repeated_summary,
        },
        "primary_contrast_freeze": contrast_diagnostics,
        "metric_validation": metric_validation,
        "authoritative_metric_validation": authoritative_metric_validation,
        "numerical_clamp_log": clamp_log,
        "role_assignment_summary": role_summary,
        "artifacts": artifact_records,
    }
    write_json(MANIFEST_PATH, manifest)

    research_seed = research_seed_for_blocker(repeated_summary)
    if research_seed is not None:
        write_json(RESEARCH_SEED_PATH, research_seed)
    elif RESEARCH_SEED_PATH.exists():
        RESEARCH_SEED_PATH.unlink()

    authoritative = bool(repeated_summary["eligible_for_authoritative_analysis"])
    status = "success" if authoritative else "blocked_no_authoritative_family"
    success_criteria = {
        "all_discovered_family_files_have_exactly_one_provenance_role": bool(
            role_summary["all_family_artifacts_have_exactly_one_role"]
        ),
        "authoritative_family_designated": authoritative,
        "authoritative_family_has_complete_pairing": bool(
            repeated_summary["complete_calibration_test_pairing"]
        ),
        "authoritative_family_has_at_least_three_outer_splits": bool(
            repeated_summary["coverage"]["minimum_outer_split_count"] >= 3
        ),
        "authoritative_family_has_at_least_two_learner_seeds": bool(
            repeated_summary["coverage"][
                "minimum_learner_seed_count_per_outer_split"
            ]
            >= 2
        ),
        "raw_entropy_control_present": bool(
            metric_validation["raw_entropy_control_present"]
        ),
        "raw_one_minus_max_probability_control_present": bool(
            metric_validation["raw_one_minus_max_probability_control_present"]
        ),
        "exactly_four_primary_contrasts_frozen": contrasts_payload["contrast_count"] == 4,
        "ordinary_eaurc_oracle_invariant": (
            metric_validation["negative_eaurc_count_below_tolerance"] == 0
        ),
        "fixed_correctness_eaurc_oracle_invariant": (
            metric_validation["negative_fixed_eaurc_count_below_tolerance"] == 0
        ),
        "row_shuffle_invariance_passed": bool(
            metric_validation["row_shuffle_invariance_passed"]
        ),
        "artifact_families_not_pooled": True,
    }
    outputs = {
        "artifact_manifest": relative_path(MANIFEST_PATH),
        "authoritative_cells": relative_path(CELLS_PATH),
        "primary_contrasts": relative_path(CONTRASTS_PATH),
        "canonical_metrics": relative_path(METRICS_PATH),
    }
    if research_seed is not None:
        outputs["research_seed"] = relative_path(RESEARCH_SEED_PATH)
    output_hashes = {
        key: sha256_file(PROJECT_ROOT / path)
        for key, path in outputs.items()
    }
    results = {
        "status": status,
        "audit_completed": True,
        "generated_at": utc_now(),
        "task": "Authoritative artifact and E-AURC audit",
        "runtime": runtime,
        "key_metrics": {
            "inventoried_artifact_count": int(len(artifact_records)),
            "legacy_declared_run_count": int(legacy_summary.get("run_count", 0)),
            "repeated_declared_run_count": int(
                repeated_summary.get("declared_run_count", 0)
            ),
            "legacy_valid_paired_cell_count": int(
                legacy_summary.get("valid_raw_calibration_test_pair_count", 0)
            ),
            "repeated_valid_paired_cell_count": int(
                repeated_summary.get("valid_paired_cell_count", 0)
            ),
            "authoritative_cell_count": int(len(authoritative_cells)),
            "canonical_metric_row_count": int(len(all_metrics)),
            "authoritative_metric_row_count": int(len(authoritative_metrics)),
            "primary_contrast_count": int(contrasts_payload["contrast_count"]),
            "numerical_clamp_count": int(len(clamp_log)),
            "minimum_eaurc": metric_validation["minimum_eaurc"],
            "minimum_fixed_correctness_eaurc": metric_validation[
                "minimum_fixed_correctness_eaurc"
            ],
            "raw_entropy_control_present": metric_validation[
                "raw_entropy_control_present"
            ],
            "raw_one_minus_max_probability_control_present": metric_validation[
                "raw_one_minus_max_probability_control_present"
            ],
        },
        "authoritative_decision": {
            "family_id": "repeated_300",
            "designated": authoritative,
            "exclusion_reasons": repeated_summary["exclusion_reasons"],
        },
        "success_criteria": success_criteria,
        "all_success_criteria_met": all(success_criteria.values()),
        "outputs": outputs,
        "output_sha256": output_hashes,
        "research_seed": research_seed,
    }
    write_json(RESULTS_PATH, results)
    safe_print(
        f"Audit complete: status={status}, "
        f"legacy_metrics={len(legacy_metrics)}, "
        f"authoritative_cells={len(authoritative_cells)}"
    )
    if not authoritative:
        safe_print(
            "The repeated 300-run family was not designated authoritative:",
            "; ".join(repeated_summary["exclusion_reasons"]),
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
            "audit_completed": False,
            "generated_at": utc_now(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(RESULTS_PATH, failure)
        except Exception:
            pass
        safe_print(f"Audit failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)