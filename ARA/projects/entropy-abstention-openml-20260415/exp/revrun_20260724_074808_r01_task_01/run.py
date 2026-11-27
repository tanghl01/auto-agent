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

import csv
import gzip
import hashlib
import importlib.metadata as importlib_metadata
import inspect
import json
import math
import os
import re
import sys
import traceback
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence


def _prepare_package_path() -> None:
    try:
        import pandas  # noqa: F401
        return
    except ImportError:
        pass
    version_dir = f"python{sys.version_info.major}.{sys.version_info.minor}"
    candidates = [
        Path.home() / ".local" / "lib" / version_dir / "site-packages",
        Path.home() / ".ara_venv" / "lib" / version_dir / "site-packages",
    ]
    for candidate in candidates:
        if (candidate / "pandas").is_dir():
            sys.path.insert(0, str(candidate))
            return


_prepare_package_path()

try:
    import numpy as np
    import pandas as pd
except ImportError as exc:
    raise SystemExit(f"Required local package is unavailable: {exc}") from exc


SCRIPT_DIR = Path(__file__).resolve().parent
REMEDIATION_DIR = SCRIPT_DIR / "remediation"
RESULTS_PATH = SCRIPT_DIR / "results.json"
RESEARCH_SEED_PATH = SCRIPT_DIR / "research_seed.json"
HASH_CHUNK_SIZE = 1024 * 1024
PROBABILITY_TOLERANCE = 1e-6
VALUE_TOLERANCE = 1e-10
PRINT_ENABLED = True

IDENTIFIER_ALIASES = (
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
SPLIT_ALIASES = ("split", "split_name", "partition", "membership", "set")
DATASET_ALIASES = ("dataset_slug", "dataset", "dataset_name", "data_name")
MODEL_ALIASES = ("model_name", "model", "estimator", "classifier")
METHOD_ALIASES = ("calibration_method", "method", "calibrator", "probability_variant")
SEED_ALIASES = ("split_seed", "seed", "random_seed", "data_seed")
FOLD_ALIASES = ("fold", "fold_id", "split_id", "repeat")
INPUT_SUFFIXES = {
    ".csv",
    ".json",
    ".jsonl",
    ".npy",
    ".npz",
    ".parquet",
    ".tex",
    ".md",
    ".png",
    ".jpg",
    ".jpeg",
    ".pdf",
    ".bib",
    ".yaml",
    ".yml",
    ".toml",
    ".ini",
}
MANUSCRIPT_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".pdf", ".svg"}
MODEL_FAMILY = {
    "logistic_regression": "linear",
    "random_forest": "tree_ensemble",
    "hist_gradient_boosting": "boosted_tree",
    "mlp": "neural_mlp",
    "lightgbm": "boosted_tree",
}


def safe_print(*args: Any, **kwargs: Any) -> None:
    global PRINT_ENABLED
    if not PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        PRINT_ENABLED = False
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            PRINT_ENABLED = False
        else:
            raise


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        numeric = float(value)
        return numeric if math.isfinite(numeric) else None
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.isoformat()
    if isinstance(value, set):
        return sorted(value)
    raise TypeError(f"Cannot serialize {type(value).__name__}")


