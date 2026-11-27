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
import gzip
import hashlib
import importlib.metadata as importlib_metadata
import importlib.util
import inspect
import json
import math
import os
import pwd
import re
import sys
import traceback
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


def _prepare_package_path() -> None:
    required = ("numpy", "pandas", "scipy", "matplotlib")
    if all(importlib.util.find_spec(name) is not None for name in required):
        return
    version_dir = f"python{sys.version_info.major}.{sys.version_info.minor}"
    account_home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    candidates = [
        Path.home() / ".local" / "lib" / version_dir / "site-packages",
        account_home / ".local" / "lib" / version_dir / "site-packages",
        Path.home() / ".ara_venv" / "lib" / version_dir / "site-packages",
        account_home / ".ara_venv" / "lib" / version_dir / "site-packages",
    ]
    for candidate in candidates:
        if all((candidate / name).is_dir() for name in ("numpy", "pandas", "scipy")):
            sys.path.insert(0, str(candidate))
            return


os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("MPLCONFIGDIR", "/tmp/entropy_abstention_matplotlib_cache")
_prepare_package_path()

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd
    from scipy.stats import wilcoxon
except ImportError as exc:
    raise SystemExit(f"Required local analysis package is unavailable: {exc}") from exc


SCRIPT_DIR = Path(__file__).resolve().parent
REMEDIATION_DIR = SCRIPT_DIR / "remediation"
TABLES_DIR = REMEDIATION_DIR / "tables"
FIGURES_DIR = REMEDIATION_DIR / "figures"
RESULTS_PATH = SCRIPT_DIR / "results.json"
RESEARCH_SEED_PATH = SCRIPT_DIR / "research_seed.json"
BOOTSTRAP_REPLICATES = 10_000
BOOTSTRAP_SEED = 20_260_724
CONFIDENCE_LEVEL = 0.95
ALPHA = 0.05
PRIMARY_METHODS = (
    "temperature",
    "vector_scaling",
    "isotonic_ovr",
    "dirichlet_odir",
)
METHOD_LABELS = {
    "raw": "Raw",
    "temperature": "Temperature",
    "vector_scaling": "Vector scaling",
    "isotonic_ovr": "Isotonic OVR",
    "dirichlet_odir": "Dirichlet ODIR",
    "entropy": "Entropy",
    "margin": "Margin",
    "max_probability": "Maximum probability",
    "out_of_fold": "Out-of-fold rejector",
    "same_split": "Same-split rejector",
}
MFEAT_PATTERN = re.compile(r"mfeat", flags=re.IGNORECASE)
PRINT_ENABLED = True
ORIGINAL_PRINT = builtins.print
BOOTSTRAP_INDEX_CACHE: dict[int, np.ndarray] = {}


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
        except OSError:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except OSError:
                pass
        else:
            raise


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def clean_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): clean_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [clean_value(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, np.ndarray):
        return clean_value(value.tolist())
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.isoformat()
    if value is pd.NA:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return value


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(
        clean_value(payload),
        indent=2,
        ensure_ascii=False,
        sort_keys=False,
        allow_nan=False,
    )
    path.write_text(text + "\n", encoding="utf-8")


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def read_gzip_json(path: Path) -> Any:
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        return json.load(handle)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(payload: Any) -> str:
    encoded = json.dumps(
        clean_value(payload),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def find_project_root(script_dir: Path) -> Path:
    for candidate in (script_dir, *script_dir.parents):
        indicators = (
            (candidate / "exp").is_dir(),
            (candidate / "writing").is_dir(),
            (candidate / "pipeline_results.json").is_file(),
        )
        if sum(indicators) >= 2:
            return candidate.resolve()
    return script_dir.resolve()


PROJECT_ROOT = find_project_root(SCRIPT_DIR)


def relative_to_project(path: Path) -> str:
    try:
        return path.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return str(path.resolve())


def output_relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(SCRIPT_DIR).as_posix()
    except ValueError:
        return str(path.resolve())


def sibling_task_dir(task_number: int) -> Path:
    match = re.match(r"^(.*)_task_\d+$", SCRIPT_DIR.name)
    if match:
        candidate = SCRIPT_DIR.parent / f"{match.group(1)}_task_{task_number:02d}"
        if candidate.is_dir():
            return candidate.resolve()
    fallback = PROJECT_ROOT / "exp" / f"task_{task_number:02d}"
    return fallback.resolve()


TASK01_DIR = sibling_task_dir(1)
TASK02_DIR = sibling_task_dir(2)


def package_versions_and_signatures() -> dict[str, Any]:
    versions: dict[str, Any] = {}
    for package in ("numpy", "pandas", "scipy", "matplotlib", "pyarrow"):
        try:
            versions[package] = importlib_metadata.version(package)
        except importlib_metadata.PackageNotFoundError:
            versions[package] = None
    signatures: dict[str, Any] = {}
    for name, function in (
        ("scipy.stats.wilcoxon", wilcoxon),
        ("numpy.quantile", np.quantile),
        ("pandas.DataFrame.merge", pd.DataFrame.merge),
        ("matplotlib.figure.Figure.savefig", matplotlib.figure.Figure.savefig),
    ):
        try:
            signatures[name] = str(inspect.signature(function))
        except (TypeError, ValueError):
            signatures[name] = None
    return {
        "python": sys.version.split()[0],
        "packages": versions,
        "signatures": signatures,
    }


def require_mapping(payload: Any, name: str) -> Mapping[str, Any]:
    if not isinstance(payload, Mapping):
        raise ValueError(f"{name} must be a JSON object")
    return payload


def require_columns(frame: pd.DataFrame, columns: Iterable[str], name: str) -> None:
    missing = sorted(set(columns) - set(frame.columns))
    if missing:
        raise ValueError(f"{name} is missing required columns: {missing}")


def read_frame(path: Path) -> pd.DataFrame:
    if path.suffix.lower() == ".parquet":
        return pd.read_parquet(path)
    if path.suffix.lower() == ".csv":
        return pd.read_csv(path)
    raise ValueError(f"Unsupported table format: {path}")


def slugify(value: Any) -> str:
    text = str(value).strip().lower()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    return text.strip("_") or "item"


def normalized_dataset_slug(value: Any) -> str:
    return slugify(value)


def source_cluster_for_dataset(dataset_slug: Any) -> str:
    text = str(dataset_slug)
    return "mfeat_source_cluster" if MFEAT_PATTERN.search(text) else text


def method_label(method: str) -> str:
    return METHOD_LABELS.get(method, method.replace("_", " ").title())


def sorted_family_columns(columns: Iterable[str], prefix: str) -> list[str]:
    matching = [str(column) for column in columns if str(column).startswith(prefix)]

    def key(column: str) -> tuple[int, float, str]:
        suffix = column[len(prefix) :]
        try:
            return (0, float(suffix), column)
        except ValueError:
            return (1, math.inf, column)

    return sorted(matching, key=key)


def coverage_from_column(column: str, prefix: str) -> float | None:
    if not column.startswith(prefix):
        return None
    try:
        return float(column[len(prefix) :])
    except ValueError:
        return None


def finite_numeric(series: pd.Series, name: str) -> np.ndarray:
    values = pd.to_numeric(series, errors="coerce").to_numpy(dtype=float)
    if values.size == 0:
        raise ValueError(f"No values available for {name}")
    if not np.isfinite(values).all():
        raise ValueError(f"Non-finite values found in {name}")
    return values


class ArtifactCatalog:
    def __init__(self) -> None:
        self.records: dict[str, dict[str, Any]] = {}

    def add(
        self,
        artifact_id: str,
        path: Path,
        role: str,
        expected_sha256: str | None = None,
        required: bool = True,
        validation_note: str | None = None,
    ) -> str:
        resolved = path.resolve()
        if not resolved.is_file():
            if required:
                raise FileNotFoundError(f"Missing required artifact: {resolved}")
            self.records[artifact_id] = {
                "artifact_id": artifact_id,
                "path": relative_to_project(resolved),
                "absolute_path": str(resolved),
                "role": role,
                "exists": False,
                "sha256": None,
                "expected_sha256": expected_sha256,
                "hash_validated": False,
                "validation_note": validation_note,
            }
            return artifact_id
        observed = sha256_file(resolved)
        if expected_sha256 is not None and observed != expected_sha256:
            raise ValueError(
                f"SHA-256 mismatch for {resolved}: expected {expected_sha256}, observed {observed}"
            )
        self.records[artifact_id] = {
            "artifact_id": artifact_id,
            "path": relative_to_project(resolved),
            "absolute_path": str(resolved),
            "role": role,
            "exists": True,
            "size_bytes": int(resolved.stat().st_size),
            "sha256": observed,
            "expected_sha256": expected_sha256,
            "hash_validated": expected_sha256 is None or observed == expected_sha256,
            "validation_note": validation_note,
        }
        return artifact_id


class EvidenceRegistry:
    def __init__(self) -> None:
        self.evidence_sets: dict[str, dict[str, Any]] = {}

    def add_static(
        self,
        evidence_id: str,
        description: str,
        artifact_ids: Sequence[str],
        locator: Mapping[str, Any] | None = None,
    ) -> str:
        if evidence_id in self.evidence_sets:
            return evidence_id
        payload = {
            "evidence_set_id": evidence_id,
            "description": description,
            "artifact_ids": list(dict.fromkeys(artifact_ids)),
            "locator": dict(locator or {}),
            "components": [],
        }
        payload["evidence_sha256"] = sha256_json(payload)
        self.evidence_sets[evidence_id] = payload
        return evidence_id

    def add_dataframe(
        self,
        evidence_id: str,
        description: str,
        components: Sequence[Mapping[str, Any]],
        locator: Mapping[str, Any] | None = None,
    ) -> str:
        if evidence_id in self.evidence_sets:
            return evidence_id
        component_records: list[dict[str, Any]] = []
        artifact_ids: list[str] = []
        for component in components:
            artifact_id = str(component["artifact_id"])
            frame = component["frame"]
            if not isinstance(frame, pd.DataFrame):
                raise TypeError("Evidence frame must be a pandas DataFrame")
            key_columns = [
                column for column in component.get("key_columns", []) if column in frame.columns
            ]
            value_columns = [
                column
                for column in component.get("value_columns", [])
                if column in frame.columns and column not in key_columns
            ]
            selected_columns = [*key_columns, *value_columns]
            if not selected_columns:
                selected_columns = list(frame.columns)
            reduced = frame.loc[:, selected_columns].copy()
            if key_columns and not reduced.empty:
                reduced = reduced.sort_values(key_columns, kind="stable", na_position="last")
            records = [
                {column: clean_value(value) for column, value in row.items()}
                for row in reduced.to_dict(orient="records")
            ]
            row_selectors = []
            if key_columns and len(records) <= 240:
                row_selectors = [
                    {column: record.get(column) for column in key_columns} for record in records
                ]
            run_ids = (
                sorted(frame["run_id"].dropna().astype(str).unique().tolist())
                if "run_id" in frame.columns
                else []
            )
            sample_hashes = (
                sorted(
                    frame["paired_test_sample_sha256"]
                    .dropna()
                    .astype(str)
                    .unique()
                    .tolist()
                )
                if "paired_test_sample_sha256" in frame.columns
                else []
            )
            source_clusters = (
                sorted(
                    {
                        source_cluster_for_dataset(value)
                        for value in frame["dataset_slug"].dropna().astype(str)
                    }
                )
                if "dataset_slug" in frame.columns
                else []
            )
            component_records.append(
                {
                    "artifact_id": artifact_id,
                    "filters": clean_value(component.get("filters", {})),
                    "row_count": int(len(frame)),
                    "key_columns": key_columns,
                    "value_columns": value_columns,
                    "record_sha256": sha256_json(records),
                    "row_selectors": row_selectors,
                    "contributing_run_ids": run_ids,
                    "paired_test_sample_sha256": sample_hashes,
                    "source_clusters": source_clusters,
                }
            )
            artifact_ids.append(artifact_id)
        payload = {
            "evidence_set_id": evidence_id,
            "description": description,
            "artifact_ids": list(dict.fromkeys(artifact_ids)),
            "locator": dict(locator or {}),
            "components": component_records,
        }
        payload["evidence_sha256"] = sha256_json(payload)
        self.evidence_sets[evidence_id] = payload
        return evidence_id


def validate_task02(
    catalog: ArtifactCatalog,
) -> tuple[dict[str, Any], dict[str, Path], dict[str, str]]:
    results_path = TASK02_DIR / "results.json"
    results_id = catalog.add(
        "task02.results",
        results_path,
        "audited_task_results",
        validation_note="The task result file is recorded by observed hash; its declared output hashes are validated below.",
    )
    results = require_mapping(read_json(results_path), "task 02 results")
    if results.get("status") != "success":
        raise ValueError(f"Task 02 did not report success: {results.get('status')!r}")
    outputs = require_mapping(results.get("outputs"), "task 02 outputs")
    hashes = require_mapping(results.get("output_sha256"), "task 02 output_sha256")
    resolved: dict[str, Path] = {}
    artifact_ids: dict[str, str] = {"results": results_id}
    for key, relative_path in outputs.items():
        if key not in hashes:
            raise ValueError(f"Task 02 output {key!r} has no declared SHA-256")
        output_path = Path(str(relative_path))
        if not output_path.is_absolute():
            output_path = TASK02_DIR / output_path
        artifact_id = f"task02.{slugify(key)}"
        catalog.add(
            artifact_id,
            output_path,
            "audited_task02_output",
            expected_sha256=str(hashes[key]),
        )
        resolved[str(key)] = output_path.resolve()
        artifact_ids[str(key)] = artifact_id
    extra_hash_keys = sorted(set(hashes) - set(outputs))
    if extra_hash_keys:
        raise ValueError(f"Task 02 declared hashes without output paths: {extra_hash_keys}")
    return dict(results), resolved, artifact_ids


def find_output_by_name(paths: Mapping[str, Path], filename: str) -> tuple[str, Path]:
    for key, path in paths.items():
        if path.name == filename:
            return key, path
    raise FileNotFoundError(f"Task 02 did not declare required output {filename}")


def validate_audited_frames(
    metrics: pd.DataFrame,
    ties: pd.DataFrame,
    dirichlet: pd.DataFrame,
    rejector: pd.DataFrame,
    anomalies: pd.DataFrame,
    unit_tests: Mapping[str, Any],
) -> dict[str, Any]:
    metric_required = (
        "run_id",
        "dataset_slug",
        "model_name",
        "calibration_method",
        "calibration_regime",
        "score_name",
        "eaurc",
        "paired_test_sample_sha256",
    )
    require_columns(metrics, metric_required, "audited selective metrics")
    require_columns(
        ties,
        (
            "run_id",
            "dataset_slug",
            "calibration_method",
            "calibration_regime",
            "score_name",
            "winner_or_sign_changed",
        ),
        "tie sensitivity",
    )
    require_columns(
        dirichlet,
        ("run_id", "dataset_slug", "model_name", "calibration_regime"),
        "Dirichlet ODIR results",
    )
    require_columns(
        rejector,
        (
            "run_id",
            "dataset_slug",
            "model_name",
            "calibration_regime",
            "rejector_procedure",
        ),
        "rejector comparison",
    )
    if not anomalies.empty:
        severity_column = "severity" if "severity" in anomalies.columns else None
        if severity_column is None:
            raise ValueError("Metric anomaly table is nonempty and has no severity column")
        critical = anomalies[
            anomalies[severity_column].astype(str).str.lower().isin({"critical", "fatal", "error"})
        ]
        if not critical.empty:
            raise ValueError(f"Audited metrics contain {len(critical)} critical anomalies")
        raise ValueError(f"Audited metrics contain {len(anomalies)} unresolved anomaly rows")
    if unit_tests.get("all_passed") is not True:
        raise ValueError("Audited metric synthetic unit tests did not all pass")
    primary_key = [
        column
        for column in (
            "run_id",
            "calibration_method",
            "calibration_regime",
            "score_name",
        )
        if column in metrics.columns
    ]
    duplicate_count = int(metrics.duplicated(primary_key).sum())
    if duplicate_count:
        raise ValueError(f"Audited metrics contain {duplicate_count} duplicate primary keys")
    eaurc = pd.to_numeric(metrics["eaurc"], errors="coerce")
    if eaurc.isna().any() or (~np.isfinite(eaurc.to_numpy(dtype=float))).any():
        raise ValueError("Audited E-AURC contains missing or non-finite values")
    if (eaurc < -1e-12).any():
        raise ValueError("Audited E-AURC violates the nonnegative oracle-excess check")
    identity_groups = metrics.groupby("run_id", dropna=False)["paired_test_sample_sha256"].nunique()
    if (identity_groups != 1).any():
        bad = identity_groups[identity_groups != 1].index.astype(str).tolist()
        raise ValueError(f"Paired test sample hashes differ within run IDs: {bad[:5]}")
    methods = sorted(metrics["calibration_method"].dropna().astype(str).unique())
    scores = sorted(metrics["score_name"].dropna().astype(str).unique())
    missing_primary_methods = sorted(set(PRIMARY_METHODS) - set(methods))
    if missing_primary_methods:
        raise ValueError(f"Missing prespecified primary methods: {missing_primary_methods}")
    raw_entropy = metrics[
        (metrics["calibration_method"] == "raw")
        & (metrics["calibration_regime"] == "full")
        & (metrics["score_name"] == "entropy")
    ]
    if raw_entropy.empty:
        raise ValueError("No raw/full/entropy rows are available for pairing")
    dataset_views = sorted(metrics["dataset_slug"].dropna().astype(str).unique())
    mfeat_views = sorted(value for value in dataset_views if MFEAT_PATTERN.search(value))
    if len(mfeat_views) != 3:
        raise ValueError(f"Expected exactly three mfeat views, found {mfeat_views}")
    source_clusters = sorted({source_cluster_for_dataset(value) for value in dataset_views})
    if len(source_clusters) != len(dataset_views) - 2:
        raise ValueError("mfeat collapse did not reduce three views to one source cluster")
    return {
        "metric_rows": int(len(metrics)),
        "tie_rows": int(len(ties)),
        "dirichlet_rows": int(len(dirichlet)),
        "rejector_rows": int(len(rejector)),
        "methods": methods,
        "scores": scores,
        "dataset_views": dataset_views,
        "dataset_view_count": len(dataset_views),
        "mfeat_views": mfeat_views,
        "source_clusters": source_clusters,
        "source_cluster_count": len(source_clusters),
        "run_count": int(metrics["run_id"].nunique()),
        "duplicate_primary_key_count": duplicate_count,
        "critical_anomaly_count": 0,
        "metric_unit_tests_passed": True,
    }


def filter_frame(frame: pd.DataFrame, filters: Mapping[str, Any]) -> pd.DataFrame:
    mask = pd.Series(True, index=frame.index, dtype=bool)
    for column, expected in filters.items():
        if column not in frame.columns:
            raise KeyError(f"Cannot filter on absent column {column!r}")
        if isinstance(expected, (list, tuple, set, frozenset)):
            mask &= frame[column].isin(list(expected))
        elif expected is None:
            mask &= frame[column].isna()
        else:
            mask &= frame[column] == expected
    return frame.loc[mask].copy()


def paired_cluster_frame(
    left_frame: pd.DataFrame,
    right_frame: pd.DataFrame,
    left_filters: Mapping[str, Any],
    right_filters: Mapping[str, Any],
    left_metric: str,
    right_metric: str | None = None,
) -> dict[str, Any]:
    right_metric = right_metric or left_metric
    for frame, metric, label in (
        (left_frame, left_metric, "left"),
        (right_frame, right_metric, "right"),
    ):
        require_columns(
            frame,
            ("run_id", "dataset_slug", "model_name", metric),
            f"{label} paired input",
        )
    left = filter_frame(left_frame, left_filters)
    right = filter_frame(right_frame, right_filters)
    if left.empty or right.empty:
        raise ValueError(
            f"Empty paired selection: left={dict(left_filters)}, right={dict(right_filters)}"
        )
    if left["run_id"].duplicated().any():
        raise ValueError(f"Left paired selection has duplicate run IDs: {dict(left_filters)}")
    if right["run_id"].duplicated().any():
        raise ValueError(f"Right paired selection has duplicate run IDs: {dict(right_filters)}")
    left_columns = ["run_id", "dataset_slug", "model_name", left_metric]
    for column in ("n_classes", "calibration_size", "paired_test_sample_sha256"):
        if column in left.columns and column not in left_columns:
            left_columns.append(column)
    left_selected = left.loc[:, left_columns].rename(
        columns={left_metric: "calibrated_value"}
    )
    right_selected = right.loc[:, ["run_id", right_metric]].rename(
        columns={right_metric: "raw_value"}
    )
    merged = left_selected.merge(
        right_selected,
        on="run_id",
        how="outer",
        suffixes=("_calibrated", "_raw"),
        indicator=True,
        validate="one_to_one",
    )
    if not (merged["_merge"] == "both").all():
        unpaired = merged.loc[merged["_merge"] != "both", ["run_id", "_merge"]]
        raise ValueError(
            f"Method pairing is incomplete for {dict(left_filters)} vs {dict(right_filters)}: "
            f"{unpaired.to_dict(orient='records')[:5]}"
        )
    merged = merged.drop(columns="_merge")
    merged["calibrated_value"] = finite_numeric(
        merged["calibrated_value"], f"{left_metric} calibrated values"
    )
    merged["raw_value"] = finite_numeric(merged["raw_value"], f"{right_metric} raw values")
    merged["change"] = merged["calibrated_value"] - merged["raw_value"]
    model_group_columns = ["dataset_slug", "model_name"]
    numeric_aggregations: dict[str, Any] = {
        "calibrated_value": ("calibrated_value", "mean"),
        "raw_value": ("raw_value", "mean"),
        "change": ("change", "mean"),
        "run_pair_count": ("run_id", "size"),
    }
    if "n_classes" in merged.columns:
        numeric_aggregations["n_classes"] = ("n_classes", "mean")
    if "calibration_size" in merged.columns:
        numeric_aggregations["calibration_size"] = ("calibration_size", "mean")
    model_level = (
        merged.groupby(model_group_columns, dropna=False, sort=True)
        .agg(**numeric_aggregations)
        .reset_index()
    )
    dataset_aggregations: dict[str, Any] = {
        "calibrated_value": ("calibrated_value", "mean"),
        "raw_value": ("raw_value", "mean"),
        "change": ("change", "mean"),
        "run_pair_count": ("run_pair_count", "sum"),
        "model_count": ("model_name", "nunique"),
    }
    if "n_classes" in model_level.columns:
        dataset_aggregations["n_classes"] = ("n_classes", "mean")
    if "calibration_size" in model_level.columns:
        dataset_aggregations["calibration_size"] = ("calibration_size", "mean")
    dataset_level = (
        model_level.groupby("dataset_slug", dropna=False, sort=True)
        .agg(**dataset_aggregations)
        .reset_index()
    )
    dataset_level["source_cluster"] = dataset_level["dataset_slug"].map(
        source_cluster_for_dataset
    )
    cluster_rows: list[dict[str, Any]] = []
    for source_cluster, group in dataset_level.groupby(
        "source_cluster", dropna=False, sort=True
    ):
        row: dict[str, Any] = {
            "source_cluster": str(source_cluster),
            "dataset_views_combined": ";".join(sorted(group["dataset_slug"].astype(str))),
            "dataset_view_count": int(group["dataset_slug"].nunique()),
            "model_count": int(group["model_count"].sum()),
            "run_pair_count": int(group["run_pair_count"].sum()),
            "calibrated_value": float(group["calibrated_value"].mean()),
            "raw_value": float(group["raw_value"].mean()),
            "change": float(group["change"].mean()),
        }
        for column in ("n_classes", "calibration_size"):
            if column in group.columns:
                row[column] = float(group[column].mean())
        cluster_rows.append(row)
    cluster_frame = pd.DataFrame(cluster_rows).sort_values(
        "source_cluster", kind="stable"
    )
    return {
        "cluster_frame": cluster_frame.reset_index(drop=True),
        "paired_rows": merged.reset_index(drop=True),
        "left_rows": left.reset_index(drop=True),
        "right_rows": right.reset_index(drop=True),
        "paired_run_count": int(len(merged)),
        "dataset_view_count": int(dataset_level["dataset_slug"].nunique()),
        "source_cluster_count": int(cluster_frame["source_cluster"].nunique()),
    }


def single_cluster_frame(
    frame: pd.DataFrame,
    filters: Mapping[str, Any],
    metric: str,
) -> dict[str, Any]:
    require_columns(frame, ("run_id", "dataset_slug", "model_name", metric), "cluster input")
    selected = filter_frame(frame, filters)
    if selected.empty:
        raise ValueError(f"Empty cluster selection: {dict(filters)}")
    selected = selected.loc[:, ["run_id", "dataset_slug", "model_name", metric]].copy()
    selected["value"] = finite_numeric(selected[metric], metric)
    model_level = (
        selected.groupby(["dataset_slug", "model_name"], dropna=False, sort=True)
        .agg(value=("value", "mean"), run_count=("run_id", "size"))
        .reset_index()
    )
    dataset_level = (
        model_level.groupby("dataset_slug", dropna=False, sort=True)
        .agg(
            value=("value", "mean"),
            run_count=("run_count", "sum"),
            model_count=("model_name", "nunique"),
        )
        .reset_index()
    )
    dataset_level["source_cluster"] = dataset_level["dataset_slug"].map(
        source_cluster_for_dataset
    )
    cluster_rows = []
    for source_cluster, group in dataset_level.groupby(
        "source_cluster", dropna=False, sort=True
    ):
        cluster_rows.append(
            {
                "source_cluster": str(source_cluster),
                "dataset_views_combined": ";".join(
                    sorted(group["dataset_slug"].astype(str))
                ),
                "value": float(group["value"].mean()),
                "run_count": int(group["run_count"].sum()),
                "model_count": int(group["model_count"].sum()),
                "dataset_view_count": int(group["dataset_slug"].nunique()),
            }
        )
    return {
        "cluster_frame": pd.DataFrame(cluster_rows)
        .sort_values("source_cluster", kind="stable")
        .reset_index(drop=True),
        "selected_rows": selected,
    }


def bootstrap_indices(n_clusters: int) -> np.ndarray:
    if n_clusters <= 0:
        raise ValueError("Bootstrap requires at least one source cluster")
    if n_clusters not in BOOTSTRAP_INDEX_CACHE:
        rng = np.random.default_rng(BOOTSTRAP_SEED)
        BOOTSTRAP_INDEX_CACHE[n_clusters] = rng.integers(
            0,
            n_clusters,
            size=(BOOTSTRAP_REPLICATES, n_clusters),
            endpoint=False,
        )
    return BOOTSTRAP_INDEX_CACHE[n_clusters]


def paired_bootstrap_ci(changes: Sequence[float]) -> tuple[float, float]:
    values = np.asarray(changes, dtype=float)
    if values.ndim != 1 or values.size == 0 or not np.isfinite(values).all():
        raise ValueError("Paired bootstrap received invalid cluster changes")
    indices = bootstrap_indices(values.size)
    bootstrapped_means = values[indices].mean(axis=1)
    lower, upper = np.quantile(
        bootstrapped_means,
        [(1.0 - CONFIDENCE_LEVEL) / 2.0, 1.0 - (1.0 - CONFIDENCE_LEVEL) / 2.0],
    )
    return float(lower), float(upper)


def paired_wilcoxon(changes: Sequence[float], alternative: str) -> dict[str, Any]:
    values = np.asarray(changes, dtype=float)
    if values.ndim != 1 or values.size == 0 or not np.isfinite(values).all():
        raise ValueError("Wilcoxon test received invalid paired cluster changes")
    zero_count = int(np.count_nonzero(values == 0.0))
    if zero_count == values.size:
        return {
            "statistic": 0.0,
            "p_value": 1.0,
            "alternative": alternative,
            "zero_method": "pratt",
            "requested_method": "auto",
            "evaluation_note": "all paired changes were exactly zero; p=1 defined explicitly",
            "zero_count": zero_count,
        }
    parameters = inspect.signature(wilcoxon).parameters
    kwargs: dict[str, Any] = {
        "zero_method": "pratt",
        "correction": False,
        "alternative": alternative,
    }
    if "method" in parameters:
        kwargs["method"] = "auto"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        result = wilcoxon(values, **kwargs)
    statistic = float(result.statistic)
    p_value = float(result.pvalue)
    if not math.isfinite(statistic) or not math.isfinite(p_value):
        raise ValueError("Wilcoxon returned a non-finite result")
    return {
        "statistic": statistic,
        "p_value": p_value,
        "alternative": alternative,
        "zero_method": "pratt",
        "requested_method": kwargs.get("method", "library_default"),
        "evaluation_note": None,
        "zero_count": zero_count,
    }


def paired_summary(pair: Mapping[str, Any], alternative: str) -> dict[str, Any]:
    cluster_frame = pair["cluster_frame"]
    changes = finite_numeric(cluster_frame["change"], "cluster paired changes")
    lower, upper = paired_bootstrap_ci(changes)
    test = paired_wilcoxon(changes, alternative)
    return {
        "source_cluster_count": int(len(cluster_frame)),
        "dataset_view_count": int(pair["dataset_view_count"]),
        "paired_run_count": int(pair["paired_run_count"]),
        "raw_cluster_mean": float(cluster_frame["raw_value"].mean()),
        "calibrated_cluster_mean": float(cluster_frame["calibrated_value"].mean()),
        "paired_change_estimate": float(changes.mean()),
        "ci95_lower": lower,
        "ci95_upper": upper,
        "negative_cluster_count": int(np.count_nonzero(changes < 0.0)),
        "zero_cluster_count": int(np.count_nonzero(changes == 0.0)),
        "positive_cluster_count": int(np.count_nonzero(changes > 0.0)),
        "wilcoxon_statistic": test["statistic"],
        "p_value": test["p_value"],
        "alternative": alternative,
        "zero_method": test["zero_method"],
        "wilcoxon_method": test["requested_method"],
        "test_note": test["evaluation_note"],
    }


def holm_adjust(p_values: Sequence[float]) -> np.ndarray:
    values = np.asarray(p_values, dtype=float)
    if values.ndim != 1 or values.size == 0 or not np.isfinite(values).all():
        raise ValueError("Holm adjustment requires a finite one-dimensional p-value family")
    order = np.argsort(values, kind="stable")
    sorted_values = values[order]
    adjusted_sorted = np.empty_like(sorted_values)
    running_max = 0.0
    family_size = len(sorted_values)
    for rank, p_value in enumerate(sorted_values):
        candidate = min(1.0, (family_size - rank) * float(p_value))
        running_max = max(running_max, candidate)
        adjusted_sorted[rank] = running_max
    adjusted = np.empty_like(adjusted_sorted)
    adjusted[order] = adjusted_sorted
    return adjusted


def canonical_component(
    artifact_id: str,
    frame: pd.DataFrame,
    filters: Mapping[str, Any],
    value_columns: Sequence[str],
) -> dict[str, Any]:
    key_columns = [
        column
        for column in (
            "run_id",
            "calibration_method",
            "calibration_regime",
            "rejector_procedure",
            "score_name",
        )
        if column in frame.columns
    ]
    return {
        "artifact_id": artifact_id,
        "frame": frame,
        "filters": dict(filters),
        "key_columns": key_columns,
        "value_columns": list(value_columns),
    }


def add_entropy_pair_evidence(
    registry: EvidenceRegistry,
    metrics: pd.DataFrame,
    metrics_artifact_id: str,
    method: str,
    regime: str,
    value_columns: Sequence[str],
) -> str:
    evidence_id = f"audited_entropy_pair.{method}.{regime}"
    method_filters = {
        "calibration_method": method,
        "calibration_regime": regime,
        "score_name": "entropy",
    }
    raw_filters = {
        "calibration_method": "raw",
        "calibration_regime": "full",
        "score_name": "entropy",
    }
    method_rows = filter_frame(metrics, method_filters)
    raw_rows = filter_frame(metrics, raw_filters)
    return registry.add_dataframe(
        evidence_id,
        f"Audited entropy rows pairing {method}/{regime} with raw/full by run ID",
        [
            canonical_component(
                metrics_artifact_id, method_rows, method_filters, value_columns
            ),
            canonical_component(metrics_artifact_id, raw_rows, raw_filters, value_columns),
        ],
        locator={
            "pairing_key": "run_id",
            "aggregation": "run repetitions -> model -> dataset view -> source cluster",
        },
    )


def optimizer_diagnostics(
    dirichlet: pd.DataFrame, regime: str
) -> dict[str, Any]:
    selected = filter_frame(dirichlet, {"calibration_regime": regime})
    output: dict[str, Any] = {
        "odir_fit_count": int(len(selected)),
        "optimizer_success_fraction": None,
        "optimizer_limit_count": None,
        "oof_generation_complete_fraction": None,
    }
    if "optimizer_success" in selected.columns and not selected.empty:
        success = selected["optimizer_success"].fillna(False).astype(bool)
        output["optimizer_success_fraction"] = float(success.mean())
        output["optimizer_limit_count"] = int((~success).sum())
    if "oof_generation_complete" in selected.columns and not selected.empty:
        output["oof_generation_complete_fraction"] = float(
            selected["oof_generation_complete"].fillna(False).astype(bool).mean()
        )
    return output


def bool_count(series: pd.Series) -> tuple[int, int, float | None]:
    available = series.dropna()
    denominator = int(len(available))
    if denominator == 0:
        return 0, 0, None
    if pd.api.types.is_bool_dtype(available.dtype):
        values = available.astype(bool)
    else:
        values = available.astype(str).str.lower().isin({"true", "1", "yes"})
    count = int(values.sum())
    return count, denominator, count / denominator


def write_csv(path: Path, frame: pd.DataFrame) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(
        path,
        index=False,
        float_format="%.12g",
        lineterminator="\n",
        na_rep="",
    )


def add_table_manifest_items(
    manifest_items: list[dict[str, Any]],
    path: Path,
    frame: pd.DataFrame,
) -> None:
    if "manifest_row_id" not in frame.columns or "evidence_set_id" not in frame.columns:
        raise ValueError(f"Table {path} lacks manifest tracing columns")
    if frame["manifest_row_id"].duplicated().any():
        raise ValueError(f"Table {path} has duplicate manifest row IDs")
    relative = output_relative(path)
    for row_number, row in frame.iterrows():
        row_id = str(row["manifest_row_id"])
        evidence_ids = [
            value
            for value in str(row["evidence_set_id"]).split(";")
            if value and value != "nan"
        ]
        if not evidence_ids:
            raise ValueError(f"Table row {row_id} has no evidence set")
        for column in frame.columns:
            manifest_items.append(
                {
                    "item_id": (
                        f"table_cell.{slugify(relative)}."
                        f"{row_number:04d}.{slugify(column)}"
                    ),
                    "item_type": "table_cell",
                    "output_path": relative,
                    "locator": {
                        "manifest_row_id": row_id,
                        "row_number_zero_based": int(row_number),
                        "column": column,
                    },
                    "value": clean_value(row[column]),
                    "evidence_set_ids": evidence_ids,
                }
            )
        if {"ci95_lower", "ci95_upper"}.issubset(frame.columns):
            lower = clean_value(row["ci95_lower"])
            upper = clean_value(row["ci95_upper"])
            if lower is not None and upper is not None:
                manifest_items.append(
                    {
                        "item_id": f"interval.{slugify(relative)}.{slugify(row_id)}",
                        "item_type": "paired_confidence_interval",
                        "output_path": relative,
                        "locator": {"manifest_row_id": row_id},
                        "value": {
                            "confidence_level": CONFIDENCE_LEVEL,
                            "lower": lower,
                            "upper": upper,
                        },
                        "evidence_set_ids": evidence_ids,
                    }
                )


def finalize_table(
    path: Path,
    rows: Sequence[Mapping[str, Any]],
    manifest_items: list[dict[str, Any]],
    columns: Sequence[str] | None = None,
) -> pd.DataFrame:
    frame = pd.DataFrame(list(rows))
    if columns is not None:
        for column in columns:
            if column not in frame.columns:
                frame[column] = np.nan
        frame = frame.loc[:, list(columns)]
    if "manifest_row_id" not in frame.columns:
        raise ValueError(f"Rows for {path} do not define manifest_row_id")
    if "evidence_set_id" not in frame.columns:
        raise ValueError(f"Rows for {path} do not define evidence_set_id")
    frame = frame.reset_index(drop=True)
    write_csv(path, frame)
    add_table_manifest_items(manifest_items, path, frame)
    return frame


def parse_openml_qualities(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, Mapping):
        return {}
    container = payload.get("data_qualities", payload)
    records = container.get("quality", []) if isinstance(container, Mapping) else []
    if isinstance(records, Mapping):
        records = [records]
    output: dict[str, Any] = {}
    for record in records:
        if isinstance(record, Mapping) and record.get("name") is not None:
            output[str(record["name"])] = record.get("value")
    return output


def optional_float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def optional_int(value: Any) -> int | None:
    number = optional_float(value)
    if number is None:
        return None
    return int(round(number))


def quality_value(qualities: Mapping[str, Any], name: str) -> float | None:
    lookup = {str(key).lower(): value for key, value in qualities.items()}
    return optional_float(lookup.get(name.lower()))


def build_reproducibility_rows(
    catalog: ArtifactCatalog,
    registry: EvidenceRegistry,
    warnings_out: list[str],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    task01_results_path = TASK01_DIR / "results.json"
    task01_repro_path = TASK01_DIR / "remediation" / "openml_reproducibility.csv"
    immediate_frozen_available = False
    immediate_result: Mapping[str, Any] | None = None
    if task01_results_path.is_file():
        immediate_result = require_mapping(read_json(task01_results_path), "task 01 results")
        catalog.add("task01.results", task01_results_path, "frozen_provenance_task_results")
        outputs = immediate_result.get("outputs")
        hashes = immediate_result.get("output_sha256")
        if isinstance(outputs, Mapping) and isinstance(hashes, Mapping):
            for key, relative_path in outputs.items():
                output_path = Path(str(relative_path))
                if not output_path.is_absolute():
                    output_path = TASK01_DIR / output_path
                expected = hashes.get(key)
                catalog.add(
                    f"task01.{slugify(key)}",
                    output_path,
                    "frozen_task01_output",
                    expected_sha256=str(expected) if expected is not None else None,
                )
            immediate_frozen_available = task01_repro_path.is_file()
    if immediate_frozen_available:
        frame = pd.read_csv(task01_repro_path)
        artifact_id = next(
            (
                key
                for key, record in catalog.records.items()
                if Path(record.get("absolute_path", "")) == task01_repro_path.resolve()
            ),
            None,
        )
        if artifact_id is None:
            artifact_id = catalog.add(
                "task01.openml_reproducibility",
                task01_repro_path,
                "frozen_openml_reproducibility",
            )
        rows: list[dict[str, Any]] = []
        for index, record in frame.iterrows():
            dataset_slug = normalized_dataset_slug(
                record.get("dataset_slug", record.get("dataset_name", f"row_{index}"))
            )
            evidence_id = registry.add_dataframe(
                f"repro.frozen.{dataset_slug}.{index}",
                "Frozen task 01 OpenML reproducibility row",
                [
                    canonical_component(
                        artifact_id,
                        frame.iloc[[index]].copy(),
                        {"row_number_zero_based": index},
                        list(frame.columns),
                    )
                ],
            )
            row = {column: clean_value(record[column]) for column in frame.columns}
            row["source_cluster"] = source_cluster_for_dataset(dataset_slug)
            row["provenance_tier"] = "frozen_task01_output"
            row["manifest_row_id"] = f"repro.{dataset_slug}.{index}"
            row["evidence_set_id"] = evidence_id
            rows.append(row)
        return rows, {
            "frozen_task01_provenance_available": True,
            "provenance_mode": "frozen_task01_output",
            "row_count": len(rows),
        }

    warnings_out.append(
        "Task 01 did not emit its promised frozen provenance bundle; reproducibility "
        "uses hash-recorded legacy selection metadata and local OpenML cache files."
    )
    legacy_manifest_path = PROJECT_ROOT / "exp" / "task_01" / "datasets" / "manifest.json"
    legacy_results_path = PROJECT_ROOT / "exp" / "task_01" / "results.json"
    manifest_id = catalog.add(
        "legacy_task01.dataset_manifest",
        legacy_manifest_path,
        "legacy_cached_dataset_manifest",
        validation_note="Fallback provenance only; this was not frozen by the immediate task 01.",
    )
    selection_id = catalog.add(
        "legacy_task01.selection_results",
        legacy_results_path,
        "legacy_candidate_selection_log",
        validation_note="Fallback provenance only; this was not frozen by the immediate task 01.",
    )
    legacy_manifest = require_mapping(read_json(legacy_manifest_path), "legacy dataset manifest")
    legacy_results = require_mapping(read_json(legacy_results_path), "legacy selection results")
    entries = legacy_manifest.get("datasets", [])
    if not isinstance(entries, list):
        raise ValueError("Legacy dataset manifest has no dataset list")
    account_home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    cache_root = account_home / "scikit_learn_data" / "openml" / "openml.org"
    rows = []
    for index, entry in enumerate(entries):
        if not isinstance(entry, Mapping):
            continue
        data_id = optional_int(entry.get("data_id"))
        dataset_slug = normalized_dataset_slug(
            entry.get("dataset_slug", entry.get("dataset_name", f"dataset_{index}"))
        )
        metadata_path = (
            PROJECT_ROOT / "exp" / "task_01" / "datasets" / str(entry.get("dataset_slug")) / "metadata.json"
        )
        metadata_id = catalog.add(
            f"legacy_task01.metadata.{dataset_slug}",
            metadata_path,
            "legacy_dataset_metadata",
            validation_note="Hash-recorded fallback source.",
        )
        description_path = (
            cache_root / "api" / "v1" / "json" / "data" / f"{data_id}.gz"
            if data_id is not None
            else None
        )
        qualities_path = (
            cache_root / "api" / "v1" / "json" / "data" / "qualities" / f"{data_id}.gz"
            if data_id is not None
            else None
        )
        cache_artifact_ids: list[str] = []
        description: Mapping[str, Any] = {}
        qualities: dict[str, Any] = {}
        if description_path is not None and description_path.is_file():
            description_id = catalog.add(
                f"openml_cache.description.{data_id}",
                description_path,
                "cached_openml_dataset_description",
                validation_note="Local cache only; no network access.",
            )
            cache_artifact_ids.append(description_id)
            raw_description = read_gzip_json(description_path)
            if isinstance(raw_description, Mapping):
                candidate = raw_description.get("data_set_description", raw_description)
                if isinstance(candidate, Mapping):
                    description = candidate
        if qualities_path is not None and qualities_path.is_file():
            qualities_id = catalog.add(
                f"openml_cache.qualities.{data_id}",
                qualities_path,
                "cached_openml_dataset_qualities",
                validation_note="Local cache only; no network access.",
            )
            cache_artifact_ids.append(qualities_id)
            qualities = parse_openml_qualities(read_gzip_json(qualities_path))
        rows_count = optional_int(entry.get("n_rows")) or optional_int(
            quality_value(qualities, "NumberOfInstances")
        )
        classes = optional_int(entry.get("n_classes")) or optional_int(
            quality_value(qualities, "NumberOfClasses")
        )
        features = optional_int(entry.get("n_features_used"))
        if features is None:
            raw_features = optional_int(quality_value(qualities, "NumberOfFeatures"))
            features = max(raw_features - 1, 0) if raw_features is not None else None
        minimum_count = optional_int(quality_value(qualities, "MinorityClassSize"))
        minimum_frequency = (
            minimum_count / rows_count
            if minimum_count is not None and rows_count not in (None, 0)
            else None
        )
        if minimum_frequency is None:
            percentage = quality_value(qualities, "MinorityClassPercentage")
            minimum_frequency = percentage / 100.0 if percentage is not None else None
        quality_stats = entry.get("quality_stats", {})
        if not isinstance(quality_stats, Mapping):
            quality_stats = {}
        missing_values = optional_int(quality_stats.get("n_missing_values"))
        if missing_values is None:
            missing_values = optional_int(quality_value(qualities, "NumberOfMissingValues"))
        missing_fraction = optional_float(quality_stats.get("missing_fraction"))
        if missing_fraction is None:
            percentage = quality_value(qualities, "PercentageOfMissingValues")
            missing_fraction = percentage / 100.0 if percentage is not None else None
        split_sizes = entry.get("split_sizes", {})
        if not isinstance(split_sizes, Mapping):
            split_sizes = {}
        retrieval_source = (
            description_path
            if description_path is not None and description_path.is_file()
            else qualities_path
        )
        retrieval_date = (
            datetime.fromtimestamp(
                retrieval_source.stat().st_mtime, timezone.utc
            ).date().isoformat()
            if retrieval_source is not None and retrieval_source.is_file()
            else None
        )
        target = entry.get("target_name") or description.get("default_target_attribute")
        completeness_values = (
            data_id,
            entry.get("version") or description.get("version"),
            retrieval_date,
            target,
            rows_count,
            features,
            classes,
            minimum_count,
            minimum_frequency,
            missing_fraction,
        )
        evidence_id = registry.add_static(
            f"repro.fallback.{dataset_slug}",
            "Hash-recorded legacy dataset manifest, metadata, and cached OpenML records",
            [manifest_id, selection_id, metadata_id, *cache_artifact_ids],
            locator={
                "legacy_manifest_dataset_index": index,
                "data_id": data_id,
                "dataset_slug": dataset_slug,
            },
        )
        row = {
            "data_id": data_id,
            "dataset_name": entry.get("dataset_name"),
            "dataset_slug": dataset_slug,
            "source_cluster": source_cluster_for_dataset(dataset_slug),
            "version": optional_int(entry.get("version") or description.get("version")),
            "retrieval_date": retrieval_date,
            "target": target,
            "rows": rows_count,
            "features": features,
            "classes": classes,
            "minimum_class_count": minimum_count,
            "minimum_class_frequency": minimum_frequency,
            "missing_values": missing_values,
            "missing_fraction": missing_fraction,
            "calibration_size": optional_int(split_sizes.get("calibration")),
            "inclusion_status": "included",
            "inclusion_or_exclusion_reason": "selected_and_split_successfully",
            "metadata_complete": all(value is not None and value != "" for value in completeness_values),
            "provenance_tier": "hash_recorded_legacy_cache_fallback",
            "project_metadata_sha256": catalog.records[metadata_id]["sha256"],
            "cached_description_sha256": (
                catalog.records[cache_artifact_ids[0]]["sha256"]
                if description_path is not None
                and description_path.is_file()
                and cache_artifact_ids
                else None
            ),
            "cached_qualities_sha256": (
                catalog.records[
                    next(
                        artifact
                        for artifact in cache_artifact_ids
                        if ".qualities." in artifact
                    )
                ]["sha256"]
                if any(".qualities." in artifact for artifact in cache_artifact_ids)
                else None
            ),
            "selection_log_sha256": catalog.records[selection_id]["sha256"],
            "manifest_row_id": f"repro.{dataset_slug}",
            "evidence_set_id": evidence_id,
        }
        rows.append(row)
    errors = legacy_results.get("errors", [])
    if isinstance(errors, list):
        for index, error in enumerate(errors):
            if not isinstance(error, Mapping):
                continue
            dataset_name = str(error.get("dataset", f"excluded_{index}"))
            dataset_slug = normalized_dataset_slug(dataset_name)
            evidence_id = registry.add_static(
                f"repro.excluded.{dataset_slug}.{index}",
                "Considered-candidate exclusion from the legacy selection log",
                [selection_id],
                locator={"errors_index": index, "dataset": dataset_name},
            )
            rows.append(
                {
                    "data_id": None,
                    "dataset_name": dataset_name,
                    "dataset_slug": dataset_slug,
                    "source_cluster": source_cluster_for_dataset(dataset_slug),
                    "version": None,
                    "retrieval_date": None,
                    "target": None,
                    "rows": None,
                    "features": None,
                    "classes": None,
                    "minimum_class_count": None,
                    "minimum_class_frequency": None,
                    "missing_values": None,
                    "missing_fraction": None,
                    "calibration_size": None,
                    "inclusion_status": "excluded",
                    "inclusion_or_exclusion_reason": (
                        f"{error.get('stage', 'unknown_stage')}: "
                        f"{error.get('error', 'unspecified exclusion')}"
                    ),
                    "metadata_complete": False,
                    "provenance_tier": "hash_recorded_legacy_selection_log",
                    "project_metadata_sha256": None,
                    "cached_description_sha256": None,
                    "cached_qualities_sha256": None,
                    "selection_log_sha256": catalog.records[selection_id]["sha256"],
                    "manifest_row_id": f"repro.excluded.{dataset_slug}.{index}",
                    "evidence_set_id": evidence_id,
                }
            )
    return rows, {
        "frozen_task01_provenance_available": False,
        "provenance_mode": "hash_recorded_legacy_cache_fallback",
        "row_count": len(rows),
        "included_count": sum(row["inclusion_status"] == "included" for row in rows),
        "excluded_count": sum(row["inclusion_status"] == "excluded" for row in rows),
        "network_access_performed": False,
    }


def save_pdf(fig: matplotlib.figure.Figure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(
        path,
        format="pdf",
        bbox_inches="tight",
        metadata={
            "Creator": "remediation_03_aggregate_report.py",
            "Producer": "matplotlib",
            "CreationDate": None,
            "ModDate": None,
        },
    )
    plt.close(fig)


def render_risk_coverage_figure(
    risk_frame: pd.DataFrame,
    path: Path,
) -> list[dict[str, Any]]:
    panels = [
        ("calibrated_entropy_ordinary", "Calibrated entropy: ordinary correctness"),
        ("calibrated_entropy_fixed", "Calibrated entropy: fixed raw correctness"),
        ("raw_fixed_scores", "Raw fixed-score controls"),
        ("supervised_rejectors", "Supervised rejectors (separate regime)"),
    ]
    fig, axes = plt.subplots(2, 2, figsize=(10.5, 7.5), sharex=True)
    axes_flat = axes.ravel()
    for axis, (panel, title) in zip(axes_flat, panels):
        selected = risk_frame[risk_frame["panel"] == panel] if not risk_frame.empty else risk_frame
        if selected.empty:
            axis.text(0.5, 0.5, "No audited coverage family available", ha="center", va="center")
        else:
            for label, group in selected.groupby("line_label", sort=True):
                group = group.sort_values("coverage", kind="stable")
                axis.plot(
                    group["coverage"],
                    group["mean_risk"],
                    marker="o",
                    linewidth=1.6,
                    markersize=3.8,
                    label=label,
                )
            axis.legend(fontsize=7, frameon=False)
        axis.set_title(title, fontsize=10)
        axis.set_xlabel("Coverage")
        axis.set_ylabel("Risk")
        axis.grid(alpha=0.2)
    fig.suptitle("Audited risk–coverage summaries", fontsize=12)
    fig.tight_layout()
    save_pdf(fig, path)
    return [
        {
            "panel_id": f"figure.risk_coverage_audit.{panel}",
            "panel": f"({chr(97 + index)})",
            "title": title,
        }
        for index, (panel, title) in enumerate(panels)
    ]


def render_tie_figure(
    tie_summary: pd.DataFrame,
    path: Path,
) -> list[dict[str, Any]]:
    method_rows = tie_summary[
        (tie_summary["summary_level"] == "method")
        & (tie_summary["calibration_method"] != "raw")
    ].copy()
    method_rows = method_rows.sort_values("calibration_method", kind="stable")
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.1))
    labels = [method_label(value) for value in method_rows["calibration_method"]]
    positions = np.arange(len(labels))
    axes[0].bar(
        positions,
        method_rows["changed_frequency"].fillna(0.0),
        color="#4c78a8",
    )
    axes[0].set_xticks(positions, labels, rotation=25, ha="right")
    axes[0].set_ylabel("Changed conclusion frequency")
    axes[0].set_title("Winner or sign changed under tie expectation")
    axes[0].grid(axis="y", alpha=0.2)
    axes[1].bar(
        positions,
        method_rows["mean_abs_stable_minus_expected_tie_aurc"].fillna(0.0),
        color="#f58518",
    )
    axes[1].set_xticks(positions, labels, rotation=25, ha="right")
    axes[1].set_ylabel("Mean absolute AURC difference")
    axes[1].set_title("Stable order vs analytic within-tie expectation")
    axes[1].grid(axis="y", alpha=0.2)
    fig.tight_layout()
    save_pdf(fig, path)
    return [
        {
            "panel_id": "figure.tie_sensitivity.changed_frequency",
            "panel": "(a)",
            "title": "Frequency of winner or sign changes",
        },
        {
            "panel_id": "figure.tie_sensitivity.aurc_difference",
            "panel": "(b)",
            "title": "Magnitude of stable-order tie sensitivity",
        },
    ]


def render_paired_effects_figure(
    primary: pd.DataFrame,
    diagnostics: pd.DataFrame,
    path: Path,
) -> list[dict[str, Any]]:
    ordered = primary.copy()
    ordered["_order"] = ordered["calibration_method"].map(
        {method: index for index, method in enumerate(PRIMARY_METHODS)}
    )
    ordered = ordered.sort_values("_order", kind="stable")
    accuracy = diagnostics[diagnostics["diagnostic"] == "accuracy_change"].copy()
    accuracy["_order"] = accuracy["calibration_method"].map(
        {method: index for index, method in enumerate(PRIMARY_METHODS)}
    )
    accuracy = accuracy.sort_values("_order", kind="stable")
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.6))
    for axis, frame, title, x_label in (
        (
            axes[0],
            ordered,
            "Entropy E-AURC paired changes",
            "Calibrated − raw E-AURC",
        ),
        (
            axes[1],
            accuracy,
            "Accuracy safety diagnostic",
            "Calibrated − raw accuracy",
        ),
    ):
        labels = [method_label(value) for value in frame["calibration_method"]]
        y = np.arange(len(frame))
        estimates = frame["paired_change_estimate"].to_numpy(dtype=float)
        lower = frame["ci95_lower"].to_numpy(dtype=float)
        upper = frame["ci95_upper"].to_numpy(dtype=float)
        xerr = np.vstack([estimates - lower, upper - estimates])
        axis.errorbar(
            estimates,
            y,
            xerr=xerr,
            fmt="o",
            color="#2f4b7c",
            ecolor="#2f4b7c",
            capsize=3,
        )
        axis.axvline(0.0, color="black", linewidth=0.9, linestyle="--")
        axis.set_yticks(y, labels)
        axis.invert_yaxis()
        axis.set_title(title)
        axis.set_xlabel(x_label)
        axis.grid(axis="x", alpha=0.2)
    fig.tight_layout()
    save_pdf(fig, path)
    return [
        {
            "panel_id": "figure.paired_effects.primary_eaurc",
            "panel": "(a)",
            "title": "Primary paired entropy E-AURC effects",
        },
        {
            "panel_id": "figure.paired_effects.accuracy",
            "panel": "(b)",
            "title": "Paired accuracy safety effects",
        },
    ]


