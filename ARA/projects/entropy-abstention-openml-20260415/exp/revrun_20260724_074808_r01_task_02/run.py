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
import hashlib
import importlib.metadata as importlib_metadata
import importlib.util
import inspect
import itertools
import json
import math
import os
import pwd
import re
import sys
import time
import traceback
import warnings
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Optional, Sequence


def _prepare_package_path() -> None:
    if importlib.util.find_spec("numpy") is not None and importlib.util.find_spec("pandas") is not None:
        return
    version = f"python{sys.version_info.major}.{sys.version_info.minor}"
    account_home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    candidates = [
        Path.home() / ".local" / "lib" / version / "site-packages",
        Path.home() / ".ara_venv" / "lib" / version / "site-packages",
        account_home / ".local" / "lib" / version / "site-packages",
        account_home / ".ara_venv" / "lib" / version / "site-packages",
    ]
    for candidate in candidates:
        if (candidate / "numpy").is_dir() and (candidate / "pandas").is_dir():
            sys.path.insert(0, str(candidate))
            return


os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
_prepare_package_path()

try:
    import numpy as np
    import pandas as pd
    from scipy.optimize import minimize
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import average_precision_score, roc_auc_score
    from sklearn.model_selection import StratifiedKFold
    from sklearn.preprocessing import StandardScaler
except ImportError as exc:
    raise SystemExit(f"Required local package is unavailable: {exc}") from exc


SCRIPT_DIR = Path(__file__).resolve().parent
REMEDIATION_DIR = SCRIPT_DIR / "remediation"
RESULTS_PATH = SCRIPT_DIR / "results.json"
RESEARCH_SEED_PATH = SCRIPT_DIR / "research_seed.json"
RESEARCH_SEEDS_PATH = SCRIPT_DIR / "research_seeds.json"
RANDOM_SEED = 20260724
MAX_WORKERS = 3
EPS = 1e-12
METRIC_TOLERANCE = 1e-12
PROBABILITY_TOLERANCE = 1e-7
COVERAGE_GRID = (0.50, 0.60, 0.70, 0.80, 0.90, 0.95)
CALIBRATION_FRACTIONS = (1.0, 0.5)
ODIR_GRID = (
    (1e-4, 1e-4),
    (1e-4, 1e-2),
    (1e-2, 1e-4),
    (1e-2, 1e-2),
)
ODIR_CV_FOLDS = 3
ODIR_CV_MAX_ITER = 75
ODIR_FINAL_MAX_ITER = 150
SCORE_NAMES = ("entropy", "max_probability", "margin")
PRINT_ENABLED = True
ORIGINAL_PRINT = builtins.print

IDENTIFIER_ALIASES = (
    "row_index",
    "sample_id",
    "sample_ids",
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
PATH_ALIASES = ("source_path", "artifact_path", "path", "file_path", "prediction_path")
DATASET_ALIASES = ("dataset_slug", "dataset", "dataset_name", "data_name")
MODEL_ALIASES = ("model_name", "model", "estimator", "classifier")
METHOD_ALIASES = ("calibration_method", "method", "calibrator", "probability_variant")
SPLIT_ALIASES = ("split", "split_name", "partition", "membership", "set")
SEED_ALIASES = ("split_seed", "seed", "random_seed", "data_seed")
FOLD_ALIASES = ("fold", "fold_id", "repeat")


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


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def json_clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): json_clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_clean(item) for item in value]
    if isinstance(value, np.ndarray):
        return json_clean(value.tolist())
    if isinstance(value, Path):
        return str(value)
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
        json.dumps(json_clean(payload), indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def write_csv(path: Path, frame: pd.DataFrame) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    frame.to_csv(temporary, index=False)
    temporary.replace(path)


def write_parquet(path: Path, frame: pd.DataFrame) -> None:
    if importlib.util.find_spec("pyarrow") is None and importlib.util.find_spec("fastparquet") is None:
        raise RuntimeError("Writing required parquet outputs needs pyarrow or fastparquet")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    engine = "pyarrow" if importlib.util.find_spec("pyarrow") is not None else "fastparquet"
    frame.to_parquet(temporary, index=False, engine=engine, compression="zstd")
    temporary.replace(path)


def runtime_information() -> dict[str, Any]:
    packages: dict[str, Optional[str]] = {}
    for name in ("numpy", "pandas", "scipy", "scikit-learn", "pyarrow"):
        try:
            packages[name] = importlib_metadata.version(name)
        except importlib_metadata.PackageNotFoundError:
            packages[name] = None
    return {
        "python": sys.version.split()[0],
        "packages": packages,
        "signatures": {
            "scipy.optimize.minimize": str(inspect.signature(minimize)),
            "sklearn.model_selection.StratifiedKFold": str(inspect.signature(StratifiedKFold)),
            "sklearn.linear_model.LogisticRegression": str(inspect.signature(LogisticRegression)),
            "pandas.DataFrame.to_parquet": str(inspect.signature(pd.DataFrame.to_parquet)),
        },
    }


def natural_key(value: Any) -> tuple[Any, ...]:
    return tuple(
        int(part) if part.isdigit() else part.lower()
        for part in re.split(r"(\d+)", str(value))
    )


def first_available(names: Sequence[str], available: Iterable[str]) -> Optional[str]:
    lookup = {str(name).lower(): str(name) for name in available}
    for name in names:
        if name.lower() in lookup:
            return lookup[name.lower()]
    return None


def scalar_or_none(value: Any) -> Any:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, np.generic):
        return value.item()
    return value


def normalized_name(value: Any) -> Optional[str]:
    value = scalar_or_none(value)
    if value is None:
        return None
    text = str(value).strip().lower().replace(" ", "_").replace("-", "_")
    text = re.sub(r"[^a-z0-9_.]+", "_", text)
    return re.sub(r"_+", "_", text).strip("_") or None


def normalized_method(value: Any) -> Optional[str]:
    text = normalized_name(value)
    aliases = {
        "uncalibrated": "raw",
        "none": "raw",
        "vector": "vector_scaling",
        "temperature_scaling": "temperature",
        "isotonic": "isotonic_ovr",
    }
    return aliases.get(text or "", text)


def normalized_split(value: Any) -> Optional[str]:
    value = scalar_or_none(value)
    if value is None:
        return None
    text = str(value).strip().lower()
    if "|" in text:
        text = text.split("|", 1)[0]
    if "calib" in text or "valid" in text or text in {"val", "validation"}:
        return "calibration"
    if "test" in text:
        return "test"
    return normalized_name(text)


def optional_int(value: Any) -> Optional[int]:
    value = scalar_or_none(value)
    if value is None:
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def stable_seed(text: str, base: int = RANDOM_SEED) -> int:
    digest = hashlib.sha256(f"{base}|{text}".encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "little") & 0x7FFFFFFF


def discover_project_root(script_path: Path) -> Path:
    resolved = script_path.resolve()
    for candidate in resolved.parents:
        if (candidate / "exp" / "task_02" / "outputs").is_dir():
            return candidate
    for candidate in resolved.parents:
        if (candidate / "idea" / "metadata.json").is_file() and (candidate / "exp").is_dir():
            return candidate
    raise FileNotFoundError("Could not deterministically derive the project root from the script path")


def locate_frozen_inputs(script_dir: Path, project_root: Path) -> tuple[Optional[Path], Optional[Path]]:
    task_name = script_dir.name
    paired_name = re.sub(r"_task_02$", "_task_01", task_name)
    candidates = [
        script_dir / "remediation",
        script_dir.parent / paired_name / "remediation",
        project_root / "remediation",
    ]
    for sibling in sorted(script_dir.parent.glob("*task_01"), key=lambda item: natural_key(item.name)):
        candidates.append(sibling / "remediation")
    seen: set[Path] = set()
    for directory in candidates:
        directory = directory.resolve()
        if directory in seen:
            continue
        seen.add(directory)
        manifest = directory / "frozen_run_manifest.json"
        index = directory / "remediation_input_index.parquet"
        if manifest.is_file() and index.is_file():
            return manifest, index
    return None, None


@dataclass(frozen=True)
class ArtifactRecord:
    path: Path
    dataset_slug: str
    model_name: str
    split: str
    calibration_method: str
    seed: int
    fold: Optional[int]
    expected_sha256: Optional[str] = None


@dataclass(frozen=True)
class RunGroup:
    run_id: str
    dataset_slug: str
    model_name: str
    seed: int
    fold: Optional[int]
    records: dict[tuple[str, str], ArtifactRecord]


@dataclass
class PredictionArtifact:
    sample_ids: np.ndarray
    labels: np.ndarray
    probabilities: np.ndarray
    class_names: list[str]
    path: Path


@dataclass
class LoadedRun:
    group: RunGroup
    calibration: PredictionArtifact
    test: PredictionArtifact
    method_probabilities: dict[str, np.ndarray]
    method_sources: dict[str, str]
    label_encoder: Callable[[np.ndarray], np.ndarray]


def infer_path_metadata(path: Path) -> dict[str, Any]:
    parts = list(path.parts)
    lower = [part.lower() for part in parts]
    name = path.name.lower()
    metadata: dict[str, Any] = {}
    if "calibrated_probabilities" in lower:
        idx = lower.index("calibrated_probabilities")
        if len(parts) > idx + 2:
            metadata["dataset_slug"] = parts[idx + 1]
            metadata["model_name"] = parts[idx + 2]
        stem = path.stem
        match = re.match(r"(.+)_(calibration|test)$", stem, flags=re.IGNORECASE)
        if match:
            metadata["calibration_method"] = match.group(1)
            metadata["split"] = match.group(2)
    elif "predictions" in lower:
        idx = max(index for index, part in enumerate(lower) if part == "predictions")
        if idx >= 2:
            metadata["dataset_slug"] = parts[idx - 2]
            metadata["model_name"] = parts[idx - 1]
        metadata["calibration_method"] = "raw"
        if "calibration" in name or "validation" in name:
            metadata["split"] = "calibration"
        elif "test" in name:
            metadata["split"] = "test"
    seed_match = re.search(r"(?:seed|split)[=_-]?(\d+)", path.as_posix(), flags=re.IGNORECASE)
    if seed_match:
        metadata["seed"] = int(seed_match.group(1))
    fold_match = re.search(r"fold[=_-]?(\d+)", path.as_posix(), flags=re.IGNORECASE)
    if fold_match:
        metadata["fold"] = int(fold_match.group(1))
    return metadata


def resolve_index_path(raw_path: Any, relative_path: Any, project_root: Path) -> Optional[Path]:
    candidates: list[Path] = []
    for value in (raw_path, relative_path):
        value = scalar_or_none(value)
        if value is None:
            continue
        path = Path(str(value)).expanduser()
        if path.is_absolute():
            candidates.append(path)
            parts = list(path.parts)
            if project_root.name in parts:
                idx = len(parts) - 1 - list(reversed(parts)).index(project_root.name)
                candidates.append(project_root.joinpath(*parts[idx + 1 :]))
        else:
            candidates.extend((project_root / path, SCRIPT_DIR / path))
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    return None


def records_from_frozen_index(index_path: Path, project_root: Path) -> list[ArtifactRecord]:
    frame = pd.read_parquet(index_path)
    columns = list(frame.columns)
    path_column = first_available(PATH_ALIASES, columns)
    relative_column = first_available(("project_relative_path", "relative_path"), columns)
    if path_column is None and relative_column is None:
        raise ValueError(f"Frozen input index has no artifact path column; columns={columns}")
    inclusion_column = first_available(("inclusion_status", "status"), columns)
    canonical_column = first_available(("canonical", "is_canonical"), columns)
    artifact_role_column = first_available(("artifact_role", "role"), columns)
    dataset_column = first_available(DATASET_ALIASES, columns)
    model_column = first_available(MODEL_ALIASES, columns)
    split_column = first_available(SPLIT_ALIASES, columns)
    split_identifier_column = first_available(("split_identifier",), columns)
    method_column = first_available(METHOD_ALIASES, columns)
    seed_column = first_available(SEED_ALIASES, columns)
    fold_column = first_available(FOLD_ALIASES, columns)
    hash_column = first_available(("sha256", "artifact_sha256", "file_sha256"), columns)
    records: list[ArtifactRecord] = []
    for _, row in frame.iterrows():
        if inclusion_column:
            status = str(scalar_or_none(row[inclusion_column]) or "").lower()
            if status and status not in {"retained", "included", "valid", "validated", "canonical"}:
                continue
        if canonical_column and scalar_or_none(row[canonical_column]) is False:
            continue
        if artifact_role_column:
            role = str(scalar_or_none(row[artifact_role_column]) or "").lower()
            if role and "prediction" not in role and "probabil" not in role:
                continue
        raw_path = row[path_column] if path_column else None
        relative_path = row[relative_column] if relative_column else None
        path = resolve_index_path(raw_path, relative_path, project_root)
        if path is None:
            continue
        inferred = infer_path_metadata(path)
        dataset = normalized_name(row[dataset_column]) if dataset_column else None
        model = normalized_name(row[model_column]) if model_column else None
        split_value = row[split_column] if split_column else (
            row[split_identifier_column] if split_identifier_column else None
        )
        split = normalized_split(split_value) or normalized_split(inferred.get("split"))
        method = normalized_method(row[method_column]) if method_column else None
        method = method or normalized_method(inferred.get("calibration_method"))
        seed = optional_int(row[seed_column]) if seed_column else None
        if seed is None and split_identifier_column:
            identifier = str(scalar_or_none(row[split_identifier_column]) or "")
            match = re.search(r"seed=(\d+)", identifier)
            seed = int(match.group(1)) if match else None
        seed = seed if seed is not None else optional_int(inferred.get("seed"))
        fold = optional_int(row[fold_column]) if fold_column else optional_int(inferred.get("fold"))
        expected_hash = str(row[hash_column]) if hash_column and scalar_or_none(row[hash_column]) else None
        dataset = dataset or normalized_name(inferred.get("dataset_slug"))
        model = model or normalized_name(inferred.get("model_name"))
        if not dataset or not model or split not in {"calibration", "test"} or not method:
            continue
        records.append(
            ArtifactRecord(
                path=path,
                dataset_slug=dataset,
                model_name=model,
                split=split,
                calibration_method=method,
                seed=seed if seed is not None else 42,
                fold=fold,
                expected_sha256=expected_hash,
            )
        )
    if not records:
        raise ValueError("Frozen input index yielded no usable prediction artifacts after schema-aware filtering")
    return records


