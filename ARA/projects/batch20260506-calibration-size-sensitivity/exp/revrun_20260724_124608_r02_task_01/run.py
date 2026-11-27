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
import gzip
import hashlib
import importlib.metadata as importlib_metadata
import json
import math
import os
import pwd
import re
import sys
import traceback
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


def _add_interpreter_user_site() -> None:
    version = f"python{sys.version_info.major}.{sys.version_info.minor}"
    try:
        home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    except (KeyError, OSError):
        return
    candidate = home / ".local" / "lib" / version / "site-packages"
    if candidate.is_dir() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))


_add_interpreter_user_site()

try:
    import numpy as np
    import pandas as pd
except Exception as exc:
    raise RuntimeError(
        "This audit requires NumPy and pandas from the configured Python environment"
    ) from exc


ACTIONS = ("raw", "temperature_scaled", "diagonal_calibrated")
CALIBRATED_ACTIONS = ACTIONS[1:]
ACTION_DIRECTORY_MAP = {
    "temperature_scaling": "temperature_scaled",
    "temperature_scaled": "temperature_scaled",
    "dirichlet_calibration": "diagonal_calibrated",
    "diagonal_calibrated": "diagonal_calibrated",
}
KNOWN_SUFFIXES = {
    ".csv",
    ".json",
    ".json.gz",
    ".jsonl",
    ".ndjson",
    ".npy",
    ".npz",
    ".log",
    ".txt",
    ".yaml",
    ".yml",
}
METRIC_PREFIXES = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
REPORTED_HEADLINES = {
    "crossfit_infeasible_rows": 360,
    "common_grid_cells": 630,
    "rectangular_dataset_count": 14,
    "mnist_omissions": 23,
}
FROZEN_FAMILY_MAP = {
    "6-letter": "letter",
    "28-optdigits": "optdigits",
    "32-pendigits": "pendigits",
    "182-satimage": "satimage",
    "30-page-blocks": "page-blocks",
    "181-yeast": "yeast",
    "12-mfeat-factors": "mfeat",
    "14-mfeat-fourier": "mfeat",
    "16-mfeat-karhunen": "mfeat",
    "60-waveform-5000": "waveform-5000",
    "36-segment": "segment",
    "40670-dna": "dna",
    "41027-jungle-chess-2pcs-raw-endgame-complete": (
        "jungle-chess-2pcs-raw-endgame-complete"
    ),
    "40499-texture": "texture",
    "554-mnist-784": "mnist-784",
}
LEDGER_KEY_COLUMNS = [
    "dataset_family",
    "dataset",
    "model",
    "repetition",
    "verified_outer_partition",
    "calibration_fraction",
    "action",
    "example_id",
]
LEDGER_COLUMNS = LEDGER_KEY_COLUMNS + [
    "outer_partition_classification",
    "outer_partition_verified",
    "example_position",
    "true_class",
    "predicted_class",
    "prediction_confidence",
    "prediction_available",
    "effective_action",
    "fallback_action",
    "fallback_rule_id",
    "crossfit_status",
    "crossfit_feasible",
    "failure_reason",
    "n_classes",
    "n_calibration_examples",
    "n_observed_classes",
    "calibration_samples_per_class",
    "minimum_observed_class_count",
    "crossfit_n_splits",
    "train_id_sha256",
    "calibration_id_sha256",
    "test_id_sha256",
    "outer_train_pool_id_sha256",
    "split_triplet_sha256",
    "split_id_verification_status",
    "test_ids_match_recorded_outer_split",
    "prediction_artifact",
    "raw_prediction_artifact",
    "calibration_artifact",
    "action_pairing_status",
    "in_630_common_grid",
    "in_rectangular_14_dataset_grid",
]
FALLBACK_RULES = {
    "RAW_IDENTITY": {
        "description": "Raw predictions require no calibrator or cross-fitting.",
        "conditions": ["requested action is raw", "the raw prediction row is valid"],
        "crossfit_status": "not_required_raw_identity",
        "fallback_action": "none",
        "allowed_effective_actions": ["raw"],
    },
    "CROSSFIT_FEASIBLE_USE_REQUESTED": {
        "description": (
            "Use the requested calibrated action when class-stratified cross-fitting "
            "is feasible and its paired prediction is available."
        ),
        "conditions": [
            "at least two calibration examples",
            "at least two observed classes",
            "every observed class has at least two calibration examples",
            "paired requested-action prediction is available",
        ],
        "crossfit_status": "feasible",
        "fallback_action": "none",
        "allowed_effective_actions": list(CALIBRATED_ACTIONS),
    },
    "SMALL_CLASS_USE_RAW": {
        "description": (
            "Use raw predictions when stratified cross-fitting cannot place every "
            "observed class in at least two folds."
        ),
        "conditions": ["derived class-support feasibility is false", "raw prediction exists"],
        "crossfit_status": "infeasible_class_support",
        "fallback_action": "raw",
        "allowed_effective_actions": ["raw"],
    },
    "SOURCE_DIAGNOSTIC_FAILURE_USE_RAW": {
        "description": (
            "Use raw predictions when a recorded cross-fit diagnostic reports an "
            "additional failure such as probability-parity rejection."
        ),
        "conditions": [
            "derived class-support feasibility is true",
            "recorded cross-fit diagnostic is infeasible",
            "raw prediction exists",
        ],
        "crossfit_status": "infeasible_source_diagnostic",
        "fallback_action": "raw",
        "allowed_effective_actions": ["raw"],
    },
    "ACTION_UNAVAILABLE_USE_RAW": {
        "description": (
            "Use the paired raw prediction when the requested calibrated prediction "
            "is missing, malformed, or cannot be paired to the raw example order."
        ),
        "conditions": [
            "requested-action prediction is unavailable",
            "paired raw prediction exists",
        ],
        "crossfit_status": "prediction_unavailable",
        "fallback_action": "raw",
        "allowed_effective_actions": ["raw"],
    },
    "NO_EVALUABLE_ACTION": {
        "description": (
            "No prediction is evaluable when neither the requested action nor a "
            "paired raw prediction is available."
        ),
        "conditions": ["requested-action prediction is unavailable", "raw prediction unavailable"],
        "crossfit_status": "not_evaluable",
        "fallback_action": "none",
        "allowed_effective_actions": ["none"],
    },
}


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
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
        else:
            raise


class AuditError(RuntimeError):
    pass


@dataclass
class PredictionSummary:
    predicted_class: np.ndarray
    confidence: np.ndarray
    row_available: np.ndarray
    artifact_path: Path | None
    pairing_status: str
    schema_valid: bool
    error: str = ""


@dataclass
class DatasetInfo:
    dataset: str
    family: str
    dataset_name: str
    n_rows: int
    n_classes: int
    static_train_ids: tuple[Any, ...]
    static_calibration_ids: tuple[Any, ...]
    static_test_ids: tuple[Any, ...]
    split_csv_status: str
    planned_splits: list[tuple[float, str]]
    manifest_record: dict[str, Any]


@dataclass
class BaseCell:
    dataset: str
    dataset_family: str
    model: str
    repetition: str
    calibration_fraction: float
    n_rows: int
    manifest_n_classes: int
    raw_test_path: Path | None
    calibration_path: Path | None
    action_paths: dict[str, Path | None]
    artifact_presence: dict[str, bool]
    status: str = "uninspected"
    errors: list[str] = field(default_factory=list)
    n_classes: int = 0
    n_calibration_examples: int = 0
    n_observed_classes: int = 0
    minimum_observed_class_count: int = 0
    class_counts_json: str = "{}"
    class_crossfit_feasible: bool = False
    class_failure_reason: str = "not_inspected"
    crossfit_n_splits: int = 0
    test_ids: np.ndarray | None = None
    test_labels: np.ndarray | None = None
    test_canonical_ids: list[str] = field(default_factory=list)
    train_id_sha256: str = ""
    calibration_id_sha256: str = ""
    test_id_sha256: str = ""
    test_order_sha256: str = ""
    outer_train_pool_id_sha256: str = ""
    split_triplet_sha256: str = ""
    split_id_verification_status: str = "unverifiable"
    test_ids_match_recorded_outer_split: bool = False
    verified_outer_partition: str = "unverifiable"
    outer_partition_classification: str = "unverifiable_from_recorded_ids"
    predictions: dict[str, PredictionSummary] = field(default_factory=dict)

    @property
    def base_key(self) -> tuple[str, str, str, str]:
        return (
            self.dataset,
            self.model,
            fraction_token(self.calibration_fraction),
            self.repetition,
        )


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, set):
        return sorted(value)
    if isinstance(value, tuple):
        return list(value)
    if pd.isna(value):
        return None
    raise TypeError(f"Cannot serialize {type(value).__name__}")


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True, default=json_default)
        handle.write("\n")
    temporary.replace(path)


def write_frame(path: Path, frame: pd.DataFrame) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    frame.to_csv(temporary, index=False)
    temporary.replace(path)


def derive_project_root(script_path: Path) -> Path:
    candidates = [script_path.parent, *script_path.parents]
    for candidate in candidates:
        marker = candidate / "exp" / "task_01" / "datasets" / "manifest.json"
        if marker.is_file():
            return candidate.resolve()
    raise FileNotFoundError(
        "Could not derive the project root from run.py; expected "
        "exp/task_01/datasets/manifest.json in an ancestor"
    )


def normalized_suffix(path: Path) -> str:
    name = path.name.lower()
    if name.endswith(".json.gz"):
        return ".json.gz"
    return path.suffix.lower()


def relative_to_project(path: Path | None, project_root: Path) -> str:
    if path is None:
        return ""
    try:
        return path.resolve().relative_to(project_root).as_posix()
    except ValueError:
        return str(path.resolve())


def artifact_category(path: Path) -> str:
    name = path.name.lower()
    suffix = normalized_suffix(path)
    text = path.as_posix().lower()
    if "manifest" in name:
        return "manifest"
    if suffix in {".log", ".txt", ".jsonl", ".ndjson"} or name in {
        "stdout.txt",
        "stderr.txt",
    }:
        return "log"
    if "prediction" in text or "probabilit" in text:
        return "prediction"
    if "split" in name or "indices" in name:
        return "split_identifier"
    if suffix == ".csv":
        return "table"
    if suffix in {".json", ".json.gz", ".yaml", ".yml"}:
        return "configuration_or_metadata"
    if suffix in {".npy", ".npz"}:
        return "array"
    return "other"


def discover_known_artifacts(
    project_root: Path, current_task_dir: Path
) -> tuple[list[Path], dict[str, Any]]:
    files: list[Path] = []
    skipped_errors: list[str] = []
    for directory, directory_names, file_names in os.walk(project_root):
        current = Path(directory)
        try:
            if current.resolve() == current_task_dir.resolve():
                directory_names[:] = []
                continue
        except OSError:
            pass
        directory_names[:] = [
            name
            for name in directory_names
            if name not in {".git", "__pycache__", ".agents", ".codex"}
        ]
        for name in file_names:
            path = current / name
            if normalized_suffix(path) in KNOWN_SUFFIXES:
                files.append(path)
    files = sorted(set(files), key=lambda path: path.as_posix())
    suffix_counts = Counter(normalized_suffix(path) for path in files)
    category_counts = Counter(artifact_category(path) for path in files)
    return files, {
        "known_artifact_count": len(files),
        "counts_by_suffix": dict(sorted(suffix_counts.items())),
        "counts_by_category": dict(sorted(category_counts.items())),
        "discovery_errors": skipped_errors,
    }