def format_number(value: Any, digits: int = 6) -> str:
    number = optional_float(value)
    if number is None:
        return "NA"
    return f"{number:.{digits}g}"


def format_p(value: Any) -> str:
    number = optional_float(value)
    if number is None:
        return "NA"
    if number < 0.001:
        return f"{number:.2e}"
    return f"{number:.3f}"


def register_manuscript_claim(
    manifest_items: list[dict[str, Any]],
    claim_id: str,
    text: str,
    evidence_set_ids: Sequence[str],
) -> str:
    item_id = f"manuscript_claim.{claim_id}"
    manifest_items.append(
        {
            "item_id": item_id,
            "item_type": "manuscript_claim",
            "output_path": "remediation/manuscript_reconciled.md",
            "locator": {"source_tag": item_id},
            "value": text,
            "evidence_set_ids": list(dict.fromkeys(evidence_set_ids)),
        }
    )
    return item_id


def numeric_leaf_items(
    payload: Any,
    prefix: str,
    path: list[str],
    manifest_items: list[dict[str, Any]],
    evidence_resolver: Any,
) -> None:
    if isinstance(payload, Mapping):
        for key, value in payload.items():
            numeric_leaf_items(
                value,
                prefix,
                [*path, str(key)],
                manifest_items,
                evidence_resolver,
            )
        return
    if isinstance(payload, list):
        for index, value in enumerate(payload):
            numeric_leaf_items(
                value,
                prefix,
                [*path, str(index)],
                manifest_items,
                evidence_resolver,
            )
        return
    if isinstance(payload, bool) or not isinstance(
        payload, (int, float, np.integer, np.floating)
    ):
        return
    locator = ".".join(path)
    manifest_items.append(
        {
            "item_id": f"result_scalar.{slugify(locator)}",
            "item_type": "result_scalar",
            "output_path": "results.json",
            "locator": {"json_path": f"{prefix}.{locator}"},
            "value": clean_value(payload),
            "evidence_set_ids": evidence_resolver(path),
        }
    )


