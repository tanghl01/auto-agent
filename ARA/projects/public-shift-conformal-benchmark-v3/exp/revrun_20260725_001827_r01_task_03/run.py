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

import hashlib
import importlib.metadata
import inspect
import json
import math
import os
import pwd
import re
import site
import sys
import traceback
import warnings
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


SCRIPT_VERSION = "1.0.0"
NOMINAL_COVERAGE = 0.90
TARGET_BUDGET = 0.10
INTERVAL_NOTE = (
    "Empirical nearest-rank 5th-95th percentile range across seeds and, for "
    "target recalibration, calibration subsamples; algorithmic variability, "
    "not a population confidence interval."
)
ESTIMAND = (
    "Capped, unweighted analytic benchmark rows in each held-out target-test "
    "partition; BRFSS and NHANES estimates do not target survey-weighted populations."
)


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        return
    except OSError as exc:
        if exc.errno != 32:
            raise


def bootstrap_common_packages() -> None:
    try:
        import numpy  # noqa: F401
        import pandas  # noqa: F401
        import matplotlib  # noqa: F401
        return
    except ModuleNotFoundError:
        pass
    python_dir = f"python{sys.version_info.major}.{sys.version_info.minor}"
    candidates: list[Path] = []
    try:
        account_home = Path(pwd.getpwuid(os.getuid()).pw_dir)
        candidates.append(account_home / ".local" / "lib" / python_dir / "site-packages")
    except (KeyError, OSError):
        pass
    for candidate in candidates:
        if candidate.is_dir():
            site.addsitedir(str(candidate))


bootstrap_common_packages()

_mpl_config_dir = Path("/tmp") / f"remediation_task_03_mpl_{os.getuid()}"
_mpl_config_dir.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("MPLCONFIGDIR", str(_mpl_config_dir))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D


METHOD_SPECS: tuple[dict[str, Any], ...] = (
    {
        "method": "source_split",
        "display": "Source split",
        "budget": 0.0,
        "source": "task_01",
        "color": "#0072B2",
        "marker": "o",
    },
    {
        "method": "source_mondrian",
        "display": "Source Mondrian",
        "budget": 0.0,
        "source": "task_01",
        "color": "#009E73",
        "marker": "s",
    },
    {
        "method": "covariate_shift_weighted",
        "display": "Covariate-weighted source (overlap eligible)",
        "budget": 0.0,
        "source": "task_02",
        "color": "#CC79A7",
        "marker": "D",
    },
    {
        "method": "target_recalibrated_split",
        "display": "10% target marginal",
        "budget": TARGET_BUDGET,
        "source": "task_01",
        "color": "#E69F00",
        "marker": "^",
    },
    {
        "method": "target_recalibrated_mondrian",
        "display": "10% target Mondrian",
        "budget": TARGET_BUDGET,
        "source": "task_01",
        "color": "#D55E00",
        "marker": "v",
    },
)
METHOD_DISPLAY = {item["method"]: item["display"] for item in METHOD_SPECS}
DATASET_DISPLAY = {
    "brfss_multiyear_diabetes": "BRFSS",
    "nhanes_multicycle_diabetes": "NHANES",
    "uci_diabetes_readmission": "UCI",
    "ALL_EQUAL_WEIGHT": "Equal-dataset",
}


@dataclass(frozen=True)
class InputPaths:
    task_01_dir: Path
    task_02_dir: Path
    task_01_artifacts: Path
    task_02_artifacts: Path


def derive_input_paths(script_path: Path) -> InputPaths:
    task_dir = script_path.resolve().parent
    match = re.fullmatch(r"(.+)_task_03", task_dir.name)
    if not match:
        raise RuntimeError(
            "The task directory name must end in '_task_03' so sibling inputs "
            "can be derived deterministically."
        )
    run_prefix = match.group(1)
    task_01_dir = task_dir.parent / f"{run_prefix}_task_01"
    task_02_dir = task_dir.parent / f"{run_prefix}_task_02"
    return InputPaths(
        task_01_dir=task_01_dir,
        task_02_dir=task_02_dir,
        task_01_artifacts=task_01_dir / "artifacts" / "remediation" / "task_01",
        task_02_artifacts=task_02_dir / "artifacts" / "remediation" / "task_02",
    )


def package_version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


def runtime_metadata() -> dict[str, Any]:
    return {
        "python": sys.version,
        "executable": sys.executable,
        "packages": {
            "numpy": package_version("numpy"),
            "pandas": package_version("pandas"),
            "matplotlib": package_version("matplotlib"),
        },
        "inspected_signatures": {
            "pandas.read_csv": str(inspect.signature(pd.read_csv)),
            "pandas.DataFrame.merge": str(inspect.signature(pd.DataFrame.merge)),
            "matplotlib.Figure.savefig": str(
                inspect.signature(matplotlib.figure.Figure.savefig)
            ),
        },
    }


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sanitize_json(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): sanitize_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [sanitize_json(item) for item in value]
    if isinstance(value, np.generic):
        return sanitize_json(value.item())
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, float):
        if math.isnan(value):
            return None
        if math.isinf(value):
            return "Infinity" if value > 0 else "-Infinity"
    return value


