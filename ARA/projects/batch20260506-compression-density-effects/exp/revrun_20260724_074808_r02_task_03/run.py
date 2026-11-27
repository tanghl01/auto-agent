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
import contextlib
import csv
import hashlib
import importlib
import importlib.metadata
import inspect
import json
import math
import os
import re
import sys
import traceback
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


HERE = Path(__file__).resolve().parent
OUTPUT_DIR = HERE / "remediation" / "task_03"
RESULTS_PATH = HERE / "results.json"
RESEARCH_SEED_PATH = HERE / "research_seed.json"
BASE_SEED = 20260724
DEFAULT_BOOTSTRAP_REPLICATES = 2000
METRIC_PREFIXES = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
TRUE_VALUES = {"1", "true", "t", "yes", "y"}
FALSE_VALUES = {"0", "false", "f", "no", "n"}
_PRINT_ENABLED = True


PRIMARY_COLUMNS = [
    "spec_id",
    "predictor_id",
    "predictor_label",
    "predictor_source_column",
    "endpoint_id",
    "endpoint_type",
    "regime_id",
    "population",
    "covariates",
    "status",
    "status_detail",
    "analysis_lineage",
    "reader_role",
    "row_count",
    "cluster_count",
    "unique_benchmark_clusters",
    "effective_sample_size",
    "cluster_effective_sample_size",
    "event_count",
    "prevalence",
    "prevalence_ci_low",
    "prevalence_ci_high",
    "fixed_risk_direction",
    "auroc",
    "auroc_ci_low",
    "auroc_ci_high",
    "auprc",
    "auprc_ci_low",
    "auprc_ci_high",
    "oof_probability_auroc",
    "oof_probability_auroc_ci_low",
    "oof_probability_auroc_ci_high",
    "oof_probability_auprc",
    "oof_probability_auprc_ci_low",
    "oof_probability_auprc_ci_high",
    "log_loss",
    "log_loss_ci_low",
    "log_loss_ci_high",
    "brier_score",
    "brier_score_ci_low",
    "brier_score_ci_high",
    "calibration_intercept",
    "calibration_intercept_ci_low",
    "calibration_intercept_ci_high",
    "calibration_slope",
    "calibration_slope_ci_low",
    "calibration_slope_ci_high",
    "calibration_status",
    "calibration_ci_method",
    "bootstrap_replicates_requested",
    "bootstrap_replicates_valid",
    "bootstrap_unit",
    "fitting_protocol",
    "fold_count",
]


CONTINUOUS_COLUMNS = [
    "spec_id",
    "predictor_id",
    "predictor_label",
    "predictor_source_column",
    "endpoint_id",
    "endpoint_type",
    "regime_id",
    "population",
    "covariates",
    "status",
    "status_detail",
    "analysis_lineage",
    "reader_role",
    "row_count",
    "cluster_count",
    "unique_benchmark_clusters",
    "effective_sample_size",
    "cluster_effective_sample_size",
    "mean_delta",
    "mean_delta_ci_low",
    "mean_delta_ci_high",
    "predictor_coefficient",
    "predictor_coefficient_ci_low",
    "predictor_coefficient_ci_high",
    "mae",
    "mae_ci_low",
    "mae_ci_high",
    "rmse",
    "rmse_ci_low",
    "rmse_ci_high",
    "r_squared",
    "r_squared_ci_low",
    "r_squared_ci_high",
    "rank_association",
    "rank_association_ci_low",
    "rank_association_ci_high",
    "rank_tie_method",
    "bootstrap_replicates_requested",
    "bootstrap_replicates_valid",
    "bootstrap_unit",
    "fitting_protocol",
    "fold_count",
]


PAIRED_COLUMNS = [
    "comparison_id",
    "spec_id_a",
    "spec_id_b",
    "predictor_a",
    "predictor_b",
    "endpoint_id",
    "endpoint_type",
    "regime_id",
    "metric",
    "status",
    "status_detail",
    "analysis_lineage",
    "common_row_count",
    "common_cluster_count",
    "estimate_a",
    "estimate_b",
    "difference_b_minus_a",
    "ci_low",
    "ci_high",
    "paired_p_value",
    "holm_family",
    "holm_adjusted_p_value",
    "bootstrap_replicates_requested",
    "bootstrap_replicates_valid",
    "bootstrap_unit",
]


CONTROL_COLUMNS = [
    "analysis_lineage",
    "dataset",
    "condition",
    "status",
    "status_detail",
    "common_pair_count",
    "common_cluster_count",
    "effective_sample_size",
    "em_mean",
    "em_ci_low",
    "em_ci_high",
    "f1_mean",
    "f1_ci_low",
    "f1_ci_high",
    "em_difference_vs_no_compression",
    "em_difference_ci_low",
    "em_difference_ci_high",
    "f1_difference_vs_no_compression",
    "f1_difference_ci_low",
    "f1_difference_ci_high",
    "em_difference_vs_compressor",
    "em_difference_vs_compressor_ci_low",
    "em_difference_vs_compressor_ci_high",
    "f1_difference_vs_compressor",
    "f1_difference_vs_compressor_ci_low",
    "f1_difference_vs_compressor_ci_high",
    "paired_f1_p_value",
    "paired_f1_p_holm",
    "holm_family",
    "bootstrap_replicates_requested",
    "bootstrap_replicates_valid",
    "bootstrap_unit",
]


SECONDARY_COLUMNS = [
    "reader_role",
    "predictor_id",
    "endpoint_id",
    "regime_id",
    "status",
    "status_detail",
    "row_count",
    "cluster_count",
    "prevalence",
    "auroc",
    "auroc_ci_low",
    "auroc_ci_high",
    "auprc",
    "auprc_ci_low",
    "auprc_ci_high",
    "log_loss",
    "log_loss_ci_low",
    "log_loss_ci_high",
    "brier_score",
    "brier_score_ci_low",
    "brier_score_ci_high",
]


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
        with contextlib.suppress(Exception):
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
    except OSError as exc:
        if getattr(exc, "errno", None) != 32:
            raise
        _PRINT_ENABLED = False
        with contextlib.suppress(Exception):
            sys.stdout = open(os.devnull, "w", encoding="utf-8")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_identifier(value: Any) -> str:
    return unicodedata.normalize("NFC", str(value)).strip()


def as_bool(value: Any, default: bool | None = None) -> bool | None:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    text = str(value).strip().lower()
    if text in TRUE_VALUES:
        return True
    if text in FALSE_VALUES:
        return False
    return default


def as_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def as_int(value: Any) -> int | None:
    number = as_float(value)
    if number is None:
        return None
    rounded = int(round(number))
    return rounded if abs(number - rounded) <= 1e-8 else None


def finite_or_blank(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, float) and not math.isfinite(value):
        return ""
    try:
        import numpy as np

        if isinstance(value, np.generic):
            value = value.item()
            if isinstance(value, float) and not math.isfinite(value):
                return ""
    except Exception:
        pass
    return value