def records_from_fallback(project_root: Path) -> list[ArtifactRecord]:
    records: list[ArtifactRecord] = []
    raw_root = project_root / "exp" / "task_02" / "outputs"
    calibrated_root = project_root / "exp" / "task_04" / "outputs" / "calibrated_probabilities"
    for path in sorted(raw_root.rglob("*_outputs.npz"), key=lambda item: natural_key(item.as_posix())):
        inferred = infer_path_metadata(path)
        dataset = normalized_name(inferred.get("dataset_slug"))
        model = normalized_name(inferred.get("model_name"))
        split = normalized_split(inferred.get("split"))
        if not dataset or not model or split not in {"calibration", "test"}:
            continue
        seed = 42
        log_path = path.parent.parent / "logs" / "model_log.json"
        if log_path.is_file():
            try:
                payload = json.loads(log_path.read_text(encoding="utf-8"))
                if isinstance(payload, dict):
                    seed = optional_int(payload.get("random_seed")) or seed
            except (OSError, json.JSONDecodeError):
                pass
        records.append(
            ArtifactRecord(path.resolve(), dataset, model, split, "raw", seed, None, None)
        )
    for path in sorted(calibrated_root.rglob("*.npz"), key=lambda item: natural_key(item.as_posix())):
        inferred = infer_path_metadata(path)
        dataset = normalized_name(inferred.get("dataset_slug"))
        model = normalized_name(inferred.get("model_name"))
        split = normalized_split(inferred.get("split"))
        method = normalized_method(inferred.get("calibration_method"))
        if not dataset or not model or split not in {"calibration", "test"} or not method:
            continue
        records.append(
            ArtifactRecord(path.resolve(), dataset, model, split, method, 42, None, None)
        )
    if not records:
        raise FileNotFoundError(
            "No frozen index was available and no cached task_02/task_04 probability artifacts were found"
        )
    return records


def choose_artifact(records: list[ArtifactRecord]) -> ArtifactRecord:
    suffix_rank = {".npz": 0, ".parquet": 1, ".csv": 2, ".json": 3}
    ordered = sorted(
        records,
        key=lambda record: (
            suffix_rank.get(record.path.suffix.lower(), 99),
            natural_key(record.path.as_posix()),
        ),
    )
    if len(ordered) > 1:
        hashes = {record.expected_sha256 for record in ordered if record.expected_sha256}
        if len(hashes) > 1:
            raise ValueError(
                f"Conflicting frozen artifacts for one run key: {[str(record.path) for record in ordered]}"
            )
    return ordered[0]


def build_run_groups(records: list[ArtifactRecord]) -> list[RunGroup]:
    grouped: dict[
        tuple[str, str, int, Optional[int]],
        dict[tuple[str, str], list[ArtifactRecord]],
    ] = {}
    for record in records:
        key = (record.dataset_slug, record.model_name, record.seed, record.fold)
        grouped.setdefault(key, {}).setdefault(
            (record.calibration_method, record.split), []
        ).append(record)
    output: list[RunGroup] = []
    for key, cell_records in grouped.items():
        chosen = {cell: choose_artifact(values) for cell, values in cell_records.items()}
        if ("raw", "calibration") not in chosen or ("raw", "test") not in chosen:
            continue
        methods = {method for method, _ in chosen}
        incomplete = [
            method
            for method in methods
            if (method, "calibration") not in chosen or (method, "test") not in chosen
        ]
        if incomplete:
            raise ValueError(f"Incomplete calibration/test artifact pairs for {key}: {incomplete}")
        dataset, model, seed, fold = key
        fold_text = "none" if fold is None else str(fold)
        run_id = f"{dataset}|{model}|seed={seed}|fold={fold_text}"
        output.append(RunGroup(run_id, dataset, model, seed, fold, chosen))
    output.sort(key=lambda group: natural_key(group.run_id))
    if not output:
        raise ValueError("No complete raw calibration/test run groups were available")
    return output


def probability_columns(columns: Sequence[str]) -> list[str]:
    matches = [
        column
        for column in columns
        if str(column).lower().startswith(("prob_", "probability_", "class_prob_"))
    ]
    return sorted(matches, key=natural_key)


def load_prediction_artifact(path: Path) -> PredictionArtifact:
    suffix = path.suffix.lower()
    class_names: list[str] = []
    if suffix == ".npz":
        with np.load(path, allow_pickle=True) as archive:
            names = list(archive.files)
            id_key = first_available(IDENTIFIER_ALIASES, names)
            label_key = first_available(LABEL_ALIASES, names)
            probability_key = first_available(PROBABILITY_ALIASES, names)
            class_key = first_available(("class_names", "classes", "class_labels"), names)
            if not id_key or not label_key or not probability_key:
                raise ValueError(
                    f"Prediction NPZ lacks identifiers, labels, or probabilities: {path}; keys={names}"
                )
            sample_ids = np.asarray(archive[id_key]).reshape(-1)
            labels = np.asarray(archive[label_key]).reshape(-1)
            probabilities = np.asarray(archive[probability_key], dtype=np.float64)
            if class_key:
                class_names = [str(item) for item in np.asarray(archive[class_key]).reshape(-1)]
    elif suffix in {".csv", ".parquet"}:
        frame = pd.read_csv(path) if suffix == ".csv" else pd.read_parquet(path)
        columns = list(frame.columns)
        id_key = first_available(IDENTIFIER_ALIASES, columns)
        label_key = first_available(LABEL_ALIASES, columns)
        prob_columns = probability_columns(columns)
        probability_key = first_available(PROBABILITY_ALIASES, columns)
        if not id_key or not label_key:
            raise ValueError(f"Prediction table lacks identifiers or labels: {path}; columns={columns}")
        sample_ids = frame[id_key].to_numpy()
        labels = frame[label_key].to_numpy()
        if prob_columns:
            probabilities = frame[prob_columns].to_numpy(dtype=np.float64)
        elif probability_key:
            parsed = frame[probability_key].map(
                lambda value: json.loads(value) if isinstance(value, str) else value
            )
            probabilities = np.asarray(parsed.tolist(), dtype=np.float64)
        else:
            raise ValueError(f"Prediction table lacks probability columns: {path}; columns={columns}")
    elif suffix == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError(f"Prediction JSON must be an object: {path}")
        names = list(payload)
        id_key = first_available(IDENTIFIER_ALIASES, names)
        label_key = first_available(LABEL_ALIASES, names)
        probability_key = first_available(PROBABILITY_ALIASES, names)
        if not id_key or not label_key or not probability_key:
            raise ValueError(f"Prediction JSON lacks required arrays: {path}; keys={names}")
        sample_ids = np.asarray(payload[id_key]).reshape(-1)
        labels = np.asarray(payload[label_key]).reshape(-1)
        probabilities = np.asarray(payload[probability_key], dtype=np.float64)
        class_key = first_available(("class_names", "classes", "class_labels"), names)
        if class_key:
            class_names = [str(item) for item in payload[class_key]]
    else:
        raise ValueError(f"Unsupported prediction artifact format: {path}")
    if probabilities.ndim != 2 or probabilities.shape[1] < 2:
        raise ValueError(f"Probabilities must be a nonempty two-dimensional multiclass matrix: {path}")
    if len(sample_ids) != len(labels) or len(sample_ids) != probabilities.shape[0]:
        raise ValueError(f"Identifier, label, and probability row counts differ: {path}")
    if len(sample_ids) == 0:
        raise ValueError(f"Prediction artifact is empty: {path}")
    canonical_ids = np.asarray([str(item) for item in sample_ids], dtype=object)
    if len(set(canonical_ids.tolist())) != len(canonical_ids):
        raise ValueError(f"Prediction artifact contains duplicate sample identifiers: {path}")
    if not np.isfinite(probabilities).all():
        raise ValueError(f"Prediction artifact contains non-finite probabilities: {path}")
    if float(probabilities.min()) < -PROBABILITY_TOLERANCE:
        raise ValueError(f"Prediction artifact contains negative probabilities: {path}")
    probabilities = np.clip(probabilities, 0.0, None)
    row_sums = probabilities.sum(axis=1, keepdims=True)
    if np.any(row_sums <= 0.0):
        raise ValueError(f"Prediction artifact contains a nonpositive probability row sum: {path}")
    maximum_error = float(np.max(np.abs(row_sums - 1.0)))
    if maximum_error > 1e-4:
        raise ValueError(
            f"Prediction rows are not normalized within tolerance in {path}: max_error={maximum_error}"
        )
    probabilities = probabilities / row_sums
    return PredictionArtifact(canonical_ids, labels, probabilities, class_names, path)


def make_label_encoder(
    calibration_labels: np.ndarray,
    test_labels: np.ndarray,
    n_classes: int,
    class_names: Sequence[str],
) -> Callable[[np.ndarray], np.ndarray]:
    combined = np.concatenate(
        [np.asarray(calibration_labels).reshape(-1), np.asarray(test_labels).reshape(-1)]
    )
    try:
        numeric = np.asarray(combined, dtype=np.float64)
        rounded = np.rint(numeric)
        if (
            np.isfinite(numeric).all()
            and np.allclose(numeric, rounded, rtol=0.0, atol=1e-12)
            and int(rounded.min()) >= 0
            and int(rounded.max()) < n_classes
        ):
            return lambda values: np.rint(np.asarray(values, dtype=np.float64)).astype(np.int64)
    except (TypeError, ValueError):
        pass
    if class_names and len(class_names) == n_classes:
        mapping = {str(name): index for index, name in enumerate(class_names)}
        if all(str(value) in mapping for value in combined):
            return lambda values: np.asarray(
                [mapping[str(value)] for value in np.asarray(values).reshape(-1)],
                dtype=np.int64,
            )
    unique = sorted({str(value) for value in combined}, key=natural_key)
    if len(unique) > n_classes:
        raise ValueError(
            f"Observed {len(unique)} labels for a probability matrix with {n_classes} classes"
        )
    mapping = {value: index for index, value in enumerate(unique)}
    return lambda values: np.asarray(
        [mapping[str(value)] for value in np.asarray(values).reshape(-1)],
        dtype=np.int64,
    )


def align_artifact(
    artifact: PredictionArtifact,
    reference: PredictionArtifact,
    label_encoder: Callable[[np.ndarray], np.ndarray],
) -> np.ndarray:
    if artifact.probabilities.shape[1] != reference.probabilities.shape[1]:
        raise ValueError(
            f"Class-count mismatch between {artifact.path} and raw source {reference.path}"
        )
    lookup = {sample_id: index for index, sample_id in enumerate(artifact.sample_ids.tolist())}
    if set(lookup) != set(reference.sample_ids.tolist()):
        raise ValueError(
            f"Sample identifiers do not pair between {artifact.path} and raw source {reference.path}"
        )
    order = np.asarray([lookup[sample_id] for sample_id in reference.sample_ids], dtype=np.int64)
    labels = label_encoder(artifact.labels[order])
    reference_labels = label_encoder(reference.labels)
    if not np.array_equal(labels, reference_labels):
        raise ValueError(
            f"True labels do not pair between {artifact.path} and raw source {reference.path}"
        )
    probabilities = artifact.probabilities[order]
    if (
        artifact.class_names
        and reference.class_names
        and artifact.class_names != reference.class_names
    ):
        if set(artifact.class_names) != set(reference.class_names):
            raise ValueError(
                f"Class labels differ between {artifact.path} and raw source {reference.path}"
            )
        column_lookup = {name: index for index, name in enumerate(artifact.class_names)}
        probabilities = probabilities[
            :, [column_lookup[name] for name in reference.class_names]
        ]
    return probabilities


def verify_hash(record: ArtifactRecord) -> None:
    if record.expected_sha256:
        actual = sha256_file(record.path)
        if actual.lower() != record.expected_sha256.lower():
            raise ValueError(
                f"Frozen artifact hash mismatch for {record.path}: "
                f"expected={record.expected_sha256}, actual={actual}"
            )


def load_run(group: RunGroup) -> LoadedRun:
    for record in group.records.values():
        verify_hash(record)
    raw_calibration = load_prediction_artifact(group.records[("raw", "calibration")].path)
    raw_test = load_prediction_artifact(group.records[("raw", "test")].path)
    if raw_calibration.probabilities.shape[1] != raw_test.probabilities.shape[1]:
        raise ValueError(f"Raw calibration/test class counts differ for {group.run_id}")
    n_classes = raw_test.probabilities.shape[1]
    class_names = raw_test.class_names or raw_calibration.class_names
    label_encoder = make_label_encoder(
        raw_calibration.labels,
        raw_test.labels,
        n_classes,
        class_names,
    )
    calibration_y = label_encoder(raw_calibration.labels)
    test_y = label_encoder(raw_test.labels)
    if np.any(calibration_y < 0) or np.any(calibration_y >= n_classes):
        raise ValueError(f"Calibration labels fall outside probability columns for {group.run_id}")
    if np.any(test_y < 0) or np.any(test_y >= n_classes):
        raise ValueError(f"Test labels fall outside probability columns for {group.run_id}")
    method_probabilities: dict[str, np.ndarray] = {"raw": raw_test.probabilities}
    method_sources: dict[str, str] = {"raw": str(raw_test.path)}
    methods = sorted({method for method, _ in group.records}, key=natural_key)
    for method in methods:
        if method == "raw":
            continue
        calibration_artifact = load_prediction_artifact(
            group.records[(method, "calibration")].path
        )
        test_artifact = load_prediction_artifact(group.records[(method, "test")].path)
        align_artifact(calibration_artifact, raw_calibration, label_encoder)
        test_probabilities = align_artifact(test_artifact, raw_test, label_encoder)
        method_probabilities[method] = test_probabilities
        method_sources[method] = str(test_artifact.path)
    return LoadedRun(
        group=group,
        calibration=raw_calibration,
        test=raw_test,
        method_probabilities=method_probabilities,
        method_sources=method_sources,
        label_encoder=label_encoder,
    )