def inspect_csv_schemas(
    paths: Iterable[Path],
) -> tuple[dict[Path, list[str]], dict[str, list[str]], list[dict[str, str]]]:
    schemas: dict[Path, list[str]] = {}
    metric_columns: dict[str, set[str]] = {prefix: set() for prefix in METRIC_PREFIXES}
    errors: list[dict[str, str]] = []
    for path in paths:
        if normalized_suffix(path) != ".csv":
            continue
        try:
            header = pd.read_csv(path, nrows=0)
            columns = [str(column) for column in header.columns]
            schemas[path] = columns
            for prefix in METRIC_PREFIXES:
                metric_columns[prefix].update(
                    column for column in columns if column.lower().startswith(prefix)
                )
        except Exception as exc:
            errors.append(
                {"path": str(path), "error": f"{type(exc).__name__}: {exc}"}
            )
    return (
        schemas,
        {
            prefix: sorted(values, key=natural_key)
            for prefix, values in metric_columns.items()
        },
        errors,
    )


def scan_log_evidence(paths: Iterable[Path]) -> dict[str, Any]:
    scanned = 0
    bytes_scanned = 0
    token_counts = Counter()
    errors: list[dict[str, str]] = []
    tokens = ("mnist", "missing", "infeasible", "error", "failed")
    for path in paths:
        if artifact_category(path) != "log":
            continue
        try:
            size = path.stat().st_size
            if size > 25_000_000:
                continue
            text = path.read_text(encoding="utf-8", errors="replace").lower()
            scanned += 1
            bytes_scanned += len(text.encode("utf-8", errors="ignore"))
            for token in tokens:
                token_counts[token] += text.count(token)
        except Exception as exc:
            errors.append(
                {"path": str(path), "error": f"{type(exc).__name__}: {exc}"}
            )
    return {
        "files_scanned": scanned,
        "bytes_scanned": bytes_scanned,
        "token_occurrences": dict(token_counts),
        "errors": errors,
    }


def natural_key(value: str) -> tuple[Any, ...]:
    return tuple(
        int(part) if part.isdigit() else part.lower()
        for part in re.split(r"(\d+)", str(value))
    )


def resolve_name(
    available: Sequence[str], aliases: Sequence[str], required: bool = False
) -> str | None:
    mapping = {str(name).strip().lower(): str(name) for name in available}
    for alias in aliases:
        if alias.lower() in mapping:
            return mapping[alias.lower()]
    if required:
        raise KeyError(
            f"None of the fields {list(aliases)!r} are present; available fields are "
            f"{list(available)!r}"
        )
    return None


def normalize_fraction(value: Any) -> float:
    result = float(value)
    if not math.isfinite(result) or result <= 0.0 or result > 1.0:
        raise ValueError(f"Invalid calibration fraction: {value!r}")
    return result


def fraction_token(value: Any) -> str:
    return format(normalize_fraction(value), ".12g")


def normalize_repetition(value: Any) -> str:
    text = str(value).strip()
    try:
        numeric = float(text)
        if math.isfinite(numeric) and numeric.is_integer():
            return str(int(numeric))
    except ValueError:
        pass
    if not text:
        raise ValueError("Repetition identifier is empty")
    return text


def parse_fraction_tag(text: str) -> float:
    if "." in text:
        return normalize_fraction(float(text))
    return normalize_fraction(int(text) / 100.0)


def normalize_action(value: Any) -> str | None:
    text = re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")
    if text in {"raw", "uncalibrated", "identity", "none"}:
        return "raw"
    if "temperature" in text or text in {"temp", "ts"}:
        return "temperature_scaled"
    if "dirichlet" in text or "diagonal" in text:
        return "diagonal_calibrated"
    return None


def parse_bool(value: Any) -> bool | None:
    if value is None or pd.isna(value):
        return None
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return bool(value)
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "y"}:
        return True
    if text in {"0", "false", "no", "n"}:
        return False
    return None


def canonical_identifier(value: Any) -> str:
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, bool):
        return f"b:{int(value)}"
    if isinstance(value, int):
        return f"i:{value}"
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Identifiers must be finite")
        return f"f:{format(value, '.17g')}"
    if isinstance(value, bytes):
        return "x:" + value.hex()
    return "s:" + str(value)


def hash_text_sequence(values: Sequence[str], sort_values: bool = True) -> str:
    sequence = sorted(values) if sort_values else list(values)
    digest = hashlib.sha256()
    digest.update(f"count={len(sequence)}\n".encode("utf-8"))
    for value in sequence:
        encoded = value.encode("utf-8")
        digest.update(len(encoded).to_bytes(8, "big"))
        digest.update(encoded)
    return digest.hexdigest()


def hash_identifiers(values: Sequence[Any], sort_values: bool = True) -> str:
    return hash_text_sequence(
        [canonical_identifier(value) for value in values], sort_values=sort_values
    )


def read_json_payload(path: Path) -> Any:
    if normalized_suffix(path) == ".json.gz":
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            return json.load(handle)
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def read_index_csv(path: Path) -> tuple[tuple[Any, ...], list[str]]:
    header = pd.read_csv(path, nrows=0)
    columns = [str(column) for column in header.columns]
    identifier_column = resolve_name(
        columns, ("index", "row_index", "row_id", "example_id", "id"), required=True
    )
    frame = pd.read_csv(path, usecols=[identifier_column])
    return tuple(frame[identifier_column].tolist()), columns


def family_for_dataset(dataset: str, metadata: Mapping[str, Any]) -> tuple[str, str]:
    if dataset in FROZEN_FAMILY_MAP:
        return FROZEN_FAMILY_MAP[dataset], "frozen_mapping"
    joined = " ".join(
        str(value)
        for value in (
            dataset,
            metadata.get("dataset_name"),
            metadata.get("name"),
            metadata.get("data_id"),
        )
        if value is not None
    ).lower()
    if "mfeat" in joined:
        return "mfeat", "mfeat_family_override"
    name = str(metadata.get("dataset_name") or dataset).lower()
    family = re.sub(r"[^a-z0-9]+", "-", name).strip("-")
    return family or "unknown", "manifest_dataset_identity"


def build_artifact_indexes(
    project_root: Path,
) -> tuple[
    dict[tuple[str, str, str, str, str], Path],
    dict[tuple[str, str, str, str, str], Path],
    dict[str, Any],
]:
    raw_root = project_root / "exp" / "task_02" / "artifacts" / "predictions"
    calibrated_root = (
        project_root
        / "exp"
        / "task_03"
        / "artifacts"
        / "calibrated_probabilities"
    )
    raw_index: dict[tuple[str, str, str, str, str], Path] = {}
    action_index: dict[tuple[str, str, str, str, str], Path] = {}
    raw_pattern = re.compile(
        r"^frac_([0-9]+(?:\.[0-9]+)?)_resample_([^_]+)_(test|calibration)\.npz$"
    )
    action_pattern = re.compile(
        r"^frac_([0-9]+(?:\.[0-9]+)?)_resample_([^_]+)_test_probs\.json(?:\.gz)?$"
    )
    raw_schema_files = 0
    action_schema_files = 0
    if raw_root.is_dir():
        for path in sorted(raw_root.rglob("*.npz")):
            relative = path.relative_to(raw_root)
            if len(relative.parts) != 3:
                continue
            dataset, model, name = relative.parts
            match = raw_pattern.match(name)
            if not match:
                continue
            fraction = fraction_token(parse_fraction_tag(match.group(1)))
            repetition = normalize_repetition(match.group(2))
            split = match.group(3)
            key = (dataset, model, fraction, repetition, split)
            if key in raw_index:
                raise AuditError(
                    f"Duplicate raw artifact key {key}: {raw_index[key]} and {path}"
                )
            raw_index[key] = path
            raw_schema_files += 1
    if calibrated_root.is_dir():
        for path in sorted(calibrated_root.rglob("*")):
            if not path.is_file() or normalized_suffix(path) not in {".json", ".json.gz"}:
                continue
            relative = path.relative_to(calibrated_root)
            if len(relative.parts) != 4:
                continue
            dataset, model, action_directory, name = relative.parts
            action = ACTION_DIRECTORY_MAP.get(action_directory)
            match = action_pattern.match(name)
            if action is None or not match:
                continue
            fraction = fraction_token(parse_fraction_tag(match.group(1)))
            repetition = normalize_repetition(match.group(2))
            key = (dataset, model, fraction, repetition, action)
            if key in action_index:
                raise AuditError(
                    f"Duplicate calibrated artifact key {key}: "
                    f"{action_index[key]} and {path}"
                )
            action_index[key] = path
            action_schema_files += 1
    if not raw_index:
        raise FileNotFoundError(f"No prediction NPZ artifacts found under {raw_root}")
    return raw_index, action_index, {
        "raw_prediction_artifacts_indexed": raw_schema_files,
        "calibrated_prediction_artifacts_indexed": action_schema_files,
        "raw_root": str(raw_root),
        "calibrated_root": str(calibrated_root),
    }