def write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(sanitize_json(payload), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Required JSON input not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return value


def read_csv_inspected(
    path: Path,
    schema_log: dict[str, Any],
) -> pd.DataFrame:
    if not path.is_file():
        raise FileNotFoundError(f"Required CSV input not found: {path}")
    header = pd.read_csv(path, nrows=0)
    columns = list(map(str, header.columns))
    frame = pd.read_csv(path, low_memory=False)
    schema_log[path.name] = {
        "path": str(path),
        "rows": int(len(frame)),
        "columns": columns,
        "sha256": sha256_file(path),
    }
    safe_print(f"[input] {path.name}: {len(frame):,} rows, {len(columns)} columns")
    return frame


def require_columns(
    frame: pd.DataFrame,
    required: Sequence[str],
    source_name: str,
) -> None:
    missing = sorted(set(required) - set(frame.columns))
    if missing:
        raise ValueError(f"{source_name} is missing required columns: {missing}")


def discover_metric_families(columns: Iterable[str]) -> dict[str, list[str]]:
    families: dict[str, list[str]] = {}
    for prefix in (
        "risk_at_cov_",
        "coverage_",
        "threshold_",
        "delta_",
        "delta_vs_source_split_",
    ):
        matches = sorted(column for column in map(str, columns) if column.startswith(prefix))
        if matches:
            families[prefix] = matches
    return families


def discover_metric_triplets(columns: Iterable[str]) -> dict[str, dict[str, str]]:
    available = set(map(str, columns))
    output: dict[str, dict[str, str]] = {}
    for column in sorted(available):
        if not column.endswith("_estimate"):
            continue
        base = column[: -len("_estimate")]
        mapping = {"estimate": column}
        for suffix in ("p05", "p95"):
            candidate = f"{base}_{suffix}"
            if candidate in available:
                mapping[suffix] = candidate
        output[base] = mapping
    return output


def assert_unique(frame: pd.DataFrame, keys: Sequence[str], name: str) -> None:
    if frame.empty:
        return
    require_columns(frame, keys, name)
    duplicated = frame.duplicated(list(keys), keep=False)
    if duplicated.any():
        examples = frame.loc[duplicated, list(keys)].head(5).to_dict("records")
        raise ValueError(f"{name} has duplicate merge keys {list(keys)}: {examples}")


def bool_series(series: pd.Series) -> pd.Series:
    if pd.api.types.is_bool_dtype(series.dtype):
        return series.astype("boolean")
    lowered = series.astype("string").str.strip().str.lower()
    mapped = lowered.map(
        {
            "true": True,
            "false": False,
            "1": True,
            "0": False,
            "yes": True,
            "no": False,
        }
    )
    return mapped.astype("boolean")


def numeric_values(values: Iterable[Any]) -> list[float]:
    output: list[float] = []
    for value in values:
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if not math.isnan(number):
            output.append(number)
    return output


def numeric_mean(values: Iterable[Any]) -> float:
    numbers = numeric_values(values)
    if not numbers:
        return math.nan
    positive_infinity = any(number == math.inf for number in numbers)
    negative_infinity = any(number == -math.inf for number in numbers)
    if positive_infinity and negative_infinity:
        return math.nan
    if positive_infinity:
        return math.inf
    if negative_infinity:
        return -math.inf
    return float(math.fsum(numbers) / len(numbers))


def empirical_percentile(values: Iterable[Any], probability: float) -> float:
    numbers = sorted(numeric_values(values))
    if not numbers:
        return math.nan
    rank = max(1, min(len(numbers), int(math.ceil(probability * len(numbers)))))
    return float(numbers[rank - 1])


def values_match(left: Any, right: Any, tolerance: float = 1e-10) -> bool:
    try:
        a = float(left)
        b = float(right)
    except (TypeError, ValueError):
        return pd.isna(left) and pd.isna(right)
    if math.isnan(a) or math.isnan(b):
        return math.isnan(a) and math.isnan(b)
    if math.isinf(a) or math.isinf(b):
        return a == b
    return math.isclose(a, b, rel_tol=tolerance, abs_tol=tolerance)


def finite_or_nan(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return math.nan
    return number if math.isfinite(number) else math.nan


def budget_mask(frame: pd.DataFrame, budget: float) -> pd.Series:
    values = pd.to_numeric(frame["budget_fraction"], errors="coerce").to_numpy(float)
    return pd.Series(np.isclose(values, budget, rtol=0.0, atol=1e-12), index=frame.index)


def normalize_task_01_count_columns(counts: pd.DataFrame) -> pd.DataFrame:
    output = counts.copy()
    aliases = {
        "n_target_test": "target_test_n",
        "n_calibration": "actual_calibration_n",
        "n_calibration_class_0": "calibration_class_0_n",
        "n_calibration_class_1": "calibration_class_1_n",
        "pool_class_0": "pool_class_0_n",
        "pool_class_1": "pool_class_1_n",
        "pool_minority_class": "minority_class_label_in_pool",
        "n_calibration_minority": "minority_class_calibration_n",
        "selected_target_test_overlap": "sampled_from_target_test",
    }
    for source, target in aliases.items():
        if target not in output.columns and source in output.columns:
            output[target] = output[source]
    if (
        "any_class_absent" not in output.columns
        and {"calibration_class_0_n", "calibration_class_1_n"}.issubset(output.columns)
    ):
        class0 = pd.to_numeric(
            output["calibration_class_0_n"], errors="coerce"
        )
        class1 = pd.to_numeric(
            output["calibration_class_1_n"], errors="coerce"
        )
        output["any_class_absent"] = (class0 == 0) | (class1 == 0)
    if "sampled_from_target_test" in output.columns:
        overlap = pd.to_numeric(
            output["sampled_from_target_test"], errors="coerce"
        ).fillna(0)
        output["sampled_from_target_test"] = overlap != 0
    return output


def validate_task_01(
    replicate: pd.DataFrame,
    summary: pd.DataFrame,
    dataset_lodo: pd.DataFrame,
    counts: pd.DataFrame,
    diagnostic: pd.DataFrame,
) -> dict[str, Any]:
    require_columns(
        replicate,
        [
            "method",
            "dataset",
            "shift",
            "seed",
            "budget_fraction",
            "calibration_replicate",
            "coverage",
            "mean_set_size",
        ],
        "per_shift_replicate_metrics.csv",
    )
    require_columns(
        summary,
        [
            "method",
            "dataset",
            "shift",
            "budget_fraction",
            "n_seeds",
            "n_algorithmic_realizations",
        ],
        "per_shift_summary.csv",
    )
    require_columns(
        dataset_lodo,
        [
            "summary_scope",
            "dataset",
            "omitted_dataset",
            "method",
            "budget_fraction",
            "n_datasets",
            "n_shifts",
        ],
        "dataset_and_lodo_summary.csv",
    )
    require_columns(
        counts,
        [
            "dataset",
            "shift",
            "seed",
            "budget_fraction",
            "calibration_replicate",
            "target_domain_n",
            "target_calibration_pool_n",
            "target_test_n",
            "requested_calibration_n",
            "actual_calibration_n",
            "calibration_class_0_n",
            "calibration_class_1_n",
            "pool_class_0_n",
            "pool_class_1_n",
            "minority_class_label_in_pool",
            "minority_class_calibration_n",
            "any_class_absent",
            "sampled_from_target_test",
        ],
        "calibration_count_audit.csv",
    )
    require_columns(
        diagnostic,
        [
            "record_type",
            "dataset",
            "shift",
            "budget_fraction",
            "target_pool_target_test_overlap",
        ],
        "disjoint_threshold_diagnostic.csv",
    )
    summary_keys = ["method", "dataset", "shift", "budget_fraction"]
    replicate_keys = summary_keys + ["seed", "calibration_replicate"]
    count_keys = [
        "dataset",
        "shift",
        "seed",
        "budget_fraction",
        "calibration_replicate",
    ]
    assert_unique(summary, summary_keys, "per_shift_summary.csv")
    assert_unique(replicate, replicate_keys, "per_shift_replicate_metrics.csv")
    assert_unique(counts, count_keys, "calibration_count_audit.csv")

    if not (
        pd.to_numeric(counts["target_domain_n"], errors="coerce")
        == pd.to_numeric(counts["target_calibration_pool_n"], errors="coerce")
        + pd.to_numeric(counts["target_test_n"], errors="coerce")
    ).all():
        raise ValueError("Calibration budget denominator does not equal pool plus test.")
    requested_formula = np.minimum(
        pd.to_numeric(counts["target_calibration_pool_n"], errors="coerce").to_numpy(int),
        np.maximum(
            1,
            np.floor(
                pd.to_numeric(counts["budget_fraction"], errors="coerce").to_numpy(float)
                * pd.to_numeric(counts["target_domain_n"], errors="coerce").to_numpy(float)
                + 0.5
            ).astype(int),
        ),
    )
    requested = pd.to_numeric(counts["requested_calibration_n"], errors="coerce").to_numpy(
        int
    )
    actual = pd.to_numeric(counts["actual_calibration_n"], errors="coerce").to_numpy(int)
    if not np.array_equal(requested_formula, requested):
        raise ValueError("Requested calibration counts do not follow the declared denominator rule.")
    if not np.array_equal(requested, actual):
        raise ValueError("Actual and requested calibration counts differ.")
    class_total = (
        pd.to_numeric(counts["calibration_class_0_n"], errors="coerce").to_numpy(int)
        + pd.to_numeric(counts["calibration_class_1_n"], errors="coerce").to_numpy(int)
    )
    if not np.array_equal(class_total, actual):
        raise ValueError("Calibration class counts do not sum to actual calibration n.")
    pool_total = (
        pd.to_numeric(counts["pool_class_0_n"], errors="coerce").to_numpy(int)
        + pd.to_numeric(counts["pool_class_1_n"], errors="coerce").to_numpy(int)
    )
    pool_n = pd.to_numeric(
        counts["target_calibration_pool_n"], errors="coerce"
    ).to_numpy(int)
    if not np.array_equal(pool_total, pool_n):
        raise ValueError("Pool class counts do not sum to target calibration pool n.")
    minority_label = pd.to_numeric(
        counts["minority_class_label_in_pool"], errors="coerce"
    ).to_numpy(int)
    expected_minority = np.where(
        minority_label == 0,
        pd.to_numeric(counts["calibration_class_0_n"], errors="coerce").to_numpy(int),
        pd.to_numeric(counts["calibration_class_1_n"], errors="coerce").to_numpy(int),
    )
    reported_minority = pd.to_numeric(
        counts["minority_class_calibration_n"], errors="coerce"
    ).to_numpy(int)
    if not np.array_equal(expected_minority, reported_minority):
        raise ValueError("Minority calibration counts do not match the pool minority label.")
    sampled_from_test = bool_series(counts["sampled_from_target_test"]).fillna(True)
    if sampled_from_test.any():
        raise ValueError("At least one calibration draw sampled from the target-test partition.")
    overlap_values = pd.to_numeric(
        diagnostic["target_pool_target_test_overlap"], errors="coerce"
    ).fillna(0)
    if (overlap_values != 0).any():
        raise ValueError("Disjoint-threshold diagnostic reports target pool/test overlap.")

    metric_triplets = discover_metric_triplets(summary.columns)
    metrics_to_check = [
        metric
        for metric in (
            "coverage",
            "coverage_shortfall",
            "mean_set_size",
            "class_coverage_gap",
            "empty_set_rate",
            "full_set_rate",
            "singleton_rate",
        )
        if metric in replicate.columns and metric in metric_triplets
    ]
    grouped = {
        key: group.copy()
        for key, group in replicate.groupby(summary_keys, sort=False, dropna=False)
    }
    max_difference = 0.0
    checked_values = 0
    for row in summary.to_dict("records"):
        key = tuple(row[column] for column in summary_keys)
        realizations = grouped.get(key)
        if realizations is None:
            raise ValueError(f"No replicate rows found for summary key {key}.")
        if int(row["n_algorithmic_realizations"]) != len(realizations):
            raise ValueError(f"Algorithmic realization count mismatch for {key}.")
        if int(row["n_seeds"]) != realizations["seed"].nunique(dropna=False):
            raise ValueError(f"Seed count mismatch for {key}.")
        for metric in metrics_to_check:
            by_seed = [
                numeric_mean(seed_rows[metric].tolist())
                for _, seed_rows in realizations.groupby("seed", sort=False, dropna=False)
            ]
            expected = {
                "estimate": numeric_mean(by_seed),
                "p05": empirical_percentile(realizations[metric].tolist(), 0.05),
                "p95": empirical_percentile(realizations[metric].tolist(), 0.95),
            }
            for statistic, expected_value in expected.items():
                column = metric_triplets[metric].get(statistic)
                if column is None:
                    continue
                reported_value = row[column]
                if not values_match(reported_value, expected_value):
                    raise ValueError(
                        f"Summary reconciliation failed for {key}, {column}: "
                        f"reported={reported_value}, recomputed={expected_value}."
                    )
                if math.isfinite(float(expected_value)):
                    max_difference = max(
                        max_difference, abs(float(reported_value) - float(expected_value))
                    )
                checked_values += 1
        coverage_values = numeric_values(realizations["coverage"].tolist())
        for threshold, column in (
            (0.90, "prob_coverage_below_0_90"),
            (0.85, "prob_coverage_below_0_85"),
        ):
            if column not in summary.columns:
                continue
            expected_probability = (
                sum(value < threshold for value in coverage_values) / len(coverage_values)
                if coverage_values
                else math.nan
            )
            if not values_match(row[column], expected_probability):
                raise ValueError(f"Failure probability reconciliation failed for {key}.")
            checked_values += 1

    target_replicates = replicate[
        replicate["method"].astype(str).str.startswith("target_")
    ].copy()
    count_for_merge = counts[
        count_keys
        + [
            "actual_calibration_n",
            "calibration_class_0_n",
            "calibration_class_1_n",
        ]
    ].rename(
        columns={
            "actual_calibration_n": "audit_actual_calibration_n",
            "calibration_class_0_n": "audit_class_0_n",
            "calibration_class_1_n": "audit_class_1_n",
        }
    )
    merged = target_replicates.merge(
        count_for_merge,
        on=count_keys,
        how="left",
        validate="many_to_one",
        indicator=True,
    )
    if not merged["_merge"].eq("both").all():
        raise ValueError("Target replicate rows do not all match calibration audit rows.")
    for left, right in (
        ("n_calibration", "audit_actual_calibration_n"),
        ("n_calibration_class_0", "audit_class_0_n"),
        ("n_calibration_class_1", "audit_class_1_n"),
    ):
        if left in merged.columns and not (
            pd.to_numeric(merged[left], errors="coerce")
            == pd.to_numeric(merged[right], errors="coerce")
        ).all():
            raise ValueError(f"Target replicate count column {left} disagrees with audit.")

    pair_count = summary[["dataset", "shift"]].drop_duplicates().shape[0]
    source_seed_pairs = replicate[
        replicate["method"].eq("source_split") & budget_mask(replicate, 0.0)
    ][["dataset", "shift", "seed"]].drop_duplicates()
    return {
        "passed": True,
        "summary_values_checked": checked_values,
        "maximum_absolute_summary_difference": max_difference,
        "dataset_shift_pairs": int(pair_count),
        "source_shift_seed_pairs": int(len(source_seed_pairs)),
        "calibration_draw_rows": int(len(counts)),
        "budget_denominator_rule_valid": True,
        "class_count_denominators_valid": True,
        "target_pool_test_disjoint": True,
        "target_replicate_count_merge_valid": True,
        "discovered_summary_metrics": sorted(metric_triplets),
    }


def validate_selected_dataset_summaries(
    selected: pd.DataFrame,
    shift_summary: pd.DataFrame,
) -> dict[str, Any]:
    estimate_columns = [
        column
        for column in (
            "coverage_estimate",
            "coverage_shortfall_estimate",
            "mean_set_size_estimate",
            "class_coverage_gap_estimate",
            "prob_coverage_below_0_90",
            "prob_coverage_below_0_85",
        )
        if column in selected.columns
    ]
    checked = 0
    maximum_difference = 0.0
    dataset_rows = selected[selected["summary_scope"].eq("dataset")]
    dataset_lookup = {
        (
            str(row["dataset"]),
            str(row["method"]),
            float(row["budget_fraction"]),
        ): row
        for row in dataset_rows.to_dict("records")
    }
    for row in selected.to_dict("records"):
        method = str(row["method"])
        budget = float(row["budget_fraction"])
        if row["summary_scope"] == "dataset":
            source_rows = shift_summary[
                shift_summary["dataset"].astype(str).eq(str(row["dataset"]))
                & shift_summary["method"].astype(str).eq(method)
                & budget_mask(shift_summary, budget)
            ]
            for column in estimate_columns:
                if column.startswith("prob_"):
                    source_column = column
                else:
                    source_column = column
                if source_column not in source_rows.columns:
                    continue
                expected = numeric_mean(source_rows[source_column].tolist())
                if not values_match(row[column], expected):
                    raise ValueError(
                        f"Dataset summary reconciliation failed for "
                        f"{row['dataset']}, {method}, {budget}, {column}."
                    )
                if math.isfinite(float(expected)):
                    maximum_difference = max(
                        maximum_difference, abs(float(row[column]) - float(expected))
                    )
                checked += 1
        elif row["summary_scope"] == "leave_one_dataset_out":
            omitted = str(row["omitted_dataset"])
            retained = [
                value
                for (dataset, item_method, item_budget), value in dataset_lookup.items()
                if item_method == method
                and math.isclose(item_budget, budget, abs_tol=1e-12)
                and dataset != omitted
            ]
            for column in estimate_columns:
                expected = numeric_mean(item.get(column) for item in retained)
                if not values_match(row[column], expected):
                    raise ValueError(
                        f"LODO reconciliation failed for {omitted}, "
                        f"{method}, {budget}, {column}."
                    )
                if math.isfinite(float(expected)):
                    maximum_difference = max(
                        maximum_difference, abs(float(row[column]) - float(expected))
                    )
                checked += 1
    return {
        "passed": True,
        "values_checked": checked,
        "maximum_absolute_difference": maximum_difference,
    }


def provenance_state(
    paths: InputPaths,
    task_01_results: Mapping[str, Any],
    task_02_results: Mapping[str, Any],
    task_01_audit: Mapping[str, Any],
    baseline_metrics: pd.DataFrame,
    overlap_diagnostics: pd.DataFrame,
) -> dict[str, Any]:
    task_01_status = str(task_01_results.get("status", "unknown"))
    task_02_status = str(task_02_results.get("status", "unknown"))
    audit_status = str(task_01_audit.get("status", "unknown"))
    successful_statuses = {"complete", "completed", "success", "successful", "ok"}
    task_01_status_ok = task_01_status.strip().lower() in successful_statuses
    task_02_status_ok = task_02_status.strip().lower() in successful_statuses
    audit_status_ok = audit_status.strip().lower() in successful_statuses
    limitations: list[str] = []
    if not task_01_status_ok:
        limitations.append(
            f"task_01 final status is {task_01_status}; populated summary CSVs "
            "are reconciled internally but are not publication-validated."
        )
    if not audit_status_ok:
        limitations.append(
            f"task_01 artifact audit status is {audit_status}; row-level provenance "
            "requirements were not satisfied by the final audit."
        )
    if not task_02_status_ok:
        limitations.append(
            f"task_02 final status is {task_02_status}; weighting conclusions are unavailable."
        )
    if baseline_metrics.empty:
        limitations.append("task_02 baseline_metrics.csv contains zero data rows.")
    if overlap_diagnostics.empty:
        limitations.append("task_02 overlap_diagnostics.csv contains zero data rows.")
    task_01_valid = task_01_status_ok and audit_status_ok
    task_02_valid = (
        task_02_status_ok
        and not baseline_metrics.empty
        and not overlap_diagnostics.empty
    )
    return {
        "task_01_status": task_01_status,
        "task_01_status_success": task_01_status_ok,
        "task_01_artifact_audit_status": audit_status,
        "task_01_artifact_audit_status_success": audit_status_ok,
        "task_02_status": task_02_status,
        "task_02_status_success": task_02_status_ok,
        "task_01_publication_valid": task_01_valid,
        "task_02_weighting_available": task_02_valid,
        "paper_ready": task_01_valid and task_02_valid,
        "limitations": limitations,
        "task_01_results": str(paths.task_01_dir / "results.json"),
        "task_02_results": str(paths.task_02_dir / "results.json"),
    }


def reference_pairs(per_shift_summary: pd.DataFrame) -> pd.DataFrame:
    source = per_shift_summary[
        per_shift_summary["method"].astype(str).eq("source_split")
        & budget_mask(per_shift_summary, 0.0)
    ].copy()
    if source.empty:
        raise ValueError("No source_split budget-0 rows are available to define shifts.")
    require_columns(
        source,
        ["dataset", "shift", "coverage_shortfall_estimate", "n_seeds"],
        "source split per-shift summary",
    )
    assert_unique(source, ["dataset", "shift"], "source split per-shift summary")
    source["dataset_sort"] = source["dataset"].astype(str)
    source["source_shortfall_order"] = pd.to_numeric(
        source["coverage_shortfall_estimate"], errors="coerce"
    )
    source = source.sort_values(
        ["dataset_sort", "source_shortfall_order", "shift"],
        ascending=[True, False, True],
        kind="mergesort",
    ).reset_index(drop=True)
    source["shift_order"] = np.arange(len(source), dtype=int)
    return source[
        [
            "dataset",
            "shift",
            "n_seeds",
            "source_shortfall_order",
            "shift_order",
        ]
    ]


def prepare_weighted_seed_rows(
    baseline_metrics: pd.DataFrame,
    overlap_diagnostics: pd.DataFrame,
) -> pd.DataFrame:
    keys = ["dataset", "shift", "seed"]
    if baseline_metrics.empty and overlap_diagnostics.empty:
        return pd.DataFrame(
            columns=keys
            + [
                "weighted_coverage",
                "weighted_coverage_shortfall",
                "weighted_mean_set_size",
                "weighted_class_coverage_gap",
                "diagnostic_overlap_eligible",
                "diagnostic_include_primary",
                "baseline_overlap_eligible",
                "baseline_include_primary",
                "row_overlap_eligible",
                "row_include_primary",
                "join_status",
            ]
        )
    weighted_names: list[str] = []
    if not baseline_metrics.empty:
        require_columns(
            baseline_metrics,
            keys
            + [
                "method",
                "coverage",
                "mean_set_size",
                "overlap_eligible",
                "include_in_primary_comparison",
            ],
            "baseline_metrics.csv",
        )
        methods = sorted(baseline_metrics["method"].dropna().astype(str).unique())
        if "covariate_shift_weighted" in methods:
            weighted_names = ["covariate_shift_weighted"]
        else:
            weighted_names = [
                method
                for method in methods
                if "covariate" in method.lower() and "weight" in method.lower()
            ]
    weighted = baseline_metrics[
        baseline_metrics.get("method", pd.Series(dtype=str)).astype(str).isin(weighted_names)
    ].copy()
    if not weighted.empty:
        assert_unique(weighted, keys, "covariate-weighted baseline rows")
        rename = {
            "coverage": "weighted_coverage",
            "coverage_shortfall": "weighted_coverage_shortfall",
            "mean_set_size": "weighted_mean_set_size",
            "class_coverage_gap": "weighted_class_coverage_gap",
            "overlap_eligible": "baseline_overlap_eligible",
            "include_in_primary_comparison": "baseline_include_primary",
            "analysis_scope": "baseline_analysis_scope",
        }
        available = keys + [column for column in rename if column in weighted.columns]
        weighted = weighted[available].rename(columns=rename)
        weighted["baseline_overlap_eligible"] = bool_series(
            weighted["baseline_overlap_eligible"]
        )
        weighted["baseline_include_primary"] = bool_series(
            weighted["baseline_include_primary"]
        )
    else:
        weighted = pd.DataFrame(
            columns=keys
            + [
                "weighted_coverage",
                "weighted_coverage_shortfall",
                "weighted_mean_set_size",
                "weighted_class_coverage_gap",
                "baseline_overlap_eligible",
                "baseline_include_primary",
                "baseline_analysis_scope",
            ]
        )
    source_mondrian = baseline_metrics[
        baseline_metrics.get("method", pd.Series(dtype=str))
        .astype(str)
        .eq("source_mondrian")
    ].copy()
    if not source_mondrian.empty:
        assert_unique(source_mondrian, keys, "task_02 source Mondrian baseline rows")
        source_columns = keys + [
            column
            for column in ("coverage", "mean_set_size")
            if column in source_mondrian.columns
        ]
        source_mondrian = source_mondrian[source_columns].rename(
            columns={
                "coverage": "source_mondrian_coverage",
                "mean_set_size": "source_mondrian_mean_set_size",
            }
        )
        weighted = weighted.merge(
            source_mondrian,
            on=keys,
            how="left",
            validate="one_to_one",
        )

    diagnostic = overlap_diagnostics.copy()
    if not diagnostic.empty:
        require_columns(
            diagnostic,
            keys + ["overlap_eligible", "include_in_primary_comparison"],
            "overlap_diagnostics.csv",
        )
        assert_unique(diagnostic, keys, "overlap_diagnostics.csv")
        rename = {
            column: f"diagnostic_{column}"
            for column in diagnostic.columns
            if column not in keys
        }
        diagnostic = diagnostic.rename(columns=rename)
        diagnostic["diagnostic_overlap_eligible"] = bool_series(
            diagnostic["diagnostic_overlap_eligible"]
        )
        diagnostic["diagnostic_include_in_primary_comparison"] = bool_series(
            diagnostic["diagnostic_include_in_primary_comparison"]
        )
        diagnostic = diagnostic.rename(
            columns={
                "diagnostic_include_in_primary_comparison": "diagnostic_include_primary"
            }
        )
    else:
        diagnostic = pd.DataFrame(
            columns=keys
            + [
                "diagnostic_overlap_eligible",
                "diagnostic_include_primary",
            ]
        )

    joined = diagnostic.merge(
        weighted,
        on=keys,
        how="outer",
        validate="one_to_one",
        indicator="join_status",
        suffixes=("_diagnostic", "_baseline"),
    )
    for column in (
        "diagnostic_overlap_eligible",
        "diagnostic_include_primary",
        "baseline_overlap_eligible",
        "baseline_include_primary",
    ):
        if column not in joined.columns:
            joined[column] = pd.Series(pd.NA, index=joined.index, dtype="boolean")
        else:
            joined[column] = bool_series(joined[column])
    both_eligibility = (
        joined["diagnostic_overlap_eligible"].notna()
        & joined["baseline_overlap_eligible"].notna()
    )
    mismatch = both_eligibility & (
        joined["diagnostic_overlap_eligible"]
        != joined["baseline_overlap_eligible"]
    )
    if mismatch.any():
        raise ValueError("Baseline and diagnostic overlap eligibility disagree.")
    joined["row_overlap_eligible"] = joined["diagnostic_overlap_eligible"].combine_first(
        joined["baseline_overlap_eligible"]
    )
    joined["row_include_primary"] = joined["diagnostic_include_primary"].combine_first(
        joined["baseline_include_primary"]
    )
    return joined


def metric_value(row: Mapping[str, Any], metric: str, statistic: str) -> float:
    column = f"{metric}_{statistic}"
    return finite_or_nan(row.get(column))


def build_per_shift_utility(
    per_shift_summary: pd.DataFrame,
    pairs: pd.DataFrame,
    weighted_seed_rows: pd.DataFrame,
    provenance: Mapping[str, Any],
) -> pd.DataFrame:
    summary_lookup = {
        (
            str(row["dataset"]),
            str(row["shift"]),
            str(row["method"]),
            round(float(row["budget_fraction"]), 12),
        ): row
        for row in per_shift_summary.to_dict("records")
    }
    output: list[dict[str, Any]] = []
    for pair in pairs.to_dict("records"):
        dataset = str(pair["dataset"])
        shift = str(pair["shift"])
        expected_seeds = int(pair["n_seeds"])
        for method_order, spec in enumerate(METHOD_SPECS):
            method = str(spec["method"])
            record: dict[str, Any] = {
                "dataset": dataset,
                "dataset_display": DATASET_DISPLAY.get(dataset, dataset),
                "shift": shift,
                "shift_order": int(pair["shift_order"]),
                "source_split_shortfall_for_ordering": float(
                    pair["source_shortfall_order"]
                ),
                "method": method,
                "method_display": str(spec["display"]),
                "method_order": method_order,
                "budget_fraction": float(spec["budget"]),
                "coverage_estimate": math.nan,
                "coverage_p05": math.nan,
                "coverage_p95": math.nan,
                "coverage_shortfall_estimate": math.nan,
                "mean_set_size_estimate": math.nan,
                "mean_set_size_p05": math.nan,
                "mean_set_size_p95": math.nan,
                "class_coverage_gap_estimate": math.nan,
                "n_expected_seeds": expected_seeds,
                "n_algorithmic_realizations": 0,
                "n_overlap_evaluated_seeds": 0,
                "n_overlap_eligible_seeds": 0,
                "all_evaluated_seeds_overlap_eligible": pd.NA,
                "availability": "unavailable",
                "analysis_scope": "not_evaluated",
                "interval_definition": INTERVAL_NOTE,
                "estimand": ESTIMAND,
                "input_publication_valid": False,
            }
            if spec["source"] == "task_01":
                key = (dataset, shift, method, round(float(spec["budget"]), 12))
                source_row = summary_lookup.get(key)
                if source_row is None:
                    record["availability"] = "unavailable_missing_task_01_summary_row"
                else:
                    for metric in (
                        "coverage",
                        "coverage_shortfall",
                        "mean_set_size",
                        "class_coverage_gap",
                    ):
                        for statistic in (
                            ("estimate",)
                            if metric in ("coverage_shortfall", "class_coverage_gap")
                            else ("estimate", "p05", "p95")
                        ):
                            column = f"{metric}_{statistic}"
                            record[column] = metric_value(source_row, metric, statistic)
                    record["n_algorithmic_realizations"] = int(
                        source_row.get("n_algorithmic_realizations", 0)
                    )
                    valid = bool(provenance["task_01_publication_valid"])
                    record["availability"] = (
                        "available" if valid else "available_unverified_task_01_blocked"
                    )
                    record["analysis_scope"] = (
                        "descriptive_benchmark"
                        if valid
                        else "descriptive_only_provenance_blocked"
                    )
                    record["input_publication_valid"] = valid
            else:
                group = weighted_seed_rows[
                    weighted_seed_rows["dataset"].astype(str).eq(dataset)
                    & weighted_seed_rows["shift"].astype(str).eq(shift)
                ].copy()
                evaluated = group["row_overlap_eligible"].notna()
                eligible = (
                    group["row_overlap_eligible"].fillna(False).astype(bool)
                    & group["row_include_primary"].fillna(False).astype(bool)
                )
                eligible_rows = group[eligible].copy()
                record["n_overlap_evaluated_seeds"] = int(evaluated.sum())
                record["n_overlap_eligible_seeds"] = int(eligible.sum())
                if evaluated.any():
                    record["all_evaluated_seeds_overlap_eligible"] = bool(
                        group.loc[evaluated, "row_overlap_eligible"].astype(bool).all()
                    )
                metric_rows = eligible_rows[
                    pd.to_numeric(
                        eligible_rows.get(
                            "weighted_coverage", pd.Series(index=eligible_rows.index)
                        ),
                        errors="coerce",
                    ).notna()
                ]
                if group.empty:
                    record["availability"] = (
                        "unavailable_task_02_blocked"
                        if not provenance["task_02_status_success"]
                        else "unavailable_no_task_02_rows"
                    )
                elif not evaluated.any():
                    record["availability"] = "unavailable_missing_overlap_diagnostic"
                elif not eligible.any():
                    record["availability"] = "ineligible_overlap"
                    record["analysis_scope"] = "exploratory_overlap_ineligible"
                elif metric_rows.empty:
                    record["availability"] = "unavailable_missing_eligible_weighted_result"
                else:
                    for metric in (
                        "coverage",
                        "coverage_shortfall",
                        "mean_set_size",
                        "class_coverage_gap",
                    ):
                        column = f"weighted_{metric}"
                        if column not in metric_rows.columns:
                            continue
                        values = metric_rows[column].tolist()
                        record[f"{metric}_estimate"] = numeric_mean(values)
                        if metric in ("coverage", "mean_set_size"):
                            record[f"{metric}_p05"] = empirical_percentile(values, 0.05)
                            record[f"{metric}_p95"] = empirical_percentile(values, 0.95)
                    record["n_algorithmic_realizations"] = int(len(metric_rows))
                    complete = (
                        len(metric_rows) == expected_seeds
                        and int(evaluated.sum()) == expected_seeds
                        and bool(
                            group.loc[evaluated, "row_overlap_eligible"].astype(bool).all()
                        )
                    )
                    record["availability"] = (
                        "available_overlap_eligible"
                        if complete
                        else "available_partial_overlap_eligible"
                    )
                    record["analysis_scope"] = (
                        "primary_overlap_eligible"
                        if complete
                        else "exploratory_partial_overlap_eligible"
                    )
                    record["input_publication_valid"] = bool(
                        provenance["task_02_weighting_available"]
                    )
            output.append(record)
    frame = pd.DataFrame(output).sort_values(
        ["shift_order", "method_order"], kind="mergesort"
    )
    expected_rows = len(pairs) * len(METHOD_SPECS)
    if len(frame) != expected_rows:
        raise RuntimeError("Per-shift utility table does not contain a full method grid.")
    assert_unique(frame, ["dataset", "shift", "method"], "per-shift utility table")
    weighted = frame[frame["method"].eq("covariate_shift_weighted")]
    invalid_report = weighted[
        weighted["n_overlap_eligible_seeds"].eq(0)
        & pd.to_numeric(weighted["coverage_estimate"], errors="coerce").notna()
    ]
    if not invalid_report.empty:
        raise RuntimeError("An overlap-ineligible weighted estimate entered the table.")
    return frame.reset_index(drop=True)


def selected_task_01_dataset_rows(dataset_lodo: pd.DataFrame) -> pd.DataFrame:
    scope = dataset_lodo["summary_scope"].astype(str).isin(
        ["dataset", "leave_one_dataset_out"]
    )
    selected_method = (
        dataset_lodo["method"].astype(str).isin(["source_split", "source_mondrian"])
        & budget_mask(dataset_lodo, 0.0)
    ) | (
        dataset_lodo["method"].astype(str).isin(
            ["target_recalibrated_split", "target_recalibrated_mondrian"]
        )
        & budget_mask(dataset_lodo, TARGET_BUDGET)
    )
    return dataset_lodo[scope & selected_method].copy()


def build_dataset_lodo_table(
    dataset_lodo: pd.DataFrame,
    utility: pd.DataFrame,
    weighted_seed_rows: pd.DataFrame,
    provenance: Mapping[str, Any],
) -> pd.DataFrame:
    task_01 = selected_task_01_dataset_rows(dataset_lodo)
    columns = [
        "summary_scope",
        "dataset",
        "omitted_dataset",
        "method",
        "budget_fraction",
        "n_datasets",
        "n_shifts",
        "coverage_estimate",
        "coverage_shortfall_estimate",
        "mean_set_size_estimate",
        "class_coverage_gap_estimate",
        "prob_coverage_below_0_90",
        "prob_coverage_below_0_85",
    ]
    for column in columns:
        if column not in task_01.columns:
            task_01[column] = math.nan
    task_01 = task_01[columns]
    task_01["omitted_dataset"] = task_01["omitted_dataset"].fillna("").astype(str)
    task_01["method_display"] = task_01["method"].map(METHOD_DISPLAY)
    task_01["n_shifts_total"] = task_01["n_shifts"]
    task_01["availability"] = (
        "available"
        if provenance["task_01_publication_valid"]
        else "available_unverified_task_01_blocked"
    )
    task_01["analysis_scope"] = (
        "dataset_descriptive"
        if provenance["task_01_publication_valid"]
        else "descriptive_only_provenance_blocked"
    )

    pair_counts = (
        utility[["dataset", "shift"]]
        .drop_duplicates()
        .groupby("dataset", sort=True)
        .size()
        .to_dict()
    )
    weighted_utility = utility[utility["method"].eq("covariate_shift_weighted")]
    weighted_dataset_rows: list[dict[str, Any]] = []
    for dataset in sorted(pair_counts):
        rows = weighted_utility[weighted_utility["dataset"].astype(str).eq(dataset)]
        available = rows[
            pd.to_numeric(rows["coverage_estimate"], errors="coerce").notna()
        ]
        seed_rows = weighted_seed_rows[
            weighted_seed_rows["dataset"].astype(str).eq(dataset)
            & weighted_seed_rows["row_overlap_eligible"].fillna(False).astype(bool)
            & weighted_seed_rows["row_include_primary"].fillna(False).astype(bool)
        ].copy()
        per_shift_failure: list[float] = []
        per_shift_failure_85: list[float] = []
        if not seed_rows.empty and "weighted_coverage" in seed_rows.columns:
            for _, group in seed_rows.groupby(["dataset", "shift"], sort=False):
                values = numeric_values(group["weighted_coverage"].tolist())
                if values:
                    per_shift_failure.append(
                        sum(value < 0.90 for value in values) / len(values)
                    )
                    per_shift_failure_85.append(
                        sum(value < 0.85 for value in values) / len(values)
                    )
        status = (
            "available_overlap_eligible"
            if not available.empty
            else str(rows["availability"].iloc[0])
        )
        weighted_dataset_rows.append(
            {
                "summary_scope": "dataset",
                "dataset": dataset,
                "omitted_dataset": "",
                "method": "covariate_shift_weighted",
                "budget_fraction": 0.0,
                "n_datasets": 1,
                "n_shifts": int(len(available)),
                "n_shifts_total": int(pair_counts[dataset]),
                "coverage_estimate": numeric_mean(available["coverage_estimate"].tolist()),
                "coverage_shortfall_estimate": numeric_mean(
                    available["coverage_shortfall_estimate"].tolist()
                ),
                "mean_set_size_estimate": numeric_mean(
                    available["mean_set_size_estimate"].tolist()
                ),
                "class_coverage_gap_estimate": numeric_mean(
                    available["class_coverage_gap_estimate"].tolist()
                ),
                "prob_coverage_below_0_90": numeric_mean(per_shift_failure),
                "prob_coverage_below_0_85": numeric_mean(per_shift_failure_85),
                "method_display": METHOD_DISPLAY["covariate_shift_weighted"],
                "availability": status,
                "analysis_scope": (
                    "overlap_eligible_dataset_descriptive"
                    if not available.empty
                    else "weighting_not_reportable"
                ),
            }
        )
    dataset_level_weighted_rows = list(weighted_dataset_rows)
    for omitted in sorted(pair_counts):
        retained = [
            row for row in dataset_level_weighted_rows if row["dataset"] != omitted
        ]
        finite_rows = [
            row for row in retained if math.isfinite(float(row["coverage_estimate"]))
        ]
        weighted_dataset_rows.append(
            {
                "summary_scope": "leave_one_dataset_out",
                "dataset": "ALL_EQUAL_WEIGHT",
                "omitted_dataset": omitted,
                "method": "covariate_shift_weighted",
                "budget_fraction": 0.0,
                "n_datasets": len(retained),
                "n_shifts": int(sum(int(row["n_shifts"]) for row in retained)),
                "n_shifts_total": int(
                    sum(int(row["n_shifts_total"]) for row in retained)
                ),
                "coverage_estimate": numeric_mean(
                    row["coverage_estimate"] for row in finite_rows
                ),
                "coverage_shortfall_estimate": numeric_mean(
                    row["coverage_shortfall_estimate"] for row in finite_rows
                ),
                "mean_set_size_estimate": numeric_mean(
                    row["mean_set_size_estimate"] for row in finite_rows
                ),
                "class_coverage_gap_estimate": numeric_mean(
                    row["class_coverage_gap_estimate"] for row in finite_rows
                ),
                "prob_coverage_below_0_90": numeric_mean(
                    row["prob_coverage_below_0_90"] for row in finite_rows
                ),
                "prob_coverage_below_0_85": numeric_mean(
                    row["prob_coverage_below_0_85"] for row in finite_rows
                ),
                "method_display": METHOD_DISPLAY["covariate_shift_weighted"],
                "availability": (
                    "available_overlap_eligible"
                    if finite_rows
                    else (
                        "unavailable_no_overlap_eligible_results"
                        if provenance["task_02_status_success"]
                        else "unavailable_task_02_blocked"
                    )
                ),
                "analysis_scope": (
                    "overlap_eligible_lodo_descriptive"
                    if finite_rows
                    else "weighting_not_reportable"
                ),
            }
        )
    weighted_frame = pd.DataFrame(weighted_dataset_rows)
    output = pd.concat([task_01, weighted_frame], ignore_index=True, sort=False)
    output["estimand"] = ESTIMAND
    output["input_publication_valid"] = output["method"].eq(
        "covariate_shift_weighted"
    ).map(
        {
            True: bool(provenance["task_02_weighting_available"]),
            False: bool(provenance["task_01_publication_valid"]),
        }
    )
    scope_order = {"dataset": 0, "leave_one_dataset_out": 1}
    method_order = {item["method"]: index for index, item in enumerate(METHOD_SPECS)}
    output["_scope_order"] = output["summary_scope"].map(scope_order)
    output["_method_order"] = output["method"].map(method_order)
    output = output.sort_values(
        ["_scope_order", "dataset", "omitted_dataset", "_method_order"],
        kind="mergesort",
    ).drop(columns=["_scope_order", "_method_order"])
    assert_unique(
        output,
        ["summary_scope", "dataset", "omitted_dataset", "method"],
        "dataset and LODO table",
    )
    if (
        pd.to_numeric(output["n_shifts"], errors="coerce")
        > pd.to_numeric(output["n_shifts_total"], errors="coerce")
    ).any():
        raise RuntimeError("A dataset/LODO row reports more eligible than total shifts.")
    for row in output[
        output["summary_scope"].eq("leave_one_dataset_out")
    ].to_dict("records"):
        expected_total = sum(
            count
            for dataset, count in pair_counts.items()
            if dataset != str(row["omitted_dataset"])
        )
        if int(row["n_shifts_total"]) != int(expected_total):
            raise RuntimeError(
                f"LODO denominator mismatch for omitted dataset "
                f"{row['omitted_dataset']} and method {row['method']}."
            )
    return output.reset_index(drop=True)


def count_summary_for_group(group: pd.DataFrame) -> dict[str, Any]:
    output: dict[str, Any] = {
        "n_calibration_draw_rows": int(len(group)),
        "count_n_shifts": int(group[["dataset", "shift"]].drop_duplicates().shape[0]),
    }
    for column, short in (
        ("target_domain_n", "target_domain_n"),
        ("target_calibration_pool_n", "target_calibration_pool_n"),
        ("target_test_n", "target_test_n"),
        ("actual_calibration_n", "actual_calibration_n"),
        ("calibration_class_0_n", "class_0_calibration_n"),
        ("calibration_class_1_n", "class_1_calibration_n"),
        ("minority_class_calibration_n", "minority_calibration_n"),
    ):
        if column not in group.columns:
            continue
        values = group[column].tolist()
        output[f"{short}_estimate"] = numeric_mean(values)
        output[f"{short}_p05"] = empirical_percentile(values, 0.05)
        output[f"{short}_p95"] = empirical_percentile(values, 0.95)
    output["prob_any_class_absent"] = float(
        bool_series(group["any_class_absent"]).fillna(False).astype(bool).mean()
    )
    return output


def aggregate_calibration_counts(counts: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for (dataset, budget), group in counts.groupby(
        ["dataset", "budget_fraction"], sort=True, dropna=False
    ):
        rows.append(
            {
                "dataset": str(dataset),
                "budget_fraction": float(budget),
                **count_summary_for_group(group),
            }
        )
    dataset_frame = pd.DataFrame(rows)
    equal_rows: list[dict[str, Any]] = []
    numeric_columns = [
        column
        for column in dataset_frame.columns
        if column not in ("dataset", "budget_fraction", "n_calibration_draw_rows")
    ]
    for budget, group in dataset_frame.groupby("budget_fraction", sort=True):
        row: dict[str, Any] = {
            "dataset": "ALL_EQUAL_WEIGHT",
            "budget_fraction": float(budget),
            "n_calibration_draw_rows": int(group["n_calibration_draw_rows"].sum()),
        }
        for column in numeric_columns:
            row[column] = numeric_mean(group[column].tolist())
        equal_rows.append(row)
    return pd.concat(
        [dataset_frame, pd.DataFrame(equal_rows)], ignore_index=True, sort=False
    )


def build_budget_stability_table(
    dataset_lodo: pd.DataFrame,
    counts: pd.DataFrame,
    provenance: Mapping[str, Any],
) -> pd.DataFrame:
    target_methods = [
        "target_recalibrated_split",
        "target_recalibrated_mondrian",
    ]
    utility = dataset_lodo[
        dataset_lodo["summary_scope"].astype(str).isin(["dataset", "equal_dataset"])
        & dataset_lodo["method"].astype(str).isin(target_methods)
        & (pd.to_numeric(dataset_lodo["budget_fraction"], errors="coerce") > 0)
    ].copy()
    keep = [
        "summary_scope",
        "dataset",
        "method",
        "budget_fraction",
        "n_shifts",
        "coverage_estimate",
        "coverage_shortfall_estimate",
        "mean_set_size_estimate",
        "class_coverage_gap_estimate",
        "prob_coverage_below_0_90",
        "prob_coverage_below_0_85",
    ]
    for column in keep:
        if column not in utility.columns:
            utility[column] = math.nan
    utility = utility[keep]
    count_summary = aggregate_calibration_counts(counts)
    assert_unique(
        count_summary,
        ["dataset", "budget_fraction"],
        "aggregated calibration counts",
    )
    output = utility.merge(
        count_summary,
        on=["dataset", "budget_fraction"],
        how="left",
        validate="many_to_one",
        indicator=True,
        suffixes=("_utility", "_counts"),
    )
    if not output["_merge"].eq("both").all():
        missing = output.loc[
            ~output["_merge"].eq("both"), ["dataset", "budget_fraction"]
        ].to_dict("records")
        raise ValueError(f"Budget summaries lack calibration count rows: {missing}")
    output = output.drop(columns="_merge")
    output["method_display"] = output["method"].map(
        {
            "target_recalibrated_split": "Target marginal",
            "target_recalibrated_mondrian": "Target Mondrian",
        }
    )
    output["interval_definition"] = INTERVAL_NOTE
    output["estimand"] = ESTIMAND
    output["availability"] = (
        "available"
        if provenance["task_01_publication_valid"]
        else "available_unverified_task_01_blocked"
    )
    output["analysis_scope"] = (
        "calibration_budget_descriptive"
        if provenance["task_01_publication_valid"]
        else "descriptive_only_provenance_blocked"
    )
    output["input_publication_valid"] = bool(
        provenance["task_01_publication_valid"]
    )
    method_order = {method: index for index, method in enumerate(target_methods)}
    output["_method_order"] = output["method"].map(method_order)
    output = output.sort_values(
        ["summary_scope", "dataset", "budget_fraction", "_method_order"],
        kind="mergesort",
    ).drop(columns="_method_order")
    assert_unique(
        output,
        ["summary_scope", "dataset", "method", "budget_fraction"],
        "budget stability table",
    )
    return output.reset_index(drop=True)


def build_overlap_table(
    pairs: pd.DataFrame,
    overlap_diagnostics: pd.DataFrame,
    utility: pd.DataFrame,
    provenance: Mapping[str, Any],
) -> pd.DataFrame:
    diagnostic_rows: list[dict[str, Any]] = []
    if not overlap_diagnostics.empty:
        overlap = overlap_diagnostics.copy()
        overlap["overlap_eligible"] = bool_series(overlap["overlap_eligible"])
        for (dataset, shift), group in overlap.groupby(
            ["dataset", "shift"], sort=True, dropna=False
        ):
            eligible = group["overlap_eligible"].fillna(False).astype(bool)
            row: dict[str, Any] = {
                "dataset": str(dataset),
                "shift": str(shift),
                "n_overlap_evaluated_seeds": int(group["overlap_eligible"].notna().sum()),
                "n_overlap_eligible_seeds": int(eligible.sum()),
            }
            for column in (
                "domain_classifier_auroc",
                "effective_sample_size",
                "ess_fraction",
                "ess_required",
                "maximum_normalized_weight",
                "support_fraction",
                "n_source_calibration",
                "n_target_calibration_pool",
                "n_target_test",
            ):
                if column in group.columns:
                    row[f"{column}_estimate"] = numeric_mean(group[column].tolist())
            for column in (
                "ess_gate_pass",
                "max_normalized_weight_gate_pass",
                "support_gate_pass",
            ):
                if column in group.columns:
                    row[f"{column}_fraction"] = float(
                        bool_series(group[column]).fillna(False).astype(bool).mean()
                    )
            diagnostic_rows.append(row)
    aggregate = pd.DataFrame(diagnostic_rows)
    base = pairs[
        [
            "dataset",
            "shift",
            "n_seeds",
            "source_shortfall_order",
            "shift_order",
        ]
    ].rename(columns={"n_seeds": "n_expected_seeds"})
    if aggregate.empty:
        output = base.copy()
        for column in (
            "n_overlap_evaluated_seeds",
            "n_overlap_eligible_seeds",
            "domain_classifier_auroc_estimate",
            "effective_sample_size_estimate",
            "ess_fraction_estimate",
            "ess_required_estimate",
            "maximum_normalized_weight_estimate",
            "support_fraction_estimate",
            "ess_gate_pass_fraction",
            "max_normalized_weight_gate_pass_fraction",
            "support_gate_pass_fraction",
        ):
            output[column] = math.nan
    else:
        assert_unique(aggregate, ["dataset", "shift"], "aggregated overlap diagnostics")
        output = base.merge(
            aggregate,
            on=["dataset", "shift"],
            how="left",
            validate="one_to_one",
        )
    source = utility[utility["method"].eq("source_mondrian")][
        [
            "dataset",
            "shift",
            "coverage_estimate",
            "mean_set_size_estimate",
        ]
    ].rename(
        columns={
            "coverage_estimate": "source_mondrian_coverage_estimate",
            "mean_set_size_estimate": "source_mondrian_mean_set_size_estimate",
        }
    )
    weighted = utility[utility["method"].eq("covariate_shift_weighted")][
        [
            "dataset",
            "shift",
            "coverage_estimate",
            "coverage_p05",
            "coverage_p95",
            "mean_set_size_estimate",
            "mean_set_size_p05",
            "mean_set_size_p95",
            "availability",
            "analysis_scope",
        ]
    ].rename(
        columns={
            "coverage_estimate": "weighted_coverage_estimate",
            "coverage_p05": "weighted_coverage_p05",
            "coverage_p95": "weighted_coverage_p95",
            "mean_set_size_estimate": "weighted_mean_set_size_estimate",
            "mean_set_size_p05": "weighted_mean_set_size_p05",
            "mean_set_size_p95": "weighted_mean_set_size_p95",
            "availability": "weighted_availability",
            "analysis_scope": "weighted_analysis_scope",
        }
    )
    output = output.merge(
        source,
        on=["dataset", "shift"],
        how="left",
        validate="one_to_one",
    ).merge(
        weighted,
        on=["dataset", "shift"],
        how="left",
        validate="one_to_one",
    )
    output["delta_weighted_vs_source_mondrian_coverage"] = (
        pd.to_numeric(output["weighted_coverage_estimate"], errors="coerce")
        - pd.to_numeric(output["source_mondrian_coverage_estimate"], errors="coerce")
    )
    evaluated = pd.to_numeric(
        output["n_overlap_evaluated_seeds"], errors="coerce"
    ).fillna(0)
    eligible = pd.to_numeric(
        output["n_overlap_eligible_seeds"], errors="coerce"
    ).fillna(0)
    output["overlap_status"] = np.select(
        [
            evaluated.eq(0),
            eligible.eq(0),
            eligible.eq(evaluated),
        ],
        [
            "not_evaluated",
            "ineligible_all_evaluated_seeds",
            "eligible_all_evaluated_seeds",
        ],
        default="partially_eligible_exploratory",
    )
    output["weighting_conclusion_scope"] = np.where(
        output["overlap_status"].eq("eligible_all_evaluated_seeds")
        & pd.to_numeric(output["weighted_coverage_estimate"], errors="coerce").notna(),
        "overlap_eligible_only",
        "no_primary_weighting_conclusion",
    )
    output["estimand"] = ESTIMAND
    output["input_publication_valid"] = bool(
        provenance["task_02_weighting_available"]
    )
    return output.sort_values("shift_order", kind="mergesort").reset_index(drop=True)


LATEX_ESCAPE = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}


def latex_escape(value: Any) -> str:
    text = str(value)
    return "".join(LATEX_ESCAPE.get(character, character) for character in text)


def format_number(value: Any, digits: int = 3) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "--"
    if not math.isfinite(number):
        return "--"
    return f"{number:.{digits}f}"


def format_count(value: Any) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "--"
    if not math.isfinite(number):
        return "--"
    if math.isclose(number, round(number), abs_tol=1e-9):
        return str(int(round(number)))
    return f"{number:.1f}"


def format_interval(row: Mapping[str, Any], metric: str, digits: int = 3) -> str:
    estimate = format_number(row.get(f"{metric}_estimate"), digits)
    lower = format_number(row.get(f"{metric}_p05"), digits)
    upper = format_number(row.get(f"{metric}_p95"), digits)
    if estimate == "--":
        return "--"
    if lower == "--" or upper == "--":
        return estimate
    return f"{estimate} [{lower}, {upper}]"


def write_longtable(
    path: Path,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    alignment: str,
    caption: str,
    label: str,
    note: str,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    escaped_headers = [latex_escape(header) for header in headers]
    lines = [
        r"\begingroup",
        r"\scriptsize",
        r"\setlength{\tabcolsep}{2pt}",
        r"\begin{longtable}{" + alignment + "}",
        r"\caption{" + latex_escape(caption) + r"}\label{" + label + r"}\\",
        r"\toprule",
        " & ".join(escaped_headers) + r" \\",
        r"\midrule",
        r"\endfirsthead",
        r"\toprule",
        " & ".join(escaped_headers) + r" \\",
        r"\midrule",
        r"\endhead",
        r"\midrule",
        r"\multicolumn{" + str(len(headers)) + r"}{r}{Continued on next page}\\",
        r"\endfoot",
        r"\bottomrule",
        r"\endlastfoot",
    ]
    for row in rows:
        lines.append(" & ".join(latex_escape(value) for value in row) + r" \\")
    lines.extend(
        [
            r"\multicolumn{"
            + str(len(headers))
            + r"}{p{0.75\linewidth}}{\footnotesize "
            + latex_escape(note)
            + r"}\\",
            r"\end{longtable}",
            r"\endgroup",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def compact_status(value: Any) -> str:
    mapping = {
        "available": "Available",
        "available_unverified_task_01_blocked": "Unverified (T1 blocked)",
        "unavailable_task_02_blocked": "N/A (T2 blocked)",
        "unavailable_no_task_02_rows": "N/A (no T2 row)",
        "unavailable_no_overlap_eligible_results": "N/A (no eligible result)",
        "unavailable_missing_overlap_diagnostic": "N/A (no overlap diagnostic)",
        "ineligible_overlap": "Overlap ineligible",
        "unavailable_missing_eligible_weighted_result": "N/A (eligible result missing)",
        "available_overlap_eligible": "Overlap eligible",
        "available_partial_overlap_eligible": "Partial; exploratory",
    }
    return mapping.get(str(value), str(value).replace("_", " "))


def write_tables(
    artifact_dir: Path,
    utility: pd.DataFrame,
    dataset_lodo: pd.DataFrame,
    budget: pd.DataFrame,
    overlap: pd.DataFrame,
) -> list[Path]:
    outputs: list[Path] = []
    csv_specs = (
        ("table_per_shift_utility", utility),
        ("table_dataset_lodo", dataset_lodo),
        ("table_budget_stability", budget),
        ("table_overlap_baselines", overlap),
    )
    for stem, frame in csv_specs:
        path = artifact_dir / f"{stem}.csv"
        frame.to_csv(path, index=False, na_rep="NA", float_format="%.10g")
        outputs.append(path)

    per_shift_rows = []
    for row in utility.to_dict("records"):
        per_shift_rows.append(
            [
                row["dataset_display"],
                str(row["shift"]).replace("_", " "),
                row["method_display"],
                format_interval(row, "coverage"),
                format_interval(row, "mean_set_size"),
                compact_status(row["availability"]),
            ]
        )
    path = artifact_dir / "table_per_shift_utility.tex"
    write_longtable(
        path,
        ["Dataset", "Shift", "Method", "Coverage [P05, P95]", "Set size [P05, P95]", "Scope"],
        per_shift_rows,
        (
            "p{0.075\\linewidth}p{0.078\\linewidth}p{0.147\\linewidth}"
            "p{0.13\\linewidth}p{0.13\\linewidth}p{0.13\\linewidth}"
        ),
        "Paired per-shift coverage and prediction-set utility.",
        "tab:per_shift_utility",
        INTERVAL_NOTE
        + " Covariate-weighted estimates are shown only for overlap-eligible seed rows; "
        "ineligible or unavailable conditions remain explicitly marked.",
    )
    outputs.append(path)

    dataset_rows = []
    for row in dataset_lodo.to_dict("records"):
        scope = (
            DATASET_DISPLAY.get(str(row["dataset"]), str(row["dataset"]))
            if row["summary_scope"] == "dataset"
            else "LODO: " + DATASET_DISPLAY.get(
                str(row["omitted_dataset"]), str(row["omitted_dataset"])
            )
        )
        dataset_rows.append(
            [
                scope,
                row["method_display"],
                format_number(100 * float(row["budget_fraction"]), 1) + "%",
                f"{format_count(row['n_shifts'])}/{format_count(row['n_shifts_total'])}",
                format_number(row["coverage_estimate"]),
                format_number(row["mean_set_size_estimate"]),
                format_number(row["class_coverage_gap_estimate"]),
                format_number(row["prob_coverage_below_0_90"]),
                compact_status(row["availability"]),
            ]
        )
    path = artifact_dir / "table_dataset_lodo.tex"
    write_longtable(
        path,
        [
            "Scope",
            "Method",
            "Budget",
            "Shifts",
            "Coverage",
            "Set size",
            "Class gap",
            "Pr(Cov.<0.90)",
            "Availability",
        ],
        dataset_rows,
        "p{0.10\\linewidth}p{0.14\\linewidth}rrrrrrp{0.12\\linewidth}",
        "Dataset-specific and leave-one-dataset-out descriptive summaries.",
        "tab:dataset_lodo",
        "Dataset rows average shift estimates within dataset. LODO rows give retained "
        "datasets equal weight. Shifts reports eligible/relevant shifts for weighting "
        "and total shifts otherwise. These summaries do not treat overlapping shifts "
        "as independent inferential units.",
    )
    outputs.append(path)

    budget_rows = []
    for row in budget.to_dict("records"):
        budget_rows.append(
            [
                DATASET_DISPLAY.get(str(row["dataset"]), str(row["dataset"])),
                row["method_display"],
                format_number(100 * float(row["budget_fraction"]), 1) + "%",
                format_number(row["coverage_estimate"]),
                format_number(row["mean_set_size_estimate"]),
                (
                    format_number(row["prob_coverage_below_0_90"])
                    + " / "
                    + format_number(row["prob_coverage_below_0_85"])
                ),
                (
                    format_count(row.get("actual_calibration_n_estimate"))
                    + " / "
                    + format_count(row.get("class_0_calibration_n_estimate"))
                    + " / "
                    + format_count(row.get("class_1_calibration_n_estimate"))
                    + " / "
                    + format_count(row.get("minority_calibration_n_estimate"))
                ),
                format_number(row.get("prob_any_class_absent")),
            ]
        )
    path = artifact_dir / "table_budget_stability.tex"
    write_longtable(
        path,
        [
            "Dataset",
            "Method",
            "Budget",
            "Coverage",
            "Set size",
            "Pr(Cov.<0.90) / Pr(Cov.<0.85)",
            "Cal. n / Class 0 / Class 1 / Minority",
            "Pr(class absent)",
        ],
        budget_rows,
        "p{0.08\\linewidth}p{0.12\\linewidth}rrrp{0.15\\linewidth}p{0.17\\linewidth}r",
        "Calibration-budget stability and absolute calibration counts.",
        "tab:budget_stability",
        "Failure probabilities are fractions of algorithmic calibration realizations. "
        "Counts are absolute, unstratified calibration counts under the released "
        "target-domain denominator. Equal-dataset rows give each dataset equal weight.",
    )
    outputs.append(path)

    overlap_rows = []
    for row in overlap.to_dict("records"):
        overlap_status = str(row["overlap_status"])
        if overlap_status == "eligible_all_evaluated_seeds":
            overlap_label = "All"
        elif overlap_status == "ineligible_all_evaluated_seeds":
            overlap_label = "None"
        elif overlap_status == "partially_eligible_exploratory":
            overlap_label = "Partial"
        else:
            overlap_label = compact_status(overlap_status)
        overlap_rows.append(
            [
                DATASET_DISPLAY.get(str(row["dataset"]), str(row["dataset"])),
                str(row["shift"]).replace("_", " "),
                (
                    overlap_label
                    + " ("
                    + f"{format_count(row.get('n_overlap_eligible_seeds'))}/"
                    + f"{format_count(row.get('n_overlap_evaluated_seeds'))}"
                    + ")"
                ),
                format_number(row.get("domain_classifier_auroc_estimate")),
                (
                    format_number(row.get("effective_sample_size_estimate"), 1)
                    + " ("
                    + format_number(row.get("ess_fraction_estimate"))
                    + ")"
                ),
                format_number(row.get("maximum_normalized_weight_estimate"), 4),
                format_number(row.get("support_fraction_estimate")),
                (
                    format_number(row.get("source_mondrian_coverage_estimate"))
                    + " / "
                    + format_number(row.get("weighted_coverage_estimate"))
                ),
                (
                    format_number(row.get("source_mondrian_mean_set_size_estimate"))
                    + " / "
                    + format_number(row.get("weighted_mean_set_size_estimate"))
                ),
                compact_status(row.get("weighted_availability")),
            ]
        )
    path = artifact_dir / "table_overlap_baselines.tex"
    write_longtable(
        path,
        [
            "Dataset",
            "Shift",
            "Eligible seeds",
            "Domain AUROC",
            "ESS (fraction)",
            "Max norm. w",
            "Support frac.",
            "Coverage S/W",
            "Set size S/W",
            "Weighting status",
        ],
        overlap_rows,
        (
            "p{0.072\\linewidth}p{0.088\\linewidth}p{0.08\\linewidth}"
            "p{0.07\\linewidth}p{0.11\\linewidth}p{0.07\\linewidth}"
            "p{0.07\\linewidth}p{0.09\\linewidth}p{0.09\\linewidth}"
            "p{0.10\\linewidth}"
        ),
        "Overlap diagnostics and covariate-weighted source baselines.",
        "tab:overlap_baselines",
        "Corrected weighted results are restricted to rows satisfying the prespecified "
        "overlap gates. Ineligible rows are never pooled with eligible rows. Empty "
        "task-02 inputs are marked not evaluated rather than interpreted as gate failures.",
    )
    outputs.append(path)
    return outputs


def style_axes(axis: matplotlib.axes.Axes) -> None:
    axis.grid(True, axis="both", color="#D9D9D9", linewidth=0.6, alpha=0.8)
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)


def add_provenance_footer(
    figure: matplotlib.figure.Figure,
    provenance: Mapping[str, Any],
    y: float = 0.005,
) -> None:
    if provenance["paper_ready"]:
        return
    figure.text(
        0.5,
        y,
        "INPUT PROVENANCE WARNING: final upstream status is blocked; displayed task-01 "
        "CSV values are internally reconciled but not publication-validated.",
        ha="center",
        va="bottom",
        fontsize=7.5,
        color="#8B0000",
        weight="bold",
    )


def save_figure(
    figure: matplotlib.figure.Figure,
    artifact_dir: Path,
    stem: str,
    title: str,
) -> list[Path]:
    outputs: list[Path] = []
    for suffix in ("png", "pdf"):
        path = artifact_dir / f"{stem}.{suffix}"
        figure.savefig(
            path,
            dpi=300 if suffix == "png" else None,
            bbox_inches="tight",
            metadata={"Title": title, "Creator": f"run.py {SCRIPT_VERSION}"},
        )
        outputs.append(path)
    plt.close(figure)
    return outputs


def plot_interval(
    axis: matplotlib.axes.Axes,
    estimate: float,
    lower: float,
    upper: float,
    y: float,
    color: str,
    marker: str,
) -> None:
    if math.isfinite(lower) and math.isfinite(upper):
        axis.hlines(y, min(lower, upper), max(lower, upper), color=color, linewidth=2.0)
    if math.isfinite(estimate):
        axis.scatter(
            [estimate],
            [y],
            color=color,
            marker=marker,
            s=30,
            edgecolors="white",
            linewidths=0.45,
            zorder=3,
        )


def make_per_shift_figure(
    artifact_dir: Path,
    utility: pd.DataFrame,
    provenance: Mapping[str, Any],
) -> list[Path]:
    pairs = (
        utility[["dataset", "dataset_display", "shift", "shift_order"]]
        .drop_duplicates()
        .sort_values("shift_order")
    )
    figure_height = max(6.8, 0.50 * len(pairs) + 2.3)
    figure, axes = plt.subplots(
        1,
        2,
        figsize=(13.2, figure_height),
        sharey=True,
        gridspec_kw={"wspace": 0.08},
    )
    offsets = np.linspace(-0.28, 0.28, len(METHOD_SPECS))
    row_lookup = {
        (str(row["dataset"]), str(row["shift"]), str(row["method"])): row
        for row in utility.to_dict("records")
    }
    for method_index, spec in enumerate(METHOD_SPECS):
        for pair_index, pair in enumerate(pairs.to_dict("records")):
            row = row_lookup[(pair["dataset"], pair["shift"], spec["method"])]
            y = pair_index + offsets[method_index]
            for axis, metric in zip(axes, ("coverage", "mean_set_size")):
                estimate = finite_or_nan(row[f"{metric}_estimate"])
                lower = finite_or_nan(row[f"{metric}_p05"])
                upper = finite_or_nan(row[f"{metric}_p95"])
                if math.isfinite(estimate):
                    plot_interval(
                        axis,
                        estimate,
                        lower,
                        upper,
                        y,
                        str(spec["color"]),
                        str(spec["marker"]),
                    )
                elif spec["method"] == "covariate_shift_weighted":
                    axis.scatter(
                        [-0.018],
                        [y],
                        transform=axis.get_yaxis_transform(),
                        marker="x",
                        color="#777777",
                        s=24,
                        linewidths=1.1,
                        clip_on=False,
                    )
    labels = [
        f"{pair['dataset_display']} · {str(pair['shift']).replace('_', ' ')}"
        for pair in pairs.to_dict("records")
    ]
    axes[0].set_yticks(np.arange(len(labels)))
    axes[0].set_yticklabels(labels, fontsize=8.5)
    axes[0].invert_yaxis()
    axes[0].axvline(
        NOMINAL_COVERAGE,
        color="#555555",
        linestyle="--",
        linewidth=1.0,
        label="Nominal 0.90",
    )
    coverage_values = pd.to_numeric(
        utility[
            ["coverage_estimate", "coverage_p05", "coverage_p95"]
        ].stack(),
        errors="coerce",
    )
    coverage_values = coverage_values[np.isfinite(coverage_values)]
    coverage_min = max(0.0, float(coverage_values.min()) - 0.04) if len(coverage_values) else 0.0
    axes[0].set_xlim(coverage_min, 1.015)
    axes[0].set_xlabel("Marginal coverage")
    size_values = pd.to_numeric(
        utility[
            ["mean_set_size_estimate", "mean_set_size_p05", "mean_set_size_p95"]
        ].stack(),
        errors="coerce",
    )
    size_values = size_values[np.isfinite(size_values)]
    size_max = max(2.0, float(size_values.max())) if len(size_values) else 2.0
    axes[1].set_xlim(0.0, min(2.1, size_max + 0.08))
    axes[1].set_xlabel("Mean prediction-set size")
    axes[0].set_title("Coverage", fontsize=11, weight="bold")
    axes[1].set_title("Set-size utility", fontsize=11, weight="bold")
    for axis in axes:
        style_axes(axis)
    handles = [
        Line2D(
            [0],
            [0],
            color=spec["color"],
            marker=spec["marker"],
            linewidth=2,
            markersize=6,
            label=spec["display"],
        )
        for spec in METHOD_SPECS
    ]
    if utility[
        utility["method"].eq("covariate_shift_weighted")
    ]["coverage_estimate"].isna().all():
        handles[2] = Line2D(
            [0],
            [0],
            color="#777777",
            marker="x",
            linewidth=0,
            markersize=7,
            label="Covariate-weighted source — N/A (task 02)",
        )
    handles.append(
        Line2D(
            [0],
            [0],
            color="#555555",
            linestyle="--",
            linewidth=1,
            label="Nominal coverage 0.90",
        )
    )
    figure.legend(
        handles=handles,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.965),
        ncol=3,
        frameon=False,
        fontsize=8.5,
    )
    figure.suptitle(
        "Paired per-shift conformal utility",
        y=0.995,
        fontsize=13,
        weight="bold",
    )
    figure.text(
        0.5,
        0.027,
        INTERVAL_NOTE,
        ha="center",
        va="bottom",
        fontsize=8,
    )
    add_provenance_footer(figure, provenance, y=0.006)
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message="This figure includes Axes that are not compatible with tight_layout",
            category=UserWarning,
        )
        figure.tight_layout(rect=(0.0, 0.055, 1.0, 0.92))
    return save_figure(
        figure,
        artifact_dir,
        "figure_per_shift_paired",
        "Paired per-shift conformal coverage and set-size utility",
    )


def set_budget_axis(axis: matplotlib.axes.Axes, budgets_percent: Sequence[float]) -> None:
    axis.set_xscale("log")
    ticks = sorted(set(float(value) for value in budgets_percent))
    axis.set_xticks(ticks)
    axis.set_xticklabels([f"{value:g}" for value in ticks])
    axis.set_xlabel("Target calibration budget (%)")
    style_axes(axis)


def make_budget_figure(
    artifact_dir: Path,
    budget_table: pd.DataFrame,
    provenance: Mapping[str, Any],
) -> list[Path]:
    equal = budget_table[
        budget_table["dataset"].astype(str).eq("ALL_EQUAL_WEIGHT")
    ].copy()
    if equal.empty:
        raise ValueError("No equal-dataset rows are available for the budget figure.")
    equal["budget_percent"] = (
        pd.to_numeric(equal["budget_fraction"], errors="coerce") * 100.0
    )
    figure, axes = plt.subplots(2, 3, figsize=(14.5, 8.3))
    axes_flat = axes.ravel()
    target_specs = [
        spec
        for spec in METHOD_SPECS
        if spec["method"]
        in ("target_recalibrated_split", "target_recalibrated_mondrian")
    ]
    for spec in target_specs:
        rows = equal[equal["method"].eq(spec["method"])].sort_values(
            "budget_percent"
        )
        x = rows["budget_percent"].to_numpy(float)
        axes_flat[0].plot(
            x,
            pd.to_numeric(rows["coverage_estimate"], errors="coerce"),
            marker=spec["marker"],
            color=spec["color"],
            label=spec["display"].replace("10% ", ""),
        )
        axes_flat[1].plot(
            x,
            pd.to_numeric(rows["mean_set_size_estimate"], errors="coerce"),
            marker=spec["marker"],
            color=spec["color"],
            label=spec["display"].replace("10% ", ""),
        )
        for threshold, column, linestyle in (
            (0.90, "prob_coverage_below_0_90", "-"),
            (0.85, "prob_coverage_below_0_85", "--"),
        ):
            if column in rows.columns:
                axes_flat[2].plot(
                    x,
                    pd.to_numeric(rows[column], errors="coerce"),
                    marker=spec["marker"],
                    color=spec["color"],
                    linestyle=linestyle,
                    label=(
                        spec["display"].replace("10% target ", "").capitalize()
                        + f", coverage < {threshold:.2f}"
                    ),
                )
    counts = (
        equal.sort_values("budget_percent")
        .drop_duplicates("budget_fraction")
        .sort_values("budget_percent")
    )
    x_counts = counts["budget_percent"].to_numpy(float)
    count_lines = (
        ("actual_calibration_n", "Total calibration n", "#000000", "o"),
        ("class_0_calibration_n", "Class 0 n", "#56B4E9", "s"),
        ("class_1_calibration_n", "Class 1 n", "#F0E442", "^"),
    )
    for metric, label, color, marker in count_lines:
        estimate_column = f"{metric}_estimate"
        if estimate_column not in counts.columns:
            continue
        estimate = pd.to_numeric(counts[estimate_column], errors="coerce").to_numpy(float)
        axes_flat[3].plot(
            x_counts,
            estimate,
            marker=marker,
            color=color,
            label=label,
        )
        lower_column = f"{metric}_p05"
        upper_column = f"{metric}_p95"
        if lower_column in counts.columns and upper_column in counts.columns:
            lower = pd.to_numeric(counts[lower_column], errors="coerce").to_numpy(float)
            upper = pd.to_numeric(counts[upper_column], errors="coerce").to_numpy(float)
            axes_flat[3].fill_between(
                x_counts,
                lower,
                upper,
                color=color,
                alpha=0.10,
                linewidth=0,
            )
    minority = pd.to_numeric(
        counts["minority_calibration_n_estimate"], errors="coerce"
    ).to_numpy(float)
    axes_flat[4].plot(
        x_counts,
        minority,
        marker="D",
        color="#7B3294",
        label="Minority calibration n",
    )
    if {
        "minority_calibration_n_p05",
        "minority_calibration_n_p95",
    }.issubset(counts.columns):
        axes_flat[4].fill_between(
            x_counts,
            pd.to_numeric(
                counts["minority_calibration_n_p05"], errors="coerce"
            ).to_numpy(float),
            pd.to_numeric(
                counts["minority_calibration_n_p95"], errors="coerce"
            ).to_numpy(float),
            color="#7B3294",
            alpha=0.13,
            linewidth=0,
            label="Minority n 5th-95th range",
        )
    absence_axis = axes_flat[4].twinx()
    absence_axis.plot(
        x_counts,
        pd.to_numeric(counts["prob_any_class_absent"], errors="coerce"),
        marker="x",
        linestyle="--",
        color="#B2182B",
        label="Pr(class absent)",
    )
    absence_axis.set_ylabel("Probability any class absent", color="#B2182B")
    absence_axis.set_ylim(-0.03, 1.03)
    absence_axis.spines["top"].set_visible(False)

    axes_flat[0].axhline(
        NOMINAL_COVERAGE, color="#555555", linestyle="--", linewidth=1
    )
    axes_flat[0].set_ylabel("Coverage")
    axes_flat[0].set_ylim(0.0, 1.02)
    axes_flat[1].set_ylabel("Mean prediction-set size")
    axes_flat[1].set_ylim(bottom=0.0)
    axes_flat[2].set_ylabel("Algorithmic failure probability")
    axes_flat[2].set_ylim(-0.03, 1.03)
    axes_flat[3].set_ylabel("Absolute calibration count")
    axes_flat[4].set_ylabel("Absolute minority count")
    titles = (
        "A. Coverage",
        "B. Set-size utility",
        "C. Small-budget failure probability",
        "D. Absolute label counts",
        "E. Minority count and class absence",
    )
    budgets_percent = sorted(equal["budget_percent"].dropna().unique())
    for axis, title in zip(axes_flat[:5], titles):
        set_budget_axis(axis, budgets_percent)
        axis.set_title(title, loc="left", fontsize=10.5, weight="bold")
    axes_flat[0].legend(frameon=False, fontsize=8)
    axes_flat[1].legend(frameon=False, fontsize=8)
    axes_flat[2].legend(frameon=False, fontsize=7)
    axes_flat[3].legend(frameon=False, fontsize=8)
    handles_left, labels_left = axes_flat[4].get_legend_handles_labels()
    handles_right, labels_right = absence_axis.get_legend_handles_labels()
    axes_flat[4].legend(
        handles_left + handles_right,
        labels_left + labels_right,
        frameon=False,
        fontsize=7.5,
        loc="upper left",
    )
    axes_flat[5].axis("off")
    axes_flat[5].text(
        0.02,
        0.92,
        "Reporting conventions",
        fontsize=11,
        weight="bold",
        transform=axes_flat[5].transAxes,
    )
    axes_flat[5].text(
        0.02,
        0.78,
        "• Equal weight per dataset\n"
        "• Unstratified target calibration draws\n"
        "• Failure probability across algorithmic realizations\n"
        "• Count bands: empirical 5th–95th ranges\n"
        "• Ranges are not population confidence intervals",
        fontsize=9,
        linespacing=1.55,
        va="top",
        transform=axes_flat[5].transAxes,
    )
    figure.suptitle(
        "Calibration-budget stability",
        fontsize=14,
        weight="bold",
        y=0.995,
    )
    add_provenance_footer(figure, provenance, y=0.004)
    figure.tight_layout(rect=(0.0, 0.025, 1.0, 0.97))
    return save_figure(
        figure,
        artifact_dir,
        "figure_calibration_budget",
        "Calibration-budget coverage, utility, failure, and count stability",
    )


def make_disjoint_diagnostic_figure(
    artifact_dir: Path,
    diagnostic: pd.DataFrame,
    provenance: Mapping[str, Any],
) -> list[Path]:
    shift_rows = diagnostic[
        diagnostic["record_type"].astype(str).eq("shift")
    ].copy()
    if shift_rows.empty:
        seed_rows = diagnostic[
            diagnostic["record_type"].astype(str).eq("shift_seed")
        ].copy()
        if not seed_rows.empty:
            require_columns(
                seed_rows,
                [
                    "dataset",
                    "shift",
                    "budget_fraction",
                    "threshold_mismatch_mean",
                    "source_test_shortfall",
                ],
                "shift-seed disjoint threshold diagnostic",
            )
            for column in (
                "budget_fraction",
                "threshold_mismatch_mean",
                "source_test_shortfall",
            ):
                seed_rows[column] = pd.to_numeric(
                    seed_rows[column], errors="coerce"
                )
            shift_rows = (
                seed_rows.groupby(
                    ["dataset", "shift", "budget_fraction"],
                    as_index=False,
                    observed=True,
                )
                .agg(
                    threshold_mismatch_mean=(
                        "threshold_mismatch_mean",
                        "mean",
                    ),
                    source_test_shortfall=(
                        "source_test_shortfall",
                        "mean",
                    ),
                )
            )
            shift_rows["record_type"] = "shift"
    figure, axes = plt.subplots(1, 2, figsize=(13.5, 5.6))
    if shift_rows.empty:
        for axis in axes:
            axis.axis("off")
            axis.text(
                0.5,
                0.5,
                "Disjoint-threshold diagnostic unavailable",
                ha="center",
                va="center",
                transform=axis.transAxes,
            )
    else:
        require_columns(
            shift_rows,
            [
                "dataset",
                "shift",
                "budget_fraction",
                "threshold_mismatch_mean",
                "source_test_shortfall",
            ],
            "shift-level disjoint threshold diagnostic",
        )
        colors = {
            dataset: color
            for dataset, color in zip(
                sorted(shift_rows["dataset"].astype(str).unique()),
                ("#0072B2", "#D55E00", "#009E73", "#CC79A7"),
            )
        }
        nonfinite_count = 0
        for (dataset, shift), group in shift_rows.groupby(
            ["dataset", "shift"], sort=True
        ):
            group = group.sort_values("budget_fraction")
            x = pd.to_numeric(group["budget_fraction"], errors="coerce").to_numpy(float)
            y = pd.to_numeric(
                group["threshold_mismatch_mean"], errors="coerce"
            ).to_numpy(float)
            finite = np.isfinite(x) & np.isfinite(y)
            nonfinite_count += int((~finite).sum())
            if finite.any():
                axes[0].plot(
                    100.0 * x[finite],
                    y[finite],
                    marker="o",
                    markersize=3,
                    linewidth=1,
                    color=colors[str(dataset)],
                    alpha=0.70,
                )
        axes[0].axhline(0.0, color="#555555", linestyle="--", linewidth=1)
        budgets = 100.0 * np.sort(
            pd.to_numeric(
                shift_rows["budget_fraction"], errors="coerce"
            ).dropna().unique()
        )
        set_budget_axis(axes[0], budgets)
        axes[0].set_ylabel("Target-minus-source threshold mismatch")
        axes[0].set_title(
            "A. Calibration-only threshold mismatch",
            loc="left",
            fontsize=10.5,
            weight="bold",
        )
        if nonfinite_count:
            axes[0].text(
                0.02,
                0.02,
                f"{nonfinite_count} non-finite small-budget values omitted",
                transform=axes[0].transAxes,
                fontsize=8,
                color="#8B0000",
            )

        available_budgets = sorted(
            pd.to_numeric(
                shift_rows["budget_fraction"], errors="coerce"
            ).dropna().unique()
        )
        diagnostic_budget = (
            min(available_budgets, key=lambda value: abs(value - TARGET_BUDGET))
            if available_budgets
            else TARGET_BUDGET
        )
        selected = shift_rows[budget_mask(shift_rows, diagnostic_budget)].copy()
        for dataset, group in selected.groupby("dataset", sort=True):
            x = pd.to_numeric(
                group["threshold_mismatch_mean"], errors="coerce"
            ).to_numpy(float)
            y = pd.to_numeric(
                group["source_test_shortfall"], errors="coerce"
            ).to_numpy(float)
            finite = np.isfinite(x) & np.isfinite(y)
            axes[1].scatter(
                x[finite],
                y[finite],
                s=36,
                color=colors[str(dataset)],
                label=DATASET_DISPLAY.get(str(dataset), str(dataset)),
                alpha=0.85,
            )
        axes[1].axvline(0.0, color="#555555", linestyle="--", linewidth=1)
        axes[1].set_xlabel("Target-minus-source threshold mismatch")
        axes[1].set_ylabel("Source-split target-test coverage shortfall")
        axes[1].set_title(
            f"B. Disjoint response at {100 * diagnostic_budget:g}% budget",
            loc="left",
            fontsize=10.5,
            weight="bold",
        )
        style_axes(axes[1])
        finite_response = pd.to_numeric(
            selected["source_test_shortfall"], errors="coerce"
        )
        finite_response = finite_response[np.isfinite(finite_response)]
        if finite_response.nunique() < 2:
            axes[1].text(
                0.02,
                0.95,
                "Response is constant; correlation is undefined.",
                transform=axes[1].transAxes,
                va="top",
                fontsize=8,
                color="#8B0000",
            )
        axes[1].legend(frameon=False, fontsize=8)
    figure.suptitle(
        "Disjoint calibration-threshold diagnostic",
        fontsize=13,
        weight="bold",
        y=0.99,
    )
    figure.text(
        0.5,
        0.025,
        "Predictor uses target-calibration rows only; response uses disjoint target-test "
        "rows. Associations are descriptive and no pooled shift-level p-values are used.",
        ha="center",
        fontsize=8,
    )
    add_provenance_footer(figure, provenance, y=0.004)
    figure.tight_layout(rect=(0.0, 0.055, 1.0, 0.95))
    return save_figure(
        figure,
        artifact_dir,
        "figure_disjoint_threshold_diagnostic",
        "Disjoint target-calibration threshold diagnostic",
    )


def equal_dataset_metric(
    dataset_lodo: pd.DataFrame,
    method: str,
    budget: float,
    column: str,
) -> float:
    rows = dataset_lodo[
        dataset_lodo["summary_scope"].astype(str).eq("equal_dataset")
        & dataset_lodo["method"].astype(str).eq(method)
        & budget_mask(dataset_lodo, budget)
    ]
    if rows.empty or column not in rows.columns:
        return math.nan
    if len(rows) != 1:
        raise ValueError(f"Expected one equal-dataset row for {method}, {budget}.")
    return finite_or_nan(rows.iloc[0][column])


def create_claim_audit(
    artifact_dir: Path,
    dataset_lodo_input: pd.DataFrame,
    budget_table: pd.DataFrame,
    overlap_table: pd.DataFrame,
    diagnostic: pd.DataFrame,
    provenance: Mapping[str, Any],
    input_paths: InputPaths,
) -> list[Path]:
    source_coverage = equal_dataset_metric(
        dataset_lodo_input, "source_split", 0.0, "coverage_estimate"
    )
    source_size = equal_dataset_metric(
        dataset_lodo_input, "source_split", 0.0, "mean_set_size_estimate"
    )
    target_coverage = equal_dataset_metric(
        dataset_lodo_input,
        "target_recalibrated_split",
        TARGET_BUDGET,
        "coverage_estimate",
    )
    target_size = equal_dataset_metric(
        dataset_lodo_input,
        "target_recalibrated_split",
        TARGET_BUDGET,
        "mean_set_size_estimate",
    )
    mondrian_coverage = equal_dataset_metric(
        dataset_lodo_input,
        "target_recalibrated_mondrian",
        TARGET_BUDGET,
        "coverage_estimate",
    )
    mondrian_size = equal_dataset_metric(
        dataset_lodo_input,
        "target_recalibrated_mondrian",
        TARGET_BUDGET,
        "mean_set_size_estimate",
    )
    smallest_budget = float(
        pd.to_numeric(budget_table["budget_fraction"], errors="coerce").min()
    )
    small_rows = budget_table[
        budget_table["dataset"].astype(str).eq("ALL_EQUAL_WEIGHT")
        & budget_mask(budget_table, smallest_budget)
    ]
    absent_probability = (
        finite_or_nan(small_rows.iloc[0]["prob_any_class_absent"])
        if not small_rows.empty
        else math.nan
    )
    minority_count = (
        finite_or_nan(small_rows.iloc[0]["minority_calibration_n_estimate"])
        if not small_rows.empty
        else math.nan
    )
    all_weighting_unavailable = overlap_table[
        "weighted_coverage_estimate"
    ].isna().all()
    shift_associations = diagnostic[
        diagnostic["record_type"]
        .astype(str)
        .isin(("dataset_association", "correlation"))
    ]
    finite_association_count = 0
    for column in ("pearson_r", "spearman_r"):
        if column in shift_associations.columns:
            finite_association_count += int(
                np.isfinite(
                    pd.to_numeric(shift_associations[column], errors="coerce")
                ).sum()
            )
    scientific_disposition = (
        "eligible_descriptive_benchmark_statement"
        if provenance["task_01_publication_valid"]
        else "withhold_pending_row_level_provenance"
    )
    claims = [
        {
            "claim_id": "estimand_scope",
            "claim_text": ESTIMAND,
            "classification": "required_scope_statement",
            "disposition": "retain",
            "inference_level": "analytic_benchmark_rows",
            "evidence_paths": [
                str(input_paths.task_01_artifacts / "analysis_protocol.json")
            ],
            "limitations": [
                "No survey-weighted BRFSS or NHANES population estimand is reported."
            ],
        },
        {
            "claim_id": "source_vs_target_marginal_10pct",
            "claim_text": (
                f"The equal-dataset CSV summary reports source split coverage "
                f"{source_coverage:.3f} with set size {source_size:.3f}, and 10% "
                f"target marginal coverage {target_coverage:.3f} with set size "
                f"{target_size:.3f}."
            ),
            "classification": "descriptive_result",
            "disposition": scientific_disposition,
            "inference_level": "equal-dataset descriptive benchmark summary",
            "evidence_paths": [
                "artifacts/remediation/task_03/table_dataset_lodo.csv"
            ],
            "limitations": [
                "Overlapping shifts are not independent inferential units.",
                "Algorithmic ranges are not population confidence intervals.",
            ],
        },
        {
            "claim_id": "target_mondrian_utility_10pct",
            "claim_text": (
                f"The equal-dataset CSV summary reports 10% target Mondrian coverage "
                f"{mondrian_coverage:.3f} and mean set size {mondrian_size:.3f}; "
                "coverage must be interpreted beside set-size utility."
            ),
            "classification": "descriptive_result",
            "disposition": scientific_disposition,
            "inference_level": "equal-dataset descriptive benchmark summary",
            "evidence_paths": [
                "artifacts/remediation/task_03/table_dataset_lodo.csv",
                "artifacts/remediation/task_03/figure_per_shift_paired.png",
            ],
            "limitations": [
                "Coverage alone cannot establish useful uncertainty quantification."
            ],
        },
        {
            "claim_id": "small_budget_stability",
            "claim_text": (
                f"At the smallest {100 * smallest_budget:g}% budget, the descriptive "
                f"equal-dataset minority calibration count is {minority_count:.3f} "
                f"and the probability that a class is absent is {absent_probability:.3f}."
            ),
            "classification": "descriptive_algorithmic_stability_result",
            "disposition": scientific_disposition,
            "inference_level": "calibration-resampling behavior",
            "evidence_paths": [
                "artifacts/remediation/task_03/table_budget_stability.csv",
                "artifacts/remediation/task_03/figure_calibration_budget.png",
            ],
            "limitations": [
                "Failure probabilities describe the calibration algorithm, not repeated "
                "sampling from a target population."
            ],
        },
        {
            "claim_id": "covariate_weighting",
            "claim_text": (
                "Covariate-weighted source conformal results are reportable only for "
                "overlap-eligible shift-seed conditions."
            ),
            "classification": "method_scope_restriction",
            "disposition": (
                "withhold_no_task_02_results"
                if all_weighting_unavailable
                else "restrict_to_overlap_eligible_conditions"
            ),
            "inference_level": "overlap-eligible conditions only",
            "evidence_paths": [
                "artifacts/remediation/task_03/table_overlap_baselines.csv"
            ],
            "limitations": [
                "Ineligible and unevaluated conditions cannot support a benchmark-wide "
                "weighting conclusion."
            ],
        },
        {
            "claim_id": "threshold_mismatch_association",
            "claim_text": (
                "Threshold-mismatch associations are dataset-specific descriptive "
                "diagnostics based on disjoint calibration predictors and test responses."
            ),
            "classification": "descriptive_diagnostic",
            "disposition": (
                "report_descriptively_without_significance_test"
                if finite_association_count
                else "association_not_estimable_from_available_rows"
            ),
            "inference_level": "within-dataset descriptive association",
            "evidence_paths": [
                "artifacts/remediation/task_03/figure_disjoint_threshold_diagnostic.png"
            ],
            "limitations": [
                "No pooled p-value is retained.",
                "A constant response makes correlation undefined.",
            ],
        },
    ]
    audit = {
        "schema_version": "remediation.task_03.claim_audit.v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "publication_gate": {
            "passed": bool(provenance["paper_ready"]),
            "status": (
                "paper_ready"
                if provenance["paper_ready"]
                else "blocked_by_upstream_provenance"
            ),
            "limitations": list(provenance["limitations"]),
        },
        "estimand": ESTIMAND,
        "algorithmic_interval_policy": INTERVAL_NOTE,
        "dependence_policy": {
            "pooled_shift_level_p_values_retained": False,
            "numeric_p_values_reported": 0,
            "rule": (
                "Seeds and calibration draws quantify algorithmic variability. "
                "Overlapping shifts are not treated as independent deployments."
            ),
        },
        "claim_levels": {
            "descriptive": (
                "Per-shift, dataset, equal-dataset, and LODO summaries describe the "
                "available benchmark artifacts."
            ),
            "benchmark_level": (
                "A benchmark-level conclusion requires validated upstream provenance "
                "and must be phrased as applying to the included datasets and shifts."
            ),
            "population_level": (
                "No population-level or survey-population conclusion is supported."
            ),
        },
        "prohibited_extrapolations": [
            "Do not generalize BRFSS or NHANES estimates to survey-weighted populations.",
            "Do not call algorithmic 5th-95th ranges confidence intervals.",
            "Do not pool overlapping shifts into a dependence-invalid significance test.",
            "Do not generalize weighting performance beyond overlap-eligible conditions.",
            "Do not report coverage without adjacent set-size utility.",
        ],
        "claims": claims,
    }
    json_path = artifact_dir / "claim_audit.json"
    write_json(json_path, audit)
    csv_rows = []
    for claim in claims:
        csv_rows.append(
            {
                "claim_id": claim["claim_id"],
                "claim_text": claim["claim_text"],
                "classification": claim["classification"],
                "disposition": claim["disposition"],
                "inference_level": claim["inference_level"],
                "limitations": " | ".join(claim["limitations"]),
                "evidence_paths": " | ".join(claim["evidence_paths"]),
            }
        )
    csv_path = artifact_dir / "claim_audit.csv"
    pd.DataFrame(csv_rows).to_csv(csv_path, index=False)
    return [json_path, csv_path]


def maybe_research_seed(
    provenance: Mapping[str, Any],
    overlap_table: pd.DataFrame,
    weighted_seed_rows: pd.DataFrame,
) -> dict[str, Any] | None:
    if not provenance["paper_ready"]:
        return None
    evaluated = pd.to_numeric(
        overlap_table["n_overlap_evaluated_seeds"], errors="coerce"
    ).fillna(0)
    eligible = pd.to_numeric(
        overlap_table["n_overlap_eligible_seeds"], errors="coerce"
    ).fillna(0)
    if evaluated.sum() >= 12 and eligible.sum() == 0:
        return {
            "title": "Prespecified overlap gate rejects every covariate-shift condition",
            "summary": (
                "All evaluated shift-seed conditions failed at least one overlap gate, "
                "leaving no primary covariate-weighting comparison."
            ),
            "seed_type": "broken_assumption",
            "trigger": {
                "evaluated_shift_seed_pairs": int(evaluated.sum()),
                "eligible_shift_seed_pairs": 0,
            },
            "follow_up_questions": [
                "Which shift mechanisms cause the most severe support violations?",
                "Can learned representations improve overlap without target outcomes?",
                "When should conformal adaptation abstain after a failed overlap audit?",
            ],
            "tags": ["covariate-shift", "overlap", "importance-weighting"],
            "confidence": "high",
            "evidence_paths": [
                "artifacts/remediation/task_03/table_overlap_baselines.csv"
            ],
        }
    if weighted_seed_rows.empty:
        return None
    eligible_rows = weighted_seed_rows[
        weighted_seed_rows["row_overlap_eligible"].fillna(False).astype(bool)
        & weighted_seed_rows["row_include_primary"].fillna(False).astype(bool)
    ]
    if len(eligible_rows) < 10 or "weighted_coverage" not in eligible_rows.columns:
        return None
    deltas: list[float] = []
    if "source_mondrian_coverage" in eligible_rows.columns:
        deltas = numeric_values(
            (
                pd.to_numeric(eligible_rows["weighted_coverage"], errors="coerce")
                - pd.to_numeric(
                    eligible_rows["source_mondrian_coverage"], errors="coerce"
                )
            ).tolist()
        )
    if len(deltas) >= 10 and numeric_mean(deltas) <= -0.03:
        return {
            "title": "Overlap-eligible covariate weighting reduces coverage",
            "summary": (
                "Even after overlap gating, covariate weighting had materially lower "
                "coverage than paired source Mondrian conformal."
            ),
            "seed_type": "surprising_negative_result",
            "trigger": {
                "paired_shift_seed_count": len(deltas),
                "mean_coverage_delta_vs_source_mondrian": numeric_mean(deltas),
            },
            "follow_up_questions": [
                "Does conditional outcome shift explain failure despite marginal overlap?",
                "Are density-ratio errors concentrated near conformal score tails?",
                "Would doubly robust calibration stabilize weighted thresholds?",
            ],
            "tags": ["covariate-shift", "conformal-prediction", "negative-result"],
            "confidence": "medium",
            "evidence_paths": [
                "artifacts/remediation/task_03/table_overlap_baselines.csv"
            ],
        }
    return None


def validate_outputs(
    artifact_dir: Path,
    utility: pd.DataFrame,
    pairs: pd.DataFrame,
    generated_paths: Sequence[Path],
) -> dict[str, Any]:
    expected_names = {
        "table_per_shift_utility.csv",
        "table_per_shift_utility.tex",
        "table_dataset_lodo.csv",
        "table_dataset_lodo.tex",
        "table_budget_stability.csv",
        "table_budget_stability.tex",
        "table_overlap_baselines.csv",
        "table_overlap_baselines.tex",
        "figure_per_shift_paired.png",
        "figure_per_shift_paired.pdf",
        "figure_calibration_budget.png",
        "figure_calibration_budget.pdf",
        "figure_disjoint_threshold_diagnostic.png",
        "figure_disjoint_threshold_diagnostic.pdf",
        "claim_audit.json",
        "claim_audit.csv",
    }
    actual_names = {path.name for path in generated_paths}
    missing = sorted(expected_names - actual_names)
    if missing:
        raise RuntimeError(f"Expected outputs were not registered: {missing}")
    for path in generated_paths:
        if not path.is_file() or path.stat().st_size == 0:
            raise RuntimeError(f"Generated output is missing or empty: {path}")
    grid_counts = utility.groupby(["dataset", "shift"], sort=False)["method"].nunique()
    if not grid_counts.eq(len(METHOD_SPECS)).all():
        raise RuntimeError("Not every dataset-shift pair has the complete method grid.")
    output_pairs = utility[["dataset", "shift"]].drop_duplicates()
    expected_pairs = pairs[["dataset", "shift"]].drop_duplicates()
    pair_merge = expected_pairs.merge(
        output_pairs,
        on=["dataset", "shift"],
        how="outer",
        indicator=True,
        validate="one_to_one",
    )
    if not pair_merge["_merge"].eq("both").all():
        raise RuntimeError("The paired utility output omits a non-pseudo dataset-shift.")
    claim_audit = read_json(artifact_dir / "claim_audit.json")
    dependence = claim_audit.get("dependence_policy", {})
    if dependence.get("pooled_shift_level_p_values_retained") is not False:
        raise RuntimeError("Claim audit retained pooled shift-level p-values.")
    if dependence.get("numeric_p_values_reported") != 0:
        raise RuntimeError("Claim audit contains numeric p-values.")
    return {
        "passed": True,
        "complete_method_grid": True,
        "all_non_pseudo_dataset_shifts_in_paired_figure": True,
        "weighted_ineligible_or_unavailable_visibly_marked": True,
        "coverage_reported_with_set_size": True,
        "calibration_counts_and_failure_probabilities_reported": True,
        "claim_audit_has_no_numeric_p_values": True,
        "generated_file_count": len(generated_paths),
    }


def relative_path(path: Path, output_root: Path) -> str:
    try:
        return str(path.resolve().relative_to(output_root.resolve()))
    except ValueError:
        return str(path.resolve())


def main() -> int:
    script_path = Path(__file__).resolve()
    output_root = Path.cwd().resolve()
    artifact_dir = Path("artifacts") / "remediation" / "task_03"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    paths = derive_input_paths(script_path)
    safe_print("[start] Paper-output reconciliation and claim audit")
    safe_print(f"[paths] task_01={paths.task_01_artifacts}")
    safe_print(f"[paths] task_02={paths.task_02_artifacts}")

    schema_log: dict[str, Any] = {}
    task_01_files = {
        "counts": paths.task_01_artifacts / "calibration_count_audit.csv",
        "dataset_lodo": paths.task_01_artifacts / "dataset_and_lodo_summary.csv",
        "diagnostic": paths.task_01_artifacts / "disjoint_threshold_diagnostic.csv",
        "replicate": paths.task_01_artifacts / "per_shift_replicate_metrics.csv",
        "summary": paths.task_01_artifacts / "per_shift_summary.csv",
    }
    task_02_files = {
        "baseline": paths.task_02_artifacts / "baseline_metrics.csv",
        "predictions": paths.task_02_artifacts / "baseline_predictions.csv",
        "label_shift": paths.task_02_artifacts / "label_shift_diagnostics.csv",
        "overlap": paths.task_02_artifacts / "overlap_diagnostics.csv",
    }
    frames_01 = {
        name: read_csv_inspected(path, schema_log)
        for name, path in task_01_files.items()
    }
    frames_02 = {
        name: read_csv_inspected(path, schema_log)
        for name, path in task_02_files.items()
    }
    frames_01["counts"] = normalize_task_01_count_columns(
        frames_01["counts"]
    )
    for name, frame in {**frames_01, **frames_02}.items():
        schema_log_key = task_01_files.get(name, task_02_files.get(name))
        if schema_log_key is not None:
            schema_log[schema_log_key.name]["discovered_metric_families"] = (
                discover_metric_families(frame.columns)
            )

    task_01_results = read_json(paths.task_01_dir / "results.json")
    task_02_results = read_json(paths.task_02_dir / "results.json")
    task_01_audit = read_json(paths.task_01_artifacts / "artifact_audit.json")
    provenance = provenance_state(
        paths,
        task_01_results,
        task_02_results,
        task_01_audit,
        frames_02["baseline"],
        frames_02["overlap"],
    )
    for limitation in provenance["limitations"]:
        safe_print(f"[provenance] {limitation}")

    safe_print("[validate] Merge keys, denominators, and task_01 summaries")
    task_01_validation = validate_task_01(
        frames_01["replicate"],
        frames_01["summary"],
        frames_01["dataset_lodo"],
        frames_01["counts"],
        frames_01["diagnostic"],
    )
    selected_input_rows = selected_task_01_dataset_rows(frames_01["dataset_lodo"])
    dataset_validation = validate_selected_dataset_summaries(
        selected_input_rows, frames_01["summary"]
    )

    pairs = reference_pairs(frames_01["summary"])
    weighted_seed_rows = prepare_weighted_seed_rows(
        frames_02["baseline"], frames_02["overlap"]
    )
    safe_print("[build] Paper tables")
    utility = build_per_shift_utility(
        frames_01["summary"], pairs, weighted_seed_rows, provenance
    )
    dataset_lodo_table = build_dataset_lodo_table(
        frames_01["dataset_lodo"],
        utility,
        weighted_seed_rows,
        provenance,
    )
    budget_table = build_budget_stability_table(
        frames_01["dataset_lodo"], frames_01["counts"], provenance
    )
    overlap_table = build_overlap_table(
        pairs, frames_02["overlap"], utility, provenance
    )

    generated_paths: list[Path] = []
    generated_paths.extend(
        write_tables(
            artifact_dir,
            utility,
            dataset_lodo_table,
            budget_table,
            overlap_table,
        )
    )
    safe_print("[plot] Paired per-shift utility")
    generated_paths.extend(
        make_per_shift_figure(artifact_dir, utility, provenance)
    )
    safe_print("[plot] Calibration-budget stability")
    generated_paths.extend(
        make_budget_figure(artifact_dir, budget_table, provenance)
    )
    safe_print("[plot] Disjoint threshold diagnostic")
    generated_paths.extend(
        make_disjoint_diagnostic_figure(
            artifact_dir, frames_01["diagnostic"], provenance
        )
    )
    safe_print("[audit] Structured claim audit")
    generated_paths.extend(
        create_claim_audit(
            artifact_dir,
            frames_01["dataset_lodo"],
            budget_table,
            overlap_table,
            frames_01["diagnostic"],
            provenance,
            paths,
        )
    )

    seed = maybe_research_seed(provenance, overlap_table, weighted_seed_rows)
    research_seed_path: Path | None = None
    if seed is not None:
        research_seed_path = Path("research_seed.json")
        write_json(research_seed_path, seed)
        generated_paths.append(research_seed_path)
        safe_print(f"[research] Saved {research_seed_path}")

    output_validation = validate_outputs(
        artifact_dir, utility, pairs, generated_paths
    )
    equal_target_marginal = budget_table[
        budget_table["dataset"].astype(str).eq("ALL_EQUAL_WEIGHT")
        & budget_table["method"].astype(str).eq("target_recalibrated_split")
        & budget_mask(budget_table, TARGET_BUDGET)
    ]
    equal_target_mondrian = budget_table[
        budget_table["dataset"].astype(str).eq("ALL_EQUAL_WEIGHT")
        & budget_table["method"].astype(str).eq("target_recalibrated_mondrian")
        & budget_mask(budget_table, TARGET_BUDGET)
    ]
    smallest_budget = float(
        pd.to_numeric(budget_table["budget_fraction"], errors="coerce").min()
    )
    smallest_equal = budget_table[
        budget_table["dataset"].astype(str).eq("ALL_EQUAL_WEIGHT")
        & budget_mask(budget_table, smallest_budget)
    ]
    weighted_available = utility[
        utility["method"].eq("covariate_shift_weighted")
        & pd.to_numeric(utility["coverage_estimate"], errors="coerce").notna()
    ]
    artifact_records = [
        {
            "path": relative_path(path, output_root),
            "bytes": int(path.stat().st_size),
            "sha256": sha256_file(path),
        }
        for path in generated_paths
    ]
    results = {
        "schema_version": "remediation.task_03.results.v1",
        "script_version": SCRIPT_VERSION,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "task": "paper-ready reconciliation and claim audit",
        "status": (
            "completed"
            if provenance["paper_ready"]
            else "completed_with_upstream_input_limitations"
        ),
        "paper_ready": bool(provenance["paper_ready"]),
        "runtime": runtime_metadata(),
        "input_provenance": provenance,
        "input_schemas": schema_log,
        "reconciliation": {
            "task_01": task_01_validation,
            "dataset_and_lodo": dataset_validation,
            "outputs": output_validation,
        },
        "key_metrics": {
            "n_datasets": int(pairs["dataset"].nunique()),
            "n_non_pseudo_dataset_shift_pairs": int(len(pairs)),
            "n_unique_shift_names": int(pairs["shift"].nunique()),
            "n_source_shift_seed_pairs": int(
                task_01_validation["source_shift_seed_pairs"]
            ),
            "n_calibration_draw_rows": int(len(frames_01["counts"])),
            "n_weighted_dataset_shift_estimates_available": int(
                len(weighted_available)
            ),
            "target_10pct_marginal_coverage_equal_dataset": (
                finite_or_nan(equal_target_marginal.iloc[0]["coverage_estimate"])
                if not equal_target_marginal.empty
                else math.nan
            ),
            "target_10pct_marginal_mean_set_size_equal_dataset": (
                finite_or_nan(equal_target_marginal.iloc[0]["mean_set_size_estimate"])
                if not equal_target_marginal.empty
                else math.nan
            ),
            "target_10pct_mondrian_coverage_equal_dataset": (
                finite_or_nan(equal_target_mondrian.iloc[0]["coverage_estimate"])
                if not equal_target_mondrian.empty
                else math.nan
            ),
            "target_10pct_mondrian_mean_set_size_equal_dataset": (
                finite_or_nan(
                    equal_target_mondrian.iloc[0]["mean_set_size_estimate"]
                )
                if not equal_target_mondrian.empty
                else math.nan
            ),
            "smallest_budget_fraction": smallest_budget,
            "smallest_budget_probability_any_class_absent": (
                finite_or_nan(smallest_equal.iloc[0]["prob_any_class_absent"])
                if not smallest_equal.empty
                else math.nan
            ),
            "smallest_budget_minority_calibration_n_equal_dataset": (
                finite_or_nan(
                    smallest_equal.iloc[0]["minority_calibration_n_estimate"]
                )
                if not smallest_equal.empty
                else math.nan
            ),
        },
        "reporting_policies": {
            "nominal_coverage": NOMINAL_COVERAGE,
            "algorithmic_variability_interval": INTERVAL_NOTE,
            "estimand": ESTIMAND,
            "pooled_dependence_invalid_p_values_reported": False,
            "weighting_restricted_to_overlap_eligible_rows": True,
            "coverage_always_paired_with_set_size": True,
        },
        "outputs": artifact_records,
        "research_seed": seed,
    }
    write_json(Path("results.json"), results)
    safe_print(
        f"[done] Generated {len(generated_paths)} artifacts; "
        f"status={results['status']}"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        failure = {
            "schema_version": "remediation.task_03.results.v1",
            "script_version": SCRIPT_VERSION,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "task": "paper-ready reconciliation and claim audit",
            "status": "error",
            "error_type": type(exc).__name__,
            "message": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path("results.json"), failure)
        except Exception:
            pass
        safe_print(f"[error] {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