def normalized_probabilities(probabilities: np.ndarray) -> np.ndarray:
    values = np.asarray(probabilities, dtype=np.float64)
    values = np.clip(values, EPS, None)
    return values / values.sum(axis=1, keepdims=True)


def entropy_score(probabilities: np.ndarray) -> np.ndarray:
    values = normalized_probabilities(probabilities)
    return -np.sum(values * np.log(values), axis=1)


def maximum_probability_score(probabilities: np.ndarray) -> np.ndarray:
    return normalized_probabilities(probabilities).max(axis=1)


def margin_score(probabilities: np.ndarray) -> np.ndarray:
    values = normalized_probabilities(probabilities)
    top_two = np.partition(values, kth=values.shape[1] - 2, axis=1)[:, -2:]
    top_two.sort(axis=1)
    return top_two[:, 1] - top_two[:, 0]


def acceptance_score(probabilities: np.ndarray, score_name: str) -> tuple[np.ndarray, np.ndarray]:
    if score_name == "entropy":
        raw = entropy_score(probabilities)
        return raw, -raw
    if score_name == "max_probability":
        raw = maximum_probability_score(probabilities)
        return raw, raw
    if score_name == "margin":
        raw = margin_score(probabilities)
        return raw, raw
    raise ValueError(f"Unknown score: {score_name}")


def oracle_risk_curve(error_count: int, n_samples: int) -> np.ndarray:
    correct_count = n_samples - int(error_count)
    accepted = np.arange(1, n_samples + 1, dtype=np.float64)
    errors = np.maximum(accepted - float(correct_count), 0.0)
    return errors / accepted


def tie_expected_curve(
    errors: np.ndarray,
    acceptance: np.ndarray,
    order: np.ndarray,
) -> tuple[np.ndarray, dict[str, int]]:
    sorted_errors = np.asarray(errors, dtype=np.float64)[order]
    sorted_scores = np.asarray(acceptance, dtype=np.float64)[order]
    n_samples = len(sorted_errors)
    expected = np.empty(n_samples, dtype=np.float64)
    tied_group_count = 0
    tied_example_count = 0
    mixed_tie_group_count = 0
    max_tie_size = 1
    errors_before = 0.0
    start = 0
    while start < n_samples:
        end = start + 1
        while end < n_samples and sorted_scores[end] == sorted_scores[start]:
            end += 1
        size = end - start
        errors_in_group = float(sorted_errors[start:end].sum())
        if size > 1:
            tied_group_count += 1
            tied_example_count += size
            max_tie_size = max(max_tie_size, size)
            if 0.0 < errors_in_group < float(size):
                mixed_tie_group_count += 1
        offsets = np.arange(1, size + 1, dtype=np.float64)
        accepted = np.arange(start + 1, end + 1, dtype=np.float64)
        expected[start:end] = (
            errors_before + offsets * (errors_in_group / float(size))
        ) / accepted
        errors_before += errors_in_group
        start = end
    return expected, {
        "tie_group_count": tied_group_count,
        "tied_example_count": tied_example_count,
        "mixed_tie_group_count": mixed_tie_group_count,
        "max_tie_size": max_tie_size,
    }


def selective_curves(errors: np.ndarray, acceptance: np.ndarray) -> dict[str, Any]:
    error_values = np.asarray(errors, dtype=np.float64).reshape(-1)
    acceptance_values = np.asarray(acceptance, dtype=np.float64).reshape(-1)
    if len(error_values) == 0 or len(error_values) != len(acceptance_values):
        raise ValueError("Errors and acceptance scores must have the same positive length")
    if not np.isfinite(acceptance_values).all():
        raise ValueError("Acceptance scores contain non-finite values")
    if not np.isin(error_values, (0.0, 1.0)).all():
        raise ValueError("Selective errors must be binary")
    order = np.argsort(-acceptance_values, kind="mergesort")
    ordered_errors = error_values[order]
    accepted = np.arange(1, len(error_values) + 1, dtype=np.float64)
    risk_curve = np.cumsum(ordered_errors) / accepted
    expected_curve, tie_stats = tie_expected_curve(error_values, acceptance_values, order)
    oracle_curve = oracle_risk_curve(int(error_values.sum()), len(error_values))
    aurc = float(risk_curve.mean())
    expected_aurc = float(expected_curve.mean())
    oracle_aurc = float(oracle_curve.mean())
    eaurc_raw = aurc - oracle_aurc
    expected_eaurc_raw = expected_aurc - oracle_aurc
    if eaurc_raw < -METRIC_TOLERANCE or expected_eaurc_raw < -METRIC_TOLERANCE:
        raise ValueError(
            f"E-AURC invariant failed: stable={eaurc_raw}, expected_tie={expected_eaurc_raw}"
        )
    return {
        "order": order,
        "risk_curve": risk_curve,
        "expected_tie_risk_curve": expected_curve,
        "oracle_risk_curve": oracle_curve,
        "aurc": aurc,
        "expected_tie_aurc": expected_aurc,
        "oracle_aurc": oracle_aurc,
        "eaurc": max(eaurc_raw, 0.0),
        "expected_tie_eaurc": max(expected_eaurc_raw, 0.0),
        **tie_stats,
    }


def compact_curve(values: np.ndarray) -> str:
    return json.dumps(np.asarray(values, dtype=np.float64).tolist(), separators=(",", ":"))


def multiclass_nll(labels: np.ndarray, probabilities: np.ndarray) -> float:
    values = normalized_probabilities(probabilities)
    y = np.asarray(labels, dtype=np.int64)
    return float(-np.mean(np.log(values[np.arange(len(y)), y])))


def multiclass_brier(labels: np.ndarray, probabilities: np.ndarray) -> float:
    values = normalized_probabilities(probabilities)
    y = np.asarray(labels, dtype=np.int64)
    target = np.zeros_like(values)
    target[np.arange(len(y)), y] = 1.0
    return float(np.mean(np.sum(np.square(values - target), axis=1)))


def expected_calibration_error(
    labels: np.ndarray,
    probabilities: np.ndarray,
    bins: int = 15,
) -> float:
    values = normalized_probabilities(probabilities)
    y = np.asarray(labels, dtype=np.int64)
    confidence = values.max(axis=1)
    correctness = (values.argmax(axis=1) == y).astype(np.float64)
    edges = np.linspace(0.0, 1.0, bins + 1)
    result = 0.0
    for index in range(bins):
        if index == bins - 1:
            mask = (confidence >= edges[index]) & (confidence <= edges[index + 1])
        else:
            mask = (confidence >= edges[index]) & (confidence < edges[index + 1])
        if np.any(mask):
            result += float(mask.mean()) * abs(
                float(correctness[mask].mean()) - float(confidence[mask].mean())
            )
    return float(result)


def ranking_metrics(errors: np.ndarray, uncertainty: np.ndarray) -> tuple[Optional[float], Optional[float]]:
    y = np.asarray(errors, dtype=np.int64)
    score = np.asarray(uncertainty, dtype=np.float64)
    auroc: Optional[float] = None
    auprc: Optional[float] = None
    if np.unique(y).size == 2:
        auroc = float(roc_auc_score(y, score))
        auprc = float(average_precision_score(y, score))
    elif int(y.sum()) > 0:
        auprc = float(average_precision_score(y, score))
    return auroc, auprc


def order_hash(order: np.ndarray) -> str:
    values = np.asarray(order, dtype="<i8")
    return hashlib.sha256(values.tobytes()).hexdigest()


def sample_hash(sample_ids: np.ndarray) -> str:
    payload = json.dumps([str(value) for value in sample_ids], separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def add_coverage_fields(
    row: dict[str, Any],
    curves: dict[str, Any],
    prefix: str,
) -> None:
    n_samples = len(curves["risk_curve"])
    for coverage in COVERAGE_GRID:
        accepted = min(max(int(math.ceil(coverage * n_samples)), 1), n_samples)
        label = f"{coverage:.2f}"
        row[f"{prefix}risk_at_cov_{label}"] = float(curves["risk_curve"][accepted - 1])
        row[f"{prefix}expected_tie_risk_at_cov_{label}"] = float(
            curves["expected_tie_risk_curve"][accepted - 1]
        )
        row[f"{prefix}achieved_coverage_at_cov_{label}"] = float(accepted / n_samples)


def audit_probability_method(
    loaded: LoadedRun,
    probabilities: np.ndarray,
    calibration_method: str,
    calibration_regime: str,
    requested_fraction: float,
    calibration_size: int,
    probability_source: str,
) -> list[dict[str, Any]]:
    test_probabilities = normalized_probabilities(probabilities)
    raw_probabilities = normalized_probabilities(loaded.test.probabilities)
    y_test = loaded.label_encoder(loaded.test.labels)
    raw_predictions = raw_probabilities.argmax(axis=1)
    predictions = test_probabilities.argmax(axis=1)
    raw_errors = (raw_predictions != y_test).astype(np.float64)
    errors = (predictions != y_test).astype(np.float64)
    raw_accuracy = float(1.0 - raw_errors.mean())
    accuracy = float(1.0 - errors.mean())
    common = {
        "run_id": loaded.group.run_id,
        "dataset_slug": loaded.group.dataset_slug,
        "model_name": loaded.group.model_name,
        "split_seed": loaded.group.seed,
        "fold": loaded.group.fold,
        "split": "test",
        "calibration_method": calibration_method,
        "calibration_regime": calibration_regime,
        "calibration_fraction_requested": float(requested_fraction),
        "calibration_fraction_actual": float(calibration_size / len(loaded.calibration.labels)),
        "calibration_size": int(calibration_size),
        "test_size": int(len(y_test)),
        "n_classes": int(test_probabilities.shape[1]),
        "probability_source": probability_source,
        "raw_accuracy": raw_accuracy,
        "test_accuracy": accuracy,
        "accuracy_delta": float(accuracy - raw_accuracy),
        "argmax_switch_rate": float(np.mean(predictions != raw_predictions)),
        "raw_error_count": int(raw_errors.sum()),
        "error_count": int(errors.sum()),
        "raw_nll": multiclass_nll(y_test, raw_probabilities),
        "test_nll": multiclass_nll(y_test, test_probabilities),
        "nll_delta": float(
            multiclass_nll(y_test, test_probabilities)
            - multiclass_nll(y_test, raw_probabilities)
        ),
        "test_brier": multiclass_brier(y_test, test_probabilities),
        "test_ece": expected_calibration_error(y_test, test_probabilities),
        "paired_test_sample_sha256": sample_hash(loaded.test.sample_ids),
    }
    rows: list[dict[str, Any]] = []
    for score_name in SCORE_NAMES:
        raw_score, acceptance = acceptance_score(test_probabilities, score_name)
        uncertainty = raw_score if score_name == "entropy" else -raw_score
        curves = selective_curves(errors, acceptance)
        fixed_curves = selective_curves(raw_errors, acceptance)
        error_auroc, error_auprc = ranking_metrics(errors, uncertainty)
        fixed_auroc, fixed_auprc = ranking_metrics(raw_errors, uncertainty)
        row = dict(common)
        row.update(
            {
                "score_name": score_name,
                "score_direction": "uncertainty_lower_accepted_first"
                if score_name == "entropy"
                else "confidence_higher_accepted_first",
                "aurc": curves["aurc"],
                "oracle_aurc": curves["oracle_aurc"],
                "eaurc": curves["eaurc"],
                "expected_tie_aurc": curves["expected_tie_aurc"],
                "expected_tie_eaurc": curves["expected_tie_eaurc"],
                "fixed_label_aurc": fixed_curves["aurc"],
                "fixed_label_oracle_aurc": fixed_curves["oracle_aurc"],
                "fixed_label_eaurc": fixed_curves["eaurc"],
                "fixed_label_expected_tie_aurc": fixed_curves["expected_tie_aurc"],
                "fixed_label_expected_tie_eaurc": fixed_curves["expected_tie_eaurc"],
                "error_auroc": error_auroc,
                "error_auprc": error_auprc,
                "fixed_label_error_auroc": fixed_auroc,
                "fixed_label_error_auprc": fixed_auprc,
                "risk_curve_json": compact_curve(curves["risk_curve"]),
                "expected_tie_risk_curve_json": compact_curve(
                    curves["expected_tie_risk_curve"]
                ),
                "oracle_risk_curve_json": compact_curve(curves["oracle_risk_curve"]),
                "fixed_label_risk_curve_json": compact_curve(fixed_curves["risk_curve"]),
                "fixed_label_expected_tie_risk_curve_json": compact_curve(
                    fixed_curves["expected_tie_risk_curve"]
                ),
                "ordering_index_sha256": order_hash(curves["order"]),
                "tie_group_count": curves["tie_group_count"],
                "tied_example_count": curves["tied_example_count"],
                "mixed_tie_group_count": curves["mixed_tie_group_count"],
                "max_tie_size": curves["max_tie_size"],
                "fixed_label_mixed_tie_group_count": fixed_curves[
                    "mixed_tie_group_count"
                ],
            }
        )
        add_coverage_fields(row, curves, "")
        add_coverage_fields(row, fixed_curves, "fixed_label_")
        rows.append(row)
    return rows


@dataclass
class DirichletODIRModel:
    weights: np.ndarray
    intercept: np.ndarray

    def transform(self, probabilities: np.ndarray) -> np.ndarray:
        values = normalized_probabilities(probabilities)
        features = np.log(values)
        logits = features @ self.weights.T + self.intercept
        logits -= logits.max(axis=1, keepdims=True)
        exponentiated = np.exp(logits)
        return exponentiated / exponentiated.sum(axis=1, keepdims=True)


def odir_objective(
    parameters: np.ndarray,
    features: np.ndarray,
    labels: np.ndarray,
    n_classes: int,
    offdiag_lambda: float,
    intercept_lambda: float,
) -> tuple[float, np.ndarray]:
    weights = parameters[: n_classes * n_classes].reshape(n_classes, n_classes)
    intercept = parameters[n_classes * n_classes :]
    logits = features @ weights.T + intercept
    logits -= logits.max(axis=1, keepdims=True)
    exponentiated = np.exp(logits)
    calibrated = exponentiated / exponentiated.sum(axis=1, keepdims=True)
    rows = np.arange(len(labels))
    loss = float(-np.mean(np.log(np.clip(calibrated[rows, labels], 1e-300, 1.0))))
    residual = calibrated.copy()
    residual[rows, labels] -= 1.0
    residual /= float(len(labels))
    weight_gradient = residual.T @ features
    intercept_gradient = residual.sum(axis=0)
    offdiag_mask = ~np.eye(n_classes, dtype=bool)
    offdiag_count = max(int(offdiag_mask.sum()), 1)
    loss += float(
        offdiag_lambda
        * np.square(weights[offdiag_mask]).sum()
        / float(offdiag_count)
    )
    weight_gradient[offdiag_mask] += (
        2.0 * offdiag_lambda * weights[offdiag_mask] / float(offdiag_count)
    )
    loss += float(intercept_lambda * np.square(intercept).mean())
    intercept_gradient += 2.0 * intercept_lambda * intercept / float(n_classes)
    identity = np.eye(n_classes, dtype=np.float64)
    stabilization = 1e-10
    loss += float(stabilization * np.square(weights - identity).mean())
    weight_gradient += (
        2.0
        * stabilization
        * (weights - identity)
        / float(n_classes * n_classes)
    )
    gradient = np.concatenate([weight_gradient.reshape(-1), intercept_gradient])
    return loss, gradient


def fit_dirichlet_odir(
    probabilities: np.ndarray,
    labels: np.ndarray,
    offdiag_lambda: float,
    intercept_lambda: float,
    max_iter: int,
) -> tuple[DirichletODIRModel, dict[str, Any]]:
    values = normalized_probabilities(probabilities)
    y = np.asarray(labels, dtype=np.int64)
    n_classes = values.shape[1]
    if len(values) != len(y) or len(values) < 2:
        raise ValueError("Dirichlet ODIR needs at least two paired calibration examples")
    features = np.log(values)
    initial = np.concatenate(
        [np.eye(n_classes, dtype=np.float64).reshape(-1), np.zeros(n_classes)]
    )
    result = minimize(
        odir_objective,
        initial,
        args=(
            features,
            y,
            n_classes,
            float(offdiag_lambda),
            float(intercept_lambda),
        ),
        method="L-BFGS-B",
        jac=True,
        options={
            "maxiter": int(max_iter),
            "ftol": 1e-9,
            "gtol": 1e-6,
            "maxls": 30,
        },
    )
    if not np.isfinite(result.fun) or not np.isfinite(result.x).all():
        raise RuntimeError(
            f"Dirichlet ODIR optimization produced non-finite values: {result.message}"
        )
    weights = result.x[: n_classes * n_classes].reshape(n_classes, n_classes)
    intercept = result.x[n_classes * n_classes :]
    model = DirichletODIRModel(weights=weights, intercept=intercept)
    calibrated = model.transform(values)
    if not np.isfinite(calibrated).all():
        raise RuntimeError("Dirichlet ODIR transform produced non-finite probabilities")
    gradient_norm = (
        float(np.linalg.norm(result.jac))
        if getattr(result, "jac", None) is not None
        else None
    )
    report = {
        "optimizer_success": bool(result.success),
        "optimizer_status": int(result.status),
        "optimizer_message": str(result.message),
        "optimizer_iterations": int(getattr(result, "nit", 0)),
        "optimizer_function_evaluations": int(getattr(result, "nfev", 0)),
        "optimizer_objective": float(result.fun),
        "optimizer_gradient_norm": gradient_norm,
    }
    return model, report


def stratified_folds(
    labels: np.ndarray,
    requested_folds: int,
    seed: int,
) -> list[tuple[np.ndarray, np.ndarray]]:
    y = np.asarray(labels, dtype=np.int64)
    n_splits = min(int(requested_folds), len(y))
    if n_splits < 2:
        raise ValueError("At least two calibration examples are required for cross-validation")
    splitter = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=int(seed))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=UserWarning)
        folds = [
            (np.asarray(train, dtype=np.int64), np.asarray(validation, dtype=np.int64))
            for train, validation in splitter.split(np.zeros(len(y)), y)
        ]
    if any(len(train) == 0 or len(validation) == 0 for train, validation in folds):
        raise ValueError("Stratified cross-validation produced an empty fold")
    return folds


