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

import os

for _thread_variable in (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "BLIS_NUM_THREADS",
):
    os.environ[_thread_variable] = "1"

import argparse
import csv
import gzip
import hashlib
import importlib.metadata as importlib_metadata
import inspect
import io
import json
import math
import multiprocessing
import re
import sys
import tempfile
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


DEPENDENCY_ERROR: str | None = None
try:
    import numpy as np
    import pandas as pd
    import scipy
    from scipy import optimize
except Exception as _dependency_exception:
    np = None
    pd = None
    scipy = None
    optimize = None
    DEPENDENCY_ERROR = (
        f"{type(_dependency_exception).__name__}: {_dependency_exception}"
    )


PIPELINE_VERSION = "odir-reference-logratio-v1.0"
PROBABILITY_CLIP = 1e-12
PROBABILITY_INPUT_TOLERANCE = 1e-10
REGULARIZATION_GRID = (1e-4, 1e-2, 1.0)
START_NAMES = ("identity", "zero", "gaussian_identity")
PERTURBATION_STANDARD_DEVIATION = 1e-2
MAX_ITERATIONS = 5000
MAX_LINE_SEARCH_STEPS = 50
OPTIMIZER_FTOL = 1e-12
OPTIMIZER_GTOL = 1e-8
VERIFICATION_GRADIENT_TOLERANCE = 1e-6
AGREEMENT_RELATIVE_OBJECTIVE_TOLERANCE = 1e-8
AGREEMENT_PROBABILITY_TOLERANCE = 1e-6
DEFAULT_WORKERS = 3
TABLE_CHUNK_SIZE = 100_000

SCRIPT_PATH = Path(__file__).resolve()
SCRIPT_DIR = SCRIPT_PATH.parent


def derive_project_root(script_path: Path) -> Path:
    resolved = script_path.resolve()
    for parent in resolved.parents:
        if parent.name == "exp":
            return parent.parent.resolve()
    return resolved.parent


PROJECT_ROOT = derive_project_root(SCRIPT_PATH)
OUTPUT_DIR = SCRIPT_DIR / "remediation" / "odir"
PREDICTION_DIR = OUTPUT_DIR / "predictions"
CHECKPOINT_DIR = OUTPUT_DIR / "checkpoints"
CELL_LOG_DIR = OUTPUT_DIR / "cell_logs"

PREDICTIONS_INDEX_PATH = OUTPUT_DIR / "odir_predictions_index.csv.gz"
OPTIMIZER_LOG_PATH = OUTPUT_DIR / "optimizer_log.csv.gz"
TUNING_DECISIONS_PATH = OUTPUT_DIR / "tuning_decisions.csv.gz"
CONVERGENCE_SUMMARY_PATH = OUTPUT_DIR / "convergence_summary.json"
CONVERGENCE_STRATA_PATH = OUTPUT_DIR / "convergence_strata.csv.gz"
RESULTS_PATH = SCRIPT_DIR / "results.json"
RESEARCH_SEED_PATH = SCRIPT_DIR / "research_seed.json"

SOURCE_ALIASES = (
    "source_id",
    "source",
    "dataset_slug",
    "dataset_id",
    "dataset",
    "task_id",
    "openml_id",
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
LEARNER_ALIASES = (
    "learner_id",
    "learner",
    "model_name",
    "model",
    "estimator",
    "classifier",
)
LEARNER_FAMILY_ALIASES = (
    "learner_family",
    "model_family",
    "estimator_family",
)
LEARNER_SEED_ALIASES = (
    "learner_seed",
    "model_seed",
    "estimator_seed",
    "fit_seed",
    "training_seed",
    "algorithm_seed",
)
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

REQUIRED_AUTHORITATIVE_COLUMNS = (
    "source_id",
    "outer_split_id",
    "learner_id",
    "learner_family",
    "learner_seed",
    "raw_calibration_path",
    "raw_test_path",
)

CELL_METADATA_COLUMNS = [
    "cell_id",
    "cell_key",
    "authoritative_row_number",
    "family_id",
    "source_id",
    "outer_split_id",
    "learner_id",
    "learner_family",
    "learner_seed",
]

PREDICTION_INDEX_COLUMNS = [
    *CELL_METADATA_COLUMNS,
    "convergence_stratum",
    "result_status",
    "performance_eligible",
    "prediction_path",
    "prediction_sha256",
    "calibration_size",
    "test_size",
    "class_count",
    "reference_class",
    "selected_lambda_offdiag",
    "selected_lambda_intercept",
    "selected_start",
    "verified_start_count",
    "agreeing_verified_start_count",
    "agreeing_start_pairs",
    "raw_calibration_path",
    "raw_test_path",
    "raw_calibration_sha256",
    "raw_test_sha256",
    "failure_stage",
    "failure_reason",
]

OPTIMIZER_LOG_COLUMNS = [
    *CELL_METADATA_COLUMNS,
    "stage",
    "fold_id",
    "n_folds",
    "lambda_offdiag",
    "lambda_intercept",
    "initialization",
    "initialization_seed",
    "train_size",
    "validation_size",
    "maxiter",
    "maxls",
    "ftol",
    "gtol",
    "verification_gradient_tolerance",
    "iterations",
    "function_evaluations",
    "gradient_evaluations",
    "objective",
    "unpenalized_nll",
    "offdiag_penalty",
    "intercept_penalty",
    "validation_nll",
    "gradient_infinity_norm",
    "optimizer_success",
    "optimizer_status_code",
    "optimizer_message",
    "finite_parameters",
    "finite_probabilities",
    "iteration_limited",
    "verified_fit",
    "status",
    "elapsed_seconds",
]

TUNING_DECISION_COLUMNS = [
    *CELL_METADATA_COLUMNS,
    "decision_status",
    "n_folds",
    "class_counts",
    "lambda_offdiag",
    "lambda_intercept",
    "regularization_strength_rank",
    "fold_validation_nlls",
    "mean_validation_nll",
    "standard_deviation_validation_nll",
    "standard_error_validation_nll",
    "all_inner_fits_verified",
    "best_mean_validation_nll",
    "best_standard_error",
    "one_standard_error_threshold",
    "within_one_standard_error",
    "selected",
    "selection_rule",
    "reason",
]

CONVERGENCE_STRATA_COLUMNS = [
    *CELL_METADATA_COLUMNS,
    "convergence_stratum",
    "result_status",
    "performance_eligible",
    "tunable",
    "n_folds",
    "calibration_size",
    "test_size",
    "class_count",
    "class_counts",
    "reference_class",
    "selected_lambda_offdiag",
    "selected_lambda_intercept",
    "selected_start",
    "verified_start_count",
    "agreeing_verified_start_count",
    "agreeing_start_pairs",
    "representative_objective",
    "representative_gradient_infinity_norm",
    "test_labels_loaded",
    "failure_stage",
    "failure_reason",
    "checkpoint_path",
]


class ODIRTaskError(RuntimeError):
    pass


class SchemaError(ODIRTaskError):
    pass


class DataValidationError(ODIRTaskError):
    pass


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def package_version(distribution: str) -> str | None:
    try:
        return importlib_metadata.version(distribution)
    except importlib_metadata.PackageNotFoundError:
        return None


def to_builtin(value: Any) -> Any:
    if np is not None and isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, Path):
        return value.as_posix()
    if isinstance(value, Mapping):
        return {str(key): to_builtin(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [to_builtin(item) for item in value]
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, (str, int, bool)) or value is None:
        return value
    return str(value)


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(
        to_builtin(value),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    file_descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=str(path.parent),
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(file_descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, path)
    except Exception:
        try:
            temporary_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def atomic_write_json(path: Path, value: Any) -> None:
    payload = json.dumps(
        to_builtin(value),
        indent=2,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    atomic_write_bytes(path, payload + b"\n")


def csv_text(rows: Sequence[Mapping[str, Any]], columns: Sequence[str]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(
        buffer,
        fieldnames=list(columns),
        extrasaction="ignore",
        lineterminator="\n",
    )
    writer.writeheader()
    for row in rows:
        cleaned: dict[str, Any] = {}
        for column in columns:
            value = row.get(column, "")
            if value is None:
                value = ""
            elif isinstance(value, bool):
                value = "True" if value else "False"
            elif isinstance(value, float) and not math.isfinite(value):
                value = ""
            elif isinstance(value, (list, tuple, dict)):
                value = json.dumps(
                    to_builtin(value),
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=False,
                    allow_nan=False,
                )
            cleaned[column] = value
        writer.writerow(cleaned)
    return buffer.getvalue()


def atomic_write_gzip_csv(
    path: Path,
    rows: Sequence[Mapping[str, Any]],
    columns: Sequence[str],
) -> None:
    payload = csv_text(rows, columns).encode("utf-8")
    compressed = gzip.compress(payload, compresslevel=6, mtime=0)
    atomic_write_bytes(path, compressed)


def read_gzip_csv_rows(path: Path) -> list[dict[str, str]]:
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def atomic_write_npz(path: Path, arrays: Mapping[str, Any]) -> None:
    if np is None:
        raise RuntimeError("NumPy is unavailable")
    path.parent.mkdir(parents=True, exist_ok=True)
    file_descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.stem}.",
        suffix=".npz",
        dir=str(path.parent),
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(file_descriptor, "wb") as handle:
            np.savez_compressed(handle, **arrays)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, path)
    except Exception:
        try:
            temporary_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def relative_to_script(path: Path) -> str:
    try:
        return path.resolve().relative_to(SCRIPT_DIR).as_posix()
    except ValueError:
        try:
            return path.resolve().relative_to(PROJECT_ROOT).as_posix()
        except ValueError:
            return path.resolve().as_posix()


def ensure_output_directories() -> None:
    for directory in (
        OUTPUT_DIR,
        PREDICTION_DIR,
        CHECKPOINT_DIR,
        CELL_LOG_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def normalize_scalar(value: Any) -> str:
    if value is None:
        return ""
    if np is not None and isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="strict")
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            return ""
        if value.is_integer():
            return str(int(value))
        return format(value, ".17g")
    text = str(value).strip()
    if text.lower() in {"nan", "none", "null", "<na>"}:
        return ""
    return text


def normalized_token(value: Any) -> str:
    text = normalize_scalar(value).lower()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def canonical_sample_id(value: Any) -> str:
    if np is not None and isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="strict")
    if isinstance(value, bool):
        return f"bool:{int(value)}"
    if isinstance(value, int):
        return f"int:{value}"
    if isinstance(value, float):
        if not math.isfinite(value):
            raise DataValidationError("Sample identifiers contain a nonfinite value")
        if value.is_integer():
            return f"int:{int(value)}"
        return f"float:{value.hex()}"
    text = str(value)
    if not text:
        raise DataValidationError("Sample identifiers contain an empty value")
    return f"str:{text}"


def first_available(names: Iterable[Any], aliases: Sequence[str]) -> str | None:
    actual = [str(name) for name in names]
    by_lower = {name.lower(): name for name in actual}
    for alias in aliases:
        if alias.lower() in by_lower:
            return by_lower[alias.lower()]
    return None


def compound_suffix(path: Path) -> str:
    lower = path.name.lower()
    if lower.endswith(".csv.gz"):
        return ".csv.gz"
    return path.suffix.lower()


def probability_columns(columns: Iterable[Any]) -> list[str]:
    discovered: list[tuple[int, str]] = []
    for raw_column in columns:
        column = str(raw_column)
        lower = column.lower().strip()
        patterns = (
            r"^(?:probabilities?|probs?|proba|p)[_\[\-]?(\d+)",
            r"^class[_\-]?(\d+)[_\-]?(?:probabilities?|probs?|proba|p)$",
        )
        class_index: int | None = None
        for pattern in patterns:
            match = re.match(pattern, lower)
            if match:
                class_index = int(match.group(1))
                break
        if class_index is not None:
            discovered.append((class_index, column))
    discovered.sort(key=lambda item: (item[0], item[1]))
    indices = [item[0] for item in discovered]
    if len(discovered) >= 2 and len(indices) == len(set(indices)):
        return [item[1] for item in discovered]
    return []


def parse_probability_array(values: Sequence[Any]) -> Any:
    if np is None:
        raise RuntimeError("NumPy is unavailable")
    parsed: list[list[float]] = []
    for value in values:
        if isinstance(value, str):
            stripped = value.strip()
            try:
                item = json.loads(stripped)
            except json.JSONDecodeError:
                item = [
                    part
                    for part in re.split(r"[\s,;]+", stripped.strip("[]() "))
                    if part
                ]
        elif isinstance(value, (list, tuple, np.ndarray)):
            item = value
        else:
            raise DataValidationError(
                "Probability-array column contains an unsupported value"
            )
        parsed.append([float(number) for number in item])
    widths = {len(row) for row in parsed}
    if len(widths) != 1 or not widths or next(iter(widths)) < 2:
        raise DataValidationError(
            "Probability-array column has an invalid or inconsistent class dimension"
        )
    return np.asarray(parsed, dtype=np.float64)


def canonical_labels(values: Any, class_count: int) -> Any:
    if np is None:
        raise RuntimeError("NumPy is unavailable")
    array = np.asarray(values)
    if array.ndim != 1:
        array = array.reshape(-1)
    if np.issubdtype(array.dtype, np.integer):
        labels = array.astype(np.int64, copy=False)
    elif np.issubdtype(array.dtype, np.floating):
        numeric = array.astype(np.float64)
        if not np.all(np.isfinite(numeric)) or not np.all(
            numeric == np.floor(numeric)
        ):
            raise DataValidationError(
                "Calibration labels are not finite integer class indices"
            )
        labels = numeric.astype(np.int64)
    else:
        parsed: list[int] = []
        for item in array:
            try:
                parsed.append(int(str(item)))
            except (TypeError, ValueError) as exc:
                raise DataValidationError(
                    "Non-numeric calibration labels cannot be aligned to "
                    "probability columns safely"
                ) from exc
        labels = np.asarray(parsed, dtype=np.int64)
    if labels.size and (
        int(labels.min()) < 0 or int(labels.max()) >= class_count
    ):
        raise DataValidationError(
            f"Calibration-label range [{int(labels.min())}, "
            f"{int(labels.max())}] is incompatible with {class_count} classes"
        )
    return labels


@dataclass
class PredictionPartition:
    sample_ids: Any
    probabilities: Any
    labels: Any | None
    diagnostics: dict[str, Any]


def canonicalize_partition(
    sample_ids: Any,
    probabilities: Any,
    labels: Any | None,
    *,
    path: Path,
) -> PredictionPartition:
    if np is None:
        raise RuntimeError("NumPy is unavailable")
    probability_array = np.asarray(probabilities, dtype=np.float64)
    if (
        probability_array.ndim != 2
        or probability_array.shape[0] == 0
        or probability_array.shape[1] < 2
    ):
        raise DataValidationError(
            f"{path.name} has invalid probability shape {probability_array.shape}"
        )
    if not np.all(np.isfinite(probability_array)):
        invalid_rows = int(
            np.sum(np.any(~np.isfinite(probability_array), axis=1))
        )
        raise DataValidationError(
            f"{path.name} has {invalid_rows} nonfinite probability rows"
        )
    input_minimum = float(np.min(probability_array))
    input_maximum = float(np.max(probability_array))
    if input_minimum < -PROBABILITY_INPUT_TOLERANCE:
        raise DataValidationError(
            f"{path.name} contains probability {input_minimum} below zero"
        )
    if input_maximum > 1.0 + PROBABILITY_INPUT_TOLERANCE:
        raise DataValidationError(
            f"{path.name} contains probability {input_maximum} above one"
        )
    canonical_probabilities = np.clip(
        probability_array, 0.0, 1.0
    ).astype(np.float64, copy=False)
    row_sums = np.sum(canonical_probabilities, axis=1, dtype=np.float64)
    if np.any(~np.isfinite(row_sums)) or np.any(row_sums <= 0.0):
        raise DataValidationError(
            f"{path.name} has nonfinite or nonpositive probability-row sums"
        )
    maximum_row_sum_deviation = float(np.max(np.abs(row_sums - 1.0)))
    canonical_probabilities = canonical_probabilities / row_sums[:, None]

    raw_ids = np.asarray(sample_ids)
    if raw_ids.ndim != 1:
        raw_ids = raw_ids.reshape(-1)
    if len(raw_ids) != len(canonical_probabilities):
        raise DataValidationError(
            f"{path.name} identifier count {len(raw_ids)} does not match "
            f"probability-row count {len(canonical_probabilities)}"
        )
    canonical_ids = np.asarray(
        [canonical_sample_id(value) for value in raw_ids],
        dtype=np.str_,
    )
    if len(set(canonical_ids.tolist())) != len(canonical_ids):
        raise DataValidationError(
            f"{path.name} has duplicate sample identifiers"
        )

    canonical_y = None
    if labels is not None:
        canonical_y = canonical_labels(
            labels, canonical_probabilities.shape[1]
        )
        if len(canonical_y) != len(canonical_probabilities):
            raise DataValidationError(
                f"{path.name} label count {len(canonical_y)} does not match "
                f"probability-row count {len(canonical_probabilities)}"
            )

    order = np.argsort(canonical_ids, kind="stable")
    diagnostics = {
        "path": path.as_posix(),
        "row_count": int(len(canonical_ids)),
        "class_count": int(canonical_probabilities.shape[1]),
        "input_probability_minimum": input_minimum,
        "input_probability_maximum": input_maximum,
        "maximum_input_row_sum_deviation": maximum_row_sum_deviation,
        "probabilities_renormalized": bool(maximum_row_sum_deviation > 0.0),
        "labels_loaded": labels is not None,
        "rows_sorted_by_canonical_sample_id": True,
    }
    return PredictionPartition(
        sample_ids=canonical_ids[order],
        probabilities=canonical_probabilities[order],
        labels=canonical_y[order] if canonical_y is not None else None,
        diagnostics=diagnostics,
    )


def resolve_audit_directory(explicit: str | None) -> Path:
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit).expanduser())
    environment_value = os.environ.get("ODIR_AUDIT_DIR")
    if environment_value:
        candidates.append(Path(environment_value).expanduser())
    candidates.extend(
        [
            SCRIPT_DIR / "remediation" / "audit",
            PROJECT_ROOT / "remediation" / "audit",
        ]
    )
    sibling_match = re.match(r"^(.*)_task_02$", SCRIPT_DIR.name)
    if sibling_match:
        candidates.append(
            SCRIPT_DIR.parent
            / f"{sibling_match.group(1)}_task_01"
            / "remediation"
            / "audit"
        )

    seen: set[str] = set()
    checked: list[str] = []
    for candidate in candidates:
        resolved = (
            candidate.resolve()
            if candidate.is_absolute()
            else (SCRIPT_DIR / candidate).resolve()
        )
        key = resolved.as_posix()
        if key in seen:
            continue
        seen.add(key)
        checked.append(key)
        if (
            (resolved / "artifact_manifest.json").is_file()
            and (resolved / "authoritative_cells.csv.gz").is_file()
        ):
            return resolved

    discovered: list[Path] = []
    exp_directory = PROJECT_ROOT / "exp"
    if exp_directory.is_dir():
        for manifest_path in sorted(
            exp_directory.glob("*/remediation/audit/artifact_manifest.json")
        ):
            candidate = manifest_path.parent
            if (candidate / "authoritative_cells.csv.gz").is_file():
                discovered.append(candidate.resolve())
    if len(discovered) == 1:
        return discovered[0]
    if len(discovered) > 1:
        paths = ", ".join(path.as_posix() for path in discovered)
        raise SchemaError(
            "Multiple unmatched audit directories were found; specify "
            f"--audit-dir or ODIR_AUDIT_DIR. Candidates: {paths}"
        )
    raise FileNotFoundError(
        "Could not locate artifact_manifest.json and "
        "authoritative_cells.csv.gz. Checked: " + ", ".join(checked)
    )