def clean_json(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): clean_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [clean_json(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    value = finite_or_blank(value)
    return None if value == "" else value


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def stable_seed(label: str) -> int:
    material = f"{BASE_SEED}\0{label}".encode("utf-8")
    return int.from_bytes(hashlib.sha256(material).digest()[:8], "big")


def atomic_write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(clean_json(value), handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def write_csv(path: Path, rows: Sequence[Mapping[str, Any]], columns: Sequence[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(columns), extrasaction="ignore")
        writer.writeheader()
        for source in rows:
            writer.writerow({column: finite_or_blank(source.get(column)) for column in columns})
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def read_csv_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"CSV has no header: {path}")
        schema = [str(column) for column in reader.fieldnames]
        return schema, [dict(row) for row in reader]


def read_jsonl_rows(path: Path) -> tuple[list[str], list[dict[str, Any]]]:
    rows: list[dict[str, Any]] = []
    schema: list[str] = []
    seen: set[str] = set()
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            value = json.loads(line)
            if not isinstance(value, dict):
                raise ValueError(f"JSONL row {line_number} is not an object: {path}")
            rows.append(value)
            for key in value:
                if key not in seen:
                    seen.add(key)
                    schema.append(key)
    return schema, rows


def read_table(path: Path) -> tuple[list[str], list[dict[str, Any]]]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return read_csv_rows(path)
    if suffix in {".jsonl", ".ndjson"}:
        return read_jsonl_rows(path)
    raise ValueError(f"Unsupported tabular artifact format: {path}")


def inspect_schema(path: Path) -> list[str]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            return next(reader, [])
    if suffix in {".jsonl", ".ndjson"}:
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    value = json.loads(line)
                    return list(value) if isinstance(value, dict) else []
        return []
    return []


def first_column(schema: Iterable[str], candidates: Sequence[str]) -> str | None:
    available = set(schema)
    return next((column for column in candidates if column in available), None)


def family_columns(schema: Iterable[str]) -> dict[str, list[str]]:
    columns = list(schema)
    return {
        prefix: sorted(column for column in columns if column.startswith(prefix))
        for prefix in METRIC_PREFIXES
    }


def derive_project_root(script_path: Path) -> Path:
    for candidate in (script_path.parent, *script_path.parents):
        marker = candidate / "exp" / "task_01" / "benchmark_cache" / "benchmark.jsonl"
        if marker.is_file():
            return candidate
    raise FileNotFoundError(
        "No ancestor of Path(__file__).resolve() contains "
        "exp/task_01/benchmark_cache/benchmark.jsonl"
    )


def matching_sibling(task_number: int) -> Path | None:
    name = HERE.name
    if "_task_" not in name:
        return None
    prefix = name.rsplit("_task_", 1)[0]
    return HERE.parent / f"{prefix}_task_{task_number:02d}"


def resolve_task01(project_root: Path, override: str | None) -> Path:
    candidates: list[Path] = []
    if override:
        candidates.append(Path(override).expanduser().resolve())
    sibling = matching_sibling(1)
    if sibling is not None:
        candidates.append(sibling)
    candidates.append(project_root / "exp" / "task_01")
    for candidate in candidates:
        required = candidate / "remediation" / "task_01" / "model_specifications_54.csv"
        if required.is_file():
            return candidate.resolve()
    raise FileNotFoundError(
        "Could not resolve task_01 with model_specifications_54.csv; "
        f"inspected {[str(path) for path in candidates]}"
    )


def corrected_schema_qualifies(schema: Sequence[str]) -> bool:
    required_groups = [
        ("dataset",),
        ("benchmark_id", "example_id", "normalized_identifier"),
        ("em", "condition_em"),
        ("f1", "condition_f1"),
        ("condition", "control", "condition_role"),
    ]
    return all(first_column(schema, group) is not None for group in required_groups)


def discover_task02(
    project_root: Path,
    override: str | None,
) -> tuple[Path | None, Path | None, list[dict[str, Any]]]:
    directory_candidates: list[Path] = []
    if override:
        directory_candidates.append(Path(override).expanduser().resolve())
    sibling = matching_sibling(2)
    if sibling is not None:
        directory_candidates.append(sibling)
    directory_candidates.extend([HERE / "inputs" / "task_02", HERE / "remediation" / "task_02"])
    for candidate in sorted((project_root / "exp").glob("*task_02")):
        directory_candidates.append(candidate)
    directory_candidates.append(project_root / "exp" / "task_02")
    unique_directories: list[Path] = []
    for candidate in directory_candidates:
        resolved = candidate.resolve()
        if resolved not in unique_directories:
            unique_directories.append(resolved)
    inspections: list[dict[str, Any]] = []
    names = (
        Path("remediation/task_02/corrected_reader_rows.csv"),
        Path("corrected_reader_rows.csv"),
        Path("remediation/task_02/corrected_reader_rows.jsonl"),
        Path("corrected_reader_rows.jsonl"),
    )
    for directory in unique_directories:
        for relative in names:
            path = directory / relative
            if not path.is_file():
                continue
            schema = inspect_schema(path)
            qualified = corrected_schema_qualifies(schema)
            inspections.append(
                {
                    "path": str(path),
                    "schema": schema,
                    "qualified": qualified,
                }
            )
            if qualified:
                return directory, path, inspections
    resolved_directory = next((path for path in unique_directories if path.is_dir()), None)
    return resolved_directory, None, inspections


def runtime_environment() -> dict[str, Any]:
    packages: dict[str, Any] = {}
    for distribution, import_name in [
        ("numpy", "numpy"),
        ("pandas", "pandas"),
        ("scikit-learn", "sklearn"),
        ("matplotlib", "matplotlib"),
    ]:
        try:
            version = importlib.metadata.version(distribution)
        except importlib.metadata.PackageNotFoundError:
            version = None
        packages[distribution] = {
            "version": version,
            "importable": importlib.util.find_spec(import_name) is not None,
        }
    signatures: dict[str, str] = {}
    try:
        import numpy as np

        signatures["numpy.linalg.lstsq"] = str(inspect.signature(np.linalg.lstsq))
        signatures["numpy.quantile"] = str(inspect.signature(np.quantile))
    except Exception as exc:
        signatures["numpy"] = f"unavailable: {type(exc).__name__}: {exc}"
    return {
        "python": sys.version,
        "python_executable": sys.executable,
        "packages": packages,
        "api_signatures": signatures,
    }


def load_task01(task01_dir: Path) -> dict[str, Any]:
    base = task01_dir / "remediation" / "task_01"
    paths = {
        "specifications": base / "model_specifications_54.csv",
        "manifest": base / "identifier_split_manifest.csv",
        "cohort": base / "locked_cohort.csv",
        "crosswalk": base / "artifact_version_crosswalk.csv",
        "data_model": base / "authoritative_data_model_spec.json",
        "prompt_audit": base / "legacy_prompt_audit.csv",
    }
    missing = [str(path) for path in paths.values() if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"Missing locked task_01 artifacts: {missing}")
    spec_schema, specs = read_csv_rows(paths["specifications"])
    manifest_schema, manifest = read_csv_rows(paths["manifest"])
    cohort_schema, cohort = read_csv_rows(paths["cohort"])
    crosswalk_schema, crosswalk = read_csv_rows(paths["crosswalk"])
    prompt_schema, prompt_audit = read_csv_rows(paths["prompt_audit"])
    with paths["data_model"].open("r", encoding="utf-8") as handle:
        data_model = json.load(handle)
    if len(specs) != 54 or len({row.get("spec_id") for row in specs}) != 54:
        raise ValueError(
            f"Expected exactly 54 unique specifications; found rows={len(specs)}, "
            f"unique={len({row.get('spec_id') for row in specs})}"
        )
    manifest_required = {"dataset", "benchmark_id", "cluster_id", "analysis_fold"}
    if not manifest_required.issubset(manifest_schema):
        raise ValueError(
            f"Identifier manifest lacks {sorted(manifest_required - set(manifest_schema))}; "
            f"schema={manifest_schema}"
        )
    checksum_validation: list[dict[str, Any]] = []
    recorded = data_model.get("locked_csv_sha256", {})
    for name, expected in recorded.items():
        path = base / name
        if path.is_file():
            actual = sha256_file(path)
            checksum_validation.append(
                {
                    "path": str(path),
                    "expected": expected,
                    "actual": actual,
                    "matches": actual == expected,
                }
            )
    return {
        "base": base,
        "paths": paths,
        "spec_schema": spec_schema,
        "specs": specs,
        "manifest_schema": manifest_schema,
        "manifest": manifest,
        "cohort_schema": cohort_schema,
        "cohort": cohort,
        "crosswalk_schema": crosswalk_schema,
        "crosswalk": crosswalk,
        "prompt_schema": prompt_schema,
        "prompt_audit": prompt_audit,
        "data_model": data_model,
        "checksum_validation": checksum_validation,
    }


def find_optional_artifact(task02_dir: Path | None, names: Sequence[str]) -> Path | None:
    if task02_dir is None:
        return None
    bases = [task02_dir / "remediation" / "task_02", task02_dir]
    for base in bases:
        for name in names:
            candidate = base / name
            if candidate.is_file():
                return candidate
    return None


def build_join_index(
    rows: Sequence[Mapping[str, Any]],
    schema: Sequence[str],
    preferred_keys: Sequence[Sequence[str]],
) -> tuple[tuple[str, ...] | None, dict[tuple[str, ...], dict[str, Any]], int]:
    selected: tuple[str, ...] | None = None
    for keys in preferred_keys:
        if all(key in schema for key in keys):
            selected = tuple(keys)
            break
    if selected is None:
        return None, {}, 0
    index: dict[tuple[str, ...], dict[str, Any]] = {}
    conflicts = 0
    for row in rows:
        key = tuple(str(row.get(column, "")) for column in selected)
        if not all(key):
            continue
        if key in index:
            if index[key] != dict(row):
                conflicts += 1
            continue
        index[key] = dict(row)
    return selected, index, conflicts


def lookup_join(
    row: Mapping[str, Any],
    keys: tuple[str, ...] | None,
    index: Mapping[tuple[str, ...], Mapping[str, Any]],
) -> Mapping[str, Any] | None:
    if keys is None:
        return None
    key = tuple(str(row.get(column, "")) for column in keys)
    if not all(key):
        return None
    return index.get(key)


def manifest_lookup(task01: Mapping[str, Any]) -> dict[tuple[str, str], dict[str, str]]:
    lookup: dict[tuple[str, str], dict[str, str]] = {}
    for row in task01["manifest"]:
        dataset = normalize_identifier(row.get("dataset", ""))
        benchmark = normalize_identifier(
            row.get("benchmark_id") or row.get("normalized_identifier") or ""
        )
        key = (dataset, benchmark)
        if not all(key):
            continue
        if key in lookup and lookup[key] != row:
            raise ValueError(f"Conflicting identifier-manifest rows for {key}")
        lookup[key] = row
    return lookup


def infer_compressor_method(row: Mapping[str, Any]) -> str:
    for column in ("compressor_method", "method", "compressor", "source_condition"):
        value = normalize_identifier(row.get(column, ""))
        if value:
            return value
    condition = normalize_identifier(row.get("condition", ""))
    return condition


def normalize_condition_category(row: Mapping[str, Any]) -> str:
    role = normalize_identifier(row.get("condition_role", "")).lower()
    if role == "compressor":
        return "compressor"
    condition = normalize_identifier(
        row.get("condition") or row.get("control") or row.get("condition_name") or ""
    ).lower()
    if "no_compression" in condition or condition in {"uncompressed", "no compression"}:
        return "no_compression"
    if "random" in condition:
        return "random"
    if "bm25" in condition:
        return "bm25"
    if "head" in condition:
        return "head"
    if role in {"reference", "uncompressed_reference"}:
        return "no_compression"
    if role in {"matched_control", "control"}:
        return condition or "other_control"
    return "compressor" if role == "" else condition


def load_corrected_inputs(
    task02_dir: Path,
    corrected_path: Path,
    task01: Mapping[str, Any],
) -> dict[str, Any]:
    corrected_schema, corrected_rows = read_table(corrected_path)
    if not corrected_schema_qualifies(corrected_schema):
        raise ValueError(
            f"Corrected reader artifact failed schema inspection: {corrected_path}; "
            f"schema={corrected_schema}"
        )
    token_path = find_optional_artifact(
        task02_dir,
        ("token_accounting.csv", "token_accounting.jsonl"),
    )
    audit_path = find_optional_artifact(
        task02_dir,
        ("prompt_survival_audit.csv", "prompt_survival_audit.jsonl"),
    )
    pairing_path = find_optional_artifact(
        task02_dir,
        ("control_pairing_manifest.csv", "control_pairing_manifest.jsonl"),
    )
    native_path = find_optional_artifact(
        task02_dir,
        ("native_saliency_coverage.csv", "native_saliency_coverage.jsonl"),
    )
    inference_path = find_optional_artifact(
        task02_dir,
        ("inference_manifest.json", "analysis_manifest.json"),
    )
    token_schema: list[str] = []
    token_rows: list[dict[str, Any]] = []
    if token_path is not None:
        token_schema, token_rows = read_table(token_path)
    audit_schema: list[str] = []
    audit_rows: list[dict[str, Any]] = []
    if audit_path is not None:
        audit_schema, audit_rows = read_table(audit_path)
    pairing_schema: list[str] = []
    pairing_rows: list[dict[str, Any]] = []
    if pairing_path is not None:
        pairing_schema, pairing_rows = read_table(pairing_path)
    native_schema: list[str] = []
    native_rows: list[dict[str, Any]] = []
    if native_path is not None:
        native_schema, native_rows = read_table(native_path)
    inference_manifest: dict[str, Any] = {}
    if inference_path is not None:
        with inference_path.open("r", encoding="utf-8") as handle:
            value = json.load(handle)
        if isinstance(value, dict):
            inference_manifest = value
    preferred_join_keys = [
        ("condition_id",),
        ("prompt_sha256",),
        ("canonical_key", "pair_id", "condition", "reader_role"),
        (
            "dataset",
            "benchmark_id",
            "pair_id",
            "condition",
            "reader_role",
        ),
    ]
    token_keys, token_index, token_conflicts = build_join_index(
        token_rows, token_schema, preferred_join_keys
    )
    audit_keys, audit_index, audit_conflicts = build_join_index(
        audit_rows, audit_schema, preferred_join_keys
    )
    manifest = manifest_lookup(task01)
    corrected_dataset_col = first_column(corrected_schema, ("dataset",))
    corrected_benchmark_col = first_column(
        corrected_schema, ("benchmark_id", "example_id", "normalized_identifier")
    )
    em_col = first_column(corrected_schema, ("em", "condition_em"))
    f1_col = first_column(corrected_schema, ("f1", "condition_f1"))
    reference_em_col = first_column(
        corrected_schema, ("reference_em", "base_em", "matched_no_compression_em")
    )
    reference_f1_col = first_column(
        corrected_schema, ("reference_f1", "base_f1", "matched_no_compression_f1")
    )
    delta_em_col = first_column(corrected_schema, ("delta_em", "em_delta"))
    delta_f1_col = first_column(corrected_schema, ("delta_f1", "f1_delta"))
    nominal_col = first_column(
        corrected_schema, ("nominal_retention", "nominal_ratio", "budget")
    )
    final_direct_col = first_column(
        corrected_schema,
        (
            "final_visible_retention",
            "exact_final_visible_retention",
            "visible_retention",
        ),
    )
    final_token_col = first_column(
        token_schema,
        (
            "final_visible_retention",
            "exact_final_visible_retention",
            "visible_retention",
        ),
    )
    native_candidates = sorted(
        column
        for column in corrected_schema
        if column.startswith("native_")
        and ("retention" in column or "saliency" in column)
    )
    native_direct_col = (
        "native_saliency_retention"
        if "native_saliency_retention" in corrected_schema
        else (native_candidates[0] if native_candidates else None)
    )
    valid_col = first_column(corrected_schema, ("valid_output", "analysis_valid"))
    reader_role_col = first_column(corrected_schema, ("reader_role", "reader_type"))
    reader_name_col = first_column(corrected_schema, ("reader_name", "model_name"))
    condition_col = first_column(corrected_schema, ("condition", "control"))
    condition_role_col = first_column(corrected_schema, ("condition_role",))
    pair_col = first_column(corrected_schema, ("pair_id", "matched_pair_id"))
    cluster_col = first_column(corrected_schema, ("cluster_id",))
    fold_col = first_column(corrected_schema, ("analysis_fold", "fold"))
    modality_col = first_column(corrected_schema, ("compression_modality", "modality"))
    warnings: list[str] = []
    audit_joined = 0
    audit_failed = 0
    token_joined = 0
    unmatched_manifest = 0
    fold_disagreements = 0
    duplicate_rows = 0
    normalized_rows: list[dict[str, Any]] = []
    seen_rows: set[tuple[Any, ...]] = set()
    primary_model_name = (
        task01["data_model"].get("readers", {}).get("primary", {}).get("model_name", "")
    )
    for source_index, source in enumerate(corrected_rows):
        dataset = normalize_identifier(source.get(corrected_dataset_col or "", ""))
        benchmark_id = normalize_identifier(source.get(corrected_benchmark_col or "", ""))
        locked = manifest.get((dataset, benchmark_id))
        if locked is None:
            unmatched_manifest += 1
            continue
        if as_bool(locked.get("cohort_included"), True) is False:
            continue
        token = lookup_join(source, token_keys, token_index)
        audit = lookup_join(source, audit_keys, audit_index)
        if token is not None:
            token_joined += 1
        if audit is not None:
            audit_joined += 1
            audit_pass = as_bool(audit.get("all_fixed_fields_survive"), None)
            if audit_pass is False:
                audit_failed += 1
                continue
        em = as_float(source.get(em_col or ""))
        f1 = as_float(source.get(f1_col or ""))
        if em is None or f1 is None:
            continue
        if valid_col is not None and as_bool(source.get(valid_col), True) is False:
            continue
        reference_em = as_float(source.get(reference_em_col or ""))
        reference_f1 = as_float(source.get(reference_f1_col or ""))
        delta_em = as_float(source.get(delta_em_col or ""))
        delta_f1 = as_float(source.get(delta_f1_col or ""))
        if reference_em is None and delta_em is not None:
            reference_em = em - delta_em
        if reference_f1 is None and delta_f1 is not None:
            reference_f1 = f1 - delta_f1
        if delta_em is None and reference_em is not None:
            delta_em = em - reference_em
        if delta_f1 is None and reference_f1 is not None:
            delta_f1 = f1 - reference_f1
        nominal = as_float(source.get(nominal_col or ""))
        final_visible = as_float(source.get(final_direct_col or ""))
        if final_visible is None and token is not None and final_token_col is not None:
            final_visible = as_float(token.get(final_token_col))
        native = as_float(source.get(native_direct_col or ""))
        role = normalize_identifier(source.get(reader_role_col or "", "")).lower()
        reader_name = normalize_identifier(source.get(reader_name_col or "", ""))
        if not role:
            role = "primary" if not reader_name or reader_name == primary_model_name else "secondary"
        condition = normalize_identifier(source.get(condition_col or "", ""))
        condition_role = normalize_identifier(source.get(condition_role_col or "", "")).lower()
        compressor = infer_compressor_method(source)
        modality = normalize_identifier(source.get(modality_col or "", "")).lower()
        locked_fold = as_int(locked.get("analysis_fold"))
        source_fold = as_int(source.get(fold_col or ""))
        if source_fold is not None and locked_fold is not None and source_fold != locked_fold:
            fold_disagreements += 1
        fold = locked_fold if locked_fold is not None else source_fold
        cluster = normalize_identifier(locked.get("cluster_id", ""))
        if not cluster:
            cluster = normalize_identifier(source.get(cluster_col or "", ""))
        if not cluster:
            cluster = f"{dataset}::{benchmark_id}"
        pair_id = normalize_identifier(source.get(pair_col or "", ""))
        if not pair_id:
            pair_id = "\0".join(
                [
                    dataset,
                    benchmark_id,
                    role,
                    compressor,
                    str(nominal),
                ]
            )
        condition_id = normalize_identifier(source.get("condition_id", ""))
        dedupe_key = (
            condition_id
            if condition_id
            else (
                dataset,
                benchmark_id,
                role,
                pair_id,
                condition_role,
                condition,
                compressor,
                nominal,
            )
        )
        if not isinstance(dedupe_key, tuple):
            dedupe_key = ("condition_id", dedupe_key)
        if dedupe_key in seen_rows:
            duplicate_rows += 1
            continue
        seen_rows.add(dedupe_key)
        merged = dict(source)
        if token is not None:
            for key, value in token.items():
                merged[f"token__{key}"] = value
        normalized = {
            "_source_index": source_index,
            "_row_id": condition_id or hashlib.sha256(
                repr(dedupe_key).encode("utf-8")
            ).hexdigest(),
            "dataset": dataset,
            "benchmark_id": benchmark_id,
            "cluster_id": cluster,
            "analysis_fold": fold,
            "reader_role": role,
            "reader_name": reader_name,
            "pair_id": pair_id,
            "condition": condition,
            "condition_role": condition_role,
            "condition_category": "",
            "compressor_method": compressor,
            "compression_modality": modality,
            "em": em,
            "f1": f1,
            "reference_em": reference_em,
            "reference_f1": reference_f1,
            "delta_em": delta_em,
            "delta_f1": delta_f1,
            "nominal_retention": nominal,
            "final_visible_retention": final_visible,
            "native_saliency_retention": native,
            "_prompt_audit_joined": audit is not None,
            "_merged_source": merged,
        }
        normalized["condition_category"] = normalize_condition_category(normalized)
        normalized_rows.append(normalized)
    if unmatched_manifest:
        warnings.append(
            f"Excluded {unmatched_manifest} corrected rows not found in the locked identifier manifest."
        )
    if fold_disagreements:
        warnings.append(
            f"Replaced {fold_disagreements} task_02 fold values with authoritative task_01 folds."
        )
    if audit_failed:
        warnings.append(
            f"Excluded {audit_failed} corrected rows that failed complete fixed-field survival."
        )
    if duplicate_rows:
        warnings.append(f"Deduplicated {duplicate_rows} repeated corrected condition rows.")
    if token_path is None:
        warnings.append(
            "token_accounting is absent; final-visible specifications are estimable only "
            "when that predictor is embedded in corrected_reader_rows."
        )
    if audit_path is None:
        warnings.append(
            "prompt_survival_audit is absent; prompt correction is identified by the "
            "corrected-reader artifact but cannot be independently re-audited here."
        )
    return {
        "corrected_path": corrected_path,
        "corrected_schema": corrected_schema,
        "corrected_rows_raw": len(corrected_rows),
        "rows": normalized_rows,
        "token_path": token_path,
        "token_schema": token_schema,
        "token_metric_families": family_columns(token_schema),
        "audit_path": audit_path,
        "audit_schema": audit_schema,
        "pairing_path": pairing_path,
        "pairing_schema": pairing_schema,
        "pairing_rows": pairing_rows,
        "native_path": native_path,
        "native_schema": native_schema,
        "native_rows": native_rows,
        "inference_path": inference_path,
        "inference_manifest": inference_manifest,
        "join_diagnostics": {
            "token_join_keys": token_keys,
            "token_joined_rows": token_joined,
            "token_conflicts": token_conflicts,
            "audit_join_keys": audit_keys,
            "audit_joined_rows": audit_joined,
            "audit_failed_rows": audit_failed,
            "audit_conflicts": audit_conflicts,
            "unmatched_manifest_rows": unmatched_manifest,
            "fold_disagreements": fold_disagreements,
            "duplicate_rows": duplicate_rows,
        },
        "warnings": warnings,
    }


def is_compressor_row(row: Mapping[str, Any], data_model: Mapping[str, Any]) -> bool:
    role = normalize_identifier(row.get("condition_role", "")).lower()
    if role:
        return role == "compressor"
    category = normalize_identifier(row.get("condition_category", "")).lower()
    if category != "compressor":
        return False
    condition = normalize_identifier(row.get("condition", "")).lower()
    controls = {"no_compression", "random_sentence_retention", "bm25_selection"}
    if condition in controls:
        return False
    declared = set(
        data_model.get("conditions", {}).get("textual_compressors", [])
        + data_model.get("conditions", {}).get("latent_compressors", [])
    )
    method = normalize_identifier(row.get("compressor_method", ""))
    return not declared or method in declared


def endpoint_value(row: Mapping[str, Any], endpoint_id: str) -> float | None:
    if endpoint_id == "em_delta":
        return as_float(row.get("delta_em"))
    if endpoint_id == "f1_delta":
        return as_float(row.get("delta_f1"))
    em = as_float(row.get("em"))
    f1 = as_float(row.get("f1"))
    reference_em = as_float(row.get("reference_em"))
    reference_f1 = as_float(row.get("reference_f1"))
    if endpoint_id.startswith("em_drop"):
        if em is None or reference_em is None:
            return None
        threshold_match = re.search(r"(\d+(?:_\d+)?)$", endpoint_id)
        threshold = (
            float(threshold_match.group(1).replace("_", "."))
            if threshold_match
            else 1.0
        )
        return float(reference_em - em >= threshold - 1e-12)
    if endpoint_id.startswith("f1_drop"):
        if f1 is None or reference_f1 is None:
            return None
        match = re.search(r"(?:ge_|gte_|drop_)(\d+)_(\d+)$", endpoint_id)
        if match:
            threshold = float(f"{match.group(1)}.{match.group(2)}")
        else:
            numbers = re.findall(r"\d+(?:\.\d+)?", endpoint_id)
            threshold = float(numbers[-1]) if numbers else 0.0
        return float(reference_f1 - f1 >= threshold - 1e-12)
    return None


def select_rows_for_spec(
    rows: Sequence[Mapping[str, Any]],
    spec: Mapping[str, Any],
    data_model: Mapping[str, Any],
    reader_role: str = "primary",
    required_predictors: Sequence[str] | None = None,
) -> tuple[list[dict[str, Any]], str | None]:
    source_column = str(spec.get("predictor_source_column", ""))
    predictors = list(required_predictors or [source_column])
    selected: list[dict[str, Any]] = []
    for source in rows:
        if normalize_identifier(source.get("reader_role", "")).lower() != reader_role:
            continue
        if not is_compressor_row(source, data_model):
            continue
        modality = normalize_identifier(source.get("compression_modality", "")).lower()
        if modality and modality not in {"textual", "text", "extractive", "abstractive"}:
            continue
        if "uncompressed_reader_correct" in str(spec.get("regime_id", "")):
            reference_em = as_float(source.get("reference_em"))
            if reference_em is None or reference_em < 1.0 - 1e-12:
                continue
        if any(as_float(source.get(column)) is None for column in predictors):
            continue
        outcome = endpoint_value(source, str(spec.get("endpoint_id", "")))
        if outcome is None:
            continue
        fold = as_int(source.get("analysis_fold"))
        if fold is None:
            continue
        row = dict(source)
        row["_outcome"] = outcome
        selected.append(row)
    if not selected:
        unavailable = [
            column
            for column in predictors
            if not any(as_float(row.get(column)) is not None for row in rows)
        ]
        if unavailable:
            return [], f"predictor_unavailable:{','.join(unavailable)}"
        return [], "no_complete_rows_after_population_and_endpoint_filters"
    return selected, None


def require_numpy() -> Any:
    try:
        import numpy as np
    except Exception as exc:
        raise RuntimeError(
            "Numerical estimation requires NumPy; reconciliation-only outputs can "
            f"still be generated. Import failed: {type(exc).__name__}: {exc}"
        ) from exc
    return np


def sigmoid(values: Any) -> Any:
    np = require_numpy()
    array = np.asarray(values, dtype=float)
    result = np.empty_like(array)
    positive = array >= 0
    result[positive] = 1.0 / (1.0 + np.exp(-array[positive]))
    exp_values = np.exp(array[~positive])
    result[~positive] = exp_values / (1.0 + exp_values)
    return result


def safe_logit(values: Any, epsilon: float = 1e-6) -> Any:
    np = require_numpy()
    probabilities = np.clip(np.asarray(values, dtype=float), epsilon, 1.0 - epsilon)
    return np.log(probabilities / (1.0 - probabilities))


def midranks(values: Any) -> Any:
    np = require_numpy()
    x = np.asarray(values, dtype=float)
    n = len(x)
    order = np.argsort(x, kind="mergesort")
    sorted_x = x[order]
    ranks = np.empty(n, dtype=float)
    starts = np.r_[0, np.flatnonzero(sorted_x[1:] != sorted_x[:-1]) + 1]
    ends = np.r_[starts[1:], n]
    for start, end in zip(starts, ends):
        ranks[order[start:end]] = (start + end - 1) / 2.0 + 1.0
    return ranks


def weighted_rank_metrics(y: Any, score: Any, weights: Any | None = None) -> tuple[float, float]:
    np = require_numpy()
    y_array = np.asarray(y, dtype=float)
    score_array = np.asarray(score, dtype=float)
    weight_array = (
        np.ones(len(y_array), dtype=float)
        if weights is None
        else np.asarray(weights, dtype=float)
    )
    mask = (
        np.isfinite(y_array)
        & np.isfinite(score_array)
        & np.isfinite(weight_array)
        & (weight_array > 0)
    )
    y_array = y_array[mask]
    score_array = score_array[mask]
    weight_array = weight_array[mask]
    if len(y_array) == 0:
        return math.nan, math.nan
    order = np.argsort(-score_array, kind="mergesort")
    sorted_score = score_array[order]
    positive = weight_array[order] * y_array[order]
    negative = weight_array[order] * (1.0 - y_array[order])
    starts = np.r_[0, np.flatnonzero(sorted_score[1:] != sorted_score[:-1]) + 1]
    positive_group = np.add.reduceat(positive, starts)
    negative_group = np.add.reduceat(negative, starts)
    total_positive = float(positive_group.sum())
    total_negative = float(negative_group.sum())
    if total_positive <= 0:
        average_precision = math.nan
    else:
        cumulative_positive = np.cumsum(positive_group)
        cumulative_total = np.cumsum(positive_group + negative_group)
        precision = np.divide(
            cumulative_positive,
            cumulative_total,
            out=np.zeros_like(cumulative_positive),
            where=cumulative_total > 0,
        )
        average_precision = float(np.sum((positive_group / total_positive) * precision))
    if total_positive <= 0 or total_negative <= 0:
        auroc = math.nan
    else:
        negative_lower = total_negative - np.cumsum(negative_group)
        concordance = np.sum(
            positive_group * (negative_lower + 0.5 * negative_group)
        )
        auroc = float(concordance / (total_positive * total_negative))
    return auroc, average_precision


def weighted_correlation(x: Any, y: Any, weights: Any | None = None) -> float:
    np = require_numpy()
    x_array = np.asarray(x, dtype=float)
    y_array = np.asarray(y, dtype=float)
    weight_array = (
        np.ones(len(x_array), dtype=float)
        if weights is None
        else np.asarray(weights, dtype=float)
    )
    total = float(weight_array.sum())
    if total <= 0:
        return math.nan
    mean_x = float(np.sum(weight_array * x_array) / total)
    mean_y = float(np.sum(weight_array * y_array) / total)
    centered_x = x_array - mean_x
    centered_y = y_array - mean_y
    variance_x = float(np.sum(weight_array * centered_x**2) / total)
    variance_y = float(np.sum(weight_array * centered_y**2) / total)
    if variance_x <= 0 or variance_y <= 0:
        return math.nan
    covariance = float(np.sum(weight_array * centered_x * centered_y) / total)
    return covariance / math.sqrt(variance_x * variance_y)


def fit_logistic(design: Any, y: Any, ridge: float = 1e-6) -> tuple[Any, str]:
    np = require_numpy()
    x = np.asarray(design, dtype=float)
    outcome = np.asarray(y, dtype=float)
    p = x.shape[1]
    prevalence = float(outcome.mean()) if len(outcome) else 0.5
    beta = np.zeros(p, dtype=float)
    beta[0] = math.log(
        max(prevalence, 1e-6) / max(1.0 - prevalence, 1e-6)
    )
    if len(np.unique(outcome)) < 2:
        return beta, "constant_training_outcome"
    penalty = np.eye(p, dtype=float) * ridge
    penalty[0, 0] = 0.0
    status = "estimated"
    for _ in range(100):
        eta = np.clip(x @ beta, -35.0, 35.0)
        probability = sigmoid(eta)
        variance = np.clip(probability * (1.0 - probability), 1e-8, None)
        hessian = x.T @ (variance[:, None] * x) + penalty
        score = x.T @ (outcome - probability) - penalty @ beta
        try:
            step = np.linalg.solve(hessian, score)
        except np.linalg.LinAlgError:
            step = np.linalg.lstsq(hessian, score, rcond=None)[0]
            status = "estimated_pseudoinverse"
        if not np.all(np.isfinite(step)):
            return beta, "nonfinite_irls_step"
        beta_new = beta + step
        if float(np.max(np.abs(step))) < 1e-8:
            beta = beta_new
            break
        beta = beta_new
    else:
        status = "maximum_iterations"
    return beta, status


def build_design(
    train_x: Any,
    test_x: Any,
    train_rows: Sequence[Mapping[str, Any]],
    test_rows: Sequence[Mapping[str, Any]],
    adjusted: bool,
) -> tuple[Any, Any, float, float, dict[str, list[str]]]:
    np = require_numpy()
    train_array = np.asarray(train_x, dtype=float)
    test_array = np.asarray(test_x, dtype=float)
    mean = float(train_array.mean())
    scale = float(train_array.std(ddof=0))
    if not math.isfinite(scale) or scale <= 1e-12:
        scale = 1.0
    train_columns = [np.ones(len(train_array)), (train_array - mean) / scale]
    test_columns = [np.ones(len(test_array)), (test_array - mean) / scale]
    levels_used: dict[str, list[str]] = {}
    if adjusted:
        for field in ("dataset", "compressor_method"):
            levels = sorted(
                {
                    normalize_identifier(row.get(field, ""))
                    for row in train_rows
                    if normalize_identifier(row.get(field, ""))
                }
            )
            levels_used[field] = levels
            for level in levels[1:]:
                train_columns.append(
                    np.asarray(
                        [
                            float(normalize_identifier(row.get(field, "")) == level)
                            for row in train_rows
                        ],
                        dtype=float,
                    )
                )
                test_columns.append(
                    np.asarray(
                        [
                            float(normalize_identifier(row.get(field, "")) == level)
                            for row in test_rows
                        ],
                        dtype=float,
                    )
                )
    train_design = np.column_stack(train_columns)
    test_design = np.column_stack(test_columns)
    return train_design, test_design, mean, scale, levels_used


def fit_oof(
    rows: Sequence[Mapping[str, Any]],
    predictor_column: str,
    binary: bool,
    adjusted: bool,
    risk_sign: float,
) -> dict[str, Any]:
    np = require_numpy()
    x_raw = np.asarray([float(row[predictor_column]) for row in rows], dtype=float)
    y = np.asarray([float(row["_outcome"]) for row in rows], dtype=float)
    folds = np.asarray([int(row["analysis_fold"]) for row in rows], dtype=int)
    model_x = x_raw * risk_sign if binary else x_raw
    predictions = np.full(len(rows), np.nan, dtype=float)
    fold_status: dict[str, str] = {}
    unique_folds = sorted(set(int(value) for value in folds))
    for fold in unique_folds:
        test_indices = np.flatnonzero(folds == fold)
        train_indices = np.flatnonzero(folds != fold)
        if len(test_indices) == 0 or len(train_indices) == 0:
            continue
        train_rows = [rows[index] for index in train_indices]
        test_rows = [rows[index] for index in test_indices]
        train_design, test_design, _, _, _ = build_design(
            model_x[train_indices],
            model_x[test_indices],
            train_rows,
            test_rows,
            adjusted,
        )
        if binary:
            beta, status = fit_logistic(train_design, y[train_indices])
            if len(np.unique(y[train_indices])) < 2:
                prevalence = float(np.clip(y[train_indices].mean(), 1e-6, 1 - 1e-6))
                predictions[test_indices] = prevalence
            else:
                predictions[test_indices] = sigmoid(test_design @ beta)
        else:
            try:
                beta = np.linalg.lstsq(train_design, y[train_indices], rcond=None)[0]
                status = "estimated"
            except np.linalg.LinAlgError:
                beta = np.linalg.pinv(train_design) @ y[train_indices]
                status = "estimated_pseudoinverse"
            predictions[test_indices] = test_design @ beta
        fold_status[str(fold)] = status
    if not np.all(np.isfinite(predictions)):
        raise RuntimeError(
            f"OOF fitting left nonfinite predictions for {predictor_column}: "
            f"{int(np.sum(~np.isfinite(predictions)))} rows"
        )
    full_design, _, full_mean, full_scale, levels = build_design(
        model_x,
        model_x,
        rows,
        rows,
        adjusted,
    )
    if binary:
        full_beta, full_status = fit_logistic(full_design, y)
    else:
        full_beta = np.linalg.lstsq(full_design, y, rcond=None)[0]
        full_status = "estimated"
    raw_coefficient = float(full_beta[1] / full_scale)
    if binary:
        raw_coefficient *= risk_sign
    return {
        "x": x_raw,
        "model_x": model_x,
        "y": y,
        "folds": folds,
        "predictions": predictions,
        "fixed_score": x_raw * risk_sign,
        "fold_status": fold_status,
        "fold_count": len(unique_folds),
        "full_design": full_design,
        "full_scale": full_scale,
        "full_mean": full_mean,
        "full_beta": full_beta,
        "full_status": full_status,
        "raw_coefficient": raw_coefficient,
        "levels": levels,
    }


def bootstrap_plan(
    rows: Sequence[Mapping[str, Any]],
    replicates: int,
    label: str,
) -> dict[str, Any]:
    np = require_numpy()
    cluster_labels = [normalize_identifier(row.get("cluster_id", "")) for row in rows]
    dataset_labels = [normalize_identifier(row.get("dataset", "")) for row in rows]
    clusters = sorted(set(cluster_labels))
    cluster_to_index = {cluster: index for index, cluster in enumerate(clusters)}
    row_cluster = np.asarray([cluster_to_index[value] for value in cluster_labels], dtype=int)
    cluster_dataset: dict[str, str] = {}
    for cluster, dataset in zip(cluster_labels, dataset_labels):
        previous = cluster_dataset.setdefault(cluster, dataset)
        if previous != dataset:
            raise ValueError(f"Cluster {cluster!r} spans datasets {previous!r} and {dataset!r}")
    counts = np.zeros((replicates, len(clusters)), dtype=np.int16)
    rng = np.random.default_rng(stable_seed(label))
    by_dataset: dict[str, list[int]] = defaultdict(list)
    for cluster, index in cluster_to_index.items():
        by_dataset[cluster_dataset[cluster]].append(index)
    for dataset in sorted(by_dataset):
        indices = np.asarray(by_dataset[dataset], dtype=int)
        n = len(indices)
        if n == 1:
            counts[:, indices[0]] = 1
            continue
        draws = rng.multinomial(n, np.full(n, 1.0 / n), size=replicates)
        counts[:, indices] = draws.astype(np.int16)
    cluster_sizes = np.bincount(row_cluster, minlength=len(clusters)).astype(float)
    cluster_effective = (
        float(cluster_sizes.sum() ** 2 / np.sum(cluster_sizes**2))
        if np.sum(cluster_sizes**2) > 0
        else math.nan
    )
    return {
        "clusters": clusters,
        "row_cluster": row_cluster,
        "counts": counts,
        "cluster_count": len(clusters),
        "cluster_sizes": cluster_sizes,
        "cluster_effective_sample_size": cluster_effective,
    }


def cluster_sum(values: Any, row_cluster: Any, cluster_count: int) -> Any:
    np = require_numpy()
    return np.bincount(
        np.asarray(row_cluster, dtype=int),
        weights=np.asarray(values, dtype=float),
        minlength=cluster_count,
    )


def safe_quantiles(values: Any) -> tuple[float, float, int]:
    np = require_numpy()
    array = np.asarray(values, dtype=float)
    array = array[np.isfinite(array)]
    if len(array) == 0:
        return math.nan, math.nan, 0
    signature = inspect.signature(np.quantile)
    kwargs = {"method": "linear"} if "method" in signature.parameters else {}
    low, high = np.quantile(array, [0.025, 0.975], **kwargs)
    return float(low), float(high), int(len(array))


def rank_metric_bootstrap(
    y: Any,
    score: Any,
    plan: Mapping[str, Any],
    batch_size: int = 32,
) -> tuple[Any, Any]:
    np = require_numpy()
    y_array = np.asarray(y, dtype=float)
    score_array = np.asarray(score, dtype=float)
    row_cluster = np.asarray(plan["row_cluster"], dtype=int)
    counts = np.asarray(plan["counts"])
    order = np.argsort(-score_array, kind="mergesort")
    sorted_score = score_array[order]
    sorted_y = y_array[order]
    sorted_cluster = row_cluster[order]
    starts = np.r_[0, np.flatnonzero(sorted_score[1:] != sorted_score[:-1]) + 1]
    auc_values = np.full(len(counts), np.nan, dtype=float)
    ap_values = np.full(len(counts), np.nan, dtype=float)
    for begin in range(0, len(counts), batch_size):
        end = min(begin + batch_size, len(counts))
        weights = counts[begin:end, :][:, sorted_cluster].astype(float)
        positive_rows = weights * sorted_y[None, :]
        negative_rows = weights * (1.0 - sorted_y[None, :])
        positive_group = np.add.reduceat(positive_rows, starts, axis=1)
        negative_group = np.add.reduceat(negative_rows, starts, axis=1)
        total_positive = positive_group.sum(axis=1)
        total_negative = negative_group.sum(axis=1)
        cumulative_positive = np.cumsum(positive_group, axis=1)
        cumulative_total = np.cumsum(positive_group + negative_group, axis=1)
        precision = np.divide(
            cumulative_positive,
            cumulative_total,
            out=np.zeros_like(cumulative_positive),
            where=cumulative_total > 0,
        )
        ap = np.divide(
            np.sum(positive_group * precision, axis=1),
            total_positive,
            out=np.full(end - begin, np.nan),
            where=total_positive > 0,
        )
        negative_lower = total_negative[:, None] - np.cumsum(negative_group, axis=1)
        concordance = np.sum(
            positive_group * (negative_lower + 0.5 * negative_group),
            axis=1,
        )
        denominator = total_positive * total_negative
        auc = np.divide(
            concordance,
            denominator,
            out=np.full(end - begin, np.nan),
            where=denominator > 0,
        )
        auc_values[begin:end] = auc
        ap_values[begin:end] = ap
    return auc_values, ap_values


def calibration_fit(y: Any, probabilities: Any) -> tuple[Any, str]:
    np = require_numpy()
    outcome = np.asarray(y, dtype=float)
    logit = safe_logit(probabilities)
    design = np.column_stack([np.ones(len(logit)), logit])
    if len(np.unique(outcome)) < 2:
        return np.asarray([math.nan, math.nan]), "not_estimable_one_class"
    if float(np.std(logit)) <= 1e-12:
        return np.asarray([math.nan, math.nan]), "not_estimable_constant_probability"
    beta, status = fit_logistic(design, outcome, ridge=1e-8)
    return beta, status


def calibration_one_step_bootstrap(
    y: Any,
    probabilities: Any,
    plan: Mapping[str, Any],
    beta: Any,
) -> tuple[Any, Any]:
    np = require_numpy()
    beta_array = np.asarray(beta, dtype=float)
    if not np.all(np.isfinite(beta_array)):
        n = len(plan["counts"])
        return np.full(n, np.nan), np.full(n, np.nan)
    outcome = np.asarray(y, dtype=float)
    logit = safe_logit(probabilities)
    design = np.column_stack([np.ones(len(logit)), logit])
    fitted = sigmoid(design @ beta_array)
    variance = np.clip(fitted * (1.0 - fitted), 1e-8, None)
    hessian = design.T @ (variance[:, None] * design)
    try:
        inverse = np.linalg.inv(hessian)
    except np.linalg.LinAlgError:
        inverse = np.linalg.pinv(hessian)
    score_rows = design * (outcome - fitted)[:, None]
    cluster_count = int(plan["cluster_count"])
    row_cluster = plan["row_cluster"]
    score_cluster = np.column_stack(
        [
            cluster_sum(score_rows[:, column], row_cluster, cluster_count)
            for column in range(2)
        ]
    )
    centered_counts = np.asarray(plan["counts"], dtype=float) - 1.0
    perturbation = (centered_counts @ score_cluster) @ inverse.T
    draws = beta_array[None, :] + perturbation
    return draws[:, 0], draws[:, 1]


def binary_metric_bundle(
    model: Mapping[str, Any],
    plan: Mapping[str, Any],
) -> dict[str, Any]:
    np = require_numpy()
    y = np.asarray(model["y"], dtype=float)
    fixed_score = np.asarray(model["fixed_score"], dtype=float)
    probability = np.clip(
        np.asarray(model["predictions"], dtype=float), 1e-8, 1.0 - 1e-8
    )
    fixed_auroc, fixed_auprc = weighted_rank_metrics(y, fixed_score)
    probability_auroc, probability_auprc = weighted_rank_metrics(y, probability)
    log_loss_rows = -(y * np.log(probability) + (1.0 - y) * np.log(1.0 - probability))
    brier_rows = (probability - y) ** 2
    log_loss = float(log_loss_rows.mean())
    brier = float(brier_rows.mean())
    prevalence = float(y.mean())
    fixed_auc_draws, fixed_ap_draws = rank_metric_bootstrap(y, fixed_score, plan)
    probability_auc_draws, probability_ap_draws = rank_metric_bootstrap(
        y, probability, plan
    )
    row_cluster = plan["row_cluster"]
    cluster_count = int(plan["cluster_count"])
    counts = np.asarray(plan["counts"], dtype=float)
    n_cluster = cluster_sum(np.ones(len(y)), row_cluster, cluster_count)
    denominator = counts @ n_cluster
    prevalence_draws = np.divide(
        counts @ cluster_sum(y, row_cluster, cluster_count),
        denominator,
        out=np.full(len(counts), np.nan),
        where=denominator > 0,
    )
    log_loss_draws = np.divide(
        counts @ cluster_sum(log_loss_rows, row_cluster, cluster_count),
        denominator,
        out=np.full(len(counts), np.nan),
        where=denominator > 0,
    )
    brier_draws = np.divide(
        counts @ cluster_sum(brier_rows, row_cluster, cluster_count),
        denominator,
        out=np.full(len(counts), np.nan),
        where=denominator > 0,
    )
    calibration_beta, calibration_status = calibration_fit(y, probability)
    calibration_intercept_draws, calibration_slope_draws = (
        calibration_one_step_bootstrap(
            y,
            probability,
            plan,
            calibration_beta,
        )
    )
    return {
        "estimates": {
            "prevalence": prevalence,
            "auroc": fixed_auroc,
            "auprc": fixed_auprc,
            "oof_probability_auroc": probability_auroc,
            "oof_probability_auprc": probability_auprc,
            "log_loss": log_loss,
            "brier_score": brier,
            "calibration_intercept": float(calibration_beta[0]),
            "calibration_slope": float(calibration_beta[1]),
        },
        "draws": {
            "prevalence": prevalence_draws,
            "auroc": fixed_auc_draws,
            "auprc": fixed_ap_draws,
            "oof_probability_auroc": probability_auc_draws,
            "oof_probability_auprc": probability_ap_draws,
            "log_loss": log_loss_draws,
            "brier_score": brier_draws,
            "calibration_intercept": calibration_intercept_draws,
            "calibration_slope": calibration_slope_draws,
        },
        "calibration_status": calibration_status,
    }


def batched_coefficient_draws(
    full_design: Any,
    y: Any,
    full_scale: float,
    plan: Mapping[str, Any],
    batch_size: int = 64,
) -> Any:
    np = require_numpy()
    design = np.asarray(full_design, dtype=float)
    outcome = np.asarray(y, dtype=float)
    row_cluster = np.asarray(plan["row_cluster"], dtype=int)
    counts = np.asarray(plan["counts"], dtype=float)
    cluster_count = int(plan["cluster_count"])
    p = design.shape[1]
    xtx_cluster = np.zeros((cluster_count, p, p), dtype=float)
    xty_cluster = np.zeros((cluster_count, p), dtype=float)
    for left in range(p):
        xty_cluster[:, left] = cluster_sum(
            design[:, left] * outcome, row_cluster, cluster_count
        )
        for right in range(left, p):
            values = cluster_sum(
                design[:, left] * design[:, right],
                row_cluster,
                cluster_count,
            )
            xtx_cluster[:, left, right] = values
            xtx_cluster[:, right, left] = values
    draws = np.full(len(counts), np.nan, dtype=float)
    penalty = np.eye(p, dtype=float) * 1e-10
    penalty[0, 0] = 0.0
    for begin in range(0, len(counts), batch_size):
        end = min(begin + batch_size, len(counts))
        matrices = np.tensordot(counts[begin:end], xtx_cluster, axes=(1, 0))
        vectors = counts[begin:end] @ xty_cluster
        matrices = matrices + penalty[None, :, :]
        try:
            beta = np.linalg.solve(matrices, vectors[..., None])[..., 0]
        except np.linalg.LinAlgError:
            beta = np.vstack(
                [
                    np.linalg.lstsq(matrix, vector, rcond=None)[0]
                    for matrix, vector in zip(matrices, vectors)
                ]
            )
        draws[begin:end] = beta[:, 1] / full_scale
    return draws


def continuous_metric_bundle(
    model: Mapping[str, Any],
    plan: Mapping[str, Any],
) -> dict[str, Any]:
    np = require_numpy()
    x = np.asarray(model["x"], dtype=float)
    y = np.asarray(model["y"], dtype=float)
    prediction = np.asarray(model["predictions"], dtype=float)
    residual = prediction - y
    mae_rows = np.abs(residual)
    square_rows = residual**2
    mae = float(mae_rows.mean())
    rmse = float(math.sqrt(square_rows.mean()))
    total_square = float(np.sum((y - y.mean()) ** 2))
    r_squared = (
        float(1.0 - np.sum(square_rows) / total_square)
        if total_square > 0
        else math.nan
    )
    x_rank = midranks(x)
    y_rank = midranks(y)
    rank_association = weighted_correlation(x_rank, y_rank)
    mean_delta = float(y.mean())
    coefficient = float(model["raw_coefficient"])
    row_cluster = plan["row_cluster"]
    cluster_count = int(plan["cluster_count"])
    counts = np.asarray(plan["counts"], dtype=float)
    n_cluster = cluster_sum(np.ones(len(y)), row_cluster, cluster_count)
    denominator = counts @ n_cluster

    def mean_draws(values: Any) -> Any:
        return np.divide(
            counts @ cluster_sum(values, row_cluster, cluster_count),
            denominator,
            out=np.full(len(counts), np.nan),
            where=denominator > 0,
        )

    mean_delta_draws = mean_draws(y)
    mae_draws = mean_draws(mae_rows)
    mse_draws = mean_draws(square_rows)
    rmse_draws = np.sqrt(np.clip(mse_draws, 0.0, None))
    y_sum = counts @ cluster_sum(y, row_cluster, cluster_count)
    y_square_sum = counts @ cluster_sum(y**2, row_cluster, cluster_count)
    total_square_draws = y_square_sum - np.divide(
        y_sum**2,
        denominator,
        out=np.zeros_like(y_sum),
        where=denominator > 0,
    )
    residual_square_sum = counts @ cluster_sum(square_rows, row_cluster, cluster_count)
    r_squared_draws = np.divide(
        residual_square_sum,
        total_square_draws,
        out=np.full(len(counts), np.nan),
        where=total_square_draws > 0,
    )
    r_squared_draws = 1.0 - r_squared_draws
    sum_x = counts @ cluster_sum(x_rank, row_cluster, cluster_count)
    sum_y = counts @ cluster_sum(y_rank, row_cluster, cluster_count)
    sum_x2 = counts @ cluster_sum(x_rank**2, row_cluster, cluster_count)
    sum_y2 = counts @ cluster_sum(y_rank**2, row_cluster, cluster_count)
    sum_xy = counts @ cluster_sum(x_rank * y_rank, row_cluster, cluster_count)
    covariance = sum_xy - np.divide(
        sum_x * sum_y,
        denominator,
        out=np.zeros_like(sum_xy),
        where=denominator > 0,
    )
    variance_x = sum_x2 - np.divide(
        sum_x**2,
        denominator,
        out=np.zeros_like(sum_x2),
        where=denominator > 0,
    )
    variance_y = sum_y2 - np.divide(
        sum_y**2,
        denominator,
        out=np.zeros_like(sum_y2),
        where=denominator > 0,
    )
    rank_draws = np.divide(
        covariance,
        np.sqrt(np.clip(variance_x * variance_y, 0.0, None)),
        out=np.full(len(counts), np.nan),
        where=(variance_x > 0) & (variance_y > 0),
    )
    coefficient_draws = batched_coefficient_draws(
        model["full_design"],
        y,
        float(model["full_scale"]),
        plan,
    )
    return {
        "estimates": {
            "mean_delta": mean_delta,
            "predictor_coefficient": coefficient,
            "mae": mae,
            "rmse": rmse,
            "r_squared": r_squared,
            "rank_association": rank_association,
        },
        "draws": {
            "mean_delta": mean_delta_draws,
            "predictor_coefficient": coefficient_draws,
            "mae": mae_draws,
            "rmse": rmse_draws,
            "r_squared": r_squared_draws,
            "rank_association": rank_draws,
        },
    }


def risk_sign_from_spec(spec: Mapping[str, Any]) -> float:
    text = str(spec.get("predictor_risk_orientation", "")).lower()
    return -1.0 if "negative" in text else 1.0


def base_spec_record(
    spec: Mapping[str, Any],
    status: str,
    detail: str,
    lineage: str,
    replicates: int,
) -> dict[str, Any]:
    return {
        "spec_id": spec.get("spec_id", ""),
        "predictor_id": spec.get("predictor_id", ""),
        "predictor_label": spec.get("predictor_label", ""),
        "predictor_source_column": spec.get("predictor_source_column", ""),
        "endpoint_id": spec.get("endpoint_id", ""),
        "endpoint_type": spec.get("endpoint_type", ""),
        "regime_id": spec.get("regime_id", ""),
        "population": spec.get("population", ""),
        "covariates": spec.get("covariates", ""),
        "status": status,
        "status_detail": detail,
        "analysis_lineage": lineage,
        "reader_role": "primary",
        "bootstrap_replicates_requested": replicates,
        "bootstrap_unit": "benchmark_identifier_cluster_stratified_by_dataset",
        "fitting_protocol": spec.get("fitting_protocol", ""),
    }


def analyze_one_spec(
    all_rows: Sequence[Mapping[str, Any]],
    spec: Mapping[str, Any],
    task01: Mapping[str, Any],
    replicates: int,
    reader_role: str = "primary",
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    endpoint_type = str(spec.get("endpoint_type", "")).lower()
    source_column = str(spec.get("predictor_source_column", ""))
    lineage = "prompt_corrected_fixed_identifier_folds"
    selected, selection_error = select_rows_for_spec(
        all_rows,
        spec,
        task01["data_model"],
        reader_role=reader_role,
    )
    if not selected:
        record = base_spec_record(
            spec,
            "not_estimable",
            selection_error or "no_rows",
            lineage,
            replicates,
        )
        record["reader_role"] = reader_role
        return record, None
    clusters = {str(row["cluster_id"]) for row in selected}
    if len(clusters) < 2:
        record = base_spec_record(
            spec,
            "not_estimable",
            "fewer_than_two_benchmark_clusters",
            lineage,
            replicates,
        )
        record.update(
            {
                "reader_role": reader_role,
                "row_count": len(selected),
                "cluster_count": len(clusters),
                "unique_benchmark_clusters": len(clusters),
            }
        )
        return record, None
    adjusted = "adjusted" in str(spec.get("regime_id", "")) and "unadjusted" not in str(
        spec.get("regime_id", "")
    )
    binary = endpoint_type == "binary"
    risk_sign = risk_sign_from_spec(spec)
    model = fit_oof(selected, source_column, binary, adjusted, risk_sign)
    plan = bootstrap_plan(
        selected,
        replicates,
        f"spec\0{reader_role}\0{spec.get('spec_id')}",
    )
    record = base_spec_record(spec, "estimated", "", lineage, replicates)
    record.update(
        {
            "reader_role": reader_role,
            "row_count": len(selected),
            "cluster_count": plan["cluster_count"],
            "unique_benchmark_clusters": plan["cluster_count"],
            "effective_sample_size": len(selected),
            "cluster_effective_sample_size": plan[
                "cluster_effective_sample_size"
            ],
            "fold_count": model["fold_count"],
        }
    )
    if binary:
        y = model["y"]
        if len(set(float(value) for value in y)) < 2:
            record["status"] = "partially_estimable_one_class"
            record["status_detail"] = "AUROC and calibration require both outcome classes"
        bundle = binary_metric_bundle(model, plan)
        estimates = bundle["estimates"]
        draws = bundle["draws"]
        record.update(estimates)
        record["event_count"] = int(round(float(sum(model["y"]))))
        record["fixed_risk_direction"] = (
            "negative_retention" if risk_sign < 0 else "positive_predictor"
        )
        record["calibration_status"] = bundle["calibration_status"]
        record["calibration_ci_method"] = (
            "one_step_paired_cluster_bootstrap_linearization"
        )
        valid_counts: list[int] = []
        for metric in (
            "prevalence",
            "auroc",
            "auprc",
            "oof_probability_auroc",
            "oof_probability_auprc",
            "log_loss",
            "brier_score",
            "calibration_intercept",
            "calibration_slope",
        ):
            low, high, valid = safe_quantiles(draws[metric])
            record[f"{metric}_ci_low"] = low
            record[f"{metric}_ci_high"] = high
            valid_counts.append(valid)
        record["bootstrap_replicates_valid"] = min(valid_counts) if valid_counts else 0
        internal = {
            "rows": selected,
            "model": model,
            "plan": plan,
            "bundle": bundle,
        }
        return record, internal
    bundle = continuous_metric_bundle(model, plan)
    record.update(bundle["estimates"])
    record["rank_tie_method"] = "midrank"
    valid_counts = []
    for metric in (
        "mean_delta",
        "predictor_coefficient",
        "mae",
        "rmse",
        "r_squared",
        "rank_association",
    ):
        low, high, valid = safe_quantiles(bundle["draws"][metric])
        record[f"{metric}_ci_low"] = low
        record[f"{metric}_ci_high"] = high
        valid_counts.append(valid)
    record["bootstrap_replicates_valid"] = min(valid_counts) if valid_counts else 0
    internal = {
        "rows": selected,
        "model": model,
        "plan": plan,
        "bundle": bundle,
    }
    return record, internal


def paired_sign_p_value(draws: Any) -> float:
    np = require_numpy()
    values = np.asarray(draws, dtype=float)
    values = values[np.isfinite(values)]
    if len(values) == 0:
        return math.nan
    lower = int(np.sum(values <= 0.0))
    upper = int(np.sum(values >= 0.0))
    return min(1.0, 2.0 * (min(lower, upper) + 1.0) / (len(values) + 1.0))


def apply_holm(
    rows: list[dict[str, Any]],
    p_column: str,
    adjusted_column: str,
    family_column: str,
) -> None:
    families: dict[str, list[int]] = defaultdict(list)
    for index, row in enumerate(rows):
        p_value = as_float(row.get(p_column))
        family = str(row.get(family_column, ""))
        if p_value is not None and family:
            families[family].append(index)
    for indices in families.values():
        ordered = sorted(indices, key=lambda index: float(rows[index][p_column]))
        count = len(ordered)
        running = 0.0
        for rank, index in enumerate(ordered):
            raw = float(rows[index][p_column])
            adjusted = min(1.0, (count - rank) * raw)
            running = max(running, adjusted)
            rows[index][adjusted_column] = min(1.0, max(0.0, running))


def paired_metric_names(endpoint_type: str) -> list[str]:
    if endpoint_type == "binary":
        return ["auroc", "auprc", "log_loss", "brier_score"]
    return ["mae", "rmse", "r_squared", "rank_association"]


def missing_paired_rows(
    spec_a: Mapping[str, Any],
    spec_b: Mapping[str, Any],
    detail: str,
    replicates: int,
) -> list[dict[str, Any]]:
    endpoint_type = str(spec_a.get("endpoint_type", ""))
    rows: list[dict[str, Any]] = []
    for metric in paired_metric_names(endpoint_type):
        family = f"primary_reader_predictor_contrasts|{endpoint_type}|{metric}"
        rows.append(
            {
                "comparison_id": (
                    f"{spec_a.get('endpoint_id')}|{spec_a.get('regime_id')}|"
                    f"{spec_a.get('predictor_id')}|{spec_b.get('predictor_id')}|{metric}"
                ),
                "spec_id_a": spec_a.get("spec_id", ""),
                "spec_id_b": spec_b.get("spec_id", ""),
                "predictor_a": spec_a.get("predictor_id", ""),
                "predictor_b": spec_b.get("predictor_id", ""),
                "endpoint_id": spec_a.get("endpoint_id", ""),
                "endpoint_type": endpoint_type,
                "regime_id": spec_a.get("regime_id", ""),
                "metric": metric,
                "status": "not_estimable",
                "status_detail": detail,
                "analysis_lineage": "prompt_corrected_fixed_identifier_folds",
                "holm_family": family,
                "bootstrap_replicates_requested": replicates,
                "bootstrap_replicates_valid": 0,
                "bootstrap_unit": "benchmark_identifier_cluster_stratified_by_dataset",
            }
        )
    return rows


def paired_predictor_comparison(
    all_rows: Sequence[Mapping[str, Any]],
    spec_a: Mapping[str, Any],
    spec_b: Mapping[str, Any],
    task01: Mapping[str, Any],
    replicates: int,
) -> list[dict[str, Any]]:
    predictor_a = str(spec_a.get("predictor_source_column", ""))
    predictor_b = str(spec_b.get("predictor_source_column", ""))
    selected, error = select_rows_for_spec(
        all_rows,
        spec_a,
        task01["data_model"],
        reader_role="primary",
        required_predictors=[predictor_a, predictor_b],
    )
    if not selected:
        return missing_paired_rows(
            spec_a,
            spec_b,
            error or "no_strict_common_rows",
            replicates,
        )
    cluster_count = len({str(row["cluster_id"]) for row in selected})
    if cluster_count < 2:
        return missing_paired_rows(
            spec_a,
            spec_b,
            "fewer_than_two_common_benchmark_clusters",
            replicates,
        )
    endpoint_type = str(spec_a.get("endpoint_type", ""))
    binary = endpoint_type == "binary"
    adjusted = "adjusted" in str(spec_a.get("regime_id", "")) and "unadjusted" not in str(
        spec_a.get("regime_id", "")
    )
    model_a = fit_oof(
        selected,
        predictor_a,
        binary,
        adjusted,
        risk_sign_from_spec(spec_a),
    )
    model_b = fit_oof(
        selected,
        predictor_b,
        binary,
        adjusted,
        risk_sign_from_spec(spec_b),
    )
    plan = bootstrap_plan(
        selected,
        replicates,
        (
            f"paired\0{spec_a.get('endpoint_id')}\0{spec_a.get('regime_id')}\0"
            f"{spec_a.get('predictor_id')}\0{spec_b.get('predictor_id')}"
        ),
    )
    if binary:
        bundle_a = binary_metric_bundle(model_a, plan)
        bundle_b = binary_metric_bundle(model_b, plan)
    else:
        bundle_a = continuous_metric_bundle(model_a, plan)
        bundle_b = continuous_metric_bundle(model_b, plan)
    output: list[dict[str, Any]] = []
    for metric in paired_metric_names(endpoint_type):
        estimate_a = float(bundle_a["estimates"][metric])
        estimate_b = float(bundle_b["estimates"][metric])
        difference = estimate_b - estimate_a
        draws = bundle_b["draws"][metric] - bundle_a["draws"][metric]
        low, high, valid = safe_quantiles(draws)
        p_value = paired_sign_p_value(draws)
        family = f"primary_reader_predictor_contrasts|{endpoint_type}|{metric}"
        output.append(
            {
                "comparison_id": (
                    f"{spec_a.get('endpoint_id')}|{spec_a.get('regime_id')}|"
                    f"{spec_a.get('predictor_id')}|{spec_b.get('predictor_id')}|{metric}"
                ),
                "spec_id_a": spec_a.get("spec_id", ""),
                "spec_id_b": spec_b.get("spec_id", ""),
                "predictor_a": spec_a.get("predictor_id", ""),
                "predictor_b": spec_b.get("predictor_id", ""),
                "endpoint_id": spec_a.get("endpoint_id", ""),
                "endpoint_type": endpoint_type,
                "regime_id": spec_a.get("regime_id", ""),
                "metric": metric,
                "status": "estimated",
                "status_detail": "",
                "analysis_lineage": "prompt_corrected_fixed_identifier_folds",
                "common_row_count": len(selected),
                "common_cluster_count": plan["cluster_count"],
                "estimate_a": estimate_a,
                "estimate_b": estimate_b,
                "difference_b_minus_a": difference,
                "ci_low": low,
                "ci_high": high,
                "paired_p_value": p_value,
                "holm_family": family,
                "bootstrap_replicates_requested": replicates,
                "bootstrap_replicates_valid": valid,
                "bootstrap_unit": "benchmark_identifier_cluster_stratified_by_dataset",
            }
        )
    return output


def paired_predictor_table(
    all_rows: Sequence[Mapping[str, Any]],
    specs: Sequence[Mapping[str, Any]],
    task01: Mapping[str, Any],
    replicates: int,
    corrected_available: bool,
) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for spec in specs:
        grouped[(str(spec.get("endpoint_id")), str(spec.get("regime_id")))].append(spec)
    output: list[dict[str, Any]] = []
    predictor_order = {
        "nominal_retention": 0,
        "final_visible_retention": 1,
        "native_saliency": 2,
    }
    for key in sorted(grouped):
        group = sorted(
            grouped[key],
            key=lambda spec: predictor_order.get(str(spec.get("predictor_id")), 99),
        )
        for spec_a, spec_b in combinations(group, 2):
            if corrected_available:
                output.extend(
                    paired_predictor_comparison(
                        all_rows,
                        spec_a,
                        spec_b,
                        task01,
                        replicates,
                    )
                )
            else:
                output.extend(
                    missing_paired_rows(
                        spec_a,
                        spec_b,
                        "task_02_prompt_corrected_reader_rows_not_materialized",
                        replicates,
                    )
                )
    apply_holm(output, "paired_p_value", "holm_adjusted_p_value", "holm_family")
    return output


def extract_fixed_hash_summary(task01: Mapping[str, Any]) -> dict[str, Any]:
    primary = (
        task01["data_model"]
        .get("authoritative_lineage", {})
        .get("primary_comparison", {})
    )
    result = {
        "lineage_id": task01["data_model"]
        .get("authoritative_lineage", {})
        .get("lineage_id", ""),
        "nominal_auroc": as_float(primary.get("nominal_auroc")),
        "visible_auroc": as_float(primary.get("final_visible_auroc")),
        "delta_auroc": as_float(primary.get("final_visible_minus_nominal_auroc")),
        "delta_ci_low": None,
        "delta_ci_high": None,
        "endpoint": primary.get("endpoint", ""),
        "n_condition_rows": as_int(primary.get("n_condition_rows")),
        "n_examples": as_int(primary.get("n_examples")),
        "scope": task01["data_model"]
        .get("authoritative_lineage", {})
        .get("scope", ""),
    }
    interval = primary.get("delta_auroc_ci")
    if isinstance(interval, list) and len(interval) == 2:
        result["delta_ci_low"] = as_float(interval[0])
        result["delta_ci_high"] = as_float(interval[1])
    if any(result[key] is None for key in ("nominal_auroc", "visible_auroc", "delta_auroc")):
        authoritative_rows = [
            row
            for row in task01["crosswalk"]
            if as_bool(row.get("authoritative"), False)
        ]
        if authoritative_rows:
            row = authoritative_rows[0]
            result["nominal_auroc"] = as_float(row.get("fixed_hash_nominal_auroc"))
            result["visible_auroc"] = as_float(row.get("fixed_hash_visible_auroc"))
            result["delta_auroc"] = as_float(
                row.get("fixed_hash_visible_minus_nominal_auroc")
            )
            result["delta_ci_low"] = as_float(row.get("fixed_hash_delta_ci_low"))
            result["delta_ci_high"] = as_float(row.get("fixed_hash_delta_ci_high"))
    return result


def add_fixed_hash_contrast(
    rows: list[dict[str, Any]],
    fixed_hash: Mapping[str, Any],
    replicates: int,
) -> None:
    rows.append(
        {
            "comparison_id": "locked_fixed_hash_legacy_outcome|nominal|final_visible|auroc",
            "spec_id_a": "locked_fixed_hash_nominal",
            "spec_id_b": "locked_fixed_hash_final_visible",
            "predictor_a": "nominal_retention",
            "predictor_b": "final_visible_retention",
            "endpoint_id": "legacy_cap_matched_f1_loss_gt_0_05",
            "endpoint_type": "binary",
            "regime_id": "fixed_hash_test",
            "metric": "auroc",
            "status": "authoritative_locked_aggregate",
            "status_detail": (
                "Legacy prompt-bug outcome reconciliation only; not relabeled as "
                "prompt-corrected task_02 evidence."
            ),
            "analysis_lineage": fixed_hash.get("lineage_id", ""),
            "common_row_count": fixed_hash.get("n_condition_rows"),
            "common_cluster_count": fixed_hash.get("n_examples"),
            "estimate_a": fixed_hash.get("nominal_auroc"),
            "estimate_b": fixed_hash.get("visible_auroc"),
            "difference_b_minus_a": fixed_hash.get("delta_auroc"),
            "ci_low": fixed_hash.get("delta_ci_low"),
            "ci_high": fixed_hash.get("delta_ci_high"),
            "holm_family": "version_reconciliation_locked",
            "bootstrap_replicates_requested": replicates,
            "bootstrap_replicates_valid": replicates,
            "bootstrap_unit": "locked_paired_within_dataset_identifier_cluster_bootstrap",
        }
    )


def aggregate_pair_conditions(
    rows: Sequence[Mapping[str, Any]],
) -> dict[str, dict[str, Any]]:
    buckets: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        if normalize_identifier(row.get("reader_role", "")).lower() != "primary":
            continue
        pair_id = normalize_identifier(row.get("pair_id", ""))
        category = normalize_identifier(row.get("condition_category", "")).lower()
        if pair_id and category:
            buckets[(pair_id, category)].append(row)
    pairs: dict[str, dict[str, Any]] = defaultdict(dict)
    for (pair_id, category), members in buckets.items():
        em_values = [as_float(member.get("em")) for member in members]
        f1_values = [as_float(member.get("f1")) for member in members]
        em_valid = [value for value in em_values if value is not None]
        f1_valid = [value for value in f1_values if value is not None]
        if not em_valid or not f1_valid:
            continue
        first = members[0]
        pairs[pair_id][category] = {
            "em": sum(em_valid) / len(em_valid),
            "f1": sum(f1_valid) / len(f1_valid),
            "cluster_id": first.get("cluster_id", ""),
            "dataset": first.get("dataset", ""),
            "benchmark_id": first.get("benchmark_id", ""),
            "member_count": len(members),
        }
    return pairs


def mean_bootstrap(
    values: Any,
    plan: Mapping[str, Any],
) -> tuple[float, Any]:
    np = require_numpy()
    array = np.asarray(values, dtype=float)
    row_cluster = plan["row_cluster"]
    counts = np.asarray(plan["counts"], dtype=float)
    cluster_count = int(plan["cluster_count"])
    denominator = counts @ cluster_sum(
        np.ones(len(array)), row_cluster, cluster_count
    )
    draws = np.divide(
        counts @ cluster_sum(array, row_cluster, cluster_count),
        denominator,
        out=np.full(len(counts), np.nan),
        where=denominator > 0,
    )
    return float(array.mean()), draws


def control_performance_table(
    corrected_rows: Sequence[Mapping[str, Any]],
    replicates: int,
    corrected_available: bool,
) -> list[dict[str, Any]]:
    categories = ["compressor", "no_compression", "head", "random", "bm25"]
    if not corrected_available:
        return [
            {
                "analysis_lineage": "prompt_corrected_inputs_unavailable",
                "dataset": "__pooled__",
                "condition": category,
                "status": "not_estimable",
                "status_detail": (
                    "task_02 did not materialize the prompt-corrected five-condition "
                    "common-example panel"
                ),
                "common_pair_count": 0,
                "common_cluster_count": 0,
                "bootstrap_replicates_requested": replicates,
                "bootstrap_replicates_valid": 0,
                "bootstrap_unit": "benchmark_identifier_cluster_stratified_by_dataset",
            }
            for category in categories
        ]
    pairs = aggregate_pair_conditions(corrected_rows)
    complete = {
        pair_id: conditions
        for pair_id, conditions in pairs.items()
        if all(category in conditions for category in categories)
    }
    if not complete:
        return [
            {
                "analysis_lineage": "prompt_corrected_fixed_identifier_folds",
                "dataset": "__pooled__",
                "condition": category,
                "status": "not_estimable",
                "status_detail": (
                    "No strict pair_id has compressor, no-compression, head, random, "
                    "and BM25 outcomes simultaneously"
                ),
                "common_pair_count": 0,
                "common_cluster_count": 0,
                "bootstrap_replicates_requested": replicates,
                "bootstrap_replicates_valid": 0,
                "bootstrap_unit": "benchmark_identifier_cluster_stratified_by_dataset",
            }
            for category in categories
        ]
    datasets = sorted(
        {
            str(conditions["compressor"]["dataset"])
            for conditions in complete.values()
        }
    )
    scopes = ["__pooled__", *datasets]
    output: list[dict[str, Any]] = []
    for scope in scopes:
        scoped = [
            (pair_id, conditions)
            for pair_id, conditions in complete.items()
            if scope == "__pooled__"
            or str(conditions["compressor"]["dataset"]) == scope
        ]
        plan_rows = [
            {
                "cluster_id": conditions["compressor"]["cluster_id"],
                "dataset": conditions["compressor"]["dataset"],
            }
            for _, conditions in scoped
        ]
        plan = bootstrap_plan(
            plan_rows,
            replicates,
            f"controls\0{scope}",
        )
        scope_rows: list[dict[str, Any]] = []
        for category in categories:
            em = [float(conditions[category]["em"]) for _, conditions in scoped]
            f1 = [float(conditions[category]["f1"]) for _, conditions in scoped]
            no_em = [
                float(conditions["no_compression"]["em"]) for _, conditions in scoped
            ]
            no_f1 = [
                float(conditions["no_compression"]["f1"]) for _, conditions in scoped
            ]
            compressor_em = [
                float(conditions["compressor"]["em"]) for _, conditions in scoped
            ]
            compressor_f1 = [
                float(conditions["compressor"]["f1"]) for _, conditions in scoped
            ]
            em_mean, em_draws = mean_bootstrap(em, plan)
            f1_mean, f1_draws = mean_bootstrap(f1, plan)
            em_no_difference, em_no_draws = mean_bootstrap(
                require_numpy().asarray(em) - require_numpy().asarray(no_em), plan
            )
            f1_no_difference, f1_no_draws = mean_bootstrap(
                require_numpy().asarray(f1) - require_numpy().asarray(no_f1), plan
            )
            em_compressor_difference, em_compressor_draws = mean_bootstrap(
                require_numpy().asarray(em) - require_numpy().asarray(compressor_em),
                plan,
            )
            f1_compressor_difference, f1_compressor_draws = mean_bootstrap(
                require_numpy().asarray(f1) - require_numpy().asarray(compressor_f1),
                plan,
            )
            record = {
                "analysis_lineage": "prompt_corrected_fixed_identifier_folds",
                "dataset": scope,
                "condition": category,
                "status": "estimated",
                "status_detail": "",
                "common_pair_count": len(scoped),
                "common_cluster_count": plan["cluster_count"],
                "effective_sample_size": plan["cluster_effective_sample_size"],
                "em_mean": em_mean,
                "f1_mean": f1_mean,
                "em_difference_vs_no_compression": em_no_difference,
                "f1_difference_vs_no_compression": f1_no_difference,
                "em_difference_vs_compressor": em_compressor_difference,
                "f1_difference_vs_compressor": f1_compressor_difference,
                "paired_f1_p_value": (
                    math.nan
                    if category == "compressor"
                    else paired_sign_p_value(f1_compressor_draws)
                ),
                "holm_family": f"control_vs_compressor_f1|{scope}",
                "bootstrap_replicates_requested": replicates,
                "bootstrap_unit": "benchmark_identifier_cluster_stratified_by_dataset",
            }
            valid_counts: list[int] = []
            for metric, draws in [
                ("em", em_draws),
                ("f1", f1_draws),
                ("em_difference", em_no_draws),
                ("f1_difference", f1_no_draws),
                ("em_difference_vs_compressor", em_compressor_draws),
                ("f1_difference_vs_compressor", f1_compressor_draws),
            ]:
                low, high, valid = safe_quantiles(draws)
                if metric in {"em", "f1"}:
                    record[f"{metric}_ci_low"] = low
                    record[f"{metric}_ci_high"] = high
                elif metric in {"em_difference", "f1_difference"}:
                    record[f"{metric}_ci_low"] = low
                    record[f"{metric}_ci_high"] = high
                else:
                    record[f"{metric}_ci_low"] = low
                    record[f"{metric}_ci_high"] = high
                valid_counts.append(valid)
            record["bootstrap_replicates_valid"] = min(valid_counts)
            scope_rows.append(record)
        apply_holm(
            scope_rows,
            "paired_f1_p_value",
            "paired_f1_p_holm",
            "holm_family",
        )
        output.extend(scope_rows)
    return output


def secondary_reader_table(
    corrected_rows: Sequence[Mapping[str, Any]],
    specs: Sequence[Mapping[str, Any]],
    task01: Mapping[str, Any],
    replicates: int,
    corrected_available: bool,
) -> list[dict[str, Any]]:
    target_specs = [
        spec
        for spec in specs
        if spec.get("endpoint_id") == "f1_drop_ge_0_05"
        and spec.get("regime_id") == "all_unadjusted"
        and spec.get("predictor_id")
        in {"nominal_retention", "final_visible_retention"}
    ]
    output: list[dict[str, Any]] = []
    for spec in sorted(target_specs, key=lambda row: str(row.get("predictor_id"))):
        if not corrected_available:
            output.append(
                {
                    "reader_role": "secondary",
                    "predictor_id": spec.get("predictor_id", ""),
                    "endpoint_id": spec.get("endpoint_id", ""),
                    "regime_id": spec.get("regime_id", ""),
                    "status": "not_estimable",
                    "status_detail": "prompt_corrected_task_02_inputs_unavailable",
                }
            )
            continue
        record, _ = analyze_one_spec(
            corrected_rows,
            spec,
            task01,
            replicates,
            reader_role="secondary",
        )
        output.append(
            {
                "reader_role": "secondary",
                "predictor_id": spec.get("predictor_id", ""),
                "endpoint_id": spec.get("endpoint_id", ""),
                "regime_id": spec.get("regime_id", ""),
                "status": record.get("status", ""),
                "status_detail": record.get("status_detail", ""),
                "row_count": record.get("row_count"),
                "cluster_count": record.get("cluster_count"),
                "prevalence": record.get("prevalence"),
                "auroc": record.get("auroc"),
                "auroc_ci_low": record.get("auroc_ci_low"),
                "auroc_ci_high": record.get("auroc_ci_high"),
                "auprc": record.get("auprc"),
                "auprc_ci_low": record.get("auprc_ci_low"),
                "auprc_ci_high": record.get("auprc_ci_high"),
                "log_loss": record.get("log_loss"),
                "log_loss_ci_low": record.get("log_loss_ci_low"),
                "log_loss_ci_high": record.get("log_loss_ci_high"),
                "brier_score": record.get("brier_score"),
                "brier_score_ci_low": record.get("brier_score_ci_low"),
                "brier_score_ci_high": record.get("brier_score_ci_high"),
            }
        )
    return output


def legacy_ordering_summary(task01: Mapping[str, Any]) -> dict[str, Any]:
    positive = [
        row
        for row in task01["crosswalk"]
        if row.get("reported_ordering") == "visible_above_nominal"
        and as_float(row.get("reported_visible_minus_nominal_auroc")) is not None
    ]
    preferred = [
        row
        for row in positive
        if abs(
            float(row["reported_visible_minus_nominal_auroc"])
            - 0.01103277569731631
        )
        < 1e-12
    ]
    selected = preferred[0] if preferred else (positive[0] if positive else None)
    if selected is None:
        return {}
    return {
        "delta_auroc": as_float(selected.get("reported_visible_minus_nominal_auroc")),
        "ci_low": as_float(selected.get("reported_delta_ci_low")),
        "ci_high": as_float(selected.get("reported_delta_ci_high")),
        "ordering": selected.get("reported_ordering", ""),
        "artifact_path": selected.get("artifact_path", ""),
        "cohort_definition": selected.get("legacy_cohort_definition", ""),
        "endpoint_definition": selected.get("legacy_endpoint_definition", ""),
        "feature_definition": selected.get("legacy_feature_definition", ""),
        "validation": selected.get("legacy_validation_and_adjustment", ""),
        "prompt_state": selected.get("legacy_prompt_state", ""),
    }


def version_reconciliation_table(
    task01: Mapping[str, Any],
    fixed_hash: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], list[str]]:
    base_columns = list(task01["crosswalk_schema"])
    extra_columns = [
        "specification_equivalent_to_authoritative",
        "eligible_for_primary_conclusion",
        "paper_interpretation",
    ]
    rows: list[dict[str, Any]] = []
    for source in task01["crosswalk"]:
        row = dict(source)
        authoritative = as_bool(source.get("authoritative"), False) is True
        row["specification_equivalent_to_authoritative"] = authoritative
        row["eligible_for_primary_conclusion"] = authoritative
        if authoritative:
            row["paper_interpretation"] = (
                "Primary locked fixed-hash result for legacy-outcome reconciliation; "
                "final-visible retention ranks below nominal retention."
            )
        elif source.get("reported_ordering") == "visible_above_nominal":
            row["paper_interpretation"] = (
                "Opposing legacy estimate is not specification-equivalent because "
                "cohort, endpoint, feature, validation, or prompt state differs."
            )
        else:
            row["paper_interpretation"] = (
                "Secondary or copied evidence; retain for provenance but not the "
                "primary conclusion."
            )
        rows.append(row)
    return rows, [*base_columns, *extra_columns]


def missing_spec_record(
    spec: Mapping[str, Any],
    replicates: int,
    numpy_available: bool,
) -> dict[str, Any]:
    detail = (
        "task_02_prompt_corrected_reader_rows_not_materialized"
        if numpy_available
        else "task_02_prompt_corrected_reader_rows_not_materialized_and_numpy_unavailable"
    )
    return base_spec_record(
        spec,
        "not_estimable",
        detail,
        "prompt_corrected_inputs_unavailable",
        replicates,
    )


def specification_coverage_rows(
    specs: Sequence[Mapping[str, Any]],
    primary_rows: Sequence[Mapping[str, Any]],
    continuous_rows: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    results = {
        str(row.get("spec_id")): row for row in [*primary_rows, *continuous_rows]
    }
    output: list[dict[str, Any]] = []
    for spec in specs:
        spec_id = str(spec.get("spec_id", ""))
        result = results.get(spec_id, {})
        output.append(
            {
                "spec_id": spec_id,
                "predictor_id": spec.get("predictor_id", ""),
                "endpoint_id": spec.get("endpoint_id", ""),
                "endpoint_type": spec.get("endpoint_type", ""),
                "regime_id": spec.get("regime_id", ""),
                "predeclared_status": spec.get("status", ""),
                "analysis_status": result.get("status", "missing_from_output"),
                "status_detail": result.get("status_detail", ""),
                "output_table": (
                    "primary_metrics.csv"
                    if spec.get("endpoint_type") == "binary"
                    else "continuous_delta_metrics.csv"
                ),
                "accounted": spec_id in results,
                "row_count": result.get("row_count"),
                "cluster_count": result.get("cluster_count"),
            }
        )
    return output


def find_corrected_primary_contrast(
    paired_rows: Sequence[Mapping[str, Any]],
) -> Mapping[str, Any] | None:
    candidates = [
        row
        for row in paired_rows
        if row.get("analysis_lineage") == "prompt_corrected_fixed_identifier_folds"
        and row.get("status") == "estimated"
        and row.get("metric") == "auroc"
        and row.get("endpoint_id") == "f1_drop_ge_0_05"
        and row.get("regime_id") == "all_unadjusted"
        and row.get("predictor_a") == "nominal_retention"
        and row.get("predictor_b") == "final_visible_retention"
    ]
    return candidates[0] if candidates else None


def claim_decision(
    corrected_contrast: Mapping[str, Any] | None,
    fixed_hash: Mapping[str, Any],
    legacy: Mapping[str, Any],
    corrected_available: bool,
) -> dict[str, Any]:
    if corrected_contrast is not None:
        delta = as_float(corrected_contrast.get("difference_b_minus_a"))
        low = as_float(corrected_contrast.get("ci_low"))
        high = as_float(corrected_contrast.get("ci_high"))
        source = "prompt_corrected_five_fold_identifier_oof"
        hypothesis_supported = delta is not None and delta > 0
        if delta is None:
            statement = "The prompt-corrected primary contrast was not numerically estimable."
        elif delta < 0:
            statement = (
                "On the prompt-corrected fixed-fold primary analysis, final-visible "
                "retention had lower AUROC than nominal retention; the original "
                "superiority hypothesis is not supported."
            )
        elif delta > 0:
            statement = (
                "On the prompt-corrected fixed-fold primary analysis, final-visible "
                "retention had higher AUROC than nominal retention."
            )
        else:
            statement = (
                "On the prompt-corrected fixed-fold primary analysis, the two "
                "retention predictors had equal AUROC."
            )
        caveat = ""
    else:
        delta = as_float(fixed_hash.get("delta_auroc"))
        low = as_float(fixed_hash.get("delta_ci_low"))
        high = as_float(fixed_hash.get("delta_ci_high"))
        source = "locked_fixed_hash_legacy_outcome_reconciliation"
        hypothesis_supported = delta is not None and delta > 0
        statement = (
            "The authoritative locked fixed-hash comparison reverses the legacy "
            "ordering: final-visible retention has lower AUROC than nominal "
            "retention, so the original superiority hypothesis is falsified for "
            "that locked analysis."
        )
        caveat = (
            "task_02 did not materialize prompt-corrected reader outcomes. The locked "
            "fixed-hash result uses legacy prompt-bug outcomes and cannot be relabeled "
            "as a prompt-corrected scientific estimate."
        )
    return {
        "primary_source": source,
        "primary_statement": statement,
        "original_hypothesis_supported": hypothesis_supported,
        "visible_minus_nominal_auroc": delta,
        "ci_low": low,
        "ci_high": high,
        "legacy_visible_minus_nominal_auroc": legacy.get("delta_auroc"),
        "legacy_ordering": legacy.get("ordering"),
        "corrected_inputs_available": corrected_available,
        "caveat": caveat,
        "decision_rule": (
            "Use the prompt-corrected fixed-fold common-cohort result when estimable; "
            "otherwise report the locked authoritative fixed-hash reconciliation and "
            "explicitly preserve its legacy-prompt scope."
        ),
    }


def research_seed_for_reversal(
    claim: Mapping[str, Any],
    fixed_hash: Mapping[str, Any],
    legacy: Mapping[str, Any],
    corrected_contrast: Mapping[str, Any] | None,
) -> dict[str, Any] | None:
    legacy_delta = as_float(legacy.get("delta_auroc"))
    primary_delta = as_float(claim.get("visible_minus_nominal_auroc"))
    if legacy_delta is None or primary_delta is None or legacy_delta * primary_delta >= 0:
        return None
    prompt_corrected = corrected_contrast is not None
    return {
        "title": "Retention-predictor ordering reverses under locked identifier analysis",
        "summary": (
            "A legacy analysis placed visible retention above nominal retention, "
            "whereas the locked fixed-identifier comparison places it below. "
            + (
                "The reversal also persists in prompt-corrected outcomes."
                if prompt_corrected
                else "Prompt-corrected task_02 outcomes remain unavailable, so the "
                "current reversal is evidence about specification sensitivity and "
                "legacy-prompt evaluation rather than a completed corrected-reader claim."
            )
        ),
        "seed_type": "negative_result_and_specification_reversal",
        "trigger": {
            "legacy_visible_minus_nominal_auroc": legacy_delta,
            "primary_visible_minus_nominal_auroc": primary_delta,
            "primary_ci": [claim.get("ci_low"), claim.get("ci_high")],
            "prompt_corrected_outcomes_available": prompt_corrected,
            "fixed_hash_lineage_id": fixed_hash.get("lineage_id"),
        },
        "follow_up_questions": [
            "Does the reversal persist after complete prompt-safe reader inference is materialized?",
            "Which change in cohort, endpoint, feature definition, or validation causes the largest ordering shift?",
            "Do compressor-specific or dataset-specific effects explain the pooled reversal?",
        ],
        "tags": [
            "negative-result",
            "auroc-reversal",
            "prompt-compression",
            "identifier-clustering",
            "specification-sensitivity",
        ],
        "confidence": 0.99 if prompt_corrected else 0.95,
        "evidence_paths": [
            "remediation/task_03/version_reconciliation_table.csv",
            "remediation/task_03/paired_predictor_differences.csv",
            "remediation/task_03/claim_decision.json",
        ],
    }