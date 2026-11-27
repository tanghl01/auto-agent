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

import argparse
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
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

try:
    import numpy as np
except Exception as exc:
    raise SystemExit(
        "This audit requires numpy. Install it for the Python interpreter used to run run.py. "
        f"Import failed with: {type(exc).__name__}: {exc}"
    )


SEED = 20260724
EPS = 1e-15
DEFAULT_CHUNK_SIZE = 50_000
DEFAULT_ROUND_DECIMALS = 6
AGREEMENT_TOLERANCE = 1e-8
REQUIRED_ACTIONS = ("raw", "temperature_scaled", "diagonal_calibrated")
FIXED_COVERAGES = (0.50, 0.80, 0.90)
SUPPORTED_SUFFIXES = {
    ".csv",
    ".json",
    ".jsonl",
    ".npy",
    ".npz",
    ".parquet",
    ".py",
    ".txt",
    ".log",
    ".yaml",
    ".yml",
    ".toml",
    ".lock",
    ".cfg",
    ".ini",
}
DATA_SUFFIXES = {".csv", ".json", ".jsonl", ".npy", ".npz", ".parquet", ".json.gz"}
LABEL_KEYS = ("y_true", "labels", "targets", "target", "y", "y_test", "test_labels")
ID_KEYS = (
    "row_indices",
    "example_ids",
    "example_id",
    "ids",
    "test_indices",
    "indices",
    "row_ids",
)
PROBABILITY_KEYS = (
    "probabilities",
    "probs",
    "y_prob",
    "y_proba",
    "predicted_probabilities",
    "test_probabilities",
    "test_probs",
)
METRIC_ALIASES = {
    "accuracy": ("accuracy", "acc", "top1_accuracy", "top_1_accuracy"),
    "top1_error": ("top1_error", "top_1_error", "error", "error_rate", "misclassification_rate"),
    "nll": ("nll", "negative_log_likelihood", "log_loss", "logloss"),
    "aurc": ("aurc", "area_under_risk_coverage", "area_under_risk_coverage_curve"),
    "excess_aurc": ("excess_aurc", "eaurc", "excess_aurc_vs_oracle"),
}
CANONICAL_CASE_FIELDS = [
    "canonical_key",
    "case_key",
    "dataset",
    "dataset_family",
    "task_id",
    "data_id",
    "dataset_name",
    "dataset_version",
    "base_model",
    "calibration_fraction",
    "calibration_resample",
    "genuine_outer_split",
    "genuine_outer_split_index",
    "outer_split_source",
    "outer_split_inferred_from_calibration_resample",
    "action",
    "source_action",
    "artifact_status",
    "schema_valid",
    "n_examples",
    "n_classes",
    "example_identifier_source",
    "example_identifier_count",
    "duplicate_example_identifier_count",
    "test_example_set_sha256",
    "test_example_order_sha256",
    "test_label_sha256",
    "raw_test_probability_artifact",
    "action_probability_artifact",
    "calibration_probability_artifact",
    "stored_score_artifact",
    "artifact_locations",
    "probability_key",
    "label_key",
    "example_id_key",
    "original_probability_dtype",
    "original_probability_min",
    "original_probability_max",
    "original_row_sum_min",
    "original_row_sum_max",
    "nonfinite_probability_count",
    "probability_domain_violation_count",
    "rows_changed_by_clip_or_renormalization",
    "max_row_sum_deviation_before",
    "max_row_sum_deviation_after",
    "calibration_rows",
    "calibration_schema_valid",
    "calibrator_parameters_json",
    "provenance_status",
    "unresolved_provenance_fields",
]
METRIC_FIELDS = [
    "canonical_key",
    "case_key",
    "dataset",
    "dataset_family",
    "base_model",
    "calibration_fraction",
    "calibration_resample",
    "genuine_outer_split",
    "action",
    "metric_name",
    "metric_family",
    "tie_variant",
    "coverage_target",
    "coverage_realized",
    "value",
    "n_examples",
    "error_count",
    "oracle_error_count",
    "stored_value",
    "absolute_difference",
    "agreement_tolerance",
    "comparison_status",
    "stored_metric_column",
    "stored_score_artifact",
]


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
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Audit local calibration artifacts without downloading data or retraining models."
    )
    parser.add_argument(
        "--root",
        action="append",
        default=[],
        help="Local artifact root. Repeat to audit multiple roots. Defaults to the project root derived from run.py.",
    )
    parser.add_argument(
        "--output-dir",
        default="remediation/task_01",
        help="Output directory relative to the current directory.",
    )
    parser.add_argument("--chunk-size", type=int, default=DEFAULT_CHUNK_SIZE)
    parser.add_argument("--confidence-round-decimals", type=int, default=DEFAULT_ROUND_DECIMALS)
    parser.add_argument("--agreement-tolerance", type=float, default=AGREEMENT_TOLERANCE)
    parser.add_argument(
        "--checksum-chunk-bytes",
        type=int,
        default=1 << 20,
        help="Streaming chunk size used for SHA-256 checksums.",
    )
    return parser.parse_args()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def clean_json_value(value: Any) -> Any:
    if isinstance(value, np.generic):
        return clean_json_value(value.item())
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Mapping):
        return {str(key): clean_json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [clean_json_value(item) for item in value]
    return value


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(clean_json_value(payload), indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def csv_cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return ""
    if isinstance(value, (dict, list, tuple, set)):
        return json.dumps(clean_json_value(value), sort_keys=True, separators=(",", ":"))
    return value


def write_csv(path: Path, rows: Sequence[Mapping[str, Any]], fieldnames: Sequence[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fieldnames is None:
        all_fields = {str(key) for row in rows for key in row}
        fieldnames = sorted(all_fields)
    fieldnames = list(fieldnames)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: csv_cell(row.get(field)) for field in fieldnames})
    temporary.replace(path)


def read_json(path: Path, default: Any = None) -> Any:
    try:
        opener = gzip.open if path.name.lower().endswith(".json.gz") else open
        with opener(path, "rt", encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return default


def read_csv_rows(path: Path) -> tuple[list[str], list[dict[str, str]], str | None]:
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            fields = list(reader.fieldnames or [])
            return fields, [dict(row) for row in reader], None
    except Exception as exc:
        return [], [], f"{type(exc).__name__}: {exc}"


def read_csv_header(path: Path) -> tuple[list[str], str | None]:
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            return next(reader, []), None
    except Exception as exc:
        return [], f"{type(exc).__name__}: {exc}"


def derive_project_root(script_path: Path) -> tuple[Path, Path | None]:
    resolved = script_path.resolve()
    candidates = [resolved.parent, *resolved.parents]
    for candidate in candidates:
        exp_root = candidate / "exp"
        if (exp_root / "task_01" / "datasets" / "manifest.json").is_file():
            return candidate, exp_root
    for candidate in candidates:
        if (candidate / "task_01" / "datasets" / "manifest.json").is_file():
            return candidate.parent, candidate
    return resolved.parent, None


def normalized_suffix(path: Path) -> str:
    lower = path.name.lower()
    if lower.endswith(".json.gz"):
        return ".json.gz"
    return path.suffix.lower()


def is_supported_file(path: Path) -> bool:
    suffix = normalized_suffix(path)
    if suffix in SUPPORTED_SUFFIXES or suffix == ".json.gz":
        return True
    lower = path.name.lower()
    return lower.startswith("requirements") and lower.endswith(".txt")


def path_is_within(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except Exception:
        return False


def discover_files(
    roots: Sequence[Path],
    excluded_paths: Sequence[Path],
    warnings: list[str],
) -> list[Path]:
    seen: set[Path] = set()
    files: list[Path] = []
    excluded_resolved = [path.resolve() for path in excluded_paths]
    for root in roots:
        resolved_root = root.resolve()
        if not resolved_root.exists():
            warnings.append(f"Configured root does not exist: {resolved_root}")
            continue
        candidates: Iterable[Path]
        if resolved_root.is_file():
            candidates = [resolved_root]
        else:
            candidates = resolved_root.rglob("*")
        try:
            for path in candidates:
                try:
                    if not path.is_file() or path.is_symlink() or not is_supported_file(path):
                        continue
                    resolved = path.resolve()
                    parts_lower = {part.lower() for part in resolved.parts}
                    if ".git" in parts_lower or "__pycache__" in parts_lower:
                        continue
                    if any(path_is_within(resolved, excluded) for excluded in excluded_resolved):
                        continue
                    if resolved in seen:
                        continue
                    seen.add(resolved)
                    files.append(resolved)
                except (OSError, RuntimeError) as exc:
                    warnings.append(f"Could not inspect {path}: {type(exc).__name__}: {exc}")
        except (OSError, RuntimeError) as exc:
            warnings.append(f"Could not traverse {resolved_root}: {type(exc).__name__}: {exc}")
    return sorted(files, key=lambda item: item.as_posix())


def relative_display(path: Path, project_root: Path, roots: Sequence[Path]) -> str:
    try:
        return path.resolve().relative_to(project_root.resolve()).as_posix()
    except Exception:
        pass
    for index, root in enumerate(roots):
        try:
            rel = path.resolve().relative_to(root.resolve()).as_posix()
            return f"root_{index}/{rel}"
        except Exception:
            continue
    return path.resolve().as_posix()


def classify_artifact(path: Path) -> str:
    lower_path = path.as_posix().lower()
    name = path.name.lower()
    suffix = normalized_suffix(path)
    if suffix in {".npz", ".npy", ".json.gz"} or "predictions" in lower_path or "probabilit" in name:
        return "prediction"
    if suffix in {".yaml", ".yml", ".toml", ".lock", ".cfg", ".ini"} or "config" in name or name.startswith(
        "requirements"
    ):
        return "configuration"
    if suffix == ".py":
        return "source"
    if suffix in {".log", ".txt", ".jsonl"} or name in {"stdout.txt", "stderr.txt"} or "event" in name:
        return "log"
    if "manifest" in name:
        return "manifest"
    if any(token in name for token in ("metadata", "schema", "split", "indices", "dataset")):
        return "metadata"
    if suffix in {".csv", ".parquet"} and any(
        token in name for token in ("result", "score", "metric", "evaluation", "outcome", "sweep", "policy")
    ):
        return "score_table"
    if suffix in DATA_SUFFIXES:
        return "result_or_metadata"
    return "other"


def sha256_file(path: Path, chunk_bytes: int) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_bytes)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def natural_key(value: str) -> tuple[Any, ...]:
    return tuple(int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", value))


def safe_npz_array(archive: Any, key: str) -> np.ndarray:
    if key not in archive.files:
        raise KeyError(key)
    try:
        array = archive[key]
    except ValueError as exc:
        if "Object arrays cannot be loaded" in str(exc):
            raise ValueError(f"Unsafe object array blocked for key {key!r}") from exc
        raise
    if getattr(array.dtype, "hasobject", False):
        raise ValueError(f"Unsafe object array blocked for key {key!r}")
    return np.asarray(array)


def inspect_npz_schema(path: Path) -> dict[str, Any]:
    result: dict[str, Any] = {"format": "npz", "arrays": {}}
    try:
        with np.load(path, allow_pickle=False) as archive:
            for key in archive.files:
                try:
                    array = safe_npz_array(archive, key)
                    result["arrays"][key] = {
                        "shape": list(array.shape),
                        "dtype": str(array.dtype),
                    }
                except Exception as exc:
                    result["arrays"][key] = {
                        "status": "blocked_or_unreadable",
                        "error": f"{type(exc).__name__}: {exc}",
                    }
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    return result


def inspect_schema(path: Path) -> dict[str, Any]:
    suffix = normalized_suffix(path)
    if suffix == ".csv":
        fields, error = read_csv_header(path)
        return {"format": "csv", "columns": fields, "error": error}
    if suffix == ".npz":
        return inspect_npz_schema(path)
    if suffix == ".npy":
        try:
            array = np.load(path, allow_pickle=False, mmap_mode="r")
            return {"format": "npy", "shape": list(array.shape), "dtype": str(array.dtype)}
        except Exception as exc:
            return {"format": "npy", "error": f"{type(exc).__name__}: {exc}"}
    if suffix in {".json", ".json.gz"}:
        payload = read_json(path, default=None)
        if isinstance(payload, dict):
            return {
                "format": suffix.removeprefix("."),
                "top_level_type": "object",
                "keys": sorted(str(key) for key in payload),
            }
        if isinstance(payload, list):
            first_keys = sorted(str(key) for key in payload[0]) if payload and isinstance(payload[0], dict) else []
            return {
                "format": suffix.removeprefix("."),
                "top_level_type": "array",
                "length": len(payload),
                "first_record_keys": first_keys,
            }
        return {"format": suffix.removeprefix("."), "top_level_type": type(payload).__name__}
    if suffix == ".jsonl":
        try:
            with path.open("r", encoding="utf-8") as handle:
                first_nonempty = next((line for line in handle if line.strip()), "")
            payload = json.loads(first_nonempty) if first_nonempty else None
            return {
                "format": "jsonl",
                "first_record_type": type(payload).__name__,
                "first_record_keys": sorted(payload) if isinstance(payload, dict) else [],
            }
        except Exception as exc:
            return {"format": "jsonl", "error": f"{type(exc).__name__}: {exc}"}
    if suffix == ".parquet":
        try:
            import pandas as pd

            frame = pd.read_parquet(path)
            return {
                "format": "parquet",
                "columns": [str(column) for column in frame.columns],
                "rows": int(len(frame)),
            }
        except Exception as exc:
            return {"format": "parquet", "error": f"{type(exc).__name__}: {exc}"}
    return {"format": suffix.removeprefix(".") or "unknown"}


def build_schema_catalog(files: Sequence[Path], project_root: Path, roots: Sequence[Path]) -> dict[str, Any]:
    catalog: dict[str, Any] = {"tables": [], "representative_data_schemas": []}
    representative_seen: set[tuple[str, str]] = set()
    for path in files:
        suffix = normalized_suffix(path)
        category = classify_artifact(path)
        display = relative_display(path, project_root, roots)
        if suffix == ".csv":
            schema = inspect_schema(path)
            catalog["tables"].append(
                {
                    "path": display,
                    "category": category,
                    "columns": schema.get("columns", []),
                    "error": schema.get("error"),
                    "metric_family_columns": {
                        prefix: sorted(
                            [
                                column
                                for column in schema.get("columns", [])
                                if str(column).lower().startswith(prefix)
                            ],
                            key=natural_key,
                        )
                        for prefix in ("risk_at_cov_", "coverage_", "threshold_", "delta_")
                    },
                }
            )
        elif suffix in {".npz", ".npy", ".json", ".json.gz", ".jsonl", ".parquet"}:
            layout = path.parent.name
            signature_key = (suffix, layout)
            if signature_key in representative_seen:
                continue
            representative_seen.add(signature_key)
            if len(catalog["representative_data_schemas"]) >= 80:
                continue
            catalog["representative_data_schemas"].append(
                {"path": display, "category": category, "schema": inspect_schema(path)}
            )
    catalog["tables"] = sorted(catalog["tables"], key=lambda item: item["path"])
    catalog["representative_data_schemas"] = sorted(
        catalog["representative_data_schemas"], key=lambda item: item["path"]
    )
    return catalog


def primary_path_priority(path: Path) -> tuple[int, int, str]:
    text = path.as_posix().lower()
    penalty = 0
    if "archive" in text:
        penalty += 40
    if "revrun_" in text:
        penalty += 20
    if "/exp/task_01/" in text or "/exp/task_02/" in text or "/exp/task_03/" in text:
        penalty -= 20
    if "/remediation/" in text:
        penalty += 80
    return penalty, len(path.parts), text


def select_manifest(files: Sequence[Path]) -> Path | None:
    candidates = [
        path
        for path in files
        if path.name.lower() == "manifest.json"
        and "datasets" in {part.lower() for part in path.parts}
        and "task_01" in {part.lower() for part in path.parts}
    ]
    if not candidates:
        candidates = [path for path in files if path.name.lower() == "manifest.json"]
    return min(candidates, key=primary_path_priority) if candidates else None


def load_dataset_manifest(path: Path | None, warnings: list[str]) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    if path is None:
        warnings.append("No dataset manifest was found; dataset metadata will be inferred from predictions.")
        return {}, {}
    payload = read_json(path, default=None)
    if not isinstance(payload, dict):
        warnings.append(f"Dataset manifest is unreadable or not an object: {path}")
        return {}, {}
    entries = payload.get("datasets", [])
    dataset_map: dict[str, dict[str, Any]] = {}
    if isinstance(entries, list):
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            slug = entry.get("dataset_slug") or entry.get("dataset") or entry.get("name")
            if slug is not None:
                dataset_map[str(slug)] = dict(entry)
    return payload, dataset_map


def normalize_name(value: Any) -> str:
    text = str(value or "").strip().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text or "unknown"


def family_for_dataset(dataset: str, metadata: Mapping[str, Any]) -> tuple[str, str]:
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
    if re.search(r"(?:^|[^a-z])mfeat(?:[^a-z]|$)", joined):
        return "mfeat", "all_mfeat_views_grouped"
    name = metadata.get("dataset_name") or metadata.get("name") or dataset
    return normalize_name(name), "dataset_identity"


def normalize_fraction(value: Any) -> float | None:
    if value is None:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(result):
        return None
    return result


def fraction_from_tag(value: str) -> float | None:
    if "." in value:
        return normalize_fraction(value)
    try:
        integer = int(value)
    except ValueError:
        return None
    if len(value) >= 2 and 0 <= integer <= 100:
        return integer / 100.0
    if integer in {1, 2, 5, 10, 20, 25, 50, 75, 100}:
        return integer / 100.0
    return float(integer)


def fraction_token(value: Any) -> str:
    parsed = normalize_fraction(value)
    return format(parsed, ".12g") if parsed is not None else "unknown"


def normalize_resample(value: Any) -> str:
    if value is None:
        return "unknown"
    text = str(value).strip()
    try:
        number = float(text)
        if math.isfinite(number) and number.is_integer():
            return str(int(number))
    except ValueError:
        pass
    return text or "unknown"


def normalize_action(value: Any) -> str | None:
    text = normalize_name(value)
    if text in {"raw", "uncalibrated", "unscaled", "none", "identity", "baseline"}:
        return "raw"
    if "temperature" in text or text in {"temp", "ts"}:
        return "temperature_scaled"
    if any(token in text for token in ("diagonal", "dirichlet")):
        return "diagonal_calibrated"
    return None


def parse_case_from_path(path: Path) -> dict[str, Any]:
    parts = list(path.parts)
    lower_parts = [part.lower() for part in parts]
    result: dict[str, Any] = {}
    for marker in ("calibrated_probabilities", "predictions"):
        if marker in lower_parts:
            index = lower_parts.index(marker)
            if len(parts) > index + 1:
                result["dataset"] = parts[index + 1]
            if len(parts) > index + 2:
                result["model"] = parts[index + 2]
            if marker == "calibrated_probabilities" and len(parts) > index + 3:
                result["source_action"] = parts[index + 3]
                result["action"] = normalize_action(parts[index + 3])
            elif marker == "predictions":
                result.setdefault("action", "raw")
                result.setdefault("source_action", "raw")
            break
    name = path.name.lower()
    match = re.search(r"(?:frac|fraction)[_-]?([0-9]+(?:\.[0-9]+)?)", name)
    if match:
        result["fraction"] = fraction_from_tag(match.group(1))
    match = re.search(r"(?:resample|repeat|rep)[_-]?([a-z0-9.-]+?)(?:_|\.|$)", name)
    if match:
        result["resample"] = normalize_resample(match.group(1))
    if re.search(r"(?:^|_)calibration(?:_|\.|$)", name):
        result["split"] = "calibration"
    elif re.search(r"(?:^|_)test(?:_|\.|$)", name):
        result["split"] = "test"
    for token in (*REQUIRED_ACTIONS, "temperature_scaling", "dirichlet_calibration"):
        if token in name:
            action = normalize_action(token)
            if action:
                result["action"] = action
                result["source_action"] = token
    return result


def first_existing_key(keys: Sequence[str], available: Sequence[str]) -> str | None:
    available_map = {str(key).lower(): str(key) for key in available}
    for key in keys:
        if key.lower() in available_map:
            return available_map[key.lower()]
    return None


def safe_npz_scalar(archive: Any, keys: Sequence[str]) -> Any:
    key = first_existing_key(keys, archive.files)
    if key is None:
        return None
    try:
        array = safe_npz_array(archive, key)
        if array.size != 1:
            return None
        return array.reshape(()).item()
    except Exception:
        return None


def probability_action_for_key(key: str, fallback: str | None) -> str | None:
    lower = key.lower()
    if lower in PROBABILITY_KEYS:
        return fallback
    if "raw" in lower:
        return "raw"
    if "temperature" in lower or re.search(r"(?:^|_)temp(?:_|$)", lower):
        return "temperature_scaled"
    if "diagonal" in lower or "dirichlet" in lower:
        return "diagonal_calibrated"
    return fallback if "prob" in lower else None


def descriptor_priority(descriptor: Mapping[str, Any]) -> tuple[int, int, str]:
    path = Path(str(descriptor["path"]))
    return primary_path_priority(path)


def register_descriptor(
    mapping: dict[Any, dict[str, Any]],
    key: Any,
    descriptor: dict[str, Any],
    duplicates: list[dict[str, Any]],
) -> None:
    existing = mapping.get(key)
    if existing is None:
        mapping[key] = descriptor
        return
    if descriptor_priority(descriptor) < descriptor_priority(existing):
        kept, rejected = descriptor, existing
        mapping[key] = descriptor
    else:
        kept, rejected = existing, descriptor
    duplicates.append(
        {
            "key": repr(key),
            "kept": str(kept["path"]),
            "rejected": str(rejected["path"]),
            "reason": "deterministic_primary_path_priority",
        }
    )


def discover_prediction_sources(
    files: Sequence[Path],
    project_root: Path,
    roots: Sequence[Path],
    warnings: list[str],
) -> tuple[
    dict[tuple[str, str, str, str, str], dict[str, Any]],
    dict[tuple[str, str, str, str, str], dict[str, Any]],
    list[dict[str, Any]],
]:
    split_sources: dict[tuple[str, str, str, str, str], dict[str, Any]] = {}
    action_sources: dict[tuple[str, str, str, str, str], dict[str, Any]] = {}
    duplicates: list[dict[str, Any]] = []
    for path in files:
        suffix = normalized_suffix(path)
        if suffix != ".npz":
            continue
        parsed = parse_case_from_path(path)
        try:
            with np.load(path, allow_pickle=False) as archive:
                available = list(archive.files)
                parsed["dataset"] = safe_npz_scalar(
                    archive, ("dataset_slug", "dataset", "dataset_id")
                ) or parsed.get("dataset")
                parsed["model"] = safe_npz_scalar(
                    archive, ("model_name", "base_model", "model", "classifier")
                ) or parsed.get("model")
                parsed["fraction"] = safe_npz_scalar(
                    archive, ("fraction", "calibration_fraction", "calib_fraction")
                ) or parsed.get("fraction")
                parsed["resample"] = normalize_resample(
                    safe_npz_scalar(archive, ("resample", "calibration_resample", "repeat"))
                    or parsed.get("resample")
                )
                parsed["split"] = safe_npz_scalar(
                    archive, ("split_name", "split", "partition")
                ) or parsed.get("split")
                scalar_action = safe_npz_scalar(
                    archive, ("action", "calibrator", "calibration_method", "method")
                )
                if scalar_action is not None:
                    parsed["source_action"] = str(scalar_action)
                    parsed["action"] = normalize_action(scalar_action)
                label_key = first_existing_key(LABEL_KEYS, available)
                id_key = first_existing_key(ID_KEYS, available)
                default_probability_key = first_existing_key(PROBABILITY_KEYS, available)
                probability_keys = [
                    key
                    for key in available
                    if key == default_probability_key
                    or (
                        "prob" in key.lower()
                        and probability_action_for_key(key, parsed.get("action")) is not None
                    )
                ]
                dataset = str(parsed.get("dataset") or "").strip()
                model = str(parsed.get("model") or "").strip()
                fraction = normalize_fraction(parsed.get("fraction"))
                resample = normalize_resample(parsed.get("resample"))
                split = str(parsed.get("split") or "").strip().lower()
                if not dataset or not model or fraction is None or resample == "unknown":
                    continue
                if split not in {"test", "calibration"}:
                    split = "test" if "test" in path.name.lower() else "calibration" if "calibration" in path.name.lower() else ""
                if not probability_keys or split not in {"test", "calibration"}:
                    continue
                base = (dataset, model, fraction_token(fraction), resample)
                for probability_key in probability_keys:
                    action = probability_action_for_key(probability_key, parsed.get("action"))
                    if action is None:
                        continue
                    descriptor = {
                        "path": path,
                        "display_path": relative_display(path, project_root, roots),
                        "kind": "npz",
                        "probability_key": probability_key,
                        "label_key": label_key,
                        "id_key": id_key,
                        "dataset": dataset,
                        "model": model,
                        "fraction": fraction,
                        "resample": resample,
                        "split": split,
                        "action": action,
                        "source_action": parsed.get("source_action") or action,
                    }
                    if action == "raw":
                        register_descriptor(split_sources, (*base, split), descriptor, duplicates)
                    if split == "test":
                        register_descriptor(action_sources, (*base, action), descriptor, duplicates)
        except Exception as exc:
            warnings.append(f"Could not inspect NPZ schema {path}: {type(exc).__name__}: {exc}")

    for path in files:
        suffix = normalized_suffix(path)
        if suffix not in {".json", ".json.gz"}:
            continue
        parsed = parse_case_from_path(path)
        likely_probability = "probabilit" in path.as_posix().lower() or "test_probs" in path.name.lower()
        if not likely_probability:
            continue
        dataset = str(parsed.get("dataset") or "").strip()
        model = str(parsed.get("model") or "").strip()
        fraction = normalize_fraction(parsed.get("fraction"))
        resample = normalize_resample(parsed.get("resample"))
        action = parsed.get("action")
        source_action = parsed.get("source_action")
        label_key = None
        id_key = None
        probability_key = "probabilities"
        if not dataset or not model or fraction is None or resample == "unknown" or action is None:
            payload = read_json(path, default=None)
            if not isinstance(payload, dict):
                continue
            meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else payload
            available = list(payload)
            dataset = str(
                meta.get("dataset_slug") or meta.get("dataset") or parsed.get("dataset") or ""
            ).strip()
            model = str(meta.get("model") or meta.get("model_name") or parsed.get("model") or "").strip()
            fraction = normalize_fraction(
                meta.get("fraction") or meta.get("calibration_fraction") or parsed.get("fraction")
            )
            resample = normalize_resample(
                meta.get("resample") or meta.get("calibration_resample") or parsed.get("resample")
            )
            source_action = meta.get("calibrator") or meta.get("action") or source_action
            action = normalize_action(source_action) or action
            probability_key = first_existing_key(PROBABILITY_KEYS, available) or "probabilities"
            label_key = first_existing_key(LABEL_KEYS, available)
            id_key = first_existing_key(ID_KEYS, available)
        if not dataset or not model or fraction is None or resample == "unknown" or action is None:
            continue
        base = (dataset, model, fraction_token(fraction), resample)
        descriptor = {
            "path": path,
            "display_path": relative_display(path, project_root, roots),
            "kind": "json_gz" if suffix == ".json.gz" else "json",
            "probability_key": probability_key,
            "label_key": label_key,
            "id_key": id_key,
            "dataset": dataset,
            "model": model,
            "fraction": fraction,
            "resample": resample,
            "split": "test",
            "action": action,
            "source_action": source_action or action,
        }
        register_descriptor(action_sources, (*base, action), descriptor, duplicates)

    for path in files:
        if normalized_suffix(path) != ".npy" or "prob" not in path.name.lower():
            continue
        parsed = parse_case_from_path(path)
        dataset = str(parsed.get("dataset") or "").strip()
        model = str(parsed.get("model") or "").strip()
        fraction = normalize_fraction(parsed.get("fraction"))
        resample = normalize_resample(parsed.get("resample"))
        action = parsed.get("action") or normalize_action(path.name)
        if not dataset or not model or fraction is None or resample == "unknown" or action is None:
            continue
        label_path = None
        for old in ("probabilities", "probs", "y_proba", "y_prob"):
            for new in ("y_true", "labels"):
                candidate = path.with_name(path.name.lower().replace(old, new))
                if candidate.exists():
                    label_path = candidate
                    break
            if label_path is not None:
                break
        descriptor = {
            "path": path,
            "display_path": relative_display(path, project_root, roots),
            "kind": "npy",
            "probability_key": None,
            "label_key": None,
            "id_key": None,
            "label_path": label_path,
            "dataset": dataset,
            "model": model,
            "fraction": fraction,
            "resample": resample,
            "split": parsed.get("split") or "test",
            "action": action,
            "source_action": parsed.get("source_action") or action,
        }
        base = (dataset, model, fraction_token(fraction), resample)
        if action == "raw":
            register_descriptor(split_sources, (*base, descriptor["split"]), descriptor, duplicates)
        if descriptor["split"] == "test":
            register_descriptor(action_sources, (*base, action), descriptor, duplicates)

    if not action_sources:
        warnings.append("No prediction sources with recognizable dataset/model/fraction/resample metadata were found.")
    return split_sources, action_sources, duplicates


def load_probability_source(descriptor: Mapping[str, Any]) -> dict[str, Any]:
    path = Path(str(descriptor["path"]))
    kind = descriptor["kind"]
    if kind == "npz":
        with np.load(path, allow_pickle=False) as archive:
            probabilities = safe_npz_array(archive, str(descriptor["probability_key"]))
            labels = (
                safe_npz_array(archive, str(descriptor["label_key"]))
                if descriptor.get("label_key")
                else None
            )
            identifiers = (
                safe_npz_array(archive, str(descriptor["id_key"])) if descriptor.get("id_key") else None
            )
            metadata = {
                key: safe_npz_scalar(archive, (key,))
                for key in (
                    "dataset_slug",
                    "data_id",
                    "model_name",
                    "split_name",
                    "fraction",
                    "resample",
                )
                if key in archive.files
            }
        return {
            "probabilities": probabilities,
            "labels": labels,
            "identifiers": identifiers,
            "metadata": metadata,
        }
    if kind in {"json", "json_gz"}:
        payload = read_json(path, default=None)
        if not isinstance(payload, dict):
            raise ValueError("JSON probability artifact must contain an object")
        key = str(descriptor.get("probability_key") or "probabilities")
        if key not in payload:
            raise KeyError(f"missing probability key {key!r}")
        metadata = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
        labels = payload.get(descriptor.get("label_key")) if descriptor.get("label_key") else None
        identifiers = payload.get(descriptor.get("id_key")) if descriptor.get("id_key") else None
        return {
            "probabilities": np.asarray(payload[key]),
            "labels": None if labels is None else np.asarray(labels),
            "identifiers": None if identifiers is None else np.asarray(identifiers),
            "metadata": metadata,
        }
    if kind == "npy":
        probabilities = np.load(path, allow_pickle=False)
        label_path = descriptor.get("label_path")
        labels = np.load(label_path, allow_pickle=False) if label_path else None
        return {
            "probabilities": probabilities,
            "labels": labels,
            "identifiers": None,
            "metadata": {},
        }
    raise ValueError(f"unsupported probability source kind: {kind}")


def coerce_labels(labels: Any, n_classes: int) -> np.ndarray:
    array = np.asarray(labels)
    if array.ndim != 1:
        array = array.reshape(-1)
    if array.dtype.kind in {"i", "u"}:
        result = array.astype(np.int64, copy=False)
    elif array.dtype.kind == "f":
        if not np.all(np.isfinite(array)) or not np.all(array == np.floor(array)):
            raise ValueError("floating labels must be finite integer-valued class indices")
        result = array.astype(np.int64)
    else:
        raise ValueError(
            "non-numeric labels require an explicit safe class-to-column mapping, which was not available"
        )
    if result.size and (int(result.min()) < 0 or int(result.max()) >= n_classes):
        raise ValueError(f"labels must be in [0, {n_classes - 1}]")
    return result


def validate_and_normalize_probabilities(
    probabilities: Any,
    chunk_size: int,
) -> tuple[np.ndarray, dict[str, Any]]:
    original = np.asarray(probabilities)
    if original.ndim != 2:
        raise ValueError(f"probability matrix must be two-dimensional, got shape {original.shape}")
    if original.shape[0] == 0 or original.shape[1] < 2:
        raise ValueError(f"probability matrix must have rows and at least two classes, got {original.shape}")
    if original.dtype.kind not in {"f", "i", "u"}:
        raise ValueError(f"probability matrix must be numeric, got dtype {original.dtype}")
    matrix = original.astype(np.float64, copy=False)
    finite = np.isfinite(matrix)
    nonfinite_count = int(matrix.size - int(finite.sum()))
    domain_violations = int(np.count_nonzero(finite & ((matrix < 0.0) | (matrix > 1.0))))
    if nonfinite_count:
        raise ValueError(f"probability matrix contains {nonfinite_count} non-finite values")
    row_sums_before = matrix.sum(axis=1, dtype=np.float64)
    if np.any(~np.isfinite(row_sums_before)):
        raise ValueError("probability row sums are non-finite")
    normalized = np.empty_like(matrix, dtype=np.float64)
    rows_changed = 0
    chunk_size = max(1, int(chunk_size))
    for start in range(0, matrix.shape[0], chunk_size):
        stop = min(matrix.shape[0], start + chunk_size)
        block = np.clip(matrix[start:stop], EPS, 1.0 - EPS)
        sums = block.sum(axis=1, keepdims=True, dtype=np.float64)
        if np.any(sums <= 0.0) or np.any(~np.isfinite(sums)):
            raise ValueError("clipped probability rows have invalid sums")
        block = block / sums
        normalized[start:stop] = block
        original_block = matrix[start:stop]
        changed = np.any(original_block != block, axis=1)
        rows_changed += int(np.count_nonzero(changed))
    row_sums_after = normalized.sum(axis=1, dtype=np.float64)
    validation = {
        "schema_valid": int(nonfinite_count == 0 and domain_violations == 0),
        "original_probability_dtype": str(original.dtype),
        "original_probability_min": float(matrix.min()),
        "original_probability_max": float(matrix.max()),
        "original_row_sum_min": float(row_sums_before.min()),
        "original_row_sum_max": float(row_sums_before.max()),
        "nonfinite_probability_count": nonfinite_count,
        "probability_domain_violation_count": domain_violations,
        "rows_changed_by_clip_or_renormalization": rows_changed,
        "max_row_sum_deviation_before": float(np.max(np.abs(row_sums_before - 1.0))),
        "max_row_sum_deviation_after": float(np.max(np.abs(row_sums_after - 1.0))),
    }
    return normalized, validation


def canonical_identifier(value: Any) -> str:
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, bool):
        return f"b:{int(value)}"
    if isinstance(value, int):
        return f"i:{value}"
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("example identifiers must be finite")
        return f"f:{format(value, '.17g')}"
    if isinstance(value, bytes):
        return "x:" + value.hex()
    return "s:" + str(value)


def hash_text_sequence(values: Sequence[str], sort_values: bool) -> str:
    digest = hashlib.sha256()
    sequence = sorted(values) if sort_values else list(values)
    digest.update(f"count={len(sequence)}\n".encode("utf-8"))
    for value in sequence:
        encoded = value.encode("utf-8")
        digest.update(len(encoded).to_bytes(8, "big"))
        digest.update(encoded)
    return digest.hexdigest()


def hash_example_identifiers(identifiers: Any) -> dict[str, Any]:
    if identifiers is None:
        return {
            "example_identifier_source": "unavailable",
            "example_identifier_count": 0,
            "duplicate_example_identifier_count": 0,
            "test_example_set_sha256": "",
            "test_example_order_sha256": "",
        }
    array = np.asarray(identifiers).reshape(-1)
    values = [canonical_identifier(value) for value in array]
    duplicate_count = len(values) - len(set(values))
    return {
        "example_identifier_source": "artifact_identifiers",
        "example_identifier_count": len(values),
        "duplicate_example_identifier_count": duplicate_count,
        "test_example_set_sha256": hash_text_sequence(values, sort_values=True),
        "test_example_order_sha256": hash_text_sequence(values, sort_values=False),
    }


def hash_labels(labels: np.ndarray) -> str:
    values = [f"i:{int(value)}" for value in labels]
    return hash_text_sequence(values, sort_values=False)


def finite_sample_oracle_aurc(n_examples: int, error_count: int) -> float:
    if n_examples <= 0:
        return math.nan
    correct_count = n_examples - error_count
    if error_count <= 0:
        return 0.0
    positions = np.arange(correct_count + 1, n_examples + 1, dtype=np.float64)
    cumulative_errors = np.arange(1, error_count + 1, dtype=np.float64)
    return float(np.sum(cumulative_errors / positions, dtype=np.float64) / n_examples)


def ranking_order(confidence: np.ndarray, errors: np.ndarray, variant: str, decimals: int) -> np.ndarray:
    n_examples = confidence.size
    original_order = np.arange(n_examples, dtype=np.int64)
    rounded = variant.endswith("_rounded")
    key = np.round(confidence, decimals=decimals) if rounded else confidence
    if variant.startswith("stable"):
        return np.argsort(-key, kind="stable")
    if variant.startswith("optimistic"):
        return np.lexsort((original_order, errors, -key))
    if variant.startswith("pessimistic"):
        return np.lexsort((original_order, -errors, -key))
    raise ValueError(f"unknown tie variant: {variant}")


def compute_case_metrics(
    labels: np.ndarray,
    probabilities: np.ndarray,
    round_decimals: int,
) -> tuple[dict[str, float], dict[str, dict[str, float]], dict[str, Any]]:
    n_examples = int(labels.size)
    predictions = np.argmax(probabilities, axis=1)
    errors = (predictions != labels).astype(np.int64)
    error_count = int(errors.sum())
    confidence = probabilities[np.arange(n_examples), predictions]
    true_probabilities = probabilities[np.arange(n_examples), labels]
    invariant = {
        "accuracy": float(1.0 - error_count / n_examples),
        "top1_error": float(error_count / n_examples),
        "nll": float(-np.mean(np.log(true_probabilities), dtype=np.float64)),
    }
    oracle_aurc = finite_sample_oracle_aurc(n_examples, error_count)
    variants = (
        "stable_exact",
        "optimistic_exact",
        "pessimistic_exact",
        "stable_rounded",
        "optimistic_rounded",
        "pessimistic_rounded",
    )
    ranked: dict[str, dict[str, float]] = {}
    for variant in variants:
        order = ranking_order(confidence, errors, variant, round_decimals)
        ordered_errors = errors[order].astype(np.float64, copy=False)
        cumulative = np.cumsum(ordered_errors, dtype=np.float64)
        denominators = np.arange(1, n_examples + 1, dtype=np.float64)
        risk_curve = cumulative / denominators
        values = {
            "aurc": float(np.mean(risk_curve, dtype=np.float64)),
            "oracle_aurc": oracle_aurc,
        }
        values["excess_aurc"] = max(0.0, values["aurc"] - oracle_aurc)
        for coverage in FIXED_COVERAGES:
            selected = max(1, int(math.ceil(coverage * n_examples)))
            values[f"risk_at_cov_{coverage:.2f}"] = float(risk_curve[selected - 1])
            values[f"coverage_at_cov_{coverage:.2f}"] = float(selected / n_examples)
        ranked[variant] = values
    exact_unique, exact_counts = np.unique(confidence, return_counts=True)
    rounded_confidence = np.round(confidence, decimals=round_decimals)
    rounded_unique, rounded_counts = np.unique(rounded_confidence, return_counts=True)
    tie_info = {
        "n_exact_confidence_values": int(exact_unique.size),
        "n_exact_tie_groups": int(np.count_nonzero(exact_counts > 1)),
        "n_examples_in_exact_ties": int(exact_counts[exact_counts > 1].sum()),
        "n_rounded_confidence_values": int(rounded_unique.size),
        "n_rounded_tie_groups": int(np.count_nonzero(rounded_counts > 1)),
        "n_examples_in_rounded_ties": int(rounded_counts[rounded_counts > 1].sum()),
    }
    return invariant, ranked, tie_info


def compute_legacy_stable_aurc(
    labels: np.ndarray,
    original_probabilities: Any,
    normalize_raw_rows: bool,
) -> float:
    rows = np.asarray(original_probabilities)
    if rows.ndim != 2 or rows.shape[0] != labels.size:
        raise ValueError("legacy parity calculation received an invalid probability shape")
    scored: list[tuple[float, float]] = []
    for label, original_row in zip(labels, rows):
        clean = [float(value) for value in original_row]
        if any(not math.isfinite(value) for value in clean):
            raise ValueError("legacy parity calculation encountered non-finite probabilities")
        if normalize_raw_rows:
            clean = [max(0.0, value) for value in clean]
            total = sum(clean)
            if total <= 0.0:
                clean = [1.0 / len(clean)] * len(clean)
            else:
                clean = [value / total for value in clean]
        prediction = max(range(len(clean)), key=clean.__getitem__)
        confidence = float(clean[prediction])
        correct = 1.0 if prediction == int(label) else 0.0
        scored.append((confidence, correct))
    scored.sort(key=lambda item: item[0], reverse=True)
    cumulative_errors = 0.0
    total_risk = 0.0
    for index, (_, correct) in enumerate(scored, start=1):
        cumulative_errors += 1.0 - correct
        total_risk += cumulative_errors / index
    return total_risk / len(scored)


def parse_float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null", "na", "n/a"}:
        return None
    try:
        result = float(text)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def field_lookup(fields: Sequence[str], aliases: Sequence[str]) -> str | None:
    lower = {field.lower(): field for field in fields}
    for alias in aliases:
        if alias.lower() in lower:
            return lower[alias.lower()]
    return None


def score_table_candidate(path: Path, fields: Sequence[str]) -> tuple[int, int, int, str] | None:
    dataset_col = field_lookup(fields, ("dataset", "dataset_slug", "dataset_id"))
    model_col = field_lookup(fields, ("base_model", "model", "model_name", "classifier"))
    fraction_col = field_lookup(fields, ("calibration_fraction", "fraction", "calib_fraction", "frac"))
    resample_col = field_lookup(fields, ("calibration_resample", "resample", "repeat", "rep"))
    action_col = field_lookup(fields, ("action", "calibrator", "method", "calibration_method"))
    metric_columns = [
        field
        for field in fields
        if field.lower() in {alias for aliases in METRIC_ALIASES.values() for alias in aliases}
        or any(field.lower().startswith(prefix) for prefix in ("risk_at_cov_", "coverage_", "threshold_", "delta_"))
    ]
    if not all((dataset_col, model_col, fraction_col, resample_col, action_col)) or not metric_columns:
        return None
    text = path.as_posix().lower()
    primary_bonus = 100 if "/exp/task_03/calibration_sweep_results.csv" in text else 0
    sweep_bonus = 30 if "sweep" in path.name.lower() else 0
    archive_penalty = 50 if "archive" in text or "revrun" in text else 0
    return primary_bonus + sweep_bonus - archive_penalty, len(metric_columns), -len(path.parts), text


def select_and_load_score_table(
    files: Sequence[Path],
    project_root: Path,
    roots: Sequence[Path],
    warnings: list[str],
) -> tuple[
    Path | None,
    list[str],
    dict[tuple[str, str, str, str, str], dict[str, str]],
    list[dict[str, Any]],
]:
    candidates: list[tuple[tuple[int, int, int, str], Path, list[str]]] = []
    schema_records: list[dict[str, Any]] = []
    for path in files:
        if normalized_suffix(path) != ".csv":
            continue
        fields, error = read_csv_header(path)
        if error:
            continue
        candidate = score_table_candidate(path, fields)
        if candidate is not None:
            candidates.append((candidate, path, fields))
            schema_records.append(
                {
                    "path": relative_display(path, project_root, roots),
                    "columns": fields,
                    "metric_columns": sorted(
                        [
                            field
                            for field in fields
                            if field.lower()
                            in {alias for aliases in METRIC_ALIASES.values() for alias in aliases}
                            or any(
                                field.lower().startswith(prefix)
                                for prefix in ("risk_at_cov_", "coverage_", "threshold_", "delta_")
                            )
                        ],
                        key=natural_key,
                    ),
                }
            )
    if not candidates:
        warnings.append("No long-form score table with canonical case fields was found.")
        return None, [], {}, schema_records
    _, selected, fields = max(candidates, key=lambda item: item[0])
    fields_read, rows, error = read_csv_rows(selected)
    if error:
        warnings.append(f"Could not read selected score table {selected}: {error}")
        return selected, fields, {}, schema_records
    dataset_col = field_lookup(fields_read, ("dataset", "dataset_slug", "dataset_id"))
    model_col = field_lookup(fields_read, ("base_model", "model", "model_name", "classifier"))
    fraction_col = field_lookup(fields_read, ("calibration_fraction", "fraction", "calib_fraction", "frac"))
    resample_col = field_lookup(fields_read, ("calibration_resample", "resample", "repeat", "rep"))
    action_col = field_lookup(fields_read, ("action", "calibrator", "method", "calibration_method"))
    status_col = field_lookup(fields_read, ("status", "state"))
    index: dict[tuple[str, str, str, str, str], dict[str, str]] = {}
    for row in rows:
        action = normalize_action(row.get(action_col, "")) if action_col else None
        fraction = normalize_fraction(row.get(fraction_col)) if fraction_col else None
        if action is None or fraction is None:
            continue
        if status_col and str(row.get(status_col, "")).strip().lower() not in {"", "ok", "complete", "completed", "success"}:
            continue
        key = (
            str(row.get(dataset_col, "")).strip(),
            str(row.get(model_col, "")).strip(),
            fraction_token(fraction),
            normalize_resample(row.get(resample_col)),
            action,
        )
        if all(key[:2]) and key not in index:
            index[key] = row
    return selected, fields, index, schema_records


def stored_metric_value(
    stored_row: Mapping[str, Any] | None,
    metric_name: str,
    fields: Sequence[str],
) -> tuple[float | None, str | None]:
    if stored_row is None:
        return None, None
    if metric_name == "top1_error":
        direct = field_lookup(fields, METRIC_ALIASES["top1_error"])
        if direct:
            value = parse_float(stored_row.get(direct))
            if value is not None:
                return value, direct
        accuracy_col = field_lookup(fields, METRIC_ALIASES["accuracy"])
        accuracy = parse_float(stored_row.get(accuracy_col)) if accuracy_col else None
        return (1.0 - accuracy, f"1-{accuracy_col}") if accuracy is not None else (None, None)
    aliases = METRIC_ALIASES.get(metric_name)
    if aliases:
        column = field_lookup(fields, aliases)
        value = parse_float(stored_row.get(column)) if column else None
        return value, column
    if metric_name.startswith("risk_at_cov_"):
        target = parse_float(metric_name.rsplit("_", 1)[-1])
        candidates = sorted(
            [field for field in fields if field.lower().startswith("risk_at_cov_")], key=natural_key
        )
        for candidate in candidates:
            coverage = parse_float(candidate.rsplit("_", 1)[-1])
            if target is not None and coverage is not None and abs(target - coverage) <= 1e-12:
                return parse_float(stored_row.get(candidate)), candidate
    return None, None


def metric_row(
    base: Mapping[str, Any],
    metric_name: str,
    value: float,
    tie_variant: str,
    n_examples: int,
    error_count: int,
    stored_row: Mapping[str, Any] | None,
    stored_fields: Sequence[str],
    stored_path: str,
    tolerance: float,
    coverage_target: float | None = None,
    coverage_realized: float | None = None,
) -> dict[str, Any]:
    comparable = tie_variant in {"invariant", "legacy_stable"}
    stored_value, stored_column = stored_metric_value(stored_row, metric_name, stored_fields)
    if stored_value is None:
        difference = None
        comparison_status = "stored_metric_unavailable"
    elif not comparable:
        difference = None
        comparison_status = "not_comparable_tie_variant"
    else:
        difference = abs(float(value) - stored_value)
        comparison_status = "agree" if difference <= tolerance else "disagree"
    if metric_name.startswith("risk_at_cov_"):
        metric_family = "fixed_coverage_risk"
    elif metric_name in {"aurc", "oracle_aurc", "excess_aurc"}:
        metric_family = "risk_coverage"
    elif metric_name == "nll":
        metric_family = "probabilistic"
    else:
        metric_family = "top1"
    return {
        "canonical_key": "",
        "case_key": "",
        "dataset": base["dataset"],
        "dataset_family": base["dataset_family"],
        "base_model": base["base_model"],
        "calibration_fraction": base["calibration_fraction"],
        "calibration_resample": base["calibration_resample"],
        "genuine_outer_split": "",
        "action": base["action"],
        "metric_name": metric_name,
        "metric_family": metric_family,
        "tie_variant": tie_variant,
        "coverage_target": coverage_target,
        "coverage_realized": coverage_realized,
        "value": float(value),
        "n_examples": n_examples,
        "error_count": error_count,
        "oracle_error_count": error_count,
        "stored_value": stored_value,
        "absolute_difference": difference,
        "agreement_tolerance": tolerance if comparable and stored_value is not None else None,
        "comparison_status": comparison_status,
        "stored_metric_column": stored_column,
        "stored_score_artifact": stored_path if stored_row is not None else "",
        "_test_hash": base["_test_hash"],
    }


def canonical_key_for(row: Mapping[str, Any]) -> tuple[str, str]:
    fraction = fraction_token(row["calibration_fraction"])
    case_key = "|".join(
        (
            str(row["dataset"]),
            str(row["dataset_family"]),
            str(row["base_model"]),
            fraction,
            str(row["calibration_resample"]),
            str(row["genuine_outer_split"]),
        )
    )
    return case_key, case_key + "|" + str(row["action"])


def load_split_grid(files: Sequence[Path], warnings: list[str]) -> dict[str, list[tuple[float, str]]]:
    result: dict[str, set[tuple[float, str]]] = defaultdict(set)
    candidates = [path for path in files if path.name.lower() == "split_cases.json"]
    for path in sorted(candidates, key=primary_path_priority):
        payload = read_json(path, default=None)
        if not isinstance(payload, list):
            continue
        dataset = path.parent.name
        for entry in payload:
            if not isinstance(entry, dict):
                continue
            fraction_value = (
                entry["fraction"] if "fraction" in entry else entry.get("calibration_fraction")
            )
            resample_value = (
                entry["resample"] if "resample" in entry else entry.get("calibration_resample")
            )
            fraction = normalize_fraction(fraction_value)
            resample = normalize_resample(resample_value)
            if fraction is not None and resample != "unknown":
                result[dataset].add((fraction, resample))
    return {dataset: sorted(values, key=lambda item: (item[0], natural_key(item[1]))) for dataset, values in result.items()}


def find_reported_missing_cases(
    files: Sequence[Path],
    expected_base_cases: set[tuple[str, str, str, str]],
    complete_actions: Mapping[tuple[str, str, str, str], set[str]],
) -> tuple[list[tuple[str, str, str, str]], str]:
    candidates = [path for path in files if path.name.lower() == "missing_cases_enumerated.csv"]
    if candidates:
        selected = min(candidates, key=primary_path_priority)
        fields, rows, error = read_csv_rows(selected)
        if not error:
            dataset_col = field_lookup(fields, ("dataset", "dataset_slug"))
            model_col = field_lookup(fields, ("base_model", "model", "model_name"))
            fraction_col = field_lookup(fields, ("calibration_fraction", "fraction", "frac"))
            resample_col = field_lookup(fields, ("calibration_resample", "resample", "repeat"))
            parsed: list[tuple[str, str, str, str]] = []
            if all((dataset_col, model_col, fraction_col, resample_col)):
                for row in rows:
                    fraction = normalize_fraction(row.get(fraction_col))
                    if fraction is None:
                        continue
                    parsed.append(
                        (
                            str(row.get(dataset_col, "")).strip(),
                            str(row.get(model_col, "")).strip(),
                            fraction_token(fraction),
                            normalize_resample(row.get(resample_col)),
                        )
                    )
            if parsed:
                return sorted(set(parsed)), str(selected)
    missing = [
        key
        for key in expected_base_cases
        if "mnist" in key[0].lower() and complete_actions.get(key, set()) != set(REQUIRED_ACTIONS)
    ]
    return sorted(missing), "derived_from_expected_grid"


def mathematical_metric_range(metric_name: str, n_classes: int) -> tuple[float, float]:
    if metric_name == "nll":
        minimum_probability = EPS / (EPS + max(1, n_classes - 1) * (1.0 - EPS))
        return 0.0, -math.log(minimum_probability)
    return 0.0, 1.0


def package_versions() -> dict[str, str]:
    names = (
        "numpy",
        "pandas",
        "scipy",
        "scikit-learn",
        "torch",
        "transformers",
        "datasets",
        "peft",
        "accelerate",
    )
    result: dict[str, str] = {}
    for name in names:
        try:
            result[name] = importlib_metadata.version(name)
        except importlib_metadata.PackageNotFoundError:
            result[name] = "not_installed"
        except Exception as exc:
            result[name] = f"unavailable: {type(exc).__name__}: {exc}"
    return result


def discover_seed_evidence(files: Sequence[Path], project_root: Path, roots: Sequence[Path]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    key_pattern = re.compile(r"(?i)(?:^|[\"'])(seed|random_state)(?:[\"']|$)")
    assignment_pattern = re.compile(r"(?i)\b(seed|random_state)\b\s*[:=]\s*([0-9]+)")
    for path in files:
        if normalized_suffix(path) not in {".json", ".py", ".yaml", ".yml", ".toml", ".cfg", ".ini"}:
            continue
        try:
            if path.stat().st_size > 5_000_000:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        matches = assignment_pattern.findall(text)
        if not matches and not key_pattern.search(text):
            continue
        values = sorted({int(value) for _, value in matches})
        records.append(
            {
                "path": relative_display(path, project_root, roots),
                "values": values,
                "has_seed_key_without_literal_value": not bool(values),
            }
        )
        if len(records) >= 100:
            break
    return records


def source_specification(files: Sequence[Path], project_root: Path, roots: Sequence[Path]) -> dict[str, Any]:
    sources = [path for path in files if normalized_suffix(path) == ".py"]
    result: dict[str, Any] = {
        "temperature_scaled": {
            "objective": "unresolved",
            "optimizer": "unresolved",
            "evidence_path": "",
        },
        "diagonal_calibrated": {
            "objective": "unresolved",
            "optimizer": "unresolved",
            "evidence_path": "",
        },
    }
    for path in sorted(sources, key=primary_path_priority):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        display = relative_display(path, project_root, roots)
        if "fit_temperature_scaling" in text and "temperature_objective" in text:
            result["temperature_scaled"] = {
                "objective": "mean multiclass NLL on the calibration observations",
                "optimizer": (
                    "bounded golden-section search over log-temperature in "
                    "[log(0.05), log(20.0)], up to 48 iterations, interval tolerance 1e-4"
                ),
                "evidence_path": display,
            }
        if "fit_dirichlet_multiclass" in text and "diagonal_softmax_log_probs" in text:
            result["diagonal_calibrated"] = {
                "objective": "mean multiclass NLL plus L2 penalty toward unit diagonal scales",
                "optimizer": (
                    "full-batch gradient descent, max_iter=40, learning_rate=0.05, "
                    "L2=1e-4 on diagonal scales"
                ),
                "evidence_path": display,
            }
        if all(result[action]["objective"] != "unresolved" for action in result):
            break
    return result


def parameter_summary(canonical_rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    temperatures: list[float] = []
    diagonal_dimensions: list[int] = []
    variants: Counter[str] = Counter()
    parameter_key_sets: dict[str, Counter[tuple[str, ...]]] = defaultdict(Counter)
    for row in canonical_rows:
        action = str(row["action"])
        raw = row.get("calibrator_parameters_json")
        if not raw:
            continue
        try:
            payload = json.loads(str(raw))
        except Exception:
            continue
        if not isinstance(payload, dict):
            continue
        parameter_key_sets[action][tuple(sorted(payload))] += 1
        if action == "temperature_scaled":
            value = parse_float(payload.get("temperature"))
            if value is not None:
                temperatures.append(value)
        if action == "diagonal_calibrated":
            scales = payload.get("scales")
            if isinstance(scales, list):
                diagonal_dimensions.append(len(scales))
            if payload.get("variant") is not None:
                variants[str(payload["variant"])] += 1
    return {
        "temperature_scaled": {
            "count_with_temperature": len(temperatures),
            "temperature_min": min(temperatures) if temperatures else None,
            "temperature_max": max(temperatures) if temperatures else None,
            "parameter_key_sets": [
                {"keys": list(keys), "count": count}
                for keys, count in sorted(parameter_key_sets["temperature_scaled"].items())
            ],
        },
        "diagonal_calibrated": {
            "count_with_scales": len(diagonal_dimensions),
            "scale_dimension_min": min(diagonal_dimensions) if diagonal_dimensions else None,
            "scale_dimension_max": max(diagonal_dimensions) if diagonal_dimensions else None,
            "variants": dict(sorted(variants.items())),
            "parameter_key_sets": [
                {"keys": list(keys), "count": count}
                for keys, count in sorted(parameter_key_sets["diagonal_calibrated"].items())
            ],
        },
    }


def make_research_seeds(
    split_rows: Sequence[Mapping[str, Any]],
    metrics_rows: Sequence[Mapping[str, Any]],
    output_prefix: str,
) -> list[dict[str, Any]]:
    seeds: list[dict[str, Any]] = []
    groups: dict[tuple[str, str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for row in split_rows:
        groups[(str(row["dataset"]), str(row["base_model"]), fraction_token(row["calibration_fraction"]))].append(row)
    repeated_groups = 0
    shared_groups = 0
    for rows in groups.values():
        resamples = {str(row["calibration_resample"]) for row in rows}
        hashes = {str(row["test_example_set_sha256"]) for row in rows if row["test_example_set_sha256"]}
        if len(resamples) > 1:
            repeated_groups += 1
            if len(hashes) == 1:
                shared_groups += 1
    if repeated_groups and shared_groups == repeated_groups:
        datasets = sorted({str(row["dataset"]) for row in split_rows})
        seeds.append(
            {
                "title": "Calibration resamples provide no repeated outer-test-split evidence",
                "summary": (
                    f"All {shared_groups} dataset-model-fraction groups with multiple calibration-resample labels "
                    "reuse the same hashed test-example set. The repetitions quantify calibration-subsample "
                    "variation conditional on one held-out test set, not variation across genuine outer splits."
                ),
                "seed_type": "broken_assumption",
                "trigger": (
                    f"Identifier hashing found one test-example-set hash across every repeated-resample group "
                    f"spanning {len(datasets)} datasets."
                ),
                "follow_up_questions": [
                    "How much do skip-policy conclusions change under genuinely repeated train/test splits?",
                    "Can calibration-subsample uncertainty and outer-test-sampling uncertainty be decomposed separately?",
                    "Which dataset properties amplify the gap between conditional and repeated-split uncertainty?",
                ],
                "tags": [
                    "selective-classification",
                    "calibration",
                    "split-independence",
                    "uncertainty",
                    "reproducibility",
                ],
                "confidence": 0.99,
                "evidence_paths": [f"{output_prefix}/split_independence_audit.csv"],
            }
        )
    metric_index: dict[tuple[str, str], float] = {}
    for row in metrics_rows:
        if row["metric_name"] == "aurc" and row["tie_variant"] in {
            "optimistic_exact",
            "pessimistic_exact",
        }:
            metric_index[(str(row["canonical_key"]), str(row["tie_variant"]))] = float(row["value"])
    widths = [
        metric_index[(key, "pessimistic_exact")] - metric_index[(key, "optimistic_exact")]
        for key, variant in list(metric_index)
        if variant == "optimistic_exact" and (key, "pessimistic_exact") in metric_index
    ]
    material = [value for value in widths if value >= 0.01]
    if widths and material and len(material) / len(widths) >= 0.05:
        seeds.append(
            {
                "title": "Confidence ties materially change finite-sample selective-risk estimates",
                "summary": (
                    f"Exact-tie pessimistic versus optimistic AURC differs by at least 0.01 in "
                    f"{len(material)} of {len(widths)} audited action-cases; the largest difference is "
                    f"{max(widths):.6g}. A single implicit tie convention can therefore mask selective-risk sensitivity."
                ),
                "seed_type": "sensitivity_result",
                "trigger": "At least 5% of audited action-cases had exact-tie AURC width of 0.01 or larger.",
                "follow_up_questions": [
                    "Which model families and probability discretization mechanisms create the largest tie sensitivity?",
                    "Do randomized or tie-averaged risk-coverage estimators yield more stable policy targets?",
                    "Can uncertainty intervals incorporate ambiguity induced by tied confidence scores?",
                ],
                "tags": ["aurc", "ties", "selective-risk", "random-forest", "finite-sample"],
                "confidence": 0.95,
                "evidence_paths": [f"{output_prefix}/metrics_long.csv"],
            }
        )
    return seeds


def run_audit(args: argparse.Namespace) -> dict[str, Any]:
    if args.chunk_size <= 0:
        raise ValueError("--chunk-size must be positive")
    if args.checksum_chunk_bytes <= 0:
        raise ValueError("--checksum-chunk-bytes must be positive")
    if args.confidence_round_decimals < 0 or args.confidence_round_decimals > 15:
        raise ValueError("--confidence-round-decimals must be between 0 and 15")
    if args.agreement_tolerance < 0:
        raise ValueError("--agreement-tolerance must be nonnegative")

    script_path = Path(__file__).resolve()
    task_dir = Path.cwd().resolve()
    project_root, inferred_exp_root = derive_project_root(script_path)
    roots = [Path(value).expanduser().resolve() for value in args.root] if args.root else [project_root]
    output_dir = (task_dir / args.output_dir).resolve()
    if not path_is_within(output_dir, task_dir):
        raise ValueError("--output-dir must resolve inside the current task directory")
    output_dir.mkdir(parents=True, exist_ok=True)
    output_prefix = Path(args.output_dir).as_posix().rstrip("/")
    generated_top_level = [
        task_dir / "results.json",
        task_dir / "research_seed.json",
        task_dir / "research_seeds.json",
    ]
    warnings: list[str] = []
    audit_errors: list[dict[str, Any]] = []

    safe_print("[audit] discovering local artifacts")
    files = discover_files(roots, [output_dir, *generated_top_level], warnings)
    if not files:
        raise FileNotFoundError("No supported local artifacts were found under the configured roots")
    category_counts = Counter(classify_artifact(path) for path in files)
    suffix_counts = Counter(normalized_suffix(path) for path in files)
    safe_print(f"[audit] found {len(files)} supported files")

    safe_print("[audit] inspecting real schemas before indexing fields")
    schema_catalog = build_schema_catalog(files, project_root, roots)
    manifest_path = select_manifest(files)
    manifest, dataset_metadata = load_dataset_manifest(manifest_path, warnings)
    score_path, score_fields, score_index, score_candidates = select_and_load_score_table(
        files, project_root, roots, warnings
    )
    score_display = relative_display(score_path, project_root, roots) if score_path else ""
    split_grid = load_split_grid(files, warnings)

    safe_print("[audit] discovering raw and calibrated probability sources")
    split_sources, action_sources, duplicate_sources = discover_prediction_sources(
        files, project_root, roots, warnings
    )
    base_keys = sorted(
        {
            key[:4]
            for key in action_sources
            if key[4] == "raw" and (*key[:4], "test") in split_sources
        },
        key=lambda item: (item[0], item[1], float(item[2]), natural_key(item[3])),
    )
    if not base_keys:
        raise RuntimeError("No raw test probability sources with labels were available for metric reconstruction")

    for dataset in sorted({key[0] for key in base_keys}):
        if dataset not in dataset_metadata:
            dataset_metadata[dataset] = {
                "dataset_slug": dataset,
                "dataset_name": dataset,
                "version": None,
                "status": "inferred_from_prediction_artifacts",
            }
    family_map: dict[str, tuple[str, str]] = {
        dataset: family_for_dataset(dataset, metadata)
        for dataset, metadata in sorted(dataset_metadata.items())
    }

    canonical_rows: list[dict[str, Any]] = []
    metrics_rows: list[dict[str, Any]] = []
    split_rows: list[dict[str, Any]] = []
    tie_records: list[dict[str, Any]] = []
    action_sets_by_base: dict[tuple[str, str, str, str], set[str]] = defaultdict(set)
    case_row_lookup: dict[tuple[str, str, str, str, str], dict[str, Any]] = {}

    safe_print(f"[audit] reconstructing metrics for {len(base_keys)} cached case pairs")
    for case_number, base_key in enumerate(base_keys, start=1):
        dataset, model, fraction_text, resample = base_key
        raw_descriptor = split_sources.get((*base_key, "test"))
        calibration_descriptor = split_sources.get((*base_key, "calibration"))
        if raw_descriptor is None:
            continue
        metadata = dataset_metadata.get(dataset, {})
        dataset_family, _ = family_map[dataset]
        fraction = float(fraction_text)
        try:
            raw_payload = load_probability_source(raw_descriptor)
            raw_probabilities, raw_validation = validate_and_normalize_probabilities(
                raw_payload["probabilities"], args.chunk_size
            )
            if raw_payload["labels"] is None:
                raise ValueError("raw test probability artifact has no labels")
            labels = coerce_labels(raw_payload["labels"], raw_probabilities.shape[1])
            if labels.size != raw_probabilities.shape[0]:
                raise ValueError(
                    f"label/probability row mismatch: {labels.size} vs {raw_probabilities.shape[0]}"
                )
            identifier_info = hash_example_identifiers(raw_payload.get("identifiers"))
            if (
                identifier_info["example_identifier_count"]
                and identifier_info["example_identifier_count"] != labels.size
            ):
                raise ValueError("example identifier count does not match test probability rows")
            label_hash = hash_labels(labels)
        except Exception as exc:
            audit_errors.append(
                {
                    "dataset": dataset,
                    "base_model": model,
                    "calibration_fraction": fraction,
                    "calibration_resample": resample,
                    "action": "raw",
                    "stage": "load_and_validate_raw_test",
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
            continue

        calibration_rows = None
        calibration_schema_valid = None
        if calibration_descriptor is not None:
            try:
                calibration_payload = load_probability_source(calibration_descriptor)
                calibration_probabilities, calibration_validation = validate_and_normalize_probabilities(
                    calibration_payload["probabilities"], args.chunk_size
                )
                calibration_rows = int(calibration_probabilities.shape[0])
                calibration_schema_valid = int(calibration_validation["schema_valid"])
                if calibration_payload["labels"] is not None:
                    calibration_labels = coerce_labels(
                        calibration_payload["labels"], calibration_probabilities.shape[1]
                    )
                    if calibration_labels.size != calibration_rows:
                        raise ValueError("calibration label/probability row mismatch")
            except Exception as exc:
                calibration_schema_valid = 0
                audit_errors.append(
                    {
                        "dataset": dataset,
                        "base_model": model,
                        "calibration_fraction": fraction,
                        "calibration_resample": resample,
                        "stage": "validate_calibration_artifact",
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )

        split_rows.append(
            {
                "dataset": dataset,
                "dataset_family": dataset_family,
                "base_model": model,
                "calibration_fraction": fraction,
                "calibration_resample": resample,
                "test_example_set_sha256": identifier_info["test_example_set_sha256"],
                "test_example_order_sha256": identifier_info["test_example_order_sha256"],
                "test_label_sha256": label_hash,
                "example_identifier_source": identifier_info["example_identifier_source"],
                "test_example_count": int(labels.size),
                "genuine_outer_split": "",
                "genuine_outer_split_index": "",
                "outer_split_source": (
                    "hashed_test_example_identifiers"
                    if identifier_info["test_example_set_sha256"]
                    else "unresolved_no_example_identifiers"
                ),
                "outer_split_inferred_from_calibration_resample": 0,
                "raw_test_probability_artifact": raw_descriptor["display_path"],
            }
        )

        for action in REQUIRED_ACTIONS:
            descriptor = raw_descriptor if action == "raw" else action_sources.get((*base_key, action))
            if descriptor is None:
                continue
            try:
                if action == "raw":
                    probabilities = raw_probabilities
                    validation = raw_validation
                    action_metadata = raw_payload.get("metadata") or {}
                    original_probabilities_for_legacy = raw_payload["probabilities"]
                else:
                    action_payload = load_probability_source(descriptor)
                    original_probabilities_for_legacy = action_payload["probabilities"]
                    probabilities, validation = validate_and_normalize_probabilities(
                        action_payload["probabilities"], args.chunk_size
                    )
                    action_metadata = action_payload.get("metadata") or {}
                    if probabilities.shape != raw_probabilities.shape:
                        raise ValueError(
                            f"calibrated/raw probability shape mismatch: "
                            f"{probabilities.shape} vs {raw_probabilities.shape}"
                        )
                    if action_payload["labels"] is not None:
                        action_labels = coerce_labels(action_payload["labels"], probabilities.shape[1])
                        if not np.array_equal(action_labels, labels):
                            raise ValueError("calibrated action labels disagree with raw test labels")
                    if action_payload["identifiers"] is not None:
                        action_ids = hash_example_identifiers(action_payload["identifiers"])
                        if (
                            action_ids["test_example_order_sha256"]
                            and action_ids["test_example_order_sha256"]
                            != identifier_info["test_example_order_sha256"]
                        ):
                            raise ValueError("calibrated action example identifiers disagree with raw test order")
                invariant, ranked, tie_info = compute_case_metrics(
                    labels, probabilities, args.confidence_round_decimals
                )
                legacy_stable_aurc = compute_legacy_stable_aurc(
                    labels,
                    original_probabilities_for_legacy,
                    normalize_raw_rows=action == "raw",
                )
                error_count = int(round(invariant["top1_error"] * labels.size))
                stored_row = score_index.get((*base_key, action))
                parameters = (
                    action_metadata.get("params")
                    if isinstance(action_metadata, dict) and isinstance(action_metadata.get("params"), dict)
                    else {"name": "raw"} if action == "raw" else {}
                )
                action_path = descriptor["display_path"]
                artifact_locations = sorted(
                    {
                        raw_descriptor["display_path"],
                        action_path,
                        calibration_descriptor["display_path"] if calibration_descriptor else "",
                        score_display if stored_row is not None else "",
                    }
                    - {""}
                )
                base_row = {
                    "canonical_key": "",
                    "case_key": "",
                    "dataset": dataset,
                    "dataset_family": dataset_family,
                    "task_id": metadata.get("task_id"),
                    "data_id": metadata.get("data_id"),
                    "dataset_name": metadata.get("dataset_name") or dataset,
                    "dataset_version": metadata.get("version"),
                    "base_model": model,
                    "calibration_fraction": fraction,
                    "calibration_resample": resample,
                    "genuine_outer_split": "",
                    "genuine_outer_split_index": "",
                    "outer_split_source": (
                        "hashed_test_example_identifiers"
                        if identifier_info["test_example_set_sha256"]
                        else "unresolved_no_example_identifiers"
                    ),
                    "outer_split_inferred_from_calibration_resample": 0,
                    "action": action,
                    "source_action": descriptor.get("source_action") or action,
                    "artifact_status": "valid",
                    "schema_valid": int(validation["schema_valid"]),
                    "n_examples": int(labels.size),
                    "n_classes": int(probabilities.shape[1]),
                    **identifier_info,
                    "test_label_sha256": label_hash,
                    "raw_test_probability_artifact": raw_descriptor["display_path"],
                    "action_probability_artifact": action_path,
                    "calibration_probability_artifact": (
                        calibration_descriptor["display_path"] if calibration_descriptor else ""
                    ),
                    "stored_score_artifact": score_display if stored_row is not None else "",
                    "artifact_locations": artifact_locations,
                    "probability_key": descriptor.get("probability_key"),
                    "label_key": raw_descriptor.get("label_key"),
                    "example_id_key": raw_descriptor.get("id_key"),
                    **validation,
                    "calibration_rows": calibration_rows,
                    "calibration_schema_valid": calibration_schema_valid,
                    "calibrator_parameters_json": json.dumps(
                        clean_json_value(parameters), sort_keys=True, separators=(",", ":")
                    ),
                    "provenance_status": "",
                    "unresolved_provenance_fields": "",
                    "_test_hash": identifier_info["test_example_set_sha256"],
                }
                canonical_rows.append(base_row)
                case_row_lookup[(*base_key, action)] = base_row
                action_sets_by_base[base_key].add(action)
                tie_records.append(
                    {
                        "dataset": dataset,
                        "base_model": model,
                        "calibration_fraction": fraction,
                        "calibration_resample": resample,
                        "action": action,
                        **tie_info,
                    }
                )
                for metric_name in ("accuracy", "top1_error", "nll"):
                    metrics_rows.append(
                        metric_row(
                            base_row,
                            metric_name,
                            invariant[metric_name],
                            "invariant",
                            int(labels.size),
                            error_count,
                            stored_row,
                            score_fields,
                            score_display,
                            args.agreement_tolerance,
                        )
                    )
                metrics_rows.append(
                    metric_row(
                        base_row,
                        "aurc",
                        legacy_stable_aurc,
                        "legacy_stable",
                        int(labels.size),
                        error_count,
                        stored_row,
                        score_fields,
                        score_display,
                        args.agreement_tolerance,
                    )
                )
                for variant, values in ranked.items():
                    for metric_name in ("aurc", "oracle_aurc", "excess_aurc"):
                        metrics_rows.append(
                            metric_row(
                                base_row,
                                metric_name,
                                values[metric_name],
                                variant,
                                int(labels.size),
                                error_count,
                                stored_row,
                                score_fields,
                                score_display,
                                args.agreement_tolerance,
                            )
                        )
                    for coverage in FIXED_COVERAGES:
                        metric_name = f"risk_at_cov_{coverage:.2f}"
                        metrics_rows.append(
                            metric_row(
                                base_row,
                                metric_name,
                                values[metric_name],
                                variant,
                                int(labels.size),
                                error_count,
                                stored_row,
                                score_fields,
                                score_display,
                                args.agreement_tolerance,
                                coverage_target=coverage,
                                coverage_realized=values[f"coverage_at_cov_{coverage:.2f}"],
                            )
                        )
            except Exception as exc:
                audit_errors.append(
                    {
                        "dataset": dataset,
                        "base_model": model,
                        "calibration_fraction": fraction,
                        "calibration_resample": resample,
                        "action": action,
                        "stage": "load_validate_and_compute_action",
                        "artifact": descriptor["display_path"],
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )
        if case_number == 1 or case_number % 25 == 0 or case_number == len(base_keys):
            safe_print(f"[audit] processed {case_number}/{len(base_keys)} case pairs")

    if not canonical_rows:
        raise RuntimeError("Prediction sources were found, but no valid canonical action rows could be constructed")

    split_hashes_by_dataset: dict[str, set[str]] = defaultdict(set)
    for row in split_rows:
        if row["test_example_set_sha256"]:
            split_hashes_by_dataset[str(row["dataset"])].add(str(row["test_example_set_sha256"]))
    outer_map: dict[tuple[str, str], tuple[str, int]] = {}
    for dataset, hashes in split_hashes_by_dataset.items():
        for index, split_hash in enumerate(sorted(hashes)):
            outer_map[(dataset, split_hash)] = (f"outer_{index:03d}_{split_hash[:12]}", index)

    for row in [*canonical_rows, *metrics_rows, *split_rows]:
        split_hash = str(row.get("_test_hash") or row.get("test_example_set_sha256") or "")
        outer = outer_map.get((str(row["dataset"]), split_hash))
        if outer is None:
            row["genuine_outer_split"] = "unknown"
            row["genuine_outer_split_index"] = ""
        else:
            row["genuine_outer_split"], row["genuine_outer_split_index"] = outer
        if "action" in row:
            case_key, canonical_key = canonical_key_for(row)
            row["case_key"] = case_key
            row["canonical_key"] = canonical_key
        row.pop("_test_hash", None)

    split_group_summary: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in split_rows:
        group_key = (
            str(row["dataset"]),
            str(row["base_model"]),
            fraction_token(row["calibration_fraction"]),
        )
        group = split_group_summary.setdefault(
            group_key, {"resamples": set(), "hashes": set(), "orders": set()}
        )
        group["resamples"].add(str(row["calibration_resample"]))
        if row["test_example_set_sha256"]:
            group["hashes"].add(str(row["test_example_set_sha256"]))
        if row["test_example_order_sha256"]:
            group["orders"].add(str(row["test_example_order_sha256"]))
    for row in split_rows:
        group = split_group_summary[
            (str(row["dataset"]), str(row["base_model"]), fraction_token(row["calibration_fraction"]))
        ]
        row["n_calibration_resamples_in_group"] = len(group["resamples"])
        row["n_unique_test_example_sets_in_group"] = len(group["hashes"])
        row["n_unique_test_example_orders_in_group"] = len(group["orders"])
        if not group["hashes"]:
            row["independence_classification"] = "unresolved_no_example_identifiers"
        elif len(group["resamples"]) > 1 and len(group["hashes"]) == 1:
            row["independence_classification"] = "shared_test_across_calibration_resamples"
        elif len(group["hashes"]) > 1:
            row["independence_classification"] = "multiple_genuine_outer_test_sets"
        else:
            row["independence_classification"] = "single_observation"

    canonical_rows.sort(
        key=lambda row: (
            str(row["dataset"]),
            str(row["base_model"]),
            float(row["calibration_fraction"]),
            natural_key(str(row["calibration_resample"])),
            str(row["genuine_outer_split"]),
            REQUIRED_ACTIONS.index(str(row["action"])),
        )
    )
    metrics_rows.sort(
        key=lambda row: (
            str(row["canonical_key"]),
            str(row["metric_name"]),
            str(row["tie_variant"]),
        )
    )
    split_rows.sort(
        key=lambda row: (
            str(row["dataset"]),
            str(row["base_model"]),
            float(row["calibration_fraction"]),
            natural_key(str(row["calibration_resample"])),
        )
    )
    canonical_keys = [str(row["canonical_key"]) for row in canonical_rows]
    unique_canonical_keys = len(canonical_keys) == len(set(canonical_keys))

    models = sorted({key[1] for key in base_keys})
    global_observed_grid = sorted(
        {
            (float(key[2]), key[3])
            for key in base_keys
        },
        key=lambda item: (item[0], natural_key(item[1])),
    )
    manifest_datasets = sorted(dataset_metadata) if dataset_metadata else sorted({key[0] for key in base_keys})
    expected_base_cases: set[tuple[str, str, str, str]] = set()
    for dataset in manifest_datasets:
        grid = split_grid.get(dataset) or global_observed_grid
        for model in models:
            for fraction, resample in grid:
                expected_base_cases.add((dataset, model, fraction_token(fraction), resample))

    reported_missing, reported_missing_source = find_reported_missing_cases(
        files, expected_base_cases, action_sets_by_base
    )
    mnist_missingness_rows: list[dict[str, Any]] = []
    for base_key in reported_missing:
        dataset, model, fraction_text, resample = base_key
        recovered_actions = sorted(action_sets_by_base.get(base_key, set()), key=lambda action: REQUIRED_ACTIONS.index(action))
        missing_actions = [action for action in REQUIRED_ACTIONS if action not in recovered_actions]
        status = "recovered" if not missing_actions else "unrecoverable"
        related = [
            row for row in canonical_rows
            if (
                row["dataset"],
                row["base_model"],
                fraction_token(row["calibration_fraction"]),
                str(row["calibration_resample"]),
            )
            == base_key
        ]
        mnist_missingness_rows.append(
            {
                "reported_case_key": "|".join(base_key),
                "dataset": dataset,
                "dataset_family": family_map.get(dataset, ("unknown", ""))[0],
                "base_model": model,
                "calibration_fraction": float(fraction_text),
                "calibration_resample": resample,
                "classification": status,
                "recovered_actions": recovered_actions,
                "missing_actions": missing_actions,
                "recovery_evidence_paths": sorted(
                    {
                        location
                        for row in related
                        for location in row.get("artifact_locations", [])
                    }
                ),
                "reason": (
                    "all required cached actions were found and validated"
                    if status == "recovered"
                    else "one or more required cached probability actions are absent or invalid"
                ),
                "reported_missing_source": reported_missing_source,
            }
        )

    non_mnist_datasets = [
        dataset for dataset in manifest_datasets if "mnist" not in dataset.lower()
    ]
    cells_by_dataset: dict[str, set[tuple[str, str, str, str]]] = defaultdict(set)
    canonical_by_dataset_cell: dict[tuple[str, tuple[str, str, str, str]], dict[str, Any]] = {}
    for row in canonical_rows:
        if row["artifact_status"] != "valid":
            continue
        cell = (
            str(row["base_model"]),
            fraction_token(row["calibration_fraction"]),
            str(row["calibration_resample"]),
            str(row["action"]),
        )
        dataset = str(row["dataset"])
        cells_by_dataset[dataset].add(cell)
        canonical_by_dataset_cell[(dataset, cell)] = row
    if non_mnist_datasets:
        common_cells = set.intersection(
            *(cells_by_dataset.get(dataset, set()) for dataset in non_mnist_datasets)
        )
    else:
        common_cells = set()
    common_grid_rows: list[dict[str, Any]] = []
    for dataset in sorted(non_mnist_datasets):
        for cell in sorted(common_cells, key=lambda value: (value[0], float(value[1]), natural_key(value[2]), value[3])):
            row = canonical_by_dataset_cell[(dataset, cell)]
            common_grid_rows.append(
                {
                    "canonical_key": row["canonical_key"],
                    "case_key": row["case_key"],
                    "dataset": dataset,
                    "dataset_family": row["dataset_family"],
                    "base_model": row["base_model"],
                    "calibration_fraction": row["calibration_fraction"],
                    "calibration_resample": row["calibration_resample"],
                    "genuine_outer_split": row["genuine_outer_split"],
                    "action": row["action"],
                    "common_grid_cell": "|".join(cell),
                    "n_datasets_in_common_grid": len(non_mnist_datasets),
                    "cell_complete_across_datasets": 1,
                    "mnist_excluded": 1,
                }
            )
    common_grid_missing_cells = 0
    for dataset in non_mnist_datasets:
        common_grid_missing_cells += len(common_cells - cells_by_dataset.get(dataset, set()))
    expected_non_mnist_cells = {
        (model, fraction_token(fraction), resample, action)
        for model in models
        for fraction, resample in global_observed_grid
        for action in REQUIRED_ACTIONS
    }
    dropped_common_cells = expected_non_mnist_cells - common_cells

    dataset_family_rows: list[dict[str, Any]] = []
    for dataset in sorted(dataset_metadata):
        metadata = dataset_metadata[dataset]
        family, rule = family_map[dataset]
        dataset_family_rows.append(
            {
                "dataset": dataset,
                "dataset_family": family,
                "family_assignment_rule": rule,
                "task_id": metadata.get("task_id"),
                "data_id": metadata.get("data_id"),
                "dataset_name": metadata.get("dataset_name") or dataset,
                "dataset_version": metadata.get("version"),
                "n_rows": metadata.get("n_rows"),
                "n_classes": metadata.get("n_classes"),
                "source_format": metadata.get("format"),
                "source_url_recorded": int(bool(metadata.get("url"))),
                "manifest_status": metadata.get("status"),
            }
        )

    metric_lookup: dict[tuple[str, str, str, str, str, str, str], float] = {}
    for row in metrics_rows:
        metric_lookup[
            (
                str(row["dataset"]),
                str(row["base_model"]),
                fraction_token(row["calibration_fraction"]),
                str(row["calibration_resample"]),
                str(row["action"]),
                str(row["metric_name"]),
                str(row["tie_variant"]),
            )
        ] = float(row["value"])
    mnist_expected = sorted(key for key in expected_base_cases if "mnist" in key[0].lower())
    bounds_rows: list[dict[str, Any]] = []
    if mnist_expected:
        mnist_dataset = mnist_expected[0][0]
        n_classes = int(dataset_metadata.get(mnist_dataset, {}).get("n_classes") or 2)
        metric_variants = sorted(
            {
                (str(row["metric_name"]), str(row["tie_variant"]))
                for row in metrics_rows
                if str(row["dataset"]) == mnist_dataset
                and str(row["tie_variant"]) != "legacy_stable"
            }
        )
        for action in ("temperature_scaled", "diagonal_calibrated"):
            for metric_name, tie_variant in metric_variants:
                deltas: list[float] = []
                for dataset, model, fraction_text, resample in mnist_expected:
                    raw_key = (
                        dataset,
                        model,
                        fraction_text,
                        resample,
                        "raw",
                        metric_name,
                        tie_variant,
                    )
                    action_key = (
                        dataset,
                        model,
                        fraction_text,
                        resample,
                        action,
                        metric_name,
                        tie_variant,
                    )
                    if raw_key in metric_lookup and action_key in metric_lookup:
                        deltas.append(metric_lookup[action_key] - metric_lookup[raw_key])
                total_count = len(mnist_expected)
                observed_count = len(deltas)
                missing_count = total_count - observed_count
                low, high = mathematical_metric_range(metric_name, n_classes)
                delta_min = low - high
                delta_max = high - low
                observed_sum = float(sum(deltas))
                mathematical_lower = (
                    observed_sum + missing_count * delta_min
                ) / total_count
                mathematical_upper = (
                    observed_sum + missing_count * delta_max
                ) / total_count
                empirical_min = min(deltas) if deltas else None
                empirical_max = max(deltas) if deltas else None
                empirical_lower = (
                    (observed_sum + missing_count * empirical_min) / total_count
                    if empirical_min is not None
                    else None
                )
                empirical_upper = (
                    (observed_sum + missing_count * empirical_max) / total_count
                    if empirical_max is not None
                    else None
                )
                higher_is_better = metric_name == "accuracy"
                bounds_rows.append(
                    {
                        "dataset": mnist_dataset,
                        "action": action,
                        "reference_action": "raw",
                        "effect_definition": "action_minus_raw",
                        "metric_name": metric_name,
                        "tie_variant": tie_variant,
                        "higher_metric_is_better": int(higher_is_better),
                        "total_expected_cases": total_count,
                        "observed_or_recovered_cases": observed_count,
                        "unrecoverable_cases": missing_count,
                        "observed_mean_delta": (
                            observed_sum / observed_count if observed_count else None
                        ),
                        "observed_min_delta": empirical_min,
                        "observed_max_delta": empirical_max,
                        "mathematical_delta_support_min": delta_min,
                        "mathematical_delta_support_max": delta_max,
                        "mathematical_mean_lower_bound": mathematical_lower,
                        "mathematical_mean_upper_bound": mathematical_upper,
                        "mathematical_adverse_outcome_bound": (
                            mathematical_lower if higher_is_better else mathematical_upper
                        ),
                        "empirical_support_mean_lower_bound": empirical_lower,
                        "empirical_support_mean_upper_bound": empirical_upper,
                        "empirical_support_adverse_outcome_bound": (
                            empirical_lower if higher_is_better else empirical_upper
                        ),
                    }
                )

    source_specs = source_specification(files, project_root, roots)
    provenance_rows: list[dict[str, Any]] = []
    for row in canonical_rows:
        unresolved = [
            "base_estimator_parameters",
            "preprocessing_pipeline_parameters",
            "case_specific_training_seed",
            "original_run_package_versions",
        ]
        resolved = [
            "dataset_identifier",
            "dataset_version" if row.get("dataset_version") is not None else "",
            "test_example_identifiers" if row.get("test_example_set_sha256") else "",
            "genuine_outer_split" if row.get("genuine_outer_split") != "unknown" else "",
        ]
        if row["action"] == "raw":
            resolved.extend(["calibrator_parameters_not_applicable", "calibrator_objective_not_applicable"])
        else:
            if row.get("calibrator_parameters_json") not in {"", "{}"}:
                resolved.append("calibrator_parameters")
            else:
                unresolved.append("calibrator_parameters")
            specification = source_specs.get(str(row["action"]), {})
            if specification.get("objective") != "unresolved":
                resolved.append("calibrator_objective")
            else:
                unresolved.append("calibrator_objective")
            if specification.get("optimizer") != "unresolved":
                resolved.append("optimizer_settings")
            else:
                unresolved.append("optimizer_settings")
            unresolved.append("per_fit_convergence_state")
        resolved = sorted(value for value in set(resolved) if value)
        unresolved = sorted(set(unresolved))
        row["provenance_status"] = "complete" if not unresolved else "partial"
        row["unresolved_provenance_fields"] = ";".join(unresolved)
        provenance_rows.append(
            {
                "canonical_key": row["canonical_key"],
                "dataset": row["dataset"],
                "base_model": row["base_model"],
                "calibration_fraction": row["calibration_fraction"],
                "calibration_resample": row["calibration_resample"],
                "genuine_outer_split": row["genuine_outer_split"],
                "action": row["action"],
                "provenance_status": row["provenance_status"],
                "resolved_fields": resolved,
                "unresolved_fields": unresolved,
                "artifact_evidence_paths": row["artifact_locations"],
                "calibrator_source_evidence": (
                    source_specs.get(str(row["action"]), {}).get("evidence_path", "")
                    if row["action"] != "raw"
                    else ""
                ),
                "reason": (
                    "all required provenance fields resolved"
                    if not unresolved
                    else "unresolved fields were not present in local artifacts or source metadata"
                ),
            }
        )

    safe_print("[audit] computing deterministic input checksums")
    checksum_rows: list[dict[str, Any]] = []
    checksum_errors: list[dict[str, str]] = []
    for index, path in enumerate(files, start=1):
        try:
            stat = path.stat()
            checksum_rows.append(
                {
                    "path": relative_display(path, project_root, roots),
                    "category": classify_artifact(path),
                    "suffix": normalized_suffix(path),
                    "size_bytes": int(stat.st_size),
                    "sha256": sha256_file(path, args.checksum_chunk_bytes),
                }
            )
        except Exception as exc:
            checksum_errors.append(
                {
                    "path": relative_display(path, project_root, roots),
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
        if index % 500 == 0 or index == len(files):
            safe_print(f"[audit] checksummed {index}/{len(files)} files")
    checksum_rows.sort(key=lambda row: row["path"])

    canonical_path = output_dir / "canonical_cases.csv"
    metrics_path = output_dir / "metrics_long.csv"
    common_grid_path = output_dir / "common_grid.csv"
    family_path = output_dir / "dataset_family_map.csv"
    missingness_path = output_dir / "mnist_missingness.csv"
    bounds_path = output_dir / "missingness_bounds.csv"
    split_path = output_dir / "split_independence_audit.csv"
    reproducibility_path = output_dir / "reproducibility_manifest.json"
    provenance_path = output_dir / "provenance_gaps.csv"
    checksums_path = output_dir / "file_checksums.json"

    safe_print("[audit] writing canonical outputs")
    write_csv(canonical_path, canonical_rows, CANONICAL_CASE_FIELDS)
    write_csv(metrics_path, metrics_rows, METRIC_FIELDS)
    write_csv(common_grid_path, common_grid_rows)
    write_csv(family_path, dataset_family_rows)
    write_csv(missingness_path, mnist_missingness_rows)
    write_csv(bounds_path, bounds_rows)
    write_csv(split_path, split_rows)
    write_csv(provenance_path, provenance_rows)
    write_json(
        checksums_path,
        {
            "algorithm": "sha256",
            "checksum_chunk_bytes": args.checksum_chunk_bytes,
            "roots": [str(path) for path in roots],
            "file_count": len(checksum_rows),
            "files": checksum_rows,
            "errors": checksum_errors,
        },
    )

    comparison_rows = [
        row for row in metrics_rows if row["comparison_status"] in {"agree", "disagree"}
    ]
    disagreements = [row for row in comparison_rows if row["comparison_status"] == "disagree"]
    max_difference = max(
        (float(row["absolute_difference"]) for row in comparison_rows if row["absolute_difference"] is not None),
        default=None,
    )
    mfeat_families = {
        row["dataset_family"]
        for row in dataset_family_rows
        if "mfeat" in str(row["dataset"]).lower() or "mfeat" in str(row["dataset_name"]).lower()
    }
    outer_split_source_ok = all(
        int(row["outer_split_inferred_from_calibration_resample"]) == 0 for row in split_rows
    )
    all_missing_classified = all(
        row["classification"] in {"recovered", "unrecoverable"} for row in mnist_missingness_rows
    )
    reported_mnist_count_matches = len(mnist_missingness_rows) == 23
    provenance_coverage_ok = len(provenance_rows) == len(canonical_rows) and all(
        row["provenance_status"] in {"complete", "partial"} for row in provenance_rows
    )
    success_criteria = {
        "canonical_keys_unique": unique_canonical_keys,
        "all_reported_mnist_omissions_classified": all_missing_classified,
        "reported_mnist_omission_count_is_23": reported_mnist_count_matches,
        "mnist_excluded_common_grid_has_no_missing_cells": common_grid_missing_cells == 0,
        "recomputed_stored_metrics_within_tolerance": not disagreements and bool(comparison_rows),
        "all_mfeat_views_share_one_family": len(mfeat_families) == 1 and mfeat_families == {"mfeat"},
        "outer_splits_not_inferred_from_calibration_resamples": outer_split_source_ok,
        "every_canonical_run_has_provenance_or_explicit_gaps": provenance_coverage_ok,
    }

    reproducibility_manifest = {
        "audit_name": "canonical_artifact_and_metric_audit",
        "audit_seed": SEED,
        "project_root_derived_from_script": str(project_root),
        "inferred_exp_root": str(inferred_exp_root) if inferred_exp_root else None,
        "configured_roots": [str(path) for path in roots],
        "network_access": "not_used",
        "data_download": "not_performed",
        "model_training": "not_performed",
        "unsafe_pickle_loading": "prohibited; numpy artifacts loaded with allow_pickle=False",
        "input_manifest": (
            relative_display(manifest_path, project_root, roots) if manifest_path else None
        ),
        "selected_score_table": score_display or None,
        "score_table_columns": score_fields,
        "discovered_metric_families": {
            prefix: sorted(
                [field for field in score_fields if field.lower().startswith(prefix)],
                key=natural_key,
            )
            for prefix in ("risk_at_cov_", "coverage_", "threshold_", "delta_")
        },
        "score_table_candidates": score_candidates,
        "schema_catalog": schema_catalog,
        "artifact_inventory": {
            "file_count": len(files),
            "category_counts": dict(sorted(category_counts.items())),
            "suffix_counts": dict(sorted(suffix_counts.items())),
            "duplicate_prediction_sources_resolved": duplicate_sources,
        },
        "dataset_manifest_metadata": {
            "seed": manifest.get("seed"),
            "split_proportions": manifest.get("split_proportions"),
            "selection_rules": manifest.get("selection_rules"),
            "datasets": dataset_family_rows,
        },
        "probability_processing": {
            "input_validation": "2D numeric, nonempty, at least two classes, finite values, aligned labels",
            "clipping_interval": [EPS, 1.0 - EPS],
            "operation_order": "clip every class probability, then renormalize each row",
            "chunk_size": args.chunk_size,
            "unsafe_object_arrays": "blocked",
        },
        "metric_definitions": {
            "accuracy": "mean indicator(argmax probability equals label)",
            "top1_error": "one minus accuracy",
            "nll": "mean negative natural logarithm of normalized true-class probability",
            "aurc": "finite-sample mean over prefix risks at coverages k/n for k=1..n",
            "oracle_aurc": (
                "finite-sample AURC with the observed error count and all correct examples ordered "
                "before all errors"
            ),
            "excess_aurc": "AURC minus the accuracy-matched finite-sample oracle AURC",
            "fixed_coverage_risk": (
                "prefix error rate at k=ceil(target_coverage*n), with realized coverage k/n"
            ),
            "tie_variants": [
                "stable_exact",
                "optimistic_exact",
                "pessimistic_exact",
                "stable_rounded",
                "optimistic_rounded",
                "pessimistic_rounded",
                "legacy_stable (parity-only; preserves the stored pipeline's pre-remediation normalization)",
            ],
            "confidence_round_decimals": args.confidence_round_decimals,
        },
        "action_mapping": {
            "raw": ["raw", "uncalibrated", "unscaled"],
            "temperature_scaled": ["temperature_scaling", "temperature_scaled"],
            "diagonal_calibrated": [
                "dirichlet_calibration when variant=diagonal_softmax_log_probs",
                "diagonal_calibration",
            ],
        },
        "calibrator_specifications_recovered_from_source": source_specs,
        "calibrator_parameter_summary": parameter_summary(canonical_rows),
        "seed_evidence": discover_seed_evidence(files, project_root, roots),
        "audit_runtime_packages": package_versions(),
        "api_compatibility": {
            "numpy_version": np.__version__,
            "numpy_load_signature": str(inspect.signature(np.load)),
        },
        "provenance": {
            "canonical_run_count": len(canonical_rows),
            "provenance_row_count": len(provenance_rows),
            "complete_rows": sum(row["provenance_status"] == "complete" for row in provenance_rows),
            "partial_rows_with_explicit_gaps": sum(
                row["provenance_status"] == "partial" for row in provenance_rows
            ),
            "gap_field_counts": dict(
                sorted(
                    Counter(
                        field
                        for row in provenance_rows
                        for field in row["unresolved_fields"]
                    ).items()
                )
            ),
        },
        "success_criteria": success_criteria,
    }
    write_json(reproducibility_path, reproducibility_manifest)

    research_seeds = make_research_seeds(split_rows, metrics_rows, output_prefix)
    for seed_path in (task_dir / "research_seed.json", task_dir / "research_seeds.json"):
        if seed_path.exists():
            seed_path.unlink()
    if len(research_seeds) == 1:
        write_json(task_dir / "research_seed.json", research_seeds[0])
    elif len(research_seeds) > 1:
        write_json(task_dir / "research_seeds.json", research_seeds)

    results = {
        "status": "completed" if all(success_criteria.values()) else "completed_with_audit_findings",
        "task": "Canonical artifact and metric audit",
        "audit_seed": SEED,
        "generated_at": utc_now(),
        "project_root": str(project_root),
        "configured_roots": [str(path) for path in roots],
        "summary": {
            "input_file_count": len(files),
            "input_category_counts": dict(sorted(category_counts.items())),
            "dataset_count": len(dataset_metadata),
            "dataset_family_count": len({row["dataset_family"] for row in dataset_family_rows}),
            "base_model_count": len(models),
            "base_models": models,
            "expected_base_case_count": len(expected_base_cases),
            "cached_valid_base_case_count": len(action_sets_by_base),
            "complete_three_action_base_case_count": sum(
                actions == set(REQUIRED_ACTIONS) for actions in action_sets_by_base.values()
            ),
            "canonical_action_row_count": len(canonical_rows),
            "unique_canonical_key_count": len(set(canonical_keys)),
            "metric_row_count": len(metrics_rows),
            "stored_metric_comparison_count": len(comparison_rows),
            "stored_metric_disagreement_count": len(disagreements),
            "maximum_comparable_metric_absolute_difference": max_difference,
            "agreement_tolerance": args.agreement_tolerance,
            "reported_mnist_omission_count": len(mnist_missingness_rows),
            "mnist_recovered_count": sum(
                row["classification"] == "recovered" for row in mnist_missingness_rows
            ),
            "mnist_unrecoverable_count": sum(
                row["classification"] == "unrecoverable" for row in mnist_missingness_rows
            ),
            "non_mnist_common_grid_dataset_count": len(non_mnist_datasets),
            "common_grid_cell_count": len(common_cells),
            "common_grid_row_count": len(common_grid_rows),
            "common_grid_missing_cell_count": common_grid_missing_cells,
            "common_grid_dropped_expected_cell_count": len(dropped_common_cells),
            "mfeat_family_identifiers": sorted(mfeat_families),
            "unique_outer_split_count_by_dataset": {
                dataset: len(hashes) for dataset, hashes in sorted(split_hashes_by_dataset.items())
            },
            "shared_test_resample_group_count": sum(
                len(group["resamples"]) > 1 and len(group["hashes"]) == 1
                for group in split_group_summary.values()
            ),
            "prediction_validation_error_count": len(audit_errors),
            "checksum_error_count": len(checksum_errors),
            "warning_count": len(warnings),
        },
        "success_criteria": success_criteria,
        "outputs": {
            "canonical_cases": str(canonical_path.relative_to(task_dir)),
            "metrics_long": str(metrics_path.relative_to(task_dir)),
            "common_grid": str(common_grid_path.relative_to(task_dir)),
            "dataset_family_map": str(family_path.relative_to(task_dir)),
            "mnist_missingness": str(missingness_path.relative_to(task_dir)),
            "missingness_bounds": str(bounds_path.relative_to(task_dir)),
            "split_independence_audit": str(split_path.relative_to(task_dir)),
            "reproducibility_manifest": str(reproducibility_path.relative_to(task_dir)),
            "provenance_gaps": str(provenance_path.relative_to(task_dir)),
            "file_checksums": str(checksums_path.relative_to(task_dir)),
        },
        "warnings": warnings,
        "audit_errors": audit_errors,
        "research_seeds": research_seeds,
    }
    write_json(task_dir / "results.json", results)
    return results


def main() -> int:
    args = parse_args()
    try:
        results = run_audit(args)
        safe_print(json.dumps(clean_json_value(results["summary"]), indent=2, sort_keys=True))
        safe_print(f"[audit] status={results['status']}")
        return 0
    except KeyboardInterrupt:
        failure = {
            "status": "interrupted",
            "task": "Canonical artifact and metric audit",
            "audit_seed": SEED,
            "generated_at": utc_now(),
            "error": "KeyboardInterrupt",
        }
        try:
            write_json(Path.cwd() / "results.json", failure)
        except Exception:
            pass
        safe_print("[audit] interrupted")
        return 130
    except Exception as exc:
        failure = {
            "status": "failed",
            "task": "Canonical artifact and metric audit",
            "audit_seed": SEED,
            "generated_at": utc_now(),
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path.cwd() / "results.json", failure)
        except Exception as write_exc:
            safe_print(
                f"[audit] additionally failed to write results.json: "
                f"{type(write_exc).__name__}: {write_exc}"
            )
        safe_print(f"[audit] failed: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())