def load_datasets(
    project_root: Path,
) -> tuple[list[DatasetInfo], dict[str, Any]]:
    manifest_path = project_root / "exp" / "task_01" / "datasets" / "manifest.json"
    payload = read_json_payload(manifest_path)
    if not isinstance(payload, dict):
        raise AuditError("Dataset manifest must contain a JSON object")
    manifest_keys = sorted(str(key) for key in payload)
    datasets_key = resolve_name(manifest_keys, ("datasets", "data"), required=True)
    entries = payload[datasets_key]
    if not isinstance(entries, list):
        raise AuditError("Dataset manifest field 'datasets' must be a list")
    split_cases_root = (
        project_root / "exp" / "task_02" / "artifacts" / "split_cases"
    )
    datasets: list[DatasetInfo] = []
    dataset_record_key_sets: set[tuple[str, ...]] = set()
    split_case_key_sets: set[tuple[str, ...]] = set()
    split_json_key_sets: set[tuple[str, ...]] = set()
    for record in entries:
        if not isinstance(record, dict):
            raise AuditError("Every dataset manifest entry must be an object")
        record_keys = [str(key) for key in record]
        dataset_record_key_sets.add(tuple(sorted(record_keys)))
        slug_key = resolve_name(
            record_keys, ("dataset_slug", "dataset", "slug"), required=True
        )
        name_key = resolve_name(
            record_keys, ("dataset_name", "name"), required=False
        )
        rows_key = resolve_name(
            record_keys, ("n_rows", "n_samples", "row_count"), required=True
        )
        classes_key = resolve_name(
            record_keys, ("n_classes", "class_count"), required=True
        )
        dataset = str(record[slug_key])
        dataset_name = str(record.get(name_key, dataset)) if name_key else dataset
        n_rows = int(record[rows_key])
        n_classes = int(record[classes_key])
        family, _ = family_for_dataset(dataset, record)
        dataset_dir = manifest_path.parent / dataset
        split_path = dataset_dir / "splits.json"
        split_payload = read_json_payload(split_path)
        if not isinstance(split_payload, dict):
            raise AuditError(f"Split manifest is not an object: {split_path}")
        split_keys = [str(key) for key in split_payload]
        split_json_key_sets.add(tuple(sorted(split_keys)))
        train_key = resolve_name(split_keys, ("train", "training"), required=True)
        calibration_key = resolve_name(
            split_keys, ("calibration", "calib", "validation"), required=True
        )
        test_key = resolve_name(split_keys, ("test", "testing"), required=True)
        static_train = tuple(split_payload[train_key])
        static_calibration = tuple(split_payload[calibration_key])
        static_test = tuple(split_payload[test_key])
        csv_statuses: list[str] = []
        for split_name, expected_values in (
            ("train", static_train),
            ("calibration", static_calibration),
            ("test", static_test),
        ):
            csv_path = dataset_dir / f"{split_name}_indices.csv"
            try:
                observed_values, _ = read_index_csv(csv_path)
                matches = {
                    canonical_identifier(value) for value in observed_values
                } == {canonical_identifier(value) for value in expected_values}
                csv_statuses.append(
                    f"{split_name}:{'match' if matches else 'mismatch'}"
                )
            except Exception as exc:
                csv_statuses.append(
                    f"{split_name}:error:{type(exc).__name__}"
                )
        split_cases_path = split_cases_root / dataset / "split_cases.json"
        split_cases_payload = read_json_payload(split_cases_path)
        if not isinstance(split_cases_payload, list):
            raise AuditError(f"Split-case manifest is not a list: {split_cases_path}")
        planned_splits: list[tuple[float, str]] = []
        seen_splits: set[tuple[str, str]] = set()
        for split_case in split_cases_payload:
            if not isinstance(split_case, dict):
                raise AuditError(
                    f"Non-object split-case record found in {split_cases_path}"
                )
            case_keys = [str(key) for key in split_case]
            split_case_key_sets.add(tuple(sorted(case_keys)))
            fraction_key = resolve_name(
                case_keys, ("fraction", "calibration_fraction", "frac"), required=True
            )
            repetition_key = resolve_name(
                case_keys, ("resample", "repetition", "repeat"), required=True
            )
            fraction = normalize_fraction(split_case[fraction_key])
            repetition = normalize_repetition(split_case[repetition_key])
            unique_key = (fraction_token(fraction), repetition)
            if unique_key in seen_splits:
                raise AuditError(
                    f"Duplicate planned split key {unique_key} for {dataset}"
                )
            seen_splits.add(unique_key)
            planned_splits.append((fraction, repetition))
        planned_splits.sort(key=lambda value: (value[0], natural_key(value[1])))
        datasets.append(
            DatasetInfo(
                dataset=dataset,
                family=family,
                dataset_name=dataset_name,
                n_rows=n_rows,
                n_classes=n_classes,
                static_train_ids=static_train,
                static_calibration_ids=static_calibration,
                static_test_ids=static_test,
                split_csv_status=";".join(csv_statuses),
                planned_splits=planned_splits,
                manifest_record=dict(record),
            )
        )
    if not datasets:
        raise AuditError("No datasets were found in the manifest")
    return datasets, {
        "manifest_path": str(manifest_path),
        "manifest_top_level_keys": manifest_keys,
        "dataset_record_key_sets": [list(keys) for keys in sorted(dataset_record_key_sets)],
        "split_json_key_sets": [list(keys) for keys in sorted(split_json_key_sets)],
        "split_case_key_sets": [list(keys) for keys in sorted(split_case_key_sets)],
    }


def discover_models(
    raw_index: Mapping[tuple[str, str, str, str, str], Path],
    action_index: Mapping[tuple[str, str, str, str, str], Path],
    csv_schemas: Mapping[Path, list[str]],
    project_root: Path,
) -> tuple[list[str], dict[str, Any]]:
    models = {key[1] for key in raw_index}
    models.update(key[1] for key in action_index)
    sources = ["prediction_directory_names"]
    sweep_path = project_root / "exp" / "task_03" / "calibration_sweep_results.csv"
    columns = csv_schemas.get(sweep_path)
    if columns:
        model_column = resolve_name(
            columns, ("model", "base_model", "model_name"), required=False
        )
        if model_column:
            frame = pd.read_csv(sweep_path, usecols=[model_column])
            models.update(str(value) for value in frame[model_column].dropna().unique())
            sources.append(relative_to_project(sweep_path, project_root))
    result = sorted(models, key=natural_key)
    if not result:
        raise AuditError("Could not derive any model identifiers from local artifacts")
    return result, {"models": result, "sources": sources}


def select_csv_by_schema(
    csv_schemas: Mapping[Path, list[str]],
    filename: str,
    required_alias_groups: Sequence[Sequence[str]],
) -> tuple[Path | None, dict[str, str]]:
    candidates: list[tuple[int, int, str, Path, dict[str, str]]] = []
    for path, columns in csv_schemas.items():
        if path.name.lower() != filename.lower():
            continue
        mapping: dict[str, str] = {}
        score = 0
        for aliases in required_alias_groups:
            resolved = resolve_name(columns, aliases, required=False)
            if resolved is not None:
                mapping[aliases[0]] = resolved
                score += 1
        candidates.append((-score, len(path.parts), path.as_posix(), path, mapping))
    if not candidates:
        return None, {}
    candidates.sort()
    selected = candidates[0]
    if -selected[0] < len(required_alias_groups):
        return None, {}
    return selected[3], selected[4]


def load_crossfit_source(
    csv_schemas: Mapping[Path, list[str]], project_root: Path
) -> tuple[dict[tuple[str, str, str, str, str, str], dict[str, Any]], dict[str, Any]]:
    alias_groups = [
        ("dataset", "dataset_slug"),
        ("base_model", "model", "model_name"),
        ("calibration_fraction", "fraction", "frac"),
        ("calibration_resample", "resample", "repetition"),
        ("action", "calibrator"),
        ("repeat", "crossfit_repeat"),
        ("crossfit_feasible", "feasible"),
        ("infeasibility_reason", "failure_reason", "reason"),
    ]
    path, mapping = select_csv_by_schema(
        csv_schemas, "crossfit_diagnostics.csv", alias_groups
    )
    if path is None:
        return {}, {
            "path": None,
            "status": "not_found_or_schema_incompatible",
            "repeat_values": [0],
            "row_count": 0,
            "reported_infeasible_rows": 0,
        }
    use_columns = sorted(set(mapping.values()))
    frame = pd.read_csv(path, usecols=use_columns)
    lookup: dict[tuple[str, str, str, str, str, str], dict[str, Any]] = {}
    repeats: set[str] = set()
    ignored_actions = Counter()
    for _, row in frame.iterrows():
        action = normalize_action(row[mapping["action"]])
        if action not in CALIBRATED_ACTIONS:
            ignored_actions[str(row[mapping["action"]])] += 1
            continue
        key = (
            str(row[mapping["dataset"]]),
            str(row[mapping["base_model"]]),
            fraction_token(row[mapping["calibration_fraction"]]),
            normalize_repetition(row[mapping["calibration_resample"]]),
            action,
            normalize_repetition(row[mapping["repeat"]]),
        )
        if key in lookup:
            raise AuditError(f"Duplicate cross-fit diagnostic key: {key}")
        repeats.add(key[-1])
        lookup[key] = {
            "crossfit_feasible": parse_bool(row[mapping["crossfit_feasible"]]),
            "infeasibility_reason": (
                ""
                if pd.isna(row[mapping["infeasibility_reason"]])
                else str(row[mapping["infeasibility_reason"]])
            ),
        }
    repeat_values = sorted(repeats, key=natural_key) or ["0"]
    reported_false = sum(
        record["crossfit_feasible"] is False for record in lookup.values()
    )
    return lookup, {
        "path": relative_to_project(path, project_root),
        "status": "loaded",
        "columns_used": mapping,
        "row_count": len(lookup),
        "repeat_values": repeat_values,
        "reported_infeasible_rows": reported_false,
        "ignored_actions": dict(ignored_actions),
    }


def load_reported_missing(
    csv_schemas: Mapping[Path, list[str]], project_root: Path
) -> tuple[set[tuple[str, str, str, str]], dict[str, Any]]:
    alias_groups = [
        ("dataset", "dataset_slug"),
        ("base_model", "model", "model_name"),
        ("calibration_fraction", "fraction", "frac"),
        ("calibration_resample", "resample", "repetition"),
    ]
    path, mapping = select_csv_by_schema(
        csv_schemas, "missing_cases_enumerated.csv", alias_groups
    )
    if path is None:
        return set(), {"path": None, "status": "not_found_or_schema_incompatible"}
    frame = pd.read_csv(path, usecols=sorted(set(mapping.values())))
    result: set[tuple[str, str, str, str]] = set()
    for _, row in frame.iterrows():
        key = (
            str(row[mapping["dataset"]]),
            str(row[mapping["base_model"]]),
            fraction_token(row[mapping["calibration_fraction"]]),
            normalize_repetition(row[mapping["calibration_resample"]]),
        )
        if key in result:
            raise AuditError(f"Duplicate reported-missing key: {key}")
        result.add(key)
    return result, {
        "path": relative_to_project(path, project_root),
        "status": "loaded",
        "row_count": len(result),
        "columns_used": mapping,
    }


def load_reported_common_grid(
    csv_schemas: Mapping[Path, list[str]], project_root: Path
) -> tuple[set[tuple[str, str, str, str]], dict[str, Any]]:
    alias_groups = [
        ("dataset", "dataset_slug"),
        ("base_model", "model", "model_name"),
        ("calibration_fraction", "fraction", "frac"),
        ("calibration_resample", "resample", "repetition"),
    ]
    path, mapping = select_csv_by_schema(
        csv_schemas, "common_grid.csv", alias_groups
    )
    if path is None:
        return set(), {"path": None, "status": "not_found_or_schema_incompatible"}
    frame = pd.read_csv(path, usecols=sorted(set(mapping.values())))
    keys = {
        (
            str(row[mapping["dataset"]]),
            str(row[mapping["base_model"]]),
            fraction_token(row[mapping["calibration_fraction"]]),
            normalize_repetition(row[mapping["calibration_resample"]]),
        )
        for _, row in frame.iterrows()
    }
    return keys, {
        "path": relative_to_project(path, project_root),
        "status": "loaded",
        "source_rows": len(frame),
        "unique_base_cells": len(keys),
        "columns_used": mapping,
    }


def build_planned_cells(
    datasets: Sequence[DatasetInfo],
    models: Sequence[str],
    raw_index: Mapping[tuple[str, str, str, str, str], Path],
    action_index: Mapping[tuple[str, str, str, str, str], Path],
) -> list[BaseCell]:
    cells: list[BaseCell] = []
    seen: set[tuple[str, str, str, str]] = set()
    for dataset in datasets:
        for fraction, repetition in dataset.planned_splits:
            fraction_key = fraction_token(fraction)
            for model in models:
                base_key = (dataset.dataset, model, fraction_key, repetition)
                if base_key in seen:
                    raise AuditError(f"Duplicate planned base-cell key: {base_key}")
                seen.add(base_key)
                raw_test = raw_index.get((*base_key, "test"))
                calibration = raw_index.get((*base_key, "calibration"))
                action_paths = {
                    action: action_index.get((*base_key, action))
                    for action in CALIBRATED_ACTIONS
                }
                presence = {
                    "raw": raw_test is not None and raw_test.is_file(),
                    "calibration": (
                        calibration is not None and calibration.is_file()
                    ),
                    **{
                        action: path is not None and path.is_file()
                        for action, path in action_paths.items()
                    },
                }
                cells.append(
                    BaseCell(
                        dataset=dataset.dataset,
                        dataset_family=dataset.family,
                        model=model,
                        repetition=repetition,
                        calibration_fraction=fraction,
                        n_rows=dataset.n_rows,
                        manifest_n_classes=dataset.n_classes,
                        raw_test_path=raw_test,
                        calibration_path=calibration,
                        action_paths=action_paths,
                        artifact_presence=presence,
                    )
                )
    cells.sort(
        key=lambda cell: (
            natural_key(cell.dataset),
            natural_key(cell.model),
            cell.calibration_fraction,
            natural_key(cell.repetition),
        )
    )
    return cells