def select_dirichlet_odir(
    probabilities: np.ndarray,
    labels: np.ndarray,
    seed: int,
) -> tuple[
    float,
    float,
    np.ndarray,
    list[dict[str, Any]],
    int,
]:
    values = normalized_probabilities(probabilities)
    y = np.asarray(labels, dtype=np.int64)
    folds = stratified_folds(y, ODIR_CV_FOLDS, seed)
    candidate_rows: list[dict[str, Any]] = []
    candidate_oof: dict[tuple[float, float], np.ndarray] = {}
    for offdiag_lambda, intercept_lambda in ODIR_GRID:
        fold_nll: list[float] = []
        fold_reports: list[dict[str, Any]] = []
        oof = np.full_like(values, np.nan)
        for fold_index, (train, validation) in enumerate(folds):
            model, report = fit_dirichlet_odir(
                values[train],
                y[train],
                offdiag_lambda,
                intercept_lambda,
                ODIR_CV_MAX_ITER,
            )
            validation_probabilities = model.transform(values[validation])
            oof[validation] = validation_probabilities
            nll = multiclass_nll(y[validation], validation_probabilities)
            fold_nll.append(nll)
            fold_report = dict(report)
            fold_report.update(
                {
                    "fold": fold_index,
                    "train_size": int(len(train)),
                    "validation_size": int(len(validation)),
                    "validation_nll": nll,
                    "training_class_count": int(np.unique(y[train]).size),
                    "validation_class_count": int(np.unique(y[validation]).size),
                }
            )
            fold_reports.append(fold_report)
        if not np.isfinite(oof).all():
            raise RuntimeError("ODIR cross-validation did not generate every out-of-fold row")
        candidate_oof[(offdiag_lambda, intercept_lambda)] = oof
        candidate_rows.append(
            {
                "offdiag_lambda": float(offdiag_lambda),
                "intercept_lambda": float(intercept_lambda),
                "mean_validation_nll": float(np.mean(fold_nll)),
                "std_validation_nll": float(np.std(fold_nll, ddof=0)),
                "fold_validation_nll": fold_nll,
                "optimizer_nonconvergence_count": int(
                    sum(not report["optimizer_success"] for report in fold_reports)
                ),
                "fold_reports": fold_reports,
            }
        )
    selected = min(
        candidate_rows,
        key=lambda row: (
            row["mean_validation_nll"],
            row["offdiag_lambda"] + row["intercept_lambda"],
            row["offdiag_lambda"],
            row["intercept_lambda"],
        ),
    )
    selected_key = (
        float(selected["offdiag_lambda"]),
        float(selected["intercept_lambda"]),
    )
    return (
        selected_key[0],
        selected_key[1],
        candidate_oof[selected_key],
        candidate_rows,
        len(folds),
    )


def stratified_reduced_indices(
    labels: np.ndarray,
    fraction: float,
    seed: int,
) -> np.ndarray:
    y = np.asarray(labels, dtype=np.int64)
    if fraction >= 1.0:
        return np.arange(len(y), dtype=np.int64)
    rng = np.random.default_rng(int(seed))
    selected: list[int] = []
    for label in sorted(np.unique(y).tolist()):
        indices = np.flatnonzero(y == label)
        indices = indices.copy()
        rng.shuffle(indices)
        count = max(1, int(math.floor(float(fraction) * len(indices))))
        selected.extend(indices[:count].tolist())
    return np.asarray(sorted(selected), dtype=np.int64)


def sorted_probability_features(probabilities: np.ndarray) -> np.ndarray:
    values = normalized_probabilities(probabilities)
    sorted_probabilities = np.sort(values, axis=1)[:, ::-1]
    entropy = entropy_score(values)[:, None]
    maximum = maximum_probability_score(values)[:, None]
    margin = margin_score(values)[:, None]
    return np.concatenate([sorted_probabilities, entropy, maximum, margin], axis=1)


@dataclass
class ErrorRejector:
    scaler: Optional[StandardScaler]
    model: Optional[LogisticRegression]
    constant_probability: Optional[float]

    @classmethod
    def fit(
        cls,
        features: np.ndarray,
        targets: np.ndarray,
        seed: int,
    ) -> tuple["ErrorRejector", dict[str, Any]]:
        x = np.asarray(features, dtype=np.float64)
        y = np.asarray(targets, dtype=np.int64)
        positive_rate = float(y.mean())
        if np.unique(y).size < 2:
            model = cls(None, None, positive_rate)
            fitted = np.full(len(y), positive_rate, dtype=np.float64)
            mode = "constant"
        else:
            scaler = StandardScaler()
            scaled = scaler.fit_transform(x)
            logistic = LogisticRegression(
                solver="lbfgs",
                class_weight="balanced",
                max_iter=500,
                random_state=int(seed),
            )
            logistic.fit(scaled, y)
            model = cls(scaler, logistic, None)
            fitted = logistic.predict_proba(scaled)[:, 1]
            mode = "logistic"
        report = {
            "rejector_mode": mode,
            "training_error_rate": positive_rate,
            "training_brier": float(np.mean(np.square(fitted - y))),
            "training_size": int(len(y)),
            "feature_count": int(x.shape[1]),
        }
        return model, report

    def predict_error_probability(self, features: np.ndarray) -> np.ndarray:
        x = np.asarray(features, dtype=np.float64)
        if self.constant_probability is not None:
            return np.full(len(x), self.constant_probability, dtype=np.float64)
        if self.scaler is None or self.model is None:
            raise RuntimeError("Rejector has not been fit")
        return self.model.predict_proba(self.scaler.transform(x))[:, 1]


def rejector_metric_row(
    loaded: LoadedRun,
    test_probabilities: np.ndarray,
    test_error_scores: np.ndarray,
    procedure: str,
    calibration_regime: str,
    requested_fraction: float,
    calibration_size: int,
    target_error_rate: float,
    target_disagreement_rate: float,
    fit_report: dict[str, Any],
    selected_offdiag_lambda: float,
    selected_intercept_lambda: float,
) -> dict[str, Any]:
    y_test = loaded.label_encoder(loaded.test.labels)
    raw_probabilities = normalized_probabilities(loaded.test.probabilities)
    calibrated = normalized_probabilities(test_probabilities)
    raw_errors = (raw_probabilities.argmax(axis=1) != y_test).astype(np.float64)
    errors = (calibrated.argmax(axis=1) != y_test).astype(np.float64)
    acceptance = -np.asarray(test_error_scores, dtype=np.float64)
    curves = selective_curves(errors, acceptance)
    fixed_curves = selective_curves(raw_errors, acceptance)
    error_auroc, error_auprc = ranking_metrics(errors, test_error_scores)
    fixed_auroc, fixed_auprc = ranking_metrics(raw_errors, test_error_scores)
    row: dict[str, Any] = {
        "run_id": loaded.group.run_id,
        "dataset_slug": loaded.group.dataset_slug,
        "model_name": loaded.group.model_name,
        "split_seed": loaded.group.seed,
        "fold": loaded.group.fold,
        "split": "test",
        "calibration_method": "dirichlet_odir",
        "calibration_regime": calibration_regime,
        "calibration_fraction_requested": float(requested_fraction),
        "calibration_fraction_actual": float(
            calibration_size / len(loaded.calibration.labels)
        ),
        "calibration_size": int(calibration_size),
        "test_size": int(len(y_test)),
        "n_classes": int(calibrated.shape[1]),
        "rejector_procedure": procedure,
        "rejector_feature_set": "sorted_probabilities_plus_entropy_maximum_margin",
        "rejector_target": "procedure_specific_calibrated_argmax_error",
        "training_target_error_rate": float(target_error_rate),
        "training_target_disagreement_rate_vs_raw": float(target_disagreement_rate),
        "selected_offdiag_lambda": float(selected_offdiag_lambda),
        "selected_intercept_lambda": float(selected_intercept_lambda),
        "raw_accuracy": float(1.0 - raw_errors.mean()),
        "test_accuracy": float(1.0 - errors.mean()),
        "accuracy_delta": float(raw_errors.mean() - errors.mean()),
        "argmax_switch_rate": float(
            np.mean(calibrated.argmax(axis=1) != raw_probabilities.argmax(axis=1))
        ),
        "aurc": curves["aurc"],
        "oracle_aurc": curves["oracle_aurc"],
        "eaurc": curves["eaurc"],
        "expected_tie_aurc": curves["expected_tie_aurc"],
        "expected_tie_eaurc": curves["expected_tie_eaurc"],
        "fixed_label_aurc": fixed_curves["aurc"],
        "fixed_label_oracle_aurc": fixed_curves["oracle_aurc"],
        "fixed_label_eaurc": fixed_curves["eaurc"],
        "fixed_label_expected_tie_aurc": fixed_curves["expected_tie_aurc"],
        "fixed_label_expected_tie_eaurc": fixed_curves["expected_tie_eaurc"],
        "error_auroc": error_auroc,
        "error_auprc": error_auprc,
        "fixed_label_error_auroc": fixed_auroc,
        "fixed_label_error_auprc": fixed_auprc,
        "risk_curve_json": compact_curve(curves["risk_curve"]),
        "expected_tie_risk_curve_json": compact_curve(
            curves["expected_tie_risk_curve"]
        ),
        "fixed_label_risk_curve_json": compact_curve(fixed_curves["risk_curve"]),
        "fixed_label_expected_tie_risk_curve_json": compact_curve(
            fixed_curves["expected_tie_risk_curve"]
        ),
        "tie_group_count": curves["tie_group_count"],
        "mixed_tie_group_count": curves["mixed_tie_group_count"],
        "fixed_label_mixed_tie_group_count": fixed_curves[
            "mixed_tie_group_count"
        ],
        "ordering_index_sha256": order_hash(curves["order"]),
        "paired_test_sample_sha256": sample_hash(loaded.test.sample_ids),
        "test_score_sha256": hashlib.sha256(
            np.asarray(test_error_scores, dtype="<f8").tobytes()
        ).hexdigest(),
        **fit_report,
    }
    add_coverage_fields(row, curves, "")
    add_coverage_fields(row, fixed_curves, "fixed_label_")
    return row