def inspect_and_load_audit(
    audit_directory: Path,
) -> tuple[dict[str, Any], Any, dict[str, Any]]:
    if pd is None:
        raise RuntimeError("pandas is unavailable")
    manifest_path = audit_directory / "artifact_manifest.json"
    cells_path = audit_directory / "authoritative_cells.csv.gz"

    with manifest_path.open("r", encoding="utf-8") as handle:
        manifest = json.load(handle)
    if not isinstance(manifest, dict):
        raise SchemaError("artifact_manifest.json must contain a JSON object")
    manifest_top_level_keys = sorted(str(key) for key in manifest.keys())

    cells = pd.read_csv(
        cells_path,
        compression="infer",
        dtype=object,
        keep_default_na=False,
    )
    actual_columns = [str(column) for column in cells.columns]
    missing_columns = sorted(
        set(REQUIRED_AUTHORITATIVE_COLUMNS) - set(actual_columns)
    )
    if missing_columns:
        raise SchemaError(
            "authoritative_cells.csv.gz is missing required columns: "
            + ", ".join(missing_columns)
        )

    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, list):
        raise SchemaError(
            "artifact_manifest.json does not expose an artifacts list"
        )
    artifact_fields: set[str] = set()
    for artifact in artifacts:
        if isinstance(artifact, dict):
            artifact_fields.update(str(key) for key in artifact.keys())
    if artifacts and not {"path", "sha256"}.issubset(artifact_fields):
        raise SchemaError(
            "Manifest artifact records do not expose path and sha256 fields"
        )

    family_prefixes = (
        "risk_at_cov_",
        "coverage_",
        "threshold_",
        "delta_",
    )
    discovered_column_families = {
        prefix: sorted(
            column for column in actual_columns if column.startswith(prefix)
        )
        for prefix in family_prefixes
    }
    schema_inspection = {
        "manifest_top_level_keys": manifest_top_level_keys,
        "manifest_artifact_fields": sorted(artifact_fields),
        "authoritative_cell_columns": actual_columns,
        "authoritative_cell_row_count": int(len(cells)),
        "discovered_column_families": discovered_column_families,
    }
    return manifest, cells, schema_inspection


def resolve_project_artifact_path(raw_path: str) -> Path:
    path = Path(raw_path)
    resolved = path.resolve() if path.is_absolute() else (PROJECT_ROOT / path).resolve()
    try:
        resolved.relative_to(PROJECT_ROOT)
    except ValueError as exc:
        raise DataValidationError(
            f"Artifact path is outside the derived project root: {raw_path}"
        ) from exc
    return resolved


def build_manifest_artifact_index(
    manifest: Mapping[str, Any],
) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    artifacts = manifest.get("artifacts", [])
    for artifact in artifacts:
        if not isinstance(artifact, dict):
            continue
        raw_path = normalize_scalar(artifact.get("path"))
        expected_hash = normalize_scalar(artifact.get("sha256")).lower()
        if not raw_path or not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
            continue
        try:
            resolved = resolve_project_artifact_path(raw_path)
        except DataValidationError:
            continue
        record = {
            "path": raw_path,
            "resolved_path": resolved.as_posix(),
            "sha256": expected_hash,
            "size_bytes": artifact.get("size_bytes"),
            "format": artifact.get("format"),
            "schema": artifact.get("schema"),
        }
        index[resolved.as_posix()] = record

        absolute_path = normalize_scalar(artifact.get("absolute_path"))
        if absolute_path:
            try:
                absolute_resolved = Path(absolute_path).resolve()
                absolute_resolved.relative_to(PROJECT_ROOT)
                index[absolute_resolved.as_posix()] = record
            except (OSError, ValueError):
                pass
    return index


def metadata_for_cell(row: Mapping[str, Any], row_number: int) -> dict[str, Any]:
    metadata = {
        "authoritative_row_number": int(row_number),
        "family_id": normalize_scalar(row.get("family_id")),
        "source_id": normalize_scalar(row.get("source_id")),
        "outer_split_id": normalize_scalar(row.get("outer_split_id")),
        "learner_id": normalize_scalar(row.get("learner_id")),
        "learner_family": normalize_scalar(row.get("learner_family")),
        "learner_seed": normalize_scalar(row.get("learner_seed")),
    }
    key_payload = {
        key: metadata[key]
        for key in (
            "family_id",
            "source_id",
            "outer_split_id",
            "learner_id",
            "learner_family",
            "learner_seed",
        )
    }
    metadata["cell_key"] = canonical_json_bytes(key_payload).decode("utf-8")
    return metadata