def safe_npz_array(archive: Any, key: str) -> np.ndarray:
    try:
        array = archive[key]
    except ValueError as exc:
        if "Object arrays cannot be loaded" in str(exc):
            raise AuditError(f"Unsafe object array blocked for key {key!r}") from exc
        raise
    if getattr(array.dtype, "hasobject", False):
        raise AuditError(f"Unsafe object array blocked for key {key!r}")
    return np.asarray(array)


def load_npz_prediction(
    path: Path,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, tuple[str, ...]]:
    with np.load(path, allow_pickle=False) as archive:
        keys = tuple(str(key) for key in archive.files)
        probability_key = resolve_name(
            keys,
            ("probabilities", "probs", "y_proba", "y_prob", "predictions"),
            required=True,
        )
        label_key = resolve_name(
            keys, ("y_true", "labels", "targets", "target", "y"), required=True
        )
        identifier_key = resolve_name(
            keys,
            ("row_indices", "row_ids", "example_ids", "sample_ids", "indices", "ids"),
            required=True,
        )
        probabilities = safe_npz_array(archive, probability_key).copy()
        labels = safe_npz_array(archive, label_key).copy()
        identifiers = safe_npz_array(archive, identifier_key).copy()
    return probabilities, labels, identifiers, keys


def coerce_labels(labels: np.ndarray, n_classes: int) -> np.ndarray:
    array = np.asarray(labels).reshape(-1)
    if array.dtype.kind in {"i", "u"}:
        result = array.astype(np.int64, copy=False)
    elif array.dtype.kind == "f":
        if not np.all(np.isfinite(array)) or not np.all(array == np.floor(array)):
            raise AuditError("Floating labels must be finite integer-valued indices")
        result = array.astype(np.int64)
    else:
        raise AuditError(
            "Non-numeric labels cannot be paired to probability columns without a "
            "recorded class-to-column mapping"
        )
    if len(result) and (int(result.min()) < 0 or int(result.max()) >= n_classes):
        raise AuditError(f"Labels are outside the probability-column range 0..{n_classes - 1}")
    return result


def validate_identifiers(identifiers: np.ndarray, expected_rows: int) -> tuple[np.ndarray, list[str]]:
    values = np.asarray(identifiers).reshape(-1)
    if len(values) != expected_rows:
        raise AuditError(
            f"Identifier/probability row mismatch: {len(values)} versus {expected_rows}"
        )
    canonical = [canonical_identifier(value) for value in values]
    duplicate_count = len(canonical) - len(set(canonical))
    if duplicate_count:
        raise AuditError(f"Example identifiers contain {duplicate_count} duplicates")
    return values, canonical


def summarize_probabilities(
    probabilities: Any,
) -> tuple[PredictionSummary, int]:
    original = np.asarray(probabilities)
    if original.ndim != 2 or original.shape[0] == 0 or original.shape[1] < 2:
        raise AuditError(f"Invalid probability shape: {original.shape}")
    if original.dtype.kind not in {"f", "i", "u"}:
        raise AuditError(f"Probability array is not numeric: {original.dtype}")
    matrix = original.astype(np.float64, copy=False)
    finite = np.all(np.isfinite(matrix), axis=1)
    in_domain = np.all((matrix >= -1e-12) & (matrix <= 1.0 + 1e-8), axis=1)
    nonnegative = np.maximum(matrix, 0.0)
    row_sums = np.sum(nonnegative, axis=1)
    row_available = finite & in_domain & (row_sums > 0.0)
    predicted = np.full(matrix.shape[0], -1, dtype=np.int32)
    confidence = np.full(matrix.shape[0], np.nan, dtype=np.float64)
    if np.any(row_available):
        normalized = nonnegative[row_available] / row_sums[row_available, None]
        local_predictions = np.argmax(normalized, axis=1)
        predicted[row_available] = local_predictions.astype(np.int32, copy=False)
        confidence[row_available] = normalized[
            np.arange(len(local_predictions)), local_predictions
        ]
    summary = PredictionSummary(
        predicted_class=predicted,
        confidence=confidence,
        row_available=row_available.astype(bool, copy=False),
        artifact_path=None,
        pairing_status="unassigned",
        schema_valid=bool(np.all(row_available)),
    )
    return summary, int(matrix.shape[1])


def metadata_value(meta: Mapping[str, Any], aliases: Sequence[str]) -> Any:
    key = resolve_name([str(name) for name in meta], aliases, required=False)
    return meta.get(key) if key is not None else None


def load_calibrated_prediction(
    path: Path,
    cell: BaseCell,
    action: str,
    expected_shape: tuple[int, int],
    project_root: Path,
) -> tuple[PredictionSummary, tuple[str, ...], tuple[str, ...]]:
    payload = read_json_payload(path)
    if not isinstance(payload, dict):
        raise AuditError(f"Calibrated prediction JSON is not an object: {path}")
    keys = tuple(sorted(str(key) for key in payload))
    probability_key = resolve_name(
        keys,
        ("probabilities", "probs", "y_proba", "y_prob", "predictions"),
        required=False,
    )
    if probability_key is None:
        candidates = [key for key in keys if "prob" in key.lower()]
        if len(candidates) == 1:
            probability_key = candidates[0]
        else:
            raise AuditError(
                f"Could not resolve calibrated probability field in {path}; keys={keys}"
            )
    meta_key = resolve_name(keys, ("meta", "metadata", "configuration"), required=False)
    meta = payload.get(meta_key, {}) if meta_key else {}
    if not isinstance(meta, dict):
        meta = {}
    meta_keys = tuple(sorted(str(key) for key in meta))
    summary, n_classes = summarize_probabilities(payload[probability_key])
    if (len(summary.predicted_class), n_classes) != expected_shape:
        raise AuditError(
            f"Calibrated/raw shape mismatch for {path}: "
            f"{(len(summary.predicted_class), n_classes)} versus {expected_shape}"
        )
    checks: list[tuple[str, bool]] = []
    dataset_value = metadata_value(meta, ("dataset_slug", "dataset"))
    if dataset_value is not None:
        checks.append(("dataset", str(dataset_value) == cell.dataset))
    model_value = metadata_value(meta, ("model", "model_name", "base_model"))
    if model_value is not None:
        checks.append(("model", str(model_value) == cell.model))
    fraction_value = metadata_value(
        meta, ("fraction", "calibration_fraction", "frac")
    )
    if fraction_value is not None:
        checks.append(
            (
                "fraction",
                fraction_token(fraction_value)
                == fraction_token(cell.calibration_fraction),
            )
        )
    repetition_value = metadata_value(
        meta, ("resample", "repetition", "repeat")
    )
    if repetition_value is not None:
        checks.append(
            (
                "repetition",
                normalize_repetition(repetition_value) == cell.repetition,
            )
        )
    action_value = metadata_value(
        meta, ("calibrator", "action", "calibration_method", "method")
    )
    if action_value is not None:
        checks.append(("action", normalize_action(action_value) == action))
    source_value = metadata_value(
        meta, ("source_test_artifact", "test_path", "source_artifact")
    )
    source_verified = False
    if source_value is not None and cell.raw_test_path is not None:
        expected_source = cell.raw_test_path.relative_to(project_root / "exp").as_posix()
        observed_source = str(source_value).replace("\\", "/").removeprefix("exp/")
        source_verified = observed_source == expected_source
        checks.append(("source_test_artifact", source_verified))
    failed_checks = [name for name, passed in checks if not passed]
    if failed_checks:
        raise AuditError(
            f"Calibrated action metadata mismatch ({','.join(failed_checks)}): {path}"
        )
    if not source_verified:
        summary.pairing_status = "unverifiable_missing_source_test_reference"
        summary.schema_valid = False
        summary.row_available[:] = False
        summary.error = "calibrated example order is not tied to a recorded raw test artifact"
    else:
        summary.pairing_status = "verified_source_reference_and_row_count"
    summary.artifact_path = path
    return summary, keys, meta_keys


def empty_prediction(
    n_rows: int, path: Path | None, error: str
) -> PredictionSummary:
    return PredictionSummary(
        predicted_class=np.full(n_rows, -1, dtype=np.int32),
        confidence=np.full(n_rows, np.nan, dtype=np.float64),
        row_available=np.zeros(n_rows, dtype=bool),
        artifact_path=path,
        pairing_status="unavailable",
        schema_valid=False,
        error=error,
    )


def infer_proper_train_ids(
    dataset: DatasetInfo,
    calibration_ids: Sequence[Any],
    test_ids: Sequence[Any],
) -> tuple[list[str], list[str], str, bool]:
    static_outer = {
        canonical_identifier(value)
        for value in (*dataset.static_train_ids, *dataset.static_calibration_ids)
    }
    static_test = {canonical_identifier(value) for value in dataset.static_test_ids}
    calibration = {canonical_identifier(value) for value in calibration_ids}
    test = {canonical_identifier(value) for value in test_ids}
    if calibration & test:
        return [], sorted(static_outer), "invalid_calibration_test_overlap", False
    if not calibration.issubset(static_outer):
        return [], sorted(static_outer), "invalid_calibration_outside_outer_train", False
    test_matches = test == static_test
    proper_train = static_outer - calibration
    if proper_train & calibration or proper_train & test:
        return [], sorted(static_outer), "invalid_split_overlap", test_matches
    if proper_train | calibration != static_outer:
        return [], sorted(static_outer), "invalid_outer_train_union", test_matches
    if len(static_outer | static_test) != dataset.n_rows:
        return (
            sorted(proper_train),
            sorted(static_outer),
            "unverifiable_manifest_universe_size",
            test_matches,
        )
    if not test_matches:
        return (
            sorted(proper_train),
            sorted(static_outer),
            "invalid_test_ids_do_not_match_recorded_split",
            False,
        )
    return sorted(proper_train), sorted(static_outer), "verified", True