def process_run_group(
    group: RunGroup,
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[str],
]:
    loaded = load_run(group)
    metric_rows: list[dict[str, Any]] = []
    dirichlet_rows: list[dict[str, Any]] = []
    rejector_rows: list[dict[str, Any]] = []
    warnings_output: list[str] = []
    full_calibration_size = len(loaded.calibration.labels)
    for method in sorted(loaded.method_probabilities, key=natural_key):
        metric_rows.extend(
            audit_probability_method(
                loaded=loaded,
                probabilities=loaded.method_probabilities[method],
                calibration_method=method,
                calibration_regime="full",
                requested_fraction=1.0,
                calibration_size=full_calibration_size,
                probability_source=loaded.method_sources[method],
            )
        )
    raw_calibration_probabilities = normalized_probabilities(
        loaded.calibration.probabilities
    )
    raw_test_probabilities = normalized_probabilities(loaded.test.probabilities)
    y_calibration = loaded.label_encoder(loaded.calibration.labels)
    y_test = loaded.label_encoder(loaded.test.labels)
    raw_calibration_errors = (
        raw_calibration_probabilities.argmax(axis=1) != y_calibration
    ).astype(np.int64)
    for requested_fraction in CALIBRATION_FRACTIONS:
        regime = "full" if requested_fraction == 1.0 else "reduced_0.50"
        fraction_seed = stable_seed(f"{group.run_id}|{regime}")
        selected_indices = stratified_reduced_indices(
            y_calibration, requested_fraction, fraction_seed
        )
        selected_probabilities = raw_calibration_probabilities[selected_indices]
        selected_labels = y_calibration[selected_indices]
        (
            offdiag_lambda,
            intercept_lambda,
            oof_probabilities,
            cv_rows,
            cv_folds,
        ) = select_dirichlet_odir(
            selected_probabilities,
            selected_labels,
            stable_seed(f"{group.run_id}|{regime}|cv"),
        )
        final_model, final_report = fit_dirichlet_odir(
            selected_probabilities,
            selected_labels,
            offdiag_lambda,
            intercept_lambda,
            ODIR_FINAL_MAX_ITER,
        )
        in_sample_probabilities = final_model.transform(selected_probabilities)
        test_probabilities = final_model.transform(raw_test_probabilities)
        generated_rows = audit_probability_method(
            loaded=loaded,
            probabilities=test_probabilities,
            calibration_method="dirichlet_odir",
            calibration_regime=regime,
            requested_fraction=requested_fraction,
            calibration_size=len(selected_indices),
            probability_source="fitted_from_frozen_raw_probabilities",
        )
        metric_rows.extend(generated_rows)
        entropy_row = next(
            row for row in generated_rows if row.get("score_name") == "entropy"
        )
        parameter_payload = np.concatenate(
            [final_model.weights.reshape(-1), final_model.intercept]
        ).astype("<f8")
        selected_cv = min(
            cv_rows,
            key=lambda row: (
                row["mean_validation_nll"],
                row["offdiag_lambda"] + row["intercept_lambda"],
                row["offdiag_lambda"],
                row["intercept_lambda"],
            ),
        )
        dirichlet_row: dict[str, Any] = {
            "run_id": group.run_id,
            "dataset_slug": group.dataset_slug,
            "model_name": group.model_name,
            "split_seed": group.seed,
            "fold": group.fold,
            "calibration_regime": regime,
            "calibration_fraction_requested": float(requested_fraction),
            "calibration_fraction_actual": float(
                len(selected_indices) / full_calibration_size
            ),
            "calibration_size": int(len(selected_indices)),
            "test_size": int(len(y_test)),
            "n_classes": int(test_probabilities.shape[1]),
            "selected_offdiag_lambda": float(offdiag_lambda),
            "selected_intercept_lambda": float(intercept_lambda),
            "cv_folds": int(cv_folds),
            "cv_mean_validation_nll": float(selected_cv["mean_validation_nll"]),
            "cv_std_validation_nll": float(selected_cv["std_validation_nll"]),
            "cv_results_json": json.dumps(
                json_clean(cv_rows), separators=(",", ":"), allow_nan=False
            ),
            "calibration_nll_raw": multiclass_nll(
                selected_labels, selected_probabilities
            ),
            "calibration_nll_odir_in_sample": multiclass_nll(
                selected_labels, in_sample_probabilities
            ),
            "calibration_nll_odir_oof": multiclass_nll(
                selected_labels, oof_probabilities
            ),
            "test_nll_raw": multiclass_nll(y_test, raw_test_probabilities),
            "test_nll_odir": multiclass_nll(y_test, test_probabilities),
            "test_nll_delta": float(
                multiclass_nll(y_test, test_probabilities)
                - multiclass_nll(y_test, raw_test_probabilities)
            ),
            "raw_accuracy": entropy_row["raw_accuracy"],
            "test_accuracy": entropy_row["test_accuracy"],
            "accuracy_delta": entropy_row["accuracy_delta"],
            "argmax_switch_rate": entropy_row["argmax_switch_rate"],
            "entropy_aurc": entropy_row["aurc"],
            "entropy_oracle_aurc": entropy_row["oracle_aurc"],
            "entropy_eaurc": entropy_row["eaurc"],
            "entropy_expected_tie_aurc": entropy_row["expected_tie_aurc"],
            "entropy_expected_tie_eaurc": entropy_row[
                "expected_tie_eaurc"
            ],
            "entropy_fixed_label_aurc": entropy_row["fixed_label_aurc"],
            "entropy_fixed_label_eaurc": entropy_row["fixed_label_eaurc"],
            "entropy_fixed_label_expected_tie_aurc": entropy_row[
                "fixed_label_expected_tie_aurc"
            ],
            "parameter_sha256": hashlib.sha256(parameter_payload.tobytes()).hexdigest(),
            "weight_frobenius_norm": float(np.linalg.norm(final_model.weights)),
            "offdiagonal_frobenius_norm": float(
                np.linalg.norm(
                    final_model.weights[
                        ~np.eye(final_model.weights.shape[0], dtype=bool)
                    ]
                )
            ),
            "intercept_l2_norm": float(np.linalg.norm(final_model.intercept)),
            "oof_generation_complete": bool(np.isfinite(oof_probabilities).all()),
            **final_report,
        }
        for key in sorted(entropy_row):
            if key.startswith(
                (
                    "risk_at_cov_",
                    "achieved_coverage_at_cov_",
                    "expected_tie_risk_at_cov_",
                    "fixed_label_risk_at_cov_",
                    "fixed_label_expected_tie_risk_at_cov_",
                    "fixed_label_achieved_coverage_at_cov_",
                )
            ):
                dirichlet_row[f"entropy_{key}"] = entropy_row[key]
        dirichlet_rows.append(dirichlet_row)
        nonconvergence_count = int(
            sum(
                int(candidate["optimizer_nonconvergence_count"])
                for candidate in cv_rows
            )
        ) + int(not final_report["optimizer_success"])
        if nonconvergence_count:
            warnings_output.append(
                f"{group.run_id}|{regime}: {nonconvergence_count} ODIR fits "
                "reached an optimizer stopping limit but remained finite"
            )
        same_features = sorted_probability_features(in_sample_probabilities)
        oof_features = sorted_probability_features(oof_probabilities)
        test_features = sorted_probability_features(test_probabilities)
        selected_raw_errors = raw_calibration_errors[selected_indices]
        same_targets = (
            in_sample_probabilities.argmax(axis=1) != selected_labels
        ).astype(np.int64)
        oof_targets = (
            oof_probabilities.argmax(axis=1) != selected_labels
        ).astype(np.int64)
        procedure_inputs = (
            ("same_split", same_features, same_targets),
            ("out_of_fold", oof_features, oof_targets),
        )
        score_by_procedure: dict[str, np.ndarray] = {}
        procedure_rows: list[dict[str, Any]] = []
        for procedure, train_features, train_targets in procedure_inputs:
            rejector, rejector_report = ErrorRejector.fit(
                train_features,
                train_targets,
                stable_seed(f"{group.run_id}|{regime}|{procedure}|rejector"),
            )
            test_error_scores = rejector.predict_error_probability(test_features)
            score_by_procedure[procedure] = test_error_scores
            procedure_rows.append(
                rejector_metric_row(
                    loaded=loaded,
                    test_probabilities=test_probabilities,
                    test_error_scores=test_error_scores,
                    procedure=procedure,
                    calibration_regime=regime,
                    requested_fraction=requested_fraction,
                    calibration_size=len(selected_indices),
                    target_error_rate=float(train_targets.mean()),
                    target_disagreement_rate=float(
                        np.mean(train_targets != selected_raw_errors)
                    ),
                    fit_report=rejector_report,
                    selected_offdiag_lambda=offdiag_lambda,
                    selected_intercept_lambda=intercept_lambda,
                )
            )
        same_score = score_by_procedure["same_split"]
        oof_score = score_by_procedure["out_of_fold"]
        if np.std(same_score) > 0.0 and np.std(oof_score) > 0.0:
            score_correlation: Optional[float] = float(
                np.corrcoef(same_score, oof_score)[0, 1]
            )
        else:
            score_correlation = None
        for row in procedure_rows:
            row["paired_test_score_correlation"] = score_correlation
            row["paired_test_score_mean_absolute_difference"] = float(
                np.mean(np.abs(same_score - oof_score))
            )
        rejector_rows.extend(procedure_rows)
    return metric_rows, dirichlet_rows, rejector_rows, warnings_output


def synthetic_metric_tests() -> dict[str, Any]:
    cases = [
        {
            "name": "all_correct",
            "errors": np.asarray([0, 0, 0], dtype=np.float64),
            "acceptance": np.asarray([3.0, 2.0, 1.0]),
            "expected_aurc": 0.0,
            "expected_oracle_aurc": 0.0,
            "expected_eaurc": 0.0,
        },
        {
            "name": "all_wrong",
            "errors": np.asarray([1, 1, 1], dtype=np.float64),
            "acceptance": np.asarray([3.0, 2.0, 1.0]),
            "expected_aurc": 1.0,
            "expected_oracle_aurc": 1.0,
            "expected_eaurc": 0.0,
        },
        {
            "name": "perfect_oracle",
            "errors": np.asarray([0, 0, 1, 1], dtype=np.float64),
            "acceptance": np.asarray([4.0, 3.0, 2.0, 1.0]),
            "expected_aurc": 5.0 / 24.0,
            "expected_oracle_aurc": 5.0 / 24.0,
            "expected_eaurc": 0.0,
        },
        {
            "name": "reversed",
            "errors": np.asarray([1, 1, 0, 0], dtype=np.float64),
            "acceptance": np.asarray([4.0, 3.0, 2.0, 1.0]),
            "expected_aurc": 19.0 / 24.0,
            "expected_oracle_aurc": 5.0 / 24.0,
            "expected_eaurc": 7.0 / 12.0,
        },
        {
            "name": "all_scores_tied",
            "errors": np.asarray([1, 0, 1, 0], dtype=np.float64),
            "acceptance": np.zeros(4, dtype=np.float64),
            "expected_aurc": 2.0 / 3.0,
            "expected_oracle_aurc": 5.0 / 24.0,
            "expected_eaurc": 11.0 / 24.0,
            "expected_tie_aurc": 0.5,
        },
    ]
    output_cases: list[dict[str, Any]] = []
    for case in cases:
        observed = selective_curves(case["errors"], case["acceptance"])
        checks = {
            "aurc": math.isclose(
                observed["aurc"], case["expected_aurc"], rel_tol=0.0, abs_tol=1e-14
            ),
            "oracle_aurc": math.isclose(
                observed["oracle_aurc"],
                case["expected_oracle_aurc"],
                rel_tol=0.0,
                abs_tol=1e-14,
            ),
            "eaurc": math.isclose(
                observed["eaurc"],
                case["expected_eaurc"],
                rel_tol=0.0,
                abs_tol=1e-14,
            ),
            "curve_mean_identity": math.isclose(
                observed["aurc"],
                float(observed["risk_curve"].mean()),
                rel_tol=0.0,
                abs_tol=1e-15,
            ),
            "nonnegative_eaurc": observed["eaurc"] >= -METRIC_TOLERANCE,
        }
        if "expected_tie_aurc" in case:
            permutations = sorted(
                set(itertools.permutations(case["errors"].astype(int).tolist()))
            )
            enumerated = []
            accepted = np.arange(1, len(case["errors"]) + 1, dtype=np.float64)
            for permutation in permutations:
                enumerated.append(
                    float(np.mean(np.cumsum(np.asarray(permutation)) / accepted))
                )
            enumeration_mean = float(np.mean(enumerated))
            checks["analytic_tie_expectation"] = math.isclose(
                observed["expected_tie_aurc"],
                case["expected_tie_aurc"],
                rel_tol=0.0,
                abs_tol=1e-14,
            ) and math.isclose(
                observed["expected_tie_aurc"],
                enumeration_mean,
                rel_tol=0.0,
                abs_tol=1e-14,
            )
            checks["fixed_coverage_index"] = math.isclose(
                float(observed["risk_curve"][1]), 0.5, rel_tol=0.0, abs_tol=1e-15
            )
        output_cases.append(
            {
                "name": case["name"],
                "passed": bool(all(checks.values())),
                "checks": checks,
                "expected": {
                    key: value
                    for key, value in case.items()
                    if key.startswith("expected_")
                },
                "observed": {
                    "aurc": observed["aurc"],
                    "oracle_aurc": observed["oracle_aurc"],
                    "eaurc": observed["eaurc"],
                    "expected_tie_aurc": observed["expected_tie_aurc"],
                    "risk_curve": observed["risk_curve"],
                },
            }
        )
    return {
        "metric_definition": "discrete_mean_risk",
        "tolerance": 1e-14,
        "cases": output_cases,
        "all_passed": bool(all(case["passed"] for case in output_cases)),
    }