def clean_json_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): clean_json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean_json_value(item) for item in value]
    if isinstance(value, np.ndarray):
        return clean_json_value(value.tolist())
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        numeric = float(value)
        return numeric if math.isfinite(numeric) else None
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, Path):
        return str(value)
    return value


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(
        clean_json_value(payload),
        indent=2,
        ensure_ascii=False,
        sort_keys=False,
        default=json_default,
        allow_nan=False,
    )
    path.write_text(text + "\n", encoding="utf-8")


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def read_cached_json(path: Path) -> Any:
    opener = gzip.open if path.suffix == ".gz" else path.open
    if path.suffix == ".gz":
        with opener(path, "rt", encoding="utf-8") as handle:
            return json.load(handle)
    with opener("r", encoding="utf-8") as handle:
        return json.load(handle)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(HASH_CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def stat_record(path: Path) -> dict[str, Any]:
    stat = path.stat()
    return {
        "source_path": str(path.resolve()),
        "size_bytes": int(stat.st_size),
        "modified_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
        "sha256": sha256_file(path),
    }


def relative_path(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def find_project_root(script_dir: Path) -> Path:
    candidates = [script_dir, *script_dir.parents]
    for candidate in candidates:
        score = sum(
            [
                (candidate / "exp").is_dir(),
                (candidate / "writing").is_dir(),
                (candidate / "pipeline_results.json").is_file(),
            ]
        )
        if score >= 2:
            return candidate.resolve()
    return script_dir.resolve()


def package_versions() -> dict[str, Any]:
    versions: dict[str, Any] = {}
    for name in ("numpy", "pandas", "pyarrow", "fastparquet"):
        try:
            versions[name] = importlib_metadata.version(name)
        except importlib_metadata.PackageNotFoundError:
            versions[name] = None
    try:
        versions["pandas_to_parquet_signature"] = str(inspect.signature(pd.DataFrame.to_parquet))
    except (TypeError, ValueError):
        versions["pandas_to_parquet_signature"] = None
    return versions


def natural_key(value: str) -> list[Any]:
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", value)]


def first_present(names: Iterable[str], available: Iterable[str]) -> Optional[str]:
    lookup = {str(item).lower(): str(item) for item in available}
    for name in names:
        if name.lower() in lookup:
            return lookup[name.lower()]
    return None


def scalar_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, np.ndarray):
        if value.size != 1:
            return None
        value = value.reshape(-1)[0]
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace").strip()
    if isinstance(value, (str, np.str_)):
        text = str(value).strip()
        return text or None
    if isinstance(value, (np.integer, int)):
        return str(int(value))
    if isinstance(value, (np.floating, float)):
        numeric = float(value)
        if not math.isfinite(numeric):
            return None
        return str(int(numeric)) if numeric.is_integer() else repr(numeric)
    return str(value).strip() or None


def optional_int(value: Any) -> Optional[int]:
    text = scalar_text(value)
    if text is None:
        return None
    try:
        return int(float(text))
    except (TypeError, ValueError, OverflowError):
        return None


def optional_float(value: Any) -> Optional[float]:
    text = scalar_text(value)
    if text is None:
        return None
    try:
        numeric = float(text)
        return numeric if math.isfinite(numeric) else None
    except (TypeError, ValueError, OverflowError):
        return None


def normalize_name(value: Any) -> str:
    text = scalar_text(value) or ""
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def normalize_split(value: Any) -> Optional[str]:
    text = normalize_name(value)
    mapping = {
        "calib": "calibration",
        "cal": "calibration",
        "validation": "calibration",
        "valid": "calibration",
        "val": "calibration",
        "testing": "test",
        "train": "train",
    }
    return mapping.get(text, text or None)


def normalize_method(value: Any) -> Optional[str]:
    text = normalize_name(value)
    mapping = {
        "uncalibrated": "raw",
        "none": "raw",
        "base": "raw",
        "temperature_scaling": "temperature",
        "vector": "vector_scaling",
        "isotonic": "isotonic_ovr",
        "dirichlet": "dirichlet_logistic",
    }
    return mapping.get(text, text or None)


def probability_columns(columns: Sequence[str]) -> list[str]:
    indexed: list[tuple[int, str]] = []
    fallback: list[str] = []
    for column in columns:
        text = str(column)
        match = re.match(r"^(?:prob|proba|p)_(\d+)(?:_|$)", text, flags=re.IGNORECASE)
        if match:
            indexed.append((int(match.group(1)), text))
        elif re.match(r"^(?:class_)?probability_\d+(?:_|$)", text, flags=re.IGNORECASE):
            number = re.search(r"(\d+)", text)
            indexed.append((int(number.group(1)) if number else 10**9, text))
        elif re.match(r"^prob(?:ability)?\[[^\]]+\]$", text, flags=re.IGNORECASE):
            fallback.append(text)
    return [item[1] for item in sorted(indexed, key=lambda item: (item[0], natural_key(item[1])))] + sorted(
        fallback, key=natural_key
    )


def class_names_from_probability_columns(columns: Sequence[str]) -> list[str]:
    names: list[str] = []
    for column in columns:
        match = re.match(r"^(?:prob|proba|p)_(\d+)_(.*)$", str(column), flags=re.IGNORECASE)
        if match:
            names.append(match.group(2))
        else:
            bracket = re.match(r"^prob(?:ability)?\[([^\]]+)\]$", str(column), flags=re.IGNORECASE)
            names.append(bracket.group(1) if bracket else str(len(names)))
    return names


def split_from_filename(path: Path) -> Optional[str]:
    stem = normalize_name(path.stem)
    for token in ("calibration", "calib", "validation", "valid", "test", "train"):
        if re.search(rf"(?:^|_){re.escape(token)}(?:_|$)", stem):
            return normalize_split(token)
    return None


def infer_path_metadata(path: Path) -> dict[str, Any]:
    parts = list(path.resolve().parts)
    lower = [item.lower() for item in parts]
    stem = normalize_name(path.stem)
    output: dict[str, Any] = {
        "dataset_slug": None,
        "model_name": None,
        "split": split_from_filename(path),
        "calibration_method": None,
        "seed": None,
        "fold": None,
    }
    if "calibrated_probabilities" in lower:
        index = lower.index("calibrated_probabilities")
        if len(parts) > index + 2:
            output["dataset_slug"] = parts[index + 1]
            output["model_name"] = parts[index + 2]
        split = output["split"]
        method_stem = stem
        if split:
            method_stem = re.sub(rf"(?:^|_){re.escape(split)}$", "", method_stem)
            method_stem = re.sub(r"(?:^|_)(?:calib|validation|valid)$", "", method_stem)
        output["calibration_method"] = normalize_method(method_stem)
    elif "predictions" in lower:
        index = max(idx for idx, value in enumerate(lower) if value == "predictions")
        if index >= 2:
            output["dataset_slug"] = parts[index - 2]
            output["model_name"] = parts[index - 1]
        output["calibration_method"] = "raw"
    seed_match = re.search(r"(?:^|[_/.-])seed[_=-]?(\d+)(?:$|[_/.-])", str(path), flags=re.IGNORECASE)
    fold_match = re.search(r"(?:^|[_/.-])fold[_=-]?(\d+)(?:$|[_/.-])", str(path), flags=re.IGNORECASE)
    if seed_match:
        output["seed"] = int(seed_match.group(1))
    if fold_match:
        output["fold"] = int(fold_match.group(1))
    return output


def is_excluded_input(path: Path, project_root: Path) -> bool:
    try:
        rel_parts = path.resolve().relative_to(project_root.resolve()).parts
    except ValueError:
        rel_parts = path.parts
    if any(part in {".git", ".codex", ".agents", "__pycache__", "remediation"} for part in rel_parts):
        return True
    if path.parent.resolve() == SCRIPT_DIR and path.name in {
        "run.py",
        "results.json",
        "research_seed.json",
        "research_seeds.json",
        "status.json",
        ".ara_codex_status.json",
        "stdout.txt",
        "stderr.txt",
    }:
        return True
    return False


def discover_project_inputs(project_root: Path) -> list[Path]:
    paths: list[Path] = []
    for path in project_root.rglob("*"):
        if not path.is_file() or is_excluded_input(path, project_root):
            continue
        suffix = path.suffix.lower()
        if suffix in INPUT_SUFFIXES:
            paths.append(path.resolve())
        elif suffix == ".py" and path.name == "generate_figures.py":
            paths.append(path.resolve())
    return sorted(set(paths), key=lambda item: item.as_posix())


def csv_header(path: Path) -> list[str]:
    try:
        return [str(item) for item in pd.read_csv(path, nrows=0).columns]
    except Exception:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            return [str(item) for item in next(csv.reader(handle), [])]


def looks_like_prediction_artifact(path: Path) -> bool:
    suffix = path.suffix.lower()
    signal = normalize_name(path.as_posix())
    if suffix in {".npz", ".npy"}:
        return any(token in signal for token in ("prediction", "probabilit", "outputs"))
    if suffix in {".csv", ".parquet"}:
        try:
            columns = csv_header(path) if suffix == ".csv" else [str(item) for item in pd.read_parquet(path).columns]
        except Exception:
            return "prediction" in signal
        has_probability = bool(probability_columns(columns)) or first_present(PROBABILITY_ALIASES, columns) is not None
        has_identity = first_present(IDENTIFIER_ALIASES, columns) is not None and first_present(LABEL_ALIASES, columns) is not None
        return bool(has_probability and has_identity)
    if suffix in {".json", ".jsonl"} and any(token in signal for token in ("prediction", "probabilit", "outputs")):
        return True
    return False


def describe_array(array: np.ndarray) -> dict[str, Any]:
    return {
        "shape": [int(item) for item in array.shape],
        "dtype": str(array.dtype),
    }


def normalize_vector(array: Any) -> np.ndarray:
    result = np.asarray(array)
    if result.ndim == 2 and 1 in result.shape:
        result = result.reshape(-1)
    return result


def parse_json_list_column(series: pd.Series) -> Optional[np.ndarray]:
    rows: list[list[float]] = []
    for value in series.tolist():
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                return None
        if not isinstance(value, (list, tuple, np.ndarray)):
            return None
        try:
            rows.append([float(item) for item in value])
        except (TypeError, ValueError):
            return None
    if not rows or len({len(row) for row in rows}) != 1:
        return None
    return np.asarray(rows, dtype=np.float64)


def arrays_from_dataframe(frame: pd.DataFrame) -> tuple[dict[str, Any], dict[str, Any]]:
    columns = [str(item) for item in frame.columns]
    id_field = first_present(IDENTIFIER_ALIASES, columns)
    label_field = first_present(LABEL_ALIASES, columns)
    prob_columns = probability_columns(columns)
    probability_field = first_present(PROBABILITY_ALIASES, columns)
    probabilities: Optional[np.ndarray] = None
    class_names: list[str] = []
    if prob_columns:
        probabilities = frame[prob_columns].apply(pd.to_numeric, errors="coerce").to_numpy(dtype=np.float64)
        class_names = class_names_from_probability_columns(prob_columns)
    elif probability_field:
        probabilities = parse_json_list_column(frame[probability_field])
        if probabilities is not None:
            class_names = [str(index) for index in range(probabilities.shape[1])]
    arrays = {
        "sample_ids": frame[id_field].to_numpy() if id_field else None,
        "true_labels": frame[label_field].to_numpy() if label_field else None,
        "probabilities": probabilities,
        "class_names": class_names,
    }
    metadata: dict[str, Any] = {
        "identifier_field": id_field,
        "label_field": label_field,
        "probability_field": probability_field or ("columns" if prob_columns else None),
        "probability_columns": prob_columns,
        "fields": {
            column: {"dtype": str(frame[column].dtype), "shape": [int(len(frame))]} for column in columns
        },
    }
    for aliases, key in (
        (DATASET_ALIASES, "dataset_slug"),
        (MODEL_ALIASES, "model_name"),
        (SPLIT_ALIASES, "split"),
        (METHOD_ALIASES, "calibration_method"),
        (SEED_ALIASES, "seed"),
        (FOLD_ALIASES, "fold"),
    ):
        column = first_present(aliases, columns)
        if column and not frame.empty and frame[column].nunique(dropna=True) <= 1:
            metadata[key] = scalar_text(frame[column].iloc[0])
    return arrays, metadata


def inspect_tabular_prediction(path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    if path.suffix.lower() == ".csv":
        frame = pd.read_csv(path)
    else:
        frame = pd.read_parquet(path)
    arrays, metadata = arrays_from_dataframe(frame)
    metadata["format"] = path.suffix.lower().lstrip(".")
    return arrays, metadata


def inspect_npz_prediction(path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    arrays: dict[str, Any] = {
        "sample_ids": None,
        "true_labels": None,
        "probabilities": None,
        "class_names": [],
    }
    metadata: dict[str, Any] = {"format": "npz", "fields": {}}
    with np.load(path, allow_pickle=False) as archive:
        names = [str(item) for item in archive.files]
        id_field = first_present(IDENTIFIER_ALIASES, names)
        label_field = first_present(LABEL_ALIASES, names)
        probability_field = first_present(PROBABILITY_ALIASES, names)
        class_field = first_present(("class_names", "classes", "labels_order", "class_labels"), names)
        required_fields = {item for item in (id_field, label_field, probability_field) if item}
        scalar_fields = set(SPLIT_ALIASES + DATASET_ALIASES + MODEL_ALIASES + METHOD_ALIASES + SEED_ALIASES + FOLD_ALIASES)
        scalar_fields.update({"source_task", "source_path", "calibrator_summary", "model_metadata"})
        for name in names:
            if name not in required_fields and name != class_field and name.lower() not in scalar_fields:
                continue
            try:
                value = archive[name]
                metadata["fields"][name] = describe_array(value)
            except ValueError as exc:
                metadata["fields"][name] = {"dtype": "object", "load_status": "blocked_without_pickle", "error": str(exc)}
                continue
            if name == id_field:
                arrays["sample_ids"] = value
            elif name == label_field:
                arrays["true_labels"] = value
            elif name == probability_field:
                arrays["probabilities"] = value
            elif name == class_field:
                arrays["class_names"] = [scalar_text(item) or "" for item in value.reshape(-1)]
            elif value.size == 1:
                metadata[name] = scalar_text(value)
        metadata["identifier_field"] = id_field
        metadata["label_field"] = label_field
        metadata["probability_field"] = probability_field
        metadata["probability_columns"] = []
        for aliases, key in (
            (DATASET_ALIASES, "dataset_slug"),
            (MODEL_ALIASES, "model_name"),
            (SPLIT_ALIASES, "split"),
            (METHOD_ALIASES, "calibration_method"),
            (SEED_ALIASES, "seed"),
            (FOLD_ALIASES, "fold"),
        ):
            field_name = first_present(aliases, names)
            if field_name and field_name in metadata:
                metadata[key] = metadata[field_name]
    return arrays, metadata


def inspect_npy_prediction(path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    value = np.load(path, allow_pickle=False)
    metadata: dict[str, Any] = {"format": "npy", "fields": {"array": describe_array(value)}}
    if value.dtype.names:
        frame = pd.DataFrame({name: value[name] for name in value.dtype.names})
        arrays, tabular_meta = arrays_from_dataframe(frame)
        metadata.update(tabular_meta)
        metadata["format"] = "npy"
        return arrays, metadata
    return {
        "sample_ids": None,
        "true_labels": None,
        "probabilities": value if value.ndim == 2 else None,
        "class_names": [],
    }, metadata


def inspect_json_prediction(path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    if path.suffix.lower() == ".jsonl":
        records = []
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    records.append(json.loads(line))
        payload: Any = records
    else:
        payload = read_json(path)
    metadata: dict[str, Any] = {"format": path.suffix.lower().lstrip("."), "fields": {}}
    if isinstance(payload, dict):
        record_value = payload.get("predictions") or payload.get("records") or payload.get("examples")
        if isinstance(record_value, list) and (not record_value or isinstance(record_value[0], dict)):
            frame = pd.DataFrame(record_value)
            arrays, frame_meta = arrays_from_dataframe(frame)
            metadata.update(frame_meta)
            for aliases, key in (
                (DATASET_ALIASES, "dataset_slug"),
                (MODEL_ALIASES, "model_name"),
                (SPLIT_ALIASES, "split"),
                (METHOD_ALIASES, "calibration_method"),
                (SEED_ALIASES, "seed"),
                (FOLD_ALIASES, "fold"),
            ):
                field_name = first_present(aliases, payload.keys())
                if field_name:
                    metadata[key] = scalar_text(payload[field_name])
            return arrays, metadata
        names = [str(item) for item in payload.keys()]
        id_field = first_present(IDENTIFIER_ALIASES, names)
        label_field = first_present(LABEL_ALIASES, names)
        probability_field = first_present(PROBABILITY_ALIASES, names)
        arrays = {
            "sample_ids": np.asarray(payload[id_field]) if id_field else None,
            "true_labels": np.asarray(payload[label_field]) if label_field else None,
            "probabilities": np.asarray(payload[probability_field]) if probability_field else None,
            "class_names": list(payload.get("class_names", payload.get("classes", []))),
        }
        metadata.update(
            {
                "identifier_field": id_field,
                "label_field": label_field,
                "probability_field": probability_field,
                "probability_columns": [],
            }
        )
        for name, value in payload.items():
            if isinstance(value, list):
                metadata["fields"][name] = {"shape": list(np.asarray(value).shape)}
        for aliases, key in (
            (DATASET_ALIASES, "dataset_slug"),
            (MODEL_ALIASES, "model_name"),
            (SPLIT_ALIASES, "split"),
            (METHOD_ALIASES, "calibration_method"),
            (SEED_ALIASES, "seed"),
            (FOLD_ALIASES, "fold"),
        ):
            field_name = first_present(aliases, names)
            if field_name:
                metadata[key] = scalar_text(payload[field_name])
        return arrays, metadata
    if isinstance(payload, list) and (not payload or isinstance(payload[0], dict)):
        arrays, frame_meta = arrays_from_dataframe(pd.DataFrame(payload))
        metadata.update(frame_meta)
        return arrays, metadata
    return {"sample_ids": None, "true_labels": None, "probabilities": None, "class_names": []}, metadata


def inspect_prediction(path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    suffix = path.suffix.lower()
    if suffix in {".csv", ".parquet"}:
        return inspect_tabular_prediction(path)
    if suffix == ".npz":
        return inspect_npz_prediction(path)
    if suffix == ".npy":
        return inspect_npy_prediction(path)
    if suffix in {".json", ".jsonl"}:
        return inspect_json_prediction(path)
    raise ValueError(f"Unsupported prediction artifact format: {suffix}")


@dataclass
class PredictionRecord:
    source_path: str
    project_relative_path: str
    sha256: str
    size_bytes: int
    modified_at: str
    file_format: str
    dataset_slug: Optional[str] = None
    data_id: Optional[int] = None
    model_name: Optional[str] = None
    model_family: Optional[str] = None
    split: Optional[str] = None
    split_seed: Optional[int] = None
    fold: Optional[int] = None
    split_identifier: Optional[str] = None
    calibration_method: Optional[str] = None
    run_key: Optional[str] = None
    n_samples: Optional[int] = None
    n_classes: Optional[int] = None
    identifier_field: Optional[str] = None
    label_field: Optional[str] = None
    probability_field: Optional[str] = None
    probability_columns: list[str] = field(default_factory=list)
    class_names: list[str] = field(default_factory=list)
    probability_min: Optional[float] = None
    probability_max: Optional[float] = None
    maximum_row_sum_error: Optional[float] = None
    sample_label_sha256: Optional[str] = None
    probability_sha256: Optional[str] = None
    semantic_sha256: Optional[str] = None
    schema: dict[str, Any] = field(default_factory=dict)
    model_metadata: dict[str, Any] = field(default_factory=dict)
    calibrator_metadata: dict[str, Any] = field(default_factory=dict)
    model_log_path: Optional[str] = None
    model_log_sha256: Optional[str] = None
    split_manifest_path: Optional[str] = None
    split_manifest_sha256: Optional[str] = None
    source_prediction_path: Optional[str] = None
    source_prediction_sha256: Optional[str] = None
    inclusion_status: str = "pending"
    canonical: bool = False
    issues: list[str] = field(default_factory=list)

    def manifest_dict(self) -> dict[str, Any]:
        return clean_json_value(asdict(self))


def hash_bytes_with_tag(tag: str, value: bytes) -> str:
    digest = hashlib.sha256()
    digest.update(tag.encode("utf-8"))
    digest.update(b"\0")
    digest.update(value)
    return digest.hexdigest()


def canonical_array_bytes(array: np.ndarray) -> bytes:
    value = np.asarray(array)
    if value.dtype.kind in "biu":
        return np.ascontiguousarray(value.astype("<i8", copy=False)).tobytes()
    if value.dtype.kind == "f":
        return np.ascontiguousarray(value.astype("<f8", copy=False)).tobytes()
    normalized = [scalar_text(item) for item in value.reshape(-1)]
    return json.dumps(normalized, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def combined_sha256(parts: Sequence[tuple[str, bytes]]) -> str:
    digest = hashlib.sha256()
    for name, value in parts:
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(str(len(value)).encode("ascii"))
        digest.update(b"\0")
        digest.update(value)
        digest.update(b"\0")
    return digest.hexdigest()


def parse_embedded_json(value: Any) -> dict[str, Any]:
    text = scalar_text(value)
    if not text:
        return {}
    try:
        parsed = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return {"raw_value": text}
    return parsed if isinstance(parsed, dict) else {"value": parsed}


def load_model_logs(
    paths: Sequence[Path], project_root: Path, hash_records: dict[Path, dict[str, Any]]
) -> dict[tuple[str, str], dict[str, Any]]:
    candidates: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for path in paths:
        if path.name != "model_log.json":
            continue
        try:
            payload = read_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict):
            continue
        dataset = normalize_name(payload.get("dataset_slug") or payload.get("dataset_name"))
        model = normalize_name(payload.get("model_name") or payload.get("model"))
        if not dataset or not model:
            continue
        entry = {
            "payload": payload,
            "path": str(path.resolve()),
            "relative_path": relative_path(path, project_root),
            "sha256": hash_records[path.resolve()]["sha256"],
        }
        candidates[(dataset, model)].append(entry)
    selected: dict[tuple[str, str], dict[str, Any]] = {}
    for key, entries in candidates.items():
        entries.sort(
            key=lambda item: (
                0 if "/exp/task_02/" in item["path"].replace("\\", "/") else 1,
                natural_key(item["relative_path"]),
            )
        )
        selected[key] = entries[0]
    return selected


def load_split_manifests(
    paths: Sequence[Path], project_root: Path, hash_records: dict[Path, dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    candidates: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for path in paths:
        if path.name != "splits.json":
            continue
        try:
            payload = read_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict):
            continue
        split_keys = {normalize_split(key) for key in payload}
        if not {"calibration", "test"}.issubset(split_keys):
            continue
        dataset = normalize_name(path.parent.name)
        entry = {
            "payload": payload,
            "path": str(path.resolve()),
            "relative_path": relative_path(path, project_root),
            "sha256": hash_records[path.resolve()]["sha256"],
        }
        candidates[dataset].append(entry)
    selected: dict[str, dict[str, Any]] = {}
    for dataset, entries in candidates.items():
        semantic: dict[str, list[str]] = {}
        for entry in entries:
            normalized = {
                normalize_split(key) or str(key): [scalar_text(value) for value in values]
                for key, values in entry["payload"].items()
                if isinstance(values, list)
            }
            signature = hashlib.sha256(
                json.dumps(normalized, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest()
            semantic.setdefault(signature, []).append(entry["relative_path"])
        entries.sort(
            key=lambda item: (
                0 if "/exp/task_01/" in item["path"].replace("\\", "/") else 1,
                natural_key(item["relative_path"]),
            )
        )
        chosen = entries[0]
        chosen["equivalent_manifest_count"] = len(entries)
        chosen["semantic_variants"] = semantic
        selected[dataset] = chosen
    return selected


def load_dataset_metadata(paths: Sequence[Path], project_root: Path) -> dict[str, dict[str, Any]]:
    selected: dict[str, dict[str, Any]] = {}
    for path in paths:
        if path.name != "metadata.json":
            continue
        normalized_path = path.as_posix()
        if "/exp/task_01/datasets/" not in normalized_path:
            continue
        try:
            payload = read_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict):
            continue
        dataset = normalize_name(
            payload.get("dataset_slug") or payload.get("dataset_name") or payload.get("name") or path.parent.name
        )
        if dataset:
            selected[dataset] = {
                "payload": payload,
                "path": str(path.resolve()),
                "relative_path": relative_path(path, project_root),
            }
    return selected


def get_split_membership(payload: dict[str, Any], split: str) -> Optional[np.ndarray]:
    for key, values in payload.items():
        if normalize_split(key) == split and isinstance(values, list):
            return normalize_vector(np.asarray(values))
    return None


def arrays_match(left: np.ndarray, right: np.ndarray) -> bool:
    left_value = normalize_vector(left)
    right_value = normalize_vector(right)
    if left_value.shape != right_value.shape:
        return False
    if left_value.dtype.kind in "iufb" and right_value.dtype.kind in "iufb":
        try:
            return bool(np.array_equal(left_value.astype(np.float64), right_value.astype(np.float64)))
        except (TypeError, ValueError):
            pass
    return [scalar_text(item) for item in left_value] == [scalar_text(item) for item in right_value]


def make_run_key(
    dataset: Optional[str],
    model: Optional[str],
    split: Optional[str],
    method: Optional[str],
    seed: Optional[int],
    fold: Optional[int],
) -> tuple[Optional[str], Optional[str]]:
    if not dataset or not model or not split or not method:
        return None, None
    split_parts = [split, f"seed={seed}" if seed is not None else "seed=unknown"]
    if fold is not None:
        split_parts.append(f"fold={fold}")
    split_identifier = "|".join(split_parts)
    return f"{dataset}|{model}|{split_identifier}|{method}", split_identifier


def build_prediction_record(
    path: Path,
    project_root: Path,
    hash_record: dict[str, Any],
    model_logs: dict[tuple[str, str], dict[str, Any]],
    split_manifests: dict[str, dict[str, Any]],
) -> tuple[PredictionRecord, Optional[dict[str, np.ndarray]]]:
    path_meta = infer_path_metadata(path)
    record = PredictionRecord(
        source_path=str(path.resolve()),
        project_relative_path=relative_path(path, project_root),
        sha256=hash_record["sha256"],
        size_bytes=hash_record["size_bytes"],
        modified_at=hash_record["modified_at"],
        file_format=path.suffix.lower().lstrip("."),
    )
    try:
        arrays, artifact_meta = inspect_prediction(path)
    except Exception as exc:
        record.inclusion_status = "excluded_invalid"
        record.issues.append(f"artifact_read_error: {type(exc).__name__}: {exc}")
        return record, None

    dataset = normalize_name(artifact_meta.get("dataset_slug") or path_meta.get("dataset_slug")) or None
    model = normalize_name(artifact_meta.get("model_name") or path_meta.get("model_name")) or None
    split = normalize_split(artifact_meta.get("split") or path_meta.get("split"))
    method = normalize_method(artifact_meta.get("calibration_method") or path_meta.get("calibration_method"))
    if method is None and path_meta.get("calibration_method") is None and "/predictions/" in path.as_posix():
        method = "raw"

    log_entry = model_logs.get((dataset or "", model or ""))
    log_payload = log_entry["payload"] if log_entry else {}
    dataset = dataset or normalize_name(log_payload.get("dataset_slug")) or None
    model = model or normalize_name(log_payload.get("model_name")) or None
    seed = optional_int(artifact_meta.get("seed") or path_meta.get("seed") or log_payload.get("random_seed"))
    fold = optional_int(artifact_meta.get("fold") or path_meta.get("fold"))
    run_key, split_identifier = make_run_key(dataset, model, split, method, seed, fold)

    record.dataset_slug = dataset
    record.data_id = optional_int(log_payload.get("data_id"))
    record.model_name = model
    record.model_family = MODEL_FAMILY.get(model or "", "other" if model else None)
    record.split = split
    record.split_seed = seed
    record.fold = fold
    record.split_identifier = split_identifier
    record.calibration_method = method
    record.run_key = run_key
    record.identifier_field = artifact_meta.get("identifier_field")
    record.label_field = artifact_meta.get("label_field")
    record.probability_field = artifact_meta.get("probability_field")
    record.probability_columns = [str(item) for item in artifact_meta.get("probability_columns", [])]
    record.schema = {
        "format": artifact_meta.get("format", record.file_format),
        "fields": artifact_meta.get("fields", {}),
    }

    if log_entry:
        record.model_log_path = log_entry["path"]
        record.model_log_sha256 = log_entry["sha256"]
        record.model_metadata = {
            key: log_payload.get(key)
            for key in (
                "model_name",
                "model_template",
                "random_seed",
                "data_id",
                "dataset_slug",
                "target",
                "class_names",
                "n_train",
                "n_calibration",
                "n_test",
            )
            if key in log_payload
        }
    if method == "raw":
        record.calibrator_metadata = {"method": "raw", "fitted_calibrator": False}
    else:
        summary = parse_embedded_json(artifact_meta.get("calibrator_summary"))
        record.calibrator_metadata = {
            "method": method,
            "fitted_calibrator": True,
            "summary": summary,
            "source_task": artifact_meta.get("source_task"),
            "declared_source_path": artifact_meta.get("source_path"),
        }

    sample_ids = arrays.get("sample_ids")
    true_labels = arrays.get("true_labels")
    probabilities = arrays.get("probabilities")
    class_names = [str(item) for item in arrays.get("class_names", []) if scalar_text(item) is not None]
    if not class_names and isinstance(log_payload.get("class_names"), list):
        class_names = [str(item) for item in log_payload["class_names"]]
    record.class_names = class_names

    if sample_ids is None:
        record.issues.append("missing_sample_identifiers")
    if true_labels is None:
        record.issues.append("missing_true_labels")
    if probabilities is None:
        record.issues.append("missing_class_probabilities")
    for name, value in (
        ("dataset_slug", dataset),
        ("model_name", model),
        ("split", split),
        ("calibration_method", method),
        ("split_seed", seed),
    ):
        if value is None:
            record.issues.append(f"missing_{name}")
    if not record.model_metadata:
        record.issues.append("missing_model_metadata")
    if not record.calibrator_metadata:
        record.issues.append("missing_calibrator_metadata")
    if sample_ids is None or true_labels is None or probabilities is None:
        record.inclusion_status = "excluded_invalid"
        return record, None

    sample_ids = normalize_vector(sample_ids)
    true_labels = normalize_vector(true_labels)
    probabilities = np.asarray(probabilities)
    if sample_ids.ndim != 1:
        record.issues.append(f"sample_identifiers_not_1d:{list(sample_ids.shape)}")
    if true_labels.ndim != 1:
        record.issues.append(f"true_labels_not_1d:{list(true_labels.shape)}")
    if probabilities.ndim != 2:
        record.issues.append(f"probabilities_not_2d:{list(probabilities.shape)}")
    if probabilities.ndim != 2 or sample_ids.ndim != 1 or true_labels.ndim != 1:
        record.inclusion_status = "excluded_invalid"
        return record, None

    n_samples, n_classes = probabilities.shape
    record.n_samples = int(n_samples)
    record.n_classes = int(n_classes)
    if len(sample_ids) != n_samples or len(true_labels) != n_samples:
        record.issues.append(
            f"row_count_mismatch:ids={len(sample_ids)},labels={len(true_labels)},probabilities={n_samples}"
        )
    if n_samples == 0:
        record.issues.append("empty_prediction_artifact")
    if n_classes < 2:
        record.issues.append(f"insufficient_probability_classes:{n_classes}")
    try:
        probabilities = probabilities.astype(np.float64, copy=False)
    except (TypeError, ValueError) as exc:
        record.issues.append(f"non_numeric_probabilities:{exc}")
        record.inclusion_status = "excluded_invalid"
        return record, None
    if not np.isfinite(probabilities).all():
        record.issues.append("non_finite_probabilities")
    if probabilities.size:
        record.probability_min = float(np.nanmin(probabilities))
        record.probability_max = float(np.nanmax(probabilities))
        row_error = np.abs(probabilities.sum(axis=1) - 1.0)
        record.maximum_row_sum_error = float(np.nanmax(row_error))
        if record.probability_min < -PROBABILITY_TOLERANCE:
            record.issues.append(f"probabilities_below_zero:{record.probability_min:.12g}")
        if record.probability_max > 1.0 + PROBABILITY_TOLERANCE:
            record.issues.append(f"probabilities_above_one:{record.probability_max:.12g}")
        if record.maximum_row_sum_error > PROBABILITY_TOLERANCE:
            record.issues.append(f"probability_rows_not_normalized:{record.maximum_row_sum_error:.12g}")
    normalized_ids = [scalar_text(item) for item in sample_ids]
    if any(item is None for item in normalized_ids):
        record.issues.append("null_sample_identifier")
    elif len(set(normalized_ids)) != len(normalized_ids):
        record.issues.append("duplicate_sample_identifier")
    normalized_labels = [scalar_text(item) for item in true_labels]
    if any(item is None for item in normalized_labels):
        record.issues.append("null_true_label")
    if class_names and len(class_names) != n_classes:
        record.issues.append(f"class_name_count_mismatch:names={len(class_names)},probabilities={n_classes}")
    if not class_names:
        record.issues.append("missing_class_names")

    split_entry = split_manifests.get(dataset or "")
    if split_entry and split:
        expected_membership = get_split_membership(split_entry["payload"], split)
        record.split_manifest_path = split_entry["path"]
        record.split_manifest_sha256 = split_entry["sha256"]
        if expected_membership is None:
            record.issues.append(f"split_membership_missing_from_manifest:{split}")
        elif not arrays_match(sample_ids, expected_membership):
            record.issues.append(
                f"split_membership_mismatch:artifact_rows={len(sample_ids)},manifest_rows={len(expected_membership)}"
            )
    else:
        record.issues.append("missing_split_manifest")

    if len(sample_ids) == n_samples and len(true_labels) == n_samples:
        id_bytes = canonical_array_bytes(sample_ids)
        label_bytes = canonical_array_bytes(true_labels)
        probability_bytes = canonical_array_bytes(probabilities)
        class_bytes = json.dumps(class_names, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        record.sample_label_sha256 = combined_sha256([("sample_ids", id_bytes), ("true_labels", label_bytes)])
        record.probability_sha256 = hash_bytes_with_tag("probabilities_float64", probability_bytes)
        record.semantic_sha256 = combined_sha256(
            [
                ("sample_ids", id_bytes),
                ("true_labels", label_bytes),
                ("probabilities_float64", probability_bytes),
                ("class_names", class_bytes),
            ]
        )

    record.schema["normalized"] = {
        "sample_identifiers": {"shape": [int(len(sample_ids))], "canonical_type": "scalar_vector"},
        "true_labels": {"shape": [int(len(true_labels))], "canonical_type": "scalar_vector"},
        "class_probabilities": {
            "shape": [int(n_samples), int(n_classes)],
            "canonical_type": "float64_matrix",
        },
        "class_names": {"shape": [int(len(class_names))], "canonical_type": "string_vector"},
    }
    if record.issues:
        record.inclusion_status = "excluded_invalid"
        return record, {"sample_ids": sample_ids, "true_labels": true_labels, "probabilities": probabilities}
    record.inclusion_status = "validated_candidate"
    return record, {"sample_ids": sample_ids, "true_labels": true_labels, "probabilities": probabilities}


def choose_canonical(records: Sequence[PredictionRecord]) -> PredictionRecord:
    format_rank = {"npz": 0, "parquet": 1, "csv": 2, "json": 3, "jsonl": 4, "npy": 5}
    return sorted(
        records,
        key=lambda item: (
            format_rank.get(item.file_format, 99),
            item.size_bytes,
            natural_key(item.project_relative_path),
        ),
    )[0]


def resolve_prediction_records(
    records: list[PredictionRecord], arrays_by_path: dict[str, dict[str, np.ndarray]]
) -> list[dict[str, Any]]:
    fatal: list[dict[str, Any]] = []
    valid = [
        record
        for record in records
        if record.inclusion_status == "validated_candidate" and record.run_key and record.semantic_sha256
    ]
    grouped: dict[str, list[PredictionRecord]] = defaultdict(list)
    for record in valid:
        grouped[record.run_key or ""].append(record)

    for run_key, members in sorted(grouped.items()):
        semantic_groups: dict[str, list[PredictionRecord]] = defaultdict(list)
        for member in members:
            semantic_groups[member.semantic_sha256 or ""].append(member)
        if len(semantic_groups) != 1:
            paths = [member.project_relative_path for member in members]
            for member in members:
                member.inclusion_status = "excluded_conflicting_duplicate"
                member.issues.append("same_run_key_has_different_prediction_contents")
            fatal.append({"type": "conflicting_run_key", "run_key": run_key, "paths": paths})
            continue
        canonical = choose_canonical(members)
        canonical.canonical = True
        canonical.inclusion_status = "retained"
        for member in members:
            if member is canonical:
                continue
            member.inclusion_status = "equivalent_mirror"
            member.issues.append(f"byte_distinct_semantic_mirror_of:{canonical.project_relative_path}")

    retained = [record for record in records if record.inclusion_status == "retained"]
    identity_groups: dict[tuple[str, str], list[PredictionRecord]] = defaultdict(list)
    for record in retained:
        identity_groups[(record.dataset_slug or "", record.split_identifier or "")].append(record)
    for (dataset, split_identifier), members in sorted(identity_groups.items()):
        identity_hashes = {member.sample_label_sha256 for member in members}
        if len(identity_hashes) > 1:
            paths = [member.project_relative_path for member in members]
            for member in members:
                member.inclusion_status = "excluded_alignment_conflict"
                member.canonical = False
                member.issues.append("sample_or_label_alignment_differs_across_models_or_methods")
            fatal.append(
                {
                    "type": "sample_label_alignment_conflict",
                    "dataset_slug": dataset,
                    "split_identifier": split_identifier,
                    "paths": paths,
                }
            )

    retained = [record for record in records if record.inclusion_status == "retained"]
    raw_lookup = {
        (record.dataset_slug, record.model_name, record.split_identifier): record
        for record in retained
        if record.calibration_method == "raw"
    }
    for record in retained:
        if record.calibration_method == "raw":
            continue
        source = raw_lookup.get((record.dataset_slug, record.model_name, record.split_identifier))
        if source is None:
            record.inclusion_status = "excluded_missing_source"
            record.canonical = False
            record.issues.append("missing_retained_raw_source_prediction")
            fatal.append({"type": "missing_raw_source", "run_key": record.run_key})
            continue
        record.source_prediction_path = source.source_path
        record.source_prediction_sha256 = source.sha256
        if record.sample_label_sha256 != source.sample_label_sha256:
            record.inclusion_status = "excluded_source_alignment_conflict"
            record.canonical = False
            record.issues.append("calibrated_artifact_does_not_align_with_raw_source")
            fatal.append({"type": "calibrated_source_alignment_conflict", "run_key": record.run_key})

    invalid = [record for record in records if record.inclusion_status == "excluded_invalid"]
    for record in invalid:
        fatal.append(
            {
                "type": "invalid_prediction_artifact",
                "path": record.project_relative_path,
                "run_key": record.run_key,
                "issues": record.issues,
            }
        )
    return fatal


def artifact_role(path: Path, is_prediction: bool) -> str:
    normalized = path.as_posix().lower()
    if is_prediction:
        return "prediction_artifact"
    if path.name == "model_log.json":
        return "model_metadata"
    if path.name == "splits.json" or path.name.endswith("_indices.csv"):
        return "split_membership"
    if path.name == "metadata.json" and "/datasets/" in normalized:
        return "dataset_metadata"
    if "/writing/paper/tables/" in normalized:
        return "manuscript_table"
    if "/writing/paper/figures/" in normalized:
        return "manuscript_figure"
    if "/writing/paper/" in normalized and path.suffix.lower() in {".tex", ".bib", ".pdf"}:
        return "manuscript_source"
    if "selection" in path.name.lower() or (
        path.name == "results.json" and "/exp/task_01/" in normalized
    ):
        return "candidate_selection_log"
    if path.name == "generate_figures.py":
        return "figure_generator"
    if path.suffix.lower() in {".yaml", ".yml", ".toml", ".ini", ".json"}:
        return "configuration_or_report_metadata"
    if path.suffix.lower() in {".csv", ".parquet"}:
        return "derived_table_or_metric"
    return "other_input"


def inventory_dataframe(
    paths: Sequence[Path],
    project_root: Path,
    hash_records: dict[Path, dict[str, Any]],
    prediction_records: Sequence[PredictionRecord],
    extra_inputs: Sequence[Path],
) -> pd.DataFrame:
    prediction_lookup = {Path(record.source_path).resolve(): record for record in prediction_records}
    all_paths = sorted(set(path.resolve() for path in [*paths, *extra_inputs]), key=lambda item: item.as_posix())
    rows: list[dict[str, Any]] = []
    for path in all_paths:
        if path not in hash_records:
            hash_records[path] = stat_record(path)
        hashed = hash_records[path]
        prediction = prediction_lookup.get(path)
        is_prediction = prediction is not None
        rows.append(
            {
                "source_path": str(path),
                "project_relative_path": relative_path(path, project_root),
                "artifact_role": artifact_role(path, is_prediction),
                "extension": path.suffix.lower(),
                "size_bytes": hashed["size_bytes"],
                "modified_at": hashed["modified_at"],
                "sha256": hashed["sha256"],
                "is_prediction_artifact": is_prediction,
                "run_key": prediction.run_key if prediction else None,
                "dataset_slug": prediction.dataset_slug if prediction else None,
                "model_name": prediction.model_name if prediction else None,
                "split_identifier": prediction.split_identifier if prediction else None,
                "calibration_method": prediction.calibration_method if prediction else None,
                "inclusion_status": prediction.inclusion_status if prediction else "input_hashed",
                "canonical": prediction.canonical if prediction else False,
                "semantic_sha256": prediction.semantic_sha256 if prediction else None,
                "issues": json.dumps(prediction.issues, ensure_ascii=False) if prediction else "[]",
            }
        )
    columns = [
        "source_path",
        "project_relative_path",
        "artifact_role",
        "extension",
        "size_bytes",
        "modified_at",
        "sha256",
        "is_prediction_artifact",
        "run_key",
        "dataset_slug",
        "model_name",
        "split_identifier",
        "calibration_method",
        "inclusion_status",
        "canonical",
        "semantic_sha256",
        "issues",
    ]
    return pd.DataFrame(rows, columns=columns)


def locate_selection_log(paths: Sequence[Path]) -> tuple[Optional[Path], Optional[dict[str, Any]]]:
    candidates: list[tuple[int, Path, dict[str, Any]]] = []
    for path in paths:
        if path.suffix.lower() != ".json":
            continue
        if path.name not in {"results.json", "selection_log.json", "candidate_selection.json"}:
            continue
        try:
            payload = read_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict):
            continue
        keys = set(payload)
        score = int("selected_dataset_ids" in keys) * 3 + int("datasets" in keys) * 2 + int("errors" in keys) * 2
        if score:
            normalized = path.as_posix()
            if "/exp/task_01/" in normalized:
                score += 10
            candidates.append((score, path, payload))
    if not candidates:
        return None, None
    candidates.sort(key=lambda item: (-item[0], natural_key(item[1].as_posix())))
    return candidates[0][1].resolve(), candidates[0][2]


def cached_description_paths(cache_root: Path) -> dict[int, Path]:
    output: dict[int, Path] = {}
    description_dir = cache_root / "api" / "v1" / "json" / "data"
    if not description_dir.is_dir():
        return output
    for path in description_dir.glob("*.gz"):
        try:
            data_id = int(path.stem)
        except ValueError:
            continue
        output[data_id] = path.resolve()
    return output


def cached_name_to_id(cache_root: Path, dataset_name: str) -> Optional[int]:
    path = (
        cache_root
        / "api"
        / "v1"
        / "json"
        / "data"
        / "list"
        / "data_name"
        / dataset_name
        / "limit"
        / "2"
        / "status"
        / "active"
        / ".gz"
    )
    if not path.is_file():
        return None
    try:
        payload = read_cached_json(path)
    except (OSError, json.JSONDecodeError):
        return None
    candidates: list[Any] = []
    if isinstance(payload, dict):
        data = payload.get("data")
        if isinstance(data, dict):
            candidates = data.get("dataset", [])
        elif isinstance(data, list):
            candidates = data
    if isinstance(candidates, dict):
        candidates = [candidates]
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        data_id = optional_int(candidate.get("did") or candidate.get("id"))
        if data_id is not None:
            return data_id
    return None


def openml_description(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    value = payload.get("data_set_description", payload)
    return value if isinstance(value, dict) else {}


def openml_qualities(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    container = payload.get("data_qualities", payload)
    records = container.get("quality", []) if isinstance(container, dict) else []
    if isinstance(records, dict):
        records = [records]
    output: dict[str, Any] = {}
    for record in records:
        if isinstance(record, dict) and scalar_text(record.get("name")):
            output[str(record["name"])] = record.get("value")
    return output


def quality_number(qualities: dict[str, Any], *names: str) -> Optional[float]:
    lookup = {key.lower(): value for key, value in qualities.items()}
    for name in names:
        if name.lower() in lookup:
            value = optional_float(lookup[name.lower()])
            if value is not None:
                return value
    return None


def first_dict_value(payload: dict[str, Any], names: Sequence[str]) -> Any:
    lookup = {str(key).lower(): value for key, value in payload.items()}
    for name in names:
        if name.lower() in lookup and lookup[name.lower()] is not None:
            return lookup[name.lower()]
    return None


def build_openml_reproducibility(
    paths: Sequence[Path],
    project_root: Path,
    dataset_metadata: dict[str, dict[str, Any]],
    hash_records: dict[Path, dict[str, Any]],
) -> tuple[pd.DataFrame, list[Path], dict[str, Any]]:
    selection_path, selection = locate_selection_log(paths)
    rows_to_process: list[dict[str, Any]] = []
    selection = selection or {}
    selected_entries = selection.get("datasets", []) if isinstance(selection.get("datasets", []), list) else []
    errors = selection.get("errors", []) if isinstance(selection.get("errors", []), list) else []
    for entry in selected_entries:
        if isinstance(entry, dict):
            rows_to_process.append({"included": True, "selection": entry})
    for entry in errors:
        if isinstance(entry, dict):
            rows_to_process.append({"included": False, "selection": entry})

    cache_root = Path.home() / "scikit_learn_data" / "openml" / "openml.org"
    descriptions = cached_description_paths(cache_root)
    extra_inputs: list[Path] = []
    output_rows: list[dict[str, Any]] = []
    for item in rows_to_process:
        entry = item["selection"]
        included = bool(item["included"])
        dataset_slug = normalize_name(entry.get("dataset_slug")) if included else normalize_name(entry.get("dataset"))
        project_meta_entry = dataset_metadata.get(dataset_slug)
        project_meta = project_meta_entry["payload"] if project_meta_entry else {}
        data_id = optional_int(entry.get("data_id") or project_meta.get("data_id"))
        dataset_name = scalar_text(project_meta.get("dataset_name"))
        if not dataset_name:
            dataset_name = scalar_text(entry.get("dataset")) or re.sub(r"^\d+[-_]", "", dataset_slug)
        if data_id is None and dataset_name:
            data_id = cached_name_to_id(cache_root, dataset_name)

        description_path = descriptions.get(data_id) if data_id is not None else None
        qualities_path = (
            cache_root / "api" / "v1" / "json" / "data" / "qualities" / f"{data_id}.gz"
            if data_id is not None
            else None
        )
        description: dict[str, Any] = {}
        qualities: dict[str, Any] = {}
        for cached_path, destination in ((description_path, "description"), (qualities_path, "qualities")):
            if cached_path is None or not cached_path.is_file():
                continue
            resolved = cached_path.resolve()
            extra_inputs.append(resolved)
            if resolved not in hash_records:
                hash_records[resolved] = stat_record(resolved)
            try:
                cached_payload = read_cached_json(resolved)
                if destination == "description":
                    description = openml_description(cached_payload)
                else:
                    qualities = openml_qualities(cached_payload)
            except (OSError, json.JSONDecodeError):
                pass

        if project_meta_entry:
            meta_path = Path(project_meta_entry["path"]).resolve()
            if meta_path not in extra_inputs:
                extra_inputs.append(meta_path)
        rows = optional_int(
            first_dict_value(project_meta, ("n_rows",))
            or quality_number(qualities, "NumberOfInstances")
            or entry.get("n_rows")
        )
        features = optional_int(
            first_dict_value(project_meta, ("n_features_used", "predictive_feature_count_metadata"))
        )
        if features is None:
            raw_features = quality_number(qualities, "NumberOfFeatures")
            features = max(int(raw_features) - 1, 0) if raw_features is not None else None
        classes = optional_int(
            first_dict_value(project_meta, ("n_classes",))
            or quality_number(qualities, "NumberOfClasses")
            or entry.get("n_classes")
        )
        minimum_count = optional_int(quality_number(qualities, "MinorityClassSize"))
        minimum_frequency = None
        if minimum_count is not None and rows:
            minimum_frequency = minimum_count / rows
        if minimum_frequency is None:
            percentage = quality_number(qualities, "MinorityClassPercentage")
            minimum_frequency = percentage / 100.0 if percentage is not None else None
        missing_values = optional_int(
            first_dict_value(project_meta.get("quality_stats", {}), ("n_missing_values",))
            if isinstance(project_meta.get("quality_stats"), dict)
            else None
        )
        if missing_values is None:
            missing_values = optional_int(quality_number(qualities, "NumberOfMissingValues"))
        missing_fraction = optional_float(
            first_dict_value(project_meta.get("quality_stats", {}), ("missing_fraction",))
            if isinstance(project_meta.get("quality_stats"), dict)
            else None
        )
        if missing_fraction is None:
            percentage = quality_number(qualities, "PercentageOfMissingValues")
            missing_fraction = percentage / 100.0 if percentage is not None else None
        calibration_size = optional_int(
            project_meta.get("split_sizes", {}).get("calibration")
            if isinstance(project_meta.get("split_sizes"), dict)
            else None
        )
        if calibration_size is None and isinstance(entry.get("split_sizes"), dict):
            calibration_size = optional_int(entry["split_sizes"].get("calibration"))
        target = scalar_text(
            first_dict_value(project_meta, ("target_name", "target"))
            or first_dict_value(description, ("default_target_attribute",))
        )
        version = optional_int(first_dict_value(project_meta, ("version",)) or description.get("version"))
        retrieval_source = description_path if description_path and description_path.is_file() else qualities_path
        retrieval_date = None
        if retrieval_source and retrieval_source.is_file():
            retrieval_date = datetime.fromtimestamp(
                retrieval_source.stat().st_mtime, timezone.utc
            ).date().isoformat()
        reason = "selected_and_split_successfully"
        status = "included"
        if not included:
            status = "excluded"
            stage = scalar_text(entry.get("stage")) or "unknown_stage"
            error = scalar_text(entry.get("error")) or "unspecified exclusion"
            reason = f"{stage}: {error}"
        completeness_values = [
            data_id,
            version,
            retrieval_date,
            target,
            rows,
            features,
            classes,
            minimum_count,
            minimum_frequency,
            missing_fraction,
        ]
        metadata_complete = all(value is not None and value != "" for value in completeness_values)
        unavailable_fields = [
            name
            for name, value in zip(
                (
                    "data_id",
                    "version",
                    "retrieval_date",
                    "target",
                    "rows",
                    "features",
                    "classes",
                    "minimum_class_count",
                    "minimum_class_frequency",
                    "missing_fraction",
                ),
                completeness_values,
            )
            if value is None or value == ""
        ]
        output_rows.append(
            {
                "data_id": data_id,
                "dataset_name": dataset_name,
                "dataset_slug": dataset_slug,
                "version": version,
                "retrieval_date": retrieval_date,
                "target": target,
                "rows": rows,
                "features": features,
                "classes": classes,
                "minimum_class_count": minimum_count,
                "minimum_class_frequency": minimum_frequency,
                "missing_values": missing_values,
                "missing_fraction": missing_fraction,
                "calibration_size": calibration_size,
                "inclusion_status": status,
                "inclusion_or_exclusion_reason": reason,
                "metadata_complete": metadata_complete,
                "unavailable_cached_fields": ";".join(unavailable_fields),
                "project_metadata_path": project_meta_entry["path"] if project_meta_entry else None,
                "project_metadata_sha256": (
                    hash_records[Path(project_meta_entry["path"]).resolve()]["sha256"]
                    if project_meta_entry and Path(project_meta_entry["path"]).resolve() in hash_records
                    else None
                ),
                "cached_description_path": str(description_path.resolve())
                if description_path and description_path.is_file()
                else None,
                "cached_description_sha256": (
                    hash_records[description_path.resolve()]["sha256"]
                    if description_path and description_path.is_file()
                    else None
                ),
                "cached_qualities_path": str(qualities_path.resolve())
                if qualities_path and qualities_path.is_file()
                else None,
                "cached_qualities_sha256": (
                    hash_records[qualities_path.resolve()]["sha256"]
                    if qualities_path and qualities_path.is_file()
                    else None
                ),
                "selection_log_path": str(selection_path) if selection_path else None,
                "selection_log_sha256": (
                    hash_records[selection_path]["sha256"]
                    if selection_path and selection_path in hash_records
                    else None
                ),
            }
        )
    columns = [
        "data_id",
        "dataset_name",
        "dataset_slug",
        "version",
        "retrieval_date",
        "target",
        "rows",
        "features",
        "classes",
        "minimum_class_count",
        "minimum_class_frequency",
        "missing_values",
        "missing_fraction",
        "calibration_size",
        "inclusion_status",
        "inclusion_or_exclusion_reason",
        "metadata_complete",
        "unavailable_cached_fields",
        "project_metadata_path",
        "project_metadata_sha256",
        "cached_description_path",
        "cached_description_sha256",
        "cached_qualities_path",
        "cached_qualities_sha256",
        "selection_log_path",
        "selection_log_sha256",
    ]
    frame = pd.DataFrame(output_rows, columns=columns)
    if not frame.empty:
        frame = frame.sort_values(
            ["inclusion_status", "data_id", "dataset_name"], na_position="last", kind="stable"
        ).reset_index(drop=True)
    diagnostics = {
        "selection_log_path": str(selection_path) if selection_path else None,
        "selection_log_found": selection_path is not None,
        "candidate_count": len(frame),
        "included_count": int((frame["inclusion_status"] == "included").sum()) if not frame.empty else 0,
        "excluded_count": int((frame["inclusion_status"] == "excluded").sum()) if not frame.empty else 0,
        "metadata_complete_count": int(frame["metadata_complete"].sum()) if not frame.empty else 0,
        "metadata_incomplete_candidates": (
            frame.loc[~frame["metadata_complete"], "dataset_name"].astype(str).tolist() if not frame.empty else []
        ),
        "network_access_performed": False,
    }
    return frame, sorted(set(extra_inputs), key=lambda item: item.as_posix()), diagnostics