def validate_cells(
    cells: Sequence[BaseCell],
    datasets: Mapping[str, DatasetInfo],
    project_root: Path,
) -> tuple[dict[str, set[str]], dict[str, Any], list[dict[str, str]]]:
    partition_sets: dict[str, set[str]] = {}
    raw_key_sets: set[tuple[str, ...]] = set()
    calibrated_key_sets: set[tuple[str, ...]] = set()
    calibrated_meta_key_sets: set[tuple[str, ...]] = set()
    errors: list[dict[str, str]] = []
    label_maps: dict[str, dict[str, int]] = {}
    for index, cell in enumerate(cells, start=1):
        if cell.raw_test_path is None or cell.calibration_path is None:
            cell.status = "missing"
            missing_parts = [
                name
                for name, present in cell.artifact_presence.items()
                if not present
            ]
            cell.errors.append(
                "missing_artifacts:" + ",".join(sorted(missing_parts))
            )
            if index == 1 or index % 50 == 0 or index == len(cells):
                safe_print(f"[audit] validated {index}/{len(cells)} planned cells")
            continue
        dataset = datasets[cell.dataset]
        try:
            raw_probabilities, test_labels, test_ids, raw_keys = load_npz_prediction(
                cell.raw_test_path
            )
            raw_key_sets.add(tuple(sorted(raw_keys)))
            raw_summary, n_classes = summarize_probabilities(raw_probabilities)
            raw_summary.artifact_path = cell.raw_test_path
            raw_summary.pairing_status = "self_identified_npz_rows"
            raw_labels = coerce_labels(test_labels, n_classes)
            identifiers, canonical_ids = validate_identifiers(
                test_ids, len(raw_summary.predicted_class)
            )
            if len(raw_labels) != len(identifiers):
                raise AuditError(
                    f"Test label/identifier mismatch: {len(raw_labels)} versus "
                    f"{len(identifiers)}"
                )
            cal_probabilities, cal_labels, cal_ids, cal_keys = load_npz_prediction(
                cell.calibration_path
            )
            raw_key_sets.add(tuple(sorted(cal_keys)))
            cal_summary, cal_n_classes = summarize_probabilities(cal_probabilities)
            calibration_labels = coerce_labels(cal_labels, cal_n_classes)
            calibration_identifiers, _ = validate_identifiers(
                cal_ids, len(cal_summary.predicted_class)
            )
            if n_classes != cal_n_classes:
                raise AuditError(
                    f"Test/calibration class-count mismatch: {n_classes} versus "
                    f"{cal_n_classes}"
                )
            if n_classes != cell.manifest_n_classes:
                raise AuditError(
                    f"Artifact/manifest class-count mismatch: {n_classes} versus "
                    f"{cell.manifest_n_classes}"
                )
            if not cal_summary.schema_valid:
                raise AuditError("Calibration probability artifact has invalid rows")
            proper_train, outer_train, split_status, test_matches = (
                infer_proper_train_ids(dataset, calibration_identifiers, identifiers)
            )
            counts = np.bincount(calibration_labels, minlength=n_classes)
            observed_counts = counts[counts > 0]
            cell.n_classes = n_classes
            cell.n_calibration_examples = len(calibration_labels)
            cell.n_observed_classes = int(len(observed_counts))
            cell.minimum_observed_class_count = (
                int(observed_counts.min()) if len(observed_counts) else 0
            )
            cell.class_counts_json = json.dumps(
                {str(class_index): int(count) for class_index, count in enumerate(counts)},
                sort_keys=True,
                separators=(",", ":"),
            )
            if len(calibration_labels) < 2:
                cell.class_failure_reason = "fewer_than_two_calibration_examples"
            elif len(observed_counts) < 2:
                cell.class_failure_reason = "fewer_than_two_observed_classes"
            elif cell.minimum_observed_class_count < 2:
                cell.class_failure_reason = (
                    "smallest_observed_class_has_fewer_than_two_examples"
                )
            else:
                cell.class_failure_reason = "none"
                cell.class_crossfit_feasible = True
            cell.crossfit_n_splits = (
                min(5, cell.minimum_observed_class_count)
                if cell.class_crossfit_feasible
                else 0
            )
            cell.test_ids = identifiers
            cell.test_labels = raw_labels
            cell.test_canonical_ids = canonical_ids
            cell.train_id_sha256 = hash_text_sequence(proper_train)
            cell.calibration_id_sha256 = hash_identifiers(calibration_identifiers)
            cell.test_id_sha256 = hash_text_sequence(canonical_ids)
            cell.test_order_sha256 = hash_text_sequence(
                canonical_ids, sort_values=False
            )
            cell.outer_train_pool_id_sha256 = hash_text_sequence(outer_train)
            cell.split_triplet_sha256 = hash_text_sequence(
                [
                    "train=" + cell.train_id_sha256,
                    "calibration=" + cell.calibration_id_sha256,
                    "test=" + cell.test_id_sha256,
                ],
                sort_values=False,
            )
            cell.split_id_verification_status = split_status
            cell.test_ids_match_recorded_outer_split = test_matches
            partition_key = f"{cell.dataset}|{cell.test_id_sha256}"
            partition_sets.setdefault(partition_key, set(canonical_ids))
            if partition_sets[partition_key] != set(canonical_ids):
                raise AuditError(
                    f"Hash collision or inconsistent test IDs for {partition_key}"
                )
            current_label_map = {
                identifier: int(label)
                for identifier, label in zip(canonical_ids, raw_labels, strict=True)
            }
            if cell.dataset in label_maps and label_maps[cell.dataset] != current_label_map:
                raise AuditError(
                    f"Test labels disagree across cached runs for {cell.dataset}"
                )
            label_maps.setdefault(cell.dataset, current_label_map)
            cell.predictions["raw"] = raw_summary
            expected_shape = (len(raw_labels), n_classes)
            for action in CALIBRATED_ACTIONS:
                action_path = cell.action_paths.get(action)
                if action_path is None:
                    cell.predictions[action] = empty_prediction(
                        len(raw_labels), None, "prediction artifact is missing"
                    )
                    continue
                try:
                    summary, json_keys, meta_keys = load_calibrated_prediction(
                        action_path,
                        cell,
                        action,
                        expected_shape,
                        project_root,
                    )
                    calibrated_key_sets.add(json_keys)
                    calibrated_meta_key_sets.add(meta_keys)
                    cell.predictions[action] = summary
                except Exception as exc:
                    message = f"{type(exc).__name__}: {exc}"
                    cell.predictions[action] = empty_prediction(
                        len(raw_labels), action_path, message
                    )
                    cell.errors.append(f"{action}:{message}")
                    errors.append(
                        {
                            "cell_key": repr(cell.base_key),
                            "action": action,
                            "error": message,
                        }
                    )
            all_action_valid = all(
                action in cell.predictions
                and cell.predictions[action].schema_valid
                and bool(np.all(cell.predictions[action].row_available))
                for action in ACTIONS
            )
            all_present = all(cell.artifact_presence.values())
            split_verified = cell.split_id_verification_status == "verified"
            cell.status = (
                "complete"
                if all_action_valid and all_present and split_verified
                else "partial_or_invalid"
            )
            if not raw_summary.schema_valid:
                cell.errors.append("raw_prediction_contains_invalid_rows")
            if not split_verified:
                cell.errors.append(cell.split_id_verification_status)
        except Exception as exc:
            cell.status = "invalid"
            message = f"{type(exc).__name__}: {exc}"
            cell.errors.append(message)
            errors.append(
                {"cell_key": repr(cell.base_key), "action": "base", "error": message}
            )
        if index == 1 or index % 50 == 0 or index == len(cells):
            safe_print(f"[audit] validated {index}/{len(cells)} planned cells")
    return partition_sets, {
        "npz_key_sets": [list(keys) for keys in sorted(raw_key_sets)],
        "calibrated_json_key_sets": [
            list(keys) for keys in sorted(calibrated_key_sets)
        ],
        "calibrated_meta_key_sets": [
            list(keys) for keys in sorted(calibrated_meta_key_sets)
        ],
    }, errors


def classify_outer_partitions(
    cells: Sequence[BaseCell], partition_sets: Mapping[str, set[str]]
) -> dict[str, Any]:
    counts_by_dataset_hash: Counter[tuple[str, str]] = Counter()
    hashes_by_dataset: dict[str, set[str]] = defaultdict(set)
    for cell in cells:
        if (
            cell.status in {"complete", "partial_or_invalid"}
            and cell.test_id_sha256
            and cell.split_id_verification_status == "verified"
        ):
            counts_by_dataset_hash[(cell.dataset, cell.test_id_sha256)] += 1
            hashes_by_dataset[cell.dataset].add(cell.test_id_sha256)
    classification_map: dict[tuple[str, str], str] = {}
    overlap_map: dict[tuple[str, str], float] = {}
    for dataset, hashes in hashes_by_dataset.items():
        ordered_hashes = sorted(hashes)
        for current_hash in ordered_hashes:
            current_set = partition_sets[f"{dataset}|{current_hash}"]
            repeated = counts_by_dataset_hash[(dataset, current_hash)] > 1
            max_overlap = 0.0
            for other_hash in ordered_hashes:
                if other_hash == current_hash:
                    continue
                other_set = partition_sets[f"{dataset}|{other_hash}"]
                denominator = min(len(current_set), len(other_set))
                overlap = (
                    len(current_set & other_set) / denominator if denominator else 0.0
                )
                max_overlap = max(max_overlap, overlap)
            if repeated:
                classification = "shared_test"
            elif max_overlap > 0.0:
                classification = "overlapping"
            else:
                classification = "verified_independent"
            classification_map[(dataset, current_hash)] = classification
            overlap_map[(dataset, current_hash)] = max_overlap
    outer_ids: dict[tuple[str, str], str] = {}
    for dataset, hashes in hashes_by_dataset.items():
        for index, test_hash in enumerate(sorted(hashes)):
            outer_hash = hash_text_sequence(
                [
                    "outer_train="
                    + next(
                        cell.outer_train_pool_id_sha256
                        for cell in cells
                        if cell.dataset == dataset
                        and cell.test_id_sha256 == test_hash
                        and cell.outer_train_pool_id_sha256
                    ),
                    "test=" + test_hash,
                ],
                sort_values=False,
            )
            outer_ids[(dataset, test_hash)] = f"outer_{index:03d}_{outer_hash[:12]}"
    for cell in cells:
        key = (cell.dataset, cell.test_id_sha256)
        if key in outer_ids and cell.split_id_verification_status == "verified":
            cell.verified_outer_partition = outer_ids[key]
            cell.outer_partition_classification = classification_map[key]
        else:
            cell.verified_outer_partition = "unverifiable"
            cell.outer_partition_classification = "unverifiable_from_recorded_ids"
    alleged = [
        cell
        for cell in cells
        if cell.status in {"complete", "partial_or_invalid"}
    ]
    classification_counts = Counter(
        cell.outer_partition_classification for cell in alleged
    )
    repeated_groups: dict[tuple[str, str, str], list[BaseCell]] = defaultdict(list)
    for cell in alleged:
        repeated_groups[
            (
                cell.dataset,
                cell.model,
                fraction_token(cell.calibration_fraction),
            )
        ].append(cell)
    multi_repetition_groups = [
        group for group in repeated_groups.values() if len(group) > 1
    ]
    shared_repetition_groups = sum(
        len({cell.test_id_sha256 for cell in group}) == 1
        for group in multi_repetition_groups
    )
    return {
        "classification_counts": dict(classification_counts),
        "unique_outer_partitions_by_dataset": {
            dataset: len(hashes)
            for dataset, hashes in sorted(hashes_by_dataset.items())
        },
        "multi_repetition_group_count": len(multi_repetition_groups),
        "shared_test_multi_repetition_group_count": shared_repetition_groups,
        "verified_independent_cached_cell_count": classification_counts.get(
            "verified_independent", 0
        ),
        "overlap_by_partition": {
            f"{dataset}|{test_hash}": overlap
            for (dataset, test_hash), overlap in sorted(overlap_map.items())
        },
    }


def source_action_state(
    cell: BaseCell,
    action: str,
    crossfit_source: Mapping[tuple[str, str, str, str, str, str], dict[str, Any]],
    repeats: Sequence[str],
) -> tuple[bool | None, str]:
    records = [
        crossfit_source.get((*cell.base_key, action, repeat)) for repeat in repeats
    ]
    present = [record for record in records if record is not None]
    if not present:
        return None, ""
    feasible_values = [record["crossfit_feasible"] for record in present]
    if any(value is False for value in feasible_values):
        reasons = sorted(
            {
                str(record.get("infeasibility_reason") or "")
                for record in present
                if record.get("crossfit_feasible") is False
            }
            - {""}
        )
        return False, ";".join(reasons)
    if all(value is True for value in feasible_values):
        return True, ""
    return None, ""