def comparison_sign(value: Any, tolerance: float = 1e-15) -> Optional[int]:
    value = scalar_or_none(value)
    if value is None:
        return None
    number = float(value)
    if not math.isfinite(number):
        return None
    if number < -tolerance:
        return -1
    if number > tolerance:
        return 1
    return 0


def winner_table(
    frame: pd.DataFrame,
    stable_column: str,
    expected_column: str,
    prefix: str,
) -> pd.DataFrame:
    required = {
        "run_id",
        "score_name",
        "calibration_method",
        "calibration_regime",
        stable_column,
        expected_column,
    }
    if not required.issubset(frame.columns):
        return pd.DataFrame(columns=["run_id", "score_name"])
    subset = frame.loc[frame["calibration_regime"] == "full"].copy()
    rows: list[dict[str, Any]] = []
    for (run_id, score_name), group in subset.groupby(
        ["run_id", "score_name"], sort=False, dropna=False
    ):
        stable_min = float(group[stable_column].min())
        expected_min = float(group[expected_column].min())
        stable_winners = sorted(
            group.loc[
                np.isclose(
                    group[stable_column].to_numpy(dtype=float),
                    stable_min,
                    rtol=0.0,
                    atol=1e-15,
                ),
                "calibration_method",
            ]
            .astype(str)
            .unique()
            .tolist(),
            key=natural_key,
        )
        expected_winners = sorted(
            group.loc[
                np.isclose(
                    group[expected_column].to_numpy(dtype=float),
                    expected_min,
                    rtol=0.0,
                    atol=1e-15,
                ),
                "calibration_method",
            ]
            .astype(str)
            .unique()
            .tolist(),
            key=natural_key,
        )
        stable_text = ";".join(stable_winners)
        expected_text = ";".join(expected_winners)
        rows.append(
            {
                "run_id": run_id,
                "score_name": score_name,
                f"{prefix}_stable_winner": stable_text,
                f"{prefix}_expected_tie_winner": expected_text,
                f"{prefix}_winner_changed": stable_text != expected_text,
            }
        )
    return pd.DataFrame(rows)


def build_tie_sensitivity(metrics: pd.DataFrame) -> pd.DataFrame:
    columns = set(metrics.columns)
    required = {
        "run_id",
        "score_name",
        "calibration_method",
        "calibration_regime",
        "aurc",
        "expected_tie_aurc",
        "fixed_label_aurc",
        "fixed_label_expected_tie_aurc",
    }
    if not required.issubset(columns):
        raise ValueError(
            f"Audited metrics lack tie-sensitivity fields: {sorted(required - columns)}"
        )
    selected_columns = [
        column
        for column in (
            "run_id",
            "dataset_slug",
            "model_name",
            "split_seed",
            "fold",
            "calibration_method",
            "calibration_regime",
            "calibration_fraction_requested",
            "score_name",
            "aurc",
            "expected_tie_aurc",
            "eaurc",
            "expected_tie_eaurc",
            "fixed_label_aurc",
            "fixed_label_expected_tie_aurc",
            "fixed_label_eaurc",
            "fixed_label_expected_tie_eaurc",
            "tie_group_count",
            "tied_example_count",
            "mixed_tie_group_count",
            "fixed_label_mixed_tie_group_count",
            "max_tie_size",
        )
        if column in columns
    ]
    tie = metrics.loc[:, selected_columns].copy()
    tie["stable_minus_expected_tie_aurc"] = tie["aurc"] - tie["expected_tie_aurc"]
    tie["fixed_label_stable_minus_expected_tie_aurc"] = (
        tie["fixed_label_aurc"] - tie["fixed_label_expected_tie_aurc"]
    )
    raw = metrics.loc[
        (metrics["calibration_method"] == "raw")
        & (metrics["calibration_regime"] == "full"),
        [
            "run_id",
            "score_name",
            "aurc",
            "expected_tie_aurc",
            "fixed_label_aurc",
            "fixed_label_expected_tie_aurc",
        ],
    ].rename(
        columns={
            "aurc": "raw_stable_aurc",
            "expected_tie_aurc": "raw_expected_tie_aurc",
            "fixed_label_aurc": "raw_fixed_label_stable_aurc",
            "fixed_label_expected_tie_aurc": "raw_fixed_label_expected_tie_aurc",
        }
    )
    tie = tie.merge(
        raw,
        on=["run_id", "score_name"],
        how="left",
        validate="many_to_one",
        suffixes=("_method", "_raw"),
    )
    tie["stable_delta_vs_raw"] = tie["aurc"] - tie["raw_stable_aurc"]
    tie["expected_tie_delta_vs_raw"] = (
        tie["expected_tie_aurc"] - tie["raw_expected_tie_aurc"]
    )
    tie["fixed_label_stable_delta_vs_raw"] = (
        tie["fixed_label_aurc"] - tie["raw_fixed_label_stable_aurc"]
    )
    tie["fixed_label_expected_tie_delta_vs_raw"] = (
        tie["fixed_label_expected_tie_aurc"]
        - tie["raw_fixed_label_expected_tie_aurc"]
    )
    tie["stable_comparison_sign"] = tie["stable_delta_vs_raw"].map(comparison_sign)
    tie["expected_tie_comparison_sign"] = tie[
        "expected_tie_delta_vs_raw"
    ].map(comparison_sign)
    tie["comparison_sign_changed"] = (
        tie["stable_comparison_sign"] != tie["expected_tie_comparison_sign"]
    )
    tie["fixed_label_stable_comparison_sign"] = tie[
        "fixed_label_stable_delta_vs_raw"
    ].map(comparison_sign)
    tie["fixed_label_expected_tie_comparison_sign"] = tie[
        "fixed_label_expected_tie_delta_vs_raw"
    ].map(comparison_sign)
    tie["fixed_label_comparison_sign_changed"] = (
        tie["fixed_label_stable_comparison_sign"]
        != tie["fixed_label_expected_tie_comparison_sign"]
    )
    ordinary_winners = winner_table(
        metrics, "aurc", "expected_tie_aurc", "ordinary"
    )
    fixed_winners = winner_table(
        metrics,
        "fixed_label_aurc",
        "fixed_label_expected_tie_aurc",
        "fixed_label",
    )
    tie = tie.merge(
        ordinary_winners,
        on=["run_id", "score_name"],
        how="left",
        validate="many_to_one",
        suffixes=("", "_ordinary_duplicate"),
    )
    tie = tie.merge(
        fixed_winners,
        on=["run_id", "score_name"],
        how="left",
        validate="many_to_one",
        suffixes=("", "_fixed_duplicate"),
    )
    reduced = tie["calibration_regime"] != "full"
    winner_columns = sorted(
        [
            column
            for column in tie.columns
            if column.endswith("_winner") or column.endswith("_winner_changed")
        ],
        key=natural_key,
    )
    for column in winner_columns:
        tie[column] = tie[column].astype(object)
        tie.loc[reduced, column] = None
    changed_columns = [
        column
        for column in tie.columns
        if column.endswith("_changed")
    ]
    changed_values = tie[changed_columns].apply(
        lambda column: column.map(
            lambda value: False if scalar_or_none(value) is None else bool(value)
        )
    )
    tie["winner_or_sign_changed"] = changed_values.any(axis=1)
    sort_columns = [
        column
        for column in (
            "dataset_slug",
            "model_name",
            "split_seed",
            "calibration_regime",
            "calibration_method",
            "score_name",
        )
        if column in tie.columns
    ]
    return tie.sort_values(sort_columns, kind="stable").reset_index(drop=True)


def anomaly_row(
    severity: str,
    check: str,
    message: str,
    row: Optional[pd.Series] = None,
    observed: Any = None,
    expected: Any = None,
    tolerance: Any = None,
) -> dict[str, Any]:
    row = row if row is not None else pd.Series(dtype=object)
    return {
        "severity": severity,
        "run_id": scalar_or_none(row.get("run_id")),
        "calibration_method": scalar_or_none(row.get("calibration_method")),
        "calibration_regime": scalar_or_none(row.get("calibration_regime")),
        "score_name": scalar_or_none(row.get("score_name")),
        "check": check,
        "observed": observed,
        "expected": expected,
        "tolerance": tolerance,
        "message": message,
    }


def validate_metric_frame(
    metrics: pd.DataFrame,
    dirichlet: pd.DataFrame,
    rejectors: pd.DataFrame,
    ties: pd.DataFrame,
    expected_run_count: int,
) -> list[dict[str, Any]]:
    anomalies: list[dict[str, Any]] = []
    required = {
        "run_id",
        "calibration_method",
        "calibration_regime",
        "score_name",
        "argmax_switch_rate",
        "accuracy_delta",
        "aurc",
        "oracle_aurc",
        "eaurc",
        "expected_tie_aurc",
        "expected_tie_eaurc",
        "fixed_label_aurc",
        "fixed_label_oracle_aurc",
        "fixed_label_eaurc",
        "risk_curve_json",
        "fixed_label_risk_curve_json",
    }
    missing = sorted(required - set(metrics.columns), key=natural_key)
    if missing:
        anomalies.append(
            anomaly_row(
                "critical",
                "required_columns",
                f"Audited metrics are missing required fields: {missing}",
            )
        )
        return anomalies
    risk_columns = sorted(
        [
            column
            for column in metrics.columns
            if column.startswith("risk_at_cov_")
        ],
        key=natural_key,
    )
    available = set(metrics.columns)
    for _, row in metrics.iterrows():
        try:
            risk_curve = np.asarray(json.loads(row["risk_curve_json"]), dtype=np.float64)
            fixed_curve = np.asarray(
                json.loads(row["fixed_label_risk_curve_json"]), dtype=np.float64
            )
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            anomalies.append(
                anomaly_row(
                    "critical",
                    "curve_parse",
                    f"Could not parse a reported risk curve: {exc}",
                    row,
                )
            )
            continue
        for curve, metric_name, label in (
            (risk_curve, "aurc", "ordinary"),
            (fixed_curve, "fixed_label_aurc", "fixed_label"),
        ):
            observed_mean = float(curve.mean()) if len(curve) else math.nan
            if not math.isclose(
                observed_mean,
                float(row[metric_name]),
                rel_tol=0.0,
                abs_tol=METRIC_TOLERANCE,
            ):
                anomalies.append(
                    anomaly_row(
                        "critical",
                        f"{label}_curve_mean_identity",
                        "AURC does not equal the mean of its reported discrete risk curve",
                        row,
                        observed_mean,
                        row[metric_name],
                        METRIC_TOLERANCE,
                    )
                )
        for metric_name in (
            "eaurc",
            "expected_tie_eaurc",
            "fixed_label_eaurc",
            "fixed_label_expected_tie_eaurc",
        ):
            if metric_name in available and float(row[metric_name]) < -METRIC_TOLERANCE:
                anomalies.append(
                    anomaly_row(
                        "critical",
                        "negative_eaurc",
                        f"{metric_name} is below the permitted numerical tolerance",
                        row,
                        row[metric_name],
                        0.0,
                        METRIC_TOLERANCE,
                    )
                )
        for risk_column in risk_columns:
            suffix = risk_column.removeprefix("risk_at_cov_")
            try:
                coverage = float(suffix)
            except ValueError:
                continue
            accepted = min(
                max(int(math.ceil(coverage * len(risk_curve))), 1), len(risk_curve)
            )
            expected_risk = float(risk_curve[accepted - 1])
            if not math.isclose(
                float(row[risk_column]),
                expected_risk,
                rel_tol=0.0,
                abs_tol=METRIC_TOLERANCE,
            ):
                anomalies.append(
                    anomaly_row(
                        "critical",
                        "fixed_coverage_consistency",
                        f"{risk_column} does not use the AURC stable ordering",
                        row,
                        row[risk_column],
                        expected_risk,
                        METRIC_TOLERANCE,
                    )
                )
            fixed_column = f"fixed_label_risk_at_cov_{suffix}"
            if fixed_column in available:
                expected_fixed = float(fixed_curve[accepted - 1])
                if not math.isclose(
                    float(row[fixed_column]),
                    expected_fixed,
                    rel_tol=0.0,
                    abs_tol=METRIC_TOLERANCE,
                ):
                    anomalies.append(
                        anomaly_row(
                            "critical",
                            "fixed_label_coverage_consistency",
                            f"{fixed_column} does not use the AURC stable ordering",
                            row,
                            row[fixed_column],
                            expected_fixed,
                            METRIC_TOLERANCE,
                        )
                    )
        if pd.isna(row["argmax_switch_rate"]) or pd.isna(row["accuracy_delta"]):
            anomalies.append(
                anomaly_row(
                    "critical",
                    "calibrator_diagnostics",
                    "A reported calibrator lacks switch-rate or accuracy-delta fields",
                    row,
                )
            )
    expected_dirichlet = expected_run_count * len(CALIBRATION_FRACTIONS)
    if len(dirichlet) != expected_dirichlet:
        anomalies.append(
            anomaly_row(
                "critical",
                "dirichlet_completeness",
                "Dirichlet ODIR results are incomplete",
                observed=len(dirichlet),
                expected=expected_dirichlet,
            )
        )
    expected_rejectors = expected_run_count * len(CALIBRATION_FRACTIONS) * 2
    if len(rejectors) != expected_rejectors:
        anomalies.append(
            anomaly_row(
                "critical",
                "rejector_completeness",
                "Same-split and out-of-fold rejector results are incomplete",
                observed=len(rejectors),
                expected=expected_rejectors,
            )
        )
    if len(ties) != len(metrics):
        anomalies.append(
            anomaly_row(
                "critical",
                "tie_sensitivity_completeness",
                "Tie-sensitivity output does not cover every audited metric row",
                observed=len(ties),
                expected=len(metrics),
            )
        )
    return anomalies