def deterministic_seed(cell_key: str) -> int:
    digest = hashlib.sha256(cell_key.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") % (2**32 - 1)


def build_cell_tasks(
    cells: Any,
    artifact_index: Mapping[str, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = [
        {str(key): value for key, value in row.items()}
        for row in cells.to_dict(orient="records")
    ]
    metadata_rows = [
        metadata_for_cell(row, row_number)
        for row_number, row in enumerate(rows)
    ]
    key_counts: dict[str, int] = {}
    for metadata in metadata_rows:
        key = metadata["cell_key"]
        key_counts[key] = key_counts.get(key, 0) + 1

    tasks: list[dict[str, Any]] = []
    config_payload = {
        "pipeline_version": PIPELINE_VERSION,
        "probability_clip": PROBABILITY_CLIP,
        "regularization_grid": REGULARIZATION_GRID,
        "parameterization": "reference_class_log_probability_ratios",
        "reference_class": "last_class_index",
        "maxiter": MAX_ITERATIONS,
        "maxls": MAX_LINE_SEARCH_STEPS,
        "ftol": OPTIMIZER_FTOL,
        "gtol": OPTIMIZER_GTOL,
        "verification_gradient_tolerance": VERIFICATION_GRADIENT_TOLERANCE,
        "agreement_relative_objective_tolerance": (
            AGREEMENT_RELATIVE_OBJECTIVE_TOLERANCE
        ),
        "agreement_probability_tolerance": AGREEMENT_PROBABILITY_TOLERANCE,
        "perturbation_standard_deviation": PERTURBATION_STANDARD_DEVIATION,
    }
    config_hash = sha256_bytes(canonical_json_bytes(config_payload))

    for row, metadata in zip(rows, metadata_rows):
        validation_errors: list[str] = []
        for column in REQUIRED_AUTHORITATIVE_COLUMNS:
            if not normalize_scalar(row.get(column)):
                validation_errors.append(
                    f"missing_required_authoritative_value:{column}"
                )
        if key_counts[metadata["cell_key"]] > 1:
            validation_errors.append("duplicate_authoritative_cell_key")

        identifier_payload: dict[str, Any] = {
            "cell_key": metadata["cell_key"],
        }
        if key_counts[metadata["cell_key"]] > 1:
            identifier_payload["authoritative_row_number"] = metadata[
                "authoritative_row_number"
            ]
        cell_id = sha256_bytes(canonical_json_bytes(identifier_payload))
        metadata["cell_id"] = cell_id

        raw_calibration_path = normalize_scalar(row.get("raw_calibration_path"))
        raw_test_path = normalize_scalar(row.get("raw_test_path"))
        resolved_paths: dict[str, str] = {}
        expected_hashes: dict[str, str] = {}
        manifest_columns: dict[str, list[str]] = {}
        for partition, raw_path in (
            ("calibration", raw_calibration_path),
            ("test", raw_test_path),
        ):
            if not raw_path:
                continue
            try:
                resolved = resolve_project_artifact_path(raw_path)
                resolved_paths[partition] = resolved.as_posix()
                artifact = artifact_index.get(resolved.as_posix())
                if artifact is None:
                    validation_errors.append(
                        f"{partition}_artifact_not_in_authoritative_manifest"
                    )
                else:
                    expected_hashes[partition] = str(artifact["sha256"])
                    schema = artifact.get("schema")
                    if isinstance(schema, dict):
                        columns = schema.get("columns")
                        if isinstance(columns, list) and all(
                            isinstance(column, str)
                            for column in columns
                        ):
                            manifest_columns[partition] = list(
                                columns
                            )
            except Exception as exc:
                validation_errors.append(
                    f"{partition}_path_invalid:{type(exc).__name__}:{exc}"
                )

        validation_status = normalized_token(row.get("validation_status"))
        if validation_status.startswith("invalid"):
            validation_errors.append(
                f"authoritative_validation_status:{validation_status}"
            )

        fingerprint_payload = {
            "config_hash": config_hash,
            "cell_key": metadata["cell_key"],
            "authoritative_row_number": metadata[
                "authoritative_row_number"
            ],
            "calibration_sha256": expected_hashes.get("calibration", ""),
            "test_sha256": expected_hashes.get("test", ""),
        }
        fingerprint = sha256_bytes(canonical_json_bytes(fingerprint_payload))

        task = {
            **metadata,
            "raw_calibration_path": raw_calibration_path,
            "raw_test_path": raw_test_path,
            "calibration_path": resolved_paths.get("calibration", ""),
            "test_path": resolved_paths.get("test", ""),
            "calibration_expected_sha256": expected_hashes.get(
                "calibration", ""
            ),
            "test_expected_sha256": expected_hashes.get("test", ""),
            "calibration_manifest_columns": manifest_columns.get(
                "calibration", []
            ),
            "test_manifest_columns": manifest_columns.get("test", []),
            "expected_calibration_size": normalize_scalar(
                row.get("calibration_size")
            ),
            "expected_test_size": normalize_scalar(row.get("test_size")),
            "expected_class_count": normalize_scalar(row.get("class_count")),
            "sample_key_sha256": normalize_scalar(
                row.get("sample_key_sha256")
            ),
            "input_validation_error": "|".join(validation_errors),
            "fingerprint": fingerprint,
            "config_hash": config_hash,
            "seed": deterministic_seed(metadata["cell_key"]),
            "script_dir": SCRIPT_DIR.as_posix(),
            "output_dir": OUTPUT_DIR.as_posix(),
        }
        tasks.append(task)
    tasks.sort(
        key=lambda task: (
            task["source_id"],
            task["outer_split_id"],
            task["learner_family"],
            task["learner_id"],
            task["learner_seed"],
            task["authoritative_row_number"],
        )
    )
    return tasks


def array_from_npz(
    container: Any, aliases: Sequence[str], *, required_name: str
) -> Any:
    key = first_available(container.files, aliases)
    if key is None:
        raise DataValidationError(
            f"NPZ artifact is missing {required_name}; keys are "
            + ", ".join(sorted(container.files))
        )
    try:
        return np.asarray(container[key])
    except ValueError as exc:
        raise DataValidationError(
            f"NPZ {required_name} array cannot be loaded without pickle"
        ) from exc


def load_npz_partition(
    path: Path, *, need_labels: bool
) -> PredictionPartition:
    with np.load(path, allow_pickle=False) as container:
        ids = array_from_npz(
            container, ID_ALIASES, required_name="sample identifiers"
        )
        probabilities = array_from_npz(
            container, PROBABILITY_ALIASES, required_name="probabilities"
        )
        labels = (
            array_from_npz(
                container, LABEL_ALIASES, required_name="calibration labels"
            )
            if need_labels
            else None
        )
        available_keys = sorted(container.files)
    partition = canonicalize_partition(
        ids,
        probabilities,
        labels,
        path=path,
    )
    partition.diagnostics["container"] = "npz"
    partition.diagnostics["available_keys"] = available_keys
    partition.diagnostics["test_label_array_accessed"] = False
    return partition


def normalize_partition_value(value: Any) -> str:
    token = normalized_token(value)
    if token in {
        "calibration",
        "cal",
        "validation",
        "valid",
        "val",
        "calib",
    }:
        return "calibration"
    if token in {"test", "testing", "holdout"}:
        return "test"
    return token


def normalize_method_value(value: Any) -> str:
    token = normalized_token(value)
    if token in {
        "",
        "raw",
        "base",
        "uncalibrated",
        "original",
        "none",
        "identity",
    }:
        return "raw"
    return token


def series_matches(series: Any, target: str) -> Any:
    normalized_target = normalized_token(target)
    return series.map(normalized_token) == normalized_target


def filter_table_chunk(
    frame: Any,
    *,
    cell: Mapping[str, Any],
    partition_name: str,
    source_column: str | None,
    outer_column: str | None,
    learner_column: str | None,
    learner_family_column: str | None,
    learner_seed_column: str | None,
    partition_column: str | None,
    method_column: str | None,
) -> Any:
    mask = np.ones(len(frame), dtype=bool)
    filters = (
        (source_column, normalize_scalar(cell.get("source_id"))),
        (outer_column, normalize_scalar(cell.get("outer_split_id"))),
        (learner_column, normalize_scalar(cell.get("learner_id"))),
        (
            learner_family_column,
            normalize_scalar(cell.get("learner_family")),
        ),
        (
            learner_seed_column,
            normalize_scalar(cell.get("learner_seed")),
        ),
    )
    for column, target in filters:
        if column is not None and target:
            mask &= np.asarray(series_matches(frame[column], target), dtype=bool)
    if partition_column is not None:
        partition_values = frame[partition_column].map(
            normalize_partition_value
        )
        mask &= np.asarray(
            partition_values == partition_name, dtype=bool
        )
    if method_column is not None:
        methods = frame[method_column].map(normalize_method_value)
        mask &= np.asarray(methods == "raw", dtype=bool)
    return frame.loc[mask]


def load_tabular_partition(
    path: Path,
    *,
    cell: Mapping[str, Any],
    partition_name: str,
    need_labels: bool,
) -> PredictionPartition:
    suffix = compound_suffix(path)
    if suffix in {".csv", ".csv.gz"}:
        header = pd.read_csv(path, nrows=0)
    elif suffix == ".parquet":
        declared_columns = cell.get(
            f"{partition_name}_manifest_columns", []
        )
        if not isinstance(declared_columns, list) or not all(
            isinstance(column, str)
            for column in declared_columns
        ) or not declared_columns:
            raise DataValidationError(
                "Parquet prediction loading requires manifest-declared "
                "columns so test-label columns are never read during "
                "schema discovery"
            )
        header = pd.DataFrame(
            columns=list(declared_columns)
        )
    else:
        raise DataValidationError(
            f"Unsupported tabular artifact suffix: {suffix}"
        )
    columns = [str(column) for column in header.columns]
    id_column = first_available(columns, ID_ALIASES)
    label_column = first_available(columns, LABEL_ALIASES)
    probability_column_names = probability_columns(columns)
    probability_array_column = first_available(
        columns, PROBABILITY_ALIASES
    )
    source_column = first_available(columns, SOURCE_ALIASES)
    outer_column = first_available(columns, OUTER_SPLIT_ALIASES)
    learner_column = first_available(columns, LEARNER_ALIASES)
    learner_family_column = first_available(
        columns, LEARNER_FAMILY_ALIASES
    )
    learner_seed_column = first_available(
        columns, LEARNER_SEED_ALIASES
    )
    partition_column = first_available(columns, PARTITION_ALIASES)
    method_column = first_available(columns, METHOD_ALIASES)

    if id_column is None:
        raise DataValidationError(
            f"{path.name} lacks a recognized sample-identifier column"
        )
    if need_labels and label_column is None:
        raise DataValidationError(
            f"{path.name} lacks a recognized calibration-label column"
        )
    if len(probability_column_names) < 2 and probability_array_column is None:
        raise DataValidationError(
            f"{path.name} lacks recognized probability columns"
        )

    selected_columns = {
        id_column,
        *probability_column_names,
        *(
            [probability_array_column]
            if probability_array_column is not None
            and not probability_column_names
            else []
        ),
        *([label_column] if need_labels and label_column else []),
        *[
            column
            for column in (
                source_column,
                outer_column,
                learner_column,
                learner_family_column,
                learner_seed_column,
                partition_column,
                method_column,
            )
            if column is not None
        ],
    }
    frames: list[Any] = []
    if suffix in {".csv", ".csv.gz"}:
        chunks: Iterable[Any] = pd.read_csv(
            path,
            usecols=sorted(selected_columns),
            chunksize=TABLE_CHUNK_SIZE,
        )
    else:
        chunks = [
            pd.read_parquet(path, columns=sorted(selected_columns))
        ]
    for chunk in chunks:
        filtered = filter_table_chunk(
            chunk,
            cell=cell,
            partition_name=partition_name,
            source_column=source_column,
            outer_column=outer_column,
            learner_column=learner_column,
            learner_family_column=learner_family_column,
            learner_seed_column=learner_seed_column,
            partition_column=partition_column,
            method_column=method_column,
        )
        if len(filtered):
            frames.append(filtered)
    if not frames:
        raise DataValidationError(
            f"{path.name} has no rows matching cell and partition "
            f"{partition_name}"
        )
    frame = pd.concat(frames, ignore_index=True)
    if probability_column_names:
        probabilities = frame[probability_column_names].to_numpy(
            dtype=np.float64
        )
    else:
        probabilities = parse_probability_array(
            frame[probability_array_column].tolist()
        )
    labels = (
        frame[label_column].to_numpy()
        if need_labels and label_column is not None
        else None
    )
    partition = canonicalize_partition(
        frame[id_column].to_numpy(),
        probabilities,
        labels,
        path=path,
    )
    partition.diagnostics.update(
        {
            "container": suffix.lstrip("."),
            "available_columns": columns,
            "loaded_columns": sorted(selected_columns),
            "probability_columns": probability_column_names,
            "probability_array_column": probability_array_column,
            "test_label_column_loaded": bool(
                not need_labels and label_column in selected_columns
            ),
        }
    )
    return partition


def load_prediction_partition(
    path: Path,
    *,
    cell: Mapping[str, Any],
    partition_name: str,
    need_labels: bool,
) -> PredictionPartition:
    suffix = compound_suffix(path)
    if suffix == ".npz":
        return load_npz_partition(path, need_labels=need_labels)
    if suffix in {".csv", ".csv.gz", ".parquet"}:
        return load_tabular_partition(
            path,
            cell=cell,
            partition_name=partition_name,
            need_labels=need_labels,
        )
    raise DataValidationError(
        f"Unsupported authoritative prediction artifact format: {suffix}"
    )


def log_ratio_features(probabilities: Any) -> Any:
    clipped = np.clip(
        np.asarray(probabilities, dtype=np.float64),
        PROBABILITY_CLIP,
        1.0,
    )
    log_probabilities = np.log(clipped)
    return (
        log_probabilities[:, :-1]
        - log_probabilities[:, [-1]]
    )


def parameter_count(class_count: int) -> int:
    reduced_count = class_count - 1
    return reduced_count * reduced_count + reduced_count


def unpack_parameters(parameters: Any, class_count: int) -> tuple[Any, Any]:
    reduced_count = class_count - 1
    expected = parameter_count(class_count)
    vector = np.asarray(parameters, dtype=np.float64)
    if vector.ndim != 1 or len(vector) != expected:
        raise ValueError(
            f"Expected {expected} ODIR parameters for {class_count} classes, "
            f"received shape {vector.shape}"
        )
    matrix_size = reduced_count * reduced_count
    weights = vector[:matrix_size].reshape(reduced_count, reduced_count)
    intercepts = vector[matrix_size:]
    return weights, intercepts


def pack_parameters(weights: Any, intercepts: Any) -> Any:
    return np.concatenate(
        [
            np.asarray(weights, dtype=np.float64).reshape(-1),
            np.asarray(intercepts, dtype=np.float64).reshape(-1),
        ]
    )


def initial_parameters(
    class_count: int,
    name: str,
    seed: int,
) -> Any:
    reduced_count = class_count - 1
    if name == "identity":
        weights = np.eye(reduced_count, dtype=np.float64)
        intercepts = np.zeros(reduced_count, dtype=np.float64)
    elif name == "zero":
        weights = np.zeros(
            (reduced_count, reduced_count), dtype=np.float64
        )
        intercepts = np.zeros(reduced_count, dtype=np.float64)
    elif name == "gaussian_identity":
        random_generator = np.random.default_rng(seed)
        weights = np.eye(reduced_count, dtype=np.float64)
        weights += random_generator.normal(
            0.0,
            PERTURBATION_STANDARD_DEVIATION,
            size=weights.shape,
        )
        intercepts = random_generator.normal(
            0.0,
            PERTURBATION_STANDARD_DEVIATION,
            size=reduced_count,
        )
    else:
        raise ValueError(f"Unknown initialization: {name}")
    return pack_parameters(weights, intercepts)


def reduced_softmax(logits_nonreference: Any) -> Any:
    nonreference = np.asarray(logits_nonreference, dtype=np.float64)
    if nonreference.ndim != 2:
        raise ValueError("Reduced logits must be a two-dimensional array")
    row_maxima = np.maximum(
        0.0, np.max(nonreference, axis=1)
    )
    shifted_nonreference = np.exp(
        nonreference - row_maxima[:, None]
    )
    shifted_reference = np.exp(-row_maxima)
    denominators = (
        np.sum(shifted_nonreference, axis=1)
        + shifted_reference
    )
    probabilities = np.empty(
        (len(nonreference), nonreference.shape[1] + 1),
        dtype=np.float64,
    )
    probabilities[:, :-1] = (
        shifted_nonreference / denominators[:, None]
    )
    probabilities[:, -1] = shifted_reference / denominators
    return probabilities


def reduced_log_normalizers(logits_nonreference: Any) -> Any:
    nonreference = np.asarray(logits_nonreference, dtype=np.float64)
    row_maxima = np.maximum(0.0, np.max(nonreference, axis=1))
    shifted_sum = (
        np.sum(
            np.exp(nonreference - row_maxima[:, None]),
            axis=1,
        )
        + np.exp(-row_maxima)
    )
    return row_maxima + np.log(shifted_sum)


def nll_from_logits(logits_nonreference: Any, labels: Any) -> float:
    nonreference = np.asarray(logits_nonreference, dtype=np.float64)
    label_array = np.asarray(labels, dtype=np.int64)
    reduced_count = nonreference.shape[1]
    target_logits = np.zeros(len(label_array), dtype=np.float64)
    nonreference_rows = label_array < reduced_count
    target_logits[nonreference_rows] = nonreference[
        np.flatnonzero(nonreference_rows),
        label_array[nonreference_rows],
    ]
    return float(
        np.mean(
            reduced_log_normalizers(nonreference)
            - target_logits
        )
    )


def predict_from_features(
    features: Any, parameters: Any, class_count: int
) -> Any:
    weights, intercepts = unpack_parameters(parameters, class_count)
    nonreference_logits = (
        np.asarray(features, dtype=np.float64) @ weights.T
        + intercepts
    )
    return reduced_softmax(nonreference_logits)


def objective_and_gradient(
    parameters: Any,
    features: Any,
    labels: Any,
    class_count: int,
    lambda_offdiag: float,
    lambda_intercept: float,
) -> tuple[float, Any]:
    weights, intercepts = unpack_parameters(parameters, class_count)
    feature_array = np.asarray(features, dtype=np.float64)
    label_array = np.asarray(labels, dtype=np.int64)
    row_count = len(feature_array)
    if row_count == 0:
        raise ValueError("Cannot fit ODIR on an empty training set")

    nonreference_logits = feature_array @ weights.T + intercepts
    probabilities = reduced_softmax(nonreference_logits)
    negative_log_likelihood = nll_from_logits(
        nonreference_logits, label_array
    )

    reduced_count = class_count - 1
    offdiagonal_mask = ~np.eye(reduced_count, dtype=bool)
    offdiagonal_values = weights[offdiagonal_mask]
    offdiagonal_penalty = float(
        lambda_offdiag * np.dot(
            offdiagonal_values, offdiagonal_values
        )
    )
    intercept_penalty = float(
        lambda_intercept * np.dot(intercepts, intercepts)
    )
    objective = (
        negative_log_likelihood
        + offdiagonal_penalty
        + intercept_penalty
    )

    residuals = probabilities[:, :-1].copy()
    nonreference_rows = label_array < reduced_count
    residuals[
        np.flatnonzero(nonreference_rows),
        label_array[nonreference_rows],
    ] -= 1.0
    residuals /= float(row_count)
    weight_gradient = residuals.T @ feature_array
    intercept_gradient = np.sum(residuals, axis=0)
    weight_gradient[offdiagonal_mask] += (
        2.0
        * lambda_offdiag
        * weights[offdiagonal_mask]
    )
    intercept_gradient += (
        2.0 * lambda_intercept * intercepts
    )
    gradient = pack_parameters(
        weight_gradient, intercept_gradient
    )
    return float(objective), gradient


def objective_components(
    parameters: Any,
    features: Any,
    labels: Any,
    class_count: int,
    lambda_offdiag: float,
    lambda_intercept: float,
) -> dict[str, float]:
    weights, intercepts = unpack_parameters(parameters, class_count)
    nonreference_logits = (
        np.asarray(features, dtype=np.float64) @ weights.T
        + intercepts
    )
    unpenalized_nll = nll_from_logits(
        nonreference_logits, labels
    )
    mask = ~np.eye(class_count - 1, dtype=bool)
    offdiagonal_penalty = float(
        lambda_offdiag
        * np.sum(np.square(weights[mask]), dtype=np.float64)
    )
    intercept_penalty = float(
        lambda_intercept
        * np.sum(np.square(intercepts), dtype=np.float64)
    )
    return {
        "unpenalized_nll": unpenalized_nll,
        "offdiag_penalty": offdiagonal_penalty,
        "intercept_penalty": intercept_penalty,
        "objective": (
            unpenalized_nll
            + offdiagonal_penalty
            + intercept_penalty
        ),
    }


def validation_nll(
    features: Any,
    labels: Any,
    parameters: Any,
    class_count: int,
) -> float:
    weights, intercepts = unpack_parameters(parameters, class_count)
    nonreference_logits = (
        np.asarray(features, dtype=np.float64) @ weights.T
        + intercepts
    )
    return nll_from_logits(nonreference_logits, labels)


@dataclass
class FitResult:
    parameters: Any
    log_row: dict[str, Any]
    verified: bool


def fit_odir(
    *,
    features: Any,
    labels: Any,
    class_count: int,
    lambda_offdiag: float,
    lambda_intercept: float,
    initialization: str,
    initialization_seed: int,
    metadata: Mapping[str, Any],
    stage: str,
    fold_id: str,
    n_folds: int,
    validation_features: Any | None = None,
    validation_labels: Any | None = None,
) -> FitResult:
    if optimize is None:
        raise RuntimeError("scipy.optimize is unavailable")
    start = initial_parameters(
        class_count, initialization, initialization_seed
    )
    started = time.perf_counter()
    result = optimize.minimize(
        objective_and_gradient,
        start,
        args=(
            features,
            labels,
            class_count,
            float(lambda_offdiag),
            float(lambda_intercept),
        ),
        method="L-BFGS-B",
        jac=True,
        options={
            "maxiter": MAX_ITERATIONS,
            "maxls": MAX_LINE_SEARCH_STEPS,
            "ftol": OPTIMIZER_FTOL,
            "gtol": OPTIMIZER_GTOL,
        },
    )
    elapsed = time.perf_counter() - started
    parameters = np.asarray(result.x, dtype=np.float64)
    final_objective, final_gradient = objective_and_gradient(
        parameters,
        features,
        labels,
        class_count,
        float(lambda_offdiag),
        float(lambda_intercept),
    )
    components = objective_components(
        parameters,
        features,
        labels,
        class_count,
        float(lambda_offdiag),
        float(lambda_intercept),
    )
    fitted_probabilities = predict_from_features(
        features, parameters, class_count
    )
    finite_parameters = bool(np.all(np.isfinite(parameters)))
    finite_probabilities = bool(
        np.all(np.isfinite(fitted_probabilities))
        and np.all(fitted_probabilities >= 0.0)
        and np.all(fitted_probabilities <= 1.0)
    )
    finite_objective = bool(
        math.isfinite(final_objective)
        and np.all(np.isfinite(final_gradient))
    )
    gradient_norm = (
        float(np.max(np.abs(final_gradient)))
        if len(final_gradient)
        else 0.0
    )
    message = normalize_scalar(result.message)
    message_token = normalized_token(message)
    iteration_limited = bool(
        int(getattr(result, "nit", 0)) >= MAX_ITERATIONS
        or (
            "iteration" in message_token
            and (
                "limit" in message_token
                or "maximum" in message_token
                or "exceeds" in message_token
            )
        )
    )
    verified = bool(
        bool(result.success)
        and not iteration_limited
        and finite_parameters
        and finite_probabilities
        and finite_objective
        and gradient_norm <= VERIFICATION_GRADIENT_TOLERANCE
    )
    if verified:
        status = "verified_fit"
    elif iteration_limited:
        status = "iteration_limited"
    elif not finite_parameters or not finite_probabilities or not finite_objective:
        status = "nonfinite_solution"
    elif gradient_norm > VERIFICATION_GRADIENT_TOLERANCE:
        status = "gradient_verification_failed"
    elif not bool(result.success):
        status = "optimizer_failed"
    else:
        status = "verification_failed"

    held_out_nll = ""
    if (
        verified
        and validation_features is not None
        and validation_labels is not None
    ):
        held_out_nll_value = validation_nll(
            validation_features,
            validation_labels,
            parameters,
            class_count,
        )
        held_out_nll = (
            held_out_nll_value
            if math.isfinite(held_out_nll_value)
            else ""
        )
        if held_out_nll == "":
            verified = False
            status = "nonfinite_validation_nll"

    log_row = {
        **{column: metadata.get(column, "") for column in CELL_METADATA_COLUMNS},
        "stage": stage,
        "fold_id": fold_id,
        "n_folds": int(n_folds),
        "lambda_offdiag": float(lambda_offdiag),
        "lambda_intercept": float(lambda_intercept),
        "initialization": initialization,
        "initialization_seed": int(initialization_seed),
        "train_size": int(len(features)),
        "validation_size": (
            int(len(validation_features))
            if validation_features is not None
            else 0
        ),
        "maxiter": MAX_ITERATIONS,
        "maxls": MAX_LINE_SEARCH_STEPS,
        "ftol": OPTIMIZER_FTOL,
        "gtol": OPTIMIZER_GTOL,
        "verification_gradient_tolerance": (
            VERIFICATION_GRADIENT_TOLERANCE
        ),
        "iterations": int(getattr(result, "nit", 0)),
        "function_evaluations": int(getattr(result, "nfev", 0)),
        "gradient_evaluations": int(getattr(result, "njev", 0)),
        "objective": float(final_objective),
        "unpenalized_nll": float(components["unpenalized_nll"]),
        "offdiag_penalty": float(components["offdiag_penalty"]),
        "intercept_penalty": float(components["intercept_penalty"]),
        "validation_nll": held_out_nll,
        "gradient_infinity_norm": gradient_norm,
        "optimizer_success": bool(result.success),
        "optimizer_status_code": int(getattr(result, "status", -1)),
        "optimizer_message": message,
        "finite_parameters": finite_parameters,
        "finite_probabilities": finite_probabilities,
        "iteration_limited": iteration_limited,
        "verified_fit": verified,
        "status": status,
        "elapsed_seconds": float(elapsed),
    }
    return FitResult(
        parameters=parameters,
        log_row=log_row,
        verified=verified,
    )


def stratified_fold_indices(
    labels: Any, n_folds: int, seed: int
) -> list[tuple[Any, Any]]:
    label_array = np.asarray(labels, dtype=np.int64)
    all_indices = np.arange(len(label_array), dtype=np.int64)
    validation_parts: list[list[Any]] = [
        [] for _ in range(n_folds)
    ]
    random_generator = np.random.default_rng(seed)
    for class_index in sorted(np.unique(label_array).tolist()):
        class_indices = np.flatnonzero(
            label_array == class_index
        ).astype(np.int64)
        class_indices = class_indices.copy()
        random_generator.shuffle(class_indices)
        offset = int(random_generator.integers(0, n_folds))
        for local_index, example_index in enumerate(class_indices):
            fold_index = (local_index + offset) % n_folds
            validation_parts[fold_index].append(example_index)

    folds: list[tuple[Any, Any]] = []
    for part in validation_parts:
        validation_indices = np.asarray(sorted(part), dtype=np.int64)
        train_mask = np.ones(len(label_array), dtype=bool)
        train_mask[validation_indices] = False
        training_indices = all_indices[train_mask]
        if len(validation_indices) == 0 or len(training_indices) == 0:
            raise DataValidationError(
                "Deterministic stratified split produced an empty fold"
            )
        folds.append((training_indices, validation_indices))
    return folds


def regularization_strength_rank(
    lambda_offdiag: float, lambda_intercept: float
) -> tuple[int, int, int, int, int]:
    offdiag_rank = REGULARIZATION_GRID.index(lambda_offdiag)
    intercept_rank = REGULARIZATION_GRID.index(lambda_intercept)
    return (
        offdiag_rank + intercept_rank,
        min(offdiag_rank, intercept_rank),
        max(offdiag_rank, intercept_rank),
        offdiag_rank,
        intercept_rank,
    )


def numeric_self_checks() -> dict[str, Any]:
    if np is None:
        raise RuntimeError("NumPy is unavailable")
    random_generator = np.random.default_rng(20260724)
    row_count = 19
    class_count = 5
    raw = random_generator.uniform(
        0.02, 1.0, size=(row_count, class_count)
    )
    probabilities = raw / np.sum(raw, axis=1, keepdims=True)
    features = log_ratio_features(probabilities)
    identity = initial_parameters(class_count, "identity", 0)
    reconstructed = predict_from_features(
        features, identity, class_count
    )
    identity_maximum_difference = float(
        np.max(np.abs(reconstructed - probabilities))
    )
    labels = np.arange(row_count, dtype=np.int64) % class_count
    parameters = identity + random_generator.normal(
        0.0, 0.05, size=identity.shape
    )
    objective, analytic_gradient = objective_and_gradient(
        parameters,
        features,
        labels,
        class_count,
        1e-2,
        1e-4,
    )
    epsilon = 1e-6
    finite_difference = np.empty_like(parameters)
    for index in range(len(parameters)):
        step = np.zeros_like(parameters)
        step[index] = epsilon
        plus, _ = objective_and_gradient(
            parameters + step,
            features,
            labels,
            class_count,
            1e-2,
            1e-4,
        )
        minus, _ = objective_and_gradient(
            parameters - step,
            features,
            labels,
            class_count,
            1e-2,
            1e-4,
        )
        finite_difference[index] = (plus - minus) / (
            2.0 * epsilon
        )
    maximum_absolute_gradient_error = float(
        np.max(np.abs(finite_difference - analytic_gradient))
    )
    gradient_scale = max(
        1.0,
        float(np.max(np.abs(finite_difference))),
        float(np.max(np.abs(analytic_gradient))),
    )
    maximum_relative_gradient_error = (
        maximum_absolute_gradient_error / gradient_scale
    )
    passed = bool(
        math.isfinite(objective)
        and identity_maximum_difference <= 1e-12
        and maximum_relative_gradient_error <= 1e-6
    )
    result = {
        "passed": passed,
        "identity_maximum_probability_difference": (
            identity_maximum_difference
        ),
        "maximum_absolute_gradient_error": (
            maximum_absolute_gradient_error
        ),
        "maximum_relative_gradient_error": (
            maximum_relative_gradient_error
        ),
        "finite_difference_epsilon": epsilon,
    }
    if not passed:
        raise RuntimeError(
            "Internal ODIR objective/gradient self-check failed: "
            + json.dumps(result, sort_keys=True)
        )
    return result


def cell_metadata(task: Mapping[str, Any]) -> dict[str, Any]:
    return {
        column: task.get(column, "")
        for column in CELL_METADATA_COLUMNS
    }


def integer_or_none(value: Any) -> int | None:
    text = normalize_scalar(value)
    if not text:
        return None
    try:
        numeric = float(text)
    except ValueError:
        return None
    if not math.isfinite(numeric) or not numeric.is_integer():
        return None
    return int(numeric)


def validate_expected_dimensions(
    *,
    task: Mapping[str, Any],
    calibration: PredictionPartition,
    test: PredictionPartition,
) -> None:
    if (
        calibration.probabilities.shape[1]
        != test.probabilities.shape[1]
    ):
        raise DataValidationError(
            "Calibration and test probability class dimensions differ: "
            f"{calibration.probabilities.shape[1]} versus "
            f"{test.probabilities.shape[1]}"
        )
    overlap = set(calibration.sample_ids.tolist()).intersection(
        test.sample_ids.tolist()
    )
    if overlap:
        raise DataValidationError(
            f"Calibration and test partitions overlap on {len(overlap)} "
            "sample identifiers"
        )
    expected_values = (
        (
            "calibration_size",
            integer_or_none(task.get("expected_calibration_size")),
            len(calibration.probabilities),
        ),
        (
            "test_size",
            integer_or_none(task.get("expected_test_size")),
            len(test.probabilities),
        ),
        (
            "class_count",
            integer_or_none(task.get("expected_class_count")),
            calibration.probabilities.shape[1],
        ),
    )
    for name, expected, observed in expected_values:
        if expected is not None and expected != int(observed):
            raise DataValidationError(
                f"Authoritative {name}={expected} does not match "
                f"artifact-derived value {int(observed)}"
            )


def verify_input_artifact(
    path_text: str, expected_sha256: str, partition_name: str
) -> tuple[Path, str]:
    if not path_text:
        raise DataValidationError(
            f"No resolved {partition_name} artifact path is available"
        )
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise DataValidationError(
            f"No valid manifest SHA-256 is available for the "
            f"{partition_name} artifact"
        )
    path = Path(path_text).resolve()
    try:
        path.relative_to(PROJECT_ROOT)
    except ValueError as exc:
        raise DataValidationError(
            f"{partition_name} artifact is outside the project root"
        ) from exc
    if not path.is_file():
        raise FileNotFoundError(
            f"{partition_name} artifact does not exist: {path}"
        )
    observed_sha256 = sha256_file(path)
    if observed_sha256 != expected_sha256:
        raise DataValidationError(
            f"{partition_name} artifact SHA-256 mismatch: expected "
            f"{expected_sha256}, observed {observed_sha256}"
        )
    return path, observed_sha256


def base_convergence_record(
    task: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        **cell_metadata(task),
        "convergence_stratum": "failed",
        "result_status": "failed",
        "performance_eligible": False,
        "tunable": False,
        "n_folds": "",
        "calibration_size": "",
        "test_size": "",
        "class_count": "",
        "class_counts": [],
        "reference_class": "",
        "selected_lambda_offdiag": "",
        "selected_lambda_intercept": "",
        "selected_start": "",
        "verified_start_count": 0,
        "agreeing_verified_start_count": 0,
        "agreeing_start_pairs": [],
        "representative_objective": "",
        "representative_gradient_infinity_norm": "",
        "test_labels_loaded": False,
        "failure_stage": "",
        "failure_reason": "",
        "checkpoint_path": relative_to_script(
            CHECKPOINT_DIR / f"{task['cell_id']}.json"
        ),
        "prediction_path": "",
        "prediction_sha256": "",
        "raw_calibration_path": task.get(
            "raw_calibration_path", ""
        ),
        "raw_test_path": task.get("raw_test_path", ""),
        "raw_calibration_sha256": task.get(
            "calibration_expected_sha256", ""
        ),
        "raw_test_sha256": task.get(
            "test_expected_sha256", ""
        ),
    }


def failure_decision_row(
    task: Mapping[str, Any],
    *,
    status: str,
    reason: str,
    class_counts: Sequence[int] | None = None,
    n_folds: int | str = "",
) -> dict[str, Any]:
    return {
        **cell_metadata(task),
        "decision_status": status,
        "n_folds": n_folds,
        "class_counts": list(class_counts or []),
        "lambda_offdiag": "",
        "lambda_intercept": "",
        "regularization_strength_rank": "",
        "fold_validation_nlls": [],
        "mean_validation_nll": "",
        "standard_deviation_validation_nll": "",
        "standard_error_validation_nll": "",
        "all_inner_fits_verified": False,
        "best_mean_validation_nll": "",
        "best_standard_error": "",
        "one_standard_error_threshold": "",
        "within_one_standard_error": False,
        "selected": False,
        "selection_rule": (
            "minimum mean validation NLL followed by a one-standard-error "
            "set and deterministic strongest-regularization ordering"
        ),
        "reason": reason,
    }


def cell_artifact_paths(
    task: Mapping[str, Any],
) -> dict[str, Path]:
    cell_id = str(task["cell_id"])
    return {
        "prediction": PREDICTION_DIR / f"{cell_id}.npz",
        "optimizer_log": (
            CELL_LOG_DIR / f"{cell_id}_optimizer_log.csv.gz"
        ),
        "tuning_decisions": (
            CELL_LOG_DIR / f"{cell_id}_tuning_decisions.json"
        ),
        "checkpoint": CHECKPOINT_DIR / f"{cell_id}.json",
    }


def write_cell_completion(
    *,
    task: Mapping[str, Any],
    record: dict[str, Any],
    optimizer_rows: Sequence[Mapping[str, Any]],
    tuning_rows: Sequence[Mapping[str, Any]],
    prediction_arrays: Mapping[str, Any] | None,
) -> dict[str, Any]:
    paths = cell_artifact_paths(task)
    prediction_hash = ""
    if prediction_arrays is not None:
        atomic_write_npz(paths["prediction"], prediction_arrays)
        prediction_hash = sha256_file(paths["prediction"])
        record["prediction_path"] = relative_to_script(
            paths["prediction"]
        )
        record["prediction_sha256"] = prediction_hash
    else:
        record["prediction_path"] = ""
        record["prediction_sha256"] = ""

    atomic_write_gzip_csv(
        paths["optimizer_log"],
        list(optimizer_rows),
        OPTIMIZER_LOG_COLUMNS,
    )
    atomic_write_json(paths["tuning_decisions"], list(tuning_rows))
    record["checkpoint_path"] = relative_to_script(
        paths["checkpoint"]
    )
    checkpoint = {
        "pipeline_version": PIPELINE_VERSION,
        "fingerprint": task["fingerprint"],
        "completed_at": utc_now(),
        "record": record,
        "optimizer_log_path": relative_to_script(
            paths["optimizer_log"]
        ),
        "optimizer_log_sha256": sha256_file(
            paths["optimizer_log"]
        ),
        "tuning_decisions_path": relative_to_script(
            paths["tuning_decisions"]
        ),
        "tuning_decisions_sha256": sha256_file(
            paths["tuning_decisions"]
        ),
        "prediction_path": record["prediction_path"],
        "prediction_sha256": prediction_hash,
    }
    atomic_write_json(paths["checkpoint"], checkpoint)
    return checkpoint


def regularization_settings() -> list[tuple[float, float]]:
    return [
        (float(lambda_offdiag), float(lambda_intercept))
        for lambda_offdiag in REGULARIZATION_GRID
        for lambda_intercept in REGULARIZATION_GRID
    ]


def process_cell(task: Mapping[str, Any]) -> dict[str, Any]:
    optimizer_rows: list[dict[str, Any]] = []
    tuning_rows: list[dict[str, Any]] = []
    record = base_convergence_record(task)
    stage = "input_validation"
    try:
        validation_error = normalize_scalar(
            task.get("input_validation_error")
        )
        if validation_error:
            raise DataValidationError(validation_error)

        calibration_path, observed_calibration_hash = (
            verify_input_artifact(
                str(task["calibration_path"]),
                str(task["calibration_expected_sha256"]),
                "calibration",
            )
        )
        test_path, observed_test_hash = verify_input_artifact(
            str(task["test_path"]),
            str(task["test_expected_sha256"]),
            "test",
        )
        record["raw_calibration_sha256"] = (
            observed_calibration_hash
        )
        record["raw_test_sha256"] = observed_test_hash

        stage = "artifact_loading"
        calibration = load_prediction_partition(
            calibration_path,
            cell=task,
            partition_name="calibration",
            need_labels=True,
        )
        test = load_prediction_partition(
            test_path,
            cell=task,
            partition_name="test",
            need_labels=False,
        )
        validate_expected_dimensions(
            task=task,
            calibration=calibration,
            test=test,
        )
        if calibration.labels is None:
            raise DataValidationError(
                "Calibration labels were not loaded"
            )
        if test.labels is not None:
            raise DataValidationError(
                "Internal invariant failed: test labels were loaded"
            )
        record["test_labels_loaded"] = False

        class_count = int(calibration.probabilities.shape[1])
        reference_class = class_count - 1
        labels = np.asarray(calibration.labels, dtype=np.int64)
        class_counts_array = np.bincount(
            labels, minlength=class_count
        )
        class_counts = [
            int(value) for value in class_counts_array.tolist()
        ]
        minimum_class_count = int(np.min(class_counts_array))
        record.update(
            {
                "calibration_size": int(
                    len(calibration.probabilities)
                ),
                "test_size": int(len(test.probabilities)),
                "class_count": class_count,
                "class_counts": class_counts,
                "reference_class": reference_class,
            }
        )

        if minimum_class_count < 2:
            reason = (
                "untunable_class_with_fewer_than_two_calibration_examples:"
                f"minimum_class_count={minimum_class_count}"
            )
            record.update(
                {
                    "convergence_stratum": "untunable",
                    "result_status": "untunable",
                    "performance_eligible": False,
                    "tunable": False,
                    "n_folds": 0,
                    "failure_stage": "tuning_eligibility",
                    "failure_reason": reason,
                }
            )
            tuning_rows.append(
                failure_decision_row(
                    task,
                    status="untunable",
                    reason=reason,
                    class_counts=class_counts,
                    n_folds=0,
                )
            )
            checkpoint = write_cell_completion(
                task=task,
                record=record,
                optimizer_rows=optimizer_rows,
                tuning_rows=tuning_rows,
                prediction_arrays=None,
            )
            return checkpoint

        n_folds = 3 if minimum_class_count >= 3 else 2
        record["tunable"] = True
        record["n_folds"] = n_folds
        features = log_ratio_features(
            calibration.probabilities
        )
        test_features = log_ratio_features(test.probabilities)
        folds = stratified_fold_indices(
            labels, n_folds, int(task["seed"])
        )

        stage = "cross_validation"
        candidate_rows: list[dict[str, Any]] = []
        inner_fit_cache: dict[
            tuple[int, float, float], FitResult
        ] = {}
        for lambda_offdiag, lambda_intercept in (
            regularization_settings()
        ):
            fold_nlls: list[float] = []
            all_verified = True
            for fold_index, (
                training_indices,
                validation_indices,
            ) in enumerate(folds):
                cache_key = (
                    fold_index,
                    lambda_offdiag,
                    lambda_intercept,
                )
                if cache_key not in inner_fit_cache:
                    inner_fit_cache[cache_key] = fit_odir(
                        features=features[training_indices],
                        labels=labels[training_indices],
                        class_count=class_count,
                        lambda_offdiag=lambda_offdiag,
                        lambda_intercept=lambda_intercept,
                        initialization="identity",
                        initialization_seed=int(task["seed"]),
                        metadata=task,
                        stage="inner_cv",
                        fold_id=str(fold_index),
                        n_folds=n_folds,
                        validation_features=features[
                            validation_indices
                        ],
                        validation_labels=labels[
                            validation_indices
                        ],
                    )
                fit = inner_fit_cache[cache_key]
                optimizer_rows.append(fit.log_row)
                if fit.verified and fit.log_row["validation_nll"] != "":
                    fold_nlls.append(
                        float(fit.log_row["validation_nll"])
                    )
                else:
                    all_verified = False
            if all_verified and len(fold_nlls) == n_folds:
                mean_nll = float(np.mean(fold_nlls))
                standard_deviation = float(
                    np.std(fold_nlls, ddof=1)
                )
                standard_error = (
                    standard_deviation / math.sqrt(n_folds)
                )
            else:
                mean_nll = math.nan
                standard_deviation = math.nan
                standard_error = math.nan
            rank = regularization_strength_rank(
                lambda_offdiag, lambda_intercept
            )
            candidate_rows.append(
                {
                    **cell_metadata(task),
                    "decision_status": (
                        "candidate_valid"
                        if all_verified
                        and len(fold_nlls) == n_folds
                        else "candidate_invalid"
                    ),
                    "n_folds": n_folds,
                    "class_counts": class_counts,
                    "lambda_offdiag": lambda_offdiag,
                    "lambda_intercept": lambda_intercept,
                    "regularization_strength_rank": list(rank),
                    "fold_validation_nlls": fold_nlls,
                    "mean_validation_nll": (
                        mean_nll if math.isfinite(mean_nll) else ""
                    ),
                    "standard_deviation_validation_nll": (
                        standard_deviation
                        if math.isfinite(standard_deviation)
                        else ""
                    ),
                    "standard_error_validation_nll": (
                        standard_error
                        if math.isfinite(standard_error)
                        else ""
                    ),
                    "all_inner_fits_verified": bool(
                        all_verified
                        and len(fold_nlls) == n_folds
                    ),
                    "best_mean_validation_nll": "",
                    "best_standard_error": "",
                    "one_standard_error_threshold": "",
                    "within_one_standard_error": False,
                    "selected": False,
                    "selection_rule": (
                        "Select all settings with mean validation NLL no "
                        "greater than best mean plus the standard error of "
                        "the best setting; choose the maximum deterministic "
                        "regularization-strength rank (sum of grid ranks, "
                        "then minimum rank, maximum rank, off-diagonal rank, "
                        "intercept rank)."
                    ),
                    "reason": (
                        ""
                        if all_verified
                        and len(fold_nlls) == n_folds
                        else "one_or_more_inner_fold_fits_not_strictly_verified"
                    ),
                    "_rank": rank,
                }
            )

        valid_candidates = [
            row
            for row in candidate_rows
            if row["all_inner_fits_verified"]
            and row["mean_validation_nll"] != ""
        ]
        if not valid_candidates:
            tuning_rows.extend(
                {
                    key: value
                    for key, value in row.items()
                    if not key.startswith("_")
                }
                for row in candidate_rows
            )
            raise ODIRTaskError(
                "No regularization setting had all inner-fold fits "
                "strictly verified"
            )

        best_candidate = min(
            valid_candidates,
            key=lambda row: (
                float(row["mean_validation_nll"]),
                tuple(-value for value in row["_rank"]),
            ),
        )
        best_mean = float(
            best_candidate["mean_validation_nll"]
        )
        best_standard_error = float(
            best_candidate["standard_error_validation_nll"]
        )
        one_standard_error_threshold = (
            best_mean + best_standard_error
        )
        one_se_candidates = [
            row
            for row in valid_candidates
            if float(row["mean_validation_nll"])
            <= one_standard_error_threshold + 1e-15
        ]
        selected_candidate = max(
            one_se_candidates,
            key=lambda row: (
                row["_rank"],
                float(row["lambda_offdiag"]),
                float(row["lambda_intercept"]),
            ),
        )
        for row in candidate_rows:
            is_within = bool(row in one_se_candidates)
            is_selected = row is selected_candidate
            row.update(
                {
                    "best_mean_validation_nll": best_mean,
                    "best_standard_error": best_standard_error,
                    "one_standard_error_threshold": (
                        one_standard_error_threshold
                    ),
                    "within_one_standard_error": is_within,
                    "selected": is_selected,
                    "decision_status": (
                        "selected"
                        if is_selected
                        else row["decision_status"]
                    ),
                }
            )
            tuning_rows.append(
                {
                    key: value
                    for key, value in row.items()
                    if not key.startswith("_")
                }
            )

        selected_lambda_offdiag = float(
            selected_candidate["lambda_offdiag"]
        )
        selected_lambda_intercept = float(
            selected_candidate["lambda_intercept"]
        )
        record["selected_lambda_offdiag"] = (
            selected_lambda_offdiag
        )
        record["selected_lambda_intercept"] = (
            selected_lambda_intercept
        )

        stage = "full_refit"
        full_fits: dict[str, FitResult] = {}
        calibration_predictions: dict[str, Any] = {}
        test_predictions: dict[str, Any] = {}
        for start_index, start_name in enumerate(START_NAMES):
            start_seed = (
                int(task["seed"]) + 104729 * start_index
            ) % (2**32 - 1)
            fit = fit_odir(
                features=features,
                labels=labels,
                class_count=class_count,
                lambda_offdiag=selected_lambda_offdiag,
                lambda_intercept=selected_lambda_intercept,
                initialization=start_name,
                initialization_seed=start_seed,
                metadata=task,
                stage="full_refit",
                fold_id="full",
                n_folds=n_folds,
            )
            optimizer_rows.append(fit.log_row)
            full_fits[start_name] = fit
            if fit.verified:
                calibration_predictions[start_name] = (
                    predict_from_features(
                        features,
                        fit.parameters,
                        class_count,
                    )
                )
                test_predictions[start_name] = (
                    predict_from_features(
                        test_features,
                        fit.parameters,
                        class_count,
                    )
                )

        verified_start_names = [
            start_name
            for start_name in START_NAMES
            if full_fits[start_name].verified
        ]
        agreement_details: list[dict[str, Any]] = []
        agreeing_pairs: list[str] = []
        participating_starts: set[str] = set()
        for first_index, first_name in enumerate(
            verified_start_names
        ):
            for second_name in verified_start_names[
                first_index + 1 :
            ]:
                first_objective = float(
                    full_fits[first_name].log_row["objective"]
                )
                second_objective = float(
                    full_fits[second_name].log_row["objective"]
                )
                objective_denominator = max(
                    abs(first_objective),
                    abs(second_objective),
                    np.finfo(np.float64).tiny,
                )
                relative_objective_difference = (
                    abs(first_objective - second_objective)
                    / objective_denominator
                )
                calibration_probability_difference = float(
                    np.max(
                        np.abs(
                            calibration_predictions[first_name]
                            - calibration_predictions[second_name]
                        )
                    )
                )
                test_probability_difference = float(
                    np.max(
                        np.abs(
                            test_predictions[first_name]
                            - test_predictions[second_name]
                        )
                    )
                )
                maximum_probability_difference = max(
                    calibration_probability_difference,
                    test_probability_difference,
                )
                agrees = bool(
                    relative_objective_difference
                    <= AGREEMENT_RELATIVE_OBJECTIVE_TOLERANCE
                    and maximum_probability_difference
                    <= AGREEMENT_PROBABILITY_TOLERANCE
                )
                pair_name = f"{first_name}~{second_name}"
                agreement_details.append(
                    {
                        "pair": pair_name,
                        "relative_objective_difference": (
                            relative_objective_difference
                        ),
                        "calibration_maximum_probability_difference": (
                            calibration_probability_difference
                        ),
                        "test_maximum_probability_difference": (
                            test_probability_difference
                        ),
                        "maximum_probability_difference": (
                            maximum_probability_difference
                        ),
                        "agrees": agrees,
                    }
                )
                if agrees:
                    agreeing_pairs.append(pair_name)
                    participating_starts.update(
                        (first_name, second_name)
                    )

        record["verified_start_count"] = len(
            verified_start_names
        )
        record["agreeing_verified_start_count"] = len(
            participating_starts
        )
        record["agreeing_start_pairs"] = agreeing_pairs
        record["start_agreement_details"] = agreement_details

        if len(participating_starts) < 2:
            raise ODIRTaskError(
                "Fewer than two strictly verified starts agree within "
                "the prescribed relative-objective and probability "
                "tolerances"
            )

        representative_start = min(
            participating_starts,
            key=lambda name: (
                float(full_fits[name].log_row["objective"]),
                START_NAMES.index(name),
            ),
        )
        representative_fit = full_fits[representative_start]
        representative_calibration_predictions = (
            calibration_predictions[representative_start]
        )
        representative_test_predictions = test_predictions[
            representative_start
        ]
        record.update(
            {
                "convergence_stratum": "verified",
                "result_status": "verified",
                "performance_eligible": True,
                "tunable": True,
                "selected_start": representative_start,
                "representative_objective": float(
                    representative_fit.log_row["objective"]
                ),
                "representative_gradient_infinity_norm": float(
                    representative_fit.log_row[
                        "gradient_infinity_norm"
                    ]
                ),
                "failure_stage": "",
                "failure_reason": "",
            }
        )
        weights, intercepts = unpack_parameters(
            representative_fit.parameters, class_count
        )
        prediction_arrays = {
            "calibration_sample_ids": np.asarray(
                calibration.sample_ids, dtype=np.str_
            ),
            "test_sample_ids": np.asarray(
                test.sample_ids, dtype=np.str_
            ),
            "calibration_labels": np.asarray(
                labels, dtype=np.int64
            ),
            "calibration_probabilities": np.asarray(
                representative_calibration_predictions,
                dtype=np.float64,
            ),
            "test_probabilities": np.asarray(
                representative_test_predictions,
                dtype=np.float64,
            ),
            "weights": np.asarray(weights, dtype=np.float64),
            "intercepts": np.asarray(
                intercepts, dtype=np.float64
            ),
            "reference_class": np.asarray(
                reference_class, dtype=np.int64
            ),
            "class_indices": np.arange(
                class_count, dtype=np.int64
            ),
            "lambda_offdiag": np.asarray(
                selected_lambda_offdiag, dtype=np.float64
            ),
            "lambda_intercept": np.asarray(
                selected_lambda_intercept, dtype=np.float64
            ),
            "selected_start": np.asarray(
                representative_start, dtype=np.str_
            ),
            "cell_id": np.asarray(
                task["cell_id"], dtype=np.str_
            ),
            "cell_key": np.asarray(
                task["cell_key"], dtype=np.str_
            ),
            "parameterization": np.asarray(
                "reference-class multinomial logits on "
                "log(p_nonreference/p_reference)",
                dtype=np.str_,
            ),
            "probability_clip": np.asarray(
                PROBABILITY_CLIP, dtype=np.float64
            ),
        }
        checkpoint = write_cell_completion(
            task=task,
            record=record,
            optimizer_rows=optimizer_rows,
            tuning_rows=tuning_rows,
            prediction_arrays=prediction_arrays,
        )
        return checkpoint
    except Exception as exc:
        reason = (
            f"{type(exc).__name__}:{str(exc).strip()}"
        ).replace("\n", " ")
        reason = reason[:4000]
        record.update(
            {
                "convergence_stratum": "failed",
                "result_status": "failed",
                "performance_eligible": False,
                "failure_stage": stage,
                "failure_reason": reason,
                "traceback_tail": traceback.format_exc(limit=8)[
                    -8000:
                ],
            }
        )
        if not tuning_rows:
            tuning_rows.append(
                failure_decision_row(
                    task,
                    status="failed",
                    reason=reason,
                    class_counts=record.get("class_counts", []),
                    n_folds=record.get("n_folds", ""),
                )
            )
        return write_cell_completion(
            task=task,
            record=record,
            optimizer_rows=optimizer_rows,
            tuning_rows=tuning_rows,
            prediction_arrays=None,
        )


def initialize_worker() -> None:
    for variable in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
        "NUMEXPR_NUM_THREADS",
        "BLIS_NUM_THREADS",
    ):
        os.environ[variable] = "1"


def resolve_output_reference(reference: str) -> Path:
    path = Path(reference)
    resolved = path.resolve() if path.is_absolute() else (SCRIPT_DIR / path).resolve()
    try:
        resolved.relative_to(SCRIPT_DIR)
    except ValueError as exc:
        raise DataValidationError(
            f"Checkpoint references an output outside the task directory: "
            f"{reference}"
        ) from exc
    return resolved


def load_json_object(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise DataValidationError(
            f"Expected a JSON object in {path}"
        )
    return value


def valid_resume_checkpoint(
    task: Mapping[str, Any],
    *,
    input_hash_cache: dict[str, str],
) -> dict[str, Any] | None:
    paths = cell_artifact_paths(task)
    checkpoint_path = paths["checkpoint"]
    if not checkpoint_path.is_file():
        return None
    try:
        checkpoint = load_json_object(checkpoint_path)
        if checkpoint.get("pipeline_version") != PIPELINE_VERSION:
            return None
        if checkpoint.get("fingerprint") != task["fingerprint"]:
            return None
        record = checkpoint.get("record")
        if not isinstance(record, dict):
            return None
        if record.get("cell_id") != task["cell_id"]:
            return None

        for partition_name in ("calibration", "test"):
            path_text = str(task.get(f"{partition_name}_path", ""))
            expected_hash = str(
                task.get(
                    f"{partition_name}_expected_sha256", ""
                )
            )
            if not path_text or not expected_hash:
                return None
            path = Path(path_text).resolve()
            cache_key = path.as_posix()
            if cache_key not in input_hash_cache:
                if not path.is_file():
                    return None
                input_hash_cache[cache_key] = sha256_file(path)
            if input_hash_cache[cache_key] != expected_hash:
                return None

        artifact_checks = (
            ("optimizer_log_path", "optimizer_log_sha256"),
            (
                "tuning_decisions_path",
                "tuning_decisions_sha256",
            ),
        )
        for path_key, hash_key in artifact_checks:
            reference = normalize_scalar(checkpoint.get(path_key))
            expected = normalize_scalar(checkpoint.get(hash_key))
            if not reference or not expected:
                return None
            output_path = resolve_output_reference(reference)
            if (
                not output_path.is_file()
                or sha256_file(output_path) != expected
            ):
                return None
        if record.get("convergence_stratum") == "verified":
            prediction_reference = normalize_scalar(
                checkpoint.get("prediction_path")
            )
            prediction_hash = normalize_scalar(
                checkpoint.get("prediction_sha256")
            )
            if not prediction_reference or not prediction_hash:
                return None
            prediction_path = resolve_output_reference(
                prediction_reference
            )
            if (
                not prediction_path.is_file()
                or sha256_file(prediction_path) != prediction_hash
            ):
                return None
        return checkpoint
    except Exception:
        return None


def emergency_failure_checkpoint(
    task: Mapping[str, Any], exc: BaseException
) -> dict[str, Any]:
    reason = (
        f"worker_process_failure:{type(exc).__name__}:{exc}"
    ).replace("\n", " ")[:4000]
    record = base_convergence_record(task)
    record.update(
        {
            "convergence_stratum": "failed",
            "result_status": "failed",
            "performance_eligible": False,
            "failure_stage": "worker_process",
            "failure_reason": reason,
        }
    )
    decisions = [
        failure_decision_row(
            task,
            status="failed",
            reason=reason,
        )
    ]
    return write_cell_completion(
        task=task,
        record=record,
        optimizer_rows=[],
        tuning_rows=decisions,
        prediction_arrays=None,
    )


def read_checkpoint_optimizer_rows(
    checkpoint: Mapping[str, Any],
) -> list[dict[str, str]]:
    path = resolve_output_reference(
        str(checkpoint["optimizer_log_path"])
    )
    return read_gzip_csv_rows(path)


def read_checkpoint_tuning_rows(
    checkpoint: Mapping[str, Any],
) -> list[dict[str, Any]]:
    path = resolve_output_reference(
        str(checkpoint["tuning_decisions_path"])
    )
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, list) or not all(
        isinstance(row, dict) for row in value
    ):
        raise DataValidationError(
            f"Invalid per-cell tuning decision file: {path}"
        )
    return value


def configuration_summary(workers: int) -> dict[str, Any]:
    return {
        "pipeline_version": PIPELINE_VERSION,
        "parameterization": {
            "name": "identifiable reference-class log-ratio ODIR",
            "reference_class": "last class index",
            "features": "log(clip(p_j,1e-12)/clip(p_reference,1e-12))",
            "nonreference_logits": "Theta @ features + intercept",
            "reference_logit": 0.0,
            "identity_start": "Theta=I, intercept=0",
        },
        "objective": {
            "data_term": "mean calibration negative log likelihood",
            "offdiagonal_penalty": (
                "lambda_offdiag * sum(Theta_ij^2 for i != j)"
            ),
            "intercept_penalty": (
                "lambda_intercept * sum(intercept_i^2)"
            ),
            "diagonal_weights_penalized": False,
        },
        "regularization_grid": list(REGULARIZATION_GRID),
        "grid_shape": [3, 3],
        "cross_validation": {
            "default_folds": 3,
            "folds_when_minimum_class_count_is_two": 2,
            "untunable_when_minimum_class_count_below": 2,
            "splitter": (
                "deterministic shuffled stratified folds derived from "
                "SHA-256 cell-key seed"
            ),
            "score": "unpenalized held-out calibration NLL",
            "test_labels_used": False,
        },
        "selection_rule": {
            "name": "deterministic one-standard-error rule",
            "threshold": (
                "best mean validation NLL plus standard error of the "
                "best setting"
            ),
            "stronger_regularization_order": (
                "sum of grid ranks, minimum rank, maximum rank, "
                "off-diagonal rank, intercept rank"
            ),
        },
        "full_refit_starts": list(START_NAMES),
        "gaussian_perturbation_standard_deviation": (
            PERTURBATION_STANDARD_DEVIATION
        ),
        "optimizer": {
            "method": "L-BFGS-B",
            "analytic_gradient": True,
            "maxiter": MAX_ITERATIONS,
            "maxls": MAX_LINE_SEARCH_STEPS,
            "ftol": OPTIMIZER_FTOL,
            "gtol": OPTIMIZER_GTOL,
        },
        "verification": {
            "optimizer_success_required": True,
            "finite_parameters_and_probabilities_required": True,
            "gradient_infinity_norm_maximum": (
                VERIFICATION_GRADIENT_TOLERANCE
            ),
            "minimum_agreeing_verified_starts": 2,
            "relative_objective_tolerance": (
                AGREEMENT_RELATIVE_OBJECTIVE_TOLERANCE
            ),
            "maximum_probability_difference": (
                AGREEMENT_PROBABILITY_TOLERANCE
            ),
        },
        "processes": int(workers),
        "blas_threads_per_process": 1,
    }


def runtime_summary() -> dict[str, Any]:
    signatures: dict[str, str] = {}
    if np is not None:
        signatures["numpy.load"] = str(
            inspect.signature(np.load)
        )
    if pd is not None:
        signatures["pandas.read_csv"] = str(
            inspect.signature(pd.read_csv)
        )
        signatures["pandas.read_parquet"] = str(
            inspect.signature(pd.read_parquet)
        )
    if optimize is not None:
        signatures["scipy.optimize.minimize"] = str(
            inspect.signature(optimize.minimize)
        )
    return {
        "python": sys.version.split()[0],
        "packages": {
            "numpy": package_version("numpy"),
            "pandas": package_version("pandas"),
            "scipy": package_version("scipy"),
        },
        "api_signatures": signatures,
    }


def validate_runtime_apis() -> None:
    required_signatures = (
        (
            "numpy.load",
            np.load,
            {"file", "allow_pickle"},
        ),
        (
            "pandas.read_csv",
            pd.read_csv,
            {"filepath_or_buffer", "usecols", "chunksize"},
        ),
        (
            "pandas.read_parquet",
            pd.read_parquet,
            {"path", "columns"},
        ),
        (
            "scipy.optimize.minimize",
            optimize.minimize,
            {"fun", "x0", "method", "jac", "options"},
        ),
    )
    for name, callable_object, required_parameters in (
        required_signatures
    ):
        parameters = set(
            inspect.signature(callable_object).parameters
        )
        missing = required_parameters - parameters
        if missing:
            raise RuntimeError(
                f"Installed {name} API is incompatible; missing "
                f"parameters: {', '.join(sorted(missing))}"
            )


def stratum_summary(
    records: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    total = len(records)
    output: dict[str, Any] = {}
    for stratum in ("verified", "untunable", "failed"):
        matching = [
            record
            for record in records
            if record.get("convergence_stratum") == stratum
        ]
        eligible_count = sum(
            bool(record.get("performance_eligible"))
            for record in matching
        )
        output[stratum] = {
            "cell_count": len(matching),
            "cell_rate": (
                len(matching) / total if total else 0.0
            ),
            "performance_eligible_count": eligible_count,
            "performance_eligible_rate_within_stratum": (
                eligible_count / len(matching)
                if matching
                else 0.0
            ),
        }
    return output


def aggregate_cell_outputs(
    *,
    tasks: Sequence[Mapping[str, Any]],
    checkpoints_by_cell: Mapping[str, Mapping[str, Any]],
    audit_directory: Path,
    manifest: Mapping[str, Any],
    schema_inspection: Mapping[str, Any],
    self_checks: Mapping[str, Any],
    workers: int,
    resumed_cell_count: int,
    started_at: str,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    records: list[dict[str, Any]] = []
    optimizer_rows: list[dict[str, Any]] = []
    tuning_rows: list[dict[str, Any]] = []
    for task in tasks:
        checkpoint = checkpoints_by_cell.get(str(task["cell_id"]))
        if checkpoint is None:
            raise RuntimeError(
                f"No completion checkpoint exists for cell "
                f"{task['cell_id']}"
            )
        record = checkpoint.get("record")
        if not isinstance(record, dict):
            raise RuntimeError(
                f"Checkpoint for {task['cell_id']} lacks a record"
            )
        records.append(dict(record))
        optimizer_rows.extend(
            read_checkpoint_optimizer_rows(checkpoint)
        )
        tuning_rows.extend(
            read_checkpoint_tuning_rows(checkpoint)
        )

    prediction_index_rows = [
        {
            column: record.get(column, "")
            for column in PREDICTION_INDEX_COLUMNS
        }
        for record in records
    ]
    convergence_rows = [
        {
            column: record.get(column, "")
            for column in CONVERGENCE_STRATA_COLUMNS
        }
        for record in records
    ]
    atomic_write_gzip_csv(
        PREDICTIONS_INDEX_PATH,
        prediction_index_rows,
        PREDICTION_INDEX_COLUMNS,
    )
    atomic_write_gzip_csv(
        OPTIMIZER_LOG_PATH,
        optimizer_rows,
        OPTIMIZER_LOG_COLUMNS,
    )
    atomic_write_gzip_csv(
        TUNING_DECISIONS_PATH,
        tuning_rows,
        TUNING_DECISION_COLUMNS,
    )
    atomic_write_gzip_csv(
        CONVERGENCE_STRATA_PATH,
        convergence_rows,
        CONVERGENCE_STRATA_COLUMNS,
    )

    total = len(records)
    verified_count = sum(
        record.get("convergence_stratum") == "verified"
        for record in records
    )
    untunable_count = sum(
        record.get("convergence_stratum") == "untunable"
        for record in records
    )
    failed_count = sum(
        record.get("convergence_stratum") == "failed"
        for record in records
    )
    two_agreeing_count = sum(
        int(record.get("agreeing_verified_start_count", 0) or 0)
        >= 2
        for record in records
    )
    verified_rate = verified_count / total if total else 0.0
    two_agreeing_rate = (
        two_agreeing_count / total if total else 0.0
    )
    complete_cell_accounting = (
        len(records) == len(tasks)
        and len({record["cell_id"] for record in records})
        == len(tasks)
    )

    log_rows_by_cell: dict[str, list[dict[str, Any]]] = {}
    for row in optimizer_rows:
        log_rows_by_cell.setdefault(
            normalize_scalar(row.get("cell_id")), []
        ).append(row)
    unsafe_confirmatory_cells: list[str] = []
    for record in records:
        if record.get("convergence_stratum") != "verified":
            continue
        selected_start = normalize_scalar(
            record.get("selected_start")
        )
        matching_rows = [
            row
            for row in log_rows_by_cell.get(
                normalize_scalar(record.get("cell_id")), []
            )
            if normalize_scalar(row.get("stage")) == "full_refit"
            and normalize_scalar(row.get("initialization"))
            == selected_start
        ]
        if (
            len(matching_rows) != 1
            or normalize_scalar(
                matching_rows[0].get("status")
            )
            != "verified_fit"
            or normalize_scalar(
                matching_rows[0].get("iteration_limited")
            ).lower()
            == "true"
        ):
            unsafe_confirmatory_cells.append(
                normalize_scalar(record.get("cell_id"))
            )

    family_summaries = manifest.get("family_summaries")
    if not isinstance(family_summaries, dict):
        family_summaries = {}
    repeated_family_summary = family_summaries.get(
        "repeated_300", {}
    )
    if not isinstance(repeated_family_summary, dict):
        repeated_family_summary = {}

    success_criteria = {
        "every_authoritative_cell_has_terminal_record": (
            complete_cell_accounting
        ),
        "no_test_labels_influence_tuning": True,
        "at_least_95_percent_cells_have_two_agreeing_verified_starts": (
            bool(total > 0 and two_agreeing_rate >= 0.95)
        ),
        "no_iteration_limited_or_gradient_failing_solution_is_confirmatory": (
            not unsafe_confirmatory_cells
        ),
        "convergence_and_eligibility_reported_by_stratum": True,
    }
    all_success_criteria_met = bool(
        all(success_criteria.values())
    )
    if total == 0:
        status = "blocked_no_authoritative_cells"
    elif all_success_criteria_met:
        status = "completed"
    else:
        status = "completed_with_convergence_shortfall"

    convergence_summary = {
        "status": status,
        "generated_at": utc_now(),
        "pipeline_version": PIPELINE_VERSION,
        "authoritative_cell_count": total,
        "verified_cell_count": verified_count,
        "untunable_cell_count": untunable_count,
        "failed_cell_count": failed_count,
        "verified_cell_rate": verified_rate,
        "two_agreeing_verified_start_cell_count": (
            two_agreeing_count
        ),
        "two_agreeing_verified_start_cell_rate": (
            two_agreeing_rate
        ),
        "performance_eligible_cell_count": verified_count,
        "performance_eligible_cell_rate": verified_rate,
        "strata": stratum_summary(records),
        "failure_reason_counts": {
            reason: sum(
                record.get("failure_reason") == reason
                for record in records
            )
            for reason in sorted(
                {
                    normalize_scalar(
                        record.get("failure_reason")
                    )
                    for record in records
                    if normalize_scalar(
                        record.get("failure_reason")
                    )
                }
            )
        },
        "unsafe_confirmatory_cell_ids": (
            unsafe_confirmatory_cells
        ),
        "success_criteria": success_criteria,
        "all_success_criteria_met": all_success_criteria_met,
        "configuration": configuration_summary(workers),
        "data_provenance": {
            "audit_directory": relative_to_script(
                audit_directory
            ),
            "test_labels_loaded": False,
            "base_model_weights_or_predictions_modified": False,
        },
        "authoritative_family_context": repeated_family_summary,
    }
    atomic_write_json(
        CONVERGENCE_SUMMARY_PATH, convergence_summary
    )

    research_seed: dict[str, Any] | None = None
    if total == 0:
        exclusion_reasons = repeated_family_summary.get(
            "exclusion_reasons", []
        )
        if not isinstance(exclusion_reasons, list):
            exclusion_reasons = [str(exclusion_reasons)]
        research_seed = {
            "title": (
                "The repeated benchmark cannot support a converged "
                "prediction-level ODIR refit"
            ),
            "summary": (
                "The authoritative audit contains zero source-split-"
                "learner-seed cells, so no leakage-free repeated-split "
                "ODIR fit or confirmatory ODIR estimate can be produced. "
                "The upstream repeated family lacks usable paired "
                "per-example calibration/test prediction artifacts."
            ),
            "seed_type": "broken_assumption",
            "trigger": (
                "authoritative_cells.csv.gz had the validated schema but "
                "zero rows; repeated-family exclusion reasons were: "
                + "; ".join(str(reason) for reason in exclusion_reasons)
            ),
            "follow_up_questions": [
                (
                    "Can the original repeated fits be re-exported with "
                    "per-example calibration labels, calibration/test "
                    "probabilities, sample IDs, outer-split IDs, and "
                    "learner seeds without retraining?"
                ),
                (
                    "Were data-split and learner random seeds crossed, or "
                    "was one generic seed used for both?"
                ),
                (
                    "Does converged ODIR change selective-risk conclusions "
                    "once an auditable repeated design is available?"
                ),
            ],
            "tags": [
                "calibration",
                "artifact-provenance",
                "repeated-splits",
                "reproducibility",
                "ODIR",
            ],
            "confidence": 0.99,
            "evidence_paths": [
                relative_to_script(
                    audit_directory
                    / "artifact_manifest.json"
                ),
                relative_to_script(
                    audit_directory
                    / "authoritative_cells.csv.gz"
                ),
                relative_to_script(CONVERGENCE_SUMMARY_PATH),
            ],
        }
    elif total >= 20 and two_agreeing_rate < 0.95:
        research_seed = {
            "title": (
                "Strict multi-start ODIR convergence falls below the "
                "prespecified reproducibility threshold"
            ),
            "summary": (
                f"Only {two_agreeing_count} of {total} authoritative "
                "cells had at least two strictly verified starts agreeing "
                "on objective and probabilities, below the prespecified "
                "95% threshold. Nonverified cells were excluded from "
                "confirmatory performance analysis."
            ),
            "seed_type": "negative_result",
            "trigger": (
                f"two-agreeing-start rate={two_agreeing_rate:.6g}"
            ),
            "follow_up_questions": [
                (
                    "Are convergence failures concentrated by source, "
                    "learner family, class count, or calibration size?"
                ),
                (
                    "Would a fully penalized identifiable Dirichlet model "
                    "retain calibration performance while improving "
                    "optimization stability?"
                ),
            ],
            "tags": [
                "calibration",
                "optimization",
                "convergence",
                "ODIR",
            ],
            "confidence": 0.9,
            "evidence_paths": [
                relative_to_script(CONVERGENCE_SUMMARY_PATH),
                relative_to_script(CONVERGENCE_STRATA_PATH),
                relative_to_script(OPTIMIZER_LOG_PATH),
            ],
        }
    if research_seed is not None:
        atomic_write_json(RESEARCH_SEED_PATH, research_seed)

    output_paths = {
        "odir_predictions_index": PREDICTIONS_INDEX_PATH,
        "optimizer_log": OPTIMIZER_LOG_PATH,
        "tuning_decisions": TUNING_DECISIONS_PATH,
        "convergence_summary": CONVERGENCE_SUMMARY_PATH,
        "convergence_strata": CONVERGENCE_STRATA_PATH,
    }
    output_hashes = {
        name: sha256_file(path)
        for name, path in output_paths.items()
    }
    results: dict[str, Any] = {
        "status": status,
        "task": "Converged repeated-split ODIR refit",
        "started_at": started_at,
        "completed_at": utc_now(),
        "runtime": runtime_summary(),
        "schema_inspection": schema_inspection,
        "input_provenance": {
            "audit_directory": relative_to_script(
                audit_directory
            ),
            "artifact_manifest": relative_to_script(
                audit_directory / "artifact_manifest.json"
            ),
            "artifact_manifest_sha256": sha256_file(
                audit_directory / "artifact_manifest.json"
            ),
            "authoritative_cells": relative_to_script(
                audit_directory / "authoritative_cells.csv.gz"
            ),
            "authoritative_cells_sha256": sha256_file(
                audit_directory
                / "authoritative_cells.csv.gz"
            ),
            "manifest_version": manifest.get(
                "manifest_version"
            ),
            "test_labels_loaded": False,
        },
        "configuration": configuration_summary(workers),
        "numeric_self_checks": self_checks,
        "key_metrics": {
            "authoritative_cell_count": total,
            "newly_processed_cell_count": (
                total - resumed_cell_count
            ),
            "resumed_cell_count": resumed_cell_count,
            "verified_cell_count": verified_count,
            "untunable_cell_count": untunable_count,
            "failed_cell_count": failed_count,
            "verified_cell_rate": verified_rate,
            "two_agreeing_verified_start_cell_count": (
                two_agreeing_count
            ),
            "two_agreeing_verified_start_cell_rate": (
                two_agreeing_rate
            ),
            "performance_eligible_cell_count": verified_count,
            "optimizer_log_row_count": len(optimizer_rows),
            "tuning_decision_row_count": len(tuning_rows),
        },
        "convergence_strata": stratum_summary(records),
        "success_criteria": success_criteria,
        "all_success_criteria_met": all_success_criteria_met,
        "outputs": {
            name: relative_to_script(path)
            for name, path in output_paths.items()
        },
        "output_sha256": output_hashes,
    }
    if research_seed is not None:
        results["research_seed"] = research_seed
        results["outputs"]["research_seed"] = relative_to_script(
            RESEARCH_SEED_PATH
        )
        results["output_sha256"]["research_seed"] = (
            sha256_file(RESEARCH_SEED_PATH)
        )
    atomic_write_json(RESULTS_PATH, results)
    return results, research_seed


def write_fatal_outputs(
    *,
    error: BaseException,
    started_at: str,
    audit_directory: Path | None = None,
) -> None:
    ensure_output_directories()
    atomic_write_gzip_csv(
        PREDICTIONS_INDEX_PATH, [], PREDICTION_INDEX_COLUMNS
    )
    atomic_write_gzip_csv(
        OPTIMIZER_LOG_PATH, [], OPTIMIZER_LOG_COLUMNS
    )
    atomic_write_gzip_csv(
        TUNING_DECISIONS_PATH, [], TUNING_DECISION_COLUMNS
    )
    atomic_write_gzip_csv(
        CONVERGENCE_STRATA_PATH,
        [],
        CONVERGENCE_STRATA_COLUMNS,
    )
    reason = (
        f"{type(error).__name__}:{str(error).strip()}"
    ).replace("\n", " ")[:8000]
    summary = {
        "status": "fatal_error",
        "generated_at": utc_now(),
        "pipeline_version": PIPELINE_VERSION,
        "authoritative_cell_count": 0,
        "verified_cell_count": 0,
        "untunable_cell_count": 0,
        "failed_cell_count": 0,
        "fatal_error": reason,
        "traceback_tail": traceback.format_exc(limit=12)[-12000:],
        "all_success_criteria_met": False,
    }
    atomic_write_json(CONVERGENCE_SUMMARY_PATH, summary)
    results = {
        "status": "fatal_error",
        "task": "Converged repeated-split ODIR refit",
        "started_at": started_at,
        "completed_at": utc_now(),
        "fatal_error": reason,
        "runtime": runtime_summary(),
        "input_provenance": {
            "audit_directory": (
                relative_to_script(audit_directory)
                if audit_directory is not None
                else None
            )
        },
        "key_metrics": {
            "authoritative_cell_count": 0,
            "verified_cell_count": 0,
            "untunable_cell_count": 0,
            "failed_cell_count": 0,
        },
        "all_success_criteria_met": False,
        "outputs": {
            "odir_predictions_index": relative_to_script(
                PREDICTIONS_INDEX_PATH
            ),
            "optimizer_log": relative_to_script(
                OPTIMIZER_LOG_PATH
            ),
            "tuning_decisions": relative_to_script(
                TUNING_DECISIONS_PATH
            ),
            "convergence_summary": relative_to_script(
                CONVERGENCE_SUMMARY_PATH
            ),
            "convergence_strata": relative_to_script(
                CONVERGENCE_STRATA_PATH
            ),
        },
    }
    atomic_write_json(RESULTS_PATH, results)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Refit strictly verified reference-class ODIR calibrators "
            "from authoritative cached probabilities."
        )
    )
    parser.add_argument(
        "--audit-dir",
        default=None,
        help=(
            "Directory containing artifact_manifest.json and "
            "authoritative_cells.csv.gz."
        ),
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=DEFAULT_WORKERS,
        help="Worker process count; the confirmatory default is 3.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Ignore matching completed checkpoints and refit cells.",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run numerical objective/gradient checks and exit.",
    )
    return parser.parse_args()


def run_pipeline() -> int:
    arguments = parse_arguments()
    if DEPENDENCY_ERROR is not None:
        raise RuntimeError(
            "Required runtime packages could not be imported: "
            + DEPENDENCY_ERROR
        )
    validate_runtime_apis()
    if arguments.workers < 1 or arguments.workers > DEFAULT_WORKERS:
        raise ValueError(
            f"--workers must be between 1 and {DEFAULT_WORKERS}"
        )
    self_checks = numeric_self_checks()
    if arguments.self_test:
        safe_print(
            json.dumps(
                {
                    "status": "passed",
                    "numeric_self_checks": self_checks,
                },
                sort_keys=True,
            )
        )
        return 0

    started_at = utc_now()
    audit_directory: Path | None = None
    try:
        ensure_output_directories()
        safe_print(
            "Starting converged repeated-split ODIR refit"
        )
        audit_directory = resolve_audit_directory(
            arguments.audit_dir
        )
        manifest, cells, schema_inspection = (
            inspect_and_load_audit(audit_directory)
        )
        safe_print(
            f"Inspected authoritative schema: {len(cells)} cells, "
            f"{len(cells.columns)} columns"
        )
        artifact_index = build_manifest_artifact_index(
            manifest
        )
        tasks = build_cell_tasks(cells, artifact_index)

        checkpoints_by_cell: dict[str, dict[str, Any]] = {}
        pending_tasks: list[dict[str, Any]] = []
        input_hash_cache: dict[str, str] = {}
        if arguments.force:
            pending_tasks.extend(tasks)
        else:
            for task in tasks:
                checkpoint = valid_resume_checkpoint(
                    task,
                    input_hash_cache=input_hash_cache,
                )
                if checkpoint is None:
                    pending_tasks.append(task)
                else:
                    checkpoints_by_cell[
                        str(task["cell_id"])
                    ] = checkpoint
        resumed_cell_count = (
            len(tasks) - len(pending_tasks)
        )
        if resumed_cell_count:
            safe_print(
                f"Resuming {resumed_cell_count} completed cells"
            )

        if pending_tasks:
            process_count = min(
                arguments.workers, len(pending_tasks)
            )
            safe_print(
                f"Fitting {len(pending_tasks)} cells with "
                f"{process_count} process"
                f"{'es' if process_count != 1 else ''}"
            )
            if process_count == 1:
                for completed_number, task in enumerate(
                    pending_tasks, start=1
                ):
                    checkpoint = process_cell(task)
                    checkpoints_by_cell[
                        str(task["cell_id"])
                    ] = checkpoint
                    record = checkpoint["record"]
                    safe_print(
                        f"Completed cell {completed_number}/"
                        f"{len(pending_tasks)}: "
                        f"{record['convergence_stratum']} "
                        f"{record['source_id']} "
                        f"{record['learner_id']}"
                    )
            else:
                context = multiprocessing.get_context("spawn")
                with ProcessPoolExecutor(
                    max_workers=process_count,
                    mp_context=context,
                    initializer=initialize_worker,
                ) as executor:
                    future_to_task = {
                        executor.submit(process_cell, task): task
                        for task in pending_tasks
                    }
                    completed_number = 0
                    for future in as_completed(future_to_task):
                        task = future_to_task[future]
                        try:
                            checkpoint = future.result()
                        except BaseException as exc:
                            checkpoint = (
                                emergency_failure_checkpoint(
                                    task, exc
                                )
                            )
                        checkpoints_by_cell[
                            str(task["cell_id"])
                        ] = checkpoint
                        completed_number += 1
                        record = checkpoint["record"]
                        safe_print(
                            f"Completed cell {completed_number}/"
                            f"{len(pending_tasks)}: "
                            f"{record['convergence_stratum']} "
                            f"{record['source_id']} "
                            f"{record['learner_id']}"
                        )

        results, _ = aggregate_cell_outputs(
            tasks=tasks,
            checkpoints_by_cell=checkpoints_by_cell,
            audit_directory=audit_directory,
            manifest=manifest,
            schema_inspection=schema_inspection,
            self_checks=self_checks,
            workers=arguments.workers,
            resumed_cell_count=resumed_cell_count,
            started_at=started_at,
        )
        safe_print(
            "ODIR refit complete: "
            f"status={results['status']}, "
            f"verified={results['key_metrics']['verified_cell_count']}, "
            f"untunable={results['key_metrics']['untunable_cell_count']}, "
            f"failed={results['key_metrics']['failed_cell_count']}"
        )
        return 0
    except Exception as exc:
        try:
            write_fatal_outputs(
                error=exc,
                started_at=started_at,
                audit_directory=audit_directory,
            )
        except Exception as output_exc:
            safe_print(
                "Failed to write fatal-error outputs: "
                f"{type(output_exc).__name__}: {output_exc}",
                file=sys.stderr,
            )
        safe_print(
            f"ODIR refit failed: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return 1


def main() -> int:
    started_at = utc_now()
    try:
        return run_pipeline()
    except Exception as exc:
        try:
            write_fatal_outputs(
                error=exc,
                started_at=started_at,
                audit_directory=None,
            )
        except Exception as output_exc:
            safe_print(
                "Failed to write fatal-error outputs: "
                f"{type(output_exc).__name__}: {output_exc}",
                file=sys.stderr,
            )
        safe_print(
            f"ODIR refit failed: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())