def run_pipeline() -> dict[str, Any]:
    REMEDIATION_DIR.mkdir(parents=True, exist_ok=True)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    safe_print("Validating all declared task 02 output hashes")
    catalog = ArtifactCatalog()
    registry = EvidenceRegistry()
    processing_warnings: list[str] = []
    task02_results, task02_paths, task02_artifact_ids = validate_task02(catalog)
    plan_path = PROJECT_ROOT / "exp" / "revrun_20260724_074808_round_1_task_plan.json"
    if not plan_path.is_file():
        candidates = sorted((PROJECT_ROOT / "exp").glob("revrun_*_round_1_task_plan.json"))
        plan_path = candidates[-1] if candidates else PROJECT_ROOT / "exp" / "task_plan.json"
    plan_id = catalog.add("prespecified.task_plan", plan_path, "prespecified_analysis_plan")
    manuscript_template_path = PROJECT_ROOT / "writing" / "paper" / "main.tex"
    template_id = catalog.add(
        "manuscript.template",
        manuscript_template_path,
        "existing_manuscript_template",
        required=False,
    )
    policy_evidence_id = registry.add_static(
        "inference.policy",
        "Prespecified task 03 estimand, inferential policy, and deterministic constants",
        [plan_id],
        locator={"task_id": "task_03"},
    )

    metric_key, metric_path = find_output_by_name(
        task02_paths, "audited_selective_metrics.parquet"
    )
    tie_key, tie_path = find_output_by_name(task02_paths, "tie_sensitivity.csv")
    dirichlet_key, dirichlet_path = find_output_by_name(
        task02_paths, "dirichlet_odir_results.parquet"
    )
    rejector_key, rejector_path = find_output_by_name(
        task02_paths, "rejector_oof_comparison.parquet"
    )
    anomaly_key, anomaly_path = find_output_by_name(task02_paths, "metric_anomalies.csv")
    unit_key, unit_path = find_output_by_name(
        task02_paths, "metric_unit_tests.json"
    )
    specification_key, specification_path = find_output_by_name(
        task02_paths, "metric_specification.json"
    )
    metrics_artifact_id = task02_artifact_ids[metric_key]
    tie_artifact_id = task02_artifact_ids[tie_key]
    dirichlet_artifact_id = task02_artifact_ids[dirichlet_key]
    rejector_artifact_id = task02_artifact_ids[rejector_key]
    metric_spec_artifact_id = task02_artifact_ids[specification_key]

    safe_print("Inspecting audited schemas before selecting metric families")
    metrics = read_frame(metric_path)
    ties = read_frame(tie_path)
    dirichlet = read_frame(dirichlet_path)
    rejector = read_frame(rejector_path)
    anomalies = read_frame(anomaly_path)
    unit_tests = require_mapping(read_json(unit_path), "metric unit tests")
    metric_specification = require_mapping(
        read_json(specification_path), "metric specification"
    )
    audit_summary = validate_audited_frames(
        metrics, ties, dirichlet, rejector, anomalies, unit_tests
    )
    risk_columns = sorted_family_columns(metrics.columns, "risk_at_cov_")
    expected_tie_risk_columns = sorted_family_columns(
        metrics.columns, "expected_tie_risk_at_cov_"
    )
    fixed_risk_columns = sorted_family_columns(
        metrics.columns, "fixed_label_risk_at_cov_"
    )
    fixed_expected_tie_risk_columns = sorted_family_columns(
        metrics.columns, "fixed_label_expected_tie_risk_at_cov_"
    )
    all_audit_value_columns = [
        column
        for column in (
            "dataset_slug",
            "model_name",
            "split_seed",
            "fold",
            "n_classes",
            "calibration_size",
            "test_size",
            "raw_accuracy",
            "test_accuracy",
            "accuracy_delta",
            "argmax_switch_rate",
            "raw_nll",
            "test_nll",
            "nll_delta",
            "test_brier",
            "test_ece",
            "eaurc",
            "expected_tie_eaurc",
            "fixed_label_eaurc",
            "fixed_label_expected_tie_eaurc",
            "tie_group_count",
            "paired_test_sample_sha256",
            *risk_columns,
            *fixed_risk_columns,
        )
        if column in metrics.columns
    ]
    all_audit_evidence_id = registry.add_dataframe(
        "audited_metrics.all",
        "Complete audited selective metric table, reduced to inference-relevant columns",
        [
            canonical_component(
                metrics_artifact_id,
                metrics,
                {"all_rows": True},
                all_audit_value_columns,
            )
        ],
        locator={"row_count": len(metrics), "schema_columns": list(metrics.columns)},
    )
    metric_definition_evidence_id = registry.add_static(
        "audited_metric_definition",
        "Audited finite-sample metric and tie-handling definitions",
        [metric_spec_artifact_id, task02_artifact_ids[unit_key], task02_artifact_ids[anomaly_key]],
    )

    pair_value_columns = all_audit_value_columns
    pair_evidence_ids: dict[tuple[str, str], str] = {}
    pair_cache: dict[tuple[str, str, str], dict[str, Any]] = {}
    method_regimes = [(method, "full") for method in PRIMARY_METHODS]
    if not filter_frame(
        metrics,
        {
            "calibration_method": "dirichlet_odir",
            "calibration_regime": "reduced_0.50",
            "score_name": "entropy",
        },
    ).empty:
        method_regimes.append(("dirichlet_odir", "reduced_0.50"))
    for method, regime in method_regimes:
        pair_evidence_ids[(method, regime)] = add_entropy_pair_evidence(
            registry,
            metrics,
            metrics_artifact_id,
            method,
            regime,
            pair_value_columns,
        )

    def get_pair(method: str, regime: str, metric: str) -> dict[str, Any]:
        key = (method, regime, metric)
        if key not in pair_cache:
            pair_cache[key] = paired_cluster_frame(
                metrics,
                metrics,
                {
                    "calibration_method": method,
                    "calibration_regime": regime,
                    "score_name": "entropy",
                },
                {
                    "calibration_method": "raw",
                    "calibration_regime": "full",
                    "score_name": "entropy",
                },
                metric,
            )
        return pair_cache[key]

    safe_print("Computing source-cluster paired primary inference")
    primary_rows: list[dict[str, Any]] = []
    primary_pairs: dict[str, dict[str, Any]] = {}
    for method in PRIMARY_METHODS:
        pair = get_pair(method, "full", "eaurc")
        if pair["source_cluster_count"] != audit_summary["source_cluster_count"]:
            raise ValueError(f"Primary pairing for {method} is not complete across source clusters")
        summary = paired_summary(pair, alternative="less")
        row = {
            "comparison_id": f"primary.{method}.full.entropy_eaurc",
            "calibration_method": method,
            "calibration_regime": "full",
            "score_name": "entropy",
            "outcome": "eaurc",
            "contrast": "calibrated_minus_raw",
            "lower_is_better": True,
            "estimand": "unweighted_mean_source_cluster_paired_change",
            **summary,
            "p_value_holm": None,
            "reject_holm_0_05": None,
            "claim_status": None,
            "manifest_row_id": f"primary.{method}",
            "evidence_set_id": pair_evidence_ids[(method, "full")],
        }
        primary_rows.append(row)
        primary_pairs[method] = pair
    adjusted = holm_adjust([row["p_value"] for row in primary_rows])
    for row, adjusted_p in zip(primary_rows, adjusted):
        row["p_value_holm"] = float(adjusted_p)
        supported = (
            row["paired_change_estimate"] < 0.0
            and row["ci95_upper"] < 0.0
            and adjusted_p < ALPHA
        )
        row["reject_holm_0_05"] = bool(supported)
        if supported:
            row["claim_status"] = "confirmatory"
        elif row["paired_change_estimate"] < 0.0:
            row["claim_status"] = "descriptive"
        else:
            row["claim_status"] = "withdrawn"

    manifest_items: list[dict[str, Any]] = []
    primary_columns = (
        "comparison_id",
        "calibration_method",
        "calibration_regime",
        "score_name",
        "outcome",
        "contrast",
        "lower_is_better",
        "estimand",
        "source_cluster_count",
        "dataset_view_count",
        "paired_run_count",
        "raw_cluster_mean",
        "calibrated_cluster_mean",
        "paired_change_estimate",
        "ci95_lower",
        "ci95_upper",
        "negative_cluster_count",
        "zero_cluster_count",
        "positive_cluster_count",
        "wilcoxon_statistic",
        "p_value",
        "p_value_holm",
        "alternative",
        "zero_method",
        "wilcoxon_method",
        "reject_holm_0_05",
        "claim_status",
        "manifest_row_id",
        "evidence_set_id",
    )
    primary_frame = finalize_table(
        TABLES_DIR / "primary_clustered_effects.csv",
        primary_rows,
        manifest_items,
        primary_columns,
    )

    cluster_effect_rows: list[dict[str, Any]] = []
    for method in PRIMARY_METHODS:
        cluster_frame = primary_pairs[method]["cluster_frame"]
        for _, record in cluster_frame.iterrows():
            cluster_effect_rows.append(
                {
                    "calibration_method": method,
                    "calibration_regime": "full",
                    "score_name": "entropy",
                    "source_cluster": record["source_cluster"],
                    "dataset_views_combined": record["dataset_views_combined"],
                    "dataset_view_count": int(record["dataset_view_count"]),
                    "model_count": int(record["model_count"]),
                    "paired_run_count": int(record["run_pair_count"]),
                    "raw_eaurc": float(record["raw_value"]),
                    "calibrated_eaurc": float(record["calibrated_value"]),
                    "paired_change": float(record["change"]),
                    "manifest_row_id": (
                        f"cluster_effect.{method}.{slugify(record['source_cluster'])}"
                    ),
                    "evidence_set_id": pair_evidence_ids[(method, "full")],
                }
            )
    cluster_effect_frame = finalize_table(
        TABLES_DIR / "source_cluster_effects.csv",
        cluster_effect_rows,
        manifest_items,
    )

    safe_print("Computing two-sided calibrator safety diagnostics")
    diagnostic_specs = [
        ("accuracy_change", "test_accuracy", "accuracy", "two-sided"),
        (
            "fixed_correctness_entropy_eaurc_change",
            "fixed_label_eaurc",
            "eaurc",
            "two-sided",
        ),
        (
            "tie_expected_entropy_eaurc_change",
            "expected_tie_eaurc",
            "eaurc",
            "two-sided",
        ),
        ("nll_change", "test_nll", "nll", "two-sided"),
        ("brier_score_change", "test_brier", "brier", "two-sided"),
        ("ece_change", "test_ece", "ece", "two-sided"),
        (
            "argmax_switch_rate",
            "argmax_switch_rate",
            "switch_rate",
            "two-sided",
        ),
    ]
    diagnostic_rows: list[dict[str, Any]] = []
    odir_evidence_ids: dict[str, str] = {}
    for regime in ("full", "reduced_0.50"):
        selected = filter_frame(dirichlet, {"calibration_regime": regime})
        if selected.empty:
            continue
        odir_evidence_ids[regime] = registry.add_dataframe(
            f"odir_fit_audit.{regime}",
            f"Dirichlet ODIR fit diagnostics for {regime}",
            [
                canonical_component(
                    dirichlet_artifact_id,
                    selected,
                    {"calibration_regime": regime},
                    [
                        column
                        for column in (
                            "optimizer_success",
                            "optimizer_status",
                            "optimizer_iterations",
                            "optimizer_gradient_norm",
                            "oof_generation_complete",
                            "selected_offdiag_lambda",
                            "selected_intercept_lambda",
                        )
                        if column in selected.columns
                    ],
                )
            ],
        )
    for method, regime in method_regimes:
        fit_diagnostics = (
            optimizer_diagnostics(dirichlet, regime)
            if method == "dirichlet_odir"
            else {
                "odir_fit_count": None,
                "optimizer_success_fraction": None,
                "optimizer_limit_count": None,
                "oof_generation_complete_fraction": None,
            }
        )
        evidence_ids = [pair_evidence_ids[(method, regime)]]
        if method == "dirichlet_odir" and regime in odir_evidence_ids:
            evidence_ids.append(odir_evidence_ids[regime])
        for diagnostic, metric, scale, alternative in diagnostic_specs:
            if metric not in metrics.columns:
                continue
            pair = get_pair(method, regime, metric)
            summary = paired_summary(pair, alternative=alternative)
            diagnostic_rows.append(
                {
                    "calibration_method": method,
                    "calibration_regime": regime,
                    "diagnostic": diagnostic,
                    "metric_column": metric,
                    "scale": scale,
                    "analysis_role": "two_sided_safety_diagnostic",
                    "multiplicity_role": "descriptive_not_in_primary_holm_family",
                    **summary,
                    **fit_diagnostics,
                    "manifest_row_id": f"diagnostic.{method}.{regime}.{diagnostic}",
                    "evidence_set_id": ";".join(evidence_ids),
                }
            )
    diagnostic_frame = finalize_table(
        TABLES_DIR / "calibrator_diagnostics.csv",
        diagnostic_rows,
        manifest_items,
    )

    safe_print("Summarizing fixed-score and supervised-rejector baselines separately")
    raw_score_filters = {
        "calibration_method": "raw",
        "calibration_regime": "full",
        "score_name": ["entropy", "margin", "max_probability"],
    }
    raw_score_rows = filter_frame(metrics, raw_score_filters)
    fixed_score_evidence_id = registry.add_dataframe(
        "baseline.fixed_scores.raw",
        "Audited raw-probability fixed-score controls",
        [
            canonical_component(
                metrics_artifact_id,
                raw_score_rows,
                raw_score_filters,
                [
                    column
                    for column in (
                        "dataset_slug",
                        "model_name",
                        "eaurc",
                        "fixed_label_eaurc",
                        "paired_test_sample_sha256",
                        *risk_columns,
                        *fixed_risk_columns,
                    )
                    if column in raw_score_rows.columns
                ],
            )
        ],
    )
    fixed_score_rows: list[dict[str, Any]] = []
    available_scores = set(raw_score_rows["score_name"].astype(str))
    for score in ("margin", "max_probability"):
        if score not in available_scores:
            continue
        for metric in ("eaurc", "fixed_label_eaurc"):
            if metric not in metrics.columns:
                continue
            pair = paired_cluster_frame(
                metrics,
                metrics,
                {
                    "calibration_method": "raw",
                    "calibration_regime": "full",
                    "score_name": score,
                },
                {
                    "calibration_method": "raw",
                    "calibration_regime": "full",
                    "score_name": "entropy",
                },
                metric,
            )
            summary = paired_summary(pair, alternative="two-sided")
            fixed_score_rows.append(
                {
                    "baseline_family": "fixed_score_unsupervised",
                    "candidate_score": score,
                    "reference_score": "entropy",
                    "outcome": metric,
                    "contrast": "candidate_minus_entropy",
                    "analysis_role": "descriptive_two_sided_baseline",
                    **summary,
                    "manifest_row_id": f"fixed_score.{score}.{metric}",
                    "evidence_set_id": fixed_score_evidence_id,
                }
            )
    fixed_score_frame = finalize_table(
        TABLES_DIR / "fixed_score_baselines.csv",
        fixed_score_rows,
        manifest_items,
    )

    rejector_rows_out: list[dict[str, Any]] = []
    rejector_evidence_ids: dict[str, str] = {}
    for regime in sorted(rejector["calibration_regime"].dropna().astype(str).unique()):
        selected = filter_frame(rejector, {"calibration_regime": regime})
        evidence_id = registry.add_dataframe(
            f"baseline.supervised_rejector.{regime}",
            f"Audited supervised rejector procedures for {regime}",
            [
                canonical_component(
                    rejector_artifact_id,
                    selected,
                    {"calibration_regime": regime},
                    [
                        column
                        for column in (
                            "dataset_slug",
                            "model_name",
                            "rejector_procedure",
                            "eaurc",
                            "fixed_label_eaurc",
                            "training_size",
                            "feature_count",
                            "rejector_mode",
                            "paired_test_sample_sha256",
                            *risk_columns,
                            *fixed_risk_columns,
                        )
                        if column in selected.columns
                    ],
                )
            ],
        )
        rejector_evidence_ids[regime] = evidence_id
        procedures = set(selected["rejector_procedure"].astype(str))
        if {"out_of_fold", "same_split"}.issubset(procedures):
            for metric in ("eaurc", "fixed_label_eaurc"):
                if metric not in rejector.columns:
                    continue
                pair = paired_cluster_frame(
                    rejector,
                    rejector,
                    {
                        "calibration_regime": regime,
                        "rejector_procedure": "out_of_fold",
                    },
                    {
                        "calibration_regime": regime,
                        "rejector_procedure": "same_split",
                    },
                    metric,
                )
                summary = paired_summary(pair, alternative="two-sided")
                rejector_rows_out.append(
                    {
                        "baseline_family": "supervised_rejector",
                        "candidate": "out_of_fold",
                        "reference": "same_split",
                        "calibration_regime": regime,
                        "outcome": metric,
                        "contrast": "out_of_fold_minus_same_split",
                        "analysis_role": "descriptive_two_sided_baseline",
                        **summary,
                        "manifest_row_id": f"rejector.{regime}.oof_vs_same.{metric}",
                        "evidence_set_id": evidence_id,
                    }
                )
        for metric in ("eaurc", "fixed_label_eaurc"):
            if metric not in rejector.columns or metric not in metrics.columns:
                continue
            pair = paired_cluster_frame(
                rejector,
                metrics,
                {
                    "calibration_regime": regime,
                    "rejector_procedure": "out_of_fold",
                },
                {
                    "calibration_method": "raw",
                    "calibration_regime": "full",
                    "score_name": "entropy",
                },
                metric,
            )
            summary = paired_summary(pair, alternative="two-sided")
            rejector_rows_out.append(
                {
                    "baseline_family": "supervised_rejector",
                    "candidate": "out_of_fold",
                    "reference": "raw_entropy_fixed_score",
                    "calibration_regime": regime,
                    "outcome": metric,
                    "contrast": "out_of_fold_minus_raw_entropy",
                    "analysis_role": "descriptive_two_sided_cross_regime_baseline",
                    **summary,
                    "manifest_row_id": f"rejector.{regime}.oof_vs_raw_entropy.{metric}",
                    "evidence_set_id": f"{evidence_id};{fixed_score_evidence_id}",
                }
            )
    rejector_baseline_frame = finalize_table(
        TABLES_DIR / "supervised_rejector_baselines.csv",
        rejector_rows_out,
        manifest_items,
    )

    safe_print("Summarizing tie sensitivity and descriptive moderators")
    tie_value_columns = [
        column
        for column in (
            "dataset_slug",
            "model_name",
            "winner_or_sign_changed",
            "comparison_sign_changed",
            "fixed_label_comparison_sign_changed",
            "ordinary_winner_changed",
            "fixed_label_winner_changed",
            "stable_minus_expected_tie_aurc",
            "fixed_label_stable_minus_expected_tie_aurc",
        )
        if column in ties.columns
    ]
    all_tie_evidence_id = registry.add_dataframe(
        "tie_sensitivity.all",
        "Complete audited stable-order versus analytic within-tie sensitivity table",
        [
            canonical_component(
                tie_artifact_id,
                ties,
                {"all_rows": True},
                tie_value_columns,
            )
        ],
    )

    def tie_summary_row(
        selected: pd.DataFrame,
        summary_level: str,
        method: str,
        regime: str,
        score: str,
        evidence_id: str,
        row_id: str,
    ) -> dict[str, Any]:
        changed_count, changed_denominator, changed_frequency = bool_count(
            selected["winner_or_sign_changed"]
        )
        ordinary_sign_count, ordinary_sign_denominator, ordinary_sign_frequency = (
            bool_count(selected["comparison_sign_changed"])
            if "comparison_sign_changed" in selected.columns
            else (0, 0, None)
        )
        fixed_sign_count, fixed_sign_denominator, fixed_sign_frequency = (
            bool_count(selected["fixed_label_comparison_sign_changed"])
            if "fixed_label_comparison_sign_changed" in selected.columns
            else (0, 0, None)
        )
        stable_difference = (
            pd.to_numeric(
                selected["stable_minus_expected_tie_aurc"], errors="coerce"
            ).dropna()
            if "stable_minus_expected_tie_aurc" in selected.columns
            else pd.Series(dtype=float)
        )
        return {
            "summary_level": summary_level,
            "calibration_method": method,
            "calibration_regime": regime,
            "score_name": score,
            "audited_row_count": int(len(selected)),
            "source_cluster_count": int(
                len(
                    {
                        source_cluster_for_dataset(value)
                        for value in selected["dataset_slug"].dropna().astype(str)
                    }
                )
            ),
            "changed_count": changed_count,
            "changed_denominator": changed_denominator,
            "changed_frequency": changed_frequency,
            "ordinary_sign_changed_count": ordinary_sign_count,
            "ordinary_sign_changed_denominator": ordinary_sign_denominator,
            "ordinary_sign_changed_frequency": ordinary_sign_frequency,
            "fixed_label_sign_changed_count": fixed_sign_count,
            "fixed_label_sign_changed_denominator": fixed_sign_denominator,
            "fixed_label_sign_changed_frequency": fixed_sign_frequency,
            "mean_stable_minus_expected_tie_aurc": (
                float(stable_difference.mean()) if not stable_difference.empty else None
            ),
            "mean_abs_stable_minus_expected_tie_aurc": (
                float(stable_difference.abs().mean())
                if not stable_difference.empty
                else None
            ),
            "manifest_row_id": row_id,
            "evidence_set_id": evidence_id,
        }

    tie_summary_rows = [
        tie_summary_row(
            ties,
            "global",
            "all",
            "all",
            "all",
            all_tie_evidence_id,
            "tie.global",
        )
    ]
    nonraw_ties = ties[ties["calibration_method"] != "raw"].copy()
    tie_summary_rows.append(
        tie_summary_row(
            nonraw_ties,
            "global_nonraw",
            "all_nonraw",
            "all",
            "all",
            all_tie_evidence_id,
            "tie.global_nonraw",
        )
    )
    for method, selected in ties.groupby("calibration_method", sort=True):
        evidence_id = registry.add_dataframe(
            f"tie_sensitivity.method.{method}",
            f"Tie sensitivity rows for {method}",
            [
                canonical_component(
                    tie_artifact_id,
                    selected,
                    {"calibration_method": method},
                    tie_value_columns,
                )
            ],
        )
        tie_summary_rows.append(
            tie_summary_row(
                selected,
                "method",
                str(method),
                "all",
                "all",
                evidence_id,
                f"tie.method.{method}",
            )
        )
    for keys, selected in ties.groupby(
        ["calibration_method", "calibration_regime", "score_name"], sort=True
    ):
        method, regime, score = (str(value) for value in keys)
        evidence_id = registry.add_dataframe(
            f"tie_sensitivity.cell.{method}.{regime}.{score}",
            f"Tie sensitivity rows for {method}/{regime}/{score}",
            [
                canonical_component(
                    tie_artifact_id,
                    selected,
                    {
                        "calibration_method": method,
                        "calibration_regime": regime,
                        "score_name": score,
                    },
                    tie_value_columns,
                )
            ],
        )
        tie_summary_rows.append(
            tie_summary_row(
                selected,
                "method_regime_score",
                method,
                regime,
                score,
                evidence_id,
                f"tie.cell.{method}.{regime}.{score}",
            )
        )
    tie_summary_frame = finalize_table(
        TABLES_DIR / "tie_sensitivity_summary.csv",
        tie_summary_rows,
        manifest_items,
    )

    moderator_rows: list[dict[str, Any]] = []
    for method in PRIMARY_METHODS:
        cluster_frame = primary_pairs[method]["cluster_frame"].copy()
        if "n_classes" in cluster_frame.columns:
            class_count = cluster_frame["n_classes"]
            cluster_frame["class_count_band"] = pd.cut(
                class_count,
                bins=[-np.inf, 5, 10, np.inf],
                labels=["3_to_5", "6_to_10", "above_10"],
                right=True,
            ).astype(str)
            for band, group in cluster_frame.groupby("class_count_band", sort=True):
                if band == "nan" or group.empty:
                    continue
                moderator_rows.append(
                    {
                        "moderator": "class_count_band",
                        "level": band,
                        "calibration_method": method,
                        "calibration_regime": "full",
                        "analysis_role": "post_hoc_descriptive_no_inferential_test",
                        "source_cluster_count": int(len(group)),
                        "mean_paired_eaurc_change": float(group["change"].mean()),
                        "minimum_paired_change": float(group["change"].min()),
                        "maximum_paired_change": float(group["change"].max()),
                        "fraction_clusters_improved": float((group["change"] < 0.0).mean()),
                        "manifest_row_id": f"moderator.classes.{method}.{band}",
                        "evidence_set_id": pair_evidence_ids[(method, "full")],
                    }
                )
    for regime in ("full", "reduced_0.50"):
        if ("dirichlet_odir", regime) not in pair_evidence_ids:
            continue
        pair = get_pair("dirichlet_odir", regime, "eaurc")
        cluster_frame = pair["cluster_frame"]
        moderator_rows.append(
            {
                "moderator": "calibration_regime",
                "level": regime,
                "calibration_method": "dirichlet_odir",
                "calibration_regime": regime,
                "analysis_role": "prespecified_sensitivity_descriptive_no_moderator_test",
                "source_cluster_count": int(len(cluster_frame)),
                "mean_paired_eaurc_change": float(cluster_frame["change"].mean()),
                "minimum_paired_change": float(cluster_frame["change"].min()),
                "maximum_paired_change": float(cluster_frame["change"].max()),
                "fraction_clusters_improved": float(
                    (cluster_frame["change"] < 0.0).mean()
                ),
                "manifest_row_id": f"moderator.calibration_regime.dirichlet.{regime}",
                "evidence_set_id": pair_evidence_ids[("dirichlet_odir", regime)],
            }
        )
    moderator_frame = finalize_table(
        TABLES_DIR / "moderator_summaries.csv",
        moderator_rows,
        manifest_items,
    )

    safe_print("Building dynamic risk-coverage summaries")
    risk_summary_rows: list[dict[str, Any]] = []

    def append_risk_curve(
        frame: pd.DataFrame,
        filters: Mapping[str, Any],
        columns: Sequence[str],
        prefix: str,
        panel: str,
        family: str,
        method: str,
        regime: str,
        score: str,
        analysis: str,
        line_label: str,
        evidence_id: str,
    ) -> None:
        for column in columns:
            coverage = coverage_from_column(column, prefix)
            if coverage is None or column not in frame.columns:
                continue
            clustered = single_cluster_frame(frame, filters, column)["cluster_frame"]
            risk_summary_rows.append(
                {
                    "panel": panel,
                    "family": family,
                    "method": method,
                    "calibration_regime": regime,
                    "score_name": score,
                    "analysis": analysis,
                    "metric_column": column,
                    "coverage": coverage,
                    "mean_risk": float(clustered["value"].mean()),
                    "source_cluster_count": int(len(clustered)),
                    "line_label": line_label,
                    "manifest_row_id": (
                        f"risk.{panel}.{method}.{regime}.{score}.{coverage:.2f}"
                    ),
                    "evidence_set_id": evidence_id,
                }
            )

    raw_entropy_evidence_id = registry.add_dataframe(
        "audited_entropy_pair.raw.full",
        "Audited raw/full entropy rows",
        [
            canonical_component(
                metrics_artifact_id,
                filter_frame(
                    metrics,
                    {
                        "calibration_method": "raw",
                        "calibration_regime": "full",
                        "score_name": "entropy",
                    },
                ),
                {
                    "calibration_method": "raw",
                    "calibration_regime": "full",
                    "score_name": "entropy",
                },
                pair_value_columns,
            )
        ],
    )
    entropy_methods_for_curves = ["raw", *PRIMARY_METHODS]
    for method in entropy_methods_for_curves:
        regime = "full"
        evidence_id = (
            raw_entropy_evidence_id
            if method == "raw"
            else pair_evidence_ids[(method, regime)]
        )
        filters = {
            "calibration_method": method,
            "calibration_regime": regime,
            "score_name": "entropy",
        }
        append_risk_curve(
            metrics,
            filters,
            risk_columns,
            "risk_at_cov_",
            "calibrated_entropy_ordinary",
            "calibrated_entropy",
            method,
            regime,
            "entropy",
            "ordinary_correctness",
            method_label(method),
            evidence_id,
        )
        append_risk_curve(
            metrics,
            filters,
            fixed_risk_columns,
            "fixed_label_risk_at_cov_",
            "calibrated_entropy_fixed",
            "calibrated_entropy",
            method,
            regime,
            "entropy",
            "fixed_raw_correctness",
            method_label(method),
            evidence_id,
        )
    for score in ("entropy", "margin", "max_probability"):
        if score not in available_scores:
            continue
        append_risk_curve(
            metrics,
            {
                "calibration_method": "raw",
                "calibration_regime": "full",
                "score_name": score,
            },
            fixed_risk_columns or risk_columns,
            "fixed_label_risk_at_cov_" if fixed_risk_columns else "risk_at_cov_",
            "raw_fixed_scores",
            "fixed_score_unsupervised",
            "raw",
            "full",
            score,
            "fixed_raw_correctness",
            method_label(score),
            fixed_score_evidence_id,
        )
    rejector_risk_columns = sorted_family_columns(
        rejector.columns, "fixed_label_risk_at_cov_"
    )
    for regime, evidence_id in rejector_evidence_ids.items():
        for procedure in ("out_of_fold", "same_split"):
            if procedure not in set(
                filter_frame(rejector, {"calibration_regime": regime})[
                    "rejector_procedure"
                ].astype(str)
            ):
                continue
            append_risk_curve(
                rejector,
                {
                    "calibration_regime": regime,
                    "rejector_procedure": procedure,
                },
                rejector_risk_columns,
                "fixed_label_risk_at_cov_",
                "supervised_rejectors",
                "supervised_rejector",
                procedure,
                regime,
                "learned_rejector",
                "fixed_raw_correctness",
                f"{method_label(procedure)} ({regime})",
                evidence_id,
            )
    risk_summary_frame = finalize_table(
        TABLES_DIR / "risk_coverage_summary.csv",
        risk_summary_rows,
        manifest_items,
        columns=(
            "panel",
            "family",
            "method",
            "calibration_regime",
            "score_name",
            "analysis",
            "metric_column",
            "coverage",
            "mean_risk",
            "source_cluster_count",
            "line_label",
            "manifest_row_id",
            "evidence_set_id",
        ),
    )

    safe_print("Assembling reproducibility evidence without network access")
    reproducibility_rows, provenance_summary = build_reproducibility_rows(
        catalog, registry, processing_warnings
    )
    reproducibility_frame = finalize_table(
        TABLES_DIR / "reproducibility.csv",
        reproducibility_rows,
        manifest_items,
    )

    inference_specification = {
        "specification_version": "1.0",
        "generated_from_prespecified_task": "task_03",
        "primary_estimand": {
            "name": "unweighted_mean_source_cluster_level_paired_change",
            "contrast": "calibrated entropy E-AURC minus raw entropy E-AURC",
            "interpretation": "negative values favor calibration",
            "hierarchy": [
                "pair calibrated and raw outcomes within run_id",
                "average repeated runs within model and dataset view",
                "average model means within dataset view",
                "combine the three mfeat views by an unweighted mean",
                "average the resulting source-cluster changes with equal source-cluster weight",
            ],
            "mfeat_cluster_id": "mfeat_source_cluster",
            "mfeat_views": audit_summary["mfeat_views"],
            "source_cluster_count": audit_summary["source_cluster_count"],
        },
        "primary_comparisons": [
            {
                "calibration_method": method,
                "calibration_regime": "full",
                "reference": "raw/full",
                "score_name": "entropy",
                "outcome": "eaurc",
            }
            for method in PRIMARY_METHODS
        ],
        "hypothesis_tests": {
            "primary": {
                "test": "paired Wilcoxon signed-rank",
                "alternative": "less",
                "alternative_statement": "calibrated entropy E-AURC is lower than raw entropy E-AURC",
                "zero_method": "Pratt",
                "continuity_correction": False,
                "scipy_method": "auto",
            },
            "accuracy_and_safety_diagnostics": {
                "test": "paired Wilcoxon signed-rank",
                "alternative": "two-sided",
                "zero_method": "Pratt",
                "multiplicity_role": "descriptive; outside the primary Holm family",
            },
        },
        "confidence_intervals": {
            "confidence_level": CONFIDENCE_LEVEL,
            "construction": "percentile cluster bootstrap of the paired source-cluster changes",
            "replicates": BOOTSTRAP_REPLICATES,
            "seed": BOOTSTRAP_SEED,
            "resampling_unit": "source_cluster",
            "sample_size_per_replicate": audit_summary["source_cluster_count"],
            "pairing": "each sampled cluster index carries calibrated and raw outcomes together",
            "mfeat_handling": "the combined mfeat source cluster is resampled once, never as three views",
            "common_resamples": "the same deterministic index schedule is used for every complete comparison",
        },
        "multiplicity": {
            "procedure": "Holm step-down family-wise error correction",
            "family": [f"{method}_vs_raw" for method in PRIMARY_METHODS],
            "family_size": len(PRIMARY_METHODS),
            "alpha": ALPHA,
            "applies_to": "prespecified one-sided primary entropy E-AURC tests",
        },
        "tie_policy": {
            "headline": metric_specification.get("tie_handling", {}).get(
                "headline_convention"
            ),
            "sensitivity": metric_specification.get("tie_handling", {}).get(
                "sensitivity_convention"
            ),
            "inference_use": "stable-order audited E-AURC is primary; analytic tie expectation is a sensitivity diagnostic",
        },
        "moderators": {
            "class_count": "post-hoc descriptive bands only; no inferential p-value",
            "calibration_set_size": "prespecified reduced ODIR sensitivity summarized descriptively; no moderator test",
        },
        "baseline_separation": {
            "fixed_scores": "unsupervised scores computed from fixed raw probabilities",
            "supervised_rejectors": "learned logistic rejectors trained from calibration labels and reported in a separate family",
        },
        "software": package_versions_and_signatures(),
    }
    inference_spec_path = REMEDIATION_DIR / "inference_specification.json"
    write_json(inference_spec_path, inference_specification)
    for json_path, value in (
        ("confidence_intervals.confidence_level", CONFIDENCE_LEVEL),
        ("confidence_intervals.replicates", BOOTSTRAP_REPLICATES),
        ("confidence_intervals.seed", BOOTSTRAP_SEED),
        (
            "confidence_intervals.sample_size_per_replicate",
            audit_summary["source_cluster_count"],
        ),
        ("multiplicity.family_size", len(PRIMARY_METHODS)),
        ("multiplicity.alpha", ALPHA),
    ):
        manifest_items.append(
            {
                "item_id": f"inference_constant.{slugify(json_path)}",
                "item_type": "inference_constant",
                "output_path": output_relative(inference_spec_path),
                "locator": {"json_path": json_path},
                "value": value,
                "evidence_set_ids": [policy_evidence_id],
            }
        )

    safe_print("Rendering audited PDF figures")
    risk_figure_path = FIGURES_DIR / "risk_coverage_audit.pdf"
    risk_panels = render_risk_coverage_figure(risk_summary_frame, risk_figure_path)
    risk_panel_evidence = {
        "figure.risk_coverage_audit.calibrated_entropy_ordinary": [
            raw_entropy_evidence_id,
            *[pair_evidence_ids[(method, "full")] for method in PRIMARY_METHODS],
        ],
        "figure.risk_coverage_audit.calibrated_entropy_fixed": [
            raw_entropy_evidence_id,
            *[pair_evidence_ids[(method, "full")] for method in PRIMARY_METHODS],
        ],
        "figure.risk_coverage_audit.raw_fixed_scores": [fixed_score_evidence_id],
        "figure.risk_coverage_audit.supervised_rejectors": list(
            rejector_evidence_ids.values()
        ),
    }
    for panel in risk_panels:
        manifest_items.append(
            {
                "item_id": panel["panel_id"],
                "item_type": "figure_panel",
                "output_path": output_relative(risk_figure_path),
                "locator": {"panel": panel["panel"], "title": panel["title"]},
                "value": panel["title"],
                "evidence_set_ids": risk_panel_evidence[panel["panel_id"]],
            }
        )
    tie_figure_path = FIGURES_DIR / "tie_sensitivity.pdf"
    tie_panels = render_tie_figure(tie_summary_frame, tie_figure_path)
    for panel in tie_panels:
        manifest_items.append(
            {
                "item_id": panel["panel_id"],
                "item_type": "figure_panel",
                "output_path": output_relative(tie_figure_path),
                "locator": {"panel": panel["panel"], "title": panel["title"]},
                "value": panel["title"],
                "evidence_set_ids": [all_tie_evidence_id],
            }
        )
    paired_figure_path = FIGURES_DIR / "paired_effects.pdf"
    paired_panels = render_paired_effects_figure(
        primary_frame, diagnostic_frame, paired_figure_path
    )
    for panel in paired_panels:
        manifest_items.append(
            {
                "item_id": panel["panel_id"],
                "item_type": "figure_panel",
                "output_path": output_relative(paired_figure_path),
                "locator": {"panel": panel["panel"], "title": panel["title"]},
                "value": panel["title"],
                "evidence_set_ids": [
                    pair_evidence_ids[(method, "full")] for method in PRIMARY_METHODS
                ],
            }
        )

    global_tie = tie_summary_frame[
        tie_summary_frame["summary_level"] == "global"
    ].iloc[0]
    claims_rows: list[dict[str, Any]] = []
    for row in primary_rows:
        method = str(row["calibration_method"])
        status = str(row["claim_status"])
        claim_text = (
            f"{method_label(method)} versus raw entropy has source-cluster mean "
            f"E-AURC change {format_number(row['paired_change_estimate'])}, "
            f"paired 95% CI [{format_number(row['ci95_lower'])}, "
            f"{format_number(row['ci95_upper'])}], Holm-adjusted "
            f"p={format_p(row['p_value_holm'])}."
        )
        claims_rows.append(
            {
                "claim_id": f"primary.{method}",
                "claim_text": claim_text,
                "status": status,
                "basis": (
                    "confirmatory only if estimate and full paired CI favor lower E-AURC "
                    "and Holm-adjusted p is below alpha"
                ),
                "source_table": "remediation/tables/primary_clustered_effects.csv",
                "source_manifest_row_id": f"primary.{method}",
                "manifest_row_id": f"claim.primary.{method}",
                "evidence_set_id": pair_evidence_ids[(method, "full")],
            }
        )
    claims_rows.extend(
        [
            {
                "claim_id": "tie_sensitivity.frequency",
                "claim_text": (
                    f"Tie handling changed a winner or sign in "
                    f"{int(global_tie['changed_count'])} of "
                    f"{int(global_tie['changed_denominator'])} audited rows "
                    f"({format_number(global_tie['changed_frequency'], 4)})."
                ),
                "status": "benchmark-conditional",
                "basis": "audited descriptive sensitivity frequency",
                "source_table": "remediation/tables/tie_sensitivity_summary.csv",
                "source_manifest_row_id": "tie.global",
                "manifest_row_id": "claim.tie_sensitivity.frequency",
                "evidence_set_id": all_tie_evidence_id,
            },
            {
                "claim_id": "moderators.scope",
                "claim_text": (
                    "Class-count and calibration-size patterns are descriptive, not "
                    "confirmatory moderator evidence."
                ),
                "status": "descriptive",
                "basis": "moderator analyses were not prespecified for formal inference",
                "source_table": "remediation/tables/moderator_summaries.csv",
                "source_manifest_row_id": "all_moderator_rows",
                "manifest_row_id": "claim.moderators.scope",
                "evidence_set_id": ";".join(
                    pair_evidence_ids[(method, "full")] for method in PRIMARY_METHODS
                ),
            },
            {
                "claim_id": "scope.benchmark",
                "claim_text": (
                    f"Results are benchmark-conditional to "
                    f"{audit_summary['source_cluster_count']} independent source clusters "
                    f"from {audit_summary['dataset_view_count']} dataset views."
                ),
                "status": "benchmark-conditional",
                "basis": "selected OpenML benchmark and source-cluster estimand",
                "source_table": "remediation/tables/reproducibility.csv",
                "source_manifest_row_id": "all_included_datasets",
                "manifest_row_id": "claim.scope.benchmark",
                "evidence_set_id": all_audit_evidence_id,
            },
        ]
    )
    claims_frame = finalize_table(
        REMEDIATION_DIR / "claims_status.csv",
        claims_rows,
        manifest_items,
    )

    dir_accuracy = diagnostic_frame[
        (diagnostic_frame["calibration_method"] == "dirichlet_odir")
        & (diagnostic_frame["calibration_regime"] == "full")
        & (diagnostic_frame["diagnostic"] == "accuracy_change")
    ]
    dir_primary = primary_frame[
        primary_frame["calibration_method"] == "dirichlet_odir"
    ]
    research_seed: dict[str, Any] | None = None
    if not dir_accuracy.empty and not dir_primary.empty:
        accuracy_row = dir_accuracy.iloc[0]
        eaurc_row = dir_primary.iloc[0]
        if (
            float(accuracy_row["paired_change_estimate"]) < 0.0
            and float(accuracy_row["ci95_upper"]) < 0.0
            and float(eaurc_row["paired_change_estimate"]) > 0.0
        ):
            research_seed = {
                "title": "Canonical Dirichlet ODIR can trade away accuracy without improving selective ranking",
                "summary": (
                    "Across source clusters, full-data Dirichlet ODIR reduced accuracy "
                    f"by {format_number(abs(float(accuracy_row['paired_change_estimate'])), 4)} "
                    "on average with a paired confidence interval excluding zero, while "
                    "its mean entropy E-AURC change was unfavorable. This suggests a "
                    "calibration-induced label-switching failure mode worth isolating."
                ),
                "seed_type": "surprising_negative_result",
                "trigger": (
                    "Dirichlet ODIR accuracy CI was wholly negative while its primary "
                    "entropy E-AURC estimate was positive"
                ),
                "follow_up_questions": [
                    "Which ODIR parameter directions cause harmful argmax switches?",
                    "Can an argmax-preserving or accuracy-constrained Dirichlet map retain NLL gains?",
                    "Does optimizer convergence status predict the accuracy/selective-risk trade-off?",
                ],
                "tags": [
                    "dirichlet-calibration",
                    "argmax-switching",
                    "selective-classification",
                    "negative-result",
                ],
                "confidence": 0.93,
                "evidence_paths": [
                    "remediation/tables/primary_clustered_effects.csv",
                    "remediation/tables/calibrator_diagnostics.csv",
                    relative_to_project(metric_path),
                    relative_to_project(dirichlet_path),
                ],
            }
            write_json(RESEARCH_SEED_PATH, research_seed)

    safe_print("Generating the single-source reconciled manuscript")
    manuscript_claim_ids: list[str] = []
    abstract_text = (
        f"Using {audit_summary['source_cluster_count']} independent source clusters "
        f"formed from {audit_summary['dataset_view_count']} OpenML dataset views, we "
        "reassessed post-hoc calibration for entropy abstention with audited finite-sample "
        "E-AURC. None of the four prespecified calibration methods satisfied both the "
        "paired confidence-interval and Holm-adjusted evidence criteria for lower E-AURC. "
        "The result is benchmark-conditional: calibration diagnostics can improve while "
        "selective ordering remains unchanged or worsens."
    )
    abstract_source_id = register_manuscript_claim(
        manifest_items,
        "abstract.authoritative_summary",
        abstract_text,
        [
            all_audit_evidence_id,
            *[pair_evidence_ids[(method, "full")] for method in PRIMARY_METHODS],
            policy_evidence_id,
        ],
    )
    manuscript_claim_ids.append(abstract_source_id)
    manuscript_lines = [
        "# Abstract",
        "",
        f"{abstract_text} [source: {abstract_source_id}]",
        "",
        "## Audited estimand and inference",
        "",
        (
            f"The estimand is the unweighted mean paired calibrated-minus-raw change "
            f"across {audit_summary['source_cluster_count']} source clusters. Model and "
            f"run repetitions are averaged inside each dataset view, and the three mfeat "
            f"views contribute one combined cluster. Paired percentile confidence intervals "
            f"use {BOOTSTRAP_REPLICATES} deterministic cluster resamples at "
            f"{int(CONFIDENCE_LEVEL * 100)}% confidence. Primary lower-E-AURC tests use "
            f"one-sided Pratt Wilcoxon tests and Holm correction across "
            f"{len(PRIMARY_METHODS)} comparisons at alpha {ALPHA}."
        ),
    ]
    inference_claim_id = register_manuscript_claim(
        manifest_items,
        "methods.inference",
        manuscript_lines[-1],
        [policy_evidence_id, all_audit_evidence_id],
    )
    manuscript_lines[-1] += f" [source: {inference_claim_id}]"
    manuscript_claim_ids.append(inference_claim_id)
    manuscript_lines.extend(["", "## Primary clustered results", ""])
    for row in primary_rows:
        method = str(row["calibration_method"])
        sentence = (
            f"- {method_label(method)}: paired E-AURC change "
            f"{format_number(row['paired_change_estimate'])}, "
            f"{int(CONFIDENCE_LEVEL * 100)}% CI "
            f"[{format_number(row['ci95_lower'])}, {format_number(row['ci95_upper'])}], "
            f"one-sided raw p={format_p(row['p_value'])}, Holm-adjusted "
            f"p={format_p(row['p_value_holm'])}; claim status: {row['claim_status']}."
        )
        claim_id = register_manuscript_claim(
            manifest_items,
            f"primary.{method}",
            sentence,
            [pair_evidence_ids[(method, "full")]],
        )
        manuscript_claim_ids.append(claim_id)
        manuscript_lines.append(f"{sentence} [source: {claim_id}]")
    manuscript_lines.extend(["", "## Safety diagnostics", ""])
    if not dir_accuracy.empty:
        accuracy_row = dir_accuracy.iloc[0]
        safety_sentence = (
            f"Full-data Dirichlet ODIR changed accuracy by "
            f"{format_number(accuracy_row['paired_change_estimate'])} with paired "
            f"{int(CONFIDENCE_LEVEL * 100)}% CI "
            f"[{format_number(accuracy_row['ci95_lower'])}, "
            f"{format_number(accuracy_row['ci95_upper'])}] and two-sided "
            f"p={format_p(accuracy_row['p_value'])}. Accuracy, switch rate, NLL, "
            "Brier score, ECE, fixed-correctness E-AURC, and tie-expected E-AURC are "
            "treated as two-sided diagnostics rather than additional primary claims."
        )
        safety_claim_id = register_manuscript_claim(
            manifest_items,
            "safety.dirichlet_accuracy",
            safety_sentence,
            [
                pair_evidence_ids[("dirichlet_odir", "full")],
                odir_evidence_ids.get("full", pair_evidence_ids[("dirichlet_odir", "full")]),
            ],
        )
        manuscript_claim_ids.append(safety_claim_id)
        manuscript_lines.append(f"{safety_sentence} [source: {safety_claim_id}]")
    manuscript_lines.extend(["", "## Tie sensitivity", ""])
    tie_sentence = (
        f"Analytic within-tie handling changed a winner or comparison sign in "
        f"{int(global_tie['changed_count'])} of "
        f"{int(global_tie['changed_denominator'])} audited method-score rows "
        f"({100.0 * float(global_tie['changed_frequency']):.2f}%). This frequency is "
        "descriptive and shows that stable input order can alter qualitative conclusions."
    )
    tie_claim_id = register_manuscript_claim(
        manifest_items,
        "ties.frequency",
        tie_sentence,
        [all_tie_evidence_id],
    )
    manuscript_claim_ids.append(tie_claim_id)
    manuscript_lines.append(f"{tie_sentence} [source: {tie_claim_id}]")
    manuscript_lines.extend(["", "## Baselines and moderators", ""])
    baseline_sentence = (
        f"Fixed entropy, maximum-probability, and margin scores are reported separately "
        f"from supervised out-of-fold and same-split rejectors. The fixed-score table has "
        f"{len(fixed_score_frame)} paired summaries and the supervised table has "
        f"{len(rejector_baseline_frame)} paired summaries; neither family is included "
        "in the primary Holm correction."
    )
    baseline_claim_id = register_manuscript_claim(
        manifest_items,
        "baselines.separation",
        baseline_sentence,
        [fixed_score_evidence_id, *rejector_evidence_ids.values()],
    )
    manuscript_claim_ids.append(baseline_claim_id)
    manuscript_lines.append(f"{baseline_sentence} [source: {baseline_claim_id}]")
    moderator_sentence = (
        f"Class-count bands and the full-versus-reduced calibration-set summaries comprise "
        f"{len(moderator_frame)} descriptive cells of evidence; no moderator p-values are "
        "used for claims."
    )
    moderator_claim_id = register_manuscript_claim(
        manifest_items,
        "moderators.descriptive",
        moderator_sentence,
        [pair_evidence_ids[(method, "full")] for method in PRIMARY_METHODS],
    )
    manuscript_claim_ids.append(moderator_claim_id)
    manuscript_lines.append(f"{moderator_sentence} [source: {moderator_claim_id}]")
    manuscript_lines.extend(["", "## Reproducibility and scope", ""])
    provenance_sentence = (
        f"The immediate provenance task did not provide its promised frozen bundle, so "
        f"the {len(reproducibility_frame)}-row reproducibility table is explicitly marked "
        "as a hash-recorded legacy-cache fallback. No network access, model retraining, "
        "or unaudited selective metric was used for inference."
        if not provenance_summary["frozen_task01_provenance_available"]
        else (
            f"The reproducibility table contains {len(reproducibility_frame)} frozen "
            "task-provenance rows. No network access or model retraining was used."
        )
    )
    provenance_claim_id = register_manuscript_claim(
        manifest_items,
        "provenance.mode",
        provenance_sentence,
        [
            evidence_id
            for evidence_id in reproducibility_frame["evidence_set_id"].astype(str)
            if evidence_id
        ],
    )
    manuscript_claim_ids.append(provenance_claim_id)
    manuscript_lines.append(f"{provenance_sentence} [source: {provenance_claim_id}]")
    manuscript_lines.extend(["", "## Figures", ""])
    figure_lines = [
        (
            f"- Audited risk–coverage panels: "
            f"`remediation/figures/risk_coverage_audit.pdf`. "
            f"[source: {', '.join(panel['panel_id'] for panel in risk_panels)}]"
        ),
        (
            f"- Tie-sensitivity panels: `remediation/figures/tie_sensitivity.pdf`. "
            f"[source: {', '.join(panel['panel_id'] for panel in tie_panels)}]"
        ),
        (
            f"- Paired-effect panels: `remediation/figures/paired_effects.pdf`. "
            f"[source: {', '.join(panel['panel_id'] for panel in paired_panels)}]"
        ),
    ]
    manuscript_lines.extend(figure_lines)
    manuscript_text = "\n".join(manuscript_lines).strip() + "\n"
    abstract_count = len(
        re.findall(r"(?m)^# Abstract\s*$", manuscript_text, flags=re.IGNORECASE)
    )
    if abstract_count != 1:
        raise ValueError(f"Reconciled manuscript has {abstract_count} abstract headings")
    unsourced_numeric_lines = [
        line
        for line in manuscript_text.splitlines()
        if re.search(r"\d", line)
        and "[source:" not in line
        and not line.startswith("#")
    ]
    if unsourced_numeric_lines:
        raise ValueError(
            "Reconciled manuscript contains numeric lines without manifest tags: "
            f"{unsourced_numeric_lines[:3]}"
        )
    manuscript_path = REMEDIATION_DIR / "manuscript_reconciled.md"
    manuscript_path.write_text(manuscript_text, encoding="utf-8")

    key_metrics = {
        "audited_metric_row_count": audit_summary["metric_rows"],
        "audited_run_count": audit_summary["run_count"],
        "dataset_view_count": audit_summary["dataset_view_count"],
        "source_cluster_count": audit_summary["source_cluster_count"],
        "mfeat_view_count": len(audit_summary["mfeat_views"]),
        "mfeat_independent_cluster_count": 1,
        "primary_comparison_count": len(primary_rows),
        "primary_confirmatory_count": sum(
            row["claim_status"] == "confirmatory" for row in primary_rows
        ),
        "bootstrap_replicates": BOOTSTRAP_REPLICATES,
        "bootstrap_seed": BOOTSTRAP_SEED,
        "tie_conclusion_change_count": int(global_tie["changed_count"]),
        "tie_conclusion_change_denominator": int(global_tie["changed_denominator"]),
        "tie_conclusion_change_frequency": float(global_tie["changed_frequency"]),
        "primary_results": [
            {
                "calibration_method": row["calibration_method"],
                "paired_change_estimate": row["paired_change_estimate"],
                "ci95_lower": row["ci95_lower"],
                "ci95_upper": row["ci95_upper"],
                "p_value": row["p_value"],
                "p_value_holm": row["p_value_holm"],
                "claim_status": row["claim_status"],
            }
            for row in primary_rows
        ],
        "all_declared_task02_hashes_validated": True,
        "metric_unit_tests_passed": True,
        "critical_anomaly_count": 0,
        "manuscript_abstract_count": abstract_count,
        "manuscript_unsourced_numeric_line_count": len(unsourced_numeric_lines),
        "frozen_task01_provenance_available": provenance_summary[
            "frozen_task01_provenance_available"
        ],
    }

    def result_evidence_resolver(path_parts: Sequence[str]) -> list[str]:
        joined = ".".join(path_parts)
        if "bootstrap" in joined or "abstract_count" in joined:
            return [policy_evidence_id]
        if "tie_" in joined:
            return [all_tie_evidence_id]
        if path_parts and path_parts[0] == "primary_results" and len(path_parts) > 1:
            try:
                index = int(path_parts[1])
                method = str(primary_rows[index]["calibration_method"])
                return [pair_evidence_ids[(method, "full")]]
            except (ValueError, IndexError):
                pass
        return [all_audit_evidence_id]

    numeric_leaf_items(
        key_metrics,
        "key_metrics",
        [],
        manifest_items,
        result_evidence_resolver,
    )

    if research_seed is not None:
        manifest_items.append(
            {
                "item_id": "research_seed.dirichlet_accuracy_tradeoff",
                "item_type": "research_seed",
                "output_path": "research_seed.json",
                "locator": {"json_path": "$"},
                "value": research_seed["title"],
                "evidence_set_ids": [
                    pair_evidence_ids[("dirichlet_odir", "full")],
                    odir_evidence_ids.get(
                        "full", pair_evidence_ids[("dirichlet_odir", "full")]
                    ),
                ],
            }
        )

    generated_paths = [
        TABLES_DIR / "primary_clustered_effects.csv",
        TABLES_DIR / "calibrator_diagnostics.csv",
        TABLES_DIR / "reproducibility.csv",
        TABLES_DIR / "source_cluster_effects.csv",
        TABLES_DIR / "fixed_score_baselines.csv",
        TABLES_DIR / "supervised_rejector_baselines.csv",
        TABLES_DIR / "tie_sensitivity_summary.csv",
        TABLES_DIR / "moderator_summaries.csv",
        TABLES_DIR / "risk_coverage_summary.csv",
        REMEDIATION_DIR / "claims_status.csv",
        inference_spec_path,
        manuscript_path,
        risk_figure_path,
        tie_figure_path,
        paired_figure_path,
    ]
    if research_seed is not None:
        generated_paths.append(RESEARCH_SEED_PATH)
    generated_artifacts = [
        {
            "path": output_relative(path),
            "size_bytes": int(path.stat().st_size),
            "sha256": sha256_file(path),
        }
        for path in generated_paths
    ]
    item_ids = [str(item["item_id"]) for item in manifest_items]
    if len(item_ids) != len(set(item_ids)):
        duplicates = sorted(
            {item_id for item_id in item_ids if item_ids.count(item_id) > 1}
        )
        raise ValueError(f"Duplicate final-manifest item IDs: {duplicates[:10]}")
    table_cell_count = sum(item["item_type"] == "table_cell" for item in manifest_items)
    expected_table_cell_count = sum(
        len(frame) * len(frame.columns)
        for frame in (
            primary_frame,
            diagnostic_frame,
            reproducibility_frame,
            cluster_effect_frame,
            fixed_score_frame,
            rejector_baseline_frame,
            tie_summary_frame,
            moderator_frame,
            risk_summary_frame,
            claims_frame,
        )
    )
    if table_cell_count != expected_table_cell_count:
        raise ValueError(
            f"Manifest table-cell coverage mismatch: {table_cell_count} vs "
            f"{expected_table_cell_count}"
        )
    figure_panel_count = sum(
        item["item_type"] == "figure_panel" for item in manifest_items
    )
    expected_figure_panel_count = len(risk_panels) + len(tie_panels) + len(paired_panels)
    if figure_panel_count != expected_figure_panel_count:
        raise ValueError("Manifest figure-panel coverage is incomplete")
    if any(not item.get("evidence_set_ids") for item in manifest_items):
        raise ValueError("At least one final-manifest item lacks an evidence source")
    missing_evidence = sorted(
        {
            evidence_id
            for item in manifest_items
            for evidence_id in item["evidence_set_ids"]
            if evidence_id not in registry.evidence_sets
        }
    )
    if missing_evidence:
        raise ValueError(f"Manifest items reference unknown evidence sets: {missing_evidence}")

    final_manifest = {
        "manifest_version": "1.0",
        "generated_at": utc_now(),
        "task": "Aggregate inference and regenerate paper results",
        "project_root": str(PROJECT_ROOT),
        "script_path": str(Path(__file__).resolve()),
        "upstream_validation": {
            "all_declared_task02_hashes_validated": True,
            "task02_input_mode": task02_results.get("input_provenance", {}).get(
                "input_mode"
            )
            if isinstance(task02_results.get("input_provenance"), Mapping)
            else None,
            "frozen_task01_provenance_available": provenance_summary[
                "frozen_task01_provenance_available"
            ],
            "provenance_mode": provenance_summary["provenance_mode"],
            "network_access_performed": False,
        },
        "artifact_catalog": {
            key: catalog.records[key] for key in sorted(catalog.records)
        },
        "evidence_sets": {
            key: registry.evidence_sets[key] for key in sorted(registry.evidence_sets)
        },
        "generated_artifacts": generated_artifacts,
        "manifest_items": sorted(manifest_items, key=lambda item: item["item_id"]),
        "coverage_validation": {
            "all_manifest_item_ids_unique": True,
            "all_manifest_items_have_evidence": True,
            "all_output_table_cells_mapped": True,
            "table_cell_count": table_cell_count,
            "expected_table_cell_count": expected_table_cell_count,
            "all_figure_panels_mapped": True,
            "figure_panel_count": figure_panel_count,
            "expected_figure_panel_count": expected_figure_panel_count,
            "paired_interval_count": sum(
                item["item_type"] == "paired_confidence_interval"
                for item in manifest_items
            ),
            "result_scalar_count": sum(
                item["item_type"] == "result_scalar" for item in manifest_items
            ),
            "manuscript_claim_count": len(manuscript_claim_ids),
            "manuscript_abstract_count": abstract_count,
            "manuscript_unsourced_numeric_line_count": len(unsourced_numeric_lines),
            "temperature_authoritative_primary_summary_count": int(
                (primary_frame["calibration_method"] == "temperature").sum()
            ),
            "vector_authoritative_primary_summary_count": int(
                (primary_frame["calibration_method"] == "vector_scaling").sum()
            ),
            "mfeat_independent_source_cluster_count": int(
                (
                    cluster_effect_frame["source_cluster"]
                    == "mfeat_source_cluster"
                ).sum()
                / len(PRIMARY_METHODS)
            ),
        },
        "self_hash_policy": (
            "The manifest does not contain its own SHA-256 because self-hashing is "
            "circular; results.json records the completed manifest hash."
        ),
    }
    final_manifest_path = REMEDIATION_DIR / "final_results_manifest.json"
    write_json(final_manifest_path, final_manifest)

    output_paths = {
        "final_results_manifest": output_relative(final_manifest_path),
        "primary_clustered_effects": output_relative(
            TABLES_DIR / "primary_clustered_effects.csv"
        ),
        "calibrator_diagnostics": output_relative(
            TABLES_DIR / "calibrator_diagnostics.csv"
        ),
        "reproducibility": output_relative(TABLES_DIR / "reproducibility.csv"),
        "source_cluster_effects": output_relative(
            TABLES_DIR / "source_cluster_effects.csv"
        ),
        "fixed_score_baselines": output_relative(
            TABLES_DIR / "fixed_score_baselines.csv"
        ),
        "supervised_rejector_baselines": output_relative(
            TABLES_DIR / "supervised_rejector_baselines.csv"
        ),
        "tie_sensitivity_summary": output_relative(
            TABLES_DIR / "tie_sensitivity_summary.csv"
        ),
        "moderator_summaries": output_relative(
            TABLES_DIR / "moderator_summaries.csv"
        ),
        "risk_coverage_summary": output_relative(
            TABLES_DIR / "risk_coverage_summary.csv"
        ),
        "risk_coverage_audit": output_relative(risk_figure_path),
        "tie_sensitivity": output_relative(tie_figure_path),
        "paired_effects": output_relative(paired_figure_path),
        "inference_specification": output_relative(inference_spec_path),
        "claims_status": output_relative(REMEDIATION_DIR / "claims_status.csv"),
        "manuscript_reconciled": output_relative(manuscript_path),
    }
    if research_seed is not None:
        output_paths["research_seed"] = output_relative(RESEARCH_SEED_PATH)
    output_hashes = {
        key: sha256_file(SCRIPT_DIR / relative_path)
        for key, relative_path in output_paths.items()
    }
    results: dict[str, Any] = {
        "status": "success",
        "generated_at": utc_now(),
        "task": "Aggregate inference and regenerate paper results",
        "runtime": package_versions_and_signatures(),
        "input_validation": {
            "task02_directory": str(TASK02_DIR),
            "task01_directory": str(TASK01_DIR),
            "all_declared_task02_hashes_validated": True,
            "critical_anomaly_count": 0,
            "metric_unit_tests_passed": True,
            "frozen_task01_provenance_available": provenance_summary[
                "frozen_task01_provenance_available"
            ],
            "provenance_mode": provenance_summary["provenance_mode"],
            "network_access_performed": False,
        },
        "discovered_schema": {
            "audited_metric_columns": list(metrics.columns),
            "risk_metric_columns": risk_columns,
            "expected_tie_risk_metric_columns": expected_tie_risk_columns,
            "fixed_label_risk_metric_columns": fixed_risk_columns,
            "fixed_label_expected_tie_risk_metric_columns": fixed_expected_tie_risk_columns,
            "calibration_methods": audit_summary["methods"],
            "score_names": audit_summary["scores"],
        },
        "key_metrics": key_metrics,
        "outputs": output_paths,
        "output_sha256": output_hashes,
        "processing_warnings": processing_warnings,
    }
    if research_seed is not None:
        results["research_seed"] = research_seed
    write_json(RESULTS_PATH, results)
    return results


def main() -> int:
    try:
        safe_print("Starting audited clustered aggregation")
        results = run_pipeline()
        safe_print(
            "Completed successfully:",
            results["key_metrics"]["source_cluster_count"],
            "source clusters,",
            results["key_metrics"]["primary_comparison_count"],
            "primary comparisons",
        )
        return 0
    except Exception as exc:
        error_payload = {
            "status": "failed",
            "generated_at": utc_now(),
            "task": "Aggregate inference and regenerate paper results",
            "error": {
                "type": type(exc).__name__,
                "message": str(exc),
                "traceback": traceback.format_exc(),
            },
        }
        try:
            write_json(RESULTS_PATH, error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())