def inspect_manifest_schema(path: Optional[Path]) -> dict[str, Any]:
    if path is None:
        return {"available": False, "type": None, "top_level_keys": []}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {
        "available": True,
        "type": type(payload).__name__,
        "top_level_keys": sorted(payload.keys(), key=natural_key)
        if isinstance(payload, dict)
        else [],
    }


def metric_specification(
    dirichlet: pd.DataFrame,
    input_details: dict[str, Any],
    runtime: dict[str, Any],
) -> dict[str, Any]:
    hyperparameter_columns = [
        column
        for column in (
            "run_id",
            "calibration_regime",
            "calibration_size",
            "selected_offdiag_lambda",
            "selected_intercept_lambda",
            "cv_folds",
            "cv_mean_validation_nll",
        )
        if column in dirichlet.columns
    ]
    selected = (
        dirichlet.loc[:, hyperparameter_columns]
        .sort_values(
            [
                column
                for column in ("run_id", "calibration_regime")
                if column in hyperparameter_columns
            ],
            kind="stable",
        )
        .to_dict(orient="records")
        if hyperparameter_columns
        else []
    )
    return {
        "specification_version": "2.0",
        "generated_at": utc_now(),
        "random_seed": RANDOM_SEED,
        "maximum_parallel_run_groups": MAX_WORKERS,
        "selective_metrics": {
            "accepted_first_order": (
                "descending acceptance score with numpy stable mergesort; entropy acceptance "
                "is negative entropy, maximum probability and margin are confidence scores"
            ),
            "risk": "R_k = (sum_{j=1}^k e_(j)) / k for k=1,...,n",
            "aurc": "AURC = (1/n) * sum_{k=1}^n R_k",
            "oracle": (
                "the exact discrete curve obtained by accepting all n-m correct examples before "
                "the m errors; oracle_AURC is the mean of that n-point curve"
            ),
            "eaurc": (
                "E-AURC = AURC - oracle_AURC; values in [-1e-12,0) caused only by floating "
                "roundoff are reported as zero and lower values are fatal"
            ),
            "risk_curve_domain": "k/n for integer k=1,...,n; no coverage-zero point",
            "fixed_coverage": (
                "k = min(n,max(1,ceil(target_coverage*n))); risk is R_k from the same stable "
                "ordering used by AURC"
            ),
            "coverage_grid": list(COVERAGE_GRID),
        },
        "tie_handling": {
            "headline_convention": "exact-score ties retain input order through stable mergesort",
            "sensitivity_convention": (
                "within a tie group of size g containing w errors after E prior errors, expected "
                "risk at within-group offset t is (E + t*w/g)/(k0+t); this is analytic, not Monte Carlo"
            ),
            "tie_equality": "exact IEEE numeric equality of the computed acceptance score",
        },
        "prediction_and_ranking_decomposition": {
            "ordinary_errors": "argmax of each method's test probabilities versus frozen labels",
            "fixed_correctness_errors": (
                "raw model argmax errors for every method and score, including when calibration "
                "switches the predicted class"
            ),
            "switch_rate": "mean(calibrated_argmax != raw_argmax) on paired test examples",
            "accuracy_delta": "calibrated test accuracy minus raw test accuracy",
        },
        "fixed_score_controls": {
            "entropy": "-sum_c p_c log(p_c), lower accepted first",
            "maximum_probability": "max_c p_c, higher accepted first",
            "margin": "largest p_c minus second-largest p_c, higher accepted first",
        },
        "dirichlet_odir": {
            "canonical_map": "softmax(W log(clip(p,1e-12)) + b)",
            "objective": (
                "mean multiclass NLL + lambda_off*mean_{i!=j}(W_ij^2) + "
                "lambda_intercept*mean_i(b_i^2) + 1e-10*mean((W-I)^2)"
            ),
            "grid": [
                {
                    "offdiag_lambda": offdiag,
                    "intercept_lambda": intercept,
                }
                for offdiag, intercept in ODIR_GRID
            ],
            "selection": (
                "minimum mean held-out NLL over deterministic calibration-only stratified folds; "
                "ties prefer the smaller total penalty"
            ),
            "requested_inner_folds": ODIR_CV_FOLDS,
            "optimizer": "scipy L-BFGS-B with analytic gradient",
            "cv_max_iterations": ODIR_CV_MAX_ITER,
            "final_max_iterations": ODIR_FINAL_MAX_ITER,
            "calibration_regimes": {
                "full": 1.0,
                "reduced_0.50": (
                    "deterministic within-class half sample using floor per class and retaining "
                    "at least one example from every observed class"
                ),
            },
            "selected_hyperparameters": selected,
        },
        "learned_rejector": {
            "features": (
                "class probabilities sorted descending, entropy, maximum probability, and top-two margin"
            ),
            "model": "balanced logistic regression after StandardScaler; constant if one target class",
            "same_split": (
                "features and error labels come from the final ODIR calibrator applied to the examples "
                "that fit that calibrator"
            ),
            "out_of_fold": (
                "features and error labels come only from the selected ODIR map fitted without each "
                "held-out calibration fold"
            ),
            "test_time": (
                "both rejectors score the identical paired test features from the final ODIR fit"
            ),
            "ordinary_evaluation": "ODIR-calibrated test argmax errors",
            "fixed_correctness_evaluation": "raw model test argmax errors",
        },
        "input_provenance": input_details,
        "runtime": runtime,
    }


def discover_research_seeds(
    metrics: pd.DataFrame,
    ties: pd.DataFrame,
    dirichlet: pd.DataFrame,
    rejectors: pd.DataFrame,
) -> list[dict[str, Any]]:
    seeds: list[dict[str, Any]] = []
    tie_columns = set(ties.columns)
    if "winner_or_sign_changed" in tie_columns:
        changed = ties.loc[ties["winner_or_sign_changed"].fillna(False).astype(bool)]
        if not changed.empty:
            affected_runs = int(changed["run_id"].nunique()) if "run_id" in changed else 0
            affected_rows = int(len(changed))
            seeds.append(
                {
                    "title": "Exact score ties reverse selective-method conclusions",
                    "summary": (
                        f"Analytic within-tie averaging changed a winner or the sign versus raw in "
                        f"{affected_rows} audited rows across {affected_runs} run groups, showing that "
                        "stable input order can alter qualitative selective-ranking conclusions."
                    ),
                    "seed_type": "broken_assumption",
                    "trigger": "winner_or_sign_changed under analytic equal-score tie expectation",
                    "follow_up_questions": [
                        "Which model and calibrator families create the mixed-outcome tie groups?",
                        "Do finite-precision score quantization and deployment serialization amplify the effect?",
                        "Can tie-invariant reporting be standardized for selective-classification benchmarks?",
                    ],
                    "tags": [
                        "selective-classification",
                        "ties",
                        "aurc",
                        "evaluation-validity",
                    ],
                    "confidence": 0.95,
                    "evidence_paths": [
                        "remediation/tie_sensitivity.csv",
                        "remediation/audited_selective_metrics.parquet",
                    ],
                }
            )
    metric_columns = set(metrics.columns)
    dirichlet_columns = set(dirichlet.columns)
    required_metric = {
        "run_id",
        "calibration_method",
        "calibration_regime",
        "score_name",
        "fixed_label_eaurc",
    }
    required_dirichlet = {
        "run_id",
        "calibration_regime",
        "test_nll_delta",
        "entropy_fixed_label_eaurc",
    }
    if required_metric.issubset(metric_columns) and required_dirichlet.issubset(
        dirichlet_columns
    ):
        raw = metrics.loc[
            (metrics["calibration_method"] == "raw")
            & (metrics["calibration_regime"] == "full")
            & (metrics["score_name"] == "entropy"),
            ["run_id", "fixed_label_eaurc"],
        ].rename(columns={"fixed_label_eaurc": "raw_fixed_label_eaurc"})
        odir = dirichlet.loc[
            dirichlet["calibration_regime"] == "full",
            [
                "run_id",
                "test_nll_delta",
                "entropy_fixed_label_eaurc",
            ],
        ]
        paired = odir.merge(
            raw,
            on="run_id",
            how="inner",
            validate="one_to_one",
            suffixes=("_odir", "_raw"),
        )
        if not paired.empty:
            mean_nll_delta = float(paired["test_nll_delta"].mean())
            mean_ranking_delta = float(
                (
                    paired["entropy_fixed_label_eaurc"]
                    - paired["raw_fixed_label_eaurc"]
                ).mean()
            )
            opposite_fraction = float(
                (
                    (paired["test_nll_delta"] < 0.0)
                    & (
                        paired["entropy_fixed_label_eaurc"]
                        > paired["raw_fixed_label_eaurc"]
                    )
                ).mean()
            )
            if (
                mean_nll_delta < -1e-3
                and mean_ranking_delta > 1e-4
                and opposite_fraction >= 0.4
            ):
                seeds.append(
                    {
                        "title": "Canonical ODIR calibration improves likelihood while degrading entropy ranking",
                        "summary": (
                            f"Full-data ODIR changed mean test NLL by {mean_nll_delta:.6g} but "
                            f"changed fixed-correctness entropy E-AURC by {mean_ranking_delta:.6g}; "
                            f"the directions opposed each other in {opposite_fraction:.1%} of paired runs."
                        ),
                        "seed_type": "contradiction",
                        "trigger": (
                            "mean test NLL improves while mean fixed-correctness entropy E-AURC worsens"
                        ),
                        "follow_up_questions": [
                            "Which probability-geometry changes improve proper scoring but disrupt entropy ordering?",
                            "Can a calibration objective jointly preserve correctness ranking and likelihood?",
                            "Does the contradiction strengthen with class count or calibration scarcity?",
                        ],
                        "tags": [
                            "dirichlet-calibration",
                            "odir",
                            "entropy",
                            "proper-scoring-rules",
                            "ranking",
                        ],
                        "confidence": 0.85,
                        "evidence_paths": [
                            "remediation/dirichlet_odir_results.parquet",
                            "remediation/audited_selective_metrics.parquet",
                        ],
                    }
                )
    rejector_columns = set(rejectors.columns)
    required_rejector = {
        "run_id",
        "calibration_regime",
        "rejector_procedure",
        "fixed_label_eaurc",
    }
    if required_rejector.issubset(rejector_columns):
        pivot = rejectors.pivot_table(
            index=["run_id", "calibration_regime"],
            columns="rejector_procedure",
            values="fixed_label_eaurc",
            aggfunc="first",
        )
        if {"same_split", "out_of_fold"}.issubset(pivot.columns):
            delta = pivot["out_of_fold"] - pivot["same_split"]
            mean_delta = float(delta.mean())
            worse_fraction = float((delta > 0.0).mean())
            if mean_delta > 1e-3 and worse_fraction >= 0.65:
                seeds.append(
                    {
                        "title": "Cross-fitting exposes optimistic same-split rejector performance",
                        "summary": (
                            f"Out-of-fold calibrated features increased mean fixed-correctness "
                            f"E-AURC by {mean_delta:.6g} relative to the same-split procedure and "
                            f"were worse in {worse_fraction:.1%} of paired run-regime comparisons."
                        ),
                        "seed_type": "negative_result",
                        "trigger": (
                            "cross-fitted rejector materially underperforms its same-split counterpart"
                        ),
                        "follow_up_questions": [
                            "How much of the gap is calibration-feature distribution shift versus target shift?",
                            "Does nested cross-fitting or a held-out rejector split remove the optimism?",
                            "Which calibration methods create the largest same-split advantage?",
                        ],
                        "tags": [
                            "rejector",
                            "cross-fitting",
                            "distribution-shift",
                            "evaluation-bias",
                        ],
                        "confidence": 0.9,
                        "evidence_paths": [
                            "remediation/rejector_oof_comparison.parquet"
                        ],
                    }
                )
    return seeds


def method_summary(metrics: pd.DataFrame) -> list[dict[str, Any]]:
    required = {
        "calibration_method",
        "calibration_regime",
        "score_name",
        "eaurc",
        "fixed_label_eaurc",
        "test_accuracy",
        "accuracy_delta",
        "argmax_switch_rate",
    }
    if not required.issubset(metrics.columns):
        return []
    entropy = metrics.loc[metrics["score_name"] == "entropy"].copy()
    rows: list[dict[str, Any]] = []
    for (method, regime), group in entropy.groupby(
        ["calibration_method", "calibration_regime"], sort=True, dropna=False
    ):
        rows.append(
            {
                "calibration_method": method,
                "calibration_regime": regime,
                "run_count": int(group["run_id"].nunique())
                if "run_id" in group.columns
                else int(len(group)),
                "mean_test_accuracy": float(group["test_accuracy"].mean()),
                "mean_accuracy_delta": float(group["accuracy_delta"].mean()),
                "mean_argmax_switch_rate": float(group["argmax_switch_rate"].mean()),
                "mean_entropy_eaurc": float(group["eaurc"].mean()),
                "mean_entropy_fixed_label_eaurc": float(
                    group["fixed_label_eaurc"].mean()
                ),
            }
        )
    return rows