def crossfit_state(
    cell: BaseCell,
    action: str,
    crossfit_source: Mapping[tuple[str, str, str, str, str, str], dict[str, Any]],
    repeats: Sequence[str],
) -> tuple[bool, str, str]:
    if action == "raw":
        return True, "not_required_raw_identity", "none"
    if cell.n_calibration_examples == 0:
        return False, "not_evaluable", "cached_base_cell_missing_or_invalid"
    if not cell.class_crossfit_feasible:
        return False, "infeasible_class_support", cell.class_failure_reason
    source_feasible, source_reason = source_action_state(
        cell, action, crossfit_source, repeats
    )
    if source_feasible is False:
        return (
            False,
            "infeasible_source_diagnostic",
            source_reason or "recorded_crossfit_diagnostic_failed",
        )
    if source_feasible is None:
        return True, "feasible_derived_no_source_diagnostic", "none"
    return True, "feasible", "none"


def choose_fallback_rule(
    requested_action: str,
    requested_available: bool,
    raw_available: bool,
    fit_feasible: bool,
    fit_status: str,
) -> tuple[str, str, str]:
    if requested_action == "raw" and requested_available:
        return "RAW_IDENTITY", "none", "raw"
    if not requested_available:
        if raw_available:
            return "ACTION_UNAVAILABLE_USE_RAW", "raw", "raw"
        return "NO_EVALUABLE_ACTION", "none", "none"
    if not fit_feasible:
        if not raw_available:
            return "NO_EVALUABLE_ACTION", "none", "none"
        if fit_status == "infeasible_class_support":
            return "SMALL_CLASS_USE_RAW", "raw", "raw"
        return "SOURCE_DIAGNOSTIC_FAILURE_USE_RAW", "raw", "raw"
    return "CROSSFIT_FEASIBLE_USE_REQUESTED", "none", requested_action


def validate_emitted_rule(
    rule_id: str,
    fallback_action: str,
    effective_action: str,
    rule_counter: Counter[tuple[str, str, str]],
) -> None:
    if rule_id not in FALLBACK_RULES:
        raise AuditError(f"Undocumented fallback rule emitted: {rule_id}")
    rule = FALLBACK_RULES[rule_id]
    if fallback_action != rule["fallback_action"]:
        raise AuditError(
            f"Fallback action {fallback_action!r} violates documented rule {rule_id}"
        )
    if effective_action not in rule["allowed_effective_actions"]:
        raise AuditError(
            f"Effective action {effective_action!r} violates documented rule {rule_id}"
        )
    rule_counter[(rule_id, fallback_action, effective_action)] += 1


def determine_common_grid(
    cells: Sequence[BaseCell],
    datasets: Sequence[DatasetInfo],
    models: Sequence[str],
) -> tuple[set[str], set[tuple[str, str, str, str]], dict[str, int]]:
    expected_by_dataset = {
        dataset.dataset: len(dataset.planned_splits) * len(models)
        for dataset in datasets
    }
    complete_counts = Counter(
        cell.dataset for cell in cells if cell.status == "complete"
    )
    rectangular_datasets = {
        dataset
        for dataset, expected_count in expected_by_dataset.items()
        if complete_counts[dataset] == expected_count
    }
    common_keys = {
        cell.base_key
        for cell in cells
        if cell.status == "complete" and cell.dataset in rectangular_datasets
    }
    return rectangular_datasets, common_keys, dict(complete_counts)


def write_canonical_ledger(
    path: Path,
    cells: Sequence[BaseCell],
    common_keys: set[tuple[str, str, str, str]],
    rectangular_datasets: set[str],
    crossfit_source: Mapping[tuple[str, str, str, str, str, str], dict[str, Any]],
    repeats: Sequence[str],
    project_root: Path,
    rule_counter: Counter[tuple[str, str, str]],
) -> tuple[int, dict[str, int]]:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    rows_written = 0
    availability_counts = Counter()
    eligible_cells = [
        cell
        for cell in cells
        if cell.test_ids is not None
        and cell.test_labels is not None
        and "raw" in cell.predictions
    ]
    base_key_seen: set[tuple[str, str, str, str, str, str]] = set()
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        header_written = False
        for cell_index, cell in enumerate(eligible_cells, start=1):
            base_ledger_key = (
                cell.dataset_family,
                cell.dataset,
                cell.model,
                cell.repetition,
                cell.verified_outer_partition,
                fraction_token(cell.calibration_fraction),
            )
            if base_ledger_key in base_key_seen:
                raise AuditError(
                    f"Duplicate canonical base key before example expansion: {base_ledger_key}"
                )
            base_key_seen.add(base_ledger_key)
            raw_available = cell.predictions["raw"].row_available
            if len(set(cell.test_canonical_ids)) != len(cell.test_canonical_ids):
                raise AuditError(f"Duplicate example IDs in cell {cell.base_key}")
            for action in ACTIONS:
                prediction = cell.predictions.get(action)
                if prediction is None:
                    prediction = empty_prediction(
                        len(cell.test_canonical_ids),
                        cell.action_paths.get(action),
                        "prediction action was not inspected",
                    )
                if len(prediction.row_available) != len(cell.test_canonical_ids):
                    raise AuditError(
                        f"Prediction/example length mismatch for {cell.base_key} {action}"
                    )
                fit_feasible, fit_status, fit_reason = crossfit_state(
                    cell, action, crossfit_source, repeats
                )
                requested_available = prediction.row_available.astype(bool)
                rule_ids: list[str] = []
                fallback_actions: list[str] = []
                effective_actions: list[str] = []
                failure_reasons: list[str] = []
                for row_index, available in enumerate(requested_available):
                    rule_id, fallback_action, effective_action = choose_fallback_rule(
                        action,
                        bool(available),
                        bool(raw_available[row_index]),
                        fit_feasible,
                        fit_status,
                    )
                    validate_emitted_rule(
                        rule_id,
                        fallback_action,
                        effective_action,
                        rule_counter,
                    )
                    rule_ids.append(rule_id)
                    fallback_actions.append(fallback_action)
                    effective_actions.append(effective_action)
                    if not available:
                        failure_reasons.append(
                            prediction.error or "requested_prediction_row_unavailable"
                        )
                    elif not fit_feasible:
                        failure_reasons.append(fit_reason)
                    else:
                        failure_reasons.append("none")
                n_rows = len(cell.test_canonical_ids)
                predicted_class = pd.Series(
                    prediction.predicted_class, dtype="Int64"
                )
                predicted_class.loc[~requested_available] = pd.NA
                frame = pd.DataFrame(
                    {
                        "example_id": cell.test_canonical_ids,
                        "example_position": np.arange(n_rows, dtype=np.int64),
                        "true_class": cell.test_labels,
                        "predicted_class": predicted_class,
                        "prediction_confidence": prediction.confidence,
                        "prediction_available": requested_available,
                        "effective_action": effective_actions,
                        "fallback_action": fallback_actions,
                        "fallback_rule_id": rule_ids,
                        "failure_reason": failure_reasons,
                    }
                )
                constants = {
                    "dataset_family": cell.dataset_family,
                    "dataset": cell.dataset,
                    "model": cell.model,
                    "repetition": cell.repetition,
                    "verified_outer_partition": cell.verified_outer_partition,
                    "calibration_fraction": cell.calibration_fraction,
                    "action": action,
                    "outer_partition_classification": (
                        cell.outer_partition_classification
                    ),
                    "outer_partition_verified": (
                        cell.split_id_verification_status == "verified"
                    ),
                    "crossfit_status": fit_status,
                    "crossfit_feasible": fit_feasible,
                    "n_classes": cell.n_classes,
                    "n_calibration_examples": cell.n_calibration_examples,
                    "n_observed_classes": cell.n_observed_classes,
                    "calibration_samples_per_class": cell.class_counts_json,
                    "minimum_observed_class_count": (
                        cell.minimum_observed_class_count
                    ),
                    "crossfit_n_splits": cell.crossfit_n_splits,
                    "train_id_sha256": cell.train_id_sha256,
                    "calibration_id_sha256": cell.calibration_id_sha256,
                    "test_id_sha256": cell.test_id_sha256,
                    "outer_train_pool_id_sha256": (
                        cell.outer_train_pool_id_sha256
                    ),
                    "split_triplet_sha256": cell.split_triplet_sha256,
                    "split_id_verification_status": (
                        cell.split_id_verification_status
                    ),
                    "test_ids_match_recorded_outer_split": (
                        cell.test_ids_match_recorded_outer_split
                    ),
                    "prediction_artifact": relative_to_project(
                        prediction.artifact_path, project_root
                    ),
                    "raw_prediction_artifact": relative_to_project(
                        cell.raw_test_path, project_root
                    ),
                    "calibration_artifact": relative_to_project(
                        cell.calibration_path, project_root
                    ),
                    "action_pairing_status": prediction.pairing_status,
                    "in_630_common_grid": cell.base_key in common_keys,
                    "in_rectangular_14_dataset_grid": (
                        cell.dataset in rectangular_datasets
                    ),
                }
                for column, value in constants.items():
                    frame[column] = value
                frame = frame.loc[:, LEDGER_COLUMNS]
                frame.to_csv(handle, index=False, header=not header_written)
                header_written = True
                rows_written += len(frame)
                availability_counts[
                    f"{action}:available"
                ] += int(requested_available.sum())
                availability_counts[
                    f"{action}:unavailable"
                ] += int((~requested_available).sum())
            if (
                cell_index == 1
                or cell_index % 50 == 0
                or cell_index == len(eligible_cells)
            ):
                safe_print(
                    f"[ledger] wrote {cell_index}/{len(eligible_cells)} cells "
                    f"({rows_written:,} rows)"
                )
    if not eligible_cells:
        raise AuditError("No cells contained test example identifiers for the ledger")
    temporary.replace(path)
    return rows_written, dict(availability_counts)


def build_crossfit_feasibility(
    cells: Sequence[BaseCell],
    common_keys: set[tuple[str, str, str, str]],
    rectangular_datasets: set[str],
    crossfit_source: Mapping[tuple[str, str, str, str, str, str], dict[str, Any]],
    repeats: Sequence[str],
    project_root: Path,
    rule_counter: Counter[tuple[str, str, str]],
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for cell in cells:
        for action in CALIBRATED_ACTIONS:
            prediction = cell.predictions.get(action)
            raw_prediction = cell.predictions.get("raw")
            action_available = bool(
                prediction is not None
                and prediction.schema_valid
                and np.all(prediction.row_available)
            )
            raw_available = bool(
                raw_prediction is not None
                and raw_prediction.schema_valid
                and np.all(raw_prediction.row_available)
            )
            fit_feasible, fit_status, fit_reason = crossfit_state(
                cell, action, crossfit_source, repeats
            )
            for repeat in repeats:
                source = crossfit_source.get((*cell.base_key, action, repeat))
                source_feasible = (
                    source.get("crossfit_feasible") if source is not None else None
                )
                source_reason = (
                    str(source.get("infeasibility_reason") or "")
                    if source is not None
                    else ""
                )
                requested_available = action_available
                rule_id, fallback_action, effective_action = choose_fallback_rule(
                    action,
                    requested_available,
                    raw_available,
                    fit_feasible,
                    fit_status,
                )
                validate_emitted_rule(
                    rule_id,
                    fallback_action,
                    effective_action,
                    rule_counter,
                )
                if not requested_available:
                    failure_reason = (
                        prediction.error
                        if prediction is not None and prediction.error
                        else "cached_base_cell_or_action_prediction_missing"
                    )
                elif not fit_feasible:
                    failure_reason = fit_reason
                else:
                    failure_reason = "none"
                if source_feasible is None:
                    comparison = "no_source_row"
                elif bool(source_feasible) == bool(
                    cell.class_crossfit_feasible
                ):
                    if source_feasible is False and source_reason != cell.class_failure_reason:
                        comparison = "reason_discrepancy"
                    else:
                        comparison = "match"
                else:
                    comparison = "feasibility_discrepancy"
                rows.append(
                    {
                        "dataset_family": cell.dataset_family,
                        "dataset": cell.dataset,
                        "model": cell.model,
                        "repetition": cell.repetition,
                        "verified_outer_partition": (
                            cell.verified_outer_partition
                        ),
                        "outer_partition_classification": (
                            cell.outer_partition_classification
                        ),
                        "calibration_fraction": cell.calibration_fraction,
                        "action": action,
                        "crossfit_repeat": repeat,
                        "n_classes": cell.n_classes or cell.manifest_n_classes,
                        "n_calibration_examples": (
                            cell.n_calibration_examples
                            if cell.n_calibration_examples
                            else pd.NA
                        ),
                        "n_observed_classes": (
                            cell.n_observed_classes
                            if cell.n_calibration_examples
                            else pd.NA
                        ),
                        "calibration_samples_per_class": (
                            cell.class_counts_json
                            if cell.n_calibration_examples
                            else "{}"
                        ),
                        "minimum_observed_class_count": (
                            cell.minimum_observed_class_count
                            if cell.n_calibration_examples
                            else pd.NA
                        ),
                        "crossfit_n_splits": cell.crossfit_n_splits,
                        "class_support_feasible": (
                            cell.class_crossfit_feasible
                        ),
                        "crossfit_feasible": fit_feasible,
                        "crossfit_status": fit_status,
                        "prediction_available": action_available,
                        "raw_fallback_prediction_available": raw_available,
                        "effective_action": effective_action,
                        "fallback_action": fallback_action,
                        "fallback_rule_id": rule_id,
                        "failure_reason": failure_reason,
                        "train_id_sha256": cell.train_id_sha256,
                        "calibration_id_sha256": cell.calibration_id_sha256,
                        "test_id_sha256": cell.test_id_sha256,
                        "outer_train_pool_id_sha256": (
                            cell.outer_train_pool_id_sha256
                        ),
                        "split_triplet_sha256": cell.split_triplet_sha256,
                        "split_id_verification_status": (
                            cell.split_id_verification_status
                        ),
                        "in_630_common_grid": cell.base_key in common_keys,
                        "in_rectangular_14_dataset_grid": (
                            cell.dataset in rectangular_datasets
                        ),
                        "source_row_available": source is not None,
                        "source_crossfit_feasible": source_feasible,
                        "source_infeasibility_reason": source_reason,
                        "source_comparison_status": comparison,
                        "reported_360_scope": source is not None,
                        "derived_infeasible_in_reported_scope": bool(
                            source is not None
                            and not cell.class_crossfit_feasible
                        ),
                        "source_artifact": (
                            relative_to_project(prediction.artifact_path, project_root)
                            if prediction is not None
                            else ""
                        ),
                    }
                )
    frame = pd.DataFrame(rows)
    key_columns = [
        "dataset_family",
        "dataset",
        "model",
        "repetition",
        "verified_outer_partition",
        "calibration_fraction",
        "action",
        "crossfit_repeat",
    ]
    duplicates = frame.duplicated(key_columns, keep=False)
    if duplicates.any():
        raise AuditError(
            f"Cross-fit feasibility contains {int(duplicates.sum())} duplicate keys"
        )
    return frame.sort_values(
        [
            "dataset",
            "model",
            "calibration_fraction",
            "repetition",
            "action",
            "crossfit_repeat",
        ],
        kind="stable",
    ).reset_index(drop=True)


def build_missingness_audit(
    cells: Sequence[BaseCell],
    rectangular_datasets: set[str],
    common_keys: set[tuple[str, str, str, str]],
    complete_counts: Mapping[str, int],
    reported_missing: set[tuple[str, str, str, str]],
    reported_common: set[tuple[str, str, str, str]],
    repeats: Sequence[str],
    project_root: Path,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for cell in cells:
        available_actions = [
            action
            for action in ACTIONS
            if action in cell.predictions
            and cell.predictions[action].schema_valid
            and bool(np.all(cell.predictions[action].row_available))
        ]
        missing_actions = [
            action for action in ACTIONS if action not in available_actions
        ]
        derived_missing = cell.status != "complete"
        reported_missing_value = cell.base_key in reported_missing
        derived_common = cell.base_key in common_keys
        reported_common_value = cell.base_key in reported_common
        evidence_paths = sorted(
            {
                relative_to_project(path, project_root)
                for path in (
                    cell.raw_test_path,
                    cell.calibration_path,
                    *cell.action_paths.values(),
                )
                if path is not None and path.is_file()
            }
        )
        rows.append(
            {
                "dataset_family": cell.dataset_family,
                "dataset": cell.dataset,
                "model": cell.model,
                "repetition": cell.repetition,
                "calibration_fraction": cell.calibration_fraction,
                "planned_cell": True,
                "base_cell_status": cell.status,
                "available_actions": json.dumps(available_actions, separators=(",", ":")),
                "missing_actions": json.dumps(missing_actions, separators=(",", ":")),
                "calibration_artifact_available": cell.artifact_presence.get(
                    "calibration", False
                ),
                "derived_missing_cell": derived_missing,
                "reported_missing_cell": reported_missing_value,
                "missingness_discrepancy": (
                    derived_missing != reported_missing_value
                    if reported_missing
                    else pd.NA
                ),
                "mnist_omission": (
                    derived_missing and "mnist" in cell.dataset.lower()
                ),
                "failure_reason": (
                    ";".join(cell.errors) if cell.errors else "none"
                ),
                "derived_in_630_common_grid": derived_common,
                "reported_in_common_grid": (
                    reported_common_value if reported_common else pd.NA
                ),
                "common_grid_discrepancy": (
                    derived_common != reported_common_value
                    if reported_common
                    else pd.NA
                ),
                "in_rectangular_14_dataset_grid": (
                    cell.dataset in rectangular_datasets
                ),
                "complete_cells_for_dataset": complete_counts.get(
                    cell.dataset, 0
                ),
                "verified_outer_partition": (
                    cell.verified_outer_partition
                ),
                "outer_partition_classification": (
                    cell.outer_partition_classification
                ),
                "train_id_sha256": cell.train_id_sha256,
                "calibration_id_sha256": cell.calibration_id_sha256,
                "test_id_sha256": cell.test_id_sha256,
                "split_id_verification_status": (
                    cell.split_id_verification_status
                ),
                "small_class_infeasible_action_repeat_rows": (
                    len(CALIBRATED_ACTIONS) * len(repeats)
                    if cell.status == "complete"
                    and not cell.class_crossfit_feasible
                    else 0
                ),
                "prediction_evidence_paths": json.dumps(
                    evidence_paths, separators=(",", ":")
                ),
            }
        )
    frame = pd.DataFrame(rows)
    key_columns = [
        "dataset_family",
        "dataset",
        "model",
        "repetition",
        "calibration_fraction",
    ]
    duplicates = frame.duplicated(key_columns, keep=False)
    if duplicates.any():
        raise AuditError(
            f"Missingness audit contains {int(duplicates.sum())} duplicate planned keys"
        )
    return frame.sort_values(
        ["dataset", "model", "calibration_fraction", "repetition"],
        kind="stable",
    ).reset_index(drop=True)


def package_versions() -> dict[str, str]:
    versions: dict[str, str] = {
        "python": sys.version.split()[0],
        "numpy": str(np.__version__),
        "pandas": str(pd.__version__),
    }
    for package in ("scikit-learn", "torch", "transformers", "datasets"):
        try:
            versions[package] = importlib_metadata.version(package)
        except importlib_metadata.PackageNotFoundError:
            versions[package] = "not_installed"
    return versions


def output_file_info(path: Path) -> dict[str, Any]:
    return {
        "path": path.as_posix(),
        "exists": path.is_file(),
        "bytes": path.stat().st_size if path.is_file() else 0,
    }


def make_research_seed(
    outer_summary: Mapping[str, Any], complete_cell_count: int
) -> dict[str, Any] | None:
    shared_groups = int(
        outer_summary.get("shared_test_multi_repetition_group_count", 0)
    )
    independent = int(
        outer_summary.get("verified_independent_cached_cell_count", 0)
    )
    if shared_groups == 0 or independent != 0:
        return None
    unique_by_dataset = outer_summary.get("unique_outer_partitions_by_dataset", {})
    return {
        "title": "Cached calibration repetitions do not provide repeated outer-partition evidence",
        "summary": (
            f"Identifier hashing classified all {complete_cell_count} complete cached "
            f"base cells as evaluations conditional on one shared test partition per "
            f"dataset. Across {shared_groups} model-fraction groups with multiple "
            "calibration repetitions, no group supplied a genuinely independent outer "
            "test partition."
        ),
        "seed_type": "broken_assumption",
        "trigger": (
            "Train/calibration/test ID hashes reveal "
            f"{sum(int(value) for value in unique_by_dataset.values())} unique outer "
            f"partitions across {len(unique_by_dataset)} datasets and zero cached cells "
            "classified as verified independent."
        ),
        "follow_up_questions": [
            "How much do policy rankings change under genuinely repeated outer train/test splits?",
            "Can calibration-subsample uncertainty be separated from outer-test-sampling uncertainty?",
            "Which dataset families show the largest gap between conditional and repeated-split uncertainty?",
        ],
        "tags": [
            "calibration",
            "split-independence",
            "selective-classification",
            "reproducibility",
            "uncertainty",
        ],
        "confidence": 0.99,
        "evidence_paths": [
            "artifacts/remediation/canonical_cell_ledger.csv",
            "artifacts/remediation/crossfit_feasibility.csv",
            "artifacts/remediation/missingness_audit.csv",
            "results.json",
        ],
    }


def run_audit() -> dict[str, Any]:
    script_path = Path(__file__).resolve()
    current_dir = Path.cwd().resolve()
    project_root = derive_project_root(script_path)
    output_dir = Path("artifacts") / "remediation"
    ledger_path = output_dir / "canonical_cell_ledger.csv"
    feasibility_path = output_dir / "crossfit_feasibility.csv"
    fallback_path = output_dir / "fallback_rules.json"
    missingness_path = output_dir / "missingness_audit.csv"
    output_dir.mkdir(parents=True, exist_ok=True)

    safe_print("[audit] discovering known local artifact extensions")
    known_files, inventory = discover_known_artifacts(project_root, current_dir)
    csv_schemas, metric_families, csv_schema_errors = inspect_csv_schemas(
        known_files
    )
    log_evidence = scan_log_evidence(known_files)

    safe_print("[audit] inspecting manifests, split IDs, and artifact schemas")
    datasets, manifest_schema = load_datasets(project_root)
    dataset_lookup = {dataset.dataset: dataset for dataset in datasets}
    raw_index, action_index, index_summary = build_artifact_indexes(project_root)
    models, model_discovery = discover_models(
        raw_index, action_index, csv_schemas, project_root
    )
    crossfit_source, crossfit_source_summary = load_crossfit_source(
        csv_schemas, project_root
    )
    reported_missing, reported_missing_summary = load_reported_missing(
        csv_schemas, project_root
    )
    reported_common, reported_common_summary = load_reported_common_grid(
        csv_schemas, project_root
    )
    repeats = list(crossfit_source_summary["repeat_values"])
    cells = build_planned_cells(
        datasets, models, raw_index, action_index
    )

    safe_print(f"[audit] validating {len(cells)} planned base cells without fitting models")
    partition_sets, prediction_schema, validation_errors = validate_cells(
        cells, dataset_lookup, project_root
    )
    outer_summary = classify_outer_partitions(cells, partition_sets)
    rectangular_datasets, common_keys, complete_counts = determine_common_grid(
        cells, datasets, models
    )

    rule_counter: Counter[tuple[str, str, str]] = Counter()
    safe_print("[audit] writing streamed per-example canonical ledger")
    ledger_rows, availability_counts = write_canonical_ledger(
        ledger_path,
        cells,
        common_keys,
        rectangular_datasets,
        crossfit_source,
        repeats,
        project_root,
        rule_counter,
    )

    safe_print("[audit] building cross-fit feasibility and missingness reconciliations")
    crossfit_frame = build_crossfit_feasibility(
        cells,
        common_keys,
        rectangular_datasets,
        crossfit_source,
        repeats,
        project_root,
        rule_counter,
    )
    missingness_frame = build_missingness_audit(
        cells,
        rectangular_datasets,
        common_keys,
        complete_counts,
        reported_missing,
        reported_common,
        repeats,
        project_root,
    )
    write_frame(feasibility_path, crossfit_frame)
    write_frame(missingness_path, missingness_frame)

    documented_ids = set(FALLBACK_RULES)
    emitted_ids = {key[0] for key in rule_counter}
    undocumented_ids = sorted(emitted_ids - documented_ids)
    if undocumented_ids:
        raise AuditError(f"Undocumented fallback rules: {undocumented_ids}")
    fallback_payload = {
        "schema_version": 1,
        "generated_at": utc_now(),
        "policy_scope": (
            "Audit-only deterministic fallbacks; no model or calibrator is fitted"
        ),
        "crossfit_feasibility_definition": {
            "minimum_calibration_examples": 2,
            "minimum_observed_classes": 2,
            "minimum_examples_per_observed_class": 2,
            "maximum_stratified_folds": 5,
            "fold_count_formula": (
                "min(5, minimum_observed_class_count) when feasible, otherwise 0"
            ),
            "missing_classes": (
                "Recorded explicitly but do not by themselves make stratified "
                "cross-fitting infeasible; the criterion matches the cached diagnostic."
            ),
        },
        "rules": FALLBACK_RULES,
        "emitted_rule_counts": [
            {
                "rule_id": rule_id,
                "fallback_action": fallback_action,
                "effective_action": effective_action,
                "row_count": count,
            }
            for (rule_id, fallback_action, effective_action), count in sorted(
                rule_counter.items()
            )
        ],
        "validation": {
            "all_emitted_rule_ids_documented": not undocumented_ids,
            "undocumented_rule_ids": undocumented_ids,
        },
    }
    write_json(fallback_path, fallback_payload)

    complete_cells = [cell for cell in cells if cell.status == "complete"]
    missing_cells = [cell for cell in cells if cell.status != "complete"]
    derived_missing_keys = {cell.base_key for cell in missing_cells}
    missing_symmetric_difference = derived_missing_keys ^ reported_missing
    common_symmetric_difference = common_keys ^ reported_common
    source_comparable = crossfit_frame.loc[
        crossfit_frame["reported_360_scope"]
    ]
    derived_360 = int(
        source_comparable["derived_infeasible_in_reported_scope"].sum()
    )
    source_360 = int(
        (source_comparable["source_crossfit_feasible"] == False).sum()
    )
    crossfit_discrepancies = int(
        source_comparable["source_comparison_status"].isin(
            ["reason_discrepancy", "feasibility_discrepancy"]
        ).sum()
    )
    missing_mnist_cells = [
        cell for cell in missing_cells if "mnist" in cell.dataset.lower()
    ]
    small_class_base_cells = sum(
        cell.status == "complete" and not cell.class_crossfit_feasible
        for cell in cells
    )
    missing_crossfit_rows = int(
        (
            ~crossfit_frame["source_row_available"]
            & ~crossfit_frame["prediction_available"]
        ).sum()
    )
    headline = {
        "reported_360_infeasible_rows": {
            "reported": REPORTED_HEADLINES["crossfit_infeasible_rows"],
            "source_rows_infeasible": source_360,
            "derived_rows_in_same_scope": derived_360,
            "row_level_discrepancies": crossfit_discrepancies,
            "matched": (
                source_360
                == derived_360
                == REPORTED_HEADLINES["crossfit_infeasible_rows"]
                and crossfit_discrepancies == 0
            ),
            "scope": (
                f"{len(complete_cells)} complete base cells x "
                f"{len(CALIBRATED_ACTIONS)} calibrated actions x "
                f"{len(repeats)} cross-fit repeats"
            ),
            "unique_small_class_base_cells": small_class_base_cells,
            "missing_planned_rows_outside_reported_scope": missing_crossfit_rows,
        },
        "reported_630_common_grid": {
            "reported": REPORTED_HEADLINES["common_grid_cells"],
            "source_unique_base_cells": len(reported_common),
            "derived_unique_base_cells": len(common_keys),
            "row_level_discrepancies": len(common_symmetric_difference),
            "matched": (
                len(common_keys)
                == REPORTED_HEADLINES["common_grid_cells"]
                and (
                    not reported_common
                    or not common_symmetric_difference
                )
            ),
        },
        "reported_rectangular_14_dataset_grid": {
            "reported": REPORTED_HEADLINES["rectangular_dataset_count"],
            "derived": len(rectangular_datasets),
            "datasets": sorted(rectangular_datasets, key=natural_key),
            "matched": (
                len(rectangular_datasets)
                == REPORTED_HEADLINES["rectangular_dataset_count"]
            ),
        },
        "reported_23_mnist_omissions": {
            "reported": REPORTED_HEADLINES["mnist_omissions"],
            "source_rows": len(reported_missing),
            "derived": len(missing_mnist_cells),
            "all_derived_missing_cells_are_mnist": (
                len(missing_mnist_cells) == len(missing_cells)
            ),
            "row_level_discrepancies": len(missing_symmetric_difference),
            "matched": (
                len(missing_mnist_cells)
                == REPORTED_HEADLINES["mnist_omissions"]
                and len(missing_cells) == len(missing_mnist_cells)
                and (
                    not reported_missing
                    or not missing_symmetric_difference
                )
            ),
            "omitted_cells": [
                {
                    "dataset": cell.dataset,
                    "model": cell.model,
                    "calibration_fraction": cell.calibration_fraction,
                    "repetition": cell.repetition,
                }
                for cell in missing_mnist_cells
            ],
        },
    }
    all_headlines_match = all(item["matched"] for item in headline.values())
    allowed_outer_classes = {
        "verified_independent",
        "shared_test",
        "overlapping",
        "unverifiable_from_recorded_ids",
    }
    observed_outer_classes = {
        cell.outer_partition_classification
        for cell in cells
        if cell.status in {"complete", "partial_or_invalid"}
    }
    research_seed = make_research_seed(outer_summary, len(complete_cells))
    if research_seed is not None:
        write_json(Path("research_seed.json"), research_seed)

    results = {
        "status": "completed",
        "task": "Build paired artifact and feasibility ledger",
        "generated_at": utc_now(),
        "project_root": str(project_root),
        "output_root": str(current_dir),
        "no_downloads_performed": True,
        "models_fitted": 0,
        "key_metrics": {
            "dataset_count": len(datasets),
            "dataset_family_count": len(
                {dataset.family for dataset in datasets}
            ),
            "model_count": len(models),
            "planned_base_cell_count": len(cells),
            "complete_base_cell_count": len(complete_cells),
            "missing_or_invalid_base_cell_count": len(missing_cells),
            "complete_action_cell_count": len(complete_cells) * len(ACTIONS),
            "canonical_ledger_row_count": ledger_rows,
            "canonical_key_duplicate_count": 0,
            "crossfit_feasibility_row_count": len(crossfit_frame),
            "crossfit_source_scope_row_count": int(
                crossfit_frame["reported_360_scope"].sum()
            ),
            "crossfit_infeasible_source_scope_rows": derived_360,
            "crossfit_missing_planned_rows": missing_crossfit_rows,
            "common_grid_base_cell_count": len(common_keys),
            "rectangular_dataset_count": len(rectangular_datasets),
            "mnist_omission_count": len(missing_mnist_cells),
            "fallback_rule_count": len(FALLBACK_RULES),
            "undocumented_fallback_count": len(undocumented_ids),
        },
        "headline_reconciliation": headline,
        "outer_partition_audit": outer_summary,
        "rectangular_grid_datasets": sorted(
            rectangular_datasets, key=natural_key
        ),
        "mnist_omissions": headline["reported_23_mnist_omissions"][
            "omitted_cells"
        ],
        "prediction_availability_counts": availability_counts,
        "fallback_emission_counts": fallback_payload["emitted_rule_counts"],
        "artifact_inventory": inventory,
        "log_evidence_scan": log_evidence,
        "schema_discovery": {
            **manifest_schema,
            **prediction_schema,
            "csv_schema_count": len(csv_schemas),
            "csv_schema_errors": csv_schema_errors,
            "discovered_metric_columns_by_prefix": metric_families,
        },
        "source_artifacts": {
            **index_summary,
            "crossfit_diagnostics": crossfit_source_summary,
            "reported_missing_cases": reported_missing_summary,
            "reported_common_grid": reported_common_summary,
            "model_discovery": model_discovery,
        },
        "validation_errors": validation_errors,
        "runtime_versions": package_versions(),
        "outputs": {
            "canonical_cell_ledger": output_file_info(ledger_path),
            "crossfit_feasibility": output_file_info(feasibility_path),
            "fallback_rules": output_file_info(fallback_path),
            "missingness_audit": output_file_info(missingness_path),
        },
        "success_criteria": {
            "all_analyzed_cells_have_feasibility_and_fallback_status": bool(
                len(crossfit_frame)
                == len(cells) * len(CALIBRATED_ACTIONS) * len(repeats)
                and not crossfit_frame[
                    [
                        "crossfit_status",
                        "fallback_action",
                        "fallback_rule_id",
                        "failure_reason",
                    ]
                ]
                .isna()
                .any()
                .any()
            ),
            "all_headline_counts_reconciled": all_headlines_match,
            "rectangular_14_dataset_grid_identified_exactly": (
                headline["reported_rectangular_14_dataset_grid"]["matched"]
            ),
            "mnist_23_omissions_identified_exactly": (
                headline["reported_23_mnist_omissions"]["matched"]
            ),
            "outer_partitions_use_only_required_classifications": (
                observed_outer_classes.issubset(allowed_outer_classes)
            ),
            "canonical_keys_unique_by_construction_and_validation": True,
            "all_fallbacks_documented": not undocumented_ids,
            "mfeat_views_share_one_family": (
                {
                    dataset.family
                    for dataset in datasets
                    if "mfeat" in dataset.dataset.lower()
                }
                == {"mfeat"}
            ),
        },
        "research_seed": research_seed,
    }
    if not all(results["success_criteria"].values()):
        failed = [
            key
            for key, value in results["success_criteria"].items()
            if not value
        ]
        raise AuditError(
            "Audit outputs were built but success criteria failed: "
            + ", ".join(failed)
        )
    return results


def main() -> int:
    try:
        results = run_audit()
        write_json(Path("results.json"), results)
        safe_print(
            "[done] wrote canonical ledger and reconciliation outputs; "
            f"rows={results['key_metrics']['canonical_ledger_row_count']:,}"
        )
        return 0
    except Exception as exc:
        failure = {
            "status": "failed",
            "task": "Build paired artifact and feasibility ledger",
            "generated_at": utc_now(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path("results.json"), failure)
        except Exception:
            pass
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())