def maximum_curve_identity_error(metrics: pd.DataFrame) -> float:
    if not {"aurc", "risk_curve_json"}.issubset(metrics.columns):
        return math.nan
    errors: list[float] = []
    for _, row in metrics.iterrows():
        curve = np.asarray(json.loads(row["risk_curve_json"]), dtype=np.float64)
        errors.append(abs(float(curve.mean()) - float(row["aurc"])))
    return float(max(errors, default=0.0))


def clean_previous_outputs() -> None:
    paths = [
        REMEDIATION_DIR / "audited_selective_metrics.parquet",
        REMEDIATION_DIR / "tie_sensitivity.csv",
        REMEDIATION_DIR / "dirichlet_odir_results.parquet",
        REMEDIATION_DIR / "rejector_oof_comparison.parquet",
        REMEDIATION_DIR / "metric_specification.json",
        REMEDIATION_DIR / "metric_unit_tests.json",
        REMEDIATION_DIR / "metric_anomalies.csv",
        RESULTS_PATH,
        RESEARCH_SEED_PATH,
        RESEARCH_SEEDS_PATH,
    ]
    for path in paths:
        if path.is_file():
            path.unlink()


def empty_anomaly_frame() -> pd.DataFrame:
    return pd.DataFrame(
        columns=[
            "severity",
            "run_id",
            "calibration_method",
            "calibration_regime",
            "score_name",
            "check",
            "observed",
            "expected",
            "tolerance",
            "message",
        ]
    )


def main() -> int:
    started = time.time()
    runtime = runtime_information()
    REMEDIATION_DIR.mkdir(parents=True, exist_ok=True)
    clean_previous_outputs()
    unit_tests = synthetic_metric_tests()
    write_json(REMEDIATION_DIR / "metric_unit_tests.json", unit_tests)
    if not unit_tests["all_passed"]:
        raise RuntimeError("One or more exact synthetic selective-metric tests failed")
    safe_print("Synthetic selective-metric tests passed")
    project_root = discover_project_root(Path(__file__))
    manifest_path, index_path = locate_frozen_inputs(SCRIPT_DIR, project_root)
    if manifest_path is not None and index_path is not None:
        input_mode = "frozen_index"
        manifest_schema = inspect_manifest_schema(manifest_path)
        records = records_from_frozen_index(index_path, project_root)
    else:
        input_mode = "deterministic_cached_artifact_fallback"
        manifest_schema = inspect_manifest_schema(None)
        records = records_from_fallback(project_root)
    groups = build_run_groups(records)
    safe_print(
        f"Input mode: {input_mode}; complete run groups: {len(groups)}; "
        f"prediction records: {len(records)}"
    )
    metric_rows: list[dict[str, Any]] = []
    dirichlet_rows: list[dict[str, Any]] = []
    rejector_rows: list[dict[str, Any]] = []
    processing_warnings: list[str] = []
    processing_failures: list[dict[str, Any]] = []
    workers = min(MAX_WORKERS, len(groups))
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(process_run_group, group): group for group in groups}
        completed = 0
        for future in as_completed(futures):
            group = futures[future]
            completed += 1
            try:
                metrics_part, dirichlet_part, rejector_part, warnings_part = future.result()
                metric_rows.extend(metrics_part)
                dirichlet_rows.extend(dirichlet_part)
                rejector_rows.extend(rejector_part)
                processing_warnings.extend(warnings_part)
                safe_print(
                    f"[{completed}/{len(groups)}] audited {group.dataset_slug}/"
                    f"{group.model_name}"
                )
            except Exception as exc:
                processing_failures.append(
                    {
                        "run_id": group.run_id,
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                        "traceback": traceback.format_exc(),
                    }
                )
                safe_print(
                    f"[{completed}/{len(groups)}] failed {group.dataset_slug}/"
                    f"{group.model_name}: {exc}"
                )
    if processing_failures:
        anomaly_frame = empty_anomaly_frame()
        failure_rows = [
            anomaly_row(
                "critical",
                "run_processing",
                f"{failure['error_type']}: {failure['error']}",
                pd.Series({"run_id": failure["run_id"]}),
            )
            for failure in processing_failures
        ]
        anomaly_frame = pd.concat(
            [anomaly_frame, pd.DataFrame(failure_rows)], ignore_index=True
        )
        write_csv(REMEDIATION_DIR / "metric_anomalies.csv", anomaly_frame)
        write_json(
            RESULTS_PATH,
            {
                "status": "failed",
                "generated_at": utc_now(),
                "input_mode": input_mode,
                "run_group_count": len(groups),
                "processing_failures": processing_failures,
                "elapsed_seconds": time.time() - started,
            },
        )
        return 1
    metrics = pd.DataFrame(metric_rows)
    dirichlet = pd.DataFrame(dirichlet_rows)
    rejectors = pd.DataFrame(rejector_rows)
    if metrics.empty or dirichlet.empty or rejectors.empty:
        raise RuntimeError("Audit unexpectedly produced one or more empty result tables")
    metric_sort = [
        column
        for column in (
            "dataset_slug",
            "model_name",
            "split_seed",
            "calibration_regime",
            "calibration_method",
            "score_name",
        )
        if column in metrics.columns
    ]
    dirichlet_sort = [
        column
        for column in (
            "dataset_slug",
            "model_name",
            "split_seed",
            "calibration_regime",
        )
        if column in dirichlet.columns
    ]
    rejector_sort = [
        column
        for column in (
            "dataset_slug",
            "model_name",
            "split_seed",
            "calibration_regime",
            "rejector_procedure",
        )
        if column in rejectors.columns
    ]
    metrics = metrics.sort_values(metric_sort, kind="stable").reset_index(drop=True)
    dirichlet = dirichlet.sort_values(dirichlet_sort, kind="stable").reset_index(
        drop=True
    )
    rejectors = rejectors.sort_values(rejector_sort, kind="stable").reset_index(
        drop=True
    )
    ties = build_tie_sensitivity(metrics)
    anomalies = validate_metric_frame(
        metrics, dirichlet, rejectors, ties, len(groups)
    )
    anomaly_frame = (
        pd.DataFrame(anomalies, columns=empty_anomaly_frame().columns)
        if anomalies
        else empty_anomaly_frame()
    )
    write_csv(REMEDIATION_DIR / "metric_anomalies.csv", anomaly_frame)
    critical = [
        anomaly for anomaly in anomalies if anomaly.get("severity") == "critical"
    ]
    if critical:
        write_json(
            RESULTS_PATH,
            {
                "status": "failed_validation",
                "generated_at": utc_now(),
                "critical_anomaly_count": len(critical),
                "anomalies_path": "remediation/metric_anomalies.csv",
                "elapsed_seconds": time.time() - started,
            },
        )
        safe_print(f"Validation failed with {len(critical)} critical anomalies")
        return 1
    input_details = {
        "input_mode": input_mode,
        "project_root": str(project_root),
        "frozen_manifest_path": str(manifest_path) if manifest_path else None,
        "frozen_index_path": str(index_path) if index_path else None,
        "manifest_schema": manifest_schema,
        "prediction_record_count": len(records),
        "run_group_count": len(groups),
        "network_access_performed": False,
        "base_learners_retrained": False,
    }
    specification = metric_specification(
        dirichlet=dirichlet,
        input_details=input_details,
        runtime=runtime,
    )
    audited_path = REMEDIATION_DIR / "audited_selective_metrics.parquet"
    tie_path = REMEDIATION_DIR / "tie_sensitivity.csv"
    dirichlet_path = REMEDIATION_DIR / "dirichlet_odir_results.parquet"
    rejector_path = REMEDIATION_DIR / "rejector_oof_comparison.parquet"
    specification_path = REMEDIATION_DIR / "metric_specification.json"
    write_parquet(audited_path, metrics)
    write_csv(tie_path, ties)
    write_parquet(dirichlet_path, dirichlet)
    write_parquet(rejector_path, rejectors)
    write_json(specification_path, specification)
    research_seeds = discover_research_seeds(
        metrics=metrics,
        ties=ties,
        dirichlet=dirichlet,
        rejectors=rejectors,
    )
    if len(research_seeds) == 1:
        write_json(RESEARCH_SEED_PATH, research_seeds[0])
    elif len(research_seeds) > 1:
        write_json(RESEARCH_SEEDS_PATH, research_seeds)
    risk_columns = sorted(
        [
            column
            for column in metrics.columns
            if column.startswith("risk_at_cov_")
        ],
        key=natural_key,
    )
    coverage_columns = sorted(
        [
            column
            for column in metrics.columns
            if column.startswith("achieved_coverage_at_cov_")
        ],
        key=natural_key,
    )
    tie_change_count = (
        int(ties["winner_or_sign_changed"].fillna(False).astype(bool).sum())
        if "winner_or_sign_changed" in ties.columns
        else 0
    )
    rejector_pair_summary: dict[str, Any] = {}
    rejector_available = set(rejectors.columns)
    if {
        "rejector_procedure",
        "fixed_label_eaurc",
        "calibration_regime",
    }.issubset(rejector_available):
        for regime, group in rejectors.groupby("calibration_regime", sort=True):
            procedure_means = (
                group.groupby("rejector_procedure")["fixed_label_eaurc"]
                .mean()
                .to_dict()
            )
            summary = {
                str(key): float(value) for key, value in procedure_means.items()
            }
            if {"same_split", "out_of_fold"}.issubset(procedure_means):
                summary["out_of_fold_minus_same_split"] = float(
                    procedure_means["out_of_fold"]
                    - procedure_means["same_split"]
                )
            rejector_pair_summary[str(regime)] = summary
    output_paths = {
        "audited_selective_metrics": str(audited_path.relative_to(SCRIPT_DIR)),
        "tie_sensitivity": str(tie_path.relative_to(SCRIPT_DIR)),
        "dirichlet_odir_results": str(dirichlet_path.relative_to(SCRIPT_DIR)),
        "rejector_oof_comparison": str(rejector_path.relative_to(SCRIPT_DIR)),
        "metric_specification": str(specification_path.relative_to(SCRIPT_DIR)),
        "metric_unit_tests": str(
            (REMEDIATION_DIR / "metric_unit_tests.json").relative_to(SCRIPT_DIR)
        ),
        "metric_anomalies": str(
            (REMEDIATION_DIR / "metric_anomalies.csv").relative_to(SCRIPT_DIR)
        ),
    }
    results = {
        "status": "success",
        "generated_at": utc_now(),
        "task": "Audit selective metrics and critical baselines",
        "input_provenance": input_details,
        "runtime": runtime,
        "outputs": output_paths,
        "output_sha256": {
            name: sha256_file(SCRIPT_DIR / relative_path)
            for name, relative_path in output_paths.items()
        },
        "key_metrics": {
            "run_group_count": len(groups),
            "audited_metric_row_count": int(len(metrics)),
            "dirichlet_result_row_count": int(len(dirichlet)),
            "rejector_result_row_count": int(len(rejectors)),
            "tie_sensitivity_row_count": int(len(ties)),
            "calibration_methods": sorted(
                metrics["calibration_method"].astype(str).unique().tolist(),
                key=natural_key,
            )
            if "calibration_method" in metrics.columns
            else [],
            "score_names": sorted(
                metrics["score_name"].astype(str).unique().tolist(), key=natural_key
            )
            if "score_name" in metrics.columns
            else [],
            "risk_metric_columns": risk_columns,
            "coverage_metric_columns": coverage_columns,
            "maximum_aurc_curve_mean_identity_error": maximum_curve_identity_error(
                metrics
            ),
            "minimum_eaurc": float(metrics["eaurc"].min())
            if "eaurc" in metrics.columns
            else None,
            "minimum_fixed_label_eaurc": float(metrics["fixed_label_eaurc"].min())
            if "fixed_label_eaurc" in metrics.columns
            else None,
            "tie_winner_or_sign_change_count": tie_change_count,
            "method_summary": method_summary(metrics),
            "mean_dirichlet_test_nll_delta_by_regime": {
                str(key): float(value)
                for key, value in dirichlet.groupby("calibration_regime")[
                    "test_nll_delta"
                ]
                .mean()
                .to_dict()
                .items()
            }
            if {"calibration_regime", "test_nll_delta"}.issubset(dirichlet.columns)
            else {},
            "rejector_fixed_label_eaurc_summary": rejector_pair_summary,
            "synthetic_unit_tests_passed": bool(unit_tests["all_passed"]),
            "critical_anomaly_count": 0,
        },
        "processing_warnings": processing_warnings,
        "elapsed_seconds": float(time.time() - started),
    }
    if research_seeds:
        results["research_seeds"] = research_seeds
    write_json(RESULTS_PATH, results)
    safe_print(
        f"Audit complete: {len(metrics)} metric rows, {len(dirichlet)} ODIR fits, "
        f"{len(rejectors)} rejector comparisons"
    )
    safe_print("Wrote results.json")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        try:
            REMEDIATION_DIR.mkdir(parents=True, exist_ok=True)
            if not (REMEDIATION_DIR / "metric_anomalies.csv").exists():
                write_csv(
                    REMEDIATION_DIR / "metric_anomalies.csv",
                    pd.DataFrame(
                        [
                            anomaly_row(
                                "critical",
                                "unhandled_exception",
                                f"{type(exc).__name__}: {exc}",
                            )
                        ],
                        columns=empty_anomaly_frame().columns,
                    ),
                )
            write_json(
                RESULTS_PATH,
                {
                    "status": "failed",
                    "generated_at": utc_now(),
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                },
            )
        except Exception:
            pass
        safe_print(f"Fatal error: {type(exc).__name__}: {exc}")
        raise SystemExit(1)